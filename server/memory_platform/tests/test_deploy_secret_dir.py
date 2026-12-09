"""The deployment rejects unsafe secret locations before locks and subprocesses."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


spec = importlib.util.spec_from_file_location('kairos_secret_directory', Path(__file__).parents[3] / 'scripts/deploy-memory.py')
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class SecretDirectoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / 'checkout'
        self.root.mkdir()

    def refuses(self, args, environment=None, message='secrets_dir_unsafe'):
        with patch.dict(os.environ, environment or {}, clear=True), \
             patch.object(deploy.subprocess, 'run') as run, \
             patch.object(deploy.Deployment, 'apply', side_effect=deploy.DeploymentError('fixture reached first phase')) as apply, \
             patch.object(deploy.Deployment, 'rollback', side_effect=deploy.DeploymentError('fixture reached rollback')) as rollback, \
             contextlib.redirect_stderr(io.StringIO()) as errors, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:
                deploy.main(args, self.root)
            self.assertNotEqual(stopped.exception.code, 0)
        self.assertIn(message, errors.getvalue())
        run.assert_not_called()
        apply.assert_not_called()
        rollback.assert_not_called()
        self.assertFalse((self.root / '.private').exists())

    def test_explicit_repository_path_is_rejected_by_dry_run_apply_and_rollback(self):
        for command in (['--dry-run'], ['--apply', '--fresh'], ['--apply', '--rollback']):
            with self.subTest(command=command):
                self.refuses([*command, '--secret-dir', str(self.root / 'secrets')])

    def test_explicit_directory_cannot_override_configured_directory(self):
        configured = self.base / 'configured-secrets'
        requested = self.base / 'requested-secrets'
        (self.root / '.env').write_text(f'MEMORY_SECRETS_DIR={configured.as_posix()}\n', encoding='utf-8')
        self.refuses(['--dry-run', '--secret-dir', str(requested)],
                     message='--secret-dir differs from existing configuration')

    def test_roundtrip_rejects_checkout_directory_before_portal_login(self):
        unsafe = self.root / 'roundtrip-secret'
        with patch.object(deploy, 'Portal', side_effect=deploy.DeploymentError('fixture reached portal')) as portal:
            with self.assertRaisesRegex(deploy.DeploymentError, 'secrets_dir_unsafe'):
                deploy.roundtrip('http://127.0.0.1:25175', 'fixture-password', unsafe, self.root)
        portal.assert_not_called()
        self.assertFalse(unsafe.exists())

    def test_detects_sync_roots_in_windows_macos_and_linux_forms(self):
        for path in (r'X:\Users\alice\ONEDRIVE - Example\secret', r'\\server\Dropbox\secret',
                     r'\\server\share\GOOGLEDRIVE\secret', 'C:/Users/alice/My Drive/secrets',
                     '/Users/alice/Library/Mobile Documents/team/secrets', '/Users/alice/iCloudDrive/secrets',
                     '/home/alice/Google Drive/secrets', '/home/alice/Dropbox/secrets',
                     '/home/alice/OneDrive/secrets', '/home/alice/OneDrive-Team/secrets',
                     '/home/alice/Dropbox (Team)/secrets', '/home/alice/Dropbox-Team/secrets',
                     '/home/alice/iCloud Drive/secrets', '/home/alice/Mobile Documents/secrets',
                     '/home/alice/Mi unidad/secrets', '/home/alice/Shared drives/secrets',
                     '/home/alice/Unidades compartidas/secrets', '/home/alice/GoogleDrive-Team/secrets',
                     '/home/alice/Google Drive-Team/secrets', '/home/alice/Library/CloudStorage/Other/secrets'):
            with self.subTest(path=path):
                self.refuses(['--apply', '--fresh', '--secret-dir', path])

    def test_config_and_custom_onedrive_roots_are_checked(self):
        external = self.base / 'arbitrary-sync-root'
        (self.root / '.env').write_text(f'MEMORY_SECRETS_DIR={(external / "secrets").as_posix()}\n', encoding='utf-8')
        for variable in ('OneDrive', 'OneDriveCommercial', 'OneDriveConsumer'):
            with self.subTest(variable=variable):
                self.refuses(['--apply'], {variable: str(external)})
        self.refuses(['--apply'], {'MEMORY_SECRETS_DIR': str(self.root / 'unsafe')})

    def test_a_link_into_the_repo_is_rejected_before_locking(self):
        alias = self.base / 'alias'
        destination = self.root / 'secret'
        destination.mkdir()
        if os.name == 'nt':
            resolve = Path.resolve
            with patch.object(Path, 'resolve', lambda self, *args, **kwargs: destination if self == alias else resolve(self, *args, **kwargs)):
                self.refuses(['--apply', '--secret-dir', str(alias)])
        else:
            alias.symlink_to(destination, target_is_directory=True)
            self.refuses(['--apply', '--secret-dir', str(alias)])

    def test_dropbox_configured_roots(self):
        for variable in ('LOCALAPPDATA', 'APPDATA'):
            with self.subTest(variable=variable):
                profile = self.base / variable
                info = profile / 'Dropbox' / 'info.json'
                info.parent.mkdir(parents=True)
                location = self.base / 'relocated'
                info.write_text(json.dumps({'business': {'path': str(location)}}), encoding='utf-8')
                with patch.object(deploy, '_is_windows', True):
                    self.refuses(['--apply', '--secret-dir', str(location / 'secret')], {variable: str(profile)})

    def test_local_administrative_unc_paths(self):
        for host in ('localhost', '127.0.0.1', '::1', deploy.socket.gethostname()):
            with self.subTest(host=host):
                self.refuses(['--dry-run', '--secret-dir', fr'\\{host}\C$\checkout\secret'])

    def test_extended_repository_paths(self):
        long_path = str(self.root / 'not-created')
        self.refuses(['--dry-run', '--secret-dir', '\\\\?\\' + long_path])
        self.refuses(['--dry-run', '--secret-dir', r'\\?\UNC\localhost\C$\checkout\secret'])

    def test_checks_checkout_identity_through_existing_ancestor(self):
        alias = self.base / 'different-name'
        alias.mkdir()
        samefile = os.path.samefile

        def identity(left, right):
            return True if left == alias and right == self.root else samefile(left, right)

        with patch.object(deploy.os.path, 'samefile', side_effect=identity):
            self.refuses(['--dry-run', '--secret-dir', str(alias / 'not-created')])

    def test_lexical_checkout_path_pointing_outside(self):
        destination = self.base / 'outside'
        destination.mkdir()
        alias = self.root / 'alias'
        try:
            alias.symlink_to(destination, target_is_directory=True)
        except OSError:
            # Exercise the same lexical check on Windows without symlink privileges.
            resolve = Path.resolve
            with patch.object(Path, 'resolve', lambda self, *a, **k: destination if self == alias else resolve(self, *a, **k)):
                self.refuses(['--apply', '--secret-dir', str(alias)])
        else:
            self.refuses(['--apply', '--secret-dir', str(alias)])

    def test_admin_prepare_rejects_before_writing(self):
        admin_spec = importlib.util.spec_from_file_location('test_memory_admin', Path(__file__).parents[3] / 'scripts/memory-admin.py')
        admin = importlib.util.module_from_spec(admin_spec)
        admin_spec.loader.exec_module(admin)
        output = self.base / 'config.env'
        for destination in (self.root / 'inside', self.base / 'Dropbox-X' / 'private'):
            with self.subTest(destination=destination), patch.object(admin, 'ROOT', self.root), \
                 patch.object(admin.secrets, 'token_urlsafe', return_value='synthetic-profile-test-token'), \
                 contextlib.redirect_stderr(io.StringIO()) as errors, contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit):
                    admin.prepare(['--secret-dir', str(destination), '--env-output', str(output)])
                self.assertIn('secrets_dir_unsafe', errors.getvalue())
                self.assertFalse(destination.exists())
                self.assertFalse(output.exists())

    def test_external_path_from_a_checkout_in_onedrive_is_accepted(self):
        self.root = self.base / 'OneDrive - Example' / 'checkout'
        self.root.mkdir(parents=True)
        external = self.base / 'docker-secrets' / 'kairos'
        with patch.dict(os.environ, {}, clear=True), patch.object(deploy.subprocess, 'run') as run, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(deploy.main(['--dry-run', '--secret-dir', str(external)], self.root), 0)
        run.assert_not_called()
        self.assertFalse(external.exists())

    def test_removing_the_validation_breaks_the_same_oracle(self):
        with patch.object(deploy, 'validate_secret_dir', side_effect=lambda path, *_: Path(path), create=True):
            with self.assertRaises(AssertionError):
                self.refuses(['--dry-run', '--secret-dir', str(self.root / 'secrets')])


class PrivateSurfaceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        work = Path(temporary.name).resolve()
        self.root, self.secrets = work / 'checkout', work / 'secrets'
        self.root.mkdir()
        self.secrets.mkdir()
        self.sentinels = {'dsn': 'synthetic-only-dsn-sentinel',
                          'postgres_password': 'synthetic-only-postgres-sentinel',
                          'bootstrap_password': 'synthetic-only-bootstrap-sentinel'}
        for name, value in self.sentinels.items():
            (self.secrets / name).write_text(value, encoding='utf-8')
        (self.root / 'docker-compose.yml').write_bytes((deploy.ROOT / 'docker-compose.yml').read_bytes())
        args = SimpleNamespace(project_name='kairos-acc-test', api_port=28795, web_port=25175,
                               secret_dir=str(self.secrets), fresh=True, verify_key_file=None, embed_stub=True)
        self.instance = deploy.Deployment(args, self.root)

    def check_private(self, extra=()):
        self.assertTrue(self.instance.private.is_dir())
        for path in self.instance.private.rglob('*'):
            if path.is_file():
                for secret in (*self.sentinels.values(), *extra):
                    self.assertNotIn(secret.encode(), path.read_bytes(), path.name)

    def test_configuration_lock_and_failure_report_contain_no_secrets(self):
        admin_spec = importlib.util.spec_from_file_location('kairos_test_prepare', deploy.ROOT / 'scripts/memory-admin.py')
        admin = importlib.util.module_from_spec(admin_spec)
        admin_spec.loader.exec_module(admin)

        def fake_process(command, **_):
            if 'prepare' in command:
                admin.prepare(command[command.index('prepare') + 1:])
            if command[-3:] == ['config', '--format', 'json']:
                self.assertEqual(_['env']['MEMORY_SECRETS_DIR'], self.secrets.as_posix())
                payload = {'secrets': {'memory_postgres': {'file': str(self.secrets / 'postgres_password')}},
                           'volumes': {str(i): {'name': name} for i, name in enumerate(self.instance.volumes)}}
                return SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr='')
            if command[-1] == 'failed-fixture':
                return SimpleNamespace(returncode=1, stdout='', stderr=' '.join(self.sentinels.values()))
            return SimpleNamespace(returncode=0, stdout='', stderr='')

        lock = deploy.DeployLock(self.instance.private, self.instance.project)
        lock.acquire()
        try:
            with patch.object(deploy.subprocess, 'run', side_effect=fake_process), contextlib.redirect_stdout(io.StringIO()):
                self.instance.prepare()
                with self.assertRaises(deploy.DeploymentError):
                    self.instance.run(['docker', 'failed-fixture'])
                self.instance.save_report()
                self.check_private()
        finally:
            lock.release()

    def _check_roundtrip_key(self, check_mode=False):
        token = 'mp_synthetic-roundtrip-sentinel'
        self.instance.private.mkdir(parents=True)
        portal = Mock()
        portal.request.side_effect = lambda path, *args, **kwargs: (
            {'projects': [{'id': deploy.REHEARSAL_PROJECT_ID}]} if path == '/v1/projects' else {'id': 'fixture', 'token': token})
        portal.exchange.side_effect = lambda _path, _request, **kwargs: (
            (421, b'{}') if str(kwargs.get('host', '')).startswith('evil.') else (200, b'{}'))

        def client_start(_root, _origin, key_file):
            self.assertEqual(key_file.read_text(encoding='utf-8').strip(), token)
            self.assertFalse(key_file.is_relative_to(self.root))
            self.check_private((token,))
            if check_mode:
                self.assertEqual(stat.S_IMODE(key_file.stat().st_mode), 0o600)
            raise deploy.DeploymentError('fixture reached CLI')

        with patch.object(deploy, 'Portal', return_value=portal), patch.object(deploy, 'CliBridge', side_effect=client_start), \
             patch.object(self.instance, 'spy_report', return_value={'chat_calls': 0, 'embed_calls': 0}):
            with self.assertRaisesRegex(deploy.DeploymentError, 'fixture reached CLI'):
                self.instance.run_roundtrip()
        self.check_private((token,))

    def test_roundtrip_key_is_outside_private_even_while_the_client_holds_it(self):
        self._check_roundtrip_key()

    @unittest.skipUnless(os.name == 'posix', 'temporary key mode requires POSIX file permissions')
    def test_roundtrip_key_has_private_mode_while_the_client_holds_it(self):
        previous_umask = os.umask(0o022)
        try:
            self._check_roundtrip_key(check_mode=True)
        finally:
            os.umask(previous_umask)


if __name__ == '__main__':
    unittest.main()
