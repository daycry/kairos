"""CA-19, CA-20 (T-43): no password opens anything, asking for it costs nobody a login, and what an installation of 0.5.0 stored is left as it was."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch

from memory_platform import admin
from memory_platform.errors import MemoryError
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_oidc_flow import ORIGIN, GoogleFixture

# What 0.5.0 stored for the password `synthetic-password-123`.
OLD_HASH = ('{"hash": "' + '5a' * 64 + '", "n": 131072, "p": 1, "r": 8, "salt": "' + '0b' * 16 + '", "v": 1}')
LOGIN, CHANGE, USERS = '/v1/auth/login', '/v1/auth/password', '/v1/users'
USER = {'username': 'newbie', 'password': 'synthetic-password-123', 'project_ids': ['p1'], 'scopes': ['read']}


class RemovedTests(GoogleFixture):
    def setUp(self):
        super().setUp()
        self.sql('UPDATE memory.actors SET password_hash=%s', OLD_HASH)
        self.before = self.actors()

    def actors(self):
        return self.one('SELECT jsonb_agg(to_jsonb(a) ORDER BY id) FROM memory.actors a')

    def gone(self, answer, code='password_auth_removed'):
        self.assertEqual((answer.status_code, answer.json()['error']['code']), (410, code), answer.text)
        self.assertNotIn('set-cookie', answer.headers)
        self.assertEqual(self.actors(), self.before, 'nothing of any account changes')

    def login(self, username='ana', password='synthetic-password-123', browser=None):
        return (browser or self.browser).post(LOGIN, json={'username': username, 'password': password}, headers={'Origin': ORIGIN})

    def session(self, username='root-user'):
        session = sign_in(self.auth, username)
        self.carry(self.browser, 'memory_session', session['session_token'], '/')
        return {'Origin': ORIGIN, 'X-CSRF-Token': session['csrf_token']}

    def test_the_login_is_gone_for_anyone_and_is_not_a_failure(self):
        for username in ('ana', 'root-user', 'nobody'):
            for _ in range(5):
                self.gone(self.login(username))
        self.assertEqual((self.failures(), self.sessions()), (0, 0))
        self.assertEqual(self.callback(self.start()['state']).headers['location'], '/app', 'fifteen of them do not block the login with Google')

    def test_a_blocked_ip_gets_the_same_answer(self):
        self.stub.token_status = 400
        for _ in range(10):
            self.callback(self.start()['state'])
        self.assertEqual(self.ask().status_code, 429)
        self.gone(self.login())
        self.assertEqual(self.failures(), 10)

    def test_the_change_of_password_is_gone_after_the_checks_of_any_change(self):
        body = {'current_password': 'synthetic-password-123', 'new_password': 'synthetic-password-456'}
        self.assertEqual(self.browser.post(CHANGE, json=body, headers={'Origin': ORIGIN}).status_code, 401)
        headers = self.session('ana')
        self.assertEqual(self.browser.post(CHANGE, json=body, headers={'Origin': ORIGIN}).status_code, 403)
        for _ in range(12):
            self.gone(self.browser.post(CHANGE, json=body, headers=headers))
        self.assertEqual((self.failures(), self.sessions()), (0, 1))

    def test_an_account_is_not_created_with_a_password(self):
        self.assertEqual(self.browser.post(USERS, json=USER, headers={'Origin': ORIGIN}).status_code, 401)
        headers = self.session()
        self.assertEqual(self.browser.post(USERS, json=USER, headers={'Origin': ORIGIN}).status_code, 403)
        self.gone(self.browser.post(USERS, json=USER, headers=headers), 'use_invitation')

    def test_the_keys_issued_before_work_as_before(self):
        token = self.store.create_key(self.admin, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read', 'admin']})['token']
        bearer = {'Authorization': 'Bearer ' + token}
        self.assertEqual(self.browser.get('/v1/auth/me', headers=bearer).json()['actor']['username'], 'root-user')
        self.assertEqual(self.browser.get('/v1/projects', headers=bearer).status_code, 200)
        self.gone(self.browser.post(USERS, json=USER, headers=bearer), 'use_invitation')

    def test_starting_the_service_again_leaves_the_stored_hash(self):
        self.store.migrate()
        self.assertEqual(self.actors(), self.before)

    def test_the_marker_of_a_new_account_is_no_hash(self):
        made = self.store.create_user(self.admin, {'username': 'new', 'project_ids': ['p1'], 'scopes': ['read']})
        self.assertEqual(self.one('SELECT password_hash FROM memory.actors WHERE id=%s', made['id']), '!external')
        with self.assertRaises(MemoryError):  # and without an identity there is no way in
            self.auth.authenticate_session('new')


class CommandTests(unittest.TestCase):
    def test_no_command_takes_a_password_nor_opens_anything(self):
        old = ['--username', 'admin', '--password-file', '/does/not/exist']
        with patch.object(admin.Settings, 'from_env', side_effect=AssertionError('the settings were read')), patch.object(admin, 'Store', side_effect=AssertionError('the database was opened')):
            for argv in (['set-password'], ['set-password', *old], ['set-password', *old, '--legacy-cost', '--revoke-keys'], ['bootstrap', *old]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit) as raised:
                    admin.main(argv)
                self.assertTrue(str(raised.exception.code).startswith('password_auth_removed'), raised.exception.code)


class BootstrapTests(GoogleFixture):
    """The first administrator until T-48 (`bootstrap --google-email`): the account is made, says that it needs a Google identity, and with one it enters as a global administrator."""

    def test_the_account_of_bootstrap_enters_with_its_identity(self):
        self.sql('TRUNCATE memory.actors CASCADE')
        output = io.StringIO()
        with patch.dict('os.environ', {'MEMORY_DSN': self.dsn}), contextlib.redirect_stdout(output):
            admin.main(['bootstrap', '--username', 'first'])
        self.assertEqual(json.loads(output.getvalue())['login'], 'google_identity_required')
        self.assertEqual(self.callback(self.start()['state']).headers['location'], '/login?error=access_denied', 'nobody enters before')
        self.sql("INSERT INTO memory.actor_identities(issuer,subject,actor_id) SELECT 'https://accounts.google.com','test-subject',id FROM memory.actors WHERE username='first'")
        self.assertEqual(self.callback(self.start()['state']).headers['location'], '/app')
        me = self.browser.get('/v1/auth/me').json()
        self.assertEqual(me['actor']['username'], 'first')
        self.assertIn('users.manage', me['capabilities']['actions'])


if __name__ == '__main__':
    unittest.main()
