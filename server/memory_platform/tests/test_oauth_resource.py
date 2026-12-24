"""T-57 (CA-35, CA-36, DC-07): a token issued by OAuth is a key bound to the address of this server. One issued for another address is refused exactly as a token nobody issued;
the keys of always do not look at it. A token is stored, limited, audited and revoked as a key."""
import unittest

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import oauth_routes
from memory_platform.app import create_app
from memory_platform.auth import Auth, token_hash
from memory_platform.config import Settings
from memory_platform.errors import Forbidden, MemoryError, NotFound
from memory_platform.store_auth import key_alerts
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.chain_harness import ChainClient
from memory_platform.tests.test_access_users import ORIGIN, UsersFixture

URL = 'https://kairos.example.com'
ACCEPT = {'Accept': 'application/json, text/event-stream'}
CALL = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'projects', 'arguments': {}}}
READ_WRITE = ['publish', 'read', 'validate', 'write']
WRITE = ['publish', 'validate', 'write']


class ResourceFixture(UsersFixture):
    def setUp(self):
        super().setUp()
        self.store.create_user(self.admin, {'username': 'eva', 'project_ids': ['p1'], 'scopes': [*READ_WRITE, 'admin']})
        self.eva = sign_in(self.auth, 'eva', '198.51.100.9')['actor']
        self.chain = self.server(URL)

    def server(self, public_url):
        """The application and kairos-mcp in front of it, with the `Auth` that `create_app` builds from the settings."""
        client = ChainClient(create_app(Settings(self.dsn, allowed_origins=(ORIGIN, 'http://localhost:8790'), public_url=public_url), store=self.store),
                             base_url='http://localhost:8790', public_url=public_url)
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        return client

    def issue(self, kind='oauth', resource=URL, scopes=('read',), ttl_days=90, actor=None, projects=('p1',), **extra):
        given = {'client_id': 'kairos-mem', 'client_name': 'Kairos Mem', 'resource': resource} if kind == 'oauth' else {}
        with self.store.transaction() as c:
            return self.store.issue_token(c, actor or self.eva, kind, 'Kairos Mem', list(projects), list(scopes), ttl_days, **{**given, **extra})

    def answers(self, token, chain=None):
        """(status, body without the request id, WWW-Authenticate) of the three doors."""
        chain, sent = chain or self.chain, {'Authorization': 'Bearer ' + token}
        found = {'/v1': chain.get('/v1/projects', headers=sent), 'internal /mcp': chain.server_mcp.post('/mcp/', headers={**sent, **ACCEPT}, json=CALL),
                 'kairos-mcp': chain.post('/mcp/', headers={**sent, **ACCEPT}, json=CALL)}
        return {door: (answer.status_code, {**answer.json(), 'request_id': ''}, answer.headers.get('www-authenticate')) for door, answer in found.items()}

    def statuses(self, token, chain=None):
        return [answer[0] for answer in self.answers(token, chain).values()]


class ResourceTests(ResourceFixture):
    def test_the_two_names_of_this_server_open_the_three_doors(self):
        for resource in (URL, URL + '/mcp'):
            with self.subTest(resource=resource):
                self.assertEqual(self.statuses(self.issue(resource=resource)['token']), [200, 200, 200])

    def test_a_token_of_another_resource_is_the_same_as_one_nobody_issued(self):
        unknown = self.answers('mpo_' + 'x' * 43)
        self.assertEqual([answer[0] for answer in unknown.values()], [401, 401, 401])
        self.assertIn('error="invalid_token"', unknown['/v1'][2])
        self.assertIn('error="invalid_token"', unknown['kairos-mcp'][2])
        for resource in ('https://other.example.com', URL + '/', URL + '/v1', URL + '/mcp/', URL + '.evil.example', URL.upper(), URL.replace('https', 'http'), '%'):
            with self.subTest(resource=resource):
                self.assertEqual(self.answers(self.issue(resource=resource)['token']), unknown)
        token = self.issue()
        self.observer.execute('UPDATE memory.api_keys SET resource=NULL WHERE id=%s', (token['id'],))
        self.assertEqual(self.answers(token['token']), unknown, 'a token without a resource is not one for everywhere')

    def test_a_refused_token_leaves_no_use(self):
        token = self.issue(resource='https://other.example.com')
        self.statuses(token['token'])
        self.assertIsNone(self.count('SELECT last_used_at FROM memory.api_keys WHERE id=%s', token['id']))

    def test_a_server_with_another_address_or_none_refuses_it_and_keeps_every_other_key(self):
        token, ci = self.issue()['token'], self.issue('ci')['token']
        legacy = self.store.create_key(self.eva, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read']})['token']
        self.assertTrue(legacy.startswith('mp_'))
        for public_url in ('https://moved.example.com', ''):
            chain = self.server(public_url)
            with self.subTest(public_url=public_url):
                self.assertEqual(self.statuses(token, chain), [401, 401, 401])
                for other in (ci, legacy):
                    self.assertEqual(self.statuses(other, chain), [200, 200, 200])

    def test_an_auth_that_was_not_told_its_resources_accepts_none(self):
        token = self.issue()['token']
        with self.assertRaises(MemoryError) as refused:
            Auth(self.store).authenticate_bearer(token)
        self.assertEqual(refused.exception.status_code, 401)
        self.assertEqual(oauth_routes.resources(''), ())
        self.assertEqual(oauth_routes.resources(URL), (URL, URL + '/mcp'))


class IssueTests(ResourceFixture):
    def row(self, key_id):
        cursor = self.observer.execute('SELECT * FROM memory.api_keys WHERE id=%s', (key_id,))
        return dict(zip([column.name for column in cursor.description], cursor.fetchone()))

    def test_only_the_hash_is_kept_with_what_the_token_is_for(self):
        issued = self.issue(scopes=READ_WRITE, ttl_days=180, grant_id='g1')
        self.assertRegex(issued['token'], r'^mpo_[A-Za-z0-9_-]{43}$')
        row = self.row(issued['id'])
        self.assertEqual((row['token_hash'], row['prefix'], row['kind'], row['client_id'], row['client_name'], row['resource'], row['grant_id'], row['actor_id']),
                         (token_hash(issued['token']), issued['token'][:10], 'oauth', 'kairos-mem', 'Kairos Mem', URL, 'g1', self.eva['id']))
        self.assertEqual((row['project_ids'], sorted(row['scopes'])), (['p1'], READ_WRITE))
        self.assertAlmostEqual((row['expires_at'] - row['created_at']).total_seconds(), 180 * 86400, delta=60)
        self.assertNotIn(issued['token'], str(row))
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE resource_id LIKE %s", '%' + issued['token'][4:] + '%'), 0)

    def test_it_is_audited_as_a_key(self):
        issued = self.issue()
        key = self.store.create_key(self.eva, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read']})

        def events(key_id):
            return [(action, actor) for action, actor in self.observer.execute("SELECT action,actor_id FROM memory.audit_events WHERE resource_id LIKE %s ORDER BY action", ('%' + key_id + '%',)).fetchall()]
        self.assertEqual(events(issued['id']), [('access.credential', self.eva['id']), ('key.created', self.eva['id'])])
        self.assertEqual(events(issued['id']), events(key['id']))

    def test_the_token_of_an_approved_grant_is_issued_without_a_session(self):
        # `/oauth/token` has the user that approved and no credential of it (DC-06, step 4)
        issued = self.issue(actor={'id': self.eva['id'], 'credential_type': 'bootstrap'})
        self.assertEqual(self.statuses(issued['token']), [200, 200, 200])

    def test_it_never_gives_more_than_who_issues_it_has(self):
        ana = sign_in(self.auth, 'ana', '198.51.100.10')['actor']
        cases = ((Forbidden, dict(kind='ci', actor=ana)), (Forbidden, dict(actor=ana, scopes=WRITE)), (Forbidden, dict(actor=ana, scopes=READ_WRITE)), (Forbidden, dict(actor=ana, scopes=['admin'])),
                 (Forbidden, dict(actor=ana, scopes=[])), (NotFound, dict(projects=['other'])), (NotFound, dict(projects=['p1', 'other'])), (Forbidden, dict(projects=[])),
                 (NotFound, dict(kind='ci', projects=['other'])), (Forbidden, dict(kind='ci', projects=[])))
        for refusal, given in cases:
            with self.subTest(given=given), self.assertRaises(refusal):
                self.issue(**given)
        self.assertEqual(self.count("SELECT count(*) FROM memory.api_keys WHERE kind<>'legacy'"), 0)

    def test_a_member_connects_an_agent_without_being_an_administrator(self):
        # CA-34: the permissions of the level on each project are enough. What a token hands out stays with its user; a `ci` token is for a machine and needs `admin`, as a key
        ana = sign_in(self.auth, 'ana', '198.51.100.10')['actor']
        self.assertEqual(self.observer.execute('SELECT array_agg(permission) FROM memory.project_grants WHERE actor_id=%s', (ana['id'],)).fetchone()[0], ['read'])
        for actor in (ana, {'id': ana['id'], 'credential_type': 'bootstrap'}):
            with self.subTest(credential=actor['credential_type']):
                self.assertEqual(self.statuses(self.issue(actor=actor)['token']), [200, 200, 200])

    def test_a_project_it_does_not_see_is_one_that_does_not_exist(self):
        refused = []
        self.store.create_project(self.admin, {'id': 'hidden', 'title': 'Hidden'})
        for project in ('hidden', 'nobody-made-it'):
            with self.assertRaises(NotFound) as caught:
                self.issue(projects=[project])
            refused.append((caught.exception.code, caught.exception.message))
        self.assertEqual(refused[0], refused[1])

    def test_a_key_issues_no_token(self):
        key = self.store.create_key(self.eva, {'name': 'k', 'project_ids': ['p1'], 'scopes': [*READ_WRITE, 'admin']})
        with self.assertRaises(Forbidden):
            self.issue(actor=self.auth.authenticate_bearer(key['token']))

    def test_a_token_issues_no_key(self):
        sent = {'Authorization': 'Bearer ' + self.issue(scopes=READ_WRITE)['token']}
        self.assertEqual(self.chain.request('POST', '/v1/keys', headers=sent, json={'name': 'k', 'project_ids': ['p1'], 'scopes': ['read']}).status_code, 403)

    def test_the_permissions_are_a_level_and_the_validity_one_of_three(self):
        for scopes in (['admin'], [*READ_WRITE, 'admin'], ['read', 'write']):
            with self.subTest(scopes=scopes), self.assertRaises(MemoryError) as refused:
                self.issue(scopes=scopes)
            self.assertEqual((refused.exception.code, refused.exception.status_code), ('invalid_level', 422))
        for days in (0, 1, 91, 3650, None, '90'):
            with self.subTest(days=days), self.assertRaises(MemoryError) as refused:
                self.issue(ttl_days=days)
            self.assertEqual((refused.exception.code, refused.exception.status_code), ('invalid_key_expiry', 422))

    def test_an_oauth_token_needs_its_client_and_its_resource(self):
        for kind, extra in (('oauth', {'resource': None}), ('oauth', {'client_id': None}), ('legacy', {}), ('service', {})):
            with self.subTest(kind=kind, extra=extra), self.assertRaises(ValueError):
                self.issue(kind, **extra)


class LifeTests(ResourceFixture):
    def test_auth_me_says_what_the_token_is(self):
        issued = self.issue()
        key = self.chain.get('/v1/auth/me', headers={'Authorization': 'Bearer ' + issued['token']}).json()['key']
        self.assertEqual({name: key[name] for name in ('id', 'kind', 'client_name', 'project_ids', 'scopes', 'prefix')},
                         {'id': issued['id'], 'kind': 'oauth', 'client_name': 'Kairos Mem', 'project_ids': ['p1'], 'scopes': ['read'], 'prefix': issued['token'][:10]})
        self.assertNotIn(issued['token'], str(key))

    def test_it_has_the_limits_of_a_key(self):
        for kind in ('oauth', 'ci'):
            issued = self.issue(kind)
            self.store.set_key_limits(issued['id'], {'rate_per_minute': 1, 'rate_burst': 1})
            with self.subTest(kind=kind):
                self.assertEqual([self.chain.get('/v1/projects', headers={'Authorization': 'Bearer ' + issued['token']}).status_code for _ in range(2)], [200, 429])

    def test_it_is_revoked_as_a_key(self):
        issued = self.issue()
        self.assertIn(issued['id'], [key['id'] for key in self.store.list_keys(self.eva)])
        self.store.revoke_key(self.eva, issued['id'])
        self.assertEqual(self.statuses(issued['token']), [401, 401, 401])

    def test_it_is_not_rotated(self):
        # a rotation would give an `mp_` key, which no resource bounds
        issued = self.issue()
        with self.assertRaises(MemoryError) as refused:
            self.store.rotate_key(self.eva, issued['id'])
        self.assertEqual((refused.exception.code, refused.exception.status_code), ('reconnect_required', 409))
        self.assertEqual(key_alerts(self.store, self.eva, [issued['id']]), (set(), set()), 'and the summary of the portal does not offer it')
        self.assertEqual(self.statuses(issued['token']), [200, 200, 200])


if __name__ == '__main__':
    unittest.main()
