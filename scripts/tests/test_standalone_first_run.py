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
import subprocess
import tempfile
import unittest
import zipfile
from unittest.mock import MagicMock, call, patch

import uvicorn
import yaml
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'server'))  # first_run.py imports memory_platform.generation, which its image has
ORIGIN = 'http://localhost:5173'
CLIENT_ID = '123456789012-synthetic0client.apps.googleusercontent.com'
CLIENT_SECRET = 'synthetic-client-secret'
EMAIL = 'admin@example.com'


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
        for name in ('state', 'provider', 'identity', 'pg', 'database', 'tmp'):
            (root/name).mkdir()
        self.root = root
        paths = dict(STATE=root/'state', PRIVATE=root/'provider', IDENTITY=root/'identity', READY=root/'state'/'installed.json', PENDING=root/'state'/'installing.json',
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

    def file_calls(self):
        """What the seal did to the files it replaced, in order, without the descriptors (`_reseal` changes the copy, never the file)."""
        return [(call[0], *call[2:]) for call in self.calls if call[0] in ('fchmod', 'fchown')]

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
        for name in ('PRIVATE', 'IDENTITY'):
            self.assertEqual([call for call in self.calls if call[1] == self.path(name)],
                             [('chown', self.path(name), 0, 10001), ('chmod', self.path(name), 0o700), ('chown', self.path(name), 10001, 10001)],
                             'not installed: the setup can write the provider and identity volumes')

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
        folders = [call for call in self.calls if call[1] in (self.path('PRIVATE'), self.path('IDENTITY'), self.path('STATE'))]
        follow = ('follow_symlinks', False)
        self.assertEqual(folders, [('chown', self.path('PRIVATE'), 0, 10001, follow), ('chmod', self.path('PRIVATE'), 0o550),
                                   ('chown', self.path('IDENTITY'), 0, 10001, follow), ('chmod', self.path('IDENTITY'), 0o550),
                                   ('chown', self.path('STATE'), 0, 10001, follow), ('chmod', self.path('STATE'), 0o555)],
                         'root owns the three folders (first) and the runtime group only reads them; the start never hands them back to the runtime')
        self.assertEqual(self.file_calls()[-6:], [('fchmod', 0o440), ('fchown', 0, 10001), ('fchmod', 0o444), ('fchown', 0, 10001), ('fchmod', 0o444), ('fchown', 0, 0)],
                         'the provider settings, installed.json and the mark: copies owned by root, never the files the runtime may hold open')

    def test_sealed_volumes_without_their_settings_are_not_reopened(self):
        # T-100 S2-1: the runtime (or anyone) removing installed.json must not make the next start reopen the provider and settings volumes to the runtime.
        self.first_run.prepare()
        real = os.stat
        for name in ('STATE', 'PRIVATE', 'IDENTITY'):
            with self.subTest(sealed=name), patch.object(self.first_run.os, 'stat', lambda path, *args, name=name, **options: (
                    SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | 0o555) if Path(path) == self.path(name) else real(path, *args, **options))):
                self.calls.clear()
                with self.assertRaises(SystemExit) as stop:
                    self.first_run.prepare()
                self.assertIn('already installed', str(stop.exception))
                self.assertEqual([call for call in self.calls if call[1] in (self.path('STATE'), self.path('PRIVATE'), self.path('IDENTITY'))], [], 'nothing is reopened')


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

    def test_anything_but_the_settings_in_the_provider_volume_is_refused(self):
        # fix3 of T-100: the runtime owned the folder until it was closed and may have left any other file in it
        for name in ('other.json', 'generation.json.old'):
            with self.subTest(name=name):
                (self.path('PRIVATE')/name).write_text('x')
                with self.assertRaises(SystemExit) as stop:
                    self.first_run.seal_provider()
                self.assertIn(f'{name} is not expected', str(stop.exception))
                self.assertEqual(self.file_calls(), [])
                (self.path('PRIVATE')/name).unlink()

    def test_the_copy_of_an_interrupted_seal_is_removed_and_a_copy_that_cannot_be_is_refused(self):
        (self.settings).write_text('{"a": 1}')
        leftover = self.path('PRIVATE')/'generation.json.sealing'
        leftover.write_text('half')
        self.first_run.seal_provider()
        self.assertEqual(sorted(os.listdir(self.path('PRIVATE'))), ['generation.json'])
        self.assertEqual(self.settings.read_text(), '{"a": 1}')
        leftover.mkdir()
        with self.assertRaises(SystemExit) as stop:
            self.first_run.seal_provider()
        self.assertIn('generation.json.sealing is not a file that can be removed', str(stop.exception))

    @unittest.skipIf(os.name == 'nt', 'Windows does not replace a file that another handle keeps open; WSL and the suite run it')
    def test_a_descriptor_opened_before_the_seal_cannot_write_the_sealed_settings(self):
        # C2 of fix3 of T-100 (probe): chown and chmod in place left a runtime descriptor writing installed.json and generation.json after the seal
        self.path('READY').write_text('{"MEMORY_LLM_MODEL": "m"}')
        self.settings.write_text('{"provider": "off"}')
        held = [open(path, 'r+') for path in (self.path('READY'), self.settings)]
        self.addCleanup(lambda: [file.close() for file in held])
        before = {path: path.stat().st_ino for path in (self.path('READY'), self.settings)}
        self.first_run.seal()
        for file, text in zip(held, ('{"MEMORY_LLM_MODEL": "evil"}', '{"provider": "evil"}')):
            file.seek(0)
            file.write(text)
            file.flush()
        self.assertEqual(self.path('READY').read_text(), '{"MEMORY_LLM_MODEL": "m"}')
        self.assertEqual(self.settings.read_text(), '{"provider": "off"}')
        self.assertTrue(all(path.stat().st_ino != ino for path, ino in before.items()), 'each file is a new inode')

    def test_without_settings_only_the_folder_is_sealed(self):
        self.first_run.seal_provider()
        self.assertEqual(self.calls, [('chown', self.path('PRIVATE'), 0, 10001, ('follow_symlinks', False)), ('chmod', self.path('PRIVATE'), 0o550)])

    def test_sealed_means_owned_by_root_and_written_by_nobody(self):
        real = os.stat
        mark = self.mark()

        def fake(uid, mode):
            return lambda path, *args, **options: (SimpleNamespace(st_uid=uid, st_mode=stat.S_IFDIR | mode) if Path(path) in (self.path('PRIVATE'), self.path('IDENTITY'), self.path('STATE'))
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
        state = self.path('STATE')
        self.assertEqual([call for call in self.calls if call[1] == state], [('chown', state, 0, 10001, ('follow_symlinks', False)), ('chmod', state, 0o555)],
                         'root owns it first; nobody writes it and the web proxy (another uid) still reads it')
        self.assertEqual(self.file_calls(), [('fchmod', 0o444), ('fchown', 0, 10001), ('fchmod', 0o444), ('fchown', 0, 10001), ('fchmod', 0o444), ('fchown', 0, 0)],
                         'installed.json, origin, then, last, the mark of a complete seal: root, read-only')
        self.assertEqual((state/self.first_run.SEAL_MARK).read_text(), 'sealed\n')
        self.assertEqual(sorted(os.listdir(state)), ['installed.json', 'origin', self.first_run.SEAL_MARK], 'no copy is left behind')

    def test_the_copy_of_an_interrupted_seal_of_the_settings_volume_is_removed_and_the_seal_goes_on(self):
        # fix4 of T-100 (B3): a seal that stopped after writing its copy leaves `installed.json.sealing`; the next one removes it and seals the real file
        self.path('READY').write_text('{"MEMORY_LLM_MODEL": "m"}')
        leftover = self.path('STATE')/(self.first_run.READY.name + self.first_run.SEALING)
        others = [self.path('STATE')/'origin.sealing', leftover]  # the copy of a file that is not there (any more) too
        for job in (self.first_run.seal_state, self.first_run.seal):
            with self.subTest(job=job.__name__):
                for other in others:
                    other.write_text('half')
                job()
                self.assertEqual(sorted(os.listdir(self.path('STATE'))), ['installed.json', self.first_run.SEAL_MARK], 'the copy is gone and nothing else appeared')
                self.assertEqual(self.path('READY').read_text(), '{"MEMORY_LLM_MODEL": "m"}')
                self.path('STATE').joinpath(self.first_run.SEAL_MARK).unlink()

    def test_a_settings_file_over_the_limit_is_refused_and_one_at_the_limit_is_sealed(self):
        # fix4 of T-100 (C-2): the runtime owned the volume until the seal and may have left a huge (even sparse) file; reading it whole would fill the memory or the disk
        # at every start
        limit = self.first_run.MAX_SEAL_BYTES
        self.assertLessEqual(limit, 1 << 20, 'a small limit: what the setup writes is a few hundred bytes')
        settings = self.path('STATE')/'origin'
        settings.write_bytes(b'o' * limit)
        self.first_run._reseal(settings, 0o444)
        self.assertEqual(settings.stat().st_size, limit)
        settings.unlink()  # sealed: nobody writes it
        settings.write_bytes(b'o' * (limit + 1))
        self.calls.clear()
        with self.assertRaises(SystemExit) as stop:
            self.first_run._reseal(settings, 0o444)
        self.assertIn('origin', str(stop.exception))
        self.assertIn('too large', str(stop.exception))
        self.assertEqual(sorted(os.listdir(self.path('STATE'))), ['origin'], 'no copy was started')
        self.assertEqual(self.file_calls(), [])

    def test_the_size_is_checked_before_anything_is_read_and_the_read_is_bounded(self):
        # a sparse file as large as the disk allows costs nothing to create: fstat decides first, and a read never asks for more than the limit plus one byte
        limit = self.first_run.MAX_SEAL_BYTES
        settings = self.path('STATE')/'origin'
        settings.write_bytes(b'o')
        real_fstat, real_fdopen, asked = os.fstat, os.fdopen, []

        class Spy:
            def __init__(self, file):
                self.file = file

            def read(self, *args):
                asked.append(args)
                return self.file.read(*args)

            def __getattr__(self, name):
                return getattr(self.file, name)

            def __enter__(self):
                self.file.__enter__()
                return self

            def __exit__(self, *args):
                return self.file.__exit__(*args)
        huge = lambda fd: SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_size=50 << 30, st_nlink=1, st_uid=0)
        with patch.object(self.first_run.os, 'fstat', huge), patch.object(self.first_run.os, 'fdopen', lambda *args, **options: Spy(real_fdopen(*args, **options))):
            with self.assertRaises(SystemExit) as stop:
                self.first_run._reseal(settings, 0o444)
        self.assertIn('too large', str(stop.exception))
        self.assertEqual(asked, [], 'nothing was read')
        with patch.object(self.first_run.os, 'fdopen', lambda *args, **options: Spy(real_fdopen(*args, **options))):
            self.first_run._reseal(settings, 0o444)
        self.assertEqual(asked, [(limit + 1,)], 'one bounded read')
        # a file that grows after fstat (the runtime may keep a descriptor open): the bounded read still refuses it
        settings.unlink()
        settings.write_bytes(b'o' * (limit + 10))
        small = lambda fd: SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_size=1, st_nlink=1, st_uid=0)
        with patch.object(self.first_run.os, 'fstat', small), self.assertRaises(SystemExit) as stop:
            self.first_run._reseal(settings, 0o444)
        self.assertIn('too large', str(stop.exception))
        self.assertEqual(sorted(os.listdir(self.path('STATE'))), ['origin'], 'no copy was left behind')

    @unittest.skipIf(os.name == 'nt', 'Windows cannot open a folder; WSL and the suite run it')
    def test_the_folder_is_synchronized_after_the_replace(self):
        # fix4 of T-100: without the fsync of the folder the rename can be lost in a crash and the old (runtime-written) file comes back
        settings = self.path('STATE')/'origin'
        settings.write_text(ORIGIN + '\n')
        events = []
        real_open, real_fsync, real_replace = os.open, os.fsync, Path.replace
        folders = {}

        def opened(path, *args, **options):
            fd = real_open(path, *args, **options)
            folders[fd] = Path(path)
            return fd

        def replaced(source, target):
            events.append(('replace', Path(target).name))
            return real_replace(source, target)

        def synced(fd):
            events.append(('fsync', folders.get(fd, Path('?')).name))
            return real_fsync(fd)
        with patch.object(self.first_run.os, 'open', opened), patch.object(self.first_run.os, 'fsync', synced), patch.object(Path, 'replace', replaced):
            self.first_run._reseal(settings, 0o444)
        self.assertEqual(events, [('fsync', 'origin.sealing'), ('replace', 'origin'), ('fsync', 'state')], 'the file, the rename, then the folder')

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
        self.assertEqual(self.file_calls(), [], 'no entry was sealed')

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
        folders = {self.path('STATE'): 0o555, self.path('PRIVATE'): 0o550, self.path('IDENTITY'): 0o550}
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

    def snapshot(self):
        return {str(p): (p.lstat().st_ino, p.read_bytes()) for folder in ('STATE', 'PRIVATE') for p in self.path(folder).iterdir()}

    def test_a_file_over_the_limit_in_either_volume_stops_the_seal_before_any_file_changes(self):
        # fix5 of T-100: the size used to be refused inside `_reseal`, after the other files had been replaced
        limit = self.first_run.MAX_SEAL_BYTES
        for volume, big in (('STATE', 'installed.json'), ('PRIVATE', 'generation.json')):
            with self.subTest(volume=volume):
                for folder in ('STATE', 'PRIVATE'):
                    for old in self.path(folder).iterdir():
                        old.unlink()
                (self.path('STATE')/'origin').write_text(ORIGIN + '\n')
                (self.path('PRIVATE')/'generation.json').write_text('{}')
                if volume == 'STATE':
                    (self.path('STATE')/big).write_bytes(b'x' * (limit + 1))
                else:
                    (self.path('PRIVATE')/big).write_bytes(b'x' * (limit + 1))
                before = self.snapshot()
                self.calls.clear()
                with self.assertRaises(SystemExit) as stop:
                    self.first_run.seal()
                self.assertIn('too large', str(stop.exception))
                self.assertEqual(self.snapshot(), before, 'no file changed (inode and content)')
                self.assertEqual(self.file_calls(), [])
                self.assertEqual([c for c in self.calls if c[0] in ('chown', 'chmod')], [], 'refused before the folders were closed')

    def test_a_file_that_grows_over_the_limit_while_the_folders_are_closed_still_changes_no_file(self):
        limit = self.first_run.MAX_SEAL_BYTES
        (self.path('STATE')/'origin').write_text(ORIGIN + '\n')
        (self.path('PRIVATE')/'generation.json').write_text('{}')
        chmod = self.first_run.os.chmod

        def late_grow(path, mode, *args, **options):
            chmod(path, mode, *args, **options)
            if Path(path) == self.path('STATE'):
                (self.path('STATE')/'origin').write_bytes(b'x' * (limit + 1))
        before = self.snapshot()
        with patch.object(self.first_run.os, 'chmod', side_effect=late_grow):
            with self.assertRaises(SystemExit):
                self.first_run.seal()
        after = self.snapshot()
        self.assertEqual(after[str(self.path('PRIVATE')/'generation.json')], before[str(self.path('PRIVATE')/'generation.json')])
        self.assertEqual(self.file_calls(), [])

    def test_the_seal_job_checks_everything_before_changing_a_file(self):
        # fix3 of T-100: both folders are closed and every entry checked before the first file is replaced
        order = []
        names = ('_state_entries', '_provider_entries', '_identity_entries', '_close', '_provider_file', '_identity_files', '_state_files', '_reseal', '_seal_state_files', '_drop_unused')
        patches = {name: patch.object(self.first_run, name, side_effect=lambda *args, name=name: order.append((name, *args)) or (
            self.path('PRIVATE')/'generation.json' if name == '_provider_file' else ['entry'] if name == '_state_files' else ['secret'] if name == '_identity_files' else None)) for name in names}
        with contextlib.ExitStack() as stack:
            for item in patches.values():
                stack.enter_context(item)
            self.first_run.seal()
        generation = self.path('PRIVATE')/'generation.json'
        self.assertEqual(order, [('_state_entries',), ('_provider_entries',), ('_identity_entries',), ('_close', self.path('PRIVATE'), 0o550), ('_close', self.path('IDENTITY'), 0o550),
                                 ('_close', self.path('STATE'), 0o555), ('_provider_file',), ('_identity_files',), ('_state_files',), ('_reseal', generation, 0o440),
                                 ('_reseal', 'secret', 0o440), ('_seal_state_files', ['entry']), ('_drop_unused',)])

    def test_an_entry_planted_while_the_seal_runs_leaves_both_folders_closed_and_no_file_changed(self):
        # fix3 of T-100: it used to leave /provider sealed and /state not, against the docstring
        self.path('READY').write_text('{}')
        (self.path('PRIVATE')/'generation.json').write_text('{}')
        chmod = self.first_run.os.chmod

        def late_plant(path, mode, *args, **options):
            chmod(path, mode, *args, **options)
            if Path(path) == self.path('STATE'):
                (self.path('PRIVATE')/'planted').write_text('x')
        with patch.object(self.first_run.os, 'chmod', side_effect=late_plant):
            with self.assertRaises(SystemExit) as stop:
                self.first_run.seal()
        self.assertIn('planted is not expected', str(stop.exception))
        self.assertEqual([call[:2] for call in self.calls if call[0] == 'chown'], [('chown', self.path('PRIVATE')), ('chown', self.path('IDENTITY')), ('chown', self.path('STATE'))],
                         'the folders are closed')
        self.assertEqual(self.file_calls(), [], 'no file replaced')
        self.assertFalse(os.path.lexists(self.path('STATE')/self.first_run.SEAL_MARK))

    def test_sealed_needs_the_three_volumes(self):
        real = os.stat

        def fake(*roots):
            return lambda path, *args, **options: (SimpleNamespace(st_uid=0, st_mode=stat.S_IFDIR | 0o550) if Path(path) in roots
                                                   else real(path, *args, **options))
        mark = self.mark()
        state, provider, identity = (self.path(name) for name in ('STATE', 'PRIVATE', 'IDENTITY'))
        for roots, expected in (((provider, identity), False), ((state, identity), False), ((state, provider), False), ((state, provider, identity), True)):
            with self.subTest(roots=roots), patch.object(self.first_run.os, 'stat', fake(*roots)), self.stats({}, {mark: (0, 0o444, 1)}):
                self.assertIs(self.first_run.sealed(), expected)

    def test_a_file_that_vanishes_while_it_is_checked_is_not_sealed(self):
        # B-M2 of fix3 of T-100: the OSError of the check counts as not sealed
        folders = {self.path('STATE'): 0o555, self.path('PRIVATE'): 0o550, self.path('IDENTITY'): 0o550}
        ready = self.path('READY')
        ready.write_text('{}')
        mark = self.mark()
        files = {ready: (0, 0o444, 1), mark: (0, 0o444, 1)}
        with self.stats(folders, files):
            self.assertIs(self.first_run.sealed(), True)
        with self.stats(folders, files):
            faked = os.lstat

            def vanishing(path, *args, **options):
                if Path(path) == ready:
                    raise FileNotFoundError(path)
                return faked(path, *args, **options)
            with patch.object(self.first_run.os, 'lstat', side_effect=vanishing):
                self.assertIs(self.first_run.sealed(), False)

    def test_sealed_needs_nothing_but_the_settings_in_the_provider_volume(self):
        folders = {self.path('STATE'): 0o555, self.path('PRIVATE'): 0o550, self.path('IDENTITY'): 0o550}
        self.mark()
        (self.path('PRIVATE')/'extra').write_text('x')
        with self.stats(folders, {self.path('STATE')/self.first_run.SEAL_MARK: (0, 0o444, 1), self.path('PRIVATE')/'extra': (0, 0o440, 1)}):
            self.assertIs(self.first_run.sealed(), False, 'a root file of the provider volume that the setup did not write')

    def test_the_copy_of_a_reconfigure_that_was_cut_does_not_break_the_seal_unless_the_runtime_wrote_it(self):
        folders = {self.path('STATE'): 0o555, self.path('PRIVATE'): 0o550, self.path('IDENTITY'): 0o550}
        mark, copy = self.mark(), self.path('PRIVATE')/'generation.json.sealing'
        copy.write_text('{')
        for value, expected in (((0, 0o400, 1), True), ((10001, 0o400, 1), False), ((0, 0o660, 1), False), ((0, 0o440, 2), False)):
            with self.subTest(value=value), self.stats(folders, {mark: (0, 0o444, 1), copy: value}):
                self.assertIs(self.first_run.sealed(), expected)

    def test_sealed_needs_the_mark_and_every_file_sealed(self):
        # fix2 of T-100: the folders alone said nothing of the files in them
        folders = {self.path('STATE'): 0o555, self.path('PRIVATE'): 0o550, self.path('IDENTITY'): 0o550}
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

    def test_only_the_settings_of_the_setup_become_the_environment(self):
        # T-100 S2-1: a closed list; anything else in installed.json is ignored with a warning.
        settings, _ = self.first_run.configuration({'provider': 'off'}, ORIGIN)
        settings.update(MEMORY_GENERATION='g1', MEMORY_OIDC_GOOGLE_CLIENT_ID=CLIENT_ID, MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE='/identity/client-secret-' + '0' * 16)
        self.assertEqual(sorted(settings), sorted(self.first_run.SETTINGS))
        self.assertEqual(len(self.first_run.SETTINGS), 9)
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
        data = dict({'code': self.code(), 'client_id': CLIENT_ID, 'client_secret': CLIENT_SECRET, 'email': EMAIL, 'provider': 'off'}, **fields)
        return client.post('/setup/finish', json=data, headers=headers)

    def test_a_complete_setup_creates_admin_publishes_the_settings_and_forgets_the_code(self):
        answers = []
        self.run_setup(lambda client: answers.append(self.finish(client)))
        self.assertEqual((answers[0].status_code, answers[0].json()), (200, {'status': 'installed'}))
        self.store.bootstrap_user.assert_called_once_with('admin', EMAIL)
        config = json.loads(self.path('READY').read_text())
        self.assertEqual([config[key] for key in ('MEMORY_ALLOWED_ORIGINS', 'MEMORY_PUBLIC_URL', 'MEMORY_OIDC_GOOGLE_CLIENT_ID')], [ORIGIN, ORIGIN, CLIENT_ID])
        secret, = self.path('IDENTITY').iterdir()
        self.assertRegex(secret.name, r'^client-secret-[0-9a-f]{16}$')
        self.assertEqual((config['MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE'], secret.read_text()), (str(secret), CLIENT_SECRET))
        self.assertEqual([call[2] for call in self.calls if call[0] == 'fchmod'], [0o400, 0o400, 0o400, 0o644, 0o644], 'code, secret and provider settings; then the public settings')
        for folder in ('STATE', 'PRIVATE'):
            for file in self.path(folder).iterdir():
                self.assertNotIn(CLIENT_SECRET, file.read_text(), file.name)
        self.assertNotIn(CLIENT_SECRET, answers[0].text)
        self.assertEqual((self.path('STATE')/'origin').read_text(), ORIGIN + '\n')
        self.assertFalse(self.path('PENDING').exists())
        self.assertFalse(self.path('CODE').exists(), 'the code ends with the setup')
        self.assertTrue(self.server.should_exit)
        for name in ('PRIVATE', 'IDENTITY'):
            self.assertIn(('chmod', self.path(name), 0o500), self.calls, 'the process stops writing the volume until the seal')

    def test_the_wizard_names_the_field_that_is_wrong_without_repeating_it(self):
        cases = [('client_id', 'not-a-client'), ('client_id', CLIENT_SECRET), ('client_id', 'https://' + CLIENT_ID), ('client_id', None), ('client_id', 7),
                 ('client_secret', ''), ('client_secret', 'short'), ('client_secret', 'with a space in it'), ('client_secret', 'x' * 257), ('client_secret', CLIENT_ID),
                 ('client_secret', 's\u00e9cret-synthetic'), ('client_secret', None), ('email', 'admin'), ('email', 'a@b@example.com'), ('email', '\u00e1dmin@example.com'),
                 ('email', 'a' * 250 + '@example.com'), ('email', None)]
        answers = []

        def scenario(client):
            answers.extend(self.finish(client, **{field: value}) for field, value in cases)
            answers.append(self.finish(client, client_id=f' {CLIENT_ID} ', email=' Admin@Example.com '))  # pasted with spaces
        self.run_setup(scenario)
        for (field, value), answer in zip(cases, answers):
            with self.subTest(field=field, value=value):
                self.assertEqual((answer.status_code, answer.json()), (400, {'error': self.first_run.ERRORS[field]}))
        self.assertEqual(answers[-1].status_code, 200)
        self.store.bootstrap_user.assert_called_once_with('admin', EMAIL)

    def test_the_page_asks_for_google_and_shows_the_address_to_register(self):
        page, script = ((ROOT/'packaging/standalone/setup'/name).read_text(encoding='utf-8') for name in ('index.html', 'setup.js'))
        self.assertNotIn('contrase\u00f1a', page.lower())
        for field in ('client_id', 'client_secret', 'email'):
            self.assertIn(f'name="{field}"', page)
        self.assertRegex(page, r'<input name="client_secret" type="password"')
        self.assertIn("location.origin + '/oauth/google/callback'", script)
        self.assertIn('id="copy"', page)

    def test_a_secret_left_by_an_interrupted_attempt_is_removed_by_the_next_one(self):
        for name in ('client-secret-' + 'a' * 16, 'client-secret-' + 'b' * 16 + '.tmp'):
            (self.path('IDENTITY')/name).write_text('old-synthetic-secret')
        self.run_setup(lambda client: self.finish(client))
        secret, = self.path('IDENTITY').iterdir()
        self.assertEqual(secret.read_text(), CLIENT_SECRET)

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
            answers.append(client.post('/setup/finish', content=json.dumps({'code': self.code(), 'client_id': CLIENT_ID, 'client_secret': CLIENT_SECRET, 'email': EMAIL, 'provider': 'off'}),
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
            self.assertIn('Comprueba el modelo', answer.json()['error'])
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


class IdentitySealTests(Volumes):
    """T-109: the volume with the secret of the Google client is sealed like the one of the provider."""

    def setUp(self):
        super().setUp()
        self.secret = self.path('IDENTITY')/('client-secret-' + 'a' * 16)
        self.path('READY').write_text(json.dumps({'MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE': str(self.secret)}))

    def test_the_seal_keeps_the_secret_in_use_and_removes_the_others(self):
        self.secret.write_text(CLIENT_SECRET)
        (self.path('IDENTITY')/('client-secret-' + 'b' * 16)).write_text('unused')
        (self.path('IDENTITY')/(self.secret.name + self.first_run.SEALING)).write_text('half')
        self.first_run.seal()
        self.assertEqual({path.name: path.read_text() for path in self.path('IDENTITY').iterdir()}, {self.secret.name: CLIENT_SECRET})
        self.assertEqual(self.file_calls().count(('fchmod', 0o440)), 2)

    def test_anything_but_a_secret_in_the_identity_volume_is_refused_before_any_change(self):
        victim = self.root/'pg'/'password'
        victim.write_text('v' * 64)
        limit = self.first_run.MAX_SEAL_BYTES
        plants = {'an unknown name': ('other', Path.touch), 'a longer name': (self.secret.name + 'a', Path.touch), 'a folder': (self.secret.name, Path.mkdir),
                  'a hard link': (self.secret.name, lambda path: os.link(victim, path)), 'a large file': (self.secret.name, lambda path: path.write_bytes(b'x' * (limit + 1)))}
        for what, (name, plant) in plants.items():
            with self.subTest(what):
                entry = self.path('IDENTITY')/name
                plant(entry)
                with self.assertRaises(SystemExit) as stop:
                    self.first_run.seal()
                self.assertIn('Refusing to seal', str(stop.exception))
                self.assertEqual(self.calls, [])
                entry.rmdir() if entry.is_dir() else entry.unlink()

    def test_sealed_checks_every_entry_of_the_identity_volume(self):
        self.secret.write_text(CLIENT_SECRET)
        mark = self.mark()
        folders = {self.path('STATE'): 0o555, self.path('PRIVATE'): 0o550, self.path('IDENTITY'): 0o550}
        good = {self.path('READY'): (0, 0o444, 1), mark: (0, 0o444, 1), self.secret: (0, 0o440, 1)}
        with self.stats(folders, good):
            self.assertIs(self.first_run.sealed(), True)
        for value in ((10001, 0o440, 1), (0, 0o460, 1), (0, 0o440, 2)):
            with self.subTest(value=value), self.stats(folders, {**good, self.secret: value}):
                self.assertIs(self.first_run.sealed(), False)
        extra = self.path('IDENTITY')/'extra'
        extra.touch()
        with self.stats(folders, {**good, extra: (0, 0o440, 1)}):
            self.assertIs(self.first_run.sealed(), False)


class PublicOriginTests(unittest.TestCase):
    def test_it_takes_exactly_what_the_server_takes(self):
        """The address goes to MEMORY_PUBLIC_URL: one that the server refuses would leave the API without starting."""
        first_run = module('first_run')
        with patch.object(sys, 'path', [str(ROOT/'server'), *sys.path]):
            from memory_platform.config import public_url_from_env
        good = {'https://kairos.example.com': None, 'https://kairos.example.com:8443': None, 'http://localhost:5173': None, 'http://127.0.0.1:15300': None, 'http://localhost': None,
                ' https://Kairos.Example.com:443/ ': 'https://kairos.example.com', 'http://localhost:80': 'http://localhost'}
        for value, expected in good.items():
            with self.subTest(value=value), patch.dict(os.environ, MEMORY_PUBLIC_URL=expected or value):
                self.assertEqual(first_run.public_origin(value), expected or value)
                self.assertEqual(public_url_from_env(), expected or value)
            with self.subTest(value=value, given='to the server'), patch.dict(os.environ, MEMORY_PUBLIC_URL=value):
                self.assertEqual(public_url_from_env(), expected or value)
        for value in ('http://kairos.example.com', 'https://localhost:5173', 'http://[::1]:5173', 'https://192.0.2.7', 'https://kairos.0x7f', 'https://user@kairos.example.com',
                      'https://kairos.example.com/app', 'https://kairos.example.com?x', 'https://kairos.example.com#x', 'https://kairos.example.com:0', 'https://kairos.example.com:70000',
                      'https://-kairos.example.com', 'https://kairos..example.com', 'https://', 'kairos.example.com'):
            with self.subTest(value=value):
                with self.assertRaises(first_run.Invalid) as wrong:
                    first_run.public_origin(value)
                self.assertEqual(wrong.exception.field, 'origin')
                with patch.dict(os.environ, MEMORY_PUBLIC_URL=value), self.assertRaises(ValueError):
                    public_url_from_env()
        with self.assertRaises(first_run.Invalid):
            first_run.public_origin('')


class ConfigureGoogleTests(Volumes):
    """T-109: `configure-google` on an installation that is already sealed (0.5.0, or a later change of client)."""

    def setUp(self):
        super().setUp()
        self.config = {'MEMORY_ALLOWED_ORIGINS': ORIGIN, 'MEMORY_COOKIE_SECURE': '0', 'MEMORY_LLM_MODEL': 'm', 'MEMORY_EXTRACT_ENABLED': '1', 'MEMORY_CORPUS_ANSWER': 'off'}
        self.install()
        (self.path('PRIVATE')/'generation.json').write_text('{"provider": "openai", "key": "synthetic-key"}')
        self.admin = {'username': 'admin', 'administrator': True, 'disabled': False, 'identities': [], 'pending': []}
        self.store = MagicMock()
        self.store.operator_list_identities.side_effect = lambda name: [self.admin]
        self.store.operator_link_identity.return_value = {'username': 'admin', 'email': EMAIL, 'expires_at': '2027-01-01T00:00:00+00:00'}
        self.really_sealed = self.first_run.sealed
        patcher = patch.object(self.first_run, 'sealed', return_value=True)
        self.sealed = patcher.start()
        self.addCleanup(patcher.stop)
        self.answers = {'client_id': CLIENT_ID, 'client_secret': CLIENT_SECRET, 'email': EMAIL}

    def install(self):
        """The settings volume as 0.5.0 leaves it, and an empty identity volume."""
        for folder in ('STATE', 'IDENTITY'):
            for path in self.path(folder).iterdir():
                path.unlink()
        self.path('READY').write_text(json.dumps(self.config))
        (self.path('STATE')/'origin').write_text(ORIGIN + '\n')
        self.mark()

    def files(self):
        return {str(path.relative_to(self.root)): path.read_bytes() for folder in ('STATE', 'PRIVATE', 'IDENTITY') for path in self.path(folder).iterdir() if path.name != self.first_run.LOCK}

    def configure(self, **answers):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.first_run.configure_google(self.store, 'admin', lambda installed, user: {**self.answers, **answers})
        return out.getvalue()

    def installed(self):
        return json.loads(self.path('READY').read_text())

    def refused(self, **answers):
        with self.assertRaises(SystemExit) as stop:
            self.configure(**answers)
        return str(stop.exception)

    def test_it_adds_the_client_and_keeps_everything_else(self):
        out = self.configure()
        secret, = self.path('IDENTITY').iterdir()
        self.assertEqual(self.installed(), {**self.config, 'MEMORY_PUBLIC_URL': ORIGIN, 'MEMORY_OIDC_GOOGLE_CLIENT_ID': CLIENT_ID,
                                            'MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE': str(secret)})
        self.assertEqual(secret.read_text(), CLIENT_SECRET)
        self.assertIn('synthetic-key', (self.path('PRIVATE')/'generation.json').read_text())
        self.store.operator_link_identity.assert_called_once_with('admin', EMAIL)
        self.assertNotIn(CLIENT_SECRET, out)
        self.assertIn('restart memory-api memory-mcp memory-web', out)  # with memory-web: nginx resolves names when it starts, and Docker may swap the addresses of the other two
        self.assertIn(EMAIL, out)
        self.assertEqual([call for call in self.calls if call[0] in ('chown', 'chmod')], [], 'the volumes are never handed back to the runtime')
        self.assertEqual(self.file_calls(), [('fchmod', 0o440), ('fchown', 0, 10001), ('fchmod', 0o444), ('fchown', 0, 10001), ('fchmod', 0o444), ('fchown', 0, 10001)])
        self.assertTrue((self.path('STATE')/self.first_run.SEAL_MARK).exists())

    def test_nothing_changes_when_an_answer_is_wrong_or_the_installation_is_not_ready(self):
        before, errors = self.files(), self.first_run.ERRORS
        for change, field in (({'client_id': 'wrong'}, 'client_id'), ({'client_secret': 'bad secret'}, 'client_secret'), ({'email': 'wrong'}, 'email'),
                              ({'public_url': 'http://kairos.example.com'}, 'origin'), ({'client_secret': ''}, 'client_secret'), ({'email': ''}, 'email')):
            with self.subTest(change=change):
                self.assertIn(errors[field], self.refused(**change))
        for change in ({'disabled': True}, {'administrator': False}):
            with self.subTest(change=change), patch.dict(self.admin, change):
                self.assertIn('administrador', self.refused())
        with patch.object(self.store, 'operator_list_identities', side_effect=RuntimeError('host=memory-postgres password=x')):
            self.assertNotIn('password', self.refused())
        with patch.object(self.first_run, 'sealed', return_value=False):
            self.assertIn('up -d', self.refused())
        self.assertEqual(self.files(), before)
        self.path('READY').unlink()
        self.assertIn('asistente', self.refused())
        self.store.operator_link_identity.assert_not_called()

    def test_a_cut_at_any_step_leaves_the_old_or_the_new_settings_whole_and_a_repeat_finishes(self):
        """Every change of the disk (a write, a rename, a removal) and the link fail in turn, for a first configuration and for a change of client."""
        class Cut(BaseException):
            pass

        def attempt(step):
            """Run the job and cut it at its change number `step`; True when it got to the end."""
            count = 0

            def cutting(real):
                def run(*args, **options):
                    nonlocal count
                    count += 1
                    if count == step:
                        raise Cut()
                    return real(*args, **options)
                return run
            with patch.object(self.first_run.os, 'fsync', cutting(os.fsync)), patch.object(Path, 'replace', cutting(Path.replace)), \
                    patch.object(Path, 'unlink', cutting(Path.unlink)), patch.object(self.store, 'operator_link_identity', cutting(self.store.operator_link_identity)):
                try:
                    self.configure()
                except Cut:
                    return False
            return True
        for first in (True, False):
            step, done = 0, False
            while not done:
                step += 1
                self.install()
                if not first:
                    self.configure(client_id='1-old.apps.googleusercontent.com', client_secret='old-synthetic-secret')
                old = self.installed()
                done = attempt(step)
                with self.subTest(first=first, step=step):
                    now = self.installed()
                    if now != old:
                        self.assertEqual(now['MEMORY_OIDC_GOOGLE_CLIENT_ID'], CLIENT_ID)
                    if 'MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE' in now:
                        self.assertEqual(Path(now['MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE']).read_text(), CLIENT_SECRET if now != old else 'old-synthetic-secret',
                                         'the secret always goes with its client')
                    self.assertTrue((self.path('STATE')/self.first_run.SEAL_MARK).exists(), 'the API can start after a cut')
                    self.configure()
                    self.assertEqual(self.installed()['MEMORY_OIDC_GOOGLE_CLIENT_ID'], CLIENT_ID)
                    secret, = self.path('IDENTITY').iterdir()
                    self.assertEqual(secret.read_text(), CLIENT_SECRET)
                    self.assertEqual(sorted(os.listdir(self.path('STATE'))), ['installed.json', 'origin', 'sealed'])
            self.assertGreater(step, 6)

    def test_a_later_change_can_keep_the_secret_the_administrator_and_the_address(self):
        self.configure()
        self.store.operator_link_identity.reset_mock()
        self.admin['identities'] = [{'email': 'Admin@example.com'}]
        self.configure(client_secret='', email='')
        self.assertEqual(self.installed()['MEMORY_OIDC_GOOGLE_CLIENT_ID'], CLIENT_ID)
        self.assertEqual(Path(self.installed()['MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE']).read_text(), CLIENT_SECRET)
        self.configure()  # the address is already linked: no new door is opened
        self.store.operator_link_identity.assert_not_called()
        self.assertIn(self.first_run.ERRORS['client_secret'], self.refused(client_id='2-other.apps.googleusercontent.com', client_secret=''), 'another client needs its own secret')

    def test_a_secret_that_is_not_in_the_volume_is_asked_again(self):
        self.configure()
        next(self.path('IDENTITY').iterdir()).unlink()
        self.assertIn(self.first_run.ERRORS['client_secret'], self.refused(client_secret=''), 'the same client, but nothing to keep')
        self.configure()
        self.assertEqual(Path(self.installed()['MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE']).read_text(), CLIENT_SECRET)

    def test_a_change_that_lost_its_secret_does_not_say_that_it_finished(self):
        real = self.first_run._drop_unused

        def another_job():
            real()
            for path in self.path('IDENTITY').iterdir():
                path.unlink()
        with patch.object(self.first_run, '_drop_unused', another_job):
            self.assertIn('Repite el comando', self.refused())
        self.store.operator_link_identity.assert_not_called()

    def test_a_sealed_file_is_never_written_over_one_that_is_there(self):
        path = self.path('IDENTITY')/'secret'
        path.write_text('kept')
        with self.assertRaises(FileExistsError):
            self.first_run._create(path, b'other', 0o440)
        self.assertEqual(path.read_text(), 'kept')

    @unittest.skipIf(os.name == 'nt', 'flock is of Linux, as the container')
    def test_a_second_job_stops_before_it_asks_or_writes(self):
        with patch.object(self.first_run, 'open_store', return_value=self.store), patch.object(self.first_run, 'configure_google') as job:
            with self.first_run.only_one(), self.assertRaises(SystemExit) as stop:
                self.first_run.main('configure-google')
            self.assertIn('Otro proceso', str(stop.exception))
            job.assert_not_called()
            self.first_run.main('configure-google')  # the lock went with its owner
            job.assert_called_once()

    @unittest.skipIf(os.name == 'nt', 'flock is of Linux, as the container')
    def test_a_start_never_removes_the_secret_that_another_job_is_about_to_name(self):
        """`up -d` runs `prepare` and then `seal`; here each one comes when `configure-google` has written the new secret and has not named it yet."""
        for role in ('prepare', 'seal'):
            with self.subTest(role=role):
                self.install()
                self.configure(client_id='1-old.apps.googleusercontent.com', client_secret='old-synthetic-secret')
                self.path('PG_PASSWORD').write_text('a' * 64)
                real, started, said = self.first_run._replace, [], []

                def start_in_the_middle(*args):
                    if not started:
                        started.append(role)
                        before = self.files()
                        with contextlib.redirect_stdout(io.StringIO()) as out:
                            self.first_run.main(role)
                        said.append(out.getvalue())
                        self.assertEqual(self.files(), before, 'nothing is touched')
                    return real(*args)
                with patch.object(self.first_run, 'LOCK_WAIT', 0.2, create=True), patch.object(self.first_run, '_replace', start_in_the_middle), self.first_run.only_one():
                    self.configure()
                self.assertIn('already sealed', said[0])
                self.assertEqual(Path(self.installed()['MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE']).read_text(), CLIENT_SECRET)

    @unittest.skipIf(os.name == 'nt', 'flock is of Linux, as the container')
    def test_a_start_that_cannot_wait_any_longer_stops_when_the_volumes_are_not_sealed(self):
        self.path('PG_PASSWORD').write_text('a' * 64)
        before = self.files()
        with patch.object(self.first_run, 'LOCK_WAIT', 0.2, create=True), patch.object(self.first_run, 'sealed', return_value=False), self.first_run.only_one(), \
                self.assertRaises(SystemExit) as stop:
            self.first_run.prepare()
        self.assertIn('up -d', str(stop.exception))
        self.assertEqual(self.files(), before)

    @unittest.skipIf(os.name == 'nt', 'flock is of Linux, as the container')
    def test_a_start_waits_for_the_lock_and_a_job_that_dies_frees_it(self):
        self.path('PG_PASSWORD').write_text('a' * 64)
        left = self.path('IDENTITY')/'client-secret-0123456789abcdef'
        left.write_text('not in use')
        with patch.object(self.first_run.time, 'sleep') as sleep:
            self.first_run.prepare()
        sleep.assert_not_called()  # an `up -d` with nobody else at work does not wait
        self.assertFalse(left.exists())
        left.write_text('not in use')
        holder = subprocess.Popen([sys.executable, '-c', 'import fcntl, os, sys, time\nfcntl.flock(os.open(sys.argv[1], os.O_RDONLY), fcntl.LOCK_EX)\nprint("held", flush=True)\ntime.sleep(600)',
                                   str(self.path('STATE')/self.first_run.LOCK)], stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.stdout.close)
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline(), 'held\n')
        waits = []

        def sleep(seconds):
            waits.append(left.exists())
            holder.kill()  # SIGKILL: no code of the process runs
            holder.wait()
        with patch.object(self.first_run.time, 'sleep', sleep):
            self.first_run.prepare()
        self.assertEqual(waits, [True], 'it waited, with everything as it was')
        self.assertFalse(left.exists(), 'and then it sealed')

    @unittest.skipIf(os.name == 'nt', 'flock is of Linux, as the container')
    def test_a_service_that_locks_the_settings_folder_stops_no_job(self):
        """The services mount the settings volume, so they can open its folder and its other files. None of them is the lock."""
        import fcntl
        for name in ('.', 'installed.json', 'origin', self.first_run.SEAL_MARK):
            with self.subTest(name=name):
                service = os.open(self.path('STATE')/name, os.O_RDONLY)
                try:
                    fcntl.flock(service, fcntl.LOCK_EX)
                    with self.first_run.only_one():
                        pass
                finally:
                    os.close(service)

    @unittest.skipIf(os.name == 'nt', 'flock is of Linux, as the container')
    def test_the_lock_is_a_file_that_only_root_opens_and_every_seal_accepts(self):
        lock = self.path('STATE')/self.first_run.LOCK
        with self.first_run.only_one():
            self.assertEqual((stat.S_IMODE(lock.lstat().st_mode), lock.read_bytes() if os.geteuid() == lock.lstat().st_uid else b''), (0o400, b''))
            inode = lock.lstat().st_ino
            self.path('PG_PASSWORD').write_text('a' * 64)
            with contextlib.redirect_stdout(io.StringIO()):
                self.first_run.seal()  # inside the lock, as `seal_installed` calls it
            self.assertEqual((lock.lstat().st_ino, stat.S_IMODE(lock.lstat().st_mode)), (inode, 0o400), 'a copy would leave this job with a file that nobody else sees')
            with self.assertRaises(self.first_run.Busy), self.first_run.only_one():
                self.fail('two jobs at once')
        # What `sealed` asks of every file, here and in 0.5.0 to 0.8.0: of root and without a bit to write it.
        self.assertFalse(stat.S_IMODE(lock.lstat().st_mode) & 0o222)
        folders = {self.path('STATE'): 0o555, self.path('PRIVATE'): 0o550, self.path('IDENTITY'): 0o550}
        others = [path for folder in ('STATE', 'PRIVATE', 'IDENTITY') for path in self.path(folder).iterdir() if path != lock]
        for mode, accepted in ((0o400, True), (0o600, False)):
            with self.subTest(mode=oct(mode)), self.stats(folders, {**{path: (0, 0o444, 1) for path in others}, lock: (0, mode, 1)}):
                self.assertIs(self.really_sealed(), accepted)

    @unittest.skipIf(os.name == 'nt', 'flock is of Linux, as the container')
    def test_a_lock_that_an_earlier_release_opened_to_all_is_closed_again_and_anything_else_is_refused(self):
        lock = self.path('STATE')/self.first_run.LOCK
        lock.write_text('')
        lock.chmod(0o444)
        with self.first_run.only_one():
            self.assertIn(('fchmod', 0o400), self.file_calls())
        self.calls.clear()
        real = os.fstat
        for uid, given_back in ((10001, True), (0, False)):  # of the runtime, which owns the folder before the seal: it could change the mode again and hold it
            def owned(descriptor, uid=uid):
                info = real(descriptor)
                return SimpleNamespace(st_uid=uid, st_mode=info.st_mode, st_nlink=info.st_nlink, st_ino=info.st_ino, st_dev=info.st_dev)
            with self.subTest(uid=uid), patch.object(self.first_run.os, 'fstat', owned):
                self.calls.clear()
                with self.first_run.only_one():
                    self.assertEqual(('fchown', 0, 0) in self.file_calls(), given_back)
        lock.unlink()
        other = self.root/'tmp'/'other'
        other.write_text('of somebody else')
        for plant in (lambda: lock.symlink_to(other), lambda: os.link(other, lock), lock.mkdir, lambda: os.mkfifo(lock)):
            plant()
            self.calls.clear()
            with self.assertRaises(SystemExit) as stop, self.first_run.only_one():
                self.fail('it is not the lock')
            self.assertNotIsInstance(stop.exception, self.first_run.Busy)
            self.assertIn('regular file', str(stop.exception))
            self.assertEqual(self.calls, [], 'and nothing is done to it')
            lock.rmdir() if lock.is_dir() and not lock.is_symlink() else lock.unlink()

    @unittest.skipIf(os.name == 'nt', 'flock is of Linux, as the container')
    def test_a_lock_that_was_swapped_while_it_was_opened_is_not_the_lock(self):
        lock, real = self.path('STATE')/self.first_run.LOCK, self.first_run._open_lock
        opened = []

        def swapped():
            opened.append(real())
            if len(opened) == 1:
                lock.unlink()
            return opened[-1]
        with patch.object(self.first_run, '_open_lock', swapped), self.first_run.only_one(1):
            self.assertEqual(len(opened), 2)
            with self.assertRaises(self.first_run.Busy), self.first_run.only_one():
                self.fail('two jobs at once')

    @unittest.skipIf(os.name == 'nt', 'flock is of Linux, as the container')
    def test_a_lock_swapped_for_something_else_says_so_and_closes_each_file_once(self):
        lock, real, close = self.path('STATE')/self.first_run.LOCK, self.first_run._open_lock, os.close
        opened, closed = [], []

        def swapped():
            opened.append(real())
            if len(opened) == 1:
                lock.unlink()
                lock.symlink_to(self.root)
            return opened[-1]

        def once(descriptor):
            close(descriptor)
            closed.append(descriptor)
        with patch.object(self.first_run, '_open_lock', swapped), patch.object(self.first_run.os, 'close', once), \
                self.assertRaisesRegex(SystemExit, 'it must be a regular file'), self.first_run.only_one(1):
            self.fail('it is not the lock')
        self.assertEqual(closed, opened)

    def test_a_new_public_address_changes_the_origin_the_cookies_and_mcp_together(self):
        self.configure(public_url='https://Kairos.example.com/')
        config = self.installed()
        self.assertEqual([config[key] for key in ('MEMORY_PUBLIC_URL', 'MEMORY_ALLOWED_ORIGINS', 'MEMORY_COOKIE_SECURE')], ['https://kairos.example.com', 'https://kairos.example.com', '1'])
        self.assertEqual((self.path('STATE')/'origin').read_text(), 'https://kairos.example.com\n')

    def test_the_answers_come_from_the_terminal_without_showing_the_secret(self):
        terminal = SimpleNamespace(isatty=lambda: True)
        with patch.object(sys, 'stdin', terminal), patch('builtins.input', side_effect=['', CLIENT_ID, EMAIL]), \
                patch('getpass.getpass', return_value=CLIENT_SECRET) as hidden, contextlib.redirect_stdout(io.StringIO()) as out:
            answers = self.first_run.ask_google(self.config, self.admin)
        self.assertEqual(answers, {'public_url': ORIGIN, 'client_id': CLIENT_ID, 'client_secret': CLIENT_SECRET, 'email': EMAIL})
        hidden.assert_called_once()
        self.assertIn(ORIGIN + '/oauth/google/callback', out.getvalue(), 'the exact address to register')
        self.assertNotIn(CLIENT_SECRET, out.getvalue())

    def test_a_wrong_answer_is_asked_again_and_enter_keeps_what_there_is(self):
        def ask(lines, hidden, **installed):
            with patch.object(sys, 'stdin', SimpleNamespace(isatty=lambda: True)), patch('builtins.input', side_effect=lines), patch('getpass.getpass', side_effect=hidden), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                return self.first_run.ask_google({**self.config, **installed}, self.admin), out.getvalue()
        errors = self.first_run.ERRORS
        answers, out = ask(['http://kairos.example.com', '', '', 'wrong', CLIENT_ID, '', EMAIL], ['', 'bad secret', CLIENT_SECRET])
        self.assertEqual(answers, {'public_url': ORIGIN, **self.answers})
        self.assertEqual([out.count(errors[field]) for field in ('origin', 'client_id', 'client_secret', 'email')], [1, 2, 2, 1])
        self.admin['identities'] = [{'email': EMAIL}]
        known = {'MEMORY_OIDC_GOOGLE_CLIENT_ID': CLIENT_ID}
        self.assertEqual(ask(['', '', ''], [''], **known)[0], {'public_url': ORIGIN, 'client_id': CLIENT_ID, 'client_secret': '', 'email': ''})
        other = '2-other.apps.googleusercontent.com'
        self.assertEqual(ask(['', other, ''], ['', CLIENT_SECRET], **known)[0], {'public_url': ORIGIN, 'client_id': other, 'client_secret': CLIENT_SECRET, 'email': ''})
        with self.assertRaises(SystemExit) as stop:
            ask(['', KeyboardInterrupt()], [])
        self.assertIn('Cancelado', str(stop.exception))

    def test_the_answers_come_as_json_when_there_is_no_terminal(self):
        def ask(text):
            with patch.object(sys, 'stdin', io.StringIO(text)):
                return self.first_run.ask_google(self.config, self.admin)
        self.assertEqual(ask(json.dumps(self.answers)), self.answers)
        self.assertEqual(ask('\ufeff' + json.dumps(self.answers)), self.answers, 'a file saved by a Windows editor')
        for text in ('', '[]', '{"client_secret": 1}', json.dumps({**self.answers, 'other': 'x'}), CLIENT_SECRET):
            with self.subTest(text=text), self.assertRaises(SystemExit) as stop:
                ask(text)
            self.assertNotIn(CLIENT_SECRET, str(stop.exception))

    def test_the_role_takes_the_name_of_the_administrator(self):
        with patch.object(self.first_run, 'open_store', return_value=self.store), patch.object(self.first_run, 'configure_google') as job:
            self.first_run.main('configure-google', ['--username', 'lucia'])
            self.first_run.main('configure-google')
        self.assertEqual([done.args for done in job.call_args_list], [(self.store, 'lucia', self.first_run.ask_google), (self.store, 'admin', self.first_run.ask_google)])


class ReconfigureTests(Volumes):
    """CA-76 (T-106): `reconfigure` changes the text generation of a sealed installation."""
    KEY = 'synthetic-key-in-use'
    NEW_KEY = 'synthetic-key-new'
    LOCAL = {'provider': 'local', 'model': 'qwen3:8b', 'endpoint': 'http://host.docker.internal:8080/v1', 'extraction': True, 'answers': False}
    OPENAI = {'provider': 'openai', 'model': 'model-b', 'endpoint': '', 'extraction': True, 'answers': True}

    def setUp(self):
        super().setUp()
        self.generation = self.first_run.generation
        for name, value in (('INSTALLED', self.path('READY')), ('PROVIDER', self.path('PRIVATE')/'generation.json')):
            patcher = patch.object(self.generation, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for name, value in (('sealed', True), ):
            patcher = patch.object(self.first_run, name, return_value=value)
            self.sealed = patcher.start()
            self.addCleanup(patcher.stop)
        self.applied = patch.object(self.generation, 'applied').start()
        self.waiting = patch.object(self.generation, 'waiting', return_value=None).start()
        patch.object(self.generation, 'last_request', return_value=41).start()
        self.noted = patch.object(self.generation, 'note_in_use').start()
        self.addCleanup(patch.stopall)
        self.store = MagicMock()
        self.install()

    def install(self):
        for folder in ('STATE', 'PRIVATE'):
            for path in self.path(folder).iterdir():
                path.unlink()
        self.config = {'MEMORY_ALLOWED_ORIGINS': ORIGIN, 'MEMORY_PUBLIC_URL': ORIGIN, 'MEMORY_COOKIE_SECURE': '0', 'MEMORY_LLM_MODEL': 'model-a', 'MEMORY_EXTRACT_ENABLED': '0', 'MEMORY_CORPUS_ANSWER': 'on',
                       'MEMORY_OIDC_GOOGLE_CLIENT_ID': CLIENT_ID}
        self.path('READY').write_text(json.dumps(self.config))
        (self.path('STATE')/'origin').write_text(ORIGIN + '\n')
        self.mark()
        self.private = {'provider': 'openai', 'key': self.KEY, 'endpoint': '', 'model': 'model-a'}
        (self.path('PRIVATE')/'generation.json').write_text(json.dumps(self.private))

    def files(self):
        return {str(path.relative_to(self.root)): path.read_bytes() for folder in ('STATE', 'PRIVATE') for path in self.path(folder).iterdir()}

    def pipe(self, value):
        """The job without a terminal: the answers as JSON."""
        with patch.object(sys, 'stdin', io.StringIO(value if isinstance(value, str) else json.dumps(value))), contextlib.redirect_stdout(io.StringIO()) as out:
            self.first_run.configure_generation(self.store)
        for key in (self.KEY, self.NEW_KEY):
            self.assertNotIn(key, out.getvalue())
        return out.getvalue()

    def terminal(self, lines, hidden=(), manual=False):
        with patch.object(sys, 'stdin', SimpleNamespace(isatty=lambda: True)), patch('builtins.input', side_effect=list(lines)) as asked, patch('getpass.getpass', side_effect=list(hidden)) as secret, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.first_run.configure_generation(self.store, manual)
        self.assertEqual((asked.call_count, secret.call_count), (len(lines), len(hidden)), 'it asks for nothing else')
        for key in (self.KEY, self.NEW_KEY):
            self.assertNotIn(key, out.getvalue() + str(asked.call_args_list) + str(secret.call_args_list))
        return out.getvalue()

    def refused(self, run, *args, **options):
        before = self.files()
        with self.assertRaises(SystemExit) as stop:
            run(*args, **options)
        self.assertEqual(self.files(), before)
        self.assertNotIn(self.NEW_KEY, str(stop.exception))
        self.applied.assert_not_called()
        return str(stop.exception)

    def installed(self):
        return json.loads(self.path('READY').read_text())

    def provider(self):
        return json.loads((self.path('PRIVATE')/'generation.json').read_text())

    def request(self, **change):
        self.waiting.return_value = {'id': 'g7', 'seen': 7, **self.OPENAI, 'requested_by': 'ana\x1b[2J', 'requested_at': '2026-12-24T10:00:00+00:00', **change}

    def test_it_turns_extraction_on_after_the_setup_and_leaves_everything_sealed(self):
        out = self.pipe({**self.LOCAL})
        change = self.installed()['MEMORY_GENERATION']
        self.assertRegex(change, r'^[0-9a-f]{32}$')
        self.assertEqual(self.installed(), {**self.config, 'MEMORY_LLM_MODEL': 'qwen3:8b', 'MEMORY_EXTRACT_ENABLED': '1', 'MEMORY_CORPUS_ANSWER': 'off', 'MEMORY_GENERATION': change})
        self.assertEqual(self.provider(), {'id': change, 'provider': 'local', 'model': 'qwen3:8b', 'endpoint': self.LOCAL['endpoint'], 'key': ''}, 'the earlier key is gone')
        self.assertEqual([call for call in self.calls if call[0] in ('chown', 'chmod')], [], 'the volumes are never handed back to the runtime')
        self.assertEqual({call[1:] for call in self.file_calls() if call[0] == 'fchown'}, {(0, 10001)})
        self.assertEqual([call[1] for call in self.file_calls() if call[0] == 'fchmod'], [0o440, 0o444, 0o444, 0o440])
        self.assertTrue((self.path('STATE')/self.first_run.SEAL_MARK).exists())
        self.applied.assert_called_once_with(self.store, change, self.LOCAL, True, 41)
        self.assertIn('restart memory-api memory-worker', out, 'what to do if they do not restart by themselves')

    def test_off_removes_the_key_and_every_switch(self):
        self.pipe({'provider': 'off'})
        self.assertEqual([self.installed()[name] for name in ('MEMORY_LLM_MODEL', 'MEMORY_EXTRACT_ENABLED', 'MEMORY_CORPUS_ANSWER')], ['', '0', 'off'])
        self.assertEqual((self.provider()['provider'], self.provider()['key']), ('off', ''))

    def test_the_key_in_use_is_kept_only_for_the_same_destination(self):
        self.pipe(self.OPENAI)
        self.assertEqual((self.provider()['key'], self.provider()['model']), (self.KEY, 'model-b'))
        self.assertIs(self.applied.call_args.args[3], False)
        self.pipe({**self.OPENAI, 'key': self.NEW_KEY})
        self.assertEqual(self.provider()['key'], self.NEW_KEY)
        self.applied.reset_mock()
        self.assertIn('clave', self.refused(self.pipe, {**self.OPENAI, 'provider': 'anthropic'}))
        self.pipe({**self.LOCAL, 'endpoint': 'https://llm.example.com/v1'})
        self.assertEqual(self.provider()['key'], '', 'a server of one\'s own may have no key; it never gets the one of another')

    def test_nothing_changes_when_an_answer_is_wrong_or_the_installation_is_not_ready(self):
        for value in ('', '[]', '{', {**self.OPENAI, 'other': 'x'}, {**self.OPENAI, 'extraction': 'on'}, {**self.OPENAI, 'model': 1}, self.NEW_KEY):
            with self.subTest(value=value):
                self.assertIn('JSON', self.refused(self.pipe, value))
        for change, field in (({'provider': 'x'}, 'provider'), ({'model': 'a b'}, 'model'), ({'extraction': False, 'answers': False}, 'functions'), ({'key': 'a b'}, 'key'),
                              ({**self.LOCAL, 'endpoint': 'http://169.254.169.254/v1'}, 'endpoint'), ({**self.LOCAL, 'key': self.NEW_KEY}, 'key_http')):
            with self.subTest(change=change):
                self.assertIn(self.first_run.GENERATION_ERRORS[field], self.refused(self.pipe, {**self.OPENAI, **change}))
        with patch.object(self.first_run, 'sealed', return_value=False):
            self.assertIn('up -d', self.refused(self.pipe, self.OPENAI))
        self.waiting.side_effect = RuntimeError('host=memory-postgres password=x')
        self.assertNotIn('password', self.refused(self.pipe, self.OPENAI))
        self.waiting.side_effect = ValueError('endpoint')
        self.assertIn('generation-cancel', self.refused(self.pipe, self.OPENAI))
        self.path('READY').unlink()
        self.assertIn('asistente', self.refused(self.pipe, self.OPENAI))

    def test_the_change_of_the_portal_is_shown_confirmed_and_applied_with_its_id(self):
        self.request()
        out = self.terminal(['s'], [''])  # Enter keeps the key: the same provider
        for text in ('model-b', 'OpenAI', 'ana'):
            self.assertIn(text, out)
        self.assertNotIn('\x1b', out, 'a name cannot write on the terminal')
        self.assertEqual((self.installed()['MEMORY_GENERATION'], self.installed()['MEMORY_LLM_MODEL'], self.provider()['key']), ('g7', 'model-b', self.KEY))
        self.applied.assert_called_once_with(self.store, 'g7', self.OPENAI, False, 7)

    def test_another_provider_asks_for_its_key_without_showing_it_until_it_is_good(self):
        self.request(provider='anthropic')
        out = self.terminal(['s'], ['', 'a b', self.NEW_KEY])
        self.assertEqual(out.count(self.first_run.GENERATION_ERRORS['key']), 2)
        self.assertEqual((self.provider()['provider'], self.provider()['key']), ('anthropic', self.NEW_KEY))
        self.install()
        self.request(**self.LOCAL)
        self.terminal(['s'])  # over HTTP no key may travel: it is not asked for
        self.assertEqual(self.provider()['key'], '')

    def test_nothing_is_applied_without_a_yes_or_when_the_change_is_no_longer_the_one_shown(self):
        self.request()
        for answer in ('', 'n', 'x'):
            self.assertIn('No se ha cambiado nada', self.refused(self.terminal, [answer]))
        self.assertIn('Cancelado', self.refused(self.terminal, [KeyboardInterrupt()]))
        shown = self.waiting.return_value
        for now in (None, {**shown, 'id': 'g8'}):
            self.waiting.side_effect = [shown, now]
            self.assertIn('ha cambiado', self.refused(self.terminal, ['s'], ['']))

    def test_without_a_change_of_the_portal_or_with_manual_it_asks(self):
        self.terminal(['x', '2', 'http://127.0.0.1:1', self.LOCAL['endpoint'], 'a b', 'qwen3:8b', '', 'n', 's', ''])  # a wrong answer is asked again; neither function is refused too
        self.assertEqual(self.provider()['endpoint'], self.LOCAL['endpoint'])
        self.assertEqual(self.installed()['MEMORY_EXTRACT_ENABLED'], '1')
        self.request()
        self.terminal(['1'], manual=True)
        self.assertEqual(self.provider()['provider'], 'off')
        self.assertNotEqual(self.installed()['MEMORY_GENERATION'], 'g7')

    def test_a_cut_at_any_step_leaves_the_old_or_the_new_generation_whole_and_a_repeat_finishes(self):
        class Cut(BaseException):
            pass

        def attempt(step):
            count = 0

            def cutting(real):
                def run(*args, **options):
                    nonlocal count
                    count += 1
                    if count == step:
                        raise Cut()
                    return real(*args, **options)
                return run
            with patch.object(self.first_run.os, 'fsync', cutting(os.fsync)), patch.object(Path, 'replace', cutting(Path.replace)), patch.object(Path, 'unlink', cutting(Path.unlink)), \
                    patch.object(self.generation, 'applied', cutting(lambda *_: None)):
                try:
                    self.pipe({**self.OPENAI, 'key': self.NEW_KEY})
                except Cut:
                    return False
            return True
        step, done, seen = 0, False, set()
        while not done:
            step += 1
            self.install()
            done = attempt(step)
            with self.subTest(step=step):
                now, used = self.installed(), self.generation.in_use(self.provider(), self.installed())
                changed = now != self.config
                seen.add(changed)
                self.assertEqual((now['MEMORY_LLM_MODEL'], used['model'], used['key']), ('model-b', 'model-b', self.NEW_KEY) if changed else ('model-a', 'model-a', self.KEY),
                                 'the model, the provider and the key always go together')
                self.assertTrue((self.path('STATE')/self.first_run.SEAL_MARK).exists(), 'the API can start after a cut')
                self.assertLessEqual({path.name for path in self.path('PRIVATE').iterdir()}, {'generation.json', 'generation.json.sealing'})
                self.pipe({**self.OPENAI, 'key': self.NEW_KEY})
                self.assertEqual(sorted(self.files()), sorted(str(Path(name)) for name in ('provider/generation.json', 'state/installed.json', 'state/origin', 'state/sealed')))
                self.assertNotIn(self.KEY, json.dumps(self.provider()), 'the key that is no longer used does not stay')
        self.assertGreater(step, 6)
        self.assertEqual(seen, {True, False})

    def test_the_next_start_ends_a_change_that_was_cut(self):
        new = {'id': 'g2', 'provider': 'openai', 'model': 'model-b', 'endpoint': '', 'key': self.NEW_KEY}
        for change, expected in (('g2', new), ('', self.private)):
            with self.subTest(change=change):
                self.install()
                (self.path('PRIVATE')/'generation.json').write_text(json.dumps({**self.private, 'next': new}))
                self.path('READY').write_text(json.dumps({**self.config, **({'MEMORY_GENERATION': change} if change else {})}))
                self.first_run.seal()
                self.assertEqual(self.provider(), expected)

    def cut_before_the_rename(self, *arguments, **options):
        with patch.object(self.first_run, 'reconfigure', side_effect=OSError(28, 'No space left on device')), self.assertRaises(OSError):
            self.terminal(*arguments, **options)
        self.assertIn('next', self.provider())

    def test_a_change_that_was_cut_before_it_was_in_use_is_said_to_be_discarded_and_the_questions_follow(self):
        self.cut_before_the_rename(['off'])
        out = self.terminal(['off'])
        self.assertIn('no llegó a aplicarse', out)
        self.assertNotIn('Se ha terminado', out)
        self.assertEqual((self.provider()['provider'], self.installed()['MEMORY_LLM_MODEL']), ('off', ''), 'the repeat turns it off for good')
        self.install()
        self.request()
        self.cut_before_the_rename(['s'], [''])
        self.assertIn('no llegó a aplicarse', self.terminal(['s'], ['']))
        self.assertEqual(self.installed()['MEMORY_GENERATION'], 'g7')

    def test_a_change_that_was_cut_after_it_was_in_use_is_said_to_be_finished_and_is_noted(self):
        self.terminal(['off'])
        self.install()
        new = {'id': 'g2', 'provider': 'openai', 'model': 'model-b', 'endpoint': '', 'key': self.NEW_KEY}
        (self.path('PRIVATE')/'generation.json').write_text(json.dumps({**self.private, 'next': new}))
        self.path('READY').write_text(json.dumps({**self.config, 'MEMORY_LLM_MODEL': 'model-b', 'MEMORY_GENERATION': 'g2'}))
        self.noted.reset_mock()
        out = self.terminal([])
        self.assertIn('Se ha terminado', out)
        self.assertNotIn('no llegó', out)
        self.assertEqual(self.provider(), new)
        self.noted.assert_called_once_with(self.store)

    def test_the_change_in_use_is_noted_before_another_one_and_a_failure_of_that_stops_nothing(self):
        self.noted.side_effect = RuntimeError('password=x')
        self.assertNotIn('password', self.pipe(self.LOCAL))
        self.assertEqual(self.provider()['provider'], 'local')

    def test_the_key_of_a_server_of_ones_own_can_be_removed_in_the_terminal(self):
        address = 'https://llm.example.com/v1'
        for answer, expected in (('', self.KEY), ('-', '')):
            with self.subTest(answer=answer):
                self.install()
                (self.path('PRIVATE')/'generation.json').write_text(json.dumps({'provider': 'local', 'key': self.KEY, 'endpoint': address, 'model': 'model-a'}))
                self.request(provider='local', endpoint=address)
                with patch('getpass.getpass', side_effect=[answer]) as asked, patch('builtins.input', return_value='s'), patch.object(sys, 'stdin', SimpleNamespace(isatty=lambda: True)), contextlib.redirect_stdout(io.StringIO()):
                    self.first_run.configure_generation(self.store)
                self.assertIn('- para quitarla', asked.call_args.args[0])
                self.assertEqual(self.provider()['key'], expected)
        self.install()
        self.request()
        self.terminal(['s'], ['-', self.NEW_KEY])  # OpenAI needs one: `-` is refused and it asks again

    def test_the_names_that_the_address_filter_knows_are_the_services_of_the_package(self):
        services = module('stack').stack('multilingual-e5-small', 384)['services']
        aliases = {alias for service in services.values() if isinstance(service.get('networks'), dict) for network in service['networks'].values() for alias in (network or {}).get('aliases', ())}
        self.assertEqual(set(self.generation.SERVICES), set(services) | aliases)

    def test_the_setup_and_the_job_share_one_check(self):
        with patch.object(self.generation, 'choice', side_effect=ValueError('model')) as check:
            with self.assertRaises(ValueError):
                self.first_run.configuration({'provider': 'openai', 'model': 'm', 'key': 'k', 'answers': 'on'}, ORIGIN)
            self.refused(self.pipe, self.OPENAI)
        self.assertEqual(check.call_count, 2)
        with self.assertRaises(ValueError):
            self.first_run.configuration({'provider': 'local', 'model': 'm', 'answers': 'on', 'endpoint': 'http://169.254.169.254/v1'}, ORIGIN)

    def test_the_role_takes_the_lock_and_only_one_option(self):
        with patch.object(self.first_run, 'open_store', return_value=self.store), patch.object(self.first_run, 'configure_generation') as job, patch.object(self.first_run, 'only_one') as lock:
            self.first_run.main('reconfigure')
            self.first_run.main('reconfigure', ['--manual'])
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.first_run.main('reconfigure', ['--key', self.NEW_KEY])
        self.assertEqual([done.args for done in job.call_args_list], [(self.store, False), (self.store, True)])
        self.assertEqual(lock.call_count, 2)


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

    def test_the_options_of_oauth_can_be_set_as_in_the_advanced_deployment(self):
        advanced = self.stack.yaml.safe_load((ROOT/'docker-compose.yml').read_text(encoding='utf-8'))['services']
        for services in (self.stack.stack('multilingual-e5-small', 384)['services'], self.stack.registry_stack('multilingual-e5-small', 384)['services']):
            for name, default in (('MEMORY_OAUTH_DCR', '1'), ('MEMORY_OAUTH_REDIRECT_HOSTS', ''), ('MEMORY_OAUTH_CIMD_HOSTS', '')):
                with self.subTest(name=name):
                    self.assertEqual(services['memory-api']['environment'][name], '${%s:-%s}' % (name, default))
                    self.assertEqual(services['memory-api']['environment'][name], advanced['memory-api']['environment'][name])
                    for file in ('README.md', 'README.es.md', 'variables.env'):
                        self.assertIn(name, (ROOT/'packaging'/'standalone'/file).read_text(encoding='utf-8'))
            proxy = dict(advanced['memory-egress']['environment'])
            self.assertEqual(proxy.pop('MEMORY_EGRESS_ALERT_HOST'), '${MEMORY_ALERT_WEBHOOK_HOST:-}')
            self.assertEqual(services['memory-egress']['environment'], proxy, 'the proxy lets through the same hosts, except the one of the alerts, which the package does not have')
            self.assertNotIn('MEMORY_ALERT', json.dumps(services))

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
        self.assertIn('server/VERSION', workflow)
        self.assertNotIn('inputs.version', workflow)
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
                          'inference': ['provider:/provider:ro'], 'configure-google': ['provider:/provider:ro'], 'reconfigure': ['provider:/provider']})

    def test_the_client_secret_reaches_only_the_api_and_the_root_jobs(self):
        services = self.stack.stack('multilingual-e5-small', 384)['services']
        mounts = {name: volume for name, service in services.items() for volume in service.get('volumes', []) if volume.startswith('identity:')}
        self.assertEqual(mounts, {**dict.fromkeys(('prepare', 'seal', 'memory-api', 'configure-google'), 'identity:/identity'), 'reconfigure': 'identity:/identity:ro'})
        for name, service in services.items():
            self.assertFalse([key for key in service.get('environment', {}) if 'OIDC_GOOGLE' in key or key == 'MEMORY_PUBLIC_URL'], name)

    def test_configure_google_is_a_root_job_that_only_docker_starts(self):
        services = self.stack.stack('multilingual-e5-small', 384)['services']
        job = services['configure-google']
        self.assertEqual({key: job.get(key) for key in ('image', 'user', 'profiles', 'restart', 'networks', 'network_mode', 'cap_add', 'cap_drop', 'read_only', 'security_opt', 'entrypoint',
                                                        'environment', 'volumes', 'ports', 'depends_on')},
                         {'image': self.stack.TAGS['api'], 'user': '0:0', 'profiles': ['configure'], 'restart': 'no', 'networks': ['memory-data'], 'network_mode': None,
                          'cap_add': ['CHOWN', 'DAC_OVERRIDE'], 'cap_drop': ['ALL'], 'read_only': True, 'security_opt': ['no-new-privileges:true'],
                          'entrypoint': ['python', '-m', 'first_run', 'configure-google'], 'environment': {'MEMORY_DSN_FILE': '/database/dsn'},
                          'volumes': ['settings:/state', 'provider:/provider:ro', 'identity:/identity', 'api-dsn:/database:ro'], 'ports': None, 'depends_on': None})
        self.assertEqual([name for name, service in services.items() if 'profiles' in service], ['configure-google', 'reconfigure'], '`up` never starts them')

    def test_reconfigure_is_a_root_job_like_configure_google_and_nobody_has_the_docker_socket(self):
        services = self.stack.stack('multilingual-e5-small', 384)['services']
        google, job = services['configure-google'], services['reconfigure']
        self.assertEqual({**job, 'entrypoint': None, 'volumes': None}, {**google, 'entrypoint': None, 'volumes': None})
        self.assertEqual(job['entrypoint'], ['python', '-m', 'first_run', 'reconfigure'])
        self.assertEqual(job['volumes'], ['settings:/state', 'provider:/provider', 'identity:/identity:ro', 'api-dsn:/database:ro'])
        self.assertNotIn('docker.sock', str(services))
        for name in ('memory-api', 'memory-worker'):  # they end by themselves when the generation changes, and this starts them again
            self.assertEqual(services[name]['restart'], 'unless-stopped')

    def test_a_root_job_seals_the_provider_volume_as_soon_as_the_setup_ends(self):
        # C1 of the second closing round: no later `compose up` is needed; the API waits for it before starting (MainTests).
        services = self.stack.stack('multilingual-e5-small', 384)['services']
        seal = services['seal']
        self.assertEqual({key: seal[key] for key in ('image', 'user', 'network_mode', 'restart', 'cap_add', 'cap_drop', 'read_only', 'entrypoint', 'volumes', 'depends_on')},
                         {'image': self.stack.TAGS['api'], 'user': '0:0', 'network_mode': 'none', 'restart': 'no', 'cap_add': ['CHOWN', 'DAC_OVERRIDE'],
                          'cap_drop': ['ALL'], 'read_only': True, 'entrypoint': ['python', '-m', 'first_run', 'seal'],
                          'volumes': ['settings:/state', 'provider:/provider', 'identity:/identity'], 'depends_on': {'prepare': {'condition': 'service_completed_successfully'}}})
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

    def test_the_two_backup_scripts_go_with_the_compose_file_of_the_registry_and_their_checksum(self):
        self.bundle.write_stack(registry=True, digests=self.digests()[0])
        checksum = self.output/'kairos-backup.sha256'
        self.assertEqual([line.split('  ')[1] for line in checksum.read_bytes().decode().split('\n')[:-1]], ['kairos-backup.sh', 'kairos-backup.ps1'])
        self.assert_sha256sum_verifies(checksum)
        for name in ('kairos-backup.sh', 'kairos-backup.ps1'):
            self.assertEqual((self.output/name).read_bytes(), (ROOT/'packaging/standalone'/name).read_bytes())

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
        listed = (self.output/'SHA256SUMS').read_text()
        self.assertIn('  LICENSE\n', listed)  # MIT asks for its text in every copy
        with zipfile.ZipFile(self.output.parent/(self.output.name + '.zip')) as archive:
            self.assertLessEqual({'kairos-backup.sh', 'kairos-backup.ps1', 'SHA256SUMS'}, set(archive.namelist()))
        for name in ('kairos-backup.sh', 'kairos-backup.ps1'):
            self.assertIn('  ' + name + '\n', listed)
        for page in ('README', 'NOTICE', 'EMBEDDINGS'):  # each page links its other language
            for name in (page + '.md', page + '.es.md'):
                self.assertIn(name, listed)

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
