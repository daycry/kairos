"""The daily quota of writes per key (CA-18, D-03; T-56): a counter in memory of the process that starts from `api_keys.write_quota_day` and `write_quota_used`, saved in a short
transaction of its own with a short `lock_timeout` in the four cases of the design (a full batch, the quota reached, a minute since the last save, the shutdown). The day is UTC;
an exhausted key gets 429 `quota_exceeded` with `Retry-After` until 00:00 UTC on its writes, and its reads go on. A failed save never fails the request: it is tried again later.
Unit tests with injected clocks; the persistence across a restart and a `FOR SHARE` on the row of the key, on the isolated PostgreSQL."""
import asyncio
import json
import logging
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, call, patch

from fastapi.testclient import TestClient

from memory_platform import limits, observability
from memory_platform.app import create_app
from memory_platform.config import LIMIT_SETTINGS, Settings
from memory_platform.errors import MemoryError, Unauthorized
from memory_platform.tests.limit_messages import limit_message
from memory_platform.tests.test_limits import BASE, EVENT, REMEMBER, CALL, Clock

DAY = date(2026, 12, 11)


class Wall:
    """The UTC wall clock of the quota, moved by hand."""

    def __init__(self, value=datetime(2026, 12, 11, 12, 0, 0, tzinfo=timezone.utc)):
        self.value = value

    def __call__(self):
        return self.value


class Saves:
    """The writer of the counter: records each save, or fails while `failing`."""

    def __init__(self):
        self.calls, self.failing = [], None

    def __call__(self, key_id, day, used):
        if self.failing is not None:
            raise self.failing
        self.calls.append((key_id, day, used))


class OwnedLock:
    """A lock that knows which thread holds it."""

    def __init__(self):
        self.lock, self.owner = threading.Lock(), None

    def __enter__(self):
        self.lock.acquire()
        self.owner = threading.get_ident()

    def __exit__(self, *exc):
        self.owner = None
        self.lock.release()

    def owned(self):
        return self.owner == threading.get_ident()


def rejected(test, call):
    with test.assertRaises(MemoryError) as raised:
        call()
    return raised.exception


class QuotaCounterTests(unittest.TestCase):
    def counter(self, per_day=5, batch=2, **options):
        self.wall, self.clock, self.saves = Wall(), Clock(), Saves()
        return limits.QuotaCounter(per_day, batch, save=self.saves, wall=self.wall, clock=self.clock, **options)

    @contextmanager
    def paused_save(self, quota, key):
        saving, release = threading.Event(), threading.Event()
        writer = quota.save

        def save(*args):
            saving.set()
            release.wait(5)
            writer(*args)

        with patch.object(quota, 'save', side_effect=save), ThreadPoolExecutor(1) as pool:
            future = pool.submit(quota.charge, key)
            try:
                self.assertTrue(saving.wait(5))
                yield release, future
            finally:
                release.set()
                future.result(timeout=5)

    def test_capacity_keeps_pending_count_when_saving_fails_and_retries_an_idle_key(self):
        quota = self.counter(per_day=10, batch=2, max_entries=1)
        quota.charge('pending')
        self.saves.failing = TimeoutError()
        error = rejected(self, lambda: quota.charge('new'))
        self.assertEqual((error.status_code, error.code, error.retry_after), (429, 'rate_limited', 5))
        self.assertEqual(quota.used('pending'), 1)
        self.assertEqual(quota.size(), 1)
        self.clock.now += limits.QUOTA_SAVE_RETRY
        self.saves.failing = None
        quota.flush()
        self.assertEqual(self.saves.calls, [('pending', DAY, 1)])
        quota.charge('new')
        self.assertEqual(quota.size(), 1)

    def test_capacity_tries_another_family_after_a_save_fails(self):
        quota = self.counter(per_day=100, batch=10, max_entries=3)
        quota.save = Mock(side_effect=[TimeoutError(), None, None])
        for key in ('locked', 'available', 'pending'):
            quota.charge(key)
        for key in ('new', 'next'):
            quota.charge(key)
        self.assertEqual(quota.save.call_args_list, [call(key, DAY, 1) for key in ('locked', 'available', 'pending')])
        self.assertEqual(quota.used('locked'), 1)
        self.assertIsNone(quota.used('available'))
        self.assertEqual(quota.size(), 3)

    def test_capacity_bounds_the_number_of_attempts_when_all_saves_fail(self):
        quota = self.counter(per_day=100, batch=10, max_entries=20)
        quota.save = Mock(side_effect=TimeoutError())
        for key in range(20):
            quota.charge(str(key))
        self.assertEqual(rejected(self, lambda: quota.charge('new')).code, 'rate_limited')
        self.assertEqual(quota.save.call_count, 4)
        self.assertEqual(quota.size(), 20)

    def test_capacity_skips_a_family_whose_periodic_save_just_failed(self):
        quota = self.counter(per_day=100, batch=10, max_entries=3)
        quota.save = Mock(side_effect=[TimeoutError(), None])
        quota.charge('retrying')
        self.clock.now += limits.QUOTA_SAVE_EVERY
        quota.charge('available')
        quota.charge('pending')

        with patch.object(limits, 'log_failure'):
            quota.flush()
        quota.save.assert_called_once_with('retrying', DAY, 1)

        self.clock.now += 1
        quota.charge('new')

        self.assertEqual(quota.save.call_args_list, [call('retrying', DAY, 1), call('available', DAY, 1)])
        self.assertIsNone(quota.used('available'))
        self.assertEqual(quota.used('retrying'), 1)
        self.assertEqual(quota.used('pending'), 1)
        self.assertEqual(quota.used('new'), 1)
        self.assertEqual(quota.size(), 3)

    def test_periodic_flush_saves_sub_batch_counts_and_drops_yesterdays_entries(self):
        quota = self.counter(batch=10, max_entries=1)
        quota.charge('yesterday')
        self.clock.now += limits.QUOTA_SAVE_EVERY
        quota.flush()
        self.assertEqual(self.saves.calls, [('yesterday', DAY, 1)])
        self.wall.value += timedelta(days=1)
        quota.flush()
        self.assertEqual(quota.size(), 0)

    def test_periodic_flush_leaves_a_fresh_sub_batch_until_due(self):
        quota = self.counter(batch=10)
        quota.charge('key')
        self.clock.now += limits.QUOTA_SAVE_EVERY - 1
        quota.flush()
        self.assertEqual(self.saves.calls, [])
        self.clock.now += 1
        quota.flush()
        self.assertEqual(self.saves.calls, [('key', DAY, 1)])

    def test_rollover_discards_dirty_index_entries_before_capacity_eviction(self):
        quota = self.counter(per_day=100, batch=10, max_entries=2)
        quota.charge('yesterday')
        self.wall.value += timedelta(days=1)
        for key in ('first', 'second', 'third'):
            quota.charge(key)
        self.assertEqual(self.saves.calls, [('first', DAY + timedelta(days=1), 1)])
        self.assertEqual(quota.size(), 2)

    def test_save_from_previous_day_cannot_clean_the_new_days_pending_count(self):
        quota = self.counter(per_day=100, batch=1)
        with self.paused_save(quota, 'key'):
            self.wall.value += timedelta(days=1)
            with patch.object(quota, 'save', side_effect=TimeoutError()):
                quota.charge('key')
        self.clock.now += limits.QUOTA_SAVE_RETRY
        quota.flush()
        self.assertEqual(self.saves.calls, [('key', DAY, 1), ('key', DAY + timedelta(days=1), 1)])

    def test_a_save_leaves_writes_admitted_after_its_snapshot_pending(self):
        quota = self.counter(per_day=100, batch=10)
        quota.charge('key')
        self.clock.now += limits.QUOTA_SAVE_EVERY
        with self.paused_save(quota, 'key'):
            quota.charge('key')
        self.clock.now += limits.QUOTA_SAVE_EVERY
        quota.flush()
        self.assertEqual(self.saves.calls, [('key', DAY, 2), ('key', DAY, 3)])

    def test_the_exhausting_write_waits_for_an_earlier_save_then_persists(self):
        quota = self.counter(per_day=3, batch=10)
        quota.charge('key')
        self.clock.now += limits.QUOTA_SAVE_EVERY
        with self.paused_save(quota, 'key') as (release, first):
            finished = quota._counts['key'][5]

            def wait_for_save(timeout=None):
                release.set()
                first.result(timeout=5)
                return True

            with patch.object(finished, 'wait', side_effect=wait_for_save):
                quota.charge('key')
        self.assertEqual(self.saves.calls, [('key', DAY, 2), ('key', DAY, 3)])

    def test_timeout_waiting_for_a_save_does_not_charge_the_write(self):
        quota = self.counter(per_day=100, batch=1)
        with self.paused_save(quota, 'key') as (release, first):
            finished = quota._counts['key'][5]

            def timeout(timeout=None):
                release.set()
                first.result(timeout=5)
                return False

            with patch.object(finished, 'wait', side_effect=timeout) as wait:
                error = rejected(self, lambda: quota.charge('key'))
        self.assertEqual((error.status_code, error.code, error.retry_after), (429, 'rate_limited', 1))
        self.assertGreater(wait.call_args.args[0], 0)
        self.assertAlmostEqual(wait.call_args.args[0], 0.1, places=6)
        self.assertEqual(quota.used('key'), 1)

    def test_successive_saves_share_the_same_wait_deadline(self):
        quota = self.counter(per_day=100, batch=1)
        wait_clock = Clock(now=0.0)
        save_seconds = 0.06
        waits = []

        with self.paused_save(quota, 'key') as (release_first, first), ExitStack() as stack:
            first_finished = quota._counts['key'][5]

            def finish_first_and_start_second(timeout):
                waits.append(timeout)
                wait_clock.now += save_seconds
                release_first.set()
                first.result(timeout=5)

                release_second, second = stack.enter_context(self.paused_save(quota, 'key'))
                second_finished = quota._counts['key'][5]

                def wait_for_second(remaining):
                    waits.append(remaining)
                    wait_clock.now += min(remaining, save_seconds)
                    if remaining < save_seconds:
                        return False
                    release_second.set()
                    second.result(timeout=5)
                    return True

                stack.enter_context(patch.object(second_finished, 'wait', side_effect=wait_for_second))
                return True

            with patch.object(first_finished, 'wait', side_effect=finish_first_and_start_second):
                with patch.object(limits, 'time', Mock(monotonic=wait_clock)):
                    error = rejected(self, lambda: quota.charge('key'))
        self.assertEqual((error.status_code, error.code, error.retry_after), (429, 'rate_limited', 1))
        self.assertEqual(len(waits), 2)
        self.assertAlmostEqual(waits[0], 0.1)
        self.assertAlmostEqual(waits[1], 0.04)
        self.assertAlmostEqual(wait_clock.now, 0.1)
        self.assertEqual(quota.used('key'), 2)

    def test_deferred_save_logs_at_most_once_a_minute_per_family(self):
        quota = self.counter(per_day=100, batch=1)
        quota.save = Mock(side_effect=TimeoutError())
        with patch.object(limits, 'log_failure') as log:
            for key in ('a', 'b'):
                quota.charge(key)
            for _ in range(11):
                self.clock.now += limits.QUOTA_SAVE_RETRY
                quota.flush()
            self.assertEqual([call.kwargs['key_id'] for call in log.call_args_list], ['a', 'b'])
            self.assertEqual(quota.save.call_count, 24)
            self.clock.now += limits.QUOTA_SAVE_RETRY
            quota.flush()
            self.assertEqual([call.kwargs['key_id'] for call in log.call_args_list], ['a', 'b', 'a', 'b'])

    def test_deferred_save_log_keeps_the_10000_most_recent_families(self):
        quota = self.counter(per_day=100, batch=1, max_entries=10_001)
        self.saves.failing = TimeoutError()
        with patch.object(limits, 'log_failure') as log:
            quota.charge('oldest')
            for family in range(9_999):
                quota.charge(str(family))
            quota.charge('newest')
            self.assertEqual(log.call_count, 10_001)
            log.reset_mock()

            self.clock.now += limits.QUOTA_SAVE_RETRY
            quota.charge('newest')
            quota.charge('oldest')

        log.assert_called_once_with('quota_save_deferred', self.saves.failing, 'warning', key_id='oldest')

    def test_a_saved_counter_goes_before_the_oldest_pending_counter(self):
        quota = self.counter(per_day=20, batch=2, max_entries=2)
        quota.charge('pending')
        quota.charge('saved')
        quota.charge('saved')
        quota.charge('new')
        self.assertEqual(quota.used('pending'), 1)
        self.assertIsNone(quota.used('saved'))
        self.assertEqual(self.saves.calls, [('saved', DAY, 2)])

    def test_pending_save_serializes_request_and_periodic_snapshots(self):
        quota = self.counter(per_day=10, batch=1)
        calls = []

        def save(key, day, used):
            calls.append(used)
            if len(calls) == 1:
                self.clock.now += limits.QUOTA_SAVE_EVERY
                quota.flush()
                quota.close()

        quota.save = save
        quota.charge('key')
        self.assertEqual(calls, [1])

    def test_a_healthy_save_in_flight_bounds_concurrent_pending_writes_to_one_batch(self):
        quota = self.counter(per_day=100, batch=1)
        observed = []
        with self.paused_save(quota, 'key') as (release, first):
            finished = quota._counts['key'][5]

            def wait_for_save(timeout=None):
                observed.append(quota.used('key'))
                release.set()
                first.result(timeout=5)
                return True

            with patch.object(finished, 'wait', side_effect=wait_for_save):
                quota.charge('key')
        self.assertEqual(observed, [1])
        self.assertEqual(quota.used('key'), 2)

    def test_an_exhausted_key_gets_429_until_midnight_utc_and_another_key_goes_on(self):
        quota = self.counter(per_day=5, batch=100)
        self.wall.value = datetime(2026, 12, 11, 23, 59, 29, 500000, tzinfo=timezone.utc)
        for _ in range(5):
            quota.charge('k1')
        error = rejected(self, lambda: quota.charge('k1'))
        self.assertEqual((error.status_code, error.code, error.retry_after), (429, 'quota_exceeded', 31))  # 30.5 s to 00:00 UTC, rounded up
        self.assertEqual(error.message, limit_message('quota_exceeded', 31))
        quota.charge('k2')

    def test_the_quota_comes_back_when_the_utc_day_changes(self):
        quota = self.counter(per_day=2, batch=100)
        quota.charge('k1'), quota.charge('k1')
        rejected(self, lambda: quota.charge('k1'))
        self.wall.value = datetime(2026, 12, 12, 0, 0, 1, tzinfo=timezone.utc)
        quota.charge('k1'), quota.charge('k1')
        rejected(self, lambda: quota.charge('k1'))
        # the day is the one of UTC, not of the local time of the host: 23:30 at UTC-2 is already the next day in UTC
        self.assertEqual(limits.utc_day(datetime(2026, 12, 12, 23, 30, tzinfo=timezone(timedelta(hours=-2)))), date(2026, 12, 13))

    def test_it_saves_a_full_batch_the_quota_reached_and_after_a_minute(self):
        quota = self.counter(per_day=10, batch=3)
        quota.charge('k1'), quota.charge('k1')
        self.assertEqual(self.saves.calls, [])
        quota.charge('k1')
        self.assertEqual(self.saves.calls, [('k1', DAY, 3)])  # a full batch
        quota.charge('k1')
        self.clock.now += limits.QUOTA_SAVE_EVERY
        quota.charge('k1')
        self.assertEqual(self.saves.calls[-1], ('k1', DAY, 5))  # a minute since the last save
        for _ in range(5):
            quota.charge('k1')
        self.assertEqual(self.saves.calls[-1], ('k1', DAY, 10))  # the quota reached: saved at once, so a restart keeps the key exhausted
        rejected(self, lambda: quota.charge('k1'))
        self.assertEqual(self.saves.calls[-1], ('k1', DAY, 10))

    def test_at_most_one_batch_is_unsaved(self):
        quota = self.counter(per_day=1000, batch=32)
        for count in range(1, 500):
            quota.charge('k1')
            saved = self.saves.calls[-1][2] if self.saves.calls else 0
            self.assertLess(count - saved, 32)

    def test_the_count_starts_from_the_row_of_the_key_of_today(self):
        quota = self.counter(per_day=5, batch=100)
        quota.charge('k1', stored=(DAY, 4))
        rejected(self, lambda: quota.charge('k1', stored=(DAY, 4)))
        quota.charge('k2', stored=(DAY - timedelta(days=1), 5))  # yesterday's count does not count
        quota.charge('k3', stored=(None, 0))
        rejected(self, lambda: quota.charge('k4', stored=(DAY, 5)))
        # once the process counts a key, its count rules: the row read at each authentication is not taken again
        quota.charge('k5', stored=(DAY, 0)), quota.charge('k5', stored=(DAY, 0))
        quota.charge('k5', stored=(DAY, 0)), quota.charge('k5', stored=(DAY, 0)), quota.charge('k5', stored=(DAY, 0))
        rejected(self, lambda: quota.charge('k5', stored=(DAY, 0)))

    def test_a_failed_save_does_not_fail_the_request_is_logged_without_secrets_and_is_tried_again(self):
        quota = self.counter(per_day=100, batch=2)
        lines, handler = [], logging.Handler(logging.WARNING)
        handler.emit = lambda record: lines.append(observability.JsonFormatter().format(record))
        observability.LOGGER.addHandler(handler)
        self.addCleanup(observability.LOGGER.removeHandler, handler)
        self.saves.failing = TimeoutError('lock timeout at mp_' + 'x' * 43)
        quota.charge('k1'), quota.charge('k1')  # the batch is full: the save fails, the request does not
        quota.charge('k1')  # within the retry: no new attempt
        self.assertEqual(len(lines), 1)
        entry = json.loads(lines[0])
        self.assertEqual((entry['event'], entry['level'], entry['exc_type'], entry['key_id']), ('quota_save_deferred', 'warning', 'TimeoutError', 'k1'))
        self.assertNotIn('mp_', lines[0])
        self.saves.failing = None
        self.clock.now += limits.QUOTA_SAVE_RETRY
        quota.charge('k1')
        self.assertEqual(self.saves.calls, [('k1', DAY, 4)])

    def test_close_saves_every_pending_count(self):
        quota = self.counter(per_day=100, batch=50)
        quota.charge('k1'), quota.charge('k2'), quota.charge('k2')
        quota.close()
        self.assertEqual(sorted(self.saves.calls), [('k1', DAY, 1), ('k2', DAY, 2)])
        quota.close()
        self.assertEqual(len(self.saves.calls), 2, 'nothing pending: nothing written again')

    def test_a_per_key_override_wins_and_zero_switches_the_quota_off(self):
        quota = self.counter(per_day=5, batch=100)
        quota.charge('probe', overrides={'write_quota_per_day': 2}), quota.charge('probe', overrides={'write_quota_per_day': 2})
        rejected(self, lambda: quota.charge('probe', overrides={'write_quota_per_day': 2}))
        for _ in range(50):
            quota.charge('free', overrides={'write_quota_per_day': 0})
        off = self.counter(per_day=0, batch=2)
        for _ in range(50):
            off.charge('k1')
        self.assertEqual((off.size(), self.saves.calls), (0, []))

    def test_the_counters_are_bounded_and_a_saved_one_goes_first(self):
        quota = self.counter(per_day=100, batch=1, max_entries=20)
        for index in range(200):
            quota.charge('k%d' % index)
            self.assertLessEqual(quota.size(), 20)
        quota = self.counter(per_day=100, batch=50, max_entries=20)
        for index in range(200):
            quota.charge('k%d' % index)  # nothing saved yet: the oldest is saved before it goes
            self.assertLessEqual(quota.size(), 20)
        self.assertEqual(len(self.saves.calls), 180)

    def test_threads_at_once_never_write_more_than_the_quota(self):
        quota = self.counter(per_day=100, batch=7)
        quota._lock, outside = OwnedLock(), []

        def clock():  # read at the start of the critical section: by the thread that holds the lock, and a thread switch right there
            if not quota._lock.owned():
                outside.append(1)
            time.sleep(0.0002)
            return 1000.0
        quota.clock = clock
        interval = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        self.addCleanup(sys.setswitchinterval, interval)
        admitted, refused, start = [], [], threading.Barrier(12)

        def worker():
            start.wait()
            for _ in range(20):
                try:
                    quota.charge('k1')
                    admitted.append(1)
                except MemoryError:
                    refused.append(1)
        threads = [threading.Thread(target=worker) for _ in range(12)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual((len(admitted), len(refused)), (100, 140))
        self.assertEqual(max(used for _, _, used in self.saves.calls), 100)
        self.assertEqual(outside, [], 'the count is read and changed only under the lock')


TOKENS = {'k1': 'quota-one', 'k2': 'quota-two'}


def quota_app(**settings):
    def bearer(token):
        for key_id, value in TOKENS.items():
            if token == value:
                return {'id': 'actor-' + key_id, 'credential_type': 'bearer', 'key_id': key_id, 'scopes': ['read', 'write'], 'project_ids': ['a'],
                        'key_quota': {'day': None, 'used': 0}, 'key_limits': None}
        raise Unauthorized()
    auth = Mock()
    auth.authenticate_bearer.side_effect = bearer
    auth.authenticate_session.side_effect = Unauthorized()
    store = Mock()
    store.list_projects.return_value = []
    store.ingest_event.return_value = {'status': 'accepted'}
    app = create_app(Settings('unused', **settings), store=store, auth=auth, retrieval=Mock(search=AsyncMock(return_value={'items': [], 'backends': {}, 'partial': False})))
    saves = Saves()
    app.state.limits.quota.save = saves
    return app, saves


def headers(key_id):
    return {'Authorization': 'Bearer ' + TOKENS[key_id], 'Accept': 'application/json, text/event-stream'}


class QuotaRouteTests(unittest.TestCase):
    def test_capacity_returns_the_existing_429_and_retry_after_on_both_routes(self):
        app, saves = quota_app(write_quota_per_day=100)
        quota = app.state.limits.quota
        quota.max_entries = 1
        quota.charge('k1')
        saves.failing = TimeoutError()
        with TestClient(app, base_url=BASE) as client:
            for path, body in (('/v1/events', EVENT), ('/mcp/', REMEMBER)):
                with self.subTest(path=path):
                    refused = client.post(path, headers=headers('k2'), json=body)
                    self.assertEqual((refused.status_code, refused.json()['error']['code'], refused.headers['Retry-After']),
                                     (429, 'rate_limited', '5'))
        self.assertEqual(quota.used('k1'), 1)

    def test_an_exhausted_key_gets_429_on_writes_and_200_on_reads_and_another_key_writes(self):
        app, _ = quota_app(write_quota_per_day=3)
        with TestClient(app, base_url=BASE) as client:
            for _ in range(3):
                self.assertEqual(client.post('/v1/events', headers=headers('k1'), json=EVENT).status_code, 202)
            refused = client.post('/v1/events', headers=headers('k1'), json=EVENT)
            self.assertEqual(refused.status_code, 429, refused.text)
            self.assertEqual(refused.json()['error']['code'], 'quota_exceeded')
            self.assertEqual(refused.headers['Retry-After'], str(refused.json()['error']['retry_after']))
            self.assertTrue(1 <= int(refused.headers['Retry-After']) <= 86400)
            self.assertEqual(client.post('/mcp/', headers=headers('k1'), json=REMEMBER).status_code, 429)  # the same quota through the internal MCP
            self.assertEqual(client.get('/v1/projects', headers=headers('k1')).status_code, 200)
            self.assertEqual(client.post('/v1/search', headers=headers('k1'), json={'project_ids': ['a'], 'q': 'x'}).status_code, 200)  # a POST that reads
            self.assertEqual(client.post('/mcp/', headers=headers('k1'), json=CALL).status_code, 200)  # a tool that reads
            self.assertEqual(client.post('/v1/events', headers=headers('k2'), json=EVENT).status_code, 202)

    def test_an_mcp_write_is_charged_once_to_the_quota(self):
        app, _ = quota_app(write_quota_per_day=3)
        with TestClient(app, base_url=BASE) as client:
            self.assertEqual(client.post('/mcp/', headers=headers('k1'), json=REMEMBER).status_code, 200)
            self.assertEqual(app.state.limits.quota.used('k1'), 1)
            self.assertEqual(client.post('/v1/events', headers=headers('k1'), json=EVENT).status_code, 202)
            self.assertEqual(app.state.limits.quota.used('k1'), 2)
            self.assertEqual(client.post('/mcp/', headers=headers('k1'), json=CALL).status_code, 200)
            self.assertEqual(app.state.limits.quota.used('k1'), 2, 'a read is not a write')

    def test_a_web_session_has_no_quota(self):
        app, saves = quota_app(write_quota_per_day=1)
        limit = app.state.limits
        for _ in range(5):
            limit.admit({'id': 'u', 'credential_type': 'session', 'session_id': 's1'}, 'write')
        self.assertEqual((limit.quota.size(), saves.calls), (0, []))

    def test_the_shutdown_of_the_application_saves_what_is_pending(self):
        app, saves = quota_app(write_quota_per_day=100)
        with TestClient(app, base_url=BASE) as client:
            for _ in range(5):
                self.assertEqual(client.post('/v1/events', headers=headers('k1'), json=EVENT).status_code, 202)
            self.assertEqual(saves.calls, [])
        self.assertEqual([(key, used) for key, _, used in saves.calls], [('k1', 5)])

    def test_shutdown_awaits_the_periodic_save_before_its_final_flush(self):
        async def run():
            app, _ = quota_app(write_quota_per_day=100)
            quota = app.state.limits.quota
            entered, release = asyncio.Event(), asyncio.Event()
            calls = []
            real_to_thread = asyncio.to_thread

            async def to_thread(fn, *args):
                if fn == quota.flush:
                    calls.append('periodic start')
                    entered.set()
                    await release.wait()
                    calls.append('periodic end')
                else:
                    if fn == app.state.limits.close:
                        calls.append('final flush')
                    return await real_to_thread(fn, *args)

            with patch.object(limits, 'QUOTA_SAVE_RETRY', 0.01), patch('memory_platform.app.asyncio.to_thread', to_thread):
                async with app.router.lifespan_context(app):
                    try:
                        await asyncio.wait_for(entered.wait(), 5)
                    finally:
                        asyncio.get_running_loop().call_soon(release.set)
            self.assertEqual(calls, ['periodic start', 'periodic end', 'final flush'])

        asyncio.run(run())

    def test_the_running_application_saves_the_count_of_an_idle_key(self):
        app, saves = quota_app(write_quota_per_day=100)
        quota = app.state.limits.quota
        quota.clock = clock = Clock()
        quota.charge('k1')
        first_sweep, saved = threading.Event(), threading.Event()
        flush = quota.flush

        def observe_sweep(**options):
            flush(**options)
            first_sweep.set()
            if saves.calls:
                saved.set()

        with patch.object(quota, 'flush', side_effect=observe_sweep), patch.object(limits, 'QUOTA_SAVE_RETRY', 0.02):
            with TestClient(app, base_url=BASE):
                self.assertTrue(first_sweep.wait(5))
                self.assertEqual(saves.calls, [], 'a periodic sweep must leave a fresh sub-batch alone')
                clock.now += limits.QUOTA_SAVE_EVERY
                self.assertTrue(saved.wait(5))
            self.assertEqual([(key, used) for key, _, used in saves.calls], [('k1', 1)], 'the sweep saved the idle key with no new request')

    def test_the_settings_are_the_measured_ones(self):
        self.assertEqual((LIMIT_SETTINGS['write_quota_per_day'][1], LIMIT_SETTINGS['write_quota_batch'][1]), (9000, 32))  # improvement-plan.md, «Valores medidos» (T-35)


class KeyLimitsTests(unittest.TestCase):
    """T-57 (CA-18): the closed shape of `api_keys.limits`, and the limits of a key win over the global ones in rate, quota and streams."""

    def test_the_shape_is_closed(self):
        self.assertIsNone(limits.check_key_limits(None))
        value = {'rate_per_minute': 0, 'rate_burst': 1_000_000, 'write_quota_per_day': 2 ** 31 - 1, 'streams_per_credential': 10_000}
        self.assertEqual(limits.check_key_limits(value), value)
        self.assertIsNot(limits.check_key_limits(value), value)
        for bad in ({}, [], 'rate_burst', {'rate_burst': -1}, {'rate_burst': True}, {'rate_burst': 2.0}, {'rate_burst': '2'}, {'rate_burst': None},
                    {'rate_burst': 1_000_001}, {'write_quota_per_day': 2 ** 31}, {'streams_per_credential': 10_001}, {'bogus': 1}, {'rate_burst': 1, 'Rate_burst': 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    limits.check_key_limits(bad)

    def process(self):
        settings = Settings('unused', rate_limit_per_minute=160, rate_limit_burst=60, write_quota_per_day=9000)
        process = limits.Limits(settings, clock=Clock(), wall=Wall())
        return process

    def test_the_limits_of_a_key_win_over_the_global_ones(self):
        process = self.process()
        own = {'id': 'u', 'key_id': 'k1', 'key_limits': {'rate_per_minute': 60, 'rate_burst': 2, 'write_quota_per_day': 1}}
        process.admit(own, 'write')
        self.assertEqual(rejected(self, lambda: process.admit(own, 'write')).code, 'quota_exceeded')  # its quota of 1
        self.assertEqual(rejected(self, lambda: process.admit(own, 'read')).code, 'rate_limited')  # its burst of 2
        free = {'id': 'u', 'key_id': 'k2', 'key_limits': {'rate_per_minute': 0, 'write_quota_per_day': 0}}
        for _ in range(200):
            process.admit(free, 'write')  # 0 for the key: off for it, though the global values are on
        plain = {'id': 'u', 'key_id': 'k3', 'key_limits': None}
        for _ in range(60):
            process.admit(plain, 'read')
        self.assertEqual(rejected(self, lambda: process.admit(plain, 'read')).code, 'rate_limited')  # the global burst

    def test_the_keys_of_one_rotation_family_spend_one_quota(self):
        process = self.process()
        family = {'write_quota_per_day': 3}
        original = {'id': 'u', 'key_id': 'k1', 'key_limits': family, 'key_quota': {'root': 'k1', 'day': None, 'used': 0}}
        successor = {'id': 'u', 'key_id': 'k2', 'key_limits': family, 'key_quota': {'root': 'k1', 'day': None, 'used': 0}}
        for actor in (original, successor, original):
            process.admit(actor, 'write')
        self.assertEqual(rejected(self, lambda: process.admit(successor, 'write')).code, 'quota_exceeded')
        self.assertEqual(process.quota.used('k1'), 3)
        process.admit({'id': 'u', 'key_id': 'k3', 'key_limits': family}, 'write')  # a key with no family counts on its own

    def test_t100_the_keys_of_one_family_share_one_bucket_and_one_count_of_streams(self):
        # T-99 S1-2 (p1_rate_bucket.py): five children issued by a key with a burst of 2 admitted 10 requests at once, one bucket each
        process = self.process()
        family = {'rate_per_minute': 6, 'rate_burst': 2, 'streams_per_credential': 1}
        issuer = {'id': 'u', 'key_id': 'k1', 'key_limits': family, 'key_quota': {'root': 'k1', 'day': None, 'used': 0}}
        children = [{'id': 'u', 'key_id': 'c%d' % n, 'key_limits': family, 'key_quota': {'root': 'k1', 'day': None, 'used': 0}} for n in range(5)]
        admitted = 0
        for actor in [issuer] + children:
            for _ in range(2):
                try:
                    process.admit(actor, 'read')
                    admitted += 1
                except MemoryError as exc:
                    self.assertEqual(exc.code, 'rate_limited')
        self.assertEqual(admitted, 2, 'the burst of the family, not one burst per key')
        process.open_stream(children[0])
        self.assertEqual(rejected(self, lambda: process.open_stream(children[1])).code, 'too_many_streams')
        other = {'id': 'u', 'key_id': 'k9', 'key_limits': family, 'key_quota': {'root': 'k9', 'day': None, 'used': 0}}
        process.admit(other, 'read')  # another family keeps a bucket of its own
        self.assertEqual(limits.credential_of({'id': 'u', 'key_id': 'k3'}), 'key:k3', 'a key without a family is its own')
        self.assertEqual(limits.credential_of({'id': 'u', 'session_id': 's1', 'key_quota': {'root': 'k1'}}), 'session:s1', 'a session goes on by session')

    def test_t100_the_save_of_a_count_records_no_use(self):
        # T-99 S1-3: the save goes to the row of the root of the family; the use is recorded by the authentication, on the key of the request only
        from memory_platform.auth import QUOTA_SAVE
        self.assertNotIn('last_used_at', QUOTA_SAVE)

    GLOBAL = Settings('unused', rate_limit_per_minute=160, rate_limit_burst=60, write_quota_per_day=9000, streams_per_credential=4)

    def test_t100_the_strictest_limits_of_two_keys(self):
        # fix3 of T-100: a limit of its own replaces the global one in `admit`, so the successor stores a value only when it is what keeps it no less limited than both keys
        # if the global value changes: both keys have it -> the strictest (0, off, the least strict); only one has it -> its value if it is stricter than the global one,
        # else the successor stays without it and follows the global value as the other key does
        defaults = limits.global_key_limits(self.GLOBAL)
        self.assertEqual(defaults, {'rate_per_minute': 160, 'rate_burst': 60, 'write_quota_per_day': 9000, 'streams_per_credential': 4})

        def strictest(first, second, values=defaults):
            return limits.strictest_key_limits(first, second, values)
        self.assertIsNone(strictest(None, None))
        self.assertEqual(strictest({'rate_burst': 5}, None), {'rate_burst': 5})
        self.assertEqual(strictest(None, {'write_quota_per_day': 1}), {'write_quota_per_day': 1})
        self.assertEqual(strictest({'rate_burst': 5, 'write_quota_per_day': 9}, {'rate_burst': 2, 'rate_per_minute': 7}),
                         {'rate_burst': 2, 'rate_per_minute': 7, 'write_quota_per_day': 9})
        self.assertEqual(strictest({'rate_burst': 0}, {'rate_burst': 3}), {'rate_burst': 3}, '0 switches the limit off: any number is stricter')
        self.assertEqual(strictest({'rate_burst': 3}, {'rate_burst': 0}), {'rate_burst': 3}, 'whichever side has the 0')
        self.assertEqual(strictest({'rate_burst': 0}, {'rate_burst': 0}), {'rate_burst': 0})
        self.assertEqual(strictest({'rate_burst': 'lots'}, {'rate_burst': 4}), {'rate_burst': 4}, 'a malformed value is ignored as at run time')
        self.assertIsNone(strictest({'rate_burst': 1000}, {'rate_burst': 'lots'}), 'a malformed issuer follows the global value: 1000 is not stricter than 60')
        # the review of T-100 (probe_rotate.py): a key with a quota of 1 rotated a key of its family with a burst of 1000 and got a successor with a burst of 1000
        self.assertEqual(strictest({'rate_burst': 1000}, {'write_quota_per_day': 1}), {'write_quota_per_day': 1})
        self.assertEqual(strictest({'rate_burst': 0}, {'write_quota_per_day': 1}), {'write_quota_per_day': 1})
        self.assertEqual(strictest({'rate_per_minute': 0}, {'rate_burst': 5}), {'rate_burst': 5}, 'the global rate of the issuer is not off: the successor follows it')
        self.assertIsNone(strictest({'write_quota_per_day': 0}, None), 'an issuer without limits follows the global quota, and so does the successor')
        self.assertIsNone(strictest(None, {'streams_per_credential': 0}))
        # fix3 (C1, B-M1): what is stored does not depend on the global value of the moment of the rotation
        self.assertEqual(strictest({'rate_burst': 500}, None), None, 'a burst of 500 is not stricter than the global 60')
        self.assertEqual(strictest({'rate_burst': 40}, None), {'rate_burst': 40}, 'a stricter own value is kept')
        self.assertIsNone(strictest({'rate_burst': 60}, None), 'fix4 (B4): an own value equal to the global one is not stricter: the successor follows the global value')
        self.assertIsNone(strictest(None, {'write_quota_per_day': 9000}), 'whichever side has it')
        self.assertEqual(strictest({'rate_burst': 59}, None), {'rate_burst': 59}, 'one below the global value is stricter')
        self.assertEqual(strictest({'rate_burst': 40}, {'rate_burst': 500}), {'rate_burst': 40}, 'both own: the strictest, whatever the global value')
        self.assertEqual(strictest({'rate_burst': 500}, {'rate_burst': 800}), {'rate_burst': 500}, 'both own: kept, though above the global value')
        off = dict.fromkeys(defaults, 0)
        self.assertIsNone(strictest({'rate_burst': 0}, None, off), 'with the global value off too, the successor follows it')
        self.assertEqual(strictest({'write_quota_per_day': 7}, None, off), {'write_quota_per_day': 7})

    def test_t100_the_global_value_lowered_after_a_rotation_never_leaves_the_successor_less_limited(self):
        # fix3 of T-100 (C1, B-M1): the invariant, with the global values in force at any moment: measured in rate, burst and quota
        defaults = limits.global_key_limits(self.GLOBAL)

        def settings(value):
            return Settings('unused', rate_limit_per_minute=value, rate_limit_burst=value, write_quota_per_day=value, streams_per_credential=4)

        def admitted(global_value, key_limits, kind):
            process = limits.Limits(settings(global_value), clock=Clock(), wall=Wall())
            actor = {'id': 'u', 'key_id': 'k', 'key_limits': key_limits, 'key_quota': {'root': 'k', 'day': None, 'used': 0}}
            done = 0
            try:
                for _ in range(2000):
                    process.admit(actor, kind)
                    done += 1
            except MemoryError:
                pass
            return done
        all_three = {'rate_per_minute': 500, 'rate_burst': 500, 'write_quota_per_day': 500}
        sides = [None, all_three, {'rate_burst': 20}, {'write_quota_per_day': 30}, {'rate_per_minute': 0, 'rate_burst': 0}, {'rate_burst': 700, 'write_quota_per_day': 10}]

        def mixed_and_stricter(first, second):
            """One key has a limit and the other follows the global value, and the own value is stricter than the global one of the rotation: the successor keeps that value
            (it must not be less limited than the key that has it), so a later global value below it is not followed by the successor; documented, not testable as an invariant."""
            for name in limits.KEY_LIMITS:
                own = [side[name] for side in (first or {}, second or {}) if name in side]
                if len(own) == 1 and own[0] and (not defaults[name] or own[0] < defaults[name]):
                    return True
            return False
        checked = 0
        for rotated in sides:
            for issuer in sides:
                if mixed_and_stricter(rotated, issuer):
                    continue
                checked += 1
                # rotated at the global values of `defaults` (160, 60, 9000); then the operator moves the global value down
                successor = limits.strictest_key_limits(rotated, issuer, defaults)
                for later in (5, 40, 60):  # never above what the rotation saw
                    for kind in ('read', 'write'):
                        with self.subTest(rotated=rotated, issuer=issuer, later=later, kind=kind):
                            self.assertLessEqual(admitted(later, successor, kind), admitted(later, issuer, kind), 'no more than the issuer')
                            self.assertLessEqual(admitted(later, successor, kind), admitted(later, rotated, kind), 'no more than the rotated key')
        self.assertGreater(checked, 10)
        # the probe of the review: the issuer without a rate, the rotated key with 500, the global value of 160 lowered to 10 afterwards
        probe = limits.strictest_key_limits({'rate_per_minute': 500}, None, defaults)
        self.assertIsNone(probe, 'it does not freeze the global 160 as its own value')

    def test_t100_the_successor_of_a_rotation_admits_no_more_than_either_key(self):
        # fix2 of T-100: measured, not only compared: reads at once, writes at once (the bucket and the quota) and streams at once, with the global values of the process
        def admitted(key_limits, kind):
            process = limits.Limits(self.GLOBAL, clock=Clock(), wall=Wall())
            actor = {'id': 'u', 'key_id': 'k', 'key_limits': key_limits, 'key_quota': {'root': 'k', 'day': None, 'used': 0}}
            done = 0
            try:
                for _ in range(300):
                    process.open_stream(actor) if kind == 'stream' else process.admit(actor, kind)
                    done += 1
            except MemoryError:
                pass
            return done
        sides = [None, {'rate_burst': 1000}, {'rate_burst': 0}, {'rate_per_minute': 0}, {'rate_burst': 5}, {'write_quota_per_day': 1}, {'write_quota_per_day': 0},
                 {'streams_per_credential': 0}, {'streams_per_credential': 2}, {'rate_per_minute': 0, 'rate_burst': 2}, {'rate_burst': 'lots'}]
        defaults = limits.global_key_limits(self.GLOBAL)
        for rotated in sides:
            for issuer in sides:
                successor = limits.strictest_key_limits(rotated, issuer, defaults)
                for kind in ('read', 'write', 'stream'):
                    with self.subTest(rotated=rotated, issuer=issuer, kind=kind):
                        self.assertLessEqual(admitted(successor, kind), min(admitted(rotated, kind), admitted(issuer, kind)))

    def test_t100_the_application_hands_its_global_limits_to_the_rotations_of_its_store(self):
        app, _ = quota_app(rate_limit_per_minute=7, rate_limit_burst=8, write_quota_per_day=9, streams_per_credential=10)
        self.assertEqual(app.state.store.key_limit_defaults, {'rate_per_minute': 7, 'rate_burst': 8, 'write_quota_per_day': 9, 'streams_per_credential': 10})
        with patch.dict('os.environ', {'MEMORY_RATE_LIMIT_BURST': '11'}):
            self.assertEqual(limits.global_key_limits()['rate_burst'], 11, 'without settings: those of the environment, as Settings.from_env')

    def test_t100_a_refusal_is_logged_per_key_though_the_family_shares_one_bucket(self):
        # the log names the key that was refused: two keys of one family refused at once are two lines, the same key twice is one
        process = self.process()
        family = {'rate_per_minute': 6, 'rate_burst': 1}
        first, second = ({'id': 'u', 'key_id': kid, 'key_limits': family, 'key_quota': {'root': 'k1', 'day': None, 'used': 0}} for kid in ('k1', 'c1'))
        process.admit(first, 'read')
        with patch.object(limits, 'log_event') as event:
            for actor in (first, second, first, second):
                rejected(self, lambda: process.admit(actor, 'read'))
        self.assertEqual([call.kwargs['key_id'] for call in event.call_args_list], ['k1', 'c1'])

    def test_a_malformed_stored_value_is_ignored_with_one_warning_and_the_global_values_rule(self):
        process = self.process()
        lines, handler = [], logging.Handler(logging.WARNING)
        handler.emit = lambda record: lines.append(observability.JsonFormatter().format(record))
        observability.LOGGER.addHandler(handler)
        self.addCleanup(observability.LOGGER.removeHandler, handler)
        broken = {'id': 'u', 'key_id': 'k1', 'key_limits': {'rate_burst': 'lots', 'bogus': 1}}
        for _ in range(60):
            process.admit(broken, 'read')
        self.assertEqual(rejected(self, lambda: process.admit(broken, 'read')).code, 'rate_limited')  # the global burst of 60
        self.assertEqual([json.loads(line)['event'] for line in lines], ['key_limits_invalid'])
        self.assertEqual(json.loads(lines[0])['key_id'], 'k1')
        self.assertNotIn('lots', lines[0])
        self.assertIsNone(process.key_limits({'id': 'u', 'session_id': 's', 'key_limits': {'rate_burst': 1}}), 'a session has no limits of its own')


class QuotaPersistenceTests(unittest.TestCase):
    """On the isolated PostgreSQL: the count survives a restart (losing at most one batch per key), an exhausted key stays exhausted, and a `FOR SHARE` held on the row of the
    key defers the save without failing the request."""

    def setUp(self):
        from memory_platform.tests.test_store import create_core
        from memory_platform.auth import Auth
        self.store, self.admin, self.pid = create_core()
        self.auth = Auth(self.store, record_use=False)
        import psycopg
        self.psycopg = psycopg

    def key(self, name):
        created = self.store.create_key(self.admin, {'name': name, 'project_ids': [self.pid], 'scopes': ['read', 'write']})
        return created['token'], created['id']

    def process(self, per_day=50, batch=32):
        """One `memory-api` process: its own limits, over the same database (a restart is a new one)."""
        settings = Settings(self.store.dsn, write_quota_per_day=per_day, write_quota_batch=batch)
        return limits.Limits(settings, save=lambda key_id, day, used: limits_save(self.store, key_id, day, used))

    def write(self, process, token, times):
        done = 0
        for _ in range(times):
            try:
                process.admit(self.auth.authenticate_bearer(token), 'write')
                done += 1
            except MemoryError as exc:
                self.assertEqual(exc.code, 'quota_exceeded')
                break
        return done

    def stored(self, key_id):
        with self.psycopg.connect(self.store.dsn) as c:
            return c.execute('SELECT write_quota_day, write_quota_used FROM memory.api_keys WHERE id=%s', (key_id,)).fetchone()

    def test_rotation_copies_limits_and_shares_saved_and_pending_quota_across_generations(self):
        token, key_id = self.key('rotating-quota')
        override = {'write_quota_per_day': 5, 'rate_burst': 7}
        self.store.set_key_limits(key_id, override)
        first = self.process(batch=2)
        self.assertEqual(self.write(first, token, 3), 3)  # two saved, one still pending
        rotated = self.store.rotate_key(self.admin, key_id, 300)
        self.assertEqual(self.auth.authenticate_bearer(rotated['token'])['key_limits'], override)
        self.assertEqual(self.stored(rotated['id']), self.stored(key_id))
        with self.psycopg.connect(self.store.dsn) as c:
            previous_use = c.execute('SELECT last_used_at FROM memory.api_keys WHERE id=%s', (key_id,)).fetchone()
        self.assertEqual(self.write(first, rotated['token'], 1), 1)
        with self.psycopg.connect(self.store.dsn) as c:
            self.assertEqual(c.execute('SELECT last_used_at FROM memory.api_keys WHERE id=%s', (key_id,)).fetchone(), previous_use)
        rotated_again = self.store.rotate_key(self.admin, rotated['id'], 300)
        self.assertEqual(self.stored(rotated_again['id'])[1], 4)
        self.assertEqual(self.write(first, token, 1), 1)  # first key is still in grace
        for generation in (token, rotated['token'], rotated_again['token']):
            self.assertEqual(self.write(first, generation, 1), 0)
            self.assertEqual(self.write(self.process(), generation, 1), 0)

    def test_fix1_t68_a_key_issued_by_a_key_inherits_its_limits_and_spends_its_quota_and_one_issued_by_a_session_starts_its_own(self):
        created = self.store.create_key(self.admin, {'name': 'issuer', 'project_ids': [self.pid], 'scopes': ['read', 'write', 'admin']})
        override = {'write_quota_per_day': 3, 'rate_burst': 7}
        self.store.set_key_limits(created['id'], override)
        first = self.process(batch=1)
        self.assertEqual(self.write(first, created['token'], 2), 2)
        issuer = self.auth.authenticate_bearer(created['token'])
        child = self.store.create_key(issuer, {'name': 'child', 'project_ids': [self.pid], 'scopes': ['read', 'write']})
        self.assertEqual(self.auth.authenticate_bearer(child['token'])['key_limits'], override, 'the limits of the issuer')
        self.assertEqual(self.auth.authenticate_bearer(child['token'])['key_quota']['root'], created['id'], 'the quota family of the issuer')
        self.assertEqual(self.write(self.process(), child['token'], 5), 1, 'a new process reads the saved count of the family: one write of three is left')
        own = self.store.create_key(self.admin, {'name': 'own', 'project_ids': [self.pid], 'scopes': ['read', 'write']})
        fresh = self.auth.authenticate_bearer(own['token'])
        self.assertIsNone(fresh['key_limits'])
        self.assertEqual(fresh['key_quota']['root'], own['id'], 'a key issued without a key starts a family of its own')

    def test_issuing_from_a_child_reads_the_latest_root_count_and_direct_issuer_limits(self):
        grant = {'project_ids': [self.pid], 'scopes': ['read', 'write', 'admin']}
        root = self.store.create_key(self.admin, dict(grant, name='root'))
        owner = self.auth.authenticate_bearer(root['token'])
        child = self.store.create_key(owner, dict(grant, name='child'))
        self.store.set_key_limits(child['id'], {'write_quota_per_day': 3})
        self.assertEqual(self.write(self.process(batch=1), root['token'], 2), 2)
        issuer = self.auth.authenticate_bearer(child['token'])
        leaf = self.store.create_key(issuer, dict(grant, name='leaf', scopes=['read', 'write']))
        self.assertEqual(self.stored(leaf['id']), self.stored(root['id']))
        actor = self.auth.authenticate_bearer(leaf['token'])
        self.assertEqual(actor['key_quota']['root'], root['id'])
        self.assertEqual(actor['key_limits']['write_quota_per_day'], 3)
        self.assertEqual(self.write(self.process(), leaf['token'], 3), 1)

    def user(self, actor, name, grant):
        from memory_platform.tests import test_passwords as pw
        return self.store.create_user(actor, dict(grant, username=name + '-' + self.pid, password=pw.PASSWORD))

    def test_t100_a_key_with_limits_or_whose_family_has_them_creates_no_users_and_its_capabilities_say_so(self):
        # T-99 S1-1a: a key with limits created a user, whose session issued a key with no limits and a family of its own (an escape from set-key-limits and the quota)
        from memory_platform.errors import Forbidden
        grant = {'project_ids': [self.pid], 'scopes': ['read', 'write', 'admin']}
        root = self.store.create_key(self.admin, dict(grant, name='root'))
        child = self.store.create_key(self.auth.authenticate_bearer(root['token']), dict(grant, name='child'))  # issued before the root had limits: none of its own
        plain = self.store.create_key(self.admin, dict(grant, name='plain'))
        self.store.set_key_limits(root['id'], {'write_quota_per_day': 1})
        for name, token in (('own', root['token']), ('family', child['token'])):
            with self.subTest(limits=name):
                bearer = self.auth.authenticate_bearer(token)
                with self.assertRaises(Forbidden):
                    self.user(bearer, 'refused-' + name, grant)
                capabilities = self.store.capabilities(bearer)
                self.assertEqual(capabilities['delegate'], {}, 'no users')
                self.assertEqual(capabilities['delegate_keys'], {self.pid: ['admin', 'read', 'write']}, 'keys still: they inherit the limits and the family')
        free = self.auth.authenticate_bearer(plain['token'])
        self.assertEqual(self.store.capabilities(free)['delegate'], {self.pid: ['admin', 'read', 'write']})
        self.user(free, 'allowed', grant)  # a key whose family has no limits creates users as before

    def test_t100_a_sister_with_limits_or_a_revoked_expired_or_rotated_key_with_them_closes_the_family_to_new_users(self):
        # the review of T-100 (S10, S11): any key of the family counts, not only the row of the root, and whatever its state
        from memory_platform.errors import Forbidden
        grant = {'project_ids': [self.pid], 'scopes': ['read', 'write', 'admin']}
        for state in ('live', 'revoked', 'expired', 'rotated'):
            with self.subTest(sister=state):
                root = self.store.create_key(self.admin, dict(grant, name='root-' + state))
                owner = self.auth.authenticate_bearer(root['token'])
                plain = self.store.create_key(owner, dict(grant, name='plain-' + state))
                sister = self.store.create_key(owner, dict(grant, name='sister-' + state))
                self.store.set_key_limits(sister['id'], {'rate_burst': 5})  # the root and the other child have none
                if state == 'revoked':
                    self.store.revoke_key(self.admin, sister['id'])
                elif state == 'expired':  # B-m3 (fix3): a key that has expired still counts
                    with self.psycopg.connect(self.store.dsn) as c:
                        c.execute("UPDATE memory.api_keys SET expires_at=clock_timestamp()-interval '1 second' WHERE id=%s", (sister['id'],))
                elif state == 'rotated':  # B-m3 (fix3): the old row of a rotation (`replaced_by`) still counts
                    # fix4 (B2): with a grace the old row is alive and keeps `replaced_by`; the successor copied the limits, so clear them: only the old row closes the family
                    # (a query with `AND replaced_by IS NULL` lets the family create users)
                    successor = self.store.rotate_key(self.admin, sister['id'], 300)
                    self.store.set_key_limits(successor['id'], None)
                    with self.psycopg.connect(self.store.dsn) as c:
                        self.assertEqual(c.execute('SELECT limits IS NULL, replaced_by FROM memory.api_keys WHERE id=%s', (successor['id'],)).fetchone(), (True, None))
                        self.assertEqual(c.execute('SELECT limits IS NOT NULL, replaced_by FROM memory.api_keys WHERE id=%s', (sister['id'],)).fetchone(), (True, successor['id']))
                for name, token in (('root', root['token']), ('plain', plain['token'])):
                    bearer = self.auth.authenticate_bearer(token)
                    with self.assertRaises(Forbidden, msg=name):
                        self.user(bearer, 'refused-%s-%s' % (state, name), grant)
                    self.assertEqual(self.store.capabilities(bearer)['delegate'], {}, name)

    def test_t100_a_key_rotates_only_keys_of_its_family_and_the_successor_keeps_the_strictest_limits(self):
        # T-99 S1-1b: a key with limits rotated a sister without them and got a token with no limits
        from memory_platform.errors import Forbidden
        grant = {'project_ids': [self.pid], 'scopes': ['read', 'write', 'admin']}
        limited = self.store.create_key(self.admin, dict(grant, name='limited'))
        sister = self.store.create_key(self.admin, dict(grant, name='sister'))
        self.store.set_key_limits(limited['id'], {'write_quota_per_day': 1, 'rate_burst': 5})
        bearer = self.auth.authenticate_bearer(limited['token'])
        with self.assertRaises(Forbidden):
            self.store.rotate_key(bearer, sister['id'], 0)
        self.assertEqual(self.auth.authenticate_bearer(sister['token'])['key_quota']['root'], sister['id'], 'the sister is untouched')
        child = self.store.create_key(bearer, dict(grant, name='child'))
        self.store.set_key_limits(child['id'], {'rate_burst': 2, 'rate_per_minute': 0})
        # fix3 of T-100: a limit one key lacks follows the global one (here those of the process) and 0 is off, so the rate of the successor is not stored
        self.store.key_limit_defaults = {'rate_per_minute': 120, 'rate_burst': 60, 'write_quota_per_day': 7000, 'streams_per_credential': 4}  # not the defaults
        rotated = self.store.rotate_key(bearer, child['id'], 0)
        got = self.auth.authenticate_bearer(rotated['token'])
        self.assertEqual(got['key_limits'], {'write_quota_per_day': 1, 'rate_burst': 2}, 'the strictest of the rotated key and of the issuer; the rate of the issuer follows the global value, and so does the successor')
        self.assertEqual(got['key_quota']['root'], limited['id'])
        again = self.store.rotate_key(self.admin, rotated['id'], 0)  # without a key: the limits of the rotated key, as before
        self.assertEqual(self.auth.authenticate_bearer(again['token'])['key_limits'], got['key_limits'])
        # a key without limits rotates a key of its family whose quota is off: the successor follows the global quota (not «off») and stores no limit
        free = self.store.create_key(self.admin, dict(grant, name='free'))
        owner = self.auth.authenticate_bearer(free['token'])
        unbounded = self.store.create_key(owner, dict(grant, name='unbounded'))
        self.store.set_key_limits(unbounded['id'], {'write_quota_per_day': 0})
        successor = self.store.rotate_key(owner, unbounded['id'], 0)
        self.assertFalse(self.auth.authenticate_bearer(successor['token'])['key_limits'], 'it follows the global quota and keeps no limit of its own')

    def test_t100_a_rotation_by_a_key_without_defaults_in_the_store_uses_the_global_values_of_the_environment(self):
        # B-M3 (fix3): the `or limits.global_key_limits()` of `rotate_key`: a store that `create_app` did not hand `key_limit_defaults` (here none) asks the environment
        grant = {'project_ids': [self.pid], 'scopes': ['read', 'write', 'admin']}
        issuer = self.store.create_key(self.admin, dict(grant, name='env-issuer'))
        self.store.set_key_limits(issuer['id'], {'rate_burst': 3})
        bearer = self.auth.authenticate_bearer(issuer['token'])
        self.assertFalse(getattr(self.store, 'key_limit_defaults', None), 'no defaults in this store')
        for burst, expected in (('11', {'rate_burst': 3}), ('2', None)):
            with self.subTest(env_burst=burst), patch.dict('os.environ', {'MEMORY_RATE_LIMIT_BURST': burst}):
                child = self.store.create_key(bearer, dict(grant, name='env-child-' + burst))
                self.store.set_key_limits(child['id'], {'write_quota_per_day': 0})  # a child inherits the limits of its issuer: give it others, with no burst
                rotated = self.store.rotate_key(bearer, child['id'], 0)
                got = self.auth.authenticate_bearer(rotated['token'])['key_limits']
                self.assertEqual(got or None, expected, 'burst 3 of the issuer against the global %s of the environment' % burst)

    def test_t100_a_write_of_a_child_does_not_record_a_use_of_the_root(self):
        # T-99 S1-3: the save of the count of the family went to the row of the root and moved its last use
        grant = {'project_ids': [self.pid], 'scopes': ['read', 'write', 'admin']}
        issuer = self.store.create_key(self.admin, dict(grant, name='issuer'))
        child = self.store.create_key(self.auth.authenticate_bearer(issuer['token']), dict(grant, name='child', scopes=['read', 'write']))
        with self.psycopg.connect(self.store.dsn) as c:
            c.execute('UPDATE memory.api_keys SET last_used_at=NULL WHERE id=%s', (issuer['id'],))
        self.assertEqual(self.write(self.process(batch=1), child['token'], 1), 1)  # a batch of 1: saved at once on the row of the root
        self.assertEqual(self.stored(issuer['id'])[1], 1, 'the count went to the root')
        with self.psycopg.connect(self.store.dsn) as c:
            self.assertIsNone(c.execute('SELECT last_used_at FROM memory.api_keys WHERE id=%s', (issuer['id'],)).fetchone()[0])

    def test_after_a_crash_the_exhausted_key_stays_exhausted_and_the_others_lose_at_most_one_batch(self):
        spent, spent_id = self.key('spent')
        busy, busy_id = self.key('busy')
        first = self.process(per_day=50, batch=32)
        self.assertEqual(self.write(first, spent, 60), 50)
        self.assertEqual(self.write(first, busy, 40), 40)
        today = limits.utc_day(datetime.now(timezone.utc))
        self.assertEqual(self.stored(spent_id), (today, 50))  # saved when the quota was reached
        self.assertEqual(self.stored(busy_id), (today, 32))  # one batch saved, 8 pending
        # the process dies without its shutdown: a new one over the same database
        second = self.process(per_day=50, batch=32)
        self.assertEqual(self.write(second, spent, 5), 0, 'the exhausted key is still 429 after the restart')
        self.assertEqual(self.write(second, busy, 100), 18, 'the busy key lost its 8 unsaved writes: less than one batch of 32')
        self.assertEqual(self.stored(busy_id), (today, 50))

    def test_after_an_orderly_shutdown_nothing_is_lost(self):
        token, key_id = self.key('orderly')
        first = self.process(per_day=50, batch=32)
        self.assertEqual(self.write(first, token, 40), 40)
        first.close()
        self.assertEqual(self.stored(key_id)[1], 40)
        self.assertEqual(self.write(self.process(per_day=50, batch=32), token, 100), 10)

    def test_a_share_lock_on_the_row_of_the_key_does_not_fail_the_request_and_the_save_is_deferred(self):
        token, key_id = self.key('locked')
        process = self.process(per_day=50, batch=2)
        holder = self.psycopg.connect(self.store.dsn)
        self.addCleanup(holder.close)
        holder.execute('SELECT 1 FROM memory.api_keys WHERE id=%s FOR SHARE', (key_id,))  # as `extended_store.py` and `corpus_answers.py` take
        started = time.monotonic()
        self.assertEqual(self.write(process, token, 2), 2, 'the batch is full and the save cannot take the row: the request still goes on')
        self.assertLess(time.monotonic() - started, 5, 'the save gave up at its short lock_timeout')
        self.assertEqual(self.stored(key_id)[1], 0)
        holder.rollback()
        process.quota.clock = lambda: time.monotonic() + limits.QUOTA_SAVE_RETRY + 1
        self.assertEqual(self.write(process, token, 1), 1)
        self.assertEqual(self.stored(key_id)[1], 3, 'the next write after the retry saves the count')

    def test_the_save_never_lowers_a_count_nor_goes_back_a_day(self):
        token, key_id = self.key('monotonic')
        today = limits.utc_day(datetime.now(timezone.utc))
        limits_save(self.store, key_id, today, 7)
        limits_save(self.store, key_id, today, 3)  # an older count that arrives late
        self.assertEqual(self.stored(key_id), (today, 7))
        limits_save(self.store, key_id, today - timedelta(days=1), 20)  # yesterday's count, late
        self.assertEqual(self.stored(key_id), (today, 7))
        limits_save(self.store, key_id, today + timedelta(days=1), 2)  # a new day starts again from its own count
        self.assertEqual(self.stored(key_id), (today + timedelta(days=1), 2))


def limits_save(store, key_id, day, used):
    from memory_platform.auth import save_write_quota
    return save_write_quota(store, key_id, day, used)


if __name__ == '__main__':
    unittest.main()
