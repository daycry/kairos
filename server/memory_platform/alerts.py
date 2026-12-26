"""The alerts (T-16, K-03): a webhook of the operator hears about a queue that does not move, a copy or a probe that fails or is late, and a database that is down; and when each one is over.

It is a process of its own (`memory-alerts`, optional), and neither the worker nor the API: it has to be there when those are the ones that fall, and a slow webhook cannot hold them back.
What it already told is in a file of the volume `memory-status`, because the database may be the one that is down. The file has a lock: with two processes, one waits.

Only the environment of this process has the address, which may carry a token: it is never logged, stored or put in an error. The notice carries the closed words of `WHAT`, a time, the
version and the name the operator chose: never a text, a project, a user, an address or a message of an exception."""
import argparse
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import signal
import threading
import time
from urllib.parse import urlsplit

try:
    import fcntl
except ImportError:  # Windows: the container is Linux; a developer's host runs without the lock
    fcntl = None

from . import egress, observability, operation_status
from .backup import write_atomic
from .config import secret
from .egress_proxy import allowed_hosts
from .probe import queue_stuck_threshold

TURN_SECONDS = 30.0  # between two looks
SEND_SECONDS = 15.0  # the whole request, answer included
ANSWER_BYTES = 4096  # of the answer that are read; what it says is not used
RETRY_FIRST, RETRY_MAX = 30.0, 3600.0  # a webhook that fails is asked again after 30 s, 1 min, 2 min... and then once an hour
CLEAR_SECONDS = 300.0  # it has to be well for this long to be over
REOPEN_SECONDS = 3600.0  # between two incidents of the same kind that are told: something that comes and goes makes at most one an hour
HEARTBEAT_FILE = '/tmp/kairos-alerts-heartbeat'  # its date is the beat
HEARTBEAT_MAX_AGE = 240.0  # a turn that sends everything to a webhook that does not answer, plus the wait
MIN_SECRET = 16
# kind -> (what the text says, seconds it has to last before it is told). The queue and the late ones already waited for a limit of their own.
WHAT = {'database_down': ('the database does not answer', 120.0), 'queue_stuck': ('the job queue does not move', 0.0),
        'backup_failed': ('the last scheduled backup failed', 0.0), 'backup_late': ('the scheduled backup is late', 900.0),
        'probe_failed': ('the round-trip probe fails', 600.0), 'probe_late': ('the round-trip probe is late', 900.0)}
GONE = 'gone'  # nobody watches it any more: it is neither well nor bad


@dataclass(frozen=True)
class AlertSettings:
    url: str | None = field(default=None, repr=False)
    key: bytes | None = field(default=None, repr=False)
    private: bool = False
    name: str = ''
    reminder: float = 86400.0
    threshold: float = 900.0


def _address(environ, private):
    """The address, or None when there is none. A refusal names the variable and never its value."""
    url = environ.get('MEMORY_ALERT_WEBHOOK_URL', '').strip()
    if not url:
        return None
    try:
        parts, port = urlsplit(url), urlsplit(url).port
        valid = bool(re.fullmatch(r'[!-~]{1,2048}', url) and parts.hostname and parts.username is None and parts.password is None and not parts.fragment)
    except ValueError:
        valid = False
    if not valid:
        raise ValueError('MEMORY_ALERT_WEBHOOK_URL must be an address without spaces, user or fragment') from None
    if private:
        if parts.scheme not in ('http', 'https'):
            raise ValueError('MEMORY_ALERT_WEBHOOK_URL must begin with https:// or http://')
        return url
    if parts.scheme != 'https' or port not in (None, 443):
        raise ValueError('MEMORY_ALERT_WEBHOOK_URL must begin with https:// and use port 443 (docker-compose.alert-private.yml is for a private network)')
    try:
        allowed_hosts(parts.hostname)
    except ValueError:
        raise ValueError('MEMORY_ALERT_WEBHOOK_URL must have a host name, not an IP address') from None
    if environ.get('MEMORY_ALERT_WEBHOOK_HOST', '').strip().lower() != parts.hostname:
        raise ValueError('MEMORY_ALERT_WEBHOOK_HOST must be the host of the address: memory-egress only lets that one out')
    return url


def _key(environ):
    path = environ.get('MEMORY_ALERT_SECRET_FILE', '').strip()
    if not path:
        return None
    try:
        key = Path(path).read_bytes().strip()
    except FileNotFoundError:
        return None  # the signature is optional
    except OSError:
        raise ValueError('MEMORY_ALERT_SECRET_FILE cannot be read') from None
    if not key:
        return None
    if len(key) < MIN_SECRET:
        raise ValueError(f'MEMORY_ALERT_SECRET_FILE must have at least {MIN_SECRET} characters')
    return key


def settings(environ=None):
    environ = os.environ if environ is None else environ
    choice = environ.get('MEMORY_ALERT_PRIVATE', '').strip()
    if choice not in ('', '0', '1'):
        raise ValueError('MEMORY_ALERT_PRIVATE must be 0 or 1')
    name = environ.get('MEMORY_ALERT_NAME', '').strip()
    if not re.fullmatch(r'[\w .()-]{0,60}', name):
        raise ValueError('MEMORY_ALERT_NAME must have at most 60 letters, digits, spaces, dots, hyphens or brackets')
    text = environ.get('MEMORY_ALERT_REMINDER_HOURS', '').strip() or '24'
    if not re.fullmatch('[0-9]{1,3}', text, re.ASCII):
        raise ValueError('MEMORY_ALERT_REMINDER_HOURS must be a whole number of hours between 0 and 999')
    return AlertSettings(_address(environ, choice == '1'), _key(environ), choice == '1', name, int(text)*3600.0, queue_stuck_threshold(environ))


def version():
    try:
        return (Path(__file__).resolve().parents[1] / 'VERSION').read_text(encoding='ascii').strip() or 'unknown'
    except (OSError, ValueError):
        return 'unknown'


def instant(seconds):
    return datetime.fromtimestamp(int(seconds), timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def notice(settings, kind, state, since):
    """The body. `text` is the same in a sentence: it is the field that Slack and those that copy its webhooks show."""
    since, name = instant(since), f' ({settings.name})' if settings.name else ''
    if kind == 'test':
        text = f'Kairos{name}: test alert. Alerts reach you here.'
    elif state == 'resolved':
        text = f'Kairos{name}: solved: {WHAT[kind][0]} (it began at {since}).'
    else:
        text = f"Kairos{name}: {WHAT[kind][0]}, since {since}{' (reminder)' if state == 'reminder' else ''}."
    body = {'type': kind, 'state': state, 'since': since, 'version': version(), 'text': text}
    return dict(body, installation=settings.name) if settings.name else body


async def send(settings, body, now):
    """None if the webhook took it (a 2xx), or `(code, status or None, type of the exception or None)`. No redirect is followed and the answer is not looked at."""
    content = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    headers = {'Content-Type': 'application/json', 'User-Agent': 'Kairos'}
    if settings.key:  # the time is signed too, so that an old notice cannot be sent again
        stamp = str(int(now))
        headers.update({'X-Kairos-Timestamp': stamp, 'X-Kairos-Signature': 'sha256=' + hmac.new(settings.key, stamp.encode() + b'.' + content, hashlib.sha256).hexdigest()})
    status = None
    try:
        async with asyncio.timeout(SEND_SECONDS), egress.client(ANSWER_BYTES, settings.private) as http:
            response = await http.post(settings.url, content=content, headers=headers)
        status = response.status_code
    except Exception as error:  # its message may have the address
        status, name = getattr(error, 'status', None), type(error).__name__
        if status is None:
            return 'egress_refused' if name == 'ProxyError' else 'timeout' if 'Timeout' in name else 'unreachable', None, name
    return None if 200 <= status < 300 else ('http_status', status, None)


def open_store(environ=None):
    """The database with short limits: this process asks and leaves."""
    from psycopg.conninfo import make_conninfo
    from .store import Store
    dsn = secret('MEMORY_DSN', required=True) if environ is None else environ['MEMORY_DSN']
    return Store(make_conninfo(dsn, connect_timeout=5, options='-c statement_timeout=5000', keepalives=1, keepalives_idle=5, keepalives_interval=5, keepalives_count=2, tcp_user_timeout=10000))


class Monitor:
    """`database()` says whether it answers and `queue()` how many seconds its oldest job has waited (None: it could not be read)."""

    def __init__(self, settings, folder, *, clock=time.time, store=None, database=None, queue=None):
        self.settings, self.folder, self.clock = settings, Path(folder), clock
        self.database = database or (lambda: observability.database_answers(store))
        self.queue = queue or (lambda: observability.oldest_pending_seconds(store))
        self.entries, self.lock, self.unwritten, self.standby = None, None, False, False

    # ---- what is told survives a restart, and only one process tells it ----
    def own(self):
        """Whether this process is the one that alerts. Without a place to write (or without locks) it goes on: an alert twice is better than none."""
        if self.lock or fcntl is None:
            return True
        try:
            file = open(self.folder / 'alerts.lock', 'a')
        except OSError as error:
            self.unable(error)
            return True
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            file.close()
            if not self.standby:
                self.standby = True
                observability.log_event('alerts_standby')
            return False
        self.lock, self.standby, self.entries = file, False, None
        return True

    def close(self):
        if self.lock:
            self.lock.close()
            self.lock = None

    def unable(self, error):
        if not self.unwritten:
            self.unwritten = True
            observability.log_failure('alert_state_failed', error)

    def load(self):
        self.entries = {}
        try:
            found = json.loads((self.folder / 'alerts.json').read_text(encoding='utf-8'))
            for kind in WHAT:
                entry = found.get(kind, {})
                times = {name: float(entry[name]) for name in ('since', 'told_at', 'opened_at', 'next_try', 'tries') if entry.get(name) is not None}
                if (entry.get('open') or entry.get('outbox')) and 'since' not in times or entry.get('told') and 'told_at' not in times:
                    raise ValueError('incomplete')
                self.entries[kind] = dict(times, open=entry.get('open') is True, told=entry.get('told') is True, outbox=entry.get('outbox') if entry.get('outbox') in ('firing', 'reminder', 'resolved') else None)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError) as error:
            self.entries = {}
            observability.log_failure('alert_state_unreadable', error, 'warning')

    def save(self):
        try:
            write_atomic(self.folder / 'alerts.json', json.dumps(self.entries, sort_keys=True).encode('ascii'))
            self.unwritten = False
        except OSError as error:
            self.unable(error)

    # ---- what happens ----
    def observe(self):
        """kind -> since when it is bad, False (it is well), None (it cannot be known now) or GONE."""
        now, found = self.clock(), dict.fromkeys(WHAT)
        found['database_down'] = False if (up := self.database()) else now
        waited = self.queue() if up else None
        if waited is not None:
            found['queue_stuck'] = now-waited if waited > self.settings.threshold else False
        for kind in operation_status.KINDS:
            last = operation_status.summary(kind, now, folder=self.folder)
            state = last['state']
            if state == 'not_scheduled':
                found[kind+'_failed'] = found[kind+'_late'] = GONE
            elif state != 'unknown':
                found[kind+'_late'] = last['late_since'] if state == 'late' else False
                found[kind+'_failed'] = None if state == 'late' else last['failing_since'] or now if state == 'failed' else False
        if not up:
            found['probe_failed'] = None  # it fails because of the database, which already has its alert
        return found

    def decide(self, kind, since, now):
        """One look at a kind. `outbox` is what has to be told."""
        entry = self.entries.setdefault(kind, {'open': False, 'told': False, 'outbox': None})
        if since is GONE:
            entry.update(open=False, told=False, outbox=None, bad_from=None, good_from=None)
        elif since is None:
            entry['good_from'] = None
            if not entry['open']:
                entry['bad_from'] = None
        elif since is False:
            entry['bad_from'] = None
            if entry['open']:
                if entry.get('good_from') is None:
                    entry['good_from'] = now
                if now-entry['good_from'] >= CLEAR_SECONDS:
                    entry.update(open=False, good_from=None, outbox='resolved' if entry['told'] else None, next_try=now, tries=0)
        else:
            entry['good_from'] = None
            if entry['open']:
                if self.settings.reminder and entry['told'] and not entry['outbox'] and now-entry['told_at'] >= self.settings.reminder:
                    entry.update(outbox='reminder', next_try=now, tries=0)
                return
            if entry.get('bad_from') is None:
                entry.update(bad_from=now, bad_since=since)
            if now-entry['bad_from'] >= WHAT[kind][1] and now-entry.get('opened_at', 0) >= REOPEN_SECONDS:
                entry.update(open=True, told=False, outbox='firing', since=min(entry['bad_since'], now), opened_at=now, bad_from=None, next_try=now, tries=0)

    async def deliver(self, kind, now):
        entry = self.entries[kind]
        if not entry['outbox'] or now < entry.get('next_try', 0):
            return False
        problem = await send(self.settings, notice(self.settings, kind, entry['outbox'], entry['since']), now)
        if problem is None:
            observability.log_event('alert_sent', kind=kind, outcome=entry['outbox'])
            entry.update(told=entry['outbox'] != 'resolved', told_at=now, outbox=None, tries=0)
        else:
            tries = int(entry.get('tries', 0))
            entry.update(tries=tries+1, next_try=now+min(RETRY_MAX, RETRY_FIRST*2**min(tries, 10)))
            observability.log_event('alert_failed', 'warning', kind=kind, code=problem[0], status=problem[1], exc_type=problem[2], count=tries+1)
        return True

    async def turn(self):
        if not self.own():
            return
        if self.entries is None:
            self.load()
        now, before = self.clock(), json.dumps(self.entries, sort_keys=True)
        for kind, since in self.observe().items():
            self.decide(kind, since, now)
        if json.dumps(self.entries, sort_keys=True) != before:
            self.save()
        for kind in WHAT:
            if await self.deliver(kind, now):
                self.save()  # at once: a restart must not repeat it


def beat():
    try:
        Path(HEARTBEAT_FILE).touch()
    except OSError as error:
        observability.log_failure('alerts_heartbeat_failed', error, 'warning')


def healthy(now=None):
    try:
        return (time.time() if now is None else now) - os.stat(HEARTBEAT_FILE).st_mtime < HEARTBEAT_MAX_AGE
    except OSError:
        return False


def run(settings, folder, stopping):
    monitor = Monitor(settings, folder, store=open_store()) if settings.url else None
    observability.log_event('alerts_started' if monitor else 'alerts_disabled')
    try:
        while not stopping.is_set():
            beat()
            if monitor:
                try:
                    asyncio.run(monitor.turn())
                except Exception as error:  # the one that watches does not fall
                    observability.log_failure('alerts_turn_failed', error)
            stopping.wait(TURN_SECONDS)
    finally:
        if monitor:
            monitor.close()


def main(arguments=None):
    parser = argparse.ArgumentParser(prog='memory_platform.alerts')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('run', help='Watch and tell: the service memory-alerts')
    commands.add_parser('test', help='Send one test notice to the webhook; exit 1 with alert_test_failed if it did not take it')
    commands.add_parser('health', help='The healthcheck of the service')
    forget = commands.add_parser('forget', help='Take away the last result of a service that was retired on purpose, so that it is not late for ever')
    forget.add_argument('kind', choices=operation_status.KINDS)
    options = parser.parse_args(arguments)
    if options.command == 'health':
        raise SystemExit(0 if healthy() else 1)
    if options.command == 'forget':
        return print(json.dumps({'status': 'forgotten', 'was_there': operation_status.forget(options.kind)}, sort_keys=True))
    observability.configure_logging()
    try:
        chosen = settings()
    except ValueError as error:  # it names the variable, never its value
        raise SystemExit(f'alert_setting_invalid: {error}') from None
    if options.command == 'test':
        if not chosen.url:
            raise SystemExit('alerts_disabled: MEMORY_ALERT_WEBHOOK_URL has no value')
        now = time.time()
        problem = asyncio.run(send(chosen, notice(chosen, 'test', 'test', now), now))
        if problem:
            raise SystemExit(f'alert_test_failed: code={problem[0]}' + (f' http_status={problem[1]}' if problem[1] else ''))
        return print(json.dumps({'status': 'sent', 'signed': chosen.key is not None}, sort_keys=True))
    stopping = threading.Event()
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: stopping.set())
    run(chosen, os.environ.get('MEMORY_STATUS_DIR', '').strip() or '/status', stopping)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:  # a message about the connection may have the password
        raise SystemExit(f'alerts_failed: {type(error).__name__}') from None
