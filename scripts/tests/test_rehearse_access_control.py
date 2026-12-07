"""T-31 acceptance checks with Docker and the portal replaced by doubles."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts' / 'rehearse-access-control.py'
PROJECT = 'kairos-acc-a'
IP_A, IP_B = '198.51.100.31', '203.0.113.31'
ROUTES = ('v1', 'internal_mcp', 'web_mcp')


class Fixture:
    def __init__(self, **faults):
        self.faults = faults
        self.events = []
        self.resources = {}
        self.key_revoked = self.session_closed = False
        self.bad_logins = 0

    def docker(self, command, timeout=None, environment=None):
        if command[0] != 'docker':
            assert '--fresh' in command and '--embed-stub' in command, command
            assert command[command.index('--project-name') + 1] == PROJECT, command
            self.events.append('deploy')
            self.resources.update({
                'ps': PROJECT + '-memory-api-1',
                'volume': PROJECT + '_memory-postgres-data',
                'network': PROJECT + '_portal-api',
                'image': f'rehearsal-{PROJECT}-api:latest',
            })
            private = self.root / '.private' / f'rehearsal-{PROJECT}'
            assert private.is_dir(), 'the project directory must be reserved before deployment'
            (private / 'memory-platform.env').touch()
            (private / 'compose.override.yml').touch()
            return (1 if self.faults.get('deploy_fails') else 0), '', ''
        if command[1] == 'compose':
            assert self.resources.get('ps') and command[command.index('-p') + 1] == PROJECT, command
            assert [Path(command[i + 1]).name for i, arg in enumerate(command) if arg == '-f'] == [
                'docker-compose.yml', 'compose.override.yml',
            ], command
            assert Path(command[command.index('--env-file') + 1]).name == 'memory-platform.env', command
            assert 'exec' in command and 'memory-postgres' in command and 'memory.login_attempts' in command[-1], command
            self.events.append('read_a_ip')
            return 0, f"{self.faults.get('recorded_a', IP_A)}|{self.bad_logins}", ''
        if command[1:3] == ['network', 'inspect']:
            return 0, '[]', ''
        if command[1] == 'rm' or command[2] == 'rm':
            kind = 'ps' if command[1] == 'rm' else command[1]
            assert command[-1] == self.resources[kind], command
            self.events.append('remove_' + kind)
            if self.faults.get('keep') == kind:
                return 1, '', 'resource in use'
            del self.resources[kind]
            return 0, '', ''
        if command[1] == 'ps' or command[2] == 'ls':
            return 0, self.resources.get(command[1], ''), ''
        raise AssertionError(command)

    def portal(self, origin):
        fixture = self

        class FakePortal:
            def __init__(self):
                self.headers = {'Origin': origin}
                self.session = None

            def login(self, password):
                self.session = 'admin'
                fixture.events.append('bootstrap')

            def request(self, path, value=None, method=None, bearer=None):
                if path == '/v1/projects' and value:
                    assert self.session == 'admin'
                    return {}
                if path == '/v1/users':
                    assert self.session == 'admin'
                    fixture.events.append('create_user')
                    fixture.username, fixture.password = value['username'], value['password']
                    return {'id': 'user-id'}
                if path == '/v1/keys':
                    assert self.session == 'owner'
                    fixture.events.append('create_key')
                    return {'id': 'key-id', 'token': 'synthetic-key'}
                if path == '/v1/keys/key-id' and method == 'DELETE':
                    assert self.session == 'admin'
                    fixture.events.append('revoke_key')
                    fixture.key_revoked = True
                    return {'revoked': True}
                if path == '/v1/users/user-id/sessions/revoke':
                    assert self.session == 'admin'
                    fixture.events.append('close_session')
                    fixture.session_closed = True
                    return {'revoked': 1}
                if path == '/v1/auth/sessions':
                    assert self.session == 'b'
                    fixture.events.append('read_b_ip')
                    return {'items': [{'current': True, 'client_ip': fixture.faults.get('recorded_b', IP_B)}]}
                raise AssertionError(path)

            def exchange_response(self, path, value=None, method=None, bearer=None, host=None):
                headers = {}
                if path == '/v1/auth/login':
                    assert origin == fixture.web_origin and value['username'] == fixture.username
                    forwarded = self.headers.get('X-Forwarded-For')
                    if forwarded == IP_A:
                        assert value['password'] != fixture.password
                        fixture.events.append('login_a')
                        if fixture.bad_logins == 10:
                            headers = fixture.faults.get('a_headers', {'Retry-After': '60'})
                            return fixture.faults.get('a_status', 429), b'', headers
                        fixture.bad_logins += 1
                        return 401, b'', headers
                    assert value['password'] == fixture.password
                    if forwarded == IP_B:
                        fixture.events.append('login_b')
                        self.session = 'b'
                        return fixture.faults.get('b_status', 200), b'{"csrf_token":"synthetic"}', headers
                    fixture.events.append('login_owner')
                    self.session = 'owner'
                    return 200, b'{"csrf_token":"synthetic"}', headers
                if path == '/v1/auth/me':
                    assert origin == fixture.web_origin and self.session == 'owner'
                    fixture.events.append('session_after' if fixture.session_closed else 'session_before')
                    return (401 if fixture.session_closed and not fixture.faults.get('session_alive') else 200), b'', headers
                assert bearer == 'synthetic-key'
                if path == '/v1/projects' and origin == fixture.api_origin:
                    route, body = 'v1', {'projects': [{'id': fixture.project_id}]}
                else:
                    assert path == '/mcp/' and value['method'] == 'tools/call' and value['params']['name'] == 'projects'
                    assert origin in (fixture.api_origin, fixture.web_origin)
                    route = 'internal_mcp' if origin == fixture.api_origin else 'web_mcp'
                    if self.headers.get('Origin') != fixture.web_origin:
                        return 403, b'', headers
                    body = {'jsonrpc': '2.0', 'id': value['id'], 'result': {
                        'content': [{'type': 'text', 'text': json.dumps({'projects': [{'id': fixture.project_id}]})}],
                    }}
                fixture.events.append(('after_' if fixture.key_revoked else 'before_') + route)
                status = 401 if fixture.key_revoked and fixture.faults.get('key_alive') != route else 200
                return status, json.dumps(body).encode(), headers

        return FakePortal()


class AccessRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SCRIPT.is_file(), 'T-31 stage a CLI is missing')
        self.access = SimpleNamespace(**runpy.run_path(str(SCRIPT)))
        self.namespace = self.access.main.__globals__

    def run_stage(self, **faults):
        fixture = Fixture(**faults)
        out, err = StringIO(), StringIO()
        with TemporaryDirectory() as root:
            fixture.root = Path(root)
            (fixture.root / '.private').mkdir()
            fixture.project_id = self.access.DATA_PROJECT
            fixture.api_origin, fixture.web_origin = 'http://127.0.0.1:28792', 'http://127.0.0.1:25175'
            args = SimpleNamespace(project_name=PROJECT, stage='a', embed_stub=True)
            rehearsal = self.access.AccessRehearsal(args, root=fixture.root, run=fixture.docker, portal=fixture.portal)
            with patch.object(rehearsal, 'select_ports', return_value=(28792, 25175)), \
                    patch.dict(self.namespace, {'bootstrap_password': lambda path: 'synthetic-bootstrap'}), \
                    patch.dict(self.namespace, {'AccessRehearsal': lambda parsed: rehearsal}), \
                    redirect_stdout(out), redirect_stderr(err):
                code = self.access.main(['--project-name', PROJECT, '--embed-stub', '--stage', 'a'])
            self.assertFalse(list((fixture.root / '.private').iterdir()))
        return code, json.loads(out.getvalue()), err.getvalue(), fixture

    def test_stage_a_runs_in_order_and_reports_both_marks(self):
        code, report, err, fixture = self.run_stage()
        self.assertEqual((code, report['cleanup']), (0, 'complete'))
        self.assertNotIn('rehearsal_failed', err)
        self.assertTrue(report['revoked_everywhere'])
        self.assertTrue(report['login_not_blocked_across_clients'])
        self.assertNotIn('synthetic', json.dumps(report))
        order = ['deploy', 'bootstrap', 'create_user', 'login_owner', 'create_key',
                 *['before_' + route for route in ROUTES], 'revoke_key', *['after_' + route for route in ROUTES],
                 'session_before', 'close_session', 'session_after', *['login_a'] * 11, 'login_b',
                 'read_a_ip', 'read_b_ip', 'remove_ps', 'remove_volume', 'remove_network', 'remove_image']
        self.assertEqual(fixture.events, order)
        self.assertFalse(fixture.resources)

    def test_any_route_accepting_the_revoked_key_fails_and_cleans_up(self):
        for route in ROUTES:
            with self.subTest(route=route):
                self.assert_failure(fault={'key_alive': route}, error=route, mark='revoked_everywhere')

    def test_closed_session_must_stop_working(self):
        self.assert_failure(fault={'session_alive': True}, error='session', mark='revoked_everywhere')

    def test_b_must_not_be_blocked_and_a_must_get_429_with_retry_after(self):
        for fault, error in (({'b_status': 429}, 'client B'), ({'a_status': 401}, '429'),
                             ({'a_headers': {}}, 'Retry-After'), ({'a_headers': {'Retry-After': '0'}}, 'Retry-After')):
            with self.subTest(fault=fault):
                self.assert_failure(fault=fault, error=error, mark='login_not_blocked_across_clients')

    def test_database_and_session_must_record_forwarded_addresses(self):
        for client in ('a', 'b'):
            with self.subTest(client=client):
                self.assert_failure(fault={'recorded_' + client: '172.20.0.1'}, error='client IP',
                                    mark='login_not_blocked_across_clients')

    def test_cleanup_runs_on_deployment_failure_and_is_verified(self):
        self.assert_failure(fault={'deploy_fails': True}, error='deploy', mark='revoked_everywhere')
        code, report, err, fixture = self.run_stage(keep='image')
        self.assertNotEqual(code, 0)
        self.assertIn(fixture.resources['image'], report['cleanup'])
        self.assertIn('cleanup', err)

    def assert_failure(self, *, fault, error, mark):
        code, report, err, fixture = self.run_stage(**fault)
        self.assertNotEqual(code, 0)
        self.assertFalse(report[mark])
        self.assertIn(error, err)
        self.assertEqual(report['cleanup'], 'complete')
        self.assertFalse(fixture.resources)

    def test_future_stages_are_rejected_before_deployment(self):
        for stage, task, phase in (('b', 'T-67', '12'), ('all', 'T-103', '18')):
            with self.subTest(stage=stage):
                self.assert_refused(PROJECT, stage, (task, phase))

    def test_installed_projects_and_missing_stub_are_rejected_before_docker(self):
        for project in ('knowledge-graphs', 'knowledge-graphs-fixture', 'knowledge-graphs_other', 'quizzical_lederberg'):
            with self.subTest(project=project):
                self.assert_refused(project, 'a', ('--project-name',))
        self.assert_refused(PROJECT, 'a', ('--embed-stub',), with_stub=False)

    def assert_refused(self, project, stage, fragments, with_stub=True):
        args = ['--project-name', project, '--stage', stage] + (['--embed-stub'] if with_stub else [])
        err = StringIO()
        with patch.object(self.access.AccessRehearsal, 'apply', side_effect=AssertionError('Docker was reached')), redirect_stderr(err):
            with self.assertRaises(SystemExit) as stopped:
                self.access.main(args)
        self.assertNotEqual(stopped.exception.code, 0)
        for fragment in fragments:
            self.assertIn(fragment, err.getvalue())


if __name__ == '__main__':
    unittest.main()
