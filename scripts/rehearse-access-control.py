#!/usr/bin/env python3
"""Rehearse access-control milestones with a disposable Compose deployment and embedding stub."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager, suppress
from datetime import datetime, timedelta, timezone
import hashlib
from http.client import HTTPConnection
from ipaddress import ip_network
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request
from uuid import UUID, uuid4


ROOT = Path(__file__).resolve().parents[1]
PROJECT = 'kairos-acc-a'
STAGE_PROJECTS = {'a': PROJECT, 'b': 'kairos-acc-b', 'all': 'kairos-acc-c'}
DATA_PROJECT, TEST_USER = 'access-rehearsal', 'access-rehearsal'
IP_A, IP_B = '198.51.100.31', '203.0.113.31'  # TEST-NET-2 and TEST-NET-3
LOGIN = '/v1/auth/login'
STREAM_CLOSE_SECONDS = 5.0  # one 2 s server poll plus a 3 s margin, well below its normal 25 s reconnect
DEPLOYMENT_STOP_GRACE = 60
EXPIRY_LEAD_SECONDS = 8.0
MCP_PROJECTS = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                'params': {'name': 'projects', 'arguments': {}}}
A_MARKS = ('revoked_everywhere', 'login_not_blocked_across_clients', 'stream_closed_on_revoke',
           'expired_everywhere', 'disabled_everywhere')
B_MARKS = ('limits_isolated', 'capture_kept_under_429', 'secrets_not_stored', 'secrets_dir_rejected')
B_LIMITS = dict(rate_limit_per_minute=160, rate_limit_burst=60, rate_limit_identity_per_minute=12,
                rate_limit_identity_burst=12, write_quota_per_day=9000, write_quota_batch=32,
                streams_per_credential=4, streams_max=50)
QUOTA_LIMITED_TICKS = 6  # one more than the client's five delivery attempts

spec = importlib.util.spec_from_file_location('kairos_access_ops', ROOT / 'scripts/rehearse-reliable-operations.py')
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)
deployment = ops.load('kairos_access_deploy', 'deploy-memory.py')
RehearsalError = ops.RehearsalError
bootstrap_password = ops.bootstrap_password


class Portal(deployment.Portal):
    """Keep the deployment verifier's cookies and loopback transport, and expose Retry-After."""

    @contextmanager
    def open_response(self, path, value=None, method=None, bearer=None, host=None):
        data = json.dumps(value).encode() if value is not None else None
        headers = dict(self.headers)
        if data is not None:
            headers['Content-Type'] = 'application/json'
        if bearer:
            headers['Authorization'] = 'Bearer ' + bearer
        if host:
            headers['Host'] = host
        request = Request(self.origin + path, data=data, headers=headers, method=method)
        try:
            response = self.client.open(request, timeout=15)
        except HTTPError as error:
            response = error
        except OSError:
            raise RehearsalError(f'Could not reach {path} in the isolated deployment') from None
        with response:
            yield response

    def exchange_response(self, path, value=None, method=None, bearer=None, host=None):
        with self.open_response(path, value, method, bearer, host) as response:
            body = response.read(4_194_305)
            if len(body) > 4_194_304:
                raise RehearsalError(f'Response from {path} exceeded the rehearsal limit')
            return response.code, body, response.headers

    def exchange(self, path, value=None, method=None, bearer=None, host=None):
        status, body, _ = self.exchange_response(path, value, method, bearer, host)
        return status, body

    @contextmanager
    def activity(self, token, project=DATA_PROJECT):
        origin = urlsplit(self.origin)
        connection = HTTPConnection(origin.hostname, origin.port, timeout=STREAM_CLOSE_SECONDS)
        try:
            connection.connect()
            transport = connection.sock
            connection.request('GET', f'/v1/activity?project_id={project}', headers={**self.headers, 'Authorization': 'Bearer ' + token,
                                                         'Accept': 'text/event-stream'})
            with connection.getresponse() as response:
                expect('Opening activity stream', response.status, 200)
                if response.headers.get_content_type() != 'text/event-stream':
                    raise RehearsalError('Expected an activity event stream')
                stream = ActivityStream(response, transport)
                connected = stream.frame(time.monotonic() + STREAM_CLOSE_SECONDS)
                if connected != b': connected':
                    raise RehearsalError('Activity stream did not send its connected event')
                yield stream
        except OSError:
            raise RehearsalError('Activity stream could not be opened or closed within its deadline') from None
        finally:
            connection.close()


class ActivityStream:
    def __init__(self, response, transport):
        self.response, self.transport = response, transport

    def frame(self, deadline):
        data = bytearray()
        while len(data) <= 8192:
            left = deadline - time.monotonic()
            if left <= 0:
                raise RehearsalError('Activity stream did not close within its deadline')
            self.transport.settimeout(left)
            byte = self.response.read(1)
            if not byte:
                if data:
                    raise RehearsalError('Activity stream ended with an incomplete frame')
                return None
            data.extend(byte)
            if data.endswith(b'\n\n'):
                return bytes(data[:-2])
        raise RehearsalError('Activity frame exceeded the rehearsal limit')

    def require_unauthorized_close(self, started):
        deadline = started + STREAM_CLOSE_SECONDS
        while (frame := self.frame(deadline)) is not None:
            if frame.startswith(b'event: end'):
                break
            if frame.startswith(b'event: error\ndata: '):
                try:
                    code = json.loads(frame.partition(b'\ndata: ')[2])['error']['code']
                except (KeyError, TypeError, ValueError):
                    code = None
                if code == 'unauthorized' and self.frame(deadline) is None:
                    return {'error': code, 'closed_seconds': round(time.monotonic() - started, 3)}
                break
        raise RehearsalError('Activity stream did not end with unauthorized and EOF')


def expect(label, status, wanted):
    if status != wanted:
        raise RehearsalError(f'{label}: expected HTTP {wanted}, received {status}')


def require_limit(label, response, code):
    status, body, headers = response
    expect(label, status, 429)
    try:
        detail = json.loads(body)['error']
        retry = headers.get('Retry-After', '')
        if (detail['code'] == code and re.fullmatch(r'[1-9][0-9]{0,4}', retry)
                and type(detail['retry_after']) is int and detail['retry_after'] == int(retry)):
            return int(retry)
    except (ValueError, KeyError, TypeError):
        pass
    raise RehearsalError(f'{label}: expected {code} with a matching positive Retry-After')


def require_clean_profile(scenarios):
    for name in ('hooks', 'reindex', 'memory_probe', 'publication'):
        routes = scenarios.get(name, {}).get('routes')
        if not routes or sum(routes.values()) <= 0:
            raise RehearsalError(f'T-35 profile has no access records for {name}')
        if any(route.endswith(' 429') and count for route, count in routes.items()):
            raise RehearsalError(f'T-35 profile recorded HTTP 429 for {name}')


def redaction_cases():
    # Keep every fixture unique and retain its body as a canary for partial leaks.
    prefixes = {'secret-key': 'SECRET_KEY=', 'db-pass': 'DB_PASS=', 'sk-live': 'sk_' + 'live_',
                'glpat': 'gl' + 'pat-', 'hf': 'h' + 'f_', 'curl-short-user': 'curl -u fixture:', 'mp': 'm' + 'p_'}
    cases = {}
    for name, prefix in prefixes.items():
        value = secrets.token_hex(24)
        tail = ' https://example.invalid/' if name == 'curl-short-user' else ''
        cases[name] = (prefix + value + tail, (value,))
    return cases


class AccessRehearsal(ops.OperationsRehearsal):
    def __init__(self, args, root=ROOT, run=None, portal=Portal):
        # Restore and operations initialise a different project and fixture.
        project = STAGE_PROJECTS.get(args.stage)
        if project is None or args.project_name != project:
            raise RehearsalError(f'--project-name must match stage {args.stage} ({project})')
        if not args.embed_stub:
            raise RehearsalError('--embed-stub is required')
        self.root, self.project = Path(root).resolve(), args.project_name
        self.stage = args.stage
        self.private = self.root / '.private' / f'rehearsal-{self.project}'
        self.run_command = run or self.subprocess_run
        self.portal_factory = portal
        self.work = None
        self.steps = []
        self.report = dict(project=self.project, stage=self.stage, steps=self.steps)
        marks = {'a': A_MARKS, 'b': B_MARKS, 'all': A_MARKS + B_MARKS}[self.stage]
        self.report.update(dict.fromkeys(marks, False))
        self.names = []
        self.clock, self.sleep = time.monotonic, time.sleep

    def step(self, name):
        self.steps.append(name)
        print(f'Kairos access rehearsal: {name}', file=sys.stderr, flush=True)

    def compose(self):
        return ['docker', 'compose', '-p', self.project, '--project-directory', str(self.root),
                '--env-file', str(self.private / 'memory-platform.env'),
                '-f', str(self.root / 'docker-compose.yml'), '-f', str(self.private / 'compose.override.yml'),
                '--profile', 'memory', '--profile', 'memory-admin']

    def compose_environment(self):
        clean = {k: v for k, v in os.environ.items() if not k.upper().startswith(('MEMORY_', 'COMPOSE_', 'KAIROS'))}
        return dict(clean, MEMORY_ALLOWED_ORIGINS=f'{self.web_origin},http://localhost:{self.web_port}',
                    OLLAMA_UPSTREAM=f'{deployment.STUB_SERVICE}:{deployment.STUB_PORT}', OLLAMA_ALLOW_CHAT='1')

    def select_ports(self):
        published = self.run(['docker', 'ps', '--format', '{{.Ports}}'])
        forbidden = {int(port) for port in re.findall(r':(\d+)->', published)}
        forbidden.update((deployment.DEFAULT_API_PORT, deployment.DEFAULT_WEB_PORT, 11434))
        with socket.socket() as api, socket.socket() as web:
            for listener in (api, web):
                if os.name == 'nt':
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                listener.bind(('127.0.0.1', 0))
            ports = (api.getsockname()[1], web.getsockname()[1])
        if forbidden.intersection(ports):
            raise RehearsalError('Docker already has one of the selected ports; rerun the preflight')
        return ports

    def check_subnet(self):
        subnet = ip_network(deployment.REHEARSAL_PORTAL_SUBNET)
        network_ids = self.run(['docker', 'network', 'ls', '--quiet']).split()
        if network_ids:
            networks = json.loads(self.run(['docker', 'network', 'inspect', *network_ids]))
            for network in networks:
                for config in (network.get('IPAM') or {}).get('Config') or ():
                    if config.get('Subnet') and subnet.overlaps(ip_network(config['Subnet'])):
                        raise RehearsalError(f'Portal subnet {subnet} overlaps Docker network {network["Name"]}')
        self.report['portal_subnet'] = str(subnet)

    def image_references(self):
        repositories = {f'rehearsal-{self.project}-{name}' for name in ops.restore_module.IMAGES}
        listed = self.run(['docker', 'image', 'ls', '--format', '{{.Repository}}:{{.Tag}}'])
        return sorted({ref for ref in listed.split() if ref.partition(':')[0] in repositories})

    def remaining(self):
        label = 'label=com.docker.compose.project=' + self.project
        found = []
        for command, field in ((['ps', '-a'], '{{.Names}}'), (['volume', 'ls'], '{{.Name}}'),
                               (['network', 'ls'], '{{.Name}}')):
            listing = ['docker', *command, '--format', field]
            found.extend(self.run(listing + ['--filter', label]).split())
            found.extend(name for name in self.run(listing).split()
                         if name == self.project or name.startswith((self.project + '-', self.project + '_')))
        return sorted(set(found).union(self.image_references()))

    def deploy_command(self, mode, secret_dir):
        return [sys.executable, str(self.root / 'scripts/deploy-memory.py'), mode, '--fresh',
                '--project-name', self.project, '--secret-dir', str(secret_dir),
                '--api-port', str(self.api_port), '--web-port', str(self.web_port),
                '--embed-stub', '--no-verify-backup']

    def deploy(self):
        self.run(self.deploy_command('--apply', self.work / 'secrets'), timeout=ops.restore_module.DEPLOY_TIMEOUT)

    def run(self, command, timeout=ops.restore_module.STEP_TIMEOUT, environment=None, check=True):
        if getattr(self, 'stage', None) not in ('b', 'all'):
            return super().run(command, timeout, environment, check)
        # A failing command may contain a canary in its output. Keep the report safe even on regressions.
        code, out, _ = self.run_command(command, timeout=timeout, environment=environment)
        self.last_code = code
        if check and code:
            raise RehearsalError(f'{self.steps[-1] if self.steps else "preflight"}: an isolated command exited {code}')
        return out

    def subprocess_run(self, command, timeout=ops.restore_module.STEP_TIMEOUT, environment=None):
        if command[0] != sys.executable or Path(command[1]).name != 'deploy-memory.py':
            return super().subprocess_run(command, timeout, environment)
        windows = os.name == 'nt'
        group = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if windows else {'start_new_session': True}
        try:
            with subprocess.Popen(command, cwd=self.root, env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding='utf-8', errors='replace', **group) as process:
                try:
                    out, err = process.communicate(timeout=timeout)
                except BaseException:
                    with deployment.ignoring_signals():
                        self.stop_deployment_group(process, windows)
                    raise
                return process.returncode, out, err
        except (OSError, subprocess.TimeoutExpired):
            raise RehearsalError('The deployment subprocess could not run or timed out') from None

    @staticmethod
    def stop_deployment_group(process, windows):
        try:
            if windows:
                # Console processes on Windows have no graceful stop (`taskkill /T` without `/F` cannot end them):
                # terminate the tree at once; the containers they leave are removed by the cleanup by exact label.
                with suppress(OSError, subprocess.TimeoutExpired):
                    subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True, timeout=15)
                return
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)
            deadline = time.monotonic() + DEPLOYMENT_STOP_GRACE
            try:
                process.communicate(timeout=DEPLOYMENT_STOP_GRACE)
                # An orphan can close both pipes before exiting. Give it the rest of the grace period.
                while time.monotonic() < deadline:
                    try:
                        os.killpg(process.pid, 0)
                    except ProcessLookupError:
                        return
                    time.sleep(min(0.1, max(0, deadline - time.monotonic())))
            except subprocess.TimeoutExpired:
                pass
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=15)

    def user_login(self, client, password, ip=None, *, username=TEST_USER):
        if ip is not None:
            client.headers['X-Forwarded-For'] = ip
        status, body, headers = client.exchange_response(LOGIN, {'username': username, 'password': password})
        if status == 200:
            client.headers['X-CSRF-Token'] = json.loads(body)['csrf_token']
        return status, headers

    def revoke_access(self, password):
        admin = self.portal_factory(self.web_origin)
        admin.login(bootstrap_password(self.work / 'secrets' / 'bootstrap_password'))
        admin.request('/v1/projects', {'id': DATA_PROJECT, 'title': 'Access rehearsal'})
        owner_id, owner = self.key_owner(admin, TEST_USER, password)
        key = self.issue_key(owner)
        api, web = self.portal_factory(self.api_origin), self.portal_factory(self.web_origin)
        # MCP's transport allows the deployed web Origin, even when called on the API port.
        api.headers['Origin'] = self.web_origin
        routes = (('v1', api, '/v1/projects', None),
                  ('internal_mcp', api, '/mcp/', MCP_PROJECTS),
                  ('web_mcp', web, '/mcp/', MCP_PROJECTS))
        if self.stage == 'all':
            # The web proxy also accepts the key on the portal's API path. Its owner's
            # browser session has an independent lifetime, checked separately below.
            routes += (('portal_api', web, '/memory-api/v1/projects', None),)
        measurements = self.report['revocation'] = {}
        self.check_key_retirement(routes, key, measurements,
                                  lambda: admin.request(f'/v1/keys/{key["id"]}', method='DELETE'))
        self.report['stream_closed_on_revoke'] = True
        self.check_portal_retirement(owner, measurements,
                                     lambda: admin.request(f'/v1/users/{owner_id}/sessions/revoke', {}))
        self.report['revoked_everywhere'] = True

        # A future expiry gives time to verify the credential and connect the stream while it is live.
        _, expiry_owner = self.key_owner(admin, TEST_USER + '-expiry', password)
        expiry = datetime.now(timezone.utc) + timedelta(seconds=EXPIRY_LEAD_SECONDS)
        expiring = self.issue_key(expiry_owner, expires_at=expiry.isoformat())
        self.check_key_retirement(routes, expiring, self.report.setdefault('expiry', {}),
                                  lambda: self.wait_for_expiry(expiry))
        self.report['expired_everywhere'] = True

        disabled_id, disabled_owner = self.key_owner(admin, TEST_USER + '-disabled', password)
        disabled_key = self.issue_key(disabled_owner)
        disabled = self.report['disablement'] = {}
        self.check_portal_before(disabled_owner, disabled)
        self.check_key_retirement(routes, disabled_key, disabled,
                                  lambda: admin.request(f'/v1/users/{disabled_id}', {'disabled': True}, method='PATCH'))
        self.check_portal_after(disabled_owner, disabled)
        self.report['disabled_everywhere'] = True

    def key_owner(self, admin, username, password):
        owner_id = admin.request('/v1/users', {'username': username, 'password': password,
                                             'project_ids': [DATA_PROJECT], 'scopes': ['read', 'admin']})['id']
        owner = self.portal_factory(self.web_origin)
        status, _ = self.user_login(owner, password, username=username)
        expect('Key owner login', status, 200)
        return owner_id, owner

    @staticmethod
    def issue_key(owner, **expiry):
        return owner.request('/v1/keys', {'name': 'access-rehearsal', 'project_ids': [DATA_PROJECT], 'scopes': ['read'], **expiry})

    @staticmethod
    def wait_for_expiry(expiry):
        remaining = (expiry - datetime.now(timezone.utc)).total_seconds()
        if not 0 < remaining <= EXPIRY_LEAD_SECONDS:
            raise RehearsalError('The expiring credential did not start its stream before expiry')
        time.sleep(remaining)

    def check_key_retirement(self, routes, key, measurements, retire):
        for name, client, path, payload in routes:
            status, body, _ = client.exchange_response(path, payload, bearer=key['token'])
            measurements[name] = {'before': status}
            expect(f'Live key on {name}', status, 200)
            try:
                value = json.loads(body)
                if payload is not None:
                    result = value['result']
                    if value.get('error') or value.get('id') != payload['id'] or result.get('isError'):
                        raise ValueError
                    value = json.loads(result['content'][0]['text'])
                if DATA_PROJECT not in {project['id'] for project in value['projects']}:
                    raise ValueError
            except (KeyError, IndexError, TypeError, ValueError):
                raise RehearsalError(f'Live key on {name}: missing project in the response') from None

        with routes[0][1].activity(key['token']) as stream:
            retire()
            measurements['activity'] = stream.require_unauthorized_close(time.monotonic())
        for name, client, path, payload in routes:
            status, _, _ = client.exchange_response(path, payload, bearer=key['token'])
            measurements[name]['after'] = status
            expect(f'Retired key on {name}', status, 401)

    def check_portal_retirement(self, owner, measurements, retire):
        self.check_portal_before(owner, measurements)
        retire()
        self.check_portal_after(owner, measurements)

    @staticmethod
    def check_portal_before(owner, measurements):
        status, _, _ = owner.exchange_response('/v1/auth/me')
        measurements['portal_session'] = {'before': status}
        expect('Live session in the portal', status, 200)

    @staticmethod
    def check_portal_after(owner, measurements):
        # This client retains the original cookie, independent of the administrator.
        status, _, _ = owner.exchange_response('/v1/auth/me')
        measurements['portal_session']['after'] = status
        expect('Closed session in the portal', status, 401)

    def verify_login(self, password):
        client_a = self.portal_factory(self.web_origin)
        client_b = self.portal_factory(self.web_origin)
        login = self.report['login'] = {'client_a_failures': []}
        wrong_password = 'wrong-' + password
        for attempt in range(1, 11):
            status, _ = self.user_login(client_a, wrong_password, IP_A)
            login['client_a_failures'].append(status)
            expect(f'Login attempt {attempt} from client A', status, 401)
        status, headers = self.user_login(client_a, wrong_password, IP_A)
        login['client_a_attempt_11'] = status
        expect('Login attempt 11 from client A', status, 429)
        retry = headers.get('Retry-After', '')
        if not re.fullmatch(r'[0-9]{1,10}', retry) or int(retry) < 1:
            raise RehearsalError('The 429 for client A lacked a positive Retry-After in seconds')
        login['retry_after_seconds'] = int(retry)

        status, _ = self.user_login(client_b, password, IP_B)
        login['client_b'] = status
        expect('Login from client B', status, 200)
        # Failed logins are retained by IP; successful logins leave a session instead.
        # Match auth.login_name_digest for the short, fixed fixture name.
        account = 'h1:' + hashlib.sha256(TEST_USER.encode()).hexdigest()
        failed = self.psql("SELECT client_ip, count(*) FROM memory.login_attempts "
                           f"WHERE username='{account}' GROUP BY client_ip").splitlines()
        if failed != [f'{IP_A}|10']:
            raise RehearsalError('client IP for A: expected ten failures on the forwarded address')
        login['client_a_recorded_ip'] = IP_A
        current = [row['client_ip'] for row in client_b.request('/v1/auth/sessions')['items'] if row['current']]
        if current != [IP_B]:
            raise RehearsalError('client IP for B: the current session did not record the forwarded address')
        login['client_b_recorded_ip'] = current[0]
        self.report['login_not_blocked_across_clients'] = True

    def check_secrets_directory(self):
        command = self.deploy_command('--dry-run', self.private / 'unsafe-secrets')
        code, out, err = self.run_command(command, timeout=30)
        if code != 2 or out.strip() or not re.search(r'error: secrets_dir_unsafe:', err):
            raise RehearsalError('The deployment did not reject the in-repository path with secrets_dir_unsafe')

    def setup_b(self):
        if not shutil.which('node'):
            raise RehearsalError('Node.js is required for the tree client')
        self.admin_password = bootstrap_password(self.work / 'secrets' / 'bootstrap_password')
        self.web = self.portal_factory(self.web_origin)
        self.web.login(self.admin_password)
        if self.stage == 'b':  # In the combined run revoke_access already created this project.
            self.web.request('/v1/projects', {'id': DATA_PROJECT, 'title': 'Milestone B rehearsal'})
        self.web.request(f'/v1/projects/{DATA_PROJECT}/policy', {'capture_mode': 'summary', 'temporal_projection': False}, method='PUT')

    def verify_request_profile(self):
        command = ('from memory_platform.config import Settings; import json; '
                   's = Settings.from_env(); print(json.dumps({k: getattr(s, k) for k in ' + repr(tuple(B_LIMITS)) + '}))')
        effective = self.json(self.compose_run('exec', '-T', 'memory-api', 'python', '-c', command))
        if effective != B_LIMITS:
            raise RehearsalError('T-35 profile requires the eight phase 10 limits at their defaults')
        self.report['phase_10_limits'] = effective
        profile = ops.load('kairos_stage_b_profile', 'measure-request-profile.py')
        try:
            failures = profile.measure_deployed(self)
        except profile.RehearsalError as error:
            # The profile module loads its own copy of this script, and so its own error class.
            raise RehearsalError(f'T-35 profile: {error}') from None
        if failures:
            raise RehearsalError('T-35 profile scenarios failed: ' + ', '.join(sorted(failures)))
        require_clean_profile(self.report['scenarios'])

    def b_key(self, name, *scopes):
        return self.web.request('/v1/keys', {'name': name, 'project_ids': [DATA_PROJECT], 'scopes': list(scopes)})

    def key_limits(self, key, *arguments):
        output = self.compose_run('run', '--rm', '--no-deps', '-T', '--name', self.container('key-limits'),
                                  'memory-admin', 'set-key-limits', '--key-id', key['id'], *arguments)
        result = self.json(output.strip().splitlines()[-1] if output.strip() else '')
        wanted = 'key_limits_cleared' if arguments == ('--clear',) else 'key_limits_set'
        if result.get('status') != wanted or result.get('key_id') != key['id']:
            raise RehearsalError('The isolated operator did not confirm the requested key limit change')

    def verify_key_limits(self):
        k1, k2 = (self.b_key(name, 'read') for name in ('K1', 'K2'))
        self.key_limits(k1, '--rate-per-minute', '1', '--rate-burst', '1')
        read = '/v1/projects'
        expect('K1 before its burst is spent', self.web.exchange_response(read, bearer=k1['token'])[0], 200)
        started = self.clock()
        retry = require_limit('K1 after its burst is spent', self.web.exchange_response(read, bearer=k1['token']), 'rate_limited')
        expect('K2 while K1 is limited', self.web.exchange_response(read, bearer=k2['token'])[0], 200)
        if self.clock() - started >= retry:
            raise RehearsalError('K2 did not answer inside the K1 retry window')
        api = self.portal_factory(self.api_origin)
        for path in ('/health/live', '/health/ready'):
            expect(path, api.exchange_response(path)[0], 200)
        login = self.portal_factory(self.web_origin)
        expect('Portal login while K1 is limited', login.exchange_response(LOGIN, {'username': 'admin', 'password': self.admin_password})[0], 200)
        self.report['key_limits'] = {'k1': 429, 'k2': 200, 'retry_after': retry}

    @staticmethod
    def raw_event(content):
        return {'event_id': str(uuid4()), 'item_id': str(uuid4()), 'project_id': DATA_PROJECT,
                'session_id': 'milestone-b', 'agent_id': 'rehearsal', 'event_type': 'note', 'version': 1,
                'occurred_at': datetime.now(timezone.utc).isoformat(), 'generate': False,
                'payload': {'title': 'Synthetic rehearsal note', 'content': content, 'source': {'uri': 'fixture://milestone-b'}}}

    def capture_client(self, mode, key, **data):
        folder = self.work / ('quota' if mode.startswith('quota-') else 'privacy')
        folder.mkdir(exist_ok=True)
        key_file = folder / 'client.key'
        if mode.endswith('-hold'):
            with os.fdopen(os.open(key_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w', encoding='utf-8') as stream:
                stream.write(key['token'] + '\n')
        try:
            child = subprocess.run(['node', str(self.root / 'scripts/rehearse-access-capture.mjs')], cwd=self.root,
                                   input=json.dumps(dict(mode=mode, root=str(folder), url=self.web_origin, project=DATA_PROJECT, **data)),
                                   capture_output=True, encoding='utf-8', timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            raise RehearsalError(f'The tree client could not run or timed out during {mode}') from None
        if child.returncode or child.stderr:
            raise RehearsalError(f'The tree client failed during {mode} (exit {child.returncode})')
        if 'needles' in data:
            self.require_redacted({'S-01': ('', data['needles'])}, {'client': child.stdout})
        return self.json(child.stdout)

    def verify_quota(self):
        key = self.b_key('quota', 'read', 'write')
        self.key_limits(key, '--write-quota-per-day', '1')
        expect('First quota write', self.web.exchange_response('/v1/events', self.raw_event('Quota seed'), bearer=key['token'])[0], 202)
        started = self.clock()
        retry = require_limit('Exhausted quota', self.web.exchange_response('/v1/events', self.raw_event('Quota witness'),
                                                              bearer=key['token']), 'quota_exceeded')
        held = self.capture_client('quota-hold', key, limited=QUOTA_LIMITED_TICKS)
        wait_ms = held.get('wait_ms', 0)
        # Both the direct request and the tree client get the remaining seconds to the same UTC boundary.
        elapsed = self.clock() - started
        # CA-20: more than five consecutive 429s must neither spend attempts nor fail the capture.
        if (held.get('phase') != 'unknown' or held.get('code') != 'quota_exceeded'
                or held.get('limited') != QUOTA_LIMITED_TICKS or held.get('attempts') != 0 or held.get('failures') != 0 or held.get('deferred') is not True
                or not max(1000, (retry - elapsed - 1) * 1000) <= wait_ms <= (retry + 1) * 1000):
            raise RehearsalError('The client did not persist the quota wait without spending a delivery attempt')
        event_id = str(UUID(held['event_id']))
        count = f"SELECT count(*) FROM memory.events WHERE id='{event_id}'"
        if self.psql(count).strip() != '0':
            raise RehearsalError('The queued capture was written during the quota wait')
        self.key_limits(key, '--clear')
        delivered = self.capture_client('quota-deliver', key)
        if (delivered != dict(event_id=event_id, phase='accepted', attempts=1, status='accepted')
                or self.psql(count).strip() != '1'):
            raise RehearsalError('The queued capture was not delivered exactly once after the quota limit was lifted')
        self.report['quota_capture'] = {'retry_after': retry, 'queued_wait_ms': wait_ms, 'deliveries': 1}

    @staticmethod
    def require_redacted(cases, outputs):
        for output, text in outputs.items():
            for name, (_, needles) in cases.items():
                if any(needle in text for needle in needles):
                    raise RehearsalError(f'S-01 {name} leaked in {output}')

    def verify_redaction(self):
        cases = redaction_cases()
        key = self.b_key('privacy', 'read', 'write')
        markers = {name: f'public-{name}-{uuid4().hex}' for name in cases}
        captures = [f'{markers[name]} {value}' for name, (value, _) in cases.items()]
        needles = [needle for _, values in cases.values() for needle in values]
        held = self.capture_client('privacy-hold', key, captures=captures, needles=needles)
        outbox = self.work / 'privacy' / 'outbox'
        queue = '\n'.join(path.read_text(encoding='utf-8') for path in outbox.rglob('*') if path.is_file())
        self.require_redacted(cases, {'queue': queue})
        client_ids = held.get('event_ids', [])
        if len(set(client_ids)) != len(cases) or not all(marker in queue for marker in markers.values()):
            raise RehearsalError('The client queue did not contain all seven redacted captures')
        if self.capture_client('privacy-deliver', key, needles=needles).get('event_ids') != client_ids:
            raise RehearsalError('The tree client did not deliver all seven redacted captures')
        raw_ids = []
        for content in captures:
            raw = self.raw_event(content)
            status, body, _ = self.web.exchange_response('/v1/events', raw, bearer=key['token'])
            self.require_redacted(cases, {'server': body.decode('utf-8', errors='replace')})
            expect('Server-side S-01 capture', status, 202)
            receipt = self.json(body)
            if receipt.get('event_id') != raw['event_id'] or receipt.get('redacted') is not True:
                raise RehearsalError('The server did not acknowledge redaction of the raw S-01 capture')
            raw_ids.append(raw['event_id'])
        ids = ','.join("'" + str(UUID(event_id)) + "'" for event_id in client_ids + raw_ids)
        bodies = self.psql(f"SELECT COALESCE(json_object_agg(id, body), '{{}}'::json) FROM memory.events WHERE id IN ({ids})")
        self.require_redacted(cases, {'database': bodies})
        rows = self.json(bodies)
        for marker, client_id, raw_id in zip(markers.values(), client_ids, raw_ids):
            if any(marker not in rows.get(event_id, {}).get('payload', {}).get('content', '') for event_id in (client_id, raw_id)):
                raise RehearsalError('The database did not preserve the public part of both S-01 capture paths')
        dump = self.compose_run('exec', '-T', 'memory-postgres', 'pg_dump', '-U', 'memory', '-d', 'agent_memory', '--data-only')
        logs = self.compose_run('logs', '--no-color')
        if not dump.strip() or not logs.strip():
            raise RehearsalError('The isolated database dump and container logs must be available')
        self.require_redacted(cases, {'database': dump, 'logs': logs})
        self.report['redaction'] = {'cases': len(cases), 'client_captures': len(client_ids), 'raw_captures': len(raw_ids)}

    @staticmethod
    def tab_result(bucket, response):
        if response[0] == 429:
            require_limit(f'Portal bucket {bucket}', response, 'rate_limited')
            return 'rate_limited'
        expect(f'Portal bucket {bucket}', response[0], 200)
        return 'ok'

    def verify_portal_tabs(self):
        tab_count = 16
        routes = ('/v1/projects', '/v1/keys', '/v1/auth/sessions', f'/v1/projects/{DATA_PROJECT}/policy',
                  f'/v1/projects/{DATA_PROJECT}/capture-policy')
        prefix = '/memory-api'
        # Every simulated tab uses the same cookie jar. Hold the streams open together before the reload burst.
        streams = Counter()
        stream_path = f'{prefix}/v1/activity?project_id={DATA_PROJECT}'
        stream_cap = B_LIMITS['streams_per_credential']
        with ExitStack() as opened:
            for _ in range(stream_cap + 2):
                with ExitStack() as opening:
                    response = opening.enter_context(self.web.open_response(stream_path))
                    if response.code == 200 and response.headers.get('Content-Type', '').startswith('text/event-stream'):
                        streams['open'] += 1
                        opened.enter_context(opening.pop_all())
                    else:
                        require_limit('Portal activity tabs', (response.code, response.read(4096), response.headers), 'too_many_streams')
                        streams['too_many_streams'] += 1
            if streams['open'] != stream_cap or streams['too_many_streams'] != 2:
                raise RehearsalError('Portal activity tabs did not enforce the shared session stream cap')

            def reload_tab(_):
                checks = [('12/12', self.tab_result('12/12', self.web.exchange_response(prefix + '/v1/auth/me')))]
                for path in routes:
                    checks.append(('160/60', self.tab_result('160/60', self.web.exchange_response(prefix + path))))
                return checks

            with ThreadPoolExecutor(max_workers=8) as executor:
                counts = Counter(pair for tab in executor.map(reload_tab, range(tab_count)) for pair in tab)
        self.report['portal_tabs'] = {'tabs': tab_count, 'streams': dict(streams), **{
            bucket: {'http_200': counts[bucket, 'ok'], 'http_429': counts[bucket, 'rate_limited']}
            for bucket in ('160/60', '12/12')}}

    def remove_one_off_containers(self):
        label = 'label=com.docker.compose.project=' + self.project
        command = ['docker', 'ps', '-a', '--filter', label, '--format', '{{.Names}}']
        for name in self.run(command).split():
            if re.fullmatch(r'kairos-deploy-[a-z0-9-]+-[a-f0-9]{10}', name):
                self.run(['docker', 'rm', '--force', '--volumes', name], check=False)

    def cleanup(self):
        problems = []

        def attempt(label, action):
            try:
                return action()
            except Exception:
                problems.append(label)
                return []

        attempt('could not remove Compose one-off containers', self.remove_one_off_containers)
        attempt('could not remove Compose resources', self.remove_by_label)
        for reference in attempt('could not list rehearsal images', self.image_references):
            attempt(f'could not remove {reference}',
                    lambda: self.run(['docker', 'image', 'rm', reference], check=False))
        if self.private.is_dir() and self.private.resolve() == self.private:
            attempt('could not remove private directory', lambda: shutil.rmtree(self.private))
        if self.work is not None:
            attempt('could not remove temporary directory', lambda: shutil.rmtree(self.work))
        for path in (self.private, self.work):
            if path is not None and (path.exists() or path.is_symlink()):
                problems.append(f'left on disk: {path.name}')
        problems.extend(f'left in Docker: {name}' for name in attempt('could not verify Docker cleanup', self.remaining))
        return 'incomplete: ' + ', '.join(problems) if problems else 'complete'

    def rehearse(self):
        if self.private.resolve() != self.private or self.private.exists() or self.remaining():
            raise RehearsalError(f'Existing resources for {self.project}; a fresh rehearsal requires an unused project')
        self.step('preflight')
        self.api_port, self.web_port = self.select_ports()
        self.report['ports'] = {'api': self.api_port, 'web': self.web_port}
        self.check_subnet()
        self.api_origin, self.web_origin = (f'http://127.0.0.1:{port}' for port in (self.api_port, self.web_port))
        password = secrets.token_urlsafe(24)
        timings = self.report['seconds'] = {}
        reserved = False
        try:
            with deployment.ignoring_signals():
                self.private.mkdir(parents=True, exist_ok=False)
                reserved = True
                self.work = Path(tempfile.mkdtemp(prefix='kairos-access-')).resolve()
            steps = []
            if self.stage in ('b', 'all'):
                deployment.validate_secret_dir(self.work / 'secrets', self.root)
                steps.append(('secret_directory', self.check_secrets_directory, (), 'secrets_dir_rejected'))
            steps.append(('deploy', self.deploy, (), None))
            if self.stage in ('a', 'all'):
                steps.extend([('revocation', self.revoke_access, (password,), None),
                              ('login', self.verify_login, (password,), None)])
            if self.stage in ('b', 'all'):
                steps.extend([('fixtures', self.setup_b, (), None),
                              ('request_profile', self.verify_request_profile, (), None),
                              ('key_limits', self.verify_key_limits, (), 'limits_isolated'),
                              ('quota', self.verify_quota, (), 'capture_kept_under_429'),
                              ('redaction', self.verify_redaction, (), 'secrets_not_stored'),
                              ('portal_tabs', self.verify_portal_tabs, (), None)])
            for name, action, arguments, mark in steps:
                self.step(name)
                start = time.monotonic()
                try:
                    action(*arguments)
                    if mark:
                        self.report[mark] = True
                finally:
                    timings[name] = round(time.monotonic() - start, 3)
        finally:
            if reserved:
                with deployment.ignoring_signals():
                    self.report['cleanup'] = self.cleanup()
        if self.report['cleanup'] != 'complete':
            raise RehearsalError('Rehearsal cleanup ' + self.report['cleanup'])
        return self.report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-name', required=True)
    parser.add_argument('--embed-stub', action='store_true')
    parser.add_argument('--stage', choices=tuple(STAGE_PROJECTS), default='a')
    try:
        rehearsal = AccessRehearsal(parser.parse_args(argv))
    except RehearsalError as error:
        parser.error(str(error))
    try:
        rehearsal.apply()
    except (Exception, KeyboardInterrupt, SystemExit) as error:
        detail = str(error) if isinstance(error, RehearsalError) else type(error).__name__
        print(f'rehearsal_failed: {detail}', file=sys.stderr)
        print(json.dumps(rehearsal.report, sort_keys=True))
        return error.code if isinstance(error, SystemExit) and isinstance(error.code, int) and error.code else 1
    print(json.dumps(rehearsal.report, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
