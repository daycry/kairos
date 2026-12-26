"""T-16 (K-03): the result of the last scheduled copy and of the last probe, as the portal and the alerts read it. No database."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from memory_platform import admin, observability, operation_status
from memory_platform.backup import BackupError

HOUR = 3600.0


class StatusFixture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(observability.remove_logging)  # `admin probe` and `backup-cycle` set up the log of the process, whose filter would run in the tests that follow
        self.folder = Path(folder.name)
        self.enterContext(patch.dict(os.environ, MEMORY_STATUS_DIR=str(self.folder)))

    def state(self, now, kind='backup'):
        return operation_status.summary(kind, now)['state']


class StatusTests(StatusFixture):
    def test_an_installation_without_scheduled_copies_is_not_a_failure(self):
        none = {'state': 'not_scheduled', 'interval_seconds': None, 'last_run_at': None, 'last_success_at': None, 'failing_since': None, 'late_since': None, 'code': None}
        self.assertEqual(operation_status.summary('backup', 0), none)
        with patch.dict(os.environ):
            del os.environ['MEMORY_STATUS_DIR']  # the quick package, and a command by hand
            operation_status.started('backup', 60, 200)
            operation_status.finished('backup', True)
            self.assertEqual(operation_status.summary('backup', 0), none)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_the_life_of_a_scheduled_copy(self):
        operation_status.started('backup', 24*HOUR, 49*HOUR, now=0)
        self.assertEqual((self.state(48*HOUR), self.state(50*HOUR)), ('waiting', 'late'), 'the first one never ended')
        operation_status.finished('backup', True, now=1*HOUR)
        self.assertEqual((self.state(2*HOUR), self.state(49*HOUR), self.state(51*HOUR)), ('ok', 'ok', 'late'))
        self.assertEqual(operation_status.summary('backup', 51*HOUR)['late_since'], 50*HOUR)
        operation_status.finished('backup', False, 'backup_offsite_failed', now=25*HOUR)
        operation_status.finished('backup', False, 'backup_dump_failed', now=49*HOUR)
        found = operation_status.summary('backup', 50*HOUR)
        self.assertEqual((found['state'], found['code'], found['failing_since'], found['last_run_at'], found['last_success_at']), ('failed', 'backup_dump_failed', 25*HOUR, 49*HOUR, 1*HOUR))
        operation_status.finished('backup', True, now=73*HOUR)
        found = operation_status.summary('backup', 74*HOUR)
        self.assertEqual((found['state'], found['code'], found['failing_since']), ('ok', None, None))

    def test_a_restart_of_the_service_does_not_hide_that_it_is_late(self):
        operation_status.started('backup', 24*HOUR, 49*HOUR, now=0)
        for now in range(0, 60, 10):
            operation_status.started('backup', 24*HOUR, 49*HOUR, now=now*HOUR)  # it dies in every start
        self.assertEqual(self.state(50*HOUR), 'late')

    def test_a_run_by_hand_is_seen_and_is_never_late(self):
        operation_status.finished('backup', True, now=0)
        self.assertEqual(self.state(1000*HOUR), 'ok')

    def test_a_file_that_cannot_be_read_is_not_an_installation_without_copies(self):
        for text in ('{', '[]', '{"ok": 1, "last_run_at": "x"}', '{"last_run_at": 1e999}', ' '*70000):
            with self.subTest(text=text[:20]):
                (self.folder / 'backup.json').write_text(text, encoding='utf-8')
                self.assertEqual(self.state(0), 'unknown')
        operation_status.finished('backup', True, now=0)
        self.assertEqual(self.state(1), 'ok', 'the next run writes it again')

    def test_a_date_in_the_future_is_never_good_news(self):
        """The clock was wrong when it was written."""
        operation_status.finished('backup', True, now=1000*HOUR)
        self.assertEqual(self.state(1*HOUR), 'unknown')
        self.assertEqual(self.state(1000*HOUR-1), 'ok', 'the moment between two reads of the clock')
        operation_status.finished('backup', False, 'backup_dump_failed', now=2*HOUR)
        found = operation_status.summary('backup', 3*HOUR)
        self.assertEqual((found['state'], found['last_success_at'], found['failing_since']), ('failed', None, 2*HOUR))
        operation_status.forget('backup')
        operation_status.started('backup', 24*HOUR, 49*HOUR, now=1000*HOUR)
        self.assertEqual(self.state(1*HOUR), 'unknown')
        operation_status.started('backup', 24*HOUR, 49*HOUR, now=1*HOUR)
        self.assertEqual((self.state(2*HOUR), self.state(60*HOUR)), ('waiting', 'late'))

    def test_only_a_closed_word_is_kept(self):
        operation_status.finished('probe', False, 'postgresql://memory:hunter2@db/x', now=0)
        self.assertEqual(operation_status.summary('probe', 1)['code'], 'failed')
        self.assertNotIn('hunter2', (self.folder / 'probe.json').read_text(encoding='utf-8'))

    def test_a_volume_that_cannot_be_written_stops_nobody(self):
        with patch.dict(os.environ, MEMORY_STATUS_DIR=str(self.folder / 'missing')), self.assertLogs('kairos', 'WARNING') as logs:
            operation_status.finished('backup', True)
        self.assertIn('operation_status_failed', logs.output[0])


class CommandTests(StatusFixture):
    """What `backup-cycle` and `probe` leave written."""

    def probe(self, *reports, loop=False):
        answers = iter(reports)
        with patch('memory_platform.probe.probe_command', lambda *args, **kwargs: next(answers)), patch.object(admin, 'LOOP_CYCLES', len(reports)), \
                patch('memory_platform.admin.time', SimpleNamespace(sleep=lambda seconds: None)), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            try:
                admin.main(['probe', '--metrics-file', str(self.folder / 'x.prom')] + (['--loop'] if loop else []))
            except SystemExit:
                pass
        return json.loads((self.folder / 'probe.json').read_text(encoding='utf-8')) if (self.folder / 'probe.json').exists() else None

    def test_the_probe(self):
        good, bad = {'status': 'probe_ok', 'code': None}, {'status': 'probe_failed', 'stage': 'index', 'code': 'timeout'}
        found = self.probe(good, bad, loop=True)
        self.assertEqual((found['ok'], found['code'], found['interval_seconds']), (False, 'timeout', 300))
        self.assertGreater(found['late_after'], 3*300)
        self.assertEqual(self.probe(dict(good, queue={'stuck': True, 'oldest_pending_seconds': 1, 'threshold_seconds': 1}))['ok'], True, 'the queue has an alert of its own')

    def test_a_probe_that_did_not_get_to_check_says_nothing(self):
        for code in ('interrupted', 'busy'):
            with self.subTest(code=code):
                self.assertIsNone(self.probe({'status': 'probe_failed', 'stage': 'setup', 'code': code}))

    def copy(self, cycle, cycles=1):
        recipients = self.folder / 'recipients.txt'
        recipients.write_text('age1' + 'q'*58 + '\n', encoding='ascii')
        environment = {'MEMORY_DSN': 'postgresql://memory@database.invalid/agent_memory', 'MEMORY_BACKUP_DESTINATION': 'dir:' + str(self.folder.resolve() / 'offsite'), 'MEMORY_BACKUP_INTERVAL': '12h',
                       'MEMORY_BACKUP_RECIPIENTS_FILE': str(recipients)}
        with patch.dict(os.environ, environment), patch.object(admin, 'LOOP_CYCLES', cycles), patch('memory_platform.offsite.time.sleep', lambda seconds: None), patch.object(admin, 'run_cycle', cycle), patch.object(admin, 'encryption_plan', lambda *args: ['age1']), \
                patch.object(admin, 'parse_destination', lambda value: None), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            admin.main(['backup-cycle', '--loop', '--output-dir', str(self.folder / 'copies')])
        return json.loads((self.folder / 'backup.json').read_text(encoding='utf-8'))

    def refused(self, kind, arguments, **environment):
        """The state after a service that refuses to start: no copy is made, no probe runs, and the database is not there."""
        recipients = self.folder / 'recipients.txt'
        recipients.write_text('age1' + 'q'*58 + '\n', encoding='ascii')
        good = {'MEMORY_DSN': 'postgresql://memory@database.invalid/agent_memory', 'MEMORY_BACKUP_DESTINATION': 'dir:' + str(self.folder.resolve() / 'offsite'), 'MEMORY_BACKUP_RECIPIENTS_FILE': str(recipients)}
        operation_status.forget(kind)
        with patch.dict(os.environ, dict(good, **environment)), patch.object(admin, 'LOOP_CYCLES', 0), patch('memory_platform.backup.shutil.which', lambda name: name), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            with self.assertRaises(BaseException):
                admin.main(arguments)
        found = operation_status.summary(kind)
        return found['state'], found['code']

    def test_a_copy_that_refuses_to_start_has_failed(self):
        arguments = ['backup-cycle', '--loop', '--output-dir', str(self.folder / 'copies')]
        for name, value, code in (('MEMORY_BACKUP_DESTINATION', '', 'backup_destination_invalid'), ('MEMORY_BACKUP_DESTINATION', 'ftp://x', 'backup_destination_invalid'), ('MEMORY_BACKUP_INTERVAL', 'daily', 'backup_config_invalid'),
                                  ('MEMORY_BACKUP_KEEP', 'x', 'backup_keep_invalid'), ('MEMORY_BACKUP_REMOTE_KEEP', '0', 'backup_keep_invalid'), ('MEMORY_BACKUP_REQUIRE_ENCRYPTION', 'perhaps', 'backup_config_invalid'),
                                  ('MEMORY_BACKUP_RECIPIENTS_FILE', '', 'backup_encryption_required'), ('MEMORY_BACKUP_RECIPIENTS_FILE', str(self.folder / 'missing.txt'), None),
                                  ('MEMORY_MAX_ATTEMPTS', '0', 'settings_invalid'), ('MEMORY_DSN', 'not a dsn', 'settings_invalid')):
            with self.subTest(name=name, value=value):
                state, said = self.refused('backup', arguments, **{name: value})
                self.assertEqual(state, 'failed')
                if code:
                    self.assertEqual(said, code)
        self.assertEqual(self.refused('backup', arguments + ['--prune-tables'], MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS='x'), ('failed', 'retention_invalid'))

    def test_a_probe_that_refuses_to_start_has_failed(self):
        self.assertEqual(self.refused('probe', ['probe', '--loop', '--metrics-file', str(self.folder / 'x.prom')], MEMORY_PROBE_INTERVAL='5m'), ('failed', 'interval_invalid'))

    def test_a_loop_says_again_how_often_it_runs(self):
        """The file was lost, or `forget` was used, while the service ran: without its interval it would never be late."""
        def lose(*args, **kwargs):
            operation_status.forget('backup')
            return {'path': 'x'}
        with patch.object(admin, 'LOOP_CYCLES', 2):
            self.copy(lose, cycles=2)
            self.assertEqual(self.copy(lose, cycles=2)['ok'], True)
        calls = []

        def once(*args, **kwargs):
            if not calls:
                operation_status.forget('backup')
            calls.append(1)
            return {'path': 'x'}
        self.assertEqual(self.copy(once, cycles=2)['interval_seconds'], 12*HOUR)

    def test_the_scheduled_copy(self):
        found = self.copy(lambda *args, **kwargs: {'path': 'x'})
        self.assertEqual((found['ok'], found['interval_seconds'], found['late_after']), (True, 12*HOUR, 25*HOUR))

        def fail(*args, **kwargs):
            raise BackupError('backup_dump_failed', 'a message that is not kept')
        found = self.copy(fail)
        self.assertEqual((found['ok'], found['code']), (False, 'backup_dump_failed'))
        self.assertNotIn('message', json.dumps(found))


if __name__ == '__main__':
    unittest.main()
