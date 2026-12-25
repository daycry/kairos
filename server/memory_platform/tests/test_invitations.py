"""CA-22 to CA-24 (T-46, T-47; DC-03): the invitations of the global administrator, with the simulated Google and a real PostgreSQL.

The token of an invitation is shown once, to whoever makes it; the database keeps its hash. The races use two connections and see the wait of the second one in `pg_stat_activity`.
"""
import json
import unittest
from unittest.mock import patch

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import config
from memory_platform.auth import Auth, token_hash
from memory_platform.errors import Conflict, Forbidden, MemoryError
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_access_users import UsersFixture
from memory_platform.tests.test_oidc_flow import ORIGIN, GoogleFixture

ROUTE = '/v1/invitations'


class InvitationFixture(GoogleFixture):
    def setUp(self):
        super().setUp()
        self.root, self.csrf = self.signed_in('root-user')

    def signed_in(self, username):
        browser, login = self.client(), sign_in(self.auth, username)
        browser.cookies.set('__Host-memory_session', login['session_token'])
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

    def google(self, email, sub='new-subject', **claims):
        self.stub.claims.update(sub=sub, email=email, **claims)

    def accept(self, token, browser=None):
        """Where the callback of Google leaves the browser, after the link of the invitation."""
        return self.callback(self.start(browser, purpose='invitation', invitation_token=token, return_to='/app')['state'], browser).headers['location']

    def users(self):
        return self.one('SELECT count(*) FROM memory.actors')

    def status(self, iid):
        return next(item['status'] for item in self.listed() if item['id'] == iid)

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
        browser.cookies.set('__Host-memory_session', self.root.cookies['__Host-memory_session'])
        answer = browser.post(ROUTE, json={}, headers=self.csrf)
        self.assertEqual((answer.status_code, answer.json()['error']['code']), (503, 'oidc_not_configured'))
        self.assertEqual(self.listed(), [])
        ana, headers = self.signed_in('ana')
        browser.cookies.set('__Host-memory_session', ana.cookies['__Host-memory_session'])
        self.assertEqual(browser.post(ROUTE, json={}, headers=headers).status_code, 403, 'only the administrator learns that there is no Google client')

    def test_its_life_is_the_one_of_the_settings(self):
        self.root = self.client(self.application(invite_ttl=3600))
        login = sign_in(self.auth, 'root-user')
        self.root.cookies.set('__Host-memory_session', login['session_token'])
        self.csrf = {'Origin': ORIGIN, 'X-CSRF-Token': login['csrf_token']}
        iid, _ = self.invite()
        self.assertAlmostEqual(float(self.one('SELECT extract(epoch FROM expires_at-created_at) FROM memory.invitations WHERE id=%s', iid)), 3600, delta=2)

    def test_each_one_spends_the_bucket_of_the_session(self):
        browser = self.client(self.application(rate_limit_per_minute=1, rate_limit_burst=3))
        browser.cookies.set('__Host-memory_session', self.root.cookies['__Host-memory_session'])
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


class AcceptTests(InvitationFixture):
    def test_a_new_person_gets_an_account_its_own_project_and_the_accesses(self):
        iid, token = self.invite(email='New.Person@example.com', grants=[{'project_id': 'p1', 'level': 'read'}])
        self.google('New.Person@Example.com', name='New   Person\u202e\n')
        self.assertEqual(self.accept(token), '/app')
        me = self.browser.get('/v1/auth/me').json()
        self.assertEqual((me['actor']['username'], me['actor'].get('is_admin', False)), ('new.person@example.com', False))
        [personal] = [p for p in self.browser.get('/v1/projects').json()['projects'] if p['id'] != 'p1']
        self.assertRegex(personal['id'], '^personal-[0-9a-f]{8}$')
        self.assertEqual(personal['title'], 'Personal de New Person')
        projects = me['capabilities']['projects']
        self.assertEqual((projects['p1']['permissions'], sorted(projects[personal['id']]['permissions'])), (['read'], ['publish', 'read', 'validate', 'write']))
        self.assertEqual(me['capabilities']['project_quota']['used'], 0, 'the personal project is outside the quota')
        user_id = me['actor']['id']
        with self.psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute('SELECT personal,owner_actor_id FROM memory.projects WHERE id=%s', (personal['id'],)).fetchone(), (True, user_id))
            self.assertEqual(c.execute('SELECT permission FROM memory.project_grants WHERE project_id=%s ORDER BY permission', (personal['id'],)).fetchall(),
                             [('admin',), ('publish',), ('read',), ('validate',), ('write',)])
            self.assertEqual(c.execute("SELECT issuer,subject,email,last_login_at IS NOT NULL FROM memory.actor_identities WHERE actor_id=%s", (user_id,)).fetchall(),
                             [('https://accounts.google.com', 'new-subject', 'new.person@example.com', True)])
            self.assertEqual(c.execute('SELECT password_hash,is_admin FROM memory.actors WHERE id=%s', (user_id,)).fetchone(), ('!external', False))
        [item] = self.listed()
        self.assertEqual((item['status'], item['used_by']), ('used', 'new.person@example.com'))
        self.assertEqual(self.events('invitation.accepted'), [(user_id, None, iid)])
        self.assertEqual(self.revoke(iid).status_code, 409, 'the account exists: it is disabled, not uninvited')
        self.browser.cookies.clear()
        self.assertEqual(self.callback(self.start()['state']).headers['location'], '/app', 'and it enters again as any other user')

    def test_the_title_of_the_project_is_text_of_a_third_party(self):
        for number, (name, title) in enumerate(((None, 'Personal de person0'), (7, 'Personal de person1'), ('  \u202e ', 'Personal de person2'), ('n' * 5000, 'Personal de ' + 'n' * 120),
                                                ('password=hunter2-synthetic', 'Personal'))):
            with self.subTest(title):
                self.google('person%d@example.com' % number, 'subject-%d' % number, name=name)
                self.assertEqual(self.accept(self.invite()[1], self.client()), '/app')
                self.assertEqual(self.one('SELECT p.title FROM memory.projects p JOIN memory.actors a ON a.id=p.owner_actor_id WHERE a.username=%s', 'person%d@example.com' % number), title)

    def test_an_invitation_that_is_not_good_creates_nothing(self):
        self.google('new.person@example.com')
        before = self.users()
        for name, spoil in (('used', 'used_at=clock_timestamp()'), ('revoked', 'revoked_at=clock_timestamp()'), ('72 hours later', "created_at=created_at-interval '72 hours',expires_at=expires_at-interval '72 hours'")):
            with self.subTest(name):
                iid, token = self.invite()
                state = self.start(purpose='invitation', invitation_token=token)['state']
                self.sql(f'UPDATE memory.invitations SET {spoil} WHERE id=%s', iid)
                self.assertEqual(self.callback(state).headers['location'], '/login?error=invitation_invalid', 'while the person was at Google')
                answer = self.ask(purpose='invitation', invitation_token=token)
                self.assertEqual((answer.status_code, answer.json()['error']['code']), (403, 'invitation_invalid'), 'before going to Google')
        for body in ({}, {'invitation_token': 'kinv_unknown'}, {'invitation_token': None}):
            answer = self.ask(purpose='invitation', **body)
            self.assertEqual((answer.status_code, answer.json()['error']['code']), (403, 'invitation_invalid'))
        self.assertEqual((self.users(), self.failures()), (before, 0), 'and none of it blocks the IP')

    def test_another_account_does_not_spend_it(self):
        iid, token = self.invite(email='kim@example.com')
        for wrong in ('kin@example.com', '\u212aim@example.com', 'kim@example.com.invalid', None):  # the second one is a Kelvin sign, a `k` in lower case
            with self.subTest(wrong):
                self.google(wrong)
                self.assertIn(self.accept(token), ('/login?error=invitation_other_account', '/login?error=invitation_invalid'))
                self.assertEqual(self.status(iid), 'pending')
        self.assertEqual(self.users(), 2)
        self.google('KIM@Example.com')
        self.assertEqual(self.accept(token), '/app')

    def test_a_google_account_that_already_has_a_user_is_told_so_and_spends_nothing(self):
        iid, token = self.invite()
        for state in ('active', 'disabled'):
            with self.subTest(state):
                self.sql("UPDATE memory.actors SET disabled=%s WHERE username='ana'", state == 'disabled')
                sessions = self.sessions()
                self.google('user@example.com', 'test-subject')
                self.assertEqual(self.accept(token), '/login?error=already_registered')
                self.assertEqual((self.sessions(), self.status(iid), self.users(), self.failures()), (sessions, 'pending', 2, 0))

    def test_the_name_of_another_user_is_never_taken(self):
        self.sql("INSERT INTO memory.actors(id,username,password_hash) VALUES('other','Taken@Example.com','!external')")
        iid, token = self.invite(email='taken@example.com')
        self.google('taken@example.com')
        self.assertEqual(self.accept(token), '/login?error=invitation_invalid', 'the answer does not say that the user exists')
        self.assertEqual(self.status(iid), 'pending')
        self.assertEqual(self.one("SELECT count(*) FROM memory.actor_identities WHERE actor_id='other'"), 0)

    def test_it_never_uses_the_link_that_the_operator_left_for_that_address(self):
        self.sql("INSERT INTO memory.pending_links(id,actor_id,email,created_by,expires_at) VALUES('l',%s,'new@example.com',%s,clock_timestamp()+interval '1 hour')", self.admin['id'], self.admin['id'])
        _, token = self.invite()
        self.google('new@example.com')
        self.assertEqual(self.accept(token), '/app')
        self.assertEqual(self.browser.get('/v1/auth/me').json()['actor']['username'], 'new@example.com', 'a new user, not the administrator')
        self.assertIsNone(self.one('SELECT consumed_at FROM memory.pending_links'))

    def test_an_access_that_whoever_invited_can_no_longer_give_is_left_out(self):
        self.store.create_project(self.admin, {'id': 'gone', 'title': 'Gone'})
        iid, token = self.invite(grants=[{'project_id': 'gone', 'level': 'read'}, {'project_id': 'p1', 'level': 'write'}])
        self.sql("DELETE FROM memory.projects WHERE id='gone'")
        self.google('new@example.com')
        self.assertEqual(self.accept(token), '/app')
        me = self.browser.get('/v1/auth/me').json()
        self.assertEqual(me['capabilities']['projects']['p1']['permissions'], ['publish', 'validate', 'write'])
        self.assertEqual(self.events('invitation.grant_omitted'), [(me['actor']['id'], 'gone', iid)])

    def test_the_invitations_of_an_administrator_that_no_longer_is_open_nothing(self):
        iid, token = self.invite()
        self.google('new@example.com')
        for column, spoiled in (('disabled', True), ('is_admin', False)):
            with self.subTest(column):
                self.sql(f"UPDATE memory.actors SET {column}=%s WHERE username='root-user'", spoiled)
                self.assertEqual(self.accept(token), '/login?error=invitation_invalid')
                self.sql(f"UPDATE memory.actors SET {column}=%s WHERE username='root-user'", not spoiled)
                self.assertEqual(self.status(iid), 'pending')
        self.assertEqual(self.accept(token), '/app')

    def test_a_failure_at_the_end_leaves_nothing_behind(self):
        iid, token = self.invite()
        self.google('new@example.com')
        before = self.users()
        with patch.object(Auth, '_open_session', side_effect=RuntimeError('synthetic')):
            self.assertEqual(self.accept(token), '/login?error=service_unavailable')
        self.assertEqual((self.users(), self.status(iid), self.one('SELECT count(*) FROM memory.projects')), (before, 'pending', 1))
        self.assertEqual(self.accept(token), '/app')

    def test_the_token_is_in_no_log_and_no_answer(self):
        with self.assertLogs(level='DEBUG') as logs:
            _, token = self.invite(email='new@example.com')
            self.google('other@example.com')
            answers = [self.accept(token)]
            self.google('new@example.com')
            answers.append(self.accept(token))
            answers.append(self.ask(purpose='invitation', invitation_token=token).text)
            answers.append(self.root.get('/v1/invitations').text)
        for value in (token, token_hash(token)):
            self.assertNotIn(value, '\n'.join(logs.output + answers))
        self.assertNotIn('new@example.com', '\n'.join(logs.output))
        self.assertNotIn(token, self.everything_stored())


class AcceptRaceTests(InvitationFixture):
    """Two transactions, `first` stopped with its transaction open until `second` waits for a lock of it."""
    run_pair, run_held, someone_waits_for_a_lock = UsersFixture.run_pair, UsersFixture.run_held, UsersFixture.someone_waits_for_a_lock

    def setUp(self):
        super().setUp()
        self.observer = self.psycopg.connect(self.dsn, autocommit=True)
        self.addCleanup(self.observer.close)

    def joins(self, sub, email, iid):
        def call():
            try:
                return bool(self.auth.google_login({'sub': sub, 'email': email}, '192.0.2.9', iid))
            except MemoryError as error:
                return error.code
        return call

    def test_two_people_with_one_invitation(self):
        iid, _ = self.invite()
        out = self.run_pair(self.joins('one', 'one@example.com', iid), self.joins('two', 'two@example.com', iid), 'invitation.accepted')
        self.assertEqual(out, (True, True, 'invitation_invalid'))
        self.assertEqual(self.users(), 3)

    def test_one_person_twice(self):
        for name, ids in (('one invitation', [self.invite()[0]] * 2), ('two invitations', [self.invite()[0], self.invite()[0]])):
            with self.subTest(name):
                sub, before = name, self.users()
                out = self.run_pair(self.joins(sub, sub[:3] + '@example.com', ids[0]), self.joins(sub, sub[:3] + '@example.com', ids[1]), 'invitation.accepted')
                self.assertEqual(out, (True, True, 'already_registered'))
                self.assertEqual(self.users(), before + 1)

    def test_two_accounts_with_one_address(self):
        first, second = self.invite()[0], self.invite()[0]
        out = self.run_pair(self.joins('one', 'same@example.com', first), self.joins('two', 'same@example.com', second), 'invitation.accepted')
        self.assertEqual(out, (True, True, 'invitation_invalid'))
        self.assertEqual((self.users(), self.status(second)), (3, 'pending'))

    def test_a_revocation_at_the_same_time(self):
        iid, _ = self.invite()
        waited, accepted, revoked = self.run_pair(self.joins('one', 'one@example.com', iid), lambda: self.store.revoke_invitation(self.admin, iid), 'invitation.accepted')
        self.assertEqual((waited, accepted, type(revoked)), (True, True, Conflict), 'the revocation says that it came late')
        iid, _ = self.invite()
        out = self.run_pair(lambda: self.store.revoke_invitation(self.admin, iid)['revoked'], self.joins('two', 'two@example.com', iid), 'invitation.revoked')
        self.assertEqual(out, (True, True, 'invitation_invalid'))
        self.assertEqual(self.users(), 3)

    def test_whoever_invited_is_disabled_at_the_same_time(self):
        self.sql("UPDATE memory.actors SET is_admin=true WHERE username='ana'")
        disable = lambda: self.store.operator_set_disabled('root-user', True)['disabled']
        iid, other = self.invite()[0], self.invite()[0]
        self.assertEqual(self.run_pair(self.joins('one', 'one@example.com', iid), disable, 'invitation.accepted'), (True, True, True), 'accepted first: it stands')
        self.store.operator_set_disabled('root-user', False)
        self.assertEqual(self.run_pair(disable, self.joins('two', 'two@example.com', other), 'user.disabled'), (True, True, 'invitation_invalid'))
        self.assertEqual(self.users(), 3)

    def test_whoever_invites_or_revokes_loses_the_role_at_the_same_time(self):
        self.sql("UPDATE memory.actors SET is_admin=true WHERE username='ana'")
        iid, _ = self.invite()
        actor = sign_in(self.auth, 'root-user')['actor']
        withdraw = lambda: self.store.operator_set_admin('root-user', False)['administrator']
        for name, change in (('creating', lambda: self.store.create_invitation(actor)), ('revoking', lambda: self.store.revoke_invitation(actor, iid))):
            with self.subTest(name):
                waited, withdrawn, refused = self.run_pair(withdraw, change, 'user.admin_withdrawn')
                self.assertEqual((waited, withdrawn, type(refused)), (True, False, Forbidden))
                self.store.operator_set_admin('root-user', True)
                self.assertEqual([i['status'] for i in self.listed()], ['pending'], 'neither made nor revoked')

    def test_a_project_offered_is_deleted_at_the_same_time(self):
        self.store.create_project(self.admin, {'id': 'gone', 'title': 'Gone'})
        iid, _ = self.invite(grants=[{'project_id': 'gone', 'level': 'read'}])

        class Door:
            def deleted(self):
                return True
        door = Door()

        def delete():
            with self.psycopg.connect(self.dsn) as c:
                c.execute("DELETE FROM memory.projects WHERE id='gone'")
                return door.deleted()
        self.assertEqual(self.run_held(delete, self.joins('one', 'one@example.com', iid), door, 'deleted'), (True, True, True))
        self.assertEqual([row[1] for row in self.events('invitation.grant_omitted')], ['gone'])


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
