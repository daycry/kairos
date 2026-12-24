#!/usr/bin/env python3
"""Rehearse identity-oauth on a fresh, disposable, loopback-only deployment. `h1`: keys, tools and sharing. `h2`: people enter with a simulated Google behind the real `memory-egress`.
`h3`: applications and devices get their tokens by OAuth, and lose them."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import importlib.util
from ipaddress import ip_network
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import sys
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

os.environ.setdefault('NoDefaultCurrentDirectoryInExePath', '1')  # the programs this script starts are looked for only in the PATH


ROOT = Path(__file__).resolve().parents[1]
STAGE_PROJECTS = {'h1': 'kairos-oauth-h1', 'h2': 'kairos-oauth-h2', 'h3': 'kairos-oauth-h3'}
DATA_PROJECT = 'h1-shared'
CLIENTS = ('claude-code', 'codex', 'opencode')
MARKS = ('aliases_equal', 'structured_content', 'tools_list_three_clients', 'share_revoked_next_request')
H2_MARKS = ('google_login', 'invitation_accepted', 'cli_recovery', 'no_passwords', 'egress_allowlist')
H3_MARKS = ('code_flow', 'device_flow', 'ci_tokens', 'revoked_everywhere', 'foreign_resource_rejected')
GOOGLE_HOSTS = ('accounts.google.com', 'oauth2.googleapis.com', 'www.googleapis.com')
# `memory-egress` only connects to global addresses. This block was the 6to4 relay anycast (RFC 3068), withdrawn by RFC 7526: Python takes it for global and nobody is there. The network of
# the rehearsal that uses it is internal, and the only one where the proxy can go out, so the real Google is out of reach.
GOOGLE_SUBNET, GOOGLE_IP = '192.88.99.0/29', '192.88.99.2'
GOOGLE_CLIENT_ID = '000000000000-rehearsal.apps.googleusercontent.com'
OUTSIDE, PRIVATE_HOST = 'outside.example.com', 'private.example.com'  # one the proxy can reach but is not allowed; one that is allowed but has a private address
ADMIN, RENAMED, ADMIN_NEW, PERSON, STRANGER = (name + '@example.com' for name in ('admin', 'renamed', 'admin-new', 'person', 'stranger'))
spec = importlib.util.spec_from_file_location('kairos_h1_access', ROOT / 'scripts/rehearse-access-control.py')
access = importlib.util.module_from_spec(spec)
spec.loader.exec_module(access)
ops, deployment = access.ops, access.deployment
RehearsalError = ops.RehearsalError


def require(condition, message):
    if not condition:
        raise RehearsalError(message)


def rpc(client, token, method, params, *, denied=False):
    packet = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    status, body = client.exchange('/mcp/', packet, bearer=token)
    if denied and status in (403, 404):
        return
    require(status == 200, f'{method}: HTTP {status}')
    reply = json.loads(body)
    result = reply.get('result')
    require(reply.get('jsonrpc') == '2.0' and reply.get('id') == 1 and 'error' not in reply
            and isinstance(result, dict), f'{method}: invalid JSON-RPC response')
    if denied:
        # Both MCP servers translate domain refusals into HTTP 200 tool errors.
        messages = ('Resource not found', 'Operation not permitted')
        require(result.get('isError') is True and not result.get('structuredContent')
                and result.get('content') in [
                    [{'type': 'text', 'text': f'Error executing tool capture_policy: {message}'}]
                    for message in messages], 'capture_policy: expected project refusal')
    else:
        require(not result.get('isError'), f'{method}: tool failed')
    return result


class IdentityRehearsal(access.AccessRehearsal):
    """Reuse the OperationsRehearsal isolation, port checks and deployment process group."""

    marks = MARKS

    def __init__(self, args, root=ROOT, run=None, portal=access.Portal):
        self.sensitive = {}  # what no log may hold
        self.stage, self.project = args.stage, args.project_name
        self.check_project()
        require(args.embed_stub, '--embed-stub is required')
        self.root = Path(root).resolve()
        self.private = self.root / '.private' / f'rehearsal-{self.project}'
        self.work = None
        self.run_command, self.portal_factory = run or self.subprocess_run, portal
        self.steps = []
        self.report = dict(project=self.project, stage=self.stage, steps=self.steps, **dict.fromkeys(self.marks, False))

    def check_project(self):
        expected = STAGE_PROJECTS.get(self.stage)
        require(expected is not None and self.project == expected, f'--project-name must match stage {self.stage} ({expected})')

    def step(self, name):
        self.steps.append(name)
        print(f'Kairos identity rehearsal: {name}', file=sys.stderr, flush=True)

    def run(self, command, timeout=ops.restore_module.STEP_TIMEOUT, environment=None, check=True):
        # Never copy deployment output (including generated credentials) into the report.
        code, out, _ = self.run_command(command, timeout=timeout, environment=environment)
        require(not check or not code, f'{self.steps[-1]}: isolated command exited {code}')
        return out

    def user(self, name, project, scopes):
        session = self.portal_factory(self.api_origin)
        session.headers['Origin'] = self.web_origin
        actor = self.sign_in(session, name, user=dict(project_ids=[project], scopes=scopes))
        return actor, session

    @staticmethod
    def key(session):
        key = session.request('/v1/keys', dict(name='h1-read', project_ids=[DATA_PROJECT], scopes=['read'], ttl_days=90))
        require(bool(key.get('token')), 'Missing rehearsal key')
        return key['token']

    def fixtures(self):
        admin = self.portal_factory(self.web_origin)
        self.sign_in(admin)
        admin.request('/v1/projects', dict(id='h1-seed', title='H1 seed'))
        _, self.owner = self.user('h1-owner', 'h1-seed', ['read'])
        self.owner.request('/v1/projects', dict(id=DATA_PROJECT, title='H1 shared'))
        self.owner_key = self.key(self.owner)
        # Issuing a key requires admin. Remove the temporary grants before testing sharing.
        actor, self.member = self.user('h1-member', DATA_PROJECT, ['read', 'admin'])
        self.member_key = self.key(self.member)
        admin.request(f'/v1/users/{actor}/grants', {'grants': []}, method='PUT')
        self.membership = f'/v1/projects/{DATA_PROJECT}/members/{actor}'
        self.web = self.portal_factory(self.web_origin)
        self.api = self.portal_factory(self.api_origin)
        self.api.headers['Origin'] = self.web_origin

    def aliases_equal(self):
        # Exercise all four G3 spellings on repeatable reads, without replaying writes.
        cases = {
            'work_state_read': dict(project=DATA_PROJECT, includeClosed=True),
            'observation_search': dict(projectId=DATA_PROJECT, query='synthetic'),
            'get_observations': dict(projectId=DATA_PROJECT, ids=['h1-missing'], include_state=True),
        }
        aliases = {tool['name']: tool.get('x-kairos-aliases', {}) for tool in self.tools}
        self.results = {}
        for name, original in cases.items():
            mapping = aliases[name]
            require(set(mapping.values()) == set(original) - {'ids', 'include_state'},
                    f'{name}: missing G3 aliases')
            self.results[name] = rpc(self.web, self.owner_key, 'tools/call', dict(name=name, arguments=original))
            for alias, field in mapping.items():
                args = original.copy()
                args[alias] = args.pop(field)
                other = rpc(self.web, self.owner_key, 'tools/call', dict(name=name, arguments=args))
                require(other == self.results[name], f'{name}: {alias} changed the result')

    def structured_content(self):
        for name, result in self.results.items():
            text = result['content'][0]['text']
            value = json.loads(text)
            field = 'lists' if name == 'work_state_read' else 'items'
            require(isinstance(value, dict) and value.get('untrusted') is True and value.get('warning')
                    and value.get('project') == DATA_PROJECT and isinstance(value.get(field), list)
                    and result.get('structuredContent') == dict(value, result=text),
                    f'{name}: structuredContent differs from the text object')
            if name == 'get_observations':
                require(value.get('states') == [dict(id='h1-missing', state='unknown')],
                        'get_observations: missing include_state result')

    def tools_list_three_clients(self):
        expected = [{k: v for k, v in tool.items() if not k.startswith('x-kairos-')} for tool in self.tools]
        first = None
        for name in CLIENTS:
            client = self.portal_factory(self.web_origin)
            client.headers['User-Agent'] = name + '/1.0'
            init = rpc(client, self.owner_key, 'initialize', dict(protocolVersion='2025-03-26',
                       capabilities={}, clientInfo=dict(name=name, version='1.0')))
            require('tools' in init['capabilities'], f'{name}: no tools capability')
            listing = rpc(client, self.owner_key, 'tools/list', {})
            require(listing.get('tools') == expected and not listing.get('nextCursor'),
                    f'{name}: tools/list differs from the contract')
            if first is None:
                first = listing
            require(listing == first, f'{name}: tools/list differs between clients')

    def check_reads(self, allowed):
        path = f'/v1/projects/{DATA_PROJECT}/capture-policy'
        params = dict(name='capture_policy', arguments=dict(project_id=DATA_PROJECT))
        for client, token in ((self.member, None), (self.api, self.member_key)):
            status, body = client.exchange(path, bearer=token)
            if allowed:
                require(status == 200 and json.loads(body).get('project_id') == DATA_PROJECT
                        and json.loads(body).get('capture_allowed') is False, 'Expected read-only /v1 access')
            else:
                require(status in (403, 404), f'Expected /v1 refusal, got {status}')
        # The web MCP accepts Bearer only. The internal MCP also accepts session + CSRF.
        for client, token in ((self.member, None), (self.api, self.member_key), (self.web, self.member_key)):
            result = rpc(client, token, 'tools/call', params, denied=not allowed)
            if allowed:
                value = json.loads(result['content'][0]['text'])
                require(value.get('project_id') == DATA_PROJECT and value.get('capture_allowed') is False,
                        'Expected read-only MCP policy')

    def share_revoked_next_request(self):
        self.check_reads(False)
        self.owner.request(self.membership, {'level': 'read'}, method='PUT')
        self.check_reads(True)
        removed = self.owner.request(self.membership, method='DELETE')
        require(removed.get('removed') is True, 'Membership was not removed')
        self.check_reads(False)

    def check_logs(self):
        logs = self.compose_run('logs', '--no-color')
        for name, value in self.sensitive.items():
            require(value not in logs, f'The logs of the deployment hold a credential: {name}')
        return logs

    def cleanup(self):
        self.check_project()
        problems = []
        try:
            # deploy-memory writes both files before it can start any service. Never
            # fall back to the installation's Compose file alone after an early failure.
            override = self.private / 'compose.override.yml'
            if override.is_file():
                expected = deployment.isolation_override(self.project, self.api_port, self.web_port, embed_stub=True)
                require(override.resolve() == override and override.read_text(encoding='utf-8') == expected,
                        'Unexpected Compose override')
                env = dict(self.compose_environment(), MEMORY_SECRETS_DIR=(self.work / 'secrets').as_posix())
                self.run(self.compose() + ['down', '-v', '--remove-orphans'], environment=env)
        except Exception:
            problems.append('compose down')
        try:
            for ref in self.image_references():
                self.run(['docker', 'image', 'rm', ref])
            if self.remaining():
                problems.append('Docker resources remain')
        except Exception:
            problems.append('Docker cleanup')
        for path in (self.private, self.work):
            if path is not None and path.exists():
                try:
                    require(path.resolve() == path, 'Unsafe cleanup path')
                    shutil.rmtree(path)
                except Exception:
                    problems.append('directory cleanup')
        return 'incomplete: ' + ', '.join(problems) if problems else 'complete'

    def rehearse(self):
        self.check_project()
        self.step('preflight')
        self.tools = json.loads((ROOT / 'docs/contracts/kairos-mcp.json').read_text(encoding='utf-8'))['tools']
        require(self.private.resolve() == self.private and not self.private.exists() and not self.remaining(),
                'Existing resources: a fresh rehearsal requires an unused project')
        self.api_port, self.web_port = self.select_ports()
        deployment.validate_isolation(self.project, self.api_port, self.web_port)
        deployment.check_isolation_names(self.project, (ROOT / 'docker-compose.yml').read_text(encoding='utf-8'))
        self.check_subnet()
        self.api_origin, self.web_origin = (f'http://127.0.0.1:{port}' for port in (self.api_port, self.web_port))
        reserved = False
        try:
            with deployment.ignoring_signals():
                self.private.mkdir(parents=True, exist_ok=False)
                reserved = True
                self.work = Path(tempfile.mkdtemp(prefix=self.project + '-')).resolve()
            self.step('deploy')
            self.check_project()
            self.deploy()
            self.step('fixtures')
            self.fixtures()
            for mark in self.marks:
                self.step(mark)
                getattr(self, mark)()
                self.report[mark] = True
        finally:
            if reserved:
                with deployment.ignoring_signals():
                    self.step('cleanup')
                    self.report['cleanup'] = self.cleanup()
        require(self.report['cleanup'] == 'complete', 'Rehearsal cleanup incomplete')
        return self.report


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


class Browser(access.Portal):
    """`Portal` that shows the redirections instead of following them: where a login ends is what is checked."""

    def __init__(self, origin, **options):
        super().__init__(origin, **options)
        cookies = [handler for handler in self.client.handlers if isinstance(handler, HTTPCookieProcessor)]
        self.client = build_opener(*cookies, ProxyHandler({}), NoRedirect())

    def form(self, path, fields):
        """What an application sends to `/oauth/`: a form, without the headers of the portal. The status and the JSON of the answer."""
        try:
            with self.client.open(Request(self.origin + path, data=urlencode(fields).encode()), timeout=15) as response:
                return response.status, json.loads(response.read(65_536))
        except HTTPError as error:
            with error:
                return error.code, json.loads(error.read(65_536) or b'{}')
        except OSError:
            raise RehearsalError(f'Could not reach {path} in the isolated deployment') from None


def google_override(project, work, ca_file):
    """Second Compose file of `h2`: the simulated Google, the only way out of `memory-egress`, and the client in `memory-api`. The code and the image of both are the ones of production."""
    aliases = ', '.join((*GOOGLE_HOSTS, OUTSIDE))
    return f"""services:
  google:
    image: {deployment.isolated_image(project, 'api')}
    pull_policy: never
    entrypoint: [python, -m, memory_platform.tests.google_server, serve, /tls/server.pem]
    environment:
      GOOGLE_CLIENT_ID: {GOOGLE_CLIENT_ID}
      GOOGLE_CLIENT_SECRET: ${{REHEARSAL_GOOGLE_SECRET:?}}
    volumes: ['{(work / 'server.pem').as_posix()}:/tls/server.pem:ro']
    user: '10001:10001'
    read_only: true
    tmpfs: [/tmp]
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    networks:
      google: {{ipv4_address: {GOOGLE_IP}, aliases: [{aliases}]}}
    healthcheck:
      test: [CMD, python, -c, "import socket;socket.create_connection(('127.0.0.1',443),3)"]
      interval: 2s
      timeout: 4s
      retries: 30
  memory-egress:
    networks: !override
      oidc-egress: {{aliases: [oidc-listener]}}
      google: {{}}
    extra_hosts: ['{PRIVATE_HOST}:10.0.0.1']
  memory-api:
    environment:
      MEMORY_OIDC_GOOGLE_CLIENT_ID: {GOOGLE_CLIENT_ID}
    volumes: ['{(work / 'ca.pem').as_posix()}:{ca_file}:ro']
networks:
  google:
    internal: true
    ipam:
      config: [{{subnet: {GOOGLE_SUBNET}}}]
"""


# In memory-api: what the proxy answers to each request line, then the client of production (TLS verified) against the three hosts.
EGRESS_PROBE = r"""
import asyncio, json, socket, sys
from memory_platform import egress
def ask(line):
    with socket.create_connection(('memory-egress', 3128), 10) as s:
        s.sendall((line + '\r\n\r\n').encode())
        return int(s.recv(1024).split()[1])
async def fetch(url):
    async with egress.client() as http:
        return (await http.get(url)).status_code
want = json.loads(sys.argv[1])
print(json.dumps({'lines': {line: ask(line) for line in want['lines']}, 'urls': {url: asyncio.run(fetch(url)) for url in want['urls']}}))
"""
RESOLVE = 'import json,socket,sys;print(json.dumps({h:socket.gethostbyname(h) for h in sys.argv[1:]}))'


class GoogleRehearsal(IdentityRehearsal):
    """`h2`. Nothing of production is patched: the hosts of Google are names of a network that only this project has, and the CA that `memory-api` trusts is one made for the run."""

    marks = H2_MARKS

    def __init__(self, args, root=ROOT, run=None, portal=Browser):
        super().__init__(args, root, run, portal)
        self.google_file = None
        self.google_secret = 'synthetic-' + secrets.token_urlsafe(24)
        self.sensitive['client secret'] = self.google_secret

    def compose(self):
        return super().compose() + (['-f', str(self.google_file)] if self.google_file else [])

    def compose_environment(self):
        return dict(super().compose_environment(), REHEARSAL_GOOGLE_SECRET=self.google_secret, MEMORY_PUBLIC_URL=self.web_origin, MEMORY_OAUTH_CIMD_HOSTS=PRIVATE_HOST)

    def check_subnet(self):
        super().check_subnet()
        found = self.run(['docker', 'network', 'ls', '--quiet']).split()
        for network in json.loads(self.run(['docker', 'network', 'inspect', *found])) if found else ():
            for config in (network.get('IPAM') or {}).get('Config') or ():
                subnet = ip_network(config.get('Subnet') or '0.0.0.0/32')
                require(subnet.version != 4 or not subnet.overlaps(ip_network(GOOGLE_SUBNET)), f'Subnet {GOOGLE_SUBNET} of the simulated Google is in use')

    def deploy_command(self, mode, secret_dir):
        return super().deploy_command(mode, secret_dir) + ['--google-email', ADMIN]

    def fixtures(self):
        """Connect the simulated Google as an operator connects the real one: the secret in its file, the rest in the environment, and the API recreated."""
        made = json.loads(self.run(['docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'python', self.image('api'), '-m', 'memory_platform.tests.google_server', 'certificates']))
        folder = self.work / 'google'
        folder.mkdir()
        for name in ('ca', 'server'):
            (folder / f'{name}.pem').write_text(made[name], encoding='utf-8', newline='\n')
        secret = self.work / 'secrets' / 'google_client_secret'
        if os.name != 'nt':
            secret.chmod(0o600)
        secret.write_text(self.google_secret + '\n', encoding='utf-8', newline='\n')
        if os.name != 'nt':  # on Windows it would only stop the cleanup
            secret.chmod(0o444)  # Compose binds the file for UID 10001; the directory is owner-only
        (folder / 'compose.google.yml').write_text(google_override(self.project, folder, made['ca_file']), encoding='utf-8', newline='\n')
        self.google_file = folder / 'compose.google.yml'
        self.compose_run('up', '-d', '--no-deps', '--wait', '--wait-timeout', '120', 'google', 'memory-egress', 'memory-api')
        self.admin = self.portal_factory(self.web_origin)

    # -- the browser of a person ------------------------------------------------------------------------------------------------

    @staticmethod
    def start(browser, **body):
        status, content = browser.exchange('/v1/auth/google/start', dict(dict(purpose='login'), **body))
        return status, json.loads(content)

    def consent(self, authorize_url, email, subject=None):
        """What Google does when the account accepts: the address of the callback, with a code only the simulated token endpoint understands (`google_server.make_code`)."""
        address = urlsplit(authorize_url)
        query = {name: value for name, [value] in parse_qs(address.query).items()}
        require(address.scheme == 'https' and address.netloc == GOOGLE_HOSTS[0] and query['client_id'] == GOOGLE_CLIENT_ID and query['code_challenge_method'] == 'S256'
                and query['redirect_uri'] == self.web_origin + '/oauth/google/callback', 'Unexpected authorization request')
        asked = {name: query[name] for name in ('client_id', 'redirect_uri', 'nonce', 'code_challenge')}
        code = base64.urlsafe_b64encode(json.dumps(dict(asked, claims=dict(sub=subject or 'subject-of-' + email, email=email))).encode()).decode()
        self.sensitive.update(code=code, state=query['state'])
        return '/oauth/google/callback?' + urlencode(dict(state=query['state'], code=code))

    def enter(self, browser, email, subject=None, **body):
        """A whole login; where the callback sends the browser."""
        status, started = self.start(browser, **body)
        require(status == 200, f'google/start: HTTP {status}')
        return self.land(browser, self.consent(started['authorize_url'], email, subject))

    @staticmethod
    def land(browser, callback):
        status, _, headers = browser.exchange_response(callback)
        require(status == 303, f'callback: HTTP {status}')
        return headers['Location']

    @staticmethod
    def expect_user(browser, username, administrator):
        me = browser.request('/v1/auth/me')
        browser.headers['X-CSRF-Token'] = me['csrf_token']
        require(me['actor']['username'] == username and ('invites.manage' in me['capabilities']['actions']) is administrator, 'The session is not of the expected user')

    @staticmethod
    def closed(browser, label):
        status, _ = browser.exchange('/v1/auth/me')
        require(status == 401, f'{label}: expected no session, got HTTP {status}')

    def operator(self, *arguments):
        code, out, err = self.run_command(self.compose() + ['run', '--rm', '--no-deps', '-T', 'memory-admin', *arguments], timeout=ops.restore_module.STEP_TIMEOUT, environment=self.compose_environment())
        if code:  # the command never prints a credential: its last line says what it refused, or what Docker could not do
            line = (err.strip().splitlines() or [''])[-1].replace(self.google_secret, '***')
            raise RehearsalError(f'{arguments[0]} exited {code}: {line[:300]}')
        return out

    # -- the marks --------------------------------------------------------------------------------------------------------------

    def google_login(self):
        status, started = self.start(self.admin, return_to='/app/?view=map')
        require(status == 200, f'google/start: HTTP {status}')
        callback = self.consent(started['authorize_url'], ADMIN)
        other = self.portal_factory(self.web_origin)
        require(self.land(other, callback) == '/login?error=access_denied', 'Another browser finished the login')
        require(self.land(self.admin, callback) == '/app/?view=map', 'The first administrator could not enter')
        self.expect_user(self.admin, 'admin', True)
        require(self.land(self.portal_factory(self.web_origin), callback) == '/login?error=access_denied', 'A spent callback was accepted')
        # From now on the account is its Google identifier: the address may change.
        again = self.portal_factory(self.web_origin)
        require(self.enter(again, RENAMED, 'subject-of-' + ADMIN) == '/app', 'The linked account could not enter again')
        self.expect_user(again, 'admin', True)
        require(self.enter(other, STRANGER) == '/login?error=access_denied', 'An unknown Google account was accepted')
        self.closed(other, 'Unknown Google account')
        log = self.compose_run('logs', '--no-color', 'memory-egress')
        for host in GOOGLE_HOSTS:
            require(f'host={host} result=200' in log, f'memory-egress did not carry the login to {host}')

    def invitation_accepted(self):
        self.admin.request('/v1/projects', dict(id='h2-shared', title='H2 shared'))
        made = self.admin.request('/v1/invitations', dict(email=PERSON, grants=[dict(project_id='h2-shared', level='read')]))
        address, _, token = made['url'].partition('#')
        require(address == self.web_origin + '/app/invite' and token, 'Unexpected invitation link')
        self.sensitive['invitation'] = token
        flow = dict(purpose='invitation', invitation_token=token)
        self.person = self.portal_factory(self.web_origin)
        require(self.enter(self.person, STRANGER, **flow) == '/login?error=invitation_other_account', 'The invitation opened for another account')
        self.closed(self.person, 'Invitation of another account')
        require(self.enter(self.person, PERSON, **flow) == '/app', 'The invited person could not enter')
        self.expect_user(self.person, PERSON, False)
        projects = [project['id'] for project in self.person.request('/v1/projects')['projects']]
        require(len(projects) == 2 and 'h2-shared' in projects and any(name.startswith('personal-') for name in projects), 'The accepted invitation gave other projects')
        status, body = self.start(self.portal_factory(self.web_origin), **flow)
        require(status == 403 and body['error']['code'] == 'invitation_invalid', 'A used invitation still opens')

    def cli_recovery(self):
        """The administrator lost the Google account: the operator links another one, and takes the lost one away."""
        self.operator('link-identity', '--username', 'admin', '--email', ADMIN_NEW)
        new = self.portal_factory(self.web_origin)
        require(self.enter(new, ADMIN_NEW) == '/app', 'The new account of the administrator could not enter')
        self.expect_user(new, 'admin', True)
        self.operator('unlink-identity', '--username', 'admin', '--email', RENAMED)  # the server keeps the last address of the account
        self.closed(self.admin, 'Session of the lost account')
        self.closed(new, 'Session of the new account after unlink-identity')
        require(self.enter(self.portal_factory(self.web_origin), ADMIN) == '/login?error=access_denied', 'The lost account still enters')
        require(self.enter(new, ADMIN_NEW) == '/app', 'The new account could not enter after the lost one was removed')
        self.expect_user(new, 'admin', True)
        self.admin = new

    def no_passwords(self):
        password = 'synthetic-password'
        for browser, path, body, wanted in (
                (self.portal_factory(self.web_origin), '/v1/auth/login', dict(username='admin', password=password), 'password_auth_removed'),
                (self.person, '/v1/auth/password', dict(current_password=password, new_password=password + '-2'), 'password_auth_removed'),
                (self.admin, '/v1/users', dict(username='h2-other', password=password, project_ids=['h2-shared'], scopes=['read']), 'use_invitation')):
            status, content = browser.exchange(path, body)
            require(status == 410 and json.loads(content)['error']['code'] == wanted, f'{path}: expected 410 {wanted}, got HTTP {status}')
        code, _, err = self.run_command(self.compose() + ['run', '--rm', '--no-deps', '-T', 'memory-admin', 'set-password', '--username', 'admin'],
                                        timeout=ops.restore_module.STEP_TIMEOUT, environment=self.compose_environment())
        require(code and 'password_auth_removed' in err, 'admin set-password did not refuse')
        stored = self.psql('SELECT DISTINCT password_hash FROM memory.actors').split()
        require(stored == ['!external'], 'An account holds something else than the marker of an external login')

    def egress_allowlist(self):
        known = json.loads(self.compose_run('exec', '-T', 'memory-egress', 'python', '-c', RESOLVE, OUTSIDE, PRIVATE_HOST))
        require(known == {OUTSIDE: GOOGLE_IP, PRIVATE_HOST: '10.0.0.1'}, 'The hosts that must be refused do not resolve: the check would prove nothing')
        lines = {f'CONNECT {host}:443 HTTP/1.1': 200 for host in GOOGLE_HOSTS}
        lines.update(dict.fromkeys((f'CONNECT {OUTSIDE}:443 HTTP/1.1', f'CONNECT {PRIVATE_HOST}:443 HTTP/1.1', f'CONNECT {GOOGLE_IP}:443 HTTP/1.1',
                                    f'CONNECT {GOOGLE_HOSTS[0]}:80 HTTP/1.1', 'CONNECT memory-postgres:5432 HTTP/1.1', f'GET http://{GOOGLE_HOSTS[0]}/ HTTP/1.1'), 403))
        urls = {f'https://{GOOGLE_HOSTS[0]}/.well-known/openid-configuration': 200, f'https://{GOOGLE_HOSTS[1]}/': 404, f'https://{GOOGLE_HOSTS[2]}/oauth2/v3/certs': 200}
        seen = json.loads(self.compose_run('exec', '-T', 'memory-api', 'python', '-c', EGRESS_PROBE, json.dumps(dict(lines=list(lines), urls=list(urls)))))
        self.report['egress'] = seen
        require(seen == dict(lines=lines, urls=urls), 'memory-egress did not apply its list')
        self.check_logs()


KAIROS_MEM, DEVICE = 'kairos-mem', 'urn:ietf:params:oauth:grant-type:device_code'
BACK = 'http://127.0.0.1:53682/callback'  # nobody listens: the address the browser would open is what is read
SHARED, OTHER = 'h3-shared', 'h3-other'  # the person has both, and gives the applications only the first
ENTRIES = (('/v1/projects', None, ''), ('/mcp', access.MCP_PROJECTS, '/mcp'))  # where a token enters, and the metadata its 401 names
MCP_READY_SECONDS = 60


class OAuthRehearsal(IdentityRehearsal):
    """`h3`. An application that registers itself (as Claude Code, Codex or OpenCode do) and `kairos-mem` on a device, against nginx, the API and kairos-mcp; the person decides with a session.

    A token of another resource is one this server gave out itself, when its public address was another one: nothing is written in the database."""

    marks = H3_MARKS

    def __init__(self, args, root=ROOT, run=None, portal=Browser):
        super().__init__(args, root, run, portal)
        self.public_url = None
        self.answers = self.report['answers'] = {}

    def compose_environment(self):
        return dict(super().compose_environment(), MEMORY_PUBLIC_URL=self.public_url or self.web_origin)

    def keep(self, name, value):
        self.sensitive[f'{name} {len(self.sensitive) + 1}'] = value
        return value

    def fixtures(self):
        self.program = self.portal_factory(self.web_origin)  # it never has a session
        self.publish(self.web_origin)
        admin = self.portal_factory(self.web_origin)
        self.sign_in(admin)
        for project in (SHARED, OTHER):
            admin.request('/v1/projects', dict(id=project, title=project))
        # Capture is off in a new project: a write would be refused whatever the token.
        admin.request(f'/v1/projects/{SHARED}/policy', dict(capture_mode='full', temporal_projection=False), method='PUT')
        self.person = self.portal_factory(self.web_origin)
        self.sign_in(self.person, 'h3-person', user=dict(project_ids=[SHARED, OTHER], scopes=['read', 'write', 'publish', 'validate', 'admin']))

    def publish(self, url):
        """Give the server its public address, as an operator does, and find the rest from the 401 of the MCP (RFC 9728 and RFC 8414)."""
        self.public_url = url
        self.compose_run('up', '-d', '--no-deps', '--wait', '--wait-timeout', '120', 'memory-api', 'memory-mcp')
        deadline = time.monotonic() + MCP_READY_SECONDS  # nginx asks again for the address of kairos-mcp every five seconds
        while (answer := self.program.exchange_response('/mcp', access.MCP_PROJECTS))[0] in (502, 504) and time.monotonic() < deadline:
            time.sleep(1)
        status, _, headers = answer
        named = re.fullmatch(r'Bearer resource_metadata="([^"]+)"', headers.get('WWW-Authenticate') or '')
        require(status == 401 and named, f'/mcp without a token: expected a 401 that names the metadata, got HTTP {status}')
        protected = self.program.request(self.local(named[1]))
        self.metadata = self.program.request('/.well-known/oauth-authorization-server')
        self.issuers = protected['authorization_servers'], self.metadata['issuer'], protected['resource']

    def local(self, address):
        """The path of an address the server gave. All of them have to be under its public address."""
        require(address.startswith(self.public_url + '/'), 'The server gave an address that is not its own')
        return address[len(self.public_url):]

    # -- the application --------------------------------------------------------------------------------------------------------

    def ask(self, endpoint, **fields):
        return self.program.form(self.local(self.metadata[endpoint]), fields)

    @staticmethod
    def refused(label, answer, error, status=400):
        got, body = answer
        require((got, body.get('error')) == (status, error), f'{label}: expected {status} {error}, got {got} {body.get("error")}')

    def token(self, label, answer, scope):
        status, body = answer
        require(status == 200, f'{label}: HTTP {status}')
        token = self.keep('token', body.pop('access_token'))
        require(token.startswith('mpo_') and body == dict(token_type='Bearer', expires_in=90 * 86400, scope=scope), f'{label}: unexpected answer with the token')
        return token

    def authorize(self, **changed):
        """The application sends the person to the authorization: where the server takes the browser."""
        verifier, self.state = self.keep('verifier', secrets.token_urlsafe(48)), self.keep('state', secrets.token_urlsafe(16))
        self.proof = dict(grant_type='authorization_code', client_id=self.client, redirect_uri=BACK, code_verifier=verifier, resource=self.public_url + '/mcp')
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        asked = dict(dict(response_type='code', client_id=self.client, redirect_uri=BACK, code_challenge=challenge, code_challenge_method='S256', state=self.state, scope='read write',
                          resource=self.public_url + '/mcp'), **changed)
        status, _, headers = self.person.exchange_response(self.local(self.metadata['authorization_endpoint']) + '?' + urlencode(asked))
        require(status == 302, f'authorize: HTTP {status}')
        return headers['Location']

    def back(self, address):
        """What the browser takes back to the application, if it is the answer to its request and of this server (RFC 9207)."""
        address, _, query = (address or '').partition('?')
        found = dict(parse_qsl(query))
        require(address == BACK and (found.pop('state', None), found.pop('iss', None)) == (self.state, self.public_url), 'The answer is not the one of this request')
        return found

    def consent(self):
        """The identifier of a request that waits for the person."""
        page = self.local(self.authorize())
        require(page.startswith('/app/connect?request=') and self.person.exchange(page)[0] == 200, 'The authorization did not end in the consent page')
        return page.partition('=')[2]

    def connect(self):
        """The whole flow of the application, up to what it sends to get its token."""
        code = self.keep('code', self.back(self.decide(self.consent()))['code'])
        return dict(self.proof, code=code)

    def start_device(self, **changed):
        return self.ask('device_authorization_endpoint', **dict(dict(client_id=KAIROS_MEM, scope='read write', resource=self.public_url), **changed))

    def device(self):
        status, started = self.start_device()
        require(status == 200, f'device_authorization: HTTP {status}')
        self.keep('device code', started['device_code'])
        self.keep('user code', started['user_code'])
        require(re.fullmatch('[BCDFGHJKLMNPQRSTVWXZ]{4}-[BCDFGHJKLMNPQRSTVWXZ]{4}', started['user_code']) and (started['expires_in'], started['interval']) == (600, 5)
                and started['verification_uri_complete'] == started['verification_uri'] + '?user_code=' + started['user_code'], 'Unexpected answer to the device')
        require(self.person.exchange(self.local(started['verification_uri_complete']))[0] == 200, 'The page of the device does not open')
        return started

    def poll(self, started):
        return self.ask('token_endpoint', grant_type=DEVICE, client_id=KAIROS_MEM, device_code=started['device_code'])

    def device_token(self, label):
        started = self.device()
        self.decide(self.written(started), level='read_write')
        return self.token(label, self.poll(started), 'read write')

    # -- the person -------------------------------------------------------------------------------------------------------------

    def written(self, started):
        return self.person.request('/v1/oauth/device/verify', dict(user_code=started['user_code']))['request_id']

    def decide(self, request_id, approve=True, level='read'):
        asked = self.person.request(f'/v1/oauth/requests/{request_id}')
        require({project['id'] for project in asked['projects']} >= {SHARED, OTHER} and asked['level'] == 'read_write', 'The consent does not show what is asked for')
        decision = dict(approve=True, project_ids=[SHARED], level=level, ttl_days=90) if approve else dict(approve=False)
        return self.person.request(f'/v1/oauth/requests/{request_id}/decision', decision)['redirect_to']

    # -- where a token enters ---------------------------------------------------------------------------------------------------

    def enters(self, label, token, wanted=200):
        """The token in `/v1` and in `/mcp`: with 200, only the project the person gave; with 401, the way to sign in again."""
        seen = self.answers[label] = {}
        for path, packet, metadata in ENTRIES:
            status, body, headers = self.program.exchange_response(path, packet, bearer=token)
            seen[path] = status
            require(status == wanted, f'{label}: expected HTTP {wanted} in {path}, got {status}')
            if wanted == 401:
                said = f'Bearer resource_metadata="{self.public_url}/.well-known/oauth-protected-resource{metadata}", error="invalid_token"'
                require(headers.get('WWW-Authenticate') == said, f'{label}: the 401 of {path} does not say how to sign in again')
                continue
            value = json.loads(body)
            if packet:
                result = value.get('result') or {}
                require('error' not in value and result.get('content') and not result.get('isError'), f'{label}: the tool failed')
                value = json.loads(result['content'][0]['text'])
            require([project['id'] for project in value['projects']] == [SHARED], f'{label}: other projects in {path}')

    def writes(self, token):
        """The answer to a write with the token: the status, and the code of its error."""
        event = dict(event_id=str(uuid4()), project_id=SHARED, session_id='h3', agent_id='kairos-rehearsal', event_type='note', occurred_at=datetime.now(timezone.utc).isoformat(),
                     item_id=str(uuid4()), version=1, generate=False, payload=dict(title='Rehearsal', content='Synthetic note of the rehearsal.', source=dict(uri='fixture://rehearsal-h3')))
        status, body = self.program.exchange('/v1/events', event, bearer=token)
        return status, json.loads(body).get('error', {}).get('code')

    def credential(self, token, kind, scopes):
        key = json.loads(self.program.exchange('/v1/auth/me', bearer=token)[1])['key']
        require((key['kind'], sorted(key['scopes']), key['project_ids']) == (kind, scopes, [SHARED]), f'The token is not the {kind} one that was approved')

    # -- the marks --------------------------------------------------------------------------------------------------------------

    def code_flow(self):
        require(self.issuers == ([self.public_url], self.public_url, self.public_url + '/mcp'), 'The metadata name another server')
        agent = dict(client_name='Rehearsal agent', redirect_uris=[BACK], grant_types=['authorization_code', 'refresh_token'], response_types=['code'], token_endpoint_auth_method='none',
                     scope='read write')  # what the three measured clients send (T-54)
        status, body = self.program.exchange(self.local(self.metadata['registration_endpoint']), agent)
        require(status == 201, f'register: HTTP {status}')
        self.client = json.loads(body)['client_id']
        require(self.back(self.authorize(code_challenge_method='plain')).get('error') == 'invalid_request', 'PKCE without S256 was accepted')
        request_id = self.consent()
        status, _ = self.program.exchange(f'/v1/oauth/requests/{request_id}')
        require(status == 401, f'A request without a session: expected 401, got HTTP {status}')
        require(self.back(self.decide(request_id, approve=False)).get('error') == 'access_denied', 'The application was not told of the refusal')
        self.exchanged = self.connect()
        self.refused('Another verifier', self.ask('token_endpoint', **dict(self.exchanged, code_verifier=secrets.token_urlsafe(48))), 'invalid_grant')
        self.code_token = self.token('Exchange of the code', self.ask('token_endpoint', **self.exchanged), 'read')  # it asked for read and write
        self.enters('code', self.code_token)
        self.credential(self.code_token, 'oauth', ['read'])
        answer = self.writes(self.code_token)
        require(answer == (403, 'forbidden'), f'A write with a token to read: expected 403 forbidden, got {answer}')

    def device_flow(self):
        self.refused('Device of another application', self.start_device(client_id=self.client), 'invalid_client', 401)
        started = self.device()
        self.refused('First poll', self.poll(started), 'authorization_pending')
        self.refused('Poll before time', self.poll(started), 'slow_down')
        status, _ = self.person.exchange('/v1/oauth/device/verify', dict(user_code='BBBB-BBBB'))
        require(status == 404, f'An unknown code: expected 404, got HTTP {status}')
        self.decide(self.written(started), approve=False)
        self.refused('Device that was refused', self.poll(started), 'access_denied')
        self.read_write = self.device_token('Poll of an approved device')
        self.enters('device', self.read_write)
        self.credential(self.read_write, 'oauth', access.READ_WRITE)
        answer = self.writes(self.read_write)
        require(answer == (202, None), f'A write with a token to write: expected 202, got {answer}')

    def ci_tokens(self):
        made = self.person.request('/v1/keys', dict(name='h3-ci', project_ids=[SHARED], scopes=['read'], ttl_days=90))
        self.ci_token = self.keep('token', made['token'])
        self.enters('ci', self.ci_token)
        self.credential(self.ci_token, 'ci', ['read'])
        keys, wanted = '/v1/keys', dict(name='h3-refused', project_ids=[SHARED], scopes=['read'])  # apart: `test_key_requests` checks that a request written in one piece is a good one
        status, body = self.person.exchange(keys, wanted)
        require(status == 422 and json.loads(body)['error']['code'] == 'invalid_key_expiry', f'A token without a validity: expected 422 invalid_key_expiry, got HTTP {status}')
        for name, token in (('ci', self.ci_token), ('oauth', self.read_write)):
            for path, body in ((keys, dict(wanted, ttl_days=90)), (f'/v1/keys/{made["id"]}/rotate', {}), ('/v1/oauth/device/verify', dict(user_code='BBBB-BBBB'))):
                status, _ = self.program.exchange(path, body, bearer=token)
                require(status == 403, f'A token {name} asks for another one in {path.rpartition("/")[2]}: expected 403, got HTTP {status}')

    def revoked_everywhere(self):
        def revoke(client_id):
            answer = self.ask('revocation_endpoint', token=self.read_write, client_id=client_id)
            require(answer == (200, {}), f'revoke: HTTP {answer[0]}')
        revoke(self.client)
        self.enters('revoked by another application', self.read_write)
        revoke(KAIROS_MEM)
        self.enters('revoked by the application', self.read_write, 401)
        self.enters('before its code is used twice', self.code_token)
        self.refused('Code used twice', self.ask('token_endpoint', **self.exchanged), 'invalid_grant')
        self.enters('code used twice', self.code_token, 401)
        token = self.token('Exchange of the code', self.ask('token_endpoint', **self.connect()), 'read')
        self.enters('before the person revokes', token)
        live = [key['id'] for key in self.person.request('/v1/keys')['items'] if key['kind'] == 'oauth' and not key.get('revoked_at')]
        require(len(live) == 1, 'The list of the person has other connected applications')
        self.person.request('/v1/keys/' + live[0], method='DELETE')
        self.enters('revoked by the person', token, 401)
        self.enters('ci after the others', self.ci_token)

    def foreign_resource_rejected(self):
        foreign = 'https://other.example.com'
        require(self.back(self.authorize(resource=foreign)).get('error') == 'invalid_target', 'The authorization accepted another resource')
        self.refused('Device for another resource', self.start_device(resource=foreign), 'invalid_target')
        tokens = [self.token('Exchange of the code', self.ask('token_endpoint', **self.connect()), 'read'), self.device_token('Poll of an approved device')]
        for token in tokens:  # one for `<url>/mcp` and one for `<url>`
            self.enters('of this address', token)
        self.check_flow_logs()  # the containers that are replaced take theirs away
        self.publish(f'http://localhost:{self.web_port}')
        for token in tokens:
            self.enters('of the other address', token, 401)
        # The server works, and it is the resource what it refuses: a CI token has none, and one given out now enters.
        self.enters('ci at the new address', self.ci_token)
        self.enters('of the new address', self.device_token('Poll at the new address'))
        self.check_flow_logs()

    def check_flow_logs(self):
        require('POST /oauth/token 200' in self.check_logs(), 'The logs do not show the exchanges: that no credential is in them would prove nothing')


REHEARSALS = {'h1': IdentityRehearsal, 'h2': GoogleRehearsal, 'h3': OAuthRehearsal}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-name', required=True)
    parser.add_argument('--embed-stub', action='store_true')
    parser.add_argument('--stage', choices=tuple(STAGE_PROJECTS), default='h1')
    try:
        args = parser.parse_args(argv)
        rehearsal = REHEARSALS[args.stage](args)
    except RehearsalError as error:
        parser.error(str(error))
    try:
        rehearsal.apply()
    except (Exception, KeyboardInterrupt, SystemExit) as error:
        detail = str(error) if isinstance(error, RehearsalError) else type(error).__name__
        print(f'rehearsal_failed: {detail}', file=sys.stderr)
        print(json.dumps(rehearsal.report, sort_keys=True))
        return 1
    print(json.dumps(rehearsal.report, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
