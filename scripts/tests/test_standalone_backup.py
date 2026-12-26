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
PUBLISHED = 'ghcr.io/daycry/kairos:0.9.0-api@sha256:' + 'a' * 64
SH, POWERSHELL = shutil.which('sh'), shutil.which('powershell') or shutil.which('pwsh')
SHELLS = [name for name, program in (('sh', SH), ('ps1', POWERSHELL)) if program]
COPY = 'cópia de seguridad'  # spaces and accents in every folder


def quoted(value):
    return "'" + str(value).replace("'", "''") + "'"


class Machine:
    """A folder with an installation, its volumes and its containers, and one of the two scripts."""

    def __init__(self, shell, project='kairos', running=True, fault=None, image=IMAGE, env='KAIROS_PORT=15361\n'):
        self.shell, self.temporary = shell, tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.temporary.name).resolve()
        self.docker = self.root/'docker'
        self.home = self.root/"l'instalación de $HOME"  # what a shell would change in a command that is pasted
        self.work = self.root/'my copies `$1`'
        for folder in (self.docker/'volumes', self.docker/'bin', self.home, self.work):
            folder.mkdir(parents=True)
        self.compose = self.home/'compose.yaml'
        self.compose.write_bytes(f'services:\n  memory-api:\n    image: {image}\n  memory-web:\n    image: kairos-local/web:0.9.0\n'.encode())
        if env is not None:
            (self.home/'.env').write_text(env, newline='\n')
        for name in VOLUMES:
            self.volume(f'{project}_{name}', f'data of {name}')
        labels = {'project': project, 'oneoff': 'False', 'config_files': str(self.compose), 'environment_file': '' if env is None else str(self.home/'.env')}
        self.state = {'images': [image], 'fault': fault, 'containers': [
            dict(labels, id=f'{index}' * 12, service=service, image=image, running=running and service != 'prepare', volumes=[f'{project}_{name}' for name in volumes])
            for index, (service, image, volumes) in enumerate((('prepare', image, VOLUMES), ('memory-postgres', 'kairos-local/postgres:0.9.0', ('memory-postgres-data', 'db-password')),
                                                               ('memory-api', image, ('api-dsn', 'settings', 'provider', 'identity'))), 1)]}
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

    def install(self, project, running=True, env=False):
        """Another installation in the same machine, with its volumes, its Compose file and, if asked, a .env that is not next to it."""
        folder = self.home/project
        folder.mkdir()
        for name in ('compose.yaml', 'other.env'):
            (folder/name).write_text('')
        for name in VOLUMES:
            self.volume(f'{project}_{name}', 'newer')
        self.state['containers'] += [dict(id=f'{project}{index}', project=project, oneoff='False', service=service, image=IMAGE, running=running and service == 'memory-web', volumes=[],
                                          config_files=str(folder/'compose.yaml'), environment_file=str(folder/'other.env') if env else '') for index, service in enumerate(('memory-api', 'memory-web'))]
        self.save()
        return folder

    def arguments(self, order):
        """What `docker` gets when the order is pasted in the shell."""
        if self.shell == 'sh':
            command = [SH, '-c', "docker() { printf '%s\\n' \"$@\"; }; " + order]
        else:
            command = [POWERSHELL, '-NoProfile', '-Command', 'function docker { $args }; [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false; ' + order]
        return subprocess.run(command, capture_output=True, timeout=600, env=dict(os.environ, MSYS_NO_PATHCONV='1')).stdout.decode('utf-8').splitlines()

    def command(self, action, *folder, project=None, compose=None, before=''):
        dash = '--' if self.shell == 'sh' else '-'
        options = [value for name, given in (('project', project), ('compose', compose)) if given for value in (dash + name, str(given))]
        if self.shell == 'sh':
            return [SH, str(PACKAGE/'kairos-backup.sh'), action, *options, *map(str, folder)]
        call = ' '.join([f'& {quoted(PACKAGE/"kairos-backup.ps1")}', action, *(value if value.startswith('-') else quoted(value) for value in options), *map(quoted, folder)])
        return [POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', f'function docker {{ & {quoted(sys.executable)} {quoted(FAKE)} @args }}; {before} {call}; exit $LASTEXITCODE']

    def start(self, *args, environ=(), **options):
        env = dict(os.environ, **dict(environ), FAKE_DOCKER=str(self.docker), MSYS_NO_PATHCONV='1', MSYS2_ARG_CONV_EXCL='*', PATH=str(self.docker/'bin') + os.pathsep + os.environ['PATH'])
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
        self.assertIn('erased with erase-text after this copy was made is back', output)
        orders = self.orders(machine, output)
        installed = ['compose', '-p', 'kairos', '--env-file', str(machine.home/'.env'), '-f', str(machine.compose)]
        restored = ['compose', '-p', 'kairos2', '-f', str(machine.work/'kairos2/compose.yaml')]
        self.assertEqual(orders, [installed + ['down'], restored + ['up', '-d'], restored + ['down'], installed + ['up', '-d']])
        # Again: nothing that exists is written.
        code, output = machine.run('restore', COPY)
        self.assertEqual(code, 1, output)
        self.assertIn('kairos2_memory-postgres-data already exists', output)
        self.assertEqual(machine.data('kairos2_'), before)

    def orders(self, machine, output):
        lines = [line.strip() for line in output.splitlines() if line.startswith('  docker')]
        return [[os.path.normpath(value) if 'compose.yaml' in value or value.endswith('.env') else value for value in machine.arguments(line)] for line in map(self.native, lines)]

    @staticmethod
    def native(line):
        """The sh of Git on Windows writes C:/Users as /c/Users."""
        return re.sub(r"'/([a-z])/", lambda match: "'" + match[1].upper() + ':/', line) if os.name == 'nt' else line

    @each_shell()
    def test_the_way_back_is_to_the_installation_that_runs_and_not_to_the_one_of_the_copy(self, machine):
        self.copied(machine)
        for c in machine.state['containers']:
            c['running'] = False
        newer = machine.install('kairos2', env=True)
        code, output = machine.run('restore', COPY, project='kairos3')
        self.assertEqual(code, 0, output)
        orders = self.orders(machine, output)
        installed = ['compose', '-p', 'kairos2', '--env-file', str(newer/'other.env'), '-f', str(newer/'compose.yaml')]
        self.assertIn(installed + ['down'], orders)
        self.assertEqual(orders[-2], installed + ['up', '-d'])
        older = ['compose', '-p', 'kairos', '--env-file', str(machine.home/'.env'), '-f', str(machine.compose)]
        self.assertIn(older + ['down'], orders)
        self.assertEqual(orders[-1], older + ['up', '-d'], 'the last one, and it says why')
        self.assertRegex(output, r'kairos, which was stopped: its data can be older[^\n]*\n  docker compose -p kairos ')

    @each_shell()
    def test_an_installation_of_several_files_keeps_them_all(self, machine):
        self.copied(machine)
        machine.state['containers'] = []
        folder = machine.install('kairos9', env=True)
        for name in ('my override.yaml', 'more.env'):
            (folder/name).write_text('')
        api = next(c for c in machine.state['containers'] if c['service'] == 'memory-api')
        api['config_files'] = f'{folder/"compose.yaml"},{folder/"my override.yaml"}'
        api['environment_file'] = f'{folder/"other.env"},{folder/"more.env"}'
        machine.save()
        options = [value for option, names in (('--env-file', ('other.env', 'more.env')), ('-f', ('compose.yaml', 'my override.yaml'))) for name in names for value in (option, str(folder/name))]
        code, output = machine.run('restore', COPY)
        self.assertEqual(code, 0, output)
        self.assertNotIn('no longer', output)
        orders = [[os.path.normpath(value) if '.yaml' in value or '.env' in value else value for value in order] for order in self.orders(machine, output)]
        self.assertEqual([orders[0], orders[-1]], [['compose', '-p', 'kairos9', *options, 'down'], ['compose', '-p', 'kairos9', *options, 'up', '-d']])
        (folder/'my override.yaml').unlink()
        code, output = machine.run('restore', COPY, project='kairos3')
        self.assertEqual(code, 0, output)
        self.assertRegex(output, r'WARNING: [^\n]*no longer[^\n]*my override\.yaml')
        self.assertEqual(self.orders(machine, output)[0], ['compose', '-p', 'kairos9', 'down'], 'Compose needs no file for it')

    @each_shell()
    def test_without_a_name_it_does_not_copy_an_older_kairos_while_another_one_runs(self, machine):
        for c in machine.state['containers']:
            c['running'] = False
        machine.install('kairos2')
        for compose in (None, machine.compose):
            code, output = machine.run('copy', COPY, compose=compose)
            self.assertEqual(code, 1, output)
            self.assertIn('kairos2 is running', output)
            self.assertFalse((machine.work/COPY).exists())
        code, output = machine.run('copy', COPY, project='kairos')
        self.assertEqual(code, 0, output)

    @each_shell()
    def test_on_a_machine_without_kairos_there_is_no_way_back(self, machine):
        self.copied(machine)
        machine.state['containers'] = []
        machine.save()
        code, output = machine.run('restore', COPY)
        self.assertEqual(code, 0, output)
        self.assertEqual([order[-2:] for order in self.orders(machine, output)], [['up', '-d']])
        self.assertNotIn('go back', output)

    @each_shell(image=PUBLISHED)
    def test_a_copy_that_could_not_be_checked_is_not_called_damaged(self, machine):
        self.copied(machine)
        for fault, images in (('offline', []), ('daemon', [PUBLISHED]), ('another machine', [PUBLISHED])):
            with self.subTest(fault=fault):
                machine.state.update(fault=fault, images=images)
                machine.save()
                code, output = machine.run('restore', COPY)
                self.assertEqual((code, machine.data('kairos2_')), (1, {}), output)
                self.assertNotIn('damaged', output)
                self.assertRegex(output, 'was not checked: do not delete it')
        machine.state.update(fault=None, images=[])
        machine.save()
        code, output = machine.run('restore', COPY)
        self.assertEqual(code, 0, output)

    @unittest.skipIf(os.name == 'posix' and os.geteuid() == 0, 'root reads every file')
    @each_shell()
    def test_a_file_that_cannot_be_read_is_not_called_damaged(self, machine):
        for name in ('identity.tar', 'SHA256SUMS'):
            with self.subTest(name=name):
                other = machine.work/('copy ' + name)
                shutil.copytree(self.copied(machine) if not (machine.work/COPY).exists() else machine.work/COPY, other)
                if os.name == 'nt':
                    subprocess.run(['icacls', str(other/name), '/deny', '*S-1-1-0:(RD)'], capture_output=True, check=True)
                else:
                    (other/name).chmod(0)
                code, output = machine.run('restore', other)
                self.assertEqual((code, machine.data('kairos2_')), (1, {}), output)
                self.assertNotIn('damaged', output.lower())
                self.assertIn('was not checked: do not delete it', output)

    @each_shell(fault='another machine')
    def test_a_docker_that_does_not_see_this_folder_gets_no_secret(self, machine):
        self.refused(machine, 'Docker does not see', 'copy', COPY)
        self.assertEqual(list(machine.work.iterdir()), [])
        self.assertEqual(list((machine.docker/'another machine').iterdir()), [])

    @each_shell()
    def test_a_folder_with_a_separator_at_the_end_is_private_too(self, machine):
        separator = '/' if machine.shell == 'sh' else os.sep
        code, output = machine.run('copy', COPY + separator)
        self.assertEqual(code, 0, output)
        self.assertNotIn('WARNING', output)
        if os.name == 'nt' and machine.shell == 'ps1':
            rules = subprocess.run(['icacls', str(machine.work/COPY)], capture_output=True).stdout.decode('ascii', 'replace')
            self.assertEqual(re.findall(r':((?:\(\w+\))+)', rules), ['(OI)(CI)(F)'], rules)

    @unittest.skipUnless(os.name == 'nt', 'how Windows splits a command line')
    def test_the_quote_that_file_leaves_at_the_end_of_a_folder_is_not_part_of_its_name(self):
        with Machine('ps1') as machine:
            (machine.docker/'bin/docker.cmd').write_text(f'@"{sys.executable}" "{FAKE}" %*\n', encoding='mbcs')
            command = f'"{POWERSHELL}" -NoProfile -ExecutionPolicy Bypass -File "{PACKAGE/"kairos-backup.ps1"}" restore "{machine.work}\\"'
            env = dict(os.environ, FAKE_DOCKER=str(machine.docker), PATH=str(machine.docker/'bin') + os.pathsep + os.environ['PATH'])
            output = subprocess.run(command, cwd=machine.work, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=600).stdout.decode('utf-8', 'replace')
            self.assertIn('is not a copy of this command', output)

    @unittest.skipUnless(os.name == 'nt', 'the permissions of Windows')
    def test_without_private_permissions_nothing_is_copied(self):
        with Machine('ps1') as machine:
            self.refused(machine, 'cannot be made private', 'copy', COPY, before="function Set-Acl { throw 'denied' }")
            self.assertEqual(list(machine.work.iterdir()), [])

    @unittest.skipUnless(os.name == 'posix', 'Windows does not delete the folder of a program')
    def test_a_restore_from_a_folder_that_was_deleted_does_not_write_in_the_root(self):
        with Machine('sh') as machine:
            copy = self.copied(machine)
            command = [SH, '-c', 'mkdir gone; cd gone; rmdir ../gone; exec "$@"', 'sh', *machine.command('restore', copy)]
            env = dict(os.environ, FAKE_DOCKER=str(machine.docker), PATH=str(machine.docker/'bin') + os.pathsep + os.environ['PATH'])
            result = subprocess.run(command, cwd=machine.work, env=env, capture_output=True, text=True, timeout=600)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn('is no longer there', result.stderr)
            self.assertEqual(machine.data('kairos2_'), {})

    def test_the_variable_cdpath_of_the_user_changes_nothing(self):
        with Machine('sh') as machine:
            code, output = machine.run('copy', COPY, environ={'CDPATH': machine.work.as_posix()})
            self.assertEqual(code, 0, output)
            code, output = machine.run('restore', COPY, environ={'CDPATH': machine.work.as_posix()})
            self.assertEqual(code, 0, output)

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
        self.assertEqual(set(jobs), {'see', 'space', 'copy', 'verify', 'restore'})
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
