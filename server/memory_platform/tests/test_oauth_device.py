"""T-68 (CA-40, CA-41; rules R1, R9 and R15 to R24 of DC-06): the device flow (RFC 8628). A program without a browser asks for a code, a user writes it in the portal with its session, and the
program finds out by asking `/oauth/token`."""
from contextlib import contextmanager
import re
import threading
from unittest.mock import patch

from fastapi.testclient import TestClient
import psycopg

from memory_platform import egress, limits, oauth_clients, store_oauth
from memory_platform.admin import prune_tables
from memory_platform.auth import token_hash
from memory_platform.config import RETENTION_DEFAULTS
from memory_platform.errors import MemoryError, NotFound, StoreBusy
from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_oauth_authorize import BACK, NOT_FOUND, URL
from memory_platform.tests.test_oauth_token import FORM, TokenFixture

DEVICE = 'urn:ietf:params:oauth:grant-type:device_code'
USER_CODE = '[BCDFGHJKLMNPQRSTVWXZ]{4}-[BCDFGHJKLMNPQRSTVWXZ]{4}'
WRONG = 'BBBB-BBBB'
DOCUMENT = 'https://app.example.com/agent/client.json'


class DeviceFixture(TokenFixture):
    def start(self, **changed):
        return self.post('/oauth/device_authorization', {'client_id': 'kairos-mem', 'scope': 'read write', 'resource': URL, **changed})

    def device(self, **changed):
        answer = self.start(**changed)
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def verify(self, user_code, who='leo', session=None):
        client, headers = session or self.session(who)
        return client.post('/v1/oauth/device/verify', json={'user_code': user_code}, headers=headers)

    def request_of(self, device, who='leo'):
        answer = self.verify(device['user_code'], who)
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()['request_id']

    def approved(self, who='leo', **decision):
        """The `device_code` of a request that the user approved."""
        device = self.device()
        answer = self.decide(self.request_of(device, who), who, **decision)
        self.assertEqual((answer.status_code, answer.json()), (200, {'status': 'approved', 'redirect_to': None}), answer.text)
        return device['device_code']

    def poll(self, code, /, **changed):
        return self.post('/oauth/token', {'grant_type': DEVICE, 'device_code': code, 'client_id': 'kairos-mem', **changed})

    def says(self, device_code, error, /, **changed):
        self.refused(self.poll(device_code, **changed), error)

    def row(self, device_code, columns='status,actor_id,interval_seconds,last_poll_at,expires_at,key_id'):
        return self.observer.execute('SELECT %s FROM memory.oauth_grants WHERE device_code_hash=%%s' % columns, (token_hash(device_code),)).fetchone()

    def wait(self, device_code, seconds):
        """The last question, so many seconds earlier."""
        self.observer.execute("UPDATE memory.oauth_grants SET last_poll_at=last_poll_at-%s*interval '1 second' WHERE device_code_hash=%s", (seconds, token_hash(device_code)))

    def expire(self, device_code, ago):
        self.observer.execute('UPDATE memory.oauth_grants SET expires_at=clock_timestamp()-%s::interval WHERE device_code_hash=%s', (ago, token_hash(device_code)))

    @contextmanager
    def statements(self):
        """What is sent to the database meanwhile, but for the plumbing of the pool and of the transaction."""
        seen, real = [], psycopg.Connection.execute

        def watched(connection, query, *args, **kwargs):
            if connection is not self.observer:
                seen.append(str(query))
            return real(connection, query, *args, **kwargs)
        with patch.object(psycopg.Connection, 'execute', watched):
            yield seen


class StartTests(DeviceFixture):
    def test_the_answer_and_what_is_kept(self):
        answer = self.start()
        self.assertEqual((answer.status_code, answer.headers['cache-control']), (200, 'no-store'), answer.text)
        body = answer.json()
        device_code, user_code = body.pop('device_code'), body.pop('user_code')
        self.assertRegex(device_code, '^[A-Za-z0-9_-]{43}$')
        self.assertRegex(user_code, '^' + USER_CODE + '$')
        self.assertEqual(body, {'verification_uri': URL + '/app/device', 'verification_uri_complete': URL + '/app/device?user_code=' + user_code, 'expires_in': 600, 'interval': 5})
        row = self.observer.execute('SELECT flow,client_id,client_name,redirect_uri,client_state,resource,requested_scope,status,actor_id,code_hash,device_code_hash,user_code_hash,interval_seconds,last_poll_at,'
                                    'round(extract(epoch FROM expires_at-created_at))::int FROM memory.oauth_grants').fetchone()
        self.assertEqual(row, ('device', 'kairos-mem', 'Kairos Mem', None, None, URL, 'read write', 'pending', None, None, token_hash(device_code), token_hash(user_code.replace('-', '')), 5, None, 600))
        kept = str(self.observer.execute('SELECT * FROM memory.oauth_grants').fetchall())
        for secret in (device_code, user_code, user_code.replace('-', '')):
            self.assertNotIn(secret, kept)

    def test_only_our_own_client_and_nothing_is_looked_up_for_another(self):
        # R15: with the code of a browser, an application nobody checked comes back only to this computer or to a host of the list; with a device the token would go to any machine
        registered = self.register()
        self.store.save_client_document(oauth_clients.Client(DOCUMENT, 'Agent', (BACK,), ('authorization_code', DEVICE), 'cimd'), 600)
        self.app = self.server(oauth_cimd_hosts=('app.example.com',))
        with patch.object(self.store, 'transaction', side_effect=AssertionError('the database')), patch.object(egress, 'client', side_effect=AssertionError('a download')):
            for client_id in (registered, DOCUMENT, 'custom-agents', 'dcr_' + 'x' * 32, 'https://evil.example/canary.json', 'x\x00', 'KAIROS-MEM'):
                with self.subTest(client_id=client_id):
                    self.refused(self.start(client_id=client_id), 'invalid_client', 401)
                    self.refused(self.poll('x' * 43, client_id=client_id), 'invalid_client', 401)
        self.assertEqual(self.grants(), 0)

    def test_what_a_request_may_say(self):
        for changed, code in (({'client_id': ...}, 'invalid_request'), ({'client_id': ''}, 'invalid_request'), ({'client_id': ['kairos-mem', 'kairos-mem']}, 'invalid_request'), ({'scope': ['read', 'write']}, 'invalid_request'),
                              ({'scope': 'admin'}, 'invalid_scope'), ({'scope': 'read ' + 'x' * 252}, 'invalid_scope'),
                              *(({'resource': resource}, 'invalid_target') for resource in ('https://other.example.com', URL + '//', URL + '/v1', URL + '#x', URL + '?x', 'https://user@kairos.example.com', 'canary'))):
            with self.subTest(changed=changed):
                self.refused(self.start(**changed), code)
        web = TestClient(self.app)
        for sent in ({'json': {'client_id': 'kairos-mem'}}, {'params': {'client_id': 'kairos-mem'}}, {'content': b'client_id=kairos-mem&x=%ff', 'headers': {'Content-Type': FORM}}, {'content': 'client_id=kairos-mem&x=' + 'a' * 17000, 'headers': {'Content-Type': FORM}}):
            with self.subTest(sent=str(sent)[:50]):
                self.refused(web.post('/oauth/device_authorization', **sent), 'invalid_request')
        self.assertEqual(self.grants(), 0)

    def test_the_resource_and_the_scope_that_are_kept(self):
        for sent, kept in ((..., URL), ('', URL), (URL + '/', URL), (URL + '/mcp/', URL + '/mcp'), ('HTTPS://Kairos.Example.com:443', URL)):
            with self.subTest(resource=sent):
                self.assertEqual(self.row(self.device(resource=sent)['device_code'], 'resource')[0], kept)
        for sent, kept in ((..., None), ('write read', 'read write'), ('read offline_access', 'read')):
            with self.subTest(scope=sent):
                self.assertEqual(self.row(self.device(scope=sent)['device_code'], 'requested_scope')[0], kept)

    def test_thirty_a_minute_for_each_ip(self):
        self.assertEqual(limits.IP_WINDOWS['device_authorization'], (30, 60))
        web = TestClient(self.app)
        for _ in range(30):
            self.assertEqual(web.post('/oauth/device_authorization').status_code, 400)
        answer = web.post('/oauth/device_authorization', data={'client_id': 'kairos-mem'})
        self.refused(answer, 'rate_limited', 429)
        self.assertRegex(answer.headers['retry-after'], '^[1-9][0-9]*$')
        self.assertEqual(self.grants(), 0)

    def test_the_codes_are_random_and_the_ones_for_people_have_nothing_to_confuse(self):
        self.assertEqual(store_oauth.USER_ALPHABET, 'BCDFGHJKLMNPQRSTVWXZ')
        made = [store_oauth.new_user_code() for _ in range(400)]
        self.assertEqual(set(''.join(made)), set(store_oauth.USER_ALPHABET))
        self.assertEqual({len(code) for code in made}, {8})
        self.assertEqual(len(set(made)), 400)

    def test_a_code_that_is_taken_is_made_again_three_times(self):
        taken = store_oauth.new_user_code()
        with patch.object(store_oauth, 'new_user_code', return_value=taken):
            self.device()
        with patch.object(store_oauth, 'new_user_code', side_effect=[taken, taken, taken, 'BCDFGHJK']):
            self.assertEqual(self.device()['user_code'], 'BCDF-GHJK')
        with patch.object(store_oauth, 'new_user_code', return_value=taken) as made:
            answer = self.start()
        self.refused(answer, 'temporarily_unavailable', 503)
        self.assertRegex(answer.headers['retry-after'], '^[1-9][0-9]*$')
        self.assertEqual((made.call_count, self.grants()), (4, 2))

    def test_without_a_public_url(self):
        self.app = self.server(public_url='')
        self.refused(self.start(), 'not_found', 404)

    def test_the_cookie_of_a_session_changes_nothing(self):
        client, _ = self.session('leo')
        self.assertEqual(client.post('/oauth/device_authorization', data={'client_id': 'kairos-mem'}, headers={'Origin': 'https://attacker.example'}).status_code, 200)
        self.assertIsNone(self.count('SELECT actor_id FROM memory.oauth_grants'))


class VerifyTests(DeviceFixture):
    def failures(self, user_id=None):
        return self.count("SELECT count(*) FROM memory.login_attempts WHERE username=%s", limits.code_key(user_id or self.leo))

    def test_the_code_as_people_write_it(self):
        device = self.device()
        plain = device['user_code'].replace('-', '')
        for typed in (device['user_code'], plain, plain.lower(), ' %s %s ' % (plain[:4].lower(), plain[4:]), '-'.join(plain), '\t' + device['user_code'] + '\n'):
            with self.subTest(typed=typed):
                answer = self.verify(typed)
                self.assertEqual((answer.status_code, set(answer.json())), (200, {'request_id'}), answer.text)
        self.assertEqual(answer.json()['request_id'], self.row(device['device_code'], 'id')[0])
        self.assertEqual((self.row(device['device_code'])[:2], self.failures()), (('pending', self.leo), 0), 'a good code is no failure, and it decides nothing')

    def test_only_a_session_may_and_with_its_csrf_token(self):
        # R1: an agent with a token that reads would verify and approve another one for itself
        device = self.device()
        root = sign_in(self.auth, 'root-user', '198.51.100.7')['actor']
        legacy = self.store.create_key(root, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read', 'admin']})['token']
        with self.store.transaction() as c:
            oauth, ci = (self.store.issue_token(c, root, kind, 'T', ['p1'], ['read'], 90, **given)['token'] for kind, given in (('oauth', {'client_id': 'kairos-mem', 'resource': URL}), ('ci', {})))
        for token in (legacy, oauth, ci):
            for code in (device['user_code'], WRONG, 'x'):
                with self.subTest(token=token[:4], code=code):
                    answer = TestClient(self.app).post('/v1/oauth/device/verify', json={'user_code': code}, headers={'Authorization': 'Bearer ' + token})
                    self.assertEqual((answer.status_code, answer.json()['error']['code']), (403, 'forbidden'))
        self.assertEqual(TestClient(self.app).post('/v1/oauth/device/verify', json={'user_code': device['user_code']}).status_code, 401)
        client, headers = self.session('leo')
        for wrong in ({}, {**headers, 'X-CSRF-Token': 'x'}, {**headers, 'Origin': 'https://attacker.example'}):
            self.assertEqual(self.verify(device['user_code'], session=(client, wrong)).status_code, 403)
        self.assertEqual((self.row(device['device_code'])[1], self.failures(root['id'])), (None, 0))

    def test_whatever_is_wrong_with_a_code_is_the_same_404(self):
        denied, approved, expired = (self.device() for _ in range(3))
        self.decide(self.request_of(denied), approve=False)
        self.decide(self.request_of(approved))
        self.expire(expired['device_code'], '1 second')
        self.observer.execute('DELETE FROM memory.login_attempts')
        for name, code in (('unknown', WRONG), ('denied', denied['user_code']), ('approved', approved['user_code']), ('expired', expired['user_code'])):
            with self.subTest(code=name):
                answer = self.verify(code)
                self.assertEqual((answer.status_code, answer.json()['error']), (404, NOT_FOUND))
        self.assertEqual(self.failures(), 4)
        for code in ('', ' ', 'BBBB', 'BBBB-BBBBB', 'AAAA-AAAA', 'BBBB-BBB0', 'BBBB_BBBB', '\x00', '\u00f1', 'B' * 5000, "' OR 1=1"):
            with self.subTest(code=code[:12]):
                answer = self.verify(code)
                self.assertEqual((answer.status_code, answer.json()['error']), (404, NOT_FOUND))
        self.assertEqual(self.failures(), 4, 'what cannot be a code is a slip of the fingers, not a guess')

    def test_what_is_not_text_is_not_a_request(self):
        client, headers = self.session('leo')
        for body in ({}, {'user_code': None}, {'user_code': 7}, {'user_code': [WRONG]}, {'user_code': WRONG, 'extra': 1}):
            with self.subTest(body=body):
                self.assertEqual(client.post('/v1/oauth/device/verify', json=body, headers=headers).status_code, 422)

    def test_five_wrong_codes_stop_the_user_in_all_its_sessions(self):
        good = self.device()
        first, second = self.session('leo'), self.session('leo')
        for n in range(5):
            self.assertEqual(self.verify(WRONG, session=(first, second)[n % 2]).status_code, 404)
        self.assertEqual(self.failures(), 5, 'the 404 did not take the count back')
        for session in (first, second, self.session('leo')):
            for code in (WRONG, good['user_code']):
                answer = self.verify(code, session=session)
                self.assertEqual((answer.status_code, answer.json()['error']['code']), (429, 'too_many_codes'), answer.text)
                seconds = int(answer.headers['retry-after'])
                self.assertTrue(880 <= seconds <= 900, seconds)
                self.assertEqual(answer.json()['error']['retry_after'], seconds)
        self.assertEqual((self.failures(), self.row(good['device_code'])[1]), (5, None))
        self.assertEqual(first[0].get('/v1/projects').status_code, 200, 'nothing else of the portal stops')
        self.assertEqual(self.verify(good['user_code'], 'ana').status_code, 200, 'nor another user')
        self.observer.execute("UPDATE memory.login_attempts SET happened_at=happened_at-interval '15 minutes'")
        self.assertEqual(self.verify(good['user_code']).status_code, 200)

    def test_the_count_is_its_own(self):
        # neither the limit of the login (another number and another window) nor the one of the lookups
        self.app = self.server(login_max_failures=1, login_window=60)
        self.addCleanup(limits.configure_login, limits.DEFAULT_MAX_FAILURES, limits.DEFAULT_WINDOW)
        for _ in range(4):
            self.assertEqual(self.verify(WRONG).status_code, 404)
        self.observer.execute("UPDATE memory.login_attempts SET happened_at=happened_at-interval '14 minutes'")
        self.assertEqual(self.verify(self.device()['user_code']).status_code, 200, 'four, and a good one')
        client, headers = self.session('leo')
        for _ in range(6):
            self.assertEqual(client.get('/v1/users/lookup', params={'q': 'nobody'}).status_code, 404)
        self.assertEqual(self.verify(WRONG).status_code, 404, 'the fifth')
        self.assertEqual(self.verify(WRONG).status_code, 429)

    def test_guesses_at_the_same_time_are_five_too(self):
        actors, found = [sign_in(self.auth, 'leo', '198.51.100.%d' % n)['actor'] for n in range(10, 18)], []
        barrier = threading.Barrier(len(actors))

        def guess(actor):
            barrier.wait(30)
            try:
                found.append(self.store.verify_device_code(actor, WRONG))
            except MemoryError as exc:
                found.append(exc.code)
        threads = [threading.Thread(target=guess, args=(actor,)) for actor in actors]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(sorted(found), ['not_found'] * 5 + ['too_many_codes'] * 3)

    def test_a_failure_while_it_searches_is_no_free_guess(self):
        # nothing was found out, so nothing is counted: but nor is anything answered
        real = psycopg.Connection.execute

        def broken(connection, query, *args, **kwargs):
            if 'user_code_hash=' in str(query):
                raise RuntimeError('canary')
            return real(connection, query, *args, **kwargs)
        client, headers = self.session('leo')
        with patch.object(psycopg.Connection, 'execute', broken):
            answer = TestClient(self.app, raise_server_exceptions=False, cookies=client.cookies).post('/v1/oauth/device/verify', json={'user_code': WRONG}, headers=headers)
        self.assertEqual((answer.status_code, 'canary' in answer.text), (503, False))

    def test_the_failures_go_with_the_ones_of_the_login(self):
        self.verify(WRONG)
        self.observer.execute("UPDATE memory.login_attempts SET happened_at=happened_at-interval '31 days'")
        prune_tables(self.store, RETENTION_DEFAULTS)
        self.assertEqual(self.failures(), 0)


class OwnerTests(DeviceFixture):
    """R20: who wrote the code sees the request and decides it, and nobody else. Without this, somebody writes its own code and sends another one straight to the consent page."""

    def look(self, request_id, who='leo'):
        client, _ = self.session(who)
        return client.get('/v1/oauth/requests/' + request_id)

    def test_what_the_consent_page_shows(self):
        answer = self.look(self.request_of(self.device()))
        self.assertEqual(answer.status_code, 200, answer.text)
        body = answer.json()
        body.pop('id'), body.pop('expires_at'), body.pop('projects')
        self.assertEqual(body, {'flow': 'device', 'client': {'name': 'Kairos Mem', 'kind': 'first_party', 'host': None}, 'redirect_uri': None, 'level': 'read_write', 'account': 'leo', 'ttl_days': [90, 180, 365], 'default_ttl_days': 90})

    def nothing_for(self, request_id, who):
        for answer in (self.look(request_id, who), self.decide(request_id, who, level='read'), self.decide(request_id, who, approve=False)):
            with self.subTest(who=who, request=answer.request.method):
                self.assertEqual((answer.status_code, answer.json()['error']), (404, NOT_FOUND))

    def test_a_request_nobody_verified_does_not_exist(self):
        request_id = self.row(self.device()['device_code'], 'id')[0]
        for who in ('leo', 'root-user'):
            self.nothing_for(request_id, who)
        self.assertEqual(self.count('SELECT status FROM memory.oauth_grants'), 'pending')

    def test_a_request_that_another_verified_does_not_exist_either(self):
        device = self.device()
        request_id = self.request_of(device, 'ana')
        for who in ('leo', 'root-user'):
            self.nothing_for(request_id, who)
        self.assertEqual(self.request_of(device, 'leo'), request_id, 'whoever writes it later has it')
        self.nothing_for(request_id, 'ana')
        self.assertEqual(self.decide(request_id, 'leo').status_code, 200)
        self.assertEqual(self.row(device['device_code'])[:2], ('approved', self.leo))

    def test_a_decision_that_waits_while_another_takes_the_request_decides_nothing(self):
        for approve in (True, False):
            with self.subTest(approve=approve):
                device = self.device()
                request_id, out = self.request_of(device), []
                ana = self.count("SELECT id FROM memory.actors WHERE username='ana'")
                actor = sign_in(self.auth, 'leo', '198.51.100.40')['actor']

                def decide():
                    try:
                        out.append(self.store.decide_oauth_request(actor, request_id, approve, ['p1'], 'read', 90))
                    except Exception as exc:  # what the assertions look at
                        out.append(exc)
                thread = threading.Thread(target=decide)
                with self.psycopg.connect(self.dsn) as holder:
                    holder.execute('UPDATE memory.oauth_grants SET actor_id=%s WHERE id=%s', (ana, request_id))
                    thread.start()
                    while thread.is_alive() and not self.someone_waits_for_a_lock():
                        pass  # each pass is a round trip to the database
                    self.assertTrue(self.someone_waits_for_a_lock())
                thread.join(60)
                self.assertIsInstance(out[0], NotFound)
                self.assertEqual(self.row(device['device_code'])[:2], ('pending', ana))

    def test_a_code_written_while_its_request_is_decided_is_a_404(self):
        device = self.device()
        request_id = self.request_of(device)
        leo, ana = (sign_in(self.auth, name, '198.51.100.%d' % n)['actor'] for n, name in enumerate(('leo', 'ana'), 50))
        waited, first, second = self.run_pair(lambda: self.store.decide_oauth_request(leo, request_id, True, ['p1'], 'read', 90), lambda: self.store.verify_device_code(ana, device['user_code']), 'oauth.approved')
        self.assertEqual((waited, first['flow'], type(second).__name__), (True, 'device', 'NotFound'))
        self.assertEqual(self.row(device['device_code'])[:2], ('approved', self.leo))

    def test_the_code_flow_asks_for_no_code(self):
        self.assertEqual(self.look(self.request(), 'ana').status_code, 200)


class PollTests(DeviceFixture):
    def test_the_whole_way(self):
        device = self.device()
        code = device['device_code']
        self.says(code, 'authorization_pending')
        self.says(code, 'slow_down')
        self.assertEqual(self.decide(self.request_of(device), level='read', ttl_days=180).json(), {'status': 'approved', 'redirect_to': None})
        answer = self.poll(code)  # too early again, and it gets the token
        self.assertEqual((answer.status_code, answer.headers['cache-control'], answer.headers['pragma']), (200, 'no-store', 'no-cache'), answer.text)
        body = answer.json()
        token = body.pop('access_token')
        self.assertRegex(token, '^mpo_[A-Za-z0-9_-]{43}$')
        self.assertEqual(body, {'token_type': 'Bearer', 'expires_in': 180 * 86400, 'scope': 'read'})
        row = self.observer.execute('SELECT id,actor_id,name,project_ids,scopes,kind,client_id,client_name,resource,grant_id FROM memory.api_keys WHERE token_hash=%s', (token_hash(token),)).fetchone()
        self.assertEqual(row[1:], (self.leo, 'Kairos Mem', ['p1'], ['read'], 'oauth', 'kairos-mem', 'Kairos Mem', URL, self.row(code, 'id')[0]))
        self.assertEqual(self.observer.execute('SELECT status,key_id,round(extract(epoch FROM expires_at-exchanged_at)/3600)::int FROM memory.oauth_grants').fetchone(), ('exchanged', row[0], 24))
        self.assertTrue(self.works(token))

    def test_a_second_question_after_the_token_takes_it_away(self):
        code = self.approved()
        token = self.poll(code).json()['access_token']
        self.assertTrue(self.works(token))
        self.says(code, 'invalid_grant')
        self.assertFalse(self.works(token))
        self.says(code, 'invalid_grant')
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='oauth.code_reused' AND actor_id=%s", self.leo), 1, 'the revocation was committed, once')
        self.assertEqual(self.tokens(), 1)

    def test_also_from_a_member_that_administers_nothing_and_from_a_disabled_user(self):
        member, disabled = self.approved('ana', level='read'), self.approved('leo')
        tokens = [self.poll(code).json()['access_token'] for code in (member, disabled)]
        self.observer.execute('DELETE FROM memory.project_grants WHERE actor_id=%s', (self.leo,))
        self.observer.execute('UPDATE memory.actors SET disabled=true WHERE id=%s', (self.leo,))
        for code, token in zip((member, disabled), tokens):
            self.says(code, 'invalid_grant')
            self.assertEqual(self.count('SELECT count(*) FROM memory.api_keys WHERE token_hash=%s AND revoked_at IS NOT NULL', token_hash(token)), 1)

    def test_of_two_questions_at_once_one_gets_the_token_and_the_other_ends_it(self):
        # A real race on PostgreSQL: the first stops with its transaction open after it stored the token, and the second is seen waiting for the row.
        code = self.approved()
        ask = lambda: self.store.poll_device(code, 'kairos-mem')  # noqa: E731
        waited, one, two = self.run_pair(ask, ask, 'key.created')
        self.assertEqual((waited, two), (True, (None, 'invalid_grant')))
        self.assertIsNone(one[1])
        self.assertFalse(self.works(one[0]['token']))
        self.assertEqual(self.tokens(), 1)

    def test_revoke_keys_also_ends_an_approval_that_waits_for_its_token(self):
        code = self.approved()
        self.assertEqual(self.store.operator_revoke_keys('leo')['keys_revoked'], 0)
        self.says(code, 'access_denied')
        self.assertEqual(self.tokens(), 0)

    def test_a_question_while_the_user_decides_waits_for_the_answer(self):
        actor = sign_in(self.auth, 'leo', '198.51.100.60')['actor']
        for approve, audited, outcome in ((True, 'oauth.approved', None), (False, 'oauth.denied', 'access_denied')):
            with self.subTest(approve=approve):
                device = self.device()
                request_id = self.request_of(device)
                waited, _, polled = self.run_pair(lambda: self.store.decide_oauth_request(actor, request_id, approve, ['p1'], 'read', 90), lambda: self.store.poll_device(device['device_code'], 'kairos-mem'), audited)
                self.assertEqual((waited, polled[1], bool(polled[0])), (True, outcome, approve))

    def test_another_client_changes_nothing_in_any_state(self):
        # only one client is ours today: with a second one, a code would still be of the one that asked for it
        other = oauth_clients.Client('other', 'Other', (), (DEVICE,), 'first_party')
        pending, approved, used = self.device()['device_code'], self.approved(), self.approved()
        token = self.poll(used).json()['access_token']
        with patch.dict(oauth_clients.FIRST_PARTY, {'other': other}):
            for code in (pending, approved, used):
                before = self.row(code)
                self.says(code, 'invalid_grant', client_id='other')
                self.assertEqual(self.row(code), before)
        self.assertTrue(self.works(token))
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='oauth.code_reused'"), 0)

    def test_a_refusal_and_the_end_of_the_time(self):
        device = self.device()
        self.assertEqual(self.decide(self.request_of(device), approve=False).json(), {'status': 'denied', 'redirect_to': None})
        self.says(device['device_code'], 'access_denied')
        self.expire(device['device_code'], '5 minutes')
        self.says(device['device_code'], 'access_denied')  # what the user said goes before the clock
        late = self.device()['device_code']
        self.says(late, 'authorization_pending')
        self.expire(late, '1 second')
        self.says(late, 'expired_token')
        self.assertEqual(self.tokens(), 0)

    def test_an_approval_lasts_sixty_seconds(self):
        code = self.approved()
        self.assertEqual(self.count('SELECT round(extract(epoch FROM expires_at-decided_at))::int FROM memory.oauth_grants'), 60)
        self.expire(code, '1 millisecond')
        self.says(code, 'expired_token')
        self.assertEqual(self.tokens(), 0)

    def test_each_question_too_early_adds_five_seconds_up_to_thirty(self):
        code = self.device()['device_code']
        self.says(code, 'authorization_pending')
        for interval in (10, 15, 20, 25, 30, 30):
            self.says(code, 'slow_down')
            self.assertEqual(self.row(code)[2], interval)
        self.wait(code, 29)
        self.says(code, 'slow_down')
        self.wait(code, 30)
        self.says(code, 'authorization_pending')
        self.assertEqual(self.row(code)[2], 30)
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action LIKE 'oauth%%'"), 0)

    def test_what_each_question_writes(self):
        code = self.device()['device_code']
        writes = re.compile('UPDATE|INSERT|DELETE', re.I)
        for device_code, expected in ((code, 1), (code, 1), ('x' * 43, 0)):  # the first, one too early, and one that is not of anybody
            with self.statements() as seen:
                self.poll(device_code)
            found = [query for query in seen if writes.match(query)]
            self.assertEqual(len(found), expected, found)

    def test_a_code_that_does_not_exist(self):
        for code in ('x' * 43, 'x', '\x00', '\u00f1', 'x' * 5000, self.device()['user_code']):
            with self.subTest(code=code[:9]):
                self.says(code, 'invalid_grant')

    def test_the_code_of_one_flow_is_not_good_in_the_other(self):
        browser, device = self.code(), self.approved()
        self.says(browser, 'invalid_grant')
        self.refused(self.exchange(device), 'invalid_grant')
        self.assertEqual(self.tokens(), 0)

    def test_what_the_user_lost_between_the_decision_and_the_question(self):
        self.observer.execute("INSERT INTO memory.project_grants SELECT %s,'p2',unnest(ARRAY['write','publish','validate'])", (self.leo,))
        changes = {'a permission': "DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id='p1' AND permission='write'", 'one of the two projects': "DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id='p2'",
                   'the user': 'UPDATE memory.actors SET disabled=true WHERE id=%s'}
        for name, change in changes.items():
            with self.subTest(lost=name):
                code = self.approved(project_ids=['p1', 'p2'])
                self.observer.execute(change, (self.leo,))
                self.says(code, 'invalid_grant')
                self.assertEqual((self.tokens(), self.row(code)[0]), (0, 'approved'), 'nothing, and not a token with fewer projects')
                self.observer.execute('UPDATE memory.actors SET disabled=false WHERE id=%s', (self.leo,))
                self.observer.execute("INSERT INTO memory.project_grants SELECT %s,p,unnest(ARRAY['read','write','publish','validate']) FROM unnest(ARRAY['p1','p2']) p ON CONFLICT DO NOTHING", (self.leo,))

    def test_what_a_question_must_have(self):
        for changed, code in (({'device_code': ...}, 'invalid_request'), ({'device_code': ''}, 'invalid_request'), ({'device_code': ['a', 'b']}, 'invalid_request'), ({'client_id': ...}, 'invalid_request')):
            with self.subTest(changed=changed):
                self.refused(self.poll('x' * 43, **changed), code)
        code = self.approved()
        self.says(code, 'invalid_grant', resource='https://other.example.com')
        self.assertEqual(self.poll(code, resource=URL + '/mcp').status_code, 200, 'the two names of this server')

    def test_the_questions_have_a_limit_of_their_own(self):
        # R23: several devices behind one address do not stop the exchanges of the others, nor the other way round
        self.assertEqual((limits.IP_WINDOWS['device_poll'], limits.IP_WINDOWS['token']), ((300, 60), (60, 60)))
        web = TestClient(self.app)
        ask = lambda grant: web.post('/oauth/token', data={'grant_type': grant, 'client_id': 'kairos-mem'}).status_code  # noqa: E731
        self.assertEqual([ask('authorization_code') for _ in range(61)], [400] * 60 + [429])
        self.assertEqual([ask(DEVICE) for _ in range(301)], [400] * 300 + [429])
        self.now += 60
        self.assertEqual([ask(DEVICE) for _ in range(301)].count(429), 1)
        self.assertEqual(ask('authorization_code'), 400)

    def test_a_failure_of_the_service_is_not_an_answer_about_the_code(self):
        with patch.object(self.store, 'poll_device', side_effect=StoreBusy()):
            self.refused(self.poll('x' * 43), 'store_busy', 503)

    def test_no_code_reaches_the_audit(self):
        device = self.device()
        self.verify(WRONG)
        self.decide(self.request_of(device))
        token = self.poll(device['device_code']).json()['access_token']
        self.poll(device['device_code'])
        rows = str([self.observer.execute('SELECT * FROM memory.' + table).fetchall() for table in ('audit_events', 'oauth_grants', 'login_attempts')])
        for secret in (device['device_code'], device['user_code'], device['user_code'].replace('-', ''), token, 'BBBBBBBB'):
            self.assertNotIn(secret, rows)


class LifeTests(DeviceFixture):
    """R24: what a device is told of its time does not depend on whether somebody else asked for something meanwhile."""

    def sweeps(self):
        return {'a sign-in with the browser': self.request, 'another device': self.device, 'prune-tables': lambda: prune_tables(self.store, RETENTION_DEFAULTS)}

    def test_a_device_finds_out_for_ten_minutes_more(self):
        for name, sweep in self.sweeps().items():
            for ago, left in (('9 minutes 50 seconds', True), ('10 minutes 1 second', False)):
                with self.subTest(sweep=name, ago=ago):
                    self.observer.execute('DELETE FROM memory.oauth_grants')
                    waiting, denied, approved = self.device(), self.device(), self.device()
                    self.decide(self.request_of(denied), approve=False)
                    self.decide(self.request_of(approved))
                    for device in (waiting, denied, approved):
                        self.expire(device['device_code'], ago)
                    sweep()
                    for device, code in ((waiting, 'expired_token'), (denied, 'access_denied'), (approved, 'expired_token')):
                        self.says(device['device_code'], code if left else 'invalid_grant')

    def test_the_ones_of_a_browser_go_as_before(self):
        for name, sweep in self.sweeps().items():
            with self.subTest(sweep=name):
                old = self.request()
                self.observer.execute("UPDATE memory.oauth_grants SET expires_at=clock_timestamp()-interval '1 second' WHERE id=%s", (old,))
                sweep()
                self.assertEqual(self.count('SELECT count(*) FROM memory.oauth_grants WHERE id=%s', old), 0)

    def test_each_request_takes_away_up_to_twenty(self):
        self.device()
        self.observer.execute("INSERT INTO memory.oauth_grants(id,flow,client_id,expires_at) SELECT 'old-'||n,'device','kairos-mem',clock_timestamp()-interval '1 hour' FROM generate_series(1,25) n")
        self.device()
        self.assertEqual(self.grants(), 7)

    def test_the_dry_run_counts_the_same(self):
        waiting = self.device()['device_code']
        for ago, expected in (('9 minutes', 0), ('11 minutes', 1)):
            self.expire(waiting, ago)
            self.assertEqual(prune_tables(self.store, RETENTION_DEFAULTS, dry_run=True)['tables']['oauth_grants']['would_delete'], expected)


class RegistrationTests(DeviceFixture):
    """R15: nobody but us is given the device grant."""

    def test_a_registration_does_not_get_it(self):
        web = TestClient(self.app)
        good = {'client_name': 'Agent', 'redirect_uris': [BACK], 'token_endpoint_auth_method': 'none'}
        answer = web.post('/oauth/register', json={**good, 'grant_types': [DEVICE, 'authorization_code', 'refresh_token']})
        self.assertEqual((answer.status_code, answer.json()['grant_types']), (201, ['authorization_code']))
        self.refused(web.post('/oauth/register', json={**good, 'grant_types': [DEVICE]}), 'invalid_client_metadata')

    def test_nor_does_a_document(self):
        document = {'client_id': DOCUMENT, 'client_name': 'Agent', 'redirect_uris': [BACK], 'grant_types': [DEVICE, 'authorization_code']}
        self.assertEqual(oauth_clients._from_document(DOCUMENT, document).grant_types, ('authorization_code',))
        with self.assertRaises(MemoryError):
            oauth_clients._from_document(DOCUMENT, {**document, 'grant_types': [DEVICE]})
