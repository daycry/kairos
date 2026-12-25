"""Fix1 of T-68: the limits count the cost of a request, not only the request (H1), and a write the redaction refuses gives its write back to the quota (H12).

- A write takes one token of the bucket plus one per whole MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES of its body, never more than the burst.
- At most MEMORY_LARGE_BODY_CONCURRENCY writes with a large body run at once; one more waits on the event loop and is then 429 `rate_limited` with `Retry-After`. Fix2 (J1, J3):
  the slot is taken after the credential and the CSRF, only by a write (a method that changes state, of class `write`), and given back whatever the way the request ends.
- `/health/live` and `/health/ready` never wait for a thread of the pool of the sync routes; fix2 (J6, J7): `ready` reads on its own executor, one read at a time, and its
  answer is shared for READY_CACHE seconds.
- The quota written by a write that the redaction refused (`limits.redaction_refusal`) is given back, at `/v1` and at the internal MCP.

Fix2 (J2): no test of this file can hang. Every request held open runs in a daemon thread that `running` releases and joins inside the `with TestClient` (also when an
assertion fails), every wait has a short plazo, and a watchdog (`faulthandler`) ends the run with the stacks of every thread if a test still outlives TEST_DEADLINE."""
import asyncio
import faulthandler
import json
import re
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from memory_platform import agent_store, limits, observability
from memory_platform import app as app_module
from memory_platform.config import Settings
from memory_platform.errors import MemoryError, Unauthorized
from memory_platform.tests.test_limits import BASE, CALL, EVENT, REMEMBER, Clock, bearer, headers, limited_app

ACTOR = {'id': 'actor-k1', 'credential_type': 'bearer', 'key_id': 'k1'}
JSON = {'Content-Type': 'application/json'}
TEST_DEADLINE = 60.0  # seconds: a test of this file that lives longer is hung, and the watchdog ends the run instead of blocking it
WAIT = 5.0  # seconds: the plazo of every wait of a test for a thread or an event; past it the test fails
LARGE = limits.LARGE_BODY_BYTES
READER = {'id': 'actor-r1', 'credential_type': 'bearer', 'key_id': 'r1', 'scopes': ['read'], 'project_ids': ['a']}
SESSION = {'id': 'user-1', 'credential_type': 'session', 'session_id': 's1', 'scopes': ['read'], 'project_ids': ['a']}


def body(size):
    """An event whose JSON body is exactly `size` bytes (content padded with spaces)."""
    event = json.loads(json.dumps(EVENT))
    raw = json.dumps(event, separators=(',', ':')).encode()
    event['payload']['content'] += ' ' * (size - len(raw))
    raw = json.dumps(event, separators=(',', ':')).encode()
    assert len(raw) == size, len(raw)
    return raw


def remember(size):
    """A `tools/call` of `remember` whose JSON body is exactly `size` bytes."""
    call = json.loads(json.dumps(REMEMBER))
    raw = json.dumps(call, separators=(',', ':')).encode()
    call['params']['arguments']['event']['payload']['content'] += ' ' * (size - len(raw))
    raw = json.dumps(call, separators=(',', ':')).encode()
    assert len(raw) == size, len(raw)
    return raw


def process(**settings):
    clock = Clock()
    return limits.Limits(Settings('unused', **settings), clock=clock), clock


class Bounded(unittest.TestCase):
    """A test that cannot hang: the watchdog of the process for each test (J2)."""

    def setUp(self):
        faulthandler.dump_traceback_later(TEST_DEADLINE, exit=True)
        self.addCleanup(faulthandler.cancel_dump_traceback_later)


@contextmanager
def running(call, entered, release):
    """Run `call` (a request through a test client) in a daemon thread, wait until it `entered`, and on the way out (also on a failed assertion) set `release` and join it
    within WAIT seconds: the `with TestClient` around it never exits with a request still held, which blocked `TestClient.__exit__` for ever (J2)."""
    results = []
    thread = threading.Thread(target=lambda: results.append(call()), daemon=True)
    thread.start()
    try:
        if not entered.wait(WAIT):
            raise AssertionError('the held request never reached its route')
        yield results
    finally:
        release.set()
        thread.join(WAIT)
    if thread.is_alive():
        raise AssertionError('the held request did not end within %s s' % WAIT)


def session(token):
    if token != 's1':
        raise Unauthorized()
    return SESSION


def blocking(entered, release, answer):
    """A side effect whose first call waits (at most WAIT seconds) until `release` is set and then answers `answer()`; the others answer at once."""
    calls = []

    def effect(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            entered.set()
            release.wait(WAIT)
        return answer()
    return effect


class WriteCostTests(unittest.TestCase):
    def test_a_write_takes_one_token_and_one_more_per_whole_block_of_its_body(self):
        limit, _ = process(rate_limit_per_minute=60, rate_limit_burst=20, rate_limit_write_block_bytes=1024)
        for size, left in ((0, 19), (1023, 18), (1024, 16), (5000, 11)):
            limit.admit(ACTOR, 'write', size)
            self.assertEqual(limit.rate.tokens('key:k1'), left, size)
        limit.admit(ACTOR, 'read', 5000)
        self.assertEqual(limit.rate.tokens('key:k1'), 10, 'a read costs one token whatever its body')

    def test_the_cost_is_never_above_the_burst_and_the_retry_counts_the_missing_tokens(self):
        limit, clock = process(rate_limit_per_minute=60, rate_limit_burst=10, rate_limit_write_block_bytes=1024)
        limit.admit(ACTOR, 'write', 262144)  # 257 tokens, charged as the whole burst: a full bucket admits the largest body
        self.assertEqual(limit.rate.tokens('key:k1'), 0)
        clock.now += 3
        with self.assertRaises(MemoryError) as raised:
            limit.admit(ACTOR, 'write', 8 * 1024)  # 9 tokens, 3 in the bucket: 6 more at one a second
        self.assertEqual((raised.exception.code, raised.exception.retry_after), ('rate_limited', 6))
        self.assertEqual(limit.rate.tokens('key:k1'), 3, 'a refused request takes nothing')
        limit.admit(ACTOR, 'write', 2 * 1024)
        self.assertEqual(limit.rate.tokens('key:k1'), 0)

    def test_a_block_of_zero_charges_one_token_per_request(self):
        limit, _ = process(rate_limit_per_minute=60, rate_limit_burst=20)
        limit.admit(ACTOR, 'write', 262144)
        self.assertEqual(limit.rate.tokens('key:k1'), 19)

    def test_v1_and_the_internal_mcp_charge_the_size_of_the_body(self):
        app, _, _ = limited_app(rate_limit_per_minute=60, rate_limit_burst=30, rate_limit_write_block_bytes=1024)
        with TestClient(app, base_url=BASE) as client:
            self.assertEqual(client.post('/v1/events', headers={**headers('k1'), **JSON}, content=body(3000)).status_code, 202)
            self.assertEqual(app.state.limits.rate.tokens('key:k1'), 27)
            response = client.post('/mcp/', headers={**headers('k1'), **JSON}, content=remember(4100))
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(app.state.limits.rate.tokens('key:k1'), 22)
            self.assertEqual(client.post('/v1/search', headers={**headers('k1'), **JSON}, content=json.dumps({'project_ids': ['a'], 'q': 'x' * 3000})).status_code, 200)
            self.assertEqual(app.state.limits.rate.tokens('key:k1'), 21, 'a read is one token')


class LargeBodyGateTests(Bounded):
    def gated_app(self, wait=0.2, **settings):
        """An application with one slot whose first ingest waits until `release` is set; the others answer at once. Also knows a key that only reads (`r1`) and a session."""
        app, _, store = limited_app(large_body_concurrency=1, **settings)
        app.state.limits.large_bodies.wait = wait
        app.state.auth.authenticate_bearer.side_effect = lambda token: READER if token == 'reader' else bearer(token)
        app.state.auth.authenticate_session.side_effect = session
        entered, release = threading.Event(), threading.Event()
        store.ingest_event.side_effect = blocking(entered, release, lambda: {'status': 'accepted'})
        return app, store, entered, release

    def large_write(self, client, key='k1', size=LARGE):
        return lambda: client.post('/v1/events', headers={**headers(key), **JSON}, content=body(size))

    def test_the_constants_of_the_gate(self):
        # G5, G6, G9 of the review: a change of any of them is a change of the documented contract (integration.md, configuration.md).
        self.assertEqual((limits.LARGE_BODY_BYTES, limits.LARGE_BODY_WAIT, limits.LARGE_BODY_RETRY), (32768, 1.0, 2))
        gate = limits.LargeBodyGate(3)
        self.assertEqual((gate.slots, gate.threshold, gate.wait), (3, 32768, 1.0))
        self.assertEqual(limits.STATE_CHANGING, {'POST', 'PUT', 'PATCH', 'DELETE'})
        self.assertEqual(app_module.READY_CACHE, 1.0)

    def test_only_a_write_that_changes_state_with_a_large_body_takes_a_slot(self):
        gate = limits.LargeBodyGate(1)
        for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            self.assertTrue(gate.applies(method, 'write', LARGE), method)
            self.assertFalse(gate.applies(method, 'write', LARGE - 1), method)
        for method in ('GET', 'HEAD', 'OPTIONS'):
            self.assertFalse(gate.applies(method, 'write', 10 ** 6), method)
        for kind in ('read', 'stream', 'identity', 'exempt'):
            self.assertFalse(gate.applies('POST', kind, 10 ** 6), kind)
        self.assertFalse(limits.LargeBodyGate(0).applies('POST', 'write', 10 ** 9), 'no slots: the gate is off')

    def test_a_large_write_waits_for_a_slot_and_is_then_refused_with_429_while_small_bodies_go_on(self):
        app, _, entered, release = self.gated_app()
        counted = observability.LIMIT_REJECTIONS.labels('write', 'rate_limited')
        before = counted._value.get()
        with TestClient(app, base_url=BASE) as client:
            with running(self.large_write(client), entered, release) as results:
                started = time.monotonic()
                refused = self.large_write(client, 'k2')()
                self.assertEqual(refused.status_code, 429, refused.text)
                self.assertGreaterEqual(time.monotonic() - started, 0.2, 'it waited for the slot')
                self.assertEqual(refused.headers['Retry-After'], str(limits.LARGE_BODY_RETRY))
                self.assertEqual(refused.json()['error']['code'], 'rate_limited')
                self.assertEqual(refused.json()['error']['retry_after'], limits.LARGE_BODY_RETRY)
                self.assertEqual(refused.headers['X-Request-ID'], refused.json()['request_id'])
                self.assertEqual(counted._value.get(), before + 1)
                self.assertEqual(self.large_write(client, 'k2', LARGE - 1)().status_code, 202)
                self.assertEqual(client.get('/v1/projects', headers=headers('k2')).status_code, 200)
            self.assertEqual(results[0].status_code, 202)
            self.assertEqual(self.large_write(client, 'k2')().status_code, 202, 'the slot came back')

    def test_the_gate_holds_the_internal_mcp_too(self):
        app, _, entered, release = self.gated_app()
        with TestClient(app, base_url=BASE) as client:
            with running(self.large_write(client), entered, release):
                refused = client.post('/mcp/', headers={**headers('k2'), **JSON}, content=remember(LARGE))
                self.assertEqual((refused.status_code, refused.json()['error']['code']), (429, 'rate_limited'))
                self.assertEqual(refused.headers['Retry-After'], str(limits.LARGE_BODY_RETRY))

    def test_a_request_without_a_credential_never_waits_for_the_gate(self):
        # J1: the gate was taken before the credential. Now an anonymous large write is refused at once, even with the slot taken and a long wait.
        app, _, entered, release = self.gated_app(wait=WAIT + 5)
        with TestClient(app, base_url=BASE) as client:
            with running(self.large_write(client), entered, release):
                started = time.monotonic()
                for door, call in (('v1', lambda: client.post('/v1/events', headers={'Authorization': 'Bearer unknown', **JSON}, content=body(LARGE))),
                                   ('mcp', lambda: client.post('/mcp/', headers={'Authorization': 'Bearer unknown', 'Accept': 'application/json, text/event-stream', **JSON},
                                                               content=remember(LARGE)))):
                    refused = call()
                    self.assertEqual(refused.status_code, 401, (door, refused.text))
                self.assertLess(time.monotonic() - started, WAIT, 'it did not wait for the slot')

    def test_a_read_a_session_that_only_reads_or_a_health_probe_with_a_large_body_holds_no_slot(self):
        # J1: a read-only key held the only slot with a GET of 40 KiB, and an anonymous `GET /health/ready` with a large body did too. Each of them is held open here while
        # a large write of another key must still be accepted (the gate waits 0.2 s: a slot taken would make it 429).
        big = b'{' + b' ' * (LARGE + 8000) + b'}'
        holders = {
            'GET /v1/projects, a key that only reads': ('list_projects', lambda c: c.request('GET', '/v1/projects', headers={'Authorization': 'Bearer reader', **JSON}, content=big)),
            'GET /v1/projects, a session': ('list_projects', lambda c: c.request('GET', '/v1/projects', headers={'Cookie': 'memory_session=s1', **JSON}, content=big)),
            'POST /v1/search, a read in a POST': ('search', lambda c: c.post('/v1/search', headers={**headers('k1'), **JSON},
                                                                             content=json.dumps({'project_ids': ['a'], 'q': 'x'}) + ' ' * LARGE)),
            'GET /health/ready, no credential': ('ready', lambda c: c.request('GET', '/health/ready', headers=JSON, content=big)),
            'POST /mcp/, a tool that reads': ('list_projects', lambda c: c.post('/mcp/', headers={**headers('k1'), **JSON}, content=json.dumps(CALL) + ' ' * LARGE)),
        }
        for name, (target, call) in holders.items():
            with self.subTest(holder=name):
                app, store, _, _ = self.gated_app()
                store.ingest_event.side_effect = None
                entered, release = threading.Event(), threading.Event()
                if target == 'list_projects':
                    store.list_projects.side_effect = blocking(entered, release, list)
                    probe = patch.object(app_module, 'ready_probe', return_value='ready')
                elif target == 'search':
                    async def search(*args, **kwargs):
                        entered.set()
                        deadline = time.monotonic() + WAIT
                        while not release.is_set() and time.monotonic() < deadline:
                            await asyncio.sleep(0.01)
                        return {'items': [], 'backends': {}, 'partial': False}
                    app.state.retrieval.search = AsyncMock(side_effect=search)
                    probe = patch.object(app_module, 'ready_probe', return_value='ready')
                else:
                    probe = patch.object(app_module, 'ready_probe', side_effect=blocking(entered, release, lambda: 'ready'))
                with probe, TestClient(app, base_url=BASE) as client:
                    with running(lambda: call(client), entered, release) as results:
                        accepted = self.large_write(client, 'k2')()
                        self.assertEqual(accepted.status_code, 202, accepted.text)
                    self.assertEqual(results[0].status_code, 200, results[0].text)

    def test_the_slot_comes_back_when_the_route_fails(self):
        # J3 (G1 of the review): the slot is given back in a `finally`. A write that ends in an error must not keep it, or every large write after it is 429 until a restart.
        for failure, status in ((RuntimeError('store down'), 503), (MemoryError('invalid_capture_mode', 'Automatic capture mode is ambiguous', 422), 422)):
            with self.subTest(failure=type(failure).__name__):
                app, store, _, _ = self.gated_app()
                store.ingest_event.side_effect = [failure, {'status': 'accepted'}]
                with TestClient(app, base_url=BASE, raise_server_exceptions=False) as client:
                    self.assertEqual(self.large_write(client)().status_code, status)
                    self.assertEqual(self.large_write(client, 'k2')().status_code, 202, 'the slot came back after the failure')

    def test_the_internal_mcp_gives_the_slot_back_when_the_transport_fails(self):
        from memory_platform.mcp import AuthenticatedMCP

        async def run():
            app, _, _ = limited_app(large_body_concurrency=1)
            gate = app.state.limits.large_bodies
            gate.wait = 0.2
            transport = AsyncMock(side_effect=RuntimeError('transport failed'))
            middleware = AuthenticatedMCP(transport, app.state.auth, app.state.limits)
            raw, sent = remember(LARGE), []

            async def receive():
                if sent:
                    return {'type': 'http.disconnect'}
                sent.append(1)
                return {'type': 'http.request', 'body': raw, 'more_body': False}
            scope = {'type': 'http', 'method': 'POST', 'path': '/mcp/', 'query_string': b'',
                     'headers': [(b'authorization', b'Bearer key-one'), (b'content-type', b'application/json')]}
            with self.assertRaises(RuntimeError):
                await middleware(scope, receive, AsyncMock())
            transport.assert_awaited_once()
            (await gate.acquire())()  # a slot kept by the failed request would make this wait 0.2 s and raise 429
        asyncio.run(asyncio.wait_for(run(), WAIT))


class UserReadsTests(Bounded):
    """The reads of a user, with all its credentials, that run at once (MEMORY_READS_PER_USER)."""

    def app(self, wait=0.2, **settings):
        """One read at once for each user; `k1` and the session `s1` are of the same one, `k2` of another. The first list of projects waits until `release` is set."""
        app, _, store = limited_app(reads_per_user=1, **settings)
        app.state.limits.reads.wait = wait
        app.state.auth.authenticate_session.side_effect = lambda token: {**session(token), 'id': 'actor-k1'}
        entered, release = threading.Event(), threading.Event()
        store.list_projects.side_effect = blocking(entered, release, list)
        return app, store, entered, release

    def test_a_read_above_the_cap_waits_and_is_then_429_while_the_others_go_on(self):
        app, _, entered, release = self.app()
        counted = observability.LIMIT_REJECTIONS.labels('read', 'rate_limited')
        before = counted._value.get()
        with TestClient(app, base_url=BASE) as client:
            with running(lambda: client.get('/v1/projects', headers=headers('k1')), entered, release) as results:
                for name, call in (('v1', lambda: client.get('/v1/projects', headers={'Cookie': 'memory_session=s1'})),
                                   ('mcp', lambda: client.post('/mcp/', headers={**headers('k1'), **JSON}, json=CALL))):
                    with self.subTest(name):
                        refused = call()
                        self.assertEqual((refused.status_code, refused.json()['error']['code']), (429, 'rate_limited'), refused.text)
                        self.assertEqual(refused.headers['Retry-After'], str(limits.READ_RETRY))
                self.assertEqual(counted._value.get(), before + 2)
                self.assertEqual(client.get('/v1/projects', headers=headers('k2')).status_code, 200, 'another user')
                self.assertEqual(client.post('/v1/events', headers={**headers('k1'), **JSON}, content=body(1000)).status_code, 202, 'a write of the same user')
                self.assertEqual(client.get('/v1/auth/me', headers=headers('k1')).status_code, 200)
            self.assertEqual(results[0].status_code, 200)
            self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 200, 'the slot came back')
        self.assertEqual(app.state.limits.reads._users, {}, 'nothing is kept of a user without reads')

    def test_a_read_that_gets_its_turn_in_time_is_answered(self):
        app, _, entered, release = self.app(wait=WAIT)
        with TestClient(app, base_url=BASE) as client:
            with running(lambda: client.get('/v1/projects', headers=headers('k1')), entered, release):
                threading.Timer(0.3, release.set).start()
                self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 200)

    def test_the_slot_comes_back_when_the_route_fails(self):
        app, store, _, _ = self.app()
        store.list_projects.side_effect = [RuntimeError('store down'), []]
        with TestClient(app, base_url=BASE, raise_server_exceptions=False) as client:
            self.assertEqual([client.get('/v1/projects', headers=headers('k1')).status_code for _ in range(2)], [503, 200])

    def test_the_cap_leaves_a_connection_free_and_zero_switches_it_off(self):
        for pool, asked, slots in ((10, 3, 3), (10, 50, 3), (4, 3, 1), (1, 3, 1), (31, 8, 8), (10, 0, 0)):
            with self.subTest(pool=pool, asked=asked):
                self.assertEqual(process(pool_max=pool, reads_per_user=asked)[0].reads.slots, slots)
        self.assertEqual((limits.READ_WAIT, limits.READ_RETRY, limits.SEARCH_CONNECTIONS), (12.0, 2, 3))
        self.assertGreater(limits.READ_WAIT, Settings('unused').embedding_query_timeout, 'a search keeps its turn while the provider answers')


class HealthUnderLoadTests(Bounded):
    def test_the_health_probes_answer_while_every_thread_of_the_pool_is_busy(self):
        import anyio
        app, _, store = limited_app()
        store.transaction = MagicMock()
        entered, release = threading.Event(), threading.Event()

        @app.get('/probe/shrink', include_in_schema=False)
        async def shrink():
            anyio.to_thread.current_default_thread_limiter().total_tokens = 1
            return {}

        @app.get('/probe/busy', include_in_schema=False)
        def busy():
            entered.set()
            release.wait(WAIT)
            return {}
        with TestClient(app, base_url=BASE) as client:
            client.get('/probe/shrink')
            with running(lambda: client.get('/probe/busy'), entered, release):
                for path in ('/health/live', '/health/ready'):
                    with self.subTest(path=path):
                        answers = []
                        probe = threading.Thread(target=lambda: answers.append(client.get(path).status_code), daemon=True)
                        probe.start()
                        probe.join(3)
                        self.assertEqual(answers, [200], path + ' waited for the pool of the sync routes')

    def test_ready_reads_on_its_own_executor_and_live_answers_while_it_reads(self):
        # J7 (H2, H3 of the review): not the default executor of the loop (the one of `asyncio.to_thread`, which the internal MCP fills) and not the event loop.
        app, _, _ = limited_app()
        entered, release, threads = threading.Event(), threading.Event(), []

        def probe(store):
            threads.append(threading.current_thread().name)
            entered.set()
            release.wait(WAIT)
            return 'ready'
        with patch.object(app_module, 'ready_probe', side_effect=probe), TestClient(app, base_url=BASE) as client:
            with running(lambda: client.get('/health/ready'), entered, release) as results:
                answers = []
                live = threading.Thread(target=lambda: answers.append(client.get('/health/live').status_code), daemon=True)
                live.start()
                live.join(3)
                self.assertEqual(answers, [200], 'live waited for the read of ready')
            self.assertEqual(results[0].status_code, 200)
        self.assertEqual(len(threads), 1)
        self.assertTrue(threads[0].startswith('health'), threads)

    def test_concurrent_ready_requests_share_one_read_and_its_answer_is_kept_for_a_second(self):
        # J6: `/health/ready` is public. However many requests arrive at once, one read runs, and the next ones within READY_CACHE seconds reuse its answer.
        app, _, _ = limited_app()
        clock = Clock()
        app.state.readiness.clock = clock
        entered, release, calls = threading.Event(), threading.Event(), []

        def probe(store):
            calls.append(1)
            entered.set()
            release.wait(WAIT)
            return 'ready'
        with patch.object(app_module, 'ready_probe', side_effect=probe), TestClient(app, base_url=BASE) as client:
            answers = []
            askers = [threading.Thread(target=lambda: answers.append(client.get('/health/ready').status_code), daemon=True) for _ in range(20)]
            try:
                for asker in askers:
                    asker.start()
                self.assertTrue(entered.wait(WAIT))
                time.sleep(0.2)  # the other requests arrive while the read is running
            finally:
                release.set()
                for asker in askers:
                    asker.join(WAIT)
            self.assertEqual(answers, [200] * 20)
            self.assertEqual(len(calls), 1, 'one read for every request at once')
            clock.now += app_module.READY_CACHE - 0.01
            self.assertEqual(client.get('/health/ready').status_code, 200)
            self.assertEqual(len(calls), 1, 'the answer is kept for READY_CACHE seconds')
            clock.now += 0.02
            self.assertEqual(client.get('/health/ready').status_code, 200)
            self.assertEqual(len(calls), 2, 'and read again after them')

    def test_a_failed_read_is_shared_too_and_logged_by_each_request(self):
        app, _, _ = limited_app()
        clock = Clock()
        app.state.readiness.clock = clock
        with patch.object(app_module, 'ready_probe', side_effect=RuntimeError('database down')) as probe, TestClient(app, base_url=BASE) as client:
            for _ in range(2):
                down = client.get('/health/ready')
                self.assertEqual((down.status_code, down.json()['error']['code']), (503, 'not_ready'))
                self.assertNotIn('database down', down.text)
            self.assertEqual(probe.call_count, 1)
            clock.now += app_module.READY_CACHE
            probe.side_effect, probe.return_value = None, 'ready'
            self.assertEqual(client.get('/health/ready').status_code, 200)

    def test_a_caller_that_goes_away_does_not_cancel_the_read_the_others_wait_for(self):
        # B6 of the closing review (S04): the read is shared, so a caller cancelled while it runs (a client that hangs up) must not cancel it for the callers still waiting.
        entered, release, calls = threading.Event(), threading.Event(), []

        def probe():
            calls.append(1)
            entered.set()
            release.wait(WAIT)
            return 'ready'

        async def scenario(shared):
            first, second = asyncio.ensure_future(shared()), asyncio.ensure_future(shared())
            await asyncio.wait_for(asyncio.to_thread(entered.wait, WAIT), WAIT)
            first.cancel()
            await asyncio.sleep(0)
            release.set()
            return await asyncio.wait_for(second, WAIT), first.cancelled()
        with ThreadPoolExecutor(1) as executor:
            try:
                self.assertEqual(asyncio.run(scenario(app_module.SharedProbe(probe, executor, clock=Clock()))), ('ready', True))
            finally:
                release.set()
        self.assertEqual(len(calls), 1)

    def test_another_event_loop_reads_again_instead_of_reusing_the_answer_of_the_first(self):
        # B6 of the closing review (S05): the read and its answer belong to the loop that made them (a test client runs one loop per client); a new loop starts afresh.
        calls = []
        with ThreadPoolExecutor(1) as executor:
            shared = app_module.SharedProbe(lambda: calls.append(1) or 'ready', executor, clock=Clock())
            self.assertEqual(asyncio.run(shared()), 'ready')
            self.assertEqual(asyncio.run(shared()), 'ready')
        self.assertEqual(len(calls), 2, 'the answer of the first loop was reused by the second')


class QuotaRefundTests(unittest.TestCase):
    def test_a_refund_gives_back_one_write_of_the_day_it_was_charged(self):
        today = date(2026, 12, 14)
        quota = limits.QuotaCounter(3, 32, wall=lambda: datetime(2026, 12, 14, 12, tzinfo=timezone.utc))
        charged = quota.charge('k1')
        self.assertEqual(charged, ('k1', today))
        quota.charge('k1')
        quota.refund(*charged)
        self.assertEqual(quota.used('k1'), 1)
        quota.refund('k1', today - timedelta(days=1))
        self.assertEqual(quota.used('k1'), 1, 'a write of another day is not given back')
        quota.refund('k1', today), quota.refund('k1', today)
        self.assertEqual(quota.used('k1'), 0, 'never below zero')
        quota.refund('nobody', today)
        self.assertIsNone(quota.used('nobody'))

    def test_a_refund_after_the_save_lowers_the_saved_mark_so_the_next_write_is_saved_again(self):
        saves = []
        quota = limits.QuotaCounter(5, 1, save=lambda *values: saves.append(values), wall=lambda: datetime(2026, 12, 14, 12, tzinfo=timezone.utc))
        quota.refund(*quota.charge('k1'))  # saved at once (a batch of 1), then given back in memory
        self.assertEqual(quota.used('k1'), 0)
        quota.charge('k1')
        self.assertEqual(saves, [('k1', date(2026, 12, 14), 1)] * 2, 'the next write is a new one to save')

    def test_a_family_with_nothing_left_to_save_after_a_refund_can_be_evicted(self):
        # F11 of the review: a refund that leaves nothing to save moves the family out of the ones with writes to save, so a full table makes room for a new family.
        quota = limits.QuotaCounter(5, 32, wall=lambda: datetime(2026, 12, 14, 12, tzinfo=timezone.utc), max_entries=1)
        quota.refund(*quota.charge('k1'))
        self.assertEqual(quota.charge('k2'), ('k2', date(2026, 12, 14)), 'k1 had nothing to save and made room')
        self.assertIsNone(quota.used('k1'))

    def test_the_codes_the_redaction_refuses_with(self):
        # F6, F7, F13 of the review: each code, by name (integration.md and operations-troubleshooting.md list them).
        self.assertEqual(limits.REDACTION_REFUSALS, {'sensitive_source_requires_review', 'capture_tree_too_large', 'invalid_private_block', 'invalid_private_key_block',
                                                     'invalid_secret_assignment', 'invalid_capture_text', 'redaction_budget_exceeded'})
        for code in sorted(limits.REDACTION_REFUSALS):
            with self.subTest(code=code):
                limit, _ = process(write_quota_per_day=5)
                limit.refund(limit.admit(ACTOR, 'write'), MemoryError(code, 'refused', 422))
                self.assertEqual(limit.quota.used('k1'), 0)

    def test_only_a_refusal_of_the_redaction_is_given_back(self):
        limit, _ = process(write_quota_per_day=5)
        charged = limit.admit(ACTOR, 'write')
        for refusal in ('invalid_capture_mode', MemoryError('invalid_agent_input', 'Work numbers must be finite and bounded', 422),
                        MemoryError('quota_exceeded', 'Daily write quota exceeded', 429), MemoryError('conflict', 'Conflicting event or version', 409)):
            limit.refund(charged, refusal)
            self.assertEqual(limit.quota.used('k1'), 1, refusal)
        limit.refund(charged, 'sensitive_source_requires_review')
        self.assertEqual(limit.quota.used('k1'), 0)
        self.assertIsNone(limit.admit({'id': 'u', 'credential_type': 'session', 'session_id': 's'}, 'write'), 'a session has no quota')

    def test_a_write_that_charged_nothing_gives_nothing_back(self):
        # B7 of the closing review (S20): a session (or a write without a quota) is admitted with `None`; its refusal by the redaction must not fail with a 500.
        limit, _ = process(write_quota_per_day=5)
        limit.admit(ACTOR, 'write')
        for charged in (None, False, ()):
            with self.subTest(charged=charged):
                limit.refund(charged, 'sensitive_source_requires_review')
                limit.refund(charged, MemoryError('invalid_private_block', 'Private blocks must use balanced private tags', 422))
                self.assertEqual(limit.quota.used('k1'), 1)

    def test_invalid_agent_input_is_given_back_only_when_the_redaction_raised_it(self):
        # J5: the same public code answers a secret in `work-state`/`team-work`/a corpus and a bound or a shape. Only the first carries the mark of the redaction.
        secret = 'pass' + 'word=' + 'v' * 12
        for call, marked in ((lambda: agent_store.text(secret, 'name'), True), (lambda: agent_store.fields({'api_' + 'token': 'Zx9' + 'q' * 20}), True),
                             (lambda: agent_store.text('x' * 300, 'name'), False), (lambda: agent_store.fields({'n': float('inf')}), False)):
            with self.assertRaises(MemoryError) as raised:
                call()
            self.assertEqual((raised.exception.code, raised.exception.status_code), ('invalid_agent_input', 422))
            self.assertEqual(limits.redaction_refusal(raised.exception), marked, raised.exception.message)
            limit, _ = process(write_quota_per_day=5)
            limit.refund(limit.admit(ACTOR, 'write'), raised.exception)
            self.assertEqual(limit.quota.used('k1'), 0 if marked else 1, raised.exception.message)

    def test_the_refund_of_an_mcp_request_is_kept_for_a_refusal_of_the_redaction(self):
        # A tool error that is not of the redaction leaves the refund of the request for a later refusal of the redaction, which gives the write back once.
        from memory_platform.mcp import Refund
        limit, _ = process(write_quota_per_day=5)
        refund = Refund(limit, limit.admit(ACTOR, 'write'))
        refund(MemoryError('conflict', 'Conflicting event or version', 409))
        self.assertEqual(limit.quota.used('k1'), 1)
        limit.admit(ACTOR, 'write')
        refund(MemoryError('invalid_private_block', 'Private blocks must use balanced private tags', 422))
        refund(MemoryError('invalid_private_block', 'Private blocks must use balanced private tags', 422))
        self.assertEqual(limit.quota.used('k1'), 1, 'one write given back, once')

    def test_a_nul_the_database_refuses_is_given_back_and_no_other_data_error_is(self):
        from psycopg import DataError
        from memory_platform.errors import refused_text
        limit, _ = process(write_quota_per_day=5)
        limit.refund(limit.admit(ACTOR, 'write'), refused_text(DataError('PostgreSQL text fields cannot contain NUL (0x00) bytes')))
        self.assertEqual(limit.quota.used('k1'), 0)
        self.assertIsNone(refused_text(DataError('value out of range')))
        self.assertIsNone(refused_text(RuntimeError('NUL (0x00)')))

    def test_invalid_capture_text_comes_from_the_redaction_only(self):
        # Why `invalid_capture_text` is in REDACTION_REFUSALS: privacy.py, the redaction, is the only module that raises it.
        root = Path(limits.__file__).resolve().parent
        raisers = sorted(str(path.relative_to(root)) for path in root.rglob('*.py') if 'tests' not in path.parts
                         and re.search(r"""MemoryError\(\s*['"]invalid_capture_text['"]""", path.read_text(encoding='utf-8')))
        self.assertEqual(raisers, ['privacy.py'])

    def test_a_write_the_redaction_refuses_spends_no_quota_at_v1_nor_at_the_internal_mcp(self):
        marked = MemoryError('invalid_agent_input', 'field value requires privacy review', 422)
        marked.redaction = True
        refusals = [MemoryError(code, 'refused', 422) for code in sorted(limits.REDACTION_REFUSALS)] + [marked]
        for door in ('v1', 'mcp'):
            with self.subTest(door=door):
                app, _, store = limited_app(write_quota_per_day=2)
                with TestClient(app, base_url=BASE) as client:
                    def write():
                        if door == 'v1':
                            return client.post('/v1/events', headers=headers('k1'), json=EVENT)
                        return client.post('/mcp/', headers=headers('k1'), json=REMEMBER)
                    for refusal in refusals:
                        store.ingest_event.side_effect = refusal
                        response = write()
                        self.assertNotEqual(response.status_code, 429, response.text)
                        self.assertEqual(app.state.limits.quota.used('k1'), 0, refusal.code)
                    store.ingest_event.side_effect = MemoryError('invalid_agent_input', 'Work numbers must be finite and bounded', 422)
                    write()
                    store.ingest_event.side_effect = MemoryError('invalid_capture_mode', 'Automatic capture mode is ambiguous', 422)
                    write()
                    self.assertEqual(app.state.limits.quota.used('k1'), 2, 'any other refusal keeps its write')
                    refused = write()
                    self.assertEqual((refused.status_code, refused.json()['error']['code']), (429, 'quota_exceeded'))


if __name__ == '__main__':
    unittest.main()
