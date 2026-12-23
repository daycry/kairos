"""CA-25 (T-47, DC-03): the link that the operator leaves for the Google account of an address, used once by the callback of a login."""
import unittest

from memory_platform.tests.test_access_users import UsersFixture
from memory_platform.tests.test_oidc_flow import GoogleFixture


class PendingLinkFixture(GoogleFixture):
    """`zoe` has no identity: the operator promises her the account of zoe@example.com."""

    def setUp(self):
        super().setUp()
        self.zoe = self.store.create_user(self.admin, {'username': 'zoe', 'project_ids': ['p1'], 'scopes': ['read']})['id']
        self.stub.claims.update(sub='zoe-subject', email='zoe@example.com')

    def promise(self, email='zoe@example.com', user=None, lid='link', more=''):
        self.sql("INSERT INTO memory.pending_links(id,actor_id,email,created_by,expires_at) VALUES(%s,%s,%s,%s,clock_timestamp()+interval '1 hour')", lid, user or self.zoe, email, self.admin['id'])
        if more:
            self.sql(f'UPDATE memory.pending_links SET {more} WHERE id=%s', lid)

    def enter(self):
        self.browser.cookies.clear()
        return self.callback(self.start()['state']).headers['location']

    def who(self):
        return self.browser.get('/v1/auth/me').json()['actor']['username']

    def spent(self, lid='link'):
        return self.one('SELECT consumed_subject FROM memory.pending_links WHERE id=%s', lid)

    def identities(self, user=None):
        return self.one('SELECT count(*) FROM memory.actor_identities WHERE actor_id=%s', user or self.zoe)


class PendingLinkTests(PendingLinkFixture):
    def test_the_first_login_with_that_address_links_the_account_and_enters(self):
        self.promise()
        self.stub.claims['email'] = 'Zoe@Example.COM'
        self.assertEqual((self.enter(), self.who(), self.spent()), ('/app', 'zoe', 'zoe-subject'))
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute("SELECT actor_id,resource_id FROM memory.audit_events WHERE action='identity.linked'").fetchall(), [(self.zoe, self.zoe)])
        self.stub.claims['email'] = 'renamed@example.com'
        self.assertEqual((self.enter(), self.who()), ('/app', 'zoe'), 'from now on it is the subject that enters')

    def test_a_link_that_is_not_good_is_an_unknown_account(self):
        for number, spoil in enumerate(("revoked_at=clock_timestamp()", "consumed_at=clock_timestamp(),consumed_subject='other'", "expires_at=clock_timestamp()")):  # the expired one is still the open one of the address: last
            with self.subTest(spoil):
                self.promise(lid=str(number), more=spoil)
                self.assertEqual(self.enter(), '/login?error=access_denied')
        self.assertEqual((self.identities(), self.failures()), (0, 3))

    def test_another_address_does_not_use_it(self):
        self.promise('kim@example.com')
        for email in ('kin@example.com', '\u212aim@example.com', 'kim@example.com ', 'kim@example.com.invalid', '%@example.com', None, ['kim@example.com']):
            with self.subTest(email=email):
                self.stub.claims['email'] = email
                self.assertEqual(self.enter(), '/login?error=access_denied')
        self.stub.claims.update(email='kim@example.com', email_verified=False)
        self.assertEqual(self.enter(), '/login?error=email_unverified')
        self.assertEqual((self.identities(), self.spent()), (0, None))

    def test_a_disabled_user_does_not_enter_and_the_link_waits(self):
        self.promise()
        self.sql('UPDATE memory.actors SET disabled=true WHERE id=%s', self.zoe)
        self.assertEqual((self.enter(), self.identities(), self.spent()), ('/login?error=access_denied', 0, None))
        self.sql('UPDATE memory.actors SET disabled=false WHERE id=%s', self.zoe)
        self.assertEqual(self.enter(), '/app')

    def test_an_account_that_has_a_user_stays_with_it(self):
        self.promise()
        self.stub.claims['sub'] = 'test-subject'  # ana, whose address is now the one promised to zoe
        self.assertEqual((self.enter(), self.who(), self.spent(), self.identities()), ('/app', 'ana', None, 0))
        self.sql('UPDATE memory.actors SET disabled=true WHERE id=%s', self.ana)
        self.assertEqual((self.enter(), self.spent(), self.identities()), ('/login?error=access_denied', None, 0), 'nor does it become zoe when ana is disabled')


class PendingLinkRaceTests(PendingLinkFixture):
    run_pair, run_held, someone_waits_for_a_lock = UsersFixture.run_pair, UsersFixture.run_held, UsersFixture.someone_waits_for_a_lock

    def setUp(self):
        super().setUp()
        self.observer = self.psycopg.connect(self.dsn, autocommit=True)
        self.addCleanup(self.observer.close)
        self.promise()

    def login(self, sub):
        return lambda: bool(self.auth.google_login({'sub': sub, 'email': 'zoe@example.com'}, '192.0.2.9'))

    def test_two_accounts_with_the_address_at_once(self):
        self.assertEqual(self.run_pair(self.login('one'), self.login('two'), 'identity.linked'), (True, True, False))
        self.assertEqual((self.identities(), self.spent()), (1, 'one'))

    def test_one_account_twice(self):
        self.assertEqual(self.run_pair(self.login('one'), self.login('one'), 'identity.linked'), (True, True, True))
        self.assertEqual(self.identities(), 1)

    def test_the_user_is_disabled_at_the_same_time(self):
        disable = lambda: self.store.operator_set_disabled('zoe', True)['disabled']
        self.assertEqual(self.run_pair(disable, self.login('one'), 'user.disabled'), (True, True, False))
        self.assertEqual((self.identities(), self.spent()), (0, None))


if __name__ == '__main__':
    unittest.main()
