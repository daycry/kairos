"""CA-19 (T-43): `actors.password_hash` stays in the table, unused. This fails when code of the service names the column, or hashes a password, anywhere outside the reviewed list."""
import ast
import re
import unittest
from pathlib import Path

PACKAGE = Path(__file__).parents[1]
# (file, statement as written): why it may name the column. The four INSERT write a marker, because the column is NOT NULL; the reads compare it with the marker of the service accounts.
REVIEWED = {
    ('store_auth.py', 'INSERT INTO memory.actors(id,username,password_hash,is_admin) VALUES(%s,%s,%s,true) RETURNING id,username,is_admin'): 'the first administrator',
    ('store_auth.py', 'INSERT INTO memory.actors(id,username,password_hash) VALUES(%s,%s,%s)'): 'a user',
    ('store_access.py', 'INSERT INTO memory.actors(id,username,password_hash) VALUES(%s,%s,%s)'): 'the service of kairos-it',
    ('probe.py', 'INSERT INTO memory.actors(id,username,password_hash,is_admin) VALUES(%s,%s,%s,false) RETURNING id'): 'the service of the probe',
    ('store_access.py', 'AND k.project_ids=jsonb_build_array(p.id) AND NOT a.is_admin AND a.password_hash=%s'): 'is it the service of kairos-it?',
    ('store_access.py', "SELECT k.id,k.name,a.username AS owner,a.password_hash=%s AS service FROM memory.api_keys k JOIN memory.actors a ON a.id=k.actor_id WHERE k.kind='legacy"): 'is it a key of a service, for `revoke-legacy-keys`?',
    ('probe.py', 'SELECT id,is_admin,disabled,password_hash FROM memory.actors WHERE username=%s'): 'is it the service of the probe?',
    ('erasure_schema.py', 'password_hash'): 'the inventory of columns of `erase-text` only names it, as not its business (T-15)',
    ('probe.py', 'password_hash'): 'the comparison with the marker of the service',
}
HASHING = re.compile(r'\b(scrypt|pbkdf2_hmac|bcrypt|argon2|getpass)\b')


def docstrings(tree):
    return {id(node.body[0].value) for node in ast.walk(tree) if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.body and isinstance(node.body[0], ast.Expr)}


def uses(source):
    """What the code (not its comments or docstrings) says of the column: the lines of the strings and the names that contain it, and the functions that hash passwords."""
    tree = ast.parse(source)
    skipped, found = docstrings(tree), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skipped:
            segment = [part.strip() for part in (ast.get_source_segment(source, node) or node.value).splitlines()]
            found += [line.strip('"\' ') for line in segment if 'password_hash' in line]
        name = getattr(node, 'attr', None) or (node.id if isinstance(node, ast.Name) else node.arg if isinstance(node, (ast.arg, ast.keyword)) else node.name if isinstance(node, ast.alias) else None)
        if name and (name == 'password_hash' or HASHING.search(name)):
            found.append('name ' + name)
    return found


class NoPasswordReadsTests(unittest.TestCase):
    def test_only_the_reviewed_statements_name_the_column(self):
        found = {(path.name, use) for path in sorted(PACKAGE.glob('*.py')) for use in uses(path.read_text(encoding='utf-8'))}
        self.assertEqual(sorted(found - set(REVIEWED)), [], 'nothing of the service reads or changes password_hash (CA-19)')
        self.assertEqual(sorted(set(REVIEWED) - found), [], 'a reviewed use that is gone')

    def test_the_check_sees_every_way_to_read_it(self):
        for source in ("row['password_hash']", "c.execute('SELECT password_hash FROM memory.actors')", "c.execute(f'SELECT {x},password_hash FROM memory.actors')", 'row.password_hash',
                       'f(password_hash=1)', 'hashlib.scrypt(b"x")', 'from hashlib import scrypt', "c.execute('UPDATE memory.actors SET password_hash=%s')"):
            with self.subTest(source):
                self.assertTrue(uses(source))
        self.assertEqual(uses('"""password_hash"""\n# password_hash\nx = 1'), [])

    def test_the_schema_only_declares_it(self):
        lines = [line for path in PACKAGE.glob('*.sql') for line in path.read_text(encoding='utf-8').splitlines() if 'password_hash' in line]
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith('CREATE TABLE IF NOT EXISTS memory.actors('))


if __name__ == '__main__':
    unittest.main()
