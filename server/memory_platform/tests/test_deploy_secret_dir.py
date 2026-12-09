"""The deployment rejects unsafe secret locations before locks and subprocesses."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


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

    def refuses(self, args, environment=None):
        with patch.dict(os.environ, environment or {}, clear=True), \
             patch.object(deploy.subprocess, 'run') as run, \
             patch.object(deploy.Deployment, 'apply', side_effect=deploy.DeploymentError('fixture reached first phase')) as apply, \
             patch.object(deploy.Deployment, 'rollback', side_effect=deploy.DeploymentError('fixture reached rollback')) as rollback, \
             contextlib.redirect_stderr(io.StringIO()) as errors, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:
                deploy.main(args, self.root)
            self.assertNotEqual(stopped.exception.code, 0)
        self.assertIn('secrets_dir_unsafe', errors.getvalue())
        run.assert_not_called()
        apply.assert_not_called()
        rollback.assert_not_called()
        self.assertFalse((self.root / '.private').exists())

    def test_explicit_repository_path_is_rejected_by_dry_run_apply_and_rollback(self):
        for command in (['--dry-run'], ['--apply', '--fresh'], ['--apply', '--rollback']):
            with self.subTest(command=command):
                self.refuses([*command, '--secret-dir', str(self.root / 'secrets')])

    def test_detects_sync_roots_in_windows_macos_and_linux_forms(self):
        for path in (r'X:\Users\alice\ONEDRIVE - Example\secret', r'\\server\Dropbox\secret',
                     r'\\server\share\GOOGLEDRIVE\secret', 'C:/Users/alice/My Drive/secrets',
                     '/Users/alice/Library/Mobile Documents/team/secrets', '/Users/alice/iCloudDrive/secrets',
                     '/home/alice/Google Drive/secrets', '/home/alice/Dropbox/secrets'):
            with self.subTest(path=path):
                self.refuses(['--apply', '--fresh', '--secret-dir', path])

    def test_config_and_custom_onedrive_roots_are_checked(self):
        external = self.base / 'arbitrary-sync-root'
        (self.root / '.env').write_text(f'MEMORY_SECRETS_DIR={(external / "secrets").as_posix()}\n', encoding='utf-8')
        for variable in ('OneDrive', 'OneDriveCommercial'):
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


if __name__ == '__main__':
    unittest.main()
