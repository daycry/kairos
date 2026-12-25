"""CA-16 (T-40, DC-02): the login with Google from `google/start` to the session, with the simulated provider and a real PostgreSQL."""
import base64
import hashlib
import json
from pathlib import Path
import re
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from memory_platform import config, egress, limits, oidc
from memory_platform.admin import prune_tables
from memory_platform.app import create_app
from memory_platform.auth import token_hash
from memory_platform.config import RETENTION_DEFAULTS, Settings
from memory_platform.errors import MemoryError
from memory_platform.routes_identity import safe_return_to
from memory_platform.store_identity import OIDC_SWEEP
from memory_platform.tests import accounts
from memory_platform.tests.oidc_stub import GoogleStub

HOST = 'kairos.example.com'
ORIGIN = 'https://' + HOST
SECRET = 'synthetic-client-secret'
START, CALLBACK = '/v1/auth/google/start', '/oauth/google/callback'
FLOW_COOKIE = '__Host-kairos_oidc'


class GoogleFixture(accounts.Fixture):
    """`ana` has the Google identity `test-subject`."""

    def setUp(self):
        super().setUp()
        self.now = 1700000000
        self.stub = GoogleStub(lambda: self.now)
        self.enterContext(patch.object(egress, 'client', self.stub.client))
        self.enterContext(patch.object(oidc, '_cache', oidc._Cache(lambda: self.now)))
        self.addCleanup(limits.configure_login, limits.DEFAULT_MAX_FAILURES, limits.DEFAULT_WINDOW)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.secret_file = Path(directory.name) / 'secret'
        self.secret_file.write_text(SECRET)
        self.ana = self.one("SELECT id FROM memory.actors WHERE username='ana'")
        self.sql("INSERT INTO memory.actor_identities(issuer,subject,actor_id,email) VALUES('https://accounts.google.com','test-subject',%s,'old@example.invalid')", self.ana)
        self.app = self.application()
        self.browser = self.client()

    def application(self, **changes):
        settings = dict(allowed_origins=(ORIGIN,), cookie_secure=True, public_url=ORIGIN, oidc_google_client_id='test-client', oidc_google_client_secret_file=str(self.secret_file))
        return create_app(Settings(self.dsn, **{**settings, **changes}), store=self.store)

    def client(self, app=None, ip='192.0.2.1'):
        return TestClient(app or self.app, base_url=ORIGIN, follow_redirects=False, client=(ip, 40000))

    def sql(self, query, *args):
        with self.psycopg.connect(self.dsn) as c:
            c.execute(query, args)

    def one(self, query, *args):
        with self.psycopg.connect(self.dsn) as c:
            return c.execute(query, args).fetchone()[0]

    def ask(self, browser=None, headers=None, **body):
        return (browser or self.browser).post(START, json={'purpose': 'login', **body}, headers={'Origin': ORIGIN} if headers is None else headers)

    def start(self, browser=None, **body):
        """The parameters Google would receive; the provider will sign the nonce of this flow."""
        answer = self.ask(browser, **body)
        self.assertEqual(answer.status_code, 200, answer.text)
        self.authorize = urlsplit(answer.json()['authorize_url'])
        params = {name: value for name, [value] in parse_qs(self.authorize.query).items()}
        self.stub.claims['nonce'] = params['nonce']
        return params

    def callback(self, state, browser=None, code='synthetic-code', **params):
        query = {'state': state, 'code': code, **params}
        return (browser or self.browser).get(CALLBACK, params={k: v for k, v in query.items() if v is not None})

    def carry(self, browser, name, value, path):
        browser.cookies.set(name, value, domain=HOST, path=path)

    def failures(self):
        return self.one('SELECT count(*) FROM memory.login_attempts')

    def sessions(self):
        return self.one('SELECT count(*) FROM memory.web_sessions')


class FlowTests(GoogleFixture):
    def test_a_linked_user_gets_the_session_of_today(self):
        params = self.start(return_to='/app/connect?request=abc-1')
        self.assertEqual(self.authorize._replace(query='').geturl(), 'https://accounts.google.com/o/oauth2/v2/auth')
        verifier = self.one('SELECT code_verifier FROM memory.oidc_states')
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        self.assertEqual({k: v for k, v in params.items() if k not in ('state', 'nonce')},
                         {'response_type': 'code', 'scope': 'openid email profile', 'client_id': 'test-client', 'redirect_uri': ORIGIN + CALLBACK,
                          'code_challenge': challenge, 'code_challenge_method': 'S256', 'prompt': 'select_account'})
        answer = self.callback(params['state'])
        self.assertEqual((answer.status_code, answer.headers['location']), (303, '/app/connect?request=abc-1'))
        self.assertEqual((answer.headers['cache-control'], answer.headers['referrer-policy']), ('no-store', 'no-referrer'))
        self.assertEqual(self.stub.form, {'grant_type': 'authorization_code', 'code': 'synthetic-code', 'code_verifier': verifier, 'redirect_uri': ORIGIN + CALLBACK,
                                          'client_id': 'test-client', 'client_secret': SECRET})
        cookies = answer.headers.get_list('set-cookie')
        session = next(c for c in cookies if c.startswith('__Host-memory_session='))
        for attribute in ('HttpOnly', 'Secure', 'SameSite=strict', 'Path=/', 'Max-Age=43200'):
            self.assertIn(attribute, session)
        self.assertNotIn('domain', session.lower())
        self.assertTrue(any(c.startswith(FLOW_COOKIE + '="";') and 'Path=/;' in c + ';' and 'Secure' in c for c in cookies), 'the cookie of the flow is deleted')

        me = self.browser.get('/v1/auth/me').json()
        self.assertEqual(me['actor']['username'], 'ana')
        self.assertEqual(self.browser.post('/v1/auth/logout', headers={'Origin': ORIGIN}).status_code, 403, 'a change needs the CSRF token, as today')
        left = self.browser.post('/v1/auth/logout', headers={'Origin': ORIGIN, 'X-CSRF-Token': me['csrf_token']})
        self.assertEqual(left.status_code, 200)
        self.assertRegex(left.headers['set-cookie'], '^__Host-memory_session="";.*; Path=/;.*; Secure', 'a browser only deletes a cookie of this name with `Secure`')
        with self.psycopg.connect(self.dsn) as c:
            row = c.execute("SELECT email, last_login_at > clock_timestamp()-interval '1 minute' FROM memory.actor_identities").fetchone()
            self.assertEqual(row, ('user@example.invalid', True))
            self.assertEqual(c.execute('SELECT client_ip FROM memory.web_sessions').fetchone()[0], '192.0.2.1')
        self.assertEqual(self.failures(), 0)

    def test_the_cookie_of_the_flow_and_what_the_row_keeps(self):
        answer = self.ask()
        cookie = answer.headers['set-cookie']
        self.assertTrue(cookie.startswith(FLOW_COOKIE + '='), 'a subdomain cannot plant it')
        self.assertNotIn('domain', cookie.lower())
        for attribute in ('HttpOnly', 'Secure', 'SameSite=lax', 'Path=/;', 'Max-Age=600'):
            self.assertIn(attribute, cookie + ';')
        binding = cookie.split('=', 1)[1].split(';')[0]
        state = parse_qs(urlsplit(answer.json()['authorize_url']).query)['state'][0]
        with self.psycopg.connect(self.dsn) as c:
            row, seconds = c.execute('SELECT to_jsonb(s), extract(epoch FROM expires_at-created_at) FROM memory.oidc_states s').fetchone()
        self.assertEqual((row['state_hash'], row['binding_hash'], row['purpose']), (token_hash(state), token_hash(binding), 'login'))
        self.assertAlmostEqual(float(seconds), 600, delta=2)
        self.assertNotIn(state, json.dumps(row))
        self.assertNotIn(binding, json.dumps(row))

    def test_without_https_the_cookie_has_no_prefix_and_its_own_path(self):
        browser = self.client(self.application(cookie_secure=False))
        answer = self.ask(browser)
        cookie, params = answer.headers['set-cookie'], parse_qs(urlsplit(answer.json()['authorize_url']).query)
        self.assertTrue(cookie.startswith('kairos_oidc='))
        self.assertIn('Path=/oauth/google/', cookie)
        self.assertNotIn('Secure', cookie)
        self.stub.claims['nonce'] = params['nonce'][0]
        self.assertEqual(self.callback(params['state'][0], browser).headers['location'], '/app')

    def test_with_https_the_cookie_without_the_prefix_is_not_read(self):
        state = self.start()['state']
        victim = self.client()
        self.carry(victim, 'kairos_oidc', self.browser.cookies[FLOW_COOKIE], '/oauth/google/')
        self.assertEqual(self.callback(state, victim).headers['location'], '/login?error=access_denied')

    def test_nothing_of_google_is_stored(self):
        tokens, real = [], self.stub.token
        with patch.object(self.stub, 'token', lambda **k: tokens.append(real(**k)) or tokens[-1]):
            self.callback(self.start()['state'])
        self.assertEqual(self.sessions(), 1)
        with self.psycopg.connect(self.dsn) as c:
            tables = [row[0] for row in c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='memory' AND table_type='BASE TABLE'")]
            stored = '\n'.join(str(c.execute(f'SELECT jsonb_agg(to_jsonb(t)) FROM memory."{table}" t').fetchone()[0]) for table in tables)
        for value in ('synthetic-code', SECRET, *tokens[0].split('.')):
            self.assertNotIn(value, stored)

    def test_no_transaction_is_open_while_google_is_asked(self):
        real, opened, handle, seen = self.store.transaction, [], self.stub.handle, []

        class Counted:
            def __enter__(self):
                opened.append(1)
                self.context = real()
                return self.context.__enter__()

            def __exit__(self, *exc):
                opened.pop()
                return self.context.__exit__(*exc)

        async def spy(request):
            seen.append(len(opened))
            return await handle(request)

        with patch.object(self.store, 'transaction', Counted), patch.object(self.stub, 'handle', spy):
            self.callback(self.start()['state'])
        self.assertEqual(seen, [0, 0, 0])  # discovery, token, keys
        self.assertEqual(self.sessions(), 1)

    def test_two_callbacks_at_once_open_one_session(self):
        state, cookie = self.start()['state'], self.browser.cookies[FLOW_COOKIE]
        browsers, barrier, answers = [self.client() for _ in range(4)], threading.Barrier(4), []

        def call(browser):
            self.carry(browser, FLOW_COOKIE, cookie, '/')
            barrier.wait()
            answers.append(self.callback(state, browser).headers['location'])
        threads = [threading.Thread(target=call, args=(browser,)) for browser in browsers]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(sorted(answers), ['/app'] + ['/login?error=access_denied'] * 3)
        self.assertEqual(self.sessions(), 1)

    def test_a_login_replaces_the_session_the_browser_had(self):
        # Fixation: whatever session cookie the browser carried, the one after the login is new.
        self.carry(self.browser, '__Host-memory_session', 'planted', '/')
        self.callback(self.start()['state'])
        self.assertNotEqual(self.browser.cookies['__Host-memory_session'], 'planted')
        self.assertEqual(self.browser.get('/v1/auth/me').status_code, 200)

    def test_with_https_entering_and_leaving_take_away_the_old_cookie_and_close_only_its_session(self):
        def live(token):
            return self.one('SELECT count(*) FROM memory.web_sessions WHERE token_hash=%s AND revoked_at IS NULL', token_hash(token))

        def dropped(answer):
            return any(re.match('memory_session="";.*Max-Age=0; Path=/;.*Secure', cookie) for cookie in answer.headers.get_list('set-cookie'))
        other = accounts.sign_in(self.app.state.auth, 'ana')['session_token']
        old, older = (accounts.sign_in(self.app.state.auth, 'ana')['session_token'] for _ in range(2))
        self.carry(self.browser, 'memory_session', old, '/')
        self.assertEqual(self.ask(headers={'Origin': 'https://other.example.test'}).status_code, 403)
        self.assertEqual(live(old), 1, 'another site closes nothing')
        params = self.start()
        self.assertEqual((live(old), live(other)), (0, 1))
        self.assertTrue(dropped(self.callback(params['state'])))
        self.assertNotIn('memory_session', self.browser.cookies)

        csrf = self.browser.get('/v1/auth/me').json()['csrf_token']
        self.carry(self.browser, 'memory_session', older, '/')
        self.assertEqual(self.browser.post('/v1/auth/logout', headers={'Origin': ORIGIN}).status_code, 403)
        self.assertEqual(live(older), 1)
        self.assertTrue(dropped(self.browser.post('/v1/auth/logout', headers={'Origin': ORIGIN, 'X-CSRF-Token': csrf})))
        self.assertEqual((live(older), live(other)), (0, 1))

        with self.client(self.application(cookie_secure=False)) as local:
            self.callback(self.start(local)['state'], local)
            self.assertEqual(local.get('/v1/auth/me').status_code, 200, 'without HTTPS that name is the one of the session')

    def test_the_name_of_the_cookie_follows_https_and_no_other_one_is_read(self):
        self.callback(self.start()['state'])
        token = self.browser.cookies['__Host-memory_session']
        call = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}
        for secure, name, other in ((True, '__Host-memory_session', 'memory_session'), (False, 'memory_session', '__Host-memory_session')):
            with TestClient(self.application(cookie_secure=secure), base_url=ORIGIN) as browser:
                for sent, wanted in ((name, 200), (other, 401)):
                    with self.subTest(secure=secure, sent=sent):
                        cookie = {'Cookie': f'{sent}={token}'}
                        answer = browser.get('/v1/auth/me', headers=cookie)
                        self.assertEqual(answer.status_code, wanted)
                        csrf = answer.json().get('csrf_token', '')
                        self.assertEqual(browser.post('/mcp/', json=call, headers={**cookie, 'Origin': ORIGIN, 'X-CSRF-Token': csrf, 'Accept': 'application/json, text/event-stream'}).status_code, wanted)


class StartTests(GoogleFixture):
    def test_without_configuration_it_says_so_and_asks_nobody(self):
        for changes in ({'public_url': ''}, {'oidc_google_client_id': ''}, {'oidc_google_client_secret_file': ''}, {'oidc_google_client_secret_file': '/missing'}):
            with self.subTest(changes=changes):
                browser = self.client(self.application(**changes))
                answer = self.ask(browser)
                self.assertEqual((answer.status_code, answer.json()['error']['code']), (503, 'oidc_not_configured'))
                self.assertEqual(self.callback('x', browser).headers['location'], '/login?error=oidc_not_configured')
        self.assertFalse(self.stub.calls)
        self.assertEqual(self.failures(), 0)

    def test_another_origin_is_refused(self):
        for headers in ({}, {'Origin': 'https://other.invalid'}):
            answer = self.ask(headers=headers)
            self.assertEqual((answer.status_code, 'set-cookie' in answer.headers), (403, False))
        self.assertEqual(self.one('SELECT count(*) FROM memory.oidc_states'), 0)

    def test_an_allowed_origin_on_another_host_is_told_the_public_address_and_spends_nothing(self):
        """T-50: the cookie of the flow would stay on that host and the callback arrives at the public one: that login could never end."""
        token, other = 'kinv_' + 'a' * 43, 'https://other.example.com'
        browser = self.client(self.application(allowed_origins=(ORIGIN, other, 'http://127.0.0.1:5173')))
        with self.assertLogs(level='DEBUG') as logs:
            for origin in (other, 'http://127.0.0.1:5173'):
                for body in ({'return_to': '/app?view=search'}, {'purpose': 'invitation', 'invitation_token': token}):
                    for _ in range(20):  # more than the 30 starts of the window
                        answer = self.ask(browser, headers={'Origin': origin, 'Host': 'evil.invalid', 'X-Forwarded-Host': 'evil.invalid'}, **body)
                    self.assertEqual(answer.status_code, 409, answer.text)
                    error = answer.json()['error']
                    self.assertEqual((error['code'], error['public_url'], set(error)), ('use_public_url', ORIGIN, {'code', 'message', 'public_url'}), 'the address of the settings')
                    self.assertNotIn('set-cookie', answer.headers)
                    self.assertNotIn(token, answer.text)
        self.assertNotIn(token, '\n'.join(logs.output))
        self.assertFalse(self.stub.calls)
        self.assertEqual((self.one('SELECT count(*) FROM memory.oidc_states'), self.failures()), (0, 0))
        self.start(browser)

    def test_the_other_name_of_this_machine_is_told_the_public_address(self):
        """T-51: the quick package allows only the address of its setup. Opened as `localhost` instead of `127.0.0.1` (or the other way round) it answered 403 and the button led nowhere."""
        for public, other in (('http://127.0.0.1:5173', 'http://localhost:5173'), ('http://localhost:5173', 'http://127.0.0.1:5173')):
            browser = self.client(self.application(public_url=public, allowed_origins=(public,), cookie_secure=False))
            answer = self.ask(browser, headers={'Origin': other})
            self.assertEqual((answer.status_code, answer.json()['error'].get('public_url')), (409, public), answer.text)
            for origin in (other + '1', other.replace('http:', 'https:'), other + '.example.com', other + '/', 'http://localhost', 'http://[', 'null', ''):
                self.assertEqual(self.ask(browser, headers={'Origin': origin}).status_code, 403, origin)
        browser = self.client(self.application())
        self.assertEqual(self.ask(browser, headers={'Origin': 'http://localhost:5173'}).status_code, 403, 'a public server says nothing to it')
        self.assertFalse(self.stub.calls)

    def test_another_port_of_the_public_host_shares_the_cookie_and_enters(self):
        origin = 'http://127.0.0.1:5173'
        browser = self.client(self.application(public_url='http://127.0.0.1:8791', allowed_origins=(origin,), cookie_secure=False))
        self.assertEqual(self.ask(browser, headers={'Origin': origin}).status_code, 200)

    def test_without_google_another_host_is_told_that_first(self):
        browser = self.client(self.application(oidc_google_client_id='', allowed_origins=('https://other.example.com',)))
        self.assertEqual(self.ask(browser, headers={'Origin': 'https://other.example.com'}).json()['error']['code'], 'oidc_not_configured')

    def test_the_limit_is_per_ip_and_says_when_to_retry(self):
        for _ in range(30):
            self.start()
        answer = self.ask()
        self.assertEqual((answer.status_code, answer.json()['error']['code']), (429, 'rate_limited'))
        self.assertTrue(1 <= int(answer.headers['retry-after']) <= 60)
        self.start(self.client(ip='192.0.2.2'))

    def test_an_ip_blocked_by_its_failures_cannot_start(self):
        self.sql("INSERT INTO memory.login_attempts(username,client_ip) SELECT 'x','192.0.2.1' FROM generate_series(1,10)")
        answer = self.ask()
        self.assertEqual((answer.status_code, answer.json()['error']['code']), (429, 'rate_limited'))

    def test_the_window_is_charged_before_the_purpose_is_looked_at(self):
        for _ in range(30):
            self.assertEqual(self.ask(purpose='invitation', invitation_token='kinv_x').status_code, 403)
        self.assertEqual(self.ask(purpose='invitation', invitation_token='kinv_x').status_code, 429)

    def test_a_return_to_of_any_length_is_the_home_of_the_portal_and_not_a_422(self):
        for length, stored in ((512, 512), (513, 4), (5000, 4)):
            self.start(return_to='/app?view=' + 'a' * (length - 10))
            self.assertEqual(self.one('SELECT length(return_to) FROM memory.oidc_states ORDER BY created_at DESC LIMIT 1'), stored)

    def test_the_sweep_uses_the_time_bound_as_an_index_condition(self):
        # With a volatile bound (`clock_timestamp()`) and nothing expired, every start would read all the live rows.
        with self.psycopg.connect(self.dsn) as c:
            c.execute("INSERT INTO memory.oidc_states(id,state_hash,binding_hash,nonce,code_verifier,purpose,return_to,client_ip,expires_at) "
                      "SELECT 'live'||g,'s'||g,'b','n','v','login','/app','192.0.2.9',clock_timestamp()+interval '9 minutes' FROM generate_series(1,20000) g")
            c.execute('ANALYZE memory.oidc_states')
            plan = '\n'.join(row[0] for row in c.execute('EXPLAIN ' + OIDC_SWEEP, (20,)).fetchall())
        self.assertRegex(plan, r'Index Scan[^\n]*oidc_states_expiry')
        self.assertRegex(plan, r'Index Cond: [^\n]*expires_at <')

    def test_a_login_takes_a_bounded_batch_of_expired_rows_away(self):
        self.sql("INSERT INTO memory.oidc_states(id,state_hash,binding_hash,nonce,code_verifier,purpose,return_to,client_ip,expires_at) "
                 "SELECT 'old'||g,'s'||g,'b','n','v','login','/app','192.0.2.9',clock_timestamp()-g*interval '1 minute' FROM generate_series(1,25) g")
        live = self.start()['state']
        self.assertEqual(self.one("SELECT array_agg(id ORDER BY expires_at) FROM memory.oidc_states WHERE id LIKE 'old%%'"), ['old5', 'old4', 'old3', 'old2', 'old1'], 'the oldest first')
        self.start()
        self.assertEqual(self.one('SELECT count(*) FROM memory.oidc_states'), 2)
        self.assertEqual(self.one('SELECT count(*) FROM memory.oidc_states WHERE state_hash=%s', token_hash(live)), 1, 'a login in course stays')

    def test_google_down(self):
        self.stub.discovery_status = 503
        answer = self.ask()
        self.assertEqual((answer.status_code, answer.json()['error']['code']), (503, 'google_unavailable'))

    def test_an_invitation_that_does_not_exist_starts_nothing(self):
        answer = self.ask(purpose='invitation', invitation_token='kinv_x')
        self.assertEqual((answer.status_code, answer.json()['error']['code']), (403, 'invitation_invalid'))
        self.assertEqual(self.one('SELECT count(*) FROM memory.oidc_states'), 0)


class PruneStatesTests(GoogleFixture):
    def test_spent_and_expired_rows_go_and_a_live_one_stays(self):
        states = [self.start()['state'] for _ in range(3)]
        self.sql('UPDATE memory.oidc_states SET consumed_at=clock_timestamp() WHERE state_hash=%s', token_hash(states[0]))
        self.sql("UPDATE memory.oidc_states SET expires_at=clock_timestamp()-interval '1 second' WHERE state_hash=%s", token_hash(states[1]))
        self.assertEqual(prune_tables(self.store, RETENTION_DEFAULTS, dry_run=True)['tables']['oidc_states']['would_delete'], 2)
        self.assertEqual(prune_tables(self.store, RETENTION_DEFAULTS)['tables']['oidc_states']['deleted'], 2)
        self.assertEqual(self.one('SELECT state_hash FROM memory.oidc_states'), token_hash(states[2]))
        self.assertEqual(self.callback(states[2]).headers['location'], '/app')


class ReturnToTests(unittest.TestCase):
    def test_only_paths_of_the_portal(self):
        for good in ('/app', '/app/', '/app/connect?request=a-b_1', '/app/device', '/app/device?user_code=BCDF-GHJK', '/app?view=search&project=p1'):
            self.assertEqual(safe_return_to(good), good)
        for bad in (None, '', 'app', '//evil.invalid', '///evil.invalid', '/\\evil.invalid', '\\\\evil.invalid', 'https://evil.invalid', 'https:evil.invalid', 'javascript:alert(1)',
                    '/app//evil.invalid', '/app/\\evil', '/app/../v1/auth/me', '/app/./x', '/app/%2e%2e/x', '/app/%5cevil', '/%2fevil.invalid', '/app?x=%0d%0aSet-Cookie', '/app\n', '/app\r\nX: y',
                    '\t/app', '/app\x00', ' /app', '/app#//evil', '/application', '/app@evil.invalid', '/app:80', '/login', '/v1/auth/me', '/app?next=//evil.invalid', '/app/device?user_code=//evil.invalid', '/app/device@evil.invalid?user_code=BCDF-GHJK', '/app/\u2025', '/app/' + 'a' * 512):
            with self.subTest(bad=bad):
                self.assertEqual(safe_return_to(bad), '/app')


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.window = limits.IpWindow(clock=lambda: self.now, max_entries=3)

    def refused(self, ip='192.0.2.1'):
        with self.assertRaises(MemoryError) as caught:
            self.window.charge('google_start', ip)
        return caught.exception.retry_after

    def test_the_window_slides_and_a_refusal_does_not_extend_it(self):
        for _ in range(30):
            self.window.charge('google_start', '192.0.2.1')
            self.now += 1
        self.assertEqual(self.refused(), 30)
        self.now += 29.5
        self.assertEqual(self.refused(), 1)
        self.now += 0.5
        self.window.charge('google_start', '192.0.2.1')
        self.assertEqual(self.refused(), 1)

    def test_an_ipv6_network_is_one_client_and_the_map_is_bounded(self):
        for host in range(30):
            self.window.charge('google_start', f'2001:db8::{host + 1:x}')
        self.refused('2001:db8::ffff')
        for host in range(9):
            self.window.charge('google_start', f'198.51.100.{host}')
        self.assertEqual(len(self.window._entries), 3)


class DomainSettingTests(unittest.TestCase):
    def test_the_list_of_domains(self):
        with patch.dict('os.environ', {'MEMORY_OIDC_ALLOWED_DOMAINS': ' Example.com, sub.example.org ,'}):
            self.assertEqual(config.allowed_domains_from_env(), ('example.com', 'sub.example.org'))
        with patch.dict('os.environ', {'MEMORY_OIDC_ALLOWED_DOMAINS': ''}):
            self.assertEqual(config.allowed_domains_from_env(), ())
        for bad in ('https://example.com', '@example.com', 'example', '*.example.com', 'a b.com'):
            with patch.dict('os.environ', {'MEMORY_OIDC_ALLOWED_DOMAINS': bad}), self.assertRaisesRegex(ValueError, 'MEMORY_OIDC_ALLOWED_DOMAINS'):
                config.allowed_domains_from_env()
