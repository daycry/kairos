"""What the scripts send to `POST /v1/keys` (T-69, R27): the server takes `ttl_days` and exactly the permissions of a level, and refuses anything else with 422. No script is run here."""
import ast
from pathlib import Path
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
LEVELS = [['read'], ['publish', 'validate', 'write'], ['publish', 'read', 'validate', 'write']]
# It issues its key only in a server with passwords (0.5.0 or earlier), which has no levels and refuses a field it does not know; in a later one it is given a key (`verify --key-file`).
EARLIER_SERVERS = {('deploy-memory.py', 'verify_runtime')}
# It talks to the release just installed or to the one a rollback went back to, and asks the server which it is: `test_rehearsal_three_components` runs both.
EITHER_SERVER = {('deploy-memory.py', 'roundtrip')}


def requests():
    """`(script, function, fields)` of each request of a new key; `fields` as they are written."""
    for path in sorted(SCRIPTS.glob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        constants = {node.targets[0].id: node.value for node in tree.body if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef):
                continue
            for call in ast.walk(function):
                if not (isinstance(call, ast.Call) and len(call.args) > 1 and isinstance(call.args[0], ast.Constant) and call.args[0].value == '/v1/keys'):
                    continue
                body = call.args[1]
                fields = {key.value: value for key, value in zip(body.keys, body.values) if key} if isinstance(body, ast.Dict) else {item.arg: item.value for item in body.keywords}
                yield path.name, function.name, {name: constants.get(value.id, value) if isinstance(value, ast.Name) else value for name, value in fields.items()}


class KeyRequestTests(unittest.TestCase):
    def test_every_new_key_has_a_validity_and_the_permissions_of_a_level(self):
        found = list(requests())
        self.assertGreaterEqual(len(found), 9)
        self.assertLessEqual(EARLIER_SERVERS | EITHER_SERVER, {(script, function) for script, function, _ in found})
        for script, function, fields in found:
            with self.subTest(script=script, function=function):
                self.assertNotIn('expires_at', fields)
                if (script, function) in EARLIER_SERVERS:
                    self.assertNotIn('ttl_days', fields)
                    continue
                if (script, function) not in EITHER_SERVER:
                    self.assertEqual(ast.literal_eval(fields['ttl_days']), 90)
                try:
                    scopes = ast.literal_eval(fields['scopes'])
                except ValueError:
                    continue  # a parameter: the callers of the function name a constant of the script, below
                self.assertIn(sorted(scopes), LEVELS)

    def test_the_constants_of_the_scripts_are_a_level_of_the_server(self):
        for script in ('accept-native-clients.py', 'deploy-memory.py', 'measure-request-profile.py', 'rehearse-access-control.py', 'rehearse-reliable-operations.py'):
            tree = ast.parse((SCRIPTS / script).read_text(encoding='utf-8'))
            values = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', None) == 'READ_WRITE']
            self.assertEqual(values, [LEVELS[2]], script)


if __name__ == '__main__':
    unittest.main()
