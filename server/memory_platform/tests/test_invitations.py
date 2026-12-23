"""CA-22 to CA-24 (T-46, T-47; DC-03): the invitations of the global administrator, with the simulated Google and a real PostgreSQL.

The token of an invitation is shown once, to whoever makes it; the database keeps its hash.
"""
import json
import unittest

from memory_platform import config
from memory_platform.auth import token_hash
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_oidc_flow import ORIGIN, GoogleFixture

ROUTE = '/v1/invitations'


class InvitationFixture(GoogleFixture):
    def setUp(self):
        super().setUp()
        self.root, self.csrf = self.signed_in('root-user')

    def signed_in(self, username):
        browser, login = self.client(), sign_in(self.auth, username)
        browser.cookies.set('memory_session', login['session_token'])
        return browser, {'Origin': ORIGIN, 'X-CSRF-Token': login['csrf_token']}

    def post(self, **body):
        return self.root.post(ROUTE, json=body, headers=self.csrf)

    def invite(self, **body):
        """`(id, token)` of a new invitation."""
        answer = self.post(**body)
        self.assertEqual(answer.status_code, 201, answer.text)
        return answer.json()['id'], answer.json()['url'].split('#')[1]

    def listed(self):
        answer = self.root.get(ROUTE)
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()['items']

    def revoke(self, iid):
        return self.root.delete(ROUTE + '/' + iid, headers=self.csrf)

    def events(self, action):
        with self.psycopg.connect(self.dsn) as c:
            return c.execute('SELECT actor_id,project_id,resource_id FROM memory.audit_events WHERE action=%s ORDER BY id', (action,)).fetchall()

    def everything_stored(self):
        with self.psycopg.connect(self.dsn) as c:
            tables = [row[0] for row in c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='memory' AND table_type='BASE TABLE'")]
            return '\n'.join(str(c.execute(f'SELECT jsonb_agg(to_jsonb(t)) FROM memory."{table}" t').fetchone()[0]) for table in tables)


class CreateTests(InvitationFixture):
    def test_the_link_is_shown_once_and_only_its_hash_is_stored(self):
        answer = self.post(email='New.Person@Example.com', grants=[{'project_id': 'p1', 'level': 'read_write'}])
        self.assertEqual(answer.status_code, 201, answer.text)
        made = answer.json()
        self.assertEqual(set(made), {'id', 'url', 'email', 'grants', 'expires_at'})
        self.assertRegex(made['url'], r'^https://kairos\.example\.com/app/invite#kinv_[A-Za-z0-9_-]{43}$')
        self.assertEqual((made['email'], made['grants']), ('new.person@example.com', [{'project_id': 'p1', 'level': 'read_write'}]))
        self.assertEqual(answer.headers['cache-control'], 'no-store')
        token = made['url'].split('#')[1]
        self.assertEqual(self.one('SELECT token_hash FROM memory.invitations WHERE id=%s', made['id']), token_hash(token))
        self.assertAlmostEqual(float(self.one('SELECT extract(epoch FROM expires_at-created_at) FROM memory.invitations')), 72 * 3600, delta=2)
        self.assertNotIn(token, self.everything_stored())
        self.assertNotIn(token, self.root.get(ROUTE).text)
        self.assertNotIn(token_hash(token), self.root.get(ROUTE).text)
        self.assertEqual(self.events('invitation.created'), [(self.admin['id'], None, made['id'])])
        self.assertEqual(json.loads(self.events('access.credential')[-1][2])['resource_id'], made['id'], 'the session that made it')

    def test_without_an_email_or_accesses(self):
        iid, _ = self.invite()
        item = self.listed()[0]
        self.assertEqual({k: item[k] for k in ('id', 'email', 'grants', 'status', 'created_by', 'used_at', 'used_by')},
                         {'id': iid, 'email': None, 'grants': [], 'status': 'pending', 'created_by': 'root-user', 'used_at': None, 'used_by': None})

    def test_only_a_session_of_the_global_administrator(self):
        iid, _ = self.invite()
        ana, headers = self.signed_in('ana')
        key = self.store.create_key(self.admin, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read', 'admin']})['token']
        manager = self.store.create_user(self.admin, {'username': 'manager', 'project_ids': ['p1'], 'scopes': ['read', 'admin']})
        self.assertTrue(manager)
        project_admin, project_headers = self.signed_in('manager')
        for name, browser, sent, status in (('ana', ana, headers, 403), ('an administrator of a project', project_admin, project_headers, 403),
                                            ('a key of the administrator', self.client(), {'Authorization': 'Bearer ' + key}, 403), ('nobody', self.client(), {'Origin': ORIGIN}, 401)):
            with self.subTest(name):
                self.assertEqual(browser.post(ROUTE, json={}, headers=sent).status_code, status)
                self.assertEqual(browser.get(ROUTE, headers=sent).status_code, status)
                self.assertEqual(browser.delete(ROUTE + '/' + iid, headers=sent).status_code, status)
                self.assertEqual(browser.delete(ROUTE + '/unknown', headers=sent).status_code, status, 'it does not say which ids exist')
        self.assertEqual(self.root.post(ROUTE, json={}, headers={'Origin': ORIGIN}).status_code, 403, 'the CSRF token')
        self.assertEqual([i['status'] for i in self.listed()], ['pending'])

    def test_the_capability_is_the_one_of_the_route(self):
        self.assertIn('invites.manage', self.root.get('/v1/auth/me').json()['capabilities']['actions'])
        ana, _ = self.signed_in('ana')
        self.assertNotIn('invites.manage', ana.get('/v1/auth/me').json()['capabilities']['actions'])

    def test_what_it_refuses_changes_nothing(self):
        p1 = {'project_id': 'p1', 'level': 'read'}
        for body, status, code in (({'grants': [{'project_id': 'missing', 'level': 'read'}]}, 404, 'not_found'), ({'grants': [p1, dict(p1, level='write')]}, 422, 'invalid_grants'),
                                   ({'grants': [dict(p1, level='admin')]}, 422, 'invalid_request'), ({'token': 'mine'}, 422, 'invalid_request'),
                                   *(({'email': bad}, 422, 'invalid_email') for bad in ('', 'person', 'a@b@example.com', 'a b@example.com', ' a@example.com', 'a@example.com\n', 'p\u00e9rson@example.com', '\u212aim@example.com'))):
            with self.subTest(body=body):
                answer = self.post(**body)
                self.assertEqual((answer.status_code, answer.json()['error']['code']), (status, code), answer.text)
        self.assertEqual(self.listed(), [])

    def test_without_google_there_is_no_invitation_that_nobody_could_accept(self):
        browser = self.client(self.application(public_url=''))
        browser.cookies.set('memory_session', self.root.cookies['memory_session'])
        answer = browser.post(ROUTE, json={}, headers=self.csrf)
        self.assertEqual((answer.status_code, answer.json()['error']['code']), (503, 'oidc_not_configured'))
        self.assertEqual(self.listed(), [])

    def test_each_one_spends_the_bucket_of_the_session(self):
        browser = self.client(self.application(rate_limit_per_minute=1, rate_limit_burst=3))
        browser.cookies.set('memory_session', self.root.cookies['memory_session'])
        self.assertEqual([browser.post(ROUTE, json={}, headers=self.csrf).status_code for _ in range(5)], [201, 201, 201, 429, 429])


class RevokeTests(InvitationFixture):
    def test_revoking(self):
        iid, _ = self.invite()
        self.assertEqual(self.revoke('unknown').status_code, 404)
        for _ in range(2):  # again changes nothing
            answer = self.revoke(iid)
            self.assertEqual((answer.status_code, answer.json()), (200, {'id': iid, 'revoked': True}))
        self.assertEqual([i['status'] for i in self.listed()], ['revoked'])
        self.assertEqual(self.events('invitation.revoked'), [(self.admin['id'], None, iid)])

    def test_the_list_says_what_each_one_is_worth(self):
        expired, revoked, live = (self.invite()[0] for _ in range(3))
        self.sql('UPDATE memory.invitations SET expires_at=clock_timestamp() WHERE id=%s', expired)
        self.revoke(revoked)
        self.assertEqual({i['id']: i['status'] for i in self.listed()}, {live: 'pending', revoked: 'revoked', expired: 'expired'})
        self.assertEqual(self.listed()[0]['id'], live, 'the ones that still work go first')
        self.sql("UPDATE memory.actors SET is_admin=true WHERE username='ana'")
        ana, _ = self.signed_in('ana')
        self.sql("UPDATE memory.actors SET is_admin=false WHERE username='root-user'")
        self.assertEqual({i['id']: i['status'] for i in ana.get(ROUTE).json()['items']}[live], 'suspended', 'whoever made it no longer administers')


class TtlTests(unittest.TestCase):
    def test_the_life_of_an_invitation_is_configurable_within_bounds(self):
        self.assertEqual(config.invite_ttl_setting({}), 72 * 3600)
        self.assertEqual(config.invite_ttl_setting({'MEMORY_INVITE_TTL': '3600'}), 3600)
        self.assertEqual(config.Settings('unused').invite_ttl, 72 * 3600)
        for bad in ('', '0', '299', '2592001', '72h', '-1', '\u0663600'):
            with self.subTest(bad), self.assertRaises(ValueError):
                config.invite_ttl_setting({'MEMORY_INVITE_TTL': bad})
        with self.assertRaises(ValueError):
            config.Settings('unused', invite_ttl=10)


if __name__ == '__main__':
    unittest.main()
