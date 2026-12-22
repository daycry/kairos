"""Run the identity guide on a fresh PostgreSQL fixture and the in-process MCP -> API chain."""
import hashlib
from pathlib import Path
import re
import tempfile
import textwrap
import unittest
from unittest.mock import patch
import uuid

from fastapi.testclient import TestClient

from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.tests import accounts
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.chain_harness import ChainClient
from memory_platform.tests.test_chain_smoke import parsed
from memory_platform.tests.test_store import event

GUIDE = Path(__file__).resolve().parents[3] / 'docs' / 'identity.md'


class GuideExamples(unittest.TestCase):
    def test_commands_match_the_executed_examples(self):
        # The examples are real Python below. Compare both ways without executing arbitrary Markdown.
        manual = GUIDE.read_text(encoding='utf-8').split('<!-- portal-parity -->')[0]
        source = Path(__file__).read_text(encoding='utf-8')
        blocks = re.findall(r'^        # guide (\d+)\n(.*?)\n        # end guide$', source, re.M | re.S)
        self.assertEqual(sorted(int(n) for n, _ in blocks), [0, 1, 2, 3, 4, 5, 6, 7, 9])  # by section: the eighth, the recovery of the administrator, has no code
        expected = [textwrap.dedent(body) for _, body in sorted(blocks)]
        self.assertEqual(re.findall(r'^```python\n(.*?)\n```$', manual, re.M | re.S), expected)
        self.assertEqual(re.findall(r'^```sh\n(.*?)\n```$', manual, re.M | re.S), [])
        self.assertNotIn('--password-file', manual)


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
    def test_person_machine_integration_rotation_and_departure(self):
        # The guide uses an existing project with capture enabled. New projects start off.
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'summary', 'temporal_projection': False})
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Other project'})
        settings = Settings(self.dsn, allowed_origins=('http://127.0.0.1:5173',), mount_mcp=False)
        app = create_app(settings, store=self.store)
        api = self.enterContext(ChainClient(app))
        folder = self.enterContext(tempfile.TemporaryDirectory())
        # Only the console, the private directory and transport differ from the documented workflow.
        self.store.create_user(self.admin, {'username': 'lucia', 'project_ids': ['p1'], 'scopes': ['admin', 'read', 'write', 'publish', 'validate']})
        self.enterContext(patch('builtins.input', side_effect=[folder]))
        self.enterContext(patch('getpass.getpass', side_effect=lambda text: sign_in(self.auth, 'lucia' if 'lucia' in text else 'root-user')['session_token']))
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

        def entrar(titular):
            cliente = Client(base_url=origen, headers={"Origin": origen})
            cliente.cookies.set("memory_session", getpass("Cookie memory_session de " + titular + ": "))
            acceso = cliente.get("/v1/auth/me").raise_for_status().json()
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
        general = entrar("administrador general")
        usuarios = general.get("/v1/users").raise_for_status().json()["items"]
        usuario_id = next(u["id"] for u in usuarios if u["username"] == "lucia")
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

        # guide 9
        _ = general.post("/v1/auth/logout").raise_for_status()
        general.close()
        titular.close()
        # end guide


if __name__ == '__main__':
    unittest.main()
