"""The Docker that test_standalone_backup.py gives to kairos-backup.sh and kairos-backup.ps1. It keeps volumes as folders and containers in state.json, writes every call in calls.jsonl, and runs the jobs
of the scripts for real, with the GNU tools of the machine. An order that it does not know fails: the scripts must not grow a new one, such as `volume rm`, without a test."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(os.environ['FAKE_DOCKER'])
LABEL = 'com.docker.compose.'


def native(path):
    """Git's sh on Windows gives /c/...: Python wants C:/..."""
    return subprocess.run(['cygpath', '-m', path], capture_output=True, check=True).stdout.decode().strip() if os.name == 'nt' and path.startswith('/') else path


def options(args, name):
    return [args[i + 1] for i, value in enumerate(args[:-1]) if value == name]


def run(args, state):
    fault = state.get('fault')
    script = args[args.index('-c') + 1]
    if args[args.index('-c') - 1] not in state['images'] or fault == 'daemon' and '--strict' in script and '-cpf' not in script:
        print('docker: the daemon could not start the container.', file=sys.stderr)
        return 125
    mounts = dict(reversed(value.rsplit(':', 1)[0].rsplit(':', 1)) for value in options(args, '-v'))  # destination: source
    assert all(value.rsplit(':', 1)[1] == 'ro' for value in options(args, '-v')) or script.startswith('set -eu\n'), 'every mount says how'
    folder = native(mounts.pop('/copy'))
    assert Path(folder).is_dir(), folder
    if fault == 'another machine':  # Docker makes there the folder that it does not find
        folder = ROOT/'another machine'
        folder.mkdir(exist_ok=True)
    volumes = {source for source in mounts.values()}
    for name in volumes:
        (ROOT/'volumes'/name).mkdir(exist_ok=True)
    prefix = os.path.commonprefix([source.removesuffix(target.rsplit('/', 1)[1]) for target, source in mounts.items()]) if mounts else ''
    script = script.replace('/volumes/', '"$R"').replace('/copy', '.')
    more = [{'/copy': '.', '/volumes': (ROOT/'volumes').as_posix()}.get(value, value) for value in args[args.index('-c') + 3:]]
    if fault == 'space':
        script = script.replace('[ $free', 'free=1; [ $free')
    if '-cpf' in script or '-xpf' in script:
        if fault == 'hang':
            (ROOT/'hanging').touch()
            time.sleep(90)
        for name, before, change in (('late write', 'tar -C "$R"$v --numeric-owner -b 2048 -cpf - .', 'echo x > "$R"$v/late; '), ('restore', 'tar -C "$R"$v --numeric-owner -b 2048 -df', 'rm "$R"$v/file; ')):
            if fault == name and before in script:
                script = script.replace(before, change + before)
    if os.name == 'nt':  # the tar of Git does not restore the modes there
        script = re.sub(r'  (tar .* -df .*)', r'  ! (\1 | grep -v "Mode differs")', script)
    env = dict(os.environ, R=(ROOT/'volumes'/prefix).as_posix(), V=options(args, '-e')[0].removeprefix('V='))
    return subprocess.run([shutil.which('sh'), '-c', script, 'sh', *more], cwd=folder, env=env).returncode


def main(args):
    with (ROOT/'calls.jsonl').open('a', encoding='utf-8') as log:
        log.write(json.dumps(args) + '\n')
    file = ROOT/'state.json'
    state = json.loads(file.read_text(encoding='utf-8'))
    containers, fault = state['containers'], state.get('fault')
    match args:
        case ['volume', 'ls', '-q']:
            print(*sorted(path.name for path in (ROOT/'volumes').iterdir()), sep='\n')
        case ['image', 'inspect', image]:
            print('[]')
            if image not in state['images']:
                print('Error: No such image: ' + image, file=sys.stderr)
                return 1
        case ['pull', image]:
            if fault == 'offline' or image.startswith('kairos-local/'):
                print('Error response from daemon: no such host', file=sys.stderr)
                return 1
            state['images'].append(image)
            file.write_text(json.dumps(state), encoding='utf-8')
        case ['ps', *rest]:
            assert '-q' in rest or options(rest, '--format') == ['{{.Label `' + LABEL + 'project`}}']
            filters = [value.split('=', 1) for value in options(rest, '--filter')]
            labels = [value.removeprefix(LABEL).split('=', 1) for kind, value in filters if kind == 'label']
            volumes = {value for kind, value in filters if kind == 'volume'}
            for c in reversed(containers):
                if (c['running'] or '-a' in rest) and all(c[name] == value for name, value in labels) and (not volumes or volumes & set(c['volumes'])) and not any(kind == 'name' for kind, _ in filters):
                    print(c['project'] if '--format' in rest else c['id'])
        case ['inspect', '--format', wanted, ident]:
            c = next(c for c in containers if c['id'] == ident)
            known = {'{{.Name}}': '/' + c['id'], '{{.Config.Image}}': c['image'], **{'{{index .Config.Labels `' + LABEL + 'project.' + name + '`}}': c[name] for name in ('config_files', 'environment_file')}}
            print(known[wanted])
        case ['compose', '-p', project, *rest]:
            compose = Path(native(options(rest, '-f')[0])).read_text(encoding='utf-8')
            if rest[-2:] == ['config', '--images']:
                print(*[line.split('image: ')[1] for line in compose.splitlines() if 'image: ' in line], sep='\n')
            elif rest[-1] == 'stop':
                for c in containers[:1] if fault == 'stop' else containers:
                    c['running'] &= c['project'] != project or c['oneoff'] == 'True'
                file.write_text(json.dumps(state), encoding='utf-8')
                return int(fault == 'stop')
            else:
                raise SystemExit(f'unexpected: docker {args}')
        case ['start', *ids]:
            if fault == 'start' or fault == 'start twice' and sum('"start"' in line for line in (ROOT/'calls.jsonl').read_text(encoding='utf-8').splitlines()) < 3:
                return 1
            for c in containers:
                c['running'] |= c['id'] in ids
            file.write_text(json.dumps(state), encoding='utf-8')
            print(*ids, sep='\n')
        case ['rm', '-f', name] if name.startswith('kairos-backup-'):
            pass
        case ['run', '--rm', *_]:
            assert ['--network', 'none', '--user', '0'] == args[args.index('--network'):][:4]
            return run(args, state)
        case _:
            raise SystemExit(f'unexpected: docker {args}')
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', newline='\n')
    sys.exit(main(sys.argv[1:]))
