"""The tokens of a CI (T-69, DC-10; CA-42, CA-45): `POST /v1/keys` and `POST /v1/keys/{id}/rotate` with the rules R25 to R29 and R34 of the design, each with its refusal."""
import ast
import re
import unittest
from pathlib import Path

import memory_platform
from memory_platform.errors import Conflict, Forbidden
from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_access_keys import KeysFixture

LEVELS = {'read': ['read'], 'write': ['publish', 'validate', 'write'], 'read_write': ['publish', 'read', 'validate', 'write']}
VALID = {'name': 'ci-of-p1', 'project_ids': ['p1'], 'scopes': LEVELS['read_write'], 'ttl_days': 90}
TOKEN = re.compile(r'^mpo_[A-Za-z0-9_-]{43}$')


class CiFixture(KeysFixture):
    """bea administers p1; ana reads p1; root-user is the global administrator."""
    def setUp(self):
        super().setUp()
        self.bea_client, self.headers = self.session()

    def keys(self):
        return self.count('SELECT count(*) FROM memory.api_keys')

    def post(self, body, client=None, headers=None):
        return (client or self.bea_client).post('/v1/keys', json=body, headers=self.headers if headers is None else headers)

    def rotate(self, key_id, body=None, client=None, headers=None):
        return (client or self.bea_client).post('/v1/keys/%s/rotate' % key_id, headers=self.headers if headers is None else headers, **({} if body is None else {'json': body}))

    def refused(self, response, status, code):
        self.assertEqual((response.status_code, response.json().get('error', {}).get('code')), (status, code), response.text)

    def row(self, key_id):
        with self.store.transaction() as c:
            return c.execute('SELECT *, extract(epoch FROM expires_at-clock_timestamp())/86400 AS days FROM memory.api_keys WHERE id=%s', (key_id,)).fetchone()

    def seed(self, kind='legacy', scopes=('read', 'write'), **columns):
        """A key of bea of a kind, written as the row a server left."""
        made = self.store.create_key(sign_in(self.auth, 'bea', '198.51.100.140')['actor'], {'name': 'old-' + kind, 'project_ids': ['p1'], 'scopes': list(scopes)})
        columns['kind'] = kind
        self.observer.execute('UPDATE memory.api_keys SET %s WHERE id=%%s' % ','.join(name + '=%s' for name in columns), (*columns.values(), made['id']))
        return made


class IssueTests(CiFixture):
    def test_a_session_issues_a_token_of_each_level_and_validity_and_it_is_shown_once(self):
        """CA-42."""
        for level, days in (('read', 90), ('write', 180), ('read_write', 365)):
            with self.subTest(level=level, days=days):
                done = self.post({**VALID, 'scopes': LEVELS[level], 'ttl_days': days})
                self.assertEqual(done.status_code, 200, done.text)
                made = done.json()
                self.assertRegex(made['token'], TOKEN)
                self.assertEqual((made['kind'], made['name'], made['project_ids'], sorted(made['scopes'])), ('ci', 'ci-of-p1', ['p1'], LEVELS[level]))
                row = self.row(made['id'])
                self.assertEqual((row['kind'], row['actor_id'], row['client_id'], row['resource'], row['quota_root_id']), ('ci', self.bea, None, None, None))
                self.assertAlmostEqual(float(row['days']), days, delta=0.01)
                self.assertEqual(self.client().get('/v1/auth/me', headers=self.bearer(made['token'])).json()['key']['kind'], 'ci')
                self.assertNotIn(made['token'], self.bea_client.get('/v1/keys').text)
                stored = ' '.join(str(value) for event in self.observer.execute('SELECT * FROM memory.audit_events').fetchall() for value in event)
                self.assertNotIn(made['token'], stored)

    def test_r25_no_bearer_issues_or_rotates_and_the_403_says_nothing_of_the_key(self):
        """R25: a stolen `mp_` with `admin` would renew itself for ever."""
        target = self.seed()
        owner = {kind: self.seed(kind, scopes=('read', 'admin')) for kind in ('legacy', 'ci', 'service')}
        root_key = self.store.create_key(self.admin, {'name': 'root', 'project_ids': ['p1'], 'scopes': ['read', 'write', 'admin']})
        before = self.keys()
        for who, token in (*((kind, made['token']) for kind, made in owner.items()), ('of the global administrator', root_key['token'])):
            bearer = self.bearer(token)
            with self.subTest(key=who):
                for body in (VALID, {**VALID, 'ttl_days': 5}, {**VALID, 'project_ids': ['nowhere']}, {'other': 1}):
                    self.refused(self.post(body, self.client(), bearer), 403, 'forbidden')
                answers = [self.rotate(key_id, body, self.client(), bearer) for key_id, body in ((target['id'], None), ('nobody', None), (target['id'], {'grace_seconds': -1}))]
                for answer in answers:
                    self.refused(answer, 403, 'forbidden')
                self.assertEqual(len({answer.json()['error']['message'] for answer in answers}), 1, 'the same answer for a key that exists and one that does not')
                found = self.client().get('/v1/auth/me', headers=bearer).json()['capabilities']
                self.assertEqual((found['delegate'], found['delegate_keys']), ({}, {}))
                self.assertNotIn('tokens.ci', found['actions'])
        self.assertEqual(self.keys(), before)

    def test_r25_the_store_refuses_a_bearer_too(self):
        made = self.seed(scopes=('read', 'admin'))
        actor = self.auth.authenticate_bearer(made['token'])
        for call in (lambda: self.store.create_ci_token(actor, VALID), lambda: self.store.rotate_key(actor, made['id']), lambda: self.store.rotate_key(actor, 'nobody')):
            with self.assertRaises(Forbidden):
                call()

    def test_r27_who_may_not_issue_gets_the_403_before_any_422(self):
        ana, headers = self.session('ana')
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Project 2'})
        before = self.keys()
        for body in (VALID, {**VALID, 'ttl_days': 5}, {**VALID, 'scopes': ['read', 'write']}, {**VALID, 'expires_at': '2999-01-01T00:00:00Z'}):
            self.refused(self.post(body, ana, headers), 403, 'forbidden')
        self.refused(self.post(VALID, headers={}), 403, 'forbidden')  # a session without its origin and CSRF token
        self.refused(self.post({**VALID, 'project_ids': []}), 403, 'forbidden')
        self.refused(self.post({**VALID, 'project_ids': ['p1', 'p2'], 'ttl_days': 5}), 404, 'not_found')  # p2 is not hers: `admin` is asked for on EACH project
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'p2','read')", (self.bea,))
        self.refused(self.post({**VALID, 'project_ids': ['p1', 'p2']}), 403, 'forbidden')
        self.assertEqual(self.keys(), before)

    def test_r27_the_validity_is_one_of_three_and_a_free_expiry_is_refused(self):
        before = self.keys()
        without = {key: value for key, value in VALID.items() if key != 'ttl_days'}
        for body in (without, *({**without, 'ttl_days': days} for days in (None, 0, -90, 1, 89, 91, 366, 3650)), {**without, 'expires_at': '2999-01-01T00:00:00Z'},
                     {**VALID, 'expires_at': '2999-01-01T00:00:00Z'}, {**VALID, 'expires_at': '2001-01-01T00:00:00Z'}):
            with self.subTest(body=body):
                self.refused(self.post(body), 422, 'invalid_key_expiry')
        self.assertEqual(self.keys(), before)

    def test_r27_the_permissions_are_exactly_those_of_a_level(self):
        before = self.keys()
        for scopes in ([], ['admin'], ['read', 'write'], ['read', 'read'], ['write'], ['publish', 'validate'], LEVELS['read_write'] + ['admin']):
            with self.subTest(scopes=scopes):
                self.refused(self.post({**VALID, 'scopes': scopes}), 422, 'invalid_level')
        self.assertEqual(self.keys(), before)

    def test_a_project_named_twice_is_stored_once(self):
        self.assertEqual(self.post({**VALID, 'project_ids': ['p1', 'p1']}).json()['project_ids'], ['p1'])


class RotateTests(CiFixture):
    def test_r28_the_successor_keeps_the_identity_whoever_rotates(self):
        """R28 (CA-45): owner, name, projects, permissions as they are (here not a level), limits and quota family."""
        root, root_headers = self.root()
        for who, client, headers in (('owner', self.bea_client, self.headers), ('global administrator', root, root_headers)):
            for kind in ('legacy', 'ci'):
                with self.subTest(who=who, kind=kind):
                    family = self.seed()
                    old = self.seed(kind, limits='{"rate_burst":7}', quota_root_id=family['id'])
                    done = self.rotate(old['id'], {'ttl_days': 180}, client, headers)
                    self.assertEqual(done.status_code, 200, done.text)
                    self.assertRegex(done.json()['token'], TOKEN)
                    new, before = self.row(done.json()['id']), self.row(old['id'])
                    self.assertEqual(new['kind'], 'ci')
                    for column in ('actor_id', 'name', 'project_ids', 'scopes', 'limits', 'quota_root_id'):
                        self.assertEqual(new[column], before[column], column)
                    self.assertEqual((new['actor_id'], sorted(new['scopes'])), (self.bea, ['read', 'write']))
                    self.assertAlmostEqual(float(new['days']), 180, delta=0.01)
                    self.assertEqual(before['replaced_by'], new['id'])

    def test_r28_a_first_rotation_starts_the_family_in_the_old_key(self):
        old = self.seed()
        self.assertEqual(self.row(self.rotate(old['id']).json()['id'])['quota_root_id'], old['id'])

    def test_r28_ninety_days_by_default_and_any_other_validity_is_422(self):
        old = self.seed(expires_at='2999-01-01T00:00:00Z')
        before = self.keys()
        for days in (0, 1, 91, 366):
            self.refused(self.rotate(old['id'], {'ttl_days': days}), 422, 'invalid_key_expiry')
        self.assertEqual(self.keys(), before)
        self.assertAlmostEqual(float(self.row(self.rotate(old['id'], {'grace_seconds': 0}).json()['id'])['days']), 90, delta=0.01)

    def test_r28_a_key_with_admin_is_409_issue_a_new_token(self):
        root = self.root()
        for scopes in (('read', 'admin'), ('admin',)):
            with self.subTest(scopes=scopes):
                old = self.seed(scopes=scopes)
                before = self.keys()
                self.refused(self.rotate(old['id']), 409, 'conflict')
                self.refused(self.rotate(old['id'], None, *root), 409, 'conflict')
                self.assertEqual(self.keys(), before)
                self.assertIsNone(self.row(old['id'])['replaced_by'])
                self.assertEqual(self.with_key(old['token']), 200, 'it goes on working')

    def test_r29_an_application_and_a_service_are_409_for_the_owner_without_admin_and_the_global_administrator(self):
        root = self.root()
        ana, headers = self.session('ana')  # she reads p1 and administers nothing
        ana_id = self.count("SELECT id FROM memory.actors WHERE username='ana'")
        stranger = self.bea_client, self.headers  # she administers p1
        for kind, code in (('oauth', 'reconnect_required'), ('service', 'conflict')):
            with self.subTest(kind=kind):
                old = self.seed(kind, scopes=('read',), actor_id=ana_id)
                before = self.keys()
                self.refused(self.rotate(old['id'], None, ana, headers), 409, code)
                self.refused(self.rotate(old['id'], None, *root), 409, code)
                self.refused(self.rotate(old['id'], None, *stranger), 404, 'not_found')
                self.assertEqual(self.rotate(old['id'], None, *stranger).json()['error'], self.rotate('nobody', None, *stranger).json()['error'])
                self.assertEqual(self.keys(), before)

    def test_an_owner_without_admin_does_not_rotate_a_legacy_key(self):
        ana, headers = self.session('ana')
        old = self.seed(scopes=('read',), actor_id=self.count("SELECT id FROM memory.actors WHERE username='ana'"))
        self.refused(self.rotate(old['id'], None, ana, headers), 403, 'forbidden')

    def test_a_token_already_rotated_is_not_rotated_again(self):
        old = self.seed()
        actor = sign_in(self.auth, 'bea', '198.51.100.141')['actor']
        self.store.rotate_key(actor, old['id'])
        with self.assertRaises(Conflict):
            self.store.rotate_key(actor, old['id'])


class ContractTests(CiFixture):
    def test_r34_the_document_only_grows(self):
        document = self.app.openapi()
        given = document['components']['schemas']['KeyInput']
        self.assertEqual(sorted(given['required']), ['name', 'project_ids', 'scopes'], '`ttl_days` is optional in the document: the server asks for it with a 422')
        self.assertTrue(given['properties']['expires_at'].get('deprecated'))
        self.assertIn('ttl_days', given['properties'])
        self.assertIn('ttl_days', document['components']['schemas']['KeyRotation']['properties'])
        self.assertNotIn('required', document['components']['schemas']['KeyRotation'])
        self.assertIn('403', document['paths']['/v1/keys']['post']['responses'])


class WritersTests(unittest.TestCase):
    """R26: who may write a new row of `api_keys`, and with which prefix."""
    SERVER = Path(memory_platform.__file__).parent

    def found(self, pattern):
        places = set()
        for path in sorted(self.SERVER.glob('*.py')):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for inner in ast.walk(node):
                        if isinstance(inner, ast.Constant) and isinstance(inner.value, str) and re.search(pattern, inner.value, re.I):
                            places.add((path.name, node.name))
        return places

    def test_r26_only_these_issue_a_key(self):
        self.assertEqual(self.found(r'INSERT\s+INTO\s+(memory\.)?"?api_keys'), {('store_access.py', 'issue_token'), ('store_access.py', 'rotate_key'), ('store_access.py', 'issue_service_key')})

    def test_r26_only_the_service_writer_makes_an_mp_key(self):
        self.assertEqual(self.found(r'^mp_$'), {('store_access.py', 'issue_service_key')})

    def test_r26_the_server_has_no_create_key(self):
        for path in self.SERVER.glob('*.py'):
            self.assertNotRegex(path.read_text(encoding='utf-8'), r'def create_key\b', path.name)


if __name__ == '__main__':
    unittest.main()
