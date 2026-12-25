"""The deployment rejects unsafe secret locations before locks and subprocesses."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch


spec = importlib.util.spec_from_file_location('kairos_secret_directory', Path(__file__).parents[3] / 'scripts/deploy-memory.py')
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


UNSAFE_LOCATION = 'secrets_dir_unsafe: choose a private directory outside the repository and synchronized folders'


class SecretDirectoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.root = self.base / 'checkout'
        self.root.mkdir()

    def refuses(self, args, environment=None, message=UNSAFE_LOCATION):
        with patch.dict(os.environ, environment or {}, clear=True), \
             patch.object(deploy.subprocess, 'run') as run, \
             patch.object(deploy.Deployment, 'apply', side_effect=deploy.DeploymentError('fixture reached first phase')) as apply, \
             patch.object(deploy.Deployment, 'rollback', side_effect=deploy.DeploymentError('fixture reached rollback')) as rollback, \
             contextlib.redirect_stderr(io.StringIO()) as errors, contextlib.redirect_stdout(io.StringIO()):
            resolve = Path.resolve
            abspath = os.path.abspath

            def no_smb(operation, value, *extra, **options):
                # If an early UNC guard is removed, exercise the generic
                # resolution error without accessing a Windows network share.
                if str(value).replace('/', chr(92)).startswith(chr(92) * 2):
                    raise OSError('synthetic UNC resolution failure')
                return operation(value, *extra, **options)

            with patch.object(Path, 'resolve', lambda value, *a, **k: no_smb(resolve, value, *a, **k)), \
                 patch.object(os.path, 'abspath', lambda value: str(value) if str(value).startswith(chr(92) * 2) else abspath(value)):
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
        local_hosts = (
            'LOCALHOST', 'localhost.', '127.0.0.1', '127.0.0.2', '127.1', '0x7f000001',
            '::1', '0:0:0:0:0:0:0:1', '0--1.ipv6-literal.net', 'fixture-host', 'fixture-host.example.org',
        )
        with patch.object(deploy.socket, 'gethostname', return_value='fixture-host'), \
             patch.object(deploy.socket, 'getfqdn', return_value='fixture-host.example.org') as fqdn:
            for host in local_hosts:
                with self.subTest(host=host):
                    value = fr'\\{host}\d$\checkout\secret'
                    self.assertTrue(deploy.local_admin_share(value))
                    self.refuses(['--dry-run', '--secret-dir', value])
            fqdn.reset_mock()
            self.assertTrue(deploy.local_admin_share(r'\\127.0.0.2\C$\fixture'))
            self.assertTrue(deploy.local_admin_share(r'\\fixture-host\C$\fixture'))
            self.assertFalse(deploy.local_admin_share(r'\\remote\public\fixture'))
            fqdn.assert_not_called()
            self.assertFalse(deploy.local_admin_share(r'\\192.0.2.1\C$\fixture'))
            self.assertFalse(deploy.local_admin_share(r'\\[::1]\C$\fixture'))

        configured = chr(92) * 2 + 'virtual-machine' + chr(92) + 'e$' + chr(92) + 'fixture'
        self.refuses(['--dry-run', '--secret-dir', configured], {'COMPUTERNAME': 'virtual-machine'})

    def test_configured_sync_path_spellings_and_resolution(self):
        folder = self.base / 'synced-fixture'
        actual = self.base / 'relocated-fixture'
        alias = self.base / 'outside-alias'
        resolve = Path.resolve
        targets = {folder: actual, folder / 'key': self.base / 'away',
                   actual / 'key': self.base / 'away', alias: actual / 'key'}
        def resolve_fixture(path, *args, **kwargs):
            return targets[path] if path in targets else resolve(path, *args, **kwargs)

        with patch.object(Path, 'resolve', resolve_fixture):
            for target in (folder / 'key', actual / 'key', alias):
                with self.subTest(target=target):
                    self.refuses(['--apply', '--secret-dir', str(target)], {'OneDrive': str(folder)})

    def test_named_sync_root_rejects_lexical_and_resolved_paths(self):
        alias = self.base / 'outside-alias'
        resolve = Path.resolve
        destination = self.base / 'GoogleDrive-Fixture' / 'key'
        for lexical, resolved in ((alias, destination), (destination, alias)):
            with self.subTest(lexical=lexical), patch.object(
                    Path, 'resolve', lambda path, *a, **k: resolved if path == lexical else resolve(path, *a, **k)):
                self.refuses(['--apply', '--secret-dir', str(lexical)])

    def test_sync_root_comparison_ignores_case_but_not_siblings(self):
        self.assertTrue(deploy.inside_sync_root('X:/Sync/child', 'x:/sync'))
        self.assertFalse(deploy.inside_sync_root('X:/sync-other/key', 'X:/sync'))

    def test_checkout_absolute_and_resolved_spellings_are_checked_independently(self):
        actual = self.base / 'relocated-checkout'
        resolve = Path.resolve
        destinations = {self.root: actual, self.root / 'key': self.base / 'away', actual / 'key': self.base / 'away'}
        def resolve_fixture(path, *args, **kwargs):
            return destinations[path] if path in destinations else resolve(path, *args, **kwargs)

        with patch.object(Path, 'resolve', resolve_fixture):
            for target in (self.root / 'key', actual / 'key'):
                with self.subTest(target=target):
                    self.refuses(['--apply', '--secret-dir', str(target)])

    def test_extended_repository_paths(self):
        long_path = str(self.root / 'not-created')
        prefix = chr(92) * 2 + '?' + chr(92)
        self.assertEqual(deploy.ordinary_path(prefix + long_path), long_path)
        self.assertEqual(deploy.ordinary_path(prefix + 'UNC' + chr(92) + 'localhost'), chr(92) * 2 + 'localhost')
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
                          'google_client_secret': 'synthetic-only-google-sentinel',
                          'postgres_password': 'synthetic-only-postgres-sentinel',
                          'bootstrap_password': 'synthetic-only-bootstrap-sentinel'}
        for name, value in self.sentinels.items():
            (self.secrets / name).write_text(value, encoding='utf-8')
        (self.root / 'docker-compose.yml').write_bytes((deploy.ROOT / 'docker-compose.yml').read_bytes())
        args = SimpleNamespace(project_name='kairos-acc-test', api_port=28795, web_port=25175,
                               secret_dir=str(self.secrets), fresh=True, verify_key_file=None, embed_stub=True)
        self.instance = deploy.Deployment(args, self.root)

    def check_private(self):
        self.assertTrue(self.instance.private.is_dir())
        for path in self.instance.private.rglob('*'):
            if path.is_file():
                for secret in self.sentinels.values():
                    self.assertNotIn(secret.encode(), path.read_bytes(), path.name)

    def test_only_a_google_secret_that_is_there_requires_a_private_directory(self):
        path = self.secrets / 'google_client_secret'
        # Exercise the POSIX branch even on Windows, without changing pathlib's platform.
        directory = MagicMock()
        directory.__truediv__.return_value = path
        directory.stat.return_value.st_mode = 0o755
        with patch.object(deploy, 'os', SimpleNamespace(name='posix')), patch.object(Path, 'chmod') as chmod:
            with self.assertRaisesRegex(deploy.DeploymentError, '0700'):
                deploy.prepare_google_secret(directory)
            chmod.assert_not_called()
            path.write_bytes(b'')
            warn = Mock()
            self.assertEqual(deploy.prepare_google_secret(directory, warn), '')
        self.assertIn('chmod 700', warn.call_args.args[0])

    if os.name != 'nt':
        def test_posix_deployment_with_an_open_secrets_directory(self):
            self.instance.args.fresh = False
            self.instance.private.mkdir(parents=True)
            (self.instance.private / 'memory-platform.env').touch()
            secret = self.secrets / 'google_client_secret'
            secret.chmod(0o600)
            self.secrets.chmod(0o755)
            with patch.object(self.instance, 'run') as run, self.assertRaisesRegex(deploy.DeploymentError, '0700'):
                self.instance.prepare()
            run.assert_not_called()
            self.assertEqual(stat.S_IMODE(secret.stat().st_mode), 0o600, 'refused before any permission changes')

            effective = {'secrets': {'memory_postgres': {'file': str(self.secrets / 'postgres_password')}},
                         'volumes': {name: {'name': name} for name in self.instance.volumes}}
            for state in ('empty', 'missing'):
                secret.unlink()
                if state == 'empty':
                    secret.touch()
                for mode, warned in ((0o755, True), (0o700, False)):
                    self.secrets.chmod(mode)
                    self.instance.report.pop('warnings', None)
                    output = io.StringIO()
                    with self.subTest(state=state, mode=oct(mode)), patch.object(self.instance, 'run', return_value=json.dumps(effective)), \
                            patch.object(self.instance, 'probe', return_value=None), contextlib.redirect_stderr(output):
                        self.instance.prepare()
                        self.assertEqual('chmod 700' in output.getvalue(), warned)
                        self.assertEqual(bool(self.instance.report.get('warnings')), warned)
                        for private in (*self.sentinels.values(), str(self.secrets)):
                            self.assertNotIn(private, output.getvalue())
                        self.assertEqual(stat.S_IMODE(self.secrets.stat().st_mode), mode, 'the directory of the operator is left alone')

    def test_unusable_probe_output_is_not_evidence_of_rotation(self):
        with patch.object(self.instance, 'probe', return_value='unexpected output'), patch.object(self.instance, 'warn') as warn:
            self.instance.warn_stale_google_mount('')
        warn.assert_not_called()

    def test_google_secret_rotation_warns_only_for_a_stale_mount(self):
        self.secrets.chmod(0o700)
        self.instance.args.fresh = False
        self.instance.private.mkdir(parents=True)
        (self.instance.private / 'memory-platform.env').touch()
        current = self.sentinels['google_client_secret']
        effective = {'secrets': {'memory_postgres': {'file': str(self.secrets / 'postgres_password')}},
                     'volumes': {name: {'name': name} for name in self.instance.volumes}}
        for mounted in (current, 'previous-secret', '', None):
            digest = hashlib.sha256(mounted.encode()).hexdigest() if mounted is not None else None
            output = io.StringIO()
            self.instance.report.pop('warnings', None)
            with self.subTest(mounted=mounted), patch.object(self.instance, 'run', return_value=json.dumps(effective)), \
                    patch.object(self.instance, 'probe', return_value=digest) as probe, contextlib.redirect_stderr(output):
                self.instance.prepare()
                command = probe.call_args.args[0]
                self.assertEqual(command[-6:-1], ['exec', '-T', 'memory-api', 'python', '-c'])
                self.assertNotIn(current, repr(command))
                warning = output.getvalue()
                if mounted is not None and mounted != current:
                    self.assertRegex(warning, 'recreate.*memory-api')
                else:
                    self.assertEqual(warning, '')
                for private in (current, 'previous-secret', digest or 'no-digest'):
                    self.assertNotIn(private, warning + repr(self.instance.report))

    def test_configuration_lock_and_failure_report_contain_no_secrets(self):
        admin_spec = importlib.util.spec_from_file_location('kairos_test_prepare', deploy.ROOT / 'scripts/memory-admin.py')
        admin = importlib.util.module_from_spec(admin_spec)
        admin_spec.loader.exec_module(admin)

        def fake_process(command, **_):
            if 'prepare' in command:
                admin.prepare(command[command.index('prepare') + 1:])
            if command[-3:] == ['config', '--format', 'json']:
                self.assertNotIn(self.sentinels['google_client_secret'], repr((command, _['env'])))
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
            output = io.StringIO()
            with patch.object(deploy.subprocess, 'run', side_effect=fake_process), contextlib.redirect_stdout(output), \
                    contextlib.redirect_stderr(output), self.assertNoLogs():
                self.instance.prepare()
                secret = self.secrets / 'google_client_secret'
                self.assertEqual(secret.read_text(), self.sentinels[secret.name])
                if os.name != 'nt':
                    self.assertEqual(stat.S_IMODE(self.secrets.stat().st_mode), 0o700)
                    self.assertEqual(stat.S_IMODE(secret.stat().st_mode), 0o444)
                with self.assertRaises(deploy.DeploymentError):
                    self.instance.run(['docker', 'failed-fixture'])
                self.instance.save_report()
                self.check_private()
                self.assertNotIn(self.sentinels[secret.name], output.getvalue())
        finally:
            lock.release()

    ROUNDTRIP_TOKEN = 'mp_synthetic-roundtrip-sentinel'

    def _roundtrip(self, during=lambda: None, tools=34, indexed=True):
        """The round trip against portals that answer as the web entry does. Returns the result, the portal of the session and the one that carries the key."""
        self.instance.private.mkdir(parents=True)
        written = {}
        session, agent = Mock(headers={}), Mock()
        session.request.side_effect = lambda path, *args, **kwargs: (
            {'projects': [{'id': deploy.REHEARSAL_PROJECT_ID}]} if path == '/v1/projects' else {'id': 'fixture', 'token': self.ROUNDTRIP_TOKEN, 'csrf_token': 'fixture'})
        session.exchange.side_effect = lambda _path, _request, **kwargs: (
            (421, b'{}') if str(kwargs.get('host', '')).startswith('evil.') else (200, b'{}'))

        def answer(path, message, bearer):
            self.assertEqual((path, bearer), ('/mcp/', self.ROUNDTRIP_TOKEN))
            during()
            if message['method'] == 'initialize':
                return {'result': {'serverInfo': {'name': 'fixture-mcp'}}}
            if message['method'] == 'tools/list':
                return {'result': {'tools': [{'name': name} for name in ['remember', 'search', 'event_status', *map(str, range(tools - 3))]]}}
            name, arguments = message['params']['name'], message['params']['arguments']
            if name == 'remember':
                written.update(arguments['event'])
                return {'result': {'structuredContent': {'event_id': written['event_id']}}}
            self.assertEqual(name, 'search')
            self.assertIn(arguments['q'], written['payload']['title'])
            return {'result': {'structuredContent': {'items': [{'item_id': written['item_id'], 'ref': 'fixture-ref', 'layer': 'fixture'}] if indexed else []}}}

        agent.request.side_effect = answer
        spy = [{'chat_calls': 0, 'embed_calls': 0}, {'chat_calls': 0, 'embed_calls': 1}]
        with patch.object(deploy, 'Portal', side_effect=[session, agent]), patch.object(self.instance, 'enter_isolated') as enter, \
             patch.object(self.instance, 'spy_report', side_effect=spy), patch.object(deploy.time, 'sleep'), \
             patch.object(deploy.time, 'monotonic', side_effect=range(0, 1000, 50)), contextlib.redirect_stdout(io.StringIO()) as output:
            try:
                return self.instance.run_roundtrip(), session, agent
            finally:
                enter.assert_called_once_with(session)  # the portal with the session is not the one that carries the key
                session.request.assert_any_call('/v1/keys/fixture', method='DELETE')
                session.logout.assert_called_once_with()
                self.assertNotIn(self.ROUNDTRIP_TOKEN, output.getvalue())

    def test_roundtrip_writes_and_finds_an_observation_with_its_key_and_without_the_session(self):
        result, _, agent = self._roundtrip()
        self.assertEqual((result['server'], result['tools'], result['found_ref'], result['embed_calls']), ('fixture-mcp', 34, 'fixture-ref', 1))
        self.assertNotIn(self.ROUNDTRIP_TOKEN, json.dumps(result))
        agent.login.assert_not_called()
        agent.enter.assert_not_called()

    def test_roundtrip_key_is_never_written_to_disk(self):
        def on_disk():
            return [path for path in self.root.parent.rglob('*') if path.is_file() and self.ROUNDTRIP_TOKEN.encode() in path.read_bytes()]
        seen = []
        self._roundtrip(during=lambda: seen.append(on_disk()))
        self.assertGreaterEqual(len(seen), 4)
        self.assertEqual([found for found in seen if found] + on_disk(), [])

    def test_roundtrip_fails_without_the_34_tools_or_without_the_observation(self):
        for changes, message in (({'tools': 33}, 'listed 33 tools'), ({'indexed': False}, 'was not found by search')):
            with self.subTest(changes=changes), self.assertRaisesRegex(deploy.DeploymentError, message):
                self._roundtrip(**changes)
            self.instance.private.rmdir()

if __name__ == '__main__':
    unittest.main()
