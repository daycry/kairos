"""The first start of the standalone package (B5 and C1, C2 of the closing review of Initiative 4): `first_run.prepare()`, `first_run.setup()` with its route
`/setup/finish`, and the settings of `stack.py` around them. No container, no database: every path lives in a temporary folder and the store is a double."""
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import json
import re
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import uvicorn
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = 'http://localhost:5173'
PASSWORD = 'synthetic-pass-01'  # synthetic, 17 characters


def module(name):
    file = ROOT/'packaging'/'standalone'/(name + '.py')
    spec = importlib.util.spec_from_file_location('standalone_first_run_'+name, file)
    target = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(target)
    return target


class Volumes(unittest.TestCase):
    """The volumes of the stack as folders of a temporary directory, and the calls that change owners and modes recorded instead of made (no root here)."""

    def setUp(self):
        self.first_run = module('first_run')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for name in ('state', 'provider', 'pg', 'database', 'tmp'):
            (root/name).mkdir()
        self.root = root
        paths = dict(STATE=root/'state', PRIVATE=root/'provider', READY=root/'state'/'installed.json', PENDING=root/'state'/'installing.json',
                     CODE=root/'tmp'/'kairos-setup-code', PG_PASSWORD=root/'pg'/'password', DSN=root/'database'/'dsn')
        for name, value in paths.items():
            patcher = patch.object(self.first_run, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.calls = []
        for name in ('chown', 'chmod', 'fchmod', 'fchown'):
            patcher = patch.object(self.first_run.os, name, create=True, side_effect=lambda *args, name=name: self.calls.append((name, *args)))
            patcher.start()
            self.addCleanup(patcher.stop)

    def path(self, name):
        return getattr(self.first_run, name)


class PrepareTests(Volumes):
    def test_a_fresh_set_of_volumes_gets_a_random_database_password_and_its_dsn(self):
        self.first_run.prepare()
        password = self.path('PG_PASSWORD').read_text()
        self.assertRegex(password, r'^[a-f0-9]{64}$')
        self.assertEqual(self.path('DSN').read_text(), f'postgresql://memory:{password}@memory-postgres:5432/agent_memory')
        self.assertEqual([call[2:] for call in self.calls if call[0] == 'fchown'], [(999, 999), (10001, 10001)], 'the password belongs to postgres, the dsn to the runtime')
        self.assertIn(('chown', self.path('STATE'), 10001, 10001), self.calls)
        self.assertEqual([call for call in self.calls if call[1] == self.path('PRIVATE')],
                         [('chown', self.path('PRIVATE'), 0, 10001), ('chmod', self.path('PRIVATE'), 0o700), ('chown', self.path('PRIVATE'), 10001, 10001)],
                         'not installed: the setup can write the provider volume')

    def test_a_second_start_keeps_the_password_and_the_dsn(self):
        self.first_run.prepare()
        password, dsn = self.path('PG_PASSWORD').read_text(), self.path('DSN').read_text()
        self.first_run.prepare()
        self.assertEqual((self.path('PG_PASSWORD').read_text(), self.path('DSN').read_text()), (password, dsn))

    def test_a_missing_database_password_with_any_other_volume_left_stops_the_start(self):
        for leftover in ('DSN', 'PENDING', 'READY'):
            with self.subTest(leftover=leftover):
                self.path(leftover).write_text('{}')
                with self.assertRaises(SystemExit) as stop:
                    self.first_run.prepare()
                self.assertIn('Missing PostgreSQL volume', str(stop.exception))
                self.assertFalse(self.path('PG_PASSWORD').exists())
                self.path(leftover).unlink()

    def test_a_password_that_is_not_64_hex_digits_or_a_dsn_of_another_password_stops_the_start(self):
        good = 'a' * 64
        for password, dsn in (('A' * 64, None), ('a' * 63, None), ('a' * 64 + '\n', None), ("a' OR '1", None),
                              (good, f'postgresql://memory:{"b" * 64}@memory-postgres:5432/agent_memory'),
                              (good, f'postgresql://memory:{good}@elsewhere:5432/agent_memory')):
            with self.subTest(password=password, dsn=dsn):
                self.path('PG_PASSWORD').write_text(password)
                self.path('DSN').unlink(missing_ok=True)
                if dsn:
                    self.path('DSN').write_text(dsn)
                with self.assertRaises(SystemExit) as stop:
                    self.first_run.prepare()
                self.assertIn('Inconsistent database volumes', str(stop.exception))
        self.path('PG_PASSWORD').write_text(good)
        self.path('DSN').unlink()
        self.first_run.prepare()
        self.assertEqual(self.path('DSN').read_text(), f'postgresql://memory:{good}@memory-postgres:5432/agent_memory')

    def test_once_installed_the_provider_volume_is_sealed_read_only_for_the_runtime(self):
        # C1: memory-api keeps the mount of the provider volume (Compose cannot drop it after the setup), so the start after the setup takes its writes away.
        self.first_run.prepare()
        self.path('READY').write_text('{}')
        settings = self.path('PRIVATE')/'generation.json'
        settings.write_text('{}')
        self.calls.clear()
        self.first_run.prepare()
        private = [call for call in self.calls if call[1] in (self.path('PRIVATE'), settings)]
        self.assertEqual(private, [('chown', self.path('PRIVATE'), 0, 10001), ('chmod', self.path('PRIVATE'), 0o550),
                                   ('chown', settings, 0, 10001), ('chmod', settings, 0o440)], 'root owns it (first) and the runtime group only reads it')


class SetupTests(Volumes):
    def setUp(self):
        super().setUp()
        self.store = MagicMock()
        self.store.transaction.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = None
        self.server = None

    def run_setup(self, scenario):
        """`setup()` with a uvicorn server whose `run` plays `scenario(client)` against the app it was given."""
        test = self

        class Server:
            def __init__(self, config):
                self.config, self.should_exit = config, False
                test.server = self

            def run(self):
                with TestClient(self.config.app, base_url=ORIGIN) as client:
                    scenario(client)
        with patch.object(uvicorn, 'Server', Server), patch.object(uvicorn, 'Config', lambda app, **options: SimpleNamespace(app=app, **options)):
            self.first_run.setup(self.store)

    def code(self):
        return self.path('CODE').read_text().strip()

    def finish(self, client, **fields):
        headers = fields.pop('headers', {'Origin': ORIGIN})
        data = dict({'code': self.code(), 'password': PASSWORD, 'provider': 'off'}, **fields)
        return client.post('/setup/finish', json=data, headers=headers)

    def test_a_complete_setup_creates_admin_publishes_the_settings_and_forgets_the_code(self):
        answers = []
        self.run_setup(lambda client: answers.append(self.finish(client)))
        self.assertEqual((answers[0].status_code, answers[0].json()), (200, {'status': 'installed'}))
        self.store.bootstrap_user.assert_called_once_with('admin', PASSWORD)
        self.assertEqual(json.loads(self.path('READY').read_text())['MEMORY_ALLOWED_ORIGINS'], ORIGIN)
        self.assertEqual((self.path('STATE')/'origin').read_text(), ORIGIN + '\n')
        self.assertFalse(self.path('PENDING').exists())
        self.assertFalse(self.path('CODE').exists(), 'the code ends with the setup')
        self.assertNotIn(PASSWORD, self.path('READY').read_text())
        self.assertTrue(self.server.should_exit)
        self.assertIn(('chmod', self.path('PRIVATE'), 0o500), self.calls, 'the process stops writing the provider volume until prepare seals it')

    def test_the_code_is_compared_in_constant_time_and_a_wrong_one_is_refused(self):
        answers = []

        def scenario(client):
            with patch.object(self.first_run.hmac, 'compare_digest', wraps=self.first_run.hmac.compare_digest) as compare:
                answers.append(self.finish(client, code=self.code() + 'x'))
                answers.append(self.finish(client, code=''))
                answers.append(client.post('/setup/finish', json=[self.code()], headers={'Origin': ORIGIN}))
            answers.append(compare.call_count)
            answers.append(self.finish(client))
        self.run_setup(scenario)
        for answer in answers[:3]:
            self.assertEqual((answer.status_code, answer.json()['error']), (403, 'Comprueba el código de instalación.'))
        self.assertEqual(answers[3], 2, 'both codes went through compare_digest (the list never reaches it)')
        self.assertEqual(answers[4].status_code, 200)
        self.store.bootstrap_user.assert_called_once()

    def test_the_password_has_between_12_and_1024_characters(self):
        answers = {}

        def scenario(client):
            for password in ('p' * 11, 'p' * 1025, 12345678901234, None):
                answers[repr(password)[:20]] = self.finish(client, password=password)
            answers['12'] = self.finish(client, password='p' * 12)
        self.run_setup(scenario)
        for label, answer in answers.items():
            with self.subTest(password=label):
                if label == '12':
                    self.assertEqual(answer.status_code, 200)
                else:
                    self.assertEqual((answer.status_code, answer.json()['error']), (400, 'La contraseña debe tener entre 12 y 1024 caracteres.'))
        self.store.bootstrap_user.assert_called_once_with('admin', 'p' * 12)

    def test_1024_characters_are_accepted(self):
        answers = []
        self.run_setup(lambda client: answers.append(self.finish(client, password='p' * 1024)))
        self.assertEqual(answers[0].status_code, 200)

    def test_the_origin_must_name_the_host_the_proxy_kept(self):
        answers = []

        def scenario(client):
            for headers in ({'Origin': 'http://127.0.0.1:5173'}, {'Origin': 'http://localhost:5174'}, {}):
                answers.append(self.finish(client, headers=headers))
            answers.append(self.finish(client))
        self.run_setup(scenario)
        for answer in answers[:3]:
            self.assertEqual((answer.status_code, answer.json()['error']), (400, 'El proxy debe conservar el Host original.'))
        self.assertEqual(answers[3].status_code, 200)

    def test_only_json_is_read(self):
        answers = []

        def scenario(client):
            answers.append(client.post('/setup/finish', content=json.dumps({'code': self.code(), 'password': PASSWORD, 'provider': 'off'}),
                                       headers={'Origin': ORIGIN, 'Content-Type': 'text/plain'}))
            answers.append(self.finish(client))
        self.run_setup(scenario)
        self.assertEqual((answers[0].status_code, answers[0].json()['error']), (400, 'Se esperaba JSON.'))
        self.assertEqual(answers[1].status_code, 200)

    def test_a_second_finish_after_the_setup_is_refused_with_409(self):
        answers = []

        def scenario(client):
            answers.append(self.finish(client))
            self.path('CODE').write_text('unused\n')  # the code is gone; the 409 comes first anyway
            answers.append(self.finish(client))
        self.run_setup(scenario)
        self.assertEqual(answers[0].status_code, 200)
        self.assertEqual((answers[1].status_code, answers[1].json()['error']), (409, 'Recarga el portal para comprobar el estado.'))
        self.store.bootstrap_user.assert_called_once()

    def test_a_finish_once_the_settings_are_published_is_refused_with_409_even_by_a_running_server(self):
        answers = []

        def scenario(client):
            self.path('READY').write_text('{}')  # published by an earlier run of the setup
            answers.append(self.finish(client))
        with patch.object(self.first_run, 'publish'):
            self.run_setup(scenario)
        self.assertFalse(self.server.should_exit)
        self.assertEqual(answers[0].status_code, 409)
        self.store.bootstrap_user.assert_not_called()

    def test_a_failure_while_installing_answers_503_and_stops_the_server_without_publishing(self):
        self.store.bootstrap_user.side_effect = RuntimeError('database went away')
        answers = []

        def scenario(client):
            answers.append(self.finish(client))
            answers.append(self.finish(client))
        with self.assertRaises(SystemExit) as stop:
            self.run_setup(scenario)
        self.assertEqual(stop.exception.code, 1, 'the container restarts and the setup begins again')
        self.assertEqual((answers[0].status_code, answers[0].json()['error']),
                         (503, 'No se pudo completar el alta. Espera al reinicio y vuelve a abrir el portal.'))
        self.assertNotIn('database went away', answers[0].text)
        self.assertEqual(answers[1].status_code, 409, 'the server is on its way out')
        self.assertTrue(self.server.should_exit)
        self.assertFalse(self.path('READY').exists())
        self.assertTrue(self.path('CODE').exists(), 'the code is kept until an install succeeds')
        self.assertNotIn(('chmod', self.path('PRIVATE'), 0o500), self.calls)

    def test_an_invalid_configuration_answers_400_and_keeps_the_setup_open(self):
        answers = []

        def scenario(client):
            answers.append(self.finish(client, provider='unknown'))
            answers.append(self.finish(client, provider='openai', model='m', answers='on'))  # without a key
            answers.append(self.finish(client))
        self.run_setup(scenario)
        for answer in answers[:2]:
            self.assertEqual(answer.status_code, 400)
            self.assertIn('Comprueba la dirección del portal', answer.json()['error'])
        self.assertEqual(answers[2].status_code, 200)
        self.assertEqual(json.loads((self.path('PRIVATE')/'generation.json').read_text())['provider'], 'off')

    def test_a_restart_after_the_account_was_committed_publishes_the_pending_settings(self):
        self.store.transaction.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = (1,)
        self.path('PENDING').write_text(json.dumps({'MEMORY_ALLOWED_ORIGINS': ORIGIN}))
        with patch.object(uvicorn, 'Server') as server:
            self.first_run.setup(self.store)
        server.assert_not_called()
        self.assertTrue(self.path('READY').exists())
        self.assertEqual((self.path('STATE')/'origin').read_text(), ORIGIN + '\n')

    def test_a_configured_database_without_its_state_volume_stops_the_start(self):
        self.store.transaction.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = (1,)
        with self.assertRaises(SystemExit) as stop:
            self.first_run.setup(self.store)
        self.assertIn('Database already configured', str(stop.exception))
        self.assertFalse(self.path('READY').exists())


class StackSettingsTests(unittest.TestCase):
    def setUp(self):
        self.stack = module('stack')

    def test_the_trusted_proxies_of_the_api_can_be_set_and_default_to_the_web_proxy_and_the_edge_gateway(self):
        # C2: a proxy of the LAN in front of the package must be trusted, or every client shares its IP (and its login lockout).
        value = self.stack.stack('multilingual-e5-small', 384)['services']['memory-api']['environment']['MEMORY_TRUSTED_PROXIES']
        self.assertEqual(value, '${KAIROS_TRUSTED_PROXIES:-${KAIROS_NET:-10.245.238}.2/32,${KAIROS_NET:-10.245.238}.9/32}')
        self.assertIn('KAIROS_TRUSTED_PROXIES', (ROOT/'packaging'/'standalone'/'README.md').read_text(encoding='utf-8'))
        self.assertTrue(re.search(r'^# ?KAIROS_TRUSTED_PROXIES=', (ROOT/'packaging'/'standalone'/'variables.env').read_text(encoding='utf-8'), re.M),
                        'listed, commented out, in variables.env')

    def digests(self):
        return '\n'.join(f'ghcr.io/daycry/kairos:{self.stack.VERSION}-{role}@sha256:{str(index) * 64}' for index, role in enumerate(self.stack.TAGS, 1)) + '\n'

    def test_the_compose_file_of_a_release_pins_every_image_to_the_digest_the_workflow_recorded(self):
        # C3: a tag of the registry can move; the Compose file of the release names the content that was published.
        digests = self.stack.read_digests(self.digests())
        doc = self.stack.registry_stack('multilingual-e5-small', 384, digests)
        images = {service['image'] for service in doc['services'].values()}
        self.assertEqual(images, {f'ghcr.io/daycry/kairos:{self.stack.VERSION}-{role}@{digest}' for role, digest in digests.items()})
        unpinned = self.stack.registry_stack('multilingual-e5-small', 384)
        for service in doc['services'].values():
            service['image'] = service['image'].split('@')[0]
        self.assertEqual(doc, unpinned, 'only the images change')

    def test_the_digests_must_be_the_five_images_of_this_version(self):
        good = self.digests().splitlines()
        version = self.stack.VERSION
        for lines in (good[:-1], good + good[:1], [good[0].replace(version, '0.0.1')] + good[1:], [good[0].replace('@sha256:', '@sha512:')] + good[1:],
                      [good[0][:-1]] + good[1:], [good[0].replace('ghcr.io/daycry/kairos', 'ghcr.io/other/kairos')] + good[1:],
                      [good[0].split('@')[0]] + good[1:], [good[0].replace('1' * 64, 'A' * 64)] + good[1:]):
            with self.subTest(lines=lines[0]):
                with self.assertRaises(ValueError):
                    self.stack.read_digests('\n'.join(lines))

    def test_the_bundle_needs_the_digests_for_the_compose_file_of_the_registry_and_writes_its_checksum(self):
        text = (ROOT/'packaging'/'standalone'/'bundle.py').read_text(encoding='utf-8')
        self.assertIn("parser.error('registry needs --digests", text)
        self.assertIn("kairos-compose.yaml.sha256", text)
        workflow = (ROOT/'.github'/'workflows'/'publish-images.yml').read_text(encoding='utf-8')
        self.assertIn('tee digests.txt', workflow)
        self.assertIn('GITHUB_STEP_SUMMARY', workflow)

    def test_the_inference_image_installs_only_hashed_wheels(self):
        # C4: the encoder packages are pinned by version and by the hash of their wheel; the bundle copies the list into the build context.
        here = ROOT/'packaging'/'standalone'
        dockerfile = (here/'Dockerfile.inference').read_text(encoding='utf-8')
        installs = [line for line in dockerfile.splitlines() if 'pip install' in line]
        self.assertEqual(len(installs), 1, installs)
        self.assertTrue(all(flag in installs[0] for flag in ('--require-hashes', '--no-deps', '--only-binary=:all:', '-r /tmp/requirements-inference.txt')), installs[0])
        requirements = re.sub(r'\\\n\s*', ' ', (here/'requirements-inference.txt').read_text(encoding='utf-8'))
        pins = [line for line in requirements.splitlines() if line and not line.startswith('#')]
        self.assertEqual(sorted(line.split('==')[0] for line in pins), ['numpy', 'onnxruntime', 'tokenizers'])
        for line in pins:
            self.assertRegex(line, r'^[a-z]+==[\d.]+( +--hash=sha256:[0-9a-f]{64})+$')
        self.assertIn("'requirements-inference.txt'", (here/'bundle.py').read_text(encoding='utf-8'))

    def test_only_the_setup_writes_the_provider_volume_and_inference_reads_it(self):
        services = self.stack.stack('multilingual-e5-small', 384)['services']
        mounts = {name: [volume for volume in service.get('volumes', []) if volume.startswith('provider:')] for name, service in services.items()}
        self.assertEqual({name: volumes for name, volumes in mounts.items() if volumes},
                         {'prepare': ['provider:/provider'], 'memory-api': ['provider:/provider'], 'inference': ['provider:/provider:ro']})


if __name__ == '__main__':
    unittest.main()
