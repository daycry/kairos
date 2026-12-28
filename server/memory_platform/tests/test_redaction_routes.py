"""Privacy policy at the HTTP and persistence boundaries (CA-25 and CA-26)."""
import hashlib
import json
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from io import StringIO
from secrets import token_hex
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from psycopg import sql

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import agent_store, auth, corpus_answers, generation, privacy, store_auth, store_documents, store_ingest
from memory_platform.agent_store import AgentStore
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.corpus_answers import CorpusAnswers
from memory_platform.observability import JsonFormatter
from memory_platform.privacy import REDACTED, has_sensitive, sanitize_payload
from memory_platform.store import Store, digest
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.capture_fixtures import synthetic_capture
from memory_platform.tests.test_store import create_core, event


PROJECT = '/v1/projects/{project_id}'
CORPUS = PROJECT + '/corpora/{name:path}'
EVENT_TEXT = ('`session_id`, `agent_id`; `payload.title`, `content`, `problem`, `correction`, '
              '`evidence`, `tags`, `facts`, `category`, `source`, `structured`')
UNSCANNABLE = '422 `invalid_capture_text` o `capture_tree_too_large`.'
EVENT_POLICY = ('Redacta contenido libre, etiquetas y evidencias, y retira hechos sensibles (202, `redacted`). '
                'Rechaza metadatos o fuentes validadas sensibles (422 `sensitive_source_requires_review`). '
                'JSON que no se puede escanear: ' + UNSCANNABLE)
WORK_TEXT = '`list`, `request_id`, nombres y valores de `fields`'
AGENT_POLICY = 'Rechaza (422 `invalid_agent_input`).'
WORK_POLICY = ('Redacta valores numéricos y booleanos con nombre sensible. '
               'Rechaza texto sensible (422 `invalid_agent_input`). '
               'JSON que no se puede escanear en `list`, `request_id` o un nombre o valor de `fields`: ' + UNSCANNABLE)
ADMIN_POLICY = 'Rechaza (422 `invalid_request`), también si el JSON no se puede escanear.'
TEXT_WRITES = {
    ('POST', '/v1/events'): (EVENT_TEXT, EVENT_POLICY),
    ('POST', '/v1/observations'): (EVENT_TEXT, EVENT_POLICY),
    ('POST', '/v1/observations/events'): (EVENT_TEXT, EVENT_POLICY),
    ('POST', PROJECT + '/documents'): (
        '`title`, `content`, `category`, `tags`, `source`, `validation.evidence`, `validation.validated_by`',
        'Rechaza (422 `sensitive_source_requires_review`). JSON que no se puede escanear: ' + UNSCANNABLE),
    ('POST', PROJECT + '/work-state'): (WORK_TEXT, WORK_POLICY),
    ('POST', PROJECT + '/team-work'): (WORK_TEXT, WORK_POLICY),
    ('POST', PROJECT + '/corpora'): (
        '`name`, `description`, filtro `query`, `types`, `concepts`, `files`, `date_start`, `date_end`',
        AGENT_POLICY + ' JSON que no se puede escanear: 422 `invalid_capture_text`, o `capture_tree_too_large` '
        'en los filtros `types`, `concepts` y `files` (hasta 8.000 B).'),
    ('POST', CORPUS + '/query'): (
        '`question` y resultado léxico derivado',
        AGENT_POLICY + ' JSON que no se puede escanear en `question` (hasta 4.000 B): 422 `invalid_capture_text`, '
        'o `capture_tree_too_large` si el corte del intérprete cabe en ese tamaño.'),
    ('POST', CORPUS + '/answers'): (
        '`question`, `request_id`, respuesta y citas generadas',
        'Rechaza entrada (422 `invalid_agent_input`; JSON que no se puede escanear en `question`, como en `query`), '
        'respuesta (`corpus_answer_invalid`) o cita (`corpus_answer_citation_invalid`). '
        'Una respuesta o cita que no se puede escanear cuenta como sensible.'),
    ('POST', '/v1/projects'): ('`id`, `title`', ADMIN_POLICY),
    ('POST', '/v1/keys'): ('`name`', ADMIN_POLICY),
    ('POST', '/oauth/register'): ('`client_name`, `redirect_uris`', 'Rechaza (400 `invalid_client_metadata`), también si el JSON no se puede escanear.'),
    ('POST', '/v1/generation/requests'): (
        '`model`, `endpoint`', 'Rechaza (422 `invalid_generation_model` o `invalid_generation_endpoint`), también una cadena larga sin separadores en `model`.'),
}
FAMILY_TESTS = {
    ('POST', '/v1/events'): 'test_events_redact_capture',
    ('POST', '/v1/observations'): 'test_both_note_routes_redact_capture',
    ('POST', '/v1/observations/events'): 'test_both_note_routes_redact_capture',
    ('POST', PROJECT + '/documents'): 'test_documents_reject_sensitive_sources',
    ('POST', PROJECT + '/work-state'): 'test_work_state_rejects_sensitive_fields',
    ('POST', PROJECT + '/team-work'): 'test_team_work_rejects_sensitive_fields',
    ('POST', PROJECT + '/corpora'): 'test_corpus_build_rejects_sensitive_filters',
    ('POST', CORPUS + '/query'): 'test_corpus_query_rejects_sensitive_questions',
    ('POST', CORPUS + '/answers'): 'test_corpus_answers_reject_sensitive_questions_and_generated_answers',
    ('POST', '/v1/projects'): 'test_admin_writes_reject_secrets_in_names',
    ('POST', '/v1/keys'): 'test_admin_writes_reject_secrets_in_names',
    ('POST', '/oauth/register'): 'test_a_registration_rejects_secrets',
    ('POST', '/v1/generation/requests'): 'test_a_change_of_the_text_generation_rejects_secrets',
}
# The remaining operations persist no caller-provided free text.
NO_TEXT_WRITES = {
    ('POST', '/v1/auth/google/start'),
    ('POST', '/v1/auth/login'),
    ('POST', '/v1/auth/logout'),
    ('POST', '/v1/auth/password'),
    ('POST', '/v1/auth/sessions/revoke-others'),
    ('PUT', PROJECT + '/policy'),
    ('PUT', PROJECT + '/owner'),
    ('POST', PROJECT + '/owner/accept'),
    ('POST', PROJECT + '/owner/decline'),
    ('DELETE', PROJECT + '/owner/offer'),
    ('PUT', PROJECT + '/members/{actor_id}'),  # the level is one of three words: no free text
    ('DELETE', PROJECT + '/members/{actor_id}'),
    ('POST', PROJECT + '/extraction/reprocess'),
    ('POST', PROJECT + '/observations/get'),
    ('POST', PROJECT + '/usage'),
    ('POST', PROJECT + '/review/{review_id}'),  # one of three words and a number
    ('POST', PROJECT + '/trash/{item_id}/restore'),  # a number and a yes or no; the text it brings back passes the filter of an ingestion (test_trash)
    ('POST', '/v1/notes/{item_id}/archive'),
    ('POST', '/v1/notes/{item_id}/unarchive'),
    ('POST', PROJECT + '/work-state/archive'),
    ('POST', PROJECT + '/team-work/archive'),
    ('POST', CORPUS + '/prime'),
    ('POST', CORPUS + '/rebuild'),
    ('POST', '/v1/keys/{key_id}/rotate'),
    ('POST', '/v1/users'),
    ('POST', '/v1/invitations'),
    ('DELETE', '/v1/invitations/{invitation_id}'),
    ('POST', '/v1/oauth/requests/{request_id}/decision'),
    ('POST', '/oauth/token'),
    ('POST', '/oauth/revoke'),
    ('POST', '/oauth/device_authorization'),
    ('POST', '/v1/oauth/device/verify'),
    ('PATCH', '/v1/users/{user_id}'),
    ('PUT', '/v1/users/{user_id}/grants'),
    ('POST', '/v1/users/{user_id}/sessions/revoke'),
    ('POST', '/v1/search'),
    ('POST', '/v1/details'),
    ('POST', '/v1/context'),
    ('POST', '/v1/graph'),
    ('POST', '/v1/timeline'),
    ('POST', '/v1/jobs/{job_id}/retry'),
    ('POST', '/v1/jobs/retry'),
    ('DELETE', '/v1/keys/{key_id}'),
    ('DELETE', PROJECT + '/documents/{document_id}'),
    ('DELETE', '/v1/generation/requests/{request_id}'),  # the id is a UUID or 422, and only one that this server made is kept
}
# Forms of the RFCs, not in the OpenAPI: they have no model to walk.
FORMS = {
    ('POST', '/oauth/token'): 'It stores nothing that it receives: the name of the token is the one of the grant, checked when the client registered.',
    ('POST', '/oauth/revoke'): 'It stores nothing that it receives.',
    ('POST', '/oauth/device_authorization'): 'It stores nothing that it receives: the client, the resource and the scope are the ones of the server, once recognised.',
}
# Expected free strings in otherwise non-persisting request bodies.
# Exact field lists force a decision when any of these models grows.
NO_TEXT_BODY_EXCEPTIONS = {
    ('POST', '/v1/auth/google/start'): (
        {'invitation_token', 'return_to'}, 'The token is not stored. `return_to` is stored only as a path of the portal (`safe_return_to`, else `/app`), in a row of ten minutes that no search reads.'),
    ('POST', '/v1/auth/password'): (
        {'current_password', 'new_password'}, 'Answers 410 and reads nothing (T-43).'),
    ('POST', '/v1/auth/login'): ({'username', 'password'}, 'Answers 410 and reads nothing (T-43).'),
    ('POST', '/v1/invitations'): ({'email', 'grants[].project_id'}, 'The id of a project that exists or 404, and an e-mail address or 422 (`normal_email`: one @, no space) that only the global administrator lists; no search reads it (T-46).'),
    ('POST', '/v1/oauth/requests/{request_id}/decision'): ({'project_ids[]'}, 'Existing project references.'),
    ('POST', '/v1/oauth/device/verify'): ({'user_code'}, 'It is only compared, by its hash, with the codes that this server made; a wrong one is counted and not kept (T-68).'),
    ('POST', '/v1/users'): ({'username', 'password', 'project_ids[]'}, 'Answers 410 and reads nothing (T-43).'),
    ('POST', PROJECT + '/observations/get'): ({'ids[]'}, 'Existing observation references.'),
    ('POST', PROJECT + '/usage'): ({'items[].item_id'}, 'It is looked up: only the count of a memory that exists is kept, and any other text is ignored.'),
    ('PUT', '/v1/users/{user_id}/grants'): ({'grants[].project_id'}, 'Existing project references.'),
    ('POST', PROJECT + '/work-state/archive'): ({'list'}, 'The name of a list that exists: it is looked up, never stored as text.'),
    ('POST', PROJECT + '/team-work/archive'): ({'list'}, 'The name of a list that exists: it is looked up, never stored as text.'),
    ('PUT', PROJECT + '/owner'): ({'actor_id'}, 'Existing user reference: it is looked up, never stored as text.'),
    ('POST', '/v1/search'): ({'q', 'exclude_categories[]', 'categories[]', 'tags[]', 'project_ids[]'}, 'Read-only search.'),
    ('POST', '/v1/context'): ({'q', 'exclude_categories[]', 'categories[]', 'tags[]', 'project_ids[]'}, 'Read-only search.'),
    ('POST', '/v1/graph'): ({'q', 'exclude_categories[]', 'categories[]', 'tags[]', 'project_ids[]'}, 'Read-only search.'),
    ('POST', '/v1/jobs/retry'): ({'project_id', 'cursor'}, 'Existing project reference, and a cursor that this server made: it is only compared, never stored.'),
    ('POST', '/v1/details'): ({'refs[]'}, 'Read-only lookup by existing references.'),
    ('POST', '/v1/timeline'): ({'project_ids[]', 'anchor_ref'}, 'Read-only lookup by existing references.'),
}


def free_body_strings(schema, models, path=''):
    if '$ref' in schema:
        yield from free_body_strings(models[schema['$ref'].rsplit('/', 1)[-1]], models, path)
    for combination in ('anyOf', 'allOf', 'oneOf'):
        for branch in schema.get(combination, ()):
            yield from free_body_strings(branch, models, path)
    if schema.get('type') == 'object' and schema.get('additionalProperties', True) is not False:
        yield path + '{}'  # Open maps also accept caller-controlled string keys.
    for name, field in schema.get('properties', {}).items():
        yield from free_body_strings(field, models, f'{path}.{name}' if path else name)
    if 'items' in schema:
        yield from free_body_strings(schema['items'], models, path + '[]')
    if schema.get('type') == 'string' and not {'enum', 'const', 'format'} & schema.keys():
        yield path


class RedactionRouteInventoryTests(unittest.TestCase):
    def test_unscannable_json_codes_match_the_route_table(self):
        from memory_platform.errors import MemoryError

        def code(call):
            try:
                return call()
            except MemoryError as error:
                return error.code

        integer = '{"n":' + '9' * 4400 + '}'
        nested = '[' * 20 + '0' + ']' * 20
        for text in (integer, nested):
            with self.subTest(kind=text[:5]):
                self.assertEqual(code(lambda: sanitize_payload({'content': text})), 'invalid_capture_text')
                self.assertEqual(code(lambda: has_sensitive({'content': text})), 'invalid_capture_text')
                self.assertEqual(code(lambda: agent_store.fields({'note': text})), 'invalid_capture_text')
                self.assertEqual(code(lambda: agent_store.corpus_filters(types=text)), 'invalid_capture_text')
                self.assertEqual(code(lambda: store_auth._require_public_metadata(text)), 'invalid_request')
                self.assertIs(corpus_answers._unsafe_text(text), True)
        # The integer does not fit in a 4,000-byte question; nesting still fails the scan.
        self.assertEqual(code(lambda: agent_store.text(nested, 'question', 4000)), 'invalid_capture_text')
        self.assertEqual(code(lambda: agent_store.text(integer, 'question', 4000)), 'invalid_agent_input')
        # Far beyond the recursion cut of any supported interpreter, valid JSON or not. The
        # size-bounded routes take 7,000 unclosed brackets; question depends on the interpreter.
        deep = '[' * 20000 + '0' + ']' * 20000
        unclosed = '[' * 7000
        for text in (deep, unclosed):
            with self.subTest(kind='deep', valid=text is deep):
                self.assertEqual(code(lambda: sanitize_payload({'content': text})), 'capture_tree_too_large')
                self.assertEqual(code(lambda: has_sensitive({'content': text})), 'capture_tree_too_large')
                self.assertEqual(code(lambda: store_auth._require_public_metadata(text)), 'invalid_request')
                self.assertIs(corpus_answers._unsafe_text(text), True)
        self.assertEqual(code(lambda: agent_store.fields({'note': unclosed})), 'capture_tree_too_large')
        self.assertEqual(code(lambda: agent_store.corpus_filters(types=unclosed)), 'capture_tree_too_large')

    def test_all_mutating_routes_have_a_classification(self):
        app = create_app(Settings('unused', mount_mcp=False), store=Store('unused'))
        actual = {(method, route.path) for route in app.routes
                  for method in set(getattr(route, 'methods', ())) - {'GET', 'HEAD', 'OPTIONS', 'TRACE'}}
        self.assertFalse(TEXT_WRITES.keys() & NO_TEXT_WRITES)
        self.assertSetEqual(actual, TEXT_WRITES.keys() | NO_TEXT_WRITES)
        self.assertEqual(TEXT_WRITES.keys(), FAMILY_TESTS.keys())
        tests = set(unittest.defaultTestLoader.getTestCaseNames(RedactionRouteTests))
        self.assertLessEqual(set(FAMILY_TESTS.values()), tests)

    def test_no_text_routes_use_closed_bodies_or_have_a_field_level_exception(self):
        app = create_app(Settings('unused', mount_mcp=False), store=Store('unused'))
        api = app.openapi()
        models = api['components']['schemas']
        exceptions = set()
        self.assertLessEqual(FORMS.keys(), NO_TEXT_WRITES)
        self.assertFalse([route for _, route in FORMS if route in api['paths']])
        for method, route in sorted(NO_TEXT_WRITES - FORMS.keys()):
            with self.subTest(method=method, route=route):
                operation = api['paths'][route.replace('{name:path}', '{name}')][method.lower()]
                body = operation.get('requestBody', {}).get('content', {}).get('application/json', {})
                fields = set(free_body_strings(body.get('schema', {}), models))
                expected, reason = NO_TEXT_BODY_EXCEPTIONS.get((method, route), (set(), ''))
                self.assertEqual(fields, expected)
                if fields:
                    self.assertTrue(reason)
                    exceptions.add((method, route))
        self.assertEqual(exceptions, NO_TEXT_BODY_EXCEPTIONS.keys())

    def test_operations_table_matches_classified_text_writes(self):
        operations = Path(__file__).resolve().parents[3] / 'docs' / 'operations-troubleshooting.es.md'
        lines = operations.read_text(encoding='utf-8').splitlines()
        start = lines.index('## Redacción en rutas de escritura') if '## Redacción en rutas de escritura' in lines else len(lines)
        section = lines[start + 1:]
        end = next((i for i, line in enumerate(section) if line.startswith('## ')), len(section))
        rows = [line for line in section[:end] if line.startswith('| `')]
        self.assertEqual(rows, [f'| `{method}` | `{route}` | {fields} | {policy} |'
                                for (method, route), (fields, policy) in TEXT_WRITES.items()])


S01_IDS = ('secret-key', 'db-pass', 'sk-live', 'glpat', 'hf', 'curl-short-user', 'mp')


def redaction_fixtures():
    repo = Path(__file__).resolve().parents[3]
    contract = json.loads((repo / 'docs/contracts/redaction-cases.json').read_text(encoding='utf-8'))
    cases = {case['id']: case for case in contract['cases']}
    return repo, {case: cases[case] for case in S01_IDS}


@contextmanager
def capture_server_logs():
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    server = logging.getLogger('kairos')
    level = server.level
    server.setLevel(logging.INFO)
    root.addHandler(handler)
    try:
        yield stream
    finally:
        root.removeHandler(handler)
        server.setLevel(level)
        handler.close()


def assert_request_log(test, stream, response, fixture):
    lines = stream.getvalue()
    records = [json.loads(line) for line in lines.splitlines()]
    requests = [record for record in records
                if record['event'] == 'http_request' and record.get('request_id') == response.headers['x-request-id']]
    test.assertEqual([(r['method'], r['route'], r['status']) for r in requests], [('POST', '/v1/events', 202)])
    for secret in fixture['must_remove']:
        test.assertNotIn(secret, lines)


class RedactionRequestLogTests(unittest.TestCase):
    def test_host_records_real_capture_requests_without_s01_secrets(self):
        store, auth = Mock(), Mock()
        auth.authenticate_bearer.return_value = {'id': 'actor', 'credential_type': 'bearer'}
        store.ingest_event.return_value = {'status': 'accepted'}
        app = create_app(Settings('unused', mount_mcp=False), store=store, auth=auth)
        with TestClient(app, headers={'Authorization': 'Bearer synthetic'}) as client:
            for name, fixture in redaction_fixtures()[1].items():
                with self.subTest(case=name), capture_server_logs() as stream:
                    response = client.post('/v1/events', json=event('fixture', generate=False, payload={
                        'title': 'Fixture', 'content': json.dumps({'summary': fixture['input']}),
                    }))
                    self.assertEqual(response.status_code, 202, response.text)
                    assert_request_log(self, stream, response, fixture)


class LoginNameDigestTests(unittest.TestCase):
    def test_digest_preserves_database_name_matching_and_truncates(self):
        from memory_platform.auth import login_name_digest

        names = (' MixedCase ', 'mixedcase', 'Jos\u00e9', 'Jose\u0301',
                 'a' * 127 + '\u00e9' + 'last')
        digests = {name: login_name_digest(name) for name in names}
        for name, actual in digests.items():
            with self.subTest(name=name):
                self.assertEqual(actual, 'h1:' + hashlib.sha256(name[:128].encode('utf-8')).hexdigest())
                self.assertRegex(actual, r'^h1:[0-9a-f]{64}$')
        self.assertEqual(len(set(digests.values())), len(names))
        self.assertEqual(login_name_digest(names[-1]), login_name_digest(names[-1][:128]))


class RedactionRouteTests(unittest.TestCase):
    def setUp(self):
        self.store, self.actor, self.project = create_core()
        self.origin = 'http://127.0.0.1:5173'
        settings = Settings(self.store.dsn, mount_mcp=False, corpus_answer_enabled=True,
                            allowed_origins=(self.origin,))
        self.visited_routes = set()
        self.request_scope = ContextVar('privacy_test_request', default=None)
        self.addCleanup(self.assert_family_routes_exercised)
        for module, name in (
            (store_ingest, 'sanitize_payload'), (store_ingest, 'has_sensitive'),
            (store_documents, 'has_sensitive'), (agent_store, 'has_sensitive'),
            (corpus_answers, 'has_sensitive'), (store_auth, 'has_sensitive'),
            (auth, 'login_name_digest'), (privacy, 'has_sensitive'),  # generation.py takes it from its module
        ):
            self.enterContext(patch.object(module, name, self.record_privacy(getattr(module, name))))
        app = self.tracked_app(settings)
        key = self.store.create_key(self.actor, {
            'name': 'route test', 'project_ids': [self.project],
            'scopes': ['read', 'write', 'publish', 'validate', 'admin'],
        })
        self.client = TestClient(app, headers={'Authorization': 'Bearer ' + key['token']})
        self.addCleanup(self.client.close)
        self.project_path = PROJECT.format(project_id=self.project)
        self.secret = 'mp_' + token_hex(24)

    def tracked_app(self, settings):
        app = create_app(settings, store=self.store)

        @app.middleware('http')
        async def track_request(request, call_next):
            token = self.request_scope.set(request.scope)
            try:
                return await call_next(request)
            finally:
                self.request_scope.reset(token)

        return app

    def record_privacy(self, check):
        def recorded(*args, **kwargs):
            scope = self.request_scope.get()
            if scope is not None and (route := scope.get('route')):
                self.visited_routes.add((scope['method'], route.path))
            return check(*args, **kwargs)

        return recorded

    def assert_family_routes_exercised(self):
        expected = {route for route, test_name in FAMILY_TESTS.items() if test_name == self._testMethodName}
        self.assertLessEqual(expected, self.visited_routes, f'Missing routes: {expected - self.visited_routes}')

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

    def test_the_routes_of_the_password_persist_nothing(self):
        for route, value in (('/v1/auth/login', {'username': self.secret, 'password': self.secret}),
                             ('/v1/auth/password', {'current_password': self.secret, 'new_password': self.secret}),
                             ('/v1/users', {'username': self.secret, 'password': self.secret, 'project_ids': [self.project], 'scopes': ['read']})):
            with self.subTest(route=route):
                self.assertEqual(self.client.post(route, json=value, headers={'Origin': self.origin}).status_code, 410)
        self.assert_secret_absent()

    def test_family_tracking_excludes_requests_rejected_before_privacy(self):
        route = ('POST', '/v1/events')
        response = self.client.post(route[1], json={}, headers={'Authorization': 'Bearer invalid'})
        self.assertEqual(response.status_code, 401, response.text)
        self.assertNotIn(route, self.visited_routes)
        response = self.client.post(route[1], json={})
        self.assertEqual(response.status_code, 422, response.text)
        self.assertNotIn(route, self.visited_routes)

    def test_events_redact_capture(self):
        self.assert_capture_redacted('/v1/events')

    def test_both_note_routes_redact_capture(self):
        for route in ('/v1/observations', '/v1/observations/events'):
            with self.subTest(route=route):
                self.assert_capture_redacted(route)

    def test_documents_reject_sensitive_sources(self):
        # A YAML list in a quoted log field, with quoted items, as in a pasted log:
        # its value is not a key, so only the YAML rule finds it.
        value = 'synthetic-route-' + token_hex(8)
        log_field = 'level=info msg="token:\n  - "' + value + '"\n" done'
        for content in (self.secret, log_field):
            with self.subTest(log_field=content != self.secret):
                self.assert_rejected(self.project_path + '/documents', {
                    'document_id': str(uuid4()), 'version': 1, 'title': 'Fixture', 'content': content,
                    'source': {'uri': 'fixture://public'},
                    'validation': {'status': 'validated', 'evidence': ['Fixture'], 'validated_by': self.actor['id']},
                }, 'sensitive_source_requires_review')
                self.assert_secret_absent(value)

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

    def test_work_routes_persist_redacted_numbers_and_booleans(self):
        values = {'max_token': 4000, 'api_key': True, 'secret': 12.5, 'first_pass': False, 'count': 2}
        expected = dict(values, max_token=REDACTED, api_key=REDACTED, secret=REDACTED)
        for route, table in (('/work-state', 'agent_work_entries'), ('/team-work', 'team_work_entries')):
            with self.subTest(route=route):
                request_id = str(uuid4())
                response = self.client.post(self.project_path + route, json={
                    'list': 'Fixture', 'request_id': request_id, 'fields': values,
                })
                self.assertEqual(response.status_code, 200, response.text)
                with self.store.transaction() as connection:
                    row = connection.execute(
                        sql.SQL('SELECT fields FROM memory.{} WHERE project_id=%s AND request_id=%s')
                        .format(sql.Identifier(table)), (self.project, request_id),
                    ).fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(row['fields'], expected)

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
        async def answer(messages, sources, limits):
            return {'answer': self.secret, 'citations': [{'ref': sources[0]['ref'], 'quote': 'fencing'}]}

        with patch('memory_platform.corpus_answers.NativeCorpusProvider.answer', side_effect=answer) as provider:
            response = self.client.post(root, json=payload)
        provider.assert_awaited_once()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['error_code'], 'corpus_answer_invalid')
        self.assert_secret_absent()

    def test_corpus_answers_reject_sensitive_generated_citations(self):
        root = self.project_path + '/corpora/fixture/answers'
        service = AgentStore(self.store)
        self.store.ingest_event(self.actor, event(self.project, generate=False))
        service.build_corpus(self.actor, self.project, 'fixture')
        corpus = service.prime_corpus(self.actor, self.project, 'fixture')
        payload = {'question': 'fencing', 'request_id': 'citation-test',
                   'expected_session_id': corpus['session_id'], 'expected_generation': corpus['version']}
        reserve = CorpusAnswers._reserve

        def reserve_with_sensitive_excerpt(service, *args):
            receipt, (messages, sources) = reserve(service, *args)
            # Exercise the output guard with a literal quote even if evidence filtering missed it.
            sources[0]['content'] += ' ' + self.secret
            return receipt, (messages, sources)

        async def answer(messages, sources, limits):
            return {'answer': 'Public answer', 'citations': [{'ref': sources[0]['ref'], 'quote': self.secret}]}

        with patch.object(CorpusAnswers, '_reserve', reserve_with_sensitive_excerpt), patch(
            'memory_platform.corpus_answers.NativeCorpusProvider.answer', side_effect=answer,
        ) as provider:
            response = self.client.post(root, json=payload)
        provider.assert_awaited_once()
        self.assertNotIn(self.secret, response.text)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['error_code'], 'corpus_answer_citation_invalid')
        self.assert_secret_absent()

    def test_admin_writes_reject_secrets_in_names(self):
        origin = 'http://127.0.0.1:5173'
        settings = Settings(self.store.dsn, mount_mcp=False, allowed_origins=(origin,))
        with TestClient(self.tracked_app(settings), headers={'Origin': origin}) as admin:
            login = sign_in(auth.Auth(self.store), self.project)
            admin.cookies.set('memory_session', login['session_token'])
            admin.headers['X-CSRF-Token'] = login['csrf_token']
            self.assert_rejected('/v1/projects', {
                'id': 'test-' + token_hex(7), 'title': self.secret,
            }, 'invalid_request', admin)
            self.assert_rejected('/v1/projects', {
                'id': self.secret, 'title': 'Fixture',
            }, 'invalid_request', admin)
            target = {'project_ids': [self.project], 'scopes': ['read'], 'ttl_days': 90}
            self.assert_rejected('/v1/keys', dict(target, name=self.secret), 'invalid_request', admin)

    def test_a_registration_rejects_secrets(self):
        good = {'client_name': 'Fixture', 'redirect_uris': ['http://127.0.0.1/callback'], 'token_endpoint_auth_method': 'none'}
        with TestClient(self.tracked_app(Settings(self.store.dsn, mount_mcp=False, public_url='https://kairos.example.com'))) as web:
            for changed in ({'client_name': 'Fixture ' + self.secret}, {'redirect_uris': ['http://127.0.0.1/callback?token=' + self.secret]}):
                with self.subTest(changed=list(changed)):
                    response = web.post('/oauth/register', json={**good, **changed})
                    self.assertEqual((response.status_code, response.json()['error']), (400, 'invalid_client_metadata'), response.text)
                    self.assertNotIn(self.secret, response.text)
                    self.assert_secret_absent()
            self.assertEqual(web.post('/oauth/register', json=good).status_code, 201)

    def test_a_change_of_the_text_generation_rejects_secrets(self):
        """T-106: the model and the address are kept in the audit and shown in the panel. The answer, the log and every table stay without what was pasted there."""
        with TemporaryDirectory() as folder, patch.object(generation, 'INSTALLED', Path(folder) / 'installed.json'), patch.object(generation, 'PROVIDER', Path(folder) / 'generation.json'), \
                TestClient(self.tracked_app(Settings(self.store.dsn, mount_mcp=False, allowed_origins=(self.origin,))), headers={'Origin': self.origin}) as admin, capture_server_logs() as stream:
            generation.INSTALLED.write_text('{}')
            generation.PROVIDER.write_text('{"provider": "off", "key": "", "endpoint": "", "model": ""}')
            login = sign_in(auth.Auth(self.store), self.project)
            admin.cookies.set('memory_session', login['session_token'])
            admin.headers['X-CSRF-Token'] = login['csrf_token']
            good = {'provider': 'local', 'model': 'fixture', 'endpoint': 'https://llm.example.com/v1', 'extraction': True, 'answers': False}
            for self.secret in ('mp_' + token_hex(24), 'sk-proj-' + token_hex(24), 'gsk_' + token_hex(26), 'AKIA' + token_hex(8).upper(), token_hex(32)):
                with self.subTest(secret=self.secret[:4]):
                    self.assert_rejected('/v1/generation/requests', {**good, 'model': self.secret}, 'invalid_generation_model', admin)
                    if len(self.secret) != 64:  # without a prefix it cannot be told from the identifier of an account
                        self.assert_rejected('/v1/generation/requests', {**good, 'endpoint': 'https://llm.example.com/' + self.secret}, 'invalid_generation_endpoint', admin)
                    self.assert_rejected('/v1/generation/requests', {**good, 'key': self.secret}, 'invalid_request', admin)
                    self.assertNotIn(self.secret, stream.getvalue())
            self.assertEqual(admin.post('/v1/generation/requests', json=good).status_code, 202)

    def test_embedded_token_keys_are_redacted_before_persistence(self):
        content = json.dumps({self.secret: 1, 'note': REDACTED}).replace('m', r'\u006d', 1)
        value = event(self.project, generate=False, payload={'title': 'Fixture', 'content': content})
        response = self.client.post('/v1/events', json=value)
        self.assertEqual(response.status_code, 202, response.text)
        self.assertTrue(response.json()['redacted'])
        with self.store.transaction() as connection:
            stored = connection.execute('SELECT body FROM memory.events WHERE id=%s', (value['event_id'],)).fetchone()
        self.assertEqual(json.loads(stored['body']['payload']['content']), {REDACTED: 1, 'note': REDACTED})
        self.assert_secret_absent(self.secret[1:])

    def test_shadowed_capture_secret_does_not_reach_persistence(self):
        content = '{"a":"\\u006d' + self.secret[1:] + '","a":"[REDACTED]"}'
        value = event(self.project, generate=False, payload={'title': 'Fixture', 'content': content})
        response = self.client.post('/v1/events', json=value)
        self.assertEqual(response.status_code, 202, response.text)
        self.assertTrue(response.json()['redacted'])
        with self.store.transaction() as connection:
            stored = connection.execute('SELECT body FROM memory.events WHERE id=%s', (value['event_id'],)).fetchone()
        self.assertEqual(stored['body']['payload']['content'], '{"a":"[REDACTED]"}')
        self.assert_secret_absent(self.secret[1:])

    def test_structured_rejects_sensitive_property_names(self):
        for key in ('sk_' + 'live_' + 'F' * 24, 'eyJa_b-cdef.a_bc-def.a-bc_def', self.secret,
                    'password=synthetic-fixture', 'postgres://u:synthetic-dsn@fixture.invalid/db',
                    'curl -u fixture:synthetic-curl', 'key=Ab3dE6gH9jK2mN5pQ8sT1vW4'):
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

    def test_s01_synthetic_captures_database_and_log(self):
        _, cases = redaction_fixtures()
        for name, fixture in cases.items():
            with self.subTest(case=name):
                clean = synthetic_capture(self.project, json.dumps({'summary': fixture['expect']}, separators=(',', ':')),
                                          runtime='claude', hook='Stop')
                content = json.dumps({'summary': fixture['input']}, separators=(',', ':'))
                payload = {**clean['payload'], 'content': content,
                           'source': {**clean['payload']['source'], 'sha256': hashlib.sha256(content.encode()).hexdigest()}}
                fingerprint = digest({'project': self.project, 'runtime': clean['agent_id'],
                                      'session': clean['session_id'], 'event': clean['capture']['hook_event'],
                                      'payload': payload})
                raw = {**clean, 'event_id': str(uuid4()), 'item_id': str(uuid4()), 'payload': payload,
                       'capture': {**clean['capture'], 'fingerprint': fingerprint}}
                for value in (clean, raw):
                    with capture_server_logs() as stream:
                        response = self.client.post('/v1/events', json=value)
                    self.assertEqual(response.status_code, 202, response.text)
                    assert_request_log(self, stream, response, fixture)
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
                    self.assert_secret_absent(secret)
