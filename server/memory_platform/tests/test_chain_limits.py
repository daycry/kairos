"""CA-20: real client outbox, in-process MCP facade and an isolated PostgreSQL."""
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import tempfile
import unittest

from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Mount, Route

from memory_platform import limits
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.tests.chain_harness import RecordingTransport, chain_app
from memory_platform.tests.lifecycle_probe import serve, stop
from memory_platform.tests.limit_messages import MESSAGES, limit_message
from memory_platform.tests.test_store import create_core, event

CLIENT_FIXTURE = Path(__file__).resolve().parents[3] / 'client' / 'tests' / 'chain-limits-fixture.mjs'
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
        facade = chain_app(app, transport=transport)

        async def advance(request):
            nonlocal elapsed
            elapsed += await request.json()
            return Response(status_code=204)

        @asynccontextmanager
        async def lifespan(_):
            async with facade.router.lifespan_context(facade):
                yield

        wire = Starlette(routes=[Route('/_fixture/advance', advance, methods=['POST']), Mount('/', facade)], lifespan=lifespan)
        with TestClient(app) as api, tempfile.TemporaryDirectory(prefix='kairos-chain-limits-') as name:
            if code == 'quota_exceeded':
                seeded = api.post('/v1/events', headers={'Authorization': 'Bearer ' + token}, json=event(project, generate=False))
                self.assertEqual(seeded.status_code, 202, seeded.text)
            directory = Path(name).resolve()
            key = directory / 'fixture.key'
            key.write_text(token, encoding='utf-8')
            key.chmod(0o600)
            logger = logging.getLogger('uvicorn.error')
            logger_before = (logger.level, logger.propagate, tuple(logger.handlers))
            server, thread, listener, port = serve(wire, preserve_logging=True)
            try:
                env = {**os.environ, 'KAIROS_CHAIN_BASE': name, 'KAIROS_CHAIN_PROJECT': project,
                       'KAIROS_CHAIN_URL': f'http://127.0.0.1:{port}'}
                child = subprocess.run(['node', str(CLIENT_FIXTURE), code, str(seconds)], env=env, encoding='utf-8',
                                       capture_output=True, timeout=30)
                self.assertEqual(child.returncode, 0, child.stderr.replace(token, '[REDACTED]'))
                delivered = json.loads(child.stdout)
            finally:
                stop(server, thread, listener)
            self.assertEqual((logger.level, logger.propagate, tuple(logger.handlers)), logger_before)
        self.assertEqual(rejected, [('POST', '/v1/events', str(seconds),
                                     {'code': code, 'message': limit_message(code, seconds), 'retry_after': seconds})])
        self.assertEqual([(method, status) for method, path, status in transport.requests if path == '/v1/events'],
                         [('POST', 429), ('POST', 202)])
        with store.transaction() as conn:
            count = conn.execute("SELECT count(*) AS n FROM memory.events WHERE project_id=%s AND body->>'agent_id'='codex'",
                                 (project,)).fetchone()['n']
        self.assertEqual(count, 1)
        self.assertEqual(store.get_event_receipt(admin, delivered)['status'], 'accepted')

    def test_quota_wait_survives_reopen_until_utc_midnight_and_delivers_once(self):
        self.run_scenario('quota_exceeded', 43200, write_quota_per_day=1)

    def test_rate_limit_pauses_client_delivery_until_tokens_are_available(self):
        self.run_scenario('rate_limited', 1, rate_limit_per_minute=60, rate_limit_burst=3)
