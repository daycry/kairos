"""T-63 (CA-33 to CA-35; rules R2, R6, R8, R9 and R11 to R13 of DC-06): `POST /oauth/token` exchanges the code once, and a second exchange takes the token away."""
import base64
import hashlib
from unittest.mock import patch
from urllib.parse import urlencode

from fastapi.testclient import TestClient

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import egress, limits, oauth_clients, store_oauth
from memory_platform.auth import token_hash
from memory_platform.errors import StoreBusy
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_store import event
from memory_platform.tests.test_oauth_authorize import BACK, URL, VERIFIER, OAuthFixture

FORM = 'application/x-www-form-urlencoded'


class TokenFixture(OAuthFixture):
    def code(self, who='leo', asked=None, **decision):
        answer = self.decide(self.request(**(asked or {})), who, **decision)
        self.assertEqual(answer.status_code, 200, answer.text)
        return dict(pair.split('=', 1) for pair in answer.json()['redirect_to'].split('?', 1)[1].split('&'))['code']

    def post(self, path, sent, **kwargs):
        self.now += 60
        return TestClient(self.app, raise_server_exceptions=False).post(path, content=urlencode({name: value for name, value in sent.items() if value is not ...}, doseq=True), headers={'Content-Type': FORM}, **kwargs)

    def exchange(self, issued, **changed):
        return self.post('/oauth/token', {'grant_type': 'authorization_code', 'code': issued, 'client_id': 'kairos-mem', 'redirect_uri': BACK, 'code_verifier': VERIFIER, 'resource': URL, **changed})

    def token(self, **given):
        return self.exchange(self.code(**given)).json()['access_token']

    def works(self, token):
        return TestClient(self.app).get('/v1/projects', headers={'Authorization': 'Bearer ' + token}).status_code == 200

    def refused(self, answer, code, status=400):
        self.assertEqual((answer.status_code, set(answer.json()), answer.json()['error']), (status, {'error', 'error_description'}, code), answer.text)
        self.assertNotIn('canary', answer.text)

    def tokens(self):
        return self.count("SELECT count(*) FROM memory.api_keys WHERE kind='oauth'")


class ExchangeTests(TokenFixture):
    def test_the_answer_and_the_token(self):
        request_id = self.request()
        code = self.decide(request_id, project_ids=['p1'], level='read', ttl_days=180).json()['redirect_to'].split('code=')[1].split('&')[0]
        answer = self.exchange(code)
        self.assertEqual((answer.status_code, answer.headers['cache-control'], answer.headers['pragma']), (200, 'no-store', 'no-cache'), answer.text)
        body = answer.json()
        token = body.pop('access_token')
        self.assertRegex(token, '^mpo_[A-Za-z0-9_-]{43}$')
        self.assertEqual(body, {'token_type': 'Bearer', 'expires_in': 180 * 86400, 'scope': 'read'}, 'without a refresh_token; the scope is the one given')
        row = self.observer.execute("SELECT id,actor_id,name,project_ids,scopes,kind,client_id,client_name,resource,grant_id,round(extract(epoch FROM expires_at-created_at)/86400)::int FROM memory.api_keys WHERE token_hash=%s", (token_hash(token),)).fetchone()
        self.assertEqual(row[1:], (self.leo, 'Kairos Mem', ['p1'], ['read'], 'oauth', 'kairos-mem', 'Kairos Mem', URL, request_id, 180))
        self.assertEqual(self.observer.execute('SELECT status,key_id,round(extract(epoch FROM expires_at-exchanged_at)/3600)::int FROM memory.oauth_grants').fetchone(), ('exchanged', row[0], 24))
        self.assertTrue(self.works(token))

    def test_the_scope_of_each_level(self):
        for level, scope in (('read', 'read'), ('write', 'write'), ('read_write', 'read write')):
            with self.subTest(level=level):
                self.assertEqual(self.exchange(self.code(level=level)).json()['scope'], scope)

    def test_an_error_in_the_exchange_neither_spends_the_code_nor_revokes(self):
        code = self.code()
        wrong = ({'code_verifier': 'w' * 43}, {'code_verifier': 'v' * 42}, {'code_verifier': 'v' * 129}, {'code_verifier': 'v' * 42 + '\u00f1'}, {'code_verifier': 'v' * 42 + '\x00'}, {'redirect_uri': 'http://127.0.0.1:53683/callback'}, {'client_id': 'dcr_' + 'x' * 32},
                 {'resource': 'https://other.example.com'}, {'resource': URL + '#x'}, {'resource': URL + '//'})
        for changed in wrong:
            with self.subTest(changed=changed):
                self.refused(self.exchange(code, **changed), 'invalid_grant')
        token = self.exchange(code).json()['access_token']
        for changed in wrong:
            with self.subTest(changed=changed, code='used'):
                self.refused(self.exchange(code, **changed), 'invalid_grant')
        self.assertTrue(self.works(token), 'whoever finds a used code cannot disconnect the user')
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='oauth.code_reused'"), 0)

    def test_a_verifier_of_another_length_is_refused_also_with_its_own_challenge(self):
        for verifier, status in (('v' * 42, 400), ('v' * 129, 400), ('v' * 43 + '!', 400), ('v' * 128, 200), ('-._~' * 11, 200)):
            with self.subTest(verifier=len(verifier)):
                challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
                self.assertEqual(self.exchange(self.code(asked={'code_challenge': challenge}), code_verifier=verifier).status_code, status)

    def test_a_second_exchange_takes_the_token_away(self):
        code = self.code()
        token = self.exchange(code).json()['access_token']
        self.assertTrue(self.works(token))
        self.refused(self.exchange(code), 'invalid_grant')
        self.assertFalse(self.works(token))
        self.refused(self.exchange(code), 'invalid_grant')
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='oauth.code_reused' AND actor_id=%s", self.leo), 1, 'the revocation was committed, once')
        self.assertEqual(self.tokens(), 1)

    def test_also_from_a_member_that_administers_nothing_and_from_a_disabled_user(self):
        member, disabled = self.code('ana', level='read'), self.code('leo')
        tokens = [self.exchange(code).json()['access_token'] for code in (member, disabled)]
        self.observer.execute("DELETE FROM memory.project_grants WHERE actor_id=%s", (self.leo,))
        self.observer.execute('UPDATE memory.actors SET disabled=true WHERE id=%s', (self.leo,))
        for code, token in zip((member, disabled), tokens):
            self.refused(self.exchange(code), 'invalid_grant')
            self.assertEqual(self.count('SELECT count(*) FROM memory.api_keys WHERE token_hash=%s AND revoked_at IS NOT NULL', token_hash(token)), 1)

    def test_of_two_exchanges_at_once_one_gets_the_token(self):
        # A real race on PostgreSQL: the first stops with its transaction open after it stored the token, and the second is seen waiting for the row of the code.
        for changed, revoked in (({}, True), ({'code_verifier': 'w' * 43}, False), ({'redirect_uri': 'http://127.0.0.1:1/callback'}, False)):
            with self.subTest(changed=changed):
                code = self.code()
                given = {'code': code, 'client_id': 'kairos-mem', 'redirect_uri': BACK, 'verifier': VERIFIER}
                second = {**given, **{'verifier' if name == 'code_verifier' else name: value for name, value in changed.items()}}
                waited, one, two = self.run_pair(lambda: self.store.exchange_code(**given), lambda: self.store.exchange_code(**second), 'key.created')
                self.assertEqual((waited, bool(one and one['token']), two), (True, True, None))
                self.assertEqual(self.works(one['token']), not revoked)

    def test_a_code_lasts_sixty_seconds_from_the_decision(self):
        code = self.code()
        self.observer.execute("UPDATE memory.oauth_grants SET expires_at=clock_timestamp()-interval '1 millisecond'")
        self.refused(self.exchange(code), 'invalid_grant')
        self.assertEqual(self.tokens(), 0)

    def test_a_code_that_does_not_exist(self):
        for code in ('x' * 43, 'x', '\x00', '\u00f1', 'x' * 5000):
            with self.subTest(code=code[:5]):
                self.refused(self.exchange(code), 'invalid_grant')

    def test_a_grant_that_was_refused_or_waits_gives_nothing(self):
        # neither has a code; one is put there, with everything a good grant has, to see that the state decides
        for approve in (None, False):
            request_id = self.request()
            if approve is False:
                self.decide(request_id, approve=False)
            self.observer.execute("UPDATE memory.oauth_grants SET code_hash=%s,actor_id=%s,project_ids='[\"p1\"]',scopes='[\"read\"]',ttl_days=90 WHERE id=%s", (token_hash(request_id), self.leo, request_id))
            self.refused(self.exchange(request_id), 'invalid_grant')
        self.assertEqual(self.tokens(), 0)

    def test_the_two_names_of_the_resource_are_the_same(self):
        for asked, sent, kept in ((URL + '/mcp/', URL + '/mcp/', URL + '/mcp'), (URL + '/mcp', URL, URL + '/mcp'), (URL, URL + '/mcp/', URL), (URL + '/', URL + '/', URL), (URL + '/mcp/', ..., URL + '/mcp')):
            with self.subTest(asked=asked, sent=str(sent)):
                answer = self.exchange(self.code(asked={'resource': asked}), resource=sent)
                self.assertEqual(answer.status_code, 200, answer.text)
                self.assertEqual(self.count('SELECT resource FROM memory.api_keys WHERE token_hash=%s', token_hash(answer.json()['access_token'])), kept)
                self.assertTrue(self.works(answer.json()['access_token']))

    def test_what_the_user_lost_between_the_decision_and_the_exchange(self):
        changes = {'a permission': "DELETE FROM memory.project_grants WHERE actor_id=%s AND permission='write'", 'the project': "DELETE FROM memory.project_grants WHERE actor_id=%s", 'the user': 'UPDATE memory.actors SET disabled=true WHERE id=%s'}
        for name, change in changes.items():
            with self.subTest(lost=name):
                code = self.code()
                self.observer.execute(change, (self.leo,))
                self.refused(self.exchange(code), 'invalid_grant')
                self.assertEqual(self.tokens(), 0)
                self.observer.execute('UPDATE memory.actors SET disabled=false WHERE id=%s', (self.leo,))
                self.observer.execute("INSERT INTO memory.project_grants SELECT %s,'p1',unnest(ARRAY['read','write','publish','validate']) ON CONFLICT DO NOTHING", (self.leo,))
        code = self.code()
        self.observer.execute("DELETE FROM memory.project_grants WHERE actor_id=%s AND permission='write'", (self.leo,))
        self.refused(self.exchange(code), 'invalid_grant')
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'p1','write')", (self.leo,))
        self.assertEqual(self.exchange(code).status_code, 200, 'nothing was spent')

    def test_revoke_keys_also_ends_an_approval_that_waits_for_its_token(self):
        used, others = self.exchange(self.code()).json()['access_token'], self.code('ana', level='read')
        code = self.code()
        self.assertEqual(self.store.operator_revoke_keys('leo')['keys_revoked'], 1)
        self.refused(self.exchange(code), 'invalid_grant')
        self.assertFalse(self.works(used))
        self.assertEqual(self.count("SELECT count(*) FROM memory.oauth_grants WHERE status='exchanged' AND actor_id=%s", self.leo), 1, 'the one that got its token keeps its state: a reuse is still noticed')
        self.assertEqual(self.exchange(others).status_code, 200, 'the approval of another user')
        self.assertEqual(self.exchange(self.code()).status_code, 200, 'a later approval is a new one')

    def test_an_exchange_and_revoke_keys_at_once_leave_no_live_token(self):
        # Real races on PostgreSQL, in both orders. The exchange locks the grant and then the user: it stops between the two, where a revocation that took them the other way round would deadlock.
        exchange = lambda code: self.store.exchange_code(code, 'kairos-mem', BACK, VERIFIER)  # noqa: E731
        revoke = lambda: self.store.operator_revoke_keys('leo')  # noqa: E731
        code = self.code()
        waited, one, two = self.run_held(lambda: exchange(code), revoke, store_oauth.hmac, 'compare_digest')
        self.assertEqual((waited, two), (True, {'username': 'leo', 'keys_revoked': 1}))
        self.assertFalse(self.works(one['token']))
        code = self.code()
        waited, one, two = self.run_pair(revoke, lambda: exchange(code), 'keys.revoked')
        self.assertEqual((waited, one, two), (True, {'username': 'leo', 'keys_revoked': 0}, None))

    def test_the_registered_client_is_marked_with_its_token(self):
        back = 'http://localhost:4/callback'
        registered = self.register()
        asked = {'client_id': registered, 'redirect_uri': back}
        answer = self.exchange(self.code(asked=asked), **asked)
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(self.count('SELECT count(*) FROM memory.oauth_clients WHERE client_id=%s AND last_token_at IS NOT NULL', registered), 1)
        code = self.code(asked=asked)
        self.observer.execute('DELETE FROM memory.oauth_clients')
        self.refused(self.exchange(code, **asked), 'invalid_grant')
        self.assertEqual((self.tokens(), self.count("SELECT count(*) FROM memory.oauth_grants WHERE status='exchanged'")), (1, 1), 'nothing of the second was stored')

    def test_a_client_without_a_name(self):
        client = oauth_clients.Client('dcr_' + 'n' * 32, None, (BACK,), ('authorization_code',), 'dcr')
        self.store.register_client(client, '198.51.100.1')
        asked = {'client_id': client.client_id}
        self.assertEqual(self.exchange(self.code(asked=asked), **asked).status_code, 200)
        self.assertEqual(self.observer.execute("SELECT name,client_name FROM memory.api_keys WHERE kind='oauth'").fetchone(), ('Unnamed application', None))

    def test_a_document_is_not_downloaded_again(self):
        document = 'https://app.example.com/agent/client.json'
        self.store.save_client_document(oauth_clients.Client(document, 'Agent', (BACK,), ('authorization_code',), 'cimd'), 600)
        self.app = self.server(oauth_cimd_hosts=('app.example.com',))
        code = self.code(asked={'client_id': document})
        self.observer.execute('DELETE FROM memory.oauth_clients')
        with patch.object(egress, 'client', side_effect=AssertionError('a download')):
            self.assertEqual(self.exchange(code, client_id=document).status_code, 200)
            self.refused(self.exchange('x' * 43, client_id=document + '.other'), 'invalid_grant')


class RequestTests(TokenFixture):
    def test_what_a_request_must_have(self):
        for changed, code, status in (({'grant_type': ...}, 'invalid_request', 400), ({'grant_type': ''}, 'invalid_request', 400), ({'client_id': ...}, 'invalid_request', 400), ({'code': ...}, 'invalid_request', 400), ({'code': ''}, 'invalid_request', 400),
                                      ({'redirect_uri': ...}, 'invalid_request', 400), ({'code_verifier': ...}, 'invalid_request', 400), ({'client_id': ['kairos-mem', 'kairos-mem']}, 'invalid_request', 400), ({'code': ['a', 'b']}, 'invalid_request', 400),
                                      ({'grant_type': 'refresh_token'}, 'unsupported_grant_type', 400), ({'grant_type': 'password'}, 'unsupported_grant_type', 400), ({'grant_type': oauth_clients.DEVICE}, 'invalid_request', 400),
                                      ({'client_id': 'custom-agents'}, 'invalid_client', 401), ({'client_id': 'x\x00'}, 'invalid_client', 401), ({'client_id': 'https://evil.example/client.json?x'}, 'invalid_client', 401)):
            with self.subTest(changed=changed):
                self.refused(self.exchange('x' * 43, **changed), code, status)

    def test_only_a_form(self):
        web = TestClient(self.app)
        good = {'grant_type': 'authorization_code', 'client_id': 'kairos-mem', 'code': 'x', 'redirect_uri': BACK, 'code_verifier': VERIFIER}
        for sent in ({'json': good}, {'content': b'\xff\xfe=%ff', 'headers': {'Content-Type': FORM}}, {'content': b'', 'headers': {'Content-Type': FORM}}, {'content': '&'.join('a%d=1' % n for n in range(2000)), 'headers': {'Content-Type': FORM}}, {'params': good}):
            with self.subTest(sent=str(sent)[:60]):
                self.refused(web.post('/oauth/token', **sent), 'invalid_request')

    def test_sixty_a_minute_for_each_ip(self):
        self.assertEqual(limits.IP_WINDOWS['token'], (60, 60))
        web = TestClient(self.app)
        for _ in range(60):
            self.assertEqual(web.post('/oauth/token').status_code, 400)
        answer = web.post('/oauth/token')
        self.refused(answer, 'rate_limited', 429)
        self.assertRegex(answer.headers['retry-after'], '^[1-9][0-9]*$')

    def test_a_failure_of_the_service_is_not_an_answer_about_the_code(self):
        for failure, code in ((StoreBusy(), 'store_busy'), (RuntimeError('canary'), 'service_unavailable')):
            with self.subTest(code=code), patch.object(self.store, 'exchange_code', side_effect=failure):
                self.refused(self.exchange('x' * 43), code, 503)

    def test_without_a_public_url(self):
        self.app = self.server(public_url='')
        self.refused(self.exchange('x' * 43), 'not_found', 404)

    def test_the_cookie_of_a_session_changes_nothing(self):
        code = self.code()
        other, _ = self.session('ana')
        answer = other.post('/oauth/token', data={'grant_type': 'authorization_code', 'code': code, 'client_id': 'kairos-mem', 'redirect_uri': BACK, 'code_verifier': VERIFIER}, headers={'Origin': 'https://attacker.example'})
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(self.count("SELECT actor_id FROM memory.api_keys WHERE kind='oauth'"), self.leo)

    def test_neither_the_code_nor_the_token_reach_the_audit(self):
        code = self.code()
        token = self.exchange(code).json()['access_token']
        self.exchange(code)
        rows = str(self.observer.execute('SELECT * FROM memory.audit_events').fetchall()) + str(self.observer.execute('SELECT * FROM memory.oauth_grants').fetchall())
        for secret in (code, token):
            self.assertNotIn(secret, rows)


class ProjectAdministratorTests(TokenFixture):
    """T-62 fix2: `admin` on a project is every permission on it, for a key as for a session; the key is still bounded by its own projects and permissions."""

    def call(self, token, method, path, **kwargs):
        answer = TestClient(self.app).request(method, path, headers={'Authorization': 'Bearer ' + token}, **kwargs)
        return answer.status_code

    def reads_and_writes(self, token, project):
        """The status of a read, a search across projects, a write and what only `admin` may do."""
        return (self.call(token, 'GET', '/v1/projects/%s/policy' % project), self.call(token, 'POST', '/v1/search', json={'q': 'synthetic', 'project_ids': [project], 'layers': ['episodic']}),
                self.call(token, 'POST', '/v1/events', json=event(project)), self.call(token, 'PUT', '/v1/projects/%s/policy' % project, json={'capture_mode': 'full', 'temporal_projection': False}))

    def permissions(self, token):
        body = TestClient(self.app).get('/v1/auth/me', headers={'Authorization': 'Bearer ' + token}).json()
        return {project: entry['permissions'] for project, entry in body['capabilities']['projects'].items()}, body['key']['scopes'], body['capabilities']['delegate_keys']

    def only(self, *granted, project='p2'):
        """`leo` with exactly these permissions on the project, which captures."""
        self.observer.execute('DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id=%s', (self.leo, project))
        for permission in granted:
            self.observer.execute('INSERT INTO memory.project_grants VALUES(%s,%s,%s)', (self.leo, project, permission))
        self.observer.execute("UPDATE memory.projects SET policy='{\"capture_mode\":\"full\",\"temporal_projection\":false}' WHERE id=%s", (project,))

    def test_whoever_accepts_a_project_connects_an_application_that_works(self):
        self.only()
        root, root_headers = self.session('root-user')
        self.assertEqual(root.put('/v1/projects/p2/owner', json={'actor_id': self.leo}, headers=root_headers).status_code, 202)
        leo, headers = self.session('leo')
        self.assertEqual(leo.post('/v1/projects/p2/owner/accept', headers=headers).status_code, 200)
        self.assertEqual(self.observer.execute("SELECT permission FROM memory.project_grants WHERE actor_id=%s AND project_id='p2'", (self.leo,)).fetchall(), [('admin',)])
        token = self.token(project_ids=['p2'])
        self.assertEqual(self.permissions(token), ({'p2': ['publish', 'read', 'validate', 'write']}, ['publish', 'read', 'validate', 'write'], {}))
        self.assertEqual(self.reads_and_writes(token, 'p2'), (200, 200, 202, 403))
        self.assertEqual([self.call(token, 'GET', '/v1/projects/%s/policy' % other) for other in ('p1', 'unknown')], [404, 404], 'a project out of the token, although its user has it')

    def test_admin_with_another_permission_is_every_permission_too(self):
        self.only('admin', 'read')
        self.assertEqual(self.reads_and_writes(self.token(project_ids=['p2']), 'p2'), (200, 200, 202, 403))
        self.assertEqual(self.reads_and_writes(self.token(project_ids=['p2'], level='read'), 'p2'), (200, 200, 403, 403))
        self.assertEqual(self.reads_and_writes(self.token(project_ids=['p2'], level='write'), 'p2'), (403, 403, 202, 403))

    def test_a_key_has_what_it_says_and_no_more(self):
        for granted, scopes, expected in ((('admin',), ['read'], (200, 200, 403, 403)), (('admin',), ['write'], (403, 403, 202, 403)), (('admin',), ['admin'], (200, 200, 202, 200)),
                                          (('read',), ['read', 'write', 'admin'], (200, 200, 403, 403)), (('write',), ['read'], (403, 403, 403, 403)), ((), ['read', 'admin'], (404, 404, 404, 404))):
            with self.subTest(granted=granted, scopes=scopes):
                self.only('admin')
                token = self.store.create_key(sign_in(self.auth, 'leo', '198.51.100.9')['actor'], {'name': 'k', 'project_ids': ['p2'], 'scopes': scopes})['token']
                self.only(*granted)
                self.assertEqual(self.reads_and_writes(token, 'p2'), expected)
