"""T-16 (K-03): the alerts by webhook. The receiver is an HTTP server of this process at 127.0.0.1, and the clock is injected: nothing here waits or leaves the machine."""
import asyncio
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
import hashlib
import hmac
import io
import json
import logging
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

import yaml

from memory_platform import alerts, observability, operation_status
from memory_platform.store import Store
from memory_platform.tests.cimd_stub import HOST, CimdHost

ROOT = Path(__file__).resolve().parents[3]
TOKEN = 'T0KEN-of-the-address'
MINUTE, HOUR = 60.0, 3600.0
START = 1_800_000_000.0
DSN = os.environ.get('MEMORY_TEST_DSN')


class Receiver:
    """`statuses`: what it answers to each request, 200 when there are no more."""

    def __init__(self):
        self.received, self.statuses, self.wait, self.wait_after, self.body = [], [], 0, 0, b'ok'
        receiver = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                content = self.rfile.read(int(self.headers['Content-Length']))
                receiver.received.append((self.path, dict(self.headers), content))
                time.sleep(receiver.wait)
                status = receiver.statuses.pop(0) if receiver.statuses else 200
                try:
                    self.send_response(status)
                    if status in (301, 302, 307, 308):
                        self.send_header('Location', receiver.url + '/elsewhere')
                    self.end_headers()
                    self.wfile.flush()
                    time.sleep(receiver.wait_after)
                    self.wfile.write(receiver.body)
                except OSError:
                    pass  # the sender did not wait

            def log_message(self, *args):
                pass
        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    @property
    def notices(self):
        return [(body['type'], body['state']) for body in (json.loads(content) for _, _, content in self.received)]


class AlertsFixture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.receiver = Receiver()
        self.addCleanup(self.receiver.close)
        self.log = io.StringIO()
        observability.configure_logging(self.log, 'DEBUG')
        self.addCleanup(observability.remove_logging)
        self.environment = {'MEMORY_ALERT_WEBHOOK_URL': f'{self.receiver.url}/services/{TOKEN}?key={TOKEN}', 'MEMORY_ALERT_PRIVATE': '1', 'MEMORY_STATUS_DIR': str(self.folder)}
        self.now, self.up, self.oldest, self.idle = START, True, 0.0, 0.0

    def monitor(self, **environment):
        return alerts.Monitor(alerts.settings(dict(self.environment, **environment)), self.folder, clock=lambda: self.now, database=lambda: self.up() if callable(self.up) else self.up,
                              queue=lambda: None if self.oldest is None else (self.oldest, self.done()))

    def done(self):
        """The count of ended jobs: it changes at each look if the worker is at it (`idle` is short), and None if it could not be read."""
        return None if self.idle == 'unread' else self.now if self.oldest and self.idle is not None and self.idle < 10*MINUTE else 7.0

    def turns(self, monitor, seconds, step=30.0):
        """The turns of that time, as the loop makes them."""
        async def go():
            end = self.now + seconds
            while self.now < end:
                self.now += step
                await monitor.turn()
        asyncio.run(go())
        return self.receiver.notices


class IncidentTests(AlertsFixture):
    def test_a_database_that_falls_is_told_once_and_so_is_its_recovery(self):
        monitor = self.monitor()
        self.assertEqual(self.turns(monitor, 10*MINUTE), [])
        self.up = False
        self.assertEqual(self.turns(monitor, 1*MINUTE), [], 'a restart of PostgreSQL is not an incident')
        self.assertEqual(self.turns(monitor, 5*HOUR), [('database_down', 'firing')])
        self.up = True
        self.assertEqual(self.turns(monitor, 1*HOUR), [('database_down', 'firing'), ('database_down', 'resolved')])

    def test_a_file_that_is_not_understood_does_not_stop_the_alerts(self):
        self.up = False
        for text in ('{', '[]', '[' * 100_000, '{"database_down": 3}', *('{"database_down": {"open": true, "told": false, "outbox": "firing", "since": %s}}' % value for value in ('Infinity', 'NaN', '-1', '1e300', 'true')),
                     '{"database_down": {"open": true, "since": 1, "told": true, "told_at": Infinity}}', '{"database_down": {"falls": 3}}', '{"database_down": {"falls": ["x"]}}', '{"database_down": {"open": true}}', '{"database_down": {"open": true, "since": 1}}', '{"database_down": {"open": true, "since": 1, "outbox": "resolved"}}', '{"database_down": {"bad_from": 1800000000}}',
                     '{"database_down": {"open": false, "since": 1, "outbox": "reminder"}}', '{"database_down": {"open": true, "since": 1, "told": true}}', '{"database_down": {"open": true, "since": "x"}}'):
            with self.subTest(text=text[:120]):
                (self.folder / 'alerts.json').write_text(text, encoding='ascii')
                self.receiver.received.clear()
                monitor = self.monitor()
                self.assertEqual(self.turns(monitor, 5*MINUTE), [('database_down', 'firing')])
                monitor.close()

    def test_a_reminder_each_day_or_none(self):
        self.up = False
        monitor = self.monitor()
        self.assertEqual(self.turns(monitor, 50*HOUR, 300.0), [('database_down', 'firing')] + [('database_down', 'reminder')]*2)
        self.receiver.received.clear()
        monitor.close()
        (self.folder / 'alerts.json').unlink()
        self.assertEqual(self.turns(self.monitor(MEMORY_ALERT_REMINDER_HOURS='0'), 50*HOUR, 300.0), [('database_down', 'firing')])

    def test_something_that_comes_and_goes_makes_no_burst(self):
        monitor = self.monitor()
        for _ in range(24):  # eight hours: ten minutes down, ten minutes up
            self.up = False
            self.turns(monitor, 10*MINUTE)
            self.up = True
            self.turns(monitor, 10*MINUTE)
        self.assertEqual(self.receiver.notices, [('database_down', 'firing'), ('database_down', 'resolved'), ('database_down', 'firing')], 'the second time it is not over until it has been well for an hour')
        self.assertEqual(self.turns(monitor, 5*HOUR + 45*MINUTE)[3:], [], 'five times in a day: six hours')
        self.assertEqual(self.turns(monitor, 10*MINUTE)[3:], [('database_down', 'resolved')])

    def falls(self, every, lasts, seconds):
        """A database that is down `lasts` seconds at the end of each `every`."""
        start = self.now
        self.up = lambda: (self.now-start) % every < every-lasts
        return self.turns(self.monitor(), seconds)

    def test_a_database_that_falls_a_few_times_a_day_is_told_without_a_burst(self):
        for every, lasts in ((31*MINUTE, 90), (45*MINUTE, 30), (62*MINUTE, 90), (4*HOUR, 60)):
            with self.subTest(every=every, lasts=lasts):
                self.now = START
                self.receiver.received.clear()
                notices = self.falls(every, lasts, 26*HOUR)
                self.assertEqual(notices[0], ('database_down', 'firing'))
                self.assertNotIn(('database_down', 'resolved'), notices)
                self.assertLessEqual(len(notices), 2, 'one, and the reminder of the day')
                (self.folder / 'alerts.json').unlink()

    def test_long_falls_each_hour_do_not_make_a_burst(self):
        notices = self.falls(62*MINUTE, 150, 24*HOUR)
        self.assertLessEqual(len(notices), 9, 'four that end, and the fifth, which goes on')
        self.assertEqual(notices[-1], ('database_down', 'firing'))

    def test_a_day_of_falls_is_over_after_six_hours_and_the_next_one_is_told_at_once(self):
        self.falls(45*MINUTE, 30, 5*HOUR)
        self.receiver.received.clear()
        monitor, self.up = self.monitor(), True
        self.assertEqual(self.turns(monitor, 5*HOUR), [])
        self.assertEqual(self.turns(monitor, 2*HOUR), [('database_down', 'resolved')])
        self.up = False
        self.assertEqual(self.turns(monitor, 30), [('database_down', 'resolved'), ('database_down', 'firing')])

    def test_the_restarts_of_a_maintenance_are_not_told(self):
        for restarts, apart in ((2, 6*MINUTE), (3, 35*MINUTE), (3, 2*HOUR)):
            with self.subTest(restarts=restarts, apart=apart):
                monitor = self.monitor()
                for _ in range(restarts):
                    self.up = False
                    self.turns(monitor, 60)
                    self.up = True
                    self.turns(monitor, apart)
                self.assertEqual(self.turns(monitor, 12*HOUR, 120.0), [])
                monitor.close()
                (self.folder / 'alerts.json').unlink()

    def test_a_probe_that_fails_a_few_times_a_day_is_told(self):
        monitor = self.monitor()
        for _ in range(5):
            operation_status.finished('probe', False, 'timeout', now=self.now, folder=self.folder)
            self.turns(monitor, 5*MINUTE)
            operation_status.finished('probe', True, now=self.now, folder=self.folder)
            self.turns(monitor, 2*HOUR)
        self.assertEqual(self.receiver.notices, [('probe_failed', 'firing')])

    def test_one_kind_that_breaks_does_not_silence_the_others(self):
        self.up, decide = False, alerts.Monitor.decide

        def broken(monitor, kind, since, now):
            if kind in ('backup_late', 'unreadable'):
                raise RuntimeError
            decide(monitor, kind, since, now)
        monitor = self.monitor()
        with patch.object(alerts.Monitor, 'decide', broken):
            for _ in range(10):
                with self.assertRaises(RuntimeError):  # `run` logs it and does not beat
                    self.turns(monitor, 30)
        self.assertEqual(self.receiver.notices, [('database_down', 'firing')])
        self.assertIn('"kind":"backup_late"', self.log.getvalue())

    def test_a_queue_that_breaks_does_not_silence_the_others(self):
        self.up, monitor = True, self.monitor()
        monitor.queue = lambda: 3
        operation_status.finished('backup', False, 'x', now=self.now, folder=self.folder)
        self.assertEqual(self.turns(monitor, 30*MINUTE), [('backup_failed', 'firing'), ('unreadable', 'firing')])

    def test_a_result_that_is_lost_with_its_service_dead_is_told(self):
        for name in ('backup', 'probe'):
            with self.subTest(name):
                self.receiver.received.clear()
                operation_status.started(name, 24*HOUR, 49*HOUR, now=self.now, folder=self.folder)
                operation_status.finished(name, True, now=self.now, folder=self.folder)
                monitor = self.monitor()
                self.turns(monitor, 5*MINUTE)
                (self.folder / f'{name}.json').unlink()
                monitor.close()
                monitor = self.monitor()  # it is known after a restart too
                self.assertEqual(self.turns(monitor, 1*HOUR), [('unreadable', 'firing')])
                operation_status.forget(name, folder=self.folder)  # retired: also when there is no file any more
                self.assertEqual(self.turns(monitor, 1*HOUR), [('unreadable', 'firing'), ('unreadable', 'resolved')])
                (self.folder / f'{name}.json').unlink()
                self.assertEqual(len(self.turns(monitor, 1*HOUR)), 2)
                monitor.close()

    def test_a_database_that_never_stays_up_is_told(self):
        """A good look among bad ones is not a recovery: PostgreSQL that crashes and starts again, whatever its rhythm."""
        for name, up in (('90 s down, 30 s up', lambda: int((self.now-START)/30) % 4 == 0), ('one look up, one down', lambda: int((self.now-START)/30) % 2 == 0), ('30 s down each ten minutes', lambda: int((self.now-START)/30) % 20 != 0)):
            with self.subTest(name):
                self.now, self.up = START, up
                self.receiver.received.clear()
                monitor = self.monitor()
                self.assertEqual(self.turns(monitor, 48*HOUR), [('database_down', 'firing')] + [('database_down', 'reminder')])
                monitor.close()
                (self.folder / 'alerts.json').unlink()

    def test_a_database_that_never_stays_up_does_not_hide_the_probe(self):
        self.up = lambda: int((self.now-START)/30) % 4 == 0
        operation_status.finished('probe', False, 'server_error', now=self.now, folder=self.folder)
        self.assertEqual(set(self.turns(self.monitor(), 1*HOUR)), {('database_down', 'firing'), ('probe_failed', 'firing')})

    def test_one_short_fall_is_not_told(self):
        monitor = self.monitor()
        for _ in range(3):  # less than two minutes, and less than three times in an hour
            self.up = False
            self.turns(monitor, 90)
            self.up = True
            self.assertEqual(self.turns(monitor, 40*MINUTE), [])

    def test_another_incident_within_the_hour_is_told_at_once(self):
        monitor = self.monitor()
        self.up = False
        self.turns(monitor, 5*MINUTE)
        self.up = True
        self.turns(monitor, 10*MINUTE)
        self.up = False
        self.assertEqual(self.turns(monitor, 3*MINUTE), [('database_down', 'firing'), ('database_down', 'resolved'), ('database_down', 'firing')])

    def test_a_clock_that_was_ahead_silences_nothing(self):
        for restart in (False, True):
            for webhook in (200, 500):
                with self.subTest(restart=restart, webhook=webhook):
                    self.now, self.up = START + 30*24*HOUR, False
                    self.receiver.statuses = [webhook]*100
                    monitor = self.monitor()
                    self.turns(monitor, 10*MINUTE)
                    self.up = True
                    self.turns(monitor, 10*MINUTE)
                    self.receiver.statuses = []
                    self.receiver.received.clear()
                    self.now, self.up = START, False
                    if restart:
                        monitor.close()
                        monitor = self.monitor()
                    self.assertIn(('database_down', 'firing'), self.turns(monitor, 5*MINUTE))
                    self.assertEqual(self.turns(monitor, 25*HOUR, 120.0)[-1], ('database_down', 'reminder'))
                    monitor.close()
                    (self.folder / 'alerts.json').unlink()

    def test_a_result_with_a_date_in_the_future_is_told(self):
        operation_status.started('backup', 24*HOUR, 49*HOUR, now=self.now, folder=self.folder)
        operation_status.finished('backup', True, now=self.now + 365*24*HOUR, folder=self.folder)
        self.assertEqual(self.turns(self.monitor(), 1*HOUR), [('unreadable', 'firing')])

    def test_what_cannot_be_read_for_a_while_is_told_and_logged(self):
        for name in ('backup', 'probe'):
            with self.subTest(name):
                (self.folder / f'{name}.json').write_text('{', encoding='ascii')
                self.receiver.received.clear()
                monitor = self.monitor()
                self.assertEqual(self.turns(monitor, 14*MINUTE), [], 'the next run may write it again')
                self.assertEqual(self.turns(monitor, 1*HOUR), [('unreadable', 'firing')])
                self.assertEqual(self.log.getvalue().count('"event":"alert_check_unreadable"'), 1)
                self.assertIn(f'"reason":"{name}"', self.log.getvalue())
                self.log.truncate(0)
                (self.folder / f'{name}.json').unlink()
                (self.folder / 'alerts.json').unlink()
                monitor.close()
        self.oldest = None  # the database answers and the queue cannot be read
        self.receiver.received.clear()
        self.assertEqual(self.turns(self.monitor(), 1*HOUR), [('unreadable', 'firing')])

    def test_a_restart_does_not_start_the_count_again(self):
        self.up = False
        for _ in range(6):
            monitor = self.monitor()
            self.turns(monitor, 30)
            monitor.close()
        self.assertEqual(self.receiver.notices, [('database_down', 'firing')])

    def test_what_was_seen_before_a_long_stop_does_not_count(self):
        self.up = False
        monitor = self.monitor()
        self.turns(monitor, 30)
        monitor.close()
        self.now += 24*HOUR
        self.assertEqual(self.turns(self.monitor(), 1*MINUTE), [])

    def test_turns_that_come_late_keep_nothing_quiet(self):
        """A host with no time to give, or a machine that sleeps: ten minutes between two looks, for days."""
        (self.folder / 'backup.json').write_text('{', encoding='ascii')
        self.up = False
        self.assertEqual(self.turns(self.monitor(), 23*HOUR, 10*MINUTE), [('database_down', 'firing'), ('unreadable', 'firing')])

    def test_a_restart_repeats_nothing(self):
        self.up = False
        self.turns(self.monitor(), 5*MINUTE)
        self.assertEqual(self.turns(self.monitor(), 5*MINUTE), [('database_down', 'firing')])
        self.up = True
        self.assertEqual(self.turns(self.monitor(), 10*MINUTE), [('database_down', 'firing'), ('database_down', 'resolved')], 'nor forgets that it has to say it recovered')

    def test_two_processes_send_one(self):
        self.up = False
        first, second = self.monitor(), self.monitor()
        if alerts.fcntl is None:
            self.skipTest('the lock is of Linux, as the container')
        for _ in range(20):
            self.now += 30
            asyncio.run(first.turn())
            asyncio.run(second.turn())
        self.assertEqual(self.receiver.notices, [('database_down', 'firing')])
        first.close()
        self.up = True
        self.assertEqual(self.turns(second, 10*MINUTE), [('database_down', 'firing'), ('database_down', 'resolved')], 'the other one goes on from what is written')

    def test_a_stuck_queue(self):
        monitor = self.monitor(MEMORY_QUEUE_STUCK_SECONDS='600')
        self.oldest = 599.0
        self.assertEqual(self.turns(monitor, 5*MINUTE), [])
        self.oldest, self.idle = 700.0, 700.0
        self.assertEqual(self.turns(monitor, 19*MINUTE), [])
        self.assertEqual(self.turns(monitor, 2*MINUTE), [('queue_stuck', 'firing')])
        self.oldest = None  # it cannot be read: it has not recovered
        self.assertEqual(self.turns(monitor, 10*MINUTE), [('queue_stuck', 'firing')])
        self.oldest = 0.0
        self.assertEqual(self.turns(monitor, 10*MINUTE), [('queue_stuck', 'firing'), ('queue_stuck', 'resolved')])

    def test_a_queue_that_is_old_and_moves_is_not_stuck(self):
        """After the machine was off, a restore or a long backfill the oldest job is days old, and the worker is at it."""
        self.oldest, self.idle = 3*24*HOUR, 3*24*HOUR
        monitor = self.monitor()
        self.turns(monitor, 60)  # the worker starts
        self.idle = 20.0
        self.assertEqual(self.turns(monitor, 5*HOUR, 120.0), [])
        self.idle = 700.0  # and now it stops
        self.assertEqual(self.turns(monitor, 22*MINUTE), [('queue_stuck', 'firing')])

    def test_a_queue_that_moves_and_never_catches_up_is_told_in_the_end(self):
        self.oldest, self.idle = 2*HOUR, 20.0
        monitor = self.monitor()
        self.assertEqual(self.turns(monitor, 5*HOUR, 120.0), [])
        self.assertEqual(self.turns(monitor, 2*HOUR, 120.0), [('queue_stuck', 'firing')])

    def test_a_queue_where_nothing_ever_ended(self):
        self.oldest, self.idle = 1000.0, None
        self.assertEqual(self.turns(self.monitor(), 22*MINUTE), [('queue_stuck', 'firing')])

    def test_a_count_that_cannot_be_read_is_not_a_queue_that_stands_still(self):
        self.oldest, self.idle = 2*HOUR, 'unread'
        monitor = self.monitor()
        self.assertEqual(self.turns(monitor, 5*HOUR), [('unreadable', 'firing')])
        self.assertEqual(self.turns(monitor, 2*HOUR), [('unreadable', 'firing'), ('queue_stuck', 'firing')], 'and it is not excused for ever')

    def test_the_copy_and_the_probe(self):
        monitor = self.monitor()
        self.assertEqual(self.turns(monitor, 1*HOUR), [], 'without scheduled copies nor probe there is nothing to say')
        operation_status.started('backup', 24*HOUR, 49*HOUR, now=self.now, folder=self.folder)
        operation_status.finished('backup', True, now=self.now, folder=self.folder)
        self.assertEqual(self.turns(monitor, 1*HOUR), [])
        operation_status.finished('backup', False, 'backup_dump_failed', now=self.now, folder=self.folder)
        self.assertEqual(self.turns(monitor, 1*MINUTE), [('backup_failed', 'firing')])
        operation_status.finished('backup', True, now=self.now, folder=self.folder)
        self.assertEqual(self.turns(monitor, 10*MINUTE), [('backup_failed', 'firing'), ('backup_failed', 'resolved')])
        self.receiver.received.clear()
        self.assertEqual(self.turns(monitor, 50*HOUR, 300.0), [('backup_late', 'firing')])
        self.receiver.received.clear()
        operation_status.forget('backup', folder=self.folder)
        self.assertEqual(self.turns(monitor, 1*HOUR), [], 'a service that was retired did not recover')

    def test_a_probe_that_fails_once_is_not_told_and_one_that_goes_on_is(self):
        monitor = self.monitor()
        operation_status.finished('probe', False, 'timeout', now=self.now, folder=self.folder)
        self.assertEqual(self.turns(monitor, 9*MINUTE), [])
        self.assertEqual(self.turns(monitor, 2*MINUTE), [('probe_failed', 'firing')])

    def test_with_the_database_down_the_rest_waits(self):
        """One cause, one alert: the probe and the queue fail because of it."""
        self.up, self.oldest, self.idle = False, 9999.0, 9999.0
        operation_status.finished('probe', False, 'server_error', now=self.now, folder=self.folder)
        self.assertEqual(self.turns(self.monitor(), 1*HOUR), [('database_down', 'firing')])


class DeliveryTests(AlertsFixture):
    def test_what_is_sent(self):
        self.up = False
        (self.folder / 'secret').write_text('0123456789abcdef-signature\n', encoding='ascii')
        self.turns(self.monitor(MEMORY_ALERT_NAME='Oficina 1', MEMORY_ALERT_SECRET_FILE=str(self.folder / 'secret')), 5*MINUTE)
        (path, headers, content), = self.receiver.received
        body = json.loads(content)
        self.assertEqual(path, f'/services/{TOKEN}?key={TOKEN}')
        self.assertEqual({name: value for name, value in body.items() if name != 'text'}, {'type': 'database_down', 'state': 'firing', 'since': alerts.instant(START+30), 'version': (ROOT / 'server/VERSION').read_text().strip(), 'installation': 'Oficina 1'})
        self.assertEqual(body['text'], f"Kairos (Oficina 1): the database does not answer, since {body['since']}.")
        signed = hmac.new(b'0123456789abcdef-signature', headers['X-Kairos-Timestamp'].encode() + b'.' + content, hashlib.sha256).hexdigest()
        self.assertEqual(headers['X-Kairos-Signature'], 'sha256=' + signed)
        self.assertEqual(headers['Content-Type'], 'application/json')

    def test_without_a_name_or_a_secret(self):
        self.up = False
        (self.folder / 'secret').touch()  # the empty file of whoever does not sign
        self.assertIsNone(alerts.settings(dict(self.environment, MEMORY_ALERT_SECRET_FILE=str(self.folder / 'secret'))).key)
        self.turns(self.monitor(MEMORY_ALERT_SECRET_FILE=str(self.folder / 'missing')), 5*MINUTE)
        (_, headers, content), = self.receiver.received
        self.assertNotIn('X-Kairos-Signature', headers)
        self.assertEqual(set(json.loads(content)), {'type', 'state', 'since', 'version', 'text'})

    def test_a_webhook_that_is_down_is_tried_again_with_a_growing_wait(self):
        self.up = False
        self.receiver.statuses = [500]*1000
        self.turns(self.monitor(), 24*HOUR, 120.0)
        self.assertLess(len(self.receiver.received), 24 + 8, 'at most one an hour, after the first ones')
        self.assertGreater(len(self.receiver.received), 20)
        self.receiver.statuses = []
        self.receiver.received.clear()
        self.assertEqual(self.turns(self.monitor(), 2*HOUR), [('database_down', 'firing')])

    def test_what_nobody_could_hear_of_is_told_when_it_is_over(self):
        """The machine had no way out during the whole incident: the notice of its end is the only one there will be."""
        self.up = False
        self.receiver.statuses = [503]*1000
        monitor = self.monitor()
        self.turns(monitor, 3*MINUTE)
        self.up = True
        self.turns(monitor, 10*MINUTE)
        self.assertEqual({entry['told'] for entry in monitor.entries.values()}, {False})
        self.receiver.statuses = []
        self.receiver.received.clear()
        self.assertEqual(self.turns(monitor, 1*HOUR), [('database_down', 'resolved')])

    def test_a_redirect_is_not_followed(self):
        self.up = False
        self.receiver.statuses = [302]
        self.turns(self.monitor(), 2.5*MINUTE)
        self.assertEqual([path for path, _, _ in self.receiver.received], [f'/services/{TOKEN}?key={TOKEN}'])
        self.assertIn('"code":"http_status"', self.log.getvalue())

    def test_a_long_or_a_slow_answer(self):
        self.up = False
        self.receiver.body = b'x' * 100_000
        self.assertEqual(self.turns(self.monitor(), 1*HOUR), [('database_down', 'firing')], 'it is not read, and the notice did arrive')
        self.receiver.received.clear()
        (self.folder / 'alerts.json').unlink()
        self.receiver.wait_after = 2  # the 200 came, and the rest of the answer does not
        with patch.object(alerts, 'SEND_SECONDS', 0.8):
            self.assertEqual(self.turns(self.monitor(), 1*HOUR), [('database_down', 'firing')], 'it arrived: it is not sent again')
        self.assertNotIn('alert_failed', self.log.getvalue())
        self.receiver.received.clear()
        (self.folder / 'alerts.json').unlink()
        self.receiver.wait_after = 0
        self.receiver.wait = 2
        with patch.object(alerts, 'SEND_SECONDS', 0.8):
            started = time.monotonic()
            self.turns(self.monitor(), 2.5*MINUTE)
        self.assertLess(time.monotonic()-started, 1.9)
        self.assertIn('"code":"timeout"', self.log.getvalue())

    def test_the_address_is_in_no_log_file_or_error(self):
        self.up = False
        self.receiver.statuses = [500, 302, 404]
        monitor = self.monitor()
        self.turns(monitor, 10*MINUTE)
        self.receiver.close()
        self.turns(monitor, 2*HOUR)
        self.receiver.server = HTTPServer(('127.0.0.1', 0), BaseHTTPRequestHandler)  # so that the clean-up has something to close
        threading.Thread(target=self.receiver.server.serve_forever, daemon=True).start()
        self.assertIn('alert_failed', self.log.getvalue())
        written = self.log.getvalue() + (self.folder / 'alerts.json').read_text(encoding='utf-8') + repr(monitor.settings)
        for piece in (TOKEN, '/services/'):
            self.assertNotIn(piece, written)

    def test_a_state_that_cannot_be_written_does_not_silence_it(self):
        self.up = False
        monitor = self.monitor()
        with patch.object(alerts, 'write_atomic', side_effect=OSError('read-only')):
            self.assertEqual(self.turns(monitor, 1*HOUR), [('database_down', 'firing')])
        self.assertEqual(self.log.getvalue().count('alert_state_failed'), 1)


class PublicAddressTests(unittest.IsolatedAsyncioTestCase):
    """Without the option for private networks: `egress.client()` -> the real `memory-egress` proxy -> TLS, as the documents of CIMD."""

    async def send(self, **environment):
        settings = alerts.settings({'MEMORY_ALERT_WEBHOOK_URL': f'https://{HOST}/hook', 'MEMORY_ALERT_WEBHOOK_HOST': HOST, **environment})
        return await alerts.send(settings, alerts.notice(settings, 'test', 'test', START), START)

    async def test_it_goes_through_the_proxy_and_never_inside(self):
        host = CimdHost()
        host.answers['/hook'] = (200, {}, b'ok')
        async with host.open():
            self.assertIsNone(await self.send())
            host.addresses = ['10.0.0.7']
            self.assertEqual((await self.send())[0], 'egress_refused')
        async with host.open(allowed=('other.example.com',)):
            host.addresses = ['8.8.8.8']
            self.assertEqual((await self.send())[0], 'egress_refused')
        self.assertEqual(host.asked, ['/hook'])


class SettingsTests(unittest.TestCase):
    def test_it_is_off_without_an_address(self):
        for environment in ({}, {'MEMORY_ALERT_WEBHOOK_URL': '  '}):
            self.assertIsNone(alerts.settings(environment).url)

    def test_what_is_not_valid_names_the_variable_and_not_its_value(self):
        good = {'MEMORY_ALERT_WEBHOOK_URL': f'https://hooks.example.com/{TOKEN}', 'MEMORY_ALERT_WEBHOOK_HOST': 'hooks.example.com'}
        self.assertEqual(alerts.settings(good).url, good['MEMORY_ALERT_WEBHOOK_URL'])
        with tempfile.TemporaryDirectory() as folder:
            short = Path(folder) / 'short'
            short.write_text('abc', encoding='ascii')
            for name, value in (('MEMORY_ALERT_WEBHOOK_URL', f'http://hooks.example.com/{TOKEN}'), ('MEMORY_ALERT_WEBHOOK_URL', f'https://hooks.example.com:8443/{TOKEN}'), ('MEMORY_ALERT_WEBHOOK_URL', f'https://user:{TOKEN}@hooks.example.com/'),
                                ('MEMORY_ALERT_WEBHOOK_URL', f'https://10.0.0.7/{TOKEN}'), ('MEMORY_ALERT_WEBHOOK_URL', f'https://[::1/{TOKEN}'), ('MEMORY_ALERT_WEBHOOK_URL', f'https://hooks.example.com/{TOKEN} x'),
                                ('MEMORY_ALERT_WEBHOOK_HOST', 'other.example.com'), ('MEMORY_ALERT_WEBHOOK_HOST', ''), ('MEMORY_ALERT_NAME', '<script>'), ('MEMORY_ALERT_NAME', 'x'*61), ('MEMORY_ALERT_REMINDER_HOURS', '-1'),
                                ('MEMORY_ALERT_REMINDER_HOURS', 'nan'), ('MEMORY_ALERT_PRIVATE', 'perhaps'), ('MEMORY_ALERT_SECRET_FILE', str(short))):
                with self.subTest(name=name, value=value), self.assertRaisesRegex(ValueError, name) as raised:
                    alerts.settings(dict(good, **{name: value}))
                self.assertNotIn(TOKEN, str(raised.exception))
                self.assertIsNone(raised.exception.__cause__)
                self.assertTrue(raised.exception.__suppress_context__ or raised.exception.__context__ is None)

    def test_a_mistake_that_does_not_stop_the_delivery_does_not_stop_the_service(self):
        good = {'MEMORY_ALERT_WEBHOOK_URL': f'https://hooks.example.com/{TOKEN}', 'MEMORY_ALERT_WEBHOOK_HOST': 'hooks.example.com'}
        with tempfile.TemporaryDirectory() as folder:
            short = Path(folder) / 'short'
            short.write_text('abc', encoding='ascii')
            for name, value, field, kept in (('MEMORY_ALERT_NAME', '<script>', 'name', ''), ('MEMORY_ALERT_REMINDER_HOURS', 'daily', 'reminder', 24*HOUR), ('MEMORY_ALERT_SECRET_FILE', str(short), 'key', b'abc'), ('MEMORY_ALERT_SECRET_FILE', folder, 'key', None)):
                with self.subTest(name=name), self.assertLogs('kairos', 'WARNING') as logs:
                    self.assertEqual(getattr(alerts.settings(dict(good, **{name: value}), strict=False), field), kept)
                self.assertIn('alert_setting_ignored', logs.output[0])
        for name in ('MEMORY_ALERT_WEBHOOK_URL', 'MEMORY_ALERT_WEBHOOK_HOST', 'MEMORY_ALERT_PRIVATE'):  # nothing could be delivered: the service stops, and Docker shows it
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, name):
                alerts.settings(dict(good, **{name: 'not valid'}), strict=False)

    def test_the_option_for_private_networks_takes_http_and_any_port(self):
        self.assertEqual(alerts.settings({'MEMORY_ALERT_WEBHOOK_URL': 'http://10.0.0.7:9000/hook', 'MEMORY_ALERT_PRIVATE': '1'}).url, 'http://10.0.0.7:9000/hook')


class CommandTests(AlertsFixture):
    def run_command(self, *arguments, **environment):
        output = io.StringIO()
        with patch.dict(os.environ, dict(self.environment, **environment)), redirect_stdout(output):
            alerts.main(list(arguments))
        return output.getvalue()

    def test_the_test_notice(self):
        self.assertEqual(json.loads(self.run_command('test')), {'signed': False, 'status': 'sent'})
        self.assertEqual(self.receiver.notices, [('test', 'test')])
        self.receiver.statuses = [404]
        with self.assertRaises(SystemExit) as raised:
            self.run_command('test')
        self.assertEqual(str(raised.exception), 'alert_test_failed: code=http_status http_status=404')
        with self.assertRaisesRegex(SystemExit, '^alerts_disabled'):
            self.run_command('test', MEMORY_ALERT_WEBHOOK_URL='')
        with self.assertRaises(SystemExit) as raised:
            self.run_command('test', MEMORY_ALERT_WEBHOOK_URL=f'ftp://x/{TOKEN}')
        self.assertIn('MEMORY_ALERT_WEBHOOK_URL', str(raised.exception))
        self.assertNotIn(TOKEN, str(raised.exception))

    def test_forget(self):
        operation_status.finished('probe', False, 'timeout', now=0, folder=self.folder)
        self.assertEqual(json.loads(self.run_command('forget', 'probe')), {'status': 'forgotten', 'was_there': True})
        self.assertEqual(operation_status.summary('probe', folder=self.folder)['state'], 'not_scheduled')
        self.assertEqual(json.loads(self.run_command('forget', 'probe')), {'status': 'forgotten', 'was_there': False})

    def test_the_healthcheck(self):
        beat = self.folder / 'beat'
        with patch.object(alerts, 'HEARTBEAT_FILE', str(beat)):
            self.assertFalse(alerts.healthy())
            beat.touch()
            self.assertTrue(alerts.healthy())
            self.assertFalse(alerts.healthy(time.time()+3600))
            self.assertFalse(alerts.healthy(time.time()-3600), 'a beat of the future is of a clock that was wrong')

    def test_turns_that_fail_are_not_healthy(self):
        for broken, beats in ((False, 3), (True, 1)):  # one when it starts, and one for each turn that ends
            rounds, seen = iter([False, False, True]), []

            async def turn(monitor):
                if broken:
                    raise RuntimeError
            with self.subTest(broken=broken), patch.object(alerts, 'beat', lambda: seen.append(1)), patch.object(alerts, 'open_store', lambda: None), patch.object(alerts.Monitor, 'turn', turn):
                alerts.run(alerts.settings(self.environment), self.folder, SimpleNamespace(is_set=lambda: next(rounds), wait=lambda seconds: None))
                self.assertEqual(len(seen), beats)

    def test_a_secret_that_cannot_be_read_is_seen_in_docker(self):
        """The notices go out without the signature that was asked for, and the container is not healthy."""
        rounds, seen = iter([False, False, True]), []
        chosen = alerts.settings(dict(self.environment, MEMORY_ALERT_SECRET_FILE=str(self.folder)), strict=False)
        operation_status.finished('backup', False, 'x', now=time.time(), folder=self.folder)
        with patch.object(alerts, 'beat', lambda: seen.append(1)), patch.object(alerts, 'open_store', lambda: None), patch.object(alerts.observability, 'database_answers', lambda store: True), \
                patch.object(alerts.observability, 'queue_progress', lambda *_: (0.0, 0)):
            alerts.run(chosen, self.folder, SimpleNamespace(is_set=lambda: next(rounds), wait=lambda seconds: None))
        self.assertEqual((self.receiver.notices, seen), ([('backup_failed', 'firing')], []))


@unittest.skipUnless(DSN, 'PostgreSQL')
class DatabaseTests(AlertsFixture):
    def test_the_real_reads(self):
        store = Store(DSN)
        store.migrate()
        monitor = alerts.Monitor(alerts.settings(self.environment), self.folder, clock=lambda: self.now, store=alerts.open_store({'MEMORY_DSN': DSN}))
        found = monitor.observe()
        self.assertIs(found['database_down'], False)
        self.assertIsNot(found['queue_stuck'], None)
        broken = alerts.Monitor(alerts.settings(self.environment), self.folder, clock=lambda: self.now, store=alerts.open_store({'MEMORY_DSN': 'postgresql://memory:hunter2@127.0.0.1:1/none'}))
        self.assertEqual(self.turns(broken, 5*MINUTE), [('database_down', 'firing')])
        self.assertNotIn('hunter2', self.log.getvalue())

    def test_a_job_that_waits_too_long(self):
        store, project = Store(DSN), 'alerts-' + uuid.uuid4().hex[:8]
        store.migrate()
        with store.transaction() as c:
            c.execute('INSERT INTO memory.projects(id,title) VALUES(%s,%s)', (project, 'Alerts'))
            c.execute("""INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,destination,resource_type,operation,state,available_at) VALUES(%s,%s,'x',1,'h','embed','item','upsert','pending',clock_timestamp()-interval '2 days')""",
                      (str(uuid.uuid4()), project))
        self.addCleanup(self.clean, store, project)
        monitor = alerts.Monitor(alerts.settings(self.environment), self.folder, clock=time.time, store=alerts.open_store({'MEMORY_DSN': DSN}))
        waited, done = monitor.queue()
        self.assertAlmostEqual(waited, 2*24*HOUR, delta=60)
        self.assertIs(monitor.observe()['queue_stuck'], False, 'it has just begun to look, whatever ended before')
        found, looks = False, 0
        while found is False and looks < 30:  # a connection that another test left open may add its counts some seconds later: that is a queue that moves, and it is looked at again
            looks += 1
            time.sleep(0.5)
            monitor.clock = lambda: time.time() + looks*11*MINUTE
            found = monitor.observe()['queue_stuck']
        self.assertIsNot(found, False, 'nothing ended in eleven minutes')
        self.assertAlmostEqual(found, monitor.clock()-2*24*HOUR, delta=60)
        done = monitor.queue()[1]
        with store.transaction() as c:  # what `complete_job` writes
            c.execute("""INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,destination,resource_type,operation,state) VALUES(%s,%s,'y',1,'h','embed','item','upsert','succeeded')""", (project, project))
            c.execute("INSERT INTO memory.projection_receipts(job_id,project_id,item_id,version,canonical_hash,destination,receipt) VALUES(%s,%s,'y',1,'h','embed','{}')", (project, project))
            c.execute('SELECT pg_stat_force_next_flush()')
        self.assertGreater(monitor.queue()[1], done, 'the real end of a job is counted')
        self.assertIs(monitor.observe()['queue_stuck'], False)
        with store.transaction() as c:  # nothing of the table is read: with millions of rows it would take longer than the time it has, twice a minute
            c.execute('LOCK TABLE memory.projection_receipts IN ACCESS EXCLUSIVE MODE')
            self.assertGreater(monitor.queue()[1], done)

    @staticmethod
    def clean(store, project):
        with store.transaction() as c:
            c.execute('DELETE FROM memory.projection_receipts WHERE project_id=%s', (project,))
            c.execute('DELETE FROM memory.jobs WHERE project_id=%s', (project,))
            c.execute('DELETE FROM memory.projects WHERE id=%s', (project,))


class ComposeTests(unittest.TestCase):
    def setUp(self):
        self.compose = yaml.safe_load((ROOT / 'docker-compose.yml').read_text(encoding='utf-8'))
        self.services = self.compose['services']

    def test_the_service_is_optional_and_cannot_reach_outside_by_itself(self):
        service = self.services['memory-alerts']
        self.assertEqual((service['profiles'], service['networks'], service.get('ports')), (['alerts'], ['memory-data', 'oidc-egress'], None))
        self.assertTrue(all(self.compose['networks'][name]['internal'] for name in service['networks']))
        self.assertEqual(service['secrets'], ['memory_dsn', 'memory_alert_webhook_secret'])
        self.assertEqual(service['entrypoint'] + service['command'], ['python', '-m', 'memory_platform.alerts', 'run'])
        override = yaml.safe_load((ROOT / 'docker-compose.alert-private.yml').read_text(encoding='utf-8'))
        self.assertEqual(override, {'services': {'memory-alerts': {'networks': ['egress'], 'environment': {'MEMORY_ALERT_PRIVATE': '1'}}}})

    def test_nobody_else_has_the_address(self):
        for name, service in self.services.items():
            with self.subTest(service=name):
                self.assertEqual({'MEMORY_ALERT_WEBHOOK_URL', 'MEMORY_ALERT_SECRET_FILE'} & set(service.get('environment') or {}), {'MEMORY_ALERT_WEBHOOK_URL', 'MEMORY_ALERT_SECRET_FILE'} if name == 'memory-alerts' else set())
        for module in ('app.py', 'routes_overview.py', 'config.py', 'worker.py', 'operation_status.py'):
            self.assertNotIn('MEMORY_ALERT', (ROOT / 'server/memory_platform' / module).read_text(encoding='utf-8'), module)

    def test_the_host_of_the_webhook_is_apart_from_the_ones_of_the_sign_in(self):
        proxy = self.services['memory-egress']['environment']
        self.assertNotIn('ALERT', proxy['MEMORY_EGRESS_ALLOW'])
        self.assertEqual(proxy['MEMORY_EGRESS_ALERT_HOST'], '${MEMORY_ALERT_WEBHOOK_HOST:-}')

    def test_who_has_the_results(self):
        mounts = {name: volume for name, service in self.services.items() for volume in service.get('volumes', []) if str(volume).startswith('memory-status:')}
        self.assertEqual(mounts, {'memory-api': 'memory-status:/status:ro', 'memory-backup': 'memory-status:/status', 'memory-probe': 'memory-status:/status', 'memory-alerts': 'memory-status:/status'})
        for name, service in self.services.items():
            self.assertEqual((service.get('environment') or {}).get('MEMORY_STATUS_DIR'), '/status' if name in mounts else None, name)


if __name__ == '__main__':
    unittest.main()
