"""CA-27 (T-49): follow docs/identity.md and docs/identity.es.md, from `bootstrap` to the departure, on a fresh PostgreSQL and the in-process MCP -> API chain.

The commands are READ from the guide and run in its order: there is no copy of them here. Both languages must have the same blocks in the same order, so they run once. A Python block runs in one console (one namespace); each line of an `sh` block is a command of `memory-admin`.
Only the surroundings are simulated: the private directory, Google, and the browser where a person signs in and copies the cookie. What this file adds is what must be true after each section.
"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import uuid

from fastapi.testclient import TestClient

from memory_platform import admin, egress, oidc
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.tests import accounts
from memory_platform.tests.chain_harness import ChainClient
from memory_platform.tests.oidc_stub import GoogleStub
from memory_platform.tests.test_chain_smoke import parsed
from memory_platform.tests.test_store import event

GUIDES = [Path(__file__).resolve().parents[3] / 'docs' / name for name in ('identity.md', 'identity.es.md')]
CONSOLE = 'docker compose --profile memory-admin run --rm --no-deps memory-admin '


def sections(text):
    """`[(heading, [(language, body)])]` of the sections of the workflow that have commands, in order."""
    workflow = text.replace('\r\n', '\n').split('<!-- portal-parity -->')[0]
    parts = re.split(r'^## (.+)$', workflow, flags=re.M)
    found = [(heading, re.findall(r'^```(\w*)\n(.*?)\n```$', body, re.M | re.S)) for heading, body in zip(parts[1::2], parts[2::2])]
    return [(heading, blocks) for heading, blocks in found if blocks]


def health(test, api, headers, project):
    """The two MCP calls used by custom-agents, including the read-only capture decision."""
    def call(name, arguments):
        result = api.post('/mcp/', headers={**headers, 'Accept': 'application/json, text/event-stream'},
                          json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                                'params': {'name': name, 'arguments': arguments}})
        test.assertEqual(result.status_code, 200)
        reply = result.json()['result']
        test.assertFalse(reply.get('isError'))
        return parsed(reply)

    test.assertEqual([row['id'] for row in call('projects', {})['projects']], [project])
    policy = call('capture_policy', {'project_id': project})
    test.assertEqual(policy['project_id'], project)
    test.assertIs(policy['capture_allowed'], False)


class IdentityGuide(accounts.Fixture):
    def setUp(self):
        super().setUp()
        with self.store.transaction() as c:  # the guide starts with an empty database
            c.execute('TRUNCATE memory.actors CASCADE')
        self.google = GoogleStub(lambda: 1700000000)
        self.enterContext(patch.object(egress, 'client', self.google.client))
        self.enterContext(patch.object(oidc, '_cache', oidc._Cache(lambda: 1700000000)))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        secret = self.folder / 'google-secret'
        secret.write_text('synthetic-client-secret')
        self.console = {}  # the variables of the console
        self.accounts = {}  # whose browser -> the address of its Google account
        self.printed = []
        self.secret = secret

    def serve(self, origin):
        settings = Settings(self.dsn, public_url=origin, allowed_origins=(origin,), cookie_secure=False, mount_mcp=False, oidc_google_client_id='test-client',
                            oidc_google_client_secret_file=str(self.secret))
        self.origin, self.app = origin, create_app(settings, store=self.store)
        self.api = self.enterContext(ChainClient(self.app))

    def browser(self, person, invitation=None):
        """What a person does with Google in a browser of its own: where it ends, and its cookie."""
        browser = TestClient(self.app, base_url=self.origin, follow_redirects=False)
        body = {'purpose': 'invitation', 'invitation_token': invitation} if invitation else {'purpose': 'login'}
        started = browser.post('/v1/auth/google/start', json=body, headers={'Origin': self.origin})
        self.assertEqual(started.status_code, 200, started.text)
        query = {name: value for name, [value] in parse_qs(urlsplit(started.json()['authorize_url']).query).items()}
        address = self.accounts[person]
        self.google.claims.update(sub='google-of-' + address, email=address, nonce=query['nonce'])
        answer = browser.get(query['redirect_uri'], params={'state': query['state'], 'code': 'synthetic-code'})
        return answer.headers['location'], browser.cookies.get('memory_session')

    def cookie(self, prompt):
        person = re.fullmatch('Cookie memory_session de (.+): ', prompt)[1]
        place, session = self.browser(person)
        self.assertEqual(place, '/app', person)
        return session

    def accept(self, person):
        link = self.console['enlace_' + person].read_text(encoding='utf-8')
        self.assertRegex(link, '^' + re.escape(self.origin) + '/app/invite#kinv_')
        with self.store.transaction() as c:
            self.accounts[person] = c.execute('SELECT email FROM memory.invitations WHERE id=%s', (self.console['invitacion_' + person],)).fetchone()['email']
        self.assertEqual(self.browser(person, link.partition('#')[2])[0], '/app')
        self.assertEqual(self.browser(person, None)[0], '/app', 'from now on without the link')

    def command(self, line):
        """One line of an `sh` block, with the `memory-admin` of this code on the database of the test."""
        self.assertTrue(line.startswith(CONSOLE), line)
        argv = shlex.split(line[len(CONSOLE):])
        output = io.StringIO()
        with patch.dict('os.environ', {'MEMORY_DSN': self.dsn}), contextlib.redirect_stdout(output):
            admin.main(argv)
        self.printed.append(output.getvalue())
        result = json.loads(output.getvalue())
        address = argv[argv.index('--google-email') + 1] if '--google-email' in argv else argv[argv.index('--email') + 1] if argv[0] == 'link-identity' else None
        if address:
            self.accounts['administrador general'] = address
        return argv[0], result

    def status(self, headers):
        return self.api.get('/v1/projects', headers=headers).status_code

    def bearer(self, name):
        return {'Authorization': 'Bearer ' + self.console[name].read_text(encoding='utf-8')}

    def test_from_bootstrap_to_the_departure(self):
        english, guide = (sections(page.read_text(encoding='utf-8')) for page in GUIDES)
        after = [('Preparación', self.after_preparation), ('1. Primer administrador', self.after_bootstrap), ('2. Alta de persona', self.after_invitations), ('3. Proyecto propio y compartido', self.after_project),
                 ('4. Alta de máquina', self.after_machine), ('5. Alta de integración', self.after_integration), ('6. Rotación', self.after_rotation), ('7. Portátil perdido', self.after_lost),
                 ('8. Baja de máquina', self.after_machine_departure), ('9. Recuperación del administrador', self.after_recovery), ('10. Baja de persona', self.after_departure), ('Al terminar', self.after_all)]
        self.assertEqual([heading for heading, _ in guide], [heading for heading, _ in after], 'every section with commands is run and checked')
        self.assertEqual([heading for heading, _ in english], ['Preparation', '1. First administrator', '2. Add a person', '3. Own and shared project', '4. Add a machine', '5. Add an integration',
                                                               '6. Rotation', '7. Lost laptop', '8. Retire a machine', '9. Recovery of the administrator', '10. Remove a person', 'When you finish'])
        self.assertEqual([blocks for _, blocks in english], [blocks for _, blocks in guide], 'both languages have the same commands')
        self.enterContext(patch('builtins.input', side_effect=[str(self.folder)]))
        self.enterContext(patch('getpass.getpass', side_effect=self.cookie))
        self.enterContext(patch('httpx.Client', lambda **options: TestClient(self.app, **options)))
        self.commands, self.dead = [], {}
        for (heading, blocks), (_, check) in zip(guide, after):
            with self.subTest(heading):
                for number, (language, body) in enumerate(blocks):
                    self.assertIn(language, ('python', 'sh'))
                    if language == 'python':
                        exec(compile(body, f'{heading}, block {number}', 'exec'), self.console)
                    else:
                        self.commands += [self.command(line) for line in body.splitlines()]
                check()
        self.assertEqual([name for name, _ in self.commands], ['bootstrap', 'list-identities', 'link-identity', 'unlink-identity', 'revoke-keys'])
        self.assertEqual([r for name in ('kinv_', 'mp_', 'google-of-') for r in self.printed if name in r], [], 'the console shows no secret and no subject')

    def after_preparation(self):
        self.serve(self.console['origen'])

    def after_bootstrap(self):
        self.assertEqual(self.commands[-1][1]['login'], 'google_link_pending')
        me = self.console['general'].get('/v1/auth/me').json()
        self.assertEqual(me['actor']['username'], 'admin')
        self.assertIn('invites.manage', me['capabilities']['actions'])
        self.console['general'].headers['X-CSRF-Token'] = me['csrf_token']

    def after_invitations(self):
        self.accept('lucia')
        self.accept('marta')

    def after_project(self):
        self.project = self.console['proyecto']
        _, session = self.browser('marta')
        marta = TestClient(self.app, base_url=self.origin, cookies={'memory_session': session})
        self.assertEqual(marta.get(f'/v1/projects/{self.project}/policy').status_code, 200)
        capabilities = marta.get('/v1/auth/me').json()['capabilities']['projects'][self.project]
        self.assertFalse(capabilities.get('administer'), 'she only reads')
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.projects(id,title,policy) VALUES('another','Another','{}'::jsonb)")

    def after_machine(self):
        self.machine = self.bearer('equipo_ruta')
        self.dead['the first key of the machine'] = self.machine
        self.assertEqual(self.api.post('/v1/events', json=event(self.project), headers=self.machine).status_code, 202)

    def after_integration(self):
        self.integration = self.bearer('integracion_ruta')
        self.dead['the integration'] = self.integration
        health(self, self.api, self.integration, self.project)
        for headers in (self.machine, self.integration):
            self.assertEqual(self.api.get('/v1/projects/another/capture-policy', headers=headers).status_code, 404)
        self.assertEqual(self.api.post('/v1/events', json=event(self.project), headers=self.integration).status_code, 403)
        document = {'document_id': str(uuid.uuid4()), 'version': 1, 'title': 'Guide', 'content': 'Fixture',
                    'source': {'uri': 'fixture://guide', 'sha256': hashlib.sha256(b'Fixture').hexdigest()},
                    'validation': {'status': 'validated', 'evidence': ['Synthetic source'], 'validated_by': 'test'}}
        endpoint = f'/v1/projects/{self.project}/documents'
        self.assertEqual(self.api.post(endpoint, json=document, headers=self.machine).status_code, 403)
        self.assertEqual(self.api.post(endpoint, json=document, headers=self.integration).status_code, 202)
        self.assertEqual(self.api.get(endpoint + '/' + document['document_id'], headers=self.machine).status_code, 200)
        self.configured = self.console['equipo_ruta']

    def after_rotation(self):
        self.assertEqual(self.status(self.machine), 401)
        self.assertEqual(self.console['equipo_ruta'], self.configured)
        self.assertFalse(self.console['nueva_ruta'].exists())
        self.machine = self.dead['the rotated key'] = self.bearer('equipo_ruta')
        self.assertEqual(self.status(self.machine), 200)
        self.other_session = {'Cookie': 'memory_session=' + self.browser('lucia')[1]}
        self.assertEqual(self.status(self.other_session), 200)

    def after_lost(self):
        self.assertEqual((self.status(self.machine), self.status(self.other_session)), (401, 401))
        self.assertEqual(self.console['titular'].get('/v1/projects').status_code, 200, 'the session that does it stays')
        self.machine = self.dead['the key of the new machine'] = self.bearer('equipo_ruta')
        self.assertEqual((self.status(self.machine), self.status(self.integration)), (200, 200))

    def after_machine_departure(self):
        self.assertEqual((self.status(self.machine), self.status(self.integration)), (401, 200))
        # One more, alive until the departure.
        _, path = self.console['emitir'](self.console['titular'], 'last', ['read'])
        self.last = self.dead['the last key'] = {'Authorization': 'Bearer ' + path.read_text(encoding='utf-8')}
        self.assertEqual(self.status(self.last), 200)

    def after_recovery(self):
        by_name = dict(self.commands)
        self.assertEqual([user['username'] for user in by_name['list-identities']['users']], ['admin', 'lucia@example.com', 'marta@example.com'])
        self.assertEqual((by_name['unlink-identity']['identities_removed'], self.console['general'].get('/v1/auth/me').status_code), (1, 401), 'every session of the administrator is closed')
        new, self.accounts['administrador general'] = self.accounts['administrador general'], 'admin@example.com'
        self.assertEqual(self.browser('administrador general')[0], '/login?error=access_denied', 'the lost account')
        self.accounts['administrador general'] = new

    def after_departure(self):
        # The integration, the last one, and the key that the rotation without grace left expired and not revoked.
        self.assertEqual(self.commands[-1], ('revoke-keys', {'status': 'keys_revoked', 'username': 'lucia@example.com', 'keys_revoked': 3}))
        everything = {**self.dead, 'the session': {'Cookie': 'memory_session=' + self.console['titular'].cookies.get('memory_session')}}
        self.assertEqual({name: self.status(headers) for name, headers in everything.items()}, dict.fromkeys(everything, 401))
        self.assertEqual(self.browser('lucia')[0], '/login?error=access_denied')
        self.command(CONSOLE + 'enable-user --username lucia@example.com')
        self.assertEqual({name: self.status(headers) for name, headers in everything.items()}, dict.fromkeys(everything, 401), 'nothing comes back with the account')
        self.command(CONSOLE + 'disable-user --username lucia@example.com')

    def after_all(self):
        with self.store.transaction() as c:
            left = c.execute("SELECT a.username FROM memory.web_sessions s JOIN memory.actors a ON a.id=s.actor_id WHERE s.revoked_at IS NULL AND a.username<>'marta@example.com'").fetchall()
        self.assertEqual(left, [], 'no session is left open')


if __name__ == '__main__':
    unittest.main()
