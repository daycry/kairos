"""T-31 acceptance checks with Docker and the portal replaced by doubles."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import BytesIO, StringIO
import os
import json
from pathlib import Path
import runpy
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
    def __init__(self, **faults):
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
            assert command[command.index('--project-name') + 1] == PROJECT, command
            self.events.append('deploy')
            self.resources.update({
                'ps': PROJECT + '-memory-api-1',
                'volume': PROJECT + '_memory-postgres-data',
                'network': PROJECT + '_portal-api',
                'image': f'rehearsal-{PROJECT}-api:latest',
            })
            if interruption := self.faults.get('interrupt'):
                if interruption == 'SIGTERM':
                    signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
                raise interruption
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
            fixture.stream_error = self.access.RehearsalError
            with patch.object(rehearsal, 'select_ports', return_value=(28792, 25175)), \
                    patch.object(rehearsal, 'wait_for_expiry', side_effect=fixture.wait_for_expiry), \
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
