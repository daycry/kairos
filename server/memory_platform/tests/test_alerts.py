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
        self.received, self.statuses, self.wait, self.body = [], [], 0, b'ok'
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
        self.now, self.up, self.oldest = START, True, 0.0

    def monitor(self, **environment):
        return alerts.Monitor(alerts.settings(dict(self.environment, **environment)), self.folder, clock=lambda: self.now, database=lambda: self.up, queue=lambda: self.oldest)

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
        for text in ('{', '[]', '{"database_down": 3}', '{"database_down": {"open": true}}', '{"database_down": {"open": true, "since": 1, "told": true}}', '{"database_down": {"open": true, "since": "x"}}'):
            with self.subTest(text=text):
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
        for _ in range(240):  # two hours of a base that is one turn up and one down
            self.up = not self.up
            self.turns(monitor, 30)
        self.assertEqual(self.receiver.notices, [])
        for _ in range(24):  # a day of falls long enough to be one: half an hour down, half an hour up
            self.up = False
            self.turns(monitor, 10*MINUTE)
            self.up = True
            self.turns(monitor, 10*MINUTE)
        self.assertLessEqual(len(self.receiver.notices), 2*8 + 2, 'eight hours: at most one incident an hour')
        self.assertEqual(self.receiver.notices, [('database_down', 'firing'), ('database_down', 'resolved')]*(len(self.receiver.notices)//2))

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
        self.oldest = 700.0
        self.assertEqual(self.turns(monitor, 30), [('queue_stuck', 'firing')])
        self.assertEqual(json.loads(self.receiver.received[0][2])['since'], alerts.instant(self.now-700))
        self.oldest = None  # it could not be read: nothing is said
        self.assertEqual(self.turns(monitor, 1*HOUR), [('queue_stuck', 'firing')])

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
        self.up, self.oldest = False, 9999.0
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

    def test_what_nobody_heard_of_does_not_recover(self):
        self.up = False
        self.receiver.statuses = [503]*1000
        monitor = self.monitor()
        self.turns(monitor, 3*MINUTE)
        self.up = True
        self.assertEqual({state for _, state in self.turns(monitor, 10*MINUTE)}, {'firing'})
        self.receiver.statuses = []
        self.receiver.received.clear()
        self.assertEqual(self.turns(monitor, 1*HOUR), [])

    def test_a_redirect_is_not_followed(self):
        self.up = False
        self.receiver.statuses = [302]
        self.turns(self.monitor(), 2.5*MINUTE)
        self.assertEqual([path for path, _, _ in self.receiver.received], [f'/services/{TOKEN}?key={TOKEN}'])
        self.assertIn('"code":"http_status"', self.log.getvalue())

    def test_a_long_or_a_slow_answer(self):
        self.up = False
        self.receiver.body = b'x' * (alerts.ANSWER_BYTES * 4)
        self.assertEqual(self.turns(self.monitor(), 1*HOUR), [('database_down', 'firing')], 'it is not read, and the notice did arrive')
        self.receiver.received.clear()
        (self.folder / 'alerts.json').unlink()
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
        self.assertFalse((self.folder / 'probe.json').exists())
        self.assertEqual(json.loads(self.run_command('forget', 'probe')), {'status': 'forgotten', 'was_there': False})

    def test_the_healthcheck(self):
        beat = self.folder / 'beat'
        with patch.object(alerts, 'HEARTBEAT_FILE', str(beat)):
            self.assertFalse(alerts.healthy())
            beat.touch()
            self.assertTrue(alerts.healthy())
            self.assertFalse(alerts.healthy(time.time()+3600))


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
        asyncio.run(monitor.turn())
        self.assertEqual(self.receiver.notices, [('queue_stuck', 'firing')])

    @staticmethod
    def clean(store, project):
        with store.transaction() as c:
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

    def test_the_way_out_only_opens_for_the_host_that_was_written(self):
        allowed = str(self.compose).split("'MEMORY_EGRESS_ALLOW': '", 1)[1].split("'", 1)[0]
        self.assertTrue(allowed.endswith('${MEMORY_ALERT_WEBHOOK_HOST:+,${MEMORY_ALERT_WEBHOOK_HOST}}'), allowed)

    def test_who_has_the_results(self):
        mounts = {name: volume for name, service in self.services.items() for volume in service.get('volumes', []) if str(volume).startswith('memory-status:')}
        self.assertEqual(mounts, {'memory-api': 'memory-status:/status:ro', 'memory-backup': 'memory-status:/status', 'memory-probe': 'memory-status:/status', 'memory-alerts': 'memory-status:/status'})
        for name, service in self.services.items():
            self.assertEqual((service.get('environment') or {}).get('MEMORY_STATUS_DIR'), '/status' if name in mounts else None, name)


if __name__ == '__main__':
    unittest.main()
