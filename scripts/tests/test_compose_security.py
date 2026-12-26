"""Compose-only guards. The Docker daemon and application services are never needed."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


GOOGLE = {'accounts.google.com', 'oauth2.googleapis.com', 'www.googleapis.com'}
ROOT = Path(__file__).resolve().parents[2]


def assert_boundary(test, config, cimd=(), alerts=''):
    services = config['services']
    networks = config['networks']
    test.assertIs(networks['inference'].get('internal', False), True, 'inference must be internal')
    test.assertIs(networks['oidc-egress'].get('internal'), True, 'internal OIDC')  # first: memory-alerts only has internal networks, so without this it would also be another service with a way out
    for name, service in services.items():
        if 'network_mode' in service:
            test.assertIn(service['network_mode'], {'none'}, f'{name} uses network_mode')
    external = {name for name, service in services.items()
                if any(not networks[network].get('internal', False) for network in service.get('networks', {}))}
    # memory-api reaches the outside through webui and memory-web through portal-edge.
    # Both publish only on loopback. Closing memory-api egress is an Initiative 5 decision.
    test.assertEqual(external, {'ollama', 'memory-api', 'memory-web', 'memory-egress'}, 'external network access')
    test.assertEqual({name for name, service in services.items() if 'inference' in (service.get('networks') or {})},
                     {'ollama', 'memory-api', 'memory-worker'}, 'inference membership')
    test.assertEqual({name for name, service in services.items() if 'egress' in (service.get('networks') or {})},
                     {'ollama', 'memory-egress'}, 'egress membership')
    test.assertFalse(networks['egress'].get('internal'), 'outbound network')
    test.assertEqual({name for name, service in services.items() if 'oidc-egress' in (service.get('networks') or {})},
                     {'memory-api', 'memory-egress', 'memory-alerts'}, 'OIDC membership')
    test.assertEqual({net for net in services['memory-api']['networks'] if not networks[net].get('internal')},
                     {'webui'}, 'API external networks')
    proxy = services['memory-egress']
    test.assertEqual(set(proxy['networks']), {'oidc-egress', 'egress'}, 'proxy networks')
    test.assertIn('oidc-listener', proxy['networks']['oidc-egress']['aliases'])
    test.assertFalse(proxy.get('ports'), 'proxy ports')
    test.assertEqual(proxy['entrypoint'], ['python', '-m', 'memory_platform.egress_proxy'])
    test.assertEqual(services['memory-api']['environment']['MEMORY_EGRESS_PROXY'], 'http://memory-egress:3128')
    test.assertEqual(set(proxy['environment']['MEMORY_EGRESS_ALLOW'].split(',')), GOOGLE.union(cimd), 'proxy hosts')
    test.assertEqual(proxy['environment']['MEMORY_EGRESS_ALERT_HOST'], alerts, 'alert host')
    test.assertEqual(set(services['memory-alerts']['networks']), {'memory-data', 'oidc-egress'}, 'alert networks')
    for name, service in services.items():
        for port in service.get('ports', []):
            test.assertEqual(port.get('host_ip'), '127.0.0.1', f'{name} publishes beyond loopback')


class ComposeSecurityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='kairos-compose-config-')
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.compose = self.directory / 'compose.yml'
        self.example = (ROOT / 'docker-compose.yml').read_text(encoding='utf-8')
        self.env = self.directory / 'test.env'
        self.env.touch()
        self.environment = {name: value for name, value in os.environ.items()
                            if not name.upper().startswith(('MEMORY_', 'COMPOSE_', 'KAIROS_'))}

    def config(self, source, *, provide_secret_dir=True):
        self.compose.write_text(source, encoding='utf-8')
        environment = dict(self.environment)
        if provide_secret_dir:
            environment['MEMORY_SECRETS_DIR'] = (self.directory / 'external-secrets').as_posix()
        return subprocess.run(['docker', 'compose', '-p', 'kairos-acc-m', '--env-file', str(self.env),
                               '-f', str(self.compose), '--profile', '*', 'config', '--format', 'json'],
                              cwd=self.directory, env=environment, timeout=30, capture_output=True, text=True, encoding='utf-8')

    def rendered(self, source):
        result = self.config(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_secret_dir_is_required(self):
        result = self.config(self.example, provide_secret_dir=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('MEMORY_SECRETS_DIR', result.stderr)

    def test_google_secret_only_mounted_in_api(self):
        path = self.directory / 'external-secrets' / 'google_client_secret'
        path.parent.mkdir()
        path.write_bytes(b'synthetic-google-secret')
        self.environment.update(MEMORY_PUBLIC_URL='https://kairos.example.com',
                                MEMORY_OIDC_GOOGLE_CLIENT_ID='123-abc.apps.googleusercontent.com',
                                MEMORY_OIDC_GOOGLE_CLIENT_SECRET='synthetic-google-secret')
        result = self.config(self.example)
        self.assertNotIn('synthetic-google-secret', result.stdout + result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr)
        rendered = json.loads(result.stdout)
        name = 'memory_google_client_secret'
        self.assertEqual(Path(rendered['secrets'][name]['file']), path)
        services = rendered['services']
        self.assertEqual([key for key, service in services.items()
                          if any(s['source'] == name for s in service.get('secrets', []))], ['memory-api'])
        env = services['memory-api']['environment']
        for key in ('MEMORY_PUBLIC_URL', 'MEMORY_OIDC_GOOGLE_CLIENT_ID'):
            self.assertEqual(env[key], self.environment[key])
        self.assertEqual(env['MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE'], '/run/secrets/' + name)

    def test_inference_egress_and_published_ports(self):
        assert_boundary(self, self.rendered(self.example))

    def test_api_cannot_gain_another_outbound_route(self):
        rendered = self.rendered(self.example)
        rendered['services']['memory-api']['networks']['portal-edge'] = None
        with self.assertRaisesRegex(AssertionError, 'API external networks'):
            assert_boundary(self, rendered)

    def test_explicit_cimd_hosts_only(self):
        self.environment.update(MEMORY_OAUTH_CIMD_HOSTS='one.invalid,two.invalid', MEMORY_EGRESS_ALLOW='other.invalid')
        assert_boundary(self, self.rendered(self.example), ('one.invalid', 'two.invalid'))

    def test_the_host_of_the_alerts_is_apart(self):
        self.environment.update(MEMORY_ALERT_WEBHOOK_HOST='hooks.invalid', MEMORY_ALERT_WEBHOOK_URL='https://hooks.invalid/synthetic-token')
        config = self.rendered(self.example)
        assert_boundary(self, config, alerts='hooks.invalid')
        self.assertEqual([name for name, service in config['services'].items() if 'synthetic-token' in json.dumps(service)], ['memory-alerts'])

    def test_oidc_mutants(self):
        for guard in ('internal OIDC', 'OIDC membership', 'proxy networks', 'proxy ports', 'alert host', 'alert networks', 'proxy hosts'):
            with self.subTest(guard=guard):
                config = self.rendered(self.example)
                proxy = config['services']['memory-egress']
                if guard == 'internal OIDC':
                    config['networks']['oidc-egress']['internal'] = False
                elif guard == 'OIDC membership':
                    config['services']['memory-worker']['networks']['oidc-egress'] = None
                elif guard == 'proxy networks':
                    proxy['networks']['memory-data'] = None
                elif guard == 'proxy ports':
                    proxy['ports'] = [{'host_ip': '127.0.0.1'}]
                elif guard == 'alert host':
                    proxy['environment']['MEMORY_EGRESS_ALERT_HOST'] = 'other.invalid'
                elif guard == 'alert networks':
                    del config['services']['memory-alerts']['networks']['memory-data']
                else:
                    proxy['environment']['MEMORY_EGRESS_ALLOW'] += ',other.invalid'
                with self.assertRaisesRegex(AssertionError, guard):
                    assert_boundary(self, config)

    def test_boundary_rejects_network_modes(self):
        for mode in ('host', 'service:ollama', 'bridge', 'container:x'):
            with self.subTest(mode=mode):
                rendered = self.rendered(self.example)
                service = rendered['services']['memory-worker']
                del service['networks']
                service['network_mode'] = mode
                with self.assertRaisesRegex(AssertionError, 'network_mode'):
                    assert_boundary(self, rendered)

    def test_boundary_rejects_loopback_services_added_to_egress(self):
        for name in ('memory-api', 'memory-web'):
            with self.subTest(service=name):
                rendered = self.rendered(self.example)
                rendered['services'][name]['networks']['egress'] = None
                with self.assertRaisesRegex(AssertionError, 'egress membership'):
                    assert_boundary(self, rendered)

    def test_boundary_guards_reject_mutants_of_the_compose_file(self):
        mutations = (
            ('networks: [mcp]', 'networks: [mcp, inference]', 'inference membership'),
            ('127.0.0.1:8790:8790', '0.0.0.0:8790:8790', 'publishes beyond loopback'),
            ('networks: [memory-data, inference]', 'networks: [memory-data, inference, egress]', 'external network access'),
            ('networks: [memory-data, inference]', 'networks: [memory-data, inference, webui]', 'external network access'),
            ('internal: true, name: knowledge-graphs_inference', 'internal: false, name: knowledge-graphs_inference',
             'inference must be internal'),
        )
        for before, after, guard in mutations:
            with self.subTest(guard=guard):
                self.assertEqual(self.example.count(before), 1)
                rendered = self.rendered(self.example.replace(before, after))
                with self.assertRaisesRegex(AssertionError, guard):
                    assert_boundary(self, rendered)
