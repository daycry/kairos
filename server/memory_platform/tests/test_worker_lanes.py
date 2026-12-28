"""The two lanes of the worker (T-06 and T-07 of search-and-worker): one takes the extractions, the other everything else, in the same process.

The claims run against a real PostgreSQL, in a database of its own so that the queue holds only what the test puts in it. The rules of the process (one heartbeat for the two lanes, a lane
that breaks, the stop) run against a mock store, with the clock and the waits driven by the test."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import inspect
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from unittest.mock import AsyncMock, Mock, patch

import psycopg

from memory_platform import store_jobs, worker as worker_module
from memory_platform.config import Settings, worker_lanes
from memory_platform.store import Store
from memory_platform.tests.fault_proxy import FaultProxy, expire_lease
from memory_platform.tests.test_store import create_core, event, extraction_receipt
from memory_platform.worker import HEARTBEAT_MARGIN, STORE_OK_MAX_AGE, Worker, lane_workers, run_lanes

LANES = ('extract', 'index')
TURN = 60.0 + HEARTBEAT_MARGIN  # the longest wait of a turn (`worker_db_backoff_max` of these tests) plus the margin
VECTOR = [0.1, 0.2, 0.3]
CLAIMABLE = "((state IN ('pending','unknown') AND available_at<=clock_timestamp()) OR (state='running' AND lease_until<clock_timestamp()))"


def settings(**changes):
    return Settings('unused', **{'embedding_model': 'fixture', 'lease_seconds': 240, 'max_attempts': 3, 'worker_db_backoff_max': 60.0, **changes})


async def soon(_seconds):
    """A wait of the loop that lasts next to nothing."""
    await asyncio.sleep(0.01)


async def until(condition, seconds=30):
    """Wait for something that happens in another task or thread, and fail when it does not."""
    limit = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > limit:
            raise AssertionError('it did not happen in time')
        await asyncio.sleep(0.01)


class Embed:
    """An embedding provider that answers at once, or when `gate` opens."""
    def __init__(self, gate=None):
        self.gate, self.started = gate, asyncio.Event()

    async def embed(self, _text):
        self.started.set()
        if self.gate:
            await self.gate.wait()
        return {'embedding': VECTOR, 'model': 'fixture', 'verified': True}


class Extract:
    def __init__(self, gate=None):
        self.gate, self.started, self.calls = gate, asyncio.Event(), 0

    async def extract(self, _source):
        self.calls += 1
        self.started.set()
        if self.gate:
            await self.gate.wait()
        return extraction_receipt()


TEMPLATE = {}  # one migrated database with its project, copied for each test: migrating one takes seconds


def tearDownModule():
    if TEMPLATE:
        with psycopg.connect(os.environ['MEMORY_TEST_DSN'], autocommit=True) as admin:
            admin.execute(f"DROP DATABASE IF EXISTS {TEMPLATE['name']} WITH (FORCE)")
        TEMPLATE.clear()


class OwnDatabase:
    """A database of its own per test, with a project where every memory queues an extraction and an embedding."""
    def setUp(self):
        dsn = os.getenv('MEMORY_TEST_DSN')
        if not dsn:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        from psycopg.conninfo import make_conninfo
        name = 'lanes_' + uuid.uuid4().hex[:12]

        def admin(sql):
            with psycopg.connect(dsn, autocommit=True) as c:
                c.execute(sql)
        if not TEMPLATE:
            admin('CREATE DATABASE lanes_template')
            TEMPLATE['name'] = 'lanes_template'
            with patch.dict(os.environ, {'MEMORY_TEST_DSN': make_conninfo(dsn, dbname='lanes_template')}):
                TEMPLATE['project'] = create_core(extraction=True)[1:]
        admin(f'CREATE DATABASE {name} TEMPLATE lanes_template')
        self.addCleanup(admin, f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')
        self.dsn = make_conninfo(dsn, dbname=name)
        self.store, (self.actor, self.pid) = Store(self.dsn), TEMPLATE['project']
        self.store.extraction_enabled = self.store.embedding_enabled = True

    def ingest(self, generate=True):
        """A new memory; returns {destination: job id}."""
        value = event(self.pid, generate=generate)
        self.store.ingest_event(self.actor, value)
        return {row['destination']: row['id'] for row in self.query('SELECT id,destination FROM memory.jobs WHERE item_id=%s', value['item_id'])}

    def query(self, sql, *params):
        with self.store.transaction() as c:
            cursor = c.execute(sql, params or None)
            return cursor.fetchall() if cursor.description else []

    def job(self, job_id):
        return self.query('SELECT * FROM memory.jobs WHERE id=%s', job_id)[0]

    def claim(self, lane=None, worker_id='test', lease=240):
        return store_jobs.claim(self.store, worker_id, lease, lane)

    def drain(self, lane=None):
        """Every job that lane takes, in the order it takes them."""
        taken = []
        while job := self.claim(lane):
            taken.append(job['id'])
        return taken


class ClaimTests(OwnDatabase, unittest.TestCase):
    def mixed_queue(self):
        """Extractions, embeddings and jobs of a retired destination; waiting, to reconcile and with the lease expired. Returns {id: destination}."""
        for index in range(18):
            jobs = self.ingest()
            state = ('pending', 'unknown', 'running')[index % 3]
            for job_id in jobs.values():
                self.query("UPDATE memory.jobs SET state=%s,attempts=%s,lease_until=CASE WHEN %s='running' THEN timestamptz '2000-01-01' END WHERE id=%s", state, int(state != 'pending'), state, job_id)
            if index >= 9:
                self.query("UPDATE memory.jobs SET destination='graphiti' WHERE id=%s", jobs['embed'])
        found = {row['id']: row['destination'] for row in self.query(f'SELECT id,destination FROM memory.jobs WHERE {CLAIMABLE}')}
        self.assertEqual([sorted(found.values()).count(name) for name in ('extract', 'embed', 'graphiti')], [18, 9, 9])
        return found

    def test_every_job_belongs_to_exactly_one_lane(self):
        queue = self.mixed_queue()
        for probe in (store_jobs.claim_waiting, store_jobs.claim_expired):
            rows = lambda lane: {row['id'] for row in self.query(probe(lane).replace(' FOR UPDATE SKIP LOCKED LIMIT 1', ''))}
            self.assertTrue(rows('extract') and rows('index'))
            self.assertEqual(rows('extract') & rows('index'), set())
            self.assertEqual(rows('extract') | rows('index'), rows(None), 'no job is left without a lane')
        extractions = self.drain('extract')
        self.assertEqual(sorted(extractions), sorted(name for name, destination in queue.items() if destination == 'extract'))
        self.assertEqual({row['state'] for row in self.query("SELECT state FROM memory.jobs WHERE destination='graphiti'")}, {'pending', 'unknown', 'running'}, 'they are not of this lane')
        others = self.drain('index')
        self.assertEqual(sorted(others), sorted(name for name, destination in queue.items() if destination == 'embed'))
        retired = self.query("SELECT DISTINCT state,error_code FROM memory.jobs WHERE destination='graphiti'")
        self.assertEqual([(row['state'], row['error_code']) for row in retired], [('failed', 'destination_retired')], 'the lane of everything else closes them, as before')
        self.assertEqual(self.query(f'SELECT id FROM memory.jobs WHERE {CLAIMABLE}'), [])

    def test_two_lanes_at_once_never_take_the_same_job_and_leave_none(self):
        queue = self.mixed_queue()
        start = threading.Barrier(4)

        def drain(lane):
            start.wait(10)
            return self.drain(lane)
        with ThreadPoolExecutor(4) as pool:  # two of each lane: another container may be running too
            taken = [job_id for jobs in pool.map(drain, LANES * 2) for job_id in jobs]
        self.assertEqual(len(taken), len(set(taken)), 'a job was taken twice')
        # A claim keeps the first of the waiting ones locked while it takes an expired one, so two of the SAME lane may leave one for the next turn; never for ever.
        taken += self.drain('extract') + self.drain('index')
        self.assertEqual(sorted(taken), sorted(name for name, destination in queue.items() if destination != 'graphiti'))
        self.assertEqual({row['attempts'] for row in self.query("SELECT attempts FROM memory.jobs WHERE state='running'")}, {1, 2}, 'one attempt for each claim')

    def test_inside_a_lane_the_order_is_the_one_of_always(self):
        generator = random.Random(20261228)
        for _ in range(20):
            for job_id in self.ingest().values():
                expired = generator.random() < 0.4
                self.query("UPDATE memory.jobs SET priority=%s,available_at=%s,created_at=%s,state=%s,lease_until=%s WHERE id=%s", generator.choice((0, 0, 1)),
                           f'2021-01-0{generator.randint(1, 3)}T00:00:00Z', f'2021-01-0{generator.randint(1, 2)}T00:00:00Z', 'running' if expired else 'pending', '2000-01-01T00:00:00Z' if expired else None, job_id)
        queue = self.query(f'SELECT id,destination FROM memory.jobs WHERE {CLAIMABLE} ORDER BY priority,available_at,created_at,id')
        for lane, destination in (('extract', 'extract'), ('index', 'embed')):
            with self.subTest(lane=lane):
                expected = [row['id'] for row in queue if row['destination'] == destination]
                self.assertEqual(len(expected), 20)
                self.assertEqual(self.drain(lane), expected)

    def test_an_expired_lease_goes_back_to_its_own_lane(self):
        jobs = self.ingest()
        for lane, destination in (('extract', 'extract'), ('index', 'embed')):
            self.assertEqual(self.claim(lane)['id'], jobs[destination])
            expire_lease(self.store, jobs[destination])
        self.assertEqual([self.claim('index')['id'], self.claim('index')], [jobs['embed'], None])
        again = self.claim('extract')
        self.assertEqual((again['id'], again['attempts'], again['needs_reconciliation']), (jobs['extract'], 2, True))

    def test_any_lane_closes_the_jobs_that_spent_their_attempts_and_none_waits_for_the_other(self):
        """The closing is one statement for the whole queue, also with lanes: it does no work of the job, and SKIP LOCKED leaves to the other lane what it is closing."""
        jobs = [job_id for _ in range(5) for job_id in self.ingest().values()]
        for lane in LANES:
            self.query("UPDATE memory.jobs SET state='running',attempts=3,lease_until=timestamptz '2000-01-01',error_code=NULL")
            with self.subTest(lane=lane):
                self.assertIsNone(self.claim(lane))
                self.assertEqual({(row['state'], row['error_code']) for row in map(self.job, jobs)}, {('failed', 'attempts_exhausted')})
        self.query("UPDATE memory.jobs SET state='running',attempts=3,lease_until=timestamptz '2000-01-01',error_code=NULL")
        with ThreadPoolExecutor(1) as pool, self.store.transaction() as c:  # in this order: if it waits, the end of the transaction lets it go, and the test fails instead of hanging
            c.execute(store_jobs.FAIL_EXHAUSTED, (3,))  # the other lane, in the middle of the same
            self.assertIsNone(pool.submit(self.claim, 'extract').result(timeout=10))

    def test_without_a_lane_the_claim_is_the_one_of_always(self):
        self.assertEqual(str(inspect.signature(Store.claim_job)), '(self, worker_id, lease_seconds=120)')
        self.assertEqual((store_jobs.claim_waiting(), store_jobs.claim_expired()), (store_jobs.CLAIM_WAITING, store_jobs.CLAIM_EXPIRED))
        self.assertNotIn('destination', store_jobs.CLAIM_WAITING + store_jobs.CLAIM_EXPIRED)
        jobs = self.ingest()
        self.assertEqual({self.store.claim_job('one')['id'], self.store.claim_job('one')['id']}, set(jobs.values()))
        self.assertIsNone(self.store.claim_job('one'))

    def test_an_unknown_lane_is_refused(self):
        with self.assertRaises(KeyError):
            self.claim('embed')

    def test_ending_both_jobs_of_a_memory_at_once_blocks_nothing_and_loses_nothing(self):
        rounds = 80
        receipts = {'extract': extraction_receipt(), 'index': {'vector': VECTOR, 'model': 'fixture', 'verified': True}}
        start = threading.Barrier(3)

        def end(lane, job):
            start.wait(10)
            return self.store.complete_job(job['id'], job['fence'], receipts[lane])

        def renew(jobs):
            start.wait(10)
            return [self.store.renew_lease(job['id'], job['fence'], 240) for job in jobs]
        with ThreadPoolExecutor(3) as pool:
            for turn in range(rounds):
                ids = self.ingest()
                self.query("UPDATE memory.jobs SET state='succeeded' WHERE state='pending' AND NOT id=ANY(%s)", list(ids.values()))  # the embedding of the last extracted memory
                jobs = {lane: self.claim(lane) for lane in LANES}
                self.assertEqual({job['id'] for job in jobs.values()}, set(ids.values()))
                ended = [pool.submit(end, lane, jobs[lane]) for lane in LANES] + [pool.submit(renew, list(jobs.values()))]
                # A deadlock reaches here as the error of the one PostgreSQL chose; a lock that nobody releases, as a timeout.
                self.assertEqual([one.result(timeout=30) for one in ended[:2]], [True, True], turn)
                ended[2].result(timeout=30)
        self.assertEqual({row['state'] for row in self.query('SELECT state FROM memory.jobs WHERE item_id IN (SELECT item_id FROM memory.jobs WHERE destination=%s)', 'extract')}, {'succeeded'})
        counts = self.query("SELECT (SELECT count(*) FROM memory.projection_receipts WHERE destination='extract') AS extractions, (SELECT count(*) FROM memory.projection_receipts WHERE destination='embed') AS embeddings, "
                            "(SELECT count(*) FROM memory.embeddings) AS vectors, (SELECT count(*) FROM memory.memory_items WHERE parent_item_id IS NOT NULL) AS extracted")[0]
        self.assertEqual(dict(counts), {'extractions': rounds, 'embeddings': rounds, 'vectors': rounds, 'extracted': rounds})


class LaneWorkerTests(OwnDatabase, unittest.IsolatedAsyncioTestCase):
    """The two workers of the process against a real PostgreSQL."""
    def start(self, store=None, providers=None, waiter=soon, **changes):
        workers = lane_workers(store or self.store, settings(**changes), providers or {'extract': Extract(), 'embed': Embed()}, waiter=waiter)
        running = asyncio.create_task(run_lanes(workers))

        async def end():
            running.cancel()
            await asyncio.gather(running, return_exceptions=True)
        self.addAsyncCleanup(end)
        return workers, running

    async def stop(self, workers, running):
        workers[0].stopping.set()
        await asyncio.wait_for(running, 20)

    def state(self, job_id):
        return self.job(job_id)['state']

    async def test_a_new_memory_is_indexed_while_an_extraction_is_running(self):
        gate = asyncio.Event()
        providers = {'extract': Extract(gate), 'embed': Embed()}
        ahead = [self.ingest() for _ in range(3)]
        workers, running = self.start(providers=providers)
        await asyncio.wait_for(providers['extract'].started.wait(), 20)
        new = self.ingest(generate=False)
        await until(lambda: self.state(new['embed']) == 'succeeded')
        self.assertEqual(sorted(self.state(jobs['extract']) for jobs in ahead), ['pending', 'pending', 'running'], 'one extraction at a time, and it has not ended')
        self.assertEqual(providers['extract'].calls, 1)
        gate.set()
        await until(lambda: not self.query("SELECT 1 FROM memory.jobs WHERE state<>'succeeded'"))
        await self.stop(workers, running)

    async def test_with_one_lane_it_waits_as_before(self):
        gate = asyncio.Event()
        providers = {'extract': Extract(gate), 'embed': Embed()}
        ahead = self.ingest()
        self.query("UPDATE memory.jobs SET available_at=timestamptz '2020-01-01' WHERE id=%s", ahead['extract'])
        workers, running = self.start(providers=providers, worker_lanes=1)
        self.assertEqual([(one.lane, len(workers)) for one in workers], [(None, 1)])
        with self.assertLogs('kairos') as logs:
            await asyncio.wait_for(providers['extract'].started.wait(), 20)
            await asyncio.sleep(0.3)
            self.assertEqual((self.state(ahead['embed']), providers['embed'].started.is_set()), ('pending', False))
            gate.set()
            await until(lambda: self.state(ahead['embed']) == 'succeeded')
            await self.stop(workers, running)
        self.assertEqual([one.kairos_fields for one in logs.records if 'lane' in one.kairos_fields], [], 'the lines of the 0.12.1')

    async def test_the_lines_of_the_jobs_say_their_lane(self):
        self.ingest()
        with self.assertLogs('kairos') as logs:
            workers, running = self.start()
            await until(lambda: not self.query("SELECT 1 FROM memory.jobs WHERE state<>'succeeded'"))
            await self.stop(workers, running)
        ended = {(one.kairos_fields['destination'], one.kairos_fields['lane']) for one in logs.records if one.kairos_event == 'job_completed'}
        self.assertEqual(ended, {('extract', 'extract'), ('embed', 'index')})
        from memory_platform.observability import JsonFormatter
        self.assertIn('"lane":"', JsonFormatter().format(next(one for one in logs.records if one.kairos_event == 'job_completed')))

    async def test_a_stop_with_both_busy_lets_them_end_their_jobs_and_takes_no_other(self):
        gate = asyncio.Event()
        providers = {'extract': Extract(gate), 'embed': Embed(gate)}
        first, second = self.ingest(), self.ingest()
        workers, running = self.start(providers=providers)
        await asyncio.wait_for(asyncio.gather(*(one.started.wait() for one in providers.values())), 20)
        workers[0].stopping.set()
        self.assertTrue(all(one.stopping.is_set() for one in workers), 'one notice for the two')
        await asyncio.sleep(0.1)
        self.assertFalse(running.done(), 'they are ending their jobs')
        gate.set()
        await asyncio.wait_for(running, 20)
        states = [self.state(job_id) for jobs in (first, second) for job_id in jobs.values()]
        self.assertEqual(sorted(states), ['pending', 'pending', 'succeeded', 'succeeded'])

    async def test_a_job_that_does_not_end_in_time_is_let_go_and_somebody_else_does_it(self):
        providers = {'extract': Extract(asyncio.Event()), 'embed': Embed(asyncio.Event())}
        jobs = self.ingest()
        workers, running = self.start(providers=providers)
        await asyncio.wait_for(asyncio.gather(*(one.started.wait() for one in providers.values())), 20)
        with patch.object(worker_module, 'STOP_SECONDS', 0.2), self.assertLogs('kairos') as logs:
            workers[0].stopping.set()
            await asyncio.wait_for(running, 20)  # and it is not an error: the process ends well
        self.assertEqual(sorted(one.kairos_fields['lane'] for one in logs.records if one.kairos_event == 'worker_stop_timeout'), list(LANES))
        self.assertEqual({(self.job(job_id)['state'], self.job(job_id)['attempts']) for job_id in jobs.values()}, {('running', 1)}, 'as a worker that died leaves it: nothing half written')
        self.assertEqual(self.query('SELECT 1 FROM memory.projection_receipts'), [])
        for job_id in jobs.values():
            expire_lease(self.store, job_id)
        again, running = self.start()
        await until(lambda: {self.state(job_id) for job_id in jobs.values()} == {'succeeded'})
        await self.stop(again, running)

    async def test_with_the_database_down_both_wait_and_go_on_by_themselves(self):
        """Each lane keeps its own count and its own wait; when the database is back each job is done once."""
        jobs = [self.ingest() for _ in range(3)]
        with FaultProxy() as proxy:
            store, waits, back = Store(proxy.dsn(self.dsn)), {}, asyncio.Event()

            async def waiter(seconds):
                lane = asyncio.current_task().get_name()
                waits.setdefault(lane, []).append(seconds)
                if not back.is_set() and all(len(waits.get(one, ())) >= 4 for one in LANES):
                    proxy.restore()  # once: it also closes the connections that are open
                    back.set()
                await (asyncio.sleep(0.01) if back.is_set() or len(waits[lane]) < 4 else back.wait())
            proxy.cut()
            with self.assertLogs('kairos') as logs:
                workers, running = self.start(store=store, waiter=waiter)
                for one in workers:
                    one.rng = lambda: 1.0
                await until(lambda: back.is_set() and not self.query("SELECT 1 FROM memory.jobs WHERE state<>'succeeded'"), 60)
                await self.stop(workers, running)
        self.assertEqual({lane: waits[lane][:4] for lane in LANES}, {lane: [1, 2, 4, 8] for lane in LANES})
        down = [(one.kairos_fields['lane'], one.kairos_fields['count']) for one in logs.records if one.kairos_event == 'store_unavailable']
        self.assertEqual(sorted(down), [(lane, count) for lane in LANES for count in (1, 2, 3, 4)], 'one line for each failure of each lane, never the same line twice')
        self.assertEqual({(row['state'], row['attempts']) for row in (self.job(job_id) for one in jobs for job_id in one.values())}, {('succeeded', 1)})
        self.assertEqual([one.store_failures for one in workers], [0, 0])

    async def test_the_two_workers_share_what_is_of_the_process_and_differ_in_the_rest(self):
        workers = lane_workers(self.store, settings(extract_enabled=True, llm_model='fixture'))
        self.assertEqual([one.lane for one in workers], list(LANES))
        self.assertEqual(len({one.id for one in workers}), 2)
        first, second = workers
        self.assertTrue(first.store is second.store and first.providers is second.providers and first.heartbeat is second.heartbeat and first.stopping is second.stopping)
        self.assertEqual(sorted(first.providers), ['embed', 'extract'])


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class LaneHeartbeatTests(unittest.IsolatedAsyncioTestCase):
    """One file for the two lanes: it holds the earliest of their deadlines, so the container is `unhealthy` as soon as one of them stops, whatever the other does."""
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path, self.clock = Path(directory.name) / 'heartbeat', Clock()

    def workers(self, waiter=soon, **changes):
        return lane_workers(Mock(), settings(**changes), {}, clock=self.clock, rng=lambda: 1.0, waiter=waiter, heartbeat_file=self.path)

    def stamp(self):
        return float(self.path.read_text(encoding='utf-8')) if self.path.exists() else None

    def healthy(self):
        """What the healthcheck of the Compose file asks."""
        return self.stamp() is not None and self.clock.now < self.stamp()

    def test_there_is_no_file_until_both_have_worked_once(self):
        extract, index = self.workers()
        self.assertFalse(index.beat())
        index.last_store_ok = self.clock.now
        self.assertFalse(index.beat(), 'the other lane has not reached the database yet')
        self.assertIsNone(self.stamp())
        self.assertFalse(extract.beat())
        self.assertIsNone(self.stamp())
        extract.last_store_ok = self.clock.now
        self.assertTrue(extract.beat())
        self.assertEqual(self.stamp(), 1000.0 + TURN)

    def test_the_file_holds_the_earliest_deadline(self):
        extract, index = self.workers()
        extract.last_store_ok = index.last_store_ok = self.clock.now
        extract.beat(300)  # a long lease: its next beat is due later
        index.beat()
        self.assertEqual(self.stamp(), 1000.0 + TURN)
        self.clock.now += 50
        index.last_store_ok = self.clock.now
        index.beat()
        self.assertEqual(self.stamp(), 1050.0 + TURN)
        self.clock.now += 250
        index.last_store_ok = self.clock.now
        index.beat()
        self.assertEqual(self.stamp(), 1000.0 + 300 + HEARTBEAT_MARGIN, 'now the late one is the other')

    def test_a_lane_that_does_not_reach_the_database_makes_the_file_expire(self):
        extract, index = self.workers()
        extract.last_store_ok = index.last_store_ok = self.clock.now
        extract.beat(), index.beat()
        self.clock.now += STORE_OK_MAX_AGE + 1
        index.last_store_ok = self.clock.now
        self.assertFalse(extract.beat())
        index.beat()
        self.assertEqual(self.stamp(), 1000.0 + TURN)
        self.assertFalse(self.healthy())

    async def test_a_hung_lane_makes_the_file_expire_while_the_other_goes_on_and_it_recovers(self):
        for stuck, other in (LANES, LANES[::-1]):
            with self.subTest(stuck=stuck):
                self.clock.now = 1000.0
                self.path.unlink(missing_ok=True)
                hung, release, claims, probes = threading.Event(), threading.Event(), {lane: 0 for lane in LANES}, []
                self.addCleanup(release.set)

                def claim(_store, _worker, _lease, lane):
                    claims[lane] += 1
                    if lane == stuck and claims[lane] == 3:
                        hung.set()
                        release.wait(20)

                async def waiter(_seconds):
                    await asyncio.sleep(0.001)
                    if hung.is_set():  # only the lane that lives waits here, or both once the other is back
                        self.clock.now += 20
                        probes.append((self.clock.now, self.healthy()))
                with patch.object(worker_module, 'claim', claim):
                    workers = self.workers(waiter)
                    running = asyncio.create_task(run_lanes(workers))
                    await until(lambda: len(probes) >= 12)
                    before = claims[other]
                    self.assertTrue(probes[0][1], 'it has just hung')
                    lapsed = [at for at, healthy in probes if not healthy]
                    self.assertTrue(lapsed and lapsed[0] <= 1000.0 + TURN + 20, probes)
                    self.assertFalse(self.healthy())
                    release.set()
                    await until(self.healthy)
                    self.assertGreaterEqual(claims[other], before, 'the other never stopped')
                    workers[0].stopping.set()
                    await asyncio.wait_for(running, 10)

    async def test_two_idle_lanes_stay_healthy(self):
        turns = []

        async def waiter(_seconds):
            turns.append(self.healthy())
            self.clock.now += 0.5
            if len(turns) == 40:
                workers[0].stopping.set()
            await asyncio.sleep(0)
        with patch.object(worker_module, 'claim', return_value=None):
            workers = self.workers(waiter)
            await asyncio.wait_for(run_lanes(workers), 20)
        self.assertTrue(all(turns[4:]), turns)

    def test_a_file_that_cannot_be_written_is_said_once_for_the_two(self):
        self.path = self.path / 'missing' / 'heartbeat'
        workers = self.workers()
        with self.assertLogs('kairos') as logs:
            for one in workers * 3:
                one.last_store_ok = self.clock.now
                self.assertFalse(one.beat())
        self.assertEqual([one.kairos_event for one in logs.records], ['heartbeat_file_failed'])


class LaneEndTests(unittest.IsolatedAsyncioTestCase):
    """A lane that ends when nobody told it to takes the process with it: Docker starts it again, and a lane never works alone without anybody noticing."""
    def workers(self, **runs):
        workers = lane_workers(Mock(), settings(), {}, waiter=soon)
        for one in workers:
            if one.lane in runs:
                one.run = runs[one.lane]
        return workers

    async def test_a_lane_that_breaks_stops_the_other_and_the_error_comes_out(self):
        for broken, other in (LANES, LANES[::-1]):
            with self.subTest(broken=broken), patch.object(worker_module, 'claim', return_value=None) as claim:
                workers = self.workers(**{broken: AsyncMock(side_effect=RuntimeError('a bug'))})
                with self.assertLogs('kairos', 'ERROR') as logs, self.assertRaisesRegex(RuntimeError, 'a bug'):
                    await asyncio.wait_for(run_lanes(workers), 10)
                self.assertEqual([(one.kairos_event, one.kairos_fields['lane'], one.kairos_fields['exc_type']) for one in logs.records], [('worker_lane_failed', broken, 'RuntimeError')])
                self.assertTrue(workers[0].stopping.is_set())
                self.assertEqual({call.args[3] for call in claim.call_args_list} - {other}, set())
                calls = claim.call_count
                await asyncio.sleep(0.05)
                self.assertEqual(claim.call_count, calls, 'nobody goes on taking jobs')

    async def test_an_error_out_of_reach_of_the_loop_is_one_of_them(self):
        """`Worker.run` survives what fails inside a job or a claim; not a bug in its own turn."""
        with patch.object(worker_module, 'claim', return_value=None):
            workers = self.workers()
            workers[0].beat = Mock(side_effect=ZeroDivisionError)
            with self.assertRaises(ZeroDivisionError):
                await asyncio.wait_for(run_lanes(workers), 10)

    async def test_a_lane_cancelled_by_accident_is_an_error_too(self):
        with patch.object(worker_module, 'claim', return_value=None):
            workers = self.workers(extract=AsyncMock(side_effect=asyncio.CancelledError))
            with self.assertRaisesRegex(RuntimeError, 'extract'):
                await asyncio.wait_for(run_lanes(workers), 10)

    async def test_the_other_lane_does_not_hold_the_process_with_a_long_job(self):
        ended = []

        async def busy():
            try:
                await asyncio.sleep(3600)
            finally:
                ended.append('let go')
        workers = self.workers(extract=busy, index=AsyncMock(side_effect=RuntimeError('a bug')))
        with patch.object(worker_module, 'STOP_SECONDS', 0.1), self.assertRaisesRegex(RuntimeError, 'a bug'):
            await asyncio.wait_for(run_lanes(workers), 10)
        self.assertEqual(ended, ['let go'])

    async def test_the_limit_to_stop_fits_in_the_time_docker_gives(self):
        import yaml
        compose = yaml.safe_load((Path(__file__).resolve().parents[3] / 'docker-compose.yml').read_text(encoding='utf-8'))
        self.assertEqual(compose['services']['memory-worker']['stop_grace_period'], '45s')
        self.assertLessEqual(worker_module.STOP_SECONDS, 45 - 10, 'the pool and the daily look are closed after it')

    async def test_cancelling_from_outside_ends_both(self):
        ended = []

        async def busy():
            try:
                await asyncio.sleep(3600)
            finally:
                ended.append(1)
        running = asyncio.create_task(run_lanes(self.workers(extract=busy, index=busy)))
        await asyncio.sleep(0.05)
        running.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(running, 10)
        self.assertEqual(ended, [1, 1])

    async def test_a_single_worker_runs_as_before(self):
        """No lane, no limit of ours to stop: the job ends, or Docker ends it, as in 0.12.1."""
        store = Mock()
        store.claim_job.return_value = None
        [alone] = lane_workers(store, settings(worker_lanes=1), {}, waiter=soon)
        self.assertIs(type(alone), Worker)
        with patch.object(worker_module, 'STOP_SECONDS', 0), patch.object(worker_module, 'claim', side_effect=AssertionError('it has no lane')):
            running = asyncio.create_task(run_lanes([alone]))
            await until(lambda: store.claim_job.call_count > 2)
            alone.stopping.set()
            await asyncio.wait_for(running, 10)
        store.claim_job.assert_called_with(alone.id, 240)


SERVICE = """
import asyncio, socket, sys, threading
from memory_platform import worker
silent = socket.create_server(('127.0.0.1', int(sys.argv[1])))  # a provider that takes the call and never answers
worker.STOP_SECONDS, worker.HEARTBEAT_FILE = 1, sys.argv[2]
if sys.argv[3:] == ['broken']:
    async def broken(self):
        raise RuntimeError('a bug')
    run = worker.Worker.run
    worker.Worker.run = lambda self: broken(self) if self.lane == 'extract' else run(self)
asyncio.run(worker.serve())
"""


@unittest.skipIf(os.name == 'nt', 'the signals of a container')
class ServiceTests(OwnDatabase, unittest.TestCase):
    """The process itself: `serve()` in an interpreter of its own, with real signals."""
    def serve(self, *extra):
        import socket
        with socket.create_server(('127.0.0.1', 0)) as free:
            port = free.getsockname()[1]
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.heartbeat = Path(directory.name) / 'heartbeat'
        environment = {name: value for name, value in os.environ.items() if not name.startswith('MEMORY_')}
        environment.update(MEMORY_DSN=self.dsn, MEMORY_OLLAMA_URL=f'http://127.0.0.1:{port}', MEMORY_EXTRACT_ENABLED='1', MEMORY_LLM_MODEL='fixture')
        process = subprocess.Popen([sys.executable, '-c', SERVICE, str(port), str(self.heartbeat), *extra], env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process

    def wait_for(self, condition):
        limit = time.monotonic() + 40
        while not condition():
            self.assertLess(time.monotonic(), limit, 'it did not happen in time')
            time.sleep(0.05)

    def test_sigterm_with_both_lanes_busy_ends_the_process_well_and_in_time(self):
        jobs = self.ingest()
        process = self.serve()
        self.wait_for(lambda: {self.job(job_id)['state'] for job_id in jobs.values()} == {'running'} and self.heartbeat.exists())
        self.assertEqual(len({self.job(job_id)['worker_id'] for job_id in jobs.values()}), 2)
        started = time.monotonic()
        process.send_signal(signal.SIGTERM)
        output, _ = process.communicate(timeout=30)
        self.assertEqual(process.returncode, 0, output)
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual({self.job(job_id)['state'] for job_id in jobs.values()}, {'running'}, 'the lease gives them back')
        self.assertEqual(self.query('SELECT 1 FROM memory.projection_receipts'), [])

    def test_a_lane_that_breaks_ends_the_process_with_an_error(self):
        process = self.serve('broken')
        output, _ = process.communicate(timeout=40)
        self.assertEqual(process.returncode, 1, output)
        self.assertIn('worker_lane_failed', output)


class SettingTests(unittest.TestCase):
    def test_two_lanes_by_default_and_one_on_request(self):
        self.assertEqual((worker_lanes({}), Settings('unused').worker_lanes), (2, 2))
        self.assertEqual([worker_lanes({'MEMORY_WORKER_LANES': value}) for value in ('1', '2', ' 1 ')], [1, 2, 1])
        for value, expected in ((None, 2), ('1', 1), ('2', 2)):
            with patch.dict(os.environ, {'MEMORY_DSN': 'postgresql://x', **({'MEMORY_WORKER_LANES': value} if value else {})}, clear=True):
                self.assertEqual(Settings.from_env().worker_lanes, expected)

    def test_any_other_value_stops_the_start_and_names_the_variable(self):
        for value in ('', '0', '3', '-1', '1.5', '02', 'two', 'on', '\u0661'):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, '^MEMORY_WORKER_LANES must be 1 or 2$'):
                    worker_lanes({'MEMORY_WORKER_LANES': value})
                with patch.dict(os.environ, {'MEMORY_DSN': 'postgresql://x', 'MEMORY_WORKER_LANES': value}, clear=True), self.assertRaisesRegex(ValueError, 'MEMORY_WORKER_LANES'):
                    Settings.from_env()


if __name__ == '__main__':
    unittest.main()
