"""The alerts (T-16, K-03): a webhook of the operator hears about a queue that does not move, a copy or a probe that fails or is late, and a database that is down; and when each one is over.

It is a process of its own (`memory-alerts`, optional), and neither the worker nor the API: it has to be there when those are the ones that fall, and a slow webhook cannot hold them back.
What it already told is in a file of the volume `memory-status`, because the database may be the one that is down. The file has a lock: with two processes, one waits.

Only the environment of this process has the address, which may carry a token: it is never logged, stored or put in an error. The notice carries the closed words of `WHAT`, a time, the
version and the name the operator chose: never a text, a project, a user, an address or a message of an exception.

An alert that keeps quiet is worse than none: each time this module decides not to tell something, there is a reason next to it and a test with that name in `test_alerts.py`."""
import argparse
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import hmac
import json
import math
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
RETRY_FIRST, RETRY_MAX = 30.0, 3600.0  # a webhook that fails is asked again after 30 s, 1 min, 2 min... and then once an hour
CLEAR_SECONDS = 300.0  # it has to be well for this long to be over
REOPEN_SECONDS = 3600.0  # an incident that comes back within this time is told at once, and then it has to be well for this long to be over: no burst, and nothing is kept quiet
DAY = 86400.0
OFTEN = ((3, REOPEN_SECONDS, REOPEN_SECONDS), (5, DAY, DAY/4))  # what falls this many times within these seconds is told, however short each fall is, and then has to be well for the last ones to
# be over. Five in a day may be six hours apart: with less, each of them would be an incident of its own. The restarts of a maintenance are two or three.
FALLS = OFTEN[-1][0]  # those that are remembered
QUEUE_STILL = 600.0  # a queue is stuck if no job has ended well for this long; one that is only old may be catching up
QUEUE_PATIENCE = 21600.0  # but one that never catches up is told after this
HEARTBEAT_FILE = '/tmp/kairos-alerts-heartbeat'  # its date is the beat
HEARTBEAT_MAX_AGE = 240.0  # a turn that sends everything to a webhook that does not answer, plus the wait
MIN_SECRET = 16
MAX_STATE = 65536  # bytes of alerts.json
# kind -> (what the text says, seconds it has to last before it is told)
WHAT = {'database_down': ('the database does not answer', 120.0), 'queue_stuck': ('the jobs of the queue wait for too long', 600.0),
        'backup_failed': ('the last scheduled backup failed', 0.0), 'backup_late': ('the scheduled backup is late', 900.0),
        'probe_failed': ('the round-trip probe fails', 600.0), 'probe_late': ('the round-trip probe is late', 900.0),
        'unreadable': ('the alerts cannot read the queue, the last backup or the last probe', 900.0)}
COMES_AND_GOES = ('database_down', 'probe_failed')  # those of FALLS
PAST = ('since', 'told_at', 'opened_at', 'bad_from', 'bad_since', 'good_from', 'seen_at', 'over_from', 'moved_at')  # dates of an entry
GONE = 'gone'  # nobody watches it any more: it is neither well nor bad


@dataclass(frozen=True)
class AlertSettings:
    url: str | None = field(default=None, repr=False)
    key: bytes | None = field(default=None, repr=False)
    private: bool = False
    name: str = ''
    reminder: float = 86400.0
    threshold: float = 900.0
    unsigned: bool = False  # there is a secret and it cannot be read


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


def settings(environ=None, strict=True):
    """What is not valid is a ValueError. The service (`strict=False`) goes on without what it can do without, and logs it: a typo in the name of the installation does not switch the alerts off."""
    environ = os.environ if environ is None else environ

    def refuse(name, reason, instead):
        if strict:
            raise ValueError(f'{name} {reason}') from None
        observability.log_event('alert_setting_ignored', 'warning', code=name.lower())
        return instead
    choice = environ.get('MEMORY_ALERT_PRIVATE', '').strip()
    if choice not in ('', '0', '1'):
        raise ValueError('MEMORY_ALERT_PRIVATE must be 0 or 1')
    url = _address(environ, choice == '1')
    name = environ.get('MEMORY_ALERT_NAME', '').strip()
    if not re.fullmatch(r'[\w .()-]{0,60}', name):
        name = refuse('MEMORY_ALERT_NAME', 'must have at most 60 letters, digits, spaces, dots, hyphens or brackets', '')
    hours = environ.get('MEMORY_ALERT_REMINDER_HOURS', '').strip() or '24'
    if not re.fullmatch('[0-9]{1,3}', hours, re.ASCII):
        hours = refuse('MEMORY_ALERT_REMINDER_HOURS', 'must be a whole number of hours between 0 and 999', '24')
    key, unsigned, path = None, False, environ.get('MEMORY_ALERT_SECRET_FILE', '').strip()
    if path:
        try:
            key = Path(path).read_bytes().strip() or None  # the signature is optional: the file may be empty or missing
        except FileNotFoundError:
            pass
        except OSError:
            unsigned = True
            refuse('MEMORY_ALERT_SECRET_FILE', 'cannot be read', None)
        if key and len(key) < MIN_SECRET:
            refuse('MEMORY_ALERT_SECRET_FILE', f'must have at least {MIN_SECRET} characters', None)
    return AlertSettings(url, key, choice == '1', name, int(hours)*3600.0, queue_stuck_threshold(environ), unsigned)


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


async def send(settings, body, now, count=1):
    """None if the webhook took it (a 2xx), or `(code, status or None)`, which is logged. No redirect is followed, and the answer counts when its headers come: what follows is not read, so that a
    notice that arrived is not sent again."""
    content = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    headers = {'Content-Type': 'application/json', 'User-Agent': 'Kairos'}
    if settings.key:  # the time is signed too, so that an old notice cannot be sent again
        stamp = str(int(now))
        headers.update({'X-Kairos-Timestamp': stamp, 'X-Kairos-Signature': 'sha256=' + hmac.new(settings.key, stamp.encode() + b'.' + content, hashlib.sha256).hexdigest()})
    status = None
    try:
        async with asyncio.timeout(SEND_SECONDS), egress.client(None, settings.private) as http:
            response = await http.post(settings.url, content=content, headers=headers)
            status = response.status_code
    except Exception as error:
        if status is None:
            name = type(error).__name__  # and never its message, which may have the address
            code = 'egress_refused' if name == 'ProxyError' else 'timeout' if 'Timeout' in name else 'unreachable'
            observability.log_event('alert_failed', 'warning', kind=body['type'], code=code, exc_type=name, count=count)
            return code, None
    if 200 <= status < 300:
        return None
    observability.log_event('alert_failed', 'warning', kind=body['type'], code='http_status', status=status, count=count)
    return 'http_status', status


def open_store(environ=None):
    """The database with short limits: this process asks and leaves."""
    from psycopg.conninfo import make_conninfo
    from .store import Store
    dsn = secret('MEMORY_DSN', required=True) if environ is None else environ['MEMORY_DSN']
    return Store(make_conninfo(dsn, connect_timeout=5, options='-c statement_timeout=5000', keepalives=1, keepalives_idle=5, keepalives_interval=5, keepalives_count=2, tcp_user_timeout=10000))


def valid(entry):
    """An entry of `alerts.json` as this module writes it, or None."""
    if not isinstance(entry, dict):
        return None
    kept = {name: entry.get(name) for name in PAST + ('next_try', 'clear', 'tries', 'moved')}
    falls = entry.get('falls') or []
    if not isinstance(falls, list) or any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value < 1e11 for value in [*(value for value in kept.values() if value is not None), *falls]):
        return None
    opened, told, outbox = entry.get('open') is True, entry.get('told') is True, entry.get('outbox')
    if outbox not in (None, 'firing', 'reminder', 'resolved') or (opened or outbox) and kept['since'] is None or told and kept['told_at'] is None or kept['bad_from'] is not None and kept['bad_since'] is None:
        return None
    if opened != (outbox != 'resolved') if outbox else opened and not told:  # open, and nothing would ever be said of it
        return None
    return dict(kept, open=opened, told=told, outbox=outbox, bad=entry.get('bad') is True, watched=entry.get('watched') is True, falls=sorted(falls)[-FALLS:], good_from=None)


def counted(entry, start, now):
    """The time nobody looked (the machine was off, or slept) counts as one turn: it does not add up to an alert by itself, and it does not start the count again either."""
    gap = now-(entry.get('seen_at') or now)
    return start+gap-TURN_SECONDS if gap > CLEAR_SECONDS else start


def often(falls, now):
    """`(since, clear)` of the widest rule of OFTEN these falls meet, or None."""
    met = [(falls[-count], clear) for count, within, clear in OFTEN if len(falls) >= count and falls[-count] > now-within]
    return met[-1] if met else None


class Monitor:
    """`database()` says whether it answers, and `queue()` how many seconds its oldest job has waited and a count that changes when one ends well (None: it could not be read), or None if it cannot be read."""

    def __init__(self, settings, folder, *, clock=time.time, store=None, database=None, queue=None):
        self.settings, self.folder, self.clock = settings, Path(folder), clock
        self.database = database or (lambda: observability.database_answers(store))
        self.queue = queue or (lambda: observability.queue_progress(store))
        self.entries, self.lock, self.unwritten, self.standby, self.blind = None, None, False, False, ()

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
            found = json.loads((self.folder / 'alerts.json').read_bytes()[:MAX_STATE])
            read = {kind: valid(found[kind]) for kind in WHAT if kind in found}
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError, AttributeError, RecursionError) as error:
            return observability.log_failure('alert_state_unreadable', error, 'warning')
        self.entries = {kind: entry for kind, entry in read.items() if entry}
        if len(self.entries) != len(read):  # that incident is told again, if it goes on
            observability.log_event('alert_state_unreadable', 'warning', code='entry_invalid')

    def save(self):
        try:
            write_atomic(self.folder / 'alerts.json', json.dumps(self.entries, sort_keys=True).encode('ascii'))
            self.unwritten = False
        except OSError as error:
            self.unable(error)

    # ---- what happens ----
    def entry(self, kind):
        return self.entries.setdefault(kind, {'open': False, 'told': False, 'outbox': None})

    def queue_stuck(self, now):
        """Old is not enough: after the machine was off, a restore or a long backfill, the oldest job is days old and the worker is at it. `(since, whether everything could be read)`."""
        read = self.queue()
        if read is None:
            return None, False
        (waited, done), entry = read, self.entry('queue_stuck')
        if done is not None and (entry.get('moved_at') is None or done != entry.get('moved')):
            entry.update(moved=done, moved_at=now)
        if waited <= self.settings.threshold:
            entry['over_from'] = None
            return False, True
        entry['over_from'] = now if entry.get('over_from') is None else counted(entry, entry['over_from'], now)
        if now-entry['over_from'] >= QUEUE_PATIENCE:
            return now-waited, done is not None
        if done is None:  # it is not known whether it moves: neither good nor bad
            return None, False
        return now-waited if now-entry['moved_at'] >= QUEUE_STILL else False, True

    def observe(self):
        """kind -> since when it is bad, False (it is well), None (it cannot be known now) or GONE."""
        if self.entries is None:
            self.load()
        now, found, blind = self.clock(), dict.fromkeys(WHAT), []
        up = self.database()
        found['database_down'] = False if up else now
        if up:
            read = False
            try:
                found['queue_stuck'], read = self.queue_stuck(now)
            except Exception as error:
                observability.log_failure('alert_kind_failed', error, kind='queue_stuck')
                self.entries.pop('queue_stuck', None)
            if not read:
                blind.append('queue')
        for kind in operation_status.KINDS:
            last = operation_status.summary(kind, now, folder=self.folder)
            state = last['state']
            entry = self.entry(kind+'_late')
            if state == 'not_scheduled' and entry.get('watched') and not operation_status.written(kind, folder=self.folder):
                blind.append(kind)  # there was a result and `forget` did not take it away: if its service is dead too, nobody else would say it
                continue
            entry['watched'] = state != 'not_scheduled'
            if state == 'not_scheduled':
                found[kind+'_failed'] = found[kind+'_late'] = GONE
            elif state == 'unknown':
                blind.append(kind)
            else:
                found[kind+'_late'] = last['late_since'] if state == 'late' else False
                found[kind+'_failed'] = None if state == 'late' else last['failing_since'] or now if state == 'failed' else False  # one that is late has its own alert
        if not up:
            found['probe_failed'] = None  # it fails because of the database, which already has its alert
        found['unreadable'] = now if blind else False
        for name in blind:
            if name not in self.blind:
                observability.log_event('alert_check_unreadable', 'warning', reason=name)
        self.blind = blind
        return found

    def decide(self, kind, since, now):
        """One look at a kind. `outbox` is what has to be told."""
        entry = self.entry(kind)
        for name in PAST:  # the clock was ahead when it was written: a date of the future would keep quiet until it comes
            if (entry.get(name) or 0) > now:
                entry[name] = now
        entry['falls'] = [at for at in entry.get('falls') or [] if now-DAY < at <= now]
        entry['next_try'] = min(entry.get('next_try') or 0, now+RETRY_MAX)
        entry['clear'] = min(entry.get('clear') or CLEAR_SECONDS, OFTEN[-1][2])
        if entry.get('bad_from') is not None:
            entry['bad_from'] = counted(entry, entry['bad_from'], now)
        if since is GONE:
            entry.update(open=False, told=False, outbox=None, bad=False, bad_from=None, good_from=None, falls=[])
        elif since is None:
            entry['good_from'] = None  # it does not count as well, and what was counted stays
        elif since is False:
            entry['bad'] = False
            if entry.get('good_from') is None:
                entry['good_from'] = now
            if now-entry['good_from'] >= (entry['clear'] if entry['open'] else CLEAR_SECONDS):  # one good look among bad ones takes nothing away
                entry['bad_from'] = None
                if entry['open']:
                    entry.update(open=False, outbox='resolved', next_try=now, tries=0)  # also if nobody took the first notice: this is the only one they will have
        else:
            if kind in COMES_AND_GOES and not entry.get('bad'):
                entry['falls'] = entry['falls'][1-FALLS:] + [now]
            entry.update(bad=True, good_from=None)
            pattern = often(entry['falls'], now)
            if entry['open']:
                if pattern:
                    entry['clear'] = max(entry['clear'], pattern[1])
                if self.settings.reminder and entry['told'] and not entry['outbox'] and now-entry['told_at'] >= self.settings.reminder:
                    entry.update(outbox='reminder', next_try=now, tries=0)
            else:
                if entry.get('bad_from') is None:
                    entry.update(bad_from=now, bad_since=since)
                if now-entry['bad_from'] >= WHAT[kind][1] or pattern:
                    again = entry.get('opened_at') is not None and now-entry['opened_at'] < REOPEN_SECONDS
                    since, clear = pattern or (now, REOPEN_SECONDS if again else CLEAR_SECONDS)
                    entry.update(open=True, told=False, outbox='firing', since=min(entry['bad_since'], since, now), opened_at=now, clear=clear, bad_from=None, next_try=now, tries=0)
        entry['seen_at'] = now if entry.get('bad_from') is not None or entry.get('over_from') is not None else None

    async def deliver(self, kind, now):
        entry = self.entry(kind)
        if not entry['outbox'] or now < (entry.get('next_try') or 0):
            return False
        tries = int(entry.get('tries') or 0)
        if await send(self.settings, notice(self.settings, kind, entry['outbox'], entry['since']), now, tries+1) is None:
            observability.log_event('alert_sent', kind=kind, outcome=entry['outbox'])
            entry.update(told=entry['outbox'] != 'resolved', told_at=now, outbox=None, tries=0)
        else:
            entry.update(tries=tries+1, next_try=now+min(RETRY_MAX, RETRY_FIRST*2**min(tries, 10)))
        return True

    async def turn(self):
        if not self.own():
            return
        if self.entries is None:
            self.load()
        now, before, failed = self.clock(), json.dumps(self.entries, sort_keys=True), None
        for kind, since in self.observe().items():  # what is known of a kind may make the code fail: that one begins again, and the others go on
            try:
                self.decide(kind, since, now)
            except Exception as error:
                failed = error
                observability.log_failure('alert_kind_failed', error, kind=kind)
                self.entries.pop(kind, None)
        if json.dumps(self.entries, sort_keys=True) != before:
            self.save()
        for kind in WHAT:
            try:
                sent = await self.deliver(kind, now)
            except Exception as error:
                sent, failed = True, error
                observability.log_failure('alert_kind_failed', error, kind=kind)
                self.entries.pop(kind, None)
            if sent:
                self.save()  # at once: a restart must not repeat it
        if failed:
            raise failed  # the others were told, and the container is not healthy


def beat():
    try:
        Path(HEARTBEAT_FILE).touch()
    except OSError as error:
        observability.log_failure('alerts_heartbeat_failed', error, 'warning')


def healthy(now=None):
    try:
        return abs((time.time() if now is None else now) - os.stat(HEARTBEAT_FILE).st_mtime) < HEARTBEAT_MAX_AGE  # one of the future is of a clock that was wrong
    except OSError:
        return False


def run(settings, folder, stopping):
    monitor = Monitor(settings, folder, store=open_store()) if settings.url else None
    observability.log_event('alerts_started' if monitor else 'alerts_disabled')
    well = beat if not (monitor and settings.unsigned) else lambda: None  # the notices go out without the signature that was asked for: Docker shows it as unhealthy
    well()
    try:
        while not stopping.is_set():
            try:
                if monitor:
                    asyncio.run(monitor.turn())
                well()  # turns that fail one after another are not healthy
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
        chosen = settings(strict=options.command != 'run')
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
