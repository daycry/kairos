"""The first start of the standalone package (B5 and C1, C2 of the closing review of Initiative 4): `first_run.prepare()`, `first_run.setup()` with its route
`/setup/finish`, and the settings of `stack.py` and `bundle.py` around them. No container, no database: every path lives in a temporary folder and the store is a
double."""
import contextlib
import hashlib
import io
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import importlib.util
import json
import re
import stat
import tempfile
import unittest
from unittest.mock import MagicMock, call, patch

import uvicorn
import yaml
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = 'http://localhost:5173'
PASSWORD = 'synthetic-pass-01'  # synthetic, 17 characters


def module(name):
    file = ROOT/'packaging'/'standalone'/(name + '.py')
    spec = importlib.util.spec_from_file_location('standalone_first_run_'+name, file)
    target = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(target)
    return target


class Volumes(unittest.TestCase):
    """The volumes of the stack as folders of a temporary directory, and the calls that change owners and modes recorded instead of made (no root here)."""

    def setUp(self):
        self.first_run = module('first_run')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for name in ('state', 'provider', 'pg', 'database', 'tmp'):
            (root/name).mkdir()
        self.root = root
        paths = dict(STATE=root/'state', PRIVATE=root/'provider', READY=root/'state'/'installed.json', PENDING=root/'state'/'installing.json',
                     CODE=root/'tmp'/'kairos-setup-code', PG_PASSWORD=root/'pg'/'password', DSN=root/'database'/'dsn')
        for name, value in paths.items():
            patcher = patch.object(self.first_run, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.calls = []
        for name in ('chown', 'chmod', 'fchmod', 'fchown'):
            patcher = patch.object(self.first_run.os, name, create=True,
                                   side_effect=lambda *args, name=name, **options: self.calls.append((name, *args, *options.items())))
            patcher.start()
            self.addCleanup(patcher.stop)

    def path(self, name):
        return getattr(self.first_run, name)

    def stats(self, folders, files=()):
        """`os.stat` and `os.lstat` of the module as root would see them: each folder of `folders` with uid 0 and that mode, each file of `files` (path -> (uid, mode,
        links)) as a regular file, and the rest real (no root here, and Windows reports every uid as 0)."""
        real_stat, real_lstat, files = os.stat, os.lstat, dict(files)

        def answer(real):
            def stat_of(path, *args, **options):
                path = Path(path)
                if path in folders:
                    return SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | folders[path], st_nlink=1)
                if path in files:
                    uid, mode, links = files[path]
                    return SimpleNamespace(st_uid=uid, st_mode=stat.S_IFREG | mode, st_nlink=links)
                return real(path, *args, **options)
            return stat_of
        return patch.multiple(self.first_run.os, stat=answer(real_stat), lstat=answer(real_lstat))

    def mark(self):
        """The mark of a complete seal, as `seal_state` leaves it."""
        mark = self.path('STATE')/self.first_run.SEAL_MARK
        mark.write_text('sealed\n')
        return mark


class PrepareTests(Volumes):
    def test_a_fresh_set_of_volumes_gets_a_random_database_password_and_its_dsn(self):
        self.first_run.prepare()
        password = self.path('PG_PASSWORD').read_text()
        self.assertRegex(password, r'^[a-f0-9]{64}$')
        self.assertEqual(self.path('DSN').read_text(), f'postgresql://memory:{password}@memory-postgres:5432/agent_memory')
        self.assertEqual([call[2:] for call in self.calls if call[0] == 'fchown'], [(999, 999), (10001, 10001)], 'the password belongs to postgres, the dsn to the runtime')
        self.assertIn(('chown', self.path('STATE'), 10001, 10001), self.calls)
        self.assertEqual([call for call in self.calls if call[1] == self.path('PRIVATE')],
                         [('chown', self.path('PRIVATE'), 0, 10001), ('chmod', self.path('PRIVATE'), 0o700), ('chown', self.path('PRIVATE'), 10001, 10001)],
                         'not installed: the setup can write the provider volume')

    def test_a_second_start_keeps_the_password_and_the_dsn(self):
        self.first_run.prepare()
        password, dsn = self.path('PG_PASSWORD').read_text(), self.path('DSN').read_text()
        self.first_run.prepare()
        self.assertEqual((self.path('PG_PASSWORD').read_text(), self.path('DSN').read_text()), (password, dsn))

    def test_a_missing_database_password_with_any_other_volume_left_stops_the_start(self):
        for leftover in ('DSN', 'PENDING', 'READY'):
            with self.subTest(leftover=leftover):
                self.path(leftover).write_text('{}')
                with self.assertRaises(SystemExit) as stop:
                    self.first_run.prepare()
                self.assertIn('Missing PostgreSQL volume', str(stop.exception))
                self.assertFalse(self.path('PG_PASSWORD').exists())
                self.path(leftover).unlink()

    def test_a_password_that_is_not_64_hex_digits_or_a_dsn_of_another_password_stops_the_start(self):
        good = 'a' * 64
        for password, dsn in (('A' * 64, None), ('a' * 63, None), ('a' * 64 + '\n', None), ("a' OR '1", None),
                              (good, f'postgresql://memory:{"b" * 64}@memory-postgres:5432/agent_memory'),
                              (good, f'postgresql://memory:{good}@elsewhere:5432/agent_memory')):
            with self.subTest(password=password, dsn=dsn):
                self.path('PG_PASSWORD').write_text(password)
                self.path('DSN').unlink(missing_ok=True)
                if dsn:
                    self.path('DSN').write_text(dsn)
                with self.assertRaises(SystemExit) as stop:
                    self.first_run.prepare()
                self.assertIn('Inconsistent database volumes', str(stop.exception))
        self.path('PG_PASSWORD').write_text(good)
        self.path('DSN').unlink()
        self.first_run.prepare()
        self.assertEqual(self.path('DSN').read_text(), f'postgresql://memory:{good}@memory-postgres:5432/agent_memory')

    def test_once_installed_the_provider_volume_is_sealed_read_only_for_the_runtime(self):
        # C1: memory-api keeps the mount of the provider volume (Compose cannot drop it after the setup), so the start after the setup takes its writes away.
        self.first_run.prepare()
        self.path('READY').write_text('{}')
        settings = self.path('PRIVATE')/'generation.json'
        settings.write_text('{}')
        self.calls.clear()
        self.first_run.prepare()
        private = [call for call in self.calls if call[1] in (self.path('PRIVATE'), settings)]
        self.assertEqual(private, [('chown', self.path('PRIVATE'), 0, 10001, ('follow_symlinks', False)), ('chmod', self.path('PRIVATE'), 0o550),
                                   ('chown', settings, 0, 10001, ('follow_symlinks', False)), ('chmod', settings, 0o440)],
                         'root owns it (first) and the runtime group only reads it')
        state = [call for call in self.calls if call[1] in (self.path('STATE'), self.path('READY'))]
        self.assertEqual(state, [('chown', self.path('STATE'), 0, 10001, ('follow_symlinks', False)), ('chmod', self.path('STATE'), 0o555),
                                 ('chown', self.path('READY'), 0, 10001, ('follow_symlinks', False)), ('chmod', self.path('READY'), 0o444)],
                         'T-100 S2-1: the settings volume is sealed too and the start never hands it back to the runtime')

    def test_sealed_volumes_without_their_settings_are_not_reopened(self):
        # T-100 S2-1: the runtime (or anyone) removing installed.json must not make the next start reopen the provider and settings volumes to the runtime.
        self.first_run.prepare()
        real = os.stat
        for name in ('STATE', 'PRIVATE'):
            with self.subTest(sealed=name), patch.object(self.first_run.os, 'stat', lambda path, *args, name=name, **options: (
                    SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | 0o555) if Path(path) == self.path(name) else real(path, *args, **options))):
                self.calls.clear()
                with self.assertRaises(SystemExit) as stop:
                    self.first_run.prepare()
                self.assertIn('already installed', str(stop.exception))
                self.assertEqual([call for call in self.calls if call[1] in (self.path('STATE'), self.path('PRIVATE'))], [], 'nothing is reopened')


class SealTests(Volumes):
    """C2 of the second closing round: until `seal_provider` takes the folder, the runtime owns it and may have left anything in place of `generation.json`."""

    def setUp(self):
        super().setUp()
        self.settings = self.path('PRIVATE')/'generation.json'
        self.victim = self.root/'pg'/'password'
        self.victim.write_text('v' * 64)

    def assert_refused(self):
        with self.assertRaises(SystemExit) as stop:
            self.first_run.seal_provider()
        self.assertIn('generation.json is not a regular file', str(stop.exception))
        self.assertEqual(self.calls, [('chown', self.path('PRIVATE'), 0, 10001, ('follow_symlinks', False)), ('chmod', self.path('PRIVATE'), 0o550)],
                         'the folder is sealed anyway and nothing touches the planted entry or what it points to')

    def test_a_link_in_place_of_the_settings_is_refused_and_its_target_keeps_its_owner_and_mode(self):
        # The probe of the review: a link to /pg/password became root:10001 0440, readable by the runtime.
        try:
            os.symlink(self.victim, self.settings)
        except OSError:
            self.skipTest('this account cannot create symbolic links')
        self.assert_refused()

    def test_a_dangling_link_in_place_of_the_settings_is_refused(self):
        try:
            os.symlink(self.root/'pg'/'missing', self.settings)
        except OSError:
            self.skipTest('this account cannot create symbolic links')
        self.assert_refused()

    def test_a_hard_link_in_place_of_the_settings_is_refused(self):
        os.link(self.victim, self.settings)
        self.assert_refused()

    def test_a_folder_in_place_of_the_settings_is_refused(self):
        self.settings.mkdir()
        self.assert_refused()

    def test_without_settings_only_the_folder_is_sealed(self):
        self.first_run.seal_provider()
        self.assertEqual(self.calls, [('chown', self.path('PRIVATE'), 0, 10001, ('follow_symlinks', False)), ('chmod', self.path('PRIVATE'), 0o550)])

    def test_sealed_means_owned_by_root_and_written_by_nobody(self):
        real = os.stat
        mark = self.mark()

        def fake(uid, mode):
            return lambda path, *args, **options: (SimpleNamespace(st_uid=uid, st_mode=stat.S_IFDIR | mode) if Path(path) in (self.path('PRIVATE'), self.path('STATE'))
                                                   else real(path, *args, **options))
        for uid, mode, expected in ((0, 0o550, True), (0, 0o500, True), (10001, 0o500, False), (0, 0o750, False), (0, 0o570, False), (0, 0o552, False)):
            with self.subTest(uid=uid, mode=oct(mode)), patch.object(self.first_run.os, 'stat', fake(uid, mode)), self.stats({}, {mark: (0, 0o444, 1)}):
                self.assertIs(self.first_run.sealed(), expected)


class StateSealTests(Volumes):
    """T-100 S2-1: after the setup the settings volume, whose installed.json becomes the environment of api and worker, is sealed like the provider volume."""

    def setUp(self):
        super().setUp()
        self.victim = self.root/'pg'/'password'
        self.victim.write_text('v' * 64)

    def test_root_takes_the_settings_volume_and_every_file_in_it(self):
        self.path('READY').write_text('{}')
        (self.path('STATE')/'origin').write_text(ORIGIN + '\n')
        self.first_run.seal_state()
        state, ready, origin = self.path('STATE'), self.path('READY'), self.path('STATE')/'origin'
        self.assertEqual(self.calls[:6], [('chown', state, 0, 10001, ('follow_symlinks', False)), ('chmod', state, 0o555),
                                          ('chown', ready, 0, 10001, ('follow_symlinks', False)), ('chmod', ready, 0o444),
                                          ('chown', origin, 0, 10001, ('follow_symlinks', False)), ('chmod', origin, 0o444)],
                         'root owns it first; nobody writes it and the web proxy (another uid) still reads it')
        self.assertEqual([call[0::2] for call in self.calls[6:]], [('fchmod', 0o444), ('fchown', 0)], 'then, last, the mark of a complete seal: root, read-only')
        self.assertEqual((state/self.first_run.SEAL_MARK).read_text(), 'sealed\n')

    def test_the_mark_is_removed_first_and_a_seal_that_stops_halfway_leaves_none(self):
        # fix2 of T-100: a mark the runtime planted counts for nothing, and an entry swapped while the folder still was the runtime's stops the seal without a mark
        self.path('READY').write_text('{}')
        mark = self.mark()
        chmod = self.first_run.os.chmod

        def late_swap(path, mode, *args, **options):
            chmod(path, mode, *args, **options)
            if Path(path) == self.path('STATE'):
                (self.path('STATE')/'late').mkdir()
        with patch.object(self.first_run.os, 'chmod', side_effect=late_swap):
            with self.assertRaises(SystemExit) as stop:
                self.first_run.seal_state()
        self.assertIn('late is not a regular file', str(stop.exception))
        self.assertFalse(mark.exists(), 'no mark: sealed() stays False')
        self.assertNotIn(self.path('READY'), [call[1] for call in self.calls], 'no entry was sealed')

    def assert_refused(self, entry, job=None):
        # fix2 of T-100 (probe_seal.py): the entries are checked before anything is sealed; a planted one left /state sealed and sealed() true with installed.json
        # still the runtime's
        self.path('READY').write_text('{}')
        with self.assertRaises(SystemExit) as stop:
            (job or self.first_run.seal_state)()
        self.assertIn('not a regular file', str(stop.exception))
        self.assertEqual(self.calls, [], 'nothing is sealed: neither the folder nor any entry')
        mark = self.path('STATE')/self.first_run.SEAL_MARK
        self.assertFalse(os.path.lexists(mark))
        folders = {self.path('STATE'): 0o555, self.path('PRIVATE'): 0o550}
        with self.stats(folders, {self.path('READY'): (0, 0o444, 1)}):
            self.assertIs(self.first_run.sealed(), False, 'even with both folders as a seal leaves them: there is no mark')
        self.calls.clear()

    def test_a_link_a_hard_link_or_a_folder_in_the_settings_volume_is_refused(self):
        entry = self.path('STATE')/'origin'
        os.link(self.victim, entry)
        self.assert_refused(entry)
        entry.unlink()
        entry.mkdir()
        self.assert_refused(entry)
        self.assert_refused(entry, self.first_run.seal)  # the seal job: the provider volume is not sealed either

    def test_a_symbolic_link_in_the_settings_volume_is_refused(self):
        entry = self.path('STATE')/'origin'
        try:
            os.symlink(self.victim, entry)
        except OSError:
            self.skipTest('this account cannot create symbolic links')
        self.assert_refused(entry)

    def test_the_seal_job_seals_both_volumes(self):
        with patch.object(self.first_run, 'seal_provider') as provider, patch.object(self.first_run, 'seal_state') as state:
            self.first_run.seal()
        provider.assert_called_once_with()
        state.assert_called_once_with()

    def test_sealed_needs_both_volumes(self):
        real = os.stat

        def fake(*roots):
            return lambda path, *args, **options: (SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | 0o550) if Path(path) in roots
                                                   else real(path, *args, **options))
        mark = self.mark()
        for roots, expected in (((self.path('PRIVATE'),), False), ((self.path('STATE'),), False), ((self.path('PRIVATE'), self.path('STATE')), True)):
            with self.subTest(roots=roots), patch.object(self.first_run.os, 'stat', fake(*roots)), self.stats({}, {mark: (0, 0o444, 1)}):
                self.assertIs(self.first_run.sealed(), expected)

    def test_sealed_needs_the_mark_and_every_file_sealed(self):
        # fix2 of T-100: the folders alone said nothing of the files in them
        folders = {self.path('STATE'): 0o555, self.path('PRIVATE'): 0o550}
        ready, origin, settings = self.path('READY'), self.path('STATE')/'origin', self.path('PRIVATE')/'generation.json'
        mark = self.path('STATE')/self.first_run.SEAL_MARK
        for path in (ready, origin, settings):
            path.write_text('{}')
        files = {ready: (0, 0o444, 1), origin: (0, 0o444, 1), settings: (0, 0o440, 1)}
        with self.stats(folders, files):
            self.assertIs(self.first_run.sealed(), False, 'no mark')
        self.mark()
        sealed = {**files, mark: (0, 0o444, 1)}
        with self.stats(folders, sealed):
            self.assertIs(self.first_run.sealed(), True)
        for path, value, why in ((ready, (10001, 0o444, 1), 'installed.json of the runtime'), (origin, (0, 0o644, 1), 'origin writable'),
                                 (ready, (0, 0o464, 1), 'installed.json writable by the runtime group'), (settings, (0, 0o460, 1), 'provider settings writable'),
                                 (ready, (0, 0o444, 2), 'a hard link'), (mark, (10001, 0o444, 1), 'a mark the runtime planted'), (mark, (0, 0o644, 1), 'a writable mark')):
            with self.subTest(why), self.stats(folders, {**sealed, path: value}):
                self.assertIs(self.first_run.sealed(), False)
        planted = self.path('STATE')/'planted'
        planted.mkdir()
        with self.stats({**folders, planted: 0o555}, sealed):
            self.assertIs(self.first_run.sealed(), False, 'a folder in the settings volume, though root owns it and nobody writes it')


class MainTests(Volumes):
    """C1 of the second closing round: the setup ends, a root job seals the provider volume and only then does the API become the regular application."""

    def test_the_seal_job_waits_for_the_setup_and_then_seals_the_provider_volume(self):
        order = []
        with patch.object(self.first_run.time, 'sleep', side_effect=lambda _: order.append('sleep') or self.path('READY').write_text('{}')), \
                patch.object(self.first_run, 'seal', side_effect=lambda: order.append(('seal', self.path('READY').exists()))):
            self.first_run.main('seal')
        self.assertEqual(order, ['sleep', ('seal', True)])

    def test_the_api_starts_only_once_the_provider_volume_is_sealed(self):
        self.path('READY').write_text(json.dumps({'MEMORY_ALLOWED_ORIGINS': ORIGIN, 'OTHER': 'x'}))
        steps = MagicMock()
        with patch.dict(os.environ), patch.object(self.first_run, 'sealed', side_effect=[False, False, True]) as sealed, \
                patch.object(self.first_run.time, 'sleep') as sleep, patch.object(self.first_run.os, 'execv', create=True) as execv:
            steps.attach_mock(sealed, 'sealed')
            steps.attach_mock(sleep, 'sleep')
            steps.attach_mock(execv, 'execv')
            self.first_run.main('api')
            self.assertEqual(os.environ['MEMORY_ALLOWED_ORIGINS'], ORIGIN)
            self.assertNotIn('OTHER', os.environ)
        self.assertEqual(steps.mock_calls, [call.sealed(), call.sleep(1), call.sealed(), call.sleep(1), call.sealed(),
                                            call.execv(sys.executable, [sys.executable, '-m', 'memory_platform.app'])])

    def test_only_the_five_settings_of_the_setup_become_the_environment(self):
        # T-100 S2-1: a closed list; anything else in installed.json is ignored with a warning.
        settings, _ = self.first_run.configuration({'provider': 'off'}, ORIGIN)
        self.assertEqual(sorted(settings), sorted(self.first_run.SETTINGS))
        self.assertEqual(len(self.first_run.SETTINGS), 5)
        self.path('READY').write_text(json.dumps(dict(settings, MEMORY_TRUSTED_PROXIES='0.0.0.0/0', MEMORY_RATE_LIMIT='0')))
        stderr = io.StringIO()
        with patch.dict(os.environ, {'MEMORY_TRUSTED_PROXIES': '10.0.0.2/32'}), contextlib.redirect_stderr(stderr), \
                patch.object(self.first_run.os, 'execv', create=True):
            self.first_run.main('worker')
            self.assertEqual({k: os.environ[k] for k in settings}, settings)
            self.assertEqual(os.environ['MEMORY_TRUSTED_PROXIES'], '10.0.0.2/32')
            self.assertNotIn('MEMORY_RATE_LIMIT', os.environ)
        self.assertIn('MEMORY_RATE_LIMIT, MEMORY_TRUSTED_PROXIES', stderr.getvalue())
        self.assertNotIn('0.0.0.0/0', stderr.getvalue(), 'names only, never values')

    def test_a_setting_of_the_list_whose_value_is_not_text_is_ignored_too(self):
        # the review of T-100 (P15): the environment takes text only; anything else under one of the five names is ignored with the same warning
        self.path('READY').write_text(json.dumps({'MEMORY_ALLOWED_ORIGINS': ORIGIN, 'MEMORY_COOKIE_SECURE': True, 'MEMORY_LLM_MODEL': ['x']}))
        stderr = io.StringIO()
        with patch.dict(os.environ), contextlib.redirect_stderr(stderr), patch.object(self.first_run.os, 'execv', create=True) as execv:
            os.environ.pop('MEMORY_COOKIE_SECURE', None)
            os.environ.pop('MEMORY_LLM_MODEL', None)
            self.first_run.main('worker')
            self.assertEqual(os.environ['MEMORY_ALLOWED_ORIGINS'], ORIGIN)
            self.assertNotIn('MEMORY_COOKIE_SECURE', os.environ)
            self.assertNotIn('MEMORY_LLM_MODEL', os.environ)
        execv.assert_called_once()
        self.assertIn('MEMORY_COOKIE_SECURE, MEMORY_LLM_MODEL', stderr.getvalue())

    def test_an_api_whose_provider_volume_is_never_sealed_stops_instead_of_starting(self):
        self.path('READY').write_text('{}')
        with patch.object(self.first_run, 'sealed', return_value=False) as sealed, patch.object(self.first_run.time, 'sleep'), \
                patch.object(self.first_run.os, 'execv', create=True) as execv:
            with self.assertRaises(SystemExit) as stop:
                self.first_run.main('api')
        self.assertIn('provider volume is still writable', str(stop.exception))
        self.assertEqual(sealed.call_count, self.first_run.SEAL_WAIT)
        execv.assert_not_called()

    def test_the_worker_does_not_mount_the_provider_volume_and_does_not_wait_for_it(self):
        self.path('READY').write_text('{}')
        with patch.dict(os.environ), patch.object(self.first_run, 'sealed') as sealed, patch.object(self.first_run.os, 'execv', create=True) as execv:
            self.first_run.main('worker')
        sealed.assert_not_called()
        execv.assert_called_once_with(sys.executable, [sys.executable, '-m', 'memory_platform.worker'])


class SetupTests(Volumes):
    def setUp(self):
        super().setUp()
        self.store = MagicMock()
        self.store.transaction.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = None
        self.server = None

    def run_setup(self, scenario):
        """`setup()` with a uvicorn server whose `run` plays `scenario(client)` against the app it was given."""
        test = self

        class Server:
            def __init__(self, config):
                self.config, self.should_exit = config, False
                test.server = self

            def run(self):
                with TestClient(self.config.app, base_url=ORIGIN) as client:
                    scenario(client)
        with patch.object(uvicorn, 'Server', Server), patch.object(uvicorn, 'Config', lambda app, **options: SimpleNamespace(app=app, **options)):
            self.first_run.setup(self.store)

    def code(self):
        return self.path('CODE').read_text().strip()

    def finish(self, client, **fields):
        headers = fields.pop('headers', {'Origin': ORIGIN})
        data = dict({'code': self.code(), 'password': PASSWORD, 'provider': 'off'}, **fields)
        return client.post('/setup/finish', json=data, headers=headers)

    def test_a_complete_setup_creates_admin_publishes_the_settings_and_forgets_the_code(self):
        answers = []
        self.run_setup(lambda client: answers.append(self.finish(client)))
        self.assertEqual((answers[0].status_code, answers[0].json()), (200, {'status': 'installed'}))
        self.store.bootstrap_user.assert_called_once_with('admin', PASSWORD)
        self.assertEqual(json.loads(self.path('READY').read_text())['MEMORY_ALLOWED_ORIGINS'], ORIGIN)
        self.assertEqual((self.path('STATE')/'origin').read_text(), ORIGIN + '\n')
        self.assertFalse(self.path('PENDING').exists())
        self.assertFalse(self.path('CODE').exists(), 'the code ends with the setup')
        self.assertNotIn(PASSWORD, self.path('READY').read_text())
        self.assertTrue(self.server.should_exit)
        self.assertIn(('chmod', self.path('PRIVATE'), 0o500), self.calls, 'the process stops writing the provider volume until prepare seals it')

    def test_the_code_is_compared_in_constant_time_and_a_wrong_one_is_refused(self):
        answers = []

        def scenario(client):
            with patch.object(self.first_run.hmac, 'compare_digest', wraps=self.first_run.hmac.compare_digest) as compare:
                answers.append(self.finish(client, code=self.code() + 'x'))
                answers.append(self.finish(client, code=''))
                answers.append(client.post('/setup/finish', json=[self.code()], headers={'Origin': ORIGIN}))
            answers.append(compare.call_count)
            answers.append(self.finish(client))
        self.run_setup(scenario)
        for answer in answers[:3]:
            self.assertEqual((answer.status_code, answer.json()['error']), (403, 'Comprueba el código de instalación.'))
        self.assertEqual(answers[3], 2, 'both codes went through compare_digest (the list never reaches it)')
        self.assertEqual(answers[4].status_code, 200)
        self.store.bootstrap_user.assert_called_once()

    def test_the_password_has_between_12_and_1024_characters(self):
        answers = {}

        def scenario(client):
            for password in ('p' * 11, 'p' * 1025, 12345678901234, None):
                answers[repr(password)[:20]] = self.finish(client, password=password)
            answers['12'] = self.finish(client, password='p' * 12)
        self.run_setup(scenario)
        for label, answer in answers.items():
            with self.subTest(password=label):
                if label == '12':
                    self.assertEqual(answer.status_code, 200)
                else:
                    self.assertEqual((answer.status_code, answer.json()['error']), (400, 'La contraseña debe tener entre 12 y 1024 caracteres.'))
        self.store.bootstrap_user.assert_called_once_with('admin', 'p' * 12)

    def test_1024_characters_are_accepted(self):
        answers = []
        self.run_setup(lambda client: answers.append(self.finish(client, password='p' * 1024)))
        self.assertEqual(answers[0].status_code, 200)

    def test_the_origin_must_name_the_host_the_proxy_kept(self):
        answers = []

        def scenario(client):
            for headers in ({'Origin': 'http://127.0.0.1:5173'}, {'Origin': 'http://localhost:5174'}, {}):
                answers.append(self.finish(client, headers=headers))
            answers.append(self.finish(client))
        self.run_setup(scenario)
        for answer in answers[:3]:
            self.assertEqual((answer.status_code, answer.json()['error']), (400, 'El proxy debe conservar el Host original.'))
        self.assertEqual(answers[3].status_code, 200)

    def test_only_json_is_read(self):
        answers = []

        def scenario(client):
            answers.append(client.post('/setup/finish', content=json.dumps({'code': self.code(), 'password': PASSWORD, 'provider': 'off'}),
                                       headers={'Origin': ORIGIN, 'Content-Type': 'text/plain'}))
            answers.append(self.finish(client))
        self.run_setup(scenario)
        self.assertEqual((answers[0].status_code, answers[0].json()['error']), (400, 'Se esperaba JSON.'))
        self.assertEqual(answers[1].status_code, 200)

    def test_a_second_finish_after_the_setup_is_refused_with_409(self):
        answers = []

        def scenario(client):
            answers.append(self.finish(client))
            self.path('CODE').write_text('unused\n')  # the code is gone; the 409 comes first anyway
            answers.append(self.finish(client))
        self.run_setup(scenario)
        self.assertEqual(answers[0].status_code, 200)
        self.assertEqual((answers[1].status_code, answers[1].json()['error']), (409, 'Recarga el portal para comprobar el estado.'))
        self.store.bootstrap_user.assert_called_once()

    def test_a_finish_once_the_settings_are_published_is_refused_with_409_even_by_a_running_server(self):
        answers = []

        def scenario(client):
            self.path('READY').write_text('{}')  # published by an earlier run of the setup
            answers.append(self.finish(client))
        with patch.object(self.first_run, 'publish'):
            self.run_setup(scenario)
        self.assertFalse(self.server.should_exit)
        self.assertEqual(answers[0].status_code, 409)
        self.store.bootstrap_user.assert_not_called()

    def test_a_failure_while_installing_answers_503_and_stops_the_server_without_publishing(self):
        self.store.bootstrap_user.side_effect = RuntimeError('database went away')
        answers = []

        def scenario(client):
            answers.append(self.finish(client))
            answers.append(self.finish(client))
        with self.assertRaises(SystemExit) as stop:
            self.run_setup(scenario)
        self.assertEqual(stop.exception.code, 1, 'the container restarts and the setup begins again')
        self.assertEqual((answers[0].status_code, answers[0].json()['error']),
                         (503, 'No se pudo completar el alta. Espera al reinicio y vuelve a abrir el portal.'))
        self.assertNotIn('database went away', answers[0].text)
        self.assertEqual(answers[1].status_code, 409, 'the server is on its way out')
        self.assertTrue(self.server.should_exit)
        self.assertFalse(self.path('READY').exists())
        self.assertTrue(self.path('CODE').exists(), 'the code is kept until an install succeeds')
        self.assertNotIn(('chmod', self.path('PRIVATE'), 0o500), self.calls)

    def test_an_invalid_configuration_answers_400_and_keeps_the_setup_open(self):
        answers = []

        def scenario(client):
            answers.append(self.finish(client, provider='unknown'))
            answers.append(self.finish(client, provider='openai', model='m', answers='on'))  # without a key
            answers.append(self.finish(client))
        self.run_setup(scenario)
        for answer in answers[:2]:
            self.assertEqual(answer.status_code, 400)
            self.assertIn('Comprueba la dirección del portal', answer.json()['error'])
        self.assertEqual(answers[2].status_code, 200)
        self.assertEqual(json.loads((self.path('PRIVATE')/'generation.json').read_text())['provider'], 'off')

    def test_a_restart_after_the_account_was_committed_publishes_the_pending_settings(self):
        self.store.transaction.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = (1,)
        self.path('PENDING').write_text(json.dumps({'MEMORY_ALLOWED_ORIGINS': ORIGIN}))
        with patch.object(uvicorn, 'Server') as server:
            self.first_run.setup(self.store)
        server.assert_not_called()
        self.assertTrue(self.path('READY').exists())
        self.assertEqual((self.path('STATE')/'origin').read_text(), ORIGIN + '\n')

    def test_a_configured_database_without_its_state_volume_stops_the_start(self):
        self.store.transaction.return_value.__enter__.return_value.execute.return_value.fetchone.return_value = (1,)
        with self.assertRaises(SystemExit) as stop:
            self.first_run.setup(self.store)
        self.assertIn('Database already configured', str(stop.exception))
        self.assertFalse(self.path('READY').exists())


class StackSettingsTests(unittest.TestCase):
    def setUp(self):
        self.stack = module('stack')

    def test_the_trusted_proxies_of_the_api_can_be_set_and_default_to_the_web_proxy_and_the_edge_gateway(self):
        # C2: a proxy of the LAN in front of the package must be trusted, or every client shares its IP (and its login lockout).
        value = self.stack.stack('multilingual-e5-small', 384)['services']['memory-api']['environment']['MEMORY_TRUSTED_PROXIES']
        self.assertEqual(value, '${KAIROS_TRUSTED_PROXIES:-${KAIROS_NET:-10.245.238}.2/32,${KAIROS_NET:-10.245.238}.9/32}')
        self.assertIn('KAIROS_TRUSTED_PROXIES', (ROOT/'packaging'/'standalone'/'README.md').read_text(encoding='utf-8'))
        self.assertTrue(re.search(r'^# ?KAIROS_TRUSTED_PROXIES=', (ROOT/'packaging'/'standalone'/'variables.env').read_text(encoding='utf-8'), re.M),
                        'listed, commented out, in variables.env')

    def digests(self):
        return '\n'.join(f'ghcr.io/daycry/kairos:{self.stack.VERSION}-{role}@sha256:{str(index) * 64}' for index, role in enumerate(self.stack.TAGS, 1)) + '\n'

    def test_the_compose_file_of_a_release_pins_every_image_to_the_digest_the_workflow_recorded(self):
        # C3: a tag of the registry can move; the Compose file of the release names the content that was published.
        digests = self.stack.read_digests(self.digests())
        doc = self.stack.registry_stack('multilingual-e5-small', 384, digests)
        images = {service['image'] for service in doc['services'].values()}
        self.assertEqual(images, {f'ghcr.io/daycry/kairos:{self.stack.VERSION}-{role}@{digest}' for role, digest in digests.items()})
        unpinned = self.stack.registry_stack('multilingual-e5-small', 384)
        for service in doc['services'].values():
            service['image'] = service['image'].split('@')[0]
        self.assertEqual(doc, unpinned, 'only the images change')

    def test_the_digests_must_be_the_five_images_of_this_version(self):
        good = self.digests().splitlines()
        version = self.stack.VERSION
        for lines in (good[:-1], good + good[:1], [good[0].replace(version, '0.0.1')] + good[1:], [good[0].replace('@sha256:', '@sha512:')] + good[1:],
                      [good[0][:-1]] + good[1:], [good[0].replace('ghcr.io/daycry/kairos', 'ghcr.io/other/kairos')] + good[1:],
                      [good[0].split('@')[0]] + good[1:], [good[0].replace('1' * 64, 'A' * 64)] + good[1:],
                      [good[0] + '1'] + good[1:]):  # 65 hex digits: the whole digest must match, not a prefix
            with self.subTest(lines=lines[0]):
                with self.assertRaises(ValueError):
                    self.stack.read_digests('\n'.join(lines))

    def test_the_image_workflow_records_the_digests_it_publishes(self):
        workflow = (ROOT/'.github'/'workflows'/'publish-images.yml').read_text(encoding='utf-8')
        self.assertIn('tee digests.txt', workflow)
        self.assertIn('GITHUB_STEP_SUMMARY', workflow)

    def test_the_inference_image_installs_only_hashed_wheels(self):
        # C4: the encoder packages are pinned by version and by the hash of their wheel; the bundle copies the list into the build context.
        here = ROOT/'packaging'/'standalone'
        dockerfile = (here/'Dockerfile.inference').read_text(encoding='utf-8')
        installs = [line for line in dockerfile.splitlines() if 'pip install' in line]
        self.assertEqual(len(installs), 1, installs)
        self.assertTrue(all(flag in installs[0] for flag in ('--require-hashes', '--no-deps', '--only-binary=:all:', '-r /tmp/requirements-inference.txt')), installs[0])
        requirements = re.sub(r'\\\n\s*', ' ', (here/'requirements-inference.txt').read_text(encoding='utf-8'))
        pins = [line for line in requirements.splitlines() if line and not line.startswith('#')]
        self.assertEqual(sorted(line.split('==')[0] for line in pins), ['numpy', 'onnxruntime', 'tokenizers'])
        for line in pins:
            self.assertRegex(line, r'^[a-z]+==[\d.]+( +--hash=sha256:[0-9a-f]{64})+$')

    def test_only_the_setup_writes_the_provider_volume_and_inference_reads_it(self):
        services = self.stack.stack('multilingual-e5-small', 384)['services']
        mounts = {name: [volume for volume in service.get('volumes', []) if volume.startswith('provider:')] for name, service in services.items()}
        self.assertEqual({name: volumes for name, volumes in mounts.items() if volumes},
                         {'prepare': ['provider:/provider'], 'seal': ['provider:/provider'], 'memory-api': ['provider:/provider'],
                          'inference': ['provider:/provider:ro']})

    def test_a_root_job_seals_the_provider_volume_as_soon_as_the_setup_ends(self):
        # C1 of the second closing round: no later `compose up` is needed; the API waits for it before starting (MainTests).
        services = self.stack.stack('multilingual-e5-small', 384)['services']
        seal = services['seal']
        self.assertEqual({key: seal[key] for key in ('image', 'user', 'network_mode', 'restart', 'cap_add', 'cap_drop', 'read_only', 'entrypoint', 'volumes', 'depends_on')},
                         {'image': self.stack.TAGS['api'], 'user': '0:0', 'network_mode': 'none', 'restart': 'no', 'cap_add': ['CHOWN', 'DAC_OVERRIDE'],
                          'cap_drop': ['ALL'], 'read_only': True, 'entrypoint': ['python', '-m', 'first_run', 'seal'],
                          'volumes': ['settings:/state', 'provider:/provider'], 'depends_on': {'prepare': {'condition': 'service_completed_successfully'}}})
        self.assertEqual([name for name, service in services.items() if 'seal' in (service.get('depends_on') or {})], [],
                         'nothing waits for a job that waits for the setup')


class BundleTests(unittest.TestCase):
    """B1 of the second closing round: `bundle.py` run against a temporary output folder, with Docker recorded instead of run."""

    def setUp(self):
        here = str(ROOT/'packaging'/'standalone')
        sys.path.insert(0, here)
        self.addCleanup(sys.path.remove, here)
        self.bundle = module('bundle')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.output = self.folder/'output'
        self.docker = []
        for name, value in (('OUTPUT', self.output), ('run', lambda *args, **options: self.docker.append(args))):
            patcher = patch.object(self.bundle, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def digests(self):
        digests = {role: 'sha256:' + 'abcde'[index] * 64 for index, role in enumerate(self.bundle.TAGS)}
        file = self.folder/'digests.txt'
        file.write_text(''.join(f'ghcr.io/daycry/kairos:{self.bundle.VERSION}-{role}@{digest}\n' for role, digest in digests.items()), encoding='utf-8')
        return file, digests

    def test_the_compose_file_of_the_registry_pins_every_image_and_ships_a_checksum_that_verifies(self):
        file, digests = self.digests()
        self.bundle.write_stack(registry=True, digests=file)
        compose = self.output/'kairos-compose.yaml'
        doc = yaml.safe_load(compose.read_text(encoding='utf-8'))
        expected = {f'ghcr.io/daycry/kairos:{self.bundle.VERSION}-{role}@{digest}' for role, digest in digests.items()}
        self.assertEqual({service['image'] for service in doc['services'].values()}, expected)
        for name, service in doc['services'].items():
            self.assertRegex(service['image'], r'@sha256:[0-9a-f]{64}$', name)
        checksum = self.output/'kairos-compose.yaml.sha256'
        # Bytes, not text: `sha256sum -c` on Linux reads a CR before the newline as part of the file name (`'kairos-compose.yaml'$'\r'`), which a build on Windows
        # wrote until the package rehearsal of T-98.
        self.assertEqual(checksum.read_bytes(), (hashlib.sha256(compose.read_bytes()).hexdigest() + '  kairos-compose.yaml\n').encode())
        self.assertNotIn(b'\r', compose.read_bytes())
        self.assert_sha256sum_verifies(checksum)
        self.assertEqual(self.docker, [('compose', '--env-file', self.output/'variables.env', '-p', 'kairos-package-check', '-f', compose, 'config', '--quiet')])

    def assert_sha256sum_verifies(self, checksum):
        """What `sha256sum -c` does next to the downloaded files: each line, split on its LF only, names a file whose digest it carries."""
        for line in checksum.read_bytes().split(b'\n')[:-1]:
            digest, name = line.decode('utf-8').split('  ', 1)
            self.assertEqual(hashlib.sha256((checksum.parent/name).read_bytes()).hexdigest(), digest, name)

    def test_the_offline_package_lists_its_files_with_checksums_that_verify(self):
        self.bundle.write_stack()
        for name in ('images.tar',):
            (self.output/name).write_bytes(b'synthetic images')
        details = [{'Id': 'sha256:' + 'f' * 64, 'Os': 'linux', 'Architecture': 'amd64'} for _ in self.bundle.TAGS]

        def docker(*args, **options):
            self.docker.append(args)
            return SimpleNamespace(stdout=json.dumps(details))
        with patch.object(self.bundle, 'run', docker), contextlib.redirect_stdout(io.StringIO()):
            self.bundle.export()
        for name in ('compose.yaml', 'images.json', 'SHA256SUMS'):
            self.assertNotIn(b'\r', (self.output/name).read_bytes(), name)
        self.assert_sha256sum_verifies(self.output/'SHA256SUMS')

    def test_the_offline_compose_file_keeps_the_local_images_and_has_no_registry_checksum(self):
        self.bundle.write_stack()
        doc = yaml.safe_load((self.output/'compose.yaml').read_text(encoding='utf-8'))
        self.assertEqual({service['image'] for service in doc['services'].values()}, set(self.bundle.TAGS.values()))
        self.assertFalse((self.output/'kairos-compose.yaml.sha256').exists())

    def run_main(self, *argv):
        steps = {name: MagicMock() for name in ('write_stack', 'build', 'export')}
        with contextlib.ExitStack() as stack:
            for name, double in steps.items():
                stack.enter_context(patch.object(self.bundle, name, double))
            stack.enter_context(contextlib.redirect_stderr(errors := io.StringIO()))
            self.bundle.main(list(argv))
        return steps, errors.getvalue()

    def test_the_registry_compose_file_cannot_be_written_without_the_digests(self):
        with self.assertRaises(SystemExit) as stop:
            steps, _ = self.run_main('registry')
        self.assertEqual(stop.exception.code, 2)
        steps, _ = self.run_main('registry', '--digests', str(self.folder/'digests.txt'))
        steps['write_stack'].assert_called_once_with(registry=True, digests=self.folder/'digests.txt')
        steps['build'].assert_not_called()

    def test_the_error_without_the_digests_says_what_is_missing_and_writes_nothing(self):
        written = MagicMock()
        with patch.object(self.bundle, 'write_stack', written), contextlib.redirect_stderr(errors := io.StringIO()), self.assertRaises(SystemExit):
            self.bundle.main(['registry'])
        self.assertIn('registry needs --digests', errors.getvalue())
        written.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_the_inference_image_is_built_from_a_context_with_the_hashed_requirements(self):
        cache = self.folder/'models'
        cache.mkdir()
        for name in self.bundle.WEIGHTS:
            (cache/name).write_bytes(b'synthetic weights')
        seen = {}

        def docker(*args, **options):
            context = Path(args[-1])
            seen.update({path.name: path.read_bytes() for path in context.iterdir()})
            self.docker.append(args)
        with patch.object(self.bundle, 'CACHE', cache), patch.object(self.bundle, 'weights'), patch.object(self.bundle, 'run', docker):
            self.bundle.build('inference')
        here = ROOT/'packaging'/'standalone'
        self.assertEqual(set(seen), {*self.bundle.WEIGHTS, 'inference.py', 'Dockerfile.inference', 'requirements-inference.txt'})
        self.assertEqual(seen['requirements-inference.txt'], (here/'requirements-inference.txt').read_bytes())
        self.assertEqual(self.docker[0][:4], ('build', '--build-arg', 'BASE=' + self.bundle.TAGS['api'], '-f'))


if __name__ == '__main__':
    unittest.main()
