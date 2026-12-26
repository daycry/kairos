"""How the last scheduled copy and the last probe ended (T-16, K-03): one small file for each in the volume `memory-status`, which `memory-backup` and `memory-probe` write, and the portal
(read-only) and `memory-alerts` read.

A file and not a table: a copy that fails because the database is down has to be written somewhere else. And not the `.prom` files of `memory-backups`: that volume has the copies and the key of
the probe, which neither the API nor the alerts may see. Only times and one closed word are kept, never a message.

Without MEMORY_STATUS_DIR (the quick package, a command by hand) nothing is written and there is nothing to read: `not_scheduled`, which is not a failure."""
import json
import math
import os
from pathlib import Path
import re
import time

from . import observability
from .backup import write_atomic

KINDS = ('backup', 'probe')
TIMES = ('interval_seconds', 'late_after', 'started_at', 'last_run_at', 'last_success_at', 'failing_since')
MAX_BYTES = 4096
AHEAD = 60.0  # a date later than this was written with a clock that was wrong: it is not known what happened, and it is never good news
WORD = re.compile(r'[a-z][a-z_]{0,59}')


def _path(kind, folder):
    folder = os.environ.get('MEMORY_STATUS_DIR', '').strip() if folder is None else folder
    return Path(folder) / f'{kind}.json' if folder else None


def _read(path):
    """What the file has; {} without one, or after `forget`. ValueError if it is not what this module writes."""
    try:
        with open(path, 'rb') as file:
            raw = file.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return {}
    if len(raw) > MAX_BYTES:
        raise ValueError('too long')
    found = json.loads(raw)
    if not isinstance(found, dict):
        raise ValueError('not an object')
    if found.get('forgotten') is True:
        return {}
    kept = {name: found[name] for name in TIMES if found.get(name) is not None}
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value < 1e11 for value in kept.values()):
        raise ValueError('not a time')
    code = found.get('code')
    return dict(kept, ok=found.get('ok') is True, code=code if isinstance(code, str) and WORD.fullmatch(code) else None)


def _write(kind, folder, change):
    """A failure is logged and stops nobody: neither the copy nor the probe depend on this."""
    path = _path(kind, folder)
    if path is None:
        return
    try:
        try:
            found = _read(path)
        except (ValueError, RecursionError):
            found = {}
        write_atomic(path, json.dumps(dict(found, **change), sort_keys=True).encode('ascii'), 0o644)
    except OSError as error:
        observability.log_failure('operation_status_failed', error, 'warning', reason=kind)


def _before(kind, folder, now):
    """What was written, without the dates of the future."""
    path = _path(kind, folder)
    try:
        return {name: value for name, value in (_read(path) if path else {}).items() if name not in TIMES[2:] or value <= now+AHEAD}
    except (OSError, ValueError, RecursionError):
        return {}


def started(kind, interval, late_after, *, now=None, folder=None):
    """A service that repeats `kind` begins: one run each `interval` seconds, which is late when `late_after` have gone by without another. A start is only written the first time, so that a
    service that dies in each start is late too."""
    now = time.time() if now is None else now
    _write(kind, folder, {'interval_seconds': interval, 'late_after': late_after, 'started_at': _before(kind, folder, now).get('started_at', now)})


def finished(kind, ok, code=None, *, now=None, folder=None):
    now = time.time() if now is None else now
    if ok:
        return _write(kind, folder, {'ok': True, 'code': None, 'last_run_at': now, 'last_success_at': now, 'failing_since': None})
    before = _before(kind, folder, now)
    return _write(kind, folder, {'ok': False, 'code': code if isinstance(code, str) and WORD.fullmatch(code) else 'failed', 'last_run_at': now, 'last_success_at': before.get('last_success_at'),
                                 'failing_since': before.get('failing_since', now)})


def forget(kind, *, folder=None):
    """For a service that was retired on purpose: without this it would be late for ever. Says whether there was something. It leaves a mark, because a file that is just
    not there may have been lost, and the alerts say so."""
    path = _path(kind, folder)
    if path is None:
        return False
    try:
        there = bool(_read(path))
    except (ValueError, RecursionError):
        there = True
    write_atomic(path, b'{"forgotten": true}', 0o644)
    return there


def written(kind, *, folder=None):
    """Whether there is a file, also the mark of `forget`."""
    path = _path(kind, folder)
    return path is not None and path.exists()


def summary(kind, now=None, *, folder=None):
    """`state`: `not_scheduled` (nothing repeats it and nobody ran it), `waiting` (the first one has not ended), `ok`, `failed`, `late` (it should have ended again) or `unknown` (the file
    cannot be read, or its date is in the future). The times are seconds of the epoch."""
    now = time.time() if now is None else now
    answer = {'state': 'not_scheduled', 'interval_seconds': None, 'last_run_at': None, 'last_success_at': None, 'failing_since': None, 'late_since': None, 'code': None}
    path = _path(kind, folder)
    if path is None:
        return answer
    try:
        found = _read(path)
    except (OSError, ValueError, RecursionError):
        return dict(answer, state='unknown')
    if not found:
        return answer
    answer.update({name: found.get(name) for name in ('interval_seconds', 'last_run_at', 'last_success_at', 'failing_since', 'code')})
    since = found.get('last_run_at', found.get('started_at'))
    if since is None or since > now+AHEAD:
        return dict(answer, state='unknown', last_run_at=None, last_success_at=None)
    if 'late_after' in found and now-since > found['late_after']:
        return dict(answer, state='late', late_since=since+found['late_after'])
    return dict(answer, state='waiting' if 'last_run_at' not in found else 'ok' if found['ok'] else 'failed')
