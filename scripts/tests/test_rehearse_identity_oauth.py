"""H1 with a fake deployment and independent session and key transports."""
from contextlib import redirect_stderr
from io import StringIO
import json
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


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


if __name__ == '__main__':
    unittest.main()
