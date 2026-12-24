"""«Aplicaciones conectadas» (T-70; CA-43, CA-66, R32): what `GET /v1/keys` says of each credential, to whom, and what ending one does."""
import unittest

from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_ci_tokens import LEVELS, CiFixture
from memory_platform.tests.test_oauth_resource import URL, ResourceFixture

FIELDS = {'id', 'name', 'prefix', 'kind', 'client_id', 'client_name', 'owner', 'project_ids', 'scopes', 'created_at', 'expires_at', 'last_used_at', 'revoked_at'}


class AppsFixture(CiFixture):
    """ana reads p1 and p2 and has an application; bea administers p1 and has another; root-user is the global administrator."""
    def setUp(self):
        super().setUp()
        self.ana = self.count("SELECT id FROM memory.actors WHERE username='ana'")
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Project 2'})
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'p2','read')", (self.ana,))
        self.of_ana, self.of_bea = self.connect('ana', projects=['p1', 'p2']), self.connect('bea', name=None)
        self.ana_client, self.ana_headers = self.session('ana')

    def connect(self, username, projects=('p1',), scopes=('read',), client_id='mcp_synthetic', name='Ejemplo'):
        """What a sign-in with OAuth leaves: a token of the user for the application."""
        actor = sign_in(self.auth, username, '198.51.100.141')['actor']
        with self.store.transaction() as c:
            return self.store.issue_token(c, actor, 'oauth', name or client_id, list(projects), list(scopes), 90, client_id=client_id, client_name=name, resource=URL)

    def listed(self, client=None, query=''):
        response = (client or self.ana_client).get('/v1/keys' + query)
        self.assertEqual(response.status_code, 200, response.text)
        return {item['id']: item for item in response.json()['items']}

    def root(self):
        return self.session('root-user')


class ListTests(AppsFixture):
    def test_a_row_says_the_application_the_owner_and_nothing_else_of_the_token(self):
        row = self.listed()[self.of_ana['id']]
        self.assertEqual(set(row), FIELDS)
        self.assertEqual((row['kind'], row['client_id'], row['client_name'], row['project_ids'], row['scopes']), ('oauth', 'mcp_synthetic', 'Ejemplo', ['p1', 'p2'], ['read']))
        self.assertEqual(row['owner'], {'id': self.ana, 'username': 'ana'})
        self.assertEqual((row['last_used_at'], row['revoked_at']), (None, None))
        self.assertTrue(row['created_at'] and row['expires_at'])
        self.assertNotIn(self.of_ana['token'], self.ana_client.get('/v1/keys').text)
        self.assertIsNone(self.listed(self.bea_client)[self.of_bea['id']]['client_name'], 'an application may give no name')

    def test_r32_who_administers_a_project_does_not_see_what_its_members_connect(self):
        """R32: the list says which programs a person uses, and that is hers."""
        self.assertEqual(set(self.listed(self.bea_client)), {self.of_bea['id']})
        self.assertEqual(set(self.listed(self.bea_client, '?project_id=p1')), {self.of_bea['id']})
        self.assertEqual(set(self.listed()), {self.of_ana['id']})

    def test_r32_the_global_administrator_sees_every_one_with_its_owner(self):
        root, _ = self.root()
        rows = self.listed(root)
        self.assertEqual({key: rows[key]['owner']['username'] for key in (self.of_ana['id'], self.of_bea['id'])}, {self.of_ana['id']: 'ana', self.of_bea['id']: 'bea'})
        self.assertEqual({row['owner']['id'] for row in rows.values()}, {self.ana, self.bea})

    def test_r32_the_filter_only_narrows_what_is_already_seen(self):
        root, _ = self.root()
        self.assertEqual(set(self.listed(query='?project_id=p2')), {self.of_ana['id']})
        self.assertEqual(set(self.listed(root, '?project_id=p2')), {self.of_ana['id']})
        for unknown in ('p2', 'nowhere', '', 'P1', 'p1%00', '%27', '../p1'):  # p2 is not of bea: the same answer as one that does not exist
            with self.subTest(project=unknown):
                self.assertEqual(self.listed(self.bea_client, '?project_id=' + unknown), {})

    def test_permissions_that_are_no_level_are_listed_as_they_are(self):
        old = self.seed(scopes=('read', 'write'))
        row = self.listed(self.bea_client)[old['id']]
        self.assertEqual((row['kind'], sorted(row['scopes']), row['client_id'], row['client_name']), ('legacy', ['read', 'write'], None, None))

    def test_a_key_sees_what_it_saw(self):
        """A Bearer with `admin` lists the keys of its owner that it covers, as before; without it, 403."""
        with_admin, without = self.seed(scopes=('read', 'admin')), self.seed()
        self.assertEqual(set(self.listed_by(with_admin['token'])), {with_admin['id'], self.of_bea['id']})
        self.assertEqual(self.client().get('/v1/keys', headers=self.bearer(without['token'])).status_code, 403)

    def listed_by(self, token):
        return {item['id'] for item in self.client().get('/v1/keys', headers=self.bearer(token)).json()['items']}

    def test_the_contract_says_the_row_and_the_filter(self):
        contract = self.bea_client.app.openapi()
        operation = contract['paths']['/v1/keys']['get']
        self.assertEqual([(p['name'], p['in'], p['required']) for p in operation['parameters'] if p['in'] == 'query'], [('project_id', 'query', False)])
        reference = operation['responses']['200']['content']['application/json']['schema']['$ref'].rsplit('/', 1)[1]
        item = contract['components']['schemas'][reference]['properties']['items']['items']['$ref'].rsplit('/', 1)[1]
        self.assertEqual(set(contract['components']['schemas'][item]['properties']), FIELDS)

    def test_every_session_and_no_key_manages_its_applications(self):
        """`apps.manage`: «Aplicaciones conectadas» is in «Mi cuenta», for everybody."""
        for username in ('ana', 'bea', 'root-user'):
            self.assertIn('apps.manage', self.session(username)[0].get('/v1/auth/me').json()['capabilities']['actions'], username)
        key = self.seed(scopes=('read', 'admin'))
        self.assertNotIn('apps.manage', self.client().get('/v1/auth/me', headers=self.bearer(key['token'])).json()['capabilities']['actions'])


class RevokeTests(AppsFixture):
    def delete(self, key_id, client, headers):
        return client.delete('/v1/keys/' + key_id, headers=headers).status_code

    def test_the_owner_ends_its_own_without_administering_anything_and_nobody_else_does(self):
        eve = self.store.create_user(self.admin, {'username': 'eve', 'project_ids': ['p1'], 'scopes': ['read']})['id']
        self.assertTrue(eve)
        other = self.session('eve')
        self.assertIn(self.delete(self.of_ana['id'], *other), (403, 404))
        self.assertIsNone(self.row(self.of_ana['id'])['revoked_at'])
        self.assertEqual(self.delete(self.of_ana['id'], self.ana_client, self.ana_headers), 200)
        self.assertIsNotNone(self.listed()[self.of_ana['id']]['revoked_at'])

    def test_the_global_administrator_ends_any(self):
        self.assertEqual(self.delete(self.of_ana['id'], *self.root()), 200)
        self.assertIsNotNone(self.row(self.of_ana['id'])['revoked_at'])


class NextRequestTests(ResourceFixture):
    """With the address of the server set, where the token of an application is good."""
    def test_after_the_revocation_the_next_request_is_401(self):
        with self.store.transaction() as c:
            made, again = (self.store.issue_token(c, self.eva, 'oauth', 'Ejemplo', ['p1'], LEVELS['read'], 90, client_id='mcp_synthetic', client_name='Ejemplo', resource=URL) for _ in range(2))
        read = lambda token: self.chain.get('/v1/projects', headers={'Authorization': 'Bearer ' + token}).status_code
        self.assertEqual((read(made['token']), read(again['token'])), (200, 200), 'R33: signing in again does not end the earlier token')
        self.store.revoke_key(self.eva, made['id'])
        self.assertEqual((read(made['token']), read(again['token'])), (401, 200))


if __name__ == '__main__':
    unittest.main()
