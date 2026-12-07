#!/usr/bin/env python3
"""Rehearse milestone A with a disposable Compose deployment and embedding stub."""
import argparse
from ipaddress import ip_network
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.request import Request


ROOT = Path(__file__).resolve().parents[1]
PROJECT = 'kairos-acc-a'
DATA_PROJECT, TEST_USER = 'access-rehearsal', 'access-rehearsal'
IP_A, IP_B = '198.51.100.31', '203.0.113.31'  # TEST-NET-2 and TEST-NET-3
LOGIN = '/v1/auth/login'
MCP_PROJECTS = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                'params': {'name': 'projects', 'arguments': {}}}
FUTURE_STAGES = {'b': 'T-67 (phase 12)', 'all': 'T-103 (phase 18)'}

spec = importlib.util.spec_from_file_location('kairos_access_ops', ROOT / 'scripts/rehearse-reliable-operations.py')
ops = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ops)
deployment = ops.load('kairos_access_deploy', 'deploy-memory.py')
RehearsalError = ops.RehearsalError
bootstrap_password = ops.bootstrap_password


class Portal(deployment.Portal):
    """Keep the deployment verifier's cookies and loopback transport, and expose Retry-After."""

    def exchange_response(self, path, value=None, method=None, bearer=None, host=None):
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
            body = response.read(4_194_305)
            if len(body) > 4_194_304:
                raise RehearsalError(f'Response from {path} exceeded the rehearsal limit')
            return response.code, body, response.headers

    def exchange(self, path, value=None, method=None, bearer=None, host=None):
        status, body, _ = self.exchange_response(path, value, method, bearer, host)
        return status, body


def expect(label, status, wanted):
    if status != wanted:
        raise RehearsalError(f'{label}: expected HTTP {wanted}, received {status}')


class AccessRehearsal(ops.OperationsRehearsal):
    def __init__(self, args, root=ROOT, run=None, portal=Portal):
        # Restore and operations initialise a different project and fixture.
        if args.stage in FUTURE_STAGES:
            raise RehearsalError(f'Stage {args.stage} arrives in {FUTURE_STAGES[args.stage]}')
        if args.project_name != PROJECT:
            raise RehearsalError(f'--project-name must be {PROJECT} for stage a')
        if not args.embed_stub:
            raise RehearsalError('--embed-stub is required')
        self.root, self.project = Path(root).resolve(), args.project_name
        self.private = self.root / '.private' / f'rehearsal-{self.project}'
        self.run_command = run or self.subprocess_run
        self.portal_factory = portal
        self.work = None
        self.steps = []
        self.report = dict(project=self.project, stage='a', steps=self.steps,
                           revoked_everywhere=False, login_not_blocked_across_clients=False)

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

    def deploy(self):
        self.run([sys.executable, str(self.root / 'scripts/deploy-memory.py'), '--apply', '--fresh',
                  '--project-name', self.project, '--secret-dir', str(self.work / 'secrets'),
                  '--api-port', str(self.api_port), '--web-port', str(self.web_port),
                  '--embed-stub', '--no-verify-backup'], timeout=ops.restore_module.DEPLOY_TIMEOUT)

    def user_login(self, client, password, ip=None):
        if ip is not None:
            client.headers['X-Forwarded-For'] = ip
        status, body, headers = client.exchange_response(LOGIN, {'username': TEST_USER, 'password': password})
        if status == 200:
            client.headers['X-CSRF-Token'] = json.loads(body)['csrf_token']
        return status, headers

    def revoke_access(self, password):
        admin = self.portal_factory(self.web_origin)
        admin.login(bootstrap_password(self.work / 'secrets' / 'bootstrap_password'))
        admin.request('/v1/projects', {'id': DATA_PROJECT, 'title': 'Access rehearsal'})
        owner_id = admin.request('/v1/users', {'username': TEST_USER, 'password': password,
                                             'project_ids': [DATA_PROJECT], 'scopes': ['read', 'admin']})['id']
        owner = self.portal_factory(self.web_origin)
        status, _ = self.user_login(owner, password)
        expect('Key owner login', status, 200)
        key = owner.request('/v1/keys', {'name': 'access-rehearsal', 'project_ids': [DATA_PROJECT], 'scopes': ['read']})
        api, web = self.portal_factory(self.api_origin), self.portal_factory(self.web_origin)
        # MCP's transport allows the deployed web Origin, even when called on the API port.
        api.headers['Origin'] = self.web_origin
        routes = (('v1', api, '/v1/projects', None),
                  ('internal_mcp', api, '/mcp/', MCP_PROJECTS),
                  ('web_mcp', web, '/mcp/', MCP_PROJECTS))
        measurements = self.report['revocation'] = {}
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

        admin.request(f'/v1/keys/{key["id"]}', method='DELETE')
        for name, client, path, payload in routes:
            status, _, _ = client.exchange_response(path, payload, bearer=key['token'])
            measurements[name]['after'] = status
            expect(f'Revoked key on {name}', status, 401)

        status, _, _ = owner.exchange_response('/v1/auth/me')
        measurements['portal_session'] = {'before': status}
        expect('Live session in the portal', status, 200)
        admin.request(f'/v1/users/{owner_id}/sessions/revoke', {})
        # This client retains the original cookie, independent of the administrator.
        status, _, _ = owner.exchange_response('/v1/auth/me')
        measurements['portal_session']['after'] = status
        expect('Closed session in the portal', status, 401)
        self.report['revoked_everywhere'] = True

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
        # The username is a fixed fixture constant.
        failed = self.psql("SELECT client_ip, count(*) FROM memory.login_attempts "
                           f"WHERE username='{TEST_USER}' GROUP BY client_ip").splitlines()
        if failed != [f'{IP_A}|10']:
            raise RehearsalError('client IP for A: expected ten failures on the forwarded address')
        login['client_a_recorded_ip'] = IP_A
        current = [row['client_ip'] for row in client_b.request('/v1/auth/sessions')['items'] if row['current']]
        if current != [IP_B]:
            raise RehearsalError('client IP for B: the current session did not record the forwarded address')
        login['client_b_recorded_ip'] = current[0]
        self.report['login_not_blocked_across_clients'] = True

    def cleanup(self):
        problems = []

        def attempt(label, action):
            try:
                return action()
            except Exception:
                problems.append(label)
                return []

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
        self.private.mkdir(parents=True, exist_ok=False)
        timings = self.report['seconds'] = {}
        try:
            self.work = Path(tempfile.mkdtemp(prefix='kairos-access-'))
            for name, action, arguments in (('deploy', self.deploy, ()),
                                            ('revocation', self.revoke_access, (password,)),
                                            ('login', self.verify_login, (password,))):
                self.step(name)
                start = time.monotonic()
                try:
                    action(*arguments)
                finally:
                    timings[name] = round(time.monotonic() - start, 3)
        finally:
            self.report['cleanup'] = self.cleanup()
        if self.report['cleanup'] != 'complete':
            raise RehearsalError('Rehearsal cleanup ' + self.report['cleanup'])
        return self.report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-name', required=True)
    parser.add_argument('--embed-stub', action='store_true')
    parser.add_argument('--stage', choices=('a', *FUTURE_STAGES), default='a')
    try:
        rehearsal = AccessRehearsal(parser.parse_args(argv))
    except RehearsalError as error:
        parser.error(str(error))
    try:
        rehearsal.apply()
    except (Exception, KeyboardInterrupt) as error:
        detail = str(error) if isinstance(error, RehearsalError) else type(error).__name__
        print(f'rehearsal_failed: {detail}', file=sys.stderr)
        print(json.dumps(rehearsal.report, sort_keys=True))
        return 1
    print(json.dumps(rehearsal.report, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
