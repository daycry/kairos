"""Deploy Kairos without importing files, changing capture policy or deleting data.

The default only prints a plan. --apply checks the engine before any local write.
An existing installation must have its original volumes and secret files.
"""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import errno
import hashlib
import http.cookiejar
from ipaddress import IPv4Address, IPv4Network, ip_network
import ipaddress
import json
import ntpath
import os
import re
from pathlib import Path
import secrets
import shlex
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
from urllib.parse import urlsplit
import urllib.request
import uuid

os.environ.setdefault('NoDefaultCurrentDirectoryInExePath', '1')  # the programs this script starts are looked for only in the PATH

try:  # the operating-system lock of the deployment (DeployLock): one of them exists on every platform this script runs on
    import fcntl
except ImportError:
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROJECT = 'knowledge-graphs'
DEFAULT_API_PORT, DEFAULT_WEB_PORT = 8790, 5173
MIGRATE_TIMEOUT_SECONDS = 3600  # the first pgvector migration rewrites and indexes embeddings; the default 120 s would abort it
BACKUP_TIMEOUT_SECONDS = 3600  # O-03: `content-manifest`, `backup` and `verify-backup` read or dump the whole database; the default 120 s of `operator()` aborts a large one
VERIFY_WAIT_SECONDS = 90  # the ephemeral PostgreSQL of `--verify-backup` must accept connections within this
VERIFY_LABEL = 'com.kairos.verify-backup'
VERIFY_PROJECT_LABEL = 'com.kairos.project'
VERIFY_NAME_PROJECT = 24  # the longest project text in a verify container name: `kairos-verify-pg-<project>-<mark>` is a hostname and must stay within 63 characters
VERIFY_MAINTENANCE_WORK_MEM = '256MB'  # the restore rebuilds the vector indexes: the 64 MB default makes a big one slow enough to exhaust the plazo
BACKUP_TIMEOUT_MAX_SECONDS = 86400  # a timeout is a bound: 0 or "no limit" would let a stuck copy hang the deployment
EXIT_LOCKED, EXIT_NO_PREVIOUS_IMAGES, EXIT_ALREADY_AT_PREVIOUS = 3, 4, 5  # exit codes of `deployment_locked`, `no_previous_images` and `already_at_previous` (docs/operations-upgrade.md, "Exit codes")
LOCK_OFFSET = 1 << 30  # Windows: the byte that is locked lies far beyond the content, because a locked region cannot be read by other processes (a refusal reads the owner)
LOCK_FILE = 'deployment.lock'  # in the private directory of the project: held with an operating-system lock by the deployment that runs, emptied (never deleted) when it ends (T-61, CA-23)
# What `docker compose` adds by itself to docker-compose.yml when it gets no `-f`. The deployment always gives one, so it never reads them: `override_warning` says so.
OVERRIDE_FILES = ('compose.override.yml', 'compose.override.yaml', 'docker-compose.override.yml', 'docker-compose.override.yaml')
RETENTION_NAME = re.compile(r'(?:export\s+)?(MEMORY_RETENTION_(?:LOGIN_ATTEMPTS|WEB_SESSIONS|AUDIT_EVENTS|JOBS_FAILED|EVENTS)_DAYS)')
# The `settings` phase: how each service reads its environment when it starts. memory-admin is the one that migrates.
SERVER_SETTINGS = 'from memory_platform import config\ndef read(): config.Settings.from_env(), config.vector_indexes(), config.migration_maintenance_work_mem()\n'
SETTINGS_READERS = {'memory-egress': 'from memory_platform.egress_proxy import allowed_hosts\ndef read(): allowed_hosts(os.environ["MEMORY_EGRESS_ALLOW"])\n',
                    'memory-api': SERVER_SETTINGS, 'memory-worker': SERVER_SETTINGS, 'memory-admin': SERVER_SETTINGS, 'memory-mcp': 'from kairos_mcp.config import from_env as read\n'}
# Runs in the new image. The refused variables are the ones that the message names or, if it names none, the one that is accepted once it is gone; they are taken away to find the next. It never
# writes a value: a message that repeats the one of its variable is left out.
SETTINGS_CHECK = '''
def problem():
    try:
        read()
    except Exception as error:
        return str(error) or type(error).__name__
def without(name):
    value = os.environ.pop(name)
    try:
        return problem()
    finally:
        os.environ[name] = value
refused = {}
while (text := problem()) is not None:
    names = [name for name in sorted(os.environ) if name.startswith(('MEMORY_', 'KAIROS_'))]
    named = [name for name in names if name in re.findall('[A-Z0-9_]+', text)]
    guilty = [name for name in named if without(name) != text] or named or [name for name in names if without(name) is None]
    if not guilty:
        if not refused:
            refused[''] = ''
        break
    for name in guilty:
        value = os.environ.pop(name)
        refused[name] = '' if value and re.search(r'(?<![\\w.])' + re.escape(value) + r'(?![\\w.])', text) else text
print(json.dumps(refused))
'''
ISOLATED_PRIVATE_FILES = ('memory-platform.env', 'compose.override.yml', 'deployment-status.json', 'deployment-status.tmp', LOCK_FILE)
VOLUMES = (DEFAULT_PROJECT + '_memory-postgres-data', DEFAULT_PROJECT + '_memory-backups')
SERVICES = ('memory-egress', 'memory-api', 'memory-worker', 'memory-mcp', 'memory-web')
OPERATOR_SERVICES = (('memory-probe', 'probe', 'probe_recreated'), ('memory-backup', 'backup', 'backup_recreated'))  # (service, profile, report key): opt-in services of the `operator` image
REHEARSAL_PORTAL_SUBNET = '10.245.238.0/28'
PORTAL_PROBE_IP = '198.51.100.40'  # TEST-NET-2. Only sent by the host verifier.
NEW_NETWORKS = ('mcp', 'portal-api', 'portal-edge', 'oidc-egress')  # networks that an installation made before this release does not have yet: the start creates them, a missing one is not an error
BACKFILL_TIMEOUT_SECONDS = 1800  # queues jobs in short transactions; the worker does the embedding after `start`
BACKFILL_REPORT_KEYS = ('status', 'reason', 'enqueued', 'derived', 'failed', 'pending', 'remaining', 'batches', 'embedding_filled', 'stale_marked')  # counts only, never anything else
STUB_SERVICE, STUB_PORT, STUB_DIMENSIONS = 'embed-stub', 11434, 768  # the simulated embedding provider of an isolated rehearsal (T-71, T-72); 768 = nomic-embed-text, the vector index
READ_WRITE = ['publish', 'read', 'validate', 'write']  # the level `read_write`: a token carries exactly the permissions of one
REHEARSAL_PROJECT_ID = 'rehearsal'
SPY_QUERY = f"import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:{STUB_PORT}/__spy',timeout=5).read().decode())"
IMAGE_NAMES = ('api', 'worker', 'mcp', 'web', 'operator')  # what a deployment tags and a rollback restores; never `postgres`: the server of the data directory is not rolled back (T-62, CA-24)
ROLLBACK_SERVICES = {'api': 'memory-api', 'worker': 'memory-worker', 'mcp': 'memory-mcp', 'web': 'memory-web'}  # the containers a rollback recreates
TAGS_KEPT = 2  # the tagged images of the releases before the current one that are kept per image; the older tags are removed
TAG_MARK = re.compile(r'\A[A-Za-z0-9_][A-Za-z0-9_.]*-([0-9]{8}T[0-9]{6}Z)\Z')  # exactly `<version>-<mark>`, anchored, of a tag this script made (always used with `fullmatch`: a manual `<version>-<mark>-x` is not ours)
TAG_VERSION = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.]*')  # the version part of such a tag; with `-<mark>` the whole tag fits Docker's `[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}`
TAG_MAX_LENGTH = 128
IMAGE_ID = re.compile(r'sha256:[0-9a-f]{64}')  # an image id read from deployment-status.json: data on disk is never passed to docker as anything else (an option, a space, another reference)
LOCK_ATTEMPTS = 5  # the lock file was deleted or replaced between our open and our lock: the open is repeated a few times
PHASES = ('engine', 'configuration', 'build', 'settings', 'database', 'inspect', 'backup',
          'migrate', 'bootstrap', 'backfill', 'start', 'verify')
ROLLBACK_PHASES = ('engine', 'configuration', 'rollback', 'verify')  # `--rollback`: no backup, no migrate, no bootstrap, no backfill


class DeploymentError(Exception):
    pass


class NoPreviousImages(DeploymentError):
    """`no_previous_images` (CA-24): `--rollback` has no recorded tags of an earlier release to go back to (or one of them is gone); no service was touched."""
    code = 'no_previous_images'


class AlreadyAtPrevious(DeploymentError):
    """`already_at_previous` (CA-24, fix1, fix2, fix3): the state of a rollback is complete: the CONTAINERS of the four services run the images `--rollback` would go back to AND `:latest` of every
    image (the operator one included) is that image; nothing was touched and nothing is reported as rolled back. A rollback with only one of the two done finishes the other."""
    code = 'already_at_previous'


def release_version(root):
    """Make server/VERSION safe for a Docker tag, leaving room for the deployment mark."""
    try:
        version = (Path(root) / 'server' / 'VERSION').read_text(encoding='utf-8').strip()
    except (OSError, UnicodeError):
        return 'unversioned'
    return re.sub(r'[^A-Za-z0-9_.]', '_', version)[:40].lstrip('.') or 'unversioned'


def tag_version(candidate, fallback, mark):
    """`candidate` (a version read from a report) if `<candidate>-<mark>` is a tag Docker accepts, else `fallback` (the version of the code)."""
    if isinstance(candidate, str) and TAG_VERSION.fullmatch(candidate) and len(candidate) + 1 + len(mark) <= TAG_MAX_LENGTH:
        return candidate
    return fallback


class Interrupted(BaseException):
    """SIGTERM or SIGHUP (fix3, gap 2): not an `Exception` (nothing that handles failures swallows it), caught by `main`, which saves the report as `interrupted`, frees the lock and exits with 128 + signal."""

    def __init__(self, signum):
        super().__init__(signum)
        self.signum = signum


class DeploymentLocked(DeploymentError):
    """`deployment_locked` (CA-23): another deployment of the project holds the operating-system lock, or the lock cannot be taken (any error of the system, a lock file that is a link, has more than
    one name or is not a regular file included). Nothing here is ever broken by `--break-lock` (fix4): the option only names the take-over of a FREE lock whose file says another host wrote it.
    `owner` is what the lock file says (may be empty)."""
    code = 'deployment_locked'

    def __init__(self, message, owner=None):
        super().__init__(message)
        self.owner = owner or {}


def printable(value, limit=80):
    """`value` as text that is safe to write to a terminal or a log (CWE-150, fix4, gap 8): every character that is not printable (ESC, the C0 and C1 controls, a newline, a bidirectional override...)
    is written as its escape (`\\x1b`), and the text is cut at `limit` characters. What a lock file says is written by whoever can write the file."""
    text = value if isinstance(value, str) else repr(value)
    text = ''.join(char if char.isprintable() else ascii(char)[1:-1] for char in text[:limit * 4])
    return text if len(text) <= limit else text[:limit - 1] + '\u2026'


def owner_field(value):
    """A field of the lock file for the report: a number stays a number, anything else is `printable` text (None stays None)."""
    return value if value is None or (isinstance(value, int) and not isinstance(value, bool)) else printable(value)


def owner_fields(owner):
    return {key: owner_field(owner.get(key)) for key in ('pid', 'host', 'started_at')}


@contextlib.contextmanager
def ignoring_signals():
    """SIGTERM, SIGHUP and SIGINT are ignored inside the block and put back after it (fix4, gap 2): the handlers of a failure and of an interruption save the report and write their warnings, and a
    signal during them must not leave `main` with a traceback; the exit code stays the one of the first cause. (Not the main thread: the caller owns the signals, nothing is ignored.)"""
    previous = {}
    try:
        for name in ('SIGTERM', 'SIGHUP', 'SIGINT'):
            number = getattr(signal, name, None)
            if number is None:
                continue
            while True:  # fix5, gap 3: a signal that was pending when SIG_IGN is set runs its handler right after the call; it is held off like any other and the next one is set
                try:
                    previous.setdefault(number, signal.getsignal(number))
                    signal.signal(number, signal.SIG_IGN)
                    break
                except (KeyboardInterrupt, Interrupted):
                    continue
                except (ValueError, OSError):
                    previous.pop(number, None)
                    break
        yield
    finally:
        for number, handler in previous.items():
            if handler is not None:
                try:
                    signal.signal(number, handler)
                except (ValueError, OSError):
                    pass


def windows_kernel():
    """`kernel32` with the signature of `CreateFileW` (Windows only)."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    return kernel


def create_without_following(path):
    """Windows (fix4, gap 9): open or create `path` as a file descriptor WITHOUT following a link: `CreateFileW` with OPEN_ALWAYS (never truncates) and `FILE_FLAG_OPEN_REPARSE_POINT`, which opens a
    symbolic link or a junction itself instead of its target, so that one planted between the `lstat` of the caller and this call creates nothing and truncates nothing at its destination; the caller
    then finds the reparse point in the attributes of the descriptor and refuses it."""
    import ctypes
    import msvcrt
    kernel = windows_kernel()
    handle = kernel.CreateFileW(str(path), 0xC0000000, 3, None, 4, 0x80 | 0x00200000, None)  # GENERIC_READ|WRITE, SHARE_READ|WRITE, OPEN_ALWAYS, NORMAL|OPEN_REPARSE_POINT
    if handle is None or handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return msvcrt.open_osfhandle(handle, 0)
    except OSError:
        kernel.CloseHandle(handle)
        raise


def process_stamp(pid):
    """An identifier of THE process instance behind a PID (fix1, review of phase 10): PIDs are reused, above all after a restart. Linux: the boot id and the start time of the process
    (`/proc`); Windows: its creation time. None if the process does not exist or the platform gives no reliable value (then the PID alone decides)."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return None
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.OpenProcess.argtypes = (ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong)
        kernel.GetProcessTimes.argtypes = (ctypes.c_void_p,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
        kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        handle = kernel.OpenProcess(0x1000, 0, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            created, finished, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
            code = ctypes.c_ulong()
            kernel.GetExitCodeProcess.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
            if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:  # an exited process whose handle is still open is not one
                return None
            if not kernel.GetProcessTimes(handle, created, finished, kernel_time, user_time):
                return None
            return f'nt:{(created.dwHighDateTime << 32) | created.dwLowDateTime}'
        finally:
            kernel.CloseHandle(handle)
    try:
        boot = Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()
        fields = Path(f'/proc/{pid}/stat').read_text(encoding='utf-8', errors='replace').rsplit(')', 1)[1].split()
        return f'{boot}:{fields[19]}'  # field 22 of /proc/<pid>/stat: the start time, in ticks since boot
    except (OSError, IndexError):
        return None


class DeployLock:
    """One deployment at a time per project (CA-23): an OPERATING-SYSTEM lock on `deployment.lock` in the private directory of the project, held by an open file for the whole deployment
    (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows, a byte far beyond the content so that the file stays readable). The system frees it when the process ends, however it ends
    (a SIGKILL, a power cut and a restart included), so a lock that can be taken has no live owner on this host by definition: nothing is renamed, linked back, compared or broken, and
    there is no window between two owners (fix2, review of phase 10). The file is never deleted, renamed or replaced by a deployment: not to take the lock, not to release it, not by
    `--break-lock` (fix3: a deletion has a window between checking the file and deleting it, and a deleted file that another process has locked leaves two owners).

    The standard order (fix3, gaps 3 to 5; fix4, gap 9): open WITHOUT following a link (`O_NOFOLLOW`; on Windows `CreateFileW` with `FILE_FLAG_OPEN_REPARSE_POINT`, which opens a link itself), require of the
    OPEN file (`fstat`) that it is a regular file with exactly one name (`S_ISREG`, `st_nlink == 1`: `O_NOFOLLOW` does not cover a hard link, and a lock taken on a file that is also another file would
    truncate that one) and no reparse point, take the lock, compare the descriptor with the path (`fstat` against `lstat`: if the file was deleted or replaced in between, drop it and start again, a few
    times), read what a deployment that did not end left, write the JSON of this one, and compare again. A planted link of any kind is `deployment_locked`; nothing it points to is opened, created or
    truncated, and the file itself is left as it was.

    The JSON in the file (PID, host, start, project, `stamp` of the process, token) is INFORMATIVE: written after the lock is taken and emptied before it is let go; a refusal shows it, and a
    NON-EMPTY file found when the lock is taken is what a deployment that did not end left: `leftover`, which `main` reports on stderr and in the report (`previous_run_interrupted`, CA-23: «se informa»).
    Nothing the file says reaches a terminal raw (`printable`). A lock that is held makes `acquire` raise `DeploymentLocked` and run nothing; so does any operating-system error taking it (never a traceback).
    `--break-lock` only matters for a file that says ANOTHER host wrote it (a private directory on a shared disk, whose process cannot be checked here): when the system lets the lock be taken the leftover is
    named a break (`broken`); it never takes a lock the system holds for a live process, of this host or of another that the system can see, and it deletes nothing. On such a disk the lock of the operating
    system may not reach this machine at all: a leftover that names another host is therefore reported as «may still be running», not as dead.
    """

    def __init__(self, directory, project, break_lock=False):
        self.path = Path(directory) / LOCK_FILE
        self.project, self.break_lock = project, break_lock
        self.token = uuid.uuid4().hex
        self.held = False
        self.broken = None  # the owner a `--break-lock` took the lock over from (a file of another host)
        self.leftover = None  # what the file said when the lock was taken: None if it was empty, else the owner it names (`{}` if it names nobody usable)
        self.descriptor = None

    def owner(self):
        """What the file says about its owner, `{}` if it says nothing usable (missing, empty, unreadable, not JSON, not an object)."""
        try:
            value = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def describe(self, owner):
        if not owner:
            return 'whose owner the lock file does not say'
        return f"started by PID {printable(owner.get('pid'))} on {printable(owner.get('host'))} at {printable(owner.get('started_at'))}"

    def leftover_warning(self, owner):
        """What stderr says when the lock was taken and the file was not empty: what is known, no more (fix4, gap 4). A deployment of this host (or an unreadable file) that left its information did not
        end: the system freed its lock. One of another host may still be running: on a shared disk the lock of the operating system may not propagate to this machine."""
        said = self.describe(owner)
        if self.foreign(owner):
            return (f'WARNING: the lock file still held the information of a deployment {said}. The lock was not held on this machine, but that host is not this one: if the private directory is on a shared disk '
                    'the lock of the operating system may not reach this machine, so that deployment may still be running. Make sure it has finished before going on '
                    '(--break-lock only names the take-over; it never takes a lock that is held).')
        return (f'WARNING: a deployment {said} did not end: the lock file still held its information although nobody held the lock (its process died before it could empty the file). '
                'Check the real state of the containers and of the migration before going on.')

    @staticmethod
    def _lock_file(descriptor):
        """Take the operating-system lock without waiting: OSError if somebody holds it (or the system cannot lock this file)."""
        if fcntl is not None:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif msvcrt is not None:
            os.lseek(descriptor, LOCK_OFFSET, os.SEEK_SET)
            try:
                msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            finally:
                os.lseek(descriptor, 0, os.SEEK_SET)
        else:  # pragma: no cover (no platform this script supports)
            raise OSError('this platform has no file locking')

    @staticmethod
    def _unlock_file(descriptor):
        if fcntl is not None:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        elif msvcrt is not None:
            os.lseek(descriptor, LOCK_OFFSET, os.SEEK_SET)
            try:
                msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
            finally:
                os.lseek(descriptor, 0, os.SEEK_SET)

    @staticmethod
    def _is_link(info):
        return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))

    def _open(self):
        """Open or create the lock file WITHOUT following a link (CWE-59): `O_NOFOLLOW` where the system has it, `CreateFileW` with `FILE_FLAG_OPEN_REPARSE_POINT` on Windows (fix4); then the OPEN file
        must be a regular file with one name and no reparse point (fix4, gap 9: `O_NOFOLLOW` does not cover a hard link). A file that is not is closed untouched: nothing is written to it."""
        try:
            info = os.lstat(self.path)
        except FileNotFoundError:
            info = None
        except OSError as exc:
            raise DeploymentLocked(f'the lock file {self.path} cannot be examined: {exc.strerror or exc}') from None
        if info is not None and self._is_link(info):
            raise DeploymentLocked(f'the lock file {self.path} is a symbolic link (or a reparse point): it is never followed; remove it if it is not yours')
        try:
            descriptor = create_without_following(self.path) if os.name == 'nt' else os.open(self.path, os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise DeploymentLocked(f'the lock file {self.path} is a symbolic link: it is never followed; remove it if it is not yours') from None
            raise DeploymentLocked(f'the lock file {self.path} cannot be opened: {exc.strerror or exc}') from None
        try:
            info = os.fstat(descriptor)
        except OSError as exc:
            os.close(descriptor)
            raise DeploymentLocked(f'the lock file {self.path} cannot be examined: {exc.strerror or exc}') from None
        problem = None
        if self._is_link(info):
            problem = 'a symbolic link (or a reparse point): it is never followed; remove it if it is not yours'
        elif not stat.S_ISREG(info.st_mode):
            problem = 'not a regular file: it is never used; remove it if it is not yours'
        elif info.st_nlink != 1:
            problem = f'a hard link (the file has {info.st_nlink} names): a lock on it would truncate the other names, so it is never used; remove it if it is not yours'
        if problem:
            os.close(descriptor)
            raise DeploymentLocked(f'the lock file {self.path} is {problem}')
        return descriptor

    def is_current(self, descriptor):
        """The open file is the file at the path now (not deleted, not replaced, not a link): `fstat` of the descriptor against `lstat` of the path."""
        try:
            info = os.lstat(self.path)
            return not self._is_link(info) and os.path.samestat(os.fstat(descriptor), info)
        except OSError:
            return False

    @staticmethod
    def _read_leftover(descriptor):
        """None if the file is empty (what a deployment that ended leaves), else the owner it names (`{}` if it names nobody usable). Leaves the position at the start."""
        os.lseek(descriptor, 0, os.SEEK_SET)
        raw = os.read(descriptor, 65536)
        os.lseek(descriptor, 0, os.SEEK_SET)
        if not raw.strip():
            return None
        try:
            value = json.loads(raw.decode('utf-8'))
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}

    def acquire(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise DeploymentLocked(f'the directory of the lock ({self.path.parent}) cannot be made: {exc.strerror or exc}') from None
        for _ in range(LOCK_ATTEMPTS):
            descriptor = self._open()
            try:
                self._lock_file(descriptor)
            except OSError as exc:
                owner = self.owner()
                os.close(descriptor)
                raise DeploymentLocked(self.refusal(owner, exc), owner) from None
            if not self.is_current(descriptor):  # somebody deleted or replaced the file between our open and our lock: what we hold is a file nobody sees any more
                self.close(descriptor)
                continue
            try:
                left = self._read_leftover(descriptor)
                os.ftruncate(descriptor, 0)
                os.write(descriptor, json.dumps({'pid': os.getpid(), 'host': socket.gethostname(), 'started_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                                                 'project': self.project, 'token': self.token, 'stamp': process_stamp(os.getpid())}).encode('utf-8'))
            except OSError as exc:  # the lock is ours, but a file that cannot say who holds it would lie to the next one: it is not taken
                self.close(descriptor)
                raise DeploymentLocked(f'the lock file {self.path} cannot be written: {exc.strerror or exc}') from None
            if not self.is_current(descriptor):  # replaced while we wrote: the owner is in a file nobody reads
                self.close(descriptor)
                continue
            self.descriptor, self.held, self.leftover = descriptor, True, left
            if left is not None and self.break_lock and self.foreign(left):
                self.broken = left
            return self
        raise DeploymentLocked(f'the lock file {self.path} kept changing while it was taken; try again')

    def close(self, descriptor):
        try:
            self._unlock_file(descriptor)
        except OSError:
            pass
        finally:
            os.close(descriptor)

    def foreign(self, owner):
        """The file says its owner is on another host (a PID of another machine means nothing here)."""
        return isinstance(owner.get('host'), str) and bool(owner['host']) and owner['host'] != socket.gethostname()

    def refusal(self, owner, error):
        head = f'the project {self.project} is locked by a deployment {self.describe(owner)} (lock file {self.path}); no phase was run.'
        contention = os.name == 'nt' or getattr(error, 'errno', None) in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK)
        if not contention:
            return f'the project {self.project} cannot be locked: the operating system refused the lock on {self.path} ({getattr(error, "strerror", None) or error}); no phase was run.'
        if self.foreign(owner):
            return (head + ' The file says that host is not this one, but the operating system still reports the lock as held, so it is not free to take: --break-lock never deletes a file whose lock is held. '
                    'If that deployment is gone, free the lock where it is held (end its process, or release it on the file system of the shared disk) and try again.')
        if owner and owner.get('host') == socket.gethostname():
            return head + ' That deployment is still running here (the operating system holds the lock until its process ends): wait for it to end. --break-lock does not apply to a process of this host.'
        return head + ' A deployment is holding it (it may be writing its information this moment): try again in a moment; --break-lock does not apply when the owner is not known to be on another host.'

    def release(self):
        """Let the lock go: the information is emptied first (the file is never deleted: that would open a window between two owners), then the system lock is dropped and the file closed."""
        if not self.held:
            return
        self.held = False
        descriptor, self.descriptor = self.descriptor, None
        try:
            os.ftruncate(descriptor, 0)
        except OSError:
            pass
        self.close(descriptor)


def validate_isolation(project, api_port, web_port):
    """The installed project keeps its fixed names and ports; any other project is an isolated rehearsal.

    An isolated project gets its own compose project name, volumes, networks, image tags, ports, private
    directory and secrets, and may not be named like (or inside) the installed project.
    """
    if project == DEFAULT_PROJECT:
        if (api_port, web_port) != (DEFAULT_API_PORT, DEFAULT_WEB_PORT):
            raise DeploymentError('--api-port and --web-port are only for an isolated --project-name')
        return
    if (not re.fullmatch(r'[a-z][a-z0-9]*(-[a-z0-9]+)*', project) or len(project) > 40
            or project.startswith(DEFAULT_PROJECT) or DEFAULT_PROJECT.startswith(project)):
        raise DeploymentError('Isolated --project-name must be lowercase letters, digits and hyphens, and distinct from ' + DEFAULT_PROJECT)
    ports = (api_port, web_port)
    if len(set(ports)) != 2 or any(not 1024 <= port <= 65535 or port in (DEFAULT_API_PORT, DEFAULT_WEB_PORT) for port in ports):
        raise DeploymentError('An isolated rehearsal needs two distinct ports in 1024-65535, not ' + f'{DEFAULT_API_PORT} or {DEFAULT_WEB_PORT}')


def check_backup_timeout(value):
    """`--backup-timeout` in seconds: None is the default; otherwise a whole number between 1 and a day (never 0 or unbounded)."""
    if value is None:
        return BACKUP_TIMEOUT_SECONDS
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= BACKUP_TIMEOUT_MAX_SECONDS:
        raise DeploymentError(f'--backup-timeout must be a whole number of seconds between 1 and {BACKUP_TIMEOUT_MAX_SECONDS}')
    return value


def verify_name_part(project):
    """The project as it appears in the names of the ephemeral verification objects: whole if short, else its start plus a short hash of the whole (names stay unique per project)."""
    if len(project) <= VERIFY_NAME_PROJECT:
        return project
    return project[:VERIFY_NAME_PROJECT - 9] + '-' + hashlib.sha256(project.encode('utf-8')).hexdigest()[:8]


def isolated_image(project, name):
    # Always under `rehearsal-`: it can never equal an installed tag (kairos-*, knowledge-graphs-*).
    return f'rehearsal-{project}-{name}:latest'


def check_isolation_names(project, compose_text):
    """No generated image tag, volume or network may equal anything docker-compose.yml fixes for the installed project."""
    fixed = set(re.findall(r'^\s+image:\s*(\S+)', compose_text, re.M)) | set(re.findall(r'name:\s*(knowledge-graphs_\S+?)[,}\s]', compose_text))
    generated = {isolated_image(project, name) for name in ('postgres', 'api', 'worker', 'web', 'operator', 'mcp')}
    generated |= {project + suffix for suffix in ('_inference', '_webui', '_mcp', '_memory-postgres-data', '_memory-backups')}
    if fixed & generated:
        raise DeploymentError('A generated rehearsal name collides with an installed one; choose another --project-name')


def project_volumes(project):
    return (project + '_memory-postgres-data', project + '_memory-backups')


def embed_stub_services(project):
    """Services of the simulated embedding provider: the `api` image running `memory_platform.tests.llm_spy` on the networks the proxy `ollama` uses.

    `ollama` (the allow-list proxy) forwards to it instead of the Ollama of the host, and `/api/chat` is let through the proxy (`OLLAMA_ALLOW_CHAT=1`, set by
    the deployment) so that a language-model call would reach the stub, be refused with a 500 and be counted instead of being hidden by the proxy's own 403.
    """
    return f"""  {STUB_SERVICE}:
    image: {isolated_image(project, 'api')}
    pull_policy: never
    entrypoint: [python, -m, memory_platform.tests.llm_spy, --serve, '0.0.0.0:{STUB_PORT}', --dimensions, '{STUB_DIMENSIONS}']
    user: '10001:10001'
    read_only: true
    tmpfs: [/tmp]
    cap_drop: [ALL]
    security_opt: [no-new-privileges:true]
    networks: [inference, egress]
    healthcheck:
      test: [CMD, python, -c, "import urllib.request;urllib.request.urlopen('http://127.0.0.1:{STUB_PORT}/api/version',timeout=4)"]
      interval: 5s
      timeout: 6s
      retries: 12
  ollama:
    depends_on:
      {STUB_SERVICE}: {{condition: service_healthy}}
"""


def isolation_override(project, api_port, web_port, embed_stub=False, portal_subnet=REHEARSAL_PORTAL_SUBNET):
    """Compose override that moves a rehearsal away from the installed networks, names and ports."""
    try:
        portal = IPv4Network(portal_subnet)
        if portal.prefixlen != 28:
            raise ValueError('expected /28')
    except ValueError:
        raise DeploymentError('MEMORY_REHEARSAL_PORTAL_SUBNET must be an aligned IPv4 /28') from None
    link, edge = portal.subnets(prefixlen_diff=1)
    link_gateway, web_ip, api_ip = link[1], link[2], link[3]
    edge_gateway = edge[1]
    image = lambda name: isolated_image(project, name)
    stub = embed_stub_services(project) if embed_stub else ''
    return f"""# Generated for the isolated project {project}; it replaces every fixed name of docker-compose.yml.
services:
  memory-postgres: {{image: {image('postgres')}}}
  memory-migrate: {{image: {image('api')}}}
  memory-bootstrap: {{image: {image('api')}}}
  memory-files: {{image: {image('api')}}}
  memory-egress: {{image: {image('api')}}}
  memory-api:
    image: {image('api')}
    ports: !override ['127.0.0.1:{api_port}:8790']
    networks:
      portal-api: {{ipv4_address: {api_ip}}}
    environment:
      MEMORY_TRUSTED_PROXIES: '{web_ip}/32,{edge_gateway}/32'
  memory-worker: {{image: {image('worker')}}}
  memory-mcp: {{image: {image('mcp')}}}
  memory-web:
    image: {image('web')}
    ports: !override ['127.0.0.1:{web_port}:8080']
    networks:
      portal-api: {{ipv4_address: {web_ip}}}
    extra_hosts: !override {{memory-api: {api_ip}}}
  memory-admin: {{image: {image('operator')}}}
  memory-backup: {{image: {image('operator')}}}
  memory-probe: {{image: {image('operator')}}}
{stub}networks:
  inference: {{name: {project}_inference}}
  webui: {{name: {project}_webui}}
  mcp: {{name: {project}_mcp}}
  oidc-egress: {{name: {project}_oidc-egress}}
  portal-api:
    ipam:
      config: !override [{{subnet: {link}, gateway: {link_gateway}}}]
  portal-edge:
    ipam:
      config: !override [{{subnet: {edge}, gateway: {edge_gateway}}}]
volumes:
  memory-postgres-data: {{name: {project}_memory-postgres-data}}
  memory-backups: {{name: {project}_memory-backups}}
"""


def redact_output(value, known_values=()):
    for secret in sorted((v for v in known_values if v), key=len, reverse=True):
        value = value.replace(secret, '[redacted]')
    value = re.sub(r'(?i)(authorization[=: ]+(?:bearer|basic)\s+)\S+', r'\1[redacted]', value)
    value = re.sub(r'(?i)((?:password|api[_-]?key)[=:]\s*)[^\s,;]+', r'\1[redacted]', value)
    value = re.sub(r'(?i)(postgres(?:ql)?://[^:/\s]+:)[^@\s]+@', r'\1[redacted]@', value)
    return value


def read_env(path):
    if not path.is_file():
        return {}
    values = {}
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        key, sep, value = line.partition('=')
        if sep and key.strip() and not key.lstrip().startswith('#'):
            values[key.strip()] = value.strip().strip('\"').strip("'")
    return values


SYNC_NAMES = {'my drive', 'mi unidad', 'shared drives', 'unidades compartidas',
              'icloud drive', 'iclouddrive', 'mobile documents'}
SYNC_PREFIXES = ('onedrive', 'dropbox', 'googledrive', 'google drive')
_is_windows = os.name == 'nt'


def synced_path(path):
    parts = str(path).replace('\\', '/').casefold().split('/')
    return (any(part in SYNC_NAMES or part.startswith(SYNC_PREFIXES) for part in parts)
            or ('library', 'cloudstorage') in zip(parts, parts[1:]))


def sync_locations():
    for name in ('OneDrive', 'OneDriveCommercial', 'OneDriveConsumer'):
        if value := os.environ.get(name):
            yield value
    if _is_windows:
        for name in ('LOCALAPPDATA', 'APPDATA'):
            if not (profile := os.environ.get(name)):
                continue
            try:
                accounts = json.loads((Path(profile) / 'Dropbox' / 'info.json').read_text(encoding='utf-8-sig'))
            except (OSError, ValueError):
                continue
            if isinstance(accounts, dict):
                for account in accounts.values():
                    if isinstance(account, dict) and isinstance(account.get('path'), str) and account['path']:
                        yield account['path']


def ordinary_path(value):
    prefix = value[:8].replace('/', '\\').casefold()
    if prefix == '\\\\?\\unc\\':
        return '\\\\' + value[8:]
    if prefix.startswith('\\\\?\\'):
        return value[4:]
    return value


def local_admin_share(value):
    drive, _ = ntpath.splitdrive(value.replace('/', '\\'))
    if not drive.startswith('\\\\'):
        return False
    host, _, share = drive[2:].partition('\\')
    if not re.fullmatch(r'[A-Za-z]\$', share):
        return False
    host = host.casefold().removesuffix('.')
    # Brackets are URI syntax. Windows UNC uses ipv6-literal.net for IPv6.
    if host.startswith('['):
        return False
    if host.endswith('.ipv6-literal.net'):
        host = host.removesuffix('.ipv6-literal.net').replace('-', ':').replace('s', '%')
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        try:
            return ipaddress.IPv4Address(socket.inet_aton(host)).is_loopback
        except OSError:
            pass
    local = {'localhost', socket.gethostname().casefold(), os.environ.get('COMPUTERNAME', '').casefold()}
    return host in local or host == socket.getfqdn().casefold().removesuffix('.')


def inside_sync_root(path, folder):
    name = str(path).replace('\\', '/').casefold().rstrip('/')
    base = str(folder).replace('\\', '/').casefold().rstrip('/')
    return name == base or name.startswith(base + '/')


def checkout_ancestor(path, checkout):
    for ancestor in (path, *path.parents):
        try:
            if os.path.samefile(ancestor, checkout):
                return True
        except (FileNotFoundError, NotADirectoryError):
            continue
    return False


def validate_secret_dir(value, root):
    """Resolve the directory without creating it or opening any secret."""
    message = 'secrets_dir_unsafe: choose a private directory outside the repository and synchronized folders'
    value = ordinary_path(os.fspath(value))
    if local_admin_share(value):
        raise DeploymentError(message)
    path = root / Path(value).expanduser()
    try:
        lexical = Path(ordinary_path(os.path.abspath(path)))
        checkout = root.resolve()
        if lexical.is_relative_to(root.absolute()) or lexical.is_relative_to(checkout) or synced_path(lexical):
            raise DeploymentError(message)
        resolved = Path(ordinary_path(str(path.resolve())))
        if checkout_ancestor(resolved, checkout) or synced_path(resolved):
            raise DeploymentError(message)
        for location in sync_locations():
            try:
                folder = Path(ordinary_path(location)).expanduser().absolute()
                folders = (folder, folder.resolve())
            except (OSError, RuntimeError, ValueError):
                continue
            if any(inside_sync_root(target, folder) for target in (lexical, resolved) for folder in folders):
                raise DeploymentError(message)
    except (OSError, RuntimeError, ValueError):
        raise DeploymentError('secrets_dir_unsafe: the private directory could not be resolved') from None
    return safe_path(path)


def deployment_secret_dir(args, root, private):
    isolated = (getattr(args, 'project_name', None) or DEFAULT_PROJECT) != DEFAULT_PROJECT
    config = {} if isolated else read_env(root / '.env')
    config.update(read_env(private / 'memory-platform.env'))
    configured = (None if isolated else os.environ.get('MEMORY_SECRETS_DIR')) or config.get('MEMORY_SECRETS_DIR')
    explicit = getattr(args, 'secret_dir', None)
    requested = validate_secret_dir(explicit, root) if explicit else None
    configured = validate_secret_dir(configured, root) if configured else None
    if requested and configured and requested.resolve() != configured.resolve():
        raise DeploymentError('--secret-dir differs from existing configuration; nothing was replaced')
    return requested or configured


def safe_path(path):
    path = path.absolute()
    for part in (path, *path.parents):
        if part.is_symlink() or getattr(part, 'is_junction', lambda: False)():
            raise DeploymentError('A deployment path traverses a symlink or junction')
    return path


def prepare_google_secret(directory, warn=lambda text: print('WARNING: ' + text, file=sys.stderr, flush=True)):
    """Mount an empty file until the operator supplies the Google secret in place. Only a secret that is there needs an owner-only directory: without Google an existing one is just warned about."""
    path = safe_path(directory / 'google_client_secret')
    try:
        try:
            path.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise DeploymentError('Google client secret must be a private regular file')
        value = path.read_text(encoding='utf-8').strip()
        if value and (not value.isascii() or not value.isprintable() or ' ' in value):
            raise DeploymentError('Invalid Google client secret file')
        if os.name != 'nt':
            # Like the DSN, Compose binds this file directly for UID 10001.
            if directory.stat().st_mode & 0o077:
                if value:
                    raise DeploymentError('Google client secret requires an owner-only directory (0700)')
                warn('the secrets directory is open to other users of this host. Google login is not configured, so nothing stops; make it owner-only (chmod 700) before writing google_client_secret')
            path.chmod(0o444)
        return value
    except (OSError, ValueError):
        raise DeploymentError('Cannot prepare Google client secret file') from None


def portal_access_problem(environment, google_secret):
    """Why nobody could sign in to the portal with what Compose gives `memory-api` and the secret file, or None. It names the settings and never says a value."""
    public_url = (environment.get('MEMORY_PUBLIC_URL') or '').strip()
    allowed = [origin.strip() for origin in (environment.get('MEMORY_ALLOWED_ORIGINS') or '').split(',')]
    missing = [name for name, value in (('MEMORY_PUBLIC_URL in .env', public_url),
                                        ('MEMORY_OIDC_GOOGLE_CLIENT_ID in .env', (environment.get('MEMORY_OIDC_GOOGLE_CLIENT_ID') or '').strip()),
                                        ('the client secret in the file google_client_secret of MEMORY_SECRETS_DIR', google_secret)) if not value]
    problems = ['Missing: ' + '; '.join(missing)] if missing else []
    if public_url:
        try:
            address = urlsplit(public_url)
            default = address.port == {'https': 443, 'http': 80}.get(address.scheme)
            origin = f'{address.scheme}://{address.hostname}' + ('' if default or address.port is None else f':{address.port}')
        except ValueError:
            origin = None  # the API does not start with it either
        if origin not in allowed:
            problems.append('MEMORY_PUBLIC_URL is not one of MEMORY_ALLOWED_ORIGINS')
    if not problems:
        return None
    return ('nobody can sign in to the portal with Google yet. ' + '. '.join(problems)
            + '. Agents with API keys are not affected. How to set it up: docs/configuration.md, "Google setup in memory-api"; then deploy again')


def bootstrap_password(path):
    """The password of `secrets/bootstrap_password`, for the releases up to 0.5.0 that this script may still verify (a rollback): the text minus ONE final line break (LF or CR LF) and nothing
    else; a file that is not UTF-8 or that starts with a UTF-8 byte order mark is `password_file_invalid` without a byte of it (`password_from_file` of those releases)."""
    raw = Path(path).read_bytes()
    if raw.startswith(b'\xef\xbb\xbf'):
        raise DeploymentError('password_file_invalid: the file starts with a byte order mark; save it as UTF-8 without BOM')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise DeploymentError('password_file_invalid: the file is not UTF-8 text') from None
    for ending in ('\r\n', '\n'):
        if text.endswith(ending):
            return text[:-len(ending)]
    return text


def decode_json(output):
    # Compose diagnostics belong on stderr; require one complete JSON value.
    try:
        return json.loads(output)
    except (TypeError, ValueError):
        raise DeploymentError('The operator returned an invalid JSON result') from None


def compare_content(before, after):
    if before['sha256'] != after['sha256']:
        raise DeploymentError('Canonical content changed during deployment; reconcile before declaring success')


def native_network_hash(config):
    """Compose's recorded layout for this distribution's simple bridge networks.

    Preserve field presence: omitted driver and explicit bridge have different
    persisted hashes even when Docker's effective driver is the same.
    """
    order = ('name', 'driver', 'ipam', 'internal')
    if set(config) - set(order):
        raise DeploymentError('Advanced network configuration requires an explicit migration plan')
    data = {key: config.get(key, {}) for key in order if key in config or key == 'ipam'}
    encoded = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def check_network(desired, observed):
    expected = native_network_hash(desired)
    actual = (observed.get('Labels') or {}).get('com.docker.compose.config-hash')
    if observed.get('Driver') != desired.get('driver', 'bridge') or bool(observed.get('Internal')) != bool(desired.get('internal')):
        raise DeploymentError('Existing network topology differs; stop before touching services')
    if actual and actual != expected:
        raise DeploymentError('Network '+desired['name']+' definition differs from its recorded configuration; no service was changed')
    return {'name': desired['name'], 'expected_hash': expected, 'recorded_hash': actual}


def portal_networks(effective):
    """Validate the fixed IPv4 bridges and addresses in the resolved Compose model."""
    networks = effective.get('networks', {})
    if not {'portal-api', 'portal-edge'} & networks.keys():
        return {}
    portals = {}
    for key, prefix in (('portal-api', 'MEMORY_PORTAL'), ('portal-edge', 'MEMORY_PORTAL_EDGE')):
        try:
            network = networks[key]
            config, = network['ipam']['config']
            subnet = IPv4Network(config['subnet'])
            docker_name = network['name']
        except (KeyError, TypeError, ValueError):
            raise DeploymentError(f'{key}: {prefix}_SUBNET must be an aligned IPv4 subnet') from None
        fields = [f'{prefix}_GATEWAY']
        if key == 'portal-api':
            fields += ['MEMORY_PORTAL_WEB_IP', 'MEMORY_PORTAL_API_IP']
        try:
            addresses = [IPv4Address(config['gateway'])]
            if key == 'portal-api':
                addresses += [IPv4Address(effective['services'][service]['networks'][key]['ipv4_address'])
                              for service in ('memory-web', 'memory-api')]
            if len(set(addresses)) != len(addresses) or any(
                address not in subnet or address in (subnet.network_address, subnet.broadcast_address)
                for address in addresses
            ):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise DeploymentError(f'{key}: {", ".join(fields)} must be distinct usable IPv4 addresses in {subnet}') from None
        portals[key] = docker_name, subnet
    _, link = portals['portal-api']
    _, edge = portals['portal-edge']
    if link.overlaps(edge):
        raise DeploymentError(f'portal-api {link} overlaps portal-edge {edge}; choose disjoint MEMORY_PORTAL subnets')
    return portals


class Deployment:
    def __init__(self, args, root=ROOT):
        self.args, self.root = args, root
        self.project = getattr(args, 'project_name', None) or DEFAULT_PROJECT
        self.api_port = getattr(args, 'api_port', None) or DEFAULT_API_PORT
        self.web_port = getattr(args, 'web_port', None) or DEFAULT_WEB_PORT
        validate_isolation(self.project, self.api_port, self.web_port)
        self.isolated = self.project != DEFAULT_PROJECT
        self.embed_stub = bool(getattr(args, 'embed_stub', False))
        self.roundtrip = bool(getattr(args, 'roundtrip', False))
        if (self.embed_stub or self.roundtrip) and not self.isolated:
            raise DeploymentError('--embed-stub and --roundtrip are only for an isolated --project-name: the installed project keeps its own embedding provider')
        if self.roundtrip and not self.embed_stub:
            raise DeploymentError('--roundtrip needs --embed-stub: the rehearsal must prove that no language model was asked for')
        self.backup_timeout = check_backup_timeout(getattr(args, 'backup_timeout', None))
        requested = getattr(args, 'verify_backup', None)
        self.verify_backup = self.isolated if requested is None else bool(requested)  # on by default in a rehearsal, opt-in for the installed project
        self.volumes = project_volumes(self.project)
        self.private = safe_path(root / '.private' / ('rehearsal-' + self.project) if self.isolated else root / '.private')
        self.secret_dir = deployment_secret_dir(args, root, self.private)
        if self.isolated:
            # An existing directory must be one of ours: never adopt (or write into) somebody else's .private subdirectory.
            if self.private.is_dir() and any(child.name not in ISOLATED_PRIVATE_FILES for child in self.private.iterdir()):
                raise DeploymentError('.private/rehearsal-' + self.project + ' exists and holds files this rehearsal did not create; choose another --project-name')
            # Nothing MEMORY_*/COMPOSE_*/KAIROS* of the caller's shell reaches Compose: the project's own env file decides.
            clean = {k: v for k, v in os.environ.items() if not k.upper().startswith(('MEMORY_', 'COMPOSE_', 'KAIROS'))}
            self.environment = dict(clean, MEMORY_ALLOWED_ORIGINS=f'http://127.0.0.1:{self.web_port},http://localhost:{self.web_port}')
            if self.embed_stub:
                # Never the Ollama of the host: the proxy of the project points at the stub of the project, and lets chat through so the stub can count it.
                self.environment.update(OLLAMA_UPSTREAM=f'{STUB_SERVICE}:{STUB_PORT}', OLLAMA_ALLOW_CHAT='1')
        else:
            self.environment = None
        self.report = {'status': 'pending', 'phases': [], 'backup': None,
                       'data_removed': False, 'capture_policy_changed': False}
        self.compose = ['docker', 'compose', '-p', self.project, '--project-directory', str(root)]
        self.phase = 'engine'
        self.secret_values = []
        recorded = self.load_status().get('images')  # the tags of the earlier releases outlive a deployment that stops before it tags again: a rollback still finds them
        if recorded:
            self.report['images'] = recorded

    def run(self, command, timeout=120, extra_env=None):
        """Run `command`; `extra_env` adds variables to ITS environment only (a secret that a `-e NAME` of docker takes from there, never from the argument list)."""
        environment = self.environment if not extra_env else dict(os.environ if self.environment is None else self.environment, **extra_env)
        if command[:2] == ['docker', 'compose'] and self.secret_dir:
            environment = dict(os.environ if environment is None else environment, MEMORY_SECRETS_DIR=self.secret_dir.as_posix())
            environment.pop('MEMORY_OIDC_GOOGLE_CLIENT_SECRET', None)
        try:
            result = subprocess.run(command, cwd=self.root, capture_output=True, env=environment,
                                    text=True, encoding='utf-8', errors='replace', timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            raise DeploymentError('Command unavailable or timed out; verify its actual state before retrying') from None
        if result.returncode:
            # Retain the reason without exposing configured secrets. Redact
            # before truncating so the cut cannot expose a secret suffix.
            self.report['command_failure'] = {
                'command': [redact_output(v, self.secret_values) for v in command],
                'exit_code': result.returncode,
                'details': redact_output(result.stdout+'\n'+result.stderr, self.secret_values)[-8000:]}
            raise DeploymentError(f'Command failed during {self.phase}.')
        return result.stdout.strip()

    def refresh_operator_services(self):
        """The services that share the `operator` image and are opt-in (profiles `probe` and `backup`) are not named by the `up` of a deployment or of a rollback: one that is running would go on
        with the image of the other release. Each one that is running is recreated, without waiting for its healthcheck (`memory-probe` has a start period of 120 s); one that is not running is not
        started. `memory-backup` is recreated even in the middle of a copy: its SIGTERM (`stop_grace_period` 60 s) removes the partial copy and the next cycle makes it again, so nothing half
        written is ever kept. A failure of the listing is not a failure of the deployment (these services are not part of what it verifies), a failure of the recreation is."""
        profiles = [flag for service in OPERATOR_SERVICES for flag in ('--profile', service[1])]
        try:
            running = self.run(self.compose + profiles + ['ps', '--status', 'running', '--services']).split()
        except DeploymentError:
            self.report.pop('command_failure', None)  # the listing is a question, not a step
            return
        for service, profile, key in OPERATOR_SERVICES:
            if service not in running:
                continue
            files, reason = self.recorded_compose_files(service)
            if reason:
                self.skip_recreation(service, profile, key, files, reason)
                continue
            self.run(self.compose_with(files) + ['--profile', profile, 'up', '-d', '--no-deps', '--force-recreate', service])
            self.report[key] = True

    def compose_with(self, files):
        """`self.compose` with exactly `files` as its `-f` list (in that order) in the place of the first one."""
        command, placed, skip = [], False, False
        for part in self.compose:
            if skip:
                skip = False
            elif part == '-f':
                skip = True
                if not placed:
                    command.extend(piece for file in files for piece in ('-f', file))
                    placed = True
            else:
                command.append(part)
        return command if placed else command + [piece for file in files for piece in ('-f', file)]

    def recorded_compose_files(self, service):
        """The Compose files the container of `service` was created with (label `com.docker.compose.project.config_files` of its container, asked of the project only and leaving out the one-off
        containers of `compose run`), as `(files, '')` when every one is ours: `docker-compose.yml`, `docker-compose.backup-rclone.yml` (the egress network of an `rclone:` destination) and, in a
        rehearsal, the override this deployment wrote, which is then mandatory: without it the container is not the rehearsal's and recreating it would use the installation image and volumes. Anything
        else gives `(names, reason)` with the names of the label exactly as it lists them (all of them, ours and not, in order), or `(None, reason)` when there is no reliable label (empty, unreadable,
        or more than one different one): recreating with the files of `self.compose` would silently drop what the container was created with."""
        allowed = [self.root / 'docker-compose.yml', self.root / 'docker-compose.backup-rclone.yml'] + ([self.private / 'compose.override.yml'] if self.isolated else [])
        known = {os.path.normcase(str(path.resolve())): str(path) for path in allowed}
        try:
            label = self.run(['docker', 'ps', '-a', '--filter', 'label=com.docker.compose.project=' + self.project, '--filter', 'label=com.docker.compose.oneoff=False',
                              '--filter', 'label=com.docker.compose.service=' + service, '--format', '{{.Label "com.docker.compose.project.config_files"}}'])
        except DeploymentError:
            self.report.pop('command_failure', None)  # a question, not a step
            return None, 'the Compose files of its container could not be read'
        lines = list(dict.fromkeys(line.strip() for line in label.split('\n') if line.strip()))  # stopped containers of the service repeat the same label
        if len(lines) != 1:
            return None, 'its container has no label with the Compose files it was created with' if not lines else 'more than one container answers for it'
        names = [name.strip() for name in lines[0].split(',') if name.strip()]
        files, foreign = [], []
        for name in names:
            found = known.get(os.path.normcase(str(Path(name).resolve())))
            (files if found else foreign).append(found or name)
        if foreign or not files:
            return names, 'its container was created with Compose files that are not ours (' + ', '.join(printable(name, 500) for name in foreign) + ')'
        if self.isolated and str(self.private / 'compose.override.yml') not in files:
            # the manual command adds the rehearsal override: following it must never recreate a rehearsal service with the installation image and volumes
            return names + [str(self.private / 'compose.override.yml')], ('its container was created without the rehearsal override; recreating it would use the installation image and volumes '
                                                                           '(the command below adds the rehearsal override)')
        return files, ''

    def skip_recreation(self, service, profile, key, names, reason):
        """A service that is not recreated is not a failed deployment: the report says so (`<name>_recreate_skipped`) and the console gives the command to run by hand, with the whole `-f` list of its
        label as it names it (`names`); with no reliable label (`None`) it says that it could not be known and leaves the marker `-f <files it was created with>`, never a list made up here."""
        known = names is not None
        manual = shlex.join(self.compose_with([printable(name, 4000) for name in names] if known else ['<files it was created with>']) + ['--profile', profile, 'up', '-d', '--no-deps', '--force-recreate', service])
        self.report[key.replace('_recreated', '_recreate_skipped')] = reason
        advice = ('recreate it by hand with the Compose files it was created with' if known else
                  'it could not be known with which Compose files it was created (replace the marker with its `-f` list; an `rclone:` destination includes docker-compose.backup-rclone.yml); '
                  'the command, with the Compose files it was created with')
        print(f'Kairos: {service} was NOT recreated: {reason}. It keeps running the previous image; {advice}: {manual}', file=sys.stderr, flush=True)

    def step(self, name):
        self.phase = name
        self.report['phases'].append(name)
        print(f'Kairos: {name}', flush=True)

    def operator(self, *args, timeout=120, name=None, image=None):
        """One `memory-admin` command. A command with a `name` runs in a container of that name, which is stopped and removed if the command fails, times out or is interrupted (Ctrl-C, SIGTERM): the client
        that `subprocess` kills is not the container, and a dump or a migration that kept running would leave a copy half written or a second one next to a retry (the SIGTERM of `docker stop` makes
        the dump clean up and rolls the migration back). Every `compose run` of a deployment is named (fix4, gap 3)."""
        with contextlib.ExitStack() as stack:
            compose = self.compose
            if image is not None:
                directory = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='kairos-rollback-')))
                override = directory / 'operator-image.json'
                override.write_text(json.dumps({'services': {'memory-admin': {'image': image, 'pull_policy': 'never'}}}), encoding='utf-8')
                compose = compose + ['-f', str(override)]
            command = compose + ['run', '--rm', '--no-deps', '-T'] + (['--name', name] if name else []) + ['memory-admin', *args]
            return decode_json(self.run_reaping(command, name, timeout))

    def container_name(self, what):
        return f'kairos-deploy-{what}-{uuid.uuid4().hex[:10]}'

    def run_reaping(self, command, name, timeout=120, **options):
        """`run(command)`; if it raises anything (an interruption included) the container `name` it started is reaped."""
        try:
            return self.run(command, timeout=timeout, **options)
        except BaseException:
            if name:
                self.reap(name)
            raise

    def reap(self, name):
        """Stop (SIGTERM first, so the command removes what it had half written) and remove the container `name`; nothing here may hide the error that is propagating, and a signal during it is held off.
        A container that docker could not be asked to remove is recorded (`unreaped_containers`) and warned about: it may still be running (fix4, gap 3)."""
        while True:  # fix5, gap 3: a signal in the instants before the signals are held off (or after) does not cancel the reap: it is repeated (stop and remove are idempotent)
            try:
                self.reap_once(name)
                return
            except (KeyboardInterrupt, Interrupted):
                continue

    def reap_once(self, name):
        cleared = False
        with ignoring_signals():
            for command, wait in ((['docker', 'stop', '--time', '20', name], 60), (['docker', 'rm', '--force', '--volumes', name], 60)):
                try:
                    done = subprocess.run(command, capture_output=True, env=self.environment, timeout=wait)
                except Exception:
                    continue
                if command[1] == 'rm':
                    said = getattr(done, 'stderr', b'')
                    said = said.decode('utf-8', 'replace') if isinstance(said, bytes) else said if isinstance(said, str) else ''
                    cleared = done.returncode == 0 or 'no such' in said.lower()  # removing what is not there is not a failure
        if cleared:
            if name not in self.report.setdefault('reaped_containers', []):
                self.report['reaped_containers'].append(name)
        elif name not in self.report.get('unreaped_containers', []):
            self.report.setdefault('unreaped_containers', []).append(name)
            self.warn(f'the container {name} could not be stopped and removed (docker did not answer): it may still be running. Check docker ps, and wait for it to end or remove it '
                      f'(docker rm --force {name}) before retrying.')

    def image(self, name):
        """The image of a service of this project: the rehearsal's own tag, or the one docker-compose.yml fixes for the installed project."""
        return isolated_image(self.project, name) if self.isolated else f'kairos-{name}:latest'

    def image_repo(self, name):
        """The repository of that image without its tag: the tags `<version>-<mark>` live under it. An isolated project is always under `rehearsal-<project>-`, so it can never equal an installed name."""
        return self.image(name).rsplit(':', 1)[0]

    def probe(self, command, timeout=60):
        """The output of a read-only command, or None if it failed; a failure never becomes `command_failure` of the report nor replaces the error being raised."""
        kept = self.report.get('command_failure')
        try:
            return self.run(command, timeout=timeout) or None
        except DeploymentError:
            return None
        finally:
            if kept is None:
                self.report.pop('command_failure', None)
            else:
                self.report['command_failure'] = kept

    def load_status(self):
        try:
            value = json.loads(safe_path(self.private / 'deployment-status.json').read_text(encoding='utf-8'))
        except (OSError, ValueError, DeploymentError):
            return {}
        return value if isinstance(value, dict) else {}

    def tags_of(self, name):
        """The tags `<version>-<mark>` of this image, newest mark first."""
        listed = self.probe(['docker', 'image', 'ls', self.image_repo(name), '--format', '{{.Tag}}']) or ''
        found = [(match.group(1), tag) for tag in listed.split() for match in [TAG_MARK.fullmatch(tag)] if match]
        return [tag for _, tag in sorted(found, reverse=True)]

    def warn(self, text):
        """A warning of the deployment: in the report (`warnings`) and on stderr."""
        self.report.setdefault('warnings', []).append(text)
        print('WARNING: ' + text, file=sys.stderr, flush=True)

    def image_to_tag(self, name, status, good_ids):
        """The id of the image to tag for `name`, or None: THE IMAGES OF THE LAST DEPLOYMENT THAT ENDED WELL (fix2, review of phase 10), never what is running or in `:latest` by now (a deployment
        that failed has already replaced both). With a record (`images.good`, written when a deployment ends `complete` or `rolled_back`) that is its id, if the image still exists. Without
        one (an installation made before the record existed, or a first deployment) the images in use are the good ones only if the last status says so (none, `complete`, `rolled_back`):
        a service is then what its CONTAINER runs (`previous_images`, read in `apply` before anything changes; one without a container is not tagged), `operator` (no container: `memory-admin`
        runs one command and goes) its `:latest`. After a failed status without a record nothing can be judged: None."""
        if good_ids:
            image_id = good_ids.get(name)
            if isinstance(image_id, str) and IMAGE_ID.fullmatch(image_id):
                return self.probe(['docker', 'image', 'inspect', '--format', '{{.Id}}', image_id])
            if name in good_ids:  # data on disk: anything that is not `sha256:` and 64 lowercase hexadecimal digits never reaches docker (fix3, gap 6)
                self.warn(f'images.good.ids.{name} of deployment-status.json is not an image id (sha256:<64 hexadecimal digits>): {str(image_id)[:60]!r}; that record is ignored and the image is not tagged')
            return None
        if status not in (None, 'complete', 'rolled_back'):
            return None
        service = ROLLBACK_SERVICES.get(name)
        if service:
            served = (self.report.get('previous_images') or {}).get(service)
            return served if isinstance(served, str) and IMAGE_ID.fullmatch(served) else None
        return self.probe(['docker', 'image', 'inspect', '--format', '{{.Id}}', self.image(name)])

    def tag_previous_images(self):
        """T-62 (CA-24, O-06): before the build replaces `:latest`, the images of the LAST GOOD RELEASE are tagged `<repository>:<version>-<mark>` so that `--rollback` has something to go back to.

        The only source of truth is `images.good` of the report (ids and versions of the last deployment that ended `complete` or `rolled_back`), see `image_to_tag`; a deployment that fails
        never promotes it and a retry of one finds the tag already made (an image that already has a tag, whichever its age, is not tagged again: retries do not use up the kept tags).
        The TAGS_KEPT newest marks stay per image, plus the tag that is `previous` (never pruned: it is the target of the rollback); the others are removed (only the tag: an image a container uses
        is never deleted). The version in a new tag is the one recorded for that image if `<version>-<mark>` is a tag Docker accepts, else the one of the code that tags it (the mark is the reliable
        order). Without a record and after a failed status nothing can be judged: nothing is tagged and the tags already recorded stay the target. The report records `previous`, `kept`, `good`
        (what was tagged: the same release, by id) and, after the build, `current` (the image ids now in `:latest`) and `current_versions`; `current` is promoted to `good` only when the deployment
        ends well.
        """
        version, mark = release_version(self.root), datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        status = self.load_status().get('status')
        recorded = self.report.get('images') if isinstance(self.report.get('images'), dict) else {}
        good = recorded.get('good') if isinstance(recorded.get('good'), dict) else {}
        good_ids, good_versions = (good.get(key) if isinstance(good.get(key), dict) else {} for key in ('ids', 'versions'))
        built_ids, built_versions = (recorded.get(key) if isinstance(recorded.get(key), dict) else {} for key in ('current', 'current_versions'))
        ids = {name: self.image_to_tag(name, status, good_ids) for name in IMAGE_NAMES} if good_ids or status in (None, 'complete', 'rolled_back') else {}
        if not ids or (not good_ids and any(not ids[name] for name in ROLLBACK_SERVICES)):  # fix5, gap 1: no judgment, or a release derived from the containers that lacks a service: nothing is tagged, the tags already recorded stay
            carried, held = (recorded.get(key) if isinstance(recorded.get(key), dict) else {} for key in ('previous', 'kept'))
            self.report['images'] = {'version': version, 'mark': mark, 'previous': dict(carried), 'kept': dict(held), 'current': {}, 'current_versions': {}}
            return
        previous, kept, promoted = {}, {}, {'ids': {}, 'versions': {}}
        for name in IMAGE_NAMES:
            image_id = ids[name]
            if not image_id:
                continue  # a first deployment, an installation that predates this image, or an image that is gone: nothing to go back to for it
            repository = self.image_repo(name)
            existing = next((tag for tag in self.tags_of(name) if self.probe(['docker', 'image', 'inspect', '--format', '{{.Id}}', f'{repository}:{tag}']) == image_id), None)
            if existing:
                previous[name], used = f'{repository}:{existing}', existing.rsplit('-', 1)[0]
            else:
                traced = good_versions.get(name) if good_ids else (built_versions.get(name) if built_ids.get(name) == image_id else None)
                used = tag_version(traced, version, mark)
                previous[name] = f'{repository}:{used}-{mark}'
                self.run(['docker', 'tag', image_id, previous[name]])
            promoted['ids'][name], promoted['versions'][name] = image_id, used
            kept[name] = []
            for number, tag in enumerate(self.tags_of(name)):
                if number < TAGS_KEPT or f'{repository}:{tag}' == previous[name]:
                    kept[name].append(f'{repository}:{tag}')
                else:
                    self.quietly(['docker', 'image', 'rm', f'{repository}:{tag}'])
        self.report['images'] = {'version': version, 'mark': mark, 'previous': previous, 'kept': kept, 'current': {}, 'current_versions': {}, **({'good': promoted} if promoted['ids'] else {})}

    def record_running_release(self):
        """Fix4 (review of phase 10, attempt 4, gap 1): at the START of a deployment (after the lock and the read-only engine and portal preflight checks, before `configuration`) a project with no `images.good` and a last state
        that can be trusted (no report, or an old `complete` / `rolled_back`: the real state of an installation made before the record) has the release that RUNS recorded as good, by id, and saved
        at once as `in_progress`: the images of its containers (and `:latest` of `operator`, same rule as `image_to_tag`). Any interruption or failure after this, whenever it comes, leaves a record
        that `--rollback` and the next tagging can use. If the last state cannot be trusted (`failed`, `interrupted`, `in_progress`) and there is no record nothing is invented: a warning says so and
        `--rollback` says why it cannot go back. A project that runs nothing (first installation) records nothing."""
        recorded = self.report.get('images') if isinstance(self.report.get('images'), dict) else {}
        good = recorded.get('good') if isinstance(recorded.get('good'), dict) else {}
        if good.get('ids') and isinstance(good.get('ids'), dict):  # a record exists (whatever an entry of it says: `image_to_tag` ignores the invalid ones with a warning)
            return
        status = self.load_status().get('status')
        served = self.served_images(SERVICES)
        self.report['previous_images'] = served
        if status not in (None, 'complete', 'rolled_back'):
            if served:
                self.warn(f'there is no record of a release that ended well (images.good) and the last deployment ended {printable(status)}: nothing says which images were good, so none is recorded and --rollback '
                          'cannot go back until a deployment ends well')
            return
        if not served:  # a project that runs nothing (first installation, or every container gone) records nothing: `:latest` of `operator` alone is no release
            return
        if any(service not in served for service in ROLLBACK_SERVICES.values()):  # fix5, gap 1: a release that lacks a service is not a release: recording what is left would be a good that is not complete
            self.warn('the container of ' + ', '.join(service for service in ROLLBACK_SERVICES.values() if service not in served) + ' does not exist, so the release that runs is incomplete: none is recorded as good '
                      'and --rollback cannot go back until a deployment ends well')
            return
        ids, versions = {}, {}
        built_ids, built_versions = (recorded.get(key) if isinstance(recorded.get(key), dict) else {} for key in ('current', 'current_versions'))
        for name in IMAGE_NAMES:
            image_id = self.image_to_tag(name, status, None)
            if image_id:
                ids[name] = image_id
                if built_ids.get(name) == image_id and isinstance(built_versions.get(name), str):
                    versions[name] = built_versions[name]
        if not ids:
            return
        self.report['images'] = {**recorded, 'good': {'ids': ids, 'versions': versions}}
        self.report['status'] = 'in_progress'  # durable before any phase: a stop from here on keeps the record, and `in_progress` is never taken as good
        self.save_report()

    def served_images(self, services):
        """The image id each container of `services` runs (`service -> id`); a service without a container is not in it."""
        served = {}
        for service in services:
            ids = self.run(['docker', 'ps', '-a', '--filter', 'label=com.docker.compose.project=' + self.project,
                            '--filter', 'label=com.docker.compose.service=' + service, '--format', '{{.ID}}']).splitlines()
            if len(ids) > 1:
                raise DeploymentError('Multiple containers own the same service; resolve ownership before deployment')
            if ids:
                served[service] = self.run(['docker', 'inspect', '--format', '{{.Image}}', ids[0]])
        return served

    def promote_images(self, current, versions):
        """A deployment (or a rollback) ended well: the images that are in `:latest` now are the last good release, the only target of the next rollback and the next tagging."""
        images = self.report.setdefault('images', {'previous': {}})
        images['current'], images['current_versions'] = dict(current), dict(versions)
        images['good'] = {'ids': dict(current), 'versions': dict(versions)}

    def record_current_images(self):
        images = self.report.setdefault('images', {'previous': {}})
        current, versions = images.setdefault('current', {}), images.setdefault('current_versions', {})
        for name in IMAGE_NAMES:
            image_id = self.probe(['docker', 'image', 'inspect', '--format', '{{.Id}}', self.image(name)])
            if image_id:
                current[name], versions[name] = image_id, release_version(self.root)

    def quietly(self, command, timeout=60):
        """Run a clean-up or probe command: True if it succeeded (or what it removes was not there), False if not; a failure never becomes `command_failure` of the report nor replaces the error being raised."""
        kept = self.report.get('command_failure')
        try:
            self.run(command, timeout=timeout)
            return True
        except DeploymentError:
            details = (self.report.get('command_failure') or {}).get('details', '').lower()
            return 'no such' in details or 'not found' in details  # removing what is not there is not a failure
        finally:
            if kept is None:
                self.report.pop('command_failure', None)
            else:
                self.report['command_failure'] = kept

    def verify_backup_phase(self, copy):
        """CA-05 (O-02): the copy just made is checked and, if it is not encrypted, restored into an EPHEMERAL PostgreSQL before `migrate`.

        The sha256 against the manifest first (`verify-backup`). Then, on a network of its own (internal: no route out, no published port), a container of the project's postgres image
        with a database `memory_restore_<mark>`, where a throw-away operator container restores the copy (read-only mount of the project's backups volume) and compares the tables
        with the manifest (`restore-check --from-manifest`: the live database is not read, let alone written). Whatever was created is removed, and the report keeps the result and
        the duration. An encrypted copy is verified without decrypting (its key is never on this host) and reported as `integrity_only`.
        Nothing here uses the project's own database. Names and labels carry the project and the mark (`kairos-verify-<project>-<mark>`).

        The ephemeral PostgreSQL holds the restored data in the clear, so it gets a password drawn for this run (given to docker through the environment, never in an argument or
        in the report), no capability, no privilege escalation and the unprivileged `postgres` user; its only door is the internal network.
        """
        started = time.monotonic()
        mark = uuid.uuid4().hex[:12]
        result = self.report['verify_backup'] = {'status': 'running', 'backup': copy.get('path')}
        tag = f'{verify_name_part(self.project)}-{mark}'  # the labels carry the whole project; only the names (a hostname among them) are shortened
        net, database_container, restore_container = f'kairos-verify-{tag}', f'kairos-verify-pg-{tag}', f'kairos-verify-op-{tag}'
        database = 'memory_restore_' + mark
        labels = ['--label', f'{VERIFY_LABEL}={mark}', '--label', f'{VERIFY_PROJECT_LABEL}={self.project}']
        password = secrets.token_urlsafe(24)
        self.secret_values.append(password)
        secret_env = {'POSTGRES_PASSWORD': password, 'PGPASSWORD': password, 'TARGET_PASSWORD': password}
        created = []  # (name, remover) of everything this phase created, in order: only that is removed and only that can be reported as left over
        try:
            integrity = self.long_operator('verify-backup', '--backup', copy['path'])
            if integrity.get('status') != 'verified':
                raise DeploymentError('The copy was not verified against its manifest')
            if integrity.get('encrypted'):
                result.update(status='integrity_only', restore='skipped', reason='encrypted copy: it is verified without decrypting; its private key is never on this host')
                return
            result['database'] = database
            self.run(['docker', 'network', 'create', '--internal', *labels, net])
            created.append((net, ['docker', 'network', 'rm', net]))
            created.append((database_container, ['docker', 'rm', '--force', '--volumes', database_container]))  # registered first: a start that failed half way may have made it
            self.run(['docker', 'run', '--detach', '--name', database_container, '--network', net, *labels, '--init', '--user', 'postgres', '--cap-drop', 'ALL',
                      '--security-opt', 'no-new-privileges:true', '-e', 'POSTGRES_PASSWORD', self.image('postgres'), '-c', f'maintenance_work_mem={VERIFY_MAINTENANCE_WORK_MEM}'],
                     timeout=120, extra_env=secret_env)
            deadline = time.monotonic() + VERIFY_WAIT_SECONDS
            while not self.quietly(['docker', 'exec', database_container, 'pg_isready', '-h', '127.0.0.1', '-U', 'postgres'], timeout=15):
                if time.monotonic() > deadline:
                    raise DeploymentError(f'The ephemeral PostgreSQL did not accept connections in {VERIFY_WAIT_SECONDS} s')
                time.sleep(2)
            self.run(['docker', 'exec', '-e', 'PGPASSWORD', database_container, 'psql', '-h', '127.0.0.1', '-U', 'postgres', '-v', 'ON_ERROR_STOP=1', '-c', f'CREATE DATABASE {database}'],
                     extra_env=secret_env)
            created.append((restore_container, ['docker', 'rm', '--force', '--volumes', restore_container]))
            command = ['docker', 'run', '--rm', '--name', restore_container, '--network', net, *labels, '--init', '--entrypoint', 'sh', '-v', f'{self.volumes[1]}:/backups:ro',
                       '-e', 'MEMORY_DSN=postgresql://unused@127.0.0.1:1/unused', '-e', f'TARGET_HOST={database_container}', '-e', f'TARGET_DATABASE={database}', '-e', 'TARGET_PASSWORD',
                       '-e', 'BACKUP=' + copy['path'], self.image('operator'), '-c',
                       'printf "postgresql://postgres:%s@%s:5432/%s" "$TARGET_PASSWORD" "$TARGET_HOST" "$TARGET_DATABASE" > /tmp/target.dsn '
                       '&& exec python -m memory_platform.admin restore-check --backup "$BACKUP" --target-dsn-file /tmp/target.dsn --from-manifest']
            restored = decode_json(self.run(command, timeout=self.backup_timeout, extra_env=secret_env))
            if restored.get('status') != 'restored_and_content_verified':
                raise DeploymentError('The copy did not restore to the content its manifest records')
            result.update(status='verified', tables=len(restored.get('tables', {})))
        except BaseException:
            result['status'] = 'failed'
            raise
        finally:
            result['duration_seconds'] = round(time.monotonic() - started, 2)
            if created:
                gone = [(name, self.quietly(command)) for name, command in reversed(created)]  # the container that uses the network goes before the network
                result['cleanup'] = 'complete' if all(ok for name, ok in gone) else 'incomplete: remove ' + ', '.join(name for name, ok in gone if not ok) + ' by hand'
                if not all(ok for name, ok in gone):
                    print('WARNING: ' + result['cleanup'], file=sys.stderr)
            elif result.get('database'):
                result['cleanup'] = 'complete'  # nothing had been created yet, so nothing is left

    def long_operator(self, verb, *args, image=None):
        """A command that reads or dumps the whole database: the `--backup-timeout`, in a container that is reaped on failure."""
        return self.operator(verb, *args, timeout=self.backup_timeout, name=self.container_name(verb), image=image)

    def spy_report(self):
        report = decode_json(self.run(self.compose + ['exec', '-T', STUB_SERVICE, 'python', '-c', SPY_QUERY]))
        if set(report) != {'chat_calls', 'embed_calls', 'requests'}:
            raise DeploymentError('The embedding stub returned an unexpected report')
        return report

    def check_no_language_model(self):
        """The oracle of CA-18 over the running stack: whatever the services did, the stub saw no `/api/chat` or `/api/generate` call."""
        report = self.spy_report()
        if report['chat_calls']:
            raise DeploymentError(f"The server asked a language model {report['chat_calls']} time(s); there must be none")
        print(f"PASS no language model: chat calls {report['chat_calls']}; embed calls {report['embed_calls']}", flush=True)
        return report

    def enter_isolated(self, portal):
        """Sign the administrator of an isolated stack in: with the password in a release that has one (a rollback), else with `rehearsal_session`."""
        password = safe_path(self.secret_dir / 'bootstrap_password')
        if password.is_file() and portal.login(bootstrap_password(password)):
            return
        session = rehearsal_session(self.run, self.compose)['session']
        self.secret_values.append(session)
        portal.enter(session)

    def run_roundtrip(self):
        """CLI -> memory-web (`/mcp/`) -> kairos-mcp -> `/v1` -> PostgreSQL, then the worker and the stub: write one observation and find it by search (T-72, CA-31)."""
        origin = f'http://127.0.0.1:{self.web_port}'
        before = self.spy_report()
        with tempfile.TemporaryDirectory(prefix='roundtrip-', dir=self.secret_dir) as directory:
            result = roundtrip(origin, self.enter_isolated, Path(directory), self.root, warnings=self.report.setdefault('warnings', []))
        after = self.spy_report()
        if after['chat_calls']:
            raise DeploymentError(f"The server asked a language model {after['chat_calls']} time(s) during the round trip; there must be none")
        if after['embed_calls'] <= before['embed_calls']:
            raise DeploymentError('The worker never asked the simulated provider for the vector of the observation')
        result.update(chat_calls=after['chat_calls'], embed_calls=after['embed_calls'])
        print('PASS roundtrip: ' + json.dumps(result, sort_keys=True), flush=True)
        return result

    def save_report(self):
        self.private.mkdir(parents=True, exist_ok=True)
        destination = safe_path(self.private / 'deployment-status.json')
        temporary = safe_path(self.private / 'deployment-status.tmp')
        payload = (json.dumps(self.report, indent=2) + '\n').encode('utf-8')
        with open(temporary, 'wb') as handle:  # written whole and flushed to disk BEFORE it replaces the old report: a kill leaves the old one or the new one, never half of one
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(destination)
        if os.name != 'nt':  # the rename itself is made durable too
            try:
                descriptor = os.open(self.private, os.O_RDONLY)
                try:
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
            except OSError:
                pass

    def compose_env_files(self, *, allow_missing_rehearsal=False):
        private_env = self.private / 'memory-platform.env'
        if self.isolated and not allow_missing_rehearsal and not private_env.is_file():
            raise DeploymentError('The rehearsal needs its own ' + str(private_env) + ' (scripts/memory-admin.py prepare --env-output); the installed .env is never used')
        paths = [private_env]
        if not self.isolated:
            paths.insert(0, self.root / '.env')
        return [path for path in paths if path.is_file()]

    def rehearsal_override(self):
        check_isolation_names(self.project, (self.root / 'docker-compose.yml').read_text(encoding='utf-8'))
        subnet = read_env(self.private / 'memory-platform.env').get('MEMORY_REHEARSAL_PORTAL_SUBNET', REHEARSAL_PORTAL_SUBNET)
        return isolation_override(self.project, self.api_port, self.web_port, self.embed_stub, subnet)

    def preflight_portal_networks(self):
        """Resolve the actual Compose settings before writing configuration or starting any phase that mutates deployment state."""
        env_files = self.compose_env_files(allow_missing_rehearsal=self.args.fresh)
        with contextlib.ExitStack() as stack:
            compose_files = [self.root / 'docker-compose.yml']
            if self.isolated:
                directory = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='kairos-portal-')))
                if not env_files:
                    # A fresh rehearsal creates its own configuration in prepare; keep Compose off the installed .env until then.
                    empty_env = directory / 'empty.env'
                    empty_env.touch()
                    env_files.append(empty_env)
            self.run(['docker', 'compose', 'version', '--short'])
            self.phase = 'network preflight'
            if self.isolated:
                override = directory / 'compose.override.yml'
                override.write_text(self.rehearsal_override(), encoding='utf-8')
                compose_files.append(override)
            command = self.compose[:]
            for path in env_files:
                command.extend(['--env-file', str(path)])
            for path in compose_files:
                command.extend(['-f', str(path)])
            try:
                effective = decode_json(self.run(command + ['--profile', 'memory', '--profile', 'memory-admin',
                                                            'config', '--format', 'json']))
            except DeploymentError:
                # This read happens before loading the private values used to redact Compose diagnostics.
                self.report.pop('command_failure', None)
                raise DeploymentError('Compose could not resolve the portal networks; check MEMORY_PORTAL_* and Compose configuration') from None
        portals = portal_networks(effective)
        if not portals:
            return
        inventory = self.run(['docker', 'network', 'ls', '--no-trunc', '--format', '{{json .}}'])
        try:
            existing = [decode_json(line) for line in inventory.splitlines()]
            names = {network['Name'] for network in existing}
            missing = {key: subnet for key, (name, subnet) in portals.items() if name not in names}
            if not missing or not existing:
                return
            observed = decode_json(self.run(['docker', 'network', 'inspect', *(network['ID'] for network in existing)]))
            for network in observed:
                for config in (network.get('IPAM') or {}).get('Config') or ():
                    if not config.get('Subnet'):
                        continue
                    occupied = ip_network(config['Subnet'])
                    for key, subnet in missing.items():
                        if subnet.overlaps(occupied):
                            raise DeploymentError(f'{key} {subnet} overlaps Docker network {printable(network["Name"])} '
                                                  f'({occupied}); choose a free MEMORY_PORTAL subnet')
        except (KeyError, TypeError, ValueError):
            raise DeploymentError('Could not read the Docker network inventory for portal subnet preflight') from None

    def prepare(self):
        """The `configuration` phase, shared by `apply` and `rollback`: the project's own configuration, secrets and compose files, and what Compose resolves from them."""
        self.secret_dir = deployment_secret_dir(self.args, self.root, self.private)
        self.step('configuration')
        if not self.secret_dir:
            raise DeploymentError('Configure MEMORY_SECRETS_DIR or --secret-dir before deployment')
        if self.args.fresh:
            self.run([sys.executable, str(self.root / 'scripts/memory-admin.py'), 'prepare',
                      '--secret-dir', str(self.secret_dir),
                      '--env-output', str(self.private / 'memory-platform.env')])
        old_password = safe_path(self.secret_dir / 'bootstrap_password')
        if old_password.is_file():  # of a release with passwords: nothing asks for it, but it is still a secret
            self.secret_values.append(old_password.read_text(encoding='utf-8', errors='replace').strip())
        for name in ('postgres_password', 'dsn'):
            path = safe_path(self.secret_dir / name)
            if not path.is_file() or not path.read_text(encoding='utf-8').strip():
                raise DeploymentError('Existing private configuration is incomplete; nothing was replaced')
            self.secret_values.append(path.read_text(encoding='utf-8').strip())
        google_secret = prepare_google_secret(self.secret_dir, self.warn)
        if google_secret:
            self.secret_values.append(google_secret)
        for path in self.compose_env_files():
            self.compose.extend(['--env-file', str(path)])
        self.compose.extend(['-f', str(self.root / 'docker-compose.yml')])
        if self.isolated:
            self.private.mkdir(parents=True, exist_ok=True)
            override = safe_path(self.private / 'compose.override.yml')
            override.write_text(self.rehearsal_override(), encoding='utf-8')
            self.compose.extend(['-f', str(override)])
        self.compose.extend(['--profile', 'memory', '--profile', 'memory-admin'])
        self.run(self.compose + ['config', '--quiet'])
        effective = decode_json(self.run(self.compose + ['config', '--format', 'json']))
        if Path(effective['secrets']['memory_postgres']['file']).resolve() != (self.secret_dir / 'postgres_password').resolve():
            raise DeploymentError('Compose resolves a different secret directory')
        if {value.get('name') for value in effective['volumes'].values()} != set(self.volumes):
            raise DeploymentError('Compose resolves different data volumes')
        environment = effective.get('services', {}).get('memory-api', {}).get('environment', {})
        self.warn_stale_google_mount(google_secret)
        self.portal_problem = None if self.isolated else portal_access_problem(environment, google_secret)  # nobody signs in with Google to a rehearsal
        self.verification_origins = [origin.strip() for origin in (environment.get('MEMORY_ALLOWED_ORIGINS') or '').split(',')
                                     if origin.strip()]
        return effective

    def warn_stale_google_mount(self, secret):
        """An atomic replacement can leave a running container bound to the old file."""
        # Compare what the API actually reads. Never put either secret in argv or the report.
        script = ("import hashlib, os, pathlib; "
                  "p = pathlib.Path(os.environ['MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE']); "
                  "print(hashlib.sha256(p.read_text(encoding='utf-8').strip().encode()).hexdigest())")
        mounted = self.probe(self.compose + ['exec', '-T', 'memory-api', 'python', '-c', script])
        if mounted and re.fullmatch(r'[0-9a-f]{64}', mounted) and mounted != hashlib.sha256(secret.encode()).hexdigest():
            self.warn('Google client secret changed. Run Compose with up -d --no-deps --force-recreate memory-api to refresh the mount.')

    def verify_deployed_runtime(self, manifest, *, check_client_ip=True, rollback=False):
        origin = f'http://127.0.0.1:{self.web_port}'
        allowed = self.verification_origins
        login_origin = origin if not allowed or origin in allowed else allowed[0]
        return verify_runtime(manifest, self.secret_dir, self.args.verify_key_file, origin,
                              self.report.setdefault('warnings', []), login_origin=login_origin,
                              check_client_ip=check_client_ip, rollback=rollback)

    def invalid_previous(self, previous):
        """What is wrong with `images.previous`: a key that is not one of IMAGE_NAMES (never `postgres`), or a tag that is not exactly `<image_repo(key)>:<version>-<mark>`."""
        problems = []
        for name, tag in previous.items():
            if name not in IMAGE_NAMES:
                problems.append(f'unknown image {str(name)[:40]!r}')
            elif not (isinstance(tag, str) and re.fullmatch(re.escape(self.image_repo(name)) + r':[A-Za-z0-9_][A-Za-z0-9_.]{0,110}-[0-9]{8}T[0-9]{6}Z', tag)):
                problems.append(f'{name}: {str(tag)[:80]!r}')
        return problems

    def rollback_operator_image(self, recorded, previous, destination):
        """Find the newer operator by id when a rollback already moved its :latest tag."""
        prior = self.load_status().get('rollback')
        current = recorded.get('current')
        candidates = [prior.get('operator_image') if isinstance(prior, dict) and prior.get('to') == previous else None,
                      current.get('operator') if isinstance(current, dict) else None]
        for candidate in candidates:
            if isinstance(candidate, str) and IMAGE_ID.fullmatch(candidate) and candidate != destination:
                if self.probe(['docker', 'image', 'inspect', '--format', '{{.Id}}', candidate]) == candidate:
                    return candidate
        return None

    def rollback(self):
        """`--rollback` (T-63, CA-24, O-06): restore the previous images. No backup, migration, bootstrap or backfill, and no password is touched:
        this release never changed the hashes that the previous one stored (T-43), so its accounts enter there as before.

        The requirements are in docs/operations-upgrade.md, "Go back to the previous version". Without recorded tags (or if one is gone) it ends with
        `no_previous_images` before any service, image or volume is touched. The images are put back in `:latest` and only the services of the four tagged images are recreated, with
        `--no-deps --no-build`; the content manifest is read before and after and must be equal; the runtime check (and the round trip with `--roundtrip`) closes it.
        """
        recorded = self.report.get('images')
        previous = recorded.get('previous') if isinstance(recorded, dict) else None
        if not isinstance(previous, dict) or not previous:
            raise NoPreviousImages('no previous images are recorded for this project (deployment-status.json has no tags of an earlier release): there is nothing to go back to; no service was changed. '
                                   + no_previous_reason(self.report, self.load_status().get('status')))
        invalid = self.invalid_previous(previous)
        if invalid:  # the file is data on disk: only `<repository of that image>:<version>-<mark>` of the images of a deployment is ever retagged to :latest
            raise NoPreviousImages('the recorded previous images are not tags this script makes (' + '; '.join(invalid) + '): refusing to use them; no service was changed')
        outside = [service for name, service in ROLLBACK_SERVICES.items() if name not in previous]
        if outside:  # fix5, gap 1: a rollback that leaves a service on the release that failed is not a rollback
            raise NoPreviousImages('the recorded previous images do not include ' + ', '.join(outside) + ': a rollback would leave ' + ('it' if len(outside) == 1 else 'them') + ' on the release that is running; no service was changed. '
                                   + no_previous_reason(self.report, self.load_status().get('status')))
        self.report['phases'] = []
        self.step('engine')
        self.run(['docker', 'version', '--format', '{{.Server.Version}}'])
        self.preflight_portal_networks()
        self.prepare()
        self.step('rollback')
        target = {name: self.probe(['docker', 'image', 'inspect', '--format', '{{.Id}}', tag]) for name, tag in previous.items()}
        gone = [previous[name] for name, image_id in target.items() if not image_id]
        if gone:
            raise NoPreviousImages('the recorded images are no longer here: ' + ', '.join(gone) + '; no service was changed')
        services = [ROLLBACK_SERVICES[name] for name in ROLLBACK_SERVICES if name in previous]
        served = self.served_images(services)  # what the CONTAINERS run: `:latest` may be a build that failed (never served) or a rollback that was interrupted after its `docker tag`
        wanted = {ROLLBACK_SERVICES[name]: target[name] for name in ROLLBACK_SERVICES if name in previous}
        latest = {name: self.probe(['docker', 'image', 'inspect', '--format', '{{.Id}}', self.image(name)]) for name in previous}
        stale = [name for name in previous if latest[name] != target[name]]  # `:latest` (the operator image too) that is not the target: a build that failed, or a rollback interrupted before its tag
        differing = [service for service in services if served.get(service) != wanted[service]]  # the containers that do not run the target (a service without a container is one)
        if not stale and not differing:  # complete: the containers AND `:latest` are the previous images; a rollback would only report one that did not happen (fix1, fix2, fix3)
            raise AlreadyAtPrevious('the containers and :latest of every image already are the images of the previous deployment (' + ', '.join(previous.values()) + '): there is nothing to go back to; no service was changed. '
                                    ':latest is that deployment\'s, so if a service is stopped, starting it again (docker compose ... up -d --no-build) runs those images; the next --apply builds again')
        running = {name: served.get(ROLLBACK_SERVICES[name]) if name in ROLLBACK_SERVICES else latest[name] for name in previous}
        live_operator = latest['operator'] if 'operator' in latest else self.probe(['docker', 'image', 'inspect', '--format', '{{.Id}}', self.image('operator')])
        pinned_operator = None
        if not live_operator or live_operator == target.get('operator'):
            pinned_operator = self.rollback_operator_image(recorded, previous, target.get('operator'))
        newer_operator = pinned_operator or (live_operator if live_operator != target.get('operator') else None)
        manifest_image = pinned_operator or (None if live_operator else target.get('operator'))
        if not (live_operator or manifest_image):
            raise DeploymentError('the operator image is unavailable; no service was changed')
        before = self.long_operator('content-manifest', image=manifest_image)
        self.report['rollback'] = {'from': running, 'to': dict(previous), 'migrated': False, 'retagged': list(stale), 'recreated': differing, 'operator_image': newer_operator}
        self.report['status'] = 'in_progress'
        self.save_report()  # Preserve the newer operator id even if interrupted after retagging.
        for name in stale:
            self.run(['docker', 'tag', previous[name], self.image(name)])
        if differing:  # only the containers that are not at the target: one that already is stays as it is (fix3)
            self.run(self.compose + ['up', '-d', '--no-deps', '--no-build', '--wait', '--wait-timeout', '90', *differing])
        self.refresh_operator_services()  # the operator image was retagged: what runs it (probe, copy cycle) goes back with it
        self.step('verify')
        final = self.long_operator('content-manifest')
        compare_content(before, final)
        # A previous image may predate the sessions endpoint or the portal ingress check.
        self.report['verification'] = self.verify_deployed_runtime(final, check_client_ip=False, rollback=True)
        if self.report['verification'].get('reason') == STALE_PASSWORD:
            self.warn('/mcp was not checked: ' + STALE_PASSWORD)
        if self.roundtrip:
            self.step('roundtrip')
            self.report['roundtrip'] = self.run_roundtrip()
        if self.embed_stub:
            self.report['model_calls'] = self.check_no_language_model()
        current = {name: image_id for name in IMAGE_NAMES if name in previous for image_id in [self.probe(['docker', 'image', 'inspect', '--format', '{{.Id}}', self.image(name)])] if image_id}  # only what is in the destination (fix5, gap 1)
        earlier = self.report['images'] if isinstance(self.report.get('images'), dict) else {}
        earlier_ids, earlier_versions = (earlier.get(key) if isinstance(earlier.get(key), dict) else {} for key in ('current', 'current_versions'))
        mark = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        versions = {name: previous[name].rsplit(':', 1)[1].rsplit('-', 1)[0] if name in previous else tag_version(earlier_versions.get(name) if earlier_ids.get(name) == image_id else None, release_version(self.root), mark)
                    for name, image_id in current.items()}
        self.promote_images(current, versions)  # the release it went back to is the last good one again
        self.report.update(status='rolled_back', content_sha256=final['sha256'], documents=len(final['documents']), projects=len(final['projects']))
        self.save_report()
        print('Kairos rolled back to the images ' + ', '.join(previous.values()) + '; nothing was migrated. ' + verified_message(self.report['verification']) + ' Report: '
              + ('.private/rehearsal-' + self.project + '/' if self.isolated else '.private/') + 'deployment-status.json')

    def check_settings(self, services):
        """The new images read the environment that Compose gives to each service, before the copy, the migration and any change of a service: a value that they refuse would stop them once the
        database is migrated, and `--rollback` reads the same `.env`. Without network, volumes or secrets: the DSN is not looked at."""
        found = {}
        for service, reader in SETTINGS_READERS.items():
            if service not in services:
                continue
            values = {key: str(value) for key, value in (services[service].get('environment') or {}).items()
                      if value is not None and key.startswith(('MEMORY_', 'KAIROS_')) and key != 'MEMORY_DSN_FILE'}
            values['MEMORY_DSN'] = 'postgresql://settings-check'
            name = self.container_name('settings')
            refused = decode_json(self.run_reaping(
                ['docker', 'run', '--rm', '--name', name, '--pull', 'never', '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--entrypoint', 'python',
                 *(part for key in sorted(values) for part in ('-e', key)), services[service]['image'], '-c', 'import json, os, re\n' + reader + SETTINGS_CHECK], name, extra_env=values))
            for key, text in refused.items():
                found.setdefault((key, text), []).append(service)
        if found:
            raise DeploymentError('The new version refuses these settings: ' + '; '.join(f"{key or 'unknown variable'} ({', '.join(names)}){': ' + printable(text, 300) if text else ''}"
                                                                                         for (key, text), names in found.items())
                                  + '. The database was not migrated and the services were not changed.')

    def apply(self):
        self.step('engine')
        self.run(['docker', 'version', '--format', '{{.Server.Version}}'])
        self.preflight_portal_networks()
        self.phase = 'engine'
        self.record_running_release()  # after the read-only checks, before configuration or service changes
        effective = self.prepare()
        if not self.args.fresh:
            for volume in self.volumes:
                self.run(['docker', 'volume', 'inspect', '--format', '{{.Name}}', volume])
        existing_networks = set(self.run(['docker', 'network', 'ls', '--filter', 'name='+self.project+'_', '--format', '{{.Name}}']).splitlines())
        self.report['networks'] = []
        for desired in effective.get('networks', {}).values():
            if desired['name'] not in existing_networks:
                if not self.args.fresh and desired['name'] not in {self.project + '_' + name for name in NEW_NETWORKS}:
                    raise DeploymentError('An expected network is missing; verify infrastructure before deployment')
                continue
            observed = decode_json(self.run(['docker', 'network', 'inspect', '--format', '{{json .}}', desired['name']]))
            self.report['networks'].append(check_network(desired, observed))
        previous = self.served_images(SERVICES)
        self.report['previous_images'] = previous
        self.step('build')
        self.tag_previous_images()
        self.report['status'] = 'in_progress'  # durable BEFORE the build (fix3, gap 2): a kill from here on leaves the record of the tags, and `in_progress` is never taken as good
        self.save_report()
        self.run(self.compose + ['build', 'memory-postgres', *SERVICES, 'memory-admin'], timeout=1800)
        self.record_current_images()
        self.step('settings')
        self.check_settings(effective.get('services', {}))
        self.step('database')
        self.run(self.compose + ['up', '-d', '--no-deps', '--wait', '--wait-timeout', '90', 'memory-postgres'])
        name = self.container_name('files')
        self.run_reaping(self.compose + ['run', '--rm', '--no-deps', '-T', '--name', name, 'memory-files'], name)
        self.step('inspect')
        counts = self.operator('inspect', name=self.container_name('inspect'))['tables']
        existing = counts.get('actors', 0) > 0
        if not existing and not self.args.fresh:
            raise DeploymentError('Expected the existing database; refusing to bootstrap an empty replacement')
        self.report['backup_timeout_seconds'] = self.backup_timeout
        before = self.long_operator('content-manifest') if existing else None
        self.step('backup')
        if existing:
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            self.report['backup'] = self.long_operator('backup', '--output', f'/backups/kairos-before-{stamp}.dump')
            if self.verify_backup:
                self.step('verify_backup')
                self.verify_backup_phase(self.report['backup'])
                print(f"PASS verify-backup: {self.report['verify_backup']['status']} in {self.report['verify_backup']['duration_seconds']} s", flush=True)
        self.step('migrate')
        if getattr(self.args, 'stop_services_before_migrate', False):
            # Opt-in: the migration holds ACCESS EXCLUSIVE locks until its COMMIT (docs/operations-upgrade.md, "What each migration blocks"); the services of the
            # previous release would only queue behind them. `start` brings the services back up; if the deployment stops
            # before `start` they stay stopped.
            self.report['services_stopped_before_migrate'] = True  # before the command: a stop that fails half way may have stopped one of them
            self.run(self.compose + ['stop', '--timeout', '30', 'memory-api', 'memory-worker'])
        # The first pgvector migration rewrites embeddings and builds HNSW indexes: no 120 s abort. Recorded in the report.
        self.report['migrate_timeout_seconds'] = MIGRATE_TIMEOUT_SECONDS
        self.operator('migrate', timeout=MIGRATE_TIMEOUT_SECONDS, name=self.container_name('migrate'))
        self.step('bootstrap')
        if not existing:
            email = getattr(self.args, 'google_email', None)
            self.operator('bootstrap', *(['--google-email', email] if email else []), name=self.container_name('bootstrap'))
            if not email:
                self.warn('the account admin was created without a password and has no Google identity linked yet: nobody can sign in to the portal until '
                          '`memory-admin link-identity --username admin --email E` names its Google account')
        after = self.long_operator('content-manifest')
        if before:
            compare_content(before, after)
        # Decision P-07: fragments for the existing content are queued at deployment. Only `embed` jobs are inserted (no content table is
        # touched, so the manifest checks above and below still hold); the worker started next embeds them, bounded by its own deadline.
        self.step('backfill')
        # The memory-worker of the previous release would complete these jobs with its own `complete_job` (no fragments) and the report would
        # say there is nothing left: it stays stopped until `start` brings the new one up. Always, with or without --stop-services-before-migrate.
        self.report['worker_stopped_before_backfill'] = True  # before the command, for the same reason
        self.run(self.compose + ['stop', '--timeout', '30', 'memory-worker'])
        result = self.operator('backfill-chunks', timeout=BACKFILL_TIMEOUT_SECONDS, name=self.container_name('backfill-chunks'))
        self.report['backfill'] = {key: result[key] for key in BACKFILL_REPORT_KEYS if key in result}
        self.step('start')
        self.run(self.compose + ['up', '-d', '--no-deps', '--wait', '--wait-timeout', '90',
                                 *((STUB_SERVICE,) if self.embed_stub else ()), 'ollama', *SERVICES])
        self.refresh_operator_services()
        self.step('verify')
        final = self.long_operator('content-manifest')
        if before:
            compare_content(before, final)
        self.report['verification'] = self.verify_deployed_runtime(final)
        if self.roundtrip:
            self.step('roundtrip')
            self.report['roundtrip'] = self.run_roundtrip()
        if self.embed_stub:
            self.report['model_calls'] = self.check_no_language_model()
        self.promote_images(self.report['images']['current'], self.report['images']['current_versions'])  # ended well: these are the images the next rollback goes back to
        self.report.update(status='complete', content_sha256=final['sha256'],
                           documents=len(final['documents']), projects=len(final['projects']))
        if self.portal_problem:
            self.report.setdefault('warnings', []).append(self.portal_problem)
        self.save_report()
        print(verified_message(self.report['verification']) + ' Report: ' + ('.private/rehearsal-' + self.project + '/' if self.isolated else '.private/') + 'deployment-status.json', flush=True)
        if self.portal_problem:  # last, so it is not lost among the phases; the exit code stays 0, because a server only for agents is valid
            print('WARNING: ' + self.portal_problem, file=sys.stderr, flush=True)


class Portal:
    """The web entry as a browser or a client uses it: HTTP to the published port, a session cookie with its CSRF token, or a Bearer for `/mcp/`."""

    def __init__(self, origin, *, login_origin=None):
        self.origin = origin
        policy = http.cookiejar.DefaultCookiePolicy()
        loopback = urlsplit(origin).hostname == '127.0.0.1'
        if loopback:
            # The operator speaks directly to the host's HTTP listener, even when browsers use a Secure cookie over Caddy HTTPS.
            policy.secure_protocols += ('http',)
        handlers = [urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar(policy))]
        if loopback:
            handlers.append(urllib.request.ProxyHandler({}))
        self.client = urllib.request.build_opener(*handlers)
        self.headers = {'Accept': 'application/json, text/event-stream', 'Origin': login_origin or origin}

    def exchange(self, path, value=None, method=None, bearer=None, host=None):
        """(status, body) of one request; an HTTP error status is an answer here, not an exception."""
        data = json.dumps(value).encode() if value is not None else None
        headers = dict(self.headers, **({'Content-Type': 'application/json'} if data else {}))
        if bearer:
            headers['Authorization'] = 'Bearer ' + bearer
        if host:
            headers['Host'] = host
        request = urllib.request.Request(self.origin + path, data=data, headers=headers, method=method)
        try:
            with self.client.open(request, timeout=15) as response:
                status, content = response.status, response.read(4_194_305)
        except urllib.error.HTTPError as error:
            status, content = error.code, error.read(4_194_305)
        if len(content) > 4_194_304:
            raise DeploymentError('Runtime verification exceeded its response limit')
        return status, content

    def request(self, path, value=None, method=None, bearer=None, host=None):
        try:
            status, content = self.exchange(path, value, method, bearer, host)
            if status >= 400:
                raise ValueError(status)
            return json.loads(content) if content else {}
        except DeploymentError:
            raise
        except Exception:
            raise DeploymentError('Runtime verification failed; check access and service status without resending data') from None

    def login(self, password, *, refused_ok=False):
        """The session of `admin` in a release with passwords (up to 0.5.0); False in one that has none and, with `refused_ok`, None when it answers that the password is not that one (401)."""
        body = {'username': 'admin', 'password': password}
        status, content = self.exchange('/v1/auth/login', body)
        if status == 410:
            return False
        if status == 401 and refused_ok:
            return None
        if status >= 400:
            raise DeploymentError('Runtime verification failed; check access and service status without resending data')
        self.headers['X-CSRF-Token'] = decode_json(content)['csrf_token']
        return True

    def enter(self, session):
        """Use a session that is already open (`rehearsal_session`)."""
        self.headers['Cookie'] = 'memory_session=' + session
        self.headers['X-CSRF-Token'] = self.request('/v1/auth/me')['csrf_token']

    def logout(self):
        self.request('/v1/auth/logout', {})


REHEARSAL_SESSION = """
import json, sys
from memory_platform import oidc
from memory_platform.auth import Auth
from memory_platform.config import Settings
from memory_platform.store import Store
want = json.loads(sys.argv[1])
store = Store(Settings.from_env().dsn)
with store.transaction() as c:
    admin = c.execute('SELECT id FROM memory.actors WHERE is_admin AND NOT disabled ORDER BY username LIMIT 1').fetchone()
if want.get('user'):
    store.create_user({'id': admin['id'], 'credential_type': 'bootstrap'}, dict(want['user'], username=want['username']))
with store.transaction() as c:
    c.execute('INSERT INTO memory.actor_identities(issuer,subject,actor_id) SELECT %s,%s,id FROM memory.actors WHERE username=%s ON CONFLICT DO NOTHING',
              (oidc.ISSUER, 'rehearsal-' + want['username'], want['username']))
    actor = c.execute('SELECT id FROM memory.actors WHERE username=%s', (want['username'],)).fetchone()
print(json.dumps({'id': actor['id'], 'session': Auth(store).google_login({'sub': 'rehearsal-' + want['username']}, want.get('ip', ''))}))
"""


def rehearsal_session(run, compose, username='admin', **want):
    """`{id, session}`: a session of an ISOLATED rehearsal, for a user with a synthetic Google identity, as its callback would open it. `user`: create the user with these projects and scopes.

    Nobody has a password and a rehearsal has no Google. This is the operator of the disposable stack writing in its own database (`docker compose exec`), not a way into the server: it needs
    what already reads the whole database, and it refuses the installed project."""
    project = compose[compose.index('-p') + 1] if '-p' in compose else DEFAULT_PROJECT
    if project == DEFAULT_PROJECT:
        raise DeploymentError('A rehearsal session is only for an isolated --project-name')
    return decode_json(run(compose + ['exec', '-T', 'memory-api', 'python', '-c', REHEARSAL_SESSION, json.dumps(dict(want, username=username))]))


def verified_message(verification):
    """Console line of a finished deployment: a skipped `/mcp/` check is said, not hidden behind a plain success."""
    if not verification.get('mcp_checked', True):
        return 'Kairos deployment verified; /mcp not checked: ' + verification.get('reason', 'the installation has no projects') + '.'
    if verification.get('projects_not_checked'):
        return f"Kairos deployment verified; /mcp not checked for {verification['projects_not_checked']} projects (a temporary key names at most {MAX_KEY_PROJECTS})."
    return 'Kairos deployment verified.'


NO_PASSWORD = 'Kairos has no passwords to log in with. To check the tools, the documents and their hashes, pass --verify-key-file with a read key for every project'
STALE_PASSWORD = ('the previous release answers, but it refuses the password of the file bootstrap_password: the file may be old, or the account admin does not exist or is disabled. '
                  'To check the tools, the documents and their hashes, pass --verify-key-file with a read key for every project')
MAX_KEY_PROJECTS = 100  # `KeyInput.project_ids` of the server


def revoke_key(portal, key_id, name, warnings):
    """Revoke a temporary key without hiding the error that is already propagating: a failure is a warning (report and stderr) with the way to revoke it by hand. Never the token."""
    try:
        portal.request('/v1/keys/' + key_id, method='DELETE')
    except Exception:
        warning = {'code': 'temporary_key_not_revoked', 'key_id': key_id, 'key_name': name,
                   'action': f'The temporary key {name} (id {key_id}) is still active; revoke it by hand: DELETE /v1/keys/{key_id} with an admin session, or the portal key list.'}
        if warnings is not None:
            warnings.append(warning)
        print('WARNING: ' + warning['action'], file=sys.stderr)
        return warning
    return None


def verify_runtime(manifest, secret_dir, key_file=None, origin='http://127.0.0.1:5173', warnings=None,
                   *, login_origin=None, check_client_ip=True, rollback=False):
    """Read actual MCP tools, projects and complete paginated document manifests.

    `/mcp/` of the web entry is kairos-mcp, which takes a Bearer and never the portal cookie: with a session login the check first creates a read key
    for the projects of the manifest (at most 100, what a key can name; the rest is reported as not checked) and revokes it at the end, also when the check fails.
    Only the releases up to 0.5.0 have a password to log in with. Without one, and without `key_file`, the check says what it could not read and does not fail.
    With `rollback`, neither does a password that the previous release refuses: the file may be older than the last change, and the service that says so works.
    """
    portal = Portal(origin, login_origin=login_origin)
    request = portal.request
    bearer, temporary_key, key_name, granted, result = None, None, None, None, None
    if key_file:
        bearer = safe_path(Path(key_file)).read_text(encoding='utf-8').strip()
    else:
        if check_client_ip:
            portal.headers['X-Forwarded-For'] = PORTAL_PROBE_IP
        password = safe_path(secret_dir / 'bootstrap_password')
        entered = False
        try:
            if password.is_file():
                entered = portal.login(bootstrap_password(password), refused_ok=rollback)
        finally:
            portal.headers.pop('X-Forwarded-For', None)
        if not entered:
            request('/health/ready')  # through the web entry, like the rest of the check
            return {'transport': 'MCP HTTP', 'tools': [], 'projects': 0, 'documents_verified': 0, 'mcp_checked': False, 'reason': STALE_PASSWORD if entered is None else NO_PASSWORD}
    try:
        if not key_file:
            if check_client_ip:
                sessions = request('/v1/auth/sessions').get('items', [])
                if not any(row.get('current') and row.get('client_ip') == PORTAL_PROBE_IP for row in sessions):
                    raise DeploymentError('Portal did not record the forwarded client IP. Check portal-edge and '
                                          'MEMORY_TRUSTED_PROXIES; clients may share a single login rate-limit bucket.')
            if not manifest['projects']:
                # A verification key needs at least one project. Report that only the session was checked.
                return {'transport': 'MCP HTTP', 'tools': [], 'projects': 0, 'documents_verified': 0, 'mcp_checked': False, 'reason': 'the installation has no projects'}
            granted = sorted(p['id'] for p in manifest['projects'])[:MAX_KEY_PROJECTS]
            key_name = 'deployment-verify-' + uuid.uuid4().hex[:8]
            # Only a server with passwords (0.5.0 or earlier) gets here: it has no `ttl_days` and refuses a field it does not know.
            created = request('/v1/keys', {'name': key_name, 'project_ids': granted, 'scopes': ['read']})
            temporary_key = created['id']  # before the token: from here on the key has to be revoked
            bearer = created['token']
        serial = 0

        def rpc(method, params):
            nonlocal serial
            serial += 1
            result = request('/mcp/', {'jsonrpc': '2.0', 'id': serial, 'method': method, 'params': params}, bearer=bearer)
            if result.get('error') or 'result' not in result or result['result'].get('isError'):
                raise DeploymentError('MCP verification returned a protocol or tool error')
            return result['result']

        def call(name, arguments):
            result = rpc('tools/call', {'name': name, 'arguments': arguments})
            if 'structuredContent' in result:
                return result['structuredContent']
            for block in result.get('content', []):
                if block.get('type') == 'text':
                    return decode_json(block['text'])
            raise DeploymentError('MCP tool returned no structured result')

        rpc('initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                           'clientInfo': {'name': 'kairos-deploy', 'version': '0.1.0'}})
        tools = rpc('tools/list', {})['tools']
        names = {tool['name'] for tool in tools}
        required = {'projects', 'document_manifest', 'search', 'remember', 'capture_policy', 'event_status',
                    'list_corpora', 'observation_add', 'observation_record_event', 'get_tool_uses',
                    'team_work_write', 'team_work_read', 'team_search', 'team_brief', 'corpus_answer', 'corpus_answer_status'}
        if not required.issubset(names):
            raise DeploymentError('Required native MCP tools are unavailable')
        event_tool = next(tool for tool in tools if tool['name'] == 'event_status')
        if 'project_id' not in event_tool.get('inputSchema', {}).get('properties', {}):
            raise DeploymentError('Native MCP capture reconciliation contract is unavailable')
        remember_tool=next(tool for tool in tools if tool['name']=='remember')
        context_tool=next(tool for tool in tools if tool['name']=='context')
        if 'AutomaticCapture' not in remember_tool.get('inputSchema',{}).get('$defs',{}) or 'match_mode' not in context_tool.get('inputSchema',{}).get('properties',{}):
            raise DeploymentError('Automatic capture fingerprint or context filter contract is unavailable')
        projects = call('projects', {})['projects']
        expected_ids = {p['id'] for p in manifest['projects']} if granted is None else set(granted)
        if {p['id'] for p in projects} != expected_ids:
            raise DeploymentError('Verification identity cannot read every configured project')
        actual = {}
        for project in projects:
            cursor, seen = None, set()
            for _ in range(1000):
                arguments = {'project_id': project['id'], 'limit': 100}
                if cursor:
                    arguments['cursor'] = cursor
                page = call('document_manifest', arguments)
                for row in page['items']:
                    identity = (project['id'], row['document_id'])
                    if identity in actual:
                        raise DeploymentError('MCP pagination duplicated a document')
                    actual[identity] = (row['version'], row['source_sha256'], row['deleted'])
                if not page['has_more']:
                    break
                cursor = page.get('next_cursor')
                if not cursor or cursor in seen:
                    raise DeploymentError('MCP pagination failed to advance')
                seen.add(cursor)
            else:
                raise DeploymentError('MCP verification exceeded its page limit')
        expected = {(d['project_id'], d['id']): (d['version'], d['source_sha256'], d['deleted'])
                    for d in manifest['documents'] if granted is None or d['project_id'] in expected_ids}
        if actual != expected:
            raise DeploymentError('Runtime document identities, hashes or versions differ')
        result = {'transport': 'MCP HTTP', 'tools': sorted(names),
                  'projects': len(projects), 'documents_verified': len(actual)}
        if granted is not None and len(manifest['projects']) > len(granted):
            result['projects_not_checked'] = len(manifest['projects']) - len(granted)  # a key names at most 100 projects
        return result
    finally:
        failing = sys.exc_info()[0] is not None  # an error is propagating: it is the one to keep
        if not key_file:
            try:
                if temporary_key:
                    revocation = revoke_key(portal, temporary_key, key_name, warnings)
                    if revocation and result is not None:
                        result['temporary_key_not_revoked'] = revocation
            finally:
                try:
                    portal.logout()
                except Exception:
                    if not failing:
                        raise


class CliBridge:
    """`kairos mcp --url <web entry> --key-file <file>` as an MCP client launches it: JSON-RPC lines on stdin and stdout."""

    def __init__(self, root, origin, key_file):
        import queue
        import shutil
        import threading
        cli = shutil.which('kairos')
        if not cli or not os.path.isabs(cli):  # a place relative to the current folder is not the PATH
            raise DeploymentError('The round trip needs the kairos CLI on PATH')
        error = 'The round trip requires a kairos CLI advertising mcp --url and --key-file in kairos --help'
        try:
            help_text = subprocess.run([cli, '--help'], cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                       stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            raise DeploymentError(error) from None
        if help_text.returncode or not any({'mcp', '--url', '--key-file'} <= set(line.split()) for line in help_text.stdout.splitlines()):
            raise DeploymentError(error)
        self.child = subprocess.Popen([cli, 'mcp', '--url', origin, '--key-file', str(key_file)], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8', cwd=root)
        self.lines, self.serial = queue.Queue(), 0
        threading.Thread(target=lambda: [self.lines.put(line) for line in self.child.stdout], daemon=True).start()

    def send(self, method, params=None, notification=False):
        import queue
        self.serial += 1
        message = {'jsonrpc': '2.0', 'method': method, 'params': params or {}}
        if not notification:
            message['id'] = self.serial
        self.child.stdin.write(json.dumps(message) + '\n')
        self.child.stdin.flush()
        if notification:
            return None
        try:
            answer = json.loads(self.lines.get(timeout=60))
        except queue.Empty:
            raise DeploymentError('The CLI bridge did not answer ' + method + ' in 60 s') from None
        if answer.get('id') != self.serial or 'result' not in answer:
            raise DeploymentError('The CLI bridge answered ' + method + ' with an error')
        return answer['result']

    def tool(self, name, arguments):
        result = self.send('tools/call', {'name': name, 'arguments': arguments})
        if result.get('isError'):
            raise DeploymentError('The tool ' + name + ' returned an error')
        if 'structuredContent' in result:
            return result['structuredContent']
        return decode_json(next(block['text'] for block in result['content'] if block.get('type') == 'text'))

    def close(self):
        try:
            self.child.stdin.close()
            self.child.wait(timeout=10)
        except Exception:
            self.child.kill()
            self.child.wait()
        self.child.stdout.close()


def roundtrip(origin, enter, key_directory, root, wait_seconds=90, warnings=None):
    """The three components end to end through the web entry (T-72, CA-31): the CLI talks to `/mcp/` of nginx, which is kairos-mcp, which calls `/v1`.

    `enter(portal)` signs the administrator in. A project and a read/write key are created through the portal; the CLI bridge writes one observation with `remember` and searches for it until the worker
    has indexed it. `allowed_hosts` parity: nginx forwards the `Host` it received, so kairos-mcp must accept the host names of the published origins and refuse any other.
    """
    key_directory = validate_secret_dir(key_directory, root)
    portal = Portal(origin)
    enter(portal)
    key_id = key_file = bridge = None
    try:
        if REHEARSAL_PROJECT_ID not in {project['id'] for project in portal.request('/v1/projects')['projects']}:  # a retry of a failed rehearsal finds it
            portal.request('/v1/projects', {'id': REHEARSAL_PROJECT_ID, 'title': 'Three-component rehearsal'})
        portal.request('/v1/projects/' + REHEARSAL_PROJECT_ID + '/policy', {'capture_mode': 'full', 'temporal_projection': False}, method='PUT')  # capture is off by default
        # A rollback leaves an earlier server: 0.6.0 and before have no `ttl_days` and refuse a field they do not know. `apps.manage` came in the release that asks for it.
        may = (portal.request('/v1/auth/me').get('capabilities') or {}).get('actions') or []
        validity = {'ttl_days': 90} if 'apps.manage' in may else {}
        created = portal.request('/v1/keys', {'name': 'rehearsal-roundtrip', 'project_ids': [REHEARSAL_PROJECT_ID], 'scopes': READ_WRITE, **validity})
        key_id, token = created['id'], created['token']
        key_directory.mkdir(parents=True, exist_ok=True)
        path = safe_path(key_directory / 'roundtrip.key')
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        key_file = path
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as stream:
            stream.write(token + '\n')
        host = origin.split('//', 1)[1]
        listing = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list', 'params': {}}
        hosts = {}
        for name, value in (('ip', host), ('localhost', 'localhost:' + host.rsplit(':', 1)[1]), ('foreign', 'evil.example')):
            status, _ = portal.exchange('/mcp/', listing, bearer=token, host=value)
            hosts[name] = status
        if hosts['ip'] != 200 or hosts['localhost'] != 200 or hosts['foreign'] not in (400, 403, 421):
            raise DeploymentError('allowed_hosts of kairos-mcp does not match the Host that nginx forwards: ' + json.dumps(hosts, sort_keys=True))
        bridge = CliBridge(root, origin, key_file)
        info = bridge.send('initialize', {'protocolVersion': '2025-03-26', 'capabilities': {}, 'clientInfo': {'name': 'kairos-rehearsal', 'version': '1'}})
        bridge.send('notifications/initialized', notification=True)
        tools = {tool['name'] for tool in bridge.send('tools/list')['tools']}
        if len(tools) != 34 or not {'remember', 'search', 'event_status'} <= tools:
            raise DeploymentError(f'kairos-mcp listed {len(tools)} tools through nginx; expected 34')
        marker = 'rehearsal-' + uuid.uuid4().hex
        item_id = str(uuid.uuid4())
        event = {'event_id': str(uuid.uuid4()), 'project_id': REHEARSAL_PROJECT_ID, 'session_id': 'rehearsal-session', 'agent_id': 'kairos-rehearsal', 'event_type': 'note',
                 'occurred_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'item_id': item_id, 'version': 1, 'generate': False,
                 'payload': {'title': 'Rehearsal observation ' + marker, 'content': 'The observation ' + marker + ' was written through kairos-mcp and the web entry.',
                             'source': {'uri': 'fixture://rehearsal'}}}
        receipt = bridge.tool('remember', {'event': event})
        deadline, found = time.monotonic() + wait_seconds, None
        while time.monotonic() < deadline and not found:
            hits = bridge.tool('search', {'project_ids': [REHEARSAL_PROJECT_ID], 'q': marker, 'limit': 5})
            found = next((hit for hit in hits.get('items', []) if hit.get('item_id') == item_id), None)
            if not found:
                time.sleep(2)
        if not found:
            raise DeploymentError(f'The observation written through kairos-mcp was not found by search in {wait_seconds} s')
        return {'server': info.get('serverInfo', {}).get('name'), 'tools': len(tools), 'hosts': hosts, 'receipt': sorted(receipt) if isinstance(receipt, dict) else None,
                'found_ref': found.get('ref'), 'found_layer': found.get('layer')}
    finally:
        failing = sys.exc_info()[0] is not None
        try:
            if bridge:
                bridge.close()
        finally:
            try:
                if key_id:
                    revoke_key(portal, key_id, 'rehearsal-roundtrip', warnings)
            finally:
                if key_file and key_file.exists():
                    key_file.unlink()
                try:
                    portal.logout()
                except Exception:
                    if not failing:
                        raise


def good_recorded(report):
    """The report records a release as good (`images.good.ids` with at least one valid image id)."""
    images = report.get('images') if isinstance(report.get('images'), dict) else {}
    good = images.get('good') if isinstance(images.get('good'), dict) else {}
    ids = good.get('ids') if isinstance(good.get('ids'), dict) else {}
    return any(isinstance(value, str) and IMAGE_ID.fullmatch(value) for value in ids.values())


def no_previous_reason(report, status):
    """Why `--rollback` has no tags to go back to, exactly (fix4, gap 1)."""
    if good_recorded(report):
        return 'The release that runs is recorded as good (images.good) but no deployment has tagged it yet, so the containers and :latest already are it.'
    return (f'No release is recorded as good (images.good): the last deployment ended {printable(status) if status else "without a report"} and the installation predates the record, so the script cannot tell which images were '
            'good and invents none; a deployment that ends well records them (docs/operations-upgrade.md, "Image tags and the good version").')


def rollback_note(report):
    """What an interrupted or unfinished deployment may truthfully say about `--rollback` (fix4, gap 1): it goes back only if a release was tagged."""
    images = report.get('images') if isinstance(report.get('images'), dict) else {}
    if isinstance(images.get('previous'), dict) and images['previous']:
        return 'the tags of the last good release are kept, so --rollback still goes back to it.'
    if good_recorded(report):
        return 'no release has been tagged yet (the release that runs is recorded as good), so --rollback has nothing to go back to: it ends with no_previous_images.'
    return 'no release is recorded as good (images.good), so --rollback cannot go back: it ends with no_previous_images until a deployment ends well.'


def container_note(report):
    names = report.get('unreaped_containers')
    if not names:
        return ''
    return (' The container ' + ', '.join(names) + ' may still be running (docker ps): wait for it to end or remove it (docker rm --force ' + ' '.join(names) + ') before retrying.')


def failure_hints(report, phase):
    """Extra stderr lines for a failed deployment that leaves something in a state the operator must act on."""
    hints = []
    if report.get('services_stopped_before_migrate') and phase in ('migrate', 'bootstrap', 'backfill'):
        hints.append('memory-api and memory-worker were stopped before migrate and are still stopped; a failed migration is '
                     'rolled back. Start them again (docker compose ... start memory-api memory-worker) or retry.')
    if report.get('worker_stopped_before_backfill') and phase in ('backfill', 'start', 'verify') and not hints:  # the hint above already covers the worker
        hints.append('memory-worker was stopped before the backfill (the previous release would complete its jobs without fragments) and may still be '
                     'stopped; start it again (docker compose ... up -d memory-worker) or retry the deployment. Queued jobs stay pending meanwhile.')
    if phase in ('settings', 'start', 'rollback'):
        hints.append('If a service does not start, read its log and check .env: a value that it refuses stops it. --rollback reads the same .env, so correct it before you retry or go back.')
    return hints


def env_files(root, project):
    """The files that Compose takes the variables from, for the installation or for a rehearsal."""
    root = Path(root)
    return [root / '.env', root / '.private/memory-platform.env'] if project == DEFAULT_PROJECT else [root / '.private' / ('rehearsal-' + project) / 'memory-platform.env']


def retention_warning(root, project):
    """The warning about the MEMORY_RETENTION_* that are set, or None. They did nothing in `.env` up to 0.8.0, and what they delete does not come back. Only the names: never a value."""
    values = {}
    for source in (*(read_env(path) for path in env_files(root, project)), os.environ):
        values.update({found[1]: value for key, value in source.items() for found in [RETENTION_NAME.fullmatch(key)] if found})
    names = sorted(name for name, value in values.items() if value.strip() and not value.startswith('#'))
    if not names:
        return None
    return (f"{', '.join(names)}: set in your configuration, and did nothing up to 0.8.0. Now prune-tables, and backup-cycle with --prune-tables, delete the rows older than that value, and it cannot be undone. "
            'Before the next one, look at how many: docker compose --profile memory-admin run --rm --no-deps memory-admin prune-tables --dry-run '
            '(docs/operations-tuning.md, "Delete old data").')


def override_warning(root, project):
    """The warning about the override files of the installation, or None. They are not used on purpose: one that is forgotten, or half edited, could open a port, change an image or a volume in the middle
    of a deployment, and every check of this program is about docker-compose.yml. A rehearsal has a file of its own and never the ones of the installation."""
    found = [name for name in OVERRIDE_FILES if (Path(root) / name).is_file()] if project == DEFAULT_PROJECT else []
    if not found:
        return None
    return (f"{', '.join(found)}: not used. The deployment and --rollback only read docker-compose.yml, so the services that they recreate, ollama too, lose what that file changes. Move the variables to .env "
            'if you can; for the rest, when this ends run: docker compose --profile memory up -d (docs/operations-tuning.md, "Changes that are not a variable").')


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--dry-run', action='store_true', help='Print the plan only (the default; it cannot be combined with --apply)')
    parser.add_argument('--fresh', action='store_true', help='Allow first installation; never replace existing secrets')
    parser.add_argument('--google-email', metavar='E', help='With --fresh: the first login with the Google account of this address enters as the administrator')
    parser.add_argument('--secret-dir', help='Existing private secret directory outside the repository')
    parser.add_argument('--verify-key-file', help='Read key for all projects: without it the documents and the tools are not checked, because there is no password to log in with')
    parser.add_argument('--project-name', default=DEFAULT_PROJECT,
                        help='Isolated rehearsal: own compose project, volumes, networks, image tags, ports and private directory (never the installed project)')
    parser.add_argument('--api-port', type=int, default=DEFAULT_API_PORT, help='Isolated rehearsal only: host port of the API')
    parser.add_argument('--web-port', type=int, default=DEFAULT_WEB_PORT, help='Isolated rehearsal only: host port of the portal')
    parser.add_argument('--embed-stub', action='store_true',
                        help='Isolated rehearsal only: a simulated embedding provider instead of the Ollama of the host; it also counts any language-model call (must be 0)')
    parser.add_argument('--roundtrip', action='store_true',
                        help='Isolated rehearsal only (needs --embed-stub): the CLI writes an observation through memory-web -> kairos-mcp -> /v1 and finds it by search')
    parser.add_argument('--backup-timeout', type=int, default=None,
                        help=f'Seconds the content-manifest, backup and verify-backup commands may take (1..{BACKUP_TIMEOUT_MAX_SECONDS}, default {BACKUP_TIMEOUT_SECONDS}); '
                             'the container of a command that exceeds it is stopped and removed')
    parser.add_argument('--verify-backup', action=argparse.BooleanOptionalAction, default=None,
                        help='Restore the copy made before migrating into an ephemeral, isolated PostgreSQL and compare it with its manifest; migrate does not run if it differs. '
                             'Default: on for an isolated --project-name, off for the installed project')
    parser.add_argument('--stop-services-before-migrate', action='store_true',
                        help='Stop memory-api and memory-worker before the migrate phase (they are started again by the start phase); default: leave them running')
    parser.add_argument('--rollback', action='store_true',
                        help='Go back to the images tagged by the previous deployment (kairos-*:<version>-<mark>) WITHOUT migrating; no_previous_images if there are none, already_at_previous if the containers AND :latest already are those images (it finishes whichever is missing). '
                             'Not for --fresh, --stop-services-before-migrate or --verify-backup')
    parser.add_argument('--break-lock', action='store_true',
                        help='Only for a lock file that says ANOTHER host wrote it (a private directory on a shared disk): when the operating system lets the lock be taken, the leftover is named a break (stderr and report lock_broken). It deletes nothing and never takes a lock that the system holds (deployment_locked). A lock whose process died on this host needs no flag: the operating system freed it')
    args = parser.parse_args(argv)
    if args.apply and args.dry_run:
        parser.error('--dry-run and --apply exclude each other')
    if args.rollback and (args.fresh or args.stop_services_before_migrate or args.verify_backup is not None):
        parser.error('--rollback goes back to the previous images without migrating: it takes no --fresh, --stop-services-before-migrate or --verify-backup')
    if args.google_email and not args.fresh:
        parser.error('--google-email is for the first installation (--fresh); in an existing one use memory-admin link-identity')
    if not args.apply:
        try:
            validate_isolation(args.project_name, args.api_port, args.web_port)
            check_backup_timeout(args.backup_timeout)
            if (args.embed_stub or args.roundtrip) and args.project_name == DEFAULT_PROJECT:
                raise DeploymentError('--embed-stub and --roundtrip are only for an isolated --project-name')
            if args.roundtrip and not args.embed_stub:
                raise DeploymentError('--roundtrip needs --embed-stub')
            private = root / '.private'
            if args.project_name != DEFAULT_PROJECT:
                private /= 'rehearsal-' + args.project_name
            deployment_secret_dir(args, root, private)
        except DeploymentError as exc:
            parser.error(str(exc))
        for warning in filter(None, (retention_warning(root, args.project_name), override_warning(root, args.project_name))):
            print('WARNING: ' + warning, file=sys.stderr)  # the plan on stdout stays JSON
        verifying = args.verify_backup if args.verify_backup is not None else args.project_name != DEFAULT_PROJECT
        if args.rollback:
            print(json.dumps({'mode': 'dry-run', 'phases': ROLLBACK_PHASES + (('roundtrip',) if args.roundtrip else ()), 'rollback': True, 'services': [ROLLBACK_SERVICES[n] for n in ROLLBACK_SERVICES],
                              'project': args.project_name, 'migrate': False, 'data_removed': False}, indent=2))
            return 0
        phases = PHASES[:PHASES.index('backup') + 1] + (('verify_backup',) if verifying else ()) + PHASES[PHASES.index('backup') + 1:] + (('roundtrip',) if args.roundtrip else ())
        print(json.dumps({'mode': 'dry-run', 'phases': phases, 'services': SERVICES + ((STUB_SERVICE,) if args.embed_stub else ()), 'fresh': args.fresh, 'project': args.project_name,
                          'backup_timeout_seconds': check_backup_timeout(args.backup_timeout), 'verify_backup': verifying, 'volumes': project_volumes(args.project_name), 'models': 'simulated embedding provider; no language model' if args.embed_stub else 'preserve configuration',
                          'data_removed': False}, indent=2))
        return 0
    try:
        deployment = Deployment(args, root)
    except DeploymentError as exc:
        parser.error(str(exc))
    lock = DeployLock(deployment.private, deployment.project, break_lock=args.break_lock)
    try:
        lock.acquire()
    except DeploymentLocked as exc:  # before any phase and without touching the report of the deployment that holds the lock
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return EXIT_LOCKED
    put_back = install_signal_handlers()
    try:
        try:
            if lock.broken is not None:
                deployment.report['lock_broken'] = owner_fields(lock.broken)
                print(f'WARNING: lock broken: it was held by a deployment {lock.describe(lock.broken)}. The lock was free on this machine, and the leftover is named a break.', file=sys.stderr)
            elif lock.leftover is not None:  # CA-23 «se informa»: the file was not empty, so the deployment that wrote it did not end (or, on a shared disk, may still be running)
                deployment.report['previous_run_interrupted'] = owner_fields(lock.leftover)
                print(lock.leftover_warning(lock.leftover), file=sys.stderr)
            standing = [warning for warning in (retention_warning(root, deployment.project), override_warning(root, deployment.project)) if warning]
            for warning in standing:
                deployment.warn(warning)
            deployment.rollback() if args.rollback else deployment.apply()
            for warning in standing:  # again, as the last lines: what they warn about begins now
                print('WARNING: ' + warning, file=sys.stderr, flush=True)
            return 0
        except (NoPreviousImages, AlreadyAtPrevious) as exc:  # nothing was touched, and the report (with the tags) is left as it is
            with ignoring_signals():
                print(f'{exc.code}: {exc}', file=sys.stderr)
            return EXIT_NO_PREVIOUS_IMAGES if isinstance(exc, NoPreviousImages) else EXIT_ALREADY_AT_PREVIOUS
        except (Exception, KeyboardInterrupt, Interrupted) as exc:
            return settle(deployment, exc)
    except (KeyboardInterrupt, Interrupted) as late:  # a signal in the instants before `settle` held the signals off
        return settle(deployment, late)
    finally:  # a phase that fails, an unexpected error, Ctrl-C and SIGTERM all release the lock, and a signal while it is released is held off
        try:
            while True:
                try:
                    put_back.disarm()
                    break
                except (KeyboardInterrupt, Interrupted):  # fix5, gap 2: a signal that arrives as the deployment is over changes nothing: the code stays the one of the cause, and the lock is released below
                    continue
            with ignoring_signals():
                lock.release()
        finally:
            put_back()


def settle(deployment, exc):
    """The end of a deployment that stopped: the report is saved (`failed`, or `interrupted` for Ctrl-C and the signals: never as good), the warnings are written and the exit code is returned: 1 for a
    failure, 130 for Ctrl-C and 128 + the number of the signal. A signal during all this is held off (fix4, gap 2): the code stays the one of the first cause."""
    with ignoring_signals():
        if isinstance(exc, (KeyboardInterrupt, Interrupted)):
            label, code = ('SIGINT', 130) if isinstance(exc, KeyboardInterrupt) else (signal.Signals(exc.signum).name, 128 + exc.signum)
            deployment.report.update(status='interrupted', interrupted_by=label, failed_phase=deployment.phase)
            headline = f'Kairos interrupted by {label} during {deployment.phase}. No later phase was run.{container_note(deployment.report)} Inspect the current state before retrying; '
            tail = rollback_note(deployment.report)
        else:
            deployment.report.update(status='failed', failed_phase=deployment.phase, error_code=type(exc).__name__,
                                     message=str(exc) if isinstance(exc, DeploymentError) else 'Unexpected failure; inspect the local phase without sharing credentials')
            reason = str(exc) if isinstance(exc, DeploymentError) else 'Unexpected failure.'
            code = 1
            headline = f'Kairos stopped during {deployment.phase}. {reason} No later phase was run.{container_note(deployment.report)} Inspect the current state before retrying; '
            tail = 'credentials are not printed.'
        try:
            if deployment.phase not in ('engine', 'network preflight'):
                deployment.save_report()
        except (OSError, DeploymentError) as error:
            print(f'WARNING: the report could not be saved: {printable(getattr(error, "strerror", None) or str(error))}', file=sys.stderr)
        print(headline + tail, file=sys.stderr)
        if code == 1 and deployment.report.get('command_failure'):
            print(deployment.report['command_failure']['details'], file=sys.stderr)
        for hint in failure_hints(deployment.report, deployment.phase):
            print(hint, file=sys.stderr)
        return code


def install_signal_handlers():
    """SIGTERM and SIGHUP end the deployment like an exception (`Interrupted`, which `main` turns into the `interrupted` report and the exit code 128 + signal), so that the lock is released on the way
    out; returns the function that puts the old handlers back."""
    armed = [True]

    def stop(signum, frame):
        if armed[0]:
            raise Interrupted(signum)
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
        armed[0] = False
        for number, handler in previous.items():
            signal.signal(number, handler)
    put_back.disarm = lambda: armed.__setitem__(0, False)  # the deployment is over: a signal from here on changes nothing, `main` is only releasing the lock
    return put_back


if __name__ == '__main__':
    raise SystemExit(main())
