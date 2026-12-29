"""T-08 and T-09 of ready-for-vps: `scripts/restore-memory.py`, its order of steps and what it leaves when something fails or is cut. Docker is simulated here; `rehearse-restore.py` does it for real."""
import contextlib
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('kairos_restore_memory', ROOT / 'scripts/restore-memory.py')
restore_memory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restore_memory)
deploy = restore_memory.deploy
PASSWORD = 'pa55-that-nobody-sees'
PROJECT = 'kairos-ops-test'


class Cut(BaseException):
    """The machine went off: nothing of the program runs after it."""


class Machine:
    """PostgreSQL, the services and the commands of `memory-admin`, as the order sees them."""
    def __init__(self):
        self.databases, self.running = {'postgres', 'agent_memory'}, ['memory-postgres', 'memory-api', 'memory-worker', 'memory-web', 'memory-mcp', 'memory-backup', 'memory-probe']
        self.log, self.commands, self.users, self.fault, self.undecided, self.closed, self.orphans = [], [], 3, None, [], [], []
        self.identity, self.damaged, self.restarting, self.untold, self.read = {'agent_memory': 'before'}, False, [], [], {'access': True, 'texts': False}

    def happened(self, what):
        self.log.append(what)
        if self.fault and self.fault[0] == what:
            error, self.fault = self.fault[1], None
            raise error

    def run(self, command, timeout=120, extra_env=None):
        self.commands.append(command)
        if command[:2] == ['docker', 'ps']:
            if any('kairos-deploy-' in part for part in command):
                return '\n'.join(self.orphans)
            if '--quiet' in command:
                return 'id-' + next(part for part in command if 'compose.service=' in part).split('service=')[1]
            return ''  # the Compose files of a container
        if 'psql' in command:
            return self.sql([command[i + 1] for i, part in enumerate(command) if part == '-c'], command[command.index('-d') + 1], '--single-transaction' in command)
        if 'restarting' in command:
            return '\n'.join(self.restarting)
        if 'ps' in command:
            return '\n'.join(self.running)
        if 'df' in command:
            return 'Filesystem 1024-blocks Used Available Capacity Mounted\n/dev/x 1 1 99999999 1% /'
        if 'memory-admin' in command:
            return self.admin(command[command.index('memory-admin') + 1:], command)
        if command[:2] == ['docker', 'start']:
            self.happened('start')
            service = command[2].removeprefix('id-')
            self.running += [] if service in self.running else [service]  # as Docker: one that is running stays so
            return ''
        if 'start' in command:
            raise deploy.DeploymentError('service "memory-api" is missing dependency memory-migrate')  # what Compose says in a deployment made by deploy-memory.py
        if 'stop' in command:
            self.happened('stop')
            self.running = [one for one in self.running if one not in command]
            return ''
        if 'up' in command:
            self.log.append('up ' + command[-1])
            self.running.append(command[-1])
            return ''
        raise AssertionError(command)

    def sql(self, statements, database, single):
        text = '; '.join(statements)
        if text.startswith('SELECT datname'):
            return '\n'.join(sorted(self.databases))
        if text.startswith('SELECT count(*) FROM memory.actors'):
            if self.users is None:
                raise deploy.DeploymentError('no')
            return str(self.users)
        if 'document.published' in text:
            return '5 30'
        if text.startswith('SELECT'):
            return '1000'
        names = re.findall(r'(?:DATABASE(?: IF EXISTS)?|TO) (\w+)', text)
        if text.startswith('CREATE'):
            self.databases.add(names[0])
            self.identity[names[0]] = 'copy'
        elif text.startswith('DROP'):
            self.log.append('drop ' + names[0].split('_2')[0])
            self.databases.discard(names[0])
        else:
            assert single, 'the two names change in one transaction'
            self.happened('exchange')
            for old, new in (names[:2], names[2:]):
                self.databases.remove(old)
                self.databases.add(new)
                self.identity[new] = self.identity.pop(old)
            self.happened('exchanged')
        return ''

    def admin(self, arguments, command):
        verb = arguments[0]
        if verb == 'restore-withdrawn':
            if '--dry-run' in arguments:
                decided = [arguments[i + 1] for i, part in enumerate(arguments) if part in ('--project-erased', '--project-kept')]
                self.happened('look')
                if self.damaged and '--unknown' not in arguments:
                    raise deploy.DeploymentError('restore_in_use_unreadable: The database in use cannot be read')
                return json.dumps({**({'read': self.read} if '--unknown' in arguments else {}), 'untold': self.untold, 'untold_total': 25 if self.untold else 0, 'copy_erased': {'versions': {}}, 'undecided': [one for one in self.undecided if one not in decided], 'erase': 1, 'close': {'keys': 2}, 'users_only_in_use': 1})
            self.happened('withdraw')
            self.closed.append(arguments)
            return json.dumps({**({'read': self.read} if '--unknown' in arguments else {}), 'erased': 1, 'closed': {'keys': 2}, 'saved': {'at': 'now', 'open': {'of': self.identity['agent_memory']}}})
        self.happened(verb)
        return json.dumps({'status': 'restored_and_content_verified', 'tables': {'a': 1}})


class RestoreCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.root, self.secrets, self.copies = (self.folder / name for name in ('repository', 'secrets', 'copies'))
        for path in (self.root, self.secrets, self.copies):
            path.mkdir()
        (self.secrets / 'dsn').write_text(f'postgresql://memory:{PASSWORD}@memory-postgres:5432/agent_memory\n', encoding='utf-8')
        self.manifest = {'schema_version': 24, 'created_at': '2099-01-01T00:00:00Z'}  # after any restore of the test, unless it says another thing
        self.copy = self.copies / 'kairos-cycle-1.dump'
        self.copy.write_bytes(b'PGDMP a copy')
        (self.copies / 'kairos-cycle-1.dump.json').write_text(json.dumps({'encrypted': False, **self.manifest}), encoding='utf-8')
        self.machine = Machine()
        self.kept = self.secrets / ('restore-' + PROJECT)
        self.said = ''
        machine = self.machine

        def build(deployment):
            machine.happened('build')

        def run(deployment, *args, **more):
            try:
                return machine.run(*args, **more)
            except deploy.DeploymentError as error:
                deployment.report['command_failure'] = {'details': str(error)}
                raise

        def start(deployment, copy=True):
            assert copy is False
            machine.happened('services')
            machine.running += [one for one in ('memory-api', 'memory-worker', 'memory-mcp', 'memory-web') if one not in machine.running]
        for name, value in (('build_phase', build), ('start_phase', start), ('run', run), ('save_report', lambda deployment: None),
                            ('reap', lambda deployment, name: machine.log.append('reap ' + name)), ('recorded_compose_files', lambda deployment, service: (['docker-compose.yml', service + '.yml'], ''))):
            patched = patch.object(deploy.Deployment, name, value)
            patched.start()
            self.addCleanup(patched.stop)
        inside = patch.object(deploy, 'synced_path', lambda path: False)
        inside.start()
        self.addCleanup(inside.stop)

    def order(self, *arguments, code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                result = restore_memory.main([*arguments, '--project-name', PROJECT, '--api-port', '28790', '--web-port', '25173', '--secret-dir', str(self.secrets)], self.root)
            except SystemExit as error:
                result = error.code
        self.said = out.getvalue()
        self.assertEqual(result, code, self.said)
        self.assertNotIn(PASSWORD, self.said)
        self.assertNotIn(PASSWORD, repr(self.machine.commands))
        return self.said

    def restore(self, *more, code=0):
        return self.order('--copy', str(self.copy), '--apply', *more, code=code)

    def status(self):
        file = self.kept / 'status.json'
        return json.loads(file.read_text(encoding='utf-8')) if file.exists() else None

    def opened(self):
        return next(self.kept.glob('open-*.json'))

    def as_it_was(self):
        """In use the database of before, every service running, and nothing of the attempt."""
        self.assertEqual((self.machine.databases, self.machine.identity['agent_memory']), ({'postgres', 'agent_memory'}, 'before'))
        self.assertEqual(sorted(self.machine.running), sorted(Machine().running))
        self.assertIsNone(self.status())
        self.assertFalse((self.kept / 'work').exists())


class ACopyIsPutInUse(RestoreCase):
    def test_everything_is_known_to_be_good_before_the_service_stops(self):
        said = self.restore()
        self.assertEqual([one for one in self.machine.log if not one.startswith('up')], ['build', 'restore-check', 'migrate', 'look', 'stop', 'withdraw', 'exchange', 'exchanged', 'services', 'probe-provision'])
        self.assertEqual(self.machine.identity['agent_memory'], 'copy')
        before = [name for name in self.machine.databases if name.startswith('agent_memory_before_')]
        self.assertEqual((len(before), self.machine.identity[before[0]]), (1, 'before'))
        self.assertEqual(self.status()['step'], 'complete')
        self.assertTrue(json.loads(self.opened().read_text(encoding='utf-8')))
        self.assertFalse((self.kept / 'work').exists(), 'the copy in the clear does not stay')
        self.assertIn('--undo --apply', said)
        self.assertIn(f'DROP DATABASE {before[0]}', said)
        self.assertEqual(sorted(set(self.machine.running)), sorted(Machine().running), 'the copies and the probe that were running, too')
        self.assertIn('up memory-backup', self.machine.log)
        self.assertNotIn('up memory-alerts', self.machine.log, 'it was not running')

    def test_the_optional_services_start_with_the_files_they_were_made_with(self):
        self.restore()
        command = next(command for command in self.machine.commands if command[-1] == 'memory-backup' and 'up' in command)
        self.assertIn('memory-backup.yml', command)

    def test_without_apply_it_only_says_what_it_would_do(self):
        plan = json.loads(self.order('--copy', str(self.copy)))
        self.assertEqual((plan['mode'], plan['stopped_between'], self.machine.log), ('dry-run', ['stop', 'start'], []))

    def test_whatever_fails_before_the_exchange_leaves_it_as_it_was(self):
        for step, stopped in (('restore-check', False), ('migrate', False), ('look', False), ('stop', True), ('withdraw', True), ('exchange', True)):
            with self.subTest(step=step):
                self.machine.log.clear()
                self.machine.fault = (step, deploy.DeploymentError('it failed'))
                self.restore(code=1)
                self.as_it_was()
                self.assertEqual('start' in self.machine.log, stopped, 'the same containers, and only if they were stopped')
                self.assertNotIn('services', self.machine.log)

    def test_a_postgresql_that_starts_again_is_waited_for(self):
        """Seen in the rehearsal: it answered `the database system is in recovery mode`, and the order gave up with the service stopped."""
        self.machine.fault = ('exchange', deploy.DeploymentError('the database system is in recovery mode'))
        sql, silent = self.machine.sql, []

        def answers(statements, database, single):
            if 'exchange' in self.machine.log and statements[0].startswith('SELECT datname') and len(silent) < 2:
                silent.append(1)
                raise deploy.DeploymentError('the database system is in recovery mode')
            return sql(statements, database, single)
        self.machine.sql = answers
        with patch.object(restore_memory.time, 'sleep'):
            self.restore(code=1)
        self.assertEqual(len(silent), 2)
        self.as_it_was()

    def test_a_service_that_restarts_again_and_again_is_stopped_too_and_is_not_one_of_those_that_come_back(self):
        self.machine.running.remove('memory-worker')
        self.machine.restarting = ['memory-worker']
        self.assertIn('restarting again and again; they are stopped, and if nothing is exchanged they stay stopped: memory-worker', self.restore())
        stop = next(command for command in self.machine.commands if 'stop' in command)
        self.assertIn('memory-worker', stop)
        self.assertNotIn('memory-worker', self.status()['running'])

    def test_what_was_erased_in_the_copy_is_not_read_again_with_the_service_stopped(self):
        self.restore()
        self.assertIn('--copy-erased', self.machine.closed[0])

    def test_if_the_start_fails_the_optional_services_start_and_the_same_order_goes_on(self):
        self.machine.fault = ('services', deploy.DeploymentError('a service did not start'))
        said = self.restore(code=1)
        self.assertIn('ARE exchanged', said)
        self.assertIn('up memory-backup', self.machine.log)
        self.machine.log.clear()
        self.assertIn('Run the order again to restore this copy', self.restore())
        self.assertEqual([one for one in self.machine.log if not one.startswith('up')], ['build', 'services', 'probe-provision'])
        self.assertEqual(self.status()['step'], 'complete')

    def test_a_doubt_about_a_project_is_asked_before_anything_stops(self):
        self.machine.undecided = ['alpha']
        self.assertIn('--project-erased <id>', self.restore(code=1))
        self.assertNotIn('stop', self.machine.log)
        self.as_it_was()
        self.restore('--project-kept', 'alpha')
        self.assertEqual(self.machine.closed[0][self.machine.closed[0].index('--project-kept') + 1], 'alpha')


class WhatCannotBeKnown(RestoreCase):
    def test_a_database_that_cannot_be_read_needs_a_yes_and_then_every_key_goes(self):
        self.machine.users = None
        self.assertIn('--accept-unknown', self.restore(code=1))
        self.as_it_was()
        self.assertIn('NOBODY KNOWS', self.restore('--accept-unknown'))
        self.assertIn('--unknown', self.machine.closed[0])
        self.assertNotIn('--keep-keys', self.machine.closed[0])

    def test_a_database_with_users_that_can_be_read_and_texts_that_cannot(self):
        self.machine.damaged = True
        self.assertIn('--accept-unknown', self.restore(code=1))
        self.as_it_was()
        self.assertIn('NOBODY KNOWS', self.restore('--accept-unknown', '--keep-keys'))
        self.assertEqual([part for part in self.machine.closed[0] if part in ('--unknown', '--keep-keys')], ['--unknown', '--keep-keys'])

    def test_a_failure_of_docker_is_not_a_damaged_database(self):
        """N4 of the security review: one failed look, and every key was revoked and no text erased again."""
        self.machine.fault = ('look', deploy.DeploymentError('Command timed out'))
        self.assertNotIn('NOBODY KNOWS', self.restore('--accept-unknown', code=1))
        self.assertNotIn('stop', self.machine.log)
        self.as_it_was()

    def test_what_nobody_knows_is_said_before_the_service_stops(self):
        self.machine.damaged = True
        self.machine.fault = ('stop', deploy.DeploymentError('it failed'))
        said = self.restore('--accept-unknown', code=1)
        self.assertIn('NOBODY KNOWS', said)
        self.assertIn('the database in use does say: access', said)

    def test_a_database_that_stops_answering_between_the_two_looks_exchanges_nothing(self):
        self.machine.damaged = True
        read, happened = self.machine.read, self.machine.happened

        def changes(what):
            if what == 'withdraw':
                self.machine.read = {'access': False, 'texts': False}
            happened(what)
        self.machine.happened = changes
        self.restore('--accept-unknown', code=1)
        self.machine.happened, self.machine.read = happened, read
        self.as_it_was()

    def test_with_a_database_that_can_be_read_that_yes_changes_nothing(self):
        self.restore('--accept-unknown', '--keep-keys')
        self.assertNotIn('--unknown', self.machine.closed[0], 'what is known is used')

    def test_a_new_server_is_one_without_users(self):
        self.assertIn('this one has users', self.restore('--fresh', '--accept-unknown', code=1))
        self.as_it_was()
        self.machine.users, self.machine.running = 0, []
        self.restore('--fresh', '--accept-unknown')
        self.assertEqual(self.machine.identity['agent_memory'], 'copy')

    def test_options_that_do_not_go_together(self):
        for arguments in (['--undo', '--fresh'], ['--undo', '--accept-unknown', '--keep-keys'], ['--copy', 'x.dump', '--keep-keys'], ['--copy', 'x.dump', '--fresh'], ['--undo', '--copy', 'x'], [], ['--copy', str(self.copies / 'not-there.dump')], ['--copy', '../x; rm']):
            with self.subTest(arguments=arguments):
                self.order(*arguments, code=2)


class Cuts(RestoreCase):
    def cut(self, step, *order):
        self.machine.fault = (step, Cut())
        with patch.object(restore_memory.Restore, 'back', side_effect=Cut), patch.object(restore_memory.Restore, 'clean'), self.assertRaises(Cut):
            self.order(*order)
        self.machine.fault = None

    def test_after_a_cut_before_the_exchange_it_begins_again(self):
        for step in ('restore-check', 'migrate', 'stop', 'withdraw', 'exchange'):
            with self.subTest(step=step):
                self.machine.__init__()
                self.cut(step, '--copy', str(self.copy), '--apply')
                self.assertEqual(self.machine.identity['agent_memory'], 'before')
                self.machine.orphans = ['kairos-deploy-restore-1']
                self.restore()
                self.assertIn('reap kairos-deploy-restore-1', self.machine.log)
                self.assertEqual((self.machine.identity['agent_memory'], self.status()['step']), ('copy', 'complete'))
                self.assertEqual(sorted(name.split('_2')[0] for name in self.machine.databases), ['agent_memory', 'agent_memory_before', 'postgres'], 'the half made one went')
                self.assertEqual(sorted(set(self.machine.running)), sorted(Machine().running))
                (self.kept / 'status.json').unlink()

    def test_after_a_cut_in_the_exchange_it_goes_on_and_does_not_restore_twice(self):
        self.cut('exchanged', '--copy', str(self.copy), '--apply')
        self.machine.log.clear()
        self.restore()
        self.assertNotIn('restore-check', self.machine.log)
        self.assertEqual(len([name for name in self.machine.databases if 'before' in name]), 1)
        self.assertEqual(sorted(set(self.machine.running)), sorted(Machine().running), 'the ones of the first attempt, not the ones that the cut left')

    def test_to_go_back_from_a_restore_that_was_cut(self):
        self.cut('withdraw', '--copy', str(self.copy), '--apply')
        self.assertIn('had not put anything in use', self.order('--undo', '--apply'))
        self.as_it_was()
        self.cut('services', '--copy', str(self.copy), '--apply')
        self.order('--undo', '--apply')
        self.assertEqual(self.machine.identity['agent_memory'], 'before')


class GoingBack(RestoreCase):
    def test_the_database_before_is_in_use_again_and_the_restored_one_is_kept(self):
        self.restore()
        self.machine.log.clear()
        self.order('--undo', '--apply')
        self.assertEqual([one for one in self.machine.log if not one.startswith('up')], ['build', 'content-manifest', 'migrate', 'look', 'stop', 'withdraw', 'exchange', 'exchanged', 'services', 'probe-provision'])
        self.assertIn('--since', self.machine.closed[-1])
        self.assertIn('5 changes of memories and 30 of documents', self.said)
        undone = [name for name in self.machine.databases if name.startswith('agent_memory_undone_')]
        self.assertEqual((self.machine.identity['agent_memory'], self.machine.identity[undone[0]]), ('before', 'copy'))
        self.order('--undo', '--apply', code=1)
        self.assertIn('There is no restore to go back from', self.said)

    def test_it_refuses_a_damaged_database_and_leaves_the_one_in_use(self):
        self.restore()
        self.machine.log.clear()
        self.machine.fault = ('content-manifest', deploy.DeploymentError('a fingerprint differs'))
        self.order('--undo', '--apply', code=1)
        self.assertNotIn('stop', self.machine.log)
        self.assertEqual(self.machine.identity['agent_memory'], 'copy')
        self.assertFalse(any(one.startswith('drop') for one in self.machine.log), 'the database before is never deleted')
        self.order('--undo', '--apply')
        self.assertEqual(self.machine.identity['agent_memory'], 'before', 'a try that failed does not take the way back away')

    def test_a_second_restore_is_another_one_and_the_way_back_is_to_the_first(self):
        self.restore()
        self.machine.identity['agent_memory'] = 'first'
        self.restore()
        self.assertEqual(self.machine.log.count('restore-check'), 2)
        self.assertEqual(sorted(state for name, state in self.machine.identity.items() if 'before' in name), ['before', 'first'], 'neither of the two is lost')
        self.order('--undo', '--apply')
        self.assertEqual(self.machine.identity['agent_memory'], 'first')

    def test_a_restore_that_fails_does_not_take_away_the_way_back_of_the_one_before(self):
        self.restore()
        self.machine.identity['agent_memory'] = 'first'
        for step in ('restore-check', 'exchange'):
            self.machine.fault = (step, deploy.DeploymentError('it failed'))
            self.restore(code=1)
        self.machine.fault = ('withdraw', Cut())
        with patch.object(restore_memory.Restore, 'back', side_effect=Cut), patch.object(restore_memory.Restore, 'clean'), self.assertRaises(Cut):
            self.restore()
        self.assertIn('had not put anything in use', self.order('--undo', '--apply'))
        self.assertEqual(self.machine.identity['agent_memory'], 'first', 'to go back from the one that was cut is not to go back from the one before')
        self.order('--undo', '--apply')
        self.assertEqual(self.machine.identity['agent_memory'], 'before')

    def test_a_way_back_that_fails_does_not_change_what_it_compares_with(self):
        """C1 of the security review: the second try compared with the wrong database, and closed and erased what was legitimate."""
        self.restore()
        saved = self.opened().read_text(encoding='utf-8')
        self.machine.identity['agent_memory'] = 'copy'
        for step in ('withdraw', 'exchange'):
            self.machine.fault = (step, deploy.DeploymentError('somebody is connected'))
            self.order('--undo', '--apply', code=1)
            self.assertEqual(self.opened().read_text(encoding='utf-8'), saved, step)
        self.order('--undo', '--apply')
        self.assertEqual((self.opened().read_text(encoding='utf-8'), self.machine.identity['agent_memory']), (saved, 'before'))

    def test_to_go_back_from_a_restore_that_never_starts(self):
        def never(deployment, copy=True):
            if self.machine.identity['agent_memory'] == 'copy':
                raise deploy.DeploymentError('a service did not start')
            self.machine.running += [one for one in ('memory-api', 'memory-worker', 'memory-mcp', 'memory-web') if one not in self.machine.running]
        with patch.object(deploy.Deployment, 'start_phase', never):
            self.restore(code=1)
            self.order('--undo', '--apply')
        self.assertEqual(self.machine.identity['agent_memory'], 'before')
        self.assertEqual(sorted(set(self.machine.running)), sorted(Machine().running), 'the ones that were running before the restore')

    def test_a_copy_older_than_the_last_restore_asks_to_go_back_first(self):
        """C2 of the security review: what was erased after it is only written in the database that was put aside."""
        self.restore()
        (self.copies / 'kairos-cycle-1.dump.json').write_text(json.dumps({'schema_version': 24, 'created_at': '2020-01-01T00:00:00Z'}), encoding='utf-8')
        self.machine.log.clear()
        self.assertIn('Go back first', self.restore(code=1))
        self.assertNotIn('stop', self.machine.log)
        self.order('--undo', '--apply')
        self.restore()
        self.machine.databases = {name for name in self.machine.databases if 'before' not in name}  # somebody deleted it
        self.made('2021-01-01T00:00:00Z')
        self.assertIn('--accept-unknown', self.restore(code=1))
        self.restore('--accept-unknown')
        self.assertIn('--unknown', self.machine.closed[-1], 'nobody knows any more')

    def made(self, moment):
        (self.copies / 'kairos-cycle-1.dump.json').write_text(json.dumps({'schema_version': 24, 'created_at': moment}), encoding='utf-8')

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    def test_a_copy_of_the_restored_database_after_going_back_is_not_known(self):
        """N1 of the security review: the database in use never had what was written, and erased, in the one that was undone."""
        self.made('2020-01-01T00:00:00Z')
        self.restore()
        nightly = self.now()
        self.order('--undo', '--apply')
        self.made(nightly)
        self.assertIn('another one was in use when this copy was made', self.restore(code=1))
        self.assertNotIn('Go back first', self.said)
        self.restore('--accept-unknown')
        self.assertIn('--unknown', self.machine.closed[-1])

    def test_a_copy_from_before_two_restores_and_a_way_back_is_not_known_either(self):
        """The other case of N1: back in the first restored database, the status no longer said where it came from."""
        self.made('2020-01-01T00:00:00Z')
        between = self.now()
        self.restore()
        later = self.now()
        self.made(later)
        self.restore()
        self.order('--undo', '--apply')
        self.made(between)
        self.assertIn('--accept-unknown', self.restore(code=1))
        self.assertNotIn('Go back first', self.said)

    def test_the_same_copy_or_an_earlier_one_is_known_after_a_restore(self):
        self.made('2020-01-01T00:00:00Z')
        self.restore()
        for moment in ('2020-01-01T00:00:00Z', '2019-01-01T00:00:00Z'):
            self.made(moment)
            self.restore()
            self.assertNotIn('--unknown', self.machine.closed[-1], 'all that the copy has was in the one that was restored, with what was withdrawn')

    def test_after_a_restore_with_doubts_every_earlier_copy_has_them(self):
        self.made('2020-01-01T00:00:00Z')
        self.machine.damaged = True
        self.restore('--accept-unknown')
        self.machine.damaged = False
        self.made('2019-01-01T00:00:00Z')
        self.assertIn('--accept-unknown', self.restore(code=1))
        self.assertNotIn('Go back first', self.said)

    def test_a_version_that_nobody_can_tell_stops_the_way_back_before_the_service(self):
        """N2 of the security review: its event was pruned."""
        self.restore()
        self.machine.log.clear()
        self.machine.untold = [['alpha', 'the-memory', 2]]
        self.assertIn('the-memory version 2 of alpha, and 24 more', self.order('--undo', '--apply', code=1))
        self.assertNotIn('stop', self.machine.log)
        self.assertIn('NOT erased again', self.order('--undo', '--apply', '--accept-unknown'))
        self.assertEqual(self.machine.identity['agent_memory'], 'before')

    def test_a_way_back_that_was_cut_goes_on(self):
        for step, again in (('withdraw', True), ('exchanged', False)):
            with self.subTest(step=step):
                self.machine.__init__()
                self.restore()
                self.machine.fault = (step, Cut())
                with patch.object(restore_memory.Restore, 'back', side_effect=Cut), patch.object(restore_memory.Restore, 'clean'), self.assertRaises(Cut):
                    self.order('--undo', '--apply')
                self.order('--undo', '--apply', code=0)
                self.assertEqual((self.machine.identity['agent_memory'], self.status()['step']), ('before', 'complete'))
                self.assertEqual(self.machine.log.count('withdraw') - self.machine.log.count('restore-check'), 2 if again else 1)

    def test_without_what_was_saved_it_refuses(self):
        self.restore()
        self.opened().unlink()
        self.order('--undo', '--apply', code=1)
        self.assertEqual(self.machine.identity['agent_memory'], 'copy')


class TheKeyAndTheFiles(RestoreCase):
    def encrypted(self):
        import hashlib
        content = b'age-encryption.org/v1 secret'
        self.copy = self.copies / 'kairos-cycle-2.dump.age'
        self.copy.write_bytes(content)
        (self.copies / 'kairos-cycle-2.dump.age.json').write_text(json.dumps({'encrypted': True, 'sha256': hashlib.sha256(content).hexdigest(), **self.manifest}), encoding='utf-8')
        key = self.copies / 'identity.txt'
        key.write_text('AGE-SECRET-KEY-1', encoding='utf-8')
        return key

    def test_the_key_is_read_in_a_container_without_network_and_is_not_copied(self):
        key, asked = self.encrypted(), []
        mode = key.stat().st_mode

        def stream(restore, command, source, target):
            asked.append(command)
            Path(target).write_bytes(b'PGDMP plain')
        with patch.object(restore_memory.Restore, 'stream', stream):
            said = self.restore('--identity', str(key))
        command = asked[0]
        self.assertEqual((command[command.index('--network') + 1], command[command.index('--log-driver') + 1]), ('none', 'none'), 'Docker keeps in its log what a container writes: here, the copy in the clear')
        self.assertIn(f'{key}:/identity:ro', command)
        if os.name != 'nt':
            self.assertEqual(command[command.index('--user') + 1], f'{os.getuid()}:{os.getgid()}')
        self.assertEqual((key.stat().st_mode, key.read_text(encoding='utf-8')), (mode, 'AGE-SECRET-KEY-1'))
        self.assertIn('take the private key away', said)
        self.assertNotIn('AGE-SECRET-KEY', said + ''.join(file.read_text(encoding='utf-8') for file in self.kept.iterdir() if file.is_file()))

    def test_an_encrypted_copy_without_its_key_or_changed_stops_before_anything(self):
        key = self.encrypted()
        self.assertIn('--identity', self.restore(code=1))
        self.as_it_was()
        self.copy.write_bytes(b'age-encryption.org/v1 other')
        self.assertIn('download it again', self.restore('--identity', str(key), code=1))
        self.as_it_was()

    def test_a_copy_of_a_later_version_or_that_does_not_say_it_is_refused(self):
        self.assertGreaterEqual(restore_memory.newest_schema(), 24)
        for manifest in ({'schema_version': restore_memory.newest_schema() + 1}, {}, {'schema_version': 'x'}):
            with self.subTest(manifest=manifest):
                (self.copies / 'kairos-cycle-1.dump.json').write_text(json.dumps({'created_at': '2099-01-01T00:00:00Z', **manifest}), encoding='utf-8')
                self.restore(code=1)
                self.as_it_was()

    def test_a_folder_that_cannot_be_cleaned_is_named(self):
        with patch.object(restore_memory.shutil, 'rmtree', side_effect=PermissionError):
            self.assertRegex(self.restore(), r'WARNING: .*work could not be deleted .*IN THE CLEAR')

    def test_each_file_is_mounted_alone_and_only_to_be_read(self):
        self.restore()
        mounts = [command[i + 1] for command in self.machine.commands for i, part in enumerate(command) if part == '-v' and command[:2] != ['docker', 'run'] and '/restore/' in command[i + 1]]
        self.assertTrue(mounts)
        for mount in mounts:
            self.assertRegex(mount, r'work[\\/][a-z.]+:/restore/[a-z.]+:ro$')

    def test_the_lock_is_the_one_of_the_deployments(self):
        lock = deploy.DeployLock(self.root / '.private' / ('rehearsal-' + PROJECT), PROJECT)
        lock.acquire()
        try:
            self.assertIn('deployment_locked', self.restore(code=deploy.EXIT_LOCKED))
        finally:
            lock.release()
        self.assertEqual(self.machine.log, [])


if __name__ == '__main__':
    unittest.main()
