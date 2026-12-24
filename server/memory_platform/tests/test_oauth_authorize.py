"""T-62 (CA-32 to CA-34, CA-38; rules R1, R3 to R8 and R10 to R12 of DC-06): `/oauth/authorize`, the pending grant and the consent a user gives with its session."""
import base64
import hashlib
import json
import re
import threading
import time
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

from fastapi.testclient import TestClient
import httpx

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import egress, limits, oauth_clients, oauth_routes
from memory_platform.admin import prune_tables
from memory_platform.app import create_app
from memory_platform.auth import Auth, token_hash
from memory_platform.config import RETENTION_DEFAULTS, Settings
from memory_platform.errors import StoreBusy, Unauthorized
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_access_users import ORIGIN, UsersFixture

URL = 'https://kairos.example.com'
BACK = 'http://127.0.0.1:53682/callback'
VERIFIER = 'v' * 43
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b'=').decode()
ASKED = {'response_type': 'code', 'client_id': 'kairos-mem', 'redirect_uri': BACK, 'code_challenge': CHALLENGE, 'code_challenge_method': 'S256', 'state': 'st-1', 'scope': 'read write', 'resource': URL}
NOT_FOUND = {'code': 'not_found', 'message': 'Resource not found'}
DOCUMENT = 'https://app.example.com/agent/client.json'


def answers(status, content=b'', **headers):
    """Instead of `egress.client()`: the host of a document that answers this."""
    return httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(status, content=content, headers=headers)))


class OAuthFixture(UsersFixture):
    """The authorization server at URL. `root-user` administers; `ana` reads `p1`; `leo` reads and writes `p1`, without `admin`, and only reads `p2`."""
    now = 1000.0

    def setUp(self):
        super().setUp()
        self.auth = Auth(self.store, [ORIGIN], resources=oauth_routes.resources(URL))
        self.app = self.server()
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Project 2'})
        self.leo = self.store.create_user(self.admin, {'username': 'leo', 'project_ids': ['p1'], 'scopes': ['read', 'write', 'publish', 'validate']})['id']
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'p2','read')", (self.leo,))

    def server(self, **given):
        app = create_app(Settings(self.dsn, allowed_origins=(ORIGIN,), mount_mcp=False, **{'public_url': URL, 'oauth_redirect_hosts': ('app.example.com',), **given}), store=self.store, auth=self.auth)
        app.state.ip_window.clock = app.state.oauth_clients.window.clock = lambda: self.now
        return app

    def ask(self, app=None, **changed):
        """`GET /oauth/authorize`; `...` takes a parameter away and a list repeats it."""
        self.now += 60
        return TestClient(app or self.app, raise_server_exceptions=False).get('/oauth/authorize', params={name: value for name, value in {**ASKED, **changed}.items() if value is not ...}, follow_redirects=False)

    def request(self, **changed):
        """The identifier of a new pending grant."""
        answer = self.ask(**changed)
        self.assertEqual(answer.status_code, 302, answer.text)
        self.assertRegex(answer.headers['location'], '^' + re.escape(URL) + r'/app/connect\?request=[A-Za-z0-9_-]{43}$')
        return answer.headers['location'].split('=')[1]

    def register(self, uri='http://localhost:1/callback', name='Agent', **changed):
        client = oauth_clients.registration('application/json', json.dumps({'client_name': name, 'redirect_uris': [uri], 'token_endpoint_auth_method': 'none', **changed}).encode(), ('app.example.com',))
        self.store.register_client(client, '198.51.100.1')
        return client.client_id

    def decide(self, request_id, who='leo', session=None, **changed):
        client, headers = session or self.session(who)
        return client.post('/v1/oauth/requests/%s/decision' % request_id, json={'approve': True, 'project_ids': ['p1'], 'level': 'read_write', 'ttl_days': 90, **changed}, headers=headers)

    def grants(self):
        return self.count('SELECT count(*) FROM memory.oauth_grants')

    def answered(self, address, back=BACK):
        """The parameters the browser takes back to the client."""
        self.assertTrue(address.startswith(back + ('&' if '?' in back else '?')), address)
        pairs = parse_qsl(address[len(back) + 1:], keep_blank_values=True)
        self.assertEqual(len(dict(pairs)), len(pairs))
        return dict(pairs)

    def assert_page(self, answer, status=400):
        self.assertEqual((answer.status_code, answer.headers['content-type'], answer.headers.get('location')), (status, 'text/html; charset=utf-8', None), answer.text)
        policy = answer.headers['content-security-policy']
        self.assertIn("default-src 'none'", policy)
        self.assertIn("frame-ancestors 'none'", policy)
        self.assertEqual((answer.headers['cache-control'], answer.headers['referrer-policy'], answer.headers['x-content-type-options']), ('no-store', 'no-referrer', 'nosniff'))


class AuthorizeTests(OAuthFixture):
    def test_the_grant_waits_and_the_browser_goes_to_the_portal(self):
        answer = self.ask()
        self.assertEqual((answer.status_code, answer.headers['cache-control']), (302, 'no-store'))
        row = self.observer.execute("SELECT flow,client_id,client_name,redirect_uri,client_state,code_challenge,resource,requested_scope,status,actor_id,code_hash,round(extract(epoch FROM expires_at-created_at))::int "
                                    'FROM memory.oauth_grants WHERE id=%s', (answer.headers['location'].split('=')[1],)).fetchone()
        self.assertEqual(row, ('code', 'kairos-mem', 'Kairos Mem', BACK, 'st-1', CHALLENGE, URL, 'read write', 'pending', None, None, 600))

    def test_nothing_of_the_request_chooses_where_the_browser_goes(self):
        web = TestClient(self.app, base_url='http://evil.example')
        answer = web.get('/oauth/authorize', params=ASKED, headers={'Host': 'evil.example', 'X-Forwarded-Host': 'evil.example', 'X-Forwarded-Proto': 'http'}, follow_redirects=False)
        self.assertTrue(answer.headers['location'].startswith(URL + '/app/connect?request='))

    def test_the_resource_is_kept_in_one_of_its_two_forms(self):
        for asked, kept in ((URL, URL), (URL + '/', URL), (URL + '/mcp', URL + '/mcp'), (URL + '/mcp/', URL + '/mcp'), ('HTTPS://Kairos.Example.com:443/mcp/', URL + '/mcp')):
            with self.subTest(asked=asked):
                self.assertEqual(self.count('SELECT resource FROM memory.oauth_grants WHERE id=%s', self.request(resource=asked)), kept)

    def test_the_errors_go_back_to_the_client_with_its_state_and_who_answers(self):
        for code, changed in (('invalid_request', {'response_type': ...}), ('unsupported_response_type', {'response_type': 'token'}), ('invalid_request', {'code_challenge': ...}), ('invalid_request', {'code_challenge': ''}),
                              ('invalid_request', {'code_challenge': 'a' * 42}), ('invalid_request', {'code_challenge': 'a' * 44}), ('invalid_request', {'code_challenge': 'a' * 42 + '='}), ('invalid_request', {'code_challenge': 'a' * 42 + '\n'}),
                              ('invalid_request', {'code_challenge_method': 'plain'}), ('invalid_request', {'code_challenge_method': ...}), ('invalid_request', {'resource': ...}), ('invalid_request', {'resource': ''}),
                              *(('invalid_target', {'resource': resource}) for resource in (
                                  'https://other.example.com', URL + '//', URL + '/v1', URL + '/mcp//', URL + '/mcp/x', URL + '?x=1', URL + '?', URL + '#x', URL + '/mcp#', 'https://user@kairos.example.com', 'https://user:x@kairos.example.com/mcp',
                                  'https://kairos.example.com.evil.example', 'https://kairos.example.com:8443', 'http://kairos.example.com', 'https://kairos.example.com:', ' ' + URL, URL + '\n', URL + '\\', 'kairos.example.com', '/mcp', 'x')),
                              ('invalid_scope', {'scope': 'admin'}), ('invalid_scope', {'scope': 'read ' + 'x' * 252})):
            with self.subTest(changed=changed):
                answer = self.ask(**changed)
                self.assertEqual(answer.status_code, 302, answer.text)
                found = self.answered(answer.headers['location'])
                self.assertEqual((found.pop('error'), bool(found.pop('error_description'))), (code, True))
                self.assertEqual(found, {'state': 'st-1', 'iss': URL})
        self.assertEqual(self.grants(), 0)

    def test_a_state_is_needed_and_has_a_size(self):
        for state in (..., '', 'a' * 1025, 'a\nb', 'a\x00b', '\u00f1'):
            with self.subTest(state=state):
                found = self.answered(self.ask(state=state).headers['location'])
                self.assertEqual((found['error'], found['iss'], found.get('state')), ('invalid_request', URL, None))
        self.assertEqual(self.grants(), 0)
        longest = ('a b&c=d#?%' * 103)[:1024]
        self.assertEqual(self.count('SELECT client_state FROM memory.oauth_grants WHERE id=%s', self.request(state=longest)), longest)

    def test_the_query_of_a_registered_address_is_kept(self):
        back = 'http://localhost:1/callback?a=b;c'
        found = self.answered(self.ask(client_id=self.register(back), redirect_uri=back, resource=...).headers['location'], back)
        self.assertEqual(found['error'], 'invalid_request')

    def test_an_unknown_client_or_address_is_a_page_and_never_a_redirect(self):
        registered = self.register()
        for changed in ({'client_id': 'custom-agents'}, {'client_id': ...}, {'client_id': ''}, {'client_id': 'dcr_' + 'x' * 32}, {'client_id': 'https://evil.example/client.json'}, {'client_id': 'canary'}, {'redirect_uri': ...}, {'redirect_uri': ''},
                        {'redirect_uri': 'http://127.0.0.1:53682/cb'}, {'redirect_uri': 'http://127.0.0.1:53682/callback/'}, {'redirect_uri': 'https://evil.example/canary'}, {'redirect_uri': BACK + '?code=x'},
                        {'client_id': registered}, {'client_id': registered, 'redirect_uri': 'http://127.0.0.1:1/callback'}):
            for worse in ({}, {'state': ..., 'resource': 'https://canary.example', 'response_type': 'token'}):  # whatever else is wrong
                with self.subTest(changed=changed, worse=worse):
                    answer = self.ask(**{**changed, **worse})
                    self.assert_page(answer)
                    self.assertNotIn('canary', answer.text + str(answer.headers))
                    self.assertNotIn('evil', answer.text)
        self.assertEqual(self.grants(), 0)

    def test_the_page_of_an_unknown_client_says_how_to_go_on(self):
        page = self.ask(client_id='dcr_' + 'x' * 32).text
        self.assertIn('cierra la sesi\u00f3n', page)
        self.assertIn('MCP', page)
        self.assertNotIn('cierra la sesi\u00f3n', self.ask(redirect_uri='http://127.0.0.1/x').text)

    def test_an_application_of_a_host_that_is_not_allowed_is_told_whom_to_ask(self):
        # the announcement of CIMD is for everybody: with the host of one provider, the programs of the others come with their document too, and connecting again changes nothing
        whom, again = 'Kairos no admite esta aplicaci\u00f3n en este servidor. Pide a quien lo administra que la permita.', 'cierra la sesi\u00f3n'
        address, other = 'https://other.example.com/agent/canary.json', 'dcr_' + 'x' * 32
        for given, client_id, text in (({'oauth_cimd_hosts': ('app.example.com',)}, address, whom), ({'oauth_cimd_hosts': ('app.example.com',), 'oauth_dcr': False}, address, whom), ({'oauth_dcr': False}, address, whom),
                                       ({}, address, again),  # CIMD is off: the program that connects again registers itself
                                       ({'oauth_cimd_hosts': ('app.example.com',)}, other, again), ({'oauth_cimd_hosts': ('app.example.com',)}, 'http://other.example.com/x.json', again),
                                       ({'oauth_cimd_hosts': ('app.example.com',)}, 'https://other.example.com/x.json?canary', again), ({'oauth_cimd_hosts': ('app.example.com',)}, address + 'x' * 512, again)):
            with self.subTest(given=given, client_id=client_id[:60]), patch.object(egress, 'client', side_effect=AssertionError('a download')):
                answer = self.ask(self.server(**given), client_id=client_id)
                self.assert_page(answer)
                self.assertEqual((whom in answer.text, again in answer.text), (text == whom, text == again), answer.text)
                self.assertEqual('does not accept this application' in answer.text, text == whom, 'in English too')
                self.assertNotIn('canary', answer.text)
                self.assertNotIn('other.example', answer.text)
        # an allowed host whose document is not good is not this case
        with patch.object(egress, 'client', return_value=answers(404)):
            self.assertIn(again, self.ask(self.server(oauth_cimd_hosts=('app.example.com',)), client_id='https://app.example.com/gone.json').text)

    def test_the_start_warns_when_one_of_the_two_known_hosts_is_missing(self):
        for hosts, missing in ((('claude.ai',), 'chatgpt.com'), (('app.example.com', 'chatgpt.com'), 'claude.ai')):
            with self.subTest(hosts=hosts), self.assertLogs('kairos', level='WARNING') as logged:
                self.server(oauth_cimd_hosts=hosts)
                self.assertEqual([(record.kairos_event, record.kairos_fields) for record in logged.records], [('oauth_cimd_host_missing', {'code': missing})])
        for hosts in ((), ('app.example.com',), ('chatgpt.com', 'claude.ai')):
            with self.subTest(hosts=hosts), self.assertNoLogs('kairos', level='WARNING'):
                self.server(oauth_cimd_hosts=hosts)

    def test_an_answer_writes_its_spaces_so_that_every_program_reads_them(self):
        location = self.ask(response_type=..., state='a b+c').headers['location']
        self.assertNotIn('+', location)
        self.assertIn('error_description=response_type%20is%20required', location)
        found = self.answered(location)
        self.assertEqual((found['error_description'], found['state']), ('response_type is required', 'a b+c'))

    def test_a_repeated_parameter_is_a_page(self):
        for name in ('client_id', 'redirect_uri', 'state', 'resource', 'scope', 'code_challenge'):
            with self.subTest(name=name):
                self.assert_page(self.ask(**{name: [ASKED[name], ASKED[name]]}))
        self.assertEqual(self.grants(), 0)

    def test_kairos_is_not_a_redirector_for_whoever_registers(self):
        back = 'https://app.example.com/callback'
        registered = self.register(back)
        self.assert_page(self.ask(client_id=registered, redirect_uri=back, response_type='token'))
        self.request(client_id=registered, redirect_uri=back)

    def test_a_client_that_did_not_register_for_the_code(self):
        registered = 'dcr_' + 'd' * 32  # no registration gives this any more
        self.store.register_client(oauth_clients.Client(registered, 'Agent', ('http://localhost/callback',), (oauth_clients.DEVICE,), 'dcr'), '198.51.100.1')
        self.assertEqual(self.answered(self.ask(client_id=registered, redirect_uri='http://localhost:9/callback').headers['location'], 'http://localhost:9/callback')['error'], 'unauthorized_client')

    def test_thirty_a_minute_for_each_ip_before_anything_is_looked_up(self):
        self.assertEqual(limits.IP_WINDOWS['authorize'], (30, 60))
        web = TestClient(self.app)
        for _ in range(30):
            web.get('/oauth/authorize')
        with patch.object(self.app.state.oauth_clients, 'resolve') as resolve:
            answer = web.get('/oauth/authorize', params=ASKED, follow_redirects=False)
        resolve.assert_not_called()
        self.assert_page(answer, 429)
        self.assertRegex(answer.headers['retry-after'], '^[1-9][0-9]*$')

    def test_a_failure_of_the_service_is_a_page_too(self):
        for failure in (StoreBusy(), RuntimeError('canary')):
            with self.subTest(failure=failure), patch.object(self.store, 'create_oauth_request', side_effect=failure):
                answer = self.ask()
                self.assert_page(answer, 503)
                self.assertNotIn('canary', answer.text)

    def test_without_a_public_url_there_is_no_authorization(self):
        answer = self.ask(self.server(public_url=''))
        self.assertEqual((answer.status_code, answer.json()['error']), (404, 'not_found'))


class DownloadTests(OAuthFixture):
    CLIENT = 'https://app.example.com/agent/client.json'

    def test_thirty_downloads_a_minute_for_everybody(self):
        self.assertEqual(limits.IP_WINDOWS['client_document'], (30, 60))
        app = self.server(oauth_cimd_hosts=('app.example.com',))
        with patch.object(egress, 'client', side_effect=lambda size: answers(404)) as download:
            for n in range(30):
                self.assert_page(self.come(app, n))
            answer = self.come(app, 30)
            self.assert_page(answer, 503)
            self.assertRegex(answer.headers['retry-after'], '^[1-9][0-9]*$')
            self.assertEqual(download.call_count, 30)
            self.assertEqual(self.ask(app).status_code, 302, 'the clients that need no download go on')
            self.assert_page(self.ask(app, client_id=self.CLIENT))
            self.assertEqual(download.call_count, 31)

    def come(self, app, ip, **changed):
        """`ask` from the address `ip`, at the same instant."""
        self.now -= 60
        with patch('memory_platform.app.client_address', return_value='198.51.100.%d' % ip if isinstance(ip, int) else ip):
            return self.ask(app, **{'client_id': self.CLIENT, **changed})

    def test_five_a_minute_for_each_ip_so_that_one_does_not_spend_the_ones_of_everybody(self):
        app = self.server(oauth_cimd_hosts=('app.example.com',))
        good = 'https://app.example.com/good.json'
        self.store.save_client_document(oauth_clients.Client(good, 'Agent', (BACK,), ('authorization_code',), 'cimd'), 600)
        with patch.object(egress, 'client', side_effect=lambda size: answers(404)) as download:
            for address in ('2001:db8:1:2::%d', '198.51.100.200'):
                for changed in ({}, {'client_id': 'kairos-mem'}, {'client_id': good}, {'client_id': 'dcr_' + 'x' * 32}, {'client_id': 'https://evil.example/client.json'}):
                    for n in range(1, 6):
                        answer = self.come(app, address % n if '%' in address else address, **changed)
                        self.assertNotIn(answer.status_code, (429, 503))
                answer = self.come(app, address % 9 if '%' in address else address)
                self.assert_page(answer, 429)
                self.assertEqual(answer.headers['retry-after'], '60')
                self.assertEqual(self.come(app, address % 9 if '%' in address else address, client_id=good).status_code, 302, 'what needs no download goes on')
                app.state.ip_window._entries.clear()
            self.assertEqual(download.call_count, 10)
            for n in range(20):
                self.assert_page(self.come(app, n))  # 400: the ones that were refused spent nothing of everybody
            self.assert_page(self.come(app, 20), 503)
        self.assertEqual(limits.IP_WINDOWS['client_document_ip'], (5, 60))

    def test_a_document_that_cannot_be_downloaded_now_is_not_an_unknown_client(self):
        app = self.server(oauth_cimd_hosts=('app.example.com',))
        for failure in ({'side_effect': RuntimeError('canary')}, *({'return_value': answers(status)} for status in (301, 302, 401, 403, 408, 429, 500, 502, 503, 504))):
            with self.subTest(failure=failure), patch.object(egress, 'client', **failure):
                answer = self.ask(app, client_id=self.CLIENT)
                self.assert_page(answer, 503)
                self.assertRegex(answer.headers['retry-after'], '^[1-9][0-9]*$')
                self.assertNotIn('canary', answer.text)


class ConsentTests(OAuthFixture):
    def look(self, request_id, who='leo'):
        client, _ = self.session(who)
        return client.get('/v1/oauth/requests/' + request_id)

    def test_what_the_consent_page_shows(self):
        answer = self.look(self.request())
        self.assertEqual(answer.status_code, 200, answer.text)
        body = answer.json()
        self.assertRegex(body.pop('id'), '^[A-Za-z0-9_-]{43}$')
        self.assertRegex(body.pop('expires_at'), r'^20\d\d-')
        self.assertEqual(body, {'flow': 'code', 'client': {'name': 'Kairos Mem', 'kind': 'first_party', 'host': None}, 'redirect_uri': BACK, 'level': 'read_write', 'account': 'leo',
                                'projects': [{'id': 'p1', 'title': 'Project 1', 'levels': ['read', 'write', 'read_write']}, {'id': 'p2', 'title': 'Project 2', 'levels': ['read']}],
                                'ttl_days': [90, 180, 365], 'default_ttl_days': 90})

    def test_the_level_that_is_asked_for(self):
        for scope, level in ((..., 'read'), ('', 'read'), ('read', 'read'), ('write', 'write'), ('write read', 'read_write'), ('read write offline_access', 'read_write')):
            with self.subTest(scope=scope):
                self.assertEqual(self.look(self.request(scope=scope)).json()['level'], level)

    def test_each_kind_of_client_is_told_apart(self):
        document = 'https://app.example.com/agent/client.json'
        self.store.save_client_document(oauth_clients.Client(document, 'Kairos Mem', (BACK,), ('authorization_code',), 'cimd'), 600)
        self.app = self.server(oauth_cimd_hosts=('app.example.com',))
        for client_id, back, shown in ((self.register(name='Kairos Mem'), 'http://localhost:2/callback', {'name': 'Kairos Mem', 'kind': 'dcr', 'host': None}), (document, BACK, {'name': 'Kairos Mem', 'kind': 'cimd', 'host': 'app.example.com'})):
            with self.subTest(kind=shown['kind']):
                self.assertEqual(self.look(self.request(client_id=client_id, redirect_uri=back)).json()['client'], shown)

    def test_a_client_without_a_name_has_none(self):
        client = oauth_clients.registration('application/json', json.dumps({'redirect_uris': [BACK], 'token_endpoint_auth_method': 'none'}).encode(), ())
        self.store.register_client(client, '198.51.100.1')
        self.assertIsNone(self.look(self.request(client_id=client.client_id)).json()['client']['name'])

    def test_only_the_projects_where_the_user_has_every_permission_of_the_level(self):
        self.assertEqual(self.look(self.request(), 'ana').json()['projects'], [{'id': 'p1', 'title': 'Project 1', 'levels': ['read']}])
        self.observer.execute("DELETE FROM memory.project_grants WHERE actor_id=%s AND permission='validate'", (self.leo,))
        self.assertEqual([project['levels'] for project in self.look(self.request()).json()['projects']], [['read'], ['read']])
        self.assertEqual(len(self.look(self.request(), 'root-user').json()['projects']), 2)

    def test_a_grant_that_is_unknown_decided_or_expired_is_the_same_404(self):
        denied, approved, expired = (self.request() for _ in range(3))
        self.assertEqual(self.decide(denied, approve=False).status_code, 200)
        self.assertEqual(self.decide(approved).status_code, 200)
        self.observer.execute("UPDATE memory.oauth_grants SET expires_at=clock_timestamp()-interval '1 second' WHERE id=%s", (expired,))
        for request_id in ('x' * 43, denied, approved, expired):
            for answer in (self.look(request_id), self.decide(request_id), self.decide(request_id, approve=False)):
                with self.subTest(request_id=request_id):
                    self.assertEqual((answer.status_code, answer.json()['error']), (404, NOT_FOUND))

    def test_only_a_session_sees_or_decides(self):
        # R1: an agent with a token of an administrator would give itself another one with everything
        root = sign_in(self.auth, 'root-user', '198.51.100.7')['actor']
        legacy = self.store.create_key(root, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read', 'write', 'publish', 'validate', 'admin']})['token']
        with self.store.transaction() as c:
            oauth, ci = (self.store.issue_token(c, root, kind, 'T', ['p1'], ['read'], 90, **given)['token'] for kind, given in (('oauth', {'client_id': 'kairos-mem', 'resource': URL}), ('ci', {})))
        request_id = self.request()
        for token in (legacy, oauth, ci):
            web = TestClient(self.app, headers={'Authorization': 'Bearer ' + token})
            self.assertEqual(web.get('/v1/projects').status_code, 200)
            for answer in (web.get('/v1/oauth/requests/' + request_id), web.post('/v1/oauth/requests/%s/decision' % request_id, json={'approve': True, 'project_ids': ['p1'], 'level': 'read', 'ttl_days': 90}),
                           web.get('/v1/oauth/requests/unknown')):
                with self.subTest(token=token[:4], path=answer.request.url.path):
                    self.assertEqual((answer.status_code, answer.json()['error']['code']), (403, 'forbidden'))
        self.assertEqual(TestClient(self.app).get('/v1/oauth/requests/' + request_id).status_code, 401)
        self.assertEqual(self.count("SELECT status FROM memory.oauth_grants"), 'pending')


class DecisionTests(OAuthFixture):
    def test_approving_gives_a_code_for_sixty_seconds(self):
        request_id = self.request()
        answer = self.decide(request_id, project_ids=['p1'], level='read', ttl_days=180)
        self.assertEqual((answer.status_code, set(answer.json())), (200, {'status', 'redirect_to'}), answer.text)
        self.assertEqual(answer.json()['status'], 'approved')
        found = self.answered(answer.json()['redirect_to'])
        self.assertEqual((found['state'], found['iss'], set(found)), ('st-1', URL, {'code', 'state', 'iss'}))
        self.assertRegex(found['code'], '^[A-Za-z0-9_-]{43}$')
        row = self.observer.execute('SELECT status,actor_id,project_ids,scopes,ttl_days,code_hash,client_state,round(extract(epoch FROM expires_at-decided_at))::int FROM memory.oauth_grants').fetchone()
        self.assertEqual(row, ('approved', self.leo, ['p1'], ['read'], 180, token_hash(found['code']), None, 60))
        self.assertEqual(self.events('oauth.approved', request_id), 1)

    def test_declining_says_so_to_the_client(self):
        request_id = self.request()
        client, headers = self.session('leo')
        answer = client.post('/v1/oauth/requests/%s/decision' % request_id, json={'approve': False}, headers=headers)
        self.assertEqual((answer.status_code, answer.json()['status']), (200, 'denied'), answer.text)
        found = self.answered(answer.json()['redirect_to'])
        self.assertEqual((found['error'], found['state'], found['iss'], 'code' in found), ('access_denied', 'st-1', URL, False))
        self.assertEqual(self.observer.execute('SELECT status,actor_id,client_state,code_hash FROM memory.oauth_grants').fetchone(), ('denied', self.leo, None, None))
        self.assertEqual(self.events('oauth.denied', request_id), 1)

    def test_nobody_gives_more_than_it_has(self):
        request_id = self.request()
        for who, changed in (('leo', {'project_ids': ['p2']}), ('leo', {'project_ids': ['p1', 'p2']}), ('ana', {}), ('ana', {'level': 'write'}), ('leo', {'project_ids': ['unknown']}), ('ana', {'project_ids': ['p2'], 'level': 'read'})):
            with self.subTest(who=who, changed=changed):
                answer = self.decide(request_id, who, **changed)
                self.assertEqual((answer.status_code, answer.json()['error']['code']), (403, 'forbidden'), 'and not the 404 of a grant that is gone')
        self.assertEqual(self.count('SELECT status FROM memory.oauth_grants'), 'pending', 'the user may choose again')
        self.assertEqual(self.decide(request_id, 'ana', level='read').status_code, 200, 'without `admin`')

    def test_what_a_decision_must_say(self):
        request_id = self.request()
        for changed in ({'project_ids': []}, {'project_ids': ['p1', 'p1']}, {'level': 'admin'}, {'level': None}, {'ttl_days': 30}, {'ttl_days': 3650}, {'ttl_days': None}, {'approve': None}, {'approve': 'yes'}, {'extra': 1}, {'project_ids': ['p1'] * 1001}):
            with self.subTest(changed=str(changed)[:60]):
                answer = self.decide(request_id, **changed)
                self.assertEqual((answer.status_code, answer.json()['error']['code']), (422, 'invalid_request'), answer.text)
        self.assertEqual(self.count('SELECT status FROM memory.oauth_grants'), 'pending')

    def test_of_two_decisions_at_once_one_gets_the_code(self):
        request_id = self.request()
        sessions = [self.session('leo'), self.session('root-user')]
        barrier, answers = threading.Barrier(2), []

        def decide(session):
            barrier.wait(30)
            answers.append(self.decide(request_id, session=session))
        threads = [threading.Thread(target=decide, args=(session,)) for session in sessions]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(sorted(answer.status_code for answer in answers), [200, 404])
        self.assertEqual(self.count("SELECT count(*) FROM memory.audit_events WHERE action='oauth.approved'"), 1)

    def test_one_that_waits_for_the_other_changes_nothing(self):
        # the two at the same point: the second waits for the row that the first holds
        request_id, (one, two) = self.request(), [sign_in(self.auth, name, '198.51.100.%d' % n)['actor'] for n, name in enumerate(('leo', 'root-user'), 30)]
        given = (request_id, True, ['p1'], 'read', 90)
        waited, first, second = self.run_pair(lambda: self.store.decide_oauth_request(one, *given), lambda: self.store.decide_oauth_request(two, *given), 'oauth.approved')
        self.assertTrue(waited)
        self.assertEqual((type(second).__name__, bool(first['code'])), ('NotFound', True))
        self.assertEqual(self.count('SELECT actor_id FROM memory.oauth_grants'), one['id'])

    def test_a_session_closed_while_the_decision_waits_decides_nothing(self):
        # the decision has checked its session and waits for the row, which another transaction holds; the session ends meanwhile
        for approve in (True, False):
            with self.subTest(approve=approve):
                request_id, out = self.request(), []
                actor = sign_in(self.auth, 'leo', '198.51.100.40')['actor']

                def decide():
                    try:
                        out.append(self.store.decide_oauth_request(actor, request_id, approve, ['p1'], 'read', 90))
                    except Exception as exc:  # what the assertions look at
                        out.append(exc)
                thread = threading.Thread(target=decide)
                with self.psycopg.connect(self.dsn) as holder:
                    holder.execute('SELECT 1 FROM memory.oauth_grants WHERE id=%s FOR UPDATE', (request_id,))
                    thread.start()
                    deadline = time.monotonic() + 60
                    while thread.is_alive() and not self.someone_waits_for_a_lock() and time.monotonic() < deadline:
                        pass  # each pass is a round trip to the database
                    self.assertTrue(self.someone_waits_for_a_lock())
                    self.observer.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE id=%s', (actor['session_id'],))
                thread.join(60)
                self.assertIsInstance(out[0], Unauthorized)
                self.assertEqual(self.observer.execute('SELECT status,actor_id,code_hash,client_state FROM memory.oauth_grants WHERE id=%s', (request_id,)).fetchone(), ('pending', None, None, 'st-1'))

    def test_a_client_or_an_address_that_is_no_longer_good_is_not_answered(self):
        back = 'https://app.example.com/callback'
        registered = self.register(back)
        gone, moved = self.request(client_id=registered, redirect_uri=back), self.request(client_id=registered, redirect_uri=back)
        self.app = self.server(oauth_redirect_hosts=())  # taken off the list
        self.assertEqual(self.decide(moved).status_code, 404)
        self.assertEqual(self.decide(moved, approve=False).json(), {'status': 'denied', 'redirect_to': None}, 'refused, and the browser is sent nowhere')
        self.app = self.server()
        self.observer.execute('DELETE FROM memory.oauth_clients')
        answer = self.decide(gone)
        self.assertEqual((answer.status_code, answer.json()['error']), (404, NOT_FOUND), 'never a 401: the portal would close the session')
        self.assertEqual(self.decide(gone, approve=False).json(), {'status': 'denied', 'redirect_to': None})

    def cimd(self, *hosts):
        self.app = self.server(oauth_cimd_hosts=hosts)

    def documented(self):
        """A pending grant of a client that is known by its document, whose copy has expired since."""
        self.cimd('app.example.com')
        self.store.save_client_document(oauth_clients.Client(DOCUMENT, 'Agent', (BACK,), ('authorization_code',), 'cimd'), 600)
        request_id = self.request(client_id=DOCUMENT)
        self.observer.execute("UPDATE memory.oauth_clients SET fetched_at=clock_timestamp()-interval '2 days',fresh_until=clock_timestamp()-interval '1 day'")
        return request_id

    def test_a_document_that_cannot_be_downloaded_now_does_not_end_the_request(self):
        request_id = self.documented()
        answer = self.decide(request_id)
        self.assertEqual((answer.status_code, answer.json()['error']['code']), (503, 'temporarily_unavailable'), answer.text)
        self.assertRegex(answer.headers['retry-after'], '^[1-9][0-9]*$')
        self.assertEqual(self.count('SELECT status FROM memory.oauth_grants'), 'pending')
        with patch.object(egress, 'client', return_value=answers(404)):
            answer = self.decide(request_id)
        self.assertEqual((answer.status_code, answer.json()['error']), (404, NOT_FOUND), 'the client is no longer good')
        self.assertEqual(self.count('SELECT status FROM memory.oauth_grants'), 'pending')

    def test_refusing_needs_no_download(self):
        for hosts in (('app.example.com',), ()):  # the copy is too old, or the host left the list
            request_id = self.documented()
            self.cimd(*hosts)
            with self.subTest(hosts=hosts), patch.object(egress, 'client', side_effect=AssertionError('a download')) as download:
                answer = self.decide(request_id, approve=False)
                self.assertEqual((answer.status_code, answer.json()), (200, {'status': 'denied', 'redirect_to': None}), answer.text)
                self.assertEqual(self.count('SELECT status FROM memory.oauth_grants WHERE id=%s', request_id), 'denied')
                download.assert_not_called()

    def test_refusing_goes_back_to_an_application_that_is_known(self):
        self.cimd('app.example.com')
        self.store.save_client_document(oauth_clients.Client(DOCUMENT, 'Agent', (BACK,), ('authorization_code',), 'cimd'), 600)
        request_id = self.request(client_id=DOCUMENT)
        with patch.object(egress, 'client', side_effect=AssertionError('a download')):
            self.observer.execute("UPDATE memory.oauth_clients SET fresh_until=clock_timestamp()-interval '1 second'")
            self.assertEqual(self.answered(self.decide(request_id, approve=False).json()['redirect_to'])['error'], 'access_denied')

    def test_origin_and_csrf(self):
        request_id = self.request()
        client, good = self.session('leo')
        for headers in ({}, {'Origin': ORIGIN}, {'X-CSRF-Token': good['X-CSRF-Token']}, {**good, 'Origin': 'https://evil.example'}, {**good, 'X-CSRF-Token': 'x'}):
            with self.subTest(headers=list(headers)):
                self.assertEqual(self.decide(request_id, session=(client, headers)).status_code, 403)
        self.assertEqual(self.count('SELECT status FROM memory.oauth_grants'), 'pending')

    def test_the_openapi_has_the_two_routes(self):
        paths = self.app.openapi()['paths']
        self.assertEqual(set(paths['/v1/oauth/requests/{request_id}']['get']['responses']) - {'422'}, {'200', '401', '403', '404', '429'})
        self.assertEqual(set(paths['/v1/oauth/requests/{request_id}/decision']['post']['responses']), {'200', '401', '403', '404', '422', '429', '503'})


class GrowthTests(OAuthFixture):
    def test_each_new_grant_takes_twenty_expired_ones_away(self):
        self.observer.execute("INSERT INTO memory.oauth_grants(id,flow,client_id,status,expires_at) SELECT 'old-'||n,'code','c',(ARRAY['pending','approved','denied','exchanged'])[1+n%4],clock_timestamp()-interval '1 second' FROM generate_series(1,25) n")
        self.observer.execute("INSERT INTO memory.oauth_grants(id,flow,client_id,status,expires_at) VALUES('used','code','c','exchanged',clock_timestamp()+interval '1 hour')")
        first = self.request()
        self.assertEqual(self.count("SELECT count(*) FROM memory.oauth_grants WHERE id LIKE 'old-%%'"), 5)
        second = self.request()
        self.assertEqual({row[0] for row in self.observer.execute('SELECT id FROM memory.oauth_grants').fetchall()}, {'used', first, second})

    def test_prune_tables_knows_them(self):
        live = self.request()
        self.observer.execute("INSERT INTO memory.oauth_grants(id,flow,client_id,status,expires_at) SELECT 'old-'||n,'code','c','pending',clock_timestamp()-interval '1 minute' FROM generate_series(1,3) n")
        self.assertEqual(prune_tables(self.store, RETENTION_DEFAULTS)['tables']['oauth_grants']['deleted'], 3)
        self.assertEqual(self.count('SELECT id FROM memory.oauth_grants'), live)
