"""Compose-only guards. The Docker daemon and application services are never needed."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


def assert_boundary(test, config):
    services = config['services']
    networks = config['networks']
    test.assertIs(networks['inference'].get('internal', False), True, 'inference must be internal')
    for name, service in services.items():
        if 'network_mode' in service:
            test.assertIn(service['network_mode'], {'none'}, f'{name} uses network_mode')
    external = {name for name, service in services.items()
                if any(not networks[network].get('internal', False) for network in service.get('networks', {}))}
    # memory-api reaches the outside through webui and memory-web through portal-edge.
    # Both publish only on loopback. Closing memory-api egress is an Initiative 5 decision.
    test.assertEqual(external, {'ollama', 'memory-api', 'memory-web'}, 'external network access')
    test.assertEqual({name for name, service in services.items() if 'inference' in (service.get('networks') or {})},
                     {'ollama', 'memory-api', 'memory-worker'}, 'inference membership')
    test.assertEqual({name for name, service in services.items() if 'egress' in (service.get('networks') or {})},
                     {'ollama'}, 'egress membership')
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

    def test_inference_egress_and_published_ports(self):
        assert_boundary(self, self.rendered(self.example))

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
