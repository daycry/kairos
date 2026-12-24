"""MEMORY_EXTRACT_ENABLED (CA-14, P-03): with extraction off a `generate: true` event is accepted without an `extract` job."""
import asyncio
import copy
import os
import unittest
import uuid
from unittest.mock import AsyncMock, MagicMock, Mock

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.auth import Auth
from memory_platform.config import Settings
from memory_platform.errors import Conflict, Forbidden, NotFound
from memory_platform.store import Store
from memory_platform.store_jobs import reprocess_extraction
from memory_platform.tests.test_store import create_core, event, extraction_receipt
from memory_platform.worker import Worker


def destinations(store, item_id):
    with store.transaction() as c:
        return sorted(row['destination'] for row in c.execute('SELECT destination FROM memory.jobs WHERE item_id=%s', (item_id,)).fetchall())


class ExtractSwitchTests(unittest.TestCase):
    def setUp(self):
        self.store, self.actor, self.pid = create_core()

    def enabled_store(self):
        store = Store(os.environ['MEMORY_TEST_DSN'], embedding_enabled=self.store.embedding_enabled)
        store.extraction_enabled = True
        return store

    def test_default_settings_have_extraction_off(self):
        self.assertIs(Settings('unused').extract_enabled, False)
        self.assertIs(getattr(Store('unused'), 'extraction_enabled', False), False)

    def test_summary_with_generate_is_accepted_without_extract_job(self):
        value = event(self.pid, event_type='summary')
        self.assertTrue(value['generate'])
        receipt = self.store.ingest_event(self.actor, value)
        self.assertEqual(receipt['status'], 'accepted')
        self.assertEqual(receipt['extraction'], 'disabled')
        self.assertNotIn('extract', destinations(self.store, value['item_id']))
        self.assertEqual(set(receipt) - {'extraction'}, {'event_id', 'item_id', 'version', 'status', 'jobs'})

    def test_embedding_job_is_unaffected_by_the_switch(self):
        store = Store(os.environ['MEMORY_TEST_DSN'], embedding_enabled=True)
        value = event(self.pid, event_type='summary')
        store.ingest_event(self.actor, value)
        self.assertEqual(destinations(store, value['item_id']), ['embed'])

    def test_replay_returns_the_same_receipt(self):
        value = event(self.pid, event_type='summary')
        first = self.store.ingest_event(self.actor, value)
        self.assertEqual(self.store.ingest_event(self.actor, copy.deepcopy(value)), first)

    def test_event_without_generate_has_no_extraction_field(self):
        receipt = self.store.ingest_event(self.actor, event(self.pid, generate=False))
        self.assertNotIn('extraction', receipt)

    def test_enabled_keeps_the_extract_job_and_no_field(self):
        store = self.enabled_store()
        value = event(self.pid, event_type='summary')
        receipt = store.ingest_event(self.actor, value)
        self.assertNotIn('extraction', receipt)
        self.assertIn('extract', destinations(store, value['item_id']))

    def test_delete_with_generate_does_not_claim_a_disabled_extraction(self):
        value = event(self.pid)
        self.store.ingest_event(self.actor, value)
        receipt = self.store.ingest_event(self.actor, dict(value, event_id=event(self.pid)['event_id'], version=2, event_type='delete'))
        self.assertNotIn('extraction', receipt)


def put_job(store, actor, pid, state='failed', error_code='extraction_disabled', destination='extract', attempts=1):
    """A job of the project written as the worker leaves it: one item of its own per job, so the unique key of the queue never collides."""
    value = event(pid, event_type='summary', generate=False)
    with store.transaction() as c:  # a project created without a policy captures nothing (capture_mode off): the fixture opens it to summaries, as create_core does
        c.execute("UPDATE memory.projects SET policy=jsonb_set(policy,'{capture_mode}','\"summary\"') WHERE id=%s AND policy->>'capture_mode'='off'", (pid,))
    store.ingest_event(actor, value)
    job_id = str(uuid.uuid4())
    with store.transaction() as c:
        version = c.execute('SELECT version, canonical_hash FROM memory.memory_items WHERE project_id=%s AND id=%s', (pid, value['item_id'])).fetchone()
        c.execute("INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation,state,error_code,attempts) VALUES(%s,%s,%s,%s,%s,'item',%s,'upsert',%s,%s,%s)",
                  (job_id, pid, value['item_id'], version['version'], version['canonical_hash'], destination, state, error_code, attempts))
    return job_id


def job(store, job_id):
    with store.transaction() as c:
        return c.execute('SELECT state, error_code, attempts, destination, project_id FROM memory.jobs WHERE id=%s', (job_id,)).fetchone()


class ExtractionStatusTests(unittest.TestCase):
    """CA-05: the capture policy says what the extraction does for the project (T-10, DC-16)."""
    def setUp(self):
        self.store, self.actor, self.pid = create_core()

    def test_the_policy_has_the_state_of_the_server_and_no_jobs_to_start_with(self):
        self.assertEqual(self.store.capture_policy(self.actor, self.pid)['extraction'], {'server_enabled': False, 'pending_jobs': 0, 'disabled_jobs': 0})
        self.store.extraction_enabled = True
        self.assertIs(self.store.capture_policy(self.actor, self.pid)['extraction']['server_enabled'], True)

    def test_it_counts_the_waiting_and_running_extract_jobs_and_the_ones_closed_as_disabled(self):
        for state in ('pending', 'running', 'unknown'):
            put_job(self.store, self.actor, self.pid, state=state, error_code=None)
        put_job(self.store, self.actor, self.pid)
        put_job(self.store, self.actor, self.pid)
        put_job(self.store, self.actor, self.pid, error_code='provider_error')  # failed for another reason: not «disabled»
        put_job(self.store, self.actor, self.pid, state='succeeded', error_code=None)
        put_job(self.store, self.actor, self.pid, state='pending', error_code=None, destination='embed')  # not an extraction
        self.assertEqual(self.store.capture_policy(self.actor, self.pid)['extraction'], {'server_enabled': False, 'pending_jobs': 3, 'disabled_jobs': 2})

    def test_it_never_counts_the_jobs_of_another_project(self):
        other = 'other-' + self.pid[5:]
        self.store.create_project(self.actor, {'id': other, 'title': 'Another synthetic project'})
        put_job(self.store, self.actor, other)
        self.assertEqual(self.store.capture_policy(self.actor, self.pid)['extraction']['disabled_jobs'], 0)


class ExtractionReprocessTests(unittest.TestCase):
    """CA-06: an admin of the project puts its `extraction_disabled` jobs back in the queue, once, only its own and only with the extraction on."""
    def setUp(self):
        self.store, self.actor, self.pid = create_core()
        self.store.extraction_enabled = True
        self.other = 'other-' + self.pid[5:]
        self.store.create_project(self.actor, {'id': self.other, 'title': 'Another synthetic project'})

    def key(self, scopes, projects=None):
        made = self.store.create_key(self.actor, {'name': 'k', 'project_ids': projects or [self.pid], 'scopes': scopes})
        return Auth(self.store, []).authenticate_bearer(made['token'])

    def test_the_jobs_go_back_to_pending_and_a_second_request_finds_nothing(self):
        first, second = put_job(self.store, self.actor, self.pid), put_job(self.store, self.actor, self.pid)
        self.assertEqual(reprocess_extraction(self.store, self.actor, self.pid), {'project_id': self.pid, 'reprocessed': 2})
        for job_id in (first, second):
            row = job(self.store, job_id)
            self.assertEqual((row['state'], row['error_code'], row['attempts']), ('pending', None, 0))  # the provider never ran: no reconciliation is due
        self.assertEqual(reprocess_extraction(self.store, self.actor, self.pid), {'project_id': self.pid, 'reprocessed': 0})
        with self.store.transaction() as c:
            self.assertEqual(c.execute("SELECT count(*) AS n FROM memory.jobs WHERE project_id=%s AND destination='extract'", (self.pid,)).fetchone()['n'], 2)  # no job was created
        self.assertEqual(self.store.capture_policy(self.actor, self.pid)['extraction'], {'server_enabled': True, 'pending_jobs': 2, 'disabled_jobs': 0})

    def test_with_the_extraction_off_it_is_a_409_and_nothing_changes(self):
        self.store.extraction_enabled = False
        job_id = put_job(self.store, self.actor, self.pid)
        with self.assertRaises(Conflict) as raised:
            reprocess_extraction(self.store, self.actor, self.pid)
        self.assertEqual(raised.exception.status_code, 409)
        self.assertEqual((job(self.store, job_id)['state'], job(self.store, job_id)['error_code']), ('failed', 'extraction_disabled'))

    def test_it_never_touches_another_project_another_code_or_another_destination(self):
        foreign = put_job(self.store, self.actor, self.other)
        other_code = put_job(self.store, self.actor, self.pid, error_code='provider_error')
        embedding = put_job(self.store, self.actor, self.pid, destination='embed')
        mine = put_job(self.store, self.actor, self.pid)
        self.assertEqual(reprocess_extraction(self.store, self.actor, self.pid)['reprocessed'], 1)
        self.assertEqual(job(self.store, mine)['state'], 'pending')
        for untouched, code in ((foreign, 'extraction_disabled'), (other_code, 'provider_error'), (embedding, 'extraction_disabled')):
            self.assertEqual((job(self.store, untouched)['state'], job(self.store, untouched)['error_code']), ('failed', code))

    def test_it_asks_for_admin_on_the_project(self):
        job_id = put_job(self.store, self.actor, self.pid)
        for scopes, error in ((['read'], Forbidden), (['read', 'write'], Forbidden)):
            with self.assertRaises(error):
                reprocess_extraction(self.store, self.key(scopes), self.pid)
        with self.assertRaises(NotFound):
            reprocess_extraction(self.store, self.key(['read', 'write', 'admin'], [self.other]), self.pid)
        with self.assertRaises(NotFound):
            reprocess_extraction(self.store, self.actor, 'no-such-' + self.pid[5:])
        self.assertEqual(job(self.store, job_id)['state'], 'failed')

    def test_the_request_is_audited(self):
        put_job(self.store, self.actor, self.pid)
        reprocess_extraction(self.store, self.actor, self.pid)
        with self.store.transaction() as c:
            row = c.execute("SELECT count(*) AS n FROM memory.audit_events WHERE project_id=%s AND action='extraction.reprocessed'", (self.pid,)).fetchone()
        self.assertEqual(row['n'], 1)


class ReprocessRecheckTests(unittest.TestCase):
    """No database: the permission is read again after the UPDATE, which may have waited for row locks, and a refusal rolls the UPDATE back."""
    def test_a_permission_revoked_while_the_update_waited_rolls_it_back_and_audits_nothing(self):
        store = Mock(extraction_enabled=True)
        context = MagicMock()
        connection = context.__enter__.return_value
        connection.execute.return_value.fetchall.return_value = [{'id': 'job'}]
        store.transaction.return_value = context
        store._require.side_effect = [None, Forbidden()]
        with self.assertRaises(Forbidden):
            reprocess_extraction(store, {'id': 'admin'}, 'fixture')
        self.assertEqual(store._require.call_count, 2)
        self.assertEqual([call.args[3] for call in store._require.call_args_list], ['admin', 'admin'])
        store._audit.assert_not_called()
        self.assertIsNotNone(context.__exit__.call_args.args[0])  # leaves the transaction with the exception: the context manager rolls back
        self.assertEqual(connection.execute.call_count, 1)

    def test_a_still_valid_permission_audits_once(self):
        store = Mock(extraction_enabled=True)
        context = MagicMock()
        context.__enter__.return_value.execute.return_value.fetchall.return_value = [{'id': 'a'}, {'id': 'b'}]
        store.transaction.return_value = context
        self.assertEqual(reprocess_extraction(store, {'id': 'admin'}, 'fixture'), {'project_id': 'fixture', 'reprocessed': 2})
        self.assertEqual(store._require.call_count, 2)
        store._audit.assert_called_once()


class ReprocessedJobTests(unittest.TestCase):
    """B5 (needs PostgreSQL): a reprocessed job is claimed by the worker and, with the provider on, produces facts."""
    def setUp(self):
        self.store, self.actor, self.pid = create_core(extraction=True)

    def test_the_worker_claims_the_reprocessed_job_and_the_provider_produces_facts(self):
        job_id = put_job(self.store, self.actor, self.pid)
        self.assertEqual(reprocess_extraction(self.store, self.actor, self.pid)['reprocessed'], 1)
        provider = Mock(extract=AsyncMock(return_value=extraction_receipt()))
        settings = Settings(os.environ['MEMORY_TEST_DSN'], extract_enabled=True)
        worker = Worker(self.store, settings, {'extract': provider}, worker_id='reprocess-test')

        async def drain():
            for _ in range(500):  # a shared database may hold jobs of other tests: stop as soon as this one is closed
                if job(self.store, job_id)['state'] == 'succeeded' or not await worker.run_once():
                    return
        asyncio.run(drain())
        self.assertEqual(job(self.store, job_id)['state'], 'succeeded')
        provider.extract.assert_awaited()
        with self.store.transaction() as c:
            item = c.execute('SELECT item_id FROM memory.jobs WHERE id=%s', (job_id,)).fetchone()['item_id']
            derived = c.execute('SELECT payload FROM memory.memory_items WHERE project_id=%s AND parent_item_id=%s AND NOT deleted', (self.pid, item)).fetchall()
        self.assertEqual(len(derived), 1)
        self.assertTrue(derived[0]['payload']['facts'])


if __name__ == '__main__':
    unittest.main()
