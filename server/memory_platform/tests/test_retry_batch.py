"""T-06 of ready-for-vps: `POST /v1/jobs/retry`, against the real PostgreSQL of the suite."""
import random
import threading
import unittest
import uuid

from memory_platform import trash
from memory_platform.errors import Forbidden, MemoryError, Unauthorized
from memory_platform.job_retry import retry_jobs
from memory_platform.tests.test_auth_race import RaceFixture
from memory_platform.tests.test_store import create_core, event


class RetryBatch(unittest.TestCase):
    def setUp(self):
        self.store, self.admin, self.project = create_core()

    def jobs(self, count, state='failed', code='provider_timeout', project=None, attempts=3):
        """`count` jobs, one second apart: the last one is the newest."""
        made = []
        with self.store.transaction() as c:
            for n in range(count):
                made.append(str(uuid.uuid4()))
                c.execute("""INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation,state,error_code,attempts,created_at,available_at)
                    VALUES(%s,%s,%s,1,'x','item','embed','upsert',%s,%s,%s,clock_timestamp()-interval '1 hour'+(%s*interval '1 second'),'infinity')""",
                          (made[-1], project or self.project, str(uuid.uuid4()), state, code, attempts, n))
        return made

    def rows(self, ids):
        with self.store.transaction() as c:
            return {row['id']: row for row in c.execute('SELECT id,state,attempts,available_at<=clock_timestamp() AS due FROM memory.jobs WHERE id=ANY(%s)', (ids,)).fetchall()}

    def test_one_request_retries_fifty_and_the_cursor_brings_the_rest(self):
        made = self.jobs(60)
        first = retry_jobs(self.store, self.admin, self.project, 'failed')
        self.assertEqual((first['retried'], first['skipped'], first['has_more']), (50, 0, True))
        rows = self.rows(made)
        self.assertEqual({job for job in made if rows[job]['state'] == 'pending'}, set(made[10:]), 'the newest first')
        self.assertTrue(all(rows[job]['due'] and rows[job]['attempts'] == 3 for job in made[10:]), 'due now, and the attempts are not forgotten')
        second = retry_jobs(self.store, self.admin, self.project, 'failed', cursor=first['next_cursor'])
        self.assertEqual(second, {'retried': 10, 'skipped': 0, 'has_more': False, 'next_cursor': None})

    def test_only_the_ones_that_trying_again_may_fix(self):
        good, *others = self.jobs(1), self.jobs(1, code='superseded'), self.jobs(1, code='destination_retired'), self.jobs(1, code='extraction_disabled'), self.jobs(1, 'succeeded', None), self.jobs(1, 'running', None), self.jobs(1, 'unknown')
        before = self.rows([job for made in others for job in made])
        self.assertEqual(retry_jobs(self.store, self.admin, self.project, 'failed')['retried'], 1)
        self.assertEqual(self.rows(good)[good[0]]['state'], 'pending')
        self.assertEqual(self.rows(list(before)), before)

    def test_an_unknown_one_stays_unknown_for_the_worker_to_check_and_the_cursor_goes_on(self):
        made = self.jobs(3, 'unknown', None)
        first = retry_jobs(self.store, self.admin, self.project, 'unknown', limit=2)
        self.assertEqual((first['retried'], first['has_more']), (2, True))
        rows = self.rows(made)
        self.assertEqual([(rows[job]['state'], rows[job]['due']) for job in made], [('unknown', False), ('unknown', True), ('unknown', True)])
        retry_jobs(self.store, self.admin, self.project, 'unknown', limit=2, cursor=first['next_cursor'])
        self.assertTrue(self.rows(made)[made[0]]['due'])

    def test_one_that_somebody_holds_is_skipped_without_waiting_and_not_repeated(self):
        import psycopg
        made = self.jobs(3)
        with psycopg.connect(self.store.dsn) as other:
            other.execute('SELECT 1 FROM memory.jobs WHERE id=%s FOR UPDATE', (made[2],))
            answer = []
            thread = threading.Thread(target=lambda: answer.append(retry_jobs(self.store, self.admin, self.project, 'failed', limit=2)))
            thread.start()
            thread.join(20)
            waited = thread.is_alive()
            other.rollback()
            thread.join(20)
        self.assertFalse(waited, 'it waited for a row that another transaction holds')
        self.assertEqual((answer[0]['retried'], answer[0]['skipped'], answer[0]['has_more']), (1, 1, True))
        self.assertEqual(retry_jobs(self.store, self.admin, self.project, 'failed', cursor=answer[0]['next_cursor'])['retried'], 1, 'the oldest one, and not the one that was skipped')
        self.assertEqual({job: row['state'] for job, row in self.rows(made).items()}, {made[0]: 'pending', made[1]: 'pending', made[2]: 'failed'})

    def test_a_cursor_is_of_its_project_and_its_state(self):
        self.jobs(2)
        cursor = retry_jobs(self.store, self.admin, self.project, 'failed', limit=1)['next_cursor']
        for project, state, given in ((self.project, 'unknown', cursor), (self.project, 'failed', 'no'), (self.project, 'failed', cursor[:-4])):
            with self.assertRaises(MemoryError) as refused:
                retry_jobs(self.store, self.admin, project, state, cursor=given)
            self.assertEqual(refused.exception.code, 'invalid_cursor')

    def test_it_never_reaches_another_project(self):
        other = 'other-' + uuid.uuid4().hex[:12]
        self.store.create_project(self.admin, {'id': other, 'title': 'Other'})
        theirs, mine = self.jobs(2, project=other), self.jobs(1)
        self.assertEqual(retry_jobs(self.store, self.admin, self.project, 'failed')['retried'], 1)
        self.assertEqual({row['state'] for row in self.rows(theirs).values()}, {'failed'})
        self.assertEqual(self.rows(mine)[mine[0]]['state'], 'pending')

    def test_beside_the_worker_and_the_trash_nothing_blocks_and_no_job_is_done_twice(self):
        self.store.embedding_enabled = True
        items = []
        for _ in range(12):
            note = event(self.project)
            self.store.ingest_event(self.admin, note)
            items.append(note['item_id'])
        self.jobs(60)
        done, errors, stop = [], [], threading.Event()

        def attempt(call):
            while not stop.is_set():
                try:
                    call()
                except MemoryError as exc:
                    if exc.code not in ('store_busy', 'not_found', 'version_conflict', 'conflict', 'invalid_version'):
                        errors.append(exc)
                except Exception as exc:
                    errors.append(exc)

        def work():
            job = self.store.claim_job('w-' + uuid.uuid4().hex[:6])
            if job and job['project_id'] == self.project:
                if random.random() < 0.5:
                    self.store.fail_job(job['id'], job['fence'], 'provider_timeout')
                elif self.store.complete_job(job['id'], job['fence'], {'vector': [0.1, 0.2, 0.3], 'embedding': [0.1, 0.2, 0.3], 'model': 'fixture', 'verified': True}):
                    done.append(job['id'])

        def bin_and_back():
            item = random.choice(items)
            with self.store.transaction() as c:
                row = c.execute('SELECT version,deleted FROM memory.memory_items WHERE project_id=%s AND id=%s', (self.project, item)).fetchone()
            if row['deleted']:
                trash.restore(self.store, self.admin, self.project, item, row['version'])
            else:
                self.store.ingest_event(self.admin, event(self.project, item_id=item, version=row['version'] + 1, event_type='delete'))
        threads = [threading.Thread(target=attempt, args=(call,)) for call in (work, work, bin_and_back, lambda: retry_jobs(self.store, self.admin, self.project, 'failed'),
                                                                                lambda: retry_jobs(self.store, self.admin, self.project, 'failed', limit=7))]
        for thread in threads:
            thread.start()
        stop.wait(8)
        stop.set()
        for thread in threads:
            thread.join(30)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(errors, [])
        self.assertTrue(done)
        self.assertEqual(len(done), len(set(done)), 'a job that ended was done again')


class RetryBatchAccess(RaceFixture):
    def failed_job(self):
        self.store.embedding_enabled = True
        job = self.store.ingest_event(self.admin, event(self.pid))['jobs'][0]
        with self.store.transaction() as c:
            c.execute("UPDATE memory.jobs SET state='failed',error_code='provider_timeout' WHERE id=%s", (job,))
        return job

    def test_it_needs_write_and_says_the_same_of_a_foreign_project_and_of_one_that_does_not_exist(self):
        _, reader = self.key(scopes=('read',))
        job = self.failed_job()
        with self.assertRaises(Forbidden):
            retry_jobs(self.store, reader, self.pid, 'failed')
        foreign, refusals = 'foreign-' + uuid.uuid4().hex[:12], []
        self.store.create_project(self.admin, {'id': foreign, 'title': 'Foreign'})
        for project in (foreign, 'no-such-project'):
            with self.assertRaises(MemoryError) as refused:
                retry_jobs(self.store, reader, project, 'failed')
            refusals.append((type(refused.exception), refused.exception.code, refused.exception.message))
        self.assertEqual(refusals[0], refusals[1])
        self.assertEqual(self.count("SELECT count(*) AS n FROM memory.jobs WHERE id=%s AND state='failed'", job), 1)

    def test_a_key_revoked_meanwhile_changes_nothing(self):
        created, actor = self.key(scopes=('read', 'write'))
        job = self.failed_job()
        revoke, real = self.revoke_key(created['id']), self.store._require
        calls = []

        def require(c, who, project, permission):
            calls.append(permission)
            if len(calls) == 2:  # after the locks
                import psycopg
                with psycopg.connect(self.store.dsn) as other:
                    revoke(other)
            return real(c, who, project, permission)
        self.store._require = require
        self.addCleanup(delattr, self.store, '_require')
        with self.assertRaises(Unauthorized):
            retry_jobs(self.store, actor, self.pid, 'failed')
        self.assertEqual(calls, ['write', 'write'])
        self.assertEqual(self.count("SELECT count(*) AS n FROM memory.jobs WHERE id=%s AND state='failed'", job), 1)


if __name__ == '__main__':
    unittest.main()
