"""Privacy policy at the HTTP and persistence boundaries (CA-25 and CA-26)."""
import hashlib
import json
import logging
from secrets import token_hex
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import sql

from memory_platform.agent_store import AgentStore
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.observability import JsonFormatter
from memory_platform.privacy import REDACTED, has_sensitive, sanitize_payload
from memory_platform.store import Store, digest
from memory_platform.tests.test_store import create_core, event


PROJECT = '/v1/projects/{project_id}'
CORPUS = PROJECT + '/corpora/{name:path}'
EVENT_TEXT = ('`session_id`, `agent_id`; `payload.title`, `content`, `problem`, `correction`, '
              '`evidence`, `tags`, `facts`, `category`, `source`, `structured`')
EVENT_POLICY = ('Redacta contenido libre, etiquetas y evidencias, y retira hechos sensibles (202, `redacted`). '
                'Rechaza metadatos o fuentes validadas sensibles (422 `sensitive_source_requires_review`).')
WORK_TEXT = '`list`, `request_id`, nombres y valores de `fields`'
AGENT_POLICY = 'Rechaza (422 `invalid_agent_input`).'
ADMIN_POLICY = 'Rechaza (422 `invalid_request`).'
TEXT_WRITES = {
    ('POST', '/v1/events'): (EVENT_TEXT, EVENT_POLICY),
    ('POST', '/v1/observations'): (EVENT_TEXT, EVENT_POLICY),
    ('POST', '/v1/observations/events'): (EVENT_TEXT, EVENT_POLICY),
    ('POST', PROJECT + '/documents'): (
        '`title`, `content`, `category`, `tags`, `source`, `validation.evidence`, `validation.validated_by`',
        'Rechaza (422 `sensitive_source_requires_review`).'),
    ('POST', PROJECT + '/work-state'): (WORK_TEXT, AGENT_POLICY),
    ('POST', PROJECT + '/team-work'): (WORK_TEXT, AGENT_POLICY),
    ('POST', PROJECT + '/corpora'): (
        '`name`, `description`, filtro `query`, `types`, `concepts`, `files`, `date_start`, `date_end`', AGENT_POLICY),
    ('POST', CORPUS + '/query'): ('`question` y resultado léxico derivado', AGENT_POLICY),
    ('POST', CORPUS + '/answers'): (
        '`question`, `request_id`, respuesta y citas generadas',
        'Rechaza entrada (422 `invalid_agent_input`), respuesta (`corpus_answer_invalid`) o cita (`corpus_answer_citation_invalid`).'),
    ('POST', '/v1/projects'): ('`id`, `title`', ADMIN_POLICY),
    ('POST', '/v1/keys'): ('`name`', ADMIN_POLICY),
    ('POST', '/v1/users'): ('`username`', ADMIN_POLICY),
}
# These routes persist no caller-provided free text. Policies, credentials,
# references to existing rows and job transitions have their own contracts.
NO_TEXT_WRITES = {
    ('POST', '/v1/auth/login'),
    ('POST', '/v1/auth/logout'),
    ('POST', '/v1/auth/password'),
    ('POST', '/v1/auth/sessions/revoke-others'),
    ('PUT', PROJECT + '/policy'),
    ('POST', PROJECT + '/observations/get'),
    ('POST', CORPUS + '/prime'),
    ('POST', CORPUS + '/rebuild'),
    ('POST', '/v1/keys/{key_id}/rotate'),
    ('PATCH', '/v1/users/{user_id}'),
    ('PUT', '/v1/users/{user_id}/grants'),
    ('POST', '/v1/users/{user_id}/sessions/revoke'),
    ('POST', '/v1/search'),
    ('POST', '/v1/details'),
    ('POST', '/v1/context'),
    ('POST', '/v1/graph'),
    ('POST', '/v1/timeline'),
    ('POST', '/v1/jobs/{job_id}/retry'),
}


class RedactionRouteInventoryTests(unittest.TestCase):
    def test_all_mutating_routes_have_a_classification(self):
        app = create_app(Settings('unused', mount_mcp=False), store=Store('unused'))
        actual = {(method, route.path) for route in app.routes
                  for method in set(getattr(route, 'methods', ())) & {'POST', 'PUT', 'PATCH'}}
        self.assertFalse(TEXT_WRITES.keys() & NO_TEXT_WRITES)
        self.assertSetEqual(actual, TEXT_WRITES.keys() | NO_TEXT_WRITES)

    def test_operations_table_matches_classified_text_writes(self):
        operations = Path(__file__).resolve().parents[3] / 'docs' / 'operations.md'
        lines = operations.read_text(encoding='utf-8').splitlines()
        start = lines.index('## Redacción en rutas de escritura') if '## Redacción en rutas de escritura' in lines else len(lines)
        section = lines[start + 1:]
        end = next((i for i, line in enumerate(section) if line.startswith('## ')), len(section))
        rows = [line for line in section[:end] if line.startswith('| `')]
        self.assertEqual(rows, [f'| `{method}` | `{route}` | {fields} | {policy} |'
                                for (method, route), (fields, policy) in TEXT_WRITES.items()])


class RedactionRouteTests(unittest.TestCase):
    def setUp(self):
        self.store, self.actor, self.project = create_core()
        settings = Settings(self.store.dsn, mount_mcp=False, corpus_answer_enabled=True)
        app = create_app(settings, store=self.store)
        key = self.store.create_key(self.actor, {
            'name': 'route test', 'project_ids': [self.project],
            'scopes': ['read', 'write', 'publish', 'validate', 'admin'],
        })
        self.client = TestClient(app, headers={'Authorization': 'Bearer ' + key['token']})
        self.addCleanup(self.client.close)
        self.project_path = PROJECT.format(project_id=self.project)
        self.secret = 'mp_' + token_hex(24)

    def assert_rejected(self, route, payload, code, client=None):
        response = (client or self.client).post(route, json=payload)
        self.assertNotIn(self.secret, response.text)
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json()['error']['code'], code)
        self.assert_secret_absent()

    def assert_secret_absent(self, secret=None):
        with self.store.transaction() as connection:
            tables = connection.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'memory' ORDER BY tablename"
            ).fetchall()
            self.assertTrue(tables)
            for table in tables:
                name = table['tablename']
                found = connection.execute(
                    sql.SQL('SELECT EXISTS(SELECT 1 FROM memory.{} AS row '
                            'WHERE strpos(row_to_json(row)::text, %s)>0) AS found').format(sql.Identifier(name)),
                    (secret or self.secret,),
                ).fetchone()['found']
                self.assertFalse(found, f'Synthetic key persisted in memory.{name}')

    def assert_capture_redacted(self, route):
        value = event(self.project, generate=False, payload={'title': 'Fixture', 'content': self.secret})
        response = self.client.post(route, json=value)
        self.assertEqual(response.status_code, 202, response.text)
        self.assertTrue(response.json()['redacted'])
        with self.store.transaction() as connection:
            stored = connection.execute('SELECT body FROM memory.events WHERE id=%s', (value['event_id'],)).fetchone()
        self.assertEqual(stored['body']['payload']['content'], REDACTED)
        value['payload']['validation_status'] = 'validated'
        self.assert_rejected(route, value, 'sensitive_source_requires_review')

    def test_events_redact_capture(self):
        self.assert_capture_redacted('/v1/events')

    def test_both_note_routes_redact_capture(self):
        for route in ('/v1/observations', '/v1/observations/events'):
            with self.subTest(route=route):
                self.assert_capture_redacted(route)

    def test_documents_reject_sensitive_sources(self):
        self.assert_rejected(self.project_path + '/documents', {
            'document_id': str(uuid4()), 'version': 1, 'title': 'Fixture', 'content': self.secret,
            'source': {'uri': 'fixture://public'},
            'validation': {'status': 'validated', 'evidence': ['Fixture'], 'validated_by': self.actor['id']},
        }, 'sensitive_source_requires_review')

    def assert_work_fields_rejected(self, route):
        for fields in (
            {'summary': self.secret}, {'password': 'synthetic-value'},
            {'key': 'Y9gS3uK0v2FmQ7pN4cL6tH8x'},
        ):
            with self.subTest(field=next(iter(fields))):
                self.assert_rejected(self.project_path + route, {
                    'list': 'Fixture', 'request_id': str(uuid4()), 'fields': fields,
                }, 'invalid_agent_input')

    def test_work_state_rejects_sensitive_fields(self):
        self.assert_work_fields_rejected('/work-state')

    def test_team_work_rejects_sensitive_fields(self):
        self.assert_work_fields_rejected('/team-work')

    def test_corpus_build_rejects_sensitive_filters(self):
        self.assert_rejected(self.project_path + '/corpora', {
            'name': 'Fixture', 'files': [self.secret],
        }, 'invalid_agent_input')

    def test_corpus_query_rejects_sensitive_questions(self):
        self.assert_rejected(self.project_path + '/corpora/fixture/query', {
            'question': self.secret,
        }, 'invalid_agent_input')

    def test_corpus_answers_reject_sensitive_questions_and_generated_answers(self):
        root = self.project_path + '/corpora/fixture/answers'
        service = AgentStore(self.store)
        self.store.ingest_event(self.actor, event(self.project, generate=False))
        service.build_corpus(self.actor, self.project, 'fixture')
        corpus = service.prime_corpus(self.actor, self.project, 'fixture')
        payload = {'question': self.secret, 'request_id': 'answer-test',
                   'expected_session_id': corpus['session_id'], 'expected_generation': corpus['version']}
        self.assert_rejected(root, payload, 'invalid_agent_input')
        payload['question'] = 'fencing'
        with patch('memory_platform.corpus_answers.NativeCorpusProvider.answer',
                   return_value={'answer': self.secret, 'citations': []}) as provider:
            response = self.client.post(root, json=payload)
        provider.assert_awaited_once()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['error_code'], 'corpus_answer_invalid')
        self.assert_secret_absent()

    def test_admin_writes_reject_secrets_in_names(self):
        origin = 'http://127.0.0.1:5173'
        settings = Settings(self.store.dsn, mount_mcp=False, allowed_origins=(origin,))
        with TestClient(create_app(settings, store=self.store), headers={'Origin': origin}) as admin:
            login = admin.post('/v1/auth/login', json={
                'username': self.project, 'password': 'fixture-password-123',
            })
            self.assertEqual(login.status_code, 200, login.text)
            admin.headers['X-CSRF-Token'] = login.json()['csrf_token']
            self.assert_rejected('/v1/projects', {
                'id': 'test-' + token_hex(7), 'title': self.secret,
            }, 'invalid_request', admin)
            self.assert_rejected('/v1/projects', {
                'id': self.secret, 'title': 'Fixture',
            }, 'invalid_request', admin)
        target = {'project_ids': [self.project], 'scopes': ['read']}
        for route, payload in (
            ('/v1/keys', dict(target, name=self.secret)),
            ('/v1/users', dict(target, username=self.secret, password='fixture-password-123')),
        ):
            with self.subTest(route=route):
                self.assert_rejected(route, payload, 'invalid_request')


    def test_structured_rejects_tokens_used_as_property_names(self):
        for key in ('sk_' + 'live_' + 'F' * 24, 'eyJa_b-cdef.a_bc-def.a-bc_def', self.secret):
            with self.subTest(family=key[:3]):
                payload = {'title': 'Fixture', 'content': 'Fixture', 'structured': {'nested': [{key: 1}]}}
                self.assertEqual(sanitize_payload(payload), (payload, False))
                value = event(self.project, generate=False, payload=payload)
                # The closed observation schema already rejects arbitrary keys
                # at HTTP ingress. The privacy predicate also protects callers
                # of the scanner that do not pass through that schema.
                self.assert_rejected('/v1/events', value, 'invalid_observation')
                self.assert_secret_absent(key)
                self.assertTrue(has_sensitive(payload))
        self.assertFalse(has_sensitive({'structured': {'public': {'name': 'password'}, 'password': None}}))

    def test_s01_client_outbox_database_and_log(self):
        repo = Path(__file__).resolve().parents[3]
        contract = json.loads((repo / 'docs/contracts/redaction-cases.json').read_text(encoding='utf-8'))
        cases = {case['id']: case for case in contract['cases']}
        sent = json.loads(subprocess.check_output(
            ['node', str(repo / 'client/tests/redaction-capture-fixture.mjs'), self.project],
            cwd=repo, encoding='utf-8', timeout=30,
        ))
        self.assertEqual(len(sent), 7)
        for row in sent:
            with self.subTest(case=row['id']):
                fixture, clean = cases[row['id']], row['event']
                content = json.dumps({'summary': fixture['input']}, separators=(',', ':'))
                payload = {**clean['payload'], 'content': content,
                           'source': {**clean['payload']['source'], 'sha256': hashlib.sha256(content.encode()).hexdigest()}}
                fingerprint = digest({'project': self.project, 'runtime': clean['agent_id'],
                                      'session': clean['session_id'], 'event': clean['capture']['hook_event'],
                                      'payload': payload})
                raw = {**clean, 'event_id': str(uuid4()), 'item_id': str(uuid4()), 'payload': payload,
                       'capture': {**clean['capture'], 'fingerprint': fingerprint}}
                record = logging.LogRecord('capture.fixture', logging.WARNING, '', 0, raw['payload']['content'], (), None)
                line = JsonFormatter().format(record)
                self.assertIn(REDACTED, line)
                for value in (clean, raw):
                    response = self.client.post('/v1/events', json=value)
                    self.assertEqual(response.status_code, 202, response.text)
                    self.assertEqual(response.json()['capture_hash'], value['capture']['fingerprint'])
                    if value is raw:
                        self.assertTrue(response.json()['redacted'])
                    with self.store.transaction() as connection:
                        stored = connection.execute(
                            'SELECT body FROM memory.events WHERE id=%s', (value['event_id'],),
                        ).fetchone()['body']
                    summary = json.loads(stored['payload']['content'])['summary']
                    self.assertEqual(summary.replace(REDACTED, '[REDACTED]'), fixture['expect'])
                for secret in fixture['must_remove']:
                    self.assertNotIn(secret, line)
                    self.assert_secret_absent(secret)
