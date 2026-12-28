"""What the lanes of the worker change (T-01 and T-07 of search-and-worker). Not a test of the suite: the name keeps it out of the discovery.

It writes to the database of MEMORY_TEST_DSN, so it runs only with the isolated PostgreSQL of the tests (`run_postgres`).

The provider is simulated: an extraction only waits EXTRACT_SECONDS, and an embedding answers at once. The time that a new memory waits grows in a straight line with that number.
"""
import asyncio
import json
import statistics
import time
import unittest

from memory_platform import store_jobs, worker as worker_module
from memory_platform.config import Settings
from memory_platform.tests.test_store import create_core, event, extraction_receipt

EXTRACT_SECONDS = 3.0
BACKLOG = 10_000


class Extract:
    async def extract(self, _source):
        await asyncio.sleep(EXTRACT_SECONDS)
        return extraction_receipt()


class Embed:
    async def embed(self, _text):
        return {'embedding': [0.1, 0.2, 0.3], 'model': 'fixture', 'verified': True}

    async def embed_many(self, texts):
        return {'embeddings': [[0.1, 0.2, 0.3] for _ in texts], 'model': 'fixture', 'verified': True}


def core():
    store, admin, project = create_core(extraction=True)
    store.embedding_enabled = True
    return store, admin, project


def workers(store):
    """What `serve` runs: one worker for each lane where there are lanes, and one for everything where there are none."""
    settings, providers = Settings('unused', embedding_model='fixture'), {'extract': Extract(), 'embed': Embed()}
    if hasattr(worker_module, 'lane_workers'):
        return worker_module.lane_workers(store, settings, providers)
    return [worker_module.Worker(store, settings, providers)]


class MeasureLanes(unittest.TestCase):
    def test_a_new_memory_behind_extractions(self):
        async def wait_for_it(ahead):
            store, admin, project = core()
            for _ in range(ahead):
                store.ingest_event(admin, event(project, generate=True))
            with store.transaction() as c:  # their own embeddings are done: only the extractions wait
                c.execute("UPDATE memory.jobs SET state='succeeded' WHERE project_id=%s AND destination='embed'", (project,))
            running = workers(store)
            tasks = [asyncio.create_task(one.run()) for one in running]
            await asyncio.sleep(0.3)  # the first extraction is already in hand
            new = event(project, generate=False)
            await asyncio.to_thread(store.ingest_event, admin, new)
            started = time.monotonic()
            while True:
                await asyncio.sleep(0.05)
                with store.transaction() as c:
                    row = c.execute("SELECT state,error_code FROM memory.jobs WHERE project_id=%s AND item_id=%s AND destination='embed'", (project, new['item_id'])).fetchone()
                self.assertNotEqual(row['state'], 'failed', row)
                if row['state'] == 'succeeded':
                    break
            waited = time.monotonic() - started
            for one in running:
                one.stopping.set()
            await asyncio.gather(*tasks)
            return round(waited, 2)
        found = {ahead: asyncio.run(wait_for_it(ahead)) for ahead in (0, 1, 4)}
        print('MEASURE wait', json.dumps({'extract_seconds': EXTRACT_SECONDS, 'seconds_by_extractions_ahead': found}), flush=True)

    def test_the_claim_behind_a_long_queue(self):
        store, admin, project = core()
        with store.transaction() as c:
            c.execute("""INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation,available_at)
                SELECT 'backlog-'||n,%s,'gone-'||n,1,'x','item','extract','upsert',clock_timestamp()-interval '1 hour' FROM generate_series(1,%s) n""", (project, BACKLOG))
            c.execute('ANALYZE memory.jobs')
        store.ingest_event(admin, event(project, generate=False))
        query = store_jobs.CLAIM_WAITING.replace(' ORDER BY', " AND destination<>'extract' ORDER BY") if not hasattr(store_jobs, 'claim_waiting') else store_jobs.claim_waiting('index')
        assert "destination" in query

        def sample():
            """What the statement takes in the database: here each transaction opens a connection, which costs ten times more and says nothing of the queue."""
            with store.transaction() as c:
                c.execute('ANALYZE memory.jobs')
                plans = [c.execute('EXPLAIN (ANALYZE, FORMAT JSON) ' + query).fetchone()['QUERY PLAN'][0] for _ in range(40)]
            taken, scan = sorted(plan['Execution Time'] for plan in plans), plans[-1]['Plan']
            while 'Plans' in scan:
                scan = scan['Plans'][0]
            return {'median_ms': round(statistics.median(taken), 2), 'p95_ms': round(taken[37], 2), 'by': scan.get('Index Name', scan['Node Type'])}
        plain = sample()
        with store.transaction() as c:
            c.execute("CREATE INDEX measure_lane ON memory.jobs(priority,available_at,created_at,id) WHERE state IN ('pending','unknown') AND destination<>'extract'")
        print('MEASURE claim', json.dumps({'extractions_waiting': BACKLOG, 'without_index': plain, 'with_index': sample()}), flush=True)
        with store.transaction() as c:
            c.execute('DROP INDEX memory.measure_lane')
