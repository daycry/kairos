"""The `mp_` keys of before (T-71; CA-44, R30, R31): they go on until `memory-admin revoke-legacy-keys` ends them, all at once and nothing else."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from memory_platform import probe
from memory_platform.admin import main
from memory_platform.errors import MemoryError, NotFound, Unauthorized
from memory_platform.tests import accounts, issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.tests.accounts import sign_in


class LegacyFixture(accounts.Fixture):
    """ana administers p1. `self.live` are the tokens that enter now, by name."""
    def setUp(self):
        super().setUp()
        self.store.create_user(self.admin, {'username': 'kim', 'project_ids': ['p1'], 'scopes': ['read', 'write', 'admin']})
        self.kim = sign_in(self.auth, 'kim')['actor']
        self.live = {}

    def sql(self, query, *args):
        with self.psycopg.connect(self.dsn) as c:
            found = c.execute(query, args)
            return found.fetchall() if found.description else None

    def make(self, name, kind='legacy', actor=None, **columns):
        made = self.store.create_key(actor or self.kim, {'name': name, 'project_ids': ['p1'], 'scopes': ['read']})
        for column, value in {'kind': kind, **columns}.items():
            self.sql('UPDATE memory.api_keys SET %s=%%s WHERE id=%%s' % column, value, made['id'])
        self.live[name] = made['token']
        return made

    def command(self, *argv):
        out = io.StringIO()
        with patch('memory_platform.admin.Settings.from_env', return_value=Mock(dsn=self.dsn, project_maps={}, invite_ttl=259200)), contextlib.redirect_stdout(out):
            main(list(argv))
        return json.loads(out.getvalue())

    def enters(self, token):
        try:
            return bool(self.auth.authenticate_bearer(token))
        except Unauthorized:
            return False

    def state(self):
        """Every key and every event: what a command that changes nothing leaves as it was."""
        return self.sql('SELECT to_jsonb(k)::text FROM memory.api_keys k ORDER BY id'), self.sql('SELECT to_jsonb(e)::text FROM memory.audit_events e ORDER BY id')

    def events(self, action='keys.legacy_revoked'):
        return [(actor, json.loads(resource)) for actor, resource in self.sql('SELECT actor_id,resource_id FROM memory.audit_events WHERE action=%s ORDER BY id', action)]


class RevokeTests(LegacyFixture):
    def seed(self):
        self.make('plain')
        self.make('of the administrator', actor=self.admin)
        rotated = self.make('in its grace')
        self.live['its successor'] = self.store.rotate_key(self.kim, rotated['id'], 3600)['token']
        self.live['a token of a CI'] = self.store.create_ci_token(self.kim, {'name': 'ci', 'project_ids': ['p1'], 'scopes': ['read'], 'ttl_days': 90})['token']
        self.make('of the server', kind='service')
        self.make('ended', revoked_at='2026-01-01T00:00:00Z')
        self.make('expired', expires_at='2026-01-01T00:00:00Z')
        with self.store.transaction() as c:
            self.application = self.store.issue_token(c, self.kim, 'oauth', 'Ejemplo', ['p1'], ['read'], 90, client_id='mcp_synthetic', client_name='Ejemplo', resource='https://kairos.example.com')['id']

    def test_r31_it_ends_the_keys_of_before_with_their_grace_and_nothing_else(self):
        self.seed()
        before = self.sql("SELECT id,revoked_at FROM memory.api_keys WHERE kind<>'legacy' OR revoked_at IS NOT NULL OR name='expired' ORDER BY id")
        self.assertEqual(self.command('revoke-legacy-keys'), {'status': 'legacy_keys_revoked', 'keys_revoked': 3, 'service_keys_skipped': 0})
        self.assertEqual({name for name, token in self.live.items() if self.enters(token)}, {'its successor', 'a token of a CI', 'of the server'})
        self.assertEqual(self.sql("SELECT id,revoked_at FROM memory.api_keys WHERE kind<>'legacy' OR name IN ('ended','expired') ORDER BY id"), before, 'the rest is as it was')
        self.assertEqual(self.sql('SELECT revoked_at FROM memory.api_keys WHERE id=%s', self.application), [(None,)])
        self.assertEqual(self.events(), [(None, {'keys_revoked': 3, 'service_keys_skipped': 0})], 'one event, with the numbers and no name')
        self.assertEqual(self.command('revoke-legacy-keys')['keys_revoked'], 0)

    def test_r31_the_rehearsal_says_which_and_whose_and_changes_nothing(self):
        self.seed()
        before = self.state()
        found = self.command('revoke-legacy-keys', '--dry-run')
        self.assertEqual(self.state(), before)
        self.assertEqual({key: found[key] for key in found if key != 'keys'}, {'status': 'dry_run', 'service_keys_skipped': 0})
        self.assertEqual(sorted((key['name'], key['owner']) for key in found['keys']), [('in its grace', 'kim'), ('of the administrator', self.admin_name()), ('plain', 'kim')])
        self.assertEqual({frozenset(key) for key in found['keys']}, {frozenset(('id', 'name', 'owner'))})
        self.assertFalse([token for token in self.live.values() if token in json.dumps(found) or token[:10] in json.dumps(found)])

    def admin_name(self):
        return self.sql('SELECT username FROM memory.actors WHERE id=%s', self.admin['id'])[0][0]

    def test_r31_it_is_all_or_nothing(self):
        self.seed()
        before = self.state()
        with patch.object(self.store, '_audit', side_effect=RuntimeError('no room for the event')), self.assertRaises(RuntimeError):
            self.store.operator_revoke_legacy_keys()
        self.assertEqual(self.state(), before)


class ServiceTests(LegacyFixture):
    """R30: the key of the probe, whatever the order of the two commands."""
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'kairos-probe.key'

    def provision(self):
        return probe.provision(self.store, key_file=self.path, operator=self.admin_username())

    def admin_username(self):
        return self.sql('SELECT username FROM memory.actors WHERE id=%s', self.admin['id'])[0][0]

    def old_probe(self):
        """As a server up to 0.6.0 left it: provisioned, with an `mp_` of the kind of the others."""
        made = self.provision()
        self.sql("UPDATE memory.api_keys SET kind='legacy' WHERE id=%s", made['key_id'])
        return made['key_id'], self.path.read_text(encoding='utf-8').strip()

    def kind(self, key_id):
        return self.sql('SELECT kind FROM memory.api_keys WHERE id=%s', key_id)[0][0]

    def test_a_new_one_is_of_a_service(self):
        made = self.provision()
        self.assertEqual((made['key'], self.kind(made['key_id'])), ('created', 'service'))

    def test_provisioning_again_and_then_the_command(self):
        key_id, token = self.old_probe()
        self.make('plain')
        again = self.provision()
        self.assertEqual((again['key'], again['key_id'], self.kind(key_id)), ('reused', key_id, 'service'))
        self.assertEqual([resource for _, resource in self.sql("SELECT actor_id,resource_id FROM memory.audit_events WHERE action='key.kind_set'")], [key_id])
        self.provision()
        self.assertEqual(len(self.sql("SELECT 1 FROM memory.audit_events WHERE action='key.kind_set'")), 1, 'once: the second time it is one already')
        self.assertEqual(self.command('revoke-legacy-keys'), {'status': 'legacy_keys_revoked', 'keys_revoked': 1, 'service_keys_skipped': 0})
        self.assertTrue(self.enters(token))

    def test_the_command_first_and_then_provisioning(self):
        key_id, token = self.old_probe()
        self.make('plain')
        self.assertEqual(self.command('revoke-legacy-keys', '--dry-run')['service_keys_skipped'], 1)
        self.assertEqual(self.command('revoke-legacy-keys'), {'status': 'legacy_keys_revoked', 'keys_revoked': 1, 'service_keys_skipped': 1})
        self.assertEqual(self.events(), [(None, {'keys_revoked': 1, 'service_keys_skipped': 1})])
        self.assertTrue(self.enters(token), 'the probe goes on')
        self.assertEqual((self.provision()['key'], self.kind(key_id)), ('reused', 'service'))
        self.assertTrue(self.enters(token))

    def test_only_a_key_of_before_changes_its_kind(self):
        made = self.make('ci', kind='ci')
        from memory_platform.store_access import adopt_service_key
        with self.store.transaction() as c:
            adopt_service_key(self.store, c, self.admin, made['id'])
        self.assertEqual(self.kind(made['id']), 'ci')


if __name__ == '__main__':
    unittest.main()
