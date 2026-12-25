"""The cap of activity streams per credential and in total, and the count of the refusals of the limits (CA-19, CA-21; T-58).

Each open stream holds a lease in memory that expires after the 25 s a stream lasts at most plus a margin; it is given back in the `finally` of the generator of the stream and
when the response ends, also when the client cuts the connection, and a lease that is lost expires by itself. Above the cap of the credential (or the total one) the answer is 429
`too_many_streams` with `Retry-After` until the oldest lease that blocks expires. `/metrics` counts the refusals of every limit by class of operation and reason, never by key
or user; the log line of a refusal carries the id of the key, never its token."""
import asyncio
import json
import logging
import re
import sys
import threading
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient
from starlette.requests import ClientDisconnect

from memory_platform import limits, observability
from memory_platform.app import create_app
from memory_platform.config import LIMIT_SETTINGS, Settings
from memory_platform.errors import MemoryError, Unauthorized
from memory_platform.tests.limit_messages import limit_message
from memory_platform.tests.test_limits import BASE, CALL, Clock
from memory_platform.tests.test_limits_quota import OwnedLock


def rejected(test, call):
    with test.assertRaises(MemoryError) as raised:
        call()
    return raised.exception


class StreamLeaseTests(unittest.TestCase):
    def leases(self, per_credential=4, maximum=50, **options):
        self.clock = Clock()
        return limits.StreamLeases(per_credential, maximum, clock=self.clock, **options)

    def test_above_the_cap_of_the_credential_429_until_its_oldest_lease_expires(self):
        streams = self.leases()
        held = [streams.open('key:k1') for _ in range(2)]
        self.clock.now += 10
        held += [streams.open('key:k1') for _ in range(2)]
        error = rejected(self, lambda: streams.open('key:k1'))
        self.assertEqual((error.status_code, error.code, error.retry_after), (429, 'too_many_streams', 20))  # the oldest was opened 10 s ago and lasts 30 s
        self.assertEqual(error.message, limit_message('too_many_streams', 20))
        streams.open('key:k2')  # another credential has its own cap
        held[3].release()
        streams.open('key:k1')

    def test_a_user_has_a_cap_over_all_its_credentials(self):
        streams = self.leases(per_credential=4, maximum=50, per_user=6)
        held = [streams.open('key:k%d' % (n // 2), user='ana') for n in range(6)]
        self.clock.now += 10
        for overrides in (None, {'streams_per_credential': 0}):  # the limit of a key does not lift the one of its user
            error = rejected(self, lambda: streams.open('key:other', overrides, user='ana'))
            self.assertEqual((error.status_code, error.code, error.retry_after), (429, 'too_many_streams', 20))
        streams.open('key:b1', user='bea')
        held[0].release()
        streams.open('session:s1', user='ana')
        self.clock.now += limits.STREAM_LEASE
        streams.open('key:z').release()
        self.assertEqual((streams.size(), streams._count), (0, {}), 'nothing is kept of a user without streams')

    def test_the_total_cap_also_applies(self):
        streams = self.leases(per_credential=4, maximum=3)
        streams.open('key:a')
        self.clock.now += 5
        streams.open('key:b'), streams.open('session:c')
        error = rejected(self, lambda: streams.open('key:d'))
        self.assertEqual((error.code, error.retry_after), ('too_many_streams', 25))

    def test_a_lease_given_back_twice_frees_one_slot_only(self):
        streams = self.leases(per_credential=2)
        first = streams.open('key:k1')
        streams.open('key:k1')
        first.release(), first.release()
        streams.open('key:k1')
        rejected(self, lambda: streams.open('key:k1'))

    def test_a_lost_lease_expires_by_itself(self):
        streams = self.leases(per_credential=1)
        streams.open('key:k1')  # never given back
        self.clock.now += limits.STREAM_LEASE - 0.5
        self.assertEqual(rejected(self, lambda: streams.open('key:k1')).retry_after, 1)
        self.clock.now += 0.5
        streams.open('key:k1')
        self.assertGreaterEqual(limits.STREAM_LEASE, 25 + 1)  # longer than a stream lasts (activity.py: 25 s at most)

    def test_the_cap_of_a_key_of_its_own_and_zero(self):
        streams = self.leases(per_credential=4, maximum=10)
        streams.open('key:probe', {'streams_per_credential': 1})
        rejected(self, lambda: streams.open('key:probe', {'streams_per_credential': 1}))
        for _ in range(9):
            streams.open('key:free', {'streams_per_credential': 0})  # off for the key (9 > 4); the total cap of 10 still holds
        rejected(self, lambda: streams.open('key:other'))
        off = self.leases(per_credential=0, maximum=0)
        for _ in range(100):
            off.open('key:k1')
        self.assertEqual(off.size(), 0)
        self.assertEqual(off.open('key:k1').remaining(), 30)

    def test_threads_at_once_never_hold_more_than_the_cap(self):
        streams = self.leases(per_credential=5, maximum=50)
        streams._lock, outside = OwnedLock(), []

        def clock():
            if not streams._lock.owned():
                outside.append(1)
            time.sleep(0.0002)
            return 1000.0
        streams.clock = clock
        interval = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        self.addCleanup(sys.setswitchinterval, interval)
        opened, refused, start = [], [], threading.Barrier(10)

        def worker():
            start.wait()
            for _ in range(3):
                try:
                    opened.append(streams.open('key:shared'))
                except MemoryError:
                    refused.append(1)
        threads = [threading.Thread(target=worker) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((len(opened), len(refused), streams.size()), (5, 25, 5))
        self.assertEqual(outside, [])


class LeasedStreamTests(unittest.TestCase):
    """The two places that give a lease back: the `finally` of the generator, and the end of the response, also when the client cuts the connection."""

    def test_response_closes_the_body_before_returning_on_send_failure(self):
        async def run():
            close = AsyncMock()

            class Iterator:
                def __aiter__(self):
                    return self

                async def __anext__(self):
                    return b'event'

                aclose = close

            async def send(message):
                if message.get('body'):
                    raise OSError('disconnected')

            response = limits.LeasedStreamingResponse(Iterator(), limits.Lease())
            with self.assertRaises(ClientDisconnect):
                await response({'type': 'http', 'asgi': {'spec_version': '2.4'}}, AsyncMock(), send)
            close.assert_awaited_once()

        asyncio.run(run())

    def test_a_blocked_send_cannot_outlive_the_lease(self):
        async def run():
            streams = limits.StreamLeases(1, 1, lease=0.05)
            closed = asyncio.Event()

            async def body():
                try:
                    yield b'event'
                finally:
                    closed.set()

            async def send(message):
                if message.get('body'):
                    await asyncio.Future()

            response = limits.LeasedStreamingResponse(body(), streams.open('key:k1'))
            await asyncio.wait_for(response({'type': 'http', 'asgi': {'spec_version': '2.4'}}, AsyncMock(), send), 2)
            self.assertTrue(closed.is_set())
            self.assertEqual(streams.size(), 0)

        asyncio.run(run())

    def test_a_timeout_from_the_transport_is_not_a_lease_expiry(self):
        async def run():
            streams = limits.StreamLeases(1, 1)
            response = limits.LeasedStreamingResponse(iter([b'event']), streams.open('key:k1'))
            transport = AsyncMock(side_effect=TimeoutError('transport timed out'))
            with patch.object(limits.StreamingResponse, '__call__', transport):
                with self.assertRaisesRegex(TimeoutError, 'transport timed out'):
                    await response({'type': 'http'}, AsyncMock(), AsyncMock())
            self.assertEqual(streams.size(), 0)

        asyncio.run(run())

    def test_wrapper_explicitly_closes_an_abandoned_source(self):
        async def run():
            close = AsyncMock()

            class Iterator:
                def __aiter__(self):
                    return self

                async def __anext__(self):
                    return 'event'

                aclose = close

            stream = limits.leased(Iterator(), Mock())
            await anext(stream)
            await stream.aclose()
            close.assert_awaited_once()

        asyncio.run(run())

    def test_the_generator_gives_it_back_in_its_finally(self):
        streams = limits.StreamLeases(1, 0, clock=Clock())
        lease = streams.open('key:k1')

        async def source():
            yield 'a'
            yield 'b'

        async def drain():
            return [chunk async for chunk in limits.leased(source(), lease)]
        self.assertEqual(asyncio.run(drain()), ['a', 'b'])
        self.assertEqual(streams.size(), 0)
        streams.open('key:k1')

        async def broken():
            yield 'a'
            raise RuntimeError('the store went away')

        async def fail():
            async for _ in limits.leased(broken(), streams.open('key:k2')):
                pass
        with self.assertRaises(RuntimeError):
            asyncio.run(fail())
        self.assertEqual(streams.size(), 1)  # only the lease of k1 is left

    def disconnect(self, response, spec_version):
        sent = []

        async def run():
            asked = asyncio.Event()

            async def receive():
                await asked.wait()
                return {'type': 'http.disconnect'}

            async def send(message):
                sent.append(message)
                if message['type'] == 'http.response.body' and message.get('body'):
                    if spec_version == '2.4':
                        raise OSError('the client went away')
                    asked.set()
            try:
                await asyncio.wait_for(response({'type': 'http', 'asgi': {'spec_version': spec_version}}, receive, send), 5)
            except Exception:
                pass
        asyncio.run(run())
        return sent

    def test_a_client_that_cuts_the_connection_frees_the_slot(self):
        for spec_version in ('2.0', '2.4'):
            with self.subTest(spec_version=spec_version):
                streams = limits.StreamLeases(1, 0, clock=Clock())

                async def endless():  # a body that never ends and holds no lease of its own: only the end of the response gives it back
                    while True:
                        yield ': keep-alive\n\n'
                        await asyncio.sleep(0.01)
                response = limits.LeasedStreamingResponse(endless(), streams.open('key:k1'), media_type='text/event-stream')
                sent = self.disconnect(response, spec_version)
                self.assertTrue(any(message.get('body') for message in sent))
                self.assertEqual(streams.size(), 0)


TOKENS = {'k1': 'stream-one', 'k2': 'stream-two'}
ORIGIN = 'http://127.0.0.1:5173'


def stream_app(**settings):
    def bearer(token):
        for key_id, value in TOKENS.items():
            if token == value:
                return {'id': 'actor-' + key_id, 'credential_type': 'bearer', 'key_id': key_id, 'scopes': ['read'], 'project_ids': ['a'], 'key_limits': None}
        raise Unauthorized()
    auth = Mock()
    auth.authenticate_bearer.side_effect = bearer
    auth.authenticate_session.side_effect = Unauthorized()
    store = Mock()
    store.list_activity.return_value = {'items': [], 'next_cursor': None, 'has_more': False}
    store.capabilities.return_value = {'actions': [], 'delegate': {}}  # what `/v1/auth/me` publishes (T-72)
    store.list_projects.return_value = []
    app = create_app(Settings('unused', **settings), store=store, auth=auth, retrieval=Mock(search=AsyncMock(return_value={'items': [], 'backends': {}, 'partial': False})),
                     activity_duration=0.05, activity_poll_interval=0.01)
    return app, auth


def headers(key_id):
    return {'Authorization': 'Bearer ' + TOKENS[key_id], 'Accept': 'application/json, text/event-stream'}


def metric(reason, kind):
    return observability.REGISTRY.get_sample_value('kairos_limit_rejections_total', {'class': kind, 'reason': reason}) or 0.0


class StreamRouteTests(unittest.TestCase):
    def test_an_mcp_get_rate_rejection_does_not_open_a_stream_slot(self):
        from memory_platform.mcp import AuthenticatedMCP

        async def run():
            app, auth = stream_app(streams_per_credential=1, rate_limit_per_minute=1, rate_limit_burst=1)
            process = app.state.limits
            process.rate.clock = Clock()
            process.rate.charge('key:k1')
            transport, send = AsyncMock(), AsyncMock()
            middleware = AuthenticatedMCP(transport, auth, process)
            scope = {'type': 'http', 'method': 'GET', 'path': '/mcp/', 'headers': [(b'authorization', b'Bearer stream-one')]}
            with patch.object(process, 'open_stream', wraps=process.open_stream) as open_stream:
                await middleware(scope, AsyncMock(), send)
            transport.assert_not_awaited()
            open_stream.assert_not_called()
            self.assertEqual(send.await_args_list[0].args[0]['status'], 429)
            self.assertEqual(process.streams.size(), 0)

        asyncio.run(run())

    def test_internal_mcp_get_shares_activity_slots_and_releases_on_disconnect(self):
        from memory_platform.mcp import AuthenticatedMCP

        async def run():
            app, auth = stream_app(streams_per_credential=1)
            process = app.state.limits
            seen = []

            async def transport(scope, receive, send):
                seen.append(process.streams.size())
                self.assertEqual(await receive(), {'type': 'http.disconnect'})

            middleware = AuthenticatedMCP(transport, auth, process)
            scope = {'type': 'http', 'method': 'GET', 'path': '/mcp/', 'headers': [(b'authorization', b'Bearer stream-one')]}
            receive, send = AsyncMock(return_value={'type': 'http.disconnect'}), AsyncMock()
            held = process.streams.open('key:k1')
            await middleware(scope, receive, send)
            self.assertEqual(seen, [])
            self.assertEqual(send.await_args_list[0].args[0]['status'], 429)
            held.release()
            await middleware(scope, receive, send)
            self.assertEqual(seen, [1])
            self.assertEqual(process.streams.size(), 0)

        asyncio.run(run())

    def test_internal_mcp_get_ends_at_its_lease_while_the_client_stays_silent(self):
        from memory_platform.mcp import AuthenticatedMCP

        async def run():
            app, auth = stream_app(streams_per_credential=1)
            process = app.state.limits
            process.streams = limits.StreamLeases(1, 1, lease=0.05)
            received = []

            async def transport(scope, receive, send):
                received.append(await receive())

            async def silent():
                await asyncio.Future()  # the client neither sends nor goes away

            middleware = AuthenticatedMCP(transport, auth, process)
            scope = {'type': 'http', 'method': 'GET', 'path': '/mcp/', 'headers': [(b'authorization', b'Bearer stream-one')]}
            await asyncio.wait_for(middleware(scope, silent, AsyncMock()), 2)
            self.assertEqual(received, [{'type': 'http.disconnect'}], 'the transport is told the stream ended when its lease ran out')
            self.assertEqual(process.streams.size(), 0)

        asyncio.run(run())

    def test_the_activity_stream_takes_a_lease_and_gives_it_back_when_it_ends(self):
        app, _ = stream_app(streams_per_credential=4, streams_max=50)
        streams = app.state.limits.streams
        held = [streams.open('key:k1') for _ in range(4)]  # four streams of k1 already open
        with TestClient(app, base_url=BASE) as client:
            refused = client.get('/v1/activity?project_id=a', headers=headers('k1'))
            self.assertEqual(refused.status_code, 429, refused.text)
            self.assertEqual(refused.json()['error']['code'], 'too_many_streams')
            self.assertEqual(refused.headers['Retry-After'], str(refused.json()['error']['retry_after']))
            self.assertEqual(client.get('/v1/activity?project_id=a', headers=headers('k2')).status_code, 200)
            self.assertEqual(streams.size(), 4, 'the stream of k2 ended and gave its lease back')
            held[0].release()
            response = client.get('/v1/activity?project_id=a', headers=headers('k1'))
            self.assertEqual(response.status_code, 200)
            self.assertIn('event: end', response.text)
            self.assertEqual(streams.size(), 3)

    def test_the_streams_of_one_user_leave_room_for_the_others(self):
        app, _ = stream_app(streams_per_credential=4, streams_per_user=12, streams_max=50)
        streams = app.state.limits.streams
        for n in range(12):
            streams.open('key:more%d' % n, user='actor-k1')  # twelve keys of the user of k1
        with TestClient(app, base_url=BASE) as client:
            refused = client.get('/v1/activity?project_id=a', headers=headers('k1'))
            self.assertEqual((refused.status_code, refused.json()['error']['code']), (429, 'too_many_streams'))
            self.assertEqual(client.get('/v1/activity?project_id=a', headers=headers('k2')).status_code, 200)

    def test_a_stream_refused_by_the_origin_or_a_failing_first_page_holds_no_lease(self):
        app, _ = stream_app(streams_per_credential=1, streams_max=50)
        app.state.store.list_activity.side_effect = MemoryError('forbidden', 'Operation not permitted', 403)
        with TestClient(app, base_url=BASE) as client:
            self.assertEqual(client.get('/v1/activity?project_id=a', headers={**headers('k1'), 'Origin': 'https://evil.example'}).status_code, 403)
            self.assertEqual(client.get('/v1/activity?project_id=a', headers=headers('k1')).status_code, 403)
        self.assertEqual(app.state.limits.streams.size(), 0)

    def test_a_client_that_cuts_the_activity_stream_frees_its_slot(self):
        app, _ = stream_app(streams_per_credential=1, streams_max=50)
        app = create_app(app.state.settings, store=app.state.store, auth=app.state.auth, retrieval=app.state.retrieval, activity_duration=25.0, activity_poll_interval=0.01)
        sent = []

        async def run():
            cut = asyncio.Event()
            requested = [False]

            async def receive():
                if not requested[0]:
                    requested[0] = True
                    return {'type': 'http.request', 'body': b'', 'more_body': False}
                await cut.wait()
                return {'type': 'http.disconnect'}

            async def send(message):
                sent.append(message)
                if message['type'] == 'http.response.body' and message.get('body'):
                    cut.set()
            scope = {'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.0'}, 'http_version': '1.1', 'method': 'GET', 'scheme': 'http',
                     'path': '/v1/activity', 'raw_path': b'/v1/activity', 'query_string': b'project_id=a', 'root_path': '', 'client': ('127.0.0.1', 50000),
                     'server': ('localhost', 8790), 'headers': [(b'host', b'localhost:8790'), (b'authorization', ('Bearer ' + TOKENS['k1']).encode())]}
            await asyncio.wait_for(app(scope, receive, send), 10)
        started = time.monotonic()
        asyncio.run(run())
        self.assertLess(time.monotonic() - started, 10, 'the stream ended when the client went away, not at its 25 s')
        self.assertEqual(sent[0]['status'], 200)
        self.assertEqual(app.state.limits.streams.size(), 0)

    def test_the_settings_are_the_measured_ones(self):
        self.assertEqual((LIMIT_SETTINGS['streams_per_credential'][1], LIMIT_SETTINGS['streams_per_user'][1], LIMIT_SETTINGS['streams_max'][1]), (4, 12, 50))  # improvement-plan.md, «Valores medidos» (T-35)


class RefusalMetricsTests(unittest.TestCase):
    def test_each_code_gets_its_own_log_slot_and_stream_refusals_are_logged(self):
        app, _ = stream_app(streams_per_credential=1)
        process = app.state.limits
        process.clock = Clock()
        actor = {'id': 'user', 'key_id': 'key'}
        with patch.object(limits, 'log_event') as event:
            process.refused(actor, 'stream', 'rate_limited')
            lease = process.open_stream(actor)
            rejected(self, lambda: process.open_stream(actor))
            rejected(self, lambda: process.open_stream(actor))
            lease.release()
        self.assertEqual([call.kwargs['code'] for call in event.call_args_list], ['rate_limited', 'too_many_streams'])

    def test_refusal_and_invalid_override_log_caches_are_bounded(self):
        app, _ = stream_app()
        process = app.state.limits
        process.clock = Clock()
        with patch.object(limits, 'MAX_BUCKETS', 2), patch.object(limits, 'log_event') as event:
            for key in ('first', 'second', 'third', 'first'):
                actor = {'key_id': key, 'key_limits': {'invalid': 1}}
                process.refused(actor, 'read', 'rate_limited')
                self.assertIsNone(process.key_limits(actor))
        self.assertEqual([call.args[0] for call in event.call_args_list].count('limit_rejected'), 4)
        self.assertEqual([call.args[0] for call in event.call_args_list].count('key_limits_invalid'), 4)
        self.assertEqual((len(process._refusals), len(process._warned)), (2, 2))

    def test_domain_errors_outside_the_limit_codes_do_not_count(self):
        app, _ = stream_app()
        before = set(observability.LIMIT_REJECTIONS._metrics)
        app.state.store.list_projects.side_effect = MemoryError('synthetic_non_limit', 'Test', 400)
        with TestClient(app, base_url=BASE) as client:
            self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 400)
        self.assertEqual(set(observability.LIMIT_REJECTIONS._metrics), before)

    def test_lifespan_flushes_pending_counts_when_it_exits_with_an_error(self):
        app, _ = stream_app(mount_mcp=False)

        async def fail():
            async with app.router.lifespan_context(app):
                raise RuntimeError('inside lifespan')

        with patch.object(app.state.limits, 'close') as close:
            with self.assertRaisesRegex(RuntimeError, 'inside lifespan'):
                asyncio.run(fail())
            close.assert_called_once()

    def test_limit_settings_disallow_bool_even_if_its_number_is_in_range(self):
        with self.assertRaises(ValueError):
            Settings('unused', rate_limit_burst=True)
    """CA-21: every refusal of a limit is counted by class and reason, with no label of a key or a user; the log line has the id of the key, never its token."""

    def test_the_refusals_are_counted_by_class_and_reason_only(self):
        app, auth = stream_app(rate_limit_per_minute=60, rate_limit_burst=1, rate_limit_identity_per_minute=60, rate_limit_identity_burst=1, streams_per_credential=1,
                               write_quota_per_day=1)
        app.state.limits.clock = app.state.limits.rate.clock = app.state.limits.streams.clock = Clock()
        before = {(reason, kind): metric(reason, kind) for reason, kind in (('rate_limited', 'read'), ('rate_limited', 'identity'), ('too_many_streams', 'stream'),
                                                                            ('rate_limited', 'exempt'))}
        with TestClient(app, base_url=BASE) as client:
            client.get('/v1/projects', headers=headers('k1'))
            self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 429)
            client.get('/v1/auth/me', headers=headers('k1'))
            self.assertEqual(client.get('/v1/auth/me', headers=headers('k1')).status_code, 429)
            app.state.limits.streams.open('key:k2')
            self.assertEqual(client.get('/v1/activity?project_id=a', headers=headers('k2')).status_code, 429)
            self.assertEqual(client.post('/mcp/', headers=headers('k1'), json=CALL).status_code, 429)
            text = client.get('/metrics').text
        self.assertEqual(metric('rate_limited', 'read') - before[('rate_limited', 'read')], 2)  # /v1/projects and the `projects` tool of the internal MCP
        self.assertEqual(metric('rate_limited', 'identity') - before[('rate_limited', 'identity')], 1)
        self.assertEqual(metric('too_many_streams', 'stream') - before[('too_many_streams', 'stream')], 1)
        lines = [line for line in text.splitlines() if line.startswith('kairos_limit_rejections')]
        self.assertTrue(lines)
        for line in lines:
            labels = set(re.findall(r'(\w+)="', line))
            self.assertLessEqual(labels, {'class', 'reason'}, line)
            self.assertNotIn('k1', line)
            self.assertNotIn(TOKENS['k1'], line)
        self.assertEqual(set(limits.LIMIT_REASONS), {'rate_limited', 'quota_exceeded', 'too_many_streams'})

    def test_the_log_line_of_a_refusal_has_the_id_of_the_key_and_never_its_token_once_a_minute(self):
        app, _ = stream_app(rate_limit_per_minute=60, rate_limit_burst=1)
        app.state.limits.clock = app.state.limits.rate.clock = Clock()
        lines, handler = [], logging.Handler(logging.INFO)
        handler.emit = lambda record: lines.append(observability.JsonFormatter().format(record))
        observability.LOGGER.addHandler(handler)
        self.addCleanup(observability.LOGGER.removeHandler, handler)
        with TestClient(app, base_url=BASE) as client:
            for _ in range(5):
                client.get('/v1/projects', headers=headers('k1'))
        refusals = [json.loads(line) for line in lines if '"limit_rejected"' in line]
        self.assertEqual(len(refusals), 1, 'one line per credential and reason a minute, not one per refused request')
        self.assertEqual((refusals[0]['key_id'], refusals[0]['code'], refusals[0]['kind']), ('k1', 'rate_limited', 'read'))
        self.assertFalse([line for line in lines if TOKENS['k1'] in line])


if __name__ == '__main__':
    unittest.main()
