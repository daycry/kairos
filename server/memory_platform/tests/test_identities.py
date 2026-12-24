"""CA-20 (T-44): `GET /v1/auth/identities`, the Google accounts linked to the user who asks, and only to that user."""
from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import oidc
from memory_platform.errors import Forbidden, Unauthorized
from memory_platform.tests.accounts import link
from memory_platform.tests.test_access_users import UsersFixture

ROUTE = '/v1/auth/identities'


class IdentitiesTests(UsersFixture):
    def setUp(self):
        super().setUp()
        for username in ('root-user', 'bea'):
            link(self.store, username)
        self.observer.execute("UPDATE memory.actor_identities SET email=split_part(subject,'subject-of-',2)||'@example.invalid'")

    def another(self, subject, actor_id, email=None):
        self.observer.execute("INSERT INTO memory.actor_identities(issuer,subject,actor_id,email,created_at) VALUES(%s,%s,%s,%s,clock_timestamp()+interval '1 minute')", (oidc.ISSUER, subject, actor_id, email))

    def test_a_user_sees_its_own_identities_and_no_other(self):
        self.another('second-of-bea', self.bea)
        bea, _ = self.session()
        root, _ = self.root()
        answer = bea.get(ROUTE)
        self.assertEqual(answer.status_code, 200, answer.text)
        items = answer.json()['items']
        self.assertEqual([item['email'] for item in items], ['bea@example.invalid', None], 'the oldest first')
        self.assertTrue(all(set(item) == {'email', 'created_at', 'last_login_at'} for item in items), items)
        self.assertTrue(items[0]['last_login_at'])
        self.assertIsNone(items[1]['last_login_at'])
        for hidden in ('subject-of-', 'second-of-', 'root-user', self.bea):
            self.assertNotIn(hidden, answer.text)
        self.assertEqual([item['email'] for item in root.get(ROUTE).json()['items']], ['root-user@example.invalid'], 'not even the administrator sees the ones of others here')

    def test_nothing_in_the_request_chooses_the_user(self):
        bea, _ = self.session()
        for query in ('?user_id=' + self.admin['id'], '?actor_id=' + self.admin['id']):
            self.assertEqual([item['email'] for item in bea.get(ROUTE + query).json()['items']], ['bea@example.invalid'])

    def test_a_key_and_nobody_are_refused(self):
        key = self.store.create_key(self.admin, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read', 'admin']})['token']
        self.assertEqual(self.client().get(ROUTE).status_code, 401)
        self.assertEqual(self.client().get(ROUTE, headers={'Authorization': 'Bearer ' + key}).status_code, 403)
        with self.assertRaises(Forbidden):
            self.store.list_own_identities(self.auth.authenticate_bearer(key))

    def test_a_closed_session_and_a_disabled_user_get_401(self):
        bea, _ = self.session()
        actor = self.auth.authenticate_session(bea.cookies.get('memory_session'))
        self.observer.execute('UPDATE memory.actors SET disabled=true WHERE id=%s', (self.bea,))
        self.assertEqual(bea.get(ROUTE).status_code, 401)
        with self.assertRaises(Unauthorized):
            self.store.list_own_identities(actor)
