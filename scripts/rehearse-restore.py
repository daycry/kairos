#!/usr/bin/env python3
"""Rehearsal of the restore procedure of docs/operations-backup.md, "Restore from the external copy" (C-01, CA-07), in an isolated project that is removed at the end.

It follows the runbook step by step with a SIMULATED destination (a directory):

  1. deploy      an isolated project `kairos-ops-*` (scripts/deploy-memory.py --fresh --embed-stub --roundtrip): own volumes, networks, images, ports and secrets
  2. keys        an `age` key pair generated here, in a throw-away container with no network: the PUBLIC key becomes the recipients file of the service
  3. cycle       the service `memory-backup` (its own definition: only the database secret and the public recipients) runs one `backup-cycle` into the destination
  4. download    the copy and its manifest are taken from the destination directory
  5. verify      the sha256 of the downloaded ciphertext against its manifest (`verify-backup`, no key needed)
  6. decrypt     with the private key, in a throw-away container with no network that is NOT a container of the project's services
  7. content     the decrypted dump against the `content_sha256` of the manifest (`verify-backup --manifest`)
  8. restore     `restore-check --from-manifest` into an empty `memory_restore_*` database of a NEW, ephemeral PostgreSQL (the `kairos-postgres` image of the isolated project, in a
                 container, an internal network and a volume of the rehearsal's own, with exact names): the tables must equal the manifest. Never a database of the source cluster.

  9. refused     the order fails with the service stopped, because somebody is connected to the database: everything runs again as it was
     in use      `scripts/restore-memory.py`, the order of the guide, on the isolated project itself: after the copy a note is written, another one is erased for good and a key is revoked; the
                 order restores the encrypted copy with its private key, and the note that was written is not there, and neither the erased text nor the key come back
 10. back        `--undo`: the note that was written is there again, and the text and the key are still withdrawn
 11. cuts        (only with --cuts) the order is killed in each of its steps and given again: Kairos ends restored, and the database before it is never lost
 12. new server  everything of the project is removed except its `.env` and its secrets, and one order (`--fresh`) installs, restores and starts

and ends with `restored_and_content_verified`. The private key exists only in step 2 to 6 inside a temporary directory. It is created there by `age-keygen` with umask 077 in a
throw-away container, is mounted only in the throw-away containers that generate, read and use it (never in a container of the project: `compose run`/`exec` commands never name
its directory) and is shredded in such a container at the end, with the isolated project, the ephemeral server, its images, its secrets and its private files, whatever the result
(a SIGTERM included). The cleanup goes on after a command that fails, keeps the original failure, checks by exact name that nothing is left (the key and the temporary directory
included) and says `incomplete: ...` otherwise. Nothing touches `knowledge-graphs-*` or the Ollama of the host.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid

os.environ.setdefault('NoDefaultCurrentDirectoryInExePath', '1')  # the programs this script starts are looked for only in the PATH

ROOT = Path(__file__).resolve().parents[1]
PROJECT = re.compile(r'kairos-ops-[a-z0-9][a-z0-9-]{0,24}')
DEFAULT_API_PORT, DEFAULT_WEB_PORT = 28792, 25175
IMAGES = ('postgres', 'api', 'worker', 'web', 'operator', 'mcp')
PRIVATE_FILES = ('memory-platform.env', 'compose.override.yml', 'deployment-status.json', 'deployment-status.tmp', 'deployment.lock')
DEPLOY_TIMEOUT, STEP_TIMEOUT = 3600, 1800
READY_TRIES, READY_PAUSE = 60, 2
CUTS = ('restore', 'compare', 'stop', 'withdraw', 'exchange', 'start')
SEED = '''
import json, uuid
from memory_platform import erasure, probe
from memory_platform.config import Settings
from memory_platform.store import Store
settings = Settings.from_env()
store = Store(settings.dsn, settings.project_maps)
actor, project = probe.admin_actor(store), "kairos-rehearsal"
with store.transaction() as c:
    there = c.execute("SELECT 1 FROM memory.projects WHERE id=%s", (project,)).fetchone()
if not there:
    store.create_project(actor, {"id": project, "title": "Rehearsal"})
    store.set_policy(actor, project, {"capture_mode": "summary", "temporal_projection": False})
def note(text):
    item = str(uuid.uuid4())
    store.ingest_event(actor, {"event_id": str(uuid.uuid4()), "project_id": project, "session_id": "rehearsal", "agent_id": "rehearsal", "event_type": "note", "occurred_at": "2026-01-01T00:00:00Z",
                               "item_id": item, "version": 1, "payload": {"title": "Rehearsal", "content": "A note that " + text}, "generate": False})
    return item
def key():
    item = str(uuid.uuid4())
    with store.transaction() as c:
        c.execute("INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes) VALUES(%s,%s,'rehearsal',%s,'mpo_',%s::jsonb,'[\\"read\\"]')", (item, actor["id"], uuid.uuid4().hex * 2, json.dumps([project])))
    return item
def erase(item):
    erasure.erase(store, {"kind": "memory", "project_id": project, "id": item, "version": None}, actor, "text erased")
def revoke(item):
    with store.transaction() as c:
        c.execute("UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE id=%s", (item,))
def look(ids):
    with store.transaction() as c:
        found = {name: bool(c.execute("SELECT 1 FROM memory.memory_items WHERE id=%s AND NOT deleted", (ids[name],)).fetchone()) for name in ("stays", "erased", "late")}
        found["key"] = bool(c.execute("SELECT 1 FROM memory.api_keys WHERE id=%s AND revoked_at IS NULL", (ids["key"],)).fetchone())
    return found
'''
COPY_NAME = re.compile(r'kairos-[a-z][a-z0-9]*-\d{8}T\d{6}(?:\d{6})?Z\.dump\.age')


class RehearsalError(Exception):
    pass


class Rehearsal:
    def __init__(self, args, root=ROOT, run=None):
        if not PROJECT.fullmatch(args.project_name or ''):
            raise RehearsalError('--project-name must be kairos-ops-<name> (lower case letters, digits and hyphens): a rehearsal never runs in any other project')
        if not args.embed_stub:
            raise RehearsalError('--embed-stub is required: the rehearsal never uses the Ollama of the host')
        self.args, self.root, self.project = args, Path(root), args.project_name
        self.run_command = run or self.subprocess_run
        self.work = None
        self.private = self.root / '.private' / ('rehearsal-' + self.project)
        self.steps, self.report, self.names, self.networks, self.volumes = [], {}, [], [], []
        self.sleep = time.sleep
        self.last_code = 0

    # -- commands ---------------------------------------------------------------------------------------------------------------

    def subprocess_run(self, command, timeout=STEP_TIMEOUT, environment=None):
        try:
            result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, env=environment)
        except (OSError, subprocess.TimeoutExpired):
            raise RehearsalError('A command could not run or timed out') from None
        return result.returncode, result.stdout, result.stderr

    def run(self, command, timeout=STEP_TIMEOUT, environment=None, check=True):
        code, out, err = self.run_command(command, timeout=timeout, environment=environment)
        self.last_code = code
        if check and code:
            raise RehearsalError(f'Step {self.steps[-1] if self.steps else "-"} failed: {" ".join(str(c) for c in command[:3])} exited {code}: {(err or out).strip()[-600:]}')
        return out

    def step(self, name):
        self.steps.append(name)
        print(f'Kairos rehearsal: {name}', flush=True)

    def json(self, text):
        try:
            return json.loads(text)
        except ValueError:
            raise RehearsalError(f'Step {self.steps[-1]} returned no JSON') from None

    def image(self, name='operator'):
        return f'rehearsal-{self.project}-{name}:latest'

    def container(self, label):
        name = f'{self.project}-{label}-{uuid.uuid4().hex[:8]}'
        self.names.append(name)
        return name

    def compose(self):
        """The compose command of the isolated project: its own env file and override (written by the deployment), the `backup` profile included."""
        return ['docker', 'compose', '-p', self.project, '--project-directory', str(self.root), '--env-file', str(self.private / 'memory-platform.env'),
                '-f', str(self.root / 'docker-compose.yml'), '-f', str(self.private / 'compose.override.yml'), '--profile', 'memory', '--profile', 'memory-admin', '--profile', 'backup']

    def compose_environment(self):
        clean = {k: v for k, v in os.environ.items() if not k.upper().startswith(('MEMORY_', 'COMPOSE_', 'KAIROS'))}
        return dict(clean, MEMORY_BACKUP_DESTINATION='dir:/offsite', MEMORY_BACKUP_CONFIG_DIR=str(self.work / 'config'), MEMORY_BACKUP_OFFSITE_DIR=str(self.work / 'offsite'))

    def tool(self, label, mounts, entrypoint, *arguments, network='none', environment=()):
        """A throw-away container of the project's operator image, with no network (or the rehearsal's own): `age`, `age-keygen`, `shred` or the offline `verify-backup`. Not a service of the project."""
        name = self.container(label)
        command = ['docker', 'run', '--rm', '--name', name, '--network', network, '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true', '--entrypoint', entrypoint]
        for source, target, mode in mounts:
            command += ['-v', f'{source}:{target}:{mode}']
        for variable in environment:
            command += ['-e', variable]
        return self.run(command + [self.image(), *arguments])

    # -- the rehearsal ----------------------------------------------------------------------------------------------------------

    def refuse_existing(self):
        found = self.run(['docker', 'ps', '-a', '--filter', 'label=com.docker.compose.project=' + self.project, '--format', '{{.Names}}']).split()
        if found:
            raise RehearsalError(f'The project {self.project} already has containers; remove them first (docker compose -p {self.project} down -v)')

    def deploy(self):
        self.step('deploy')
        self.run([sys.executable, str(self.root / 'scripts/deploy-memory.py'), '--apply', '--fresh', '--project-name', self.project, '--secret-dir', str(self.work / 'secrets'),
                  '--api-port', str(self.args.api_port), '--web-port', str(self.args.web_port), '--embed-stub', '--roundtrip'], timeout=DEPLOY_TIMEOUT)

    def make_keys(self):
        self.step('keys')
        for folder in ('keys', 'config', 'offsite', 'download', 'restore'):
            (self.work / folder).mkdir(mode=0o777, exist_ok=True)
            os.chmod(self.work / folder, 0o777)  # the container's user (10001) writes here; the directory holds only what this rehearsal creates
        # The key is born inside the container, owned by its user and readable by it alone (umask 077): the host never reads it and never changes its mode (not possible on Linux
        # without root for a file of another uid). Only the PUBLIC key comes out, through `age-keygen -y` in another throw-away container.
        self.tool('keygen', [(self.work / 'keys', '/keys', 'rw')], 'sh', '-c', 'umask 077 && exec age-keygen -o /keys/identity.txt')
        public = re.search(r'(age1[0-9a-z]+)', self.tool('pubkey', [(self.work / 'keys', '/keys', 'ro')], 'age-keygen', '-y', '/keys/identity.txt'))
        if not public:
            raise RehearsalError('age-keygen did not give a public key')
        (self.work / 'config' / 'recipients.txt').write_text('# public recipient of the rehearsal\n' + public.group(1) + '\n', encoding='utf-8')

    def cycle(self):
        self.step('cycle')
        out = self.run(self.compose() + ['run', '--rm', '--no-deps', '-T', '--name', self.container('cycle'), 'memory-backup', 'backup-cycle', '--output-dir', '/backups'],
                       timeout=DEPLOY_TIMEOUT, environment=self.compose_environment())
        report = self.json(out)
        if report.get('status') != 'backed_up' or report.get('offsite', {}).get('status') != 'verified' or not report.get('encrypted'):
            raise RehearsalError('The cycle did not leave a verified, encrypted copy at the destination')
        self.copy = Path(report['path']).name
        if not COPY_NAME.fullmatch(self.copy):
            raise RehearsalError('The copy has an unexpected name')
        self.report['cycle'] = {'copy': self.copy, 'bytes': report['bytes'], 'destination': report['offsite']['destination']}

    def download(self):
        self.step('download')
        for name in (self.copy, self.copy + '.json'):
            shutil.copyfile(self.work / 'offsite' / name, self.work / 'download' / name)

    def verify(self):
        self.step('verify')
        manifest = json.loads((self.work / 'download' / (self.copy + '.json')).read_text(encoding='utf-8'))
        import hashlib
        if hashlib.sha256((self.work / 'download' / self.copy).read_bytes()).hexdigest() != manifest['sha256']:
            raise RehearsalError('The downloaded copy does not match the sha256 of its manifest')
        result = self.json(self.tool('verify', [(self.work / 'download', '/work', 'ro')], 'python', '-m', 'memory_platform.admin', 'verify-backup', '--backup', '/work/' + self.copy))
        if result.get('status') != 'verified' or not result.get('encrypted'):
            raise RehearsalError('verify-backup did not verify the downloaded ciphertext')
        self.report['verify'] = {'sha256': manifest['sha256']}

    def decrypt(self):
        self.step('decrypt')
        self.tool('decrypt', [(self.work / 'keys', '/keys', 'ro'), (self.work / 'download', '/work', 'ro'), (self.work / 'restore', '/restore', 'rw')],
                  'age', '--decrypt', '-i', '/keys/identity.txt', '-o', '/restore/plain.dump', '/work/' + self.copy)
        shutil.copyfile(self.work / 'download' / (self.copy + '.json'), self.work / 'restore' / (self.copy + '.json'))
        result = self.json(self.tool('content', [(self.work / 'restore', '/restore', 'ro')], 'python', '-m', 'memory_platform.admin', 'verify-backup', '--backup', '/restore/plain.dump',
                                     '--manifest', f'/restore/{self.copy}.json'))
        if result.get('status') != 'verified' or result.get('verified') != 'content':
            raise RehearsalError('The decrypted dump does not match the content_sha256 of the manifest')

    def start_restore_server(self):
        """A NEW PostgreSQL for the restore: the `kairos-postgres` image of the isolated project in a container, an internal network and a volume of the rehearsal's own (exact names,
        removed by name at the end). No published port and no password (trust, on a network nobody else is on). Returns (container, network)."""
        suffix = uuid.uuid4().hex[:8]
        server, network, volume = self.container('restore-pg'), f'{self.project}-restore-net-{suffix}', f'{self.project}-restore-data-{suffix}'
        self.networks.append(network)
        self.volumes.append(volume)
        self.run(['docker', 'network', 'create', '--internal', network])
        self.run(['docker', 'volume', 'create', volume])
        self.run(['docker', 'run', '-d', '--name', server, '--network', network, '--security-opt', 'no-new-privileges:true', '-v', f'{volume}:/var/lib/postgresql/data',
                  '-e', 'POSTGRES_DB=agent_memory', '-e', 'POSTGRES_USER=memory', '-e', 'POSTGRES_HOST_AUTH_METHOD=trust', self.image('postgres')])
        for attempt in range(READY_TRIES):  # TCP, not the socket: the temporary server of the first start only listens on the socket
            self.run(['docker', 'exec', server, 'pg_isready', '-h', '127.0.0.1', '-U', 'memory', '-d', 'agent_memory'], check=False)
            if self.last_code == 0:
                return server, network
            self.sleep(READY_PAUSE)
        raise RehearsalError('The ephemeral PostgreSQL of the restore did not become ready')

    def restore(self):
        self.step('restore')
        database = 'memory_restore_' + uuid.uuid4().hex[:12]
        server, network = self.start_restore_server()
        self.run(['docker', 'exec', server, 'psql', '-U', 'memory', '-d', 'agent_memory', '-v', 'ON_ERROR_STOP=1', '-c', f'CREATE DATABASE {database}'])
        (self.work / 'restore' / 'target.dsn').write_text(f'postgresql://memory@{server}:5432/{database}\n', encoding='utf-8')
        os.chmod(self.work / 'restore' / 'target.dsn', 0o644)
        # `restore-check` wants a DSN of the "source" (it is never read with --from-manifest) that is not the target: a name that resolves nowhere.
        out = self.tool('restore', [(self.work / 'restore', '/restore', 'ro')], 'python', '-m', 'memory_platform.admin', 'restore-check', '--backup', '/restore/plain.dump',
                        '--target-dsn-file', '/restore/target.dsn', '--from-manifest', f'/restore/{self.copy}.json', network=network,
                        environment=('MEMORY_DSN=postgresql://memory@source.invalid:5432/agent_memory',))
        result = self.json(out)
        if result.get('status') != 'restored_and_content_verified':
            raise RehearsalError('The copy did not restore to the content its manifest records')
        self.report['restore'] = {'status': result['status'], 'tables': len(result.get('tables', {})), 'database': database, 'server': 'ephemeral'}

    # -- the order that puts a copy in use -------------------------------------------------------------------------------------------

    def inside(self, code):
        """Python in the container of the API of the isolated project, with its store; it prints one JSON."""
        return self.json(self.run(self.compose() + ['exec', '-T', 'memory-api', 'python', '-c', SEED + code]))

    def seed(self):
        """Before the copy: a note that stays, one that will be erased and a key that will be revoked."""
        self.step('seed')
        self.ids = self.inside('print(json.dumps({"stays": note("stays"), "erased": note("erased"), "key": key()}))')

    def change(self):
        """After the copy."""
        self.step('change')
        self.ids.update(self.inside(f'late = note("written after the copy")\nerase({self.ids["erased"]!r})\nrevoke({self.ids["key"]!r})\nprint(json.dumps({{"late": late}}))'))
        self.expect(late=True)

    def expect(self, late):
        """What is in use: the first note always; the erased text and the revoked key never; the one written after the copy, only when that database is the one in use."""
        found = self.inside(f'print(json.dumps(look({self.ids!r})))')
        wanted = {'stays': True, 'erased': False, 'key': False, 'late': late}
        if found != wanted:
            raise RehearsalError(f'In use there is {found}, and it should be {wanted}')

    def order(self, *arguments, cut=None):
        """`restore-memory.py` on this project. With `cut`, it is killed as soon as it says that step: nothing of it can clean up."""
        command = [sys.executable, '-u', str(self.root / 'scripts/restore-memory.py'), '--apply', '--project-name', self.project, '--secret-dir', str(self.work / 'secrets'),
                   '--api-port', str(self.args.api_port), '--web-port', str(self.args.web_port), '--embed-stub', *arguments]
        if not cut:
            return self.run(command, timeout=DEPLOY_TIMEOUT)
        with subprocess.Popen(command, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace') as process:
            for line in process.stdout:
                if line.strip() == f'Kairos: {cut}':
                    process.kill()
                    return None
        raise RehearsalError(f'The order never came to the step {cut}')

    def copy_arguments(self):
        return ('--copy', str(self.work / 'download' / self.copy), '--identity', str(self.work / 'keys' / 'identity.txt'))

    def refused(self):
        """Somebody is connected to the database, so PostgreSQL refuses to rename it, with the service already stopped: everything has to run again as it was."""
        self.step('refused')
        self.run(self.compose() + ['exec', '-d', 'memory-postgres', 'psql', '-U', 'memory', '-d', 'agent_memory', '-c', 'SELECT pg_sleep(900)'])
        try:
            self.order(*self.copy_arguments())
        except RehearsalError as error:
            if 'being accessed' not in str(error):
                raise
        else:
            raise RehearsalError('The databases were exchanged with somebody connected')
        finally:
            self.run(self.compose() + ['exec', '-T', 'memory-postgres', 'psql', '-U', 'memory', '-d', 'postgres', '-c', "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE query LIKE 'SELECT pg_sleep(900)%'"], check=False)
        running = self.run(self.compose() + ['ps', '--status', 'running', '--services']).split()
        missing = {'memory-api', 'memory-worker', 'memory-mcp', 'memory-web'} - set(running)
        if missing:
            raise RehearsalError('After a restore that was refused these do not run: ' + ', '.join(sorted(missing)))
        self.expect(late=True)

    def in_use(self):
        self.step('in use')
        started = time.monotonic()
        said = self.order(*self.copy_arguments())
        self.report['in_use'] = {'seconds': round(time.monotonic() - started), 'service_stopped_seconds': int(re.search(r'the service was stopped (\d+) seconds', said)[1])}
        self.expect(late=False)
        self.step('back')
        self.order('--undo')
        self.expect(late=True)

    def cuts(self):
        """Each cut starts from the database that has the late note, and ends there again."""
        for step in self.args.cuts or CUTS:
            self.step(f'cut in {step}')
            self.order(*self.copy_arguments(), cut=step)
            self.order(*self.copy_arguments())
            self.expect(late=False)
            self.order('--undo')
            self.expect(late=True)
        self.step('cut and back')
        self.order(*self.copy_arguments(), cut='start')
        self.order('--undo')
        self.expect(late=True)
        self.step('cut on the way back')
        self.order(*self.copy_arguments())
        self.order('--undo', cut='exchange')
        self.order('--undo')
        self.expect(late=True)

    def new_server(self):
        self.step('new server')
        self.run(self.compose() + ['down', '--volumes', '--remove-orphans', '--timeout', '30'], environment=self.compose_environment())
        self.order(*self.copy_arguments(), '--fresh', '--accept-unknown')
        found = self.inside(f'print(json.dumps(look({self.ids!r})))')
        # Nobody knows there what was withdrawn: the key goes with all the others, and the text comes back, as the order says.
        if found != {'stays': True, 'erased': True, 'key': False, 'late': False}:
            raise RehearsalError(f'In the new server there is {found}')

    def shred(self):
        """The private key is shredded in a throw-away container (the file is that container's user's) and checked to be gone. Returns the problems found, a list."""
        identity = self.work / 'keys' / 'identity.txt' if self.work else None
        problems = []
        if identity is None or not os.path.lexists(identity):
            return problems
        try:
            self.tool('shred', [(self.work / 'keys', '/keys', 'rw')], 'shred', '--force', '--zero', '--remove', '/keys/identity.txt')
        except RehearsalError:
            problems.append('the private key could not be shredded in its container')
        if os.path.lexists(identity):  # the container could not run: overwrite it from here if the file is ours, and say so when that is not possible either
            try:
                with open(identity, 'r+b') as handle:
                    handle.write(b'\0' * max(os.fstat(handle.fileno()).st_size, 1))
                    handle.flush()
                    os.fsync(handle.fileno())
                os.unlink(identity)
            except OSError as error:
                problems.append(f'the private key file could not be overwritten ({type(error).__name__})')
        if os.path.lexists(identity):
            problems.append('the private key file is still there')
        return problems

    def remove_by_label(self):
        """Containers, then volumes and networks that carry THIS project's compose label (an exact match of the label), by the names docker lists for it."""
        label = 'label=com.docker.compose.project=' + self.project
        for kind, command, remover in (('containers', ['docker', 'ps', '-a', '--filter', label, '--format', '{{.Names}}'], ['docker', 'rm', '--force', '--volumes']),
                                       ('volumes', ['docker', 'volume', 'ls', '--filter', label, '--format', '{{.Name}}'], ['docker', 'volume', 'rm']),
                                       ('networks', ['docker', 'network', 'ls', '--filter', label, '--format', '{{.Name}}'], ['docker', 'network', 'rm'])):
            for name in self.run(command, check=False).split():
                if name == self.project or name.startswith((self.project + '-', self.project + '_')):
                    self.run(remover + [name], check=False)

    def remaining(self):
        """What of this rehearsal is still in docker: the compose-labelled resources (an exact label) and each resource it created by name (filter `^name$`, then compared for equality)."""
        label = 'label=com.docker.compose.project=' + self.project
        found = []
        for command in (['docker', 'ps', '-a'], ['docker', 'volume', 'ls'], ['docker', 'network', 'ls']):
            found += self.run(command + ['--filter', label, '--format', '{{.Names}}' if command[1] == 'ps' else '{{.Name}}']).split()
        for command, names in ((['docker', 'ps', '-a'], self.names), (['docker', 'volume', 'ls'], self.volumes), (['docker', 'network', 'ls'], self.networks)):
            for name in names:
                if name in self.run(command + ['--filter', f'name=^{name}$', '--format', '{{.Names}}' if command[1] == 'ps' else '{{.Name}}']).split():
                    found.append(name)
        return sorted(set(found))

    def cleanup(self):
        """Everything this rehearsal created, by exact name, whatever happened: it goes on after a command that fails and returns 'complete' or what is left (and what could not be done)."""
        problems = []

        def attempt(what, action):
            try:
                result = action()
            except BaseException as error:  # the rest of the cleanup still runs; the cause is named by its type, never its message (it may carry a path or a secret)
                problems.append(f'{what} ({type(error).__name__})')
                return
            if isinstance(result, list):
                problems.extend(result)
        attempt('private key', self.shred)
        for name in list(self.names):
            attempt(f'container {name}', lambda name=name: self.run(['docker', 'rm', '--force', '--volumes', name], check=False))
        attempt('compose down', lambda: self.run(self.compose() + ['down', '--volumes', '--remove-orphans', '--timeout', '30'], timeout=STEP_TIMEOUT, environment=self.compose_environment(), check=False))
        attempt('compose resources', self.remove_by_label)  # what a deployment that stopped half way left and `down` could not name (its files may not exist yet)
        for network in list(self.networks):
            attempt(f'network {network}', lambda network=network: self.run(['docker', 'network', 'rm', network], check=False))
        for volume in list(self.volumes):
            attempt(f'volume {volume}', lambda volume=volume: self.run(['docker', 'volume', 'rm', volume], check=False))
        for image in IMAGES:
            attempt(f'image {image}', lambda image=image: self.run(['docker', 'image', 'rm', self.image(image)], check=False))
        if self.private.is_dir() and all(child.name in PRIVATE_FILES for child in self.private.iterdir()):
            attempt('private files', lambda: shutil.rmtree(self.private))
        if self.work:
            if self.work.exists():
                attempt('temporary directory', lambda: shutil.rmtree(self.work))
            if self.work.exists():
                problems.append(f'the temporary directory {self.work} is still there')
        attempt('final check', lambda: [f'left in docker: {name}' for name in self.remaining()])
        return 'complete' if not problems else 'incomplete: ' + ', '.join(problems)

    def install_signal_handlers(self):
        """SIGTERM (and SIGHUP) end the rehearsal like an exception, so that its cleanup still runs; returns the function that puts the old handlers back."""
        def stop(signum, frame):
            raise SystemExit(128 + signum)
        previous = {}
        for name in ('SIGTERM', 'SIGHUP'):
            number = getattr(signal, name, None)
            if number is None:
                continue
            try:
                previous[number] = signal.signal(number, stop)
            except (ValueError, OSError):  # not the main thread: the caller owns the signals
                pass

        def put_back():
            for number, handler in previous.items():
                signal.signal(number, handler)
        return put_back

    def apply(self):
        put_back = self.install_signal_handlers()
        try:
            return self.rehearse()
        finally:
            put_back()

    def tell_of_postgresql(self):
        """Before the cleanup takes its log away: whether it started again, and why. No line of a statement, which could hold a text."""
        try:
            _, out, err = self.run_command(['docker', 'logs', '--tail', '400', self.project + '-memory-postgres-1'], timeout=60, environment=None)
        except Exception:
            return
        for line in [line for line in (out + err).splitlines() if re.search(r'exited with exit code [2-9]|terminated by signal|PANIC|reinitializing', line)][-6:]:
            print('PostgreSQL: ' + line[:300], file=sys.stderr, flush=True)

    def rehearse(self):
        failure = None
        self.work = Path(tempfile.mkdtemp(prefix='kairos-rehearse-'))
        try:
            self.refuse_existing()
        except BaseException:  # nothing was created: the resources of a project that already exists are not ours to remove
            shutil.rmtree(self.work, ignore_errors=True)
            raise
        try:
            self.deploy()
            self.make_keys()
            self.seed()
            self.cycle()
            self.download()
            self.verify()
            self.decrypt()
            self.restore()
            self.change()
            self.refused()
            self.in_use()
            if self.args.cuts is not None:
                self.cuts()
            self.new_server()
        except BaseException as error:
            failure = error
            self.tell_of_postgresql()
        try:
            cleanup = self.cleanup()
        except BaseException as error:  # the cleanup never hides the failure that came first
            cleanup = f'incomplete: the cleanup stopped ({type(error).__name__})'
        if failure is not None:
            if cleanup != 'complete':
                print(f'rehearsal cleanup: {cleanup}', file=sys.stderr, flush=True)
            raise failure
        if cleanup != 'complete':
            raise RehearsalError('The rehearsal succeeded but its cleanup is ' + cleanup)
        return dict(status='restored_and_content_verified', project=self.project, steps=self.steps, cleanup=cleanup, **self.report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--project-name', required=True, help='kairos-ops-<name>: the isolated project of the rehearsal (created and removed here)')
    parser.add_argument('--embed-stub', action='store_true', help='Required: the simulated embedding provider; the Ollama of the host is never used')
    parser.add_argument('--cuts', nargs='*', choices=CUTS, default=None, metavar='STEP', help='Also kill the order that restores in these steps, or in each one without any, and give it again. It takes much longer: ' + ', '.join(CUTS))
    parser.add_argument('--api-port', type=int, default=DEFAULT_API_PORT)
    parser.add_argument('--web-port', type=int, default=DEFAULT_WEB_PORT)
    args = parser.parse_args(argv)
    try:
        report = Rehearsal(args).apply()
    except RehearsalError as error:
        print(f'rehearsal_failed: {error}', file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
