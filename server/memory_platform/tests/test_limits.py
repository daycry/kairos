"""Limits of the service in milestone B (DC-2, DC-3; CA-17): the closed table `operation -> class` and the bucket per credential.

T-54: every operation of the application (`/v1`, `/health/*`, `/metrics`) and every tool of the internal MCP has a class in `limits.py`, and the table names nothing that is gone.
The class is never derived from the HTTP method (`POST /v1/search` and `POST /v1/context` read)."""
import asyncio
import json
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from memory_platform import limits
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.errors import MemoryError, Unauthorized
from memory_platform.tests.limit_messages import limit_message


def application(**settings):
    # A store (a Mock) so that the agent, extended and corpus-answer tools of the internal MCP are registered too.
    return create_app(Settings('unused', **settings), Mock(), Mock(), Mock())


def operations(app):
    return {route.operation_id for route in app.routes if isinstance(route, APIRoute)}


def tools(app):
    return {tool.name for tool in asyncio.run(app.state.mcp.list_tools())}


class RouteClassTableTests(unittest.TestCase):
    """The walk of `RouteTableTests` (test_auth_cache.py), for the classes of the limits."""

    def test_every_operation_of_the_application_has_a_class_and_the_table_names_no_stale_one(self):
        seen = set()
        for mode in ('internal', 'admin'):
            app = application(metrics_mode=mode)
            routes = [route for route in app.routes if isinstance(route, APIRoute)]
            self.assertGreaterEqual(len(routes), 65)
            for route in routes:
                with self.subTest(mode=mode, route=route.path):
                    self.assertIsNotNone(route.operation_id, 'a route without operation_id cannot be classified: give it one')
                    self.assertIn(route.operation_id, limits.ROUTE_CLASSES, 'route %s %s has no class in limits.ROUTE_CLASSES' % (sorted(route.methods), route.path))
            seen |= operations(app)
        self.assertEqual(sorted(set(limits.ROUTE_CLASSES) - seen), [], 'limits.ROUTE_CLASSES names operations the application no longer has')

    def test_every_tool_of_the_internal_mcp_has_a_class_and_the_table_names_no_stale_one(self):
        found = tools(application())
        self.assertGreaterEqual(len(found), 30)
        self.assertEqual(sorted(found - set(limits.MCP_TOOL_CLASSES)), [], 'tools of the internal MCP without a class in limits.MCP_TOOL_CLASSES')
        self.assertEqual(sorted(set(limits.MCP_TOOL_CLASSES) - found), [], 'limits.MCP_TOOL_CLASSES names tools the internal MCP no longer has')

    def test_a_new_route_or_tool_without_a_class_is_reported(self):
        app = application()
        app.add_api_route('/v1/unclassified', lambda: {}, methods=['GET'], operation_id='memory_unclassified')
        self.assertEqual(limits.unclassified(operations(app), tools(app)), (['memory_unclassified'], []))
        self.assertEqual(limits.unclassified(operations(app) - {'memory_unclassified', 'memory_search'}, tools(app) - {'remember'}), ([], ['memory_search', 'remember']))
        self.assertEqual(limits.unclassified(operations(application()), tools(app)), ([], []))

    def test_only_the_five_classes_exist(self):
        self.assertEqual(set(limits.CLASSES), {'exempt', 'identity', 'read', 'write', 'stream'})
        self.assertLessEqual(set(limits.ROUTE_CLASSES.values()) | set(limits.MCP_TOOL_CLASSES.values()), set(limits.CLASSES))

    def test_the_classes_of_design_dc3(self):
        classes = limits.ROUTE_CLASSES
        self.assertEqual(classes['memory_identity'], 'identity')
        for operation in ('memory_liveness', 'memory_readiness', 'memory_metrics', 'memory_login', 'memory_logout'):
            self.assertEqual(classes[operation], 'exempt', operation)
        self.assertEqual([op for op, kind in classes.items() if kind == 'exempt'], ['memory_liveness', 'memory_readiness', 'memory_metrics', 'memory_login', 'memory_logout', 'oauth_register', 'oauth_authorize', 'oauth_token', 'oauth_revoke', 'oauth_device_authorization',
                                                                                         'memory_google_start', 'memory_google_callback',
                                                                                         'oauth_protected_resource', 'oauth_protected_resource_mcp', 'oauth_authorization_server'])
        self.assertEqual([op for op, kind in classes.items() if kind == 'identity'], ['memory_identity'])
        self.assertEqual([op for op, kind in classes.items() if kind == 'stream'], ['memory_activity'])
        # Not by method: two POST that read, and a DELETE and a POST that write.
        for operation in ('memory_search', 'memory_context', 'memory_details', 'memory_timeline', 'memory_graph', 'kairos_get_observations', 'kairos_query_corpus'):
            self.assertEqual(classes[operation], 'read', operation)
        for operation in ('memory_ingest_event', 'memory_publish_document', 'memory_delete_document', 'kairos_work_state_write', 'kairos_team_work_write',
                          'kairos_observation_add', 'kairos_observation_event', 'kairos_build_corpus', 'kairos_rebuild_corpus'):
            self.assertEqual(classes[operation], 'write', operation)

    def test_the_tools_that_write_are_the_ones_whose_route_writes(self):
        # A tool and the route that does the same thing have the same class: the MCP is not a cheaper door to the same work.
        pairs = {'remember': 'memory_ingest_event', 'publish_document': 'memory_publish_document', 'revoke_document': 'memory_delete_document', 'search': 'memory_search',
                 'context': 'memory_context', 'details': 'memory_details', 'timeline': 'memory_timeline', 'projects': 'memory_projects', 'capture_policy': 'kairos_capture_policy',
                 'work_state_write': 'kairos_work_state_write', 'work_state_read': 'kairos_work_state_read', 'team_work_write': 'kairos_team_work_write',
                 'observation_add': 'kairos_observation_add', 'observation_record_event': 'kairos_observation_event', 'build_corpus': 'kairos_build_corpus',
                 'rebuild_corpus': 'kairos_rebuild_corpus', 'prime_corpus': 'kairos_prime_corpus', 'query_corpus': 'kairos_query_corpus', 'corpus_answer': 'kairos_corpus_answer',
                 'corpus_answer_status': 'kairos_corpus_answer_status', 'get_tool_uses': 'kairos_tool_uses', 'document_manifest': 'memory_document_manifest'}
        for tool, operation in pairs.items():
            self.assertEqual(limits.MCP_TOOL_CLASSES[tool], limits.ROUTE_CLASSES[operation], tool)
        self.assertNotIn('exempt', limits.MCP_TOOL_CLASSES.values())
        artifact = Path(__file__).resolve().parents[3] / 'docs/contracts/mcp-write-tools.json'
        self.assertEqual(json.loads(artifact.read_text(encoding='utf-8')),
                         sorted(tool for tool, kind in limits.MCP_TOOL_CLASSES.items() if kind == 'write'),
                         'Regenerate the client write list with scripts/export-contracts.py')


class OpenAPILimitTests(unittest.TestCase):
    """The 429 of the limits is published (additively) in the OpenAPI of every operation that is not exempt, with `Retry-After` and the error envelope."""

    def test_every_operation_that_is_not_exempt_documents_its_429(self):
        from memory_platform import app as app_module
        document = application().openapi()
        seen = 0
        for path, methods in document['paths'].items():
            for method, operation in methods.items():
                kind = limits.ROUTE_CLASSES[operation['operationId']]
                responses = operation['responses']
                with self.subTest(path=path, method=method):
                    if kind == 'exempt':
                        self.assertEqual('429' in responses, operation['operationId'] in ('memory_login', 'memory_google_start'))  # the login with Google has its own 429 (the block by IP); the one with a password only keeps it documented (DC-09)
                        continue
                    seen += 1
                    refused = responses['429']
                    self.assertEqual(refused['headers']['Retry-After']['schema'], {'type': 'integer', 'minimum': 1})
                    self.assertEqual(refused['content']['application/json']['schema']['$ref'], '#/components/schemas/Error')
                    if operation['operationId'] == 'memory_change_password':
                        self.assertIn('rate_limited', refused['description'])  # the one it had, still documented (DC-09)
                        continue
                    for code in limits.CLASS_CODES[kind]:
                        self.assertIn(code, refused['description'])
                    self.assertEqual('quota_exceeded' in refused['description'], kind == 'write')
                    self.assertEqual('too_many_streams' in refused['description'], kind == 'stream')
        self.assertGreaterEqual(seen, 60)
        self.assertNotIn(429, app_module.ACCESS_ERRORS)  # the shared dictionaries of the declared responses are not touched
        self.assertNotIn(429, app_module.USER_SESSIONS_ERRORS)


class Clock:
    """A clock the test moves by hand (R-10)."""

    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def rejected(test, call):
    with test.assertRaises(MemoryError) as raised:
        call()
    return raised.exception


class RateBucketTests(unittest.TestCase):
    """T-55 (CA-17): the bucket of tokens per credential, in memory, with the clock injected."""

    def limiter(self, per_minute=160, burst=60, identity=(12, 12), **options):
        self.clock = Clock()
        return limits.RateLimiter(per_minute, burst, *identity, clock=self.clock, **options)

    def test_work_override_cannot_disable_identity(self):
        rate = self.limiter(identity=(12, 1))
        override = {'rate_per_minute': 0}
        rate.charge('k', 'work', override)
        rate.charge('k', 'identity', override)
        self.assertEqual(rejected(self, lambda: rate.charge('k', 'identity', override)).code, 'rate_limited')

    def test_existing_bucket_uses_the_updated_override(self):
        rate = self.limiter(per_minute=1, burst=1)
        rate.charge('k')
        self.clock.now += 1
        rate.charge('k', overrides={'rate_per_minute': 60, 'rate_burst': 2})
        self.assertEqual(rate.tokens('k'), 0)

    def test_at_capacity_a_refilled_bucket_goes_before_an_older_active_one(self):
        rate = self.limiter(per_minute=1, burst=1, max_entries=2)
        rate.charge('active')
        rate.charge('ready', overrides={'rate_per_minute': 60})
        self.clock.now += 1
        rate.charge('new')
        self.assertEqual(rate.tokens('active'), 0)
        self.assertIsNone(rate.tokens('ready'))

    def test_sweep_keeps_and_reindexes_a_future_deadline_in_the_changed_group(self):
        rate = self.limiter(per_minute=40, burst=1, max_entries=2)
        self.clock.now = 0
        rate.charge('active')  # full at 1.5 s
        rate.charge('ready', overrides={'rate_per_minute': 60})  # full at 1 s
        self.clock.now = 1.25
        rate.charge('new')  # sweep at capacity: 1.25 and 1.5 s share the changed bit group
        self.assertIsNone(rate.tokens('ready'))
        error = rejected(self, lambda: rate.charge('active'))
        self.assertEqual((error.code, error.retry_after), ('rate_limited', 1))
        self.clock.now = 1.375
        rate.charge('next')  # sweep again before the active bucket is full
        self.assertEqual(rate.tokens('active'), 0)
        self.clock.now = 1.5
        rate.charge('active')
        self.assertEqual(rate.tokens('active'), 0)

    def test_at_capacity_eviction_does_not_inspect_each_live_bucket(self):
        rate = self.limiter(per_minute=1, burst=1, max_entries=100)
        for i in range(100):
            rate.charge(str(i))
        with patch.object(rate, '_level', wraps=rate._level) as level:
            rate.charge('new')
        self.assertLess(level.call_count, 10)

    def test_a_credential_spends_its_burst_and_then_gets_429_while_another_one_goes_on(self):
        rate = self.limiter()
        for _ in range(60):
            rate.charge('key:k1')
        error = rejected(self, lambda: rate.charge('key:k1'))
        self.assertEqual((error.status_code, error.code, error.retry_after), (429, 'rate_limited', 1))
        self.assertEqual(error.message, limit_message('rate_limited', 1))
        for _ in range(60):
            rate.charge('key:k2')  # same instant, other credential: its own bucket

    def test_the_bucket_refills_at_its_rate_and_never_above_its_burst(self):
        rate = self.limiter(per_minute=6, burst=2)
        rate.charge('key:k1'), rate.charge('key:k1')
        error = rejected(self, lambda: rate.charge('key:k1'))
        self.assertEqual(error.retry_after, 10)  # one token every 10 s
        self.clock.now += 9.5
        self.assertEqual(rejected(self, lambda: rate.charge('key:k1')).retry_after, 1)  # 0.5 s, rounded up to a whole second
        self.clock.now += 0.5
        rate.charge('key:k1')
        self.clock.now += 3600  # an hour idle: back to the burst, not to 360 tokens
        rate.charge('key:k1'), rate.charge('key:k1')
        rejected(self, lambda: rate.charge('key:k1'))
        rate = self.limiter(per_minute=600, burst=2)
        rate.charge('key:k1'), rate.charge('key:k1')
        self.clock.now += 30  # within a sweep: 300 tokens of refill, still a burst of 2
        rate.charge('key:k1'), rate.charge('key:k1')
        rejected(self, lambda: rate.charge('key:k1'))

    def test_retry_after_is_a_whole_number_of_seconds_rounded_up(self):
        rate = self.limiter(per_minute=7, burst=1)
        rate.charge('key:k1')
        self.assertEqual(rejected(self, lambda: rate.charge('key:k1')).retry_after, 9)  # 60/7 = 8.57 s
        rate = self.limiter(per_minute=1, burst=1)
        rate.charge('key:k1')
        self.clock.now += 0.25
        self.assertEqual(rejected(self, lambda: rate.charge('key:k1')).retry_after, 60)  # 59.75 s

    def test_the_identity_bucket_is_apart_from_the_bucket_of_the_work(self):
        rate = self.limiter(per_minute=60, burst=3, identity=(12, 2))
        rate.charge('key:k1', 'identity'), rate.charge('key:k1', 'identity')
        self.assertEqual(rejected(self, lambda: rate.charge('key:k1', 'identity')).code, 'rate_limited')
        for _ in range(3):
            rate.charge('key:k1')  # the work of the key is untouched by its identity checks
        rejected(self, lambda: rate.charge('key:k1'))
        self.clock.now += 5
        rate.charge('key:k1', 'identity')  # and the other way round

    def test_zero_switches_a_bucket_off_and_keeps_no_state(self):
        for per_minute, burst in ((0, 60), (160, 0)):
            rate = self.limiter(per_minute=per_minute, burst=burst, identity=(0, 0))
            for _ in range(1000):
                rate.charge('key:k1'), rate.charge('key:k1', 'identity')
            self.assertEqual(rate.size(), 0)

    def test_a_per_key_override_wins_over_the_global_values(self):
        rate = self.limiter(per_minute=160, burst=60)
        for _ in range(5):
            rate.charge('key:probe', overrides={'rate_per_minute': 600, 'rate_burst': 5})
        rejected(self, lambda: rate.charge('key:probe', overrides={'rate_per_minute': 600, 'rate_burst': 5}))
        for _ in range(500):
            rate.charge('key:free', overrides={'rate_per_minute': 0})  # 0 in the override: no bucket for this key
        self.assertIsNone(rate.tokens('key:free'))

    def test_the_map_of_buckets_is_bounded_and_full_buckets_are_purged(self):
        rate = self.limiter(per_minute=60, burst=2, max_entries=50)
        for index in range(500):
            rate.charge('key:%d' % index)
            self.assertLessEqual(rate.size(), 50)
        self.clock.now += 120  # every bucket refilled: they carry nothing and go at the next sweep
        rate.charge('key:new')
        self.assertEqual(rate.size(), 1)

    def test_an_idle_full_bucket_is_purged_even_below_the_bound(self):
        rate = self.limiter(per_minute=60, burst=2, max_entries=1000)
        for index in range(20):
            rate.charge('key:%d' % index)
        self.clock.now += limits.SWEEP_EVERY + 1
        rate.charge('key:other')
        self.assertEqual(rate.size(), 1)

    def test_eviction_at_the_bound_takes_the_least_recently_used_bucket(self):
        rate = self.limiter(per_minute=1, burst=2, max_entries=3)
        for name in ('a', 'b', 'c'):
            rate.charge('key:' + name)
        rate.charge('key:a')  # a is the most recent now; b the least
        rate.charge('key:d')
        self.assertIsNone(rate.tokens('key:b'))
        self.assertEqual(rate.tokens('key:a'), 0)

    def test_threads_at_once_never_get_more_than_the_burst(self):
        rate = self.limiter(per_minute=60, burst=50)
        rate.clock = lambda: time.sleep(0.0005) or 1000.0  # the reading of the clock gives the other threads the processor in the middle of a charge
        interval = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)  # and the interpreter switches threads as often as it can, so that a charge without the lock is seen
        self.addCleanup(sys.setswitchinterval, interval)
        admitted, refused, start = [], [], threading.Barrier(16)

        def worker():
            start.wait()
            for _ in range(20):
                try:
                    rate.charge('key:shared')
                    admitted.append(1)
                except MemoryError:
                    refused.append(1)
        threads = [threading.Thread(target=worker) for _ in range(16)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((len(admitted), len(refused)), (50, 270))


MEASURED = {'rate_limit_per_minute': 160, 'rate_limit_burst': 60, 'rate_limit_identity_per_minute': 12, 'rate_limit_identity_burst': 12}  # T-35
BASE = 'http://localhost:8790'  # a host the internal MCP accepts (chain_harness.BASE)
TOKENS = {'k1': 'key-one', 'k2': 'key-two'}


def bearer(token):
    for key_id, value in TOKENS.items():
        if token == value:
            return {'id': 'actor-' + key_id, 'credential_type': 'bearer', 'key_id': key_id, 'scopes': ['read', 'write'], 'project_ids': ['a']}
    raise Unauthorized()


def headers(key_id):
    return {'Authorization': 'Bearer ' + TOKENS[key_id], 'Accept': 'application/json, text/event-stream'}


def limited_app(**settings):
    auth = Mock()
    auth.authenticate_bearer.side_effect = bearer
    auth.authenticate_session.side_effect = Unauthorized()
    auth.allowed_origins = ('http://127.0.0.1:5173',)
    auth.login.return_value = {'actor': {'id': 'u'}, 'csrf_token': 'c', 'session_token': 's'}
    store = Mock()
    store.list_projects.return_value = []
    store.ingest_event.return_value = {'status': 'accepted'}
    store.capabilities.return_value = {'actions': [], 'delegate': {}}  # what `/v1/auth/me` publishes (T-72)
    retrieval = Mock(search=AsyncMock(return_value={'items': [], 'backends': {}, 'partial': False}))
    app = create_app(Settings('unused', **settings), store=store, auth=auth, retrieval=retrieval)
    clock = Clock()
    app.state.limits.rate.clock = clock
    return app, clock, store


CALL = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'projects', 'arguments': {}}}
EVENT = {'event_id': '00000000-0000-4000-8000-000000000001', 'project_id': 'a', 'session_id': 's', 'agent_id': 'test', 'event_type': 'note',
         'occurred_at': '2026-12-11T00:00:00Z', 'item_id': '00000000-0000-4000-8000-000000000002', 'version': 1, 'payload': {'title': 'x', 'content': 'x'}}
REMEMBER = {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'remember', 'arguments': {'event': EVENT}}}


class RateLimitRouteTests(unittest.TestCase):
    """CA-17 at the boundary: charged in `identity()` and in `AuthenticatedMCP`, after the credential is proven, one bucket per credential for `/v1` and the internal MCP."""

    def test_malformed_mcp_posts_are_charged_as_reads(self):
        deep = b'[' * 20000 + b']' * 20000  # deeper than the C recursion limit of the JSON parser of Python 3.12 and 3.13
        with self.assertRaises(RecursionError):
            json.loads(deep)
        for body in (b'{', b'\xff', deep,
                     b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":[]}',
                     b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":[]}}',
                     b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":{}}}'):
            with self.subTest(form=body[:55]):
                app, _, _ = limited_app(rate_limit_per_minute=60, rate_limit_burst=1)
                with TestClient(app, base_url=BASE, raise_server_exceptions=False) as client:
                    response = client.post('/mcp/', headers={**headers('k1'), 'Content-Type': 'application/json'}, content=body)
                    self.assertLess(response.status_code, 500, response.text)
                    self.assertIn('error', response.json())
                    self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 429)

    def test_csrf_rejection_precedes_charging_for_rest_and_mcp(self):
        for path in ('/v1/events', '/mcp/'):
            with self.subTest(path=path):
                app, _, _ = limited_app(rate_limit_per_minute=60, rate_limit_burst=1)
                app.state.auth.require_csrf.side_effect = MemoryError('csrf_invalid', 'CSRF check failed', 403)
                with TestClient(app, base_url=BASE) as client:
                    self.assertEqual(client.post(path, headers=headers('k1'), json=EVENT).status_code, 403)
                    self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 200)

    def test_mcp_body_replay_hands_off_to_the_original_receive_once(self):
        from memory_platform.mcp import AuthenticatedMCP

        async def check():
            disconnect = {'type': 'http.disconnect'}
            receive = AsyncMock(side_effect=[{'type': 'http.request', 'body': b'{}'}, disconnect])
            body, replay = await AuthenticatedMCP(None, None).body(receive)
            self.assertEqual(body, b'{}')
            self.assertEqual((await replay())['body'], body)
            self.assertEqual(await replay(), disconnect)

        asyncio.run(check())

    def test_k1_over_its_rate_gets_429_with_retry_after_while_k2_gets_200(self):
        app, clock, _ = limited_app(rate_limit_per_minute=160, rate_limit_burst=60)
        with TestClient(app, base_url=BASE) as client:
            for _ in range(60):
                self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 200)
            refused = client.get('/v1/projects', headers=headers('k1'))
            self.assertEqual(refused.status_code, 429, refused.text)
            self.assertEqual(refused.headers['Retry-After'], '1')
            self.assertEqual(refused.json()['error'], {'code': 'rate_limited', 'message': limit_message('rate_limited', 1), 'retry_after': 1})
            self.assertEqual(client.get('/v1/projects', headers=headers('k2')).status_code, 200)
            clock.now += 0.375  # 160 a minute: a token every 0.375 s
            self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 200)

    def test_health_and_login_do_not_depend_on_the_limit_of_any_key(self):
        app, _, _ = limited_app(rate_limit_per_minute=60, rate_limit_burst=1)
        with TestClient(app, base_url=BASE) as client:
            client.get('/v1/projects', headers=headers('k1'))
            self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 429)
            for _ in range(20):
                self.assertEqual(client.get('/health/live').status_code, 200)
                self.assertEqual(client.get('/health/live', headers=headers('k1')).status_code, 200)
                login = client.post('/v1/auth/login', json={'username': 'u', 'password': 'p'}, headers={'Origin': 'http://127.0.0.1:5173', **headers('k1')})
                self.assertEqual(login.status_code, 410, login.text)
                self.assertEqual(client.get('/metrics').status_code, 200)
                self.assertEqual(client.post('/v1/auth/logout', headers=headers('k1')).status_code, 200)  # authenticated, and exempt

    def test_exhausting_the_identity_bucket_does_not_spend_the_bucket_of_the_work(self):
        app, _, _ = limited_app(rate_limit_per_minute=160, rate_limit_burst=60, rate_limit_identity_per_minute=12, rate_limit_identity_burst=12)
        with TestClient(app, base_url=BASE) as client:
            for _ in range(12):
                self.assertEqual(client.get('/v1/auth/me', headers=headers('k1')).status_code, 200)
            refused = client.get('/v1/auth/me', headers=headers('k1'))
            self.assertEqual((refused.status_code, refused.json()['error']['code'], refused.headers['Retry-After']), (429, 'rate_limited', '5'))
            self.assertIsNone(app.state.limits.rate.tokens('key:k1'))  # no work charged yet
            for _ in range(60):
                self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 200)

    def test_an_invented_token_gets_401_and_creates_no_state(self):
        app, _, _ = limited_app(**MEASURED)
        with TestClient(app, base_url=BASE) as client:
            for index in range(200):
                response = client.get('/v1/projects', headers={'Authorization': 'Bearer invented-%d' % index})
                self.assertEqual(response.status_code, 401)
                self.assertEqual(client.post('/mcp/', headers={'Authorization': 'Bearer invented-%d' % index, 'Accept': 'application/json'}, json=CALL).status_code, 401)
        self.assertEqual(app.state.limits.rate.size(), 0)

    def test_the_internal_mcp_answers_429_with_retry_after_and_shares_the_bucket_of_v1(self):
        app, _, _ = limited_app(rate_limit_per_minute=160, rate_limit_burst=60)
        with TestClient(app, base_url=BASE) as client:
            for _ in range(59):
                self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 200)
            self.assertEqual(client.post('/mcp/', headers=headers('k1'), json=CALL).status_code, 200)  # the 60th token
            refused = client.post('/mcp/', headers=headers('k1'), json=CALL)
            self.assertEqual(refused.status_code, 429, refused.text)
            self.assertEqual(refused.headers['Retry-After'], '1')
            self.assertEqual(refused.json()['error'], {'code': 'rate_limited', 'message': limit_message('rate_limited', 1), 'retry_after': 1})
            self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 429)
            self.assertEqual(client.post('/mcp/', headers=headers('k2'), json=CALL).status_code, 200)

    def test_an_mcp_tool_that_does_the_work_of_v1_is_charged_once(self):
        app, _, store = limited_app(rate_limit_per_minute=60, rate_limit_burst=10)
        with TestClient(app, base_url=BASE) as client:
            response = client.post('/mcp/', headers=headers('k1'), json=REMEMBER)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertFalse(response.json()['result'].get('isError'), response.text)
            store.ingest_event.assert_called_once()
            self.assertEqual(app.state.limits.rate.tokens('key:k1'), 9)  # one token for the call, not one for the tool and another for the store
            self.assertEqual(client.post('/v1/events', headers=headers('k1'), json=EVENT).status_code, 202)
            self.assertEqual(app.state.limits.rate.tokens('key:k1'), 8)

    def test_the_settings_of_the_limits_reach_memory_api_and_are_documented_with_their_defaults(self):
        from pathlib import Path
        import yaml
        from memory_platform.config import LIMIT_SETTINGS, limit_settings
        root = Path(__file__).resolve().parents[3]
        environment = yaml.safe_load((root / 'docker-compose.yml').read_text(encoding='utf-8'))['services']['memory-api']['environment']
        manuals = {page: (root / page).read_text(encoding='utf-8').splitlines() for page in ('docs/configuration.md', 'docs/configuration.es.md')}
        for name, (variable, default, low, high) in LIMIT_SETTINGS.items():
            with self.subTest(variable=variable):
                self.assertEqual(environment.get(variable), '${%s:-%d}' % (variable, default))
                for page, manual in manuals.items():
                    row = next((line for line in manual if line.startswith('| `%s`' % variable)), None)
                    self.assertIsNotNone(row, page + ' has no row for ' + variable)
                    self.assertIn('`%d`' % default, row, page)
                # a Settings built in code has the limits off (the batch of the quota is not a limit); the service reads the environment
                self.assertEqual(getattr(Settings('unused'), name), 0 if low == 0 else default)
                self.assertEqual(limit_settings({})[name], default)
                self.assertEqual(limit_settings({variable: str(low)})[name], low)
                for bad in ('-1', 'x', '1.5', str(high + 1), '', str(low - 1)):
                    with self.assertRaisesRegex(ValueError, variable):
                        limit_settings({variable: bad})
                with self.assertRaisesRegex(ValueError, variable):
                    Settings('unused', **{name: high + 1})
        self.assertEqual((LIMIT_SETTINGS['rate_limit_per_minute'][1], LIMIT_SETTINGS['rate_limit_burst'][1]), (160, 60))  # improvement-plan.md, «Valores medidos» (T-35)
        self.assertEqual((LIMIT_SETTINGS['rate_limit_identity_per_minute'][1], LIMIT_SETTINGS['rate_limit_identity_burst'][1]), (12, 12))

    def test_a_route_without_a_class_is_charged_as_a_read(self):
        from fastapi import Depends
        app, _, _ = limited_app(rate_limit_per_minute=60, rate_limit_burst=2)
        identity = next(dependency.call for route in app.routes if getattr(route, 'operation_id', None) == 'memory_projects' for dependency in route.dependant.dependencies)
        app.add_api_route('/v1/unclassified', lambda actor=Depends(identity): {}, methods=['GET'])
        with TestClient(app, base_url=BASE) as client:
            client.get('/v1/unclassified', headers=headers('k1')), client.get('/v1/unclassified', headers=headers('k1'))
            self.assertEqual(client.get('/v1/unclassified', headers=headers('k1')).status_code, 429)


if __name__ == '__main__':
    unittest.main()
