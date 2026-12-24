"""What was extracted from a memory follows it to a version that says the same (identity-oauth T-90): validating a memory does not throw away what was learnt from it."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import threading
import unittest
from unittest.mock import Mock, patch
import uuid

from memory_platform.errors import Conflict, NotFound
from memory_platform.store import Store
from memory_platform.store_ingest import same_text
from memory_platform.store_jobs import carried_extraction
from memory_platform.tests.test_store import create_core, event, extraction_receipt

MODEL = 'synthetic-embedding'
TEXT = {'title': 'Database locking', 'content': 'Use fencing before projection', 'problem': 'Two writers', 'correction': 'One fence'}


class SameTextTests(unittest.TestCase):
    def test_only_the_four_texts_count_and_a_missing_one_is_an_empty_one(self):
        self.assertTrue(same_text(TEXT, dict(TEXT, validation_status='validated', evidence=['e'], tags=['t'], category='c')))
        self.assertTrue(same_text({'title': 't', 'content': 'c'}, {'title': 't', 'content': 'c', 'problem': '', 'correction': None}))
        for name in TEXT:
            self.assertFalse(same_text(TEXT, dict(TEXT, **{name: TEXT[name]+'.'})), name)
            self.assertFalse(same_text(TEXT, dict(TEXT, **{name: ''})), name)


class IngestDecisionTests(unittest.TestCase):
    """Without a database: which statement the ingestion runs over the memories extracted from the one that is written."""
    def statements(self, **changes):
        store, seen = Store('unused'), []
        current = {'version': 1, 'canonical_hash': 'old-hash', 'deleted': False, 'superseded_by': None, 'payload': {**TEXT, 'validation_status': 'observed'}}

        class Connection:
            def execute(self, query, params=None):
                seen.append((' '.join(query.split()), params))
                row = None
                if 'FROM memory.projects' in query:
                    row = {'policy': {'capture_mode': 'summary'}}
                elif 'FROM memory.memory_items' in query and 'SELECT *' in query:
                    row = current
                return Mock(fetchone=Mock(return_value=row), fetchall=Mock(return_value=[]))

        @contextmanager
        def transaction():
            yield Connection()
        payload = {**TEXT, 'source': {'uri': 'fixture://public'}, **changes.pop('payload', {})}
        with patch.object(store, 'transaction', transaction), patch.object(store, '_require'), patch.object(store, 'require_permission'), patch.object(store, '_audit'):
            store.ingest_event({'id': 'admin'}, event('p1', version=2, payload=payload, **{'generate': False, **changes}))
        return [(query, params) for query, params in seen if query.startswith('UPDATE memory.memory_items') and 'parent_item_id=%s' in query]

    def test_the_same_text_moves_the_link_to_the_new_version_and_withdraws_nothing(self):
        (query, params), = self.statements(payload={'validation_status': 'validated', 'evidence': ['fixture://review']})
        self.assertNotIn('SET deleted=true', query)
        self.assertIn('SET parent_version=%s,parent_hash=%s', query)
        self.assertEqual((params[0], params[2], params[-2:]), (2, 'p1', (1, 'old-hash')))

    def test_another_text_a_new_extraction_or_a_deletion_withdraws_them(self):
        for changes in ({'payload': {'content': 'Something else'}}, {'payload': {'correction': ''}}, {'generate': True}, {'event_type': 'delete'}):
            with self.subTest(changes=changes):
                (query, _), = self.statements(**changes)
                self.assertIn('SET deleted=true', query)


class CarriedExtractionTests(unittest.TestCase):
    """Without a database: which jobs may ask whether the later versions still say the same."""
    def test_only_an_extraction_of_an_earlier_version_asks(self):
        row = {'project_id': 'p1', 'item_id': 'i', 'version': 1, 'canonical_hash': 'h', 'resource_type': 'item', 'destination': 'extract', 'operation': 'upsert'}
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {'n': 2}
        self.assertTrue(carried_extraction(connection, row, {'version': 3}))
        self.assertFalse(carried_extraction(connection, row, {'version': 4}))  # one of the versions in between says something else or asked for its own extraction
        connection.reset_mock()
        for changes in ({'destination': 'embed'}, {'resource_type': 'document'}, {'version': 3}):
            self.assertFalse(carried_extraction(connection, {**row, **changes}, {'version': 3}))
        connection.execute.assert_not_called()


class ExtractedLinkTests(unittest.TestCase):
    """With PostgreSQL."""
    def setUp(self):
        self.store, self.admin, self.pid = create_core(extraction=True)
        self.store.embedding_enabled = True

    def run_job(self, job_id, receipt, fence=7):
        self.running(job_id, fence)
        return self.store.complete_job(job_id, fence, receipt)

    def running(self, job_id, fence=7):
        with self.store.transaction() as c:
            c.execute("UPDATE memory.jobs SET state='running',fence=%s,lease_until=clock_timestamp()+interval '1 minute' WHERE id=%s", (fence, job_id))

    def job(self, item_id, destination):
        with self.store.transaction() as c:
            return c.execute('SELECT * FROM memory.jobs WHERE project_id=%s AND item_id=%s AND destination=%s ORDER BY version DESC LIMIT 1', (self.pid, item_id, destination)).fetchone()

    def child(self, parent):
        with self.store.transaction() as c:
            return c.execute('SELECT * FROM memory.memory_items WHERE project_id=%s AND parent_item_id=%s', (self.pid, parent)).fetchone()

    def next(self, value, version, **payload):
        return dict(value, event_id=str(uuid.uuid4()), version=version, generate=False, payload={**value['payload'], **payload})

    def validated(self, value, version):
        return self.next(value, version, validation_status='validated', evidence=['fixture://review'])

    def extracted(self):
        """A memory with a validated memory extracted from it, embedded."""
        original = event(self.pid)
        self.store.ingest_event(self.admin, original)
        self.assertTrue(self.run_job(self.job(original['item_id'], 'extract')['id'], extraction_receipt()))
        child = self.child(original['item_id'])
        self.store.ingest_event(self.admin, event(self.pid, item_id=child['id'], version=2, generate=False,
                                                  payload={**child['payload'], 'validation_status': 'validated', 'evidence': ['fixture://human']}))
        self.assertTrue(self.run_job(self.job(child['id'], 'embed')['id'], {'model': MODEL, 'vector': [1, 0], 'verified': True}))
        return original, child['id']

    def linked(self, parent, version):
        child = self.child(parent)
        with self.store.transaction() as c:
            row = c.execute('SELECT version,canonical_hash FROM memory.memory_items WHERE project_id=%s AND id=%s', (self.pid, parent)).fetchone()
        self.assertEqual((child['deleted'], child['parent_version'], child['parent_hash'], row['version']), (False, version, row['canonical_hash'], version))
        return child

    def test_validating_the_parent_keeps_the_validated_memory_and_the_search_finds_it_once(self):
        original, child = self.extracted()
        self.store.ingest_event(self.admin, self.validated(original, 2))
        self.assertEqual(self.linked(original['item_id'], 2)['payload']['validation_status'], 'validated')
        self.assertEqual(self.store.get_item(self.admin, self.pid, child)['version'], 2)
        self.assertEqual([row['item_id'] for row in self.store.search_vectors(self.admin, [self.pid], [1, 0], MODEL)], [child])
        self.assertEqual(sorted(note['item_id'] for note in self.store.list_notes(self.admin, self.pid)), sorted([original['item_id'], child]))
        self.assertEqual(len(self.store.search_native_facts(self.admin, [self.pid], 'fencing')), 1)
        self.store.ingest_event(self.admin, self.next(original, 3, tags=['another']))  # and again: the link follows each version
        self.linked(original['item_id'], 3)

    def test_another_text_withdraws_it_and_the_same_text_with_an_extraction_too(self):
        for changes in ({'content': 'Use leases before projection'}, {}):
            with self.subTest(changes=changes):
                original, child = self.extracted()
                self.store.ingest_event(self.admin, dict(self.next(original, 2, **changes), generate=not changes))
                with self.assertRaises(NotFound):
                    self.store.get_item(self.admin, self.pid, child)
                self.assertEqual(self.store.search_vectors(self.admin, [self.pid], [1, 0], MODEL), [])

    def test_the_embedding_of_the_extracted_memory_in_course_survives_the_validation(self):
        original = event(self.pid)
        self.store.ingest_event(self.admin, original)
        self.assertTrue(self.run_job(self.job(original['item_id'], 'extract')['id'], extraction_receipt()))
        pending = self.job(self.child(original['item_id'])['id'], 'embed')['id']
        self.running(pending)
        self.store.ingest_event(self.admin, self.validated(original, 2))
        self.assertTrue(self.store.complete_job(pending, 7, {'model': MODEL, 'vector': [1, 0], 'verified': True}))
        self.assertEqual(len(self.store.search_vectors(self.admin, [self.pid], [1, 0], MODEL)), 1)

    def test_an_extraction_in_course_is_not_lost_when_the_memory_is_validated(self):
        original = event(self.pid)
        self.store.ingest_event(self.admin, original)
        job = self.job(original['item_id'], 'extract')['id']
        self.running(job)
        self.store.ingest_event(self.admin, self.validated(original, 2))
        self.assertTrue(self.store.complete_job(job, 7, extraction_receipt()))
        child = self.linked(original['item_id'], 2)
        self.assertEqual(child['payload']['provenance']['parent_version'], 1)  # where the text was read, which is still true

    def test_a_waiting_extraction_is_claimed_after_the_validation(self):
        original = event(self.pid)
        self.store.ingest_event(self.admin, original)
        job = self.job(original['item_id'], 'extract')['id']
        with self.store.transaction() as c:
            c.execute('UPDATE memory.jobs SET priority=-1000 WHERE id=%s', (job,))
        self.store.ingest_event(self.admin, self.validated(original, 2))
        claimed = self.store.claim_job('extracted-link')
        self.assertEqual((claimed['id'], claimed['payload']['version']), (job, 2))
        self.assertTrue(self.store.complete_job(job, claimed['fence'], extraction_receipt()))
        self.linked(original['item_id'], 2)

    def test_an_extraction_of_a_text_that_changed_is_superseded_even_if_it_came_back(self):
        original = event(self.pid)
        self.store.ingest_event(self.admin, original)
        job = self.job(original['item_id'], 'extract')['id']
        self.running(job)
        self.store.ingest_event(self.admin, self.next(original, 2, content='Another text'))
        self.store.ingest_event(self.admin, self.next(original, 3))
        self.assertFalse(self.store.complete_job(job, 7, extraction_receipt()))
        self.assertEqual(self.store.get_job(self.admin, job)['error_code'], 'superseded')
        self.assertIsNone(self.child(original['item_id']))

    def test_two_validations_at_once_leave_one_version_and_the_link_on_it(self):
        original, _ = self.extracted()
        start = threading.Barrier(2)

        def write(_):
            start.wait()
            try:
                return self.store.ingest_event(self.admin, self.validated(original, 2))['version']
            except Conflict:
                return 'conflict'
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(map(str, pool.map(write, range(2)))), ['2', 'conflict'])
        self.linked(original['item_id'], 2)

    def test_an_extraction_that_ends_while_the_memory_is_validated_is_linked_to_the_new_version(self):
        for _ in range(5):
            original = event(self.pid)
            self.store.ingest_event(self.admin, original)
            job = self.job(original['item_id'], 'extract')['id']
            self.running(job)
            start = threading.Barrier(2)

            def at_once(action):
                start.wait()
                return action()
            with ThreadPoolExecutor(max_workers=2) as pool:
                ended = pool.submit(at_once, lambda: self.store.complete_job(job, 7, extraction_receipt()))
                written = pool.submit(at_once, lambda: self.store.ingest_event(self.admin, self.validated(original, 2)))
                self.assertEqual((ended.result(), written.result()['version']), (True, 2))
            self.linked(original['item_id'], 2)


if __name__ == '__main__':
    unittest.main()
