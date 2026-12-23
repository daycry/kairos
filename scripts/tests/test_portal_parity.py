"""CA-43. Compare verbs and paths in the TypeScript portal, OpenAPI and the identity guide."""
import json
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]


def normalized(operation):
    return re.sub(r'\{[^}]+\}', '{}', operation)


def operations(paths):
    return {f'{method.upper()} {path}' for path, methods in paths.items() for method in methods}


def check(calls, paths):
    unknown = set(calls) - {normalized(op) for op in operations(paths)}
    if unknown:
        raise AssertionError(f'Undocumented portal requests: {sorted(unknown)}')


class PortalParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        contract = ROOT / 'docs/contracts/memory-platform.openapi.json'
        cls.paths = json.loads(contract.read_text(encoding='utf-8'))['paths']
        cls.calls = set(json.loads(subprocess.check_output(
            ['node', 'web/tests/portal-operations.mjs'], cwd=ROOT, text=True, timeout=180)))

    def test_every_request_is_an_openapi_operation(self):
        self.assertIn('GET /v1/activity', self.calls)
        self.assertIn('POST /v1/projects/{}/team-work', self.calls)
        self.assertIn('GET /v1/projects/{}/corpora/{}/answers/{}', self.calls)
        check(self.calls, self.paths)

    def test_missing_operation_and_extra_call_are_detected(self):
        with self.assertRaisesRegex(AssertionError, 'PUT /v1/users'):
            check(self.calls, {p: m for p, m in self.paths.items() if not p.endswith('/grants')})
        with self.assertRaisesRegex(AssertionError, 'DELETE /v1/auth/me'):
            check(self.calls | {'DELETE /v1/auth/me'}, self.paths)

    def test_identity_table_covers_the_portal_in_both_directions(self):
        for page, action_title, capability_title in (('docs/identity.md', '| Action', '| Capability'), ('docs/identity.es.md', '| Acción', '| Capacidad')):
            with self.subTest(page=page):
                table = (ROOT / page).read_text(encoding='utf-8').split('<!-- portal-parity -->')[1]
                self.assertIn(capability_title, table)
                self.assertIn('`admin set-key-limits`', table)
                documented = set()
                for row in table.splitlines():
                    if not row.startswith('| ') or row.startswith(action_title):
                        continue
                    action, operation, capability, command = (s.strip() for s in row.strip('|').split('|'))
                    self.assertTrue(action and capability and command, row)
                    self.assertIn(operation.strip('`'), operations(self.paths), row)
                    documented.add(normalized(operation.strip('`')))
                self.assertEqual(self.calls, documented)
