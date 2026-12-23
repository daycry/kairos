"""C-04 / CA-21, R-01: the heartbeat file of the worker. It holds the DEADLINE (epoch seconds) by which the next beat is due. The loop writes it once per turn
(now + the longest wait of a turn + a margin) and the lease heartbeat of a running job writes it too (now + the renewal period lease/3 + a margin), both only
while the last access to the database worked and never before the first one; `memory-worker` is `unhealthy` once the deadline has passed, whatever the lease is.
Time is driven by the test (injected clock and waiter), never waited for."""
import asyncio
import itertools
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import psycopg
import yaml

from memory_platform.config import Settings
from memory_platform.worker import HEARTBEAT_FILE, HEARTBEAT_MARGIN, STORE_OK_MAX_AGE, Worker

ROOT = Path(__file__).resolve().parents[3]
TURN = 60.0 + HEARTBEAT_MARGIN  # the longest wait of a turn (`worker_db_backoff_max` of these tests) plus the margin
DOWN = psycopg.OperationalError('connection to server at "10.20.30.40", port 5432 failed: Connection refused')


def settings(**changes):
    return Settings('unused', **{'lease_seconds': 240, 'max_attempts': 3, 'worker_db_backoff_max': 60.0, **changes})


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


class HeartbeatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'heartbeat'
        self.clock = Clock()
        self.store = Mock()
        self.store.claim_job.return_value = None

    def worker(self, waiter, heartbeat_file='default', **changes):
        path = self.path if heartbeat_file == 'default' else heartbeat_file
        return Worker(self.store, settings(**changes), {'extract': Mock()}, clock=self.clock, rng=lambda: 1.0, waiter=waiter, heartbeat_file=path)

    def stamp(self):
        return float(self.path.read_text(encoding='utf-8')) if self.path.exists() else None

    async def run_turns(self, turns, step, claims=None):
        """Run the loop for `turns` turns; each wait records the heartbeat file, moves the clock `step` seconds and, after the last turn, stops the worker.
        `claims`: what `claim_job` answers in turn (an exception is raised; after the list, nothing)."""
        seen, holder, count = [], [], itertools.count(1)
        async def waiter(seconds):
            seen.append(self.stamp())
            self.clock.now += step
            if next(count) >= turns:
                holder[0].stopping.set()
        worker = self.worker(waiter)
        holder.append(worker)
        outcomes = iter(claims or [])
        def claim(*args):
            outcome = next(outcomes, None)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome
        self.store.claim_job.side_effect = claim
        await asyncio.wait_for(worker.run(), 5)
        return seen

    async def test_the_file_holds_the_deadline_of_the_next_beat_and_advances_in_every_healthy_turn(self):
        seen = await self.run_turns(4, 7)
        # turn 1 beats before any access to the database: nothing is written; from turn 2 on the file says "the next beat is due at now + TURN"
        self.assertEqual(seen, [None, 1007.0+TURN, 1014.0+TURN, 1021.0+TURN])

    async def test_it_never_beats_before_the_first_access_to_the_database_that_works(self):
        """A worker that starts with the database down has no access that worked: the construction of the worker is not one."""
        self.assertIsNone(self.worker(AsyncMock()).last_store_ok)
        seen = await self.run_turns(5, 100, [DOWN]*5)
        self.assertEqual(seen, [None]*5)

    async def test_it_stops_advancing_when_the_database_has_been_down_longer_than_the_threshold(self):
        self.assertEqual(STORE_OK_MAX_AGE, 120.0)
        seen = await self.run_turns(6, 100, [None]+[DOWN]*5)
        # the claim of turn 1 worked (clock 1000), none after that. Turn 2 (age 100) beats; from age 200 on, no: the deadline stays the one of turn 2 and passes.
        last = 1100.0+TURN
        self.assertEqual(seen, [None, last, last, last, last, last])
        self.assertLessEqual(last, 1000.0+STORE_OK_MAX_AGE+TURN, 'the last deadline is at most the last good access + the age limit + one turn')

    async def test_it_advances_again_when_the_database_answers_again(self):
        seen = await self.run_turns(7, 100, [None, DOWN, DOWN, DOWN, None, None, None])
        self.assertEqual(seen[:4], [None, 1100.0+TURN, 1100.0+TURN, 1100.0+TURN])
        self.assertEqual(seen[5:], [1500.0+TURN, 1600.0+TURN], 'the claim of turn 5 worked: the heartbeat comes back in the next turns')

    async def test_a_long_lease_keeps_the_worker_healthy_during_a_long_job_and_the_deadline_lapses_without_the_database(self):
        """The renewal comes every lease/3 (300 s here): its deadline is that period plus the margin, so a probe never sees it lapse while renewals work."""
        job = {'id': 'job', 'fence': 4, 'attempts': 1, 'destination': 'extract', 'policy': {}, 'payload': {'title': 'Source', 'content': 'Synthetic summary'}}
        self.store.claim_job.return_value = job
        self.store.renew_lease.return_value = True
        beats = []
        async def tick(seconds):
            self.clock.now += 300  # lease/3
            await asyncio.sleep(0)
        async def slow(source):
            while len(beats) < 4:  # the job ends only after the renewals of its lease have beaten four times
                await asyncio.sleep(0.01)
            return {'payload': {'title': 'Lesson', 'content': 'Synthetic summary'}, 'status': 'extracted'}
        worker = Worker(self.store, settings(lease_seconds=900), {'extract': Mock(extract=slow)}, clock=self.clock, rng=lambda: 1.0, waiter=AsyncMock(),
                        heartbeat_wait=tick, heartbeat_file=self.path)
        beat = worker.beat
        def spy(*args, **kwargs):
            written = beat(*args, **kwargs)
            beats.append((self.clock.now, self.stamp()))
            return written
        worker.beat = spy
        await asyncio.wait_for(worker.run_once(), 5)
        self.assertGreaterEqual(len(beats), 4)
        for (at, deadline), (next_at, _) in zip(beats, beats[1:]):
            self.assertEqual(deadline, at+300+HEARTBEAT_MARGIN)
            self.assertLess(next_at, deadline, 'the next renewal arrives before the deadline of this one: a probe never finds it passed')
        # the database goes away after the last renewal: no beat can be written any more, so the deadline lapses at most renewal period + margin after it
        last_at, last_deadline = beats[-1]
        self.clock.now = worker.last_store_ok+STORE_OK_MAX_AGE+1
        self.assertFalse(worker.beat())
        self.assertEqual(self.stamp(), last_deadline)
        self.assertLessEqual(last_deadline-last_at, 900/3+HEARTBEAT_MARGIN)

    async def drive_loop(self, lease, backoff, length, renewals=None, probe_every=30.0):
        """The REAL sequence of the service: an idle turn, then the loop's own beat, the claim of a job and the job of `length` seconds on a simulated clock, with the
        probe of the healthcheck every `probe_every` seconds. Returns (probes, worker): each probe is (clock, deadline in the file or None, healthy)."""
        job = {'id': 'job', 'fence': 4, 'attempts': 1, 'destination': 'extract', 'policy': {}, 'payload': {'title': 'Source', 'content': 'Synthetic summary'}}
        claims = iter([None, job])
        self.store.claim_job.side_effect = lambda *args: next(claims, None)
        outcomes = iter(renewals or [])
        def renew(*args):
            outcome = next(outcomes, True)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome
        self.store.renew_lease.side_effect = renew
        probes, holder = [], []
        def probe():
            deadline = self.stamp()
            probes.append((self.clock.now, deadline, deadline is not None and deadline >= self.clock.now))
        parked = {'until': None}  # when the lease heartbeat, waiting in `hb_wait`, is due; stale (<= now) while it is renewing: the store call runs in a real thread
        async def hb_wait(seconds):
            target = parked['until'] = self.clock.now+seconds
            while self.clock.now < target:
                await asyncio.sleep(0)
        async def waiter(seconds):
            self.clock.now += 1  # the idle turn before the job
        async def slow(source):
            end = self.clock.now+length
            while self.clock.now < end:
                self.clock.now += probe_every
                probe()
                for _ in range(20000):  # let the heartbeat finish what is due before the clock moves again (no race with the thread of the store call)
                    await asyncio.sleep(0)
                    if parked['until'] is not None and parked['until'] > self.clock.now:
                        break
            holder[0].stopping.set()
            return {'payload': {'title': 'Lesson', 'content': 'Synthetic summary'}, 'status': 'extracted'}
        worker = Worker(self.store, settings(lease_seconds=lease, worker_db_backoff_max=backoff), {'extract': Mock(extract=slow)}, clock=self.clock, rng=lambda: 1.0,
                        waiter=waiter, heartbeat_wait=hb_wait, heartbeat_file=self.path)
        holder.append(worker)
        await asyncio.wait_for(worker.run(), 20)
        return probes, worker

    async def test_the_probe_never_finds_the_deadline_passed_between_the_claim_and_the_first_renewal_for_any_lease_and_backoff(self):
        """The loop beats with the longest wait of a turn (backoff max + margin); a job that outlives that before its first renewal (lease/3) must not look dead."""
        for lease in (240, 900, 3600):
            for backoff in (1.0, 60.0, 600.0):
                with self.subTest(lease=lease, backoff=backoff):
                    self.clock.now = 1000.0
                    self.path.unlink(missing_ok=True)
                    probes, worker = await self.drive_loop(lease, backoff, max(lease*1.2, backoff+HEARTBEAT_MARGIN+120))
                    self.assertGreater(len(probes), 4)
                    self.assertGreater(probes[-1][0]-probes[0][0], backoff+HEARTBEAT_MARGIN, 'the job is longer than the deadline of the loop beat')
                    self.assertEqual([p for p in probes if not p[2]], [], 'a probe of the healthcheck found the deadline of a healthy worker passed')

    async def test_a_failed_renewal_is_repeated_after_a_short_wait_while_the_lease_lives_and_the_worker_stays_healthy(self):
        """One renewal that fails (a one-second cut, an answered transient error) is not waited out for another lease/3: it is repeated after the wait of a claim."""
        for failure in (DOWN, psycopg.errors.SerializationFailure('could not serialize')):
            with self.subTest(failure=type(failure).__name__):
                self.clock.now = 1000.0
                self.path.unlink(missing_ok=True)
                probes, worker = await self.drive_loop(900, 60.0, 1100, renewals=[failure])
                self.assertEqual([p for p in probes if not p[2]], [])
                self.assertEqual(self.store.renew_lease.call_count > 3, True)

    async def test_the_retry_of_a_renewal_waits_at_most_the_backoff_max_and_never_past_the_lease(self):
        job = {'id': 'job', 'fence': 4, 'attempts': 1, 'destination': 'extract', 'policy': {}, 'payload': {'title': 'Source', 'content': 'Synthetic summary'}}
        self.store.claim_job.return_value = job
        self.store.renew_lease.side_effect = [DOWN]*60+[True]*50
        waits, holder = [], []
        async def hb_wait(seconds):
            waits.append(seconds)
            self.clock.now += seconds
            await asyncio.sleep(0)
        async def slow(source):
            while len(waits) < 40:
                await asyncio.sleep(0)
            return {'payload': {'title': 'Lesson', 'content': 'Synthetic summary'}, 'status': 'extracted'}
        worker = Worker(self.store, settings(lease_seconds=900, worker_db_backoff_max=20.0), {'extract': Mock(extract=slow)}, clock=self.clock, rng=lambda: 1.0,
                        waiter=AsyncMock(), heartbeat_wait=hb_wait, heartbeat_file=self.path)
        await asyncio.wait_for(worker.run_once(), 20)
        self.assertEqual(waits[0], 300, 'the first renewal comes at lease/3')
        shorts = [w for w in waits[1:] if w < 300]
        self.assertTrue(shorts and max(shorts) <= 20.0, 'the retries wait at most the backoff max')
        self.assertEqual(shorts[:6], [1.0, 2.0, 4.0, 8.0, 16.0, 20.0], 'growing like the wait of a claim')
        # once the lease this worker keeps has run out, a failed renewal is not repeated every few seconds: back to the period
        self.assertEqual(waits[-1], 300, 'after the lease ran out the wait is the period again')

    async def test_a_renewal_the_database_refuses_is_never_repeated(self):
        """`renew_lease` False: the lease or fence is no longer ours; the heartbeat ends and marks it lost, it does not try again."""
        job = {'id': 'job', 'fence': 4, 'attempts': 1, 'destination': 'extract', 'policy': {}, 'payload': {'title': 'Source', 'content': 'Synthetic summary'}}
        self.store.claim_job.return_value = job
        self.store.renew_lease.return_value = False
        async def hb_wait(seconds):
            self.clock.now += seconds
            await asyncio.sleep(0)
        async def slow(source):
            for _ in range(50):
                await asyncio.sleep(0)
            return {'payload': {'title': 'Lesson', 'content': 'Synthetic summary'}, 'status': 'extracted'}
        worker = Worker(self.store, settings(lease_seconds=900), {'extract': Mock(extract=slow)}, clock=self.clock, rng=lambda: 1.0, waiter=AsyncMock(),
                        heartbeat_wait=hb_wait, heartbeat_file=self.path)
        await asyncio.wait_for(worker.run_once(), 20)
        self.assertEqual(self.store.renew_lease.call_count, 1)
        self.store.complete_job.assert_not_called()

    async def test_a_heartbeat_file_that_cannot_be_written_does_not_stop_the_worker(self):
        seen, holder = [], []
        async def waiter(seconds):
            seen.append(seconds)
            if len(seen) >= 3:
                holder[0].stopping.set()
        worker = self.worker(waiter, heartbeat_file=Path(self.directory.name) / 'missing' / 'heartbeat')
        holder.append(worker)
        await asyncio.wait_for(worker.run(), 5)
        self.assertEqual(len(seen), 3)

    async def test_without_a_file_the_worker_writes_nothing(self):
        holder = []
        async def waiter(seconds):
            holder[0].stopping.set()
        worker = self.worker(waiter, heartbeat_file=None)
        holder.append(worker)
        await asyncio.wait_for(worker.run(), 5)
        self.assertFalse(self.path.exists())
        self.assertFalse(worker.beat())


class LostLeaseTests(unittest.IsolatedAsyncioTestCase):
    """T-64, debts n.º 6 and 7 of the review of phase 9: a job whose lease is lost is cancelled (it can no longer write its result, and while it ran on without beating the worker
    turned `unhealthy`), and two mutants of the heartbeat code that survived the earlier tests are killed."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'heartbeat'
        self.clock = Clock()
        self.store = Mock()
        self.job = {'id': 'job', 'fence': 4, 'attempts': 1, 'destination': 'extract', 'policy': {}, 'payload': {'title': 'Source', 'content': 'Synthetic summary'}}
        self.store.claim_job.return_value = self.job
        self.result = {'payload': {'title': 'Lesson', 'content': 'Synthetic summary'}, 'status': 'extracted'}

    def stamp(self):
        return float(self.path.read_text(encoding='utf-8')) if self.path.exists() else None

    async def test_a_job_is_cancelled_when_its_lease_is_lost_and_its_row_is_left_alone(self):
        """`renew_lease` says False: the fence is no longer ours. The provider call is cancelled at once (it would run to its deadline without a beat), nothing is written for the job
        (`complete_job` and `fail_job` are the new owner's business: their fence would refuse ours anyway) and the worker goes on."""
        self.store.renew_lease.return_value = False
        events = []

        async def hb_wait(seconds):
            self.clock.now += seconds
            await asyncio.sleep(0)

        async def slow(source):
            try:
                await asyncio.sleep(3)  # far longer than the renewal takes, far shorter than any real deadline
            except asyncio.CancelledError:
                events.append('cancelled')
                raise
            events.append('finished')
            return self.result
        worker = Worker(self.store, settings(lease_seconds=900), {'extract': Mock(extract=slow)}, clock=self.clock, rng=lambda: 1.0, waiter=AsyncMock(), heartbeat_wait=hb_wait,
                        heartbeat_file=self.path)
        self.assertTrue(await asyncio.wait_for(worker.run_once(), 30))
        self.assertEqual(events, ['cancelled'], 'the job was not left to run on to its deadline')
        self.store.complete_job.assert_not_called()
        self.store.fail_job.assert_not_called()
        self.store.renew_lease.assert_called_once()
        self.assertTrue(worker.stopping.is_set() is False, 'the worker itself carries on')

    async def test_cancelling_the_job_of_a_lost_lease_does_not_swallow_a_cancellation_from_outside(self):
        self.store.renew_lease.return_value = True
        started = asyncio.Event()

        async def hb_wait(seconds):
            await asyncio.sleep(3600)

        async def slow(source):
            started.set()
            await asyncio.sleep(3600)
        worker = Worker(self.store, settings(lease_seconds=900), {'extract': Mock(extract=slow)}, clock=self.clock, rng=lambda: 1.0, waiter=AsyncMock(), heartbeat_wait=hb_wait)
        task = asyncio.create_task(worker.run_once())
        await asyncio.wait_for(started.wait(), 5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(task, 5)
        self.store.complete_job.assert_not_called()

    async def test_a_lease_that_lives_is_not_cancelled_and_its_result_is_written(self):
        self.store.renew_lease.return_value = True
        renewals = []

        async def hb_wait(seconds):
            await asyncio.sleep(0.05)

        async def slow(source):
            while not self.store.renew_lease.call_count:  # the job ends only after a renewal that worked
                await asyncio.sleep(0.05)
            renewals.append(self.store.renew_lease.call_count)
            return self.result
        worker = Worker(self.store, settings(lease_seconds=900), {'extract': Mock(extract=slow)}, clock=self.clock, rng=lambda: 1.0, waiter=AsyncMock(), heartbeat_wait=hb_wait)
        await asyncio.wait_for(worker.run_once(), 30)
        self.assertTrue(renewals)
        self.store.complete_job.assert_called_once()

    async def test_the_wait_before_repeating_a_renewal_never_passes_the_end_of_the_lease(self):
        """Mutant «no lease cap in the renewal retry» (`left` out of `min(period, backoff, left)`): with a 30 s lease (period 10 s) the waits after the first renewal that fails grow
        1, 2, 4, 8 s and the next would be 16 s with 5 s of lease left: it must wait 5 s (the end of the lease), not 10 s (the period) nor 16 s."""
        self.store.renew_lease.side_effect = [DOWN] * 60
        waits = []

        async def hb_wait(seconds):
            waits.append(seconds)
            self.clock.now += seconds
            await asyncio.sleep(0)

        async def slow(source):
            while len(waits) < 6:
                await asyncio.sleep(0)
            return self.result
        worker = Worker(self.store, settings(lease_seconds=30, worker_db_backoff_max=60.0), {'extract': Mock(extract=slow)}, clock=self.clock, rng=lambda: 1.0, waiter=AsyncMock(),
                        heartbeat_wait=hb_wait)
        await asyncio.wait_for(worker.run_once(), 20)
        self.assertEqual(waits[:6], [10, 1.0, 2.0, 4.0, 8.0, 5.0])
        end = 1000.0 + 30
        reached = 1000.0
        for wait in waits[:6]:
            reached += wait
            self.assertLessEqual(reached, end, 'a retry never sleeps past the end of the lease this worker keeps')

    async def test_the_loop_beats_before_the_wait_that_follows_a_failure_even_when_the_last_beat_is_old(self):
        """Mutant «no beat before the backoff wait» (`self.beat()` out of the `store_failures` branch of `run`): the claim beat at 1000 (deadline 1140); the job takes 50 s and its
        result cannot be written (the database went away: the write is given up after its 1 s budget); the loop must then beat (the last access that worked is 60 s old) so that the
        deadline covers the wait that follows (now + backoff max + margin), not leave the claim's deadline to pass."""
        async def slow(source):
            self.clock.now += 50
            return self.result
        self.store.complete_job.side_effect = DOWN
        seen, holder = [], []

        async def waiter(seconds):
            seen.append(self.stamp())
            self.clock.now += 10
            if len(seen) >= 2:
                holder[0].stopping.set()
        claims = iter([self.job])
        self.store.claim_job.side_effect = lambda *args: next(claims, None)
        worker = Worker(self.store, settings(lease_seconds=240, worker_write_retry_seconds=1), {'extract': Mock(extract=slow)}, clock=self.clock, rng=lambda: 1.0, waiter=waiter,
                        heartbeat_file=self.path)
        holder.append(worker)
        await asyncio.wait_for(worker.run(), 10)
        self.assertEqual(seen[0], 1000.0 + 240 / 3 + HEARTBEAT_MARGIN, 'the claim beat is what the file holds while the result is retried')
        self.assertEqual(seen[1], 1060.0 + TURN, 'the loop beat before waiting: now (1060) + backoff max + margin')


class ComposeHealthcheckTests(unittest.TestCase):
    def setUp(self):
        self.compose = yaml.safe_load((ROOT / 'docker-compose.yml').read_text(encoding='utf-8'))
        self.service = self.compose['services']['memory-worker']
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'heartbeat'

    def probe(self):
        """Run the python of the Compose healthcheck (exec form, no shell) against a temp file in place of the container's path; its exit code is the verdict."""
        test = self.service['healthcheck']['test']
        self.assertEqual(test[:3], ['CMD', 'python', '-c'], 'exec form: no shell interpolation')
        code = test[3]
        self.assertIn(HEARTBEAT_FILE, code)
        return subprocess.run([sys.executable, '-I', '-c', code.replace(HEARTBEAT_FILE, str(self.path).replace(chr(92), '/'))], capture_output=True, timeout=30).returncode

    def test_the_file_is_on_the_tmpfs_of_a_read_only_service(self):
        self.assertEqual(HEARTBEAT_FILE, '/tmp/kairos-worker-heartbeat')
        self.assertTrue(self.service['read_only'])
        self.assertIn('/tmp', self.service['tmpfs'])

    def test_the_healthcheck_compares_the_deadline_of_the_file_with_the_clock_and_not_its_age(self):
        check = self.service['healthcheck']
        self.assertNotIn('st_mtime', ' '.join(check['test']))
        self.assertIn('start_period', check)
        self.assertEqual(check['retries'], 3)
        self.assertEqual(check['interval'], '30s')

    def test_the_probe_is_healthy_before_the_deadline_and_unhealthy_after_it_or_without_a_readable_one(self):
        self.assertEqual(self.probe(), 1, 'no file: unhealthy')
        self.path.write_text(f'{time.time()+600:.3f}\n', encoding='utf-8')
        self.assertEqual(self.probe(), 0, 'deadline in the future, however old the file is')
        self.path.write_text(f'{time.time()-1:.3f}\n', encoding='utf-8')
        self.assertEqual(self.probe(), 1, 'deadline passed')
        self.path.write_text('not a number\n', encoding='utf-8')
        self.assertEqual(self.probe(), 1)
        self.path.write_text('', encoding='utf-8')
        self.assertEqual(self.probe(), 1)

    def test_what_the_worker_writes_is_what_the_probe_reads(self):
        worker = Worker(Mock(), settings(lease_seconds=900), {'extract': Mock()}, heartbeat_file=self.path)  # real clocks
        self.assertFalse(worker.beat(), 'no access to the database yet: no file')
        self.assertEqual(self.probe(), 1)
        worker.last_store_ok = worker.clock()
        self.assertTrue(worker.beat(300))
        self.assertEqual(self.probe(), 0)
        self.assertAlmostEqual(float(self.path.read_text(encoding='utf-8'))-time.time(), 300+HEARTBEAT_MARGIN, delta=5)

    def test_the_documentation_gives_the_time_to_unhealthy_from_the_deadline(self):
        text = (ROOT / 'docs/operations-monitoring.es.md').read_text(encoding='utf-8')
        self.assertIn(HEARTBEAT_FILE, text)
        self.assertIn('plazo del último latido', text)
        self.assertIn('interval × retries', text)
        self.assertNotIn('270 s', text)


class QueueHealthTests(unittest.TestCase):
    """A9 (identity-oauth T-84, CA-65): `GET /v1/queue` sees a worker through the lease of the job it runs. The heartbeat above is a file of its container, so an idle worker is not seen, and the answer says it."""

    def test_a_worker_is_in_the_queue_while_it_holds_a_lease_and_an_idle_one_is_declared_invisible(self):
        from memory_platform.routes_overview import queue_health
        from memory_platform.tests.test_store import create_core, event
        store, admin, project = create_core(extraction=True)
        name = 'worker-'+project

        def seen():
            health = queue_health(store, admin)
            self.assertIs(health['idle_workers_visible'], False)
            return [worker for worker in health['workers'] if worker['worker_id'] == name]
        self.assertEqual(seen(), [])
        store.ingest_event(admin, event(project))
        with store.transaction() as c:  # the database is shared with other tests: this job goes first
            c.execute('UPDATE memory.jobs SET priority=-1 WHERE project_id=%s', (project,))
        job = store.claim_job(name, 60)
        self.assertEqual(job['project_id'], project)
        self.assertEqual([(worker['running'], worker['lease_expired']) for worker in seen()], [(1, False)])
        store.fail_job(job['id'], job['fence'], 'fixture')
        self.assertEqual(seen(), [])
