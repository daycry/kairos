"""Hardening of the scripts of the operator that start other programs by name (T-92): each one asks the system, before it starts any, to look for them only in the PATH.
The list is closed: a new script that starts programs fails here until it does the same or is reviewed below."""
import ast
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import importlib.util

ROOT = Path(__file__).resolve().parents[2]
VARIABLE = 'NoDefaultCurrentDirectoryInExePath'
LINE = "os.environ.setdefault('%s', '1')" % VARIABLE
HARDENED = {
    'packaging/standalone/bundle.py', 'packaging/standalone/compare.py', 'scripts/accept-native-clients.py', 'scripts/deploy-memory.py', 'scripts/diagnose-deployment.py',
    'scripts/measure-request-profile.py', 'scripts/measure-v16-indexes.py', 'scripts/rehearse-access-control.py', 'scripts/rehearse-identity-oauth.py', 'scripts/rehearse-reliable-operations.py',
    'scripts/rehearse-restore.py'}
REVIEWED = {'scripts/frozen-source-gate.py': 'runs inside the image of the tests, on Linux, never on the computer of the operator',
            'packaging/standalone/first_run.py': 'runs inside the image of the operator, on Linux'}
STARTS = {'subprocess', 'pty', 'multiprocessing'}


def starts_programs(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and STARTS & {alias.name.split('.')[0] for alias in node.names}:
            return True
        if isinstance(node, ast.ImportFrom) and (node.module or '').split('.')[0] in STARTS:
            return True
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and (node.value.id, node.attr) in {('shutil', 'which'), ('os', 'system'), ('os', 'popen'), ('os', 'startfile')}:
            return True
        if isinstance(node, ast.Attribute) and node.attr.startswith(('execv', 'execl', 'spawnv', 'spawnl', 'create_subprocess')):
            return True
    return False


class OperatorProgramsTests(unittest.TestCase):
    def test_every_script_that_starts_programs_is_on_the_list(self):
        found = {path.relative_to(ROOT).as_posix() for folder in ('scripts', 'packaging/standalone') for path in (ROOT / folder).glob('*.py')
                 if starts_programs(ast.parse(path.read_text(encoding='utf-8')))}
        self.assertGreater(len(found), 6, 'the walk sees them')
        self.assertEqual(sorted(found - HARDENED - set(REVIEWED)), [])
        self.assertEqual(sorted(set(REVIEWED) - found), [], 'reviewed but it no longer starts programs')

    def test_each_one_says_it_at_the_top_level_before_any_of_its_own_code(self):
        for name in sorted(HARDENED):
            with self.subTest(script=name):
                body = ast.parse((ROOT / name).read_text(encoding='utf-8')).body
                at = [index for index, node in enumerate(body) if ast.unparse(node) == LINE]
                self.assertEqual(len(at), 1)
                before = [node for node in body[:at[0]] if not isinstance(node, (ast.Import, ast.ImportFrom, ast.Expr))]
                self.assertEqual(before, [], 'only the imports and the description go before')

    def test_loading_one_sets_it_and_respects_what_the_operator_chose(self):
        load = ('import importlib.util, os, sys; spec = importlib.util.spec_from_file_location("one", sys.argv[1]); module = importlib.util.module_from_spec(spec); '
                'sys.modules["one"] = module; sys.path.insert(0, os.path.dirname(sys.argv[1])); spec.loader.exec_module(module); print(os.environ.get("%s"))' % VARIABLE)
        for name in sorted(HARDENED):
            for chosen in (None, '0') if name == 'scripts/deploy-memory.py' else (None,):
                with self.subTest(script=name, chosen=chosen):
                    environment = {key: value for key, value in os.environ.items() if key.upper() != VARIABLE.upper()}
                    environment.update({VARIABLE: chosen} if chosen else {})
                    done = subprocess.run([sys.executable, '-c', load, str(ROOT / name)], cwd=ROOT, env=environment, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
                    self.assertEqual((done.returncode, done.stdout.strip()), (0, chosen or '1'), done.stderr[-2000:])

    def test_the_round_trip_only_uses_a_cli_found_in_the_path(self):
        spec = importlib.util.spec_from_file_location('kairos_deploy_programs', ROOT / 'scripts/deploy-memory.py')
        deploy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(deploy)
        for found in (None, 'kairos', os.path.join('.', 'kairos.cmd')):
            with self.subTest(found=found), patch('shutil.which', return_value=found), patch.object(deploy.subprocess, 'run') as check, patch.object(deploy.subprocess, 'Popen') as launch:
                with self.assertRaisesRegex(deploy.DeploymentError, 'kairos CLI on PATH'):
                    deploy.CliBridge(ROOT, 'http://localhost', Path('fixture.key'))
                check.assert_not_called()
                launch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
