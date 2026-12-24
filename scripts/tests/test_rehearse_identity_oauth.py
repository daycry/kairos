"""H1, H2 and H3 with a fake deployment and independent session and key transports."""
import base64
import hashlib
from contextlib import redirect_stderr
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import StringIO
from ipaddress import ip_address, ip_network
import json
from pathlib import Path
import runpy
import tempfile
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = runpy.run_path(str(ROOT / 'scripts/rehearse-identity-oauth.py'))
Runner, Error = SCRIPT['IdentityRehearsal'], SCRIPT['RehearsalError']
PROJECT = 'kairos-oauth-h1'
TOOLS = json.loads((ROOT / 'docs/contracts/kairos-mcp.json').read_text(encoding='utf-8'))['tools']
FIELDS = ('name', 'description', 'annotations', 'inputSchema', 'outputSchema')
MEMBERSHIP = '/v1/projects/h1-shared/members/member-id'
ROUTES = ('session-v1', 'key-v1', 'session-internal', 'key-internal', 'key-web')


class Fixture:
    def __init__(self, root, fault=None):
        self.root, self.fault = root, fault
        self.commands, self.reads, self.clients, self.calls = [], [], [], []
        self.users = []
        self.state = 'setup'
        self.image = ''
        self.private = root / '.private' / ('rehearsal-' + PROJECT)

    def run(self, cmd, timeout, environment):
        self.commands.append(cmd)
        if Path(cmd[1]).name == 'deploy-memory.py':
            assert cmd[2:6] == ['--apply', '--fresh', '--project-name', PROJECT]
            assert '--embed-stub' in cmd
            directory = Path(cmd[cmd.index('--secret-dir') + 1])
            directory.mkdir()
            (self.private / 'memory-platform.env').touch()
            override = SCRIPT['deployment'].isolation_override(PROJECT, 18080, 18081, embed_stub=True)
            (self.private / 'compose.override.yml').write_text(override, encoding='utf-8')
            self.image = 'rehearsal-kairos-oauth-h1-api:latest'
            if self.fault == 'interrupt':
                raise KeyboardInterrupt
            return int(self.fault == 'deploy'), '', 'synthetic-password'
        assert cmd[0] == 'docker'
        if cmd[1] == 'compose' and 'exec' in cmd:
            want = json.loads(cmd[-1])
            if want['username'] != 'admin':
                self.users.append(want)
            return 0, json.dumps({'id': want['username'][3:] + '-id', 'session': want['username']}), ''
        if cmd[1] == 'compose':
            assert cmd[2:4] == ['-p', PROJECT]
            assert cmd[-3:] == ['down', '-v', '--remove-orphans']
            assert str(self.private / 'compose.override.yml') in cmd
            assert str(self.private / 'memory-platform.env') in cmd
            assert environment['OLLAMA_UPSTREAM'].startswith('embed-stub:')
            return int(self.fault == 'down'), '', ''
        if cmd[1:3] == ['image', 'rm']:
            assert cmd[3] == self.image
            self.image = ''
            return 0, '', ''
        if cmd[1:3] == ['image', 'ls']:
            return 0, self.image + '\nknowledge-graphs-api:latest\nrehearsal-kairos-oauth-h10-api:latest', ''
        assert cmd[1] == 'ps' or cmd[2] == 'ls'
        return 0, PROJECT + '_mcp' if self.fault == 'occupied' else '', ''

    def portal(self, origin):
        return Portal(self, origin)


class Portal:
    def __init__(self, fixture, origin):
        self.f, self.origin = fixture, origin
        self.headers, self.user = {}, None

    def enter(self, session):
        self.user, self.headers['X-CSRF-Token'] = session, 'test-csrf'

    def request(self, path, value=None, method=None):
        if path == '/v1/projects':
            assert self.user == ('admin' if value['id'] == 'h1-seed' else 'h1-owner')
            return {}
        if path == '/v1/keys':
            assert value['project_ids'] == ['h1-shared'] and value['scopes'] == ['read']
            return {'token': self.user + '-key'}
        if path == '/v1/users/member-id/grants':
            assert self.user == 'admin' and method == 'PUT' and value == {'grants': []}
            self.f.state = 'before'
            return {}
        assert path == MEMBERSHIP and self.user == 'h1-owner'
        if method == 'PUT':
            assert value == {'level': 'read'}
            self.f.state = 'shared'
            return {}
        assert method == 'DELETE'
        self.f.state = 'removed'
        return {'removed': True}

    def exchange(self, path, value=None, bearer=None):
        f = self.f
        web = self.origin.endswith(':18081')
        if bearer:
            assert self.user is None
        else:
            assert self.user == 'h1-member' and self.headers['X-CSRF-Token'] == 'test-csrf'
        if bearer == 'h1-owner-key':
            assert path == '/mcp/' and web
            return self.owner_call(value)
        assert bearer in (None, 'h1-member-key')
        if path == '/mcp/':
            assert value['params'] == dict(name='capture_policy', arguments={'project_id': 'h1-shared'})
            route = 'key-web' if web else ('key-internal' if bearer else 'session-internal')
        else:
            assert path == '/v1/projects/h1-shared/capture-policy'
            route = 'key-v1' if bearer else 'session-v1'
        f.reads.append((f.state, route))
        allowed = f.state == 'shared'
        if f.fault == (f.state, route):
            allowed = not allowed
        policy = {'capture_allowed': False, 'project_id': 'h1-shared'}
        if path != '/mcp/':
            return (200, json.dumps(policy)) if allowed else (404 if bearer else 403, '')
        if allowed:
            return self.reply(content=[dict(type='text', text=json.dumps(policy))])
        if f.fault == 'http':
            return 403, ''
        message = 'Resource not found'
        if f.state == 'removed' and f.fault == 'generic':
            message = 'Service unavailable'
        return self.reply(isError=True, content=[dict(type='text', text='Error executing tool capture_policy: ' + message)])

    @staticmethod
    def reply(**result):
        return 200, json.dumps(dict(jsonrpc='2.0', id=1, result=result))

    def owner_call(self, packet):
        f = self.f
        params = packet['params']
        if packet['method'] == 'initialize':
            self.name = params['clientInfo']['name']
            assert self.headers['User-Agent'].startswith(self.name + '/')
            return self.reply(capabilities={'tools': {}})
        if packet['method'] == 'tools/list':
            f.clients.append(self.name)
            tools = [{k: t[k] for k in FIELDS if k in t} for t in TOOLS]
            if f.fault in ('contract', self.name):
                tools[0]['description'] = 'changed'
            return self.reply(tools=tools)
        name, args = params['name'], params['arguments']
        f.calls.append((name, args))
        data = dict(untrusted=True, warning='test', project='h1-shared')
        data['lists' if name == 'work_state_read' else 'items'] = []
        if name == 'get_observations':
            assert args['include_state'] is True
            if f.fault != 'states':
                data['states'] = [{'id': args['ids'][0], 'state': 'unknown'}]
        if f.fault == 'alias' and 'q' in args:
            data['items'] = ['unexpected']
        text = json.dumps(data)
        structured = dict(data, result=text)
        if f.fault == 'text-only':
            structured = dict(result=text)
        if f.fault == 'result':
            structured['result'] = 'wrong'
        return self.reply(content=[dict(type='text', text=text)], structuredContent=structured,
                          isError=f.fault == 'tool-error')


class H1Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.args = SimpleNamespace(project_name=PROJECT, stage='h1', embed_stub=True)

    def exercise(self, fault=None, failure=None):
        fixture = Fixture(self.root, fault)
        runner = Runner(self.args, self.root, fixture.run, fixture.portal)
        with patch.object(runner, 'select_ports', return_value=(18080, 18081)), redirect_stderr(StringIO()):
            if failure:
                with self.assertRaises(failure) as raised:
                    runner.apply()
                self.assertNotIn('synthetic-password', str(raised.exception))
            else:
                runner.apply()
        if fault != 'occupied':
            self.assertEqual(sum('down' in c for c in fixture.commands), 1)
            self.assertFalse(runner.private.exists())
            self.assertFalse(runner.work.exists())
            self.assertEqual(runner.report['cleanup'] == 'complete', fault != 'down')
        self.assertNotIn('synthetic-password', json.dumps(runner.report))
        return runner.report, fixture

    def test_h1(self):
        report, f = self.exercise()
        self.assertEqual([(want['username'], want['user']) for want in f.users],
                         [('h1-owner', {'project_ids': ['h1-seed'], 'scopes': ['read']}), ('h1-member', {'project_ids': ['h1-shared'], 'scopes': ['read', 'admin']})])
        self.assertTrue(all(report[k] is True for k in SCRIPT['MARKS']))
        self.assertEqual(f.clients, ['claude-code', 'codex', 'opencode'])
        self.assertEqual(f.reads, [(s, r) for s in ('before', 'shared', 'removed') for r in ROUTES])
        self.assertEqual(len(f.calls), 8)
        self.assertIn(('work_state_read', dict(project='h1-shared', include_closed=True)), f.calls)
        self.assertIn(('observation_search', dict(project_id='h1-shared', query='synthetic')), f.calls)
        self.assertIn(('observation_search', dict(projectId='h1-shared', q='synthetic')), f.calls)
        self.assertFalse(f.image)

    def test_refuse_before_docker(self):
        for project, stage, stub in [('knowledge-graphs', 'h1', True), (PROJECT + '0', 'h1', True),
                                     (PROJECT, 'h2', True), (PROJECT, 'h1', False)]:
            args = SimpleNamespace(project_name=project, stage=stage, embed_stub=stub)
            with self.assertRaises(Error):
                Runner(args, self.root, self.fail)

    def test_existing_resources_are_never_taken_over(self):
        _, f = self.exercise('occupied', Error)
        self.assertFalse(any('down' in c or 'rm' in c or '--apply' in c for c in f.commands))
        f.private.mkdir(parents=True)
        with self.assertRaises(Error), redirect_stderr(StringIO()):
            Runner(self.args, self.root, self.fail).apply()
        self.assertTrue(f.private.exists())

    def test_failure_and_interrupt_retire_only_h1(self):
        for fault in ('deploy', 'interrupt', 'down'):
            with self.subTest(fault=fault):
                self.exercise(fault, KeyboardInterrupt if fault == 'interrupt' else Error)

    def test_bad_evidence_keeps_the_mark_false(self):
        for fault, mark in [('alias', 'aliases_equal'), ('tool-error', 'aliases_equal'),
                            ('text-only', 'structured_content'), ('states', 'structured_content'),
                            ('result', 'structured_content'), ('contract', 'tools_list_three_clients'),
                            ('opencode', 'tools_list_three_clients'), ('generic', 'share_revoked_next_request')]:
            with self.subTest(fault=fault):
                report, _ = self.exercise(fault, Error)
                self.assertIs(report[mark], False)

    def test_each_route_must_change_immediately(self):
        self.exercise('http')
        for state in ('before', 'shared', 'removed'):
            for route in ROUTES:
                with self.subTest(state=state, route=route):
                    report, f = self.exercise((state, route), Error)
                    self.assertIs(report['share_revoked_next_request'], False)
                    self.assertEqual(f.reads[-1], (state, route))


H2_PROJECT = 'kairos-oauth-h2'
WEB = 'http://127.0.0.1:18081'


class H2Fixture:
    """The deployed stack as `h2` sees it: accounts, links, invitations and sessions in memory, and the answers of the proxy."""

    def __init__(self, root, fault=None):
        self.root, self.fault = root, fault
        self.private = root / '.private' / ('rehearsal-' + H2_PROJECT)
        self.commands, self.environments = [], []
        self.subjects, self.links = {}, {'admin@example.com': 'admin'}
        self.addresses = {}  # the last one Google gave for each subject, as the server keeps it
        self.invitations, self.flows, self.sessions = {}, {}, {}
        self.google, self.sensitive, self.image = False, [], ''

    def run(self, cmd, timeout, environment):
        self.commands.append(cmd)
        if Path(cmd[1]).name == 'deploy-memory.py':
            assert cmd[2:6] == ['--apply', '--fresh', '--project-name', H2_PROJECT]
            assert '--embed-stub' in cmd and cmd[-2:] == ['--google-email', 'admin@example.com']
            secrets = Path(cmd[cmd.index('--secret-dir') + 1])
            secrets.mkdir()
            (secrets / 'google_client_secret').touch()
            (self.private / 'memory-platform.env').touch()
            (self.private / 'compose.override.yml').write_text(SCRIPT['deployment'].isolation_override(H2_PROJECT, 18080, 18081, embed_stub=True), encoding='utf-8')
            self.image = f'rehearsal-{H2_PROJECT}-api:latest'
            return int(self.fault == 'deploy'), '', ''
        assert cmd[0] == 'docker'
        if cmd[1] == 'run':
            assert cmd[2:5] == ['--rm', '--network', 'none'] and cmd[-2:] == ['memory_platform.tests.google_server', 'certificates']
            return 0, json.dumps({'ca': 'CA', 'server': 'SERVER', 'ca_file': '/site/certifi/cacert.pem'}), ''
        if cmd[1] == 'compose':
            assert cmd[2:4] == ['-p', H2_PROJECT]
            return self.compose(cmd, environment)
        if cmd[1:3] == ['image', 'rm']:
            self.image = ''
            return 0, '', ''
        if cmd[1:3] == ['network', 'ls'] and '--quiet' in cmd:
            return 0, 'n1', ''
        if cmd[1:3] == ['network', 'inspect']:
            subnet = '192.88.99.0/24' if self.fault == 'subnet' else '172.17.0.0/16'
            return 0, json.dumps([{'Name': 'other', 'IPAM': {'Config': [{'Subnet': subnet}, {'Subnet': 'fd00::/64'}]}}]), ''
        return 0, self.image if cmd[1:3] == ['image', 'ls'] else '', ''

    def compose(self, cmd, environment):
        if 'down' in cmd:
            if self.google:  # without the second file its network would stay
                assert any(part.endswith('compose.google.yml') for part in cmd)
            return 0, '', ''
        files = [Path(cmd[i + 1]) for i, part in enumerate(cmd) if part == '-f']
        assert files[-1].name == 'compose.google.yml'
        if 'up' in cmd:
            assert cmd[-3:] == ['google', 'memory-egress', 'memory-api'] and '--no-deps' in cmd
            text = files[-1].read_text(encoding='utf-8')
            secret = (files[-1].parents[1] / 'secrets/google_client_secret').read_text(encoding='utf-8').strip()
            assert secret and secret not in text and environment['REHEARSAL_GOOGLE_SECRET'] == secret and environment['MEMORY_PUBLIC_URL'] == WEB
            self.google, self.secret = True, secret
            return 0, '', ''
        if 'logs' in cmd:
            hosts = [h for h in SCRIPT['GOOGLE_HOSTS'] if h != self.fault]
            leak = {'leak-secret': self.secret, 'leak-code': self.sensitive[-1], 'leak-invitation': 'kinv_synthetic'}.get(self.fault, '')
            return 0, '\n'.join(f'host={h} result=200' for h in hosts) + '\n' + leak, ''
        if 'run' in cmd:
            assert cmd[cmd.index('run'):][:5] == ['run', '--rm', '--no-deps', '-T', 'memory-admin']
            return self.admin(cmd[cmd.index('run') + 5:])
        if 'psql' in cmd:
            return 0, '!external' + ('\nscrypt$old' if self.fault == 'old-hash' else ''), ''
        if cmd[-3:] == [SCRIPT['RESOLVE'], 'outside.example.com', 'private.example.com']:
            return 0, json.dumps({'outside.example.com': '192.88.99.2', 'private.example.com': '' if self.fault == 'no-dns' else '10.0.0.1'}), ''
        assert cmd[-2] == SCRIPT['EGRESS_PROBE']
        want = json.loads(cmd[-1])
        allowed = tuple(f'CONNECT {h}:443' for h in SCRIPT['GOOGLE_HOSTS']) + ({'open': ('CONNECT outside',), 'private': ('CONNECT private',)}.get(self.fault, ()))
        return 0, json.dumps({'lines': {line: 200 if line.startswith(allowed) else 403 for line in want['lines']},
                              'urls': {url: 404 if url.endswith('googleapis.com/') else 200 for url in want['urls']}}), ''

    def admin(self, arguments):
        if self.fault == 'refused' and arguments[0] == 'unlink-identity':
            return 1, '', 'Container Created\nunlink_identity_failed: last_administrator ' + self.secret + '\n'
        if arguments[0] == 'set-password':
            return (0, '', '') if self.fault == 'set-password' else (1, '', 'password_auth_removed: Kairos has no passwords')
        assert arguments[1:3] == ['--username', 'admin'] and arguments[3] == '--email'
        if arguments[0] == 'link-identity':
            self.links[arguments[4]] = 'admin'
        else:
            assert arguments[0] == 'unlink-identity'
            subject = next((k for k, v in self.addresses.items() if v == arguments[4] and k in self.subjects), None)
            if not subject:
                return 1, '', 'unlink_identity_failed: not_found'
            if self.fault != 'unlink':
                self.subjects.pop(subject)
            self.sessions = {k: v for k, v in self.sessions.items() if v != 'admin'}
        return 0, '{}', ''

    def portal(self, origin):
        assert origin == WEB
        return H2Browser(self)


class H2Browser:
    def __init__(self, fixture):
        self.f, self.headers = fixture, {}

    def exchange(self, path, value=None, method=None):
        f, user = self.f, self.f.sessions.get(id(self))
        gone = lambda code: (410, json.dumps({'error': {'code': code}}))
        if path == '/v1/auth/google/start':
            token = value.get('invitation_token')
            if token and f.invitations.get(token) != 'pending' and f.fault != 'reuse':
                return 403, json.dumps({'error': {'code': 'invitation_invalid'}})
            state = f'state-{len(f.flows)}-synthetic'
            f.flows[state] = [self, token, value.get('return_to', '/app')]
            query = {'client_id': SCRIPT['GOOGLE_CLIENT_ID'], 'redirect_uri': WEB + '/oauth/google/callback', 'state': state, 'nonce': 'n', 'code_challenge': 'c',
                     'code_challenge_method': 'plain' if f.fault == 'no-pkce' else 'S256'}
            return 200, json.dumps({'authorize_url': 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode(query)})
        if path == '/v1/auth/me':
            return (200, json.dumps({'actor': {'username': user}, 'csrf_token': 't', 'capabilities': {'actions': ['invites.manage'] if user == 'admin' else []}})) if user else (401, '{}')
        if path == '/v1/auth/login':
            return (200, '{}') if f.fault == 'password' else gone('password_auth_removed')
        if path == '/v1/auth/password':
            assert user == 'person@example.com'
            return gone('password_auth_removed')
        if path == '/v1/users':
            assert user == 'admin'
            return gone('use_invitation')
        if path == '/v1/projects':
            return 200, json.dumps({'projects': [{'id': 'h2-shared'}, {'id': 'personal-0'}][:1 if f.fault == 'grants' else 2]} if value is None else {})
        assert path == '/v1/invitations' and user == 'admin' and value == {'email': 'person@example.com', 'grants': [{'project_id': 'h2-shared', 'level': 'read'}]}
        f.invitations['kinv_synthetic'] = 'pending'
        return 201, json.dumps({'url': WEB + '/app/invite#kinv_synthetic'})

    def request(self, path, value=None, method=None):
        status, body = self.exchange(path, value, method)
        assert status < 400, (path, status)
        return json.loads(body)

    def exchange_response(self, path):
        f, query = self.f, dict(parse_qsl(urlsplit(path).query))
        claims = json.loads(base64.urlsafe_b64decode(query['code']))['claims']
        f.sensitive.append(query['code'])
        flow = f.flows.get(query['state'])
        if not flow or (flow[0] is not self and f.fault != 'any-browser'):
            return self.go('/login?error=access_denied')
        del f.flows[query['state']]
        if flow[1] and claims['email'] != 'person@example.com':
            return self.go('/login?error=invitation_other_account')
        user = f.subjects.get(claims['sub']) or f.links.pop(claims['email'], None)
        if flow[1]:
            f.invitations[flow[1]], user = 'used', claims['email']
        if not user and f.fault == 'stranger':
            user = 'admin'
        if not user:
            return self.go('/login?error=access_denied')
        f.subjects[claims['sub']] = f.sessions[id(self)] = user
        f.addresses[claims['sub']] = claims['email']
        return self.go(flow[2])

    @staticmethod
    def go(address):
        return 303, b'', {'Location': address}


class H2Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.args = SimpleNamespace(project_name=H2_PROJECT, stage='h2', embed_stub=True)

    def exercise(self, fault=None):
        fixture = H2Fixture(self.root, fault)
        runner = SCRIPT['GoogleRehearsal'](self.args, self.root, fixture.run, fixture.portal)
        fixture.kept = []  # browsers stay alive: their id is their cookie jar
        runner.portal_factory = lambda origin: fixture.kept.append(fixture.portal(origin)) or fixture.kept[-1]
        with patch.object(runner, 'select_ports', return_value=(18080, 18081)), redirect_stderr(StringIO()):
            if fault:
                with self.assertRaises(Error) as raised:
                    runner.apply()
                self.assertNotIn(runner.google_secret, str(raised.exception))
            else:
                runner.apply()
        if fault != 'subnet':
            self.assertEqual(sum('down' in c for c in fixture.commands), 1)
            self.assertEqual(runner.report['cleanup'], 'complete')
            self.assertFalse(runner.private.exists() or runner.work.exists())
        self.assertNotIn(runner.google_secret, json.dumps(runner.report))
        self.assertFalse(any(runner.google_secret in part for command in fixture.commands for part in command))
        return runner.report

    def test_h2(self):
        report = self.exercise()
        self.assertEqual({mark: report[mark] for mark in SCRIPT['H2_MARKS']}, dict.fromkeys(SCRIPT['H2_MARKS'], True))
        self.assertEqual(set(report['egress']['lines'].values()), {200, 403})

    def test_bad_evidence_keeps_the_mark_false(self):
        for fault, mark in [('any-browser', 'google_login'), ('stranger', 'google_login'), ('no-pkce', 'google_login'), ('oauth2.googleapis.com', 'google_login'),
                            ('grants', 'invitation_accepted'), ('reuse', 'invitation_accepted'), ('unlink', 'cli_recovery'),
                            ('password', 'no_passwords'), ('set-password', 'no_passwords'), ('old-hash', 'no_passwords'),
                            ('open', 'egress_allowlist'), ('private', 'egress_allowlist'), ('no-dns', 'egress_allowlist'),
                            ('leak-secret', 'egress_allowlist'), ('leak-code', 'egress_allowlist'), ('leak-invitation', 'egress_allowlist')]:
            with self.subTest(fault=fault):
                report = self.exercise(fault)
                marks = SCRIPT['H2_MARKS']
                self.assertEqual([m for m in marks if report[m]], list(marks[:marks.index(mark)]))

    def test_a_refused_operator_command_says_which_and_why(self):
        fixture = H2Fixture(self.root, 'refused')
        runner = SCRIPT['GoogleRehearsal'](self.args, self.root, fixture.run, fixture.portal)
        runner.google_secret = fixture.secret = 'synthetic-secret'
        runner.web_origin, runner.web_port, runner.google_file = WEB, 18081, Path('compose.google.yml')
        with self.assertRaisesRegex(Error, r'^unlink-identity exited 1: unlink_identity_failed: last_administrator \*\*\*$'):
            runner.operator('unlink-identity', '--username', 'admin', '--email', 'admin@example.com')

    def test_stops_before_or_after_the_deployment(self):
        self.assertEqual(self.exercise('subnet')['steps'], ['preflight'])
        self.exercise('deploy')

    def test_only_the_simulated_google_is_reachable(self):
        """The one way out of the proxy is an internal network whose addresses the proxy of production takes for global; the installed networks and hosts are not touched."""
        text = SCRIPT['google_override'](H2_PROJECT, Path('/work'), '/site/certifi/cacert.pem')
        egress = text[text.index('  memory-egress:'):text.index('  memory-api:')]
        self.assertIn('networks: !override\n      oidc-egress: {aliases: [oidc-listener]}\n      google: {}\n', egress)
        self.assertNotIn('image', egress)
        self.assertIn('networks:\n  google:\n    internal: true\n', text)
        for host in SCRIPT['GOOGLE_HOSTS']:
            self.assertIn(host, (ROOT / 'docker-compose.yml').read_text(encoding='utf-8'))
        address = ip_address(SCRIPT['GOOGLE_IP'])
        self.assertTrue(address.is_global and address in ip_network(SCRIPT['GOOGLE_SUBNET']))
        self.assertNotIn('knowledge-graphs', text)

    def test_browser_shows_redirections(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(303)
                self.send_header('Location', '/seen')
                self.send_header('Set-Cookie', 'memory_session=synthetic; Path=/')
                self.end_headers()

            def log_message(self, *_):
                pass
        server = HTTPServer(('127.0.0.1', 0), Handler)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.handle_request)
        thread.start()
        browser = SCRIPT['Browser'](f'http://127.0.0.1:{server.server_port}')
        status, _, headers = browser.exchange_response('/oauth/google/callback')
        thread.join()
        self.assertEqual((status, headers['Location']), (303, '/seen'))
        jar = next(handler.cookiejar for handler in browser.client.handlers if hasattr(handler, 'cookiejar'))
        self.assertEqual([cookie.name for cookie in jar], ['memory_session'])


H3_PROJECT = 'kairos-oauth-h3'
MINE, OTHER = 'h3-shared', 'h3-other'


class H3Fixture:
    """The authorization server as `h3` sees it: grants and tokens in memory, bound to the address it had when it gave them. A fault is one thing it does wrong."""

    def __init__(self, root, fault=None):
        self.root, self.fault = root, fault
        self.private = root / '.private' / ('rehearsal-' + H3_PROJECT)
        self.commands, self.published, self.browsers = [], [], []
        self.grants, self.tokens, self.secret, self.image, self.capture = {}, {}, [], '', 'off'

    def run(self, cmd, timeout, environment):
        self.commands.append(cmd)
        if Path(cmd[1]).name == 'deploy-memory.py':
            assert cmd[2:6] == ['--apply', '--fresh', '--project-name', H3_PROJECT] and '--embed-stub' in cmd and '--google-email' not in cmd
            Path(cmd[cmd.index('--secret-dir') + 1]).mkdir()
            (self.private / 'memory-platform.env').touch()
            (self.private / 'compose.override.yml').write_text(SCRIPT['deployment'].isolation_override(H3_PROJECT, 18080, 18081, embed_stub=True), encoding='utf-8')
            self.image = f'rehearsal-{H3_PROJECT}-api:latest'
            return int(self.fault == 'deploy'), '', ''
        assert cmd[0] == 'docker'
        if cmd[1] == 'compose':
            assert cmd[2:4] == ['-p', H3_PROJECT]
            return self.compose(cmd, environment)
        if cmd[1:3] == ['image', 'rm']:
            self.image = ''
        return 0, self.image if cmd[1:3] == ['image', 'ls'] else '', ''

    def compose(self, cmd, environment):
        if 'exec' in cmd:
            want = json.loads(cmd[-1])
            if want['username'] != 'admin':
                assert want['user'] == {'project_ids': [MINE, OTHER], 'scopes': ['read', 'write', 'publish', 'validate', 'admin']}
            return 0, json.dumps({'id': want['username'], 'session': want['username']}), ''
        if 'up' in cmd:
            assert cmd[-2:] == ['memory-api', 'memory-mcp'] and '--no-deps' in cmd and '--wait' in cmd
            self.url = environment['MEMORY_PUBLIC_URL']
            assert self.url in environment['MEMORY_ALLOWED_ORIGINS'].split(',')
            self.published.append(self.url)
        if 'logs' in cmd:
            leak = {'leak-token': next(iter(self.tokens), ''), 'leak-code': self.secret[0]}.get(self.fault, '')
            return 0, ('' if self.fault == 'no-logs' else 'POST /oauth/token 200\n') + leak, ''
        return 0, '', ''

    def portal(self, origin):
        assert origin == WEB
        self.browsers.append(H3Browser(self))
        return self.browsers[-1]

    def secret_value(self, name):
        self.secret.append(f'{name}-{len(self.secret)}-synthetic')
        return self.secret[-1]

    def issue(self, kind, projects, scopes, client=None):
        token = 'mpo_' + self.secret_value('token')
        self.tokens[token] = dict(id=f'key-{len(self.tokens)}', kind=kind, projects=projects, scopes=scopes, client=client, resource=self.url, live=True)
        return token

    def accepts(self, token, path):
        found, place = self.tokens.get(token), 'mcp' if path == '/mcp' else 'v1'
        if not found:
            return None
        if not found['live'] and self.fault != 'revoked-' + place:
            return None
        if found['kind'] == 'oauth' and found['resource'] != self.url and self.fault != 'foreign-' + place:
            return None
        return None if self.fault == 'closed-' + place else found


class H3Browser:
    def __init__(self, fixture):
        self.f, self.headers, self.user = fixture, {}, None

    def enter(self, session):
        self.user = session

    def request(self, path, value=None, method=None):
        status, body = self.exchange(path, value, method)
        assert status < 400, (path, status)
        return json.loads(body)

    def exchange(self, path, value=None, method=None, bearer=None):
        return self.exchange_response(path, value, method, bearer)[:2]

    def exchange_response(self, path, value=None, method=None, bearer=None):
        status, body, headers = self.answer(path, value, method, bearer)
        return status, json.dumps(body), headers

    def answer(self, path, value, method, bearer):
        f = self.f
        address, query = urlsplit(path).path, dict(parse_qsl(urlsplit(path).query))
        if address == '/oauth/authorize':
            return 302, None, {'Location': self.authorize(query)}
        if address in ('/app/connect', '/app/device'):
            return 200, 'page', {}
        if address.startswith('/.well-known/'):
            return 200, self.metadata(address), {}
        if address == '/oauth/register':
            assert value['redirect_uris'] == [SCRIPT['BACK']] and value['token_endpoint_auth_method'] == 'none'
            return 201, {'client_id': 'dcr_synthetic'}, {}
        token = f.accepts(bearer, address) if bearer else None
        if not token and not (self.user and address != '/mcp') and not (f.fault == 'open-consent' and '/oauth/requests/' in address):
            said = 'Bearer resource_metadata="%s/.well-known/oauth-protected-resource%s"' % (f.url, '/mcp' if address == '/mcp' else '')
            return 401, {}, {'WWW-Authenticate': said + (', error="invalid_token"' if bearer else '')}
        if address == '/mcp':
            text = json.dumps({'projects': [{'id': name} for name in token['projects']]})
            return 200, {'jsonrpc': '2.0', 'id': 1, 'result': {'content': [{'type': 'text', 'text': text}]}}, {}
        if address == '/v1/projects':
            if value:
                assert self.user == 'admin'
                return 200, {}, {}
            return 200, {'projects': [{'id': name} for name in token['projects'] + ([OTHER] if f.fault == 'projects' else [])]}, {}
        if address == f'/v1/projects/{MINE}/policy':
            assert self.user == 'admin' and method == 'PUT'
            f.capture = value['capture_mode']
            return 200, {}, {}
        if address == '/v1/events':
            assert value['project_id'] == MINE and value['generate'] is False
            if f.capture != 'full' or f.fault == 'capture':  # as in a new project: off
                return 403, {'error': {'code': 'capture_disabled'}}, {}
            return (202, {}, {}) if 'write' in token['scopes'] or f.fault == 'write' else (403, {'error': {'code': 'forbidden'}}, {})
        if address == '/v1/auth/me':
            return 200, {'key': {'kind': token['kind'], 'scopes': token['scopes'], 'project_ids': token['projects']}}, {}
        if address.startswith('/v1/keys'):
            return self.keys(address, value, method, token)
        if token:
            return 403, {'error': {'code': 'forbidden'}}, {}
        if address == '/v1/oauth/device/verify':
            found = next((g for g in f.grants.values() if g.get('user_code') == value['user_code']), None)
            if not found and f.fault != 'any-code':
                return 404, {}, {}
            return 200, {'request_id': (found or {'id': ''})['id']}, {}
        return self.consent(address, value)

    def keys(self, address, value, method, token):
        f = self.f
        if address == '/v1/keys' and value is None:
            return 200, {'items': [dict(id=t['id'], kind=t['kind'], revoked_at=None if t['live'] else 'then') for t in f.tokens.values()]}, {}
        if token and f.fault != 'bearer-key':
            return 403, {}, {}
        if method == 'DELETE':
            next(t for t in f.tokens.values() if t['id'] == address.rpartition('/')[2])['live'] = f.fault == 'portal-revoke'
            return 200, {'revoked': True}, {}
        if address.endswith('/rotate'):
            return 200, {}, {}
        if value.get('ttl_days') != 90 and f.fault != 'no-days':
            return 422, {'error': {'code': 'invalid_key_expiry'}}, {}
        return 200, {'id': 'ci', 'kind': 'ci', 'token': f.issue('ci', value['project_ids'], value['scopes'])}, {}

    def metadata(self, address):
        f = self.f
        if address.endswith('-server'):
            return {'issuer': f.url, **{name: f'{f.url}/oauth/{path}' for name, path in dict(authorization_endpoint='authorize', token_endpoint='token', registration_endpoint='register',
                    revocation_endpoint='revoke', device_authorization_endpoint='device_authorization').items()}}
        return {'resource': f.url + '/mcp', 'authorization_servers': ['http://other.example.com' if f.fault == 'issuer' else f.url]}

    def back(self, grant, **answer):
        return grant['redirect_uri'] + '?' + urlencode(dict(answer, state=grant['state'], iss='http://other.example.com' if self.f.fault == 'iss' else self.f.url))

    def ours(self, resource):
        return resource in (self.f.url, self.f.url + '/mcp')

    def authorize(self, asked):
        f = self.f
        if asked['code_challenge_method'] != 'S256' and f.fault != 'no-pkce':
            return self.back(asked, error='invalid_request')
        if not self.ours(asked['resource']) and f.fault != 'foreign-authorize':
            return self.back(asked, error='invalid_target')
        f.grants[f'g{len(f.grants)}'] = dict(asked, id=f'g{len(f.grants)}', flow='code', status='pending')
        return f'{f.url}/app/connect?request=g{len(f.grants) - 1}'

    def consent(self, address, value):
        f = self.f
        grant = f.grants[address.split('/')[4]]
        if value is None:
            return 200, {'id': grant['id'], 'flow': grant['flow'], 'level': 'read_write', 'projects': [{'id': MINE}, {'id': OTHER}]}, {}
        grant['status'], where = 'approved' if value['approve'] else 'denied', None
        if value['approve']:
            assert value['project_ids'] == [MINE] and value['ttl_days'] == 90
            grant.update(projects=value['project_ids'], scopes={'read': ['read'], 'read_write': ['publish', 'read', 'validate', 'write']}[value['level']])
        if grant['flow'] == 'code':
            if value['approve']:
                grant['code'] = f.secret_value('code')
            where = self.back(grant, **({'code': grant['code']} if value['approve'] else {'error': 'access_denied'}))
        return 200, {'status': grant['status'], 'redirect_to': where}, {}

    def form(self, path, fields):
        f, client = self.f, fields['client_id']
        no = lambda error, status=400: (status, {'error': error})
        if path == '/oauth/revoke':
            found = f.tokens.get(fields['token'])
            if found and (found['client'] == client or f.fault == 'other-client'):
                found['live'] = False
            return 200, {}
        if path == '/oauth/device_authorization':
            if client != 'kairos-mem' and f.fault != 'any-device':
                return no('invalid_client', 401)
            if not self.ours(fields['resource']) and f.fault != 'foreign-device':
                return no('invalid_target')
            number = len(f.grants)
            grant = f.grants[f'g{number}'] = dict(id=f'g{number}', flow='device', status='pending', client_id=client, device_code=f.secret_value('device'), polls=0,
                                               user_code='BCDF-GH' + 'JKLMNPQ'[number % 7] + 'X')
            page = f.url + '/app/device'
            return 200, {'device_code': grant['device_code'], 'user_code': grant['user_code'], 'verification_uri': page, 'verification_uri_complete': page + '?user_code=' + grant['user_code'],
                         'expires_in': 600, 'interval': 5}
        assert path == '/oauth/token'
        if fields['grant_type'] == 'authorization_code':
            grant = next((g for g in f.grants.values() if g.get('code') == fields['code']), None)
            proof = base64.urlsafe_b64encode(hashlib.sha256(fields['code_verifier'].encode()).digest()).rstrip(b'=').decode()
            if not grant or (proof != grant['code_challenge'] and f.fault != 'verifier'):
                return no('invalid_grant')
        else:
            grant = next(g for g in f.grants.values() if g.get('device_code') == fields['device_code'])
            grant['polls'] += grant['status'] == 'pending'
            if grant['status'] == 'denied' and f.fault != 'denied':
                return no('access_denied')
            if grant['status'] == 'pending':
                return no('slow_down' if grant['polls'] > 1 and f.fault != 'no-slow-down' else 'authorization_pending')
        if grant['status'] == 'exchanged':
            f.tokens[grant['token']]['live'] = f.fault == 'reuse'
            return no('invalid_grant')
        grant.setdefault('projects', [MINE])
        grant['token'], grant['status'] = f.issue('oauth', grant['projects'], grant.setdefault('scopes', ['read']), client), 'exchanged'
        return 200, {'access_token': grant['token'], 'token_type': 'Bearer', 'expires_in': 7776000, 'scope': ' '.join(s for s in ('read', 'write') if s in grant['scopes'])}


class H3Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.args = SimpleNamespace(project_name=H3_PROJECT, stage='h3', embed_stub=True)

    def exercise(self, fault=None):
        fixture = H3Fixture(self.root, fault)
        runner = SCRIPT['OAuthRehearsal'](self.args, self.root, fixture.run, fixture.portal)
        said = ''
        with patch.object(runner, 'select_ports', return_value=(18080, 18081)), redirect_stderr(StringIO()) as shown:
            if fault:
                with self.assertRaises(Error) as raised:
                    runner.apply()
                said = str(raised.exception)
            else:
                runner.apply()
        self.assertEqual(sum('down' in c for c in fixture.commands), 1)
        self.assertEqual(runner.report['cleanup'], 'complete')
        self.assertFalse(runner.private.exists() or runner.work.exists())
        public = said + shown.getvalue() + json.dumps(runner.report)
        for value in [*fixture.secret, *runner.sensitive.values()]:
            self.assertNotIn(value, public)
            self.assertFalse(any(value in part for command in fixture.commands for part in command))
        return runner, fixture

    def test_h3(self):
        runner, f = self.exercise()
        marks = SCRIPT['H3_MARKS']
        self.assertEqual({mark: runner.report[mark] for mark in marks}, dict.fromkeys(marks, True))
        self.assertLessEqual({'code_flow', 'device_flow', 'revoked_everywhere', 'foreign_resource_rejected'}, set(marks))
        self.assertEqual(f.published, [WEB, 'http://localhost:18081'])
        self.assertTrue(set(f.secret) <= set(value.removeprefix('mpo_') for value in runner.sensitive.values()))
        answers = runner.report['answers']
        for label, wanted in [('code', 200), ('device', 200), ('ci', 200), ('revoked by the application', 401), ('code used twice', 401), ('revoked by the person', 401),
                              ('of the other address', 401), ('ci at the new address', 200), ('of the new address', 200)]:
            self.assertEqual(answers[label], {'/v1/projects': wanted, '/mcp': wanted})

    def test_bad_evidence_keeps_the_mark_false(self):
        for fault, mark in [('issuer', 'code_flow'), ('no-pkce', 'code_flow'), ('open-consent', 'code_flow'), ('iss', 'code_flow'), ('verifier', 'code_flow'), ('projects', 'code_flow'),
                            ('write', 'code_flow'), ('capture', 'code_flow'), ('closed-v1', 'code_flow'), ('closed-mcp', 'code_flow'),
                            ('any-device', 'device_flow'), ('no-slow-down', 'device_flow'), ('any-code', 'device_flow'), ('denied', 'device_flow'),
                            ('no-days', 'ci_tokens'), ('bearer-key', 'ci_tokens'),
                            ('other-client', 'revoked_everywhere'), ('revoked-v1', 'revoked_everywhere'), ('revoked-mcp', 'revoked_everywhere'), ('reuse', 'revoked_everywhere'),
                            ('portal-revoke', 'revoked_everywhere'),
                            ('foreign-authorize', 'foreign_resource_rejected'), ('foreign-device', 'foreign_resource_rejected'), ('foreign-v1', 'foreign_resource_rejected'),
                            ('foreign-mcp', 'foreign_resource_rejected'), ('leak-token', 'foreign_resource_rejected'), ('leak-code', 'foreign_resource_rejected'),
                            ('no-logs', 'foreign_resource_rejected')]:
            with self.subTest(fault=fault):
                runner, _ = self.exercise(fault)
                marks = SCRIPT['H3_MARKS']
                self.assertEqual([m for m in marks if runner.report[m]], list(marks[:marks.index(mark)]))

    def test_a_failed_deployment_is_retired(self):
        self.assertEqual(self.exercise('deploy')[0].report['steps'], ['preflight', 'deploy', 'cleanup'])

    def test_a_form_carries_nothing_of_the_person(self):
        """The application is not the browser: its form goes as a form, without the session."""
        seen = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                seen.update(headers=dict(self.headers), body=self.rfile.read(int(self.headers['Content-Length'])).decode())
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error": "invalid_grant"}')

            def log_message(self, *_):
                pass
        server = HTTPServer(('127.0.0.1', 0), Handler)
        self.addCleanup(server.server_close)
        thread = Thread(target=server.handle_request)
        thread.start()
        browser = SCRIPT['Browser'](f'http://127.0.0.1:{server.server_port}')
        browser.headers['Cookie'] = 'memory_session=synthetic'
        answer = browser.form('/oauth/token', {'scope': 'read write'})
        thread.join()
        self.assertEqual(answer, (400, {'error': 'invalid_grant'}))
        self.assertEqual((seen['headers']['Content-Type'], seen['body']), ('application/x-www-form-urlencoded', 'scope=read+write'))
        self.assertFalse({'Cookie', 'Origin', 'Authorization'} & set(seen['headers']))


if __name__ == '__main__':
    unittest.main()
