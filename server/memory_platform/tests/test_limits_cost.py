"""Fix1 of T-68: the limits count the cost of a request, not only the request (H1), and a write the redaction refuses gives its write back to the quota (H12).

- A write takes one token of the bucket plus one per whole MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES of its body, never more than the burst.
- At most MEMORY_LARGE_BODY_CONCURRENCY requests with a large body run at once; one more waits on the event loop and is then 429 `rate_limited` with `Retry-After`.
- `/health/live` and `/health/ready` never wait for a thread of the pool of the sync routes.
- The quota written by a write that the redaction refused (`limits.REDACTION_REFUSALS`) is given back, at `/v1` and at the internal MCP."""
import json
import threading
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from memory_platform import limits, observability
from memory_platform.config import Settings
from memory_platform.errors import MemoryError
from memory_platform.tests.test_limits import BASE, EVENT, REMEMBER, Clock, headers, limited_app

ACTOR = {'id': 'actor-k1', 'credential_type': 'bearer', 'key_id': 'k1'}
JSON = {'Content-Type': 'application/json'}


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


class LargeBodyGateTests(unittest.TestCase):
    def blocked_app(self, **settings):
        """An application whose first ingest waits until `release` is set; the others answer at once."""
        app, _, store = limited_app(large_body_concurrency=1, **settings)
        app.state.limits.large_bodies.wait = 0.2
        entered, release, calls = threading.Event(), threading.Event(), []

        def ingest(actor, event):
            calls.append(1)
            if len(calls) == 1:
                entered.set()
                release.wait(10)
            return {'status': 'accepted'}
        store.ingest_event.side_effect = ingest
        return app, entered, release

    def hold(self, client, entered, release):
        results = []
        thread = threading.Thread(target=lambda: results.append(client.post('/v1/events', headers={**headers('k1'), **JSON}, content=body(limits.LARGE_BODY_BYTES))))
        thread.start()
        self.addCleanup(thread.join, 10)
        self.addCleanup(release.set)
        self.assertTrue(entered.wait(5))
        return thread, results

    def test_a_large_body_waits_for_a_slot_and_is_then_refused_with_429_while_small_bodies_go_on(self):
        app, entered, release = self.blocked_app()
        counted = observability.LIMIT_REJECTIONS.labels('write', 'rate_limited')
        before = counted._value.get()
        with TestClient(app, base_url=BASE) as client:
            thread, results = self.hold(client, entered, release)
            started = time.monotonic()
            refused = client.post('/v1/events', headers={**headers('k2'), **JSON}, content=body(limits.LARGE_BODY_BYTES))
            self.assertEqual(refused.status_code, 429, refused.text)
            self.assertGreaterEqual(time.monotonic() - started, 0.2, 'it waited for the slot')
            self.assertEqual(refused.headers['Retry-After'], str(limits.LARGE_BODY_RETRY))
            self.assertEqual(refused.json()['error']['code'], 'rate_limited')
            self.assertEqual(refused.json()['error']['retry_after'], limits.LARGE_BODY_RETRY)
            self.assertEqual(refused.headers['X-Request-ID'], refused.json()['request_id'])
            self.assertEqual(counted._value.get(), before + 1)
            self.assertEqual(client.post('/v1/events', headers={**headers('k2'), **JSON}, content=body(limits.LARGE_BODY_BYTES - 1)).status_code, 202)
            self.assertEqual(client.get('/v1/projects', headers=headers('k2')).status_code, 200)
            release.set()
            thread.join(10)
            self.assertEqual(results[0].status_code, 202)
            self.assertEqual(client.post('/v1/events', headers={**headers('k2'), **JSON}, content=body(limits.LARGE_BODY_BYTES)).status_code, 202, 'the slot came back')

    def test_the_gate_holds_the_internal_mcp_too(self):
        app, entered, release = self.blocked_app()
        with TestClient(app, base_url=BASE) as client:
            self.hold(client, entered, release)
            refused = client.post('/mcp/', headers={**headers('k2'), **JSON}, content=remember(limits.LARGE_BODY_BYTES))
            self.assertEqual((refused.status_code, refused.json()['error']['code']), (429, 'rate_limited'))

    def test_without_slots_the_gate_is_off(self):
        self.assertFalse(limits.LargeBodyGate(0).applies(10 ** 9))
        self.assertTrue(limits.LargeBodyGate(1).applies(limits.LARGE_BODY_BYTES))
        self.assertFalse(limits.LargeBodyGate(1).applies(limits.LARGE_BODY_BYTES - 1))


class HealthUnderLoadTests(unittest.TestCase):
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
            release.wait(10)
            return {}
        with TestClient(app, base_url=BASE) as client:
            client.get('/probe/shrink')
            holder = threading.Thread(target=client.get, args=('/probe/busy',))
            holder.start()
            self.addCleanup(holder.join, 10)
            self.addCleanup(release.set)
            self.assertTrue(entered.wait(5))
            for path in ('/health/live', '/health/ready'):
                with self.subTest(path=path):
                    answers = []
                    probe = threading.Thread(target=lambda: answers.append(client.get(path).status_code))
                    probe.start()
                    probe.join(3)
                    self.assertEqual(answers, [200], path + ' waited for the pool of the sync routes')
            release.set()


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

    def test_only_a_refusal_of_the_redaction_is_given_back(self):
        limit, _ = process(write_quota_per_day=5)
        charged = limit.admit(ACTOR, 'write')
        limit.refund(charged, 'invalid_capture_mode')
        self.assertEqual(limit.quota.used('k1'), 1)
        limit.refund(charged, 'sensitive_source_requires_review')
        self.assertEqual(limit.quota.used('k1'), 0)
        self.assertIsNone(limit.admit({'id': 'u', 'credential_type': 'session', 'session_id': 's'}, 'write'), 'a session has no quota')

    def test_a_write_the_redaction_refuses_spends_no_quota_at_v1_nor_at_the_internal_mcp(self):
        for door in ('v1', 'mcp'):
            with self.subTest(door=door):
                app, _, store = limited_app(write_quota_per_day=2)
                with TestClient(app, base_url=BASE) as client:
                    def write():
                        if door == 'v1':
                            return client.post('/v1/events', headers=headers('k1'), json=EVENT)
                        return client.post('/mcp/', headers=headers('k1'), json=REMEMBER)
                    store.ingest_event.side_effect = MemoryError('sensitive_source_requires_review', 'Sensitive capture metadata requires privacy review', 422)
                    for _ in range(4):
                        response = write()
                        self.assertNotEqual(response.status_code, 429, response.text)
                    self.assertEqual(app.state.limits.quota.used('k1'), 0)
                    store.ingest_event.side_effect = MemoryError('invalid_capture_mode', 'Automatic capture mode is ambiguous', 422)
                    write(), write()
                    self.assertEqual(app.state.limits.quota.used('k1'), 2, 'any other refusal keeps its write')
                    refused = write()
                    self.assertEqual((refused.status_code, refused.json()['error']['code']), (429, 'quota_exceeded'))


if __name__ == '__main__':
    unittest.main()
