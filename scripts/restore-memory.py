#!/usr/bin/env python3
"""Restore a copy of the advanced deployment and put it in use, or go back to the database before it (docs/operations-backup.md; design.md 4 of ready-for-vps).

  python scripts/restore-memory.py --copy <file> [--identity <private key>] [--apply]
  python scripts/restore-memory.py --undo [--apply]

The copy goes into a NEW database next to the one in use, and is compared table by table with its manifest. Only then the services stop: what was withdrawn after the copy (texts erased for good, keys,
sessions, users, grants) is withdrawn again, the two databases exchange their names in one transaction, and the usual deployment starts the services. The database before it is never deleted.

Without `--apply` it only says what it would do. It takes the same lock as `deploy-memory.py`, so the two never run at the same time.

What it leaves in `restore-<project>`, inside the private directory of the secrets: `status.json` (how far it got: names and steps, no address and no key), `open-<mark>.json` (what `--undo`
compares with: identifiers and states) and, only while it runs, `work/`, with the copy in the clear. It cleans that folder at the end, also when it fails, and at the next start if the machine went off.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import string
import subprocess
import sys
import time

os.environ.setdefault('NoDefaultCurrentDirectoryInExePath', '1')  # the programs this script starts are looked for only in the PATH

ROOT = Path(__file__).resolve().parents[1]


def _deployment_module():
    if 'kairos_deploy_memory' in sys.modules:
        return sys.modules['kairos_deploy_memory']
    spec = importlib.util.spec_from_file_location('kairos_deploy_memory', Path(__file__).with_name('deploy-memory.py'))
    module = sys.modules['kairos_deploy_memory'] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deploy = _deployment_module()
Stop = deploy.DeploymentError

IN_USE = 'agent_memory'
MARK = re.compile(r'\d{8}t\d{6}_[a-z]{6}')
COPY_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,150}\.dump(\.age)?')
AGE_MAGIC, DUMP_MAGIC = b'age-encryption.org/', b'PGDMP'
STATUS, OPEN, WORK = 'status.json', 'open-{}.json', 'work'  # in the folder of this project, `restore-<project>`, inside the private directory of the secrets
UNKNOWN = ('So nobody can know all the keys, users and texts that were withdrawn after the copy. With --accept-unknown it goes on: it closes every session, revokes every key (--keep-keys leaves them) and '
           'withdraws what the database in use does say; the rest has to be withdrawn by hand. Nothing was changed')
RECOVERY_TRIES = 20  # one every three seconds
OPTIONAL = {service: profile for service, profile, _ in deploy.OPERATOR_SERVICES}
USERS_OF_THE_DATABASE = ('memory-web', 'memory-mcp', 'memory-api', 'memory-worker', *OPTIONAL)
STEPS = {'copy': ('check', 'build', 'restore', 'compare', 'migrate', 'stop', 'withdraw', 'exchange', 'start'),
         'undo': ('check', 'build', 'compare', 'migrate', 'stop', 'withdraw', 'exchange', 'start')}


def new_mark():
    return datetime.now(timezone.utc).strftime('%Y%m%dt%H%M%S_') + ''.join(secrets.choice(string.ascii_lowercase) for _ in range(6))


def newest_schema():
    """The last version of the schema that this repository knows."""
    folder = ROOT / 'server/memory_platform'
    sources = ''.join(path.read_text(encoding='utf-8') for path in [*folder.glob('*.py'), *folder.glob('*.sql')])
    return max(int(version) for version in re.findall(r'INTO memory\.schema_versions\(version\) VALUES ?\((\d+)\)', sources))


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


class Restore:
    def __init__(self, args, root=ROOT):
        self.args, self.root = args, Path(root)
        self.deployment = deploy.Deployment(args, self.root)
        self.order = 'undo' if args.undo else 'copy'
        self.mark, self.swapped, self.state, self.resumed, self.cleaned, self.resumed_now = None, False, None, None, None, False
        self.kept_running, self.nobody_knows, self.last, self.made = {}, False, None, None

    # -- small pieces -----------------------------------------------------------------------------------------------------------

    @property
    def private(self):
        """Of this project alone: a rehearsal that takes the same secrets does not see the state of the installation."""
        return self.deployment.secret_dir / ('restore-' + self.deployment.project)

    @property
    def work(self):
        return self.private / WORK

    def say(self, text):
        print('Kairos: ' + text, flush=True)

    def write(self, name, value):
        """Whole or not at all, and only for this user."""
        path, temporary = self.private / name, self.private / (name + '.tmp')
        self.private.mkdir(mode=0o700, exist_ok=True)
        temporary.unlink(missing_ok=True)
        with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as stream:
            json.dump(value, stream, sort_keys=True, indent=1)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)

    def read(self, name):
        try:
            return json.loads((self.private / name).read_text(encoding='utf-8'))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            raise Stop(f'{name} cannot be read; look at it before you go on') from None

    def remember(self, step, **more):
        """Written BEFORE each step: after a cut, this and the databases that exist say how far it got."""
        self.deployment.step(step)
        self.state = {**(self.state or {}), 'order': self.order, 'mark': self.mark, 'step': step, **more}
        self.write(STATUS, self.state)

    def psql(self, *statements, database='postgres', single=False):
        command = self.deployment.compose + ['exec', '-T', 'memory-postgres', 'psql', '-U', 'memory', '-d', database, '-v', 'ON_ERROR_STOP=1', '-qAt'] + (['--single-transaction'] if single else [])
        for statement in statements:
            command += ['-c', statement]
        return self.deployment.run(command, timeout=300)

    def databases(self):
        return set(self.psql('SELECT datname FROM pg_database WHERE NOT datistemplate').split())

    def exists(self, name):
        return name in self.databases()

    def exists_after_all(self, name):
        """The same, when something has just failed: PostgreSQL may be starting again, and to give up would leave the service stopped."""
        for attempt in range(RECOVERY_TRIES):
            try:
                return self.exists(name)
            except Stop:
                if attempt == RECOVERY_TRIES - 1:
                    raise
                time.sleep(3)

    def users(self, database):
        """How many users that database has; None when it cannot be read or is not a Kairos."""
        kept = self.deployment.report.get('command_failure')
        try:
            return int(self.psql('SELECT count(*) FROM memory.actors', database=database) or 0)
        except (Stop, ValueError):
            return None
        finally:
            self.deployment.report['command_failure'] = kept

    def mounted(self, name, content=None):
        """A file of the working folder as the containers need it: they run as another user, so the FILE can be read by all, and nobody else reaches the folder, which is only of this user."""
        path = self.work / name
        if content is not None:
            if path.exists():
                path.chmod(0o600)
                path.unlink()  # another file: one that is only to be read is not written over
            path.write_text(content, encoding='utf-8')
        path.chmod(0o444)
        return path

    def dsn(self, database):
        address = (self.deployment.secret_dir / 'dsn').read_text(encoding='utf-8').strip()
        changed, times = re.subn(r'/' + IN_USE + r'(?=$|\?)', '/' + database, address)
        if times != 1:
            raise Stop('The address of the database in the secrets does not name ' + IN_USE)
        self.deployment.secret_values.append(changed)
        return self.mounted('target.dsn', changed + '\n')

    def admin(self, *arguments, mounts=(), environment=(), timeout=None):
        """One `memory-admin` command with files of the working folder, each one mounted alone and only to be read."""
        name = self.deployment.container_name('restore')
        command = self.deployment.compose + ['run', '--rm', '--no-deps', '-T', '--name', name]
        for source, target in mounts:
            command += ['-v', f'{source}:{target}:ro']
        for variable in environment:
            command += ['-e', variable]
        return deploy.decode_json(self.deployment.run_reaping(command + ['memory-admin', *arguments], name, timeout or self.deployment.backup_timeout))

    def on_target(self, database, *arguments, mounts=(), timeout=None):
        """A command that takes its database from MEMORY_DSN_FILE, on another one than the database in use."""
        return self.admin(*arguments, mounts=((self.dsn(database), '/restore/target.dsn'), *mounts), environment=('MEMORY_DSN_FILE=/restore/target.dsn',), timeout=timeout)

    def working_folder(self):
        for folder in (self.private, self.work):
            folder.mkdir(mode=0o700, exist_ok=True)

    def clean(self):
        if not self.deployment.secret_dir or not self.work.is_dir():
            return
        try:
            for file in self.work.iterdir():
                file.chmod(0o600)  # Windows does not delete a file that is only to be read
            shutil.rmtree(self.work)
        except OSError as error:
            print(f'WARNING: {self.work} could not be deleted ({type(error).__name__}) and may hold the copy IN THE CLEAR: delete it by hand', file=sys.stderr, flush=True)

    # -- the copy ----------------------------------------------------------------------------------------------------------------

    def source(self):
        """(name, path or None when it is in the volume of copies)."""
        wanted = self.args.copy
        if wanted.startswith('volume:'):
            name, path = wanted[len('volume:'):], None
        else:
            path = Path(wanted).expanduser().absolute()
            name = path.name
        if not COPY_NAME.fullmatch(name):
            raise Stop('The copy has to be a file <name>.dump or <name>.dump.age, as Kairos makes them')
        if path is not None:
            for file in (path, self.manifest_of(path)):
                if file.is_symlink() or not file.is_file():
                    raise Stop(f'{file.name} is not there: a copy is its file and its manifest <copy>.json, together')
        return name, path

    def manifest_of(self, path):
        return Path(self.args.manifest).expanduser().absolute() if self.args.manifest else path.with_name(path.name + '.json')

    def known_manifest(self, path):
        """Not of a later version: this code would not know its new tables, nor the access that they give."""
        try:
            manifest = json.loads(self.manifest_of(path).read_text(encoding='utf-8'))
            version = manifest['schema_version']
            assert isinstance(version, int)
            self.made = datetime.fromisoformat(manifest['created_at'].replace('Z', '+00:00'))
            assert self.made.tzinfo
        except (OSError, ValueError, KeyError, TypeError, AttributeError, AssertionError):
            raise Stop('The manifest of the copy cannot be read, or does not say its version or when it was made') from None
        if version > newest_schema():
            raise Stop(f'The copy is of a later version of Kairos (schema {version}, and this one knows {newest_schema()}). Update the repository first')
        return manifest

    def lineage(self):
        """Whether the database in use knows what was withdrawn after this copy. It does not when the copy was made in a time that it did not live (`missing`), because another database was in use."""
        def within(gap):
            start, end = (moment and datetime.fromisoformat(moment) for moment in gap)
            return (start is None or start < self.made) and self.made <= end
        missing = (self.last or {}).get('missing') or []
        if not any(map(within, missing)):
            return True
        aside = self.aside('copy', self.last['mark'])
        # After a restore, the database that it put aside knows. After an --undo there is no order that puts the undone one in use again.
        if self.last['order'] == 'copy' and self.last.get('known') and within(missing[-1]) and self.exists(aside):
            raise Stop(f'This copy is older than your last restore, and what was erased or withdrawn after it is only written in {aside}. Go back first, and restore it then: ' + self.command('--undo', '--apply'))
        return False

    def lived(self, now):
        """The times that the database that begins to be used did not live, handed over from one order to the next: `missing`, and `missing_before` of the one that is put aside."""
        last = self.last or {}
        mine = last.get('missing') or []
        if self.order == 'undo':
            return {'missing': [*(last.get('missing_before') or []), [last['exchanged_at'], now]]}
        start = None if self.nobody_knows or self.made > datetime.fromisoformat(now) else self.made.isoformat()  # what was lost before the copy is not known either
        return {'missing': [*mine, [start, now]], 'missing_before': mine, 'known': not self.nobody_knows}

    def stream(self, command, source, target):
        """A command that reads one file and writes another, in binary: `Deployment.run` would read it as text."""
        with open(source, 'rb') if source else open(os.devnull, 'rb') as given, open(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600), 'wb') as taken:
            done = subprocess.run(command, stdin=given, stdout=taken, stderr=subprocess.PIPE, cwd=self.root, env=self.deployment.environment, timeout=self.deployment.backup_timeout)
        if done.returncode:
            raise Stop(f'The copy could not be read ({self.deployment.phase}): ' + deploy.redact_output(done.stderr.decode('utf-8', 'replace'), self.deployment.secret_values)[-600:].strip())

    def early_manifest(self):
        """The manifest before anything is copied; of a copy that is in the volume, read in a container."""
        name, path = self.source()
        if path is not None:
            return self.known_manifest(path)
        self.clean()
        self.working_folder()
        self.from_volume(name + '.json')
        manifest = self.known_manifest(self.work / name)
        self.clean()
        return manifest

    def from_volume(self, name):
        self.stream(['docker', 'run', '--rm', '-i', '--log-driver', 'none', '--network', 'none', '-v', f'{self.deployment.volumes[1]}:/backups:ro', '--entrypoint', 'cat', self.deployment.image('operator'), '/backups/' + name],
                    None, self.work / name)

    def gather(self):
        """The copy and its manifest in the working folder, in the clear."""
        name, path = self.source()
        self.clean()
        self.working_folder()
        if path is None:
            path = self.work / name
            self.from_volume(name)
            self.from_volume(name + '.json')
        manifest = self.known_manifest(path)
        shutil.copyfile(self.manifest_of(path), self.work / 'manifest.json')
        self.mounted('manifest.json')
        with open(path, 'rb') as handle:
            head = handle.read(32)
        free = shutil.disk_usage(self.work).free
        if free < 1.5 * path.stat().st_size:
            raise Stop('There is no room for the copy in the clear in the private directory')
        plain = self.work / 'plain.dump'
        if head.startswith(DUMP_MAGIC):
            shutil.copyfile(path, plain)
        elif head.startswith(AGE_MAGIC):
            if not self.args.identity:
                raise Stop('This copy is encrypted. Give the private key with --identity, or decrypt it first on another machine (docs/operations-backup.md) and give the plain file with --manifest')
            if sha256(path) != manifest.get('sha256'):
                raise Stop('The copy is not the one that its manifest describes: download it again')
            identity = Path(self.args.identity).expanduser().absolute()
            if identity.is_symlink() or not identity.is_file():
                raise Stop('The private key is not a file')
            owner = identity.stat()
            # Its permissions do not change and nothing copies it: this container, and only this one, runs as the owner of the file. It has no network.
            user = [] if os.name == 'nt' else ['--user', f'{owner.st_uid}:{owner.st_gid}']
            self.stream(['docker', 'run', '--rm', '-i', '--log-driver', 'none', '--network', 'none', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true', *user, '-v', f'{identity}:/identity:ro',
                         '--entrypoint', 'age', self.deployment.image('operator'), '--decrypt', '-i', '/identity'], path, plain)
        else:
            raise Stop('The file is not a copy made by Kairos')
        self.mounted('plain.dump')
        return manifest, plain.stat().st_size

    def room(self, bytes_of_the_dump):
        """An estimate: the restored database, and what PostgreSQL writes meanwhile. The dump is compressed."""
        used = 0
        if self.users(IN_USE) is not None:
            used = int(self.psql(f"SELECT pg_database_size('{IN_USE}')"))
        need = max(3 * used, 10 * bytes_of_the_dump) if used else 10 * bytes_of_the_dump
        free = int(self.deployment.run(self.deployment.compose + ['exec', '-T', 'memory-postgres', 'df', '-Pk', '/var/lib/postgresql/data']).splitlines()[-1].split()[3]) * 1024
        if free < need:
            raise Stop(f'There may be no room: about {need // 1048576} MB are needed next to the database, and {free // 1048576} are free. Nothing was changed')

    # -- the steps ---------------------------------------------------------------------------------------------------------------

    def database_up(self):
        """The PostgreSQL that is running, without creating it again: with the new image, `up` would cut the service before the copy is known to be good."""
        running = self.deployment.run(self.deployment.compose + ['ps', '--status', 'running', '--services']).split()
        if 'memory-postgres' not in running:
            self.deployment.run(self.deployment.compose + ['up', '-d', '--no-deps', '--wait', '--wait-timeout', '90', 'memory-postgres'], timeout=150)

    def recover(self):
        """End or clean what an attempt that was cut left; the last order that ended, or None. The databases say whether the names were exchanged; before that, everything goes back and it can begin
        again, with any copy."""
        state = self.read(STATUS)
        self.orphans()
        self.clean()
        if not state or state.get('step') == 'complete':
            return state
        mark, order = state.get('mark') or '', state.get('order')
        if not MARK.fullmatch(mark) or order not in STEPS:
            raise Stop(f'{STATUS} is not one of this program; look at it before you go on')
        wanted, self.order, self.state, self.mark = self.order, order, state, mark
        there = self.exists(self.aside(order, mark))
        if there and order == 'copy' and wanted == 'undo':
            # It was exchanged and did not start, and it may never start: that is what somebody goes back from.
            self.kept_running = state.get('running') or {}
            self.order, self.state, self.mark = wanted, None, None
            return state
        if there:
            self.say(f'the databases of an earlier {order} ({mark}) were already exchanged: it goes on from there')
            self.swapped = self.resumed_now = True
            self.finish()
            left, self.resumed = self.state, order
        else:
            self.say(f'an earlier {order} ({mark}) did not end and had exchanged nothing: what it left is cleaned')
            if not self.back():
                raise Stop('What an earlier order left could not be cleaned')
            left, self.cleaned = self.read(STATUS), order
        self.order, self.state, self.mark, self.swapped, self.resumed_now = wanted, None, None, False, False
        return left

    def orphans(self):
        """The one-off containers of an order that was killed go on working. This one has the lock of the project, so none of them is of a deployment that runs."""
        found = self.deployment.run(['docker', 'ps', '--filter', 'label=com.docker.compose.project=' + self.deployment.project, '--filter', 'name=^kairos-deploy-', '--format', '{{.Names}}']).split()
        for name in found:
            self.say(f'{name} was still working for an order that was cut: it is stopped')
            self.deployment.reap(name)

    @staticmethod
    def without_before(state):
        return {name: value for name, value in state.items() if name != 'before'} if state else None

    @staticmethod
    def aside(order, mark):
        """The name that the database in use takes."""
        return f'agent_memory_before_{mark}' if order == 'copy' else f'agent_memory_undone_{mark}'

    @staticmethod
    def incoming(order, mark):
        """The one that takes its place."""
        return f'memory_restore_{mark}' if order == 'copy' else f'agent_memory_before_{mark}'

    def copy(self):
        self.deployment.phase = 'check'
        if self.deployment.secret_dir:
            self.source()  # before the images are built: a wrong path is said at once
        self.deployment.build_phase()
        self.database_up()
        last = self.recover()
        if self.resumed:
            return self.say(f'the earlier {self.resumed} has ended. Run the order again to restore this copy')
        users = self.users(IN_USE)
        if self.args.fresh and users:
            raise Stop('--fresh is for a server without data, and this one has users. Nothing was changed')
        self.last = last
        self.early_manifest()
        known = bool(users) and self.lineage()
        if not known and not self.args.accept_unknown:
            raise Stop('The database in use cannot be read or is empty, or another one was in use when this copy was made. ' + UNKNOWN)
        self.mark = new_mark()
        self.remember('restore', before=self.without_before(last))  # if this one fails, the last one that ended can still be undone
        manifest, size = self.gather()
        self.room(size)
        incoming = self.incoming('copy', self.mark)
        self.psql(f'CREATE DATABASE {incoming}')
        self.remember('compare')
        done = self.admin('restore-check', '--backup', '/restore/plain.dump', '--target-dsn-file', '/restore/target.dsn', '--from-manifest', '/restore/manifest.json',
                          mounts=((self.work / 'plain.dump', '/restore/plain.dump'), (self.work / 'manifest.json', '/restore/manifest.json'), (self.dsn(incoming), '/restore/target.dsn')))
        if done.get('status') != 'restored_and_content_verified':
            raise Stop('The restored database is not the one that the manifest describes')
        self.say(f'the restored database is equal to its manifest in its {len(done.get("tables", {}))} tables')
        self.remember('migrate')
        self.on_target(incoming, 'migrate', timeout=deploy.MIGRATE_TIMEOUT_SECONDS)
        self.nobody_knows = not known
        self.exchange(incoming, () if known else self.unknown())
        if self.nobody_knows:
            self.warn_unknown()
        self.finish()

    def undo(self):
        self.deployment.build_phase()
        self.database_up()
        before = self.recover()
        if self.cleaned == 'copy':  # never the restore before that one: nobody asked for it
            return self.say('that restore had not put anything in use: Kairos runs as before it')
        if self.resumed == 'undo':
            return None
        if not before or before.get('order') != 'copy':
            raise Stop('There is no restore to go back from')
        self.mark, self.last = before['mark'], before
        incoming = self.incoming('undo', self.mark)
        if not self.exists(incoming):
            raise Stop(f'{incoming} is not there any more: there is nothing to go back to')
        opened = self.read(OPEN.format(self.mark))
        if not opened:
            raise Stop(f'{OPEN.format(self.mark)} is not there. Without it nobody can tell what was withdrawn since the restore from what the copy never had. Nothing was changed')
        self.working_folder()
        self.remember('compare', before=self.without_before(before))  # a try that fails does not take the way back away
        self.on_target(incoming, 'content-manifest')  # it fails when a text is not the one of its fingerprint
        self.remember('migrate')
        self.on_target(incoming, 'migrate', timeout=deploy.MIGRATE_TIMEOUT_SECONDS)
        since = before.get('exchanged_at')
        if since:
            events, documents = self.psql(f"SELECT (SELECT count(*) FROM memory.events WHERE created_at>'{since}'::timestamptz)||' '||(SELECT count(*) FROM memory.audit_events WHERE happened_at>'{since}'::timestamptz "
                                          "AND action IN ('document.published','document.deleted'))", database=IN_USE).split()
            self.say(f'since the restore, {events} changes of memories and {documents} of documents were written. They stay in {self.aside("undo", self.mark)} and are not seen any more')
        self.mounted('open.json', json.dumps(opened))
        self.exchange(incoming, ('--since', '/restore/open.json'), ((self.work / 'open.json', '/restore/open.json'),))
        self.finish()

    def withdrawn(self, incoming, *arguments, mounts=()):
        return self.admin('restore-withdrawn', '--target-dsn-file', '/restore/target.dsn', *arguments, mounts=((self.dsn(incoming), '/restore/target.dsn'), *mounts))

    def look(self, incoming, arguments, mounts):
        """What would be withdrawn. The users of a damaged database may be read and its texts not: then nobody can know it either."""
        try:
            return arguments, self.withdrawn(incoming, *arguments, '--dry-run', mounts=mounts)
        except Stop:
            said = (self.deployment.report.get('command_failure') or {}).get('details', '')
            if self.order != 'copy' or 'restore_in_use_unreadable' not in said:
                raise  # Docker, a time that ran out, a doubt: it says nothing of the database, and to repeat the order is enough
            if not self.args.accept_unknown:
                raise Stop('The database in use could not be compared with the copy: it may be damaged. ' + UNKNOWN) from None
        self.deployment.report.pop('command_failure', None)
        self.nobody_knows = True
        arguments = self.unknown()
        return arguments, self.withdrawn(incoming, *arguments, '--dry-run', mounts=mounts)

    def warn_unknown(self):
        self.say('NOBODY KNOWS all that was withdrawn after the copy. Look at the users, their grants and their Google accounts, and repeat every erase-text that you have noted down')

    def unknown(self):
        return ('--unknown', *(('--keep-keys',) if self.args.keep_keys else ()), *(('--accept-no-admin',) if self.args.accept_no_admin else ()))

    def exchange(self, incoming, arguments, mounts=()):
        """From the first look at what was withdrawn to the change of names."""
        for option, projects in (('--project-erased', self.args.project_erased), ('--project-kept', self.args.project_kept)):
            for project in projects:
                arguments = (*arguments, option, project)
        if self.args.accept_no_admin and '--accept-no-admin' not in arguments:
            arguments = (*arguments, '--accept-no-admin')
        arguments, look = self.look(incoming, arguments, mounts)
        if look.get('undecided'):
            raise Stop('Nobody can tell whether these projects were erased whole after the copy, and something was erased for good in them: ' + ', '.join(look['undecided']) + '. If the whole project was erased, add '
                       '--project-erased <id>; if only some memories or documents were, --project-kept <id>. The service did not stop and nothing was changed')
        if look.get('untold'):
            named = ', '.join(f'{item} version {version} of {project}' for project, item, version in look['untold'])
            more = look.get('untold_total', 0) - len(look['untold'])
            named += f', and {more} more' if more > 0 else ''
            if self.order == 'undo' and not self.args.accept_unknown:
                raise Stop(f'Of these versions the text was erased since the restore, and their events were pruned: nobody can tell whether the same number is the same text in the other database: {named}. '
                           'Nothing was changed. With --accept-unknown it goes on and they stay: look at them there, and erase them again with erase-text')
            self.say(f'NOT erased again, because nobody can tell whether it is the same text: {named}. Look at them when it ends')
        if self.nobody_knows:
            self.warn_unknown()
            read = look.get('read') or {}
            self.say('the database in use does say: ' + (' and '.join(name for name in ('access', 'texts') if read.get(name)) or 'nothing'))
        self.say('to withdraw again: ' + json.dumps({'texts': look.get('erase', 0), **{name: count for name, count in look['close'].items() if count}}))
        if look.get('users_only_in_use'):
            self.say(f'{look["users_only_in_use"]} users of the database in use are not in the other one and will not be there: invite them again')
        left = {name: count for name, count in (look.get('still_open') or {}).items() if count}
        if left:
            self.say('open in the database that comes back and not in the one in use, and they stay open: ' + json.dumps(left) + '. Look at them when it ends')
        restarting = [service for service in self.deployment.run(self.deployment.compose + self.profiles() + ['ps', '--status', 'restarting', '--services']).split() if service in USERS_OF_THE_DATABASE]
        if restarting:
            self.say('these services were restarting again and again; they are stopped, and if nothing is exchanged they stay stopped: ' + ', '.join(restarting))
        self.remember('stop', running={**self.kept_running, **self.running()}, stopped_at=datetime.now(timezone.utc).isoformat())
        self.stop()
        self.remember('withdraw')
        if look.get('copy_erased'):  # nobody has used that database since: it is not read again with the service stopped
            arguments, mounts = (*arguments, '--copy-erased', '/restore/erased.json'), (*mounts, (self.mounted('erased.json', json.dumps(look['copy_erased'])), '/restore/erased.json'))
        done = self.withdrawn(incoming, *arguments, mounts=mounts)
        if done.get('read') != look.get('read'):
            raise Stop('The database in use could be read before and not now, or the other way round. Nothing was exchanged: repeat the order')
        if self.order == 'copy':  # never on the way back: it is what the way back compares with, and it may have to be tried again
            self.write(OPEN.format(self.mark), done['saved'])
        self.say('withdrawn again: ' + json.dumps({'texts': done.get('erased', 0), **{name: count for name, count in done['closed'].items() if count}}))
        now = datetime.now(timezone.utc).isoformat()
        self.remember('exchange', exchanged_at=now, **self.lived(now))
        # Both or none: PostgreSQL renames a database inside a transaction.
        self.psql(f'ALTER DATABASE {IN_USE} RENAME TO {self.aside(self.order, self.mark)}', f'ALTER DATABASE {incoming} RENAME TO {IN_USE}', single=True)
        self.swapped = True

    def profiles(self):
        return [part for profile in OPTIONAL.values() for part in ('--profile', profile)]

    def running(self):
        """{service: the Compose files it was made with, for the optional ones} of what is running now."""
        found = self.deployment.run(self.deployment.compose + self.profiles() + ['ps', '--status', 'running', '--services']).split()
        services = {}
        for service in USERS_OF_THE_DATABASE:
            if service in found:
                services[service] = self.deployment.recorded_compose_files(service)[0] if service in OPTIONAL else None
        return services

    def stop(self):
        # All of them, and not only the ones that are running: one that restarts again and again is not `running`, and would come in the middle of the exchange.
        self.deployment.run(self.deployment.compose + self.profiles() + ['stop', '--timeout', '30', *USERS_OF_THE_DATABASE], timeout=300)

    def start_again(self, service):
        """The same container. `docker compose start` would also ask for the ones that it depends on, and `memory-migrate` does not exist in a deployment made by `deploy-memory.py`."""
        labels = ('project=' + self.deployment.project, 'service=' + service, 'oneoff=False')
        found = self.deployment.run(['docker', 'ps', '--all', '--quiet', *(part for label in labels for part in ('--filter', 'label=com.docker.compose.' + label))]).split()
        if not found:
            raise Stop(f'The container of {service} is not there')
        self.deployment.run(['docker', 'start', *found], timeout=120)

    def back(self):
        """Nothing was exchanged: the same containers start again (`up` would make them again with the new images, on a database that was not migrated), and what this attempt made goes away."""
        problems = []
        services = [service for service in ('memory-api', *USERS_OF_THE_DATABASE) if service in ((self.state or {}).get('running') or {})]
        attempts = [(service, lambda service=service: self.start_again(service)) for service in dict.fromkeys(services)]
        incomplete = f'memory_restore_{self.mark}'
        if self.order == 'copy' and self.mark and MARK.fullmatch(self.mark):
            # Not a copy nor the database before: the half made one of THIS attempt, with its exact name. It holds texts in the clear.
            attempts.append((incomplete, lambda: self.psql(f'DROP DATABASE IF EXISTS {incomplete} WITH (FORCE)')))
        for what, attempt in attempts:
            try:
                attempt()
            except (Stop, subprocess.SubprocessError, OSError):
                problems.append(what)
        if problems:
            print('WARNING: could not be put back: ' + ', '.join(problems) + '. Run the same order again, or start the services by hand', file=sys.stderr, flush=True)
        else:
            before = (self.state or {}).get('before')
            self.write(STATUS, before) if before else (self.private / STATUS).unlink(missing_ok=True)
        return not problems

    def finish(self):
        """The names are exchanged: from here on, to repeat the order only goes on."""
        self.remember('start')
        self.deployment.args.fresh = self.args.fresh
        failure = None
        try:
            self.deployment.start_phase(copy=False)
        except Stop as error:
            failure = error  # the optional services start all the same: without them nobody copies nor tells
        for service, files in (self.state.get('running') or {}).items():
            if service in OPTIONAL:
                self.start_optional(service, files)
        if failure:
            raise failure
        if not self.resumed_now:
            stopped = datetime.now(timezone.utc) - datetime.fromisoformat(self.state['stopped_at'])
            self.say(f'the service was stopped {round(stopped.total_seconds())} seconds')
        self.remember('complete')
        aside = self.aside(self.order, self.mark)
        self.say(f'{"the copy" if self.order == "copy" else "the database before the restore"} is in use. The one before it is kept as {aside}')
        if self.order == 'copy':
            self.say('to go back to it: ' + self.command('--undo', '--apply'))
        if self.order == 'copy':
            self.say('the capture of each project and the limits of each key are the ones of the copy: look at them')
        self.say(f'{aside} keeps its texts, and erase-text does not reach it. When you are sure, delete it for good, and {self.private / OPEN.format(self.mark)} with it: ' + shlex.join(
            self.deployment.compose + ['exec', '-T', 'memory-postgres', 'psql', '-U', 'memory', '-d', 'postgres', '-c', f'DROP DATABASE {aside}']))
        if self.args.identity:
            self.say('take the private key away from this server')

    def command(self, *more):
        project = ['--project-name', self.args.project_name] if self.deployment.isolated else []
        return shlex.join(['python', 'scripts/restore-memory.py', *project, *more])

    def start_optional(self, service, files):
        compose = self.deployment.compose_with(files) if files else self.deployment.compose
        orders = [compose + ['--profile', OPTIONAL[service], 'up', '-d', '--no-deps', '--force-recreate', service]]
        if service == 'memory-probe':  # its key may not be in the copy, or have been revoked
            orders.insert(0, self.deployment.compose + ['run', '--rm', '--no-deps', '-T', 'memory-admin', 'probe-provision'])
        try:
            for order in orders:
                self.deployment.run(order, timeout=180)
        except Stop:
            self.deployment.report.pop('command_failure', None)
            print(f'WARNING: {service} was running and could not be started again: ' + shlex.join(orders[-1]), file=sys.stderr, flush=True)

    def run(self):
        try:
            self.undo() if self.args.undo else self.copy()
        except BaseException:
            with deploy.ignoring_signals():
                if self.mark and not self.swapped and self.state and self.state.get('step') != 'complete':
                    try:
                        self.swapped = self.exists_after_all(self.aside(self.order, self.mark))  # an order that was cut may have ended all the same
                    except Stop:
                        raise Stop('It stopped and the database does not answer, so it cannot be known whether the exchange was made. Run the same order again: it looks and goes on') from None
                    if not self.swapped:
                        self.back()
                if self.swapped:
                    print('Kairos: the databases ARE exchanged and the start did not end. Run the same order again to go on, or ' + self.command('--undo', '--apply'), file=sys.stderr, flush=True)
            raise
        finally:
            with deploy.ignoring_signals():
                self.clean()


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument('--copy', metavar='FILE', help='The copy, with its manifest <copy>.json next to it; or volume:<name> for one of the volume memory-backups')
    what.add_argument('--undo', action='store_true', help='Go back to the database that was in use before the last restore')
    parser.add_argument('--apply', action='store_true', help='Do it. Without it, it only says what it would do')
    parser.add_argument('--manifest', metavar='FILE', help='The manifest, when it is not next to the copy: the one of the encrypted copy, for a file that you decrypted yourself')
    parser.add_argument('--identity', metavar='FILE', help='The private `age` key of an encrypted copy. It is read in a container without a network, and never copied')
    parser.add_argument('--accept-unknown', action='store_true', help='Go on when the database in use does not know all that was withdrawn after the copy: every session is closed and every key revoked. With --undo: leave the versions that nobody can tell')
    parser.add_argument('--keep-keys', action='store_true', help='With --accept-unknown: leave the keys as in the copy, also one that was revoked after it')
    parser.add_argument('--accept-no-admin', action='store_true', help='Go on when no administrator that can sign in would be left')
    parser.add_argument('--project-erased', action='append', default=[], metavar='ID', help='This project was erased whole after the copy')
    parser.add_argument('--project-kept', action='append', default=[], metavar='ID', help='This project was not: only some of its memories or documents')
    parser.add_argument('--fresh', action='store_true', help='A new server without data: it only needs your .env, the secrets and the copy')
    parser.add_argument('--secret-dir', help='The private directory of the secrets, as in deploy-memory.py')
    parser.add_argument('--project-name', default=deploy.DEFAULT_PROJECT, help='Rehearsal in an isolated project, as in deploy-memory.py')
    parser.add_argument('--api-port', type=int, default=deploy.DEFAULT_API_PORT)
    parser.add_argument('--web-port', type=int, default=deploy.DEFAULT_WEB_PORT)
    parser.add_argument('--embed-stub', action='store_true', help='Rehearsal only, as in deploy-memory.py')
    parser.add_argument('--backup-timeout', type=int, default=None, help='Seconds that the commands on the whole database may take, as in deploy-memory.py')
    parser.add_argument('--break-lock', action='store_true', help='As in deploy-memory.py')
    args = parser.parse_args(argv)
    if args.keep_keys and not args.accept_unknown:
        parser.error('--keep-keys needs --accept-unknown')
    if args.undo and (args.identity or args.manifest or args.fresh or args.keep_keys):
        parser.error('--undo takes no copy: --identity, --manifest, --fresh and --keep-keys do not go with it')
    if args.fresh and not args.accept_unknown:
        parser.error('--fresh needs --accept-unknown: in a new server there is nothing to compare the copy with')
    # What `Deployment` also reads.
    vars(args).update(google_email=None, verify_key_file=None, roundtrip=False, verify_backup=False, stop_services_before_migrate=False, rollback=False, dry_run=not args.apply)
    return parser, args


def main(argv=None, root=ROOT):
    parser, args = parse(argv)
    try:
        restore = Restore(args, root)
        if not args.apply:
            if args.copy:
                restore.source()
            print(json.dumps({'mode': 'dry-run', 'order': restore.order, 'steps': STEPS[restore.order], 'stopped_between': ['stop', 'start'], 'project': args.project_name, 'deletes': 'nothing: the database in use is kept with '
                              'another name'}, indent=2))
            return 0
    except Stop as error:
        parser.error(str(error))
    deployment = restore.deployment
    lock = deploy.DeployLock(deployment.private, deployment.project, break_lock=args.break_lock)
    try:
        lock.acquire()
    except deploy.DeploymentLocked as error:
        print(f'{error.code}: {error}', file=sys.stderr)
        return deploy.EXIT_LOCKED
    put_back = deploy.install_signal_handlers()
    try:
        restore.run()
        return 0
    except (Exception, KeyboardInterrupt, deploy.Interrupted) as error:
        return deploy.settle(deployment, error)
    finally:
        put_back.disarm()
        with deploy.ignoring_signals():
            lock.release()
        put_back()


if __name__ == '__main__':
    raise SystemExit(main())
