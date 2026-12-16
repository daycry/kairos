"""T-31, T-67 and T-103 acceptance checks with Docker and the portal replaced by doubles."""
from hashlib import sha256
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import BytesIO, StringIO
import os
import json
from pathlib import Path
import runpy
import shutil
import signal
import socket
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts' / 'rehearse-access-control.py'
PROJECT = 'kairos-acc-a'
IP_A, IP_B = '198.51.100.31', '203.0.113.31'
ROUTES = ('v1', 'internal_mcp', 'web_mcp')


class Fixture:
    def __init__(self, project=PROJECT, **faults):
        self.project = project
        self.faults = faults
        self.events = []
        self.resources = {}
        self.key_revoked = self.session_closed = False
        self.bad_logins = 0
        self.expired = self.disabled = False
        self.users, self.keys = {}, {}

    def wait_for_expiry(self, expiry):
        assert self.keys['expiry']['expires_at'] == expiry.isoformat()
        self.events.append('expire_key')
        self.expired = True

    def docker(self, command, timeout=None, environment=None):
        if command[0] != 'docker':
            assert '--fresh' in command and '--embed-stub' in command, command
            assert command[command.index('--project-name') + 1] == self.project, command
            self.events.append('deploy')
            self.resources.update({
                'ps': self.project + '-memory-api-1',
                'volume': self.project + '_memory-postgres-data',
                'network': self.project + '_portal-api',
                'image': f'rehearsal-{self.project}-api:latest',
            })
            if interruption := self.faults.get('interrupt'):
                if interruption == 'SIGTERM':
                    signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
                raise interruption
            private = self.root / '.private' / f'rehearsal-{self.project}'
            assert private.is_dir(), 'the project directory must be reserved before deployment'
            (private / 'memory-platform.env').touch()
            (private / 'compose.override.yml').touch()
            return (1 if self.faults.get('deploy_fails') else 0), '', ''
        if command[1] == 'compose':
            assert self.resources.get('ps') and command[command.index('-p') + 1] == self.project, command
            assert [Path(command[i + 1]).name for i, arg in enumerate(command) if arg == '-f'] == [
                'docker-compose.yml', 'compose.override.yml',
            ], command
            assert Path(command[command.index('--env-file') + 1]).name == 'memory-platform.env', command
            assert 'exec' in command and 'memory-postgres' in command and 'memory.login_attempts' in command[-1], command
            assert 'h1:' + sha256(b'access-rehearsal').hexdigest() in command[-1]
            self.events.append('read_a_ip')
            return 0, f"{self.faults.get('recorded_a', IP_A)}|{self.faults.get('failure_count', self.bad_logins)}", ''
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
                    name = fixture.username
                    user = 'user-id' if not name.endswith(('-expiry', '-disabled')) else name.rsplit('-', 1)[-1]
                    fixture.users[name] = user
                    return {'id': user}
                if path == '/v1/keys':
                    assert self.session in ('user-id', 'expiry', 'disabled')
                    fixture.events.append('create_key')
                    fixture.keys[self.session] = value
                    key_id = 'key-id' if self.session == 'user-id' else self.session
                    return {'id': key_id, 'token': self.session}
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
                if path == '/v1/users/disabled':
                    assert self.session == 'admin' and method == 'PATCH' and value == {'disabled': True}
                    fixture.events.append('disable_owner')
                    fixture.disabled = True
                    return {'disabled': True}
                if path == '/v1/auth/sessions':
                    assert self.session == 'b'
                    fixture.events.append('read_b_ip')
                    return {'items': [
                        {'current': not fixture.faults.get('no_current'), 'client_ip': fixture.faults.get('recorded_b', IP_B)},
                        *([{'current': False, 'client_ip': IP_B}] if fixture.faults.get('extra_session') else []),
                    ]}
                raise AssertionError(path)

            def exchange_response(self, path, value=None, method=None, bearer=None, host=None):
                headers = {}
                if path == '/v1/auth/login':
                    assert origin == fixture.web_origin and value['username'] in fixture.users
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
                    self.session = fixture.users[value['username']]
                    return 200, b'{"csrf_token":"synthetic"}', headers
                if path == '/v1/auth/me':
                    assert origin == fixture.web_origin and self.session in ('user-id', 'disabled')
                    closed = fixture.session_closed if self.session == 'user-id' else fixture.disabled
                    fixture.events.append('session_after' if closed else 'session_before')
                    if not closed and fixture.faults.get('bad_live_session'):
                        return 401, b'', headers
                    alive = fixture.faults.get('session_alive') if self.session == 'user-id' else fixture.faults.get('disabled_session_alive')
                    return (401 if closed and not alive else 200), b'', headers
                assert bearer in fixture.keys
                if path == '/v1/projects' and origin == fixture.api_origin:
                    route, body = 'v1', {'projects': [{'id': fixture.project_id}]}
                elif path == '/memory-api/v1/projects' and origin == fixture.web_origin:
                    route, body = 'portal_api', {'projects': [{'id': fixture.project_id}]}
                else:
                    assert path == '/mcp/' and value['method'] == 'tools/call' and value['params']['name'] == 'projects'
                    assert origin in (fixture.api_origin, fixture.web_origin)
                    route = 'internal_mcp' if origin == fixture.api_origin else 'web_mcp'
                    if self.headers.get('Origin') != fixture.web_origin:
                        return 403, b'', headers
                    body = {'jsonrpc': '2.0', 'id': value['id'], 'result': {
                        'content': [{'type': 'text', 'text': json.dumps({'projects': [{'id': fixture.project_id}]})}],
                    }}
                retired = self.retired(bearer)
                fixture.events.append(('after_' if retired else 'before_') + route)
                still_alive = fixture.faults.get('key_alive') == route if bearer == 'user-id' else fixture.faults.get(bearer + '_alive') == route
                status = 401 if retired and not still_alive else 200
                if not retired and fixture.faults.get('bad_live_key') == route:
                    status = 401
                if not retired and fixture.faults.get('missing_project') == route:
                    body = {'projects': []}
                return status, json.dumps(body).encode(), headers

            def retired(self, token):
                return {'user-id': fixture.key_revoked, 'expiry': fixture.expired, 'disabled': fixture.disabled}[token]

            @contextmanager
            def activity(self, token):
                assert origin == fixture.api_origin and not self.retired(token)
                fixture.events.append('open_stream_' + token)

                def require_close(started):
                    assert self.retired(token)
                    fixture.events.append('close_stream_' + token)
                    if fixture.faults.get('live_stream') == token:
                        raise fixture.stream_error('activity rejected without the required close')
                    return {'error': 'unauthorized', 'closed_seconds': 0.1}

                yield SimpleNamespace(require_unauthorized_close=require_close)

        return FakePortal()


class AccessRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SCRIPT.is_file(), 'T-31 stage a CLI is missing')
        self.access = SimpleNamespace(**runpy.run_path(str(SCRIPT)))
        self.namespace = self.access.main.__globals__

    def run_stage(self, stage='a', **faults):
        project = 'kairos-acc-c' if stage == 'all' else PROJECT
        fixture = Fixture(project, **faults)
        out, err = StringIO(), StringIO()
        with TemporaryDirectory() as root:
            fixture.root = Path(root)
            (fixture.root / '.private').mkdir()
            fixture.project_id = self.access.DATA_PROJECT
            fixture.api_origin, fixture.web_origin = 'http://127.0.0.1:28792', 'http://127.0.0.1:25175'
            args = SimpleNamespace(project_name=project, stage=stage, embed_stub=True)
            rehearsal = self.access.AccessRehearsal(args, root=fixture.root, run=fixture.docker, portal=fixture.portal)
            if stage == 'all':
                for name in MilestoneBTests.actions:
                    if name != 'deploy':
                        setattr(rehearsal, name, lambda name=name: fixture.events.append(name))
            fixture.stream_error = self.access.RehearsalError
            with patch.object(rehearsal, 'select_ports', return_value=(28792, 25175)), \
                    patch.object(rehearsal, 'wait_for_expiry', side_effect=fixture.wait_for_expiry), \
                    patch.dict(self.namespace, {'bootstrap_password': lambda path: 'synthetic-bootstrap'}), \
                    patch.dict(self.namespace, {'AccessRehearsal': lambda parsed: rehearsal}), \
                    redirect_stdout(out), redirect_stderr(err):
                code = self.access.main(['--project-name', project, '--embed-stub', '--stage', stage])
            self.assertFalse(list((fixture.root / '.private').iterdir()))
        return code, json.loads(out.getvalue()), err.getvalue(), fixture

    def test_stage_a_runs_in_order_and_reports_both_marks(self):
        code, report, err, fixture = self.run_stage()
        self.assertEqual((code, report['cleanup']), (0, 'complete'))
        self.assertNotIn('rehearsal_failed', err)
        self.assertTrue(report['revoked_everywhere'])
        self.assertTrue(report['login_not_blocked_across_clients'])
        self.assertNotIn('synthetic', json.dumps(report))
        before, after = (['before_' + route for route in ROUTES], ['after_' + route for route in ROUTES])
        order = ['deploy', 'bootstrap', 'create_user', 'login_owner', 'create_key',
                 *before, 'open_stream_user-id', 'revoke_key', 'close_stream_user-id', *after,
                 'session_before', 'close_session', 'session_after',
                 'create_user', 'login_owner', 'create_key', *before, 'open_stream_expiry', 'expire_key', 'close_stream_expiry', *after,
                 'create_user', 'login_owner', 'create_key', 'session_before', *before, 'open_stream_disabled', 'disable_owner',
                 'close_stream_disabled', *after, 'session_after', *['login_a'] * 11, 'login_b',
                 'read_a_ip', 'read_b_ip', 'remove_ps', 'remove_volume', 'remove_network', 'remove_image']
        self.assertEqual(fixture.events, order)
        self.assertFalse(fixture.resources)

    def test_any_route_accepting_the_revoked_key_fails_and_cleans_up(self):
        for route in ROUTES:
            with self.subTest(route=route):
                self.assert_failure(fault={'key_alive': route}, error=route, mark='revoked_everywhere')

    def test_closed_session_must_stop_working(self):
        self.assert_failure(fault={'session_alive': True}, error='session', mark='revoked_everywhere')

    def test_a_live_key_must_return_200_even_with_the_expected_project_in_the_body(self):
        self.assert_failure(fault={'bad_live_key': 'v1'}, error='HTTP 200', mark='revoked_everywhere')

    def test_a_successful_live_key_response_has_to_include_the_rehearsal_project(self):
        self.assert_failure(fault={'missing_project': 'v1'}, error='missing project', mark='revoked_everywhere')

    def test_the_portal_must_accept_the_session_before_it_is_closed(self):
        self.assert_failure(fault={'bad_live_session': True}, error='HTTP 200', mark='revoked_everywhere')

    def test_ten_failures_must_be_recorded_for_client_a(self):
        self.assert_failure(fault={'failure_count': 9}, error='ten failures', mark='login_not_blocked_across_clients')

    def test_only_the_current_session_counts_for_client_b(self):
        self.assertEqual(self.run_stage(extra_session=True)[0], 0)
        self.assert_failure(fault={'no_current': True}, error='current session', mark='login_not_blocked_across_clients')

    def test_cleanup_runs_on_system_exit_keyboard_interrupt_and_sigterm(self):
        for interruption in (SystemExit(3), KeyboardInterrupt(), 'SIGTERM'):
            with self.subTest(interruption=interruption):
                self.assert_failure(fault={'interrupt': interruption}, error='rehearsal_failed', mark='revoked_everywhere')

    def test_stage_a_proves_stream_closure_expiry_and_user_disablement(self):
        code, report, err, _ = self.run_stage()
        self.assertEqual(code, 0, err)
        for mark in ('stream_closed_on_revoke', 'expired_everywhere', 'disabled_everywhere'):
            self.assertTrue(report.get(mark), mark)

    def test_expiry_and_disabling_must_stop_access_on_every_route(self):
        for cause, mark in (('expiry', 'expired_everywhere'), ('disabled', 'disabled_everywhere')):
            for route in ROUTES:
                with self.subTest(cause=cause, route=route):
                    self.assert_failure(fault={cause + '_alive': route}, error=route, mark=mark)
        self.assert_failure(fault={'disabled_session_alive': True}, error='portal', mark='disabled_everywhere')

    def test_each_retirement_must_close_an_already_open_stream(self):
        for key, mark in (('user-id', 'stream_closed_on_revoke'), ('expiry', 'expired_everywhere'),
                          ('disabled', 'disabled_everywhere')):
            with self.subTest(key=key):
                self.assert_failure(fault={'live_stream': key}, error='activity', mark=mark)

    def test_activity_requires_an_unauthorized_frame_and_eof_before_its_deadline(self):
        unauthorized = b'event: error\ndata: {"error":{"code":"unauthorized"}}\n\n'
        transport = Mock()
        stream = self.access.ActivityStream(BytesIO(unauthorized), transport)
        self.assertEqual(stream.require_unauthorized_close(time.monotonic())['error'], 'unauthorized')
        wrong_error = unauthorized.replace(b'unauthorized', b'internal_error')
        for body in (b'', b'event: end\ndata: {"reason":"reconnect"}\n\n', wrong_error, unauthorized + b': keep-alive\n\n'):
            with self.subTest(body=body), self.assertRaisesRegex(self.access.RehearsalError, 'unauthorized and EOF'):
                self.access.ActivityStream(BytesIO(body), transport).require_unauthorized_close(time.monotonic())
        with self.assertRaisesRegex(self.access.RehearsalError, 'deadline'):
            self.access.ActivityStream(BytesIO(unauthorized), transport).require_unauthorized_close(time.monotonic() - 10)

    def test_wait_for_expiry_waits_until_the_timestamp(self):
        now = datetime.now(timezone.utc)
        with patch.dict(self.namespace['AccessRehearsal'].wait_for_expiry.__globals__, {'datetime': Mock(now=Mock(return_value=now))}), \
                patch.object(time, 'sleep') as sleep:
            self.access.AccessRehearsal.wait_for_expiry(now + timedelta(seconds=1.25))
        sleep.assert_called_once_with(1.25)

    def test_wait_for_expiry_rejects_an_elapsed_or_too_distant_deadline(self):
        now = datetime.now(timezone.utc)
        clock = Mock(now=Mock(return_value=now))
        with patch.dict(self.namespace['AccessRehearsal'].wait_for_expiry.__globals__, {'datetime': clock}), patch.object(time, 'sleep') as sleep:
            for seconds in (-1, 0, self.namespace['EXPIRY_LEAD_SECONDS'] + 1):
                with self.subTest(seconds=seconds), self.assertRaisesRegex(self.access.RehearsalError, 'before expiry'):
                    self.access.AccessRehearsal.wait_for_expiry(now + timedelta(seconds=seconds))
        sleep.assert_not_called()

    def test_cleanup_removes_one_off_containers_by_the_exact_label(self):
        label = f'label=com.docker.compose.project={PROJECT}'
        one_off = 'kairos-deploy-migrate-0123456789'
        owned = {PROJECT + '-memory-api-1', one_off}
        foreign = 'not-our-project-memory-api-1'
        removed = []

        def docker(command, **kwargs):
            if command[:2] == ['docker', 'ps']:
                return 0, '\n'.join(sorted(owned if label in command else owned | {foreign})), ''
            if command[:2] == ['docker', 'rm']:
                self.assertEqual(command[2:-1], ['--force', '--volumes'])
                name = command[-1]
                owned.remove(name)
                removed.append(name)
            return 0, '', ''

        with TemporaryDirectory() as folder:
            args = SimpleNamespace(project_name=PROJECT, stage='a', embed_stub=True)
            rehearsal = self.access.AccessRehearsal(args, root=Path(folder), run=docker)
            self.assertEqual(rehearsal.cleanup(), 'complete')
        self.assertCountEqual(removed, [PROJECT + '-memory-api-1', one_off])

    def test_cleanup_is_not_taken_over_if_reservation_fails(self):
        with TemporaryDirectory() as folder:
            args = SimpleNamespace(project_name=PROJECT, stage='a', embed_stub=True)
            rehearsal = self.access.AccessRehearsal(args, root=Path(folder), run=Mock())
            with patch.object(rehearsal, 'remaining', return_value=[]), patch.object(rehearsal, 'select_ports', return_value=(1, 2)), \
                    patch.object(rehearsal, 'check_subnet'), patch.object(rehearsal, 'cleanup') as cleanup, \
                    patch.object(Path, 'mkdir', side_effect=FileExistsError):
                with self.assertRaises(FileExistsError):
                    rehearsal.rehearse()
            cleanup.assert_not_called()

    def test_real_deployment_timeout_stops_the_group_and_cleanup_ignores_a_signal(self):
        args = SimpleNamespace(project_name=PROJECT, stage='a', embed_stub=True)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / 'deploy-memory.py'
            pid_file, term_file = root / 'child.pid', root / 'child.term'
            script.write_text(
                'import os, signal, subprocess, sys, time\n'
                'from pathlib import Path\n'
                'if sys.argv[1] == "child":\n'
                '    def stopped(*_):\n'
                '        Path("child.term").touch()\n'
                '        sys.exit(0)\n'
                '    signal.signal(signal.SIGTERM, stopped)\n'
                '    Path("child.pid").write_text(str(os.getpid()))\n'
                '    time.sleep(20)\n'
                'else:\n'
                '    signal.signal(signal.SIGTERM, lambda *_: None)\n'
                '    subprocess.run([sys.executable, __file__, "child"], check=True)\n',
                encoding='utf-8')
            rehearsal = self.access.AccessRehearsal(args, root=root, run=Mock())
            globals_ = self.access.AccessRehearsal.stop_deployment_group.__globals__

            def deploy_forever():
                self.assertGreaterEqual(globals_.get('DEPLOYMENT_STOP_GRACE', 60), 60)
                with patch.dict(globals_, {'DEPLOYMENT_STOP_GRACE': 1}):
                    rehearsal.subprocess_run([sys.executable, str(script), 'parent'], timeout=2)

            def cleanup():
                signal.raise_signal(signal.SIGTERM)
                return 'complete'

            def interrupt(*_):
                raise SystemExit(143)

            previous = signal.signal(signal.SIGTERM, interrupt)
            try:
                with patch.object(rehearsal, 'remaining', return_value=[]), patch.object(rehearsal, 'select_ports', return_value=(1, 2)), \
                        patch.object(rehearsal, 'check_subnet'), patch.object(rehearsal, 'deploy', side_effect=deploy_forever), \
                        patch.object(rehearsal, 'cleanup', side_effect=cleanup):
                    with self.assertRaisesRegex(self.access.RehearsalError, 'timed out'):
                        rehearsal.rehearse()
                self.assertEqual(rehearsal.report['cleanup'], 'complete')
                self.assertTrue(pid_file.is_file(), 'the real child must have started')
                if os.name == 'nt':
                    child = pid_file.read_text()
                    listing = subprocess.run(['tasklist', '/FI', f'PID eq {child}', '/FO', 'CSV', '/NH'],
                                             capture_output=True, text=True, timeout=10, check=True)
                    self.assertNotIn(f'"{child}"', listing.stdout)
                else:
                    self.assertTrue(term_file.exists(), 'the grandchild did not receive SIGTERM')
            finally:
                signal.signal(signal.SIGTERM, previous)
                if rehearsal.work is not None:
                    rehearsal.work.rmdir()

    def assert_stubborn_grandchild_is_stopped(self, *, close_pipes=False):
        windows = os.name == 'nt'
        group = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if windows else {'start_new_session': True}
        child_code = r'''
import os, signal, socket, sys, time
from pathlib import Path
signal.signal(signal.SIGTERM, lambda *_: Path(sys.argv[2]).touch())
if sys.argv[3] == 'closed':
    with open(os.devnull, 'wb') as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)
with socket.create_connection(('127.0.0.1', int(sys.argv[1]))) as conn:
    conn.sendall(str(os.getpid()).encode() + b'\n')
    time.sleep(120)
'''
        with TemporaryDirectory() as folder, socket.socket() as listener:
            marker = Path(folder) / 'term'
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            listener.settimeout(8)
            command = [sys.executable, '-c', 'import subprocess,sys; subprocess.run(sys.argv[1:], check=True)',
                       sys.executable, '-c', child_code, str(listener.getsockname()[1]), str(marker),
                       'closed' if close_pipes else 'open']
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **group) as deployment:
                # The socket stays open as long as the grandchild lives, independently of stdout and stderr.
                child = None
                stopped = False
                try:
                    connection, _ = listener.accept()
                    with connection, connection.makefile('rb') as pid_file:
                        connection.settimeout(2)
                        child = int(pid_file.readline())
                        stop = self.access.AccessRehearsal.stop_deployment_group
                        grace = 0.35
                        with patch.dict(stop.__globals__, {'DEPLOYMENT_STOP_GRACE': grace}), \
                                patch.object(deployment, 'communicate', wraps=deployment.communicate) as communicate, \
                                patch.object(subprocess, 'run', wraps=subprocess.run) as run:
                            start = time.monotonic()
                            stop(deployment, windows)
                            elapsed = time.monotonic() - start
                        self.assertLess(elapsed, 4)
                        self.assertIsNotNone(deployment.poll())
                        if windows:
                            run.assert_called_once_with(['taskkill', '/PID', str(deployment.pid), '/T', '/F'],
                                                       capture_output=True, timeout=15)
                            communicate.assert_not_called()
                        else:
                            self.assertTrue(marker.exists(), 'the grandchild must receive SIGTERM first')
                            self.assertGreaterEqual(elapsed, grace - 0.02)
                        try:
                            self.assertEqual(connection.recv(1), b'', 'the grandchild must be gone')
                        except ConnectionResetError:
                            pass  # Windows can reset the socket when terminating the process.
                        except TimeoutError:
                            self.fail('the grandchild is still alive after cleanup')
                        stopped = True
                finally:
                    if not stopped:
                        if windows:
                            pid = deployment.pid if deployment.poll() is None else child
                            if pid is not None:
                                subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True, timeout=15)
                        else:
                            try:
                                os.killpg(deployment.pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass

    def test_a_real_grandchild_with_open_pipes_cannot_outlive_a_deployment_stop(self):
        self.assert_stubborn_grandchild_is_stopped()

    @unittest.skipUnless(os.name == 'posix', 'POSIX process-group grace after inherited pipes close')
    def test_a_real_posix_orphan_with_closed_pipes_gets_the_grace_then_is_killed(self):
        self.assert_stubborn_grandchild_is_stopped(close_pipes=True)

    def test_deployment_subprocess_stops_its_group_on_deadline_and_interrupt(self):
        args = SimpleNamespace(project_name=PROJECT, stage='a', embed_stub=True)
        rehearsal = self.access.AccessRehearsal(args)
        command = [self.namespace['sys'].executable, str(ROOT / 'scripts/deploy-memory.py')]
        process_module = self.namespace['subprocess']
        for error, expected in ((subprocess.TimeoutExpired(command, 1), self.access.RehearsalError),
                                (KeyboardInterrupt(), KeyboardInterrupt), (SystemExit(143), SystemExit)):
            with self.subTest(error=error), patch.object(process_module, 'Popen') as popen, \
                    patch.object(rehearsal, 'stop_deployment_group') as stop:
                process = popen.return_value.__enter__.return_value
                process.communicate.side_effect = error
                with self.assertRaises(expected):
                    rehearsal.subprocess_run(command, timeout=1)
                windows = self.namespace['os'].name == 'nt'
                options = popen.call_args.kwargs
                self.assertTrue(options.get('creationflags' if windows else 'start_new_session'))
                stop.assert_called_once_with(process, windows)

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

    def test_all_reuses_a_single_deployment_and_checks_the_web_proxy_and_cookie_independently(self):
        code, report, err, fixture = self.run_stage(stage='all')
        self.assertEqual(code, 0, err)
        self.assertEqual((report['stage'], report['project'], report['cleanup']), ('all', 'kairos-acc-c', 'complete'))
        self.assertTrue(all(report[mark] for mark in (*self.access.A_MARKS, *MilestoneBTests.marks)))
        for route in (*ROUTES, 'portal_api', 'portal_session'):
            self.assertEqual(report['revocation'][route], {'before': 200, 'after': 401})
        self.assertEqual([step for step in fixture.events if step in MilestoneBTests.actions], list(MilestoneBTests.actions))
        self.assertFalse(fixture.resources)

    def test_all_stops_and_cleans_up_if_the_portal_still_accepts_the_key_or_cookie(self):
        for fault in ({'key_alive': 'portal_api'}, {'session_alive': True}):
            with self.subTest(fault=fault):
                code, report, _, fixture = self.run_stage(stage='all', **fault)
                self.assertEqual((code, report['cleanup']), (1, 'complete'))
                self.assertFalse(report['revoked_everywhere'])
                self.assertFalse(report['limits_isolated'])
                self.assertFalse(fixture.resources)

    def test_all_requires_its_own_project_and_the_stub(self):
        for name in (PROJECT, 'kairos-acc-b', 'knowledge-graphs'):
            self.assert_refused(name, 'all', ('--project-name', 'kairos-acc-c'))
        self.assert_refused('kairos-acc-c', 'all', ('--embed-stub',), with_stub=False)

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


class MilestoneBTests(unittest.TestCase):
    project = 'kairos-acc-b'
    marks = ('secrets_dir_rejected', 'limits_isolated', 'capture_kept_under_429', 'secrets_not_stored')
    actions = ('check_secrets_directory', 'deploy', 'setup_b', 'verify_request_profile', 'verify_key_limits',
               'verify_quota', 'verify_redaction', 'verify_portal_tabs')

    def setUp(self):
        self.access = SimpleNamespace(**runpy.run_path(str(SCRIPT)))
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def runner(self):
        return self.access.AccessRehearsal(SimpleNamespace(project_name=self.project, stage='b', embed_stub=True),
                                          root=self.root, run=Mock(side_effect=AssertionError('Docker was reached')))

    def run_with_actions(self, failure=None):
        runner = self.runner()
        runner.run_command = Mock(return_value=(0, '', ''))
        runner.remaining = Mock(return_value=[])
        runner.select_ports = Mock(return_value=(54321, 54322))
        runner.check_subnet = Mock()
        actions = Mock()
        for name in self.actions:
            setattr(runner, name, getattr(actions, name))
        if failure:
            getattr(actions, failure).side_effect = self.access.RehearsalError('fixture failure')
        cleanup = runner.cleanup
        runner.cleanup = actions.cleanup
        actions.cleanup.side_effect = cleanup
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()), \
                patch.dict(self.access.main.__globals__, {'AccessRehearsal': Mock(return_value=runner)}):
            code = self.access.main(['--project-name', self.project, '--embed-stub', '--stage', 'b'])
        self.assertFalse(runner.private.exists())
        self.assertFalse(runner.work.exists())
        return code, json.loads(out.getvalue()), [call[0] for call in actions.mock_calls]

    def test_stage_b_steps_emit_four_marks_and_retire_the_project(self):
        code, report, actions = self.run_with_actions()
        self.assertEqual((code, report['stage'], report['project'], report['cleanup']), (0, 'b', self.project, 'complete'))
        self.assertEqual(actions, [*self.actions, 'cleanup'])
        self.assertTrue(all(report[mark] is True for mark in self.marks))

    def test_cleanup_runs_on_every_failed_step_and_failed_marks_stay_false(self):
        for index, failure in enumerate(self.actions):
            with self.subTest(failure=failure):
                code, report, actions = self.run_with_actions(failure)
                self.assertEqual((code, report['cleanup']), (1, 'complete'))
                self.assertEqual(actions, [*self.actions[:index + 1], 'cleanup'])
                mark_steps = (0, 4, 5, 6)
                self.assertEqual([report[mark] for mark in self.marks], [step < index for step in mark_steps])

    def test_mismatched_names_and_missing_stub_never_reach_docker(self):
        for stage, project, stub in (('b', PROJECT, True), ('a', self.project, True), ('b', self.project, False),
                                     ('b', 'knowledge-graphs-example', True), ('b', 'knowledge-graphs_example', True)):
            with self.subTest(stage=stage, project=project), self.assertRaises(self.access.RehearsalError):
                self.access.AccessRehearsal(SimpleNamespace(stage=stage, project_name=project, embed_stub=stub),
                                            root=self.root, run=Mock(side_effect=AssertionError('Docker was reached')))

    def test_foreign_names_are_never_removed_even_in_a_label_listing(self):
        runner = self.runner()
        label = 'label=com.docker.compose.project=' + self.project
        owned = 'kairos-deploy-migrate-0123456789'
        runner.run_command = Mock(return_value=(0, '\n'.join((owned, 'knowledge-graphs-api', 'knowledge-graphs_db',
                                                               'ca-routing-api', 'quizzical_lederberg')), ''))
        runner.remove_one_off_containers()
        calls = [call.args[0] for call in runner.run_command.call_args_list]
        self.assertIn(label, calls[0])
        self.assertEqual(calls[1:], [['docker', 'rm', '--force', '--volumes', owned]])

    def test_unsafe_secrets_probe_requires_the_specific_preflight_error(self):
        runner = self.runner()
        runner.api_port, runner.web_port = 54321, 54322
        for result in ((0, '{}', ''), (2, '', 'other failure'), (2, '{"phases": []}', 'secrets_dir_unsafe: invalid')):
            with self.subTest(result=result), self.assertRaisesRegex(self.access.RehearsalError, 'secrets_dir_unsafe'):
                runner.run_command = Mock(return_value=result)
                runner.check_secrets_directory()
        runner.run_command = Mock(return_value=(2, '', 'deployment: error: secrets_dir_unsafe: invalid'))
        runner.check_secrets_directory()
        command = runner.run_command.call_args.args[0]
        self.assertIn('--dry-run', command)
        self.assertEqual(command[command.index('--project-name') + 1], self.project)
        self.assertTrue(Path(command[command.index('--secret-dir') + 1]).is_relative_to(self.root))

    def test_key_isolation_requires_a_real_429_and_an_unaffected_key_health_and_login(self):
        limited = (429, b'{"error":{"code":"rate_limited","retry_after":60}}', {'Retry-After': '60'})
        ok = (200, b'{}', {})
        for bad_index, replacement in ((0, limited), (1, ok), (1, (429, b'{}', {})), (2, limited),
                                       (3, limited), (4, limited), (5, limited), (None, None)):
            with self.subTest(bad_index=bad_index, replacement=replacement):
                runner = self.runner()
                runner.b_key = Mock(side_effect=[{'id': 'first', 'token': 'k1'}, {'id': 'second', 'token': 'k2'}])
                runner.key_limits = Mock()
                runner.web = Mock()
                runner.admin_password = 'synthetic-password'
                runner.api_origin = 'http://127.0.0.1:54321'
                runner.web_origin = 'http://127.0.0.1:54322'
                runner.portal_factory = Mock(return_value=runner.web)
                responses = [ok, limited, ok, ok, ok, ok]
                if bad_index is not None:
                    responses[bad_index] = replacement
                runner.web.exchange_response.side_effect = responses
                if bad_index is None:
                    runner.verify_key_limits()
                    self.assertEqual(runner.web.exchange_response.call_count, 6)
                    self.assertEqual([c.kwargs.get('bearer') for c in runner.web.exchange_response.call_args_list[:3]], ['k1', 'k1', 'k2'])
                else:
                    with self.assertRaises(self.access.RehearsalError):
                        runner.verify_key_limits()

    def test_profile_requires_all_four_workloads_and_zero_real_429s(self):
        profile = {name: {'routes': {'GET /v1/projects 200': 1}} for name in ('hooks', 'reindex', 'memory_probe', 'publication')}
        for missing in profile:
            with self.subTest(missing=missing), self.assertRaisesRegex(self.access.RehearsalError, 'profile'):
                self.access.require_clean_profile({k: v for k, v in profile.items() if k != missing})
        for name in profile:
            with self.subTest(limited=name), self.assertRaisesRegex(self.access.RehearsalError, '429'):
                self.access.require_clean_profile({**profile, name: {'routes': {'GET /v1/auth/me 429': 1}}})
        self.access.require_clean_profile(profile)

    def test_profile_checks_the_live_limits_before_measuring(self):
        runner = self.runner()
        limits = self.access.B_LIMITS
        runner.compose_run = Mock(side_effect=[json.dumps(limits | {'streams_max': 0}), json.dumps(limits)])
        module = Mock(RehearsalError=type('ProfileError', (Exception,), {}))
        module.measure_deployed.return_value = {}
        with patch.object(self.access.ops, 'load', return_value=module):
            with self.assertRaisesRegex(self.access.RehearsalError, 'phase 10'):
                runner.verify_request_profile()
            module.measure_deployed.assert_not_called()
            module.measure_deployed.side_effect = lambda active: active.report.update(scenarios={
                name: {'routes': {'POST /v1/events 202': 1}} for name in ('hooks', 'reindex', 'memory_probe', 'publication')})
            for failure, message in ((dict(side_effect=module.RehearsalError('no fixture')), 'T-35 profile: no fixture'),
                                     (dict(side_effect=None, return_value={'reindex': 'x', 'hooks': 'y'}), 'failed: hooks, reindex')):
                runner.compose_run.side_effect = [json.dumps(limits)]
                with patch.object(module, 'measure_deployed', **failure), \
                        self.assertRaisesRegex(self.access.RehearsalError, message):
                    runner.verify_request_profile()
            runner.compose_run.side_effect = [json.dumps(limits)]
            runner.verify_request_profile()
        module.measure_deployed.assert_called_once_with(runner)
        self.assertEqual(runner.report['phase_10_limits'], limits)

    def test_profile_reuses_the_combined_deployment(self):
        profile = self.access.ops.load('kairos_stage_all_profile_test', 'measure-request-profile.py')
        args = SimpleNamespace(stage='all', project_name='kairos-acc-c', embed_stub=True)
        runner = self.access.AccessRehearsal(args, root=self.root, portal=Mock())
        runner.work, runner.web_origin, runner.web_port = self.root / 'work', 'http://127.0.0.1:54322', 54322
        with patch.object(profile.Profile, 'measure_scenarios', autospec=True, return_value={}) as measure:
            self.assertEqual(profile.measure_deployed(runner), {})
        active = measure.call_args.args[0]
        self.assertEqual((active.stage, active.project, active.private), ('all', 'kairos-acc-c', runner.private))
        self.assertIs(active.report, runner.report)

    def test_profile_reuses_the_stage_b_deployment_and_fails_on_any_scenario_failure(self):
        profile = self.access.ops.load('kairos_stage_b_profile_test', 'measure-request-profile.py')
        runner = self.runner()
        runner.work, runner.web_origin, runner.web_port = self.root / 'work', 'http://127.0.0.1:54322', 54322
        runner.portal_factory = Mock()
        seen = []

        def scenarios(active):
            seen.append((active.project, active.work, active.web_origin, active.report is runner.report,
                         active.steps is runner.steps, active.run_command is runner.run_command))
            return failures

        for failures in ({'hooks': 'fixture failure'}, {}):
            with self.subTest(failures=failures), patch.object(profile.Profile, 'measure_scenarios', scenarios):
                self.assertEqual(profile.measure_deployed(runner), failures)
        self.assertEqual(seen, [(self.project, runner.work, runner.web_origin, True, True, True)] * 2)
        runner.portal_factory.assert_called_with(runner.web_origin)

    def test_tree_client_failures_never_echo_its_output(self):
        runner = self.runner()
        runner.work, runner.web_origin = self.root, 'http://127.0.0.1:54322'
        canary = 'synthetic-canary-' + os.urandom(8).hex()
        failures = (subprocess.TimeoutExpired('node', 60), OSError('no node'),
                    SimpleNamespace(returncode=1, stdout=canary, stderr=''),
                    SimpleNamespace(returncode=0, stdout='{}', stderr=canary))
        for outcome in failures:
            effect = {'side_effect': outcome} if isinstance(outcome, BaseException) else {'return_value': outcome}
            with self.subTest(outcome=type(outcome).__name__), patch.object(subprocess, 'run', **effect), \
                    self.assertRaisesRegex(self.access.RehearsalError, 'tree client') as raised:
                runner.capture_client('privacy-deliver', {'token': 'synthetic'})
            self.assertNotIn(canary, str(raised.exception))
        with patch.object(subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout=canary, stderr='')), \
                self.assertRaisesRegex(self.access.RehearsalError, 'leaked in client') as raised:
            runner.capture_client('privacy-deliver', {'token': 'synthetic'}, needles=[canary])
        self.assertNotIn(canary, str(raised.exception))

    def test_quota_requires_written_pending_row_and_matching_delivery_after_release(self):
        event_id = '00000000-0000-4000-8000-000000000001'
        held = dict(event_id=event_id, phase='unknown', code='quota_exceeded', limited=6, attempts=0, failures=0,
                    wait_ms=60000, deferred=True)
        delivered = dict(event_id=event_id, phase='accepted', attempts=1, status='accepted')
        for changed_hold, changed_delivery, count in (({'code': 'rate_limited'}, {}, '1'), ({'attempts': 1}, {}, '1'), ({'limited': 5}, {}, '1'),
                ({'failures': 1}, {}, '1'), ({'phase': 'failed'}, {}, '1'), ({'wait_ms': 0}, {}, '1'),
                ({'deferred': False}, {}, '1'), ({}, {'event_id': 'other'}, '1'), ({}, {'status': 'duplicate'}, '1'),
                ({}, {'phase': 'unknown'}, '1'), ({}, {}, '0'), ({}, {}, '1')):
            with self.subTest(hold=changed_hold, delivery=changed_delivery, count=count):
                runner = self.runner()
                runner.b_key = Mock(return_value={'id': 'quota-key', 'token': 'synthetic'})
                runner.key_limits, runner.web = Mock(), Mock()
                runner.web.exchange_response.side_effect = [(202, b'{}', {}),
                    (429, b'{"error":{"code":"quota_exceeded","retry_after":60}}', {'Retry-After': '60'})]
                runner.capture_client = Mock(side_effect=[held | changed_hold, delivered | changed_delivery])
                runner.psql = Mock(side_effect=['0', count])
                if changed_hold or changed_delivery or count != '1':
                    with self.assertRaises(self.access.RehearsalError):
                        runner.verify_quota()
                else:
                    runner.verify_quota()
                    self.assertEqual([entry.args[1:] for entry in runner.key_limits.call_args_list], [('--write-quota-per-day', '1'), ('--clear',)])
                    self.assertEqual([entry.args[0] for entry in runner.capture_client.call_args_list], ['quota-hold', 'quota-deliver'])
                    self.assertEqual(runner.capture_client.call_args_list[0].kwargs, {'limited': 6})

    def test_every_secret_is_checked_in_each_output(self):
        runner = self.runner()
        cases = self.access.redaction_cases()
        self.assertEqual(len(cases), 7)
        for output in ('client', 'queue', 'server', 'database', 'logs'):
            for name, (_, needles) in cases.items():
                with self.subTest(output=output, case=name), self.assertRaisesRegex(self.access.RehearsalError, output) as error:
                    runner.require_redacted(cases, {output: needles[-1]})
                self.assertNotIn(needles[-1], str(error.exception))
        runner.require_redacted(cases, {'client': '[REDACTED]', 'database': 'public fixture'})

    def test_redaction_requires_persisted_evidence_for_both_paths_and_clean_container_logs(self):
        for fault in ('missing_row', 'misbound_rows', 'queue_leak', 'client_missing', 'bad_receipt', 'database_leak', 'logs_leak', None):
            with self.subTest(fault=fault):
                runner = self.runner()
                runner.work = self.root / str(fault)
                outbox = runner.work / 'privacy' / 'outbox'
                outbox.mkdir(parents=True)
                runner.web, runner.b_key = Mock(), Mock(return_value={'token': 'synthetic'})
                cases = {f'case-{i}': (f'secret body {i}', (f'body {i}',)) for i in range(7)}
                ids = [f'00000000-0000-4000-8000-{i:012d}' for i in range(7)]
                stored = {}

                def capture(mode, key, **data):
                    if mode == 'privacy-hold':
                        for event_id, capture_text in zip(ids, data['captures']):
                            stored[event_id] = {'payload': {'content': capture_text.split(' ', 1)[0] + ' [REDACTED]'}}
                        queue = json.dumps(stored)
                        (outbox / 'queued.json').write_text(queue + ('body 2' if fault == 'queue_leak' else ''), encoding='utf-8')
                    return {'event_ids': ids[:-1] if fault == 'client_missing' and mode == 'privacy-deliver' else ids}

                def accept(path, event, bearer):
                    event_id = event['event_id']
                    if fault != 'missing_row' or len(stored) != 7:
                        stored[event_id] = {'payload': {'content': event['payload']['content'].split(' ', 1)[0] + ' [REDACTED]'}}
                    return 202, json.dumps({'event_id': event_id, 'redacted': fault != 'bad_receipt'}).encode(), {}

                def database(_):
                    if fault == 'misbound_rows':
                        stored[ids[0]], stored[ids[1]] = stored[ids[1]], stored[ids[0]]
                    return json.dumps(stored)

                runner.capture_client = Mock(side_effect=capture)
                runner.web.exchange_response.side_effect = accept
                runner.psql = Mock(side_effect=database)
                runner.compose_run = Mock(side_effect=['database body 3' if fault == 'database_leak' else 'isolated dump',
                                                       'logs body 4' if fault == 'logs_leak' else 'isolated logs'])
                with patch.dict(runner.verify_redaction.__globals__, {'redaction_cases': lambda: cases}):
                    if fault is None:
                        runner.verify_redaction()
                        self.assertEqual(runner.report['redaction'], dict(cases=7, client_captures=7, raw_captures=7))
                    else:
                        with self.assertRaises(self.access.RehearsalError):
                            runner.verify_redaction()

    def test_portal_holds_streams_from_one_session_and_measures_reload_responses(self):
        for fault in ('wrong_stream_reason', 'too_many_open', None):
            with self.subTest(fault=fault):
                runner = self.runner()
                runner.web = Mock()
                opened = []
                active = set()

                @contextmanager
                def stream(path):
                    index = len(opened)
                    opened.append(path)
                    if index < 4 or fault == 'too_many_open':
                        active.add(index)
                        try:
                            yield SimpleNamespace(code=200, headers={'Content-Type': 'text/event-stream; charset=utf-8'})
                        finally:
                            active.remove(index)
                    else:
                        self.assertEqual(len(active), 4)
                        code = 'rate_limited' if fault == 'wrong_stream_reason' else 'too_many_streams'
                        body = BytesIO(json.dumps({'error': {'code': code, 'retry_after': 5}}).encode())
                        yield SimpleNamespace(code=429, headers={'Retry-After': '5'}, read=body.read)

                def reload(path):
                    self.assertEqual(len(active), 4)
                    if path.endswith('/auth/me'):
                        return 429, b'{"error":{"code":"rate_limited","retry_after":5}}', {'Retry-After': '5'}
                    return 200, b'{}', {}

                runner.web.open_response.side_effect = stream
                runner.web.exchange_response.side_effect = reload
                if fault:
                    with self.assertRaises(self.access.RehearsalError):
                        runner.verify_portal_tabs()
                else:
                    runner.verify_portal_tabs()
                    self.assertEqual(runner.report['portal_tabs'], {'tabs': 16, 'streams': {'open': 4, 'too_many_streams': 2},
                                     '160/60': {'http_200': 80, 'http_429': 0}, '12/12': {'http_200': 0, 'http_429': 16}})
                self.assertFalse(active)

    def test_portal_counts_both_buckets_separately_and_rejects_bad_tab_responses(self):
        runner = self.runner()
        ok = (200, b'{}', {})
        rate = (429, b'{"error":{"code":"rate_limited","retry_after":5}}', {'Retry-After': '5'})
        self.assertEqual(runner.tab_result('160/60', rate), 'rate_limited')
        self.assertEqual(runner.tab_result('12/12', rate), 'rate_limited')
        self.assertEqual(runner.tab_result('160/60', ok), 'ok')
        for response in ((401, b'{}', {}), (429, b'{}', {}), (429, rate[1], {})):
            with self.subTest(response=response), self.assertRaises(self.access.RehearsalError):
                runner.tab_result('12/12', response)

    @unittest.skipUnless(shutil.which('node'), 'Node.js for the tree dispatcher and outbox')
    def test_tree_capture_driver_reopens_and_delivers_with_fake_mcp(self):
        # Replace fetch before importing the tree's MCP client. The fixture never opens a socket.
        shim = self.root / 'fake-mcp.mjs'
        shim.write_text('''
import fs from 'node:fs';
const receipts = new Map();
globalThis.fetch = async (url, options) => {
  if (url !== 'http://127.0.0.1:55321/mcp/') throw new Error('unexpected URL');
  const { id, method, params } = JSON.parse(options.body);
  if (id === undefined) return new Response(null, {status: 202});
  const args = params?.arguments;
  let result;
  if (method === 'initialize') result = {protocolVersion: '2025-03-26'};
  else if (params.name === 'capture_policy') result = {structuredContent: {
    capture_allowed: true, capture_mode: 'summary', project_id: 'access-rehearsal',
  }};
  else if (params.name === 'event_status') {
    const receipt = receipts.get(args.event_id);
    result = {structuredContent: receipt ? {found: true, receipt, jobs: [], complete: true} : {
      found: false, project_id: args.project_id, event_id: args.event_id,
    }};
  } else if (params.name === 'remember') {
    fs.appendFileSync(process.env.ACCESS_CAPTURE_TEST_LOG, process.env.ACCESS_CAPTURE_TEST_MODE + '\\n');
    if (process.env.ACCESS_CAPTURE_TEST_MODE === 'quota-hold') {
      result = {isError: true, content: [{type: 'text',
        text: 'Error executing tool remember: Daily write quota exceeded [code=quota_exceeded retry_after=60]'}]};
    } else {
      const { event_id, item_id, capture } = args.event;
      const receipt = {event_id, item_id, version: 1, status: 'accepted', jobs: [], capture_hash: capture.fingerprint};
      receipts.set(event_id, receipt);
      result = {structuredContent: receipt};
    }
  } else throw new Error('unexpected MCP call');
  return Response.json({jsonrpc: '2.0', id, result});
};
''', encoding='utf-8')
        work = self.root / 'kairos-access-fixture'
        cases = self.access.redaction_cases()
        captures = [f'public-case-{i} {value}' for i, (value, _) in enumerate(cases.values())]
        driver = ROOT / 'scripts/rehearse-access-capture.mjs'
        remembered = self.root / 'remembered.log'
        for scenario in ('quota', 'privacy'):
            folder = work / scenario
            folder.mkdir(parents=True)
            key = folder / 'client.key'
            key.write_text('synthetic-fixture-key-material', encoding='utf-8')
            key.chmod(0o600)
            observations = []
            for action in ('hold', 'deliver'):
                mode = f'{scenario}-{action}'
                result = subprocess.run(['node', '--import', shim.as_uri(), str(driver)],
                                        input=json.dumps(dict(mode=mode, root=str(folder), url='http://127.0.0.1:55321',
                                                              project='access-rehearsal', captures=captures, limited=6)),
                                        env=dict(os.environ, ACCESS_CAPTURE_TEST_MODE=mode, ACCESS_CAPTURE_TEST_LOG=str(remembered)),
                                        capture_output=True, encoding='utf-8', timeout=20)
                self.assertEqual(result.returncode, 0, mode)
                observations.append(json.loads(result.stdout))
                if mode == 'privacy-hold':
                    disk = '\n'.join(p.read_text(encoding='utf-8') for p in (folder / 'outbox' / 'sources').glob('*.json'))
                    self.assertTrue(all(f'public-case-{i}' in disk for i in range(7)))
                    self.assertTrue(all(value not in disk for _, needles in cases.values() for value in needles))
            held, delivered = observations
            if scenario == 'quota':
                self.assertTrue(held['deferred'])
                self.assertEqual((held['limited'], held['attempts'], held['failures'], held['wait_ms']), (6, 0, 0, 60000))
                self.assertEqual(remembered.read_text(encoding='utf-8').count('quota-hold'), 6)
                self.assertEqual(delivered, dict(event_id=held['event_id'], phase='accepted', attempts=1, status='accepted'))
            else:
                self.assertEqual(len(set(held['event_ids'])), 7)
                self.assertEqual(delivered, held)


if __name__ == '__main__':
    unittest.main()
