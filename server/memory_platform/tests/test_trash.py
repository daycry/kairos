"""T-13 of memory-learning: the trash, what was withdrawn and how it comes back. On isolated PostgreSQL; the erasures are the real `erasure.erase`."""
import json
from pathlib import Path
import threading
import time
import unittest
from unittest.mock import patch
import uuid

from memory_platform import admin, agent_store, erasure, trash
from memory_platform.agent_store import AgentStore
from memory_platform.app import session_cookie
from memory_platform.errors import MemoryError, NotFound
from memory_platform.store import Store
from memory_platform.tests.accounts import sign_in
from memory_platform.store_ingest import generation_event_id
from memory_platform.tests.test_erasure import MODEL, OTHER, SECRET, document, text
from memory_platform.tests.test_migrations_additive import latest_version, section_table_locks, STRONG
from memory_platform.tests.test_review import ReviewFixture
from memory_platform.tests.test_usage import ORIGIN

TITLE = 'Retirada en el portal'
LEAK = 'password="longSyntheticCredential123"'  # what the filter of today refuses


class TrashFixture(ReviewFixture):
    def setUp(self):
        super().setUp()
        self.writer, self.writer_headers = self.key('p1', scopes=('read', 'write'))

    def version_of(self, item, project='p1'):
        return self.sql('SELECT version FROM memory.memory_items WHERE project_id=%s AND id=%s', project, item)[0]['version']

    def withdraw(self, item, title=TITLE, project='p1', **changes):
        """As every client does: a new version on top, with a title and without content."""
        version = self.version_of(item, project) + 1
        self.ingest(OTHER, item, version, project_id=project, event_type='delete', payload={'title': title, 'content': ''}, **changes)
        return version

    def gone(self, word=OTHER, **changes):
        """A memory that was withdrawn: `(item, version of the withdrawal)`."""
        item = self.memory(word, **changes)
        return item, self.withdraw(item, project=changes.get('project_id', 'p1'))

    def restore(self, item, version, actor=None, extract=False, project='p1'):
        return trash.restore(self.store, actor or self.validator, project, item, version, extract)

    def refused(self, call, code, status):
        with self.assertRaises(MemoryError) as raised:
            call()
        self.assertEqual((raised.exception.code, raised.exception.status), (code, status), raised.exception.message)
        return raised.exception

    def listed(self, project='p1', actor=None, **page):
        return trash.page(self.store, actor or self.validator, project, **page)['items']

    def entry(self, item):
        return {row['item_id']: row for row in self.listed()}[item]

    def current(self, item):
        return self.sql('SELECT * FROM memory.memory_items WHERE id=%s', item)[0]

    def bodies(self, item):
        return {row['version']: row['body'] for row in self.sql('SELECT version,body FROM memory.item_versions WHERE item_id=%s ORDER BY version', item)}

    def jobs(self, item, destination='embed'):
        return {row['version']: (row['state'], row['error_code']) for row in self.sql('SELECT version,state,error_code FROM memory.jobs WHERE item_id=%s AND destination=%s', item, destination)}

    def found(self, word):
        return [row['id'] for row in self.store.search_items(self.admin, ['p1'], word, 10)]

    def state(self, *items):
        answer = AgentStore(self.store).observations(self.admin, 'p1', ids=list(items), include_state=True)
        return {row['id']: row for row in answer['states']}, {row['id']: row for row in answer['items']}

    def tampered(self, item, version, words=LEAK):
        """A version that was stored by a filter that did not know this."""
        self.sql("UPDATE memory.item_versions SET body=jsonb_set(body,'{payload,content}',to_jsonb((body->'payload'->>'content')||' '||%s::text)) WHERE item_id=%s AND version=%s", words, item, version)

    def tampered_child(self, child):
        self.sql("UPDATE memory.memory_items SET payload=jsonb_set(payload,'{content}',to_jsonb((payload->>'content')||' '||%s::text)) WHERE id=%s", LEAK, child)

    def pair(self, word=OTHER, **changes):
        """A source and what was extracted from it."""
        source = self.memory(word, generate=True, **changes)
        return source, self.extract(source, word)


class ListTests(TrashFixture):
    def test_what_a_person_withdrew_with_the_title_of_the_version_that_comes_back(self):
        item = self.memory(payload=text(OTHER, validation_status='validated'))
        version = self.withdraw(item)
        page = trash.page(self.store, self.validator, 'p1')
        self.assertEqual((page['has_more'], page['next_cursor']), (False, None))
        (row,) = page['items']
        self.assertEqual(row.pop('withdrawn_at'), self.current(item)['occurred_at'])
        self.assertEqual(row, {'item_id': item, 'version': version, 'title': f'Title {OTHER}', 'validation_status': 'validated', 'extracted_from': None, 'source': None, 'extracted': None})

    def test_what_is_not_in_the_trash(self):
        self.memory()
        source = self.pair()[0]
        replaced = self.memory()
        self.ingest(OTHER, payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'supersedes': replaced})
        self.ingest(OTHER, event_type='delete', payload={'title': TITLE, 'content': ''})  # withdrawn as version 1: nothing under it
        erased = self.gone(SECRET)[0]
        self.eraser(erased)()
        paper = document(OTHER)
        self.store.publish_document(self.admin, 'p1', paper)
        self.store.delete_document(self.admin, 'p1', paper['document_id'], 2)
        self.withdraw(source)
        self.assertEqual([row['item_id'] for row in self.listed()], [source], 'what was extracted comes back with its source')

    def test_the_newest_first_in_pages(self):
        items = [self.gone(occurred_at=f'2026-01-0{day}T10:00:00Z')[0] for day in (1, 2, 3)]
        for item, day in zip(items, (1, 2, 3)):
            self.sql("UPDATE memory.memory_items SET occurred_at=%s WHERE id=%s", f'2026-02-0{day}T10:00:00Z', item)
        first = trash.page(self.store, self.validator, 'p1', limit=2)
        second = trash.page(self.store, self.validator, 'p1', limit=2, cursor=first['next_cursor'])
        self.assertEqual([row['item_id'] for row in first['items'] + second['items']], items[::-1])
        self.assertEqual((first['has_more'], second['has_more'], second['next_cursor']), (True, False, None))
        self.store.create_project(self.admin, {'id': 'p3', 'title': 'Three'})
        for cursor, project in (('nonsense', 'p1'), (first['next_cursor'], 'p2')):
            self.refused(lambda: trash.page(self.store, self.admin, project, cursor=cursor), 'invalid_cursor', 422)

    def test_what_was_extracted(self):
        returns, _ = self.pair()
        edited, child = self.pair()
        self.ingest(OTHER, edited, 2, payload=text('corrected'))  # what was extracted fell with that version
        never = self.memory()
        asked = self.memory(generate=True)
        archived = self.memory(generate=True)
        self.sql('UPDATE memory.memory_items SET archived_at=clock_timestamp() WHERE id=%s', archived)
        damaged, broken = self.pair(SECRET)
        self.sql("""UPDATE memory.item_versions SET body=jsonb_set(body,'{payload,erased}','true') WHERE item_id=%s""", broken)
        for item in (returns, edited, never, asked, archived, damaged):
            self.withdraw(item)
        self.assertEqual({row['item_id']: row['extracted'] for row in self.listed()},
                         {returns: 'returns', edited: 'stays_out', never: None, asked: 'stays_out', archived: None, damaged: None})

    def test_an_extracted_memory_that_somebody_withdrew_says_where_it_comes_from(self):
        source, child = self.pair()
        self.withdraw(child)
        self.assertEqual({name: self.entry(child)[name] for name in ('extracted_from', 'source')}, {'extracted_from': source, 'source': 'live'})
        self.ingest(OTHER, payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'supersedes': source})
        self.assertEqual(self.entry(child)['source'], 'gone')

    def test_the_list_reads_its_index_and_not_every_version(self):
        self.sql("""INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,deleted,search_vector)
            SELECT 'p1',lpad(n::text,8,'0')||'-0000-4000-8000-000000000000',CASE WHEN n%10=0 THEN 2 ELSE 1 END,'h',CASE WHEN n%10=0 THEN 'delete' ELSE 'note' END,'{"title":"t","content":"c"}','s','a',now()-make_interval(secs=>n),n%10=0,''::tsvector FROM generate_series(1,20000) n""")
        self.sql("""INSERT INTO memory.item_versions SELECT project_id,id,v,'h',jsonb_build_object('payload',payload) FROM memory.memory_items, generate_series(1,version) v WHERE id LIKE '%-0000-4000-8000-000000000000'""")
        self.sql('ANALYZE memory.memory_items')
        self.sql('ANALYZE memory.item_versions')
        for at, last in ((None, None), ('2030-01-01T00:00:00+00:00', 'z')):
            with self.store.transaction() as c:
                plan = json.dumps(c.execute('EXPLAIN (FORMAT JSON) ' + trash.LIST, {'project': 'p1', 'limit': 51, 'at': at, 'last': last}).fetchone())
            self.assertIn('memory_items_trash', plan)
            self.assertNotIn('Seq Scan', plan)
        self.assertEqual(len(self.listed()), 50)


class RestoreTests(TrashFixture):
    def test_a_new_version_with_what_it_said_and_the_old_ones_untouched(self):
        item = self.memory(payload=text(OTHER, validation_status='validated', supersedes=self.memory()), occurred_at='2026-03-04T05:06:07Z')
        replaced = self.bodies(item)[1]['payload']['supersedes']
        withdrawal = self.withdraw(item)
        before, hash_before = self.bodies(item), self.current(item)['canonical_hash']
        answer = self.restore(item, withdrawal)
        event = answer.pop('event_id')
        self.assertEqual(answer, {'item_id': item, 'version': 3, 'extracted': None, 'archived': False})
        bodies, row = self.bodies(item), self.current(item)
        self.assertEqual({version: bodies[version] for version in (1, 2)}, before)
        body = bodies[3]
        self.assertEqual((body['event_id'], body['restored_from'], body['restored_extracted'], body['generate'], body['event_type']), (event, 1, None, False, 'note'))
        self.assertEqual(body['payload'], before[1]['payload'])
        self.assertEqual({name: body[name] for name in ('occurred_at', 'session_id', 'agent_id')}, {name: before[1][name] for name in ('occurred_at', 'session_id', 'agent_id')})
        self.assertEqual((row['deleted'], row['version'], row['event_type'], row['payload']['validated_by']), (False, 3, 'note', self.validator['id']))
        self.assertNotEqual(row['canonical_hash'], hash_before)
        stored = self.sql('SELECT body,receipt FROM memory.events WHERE id=%s', event)[0]
        self.assertEqual((stored['body'], stored['receipt']['version'], stored['receipt']['status']), (body, 3, 'accepted'))
        self.assertEqual(self.found(OTHER)[:1], [item])
        self.assertEqual(self.jobs(item)[3], ('pending', None))
        self.assertEqual(self.sql("SELECT actor_id,action FROM memory.audit_events WHERE resource_id=%s ORDER BY id DESC LIMIT 1", item), [{'actor_id': self.validator['id'], 'action': 'memory.restored'}])
        self.assertEqual(self.sql('SELECT superseded_by FROM memory.memory_items WHERE id=%s', replaced), [{'superseded_by': item}])
        self.assertEqual(self.listed(), [])

    def test_repeating_it_gives_the_same_answer_and_no_other_version(self):
        source, _ = self.pair()
        withdrawal = self.withdraw(source)
        first = self.restore(source, withdrawal)
        self.assertEqual(self.restore(source, withdrawal), first)
        self.sql('DELETE FROM memory.events WHERE id=%s', first['event_id'])  # `prune-tables`
        self.assertEqual(self.restore(source, withdrawal), first)
        self.withdraw(source)
        self.assertEqual(self.restore(source, withdrawal), first, 'and also after it was withdrawn again')
        self.assertEqual(sorted(self.bodies(source)), [1, 2, 3, 4])
        self.assertEqual(self.sql("SELECT count(*) AS n FROM memory.audit_events WHERE action='memory.restored'")[0]['n'], 1)

    def test_the_first_event_sent_again_gets_its_receipt_and_stores_nothing(self):
        """custom-agents: the client that created it repeats its request after somebody withdrew and recovered it."""
        value, receipt = self.ingest(OTHER)
        self.restore(value['item_id'], self.withdraw(value['item_id']))
        before = self.dump()
        self.assertEqual(self.store.ingest_event(self.admin, value), receipt)
        self.assertEqual(self.dump(), before)

    def test_what_a_client_that_synchronises_reads_of_it(self):
        """kairos-mem: the text and the date of the version N in a later version, and what was extracted as it was."""
        source, child = self.pair(occurred_at='2026-03-04T05:06:07Z')
        _, before = self.state(source, child)
        self.restore(source, self.withdraw(source))
        states, items = self.state(source, child)
        self.assertEqual({item: (states[item]['state'], states[item]['version']) for item in (source, child)}, {source: ('live', 3), child: ('live', 1)})
        for item in (source, child):
            self.assertEqual({name: items[item][name] for name in ('title', 'content', 'occurred_at')}, {name: before[item][name] for name in ('title', 'content', 'occurred_at')})

    def test_what_was_archived_comes_back_archived(self):
        item = self.memory()
        self.archive(item)
        answer = self.restore(item, self.withdraw(item))
        self.assertEqual((answer['archived'], self.current(item)['archived_at'] is None, self.found(OTHER)), (True, False, []))
        self.assertEqual(self.sql('SELECT receipt FROM memory.events WHERE id=%s', answer['event_id'])[0]['receipt']['archived'], True)
        self.archive(item, False)
        self.assertEqual(self.restore(item, 2), answer, 'what was answered then, not how it is now')

    def test_the_proposal_of_before_is_not_there_any_more(self):
        item = self.measured() and self.old()
        self.maintain()
        self.assertIn(item, self.queue())
        self.restore(item, self.withdraw(item))
        self.assertNotIn(item, self.queue())
        self.assertNotIn(item, self.maintain(), 'it arrived today')

    def test_one_404_for_everything_that_cannot_come_back_and_before_any_409(self):
        live = self.memory()
        replaced = self.memory()
        self.ingest(OTHER, payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'supersedes': replaced})
        first = self.ingest(OTHER, event_type='delete', payload={'title': TITLE, 'content': ''})[0]['item_id']
        source, child = self.pair()
        self.withdraw(source)
        erased, erased_version = self.gone(SECRET)
        self.eraser(erased)()
        under, under_version = self.gone(SECRET)  # its version N alone says it is erased, as after going back to 0.11.0
        self.sql("""UPDATE memory.item_versions SET body=jsonb_set(body,'{payload,erased}','true') WHERE item_id=%s AND version=1""", under)
        foreign, foreign_version = self.gone(project_id='p2')
        answers = set()
        for item, version in ((str(uuid.uuid4()), 2), ('nonsense', 2), (live, 1), (live, 9), (replaced, 9), (first, 1), (child, 9), (erased, erased_version), (erased, 9), (under, under_version), (under, 9), (foreign, foreign_version)):
            error = self.refused(lambda: self.restore(item, version), 'not_found', 404)
            answers.add((type(error), error.message))
        self.assertEqual(answers, {(NotFound, 'Resource not found')})
        self.refused(lambda: self.restore(self.gone()[0], 9), 'trash_conflict', 409)

    def test_a_repetition_of_a_recovery_whose_copy_was_erased_finds_nothing(self):
        item = self.memory(SECRET)
        version = self.withdraw(item)
        self.restore(item, version)
        self.ingest(OTHER, item, 4)  # the memory lives on with another text
        self.eraser(item, 1)()
        self.refused(lambda: self.restore(item, version), 'not_found', 404)

    def test_an_extracted_memory_whose_source_was_replaced_stays(self):
        source, child = self.pair()
        version = self.withdraw(child)
        self.ingest(OTHER, payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'supersedes': source})
        self.refused(lambda: self.restore(child, version), 'trash_source_changed', 409)

    def test_an_old_end_of_a_session_does_not_move_its_end_back(self):
        first = self.memory(event_type='session_end', session_id='ended', occurred_at='2026-01-01T10:00:00Z')
        self.memory(event_type='session_end', session_id='ended', occurred_at='2026-02-01T10:00:00Z')
        ended = lambda: self.sql("SELECT ended_at FROM memory.sessions WHERE id='ended'")[0]['ended_at']
        latest = ended()
        self.restore(first, self.withdraw(first, session_id='ended'))
        self.assertEqual(ended(), latest)

    def test_the_filter_of_today_decides(self):
        item, version = self.gone()
        self.tampered(item, 1)
        before = self.dump()
        self.refused(lambda: self.restore(item, version), 'sensitive_source_requires_review', 422)
        self.assertEqual(self.dump(), before)

    def test_the_policy_of_the_project_decides(self):
        item, version = self.gone()
        full = self.ingest(OTHER, payload=text(OTHER, tags=['capture:full']))[0]['item_id']
        full_version = self.withdraw(full)
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'summary', 'temporal_projection': True})
        self.refused(lambda: self.restore(full, full_version), 'forbidden', 403)
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'off', 'temporal_projection': True})
        self.refused(lambda: self.restore(item, version), 'capture_disabled', 403)

    def test_a_technical_capture_comes_back_without_embedding_and_without_its_fingerprint(self):
        value, _ = self.captured()
        item = value['item_id']
        version = self.withdraw(item)
        answer = self.restore(item, version)
        body = self.bodies(item)[answer['version']]
        self.assertEqual(body['capture'], {'mode': 'summary', 'hook_event': 'PostToolUse'})
        self.assertNotIn(answer['version'], self.jobs(item))

    def captured(self):
        from memory_platform.store_common import digest
        payload = {'title': 'Tool', 'content': '{"tool":"Read","status":"ok"}', 'source': {'uri': 'fixture://t'}, 'category': 'agent-activity'}
        value = {'event_id': str(uuid.uuid4()), 'project_id': 'p1', 'session_id': 's1', 'agent_id': 'a', 'event_type': 'note', 'occurred_at': '2026-03-04T05:06:07Z',
                 'item_id': str(uuid.uuid4()), 'version': 1, 'payload': payload}
        value['capture'] = {'mode': 'summary', 'hook_event': 'PostToolUse', 'fingerprint': digest({'project': 'p1', 'runtime': 'a', 'session': 's1', 'event': 'PostToolUse', 'payload': payload})}
        return value, self.store.ingest_event(self.admin, value)

    def test_who_may_recover(self):
        reader = self.key('p1', scopes=('read', 'validate'))[0]
        plain, plain_version = self.gone()
        self.refused(lambda: self.restore(plain, plain_version, actor=reader), 'forbidden', 403)
        valid = self.memory(payload=text(OTHER, validation_status='validated'))
        valid_version = self.withdraw(valid)
        source, child = self.pair()
        self.ingest(OTHER, child, 2, payload=text(OTHER, validation_status='validated'))
        source_version = self.withdraw(source)
        for item, version in ((valid, valid_version), (source, source_version)):
            self.refused(lambda: self.restore(item, version, actor=self.writer), 'forbidden', 403)
        self.restore(plain, plain_version, actor=self.writer)
        self.restore(valid, valid_version)
        self.assertEqual(self.restore(source, source_version)['extracted'], 'restored')

    def test_who_may_see(self):
        self.gone()
        for scopes in (('read',), ('write',), ('read', 'validate')):
            actor = self.key('p1', scopes=scopes)[0]
            self.refused(lambda: self.listed(actor=actor), 'forbidden', 403)
        self.assertEqual(len(self.listed(actor=self.writer)), 1)


class ExtractedTests(TrashFixture):
    def test_what_fell_with_it_comes_back_without_a_new_version(self):
        source, child = self.pair()
        hash_before = self.current(child)['canonical_hash']
        version = self.withdraw(source)
        answer = self.restore(source, version, extract=True)
        row, parent = self.current(child), self.current(source)
        self.assertEqual(answer['extracted'], 'restored')
        self.assertEqual((row['deleted'], row['version'], row['canonical_hash'], row['parent_version'], row['parent_hash']), (False, 1, hash_before, 3, parent['canonical_hash']))
        self.assertEqual((self.jobs(child), self.jobs(source, 'extract')), ({1: ('pending', None)}, {1: ('succeeded', None)}), 'its vector is asked again and `extract` does nothing')
        self.assertEqual(self.bodies(source)[3]['generate'], False)
        self.withdraw(source)
        self.assertEqual(self.restore(source, 4)['extracted'], 'restored', 'and again after another withdrawal')

    def test_its_queued_vector_is_asked_again(self):
        source = self.memory(generate=True)
        job = self.running(source, 'extract')
        self.assertTrue(self.store.complete_job(job['id'], 5, self.extraction(OTHER)))
        child = self.sql('SELECT id FROM memory.memory_items WHERE parent_item_id=%s', source)[0]['id']
        version = self.withdraw(source)
        while self.store.claim_job('w'):
            pass
        self.assertEqual(self.jobs(child), {1: ('failed', 'superseded')})
        self.restore(source, version)
        self.assertEqual(self.jobs(child), {1: ('pending', None)})

    def found_by_meaning(self, item, model=MODEL):
        return item in [row['id'] for row in self.store.search_vectors(self.admin, ['p1'], [1.0, 0.5], model, 20)]

    def test_a_row_of_a_vector_that_serves_nobody_does_not_keep_it_from_being_asked(self):
        """A vector without fragments that `backfill-chunks` marked as done while the memory was withdrawn, and a vector of another model."""
        source, child = self.pair()
        self.sql('DELETE FROM memory.embedding_chunks WHERE item_id=%s', child)
        self.sql('UPDATE memory.embeddings SET chunked=false WHERE item_id=%s', child)
        version = self.withdraw(source)
        admin.backfill_chunks(self.store, MODEL)
        self.assertEqual(self.restore(source, version)['extracted'], 'restored')
        self.assertEqual(self.jobs(child), {1: ('pending', None)})
        self.embed(child)
        self.assertTrue(self.found_by_meaning(child))
        version = self.withdraw(source)
        self.restore(source, version)
        self.assertFalse(self.found_by_meaning(child, 'new-model'))
        self.assertEqual(self.jobs(child), {1: ('pending', None)}, 'the worker of the new model has something to do')

    def test_a_good_vector_serves_while_the_new_one_waits(self):
        source, child = self.pair()
        self.restore(source, self.withdraw(source))
        self.assertEqual((self.jobs(child), self.found_by_meaning(child)), ({1: ('pending', None)}, True))

    # 5
    def test_what_was_extracted_and_already_replaced_is_not_announced(self):
        source, child = self.pair()
        self.ingest(OTHER, payload={'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}, 'supersedes': child})
        version = self.withdraw(source)
        self.assertIsNone(self.entry(source)['extracted'])
        before = self.current(child)
        self.assertIsNone(self.restore(source, version, extract=True)['extracted'])
        self.assertEqual((self.current(child), sorted(self.jobs(source, 'extract'))), (before, [1]))

    def test_what_fell_when_the_source_was_corrected_does_not_come_back_and_can_be_asked_again(self):
        source, child = self.pair()
        self.ingest(OTHER, source, 2, payload=text('corrected'))
        answer = self.restore(source, self.withdraw(source))
        self.assertEqual((answer['extracted'], self.current(child)['deleted'], self.jobs(source, 'extract')), ('stays_out', True, {1: ('succeeded', None)}))
        self.withdraw(source)
        answer = self.restore(source, self.version_of(source), extract=True)
        self.assertEqual(answer['extracted'], 'requested')
        self.assertEqual(self.jobs(source, 'extract')[answer['version']], ('pending', None))
        self.assertIs(self.bodies(source)[answer['version']]['generate'], True)

    def test_a_server_that_does_not_extract_says_so(self):
        source = self.memory(generate=True)
        version = self.withdraw(source)
        self.store.extraction_enabled = False
        answer = self.restore(source, version, extract=True)
        self.assertEqual((answer['extracted'], sorted(self.jobs(source, 'extract'))), ('disabled', [1]))

    def test_what_somebody_withdrew_stays_out_and_extracted_again_is_live(self):
        source, child = self.pair()
        self.withdraw(child)
        answer = self.restore(source, self.withdraw(source))
        self.assertEqual((answer['extracted'], self.current(child)['deleted']), ('stays_out', True))

    def test_extracted_again_after_being_withdrawn_it_comes_back_with_its_source(self):
        source, child = self.pair()
        self.withdraw(child)
        self.ingest(OTHER, source, 2, generate=True)
        job = self.running(source, 'extract', 2)
        self.assertTrue(self.store.complete_job(job['id'], 5, self.extraction(OTHER)))
        self.assertEqual((self.current(child)['deleted'], self.current(child)['event_type']), (False, 'learning'))
        version = self.withdraw(source)
        self.assertEqual([row['item_id'] for row in self.listed()], [source])
        self.assertEqual(self.restore(source, version)['extracted'], 'restored')

    def test_what_the_filter_would_change_stays_out(self):
        source, child = self.pair()
        version = self.withdraw(source)
        self.tampered_child(child)
        answer = self.restore(source, version)
        self.assertEqual((answer['extracted'], self.current(child)['deleted']), ('stays_out', True))

    def test_nothing_is_offered_for_what_has_an_erased_version_or_is_archived(self):
        source, child = self.pair(SECRET)
        version = self.withdraw(source)
        self.sql("""UPDATE memory.item_versions SET body=jsonb_set(body,'{payload,erased}','true') WHERE item_id=%s""", child)
        answer = self.restore(source, version, extract=True)
        self.assertEqual((answer['extracted'], self.current(child)['deleted'], sorted(self.jobs(source, 'extract'))), (None, True, [1]))
        archived = self.memory(generate=True)
        self.sql('UPDATE memory.memory_items SET archived_at=clock_timestamp() WHERE id=%s', archived)
        answer = self.restore(archived, self.withdraw(archived), extract=True)
        self.assertEqual((answer['extracted'], sorted(self.jobs(archived, 'extract'))), (None, [1]), 'only the one of its first version')

    def test_an_archived_extraction_of_an_archived_source_comes_back_archived(self):
        source, child = self.pair()
        self.archive(child)
        answer = self.restore(source, self.withdraw(source))
        self.assertEqual((answer['extracted'], self.current(child)['deleted'], self.current(child)['archived_at'] is None), ('restored', False, False))

    def test_an_extracted_memory_comes_back_only_if_its_source_still_says_what_it_read(self):
        source, child = self.pair()
        version = self.withdraw(child)
        self.ingest(OTHER, source, 2, payload=text(OTHER, evidence=[f'fixture://{OTHER}', 'one more']))
        answer = self.restore(child, version)
        row, parent = self.current(child), self.current(source)
        self.assertEqual((answer['version'], row['deleted'], row['parent_version'], row['parent_hash']), (3, False, 2, parent['canonical_hash']))
        self.assertEqual(self.bodies(child)[3]['payload']['provenance']['parent_item_id'], source)
        self.assertEqual(self.found(OTHER).count(child), 1)
        version = self.withdraw(child)
        self.ingest(OTHER, source, 3, payload=text('corrected'))
        self.refused(lambda: self.restore(child, version), 'trash_source_changed', 409)
        self.withdraw(source)
        self.refused(lambda: self.restore(child, version), 'trash_source_changed', 409)


class DatesTests(TrashFixture):
    """`updated_at` of `get_observations` of what was extracted: a recovery of its source does not take it back."""

    def when(self, item):
        time.sleep(0.02)
        return self.state(item)[0][item]['updated_at']

    def test_it_moves_forward_with_the_recovery_and_stays_there(self):
        source, child = self.pair()
        made = self.when(child)
        version = self.withdraw(source)
        gone = self.when(child)
        time.sleep(0.02)
        self.restore(source, version)
        back = self.when(child)
        self.assertLess(made, gone)
        self.assertLess(gone, back)
        self.ingest(OTHER, source, 4, payload=text(OTHER, validation_status='validated'))  # the link moves past the recovered version
        self.assertEqual((self.current(child)['parent_version'], self.when(child)), (4, back))
        self.sql('DELETE FROM memory.events WHERE id=%s', generation_event_id('p1', source, 1))  # `prune-tables`
        self.assertEqual(self.when(child), back)
        self.withdraw(source)
        self.assertLess(back, self.when(child), 'withdrawn again: the date of the new withdrawal')

    def test_also_for_a_version_that_a_person_wrote(self):
        source, child = self.pair()
        self.ingest(OTHER, child, 2, payload=text(OTHER, validation_status='validated'))
        version = self.withdraw(source)
        gone = self.when(child)
        time.sleep(0.02)
        self.restore(source, version)
        self.assertLess(gone, self.when(child))

    def test_what_was_never_recovered_keeps_the_date_it_had(self):
        source, child = self.pair()
        made = self.sql('SELECT created_at FROM memory.events WHERE id=%s', generation_event_id('p1', source, 1))[0]['created_at']
        self.assertEqual(self.when(child), made.isoformat())
        self.ingest(OTHER, child, 2)
        written = self.sql("SELECT created_at FROM memory.events WHERE body->>'item_id'=%s AND body->>'version'='2'", child)[0]['created_at']
        self.assertEqual(self.when(child), written.isoformat())

    def test_the_date_of_the_recovery_is_read_by_key(self):
        source, child = self.pair()
        self.sql("""INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector)
            SELECT 'p1',lpad(n::text,8,'0')||'-0000-4000-8000-000000000000',1,'h','note','{}','s','a',now(),''::tsvector FROM generate_series(1,20000) n""")
        self.sql("""INSERT INTO memory.item_versions SELECT project_id,id,1,'h','{}' FROM memory.memory_items WHERE id LIKE '%-0000-4000-8000-000000000000'""")
        self.sql('ANALYZE memory.item_versions')
        with self.store.transaction() as c:
            plan = c.execute('EXPLAIN (FORMAT JSON) ' + agent_store.CHILD_DATES, ('p1', [child], [None], [None], [None], [2], [source], 'p1', 'p1')).fetchone()['QUERY PLAN']
        def nodes(node):
            yield node
            for child_node in node.get('Plans', []):
                yield from nodes(child_node)
        found = [node['Node Type'] for node in nodes(plan[0]['Plan']) if node.get('Relation Name') == 'item_versions']
        self.assertTrue(found)
        self.assertNotIn('Seq Scan', found)


class SameRulesTests(TrashFixture):
    """A rule of the ingestion reaches the recovery: the same cases through both."""

    def both(self, item, version, actor, expected, **payload):
        def ingest():
            self.store.ingest_event(actor, {'event_id': str(uuid.uuid4()), 'project_id': 'p1', 'session_id': 's', 'agent_id': 'a', 'event_type': 'note', 'occurred_at': '2026-03-04T05:06:07Z',
                                            'item_id': str(uuid.uuid4()), 'version': 1, 'payload': text(OTHER, **payload)})
        codes = []
        for call in (ingest, lambda: self.restore(item, version, actor=actor)):
            with self.assertRaises(MemoryError) as raised:
                call()
            codes.append((raised.exception.code, raised.exception.status))
        self.assertEqual(codes, [expected, expected])

    def stored(self, **payload):
        item = self.memory(payload=text(OTHER, **payload))
        return item, self.withdraw(item)

    def test_permission_filter_policy_and_captures(self):
        item, version = self.stored()
        self.both(item, version, self.key('p1', scopes=('read',))[0], ('forbidden', 403))
        valid = self.stored(validation_status='validated')
        self.both(*valid, self.writer, ('forbidden', 403), validation_status='validated')
        full = self.stored(tags=['capture:full'])
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'summary', 'temporal_projection': True})
        self.both(*full, self.validator, ('forbidden', 403), tags=['capture:full'])
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'off', 'temporal_projection': True})
        self.both(item, version, self.validator, ('capture_disabled', 403))
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'full', 'temporal_projection': True})
        leaked = self.stored(validation_status='validated')
        self.tampered(leaked[0], 1)
        self.both(*leaked, self.validator, ('sensitive_source_requires_review', 422), validation_status='validated', content=LEAK)


class MigrationTests(TrashFixture):
    def test_the_index_and_the_version(self):
        self.assertGreaterEqual(latest_version(), 24)
        definition = self.sql("SELECT indexdef FROM pg_indexes WHERE schemaname='memory' AND indexname='memory_items_trash'")[0]['indexdef']
        self.assertIn('(project_id, occurred_at DESC, id DESC)', definition)

    def test_a_repeated_migration_takes_no_strong_lock(self):
        self.assertEqual({t: m & STRONG for t, m in section_table_locks(self.psycopg, self.dsn, 'trash').items() if m & STRONG}, {})
        self.assertTrue(section_table_locks(self.psycopg, self.dsn, 'trash', guarded=False).get('memory_items', set()) & STRONG)

    def test_what_older_releases_left_is_put_right_in_every_migration(self):
        source, child = self.pair()
        self.sql("UPDATE memory.memory_items SET event_type='delete' WHERE id=%s", child)  # withdrawn and extracted again, before 0.12.0
        item, _ = self.gone(SECRET)
        self.sql("""UPDATE memory.item_versions SET body=jsonb_set(body,'{payload,erased}','true') WHERE item_id=%s AND version=1""", item)  # erased by 0.11.0
        healthy, _ = self.gone()
        other = self.pair()[1]
        self.sql("UPDATE memory.memory_items SET event_type='correction' WHERE id=%s", other)  # a type that hides nothing and no trash reads
        self.store.migrate()
        self.assertEqual(self.current(other)['event_type'], 'correction')
        self.assertEqual(self.current(child)['event_type'], 'learning')
        self.assertIs(self.current(item)['payload']['erased'], True)
        self.assertNotIn('erased', self.current(healthy)['payload'])
        self.assertEqual([row['item_id'] for row in self.listed()], [healthy])
        rows = self.dump()
        self.store.migrate()
        self.assertEqual(self.dump(), rows)


class RaceTests(TrashFixture):
    """Every wait is a real one, seen in `pg_locks`."""

    def held(self, item):
        c = self.store.transaction()
        connection = c.__enter__()
        connection.execute('SELECT 1 FROM memory.memory_items WHERE id=%s FOR UPDATE', (item,))
        return c

    def finish(self, *threads):
        for thread in threads:
            thread.join(60)
            self.assertFalse(thread.is_alive())

    def race(self, first_name, version):
        source = self.memory(SECRET, generate=True)
        child = self.extract(source, SECRET)
        self.withdraw(source, title=f'Retirada {SECRET}')
        hashes = self.hashes(source, child)
        eraser = self.eraser(source, version)
        restorer = lambda: self.restore(source, 2)
        calls = (restorer, eraser) if first_name == 'restore' else (eraser, restorer)
        with patch.object(erasure, 'WAIT', '60s'), patch.object(trash, 'LOCK_TIMEOUT', '60s'):
            gate = self.held(source)
            try:
                first, one = self.start(calls[0])
                self.waiting(1)
                second, two = self.start(calls[1])
                self.waiting(2)
            finally:
                gate.__exit__(None, None, None)
            self.finish(first, second)
        restored, erased = (one, two) if first_name == 'restore' else (two, one)
        self.assertEqual(erased.get('result', {}).get('status'), 'erased', erased)
        self.assertEqual(self.tables_with(SECRET, *hashes), [])
        return source, restored

    def test_the_recovery_first_and_the_erasure_takes_the_copy(self):
        for version in (None, 1):
            with self.subTest(version=version):
                source, restored = self.race('restore', version)
                self.assertEqual(restored.get('result', {}).get('version'), 3, restored)
                self.assertIs(self.current(source)['payload']['erased'], True)

    def test_the_erasure_first_and_the_recovery_finds_nothing(self):
        for version in (None, 1):
            with self.subTest(version=version):
                source, restored = self.race('erase', version)
                self.assertEqual(getattr(restored.get('error'), 'code', None), 'not_found', restored)
                self.assertEqual(sorted(self.bodies(source)), [1, 2])

    def test_with_the_worker_that_ends_the_job_of_the_vector_of_what_was_extracted(self):
        source = self.memory(generate=True)
        job = self.running(source, 'extract')
        self.assertTrue(self.store.complete_job(job['id'], 5, self.extraction(OTHER)))
        child = self.sql('SELECT id FROM memory.memory_items WHERE parent_item_id=%s', source)[0]['id']
        running = self.running(child, 'embed')
        version = self.withdraw(source)
        with patch.object(trash, 'LOCK_TIMEOUT', '60s'):
            gate = self.held(child)
            try:
                first, one = self.start(lambda: self.restore(source, version))
                self.waiting(1)
                second, two = self.start(lambda: self.store.complete_job(running['id'], 5, {'vector': [1.0, 0.5], 'model': 'm', 'verified': True, 'canonical_hash': running['canonical_hash']}))
                self.waiting(2)
            finally:
                gate.__exit__(None, None, None)
            self.finish(first, second)
        self.assertEqual((one.get('result', {}).get('extracted'), two.get('result'), two.get('error')), ('restored', True, None), (one, two))
        self.assertEqual(self.jobs(child), {1: ('succeeded', None)})

    def test_while_an_erasure_has_the_project_a_recovery_holds_no_memory_nor_job(self):
        """Both lock memories, in different orders (a source before what was extracted, against the order of the identifiers): the project keeps them from ever being in together."""
        source, child = self.pair()
        version = self.withdraw(source)
        with self.store.transaction() as erasure_like:
            erasure_like.execute("SELECT 1 FROM memory.projects WHERE id='p1' FOR NO KEY UPDATE")
            thread, outcome = self.start(lambda: self.restore(source, version))
            self.waiting(1)
            with self.store.transaction() as c:
                c.execute('SELECT 1 FROM memory.memory_items WHERE id=ANY(%s) FOR UPDATE NOWAIT', ([source, child],))
                c.execute('SELECT 1 FROM memory.jobs WHERE item_id=ANY(%s) FOR UPDATE NOWAIT', ([source, child],))
        self.finish(thread)
        self.assertEqual(outcome.get('result', {}).get('extracted'), 'restored', outcome)

    def test_two_at_once_make_one_version(self):
        item, version = self.gone()
        gate = self.held(item)
        try:
            first, one = self.start(lambda: self.restore(item, version))
            self.waiting(1)
            second, two = self.start(lambda: self.restore(item, version))
            self.waiting(2)
        finally:
            gate.__exit__(None, None, None)
        self.finish(first, second)
        self.assertEqual(one.get('result'), two.get('result'), (one, two))
        self.assertIsNotNone(one.get('result'))
        self.assertEqual(sorted(self.bodies(item)), [1, 2, 3])

    def test_the_permission_is_read_again_after_the_wait(self):
        for scopes, payload in (('["read"]', {}), ('["read","write"]', {'validation_status': 'validated'})):
            with self.subTest(scopes=scopes):
                actor = self.key('p1', scopes=('read', 'write', 'validate'))[0]
                item = self.memory(payload=text(OTHER, **payload))
                version = self.withdraw(item)
                gate = self.held(item)
                try:
                    thread, outcome = self.start(lambda: self.restore(item, version, actor=actor))
                    self.waiting(1)
                    self.sql('UPDATE memory.api_keys SET scopes=%s WHERE id=%s', scopes, actor['key_id'])
                finally:
                    gate.__exit__(None, None, None)
                self.finish(thread)
                self.assertEqual(getattr(outcome.get('error'), 'status', None), 403, outcome)
                self.assertEqual(sorted(self.bodies(item)), [1, 2])

    def test_a_wait_that_is_too_long_is_a_503_that_can_be_repeated(self):
        item, version = self.gone()
        gate = self.held(item)
        try:
            with patch.object(trash, 'LOCK_TIMEOUT', '200ms'):
                error = self.refused(lambda: self.restore(item, version), 'store_busy', 503)
        finally:
            gate.__exit__(None, None, None)
        self.assertEqual(error.retry_after, 1)
        self.restore(item, version)


class RouteTests(TrashFixture):
    def setUp(self):
        super().setUp()
        self.web = self.client()

    def test_to_list_and_to_recover(self):
        item = self.memory(payload=text(OTHER))
        version = self.withdraw(item)
        listed = self.web.get('/v1/projects/p1/trash', headers=self.writer_headers)
        self.assertEqual((listed.status_code, listed.json()['has_more'], [row['item_id'] for row in listed.json()['items']]), (200, False, [item]))
        self.assertEqual(sorted(listed.json()['items'][0]), ['extracted', 'extracted_from', 'item_id', 'source', 'title', 'validation_status', 'version', 'withdrawn_at'])
        answer = self.web.post(f'/v1/projects/p1/trash/{item.upper()}/restore', json={'version': version}, headers=self.writer_headers)
        self.assertEqual((answer.status_code, sorted(answer.json())), (200, ['archived', 'event_id', 'extracted', 'item_id', 'version']), answer.text)
        history = self.web.get(f'/v1/notes/{item}/versions?project_id=p1', headers=self.writer_headers).json()
        self.assertEqual([row['restored_from'] for row in history['versions']], [1, None, None])

    def test_what_is_refused(self):
        item, version = self.gone()
        path = f'/v1/projects/p1/trash/{item}/restore'
        for body in ({}, {'version': 0}, {'version': '2'}, {'version': 2.5}, {'version': version, 'other': 1}):
            self.assertEqual(self.web.post(path, json=body, headers=self.writer_headers).status_code, 422, body)
        self.assertEqual(self.web.post(path, json={'version': version}).status_code, 401)
        self.assertEqual(self.web.get('/v1/projects/p1/trash?limit=101', headers=self.writer_headers).status_code, 422)
        self.assertEqual(self.web.get('/v1/projects/nothere/trash', headers=self.writer_headers).status_code, 404)

    def test_nobody_but_the_server_says_where_a_version_comes_from(self):
        value = {'event_id': str(uuid.uuid4()), 'project_id': 'p1', 'session_id': 's', 'agent_id': 'a', 'event_type': 'note', 'occurred_at': '2026-03-04T05:06:07Z',
                 'item_id': str(uuid.uuid4()), 'version': 1, 'payload': {'title': 't', 'content': 'c', 'source': {'uri': 'x:y'}}}
        for body in (dict(value, restored_from=1), dict(value, payload=dict(value['payload'], restored_from=1))):
            self.assertEqual(self.web.post('/v1/events', json=body, headers=self.writer_headers).status_code, 422)

    def test_the_server_says_that_it_has_a_trash(self):
        self.assertIs(self.web.get('/v1/auth/me', headers=self.writer_headers).json()['capabilities']['features']['trash'], True)

    def test_a_session_needs_its_csrf_token(self):
        item, version = self.gone()
        session = sign_in(self.auth, 'root-user')
        self.web.cookies.set(session_cookie(False), session['session_token'])
        path = f'/v1/projects/p1/trash/{item}/restore'
        self.assertEqual(self.web.post(path, json={'version': version}, headers={'Origin': ORIGIN}).status_code, 403)
        self.assertEqual(self.web.post(path, json={'version': version}, headers={'Origin': ORIGIN, 'X-CSRF-Token': session['csrf_token']}).status_code, 200)


if __name__ == '__main__':
    unittest.main()
