"""CA-20: replay client captures through kairos-mcp and isolated PostgreSQL."""
from datetime import datetime, timedelta, timezone
import unittest

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import limits
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.tests.chain_harness import ChainClient, RecordingTransport
from memory_platform.tests.capture_fixtures import call, rpc, synthetic_capture
from memory_platform.tests.limit_messages import MESSAGES, limit_message
from memory_platform.tests.test_store import create_core, event

NOON = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)


class LimitMessageTests(unittest.TestCase):
    def test_limit_body_header_and_message_match_the_shared_fixture(self):
        self.assertEqual(set(MESSAGES), set(limits.LIMIT_REASONS) - {'login_busy'})
        for code in MESSAGES:
            with self.subTest(code=code):
                error = limits.too_many(code, 16.25)
                self.assertEqual((error.status_code, error.code, error.retry_after), (429, code, 17))
                self.assertEqual(error.message.encode('utf-8'), limit_message(code, 17).encode('utf-8'))


class ChainLimitTests(unittest.TestCase):
    def run_scenario(self, code, seconds, **settings):
        store, admin, project = create_core()
        token = store.create_key(admin, {'name': 'Synthetic limit chain', 'project_ids': [project], 'scopes': ['read', 'write']})['token']
        app = create_app(Settings(store.dsn, **settings), store=store)
        elapsed = 0
        app.state.limits.rate.clock = lambda: elapsed / 1000
        app.state.limits.quota.clock = lambda: elapsed / 1000
        app.state.limits.quota.wall = lambda: NOON + timedelta(milliseconds=elapsed)
        rejected = []

        class LimitTransport(RecordingTransport):
            async def handle_async_request(self, request):
                response = await super().handle_async_request(request)
                if response.status_code == 429:
                    await response.aread()
                    rejected.append((request.method, request.url.path, response.headers['Retry-After'], response.json()['error']))
                return response

        transport = LimitTransport(app)
        capture = synthetic_capture(project, '{"status":"completed","tool":"bash"}')
        status_args = {'event_id': capture['event_id'], 'project_id': project}
        with ChainClient(app, transport=transport) as api:
            if code == 'quota_exceeded':
                seeded = api.post('/v1/events', headers={'Authorization': 'Bearer ' + token}, json=event(project, generate=False))
                self.assertEqual(seeded.status_code, 202, seeded.text)
            # Admission checks policy and absence. Delivery checks policy again, exhausting the three-token burst.
            self.assertTrue(call(api, token, 'capture_policy', project_id=project)['capture_allowed'])
            self.assertFalse(call(api, token, 'event_status', **status_args)['found'])
            self.assertTrue(call(api, token, 'capture_policy', project_id=project)['capture_allowed'])
            refusal = rpc(api, token, 'tools/call', {'name': 'remember', 'arguments': {'event': capture}})
            self.assertTrue(refusal['isError'])
            self.assertIn(limit_message(code, seconds), refusal['content'][0]['text'])
            # After Retry-After, allow two more tokens for policy and reconciliation.
            elapsed += seconds * 1000 + (2000 if code == 'rate_limited' else 0)
            self.assertTrue(call(api, token, 'capture_policy', project_id=project)['capture_allowed'])
            self.assertFalse(call(api, token, 'event_status', **status_args)['found'])
            receipt = call(api, token, 'remember', event=capture)
            self.assertEqual(receipt['event_id'], capture['event_id'])
        self.assertEqual(rejected, [('POST', '/v1/events', str(seconds),
                                     {'code': code, 'message': limit_message(code, seconds), 'retry_after': seconds})])
        self.assertEqual([(method, status) for method, path, status in transport.requests if path == '/v1/events'],
                         [('POST', 429), ('POST', 202)])
        with store.transaction() as conn:
            count = conn.execute("SELECT count(*) AS n FROM memory.events WHERE project_id=%s AND body->>'agent_id'='codex'",
                                 (project,)).fetchone()['n']
        self.assertEqual(count, 1)
        self.assertEqual(store.get_event_receipt(admin, receipt['event_id'])['status'], 'accepted')

    def test_quota_retry_at_utc_midnight_delivers_once(self):
        self.run_scenario('quota_exceeded', 43200, write_quota_per_day=1)

    def test_rate_limit_retry_when_tokens_are_available(self):
        self.run_scenario('rate_limited', 1, rate_limit_per_minute=60, rate_limit_burst=3)
