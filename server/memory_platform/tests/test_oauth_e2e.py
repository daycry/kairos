"""T-66 (CA-30 to CA-37): the whole way of an application, over real HTTP: it finds the server, says who it is, the user approves, and its token works in `/v1` and in `/mcp` until it is revoked.

The API, kairos-mcp and the client talk through sockets of the loopback; the document of a CIMD client comes through the real `memory-egress` proxy. The consent page itself, in a browser, is
`e2e_portal.connect_flow`."""
import json

from memory_platform.config import Settings
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.chain_harness import tool_data
from memory_platform.tests.cimd_stub import HOST, CimdHost
from memory_platform.tests.oauth_test_client import LiveServer, OAuthTestClient, Person, answer_of
from memory_platform.tests.test_access_users import UsersFixture
from memory_platform.tests.test_store import event

DOCUMENT_PATH = '/oauth/agent/client.json'
DOCUMENT_CLIENT = 'https://' + HOST + DOCUMENT_PATH
LEVELS = {'read': ['read'], 'write': ['publish', 'validate', 'write'], 'read_write': ['publish', 'read', 'validate', 'write']}


class LiveFixture(UsersFixture):
    """`root-user` administers the instance; `leo` reads and writes `p1`, without `admin`, and only reads `p2`; `p3` is of the administrator."""

    def setUp(self):
        super().setUp()
        for name in ('p2', 'p3'):
            self.store.create_project(self.admin, {'id': name, 'title': 'Project ' + name})
        leo = self.store.create_user(self.admin, {'username': 'leo', 'project_ids': ['p1'], 'scopes': ['read', 'write', 'publish', 'validate']})['id']
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'p2','read')", (leo,))
        self.host = CimdHost()
        self.addCleanup(self.host.folder.cleanup)
        document = {'client_id': DOCUMENT_CLIENT, 'client_name': 'Agent', 'redirect_uris': ['http://127.0.0.1/callback'], 'grant_types': ['authorization_code', 'refresh_token'], 'token_endpoint_auth_method': 'none'}
        self.host.answers[DOCUMENT_PATH] = (200, {}, json.dumps(document).encode())
        self.live = self.enterContext(LiveServer(self.store, self.settings, around=(self.host.open,)))
        self.url = self.live.url

    def settings(self, url, **given):
        return Settings(self.dsn, allowed_origins=(url,), public_url=url, cookie_secure=False, mount_mcp=False, oauth_cimd_hosts=(HOST,), **given)

    def person(self, username='leo', session_token=None):
        person = Person(self.url, session_token or sign_in(self.auth, username)['session_token'])
        self.addCleanup(person.http.close)
        return person

    def application(self, client_id=None, **given):
        client = OAuthTestClient(self.url, client_id, **given)
        self.addCleanup(client.http.close)
        client.discover()
        return client if client_id else client.register()

    def token(self, client, person, projects=('p1',), level='read_write'):
        answer = client.exchange(client.code(person.approve(client.authorization(), projects, level)))
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()['access_token']


class JourneyTests(LiveFixture):
    def test_each_kind_of_client_gets_in_and_out(self):
        person = self.person()
        for kind, client_id in (('dcr', None), ('cimd', DOCUMENT_CLIENT), ('first_party', 'kairos-mem')):
            for endpoint in ('/mcp', '/mcp/'):
                with self.subTest(kind=kind, endpoint=endpoint):
                    client = self.application(client_id, endpoint=endpoint)
                    address = client.authorization()
                    self.assertEqual(person.asked(person.open(address))['client']['kind'], kind)
                    code = client.code(person.approve(address, ['p1'], 'read_write', 180))
                    answer = client.exchange(code)
                    self.assertEqual((answer.status_code, answer.headers['cache-control']), (200, 'no-store'), answer.text)
                    body = answer.json()
                    token = body.pop('access_token')
                    self.assertEqual(body, {'token_type': 'Bearer', 'expires_in': 180 * 86400, 'scope': 'read write'})
                    self.assertEqual([row['id'] for row in client.v1(token).json()['projects']], ['p1'])
                    called = client.mcp(token)
                    self.assertEqual(called.status_code, 200, called.text)
                    self.assertEqual([row['id'] for row in tool_data(called.json()['result'])['projects']], ['p1'])
                    for _ in range(2):  # the second time it is a token nobody has
                        ended = client.revoke(token)
                        self.assertEqual((ended.status_code, ended.json()), (200, {}))
                    self.assertEqual([client.v1(token).status_code, client.mcp(token, endpoint='/mcp').status_code, client.mcp(token, endpoint='/mcp/').status_code], [401, 401, 401])
        self.assertEqual(self.host.asked, [DOCUMENT_PATH], 'one download, through the proxy, and then its copy')

    def test_the_resource_with_and_without_its_final_slash(self):
        client, person = self.application(), self.person()
        self.assertEqual(client.protected['resource'], self.url + '/mcp')
        for asked in (self.url, self.url + '/', self.url + '/mcp', self.url + '/mcp/'):
            for exchanged in (self.url + '/mcp', self.url + '/mcp/'):
                with self.subTest(asked=asked, exchanged=exchanged):
                    answer = client.exchange(client.code(person.approve(client.authorization(asked), ['p1'])), resource=exchanged)
                    self.assertEqual(answer.status_code, 200, answer.text)
                    token = answer.json()['access_token']
                    self.assertEqual([client.v1(token).status_code, client.mcp(token, endpoint='/mcp').status_code, client.mcp(token, endpoint='/mcp/').status_code], [200, 200, 200])

    def test_a_refusal_and_a_stolen_code(self):
        client, person = self.application(), self.person()
        refused = person.decide(person.open(client.authorization()), approve=False).json()
        self.assertEqual((refused['status'], answer_of(refused['redirect_to'])['error']), ('denied', 'access_denied'))
        code = client.code(person.approve(client.authorization(), ['p1']))
        wrong = client.exchange(code, code_verifier='w' * 43)
        self.assertEqual((wrong.status_code, wrong.json()['error']), (400, 'invalid_grant'))
        token = client.exchange(code).json()['access_token']
        self.assertEqual(client.v1(token).status_code, 200)
        self.assertEqual(client.exchange(code).json()['error'], 'invalid_grant')
        self.assertEqual([client.v1(token).status_code, client.mcp(token).status_code], [401, 401])

    def test_a_program_without_a_browser_gets_in_and_out(self):
        client, person = self.application('kairos-mem'), self.person()
        answer = client.device_code()
        self.assertEqual((answer.status_code, answer.headers['cache-control']), (200, 'no-store'), answer.text)
        device = answer.json()
        self.assertEqual((device['verification_uri'], device['verification_uri_complete']), (self.url + '/app/device', self.url + '/app/device?user_code=' + device['user_code']))
        self.assertEqual([client.poll(device).json()['error'] for _ in range(2)], ['authorization_pending', 'slow_down'])
        request_id = person.request_of(device['user_code'].lower())
        asked = person.asked(request_id)
        self.assertEqual((asked['flow'], asked['client'], asked['redirect_uri'], asked['level']), ('device', {'name': 'Kairos Mem', 'kind': 'first_party', 'host': None}, None, 'read_write'))
        self.assertEqual(self.person('root-user').asked(request_id)['error']['code'], 'not_found', 'nobody else sees it')
        decided = person.decide(request_id, approve=True, project_ids=['p1'], level='read_write', ttl_days=365)
        self.assertEqual((decided.status_code, decided.json()), (200, {'status': 'approved', 'redirect_to': None}))
        body = client.poll(device).json()
        token = body.pop('access_token')
        self.assertEqual(body, {'token_type': 'Bearer', 'expires_in': 365 * 86400, 'scope': 'read write'})
        self.assertEqual([row['id'] for row in client.v1(token).json()['projects']], ['p1'])
        self.assertEqual([row['id'] for row in tool_data(client.mcp(token).json()['result'])['projects']], ['p1'])
        self.assertEqual((client.revoke(token).status_code, client.v1(token).status_code, client.mcp(token).status_code), (200, 401, 401))

    def test_a_device_that_is_refused_or_whose_code_somebody_copied(self):
        client, person = self.application('kairos-mem'), self.person()
        refused, copied = client.device_code().json(), client.device_code().json()
        self.assertEqual(person.decide(person.request_of(refused['user_code']), approve=False).json(), {'status': 'denied', 'redirect_to': None})
        self.assertEqual(client.poll(refused).json()['error'], 'access_denied')
        person.decide(person.request_of(copied['user_code']), approve=True, project_ids=['p1'], level='read', ttl_days=90)
        token = client.poll(copied).json()['access_token']
        self.assertEqual(client.v1(token).status_code, 200)
        self.assertEqual(client.poll(copied).json()['error'], 'invalid_grant')
        self.assertEqual([client.v1(token).status_code, client.mcp(token).status_code], [401, 401])

    def test_no_other_client_may_use_a_device(self):
        for client in (self.application(), self.application(DOCUMENT_CLIENT)):
            with self.subTest(client=client.client_id):
                self.assertEqual((client.device_code().status_code, client.device_code().json()['error']), (401, 'invalid_client'))
                self.assertEqual((client.poll({'device_code': 'x'}).status_code, client.poll({'device_code': 'x'}).json()['error']), (401, 'invalid_client'))

    def test_another_client_cannot_end_the_token(self):
        client, person = self.application(), self.person()
        token = self.token(client, person)
        self.assertEqual(self.application().revoke(token).status_code, 200)
        self.assertEqual(client.v1(token).status_code, 200)


class GivenTests(LiveFixture):
    """CA-34: the token has the projects and the level that were chosen, whoever approves, and never `admin`."""

    def test_the_token_has_what_was_chosen_also_when_an_administrator_approves(self):
        client = self.application()
        for username, projects in (('leo', ['p1']), ('root-user', ['p1']), ('root-user', ['p1', 'p3'])):
            person = self.person(username)
            for level, scopes in LEVELS.items():
                with self.subTest(username=username, projects=projects, level=level):
                    token = self.token(client, person, projects, level)
                    key = client.v1(token, '/v1/auth/me').json()['key']
                    self.assertEqual((sorted(key['project_ids']), sorted(key['scopes']), key['kind']), (projects, scopes, 'oauth'))
                    if 'read' in scopes:
                        self.assertEqual(sorted(row['id'] for row in client.v1(token).json()['projects']), projects)
                        self.assertEqual(sorted(row['id'] for row in tool_data(client.mcp(token).json()['result'])['projects']), projects)
                    self.assertEqual(client.v1(token, '/v1/projects/p2/policy').status_code, 404, 'a project that was not chosen')

    def test_the_token_of_an_administrator_administers_nothing(self):
        client = self.application()
        token = self.token(client, self.person('root-user'), ['p1', 'p2', 'p3'])
        for method, path, body in (('GET', '/v1/users', None), ('GET', '/v1/invitations', None), ('POST', '/v1/keys', {'name': 'x', 'project_ids': ['p1'], 'scopes': ['read']}),
                                   ('POST', '/v1/projects', {'id': 'p9', 'title': 'x'}), ('PUT', '/v1/projects/p1/policy', {'capture_mode': 'full', 'temporal_projection': False})):
            with self.subTest(method=method, path=path):
                self.assertEqual(client.v1(token, path, method, json=body).status_code, 403)

    def test_admin_is_not_a_level(self):
        client, person = self.application(), self.person('root-user')
        request_id = person.open(client.authorization(scope='read write admin'))
        asked = person.asked(request_id)
        self.assertEqual((asked['level'], {level for project in asked['projects'] for level in project['levels']}), ('read_write', set(LEVELS)))
        self.assertEqual(person.decide(request_id, approve=True, project_ids=['p1'], level='admin', ttl_days=90).status_code, 422)

    def test_a_token_that_only_reads_does_not_write(self):
        client, person = self.application(), self.person()
        reads, writes = self.token(client, person, level='read'), self.token(client, person, level='write')
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'summary', 'temporal_projection': False})
        self.assertEqual(client.v1(reads, '/v1/events', 'POST', json=event('p1', generate=False)).status_code, 403)
        self.assertLess(client.v1(writes, '/v1/events', 'POST', json=event('p1', generate=False)).status_code, 300)
        for tool in ('observation_add', 'remember'):
            said = client.mcp(reads, tool, event=event('p1', generate=False)).json()['result']
            self.assertTrue(said['isError'])
            self.assertIn('this application does not have the "write" permission. Connect it to Kairos again', said['content'][0]['text'])
        hidden, absent = (client.mcp(reads, 'observation_add', event=event(project, generate=False)).json()['result']['content'][0]['text'] for project in ('p3', 'nothing-here'))
        self.assertEqual(hidden, absent, 'a project of others and one that does not exist')

    def test_a_call_that_is_wrong_says_that_the_access_ended(self):
        client, person = self.application(), self.person()
        token = self.token(client, person)
        self.assertEqual(client.mcp(token, 'search', q=7).status_code, 200)
        client.revoke(token)
        for tool, arguments in (('search', {'q': 7}), ('nothing_like_it', {}), ('event_status', {'event_id': 'x'})):
            with self.subTest(tool=tool):
                answer = client.mcp(token, tool, **arguments)
                self.assertEqual(answer.status_code, 401)
                self.assertIn('error="invalid_token"', answer.headers['www-authenticate'])
