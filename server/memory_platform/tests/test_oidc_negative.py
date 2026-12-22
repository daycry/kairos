"""CA-17, CA-18 (T-41, DC-01, DC-02): every refusal of the callback. None opens a session and nothing of the request is told. Only a login that this
browser had started counts as a failure of its IP: a page can send its visitors to the callback, and it must not leave them without a login."""
import asyncio
import logging
import threading
import time
from unittest.mock import patch

import httpx

from memory_platform import egress, observability, oidc
from memory_platform.auth import Auth, login_name_digest
from memory_platform.tests.test_oidc_flow import CALLBACK, FLOW_COOKIE, SECRET, GoogleFixture

DENIED = '/login?error=access_denied'


class Refusals(GoogleFixture):
    def refused(self, answer, location=DENIED, failures=1):
        self.assertEqual((answer.status_code, answer.headers['location']), (303, location))
        self.assertNotIn('memory_session', answer.headers.get('set-cookie', ''))
        self.assertEqual((self.sessions(), self.failures()), (0, failures))
        if failures:
            with self.psycopg.connect(self.dsn) as c:
                self.assertEqual(c.execute('SELECT DISTINCT username,client_ip FROM memory.login_attempts').fetchall(), [(login_name_digest('oidc'), '192.0.2.1')])


class StateTests(Refusals):
    def test_an_unknown_or_missing_state(self):
        self.start()
        self.refused(self.callback('other'), failures=0)
        self.refused(self.callback(None), failures=0)
        self.assertFalse(self.stub.calls[self.stub.token_url], 'Google is not asked')

    def test_a_repeated_state(self):
        state, cookie = self.start()['state'], self.browser.cookies[FLOW_COOKIE]
        self.assertEqual(self.callback(state).headers['location'], '/app')
        self.sql('DELETE FROM memory.web_sessions')
        self.carry(self.browser, FLOW_COOKIE, cookie, '/')
        self.refused(self.callback(state), failures=0)
        self.assertEqual(self.stub.calls[self.stub.token_url], 1)

    def test_an_expired_state(self):
        state = self.start()['state']
        self.sql('UPDATE memory.oidc_states SET expires_at=clock_timestamp()')
        self.refused(self.callback(state), failures=0)

    def test_the_link_of_an_attacker_is_good_for_nothing_in_another_browser(self):
        # Login CSRF: the attacker starts, signs in with Google and sends the callback. The victim has no cookie, or the one of a flow of its own.
        attacker, victim = self.browser, self.client()
        state = self.start(attacker)['state']
        self.refused(self.callback(state, victim), failures=0)
        self.start(victim)
        self.refused(self.callback(state, victim), failures=0)
        self.assertFalse(self.stub.calls[self.stub.token_url])
        self.assertEqual(self.one('SELECT count(*) FROM memory.oidc_states WHERE consumed_at IS NOT NULL'), 0, 'nor does the victim spend the state')

    def test_a_page_cannot_leave_its_visitors_without_a_login(self):
        # An image, a frame, a prefetch of `speculationrules` (a document of no site), windows in a loop, and a browser without `Sec-Fetch-*`: more than the limit of each.
        for headers in ({'Sec-Fetch-Dest': 'image'}, {'Sec-Fetch-Dest': 'iframe'}, {'Sec-Fetch-Dest': 'document', 'Sec-Fetch-Site': 'none', 'Sec-Purpose': 'prefetch;prerender'},
                        {'Sec-Fetch-Dest': 'document', 'Sec-Fetch-Site': 'cross-site'}, {}):
            for _ in range(11):
                self.refused(self.browser.get(CALLBACK, params={'state': 'x', 'code': 'x'}, headers=headers), failures=0)
        self.assertEqual(self.callback(self.start()['state']).headers['location'], '/app')

    def test_a_prefetch_or_a_frame_does_not_spend_the_login_in_course(self):
        state = self.start()['state']
        for headers in ({'Sec-Purpose': 'prefetch'}, {'Sec-Purpose': 'Prefetch;anonymous-client-ip'}, {'Purpose': 'prefetch'}, {'Sec-Fetch-Dest': 'iframe'}):
            self.refused(self.browser.get(CALLBACK, params={'state': state, 'code': 'x'}, headers=headers), failures=0)
        self.assertFalse(self.stub.calls[self.stub.token_url])
        self.assertEqual(self.callback(state).headers['location'], '/app')

    def test_a_state_for_an_invitation_opens_nothing_yet(self):
        state = self.start()['state']
        self.sql("UPDATE memory.oidc_states SET purpose='invitation'")
        self.refused(self.callback(state))

    def test_the_user_goes_back_at_google(self):
        state, cookie = self.start()['state'], self.browser.cookies[FLOW_COOKIE]
        self.refused(self.callback(state, code=None, error='access_denied'), failures=0)
        self.carry(self.browser, FLOW_COOKIE, cookie, '/')
        self.refused(self.callback(state), failures=0)  # it was spent

    def test_an_error_with_a_foreign_state_is_refused_like_any_other(self):
        self.refused(self.callback('other', code=None, error='access_denied'), failures=0)

    def test_a_bad_return_to_is_the_home_of_the_portal(self):
        bad = self.start(return_to='//evil.invalid')['state']
        self.assertEqual(self.one('SELECT return_to FROM memory.oidc_states'), '/app')  # not even stored
        self.assertEqual(self.callback(bad).headers['location'], '/app')
        state = self.start()['state']
        self.sql("UPDATE memory.oidc_states SET return_to='//evil.invalid'")  # checked again on the way out
        self.assertEqual(self.callback(state).headers['location'], '/app')


class TokenTests(Refusals):
    def attempt(self, claims=None, omit=(), **signing):
        state = self.start()['state']
        self.stub.omit, self.stub.signing = set(omit), signing
        with patch.dict(self.stub.claims, claims or {}):
            return self.callback(state)

    def test_every_claim_and_signature(self):
        cases = {'nonce': dict(claims={'nonce': 'other'}), 'no nonce': dict(omit=['nonce']), 'foreign key': dict(foreign=True), 'unknown kid': dict(kid='other'),
                 'no kid': dict(kid=None), 'alg none': dict(alg='none'), 'HS256 with the public key': dict(alg='HS256'), 'iss': dict(claims={'iss': 'https://other.invalid'}),
                 'aud': dict(claims={'aud': 'other'}), 'azp': dict(claims={'azp': 'other'}), 'exp': dict(claims={'exp': 1600000000}), 'iat': dict(claims={'iat': 1800000000, 'exp': 1800003600}),
                 'no sub': dict(omit=['sub'])}
        self.browser = self.client(self.application(login_max_failures=len(cases) + 1))
        for count, (name, case) in enumerate(cases.items(), 1):
            with self.subTest(name):
                self.now += 300  # a new window of downloads: the one an unknown `kid` spends does not reach the next case
                self.refused(self.attempt(**case), failures=count)

    def test_an_unverified_email_has_its_own_code(self):
        for count, value in enumerate((False, 'true', None), 1):
            self.refused(self.attempt(claims={'email_verified': value}), '/login?error=email_unverified', count)

    def test_a_domain_outside_the_list(self):
        self.browser = self.client(self.application(oidc_allowed_domains=('example.com',)))
        self.refused(self.attempt())
        self.refused(self.attempt(claims={'hd': 'other.invalid'}), failures=2)
        self.assertEqual(self.attempt(claims={'hd': 'example.com'}).headers['location'], '/app')

    def test_a_code_google_does_not_take(self):
        self.stub.token_status = 400
        self.refused(self.attempt())
        self.refused(self.callback(self.start()['state'], code=None), failures=2)
        self.assertEqual(self.stub.calls[self.stub.token_url], 1, 'without a code nobody is asked')

    def test_what_is_not_the_fault_of_the_user_does_not_count(self):
        unavailable, handle = '/login?error=google_unavailable', self.stub.handle
        for status, body in ((500, {}), (401, {'error': 'invalid_client'}), (400, {'error': 'redirect_uri_mismatch'}), (200, {}), (200, []), (302, {})):
            async def answer(request):
                return httpx.Response(status, json=body) if str(request.url) == self.stub.token_url else await handle(request)
            state = self.start()['state']
            with self.subTest(status=status, body=body), patch.object(self.stub, 'handle', answer):
                self.refused(self.callback(state), unavailable, 0)
        self.stub.jwks_status = 503
        self.refused(self.callback(self.start()['state']), unavailable, 0)

    def test_a_google_that_never_answers_the_code_is_cut_and_does_not_count(self):
        handle, state = self.stub.handle, self.start()['state']

        async def hang(request):
            if str(request.url) == self.stub.token_url:
                await asyncio.sleep(30)
            return await handle(request)
        self.assertEqual(oidc.TIMEOUT, 10)
        began = time.monotonic()
        with patch.object(oidc, 'TIMEOUT', 0.2), patch.object(self.stub, 'handle', hang):
            self.refused(self.callback(state), '/login?error=google_unavailable', 0)
        self.assertLess(time.monotonic() - began, 15)

    def test_a_failure_of_ours_answers_the_navigation(self):
        state = self.start()['state']
        with patch.object(self.store, 'consume_oidc_state', side_effect=RuntimeError(state)):
            self.refused(self.callback(state), '/login?error=service_unavailable', 0)

    def test_an_error_while_the_session_opens_does_not_spend_the_failures_of_the_ip(self):
        for _ in range(11):  # one more than the limit
            state = self.start()['state']
            with patch.object(Auth, '_open_session', side_effect=RuntimeError('session unavailable')):
                self.refused(self.callback(state), '/login?error=service_unavailable', 0)
        self.assertEqual(self.callback(self.start()['state']).headers['location'], '/app')

    def test_the_metric_counts_the_failures_and_nothing_else(self):
        def counted():
            return observability.LOGIN_USER_FAILURES._value.get()
        before = counted()
        for self.stub.token_status in (200, 503):
            self.callback(self.start()['state'])
        self.assertEqual(counted(), before)
        self.stub.token_status = 400
        self.callback(self.start()['state'])
        self.assertEqual(counted(), before + 1)


class AccountTests(Refusals):
    TABLES = ('actors', 'actor_identities', 'projects', 'project_grants', 'pending_links', 'invitations', 'audit_events', 'api_keys')

    def content(self):
        with self.psycopg.connect(self.dsn) as c:
            return {table: c.execute(f'SELECT jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text) FROM memory.{table} t').fetchone()[0] for table in self.TABLES}

    def test_an_unknown_subject_and_a_disabled_user_get_the_same_answer_and_create_nothing(self):
        self.sql("INSERT INTO memory.actors(id,username,password_hash) VALUES('mail','user@example.invalid','!external')")  # the e-mail never finds a user

        def unknown():
            self.stub.claims['sub'] = 'unknown'

        def disabled():
            self.stub.claims['sub'] = 'test-subject'
            self.sql('UPDATE memory.actors SET disabled=true WHERE id=%s', self.ana)
        answers = []
        for count, prepare in enumerate((unknown, disabled), 1):
            state = self.start()['state']
            prepare()
            before = self.content()
            answer = self.callback(state)
            self.refused(answer, failures=count)
            self.assertEqual(self.content(), before)
            volatile = (b'x-request-id', b'set-cookie')  # the date of the deleted cookie
            answers.append((answer.status_code, answer.content, [(k, v) for k, v in answer.headers.raw if k.lower() not in volatile]))
        self.assertEqual(answers[0], answers[1])

    def test_each_subject_opens_its_own_user(self):
        self.sql("INSERT INTO memory.actors(id,username,password_hash) VALUES('bob','bob','!external')")
        self.sql("INSERT INTO memory.actor_identities(issuer,subject,actor_id) VALUES('https://accounts.google.com','bob-subject','bob')")
        for subject, user in (('bob-subject', 'bob'), ('test-subject', self.ana)):  # the second row first: a search by issuer alone finds the first
            self.sql('DELETE FROM memory.web_sessions')
            self.stub.claims['sub'] = subject
            self.assertEqual(self.callback(self.start()['state']).headers['location'], '/app')
            self.assertEqual(self.one('SELECT actor_id FROM memory.web_sessions'), user)

    def test_the_identity_of_another_issuer_is_another_identity(self):
        self.sql("UPDATE memory.actor_identities SET issuer='https://other.invalid'")
        self.refused(self.callback(self.start()['state']))

    def test_the_short_issuer_of_google_is_the_same_identity(self):
        self.stub.claims['iss'] = 'accounts.google.com'
        self.assertEqual(self.callback(self.start()['state']).headers['location'], '/app')

    def test_a_user_disabled_during_the_login_gets_no_session(self):
        state, handle = self.start()['state'], self.stub.handle

        async def disabling(request):
            if str(request.url) == self.stub.token_url:
                self.sql('UPDATE memory.actors SET disabled=true WHERE id=%s', self.ana)
            return await handle(request)
        with patch.object(self.stub, 'handle', disabling):
            self.refused(self.callback(state))

    def test_a_disabling_that_has_not_committed_makes_the_login_wait_and_then_refuses_it(self):
        # Without the lock on the row of the user, the login reads that the user is enabled and opens a session that the disabling has already missed.
        answers, state = [], self.start()['state']
        with self.psycopg.connect(self.dsn) as c:
            c.execute('UPDATE memory.actors SET disabled=true WHERE id=%s', (self.ana,))
            login = threading.Thread(target=lambda: answers.append(self.callback(state)))
            login.start()
            deadline, waited = time.monotonic() + 30, 0
            while not waited and login.is_alive() and time.monotonic() < deadline:
                waited = self.one("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND wait_event_type='Lock'")
            c.commit()
        login.join(30)
        self.assertTrue(waited, 'the login did not wait for the disabling')
        self.refused(answers[0])


class LimitTests(Refusals):
    def test_ten_failures_block_the_ip_and_no_other_ip(self):
        state, cookie = self.start()['state'], self.browser.cookies[FLOW_COOKIE]
        self.stub.token_status = 400
        for _ in range(10):
            self.callback(self.start()['state'])
        self.stub.token_status = 200
        self.carry(self.browser, FLOW_COOKIE, cookie, '/')
        self.refused(self.callback(state), '/login?error=rate_limited', 10)
        self.assertEqual(self.one('SELECT count(*) FROM memory.oidc_states WHERE consumed_at IS NULL'), 1, 'a blocked IP does not spend its state')
        self.assertEqual(self.ask().status_code, 429)
        other = self.client(ip='192.0.2.2')
        self.assertEqual(self.callback(self.start(other)['state'], other).headers['location'], '/app')


class SilenceTests(Refusals):
    """Neither the logs, nor the answers, nor the audit carry anything of the request or of who is refused."""

    def test_nothing_sensitive_is_written(self):
        lines, tokens, secrets, answers, real = [], [], [], [], self.stub.token

        class Lines(logging.Handler):
            def emit(self, record):
                lines.append(record.getMessage() + str(record.__dict__))
        handler = Lines(level=logging.DEBUG)
        for logger in (logging.getLogger(), observability.LOGGER):
            self.addCleanup(logger.setLevel, logger.level)
            self.addCleanup(logger.removeHandler, handler)
            logger.addHandler(handler)
            logger.setLevel(logging.DEBUG)

        def run(**claims):
            params = self.start()
            verifier = self.one('SELECT code_verifier FROM memory.oidc_states ORDER BY created_at DESC LIMIT 1')
            secrets.extend((params['state'], params['nonce'], verifier, self.browser.cookies[FLOW_COOKIE]))
            with patch.dict(self.stub.claims, claims):
                answers.append(self.callback(params['state']))
        with patch.object(self.stub, 'token', lambda **k: tokens.append(real(**k)) or tokens[-1]):
            run(sub='unknown-subject')
            run(email_verified=False)
            run(nonce='x')
            with patch.object(Auth, 'google_login', side_effect=RuntimeError('user@example.invalid')):
                run()
            self.stub.token_status = 400
            run()
            with patch.object(egress, 'client', side_effect=RuntimeError('synthetic-code ' + SECRET)):
                run()
        self.assertEqual([a.headers['location'].split('=')[1] for a in answers],
                         ['access_denied', 'email_unverified', 'access_denied', 'service_unavailable', 'access_denied', 'google_unavailable'])
        written = '\n'.join(line for line in lines if 'testserver' not in line and 'HTTP Request: ' not in line)  # `HTTP Request:` is the client of this test, not the server
        self.assertIn('google_login_refused', written)
        written += ''.join(a.headers['location'] + a.text for a in answers)
        with self.psycopg.connect(self.dsn) as c:
            for table in ('audit_events', 'login_attempts'):
                written += str(c.execute(f'SELECT jsonb_agg(to_jsonb(t)) FROM memory.{table} t').fetchone()[0])
        self.assertEqual(len(tokens), 4)
        for value in ('synthetic-code', SECRET, 'user@example.invalid', 'unknown-subject', *secrets, *tokens):
            self.assertNotIn(value, written)
