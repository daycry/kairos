#!/usr/bin/env python3
"""Rehearse identity-oauth on a fresh, disposable, loopback-only deployment. `h1`: keys, tools and sharing. `h2`: people enter with a simulated Google behind the real `memory-egress`."""
import argparse
import base64
import importlib.util
from ipaddress import ip_network
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPRedirectHandler, ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parents[1]
STAGE_PROJECTS = {'h1': 'kairos-oauth-h1', 'h2': 'kairos-oauth-h2'}
DATA_PROJECT = 'h1-shared'
CLIENTS = ('claude-code', 'codex', 'opencode')
MARKS = ('aliases_equal', 'structured_content', 'tools_list_three_clients', 'share_revoked_next_request')
H2_MARKS = ('google_login', 'invitation_accepted', 'cli_recovery', 'no_passwords', 'egress_allowlist')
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
        self.sensitive = {'client secret': self.google_secret}  # what no log may hold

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
        logs = self.compose_run('logs', '--no-color')
        for name, value in self.sensitive.items():
            require(value not in logs, f'The logs of the deployment hold a value of the login: {name}')


REHEARSALS = {'h1': IdentityRehearsal, 'h2': GoogleRehearsal}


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
