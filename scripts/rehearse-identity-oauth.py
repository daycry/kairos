#!/usr/bin/env python3
"""Rehearse identity-oauth H1 on a fresh, disposable, loopback-only deployment."""
import argparse
import importlib.util
import json
from pathlib import Path
import secrets
import shutil
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
STAGE_PROJECTS = {'h1': 'kairos-oauth-h1'}
PROJECT = STAGE_PROJECTS['h1']
DATA_PROJECT = 'h1-shared'
CLIENTS = ('claude-code', 'codex', 'opencode')
MARKS = ('aliases_equal', 'structured_content', 'tools_list_three_clients', 'share_revoked_next_request')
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

    def __init__(self, args, root=ROOT, run=None, portal=access.Portal):
        self.stage, self.project = args.stage, args.project_name
        self.check_project()
        require(args.embed_stub, '--embed-stub is required')
        self.root = Path(root).resolve()
        self.private = self.root / '.private' / f'rehearsal-{self.project}'
        self.work = None
        self.run_command, self.portal_factory = run or self.subprocess_run, portal
        self.steps = []
        self.report = dict(project=self.project, stage=self.stage, steps=self.steps, **dict.fromkeys(MARKS, False))

    def check_project(self):
        require(self.project == PROJECT == STAGE_PROJECTS.get(self.stage),
                f'--project-name must match stage h1 ({PROJECT})')

    def step(self, name):
        self.steps.append(name)
        print(f'Kairos identity rehearsal: {name}', file=sys.stderr, flush=True)

    def run(self, command, timeout=ops.restore_module.STEP_TIMEOUT, environment=None, check=True):
        # Never copy deployment output (including generated credentials) into the report.
        code, out, _ = self.run_command(command, timeout=timeout, environment=environment)
        require(not check or not code, f'{self.steps[-1]}: isolated command exited {code}')
        return out

    def user(self, admin, name, project, scopes):
        credentials = dict(username=name, password=secrets.token_urlsafe(32))
        actor = admin.request('/v1/users', dict(credentials, project_ids=[project], scopes=scopes))
        session = self.portal_factory(self.api_origin)
        session.headers['Origin'] = self.web_origin
        session.headers['X-CSRF-Token'] = session.request('/v1/auth/login', credentials)['csrf_token']
        return actor['id'], session

    @staticmethod
    def key(session):
        key = session.request('/v1/keys', dict(name='h1-read', project_ids=[DATA_PROJECT], scopes=['read']))
        require(bool(key.get('token')), 'Missing rehearsal key')
        return key['token']

    def fixtures(self):
        admin = self.portal_factory(self.web_origin)
        admin.login(ops.bootstrap_password(self.work / 'secrets/bootstrap_password'))
        admin.request('/v1/projects', dict(id='h1-seed', title='H1 seed'))
        _, self.owner = self.user(admin, 'h1-owner', 'h1-seed', ['read'])
        self.owner.request('/v1/projects', dict(id=DATA_PROJECT, title='H1 shared'))
        self.owner_key = self.key(self.owner)
        # Issuing a key requires admin. Remove the temporary grants before testing sharing.
        actor, self.member = self.user(admin, 'h1-member', DATA_PROJECT, ['read', 'admin'])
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
                expected = deployment.isolation_override(PROJECT, self.api_port, self.web_port, embed_stub=True)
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
                self.work = Path(tempfile.mkdtemp(prefix='kairos-oauth-h1-')).resolve()
            self.step('deploy')
            self.check_project()
            self.deploy()
            self.step('fixtures')
            self.fixtures()
            for mark in MARKS:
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-name', required=True)
    parser.add_argument('--embed-stub', action='store_true')
    parser.add_argument('--stage', choices=tuple(STAGE_PROJECTS), default='h1')
    try:
        rehearsal = IdentityRehearsal(parser.parse_args(argv))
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
