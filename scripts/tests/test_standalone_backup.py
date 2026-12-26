"""kairos-backup.sh and kairos-backup.ps1, run whole against fake_docker.py: no container, volume or network of the machine is touched. Each scenario runs with every shell there is: `sh` always, Windows
PowerShell or `pwsh` when the machine has it."""
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT/'packaging/standalone'
sys.path.insert(0, str(PACKAGE))
import stack  # noqa: E402

FAKE = Path(__file__).with_name('fake_docker.py')
VOLUMES = tuple(stack.stack('model', 384)['volumes'])
IMAGE = 'kairos-local/api:0.9.0'
SH, POWERSHELL = shutil.which('sh'), shutil.which('powershell') or shutil.which('pwsh')
SHELLS = [name for name, program in (('sh', SH), ('ps1', POWERSHELL)) if program]
COPY = 'cópia de seguridad'  # spaces and accents in every folder


def quoted(value):
    return "'" + str(value).replace("'", "''") + "'"


class Machine:
    """A folder with an installation, its volumes and its containers, and one of the two scripts."""

    def __init__(self, shell, project='kairos', running=True, fault=None, compose='compose.yaml', env='KAIROS_PORT=15361\n'):
        self.shell, self.temporary = shell, tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.temporary.name).resolve()
        self.docker = self.root/'docker'
        self.home = self.root/'instalación de Kairos'
        self.work = self.root/'my copies'
        for folder in (self.docker/'volumes', self.docker/'bin', self.home, self.work):
            folder.mkdir(parents=True)
        self.compose = self.home/compose
        self.compose.write_bytes(f'services:\n  memory-api:\n    image: {IMAGE}\n  memory-web:\n    image: kairos-local/web:0.9.0\n'.encode())
        if env is not None:
            (self.home/'.env').write_text(env, newline='\n')
        for name in VOLUMES:
            self.volume(f'{project}_{name}', f'data of {name}')
        labels = {'project': project, 'oneoff': 'False', 'config_files': str(self.compose), 'environment_file': '' if env is None else str(self.home/'.env')}
        self.state = {'images': [IMAGE], 'fault': fault, 'containers': [
            dict(labels, id=f'{index}' * 12, service=service, image=image, running=running and service != 'prepare', volumes=[f'{project}_{name}' for name in volumes])
            for index, (service, image, volumes) in enumerate((('prepare', IMAGE, VOLUMES), ('memory-postgres', 'kairos-local/postgres:0.9.0', ('memory-postgres-data', 'db-password')),
                                                               ('memory-api', IMAGE, ('api-dsn', 'settings', 'provider', 'identity'))), 1)]}
        self.save()
        stub = self.docker/'bin/docker'
        stub.write_text(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "{FAKE.as_posix()}" "$@"\n', newline='\n')
        stub.chmod(0o755)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.temporary.cleanup()

    def save(self):
        (self.docker/'state.json').write_text(json.dumps(self.state), encoding='utf-8')

    def volume(self, name, text):
        (self.docker/'volumes'/name/'folder').mkdir(parents=True)
        (self.docker/'volumes'/name/'file').write_text(text)
        (self.docker/'volumes'/name/'folder/.hidden').write_text(text[::-1])

    def data(self, prefix):
        return {path.relative_to(self.docker/'volumes').as_posix().removeprefix(prefix): path.read_text() for path in sorted((self.docker/'volumes').rglob('*'))
                if path.is_file() and path.relative_to(self.docker/'volumes').as_posix().startswith(prefix)}

    def running(self):
        return [c['service'] for c in json.loads((self.docker/'state.json').read_text(encoding='utf-8'))['containers'] if c['running']]

    def calls(self, *start):
        log = self.docker/'calls.jsonl'
        calls = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
        return [call for call in calls if call[:len(start)] == list(start)]

    def command(self, action, *folder, project=None, compose=None):
        dash = '--' if self.shell == 'sh' else '-'
        options = [value for name, given in (('project', project), ('compose', compose)) if given for value in (dash + name, str(given))]
        if self.shell == 'sh':
            return [SH, str(PACKAGE/'kairos-backup.sh'), action, *options, *map(str, folder)]
        call = ' '.join([f'& {quoted(PACKAGE/"kairos-backup.ps1")}', action, *(value if value.startswith('-') else quoted(value) for value in options), *map(quoted, folder)])
        return [POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', f'function docker {{ & {quoted(sys.executable)} {quoted(FAKE)} @args }}; {call}; exit $LASTEXITCODE']

    def start(self, *args, **options):
        env = dict(os.environ, FAKE_DOCKER=str(self.docker), MSYS_NO_PATHCONV='1', MSYS2_ARG_CONV_EXCL='*', PATH=str(self.docker/'bin') + os.pathsep + os.environ['PATH'])
        return subprocess.Popen(self.command(*args, **options), cwd=self.work, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=os.name == 'posix')

    def run(self, *args, **options):
        process = self.start(*args, **options)
        output = process.communicate(timeout=600)[0].decode('utf-8', 'replace')
        return process.returncode, output


def each_shell(**options):
    """The scenario runs once with each shell, on a machine of its own."""
    def decorate(test):
        @functools.wraps(test)
        def scenario(self):
            for shell in SHELLS:
                with self.subTest(shell=shell), Machine(shell, **options) as machine:
                    test(self, machine)
        del scenario.__wrapped__
        return scenario
    return decorate


class BackupTests(unittest.TestCase):
    def refused(self, machine, expected, *args, **options):
        """The command ends before it stops, copies or writes anything."""
        code, output = machine.run(*args, **options)
        self.assertEqual(code, 1, output)
        self.assertRegex(output, expected)
        self.assertEqual([call for call in machine.calls() if call[0] == 'start' or call[-1] == 'stop'], [])
        self.assertEqual(machine.running(), ['memory-postgres', 'memory-api'])
        return output

    def not_valid(self, machine, code, output):
        self.assertNotIn(code, (0, None), output)
        self.assertTrue((machine.work/COPY/'INVALID.txt').is_file(), output)
        self.assertIn('NOT valid', output)
        self.assertNotIn('The copy is valid', output)

    def copied(self, machine):
        code, output = machine.run('copy', COPY)
        self.assertEqual(code, 0, output)
        return machine.work/COPY

    @each_shell()
    def test_a_copy_holds_the_six_volumes_and_the_files_and_what_was_running_runs_again(self, machine):
        code, output = machine.run('copy', COPY)
        self.assertEqual(code, 0, output)
        copy = machine.work/COPY
        names = {'compose.yaml', '.env', 'kairos-copy.txt', *(name + '.tar' for name in VOLUMES)}
        self.assertEqual({path.name for path in copy.iterdir()}, names | {'SHA256SUMS'})
        listed = dict(reversed(re.split(r' [ *]', line)) for line in (copy/'SHA256SUMS').read_text().splitlines())
        self.assertEqual(listed, {name: hashlib.sha256((copy/name).read_bytes()).hexdigest() for name in names})
        for name in VOLUMES:
            with tarfile.open(copy/(name + '.tar')) as tar:
                self.assertEqual(tar.extractfile('./file').read().decode(), f'data of {name}')
        self.assertEqual((copy/'compose.yaml').read_bytes(), machine.compose.read_bytes())
        self.assertEqual((copy/'.env').read_bytes(), b'KAIROS_PORT=15361\n')
        self.assertRegex((copy/'kairos-copy.txt').read_bytes().decode(), rf'\Aproject=kairos\nversion=0\.9\.0\nimage={IMAGE}\ndate=\d{{4}}-\d\d-\d\dT\d\d:\d\d:\d\dZ\n\Z')
        self.assertEqual(machine.running(), ['memory-postgres', 'memory-api'])
        self.assertEqual(machine.calls('start'), [['start', '2' * 12, '3' * 12]], 'only what was running, the database first')
        self.assertIn('passwords', output)
        if os.name == 'posix' and machine.shell == 'sh':
            self.assertEqual(copy.stat().st_mode & 0o777, 0o700)
            self.assertEqual({(copy/name).stat().st_mode & 0o077 for name in names}, {0})

    @each_shell(running=False)
    def test_what_was_stopped_stays_stopped(self, machine):
        self.copied(machine)
        self.assertEqual(machine.running(), [])
        self.assertEqual(machine.calls('start'), [])

    @each_shell(env=None)
    def test_without_env_the_copy_has_an_empty_one_and_says_so(self, machine):
        code, output = machine.run('copy', COPY)
        self.assertEqual((code, (machine.work/COPY/'.env').read_bytes()), (0, b''), output)
        self.assertIn('There is no .env', output)

    @each_shell(fault='late write')
    def test_a_copy_that_differs_from_its_volume_is_marked_and_kairos_runs_again(self, machine):
        self.not_valid(machine, *machine.run('copy', COPY))
        self.assertEqual(machine.running(), ['memory-postgres', 'memory-api'])

    @each_shell(fault='stop')
    def test_a_stop_that_fails_halfway_starts_again_what_was_stopped(self, machine):
        self.not_valid(machine, *machine.run('copy', COPY))
        self.assertEqual(machine.running(), ['memory-postgres', 'memory-api'])

    @each_shell(fault='start')
    def test_a_kairos_that_does_not_start_again_is_an_error_of_a_valid_copy(self, machine):
        code, output = machine.run('copy', COPY)
        self.assertEqual(code, 1, output)
        self.assertIn('docker compose -p kairos start', output)
        self.assertIn('The copy is valid', output)
        self.assertFalse((machine.work/COPY/'INVALID.txt').exists())

    @each_shell(fault='start twice')
    def test_a_start_that_is_cut_is_tried_again(self, machine):
        self.copied(machine)
        self.assertEqual((machine.running(), len(machine.calls('start'))), (['memory-postgres', 'memory-api'], 3))

    @unittest.skipUnless(os.name == 'posix', 'the signal of Ctrl-C reaches a group of processes only on Linux and macOS; on Windows it was rehearsed by hand')
    def test_ctrl_c_starts_kairos_again_and_marks_the_copy(self):
        for interrupt in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=interrupt.name), Machine('sh', fault='hang') as machine:
                process = machine.start('copy', COPY)
                for _ in range(300):
                    if (machine.docker/'hanging').exists():
                        break
                    time.sleep(0.1)
                self.assertEqual(machine.running(), [])
                os.killpg(process.pid, interrupt)
                output = process.communicate(timeout=30)[0].decode()
                self.not_valid(machine, process.returncode, output)
                self.assertEqual(machine.running(), ['memory-postgres', 'memory-api'])
                self.assertEqual(len(machine.calls('rm', '-f')), 1, 'its container does not stay')

    @each_shell()
    def test_it_refuses_before_it_stops_anything(self, machine):
        (machine.work/COPY).mkdir()
        (machine.work/COPY/'mine.txt').write_text('mine')
        self.refused(machine, 'new folder', 'copy', COPY)
        self.assertEqual([path.name for path in (machine.work/COPY).iterdir()], ['mine.txt'])
        self.refused(machine, 'other_memory-postgres-data does not exist', 'copy', project='other')
        self.refused(machine, 'not a project name', 'copy', project='no/es')
        other = machine.home/'kairos-compose-0.8.0.yaml'
        other.write_text('services:\n  memory-api:\n    image: kairos-local/api:0.8.0\n')
        self.refused(machine, 'another version', 'copy', compose=other)
        self.refused(machine, 'no Compose file', 'copy', compose=machine.home/'missing.yaml')
        shutil.rmtree(machine.docker/'volumes/kairos_identity')
        self.refused(machine, 'kairos_identity does not exist', 'copy')
        self.assertEqual([path.name for path in machine.work.iterdir()], [COPY], 'no folder is left')

    @each_shell()
    def test_it_refuses_with_the_env_lost_or_the_volumes_in_use(self, machine):
        machine.state['containers'].append(dict(machine.state['containers'][0], id='9' * 12, service='reconfigure', oneoff='True', running=True))
        machine.save()
        code, output = machine.run('copy', COPY)
        self.assertEqual((code, machine.calls('start')), (1, []), output)
        self.assertIn('another container uses these volumes: /' + '9' * 12, output)
        machine.state['containers'].pop()
        machine.save()
        (machine.home/'.env').unlink()
        self.refused(machine, r'\.env of the installation is no longer', 'copy', COPY)

    @each_shell(fault='space')
    def test_without_space_nothing_is_stopped_and_no_folder_is_left(self, machine):
        self.refused(machine, r'Not enough space: \d+ MB needed', 'copy', COPY)
        self.assertEqual(list(machine.work.iterdir()), [])

    @each_shell()
    def test_a_removed_installation_is_copied_with_its_compose_file(self, machine):
        machine.state['containers'] = []
        machine.save()
        code, output = machine.run('copy', COPY)
        self.assertEqual(code, 1, output)
        self.assertIn('has no containers', output)
        code, output = machine.run('copy', COPY, compose=machine.compose)
        self.assertEqual(code, 0, output)

    @each_shell()
    def test_a_restore_goes_next_to_what_there_is_and_starts_nothing(self, machine):
        copy = self.copied(machine)
        before = machine.data('kairos_')
        (machine.docker/'volumes/kairos_settings/file').write_text('damaged later')
        (machine.docker/'calls.jsonl').unlink()
        code, output = machine.run('restore', COPY)
        self.assertEqual(code, 0, output)
        self.assertEqual(machine.data('kairos2_'), before)
        self.assertEqual(machine.data('kairos_')['settings/file'], 'damaged later')
        for name in ('compose.yaml', '.env'):
            self.assertEqual((machine.work/'kairos2'/name).read_bytes(), (copy/name).read_bytes())
        self.assertEqual(machine.calls('start') + machine.calls('compose'), [])
        self.assertTrue(all(':/copy:ro' in ' '.join(call) for call in machine.calls('run')))
        orders = [line.strip() for line in output.splitlines() if line.startswith('  docker')]
        installed, restored = f'docker compose -p kairos -f "{machine.compose}"', re.escape('docker compose -p kairos2 -f "') + r'.*kairos2[\\/]compose\.yaml"'
        self.assertEqual([orders[0], orders[3]], [installed + ' down', installed + ' up -d'])
        self.assertRegex(orders[1], restored + ' up -d$')
        self.assertRegex(orders[2], restored + ' down$')
        # Again: nothing that exists is written.
        code, output = machine.run('restore', COPY)
        self.assertEqual(code, 1, output)
        self.assertIn('kairos2_memory-postgres-data already exists', output)
        self.assertEqual(machine.data('kairos2_'), before)

    @each_shell()
    def test_a_restore_never_writes_in_the_volumes_of_the_copy(self, machine):
        self.copied(machine)
        before = machine.data('kairos_')
        code, output = machine.run('restore', COPY, project='kairos')
        self.assertEqual((code, machine.data('kairos_')), (1, before), output)
        shutil.rmtree(machine.docker/'volumes/kairos_memory-postgres-data')
        code, output = machine.run('restore', COPY, project='kairos')
        self.assertEqual(code, 1, output)
        self.assertIn('kairos_db-password already exists', output)
        self.assertFalse((machine.docker/'volumes/kairos_memory-postgres-data').exists())

    @each_shell()
    def test_a_damaged_copy_is_not_restored(self, machine):
        def altered(name):
            def change(copy):
                data = bytearray((copy/name).read_bytes())
                data[len(data) // 2] ^= 1
                (copy/name).write_bytes(data)
            return change

        def unlisted(name):
            def change(copy):
                lines = (copy/'SHA256SUMS').read_bytes().splitlines(keepends=True)
                (copy/'SHA256SUMS').write_bytes(b''.join(line for line in lines if name not in line))
            return change
        changes = {'a volume': altered('memory-postgres-data.tar'), 'the .env': altered('.env'), 'the Compose file': altered('compose.yaml'), 'a missing volume': lambda copy: (copy/'identity.tar').unlink(),
                   'a volume that the manifest forgot': unlisted(b'provider.tar'), 'no manifest': lambda copy: (copy/'SHA256SUMS').unlink(), 'not finished': lambda copy: (copy/'INVALID.txt').touch()}
        copy = self.copied(machine)
        for number, (name, change) in enumerate(changes.items()):
            with self.subTest(change=name):
                other = machine.work/f'copy {number}'
                shutil.copytree(copy, other)
                change(other)
                code, output = machine.run('restore', other)
                self.assertEqual(code, 1, output)
                self.assertEqual(machine.data('kairos2_'), {}, 'no volume')
                self.assertFalse((machine.work/'kairos2').exists())

    @each_shell()
    def test_a_restore_that_does_not_end_says_which_volumes_not_to_use(self, machine):
        self.copied(machine)
        machine.state['fault'] = 'restore'
        machine.save()
        code, output = machine.run('restore', COPY)
        self.assertEqual(code, 1, output)
        self.assertIn('Do not use the volumes kairos2_*', output)
        self.assertNotIn('Restored next to', output)

    @each_shell()
    def test_a_restore_without_the_images_of_the_zip_says_how_to_load_them(self, machine):
        self.copied(machine)
        machine.state['images'] = []
        machine.save()
        code, output = machine.run('restore', COPY)
        self.assertEqual((code, machine.data('kairos2_')), (1, {}), output)
        self.assertIn('docker image load -i images.tar', output)

    @each_shell()
    def test_a_wrong_command_shows_how_to_use_it(self, machine):
        for args in (('restore',), ('delete',)):
            code, output = machine.run(*args)
            self.assertEqual(code, 2, output)
            self.assertRegex(output, r'kairos-backup\.\w+ restore \[--?project kairos2\] FOLDER'.replace('project', '[Pp]roject'))


class ScriptTextTests(unittest.TestCase):
    """What both scripts share, also where there is no PowerShell to run the second one."""

    def setUp(self):
        self.text = {name: (PACKAGE/name).read_bytes() for name in ('kairos-backup.sh', 'kairos-backup.ps1')}

    def test_the_jobs_and_the_volumes_are_the_same_in_both(self):
        sh, ps1 = (self.text[name].decode('ascii') for name in ('kairos-backup.sh', 'kairos-backup.ps1'))
        jobs = dict(re.findall(r"^(\w+)_job='(.*?)'$", sh, re.S | re.M))
        self.assertEqual(set(jobs), {'space', 'copy', 'verify', 'restore'})
        self.assertEqual(jobs, dict(re.findall(r"^\$(\w+)Job = @'\n(.*?)\n'@$", ps1, re.S | re.M)))
        for name, job in jobs.items():
            self.assertNotRegex(job, r'["\'\\]', name)  # Windows PowerShell 5.1 does not pass them whole to a program
        self.assertEqual(re.search(r"^volumes='(.*)'$", sh, re.M)[1].split(), list(re.findall(r"'([a-z-]+)'", re.search(r'^\$volumes = (.*)$', ps1, re.M)[1])))
        self.assertEqual(set(re.search(r"^volumes='(.*)'$", sh, re.M)[1].split()), set(VOLUMES))

    def test_they_never_delete_a_volume(self):
        for name, text in self.text.items():
            self.assertNotIn(b'\r', text, name)
            self.assertNotRegex(text.decode('ascii'), r'volume (rm|prune)|down (-v|--volumes)|system prune')  # ASCII: Windows PowerShell 5.1 reads a file without a mark in the code page of the machine


if __name__ == '__main__':
    unittest.main()
