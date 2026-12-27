"""What was extracted from a memory follows it to a version that says the same (identity-oauth T-90): validating a memory does not throw away what was learnt from it."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock, patch
import uuid

from memory_platform.errors import Conflict, NotFound
from memory_platform.store import Store
from memory_platform.store_ingest import keeps_extracted
from memory_platform.store_jobs import CARRIED_VERSIONS, carried_extraction
from memory_platform.tests.test_store import create_core, event, extraction_receipt

MODEL = 'synthetic-embedding'
CASES = json.loads((Path(__file__).resolve().parents[3]/'docs/contracts/fixtures/extracted-memory.json').read_text(encoding='utf-8'))
TEXT = {'title': 'Database locking', 'content': 'Use fencing before projection', 'problem': 'Two writers', 'correction': 'One fence'}

STRUCTURED = {'schema_version': 'observation.v1', 'type': 'discovery', 'title': 'x', 'facts': [], 'narrative': 'n', 'concepts': [], 'files_read': [], 'files_modified': []}


class KeepsExtractedTests(unittest.TestCase):
    """The rule, field by field. `web/tests/memory-card.test.mjs` asks the same of the notice of the portal, with the same file."""
    def test_each_field_keeps_or_withdraws_what_was_extracted(self):
        before = CASES['before']
        for case in CASES['cases']:
            after = {name: value for name, value in {**before, **case.get('change', {})}.items() if name not in case.get('drop', ())}
            with self.subTest(case=case['name']):
                self.assertEqual(keeps_extracted(before, after), case['kept'])

    def test_a_field_that_nobody_listed_withdraws_and_the_signature_of_who_validates_does_not(self):
        self.assertFalse(keeps_extracted(TEXT, dict(TEXT, something='new')))
        self.assertFalse(keeps_extracted(dict(TEXT, something='old'), TEXT))
        self.assertTrue(keeps_extracted(TEXT, dict(TEXT, validation_status='validated', validated_by='ana', evidence=['e'], tags=['t'], facts=[])))
        self.assertTrue(keeps_extracted({'title': 't', 'content': 'c'}, {'title': 't', 'content': 'c', 'problem': '', 'correction': None}), 'a missing text is an empty one')


class IngestDecisionTests(unittest.TestCase):
    """Without a database: which statement the ingestion runs over the memories extracted from the one that is written."""
    def statements(self, **changes):
        store, seen = Store('unused'), []
        current = {'version': 1, 'canonical_hash': 'old-hash', 'deleted': False, 'superseded_by': None, 'archived_at': None, 'payload': {**TEXT, 'source': {'uri': 'fixture://public'}, 'facts': [], 'tags': ['capture:summary', 'queue'], 'evidence': ['PR 12'], 'validation_status': 'observed'}}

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
        payload = {**TEXT, 'source': {'uri': 'fixture://public'}, 'tags': ['queue'], 'evidence': ['PR 12'], **changes.pop('payload', {})}
        with patch.object(store, 'transaction', transaction), patch.object(store, '_require'), patch.object(store, 'require_permission'), patch.object(store, '_audit'):
            store.ingest_event({'id': 'admin'}, event('p1', version=2, payload=payload, **{'generate': False, **changes}))
        return [(query, params) for query, params in seen if query.startswith('UPDATE memory.memory_items') and 'parent_item_id=%s' in query]

    def test_the_same_text_moves_the_link_to_the_new_version_and_withdraws_nothing(self):
        (query, params), = self.statements(payload={'validation_status': 'validated', 'evidence': ['PR 12', 'fixture://review'], 'category': 'Architecture'})
        self.assertNotIn('SET deleted=true', query)
        self.assertIn('SET parent_version=%s,parent_hash=%s', query)
        self.assertEqual((params[0], params[2], params[-2:]), (2, 'p1', (1, 'old-hash')))

    def test_another_text_something_removed_a_new_extraction_or_a_deletion_withdraws_them(self):
        fact = {'subject': 'projection', 'predicate': 'requires', 'object': 'fencing', 'evidence_quote': 'Use fencing'}
        for changes in ({'payload': {'content': 'Something else'}}, {'payload': {'correction': ''}}, {'payload': {'source': {'uri': 'fixture://other'}}}, {'payload': {'evidence': ['fixture://review']}},
                        {'payload': {'tags': []}}, {'payload': {'facts': [fact]}}, {'payload': {'structured': STRUCTURED}}, {'generate': True}, {'event_type': 'delete'}):
            with self.subTest(changes=changes):
                (query, _), = self.statements(**changes)
                self.assertIn('SET deleted=true', query)


class CarriedExtractionTests(unittest.TestCase):
    """Without a database: whether an extraction that was waiting or running still serves the memory after the versions that were written meanwhile."""
    ROW = {'project_id': 'p1', 'item_id': 'i', 'version': 1, 'canonical_hash': 'h', 'resource_type': 'item', 'destination': 'extract', 'operation': 'upsert'}

    def carried(self, *payloads, generate=(), row=ROW, version=None):
        self.connection = Mock()
        self.connection.execute.return_value.fetchall.return_value = [
            {'version': number, 'canonical_hash': 'h' if number == 1 else 'h%d' % number, 'payload': payload, 'generate': number == 1 or number in generate} for number, payload in enumerate(payloads, 1)]
        return carried_extraction(self.connection, row, {'version': version or len(payloads)})

    def test_an_extraction_in_course_follows_the_same_rule_field_by_field(self):
        before = CASES['before']
        for case in CASES['cases']:
            after = {name: value for name, value in {**before, **case.get('change', {})}.items() if name not in case.get('drop', ())}
            with self.subTest(case=case['name']):
                self.assertEqual(self.carried(before, after), case['kept'])

    def test_every_version_is_compared_with_the_one_before(self):
        more = dict(TEXT, evidence=['PR 12', 'Private'])
        self.assertTrue(self.carried(TEXT, more, dict(more, validation_status='validated')))
        self.assertFalse(self.carried(TEXT, more, dict(TEXT, evidence=['PR 12'])), 'the model may have read the second version, whose evidence was removed')
        self.assertFalse(self.carried(TEXT, dict(TEXT, content='Another'), TEXT), 'a text that changed and came back')
        self.assertFalse(self.carried(TEXT, TEXT, generate=(2,)), 'it asked for its own extraction')
        self.assertFalse(self.carried(TEXT, TEXT, version=3), 'a version is missing')
        self.assertFalse(self.carried(TEXT, TEXT, row={**self.ROW, 'canonical_hash': 'other'}))

    def test_only_an_extraction_of_an_earlier_version_asks_and_what_it_reads_is_bounded(self):
        for changes in ({'destination': 'embed'}, {'resource_type': 'document'}, {'version': 2}):
            self.assertFalse(self.carried(TEXT, TEXT, row={**self.ROW, **changes}))
            self.connection.execute.assert_not_called()
        self.assertFalse(self.carried(TEXT, TEXT, version=CARRIED_VERSIONS+2))
        self.connection.execute.assert_not_called()


class ExtractedLinkTests(unittest.TestCase):
    """With PostgreSQL."""
    def setUp(self):
        self.store, self.admin, self.pid = create_core(extraction=True)
        self.store.embedding_enabled = True
        self.addCleanup(self.close_jobs)

    def close_jobs(self):
        """The queue is shared with the other tests, and some of them run a worker: nothing of these waits in it."""
        with self.store.transaction() as c:
            c.execute("UPDATE memory.jobs SET state='failed',error_code='superseded',lease_until=NULL WHERE project_id=%s AND state IN ('pending','running','unknown')", (self.pid,))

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
        return dict(value, event_id=str(uuid.uuid4()), version=version, generate=False, payload={name: field for name, field in {**value['payload'], **payload}.items() if field is not None})

    def validated(self, value, version):
        return self.next(value, version, validation_status='validated', evidence=['fixture://review'])

    def extracted(self, **payload):
        """A memory with a validated memory extracted from it, embedded."""
        original = event(self.pid)
        original['payload'].update(payload)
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
        second = self.validated(original, 2)
        self.store.ingest_event(self.admin, second)
        self.assertEqual(self.linked(original['item_id'], 2)['payload']['validation_status'], 'validated')
        self.assertEqual(self.store.get_item(self.admin, self.pid, child)['version'], 2)
        self.assertEqual([row['item_id'] for row in self.store.search_vectors(self.admin, [self.pid], [1, 0], MODEL)], [child])
        self.assertEqual(sorted(note['item_id'] for note in self.store.list_notes(self.admin, self.pid)), sorted([original['item_id'], child]))
        self.assertEqual(len(self.store.search_native_facts(self.admin, [self.pid], 'fencing')), 1)
        self.store.ingest_event(self.admin, self.next(second, 3, tags=[*second['payload'].get('tags', []), 'another']))  # and again: the link follows each version
        self.linked(original['item_id'], 3)

    FULL = {'evidence': ['PR 12', 'Prueba 3'], 'tags': ['queue', 'team'], 'structured': STRUCTURED,
            'facts': [{'subject': 'projection', 'predicate': 'requires', 'object': 'fencing', 'evidence_quote': 'Use fencing before projection'}]}

    def test_a_validation_with_more_evidence_keeps_it_with_a_structured_document_too(self):
        original, child = self.extracted(**self.FULL)
        self.store.ingest_event(self.admin, self.next(original, 2, validation_status='validated', evidence=['PR 12', 'Prueba 3', 'fixture://review']))
        self.assertEqual(self.linked(original['item_id'], 2)['id'], child)

    def test_what_is_removed_or_changed_besides_the_text_withdraws_it_and_the_extraction_in_course(self):
        for changes in ({'source': {'uri': 'fixture://other'}}, {'evidence': ['PR 12']}, {'tags': ['queue']}, {'facts': []}, {'structured': None}):
            with self.subTest(changes=changes):
                original, child = self.extracted(**self.FULL)
                self.store.ingest_event(self.admin, self.next(original, 2, **changes))
                with self.assertRaises(NotFound):
                    self.store.get_item(self.admin, self.pid, child)
                running = event(self.pid)
                running['payload'].update(self.FULL)
                self.store.ingest_event(self.admin, running)
                job = self.job(running['item_id'], 'extract')['id']
                self.running(job)
                self.store.ingest_event(self.admin, self.next(running, 2, **changes))
                self.assertFalse(self.store.complete_job(job, 7, extraction_receipt()))
                self.assertEqual(self.store.get_job(self.admin, job)['error_code'], 'superseded')
                self.assertIsNone(self.child(running['item_id']))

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
