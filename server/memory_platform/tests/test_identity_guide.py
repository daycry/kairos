"""Run the identity guide on a fresh PostgreSQL fixture and the in-process MCP -> API chain."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import tempfile
import textwrap
import unittest
from unittest.mock import patch
import uuid

from fastapi.testclient import TestClient

from memory_platform import admin
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.tests import test_passwords as pw
from memory_platform.tests.chain_harness import ChainClient
from memory_platform.tests.test_chain_smoke import parsed
from memory_platform.tests.test_store import event

GUIDE = Path(__file__).resolve().parents[3] / 'docs' / 'identity.md'
RECOVER = 'docker compose run --rm --no-deps -v "${KAIROS_PASSWORD_FILE:?}:/run/secrets/recovery:ro" memory-admin set-password --username "${KAIROS_USERNAME:?}" --password-file /run/secrets/recovery'
# C5 of the closing review of Initiative 4: the standalone stack has no memory-admin; the operator of the image of memory-api reads the file from its standard input.
RECOVER_STANDALONE = ('docker compose -p kairos exec -T memory-api python -m memory_platform.admin set-password --username "${KAIROS_USERNAME:?}" '
                      '--password-file /dev/stdin < "${KAIROS_PASSWORD_FILE:?}"')


class GuideExamples(unittest.TestCase):
    def test_commands_match_the_executed_examples(self):
        # The examples are real Python below. Compare both ways without executing arbitrary Markdown.
        manual = GUIDE.read_text(encoding='utf-8').split('<!-- portal-parity -->')[0]
        source = Path(__file__).read_text(encoding='utf-8')
        blocks = re.findall(r'^        # guide (\d+)\n(.*?)\n        # end guide$', source, re.M | re.S)
        self.assertEqual(sorted(int(n) for n, _ in blocks), list(range(10)))
        expected = [textwrap.dedent(body) for _, body in sorted(blocks)]
        self.assertEqual(re.findall(r'^```python\n(.*?)\n```$', manual, re.M | re.S), expected)
        self.assertEqual(re.findall(r'^```sh\n(.*?)\n```$', manual, re.M | re.S), [RECOVER, RECOVER_STANDALONE])
        self.assertEqual(manual.count('o+r'), manual.count('No lo hagas legible para todos (`chmod o+r`)'), 'o+r appears only in the warning against it')
        self.assertIn('sudo chown 10001 "$KAIROS_PASSWORD_FILE"', manual)

    def test_the_recovery_never_makes_the_password_file_readable_by_others(self):
        # C5 of the closing review of Initiative 4 (B4 of its second round): the recovery commands keep the password away from the other users of the host.
        manual = GUIDE.read_text(encoding='utf-8')
        recovery = manual[manual.index('**Comando si se olvidó.**'):manual.index('## Al terminar')]
        self.assertEqual(recovery.count(WARNING), 1, 'the warning against a world-readable file stays')
        recovery = recovery.replace(WARNING, '')
        modes = re.findall(r'\bchmod\s+(?:-\w+\s+)*`?([^\s`"]+)', recovery) + re.findall(r'(?<![\w.])(0[0-7]{3})(?![\w.])', recovery)
        self.assertIn('0400', modes)
        for mode in modes:
            with self.subTest(mode=mode):
                self.assertFalse(readable_by_others(mode), f'chmod {mode} lets every user of the host read the password')

    def test_the_mode_check_knows_the_modes_readable_by_others(self):
        for mode in ('0644', '0444', '0404', '644', '4', 'a+r', 'o+r', '+r', 'o=r', 'go+rw', 'u+r,o+r', 'ugo+r', 'a=rwx', 'u+x,+r', 'whatever'):
            with self.subTest(mode=mode):
                self.assertTrue(readable_by_others(mode))
        for mode in ('0400', '0440', '0600', '0640', '0750', 'u+r', 'g+r', 'o-r', 'a-r', 'go-rwx', 'u=r,g=r,o='):
            with self.subTest(mode=mode):
                self.assertFalse(readable_by_others(mode))


WARNING = 'No lo hagas legible para todos (`chmod o+r`): cualquier usuario del host leería la contraseña.'


def readable_by_others(mode):
    """Whether `chmod <mode>` grants read to the other users; an unknown form counts as readable."""
    if re.fullmatch(r'[0-7]{1,4}', mode):
        return bool(int(mode, 8) & 0o004)
    for clause in mode.split(','):
        match = re.fullmatch(r'([ugoa]*)([-+=])([rwxXst]*)', clause)
        if not match:
            return True
        who, operator, permissions = match.groups()
        if operator != '-' and 'r' in permissions and (not who or 'o' in who or 'a' in who):
            return True
    return False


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


class IdentityGuide(pw.Fixture):
    def test_person_machine_integration_rotation_and_departure(self):
        # The guide uses an existing project with capture enabled. New projects start off.
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'summary', 'temporal_projection': False})
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Other project'})
        settings = Settings(self.dsn, allowed_origins=('http://127.0.0.1:5173',), mount_mcp=False)
        app = create_app(settings, store=self.store)
        api = self.enterContext(ChainClient(app))
        folder = self.enterContext(tempfile.TemporaryDirectory())
        # Only the console, the private directory and transport differ from the documented workflow.
        self.enterContext(patch('builtins.input', side_effect=[folder, 'root-user']))
        self.enterContext(patch('getpass.getpass', side_effect=['root-password-123', pw.PASSWORD, pw.PASSWORD,
                                                                pw.PASSWORD, 'root-password-123', 'new-password-123']))
        self.enterContext(patch('httpx.Client', lambda **kwargs: TestClient(app, **kwargs)))

        # guide 0
        import os
        from datetime import datetime, timedelta, timezone
        from getpass import getpass
        from pathlib import Path
        from httpx import Client

        origen = "http://127.0.0.1:5173"
        directorio = Path(input("Directorio privado existente: ")).expanduser().resolve(strict=True)
        proyecto = "p1"

        def entrar(usuario):
            cliente = Client(base_url=origen, headers={"Origin": origen})
            datos = {"username": usuario, "password": getpass("Contraseña de " + usuario + ": ")}
            acceso = cliente.post("/v1/auth/login", json=datos).raise_for_status().json()
            cliente.headers["X-CSRF-Token"] = acceso["csrf_token"]
            return cliente

        def guardar(respuesta):
            clave = respuesta.raise_for_status().json()
            ruta = directorio / (clave["id"] + ".key")
            with open(ruta, "x", opener=lambda ruta, flags: os.open(ruta, flags, 0o600)) as fichero:
                fichero.write(clave["token"])
            return clave["id"], ruta

        def emitir(cliente, nombre, permisos):
            vence = datetime.now(timezone.utc) + timedelta(days=30)
            datos = {"name": nombre, "project_ids": [proyecto], "scopes": permisos,
                     "expires_at": vence.isoformat()}
            return guardar(cliente.post("/v1/keys", json=datos))
        # end guide

        # guide 1
        general = entrar(input("Administrador general: "))
        persona = {"username": "lucia", "password": getpass("Contraseña inicial: "),
                   "project_ids": [proyecto], "scopes": ["admin", "read", "write", "publish", "validate"]}
        usuario_id = general.post("/v1/users", json=persona).raise_for_status().json()["id"]
        del persona
        # end guide

        # guide 2
        titular = entrar("lucia")
        equipo_id, equipo_ruta = emitir(titular, "lucia-portatil", ["read", "write"])
        # end guide

        # guide 3
        integracion_id, integracion_ruta = emitir(titular, "custom-agents", ["read", "publish", "validate"])
        # end guide

        def bearer(path):
            return {'Authorization': 'Bearer ' + path.read_text(encoding='utf-8')}

        def status(headers):
            return api.get('/v1/projects', headers=headers).status_code

        machine, integration = bearer(equipo_ruta), bearer(integracion_ruta)
        health(self, api, integration, proyecto)
        for headers in (machine, integration):
            self.assertEqual(api.get('/v1/projects/p2/capture-policy', headers=headers).status_code, 404)
        self.assertEqual(api.post('/v1/events', json=event(proyecto), headers=machine).status_code, 202)
        self.assertEqual(api.post('/v1/events', json=event(proyecto), headers=integration).status_code, 403)
        document = {'document_id': str(uuid.uuid4()), 'version': 1, 'title': 'Guide', 'content': 'Fixture',
                    'source': {'uri': 'fixture://guide', 'sha256': hashlib.sha256(b'Fixture').hexdigest()},
                    'validation': {'status': 'validated', 'evidence': ['Synthetic source'], 'validated_by': 'test'}}
        endpoint = '/v1/projects/p1/documents'
        self.assertEqual(api.post(endpoint, json=document, headers=machine).status_code, 403)
        self.assertEqual(api.post(endpoint, json=document, headers=integration).status_code, 202)
        self.assertEqual(api.get(endpoint + '/' + document['document_id'], headers=machine).status_code, 200)

        configured_path = equipo_ruta
        # guide 4
        anterior_id = equipo_id
        equipo_id, nueva_ruta = guardar(titular.post(f"/v1/keys/{anterior_id}/rotate",
                                                     json={"grace_seconds": 0}))
        equipo_ruta = nueva_ruta.replace(equipo_ruta)
        # end guide
        self.assertEqual(status(machine), 401)
        self.assertEqual(equipo_ruta, configured_path)
        self.assertFalse(nueva_ruta.exists())
        successor = bearer(configured_path)
        self.assertEqual(status(successor), 200)

        # A separate laptop is lost. The owner ends the other browser session and retains this one.
        other = entrar("lucia")
        self.addCleanup(other.close)
        rotated_id = equipo_id
        equipo_id, lost_file = emitir(titular, "otro-portatil", ["read", "write"])
        lost = bearer(lost_file)
        self.assertEqual(status(lost), 200)
        # guide 7
        _ = titular.delete(f"/v1/keys/{equipo_id}").raise_for_status()
        _ = titular.post("/v1/auth/sessions/revoke-others").raise_for_status()
        # end guide
        self.assertEqual(status(lost), 401)
        self.assertEqual(other.get('/v1/projects').status_code, 401)
        self.assertEqual(titular.get('/v1/projects').status_code, 200)

        equipo_id = rotated_id
        # guide 5
        _ = titular.delete(f"/v1/keys/{equipo_id}").raise_for_status()
        # end guide
        self.assertEqual(status(successor), 401)
        self.assertEqual(status(integration), 200)

        # guide 6
        _ = general.patch(f"/v1/users/{usuario_id}", json={"disabled": True}).raise_for_status()
        _ = general.delete(f"/v1/keys/{integracion_id}").raise_for_status()
        # end guide
        self.assertEqual(titular.get('/v1/projects').status_code, 401)
        for headers in (machine, successor, lost, integration):
            self.assertEqual(status(headers), 401)

        # guide 8
        _ = general.post("/v1/auth/password", json={
            "current_password": getpass("Contraseña actual: "),
            "new_password": getpass("Contraseña nueva: "),
        }).raise_for_status()
        # end guide
        # guide 9
        _ = general.post("/v1/auth/logout").raise_for_status()
        general.close()
        titular.close()
        # end guide

        # The operator command uses a fixture path in place of the Compose mount.
        secret = Path(folder) / 'recovery'
        secret.write_text('fixture-recovered-password', encoding='utf-8')
        command = shlex.split(RECOVER)
        args = command[command.index('memory-admin') + 1:]
        args[args.index('--username') + 1] = 'root-user'
        args[args.index('--password-file') + 1] = str(secret)
        with patch.object(admin.Settings, 'from_env', return_value=settings), contextlib.redirect_stdout(io.StringIO()) as output:
            admin.main(args)
        self.assertEqual(json.loads(output.getvalue())['status'], 'password_set')
        self.assertNotIn(secret.read_text(encoding='utf-8'), output.getvalue())
        self.assertEqual(self.auth.login('root-user', secret.read_text(encoding='utf-8'), '192.0.2.1')['actor']['id'], self.admin['id'])

        # The command of the standalone stack: the same operator and arguments, the file through the standard input (a fixture path here).
        command = shlex.split(RECOVER_STANDALONE.split(' < ')[0])
        self.assertEqual(command[command.index('memory-api') + 1:command.index('memory-api') + 4], ['python', '-m', 'memory_platform.admin'])
        args = command[command.index('memory_platform.admin') + 1:]
        self.assertEqual(args[args.index('--password-file') + 1], '/dev/stdin')
        args[args.index('--username') + 1] = 'root-user'
        args[args.index('--password-file') + 1] = str(secret)
        secret.write_text('fixture-standalone-password\n', encoding='utf-8')
        with patch.object(admin.Settings, 'from_env', return_value=settings), contextlib.redirect_stdout(io.StringIO()) as output:
            admin.main(args)
        self.assertEqual(json.loads(output.getvalue())['status'], 'password_set')
        self.assertEqual(self.auth.login('root-user', 'fixture-standalone-password', '192.0.2.1')['actor']['id'], self.admin['id'])
