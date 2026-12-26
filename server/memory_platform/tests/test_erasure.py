"""T-15 (K-01): `admin erase-text` takes a text out of the database for good. On isolated PostgreSQL; the decisive check looks for the text in every row of every table."""
import asyncio
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

from fastapi.testclient import TestClient

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import erasure, erasure_schema
from memory_platform.admin import RETENTION_TABLES, content_manifest, main, prune_tables
from memory_platform.agent_store import AgentStore
from memory_platform.app import create_app
from memory_platform.chunking import embedding_text
from memory_platform.config import Settings
from memory_platform.corpus_answers import CorpusAnswers
from memory_platform.errors import Conflict, MemoryError, NotFound
from memory_platform.extended_store import ExtendedStore
from memory_platform.store import Store
from memory_platform.store_common import digest
from memory_platform.store_jobs import reprocess_extraction
from memory_platform.tests.accounts import Fixture, sign_in
from memory_platform.tests.test_store import event

SECRET = 'zq7frase9x'  # no stemmer changes it and nothing else in the fixtures holds it
OTHER = 'limpia4texto'
REASON = 'A person asked for it'
MODEL = 'synthetic-embedding'
ANSWERS = SimpleNamespace(ollama_url='http://synthetic.invalid', llm_model='synthetic-model', provider_timeout=5, corpus_answer_enabled=True)


class Provider:
    async def answer(self, messages, sources, limits):
        return {'answer': 'The answer repeats ' + ', '.join(source['content'] for source in sources), 'citations': [{'ref': sources[0]['ref'], 'quote': sources[0]['content'][:20]}], 'input_tokens': 10, 'output_tokens': 5}


def text(word, **payload):
    return {'title': f'Title {word}', 'content': f'Content with {word} inside', 'source': {'uri': f'fixture://{word}'}, 'tags': [f'tag-{word}'], 'category': word, 'evidence': [f'fixture://{word}'], **payload}


def document(word, **changes):
    content = f'Document with {word} inside'
    return {'document_id': str(uuid.uuid4()), 'version': 1, 'title': f'Document {word}', 'content': content, 'source': {'uri': f'fixture://{word}', 'sha256': hashlib.sha256(content.encode()).hexdigest()},
            'validation': {'status': 'validated', 'evidence': [f'fixture://{word}'], 'validated_by': 'fixture'}, **changes}


class ErasureFixture(Fixture):
    def setUp(self):
        super().setUp()
        self.store = Store(self.dsn, embedding_enabled=True)
        self.store.extraction_enabled = True
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'full', 'temporal_projection': True})
        self.agent, self.team = AgentStore(self.store), ExtendedStore(self.store)
        self.answers = CorpusAnswers(self.store, ANSWERS, Provider())

    def sql(self, query, *params):
        with self.store.transaction() as c:
            cursor = c.execute(query, params or None)
            return cursor.fetchall() if cursor.description else None

    def ingest(self, word, item=None, version=1, **changes):
        value = event('p1', generate=False, item_id=item or str(uuid.uuid4()), version=version, payload=text(word))
        value.update(changes)
        return value, self.store.ingest_event(self.admin, value)

    def running(self, item, destination, version=1, fence=5):
        job = self.sql('SELECT * FROM memory.jobs WHERE item_id=%s AND destination=%s AND version=%s', item, destination, version)[0]
        self.sql("UPDATE memory.jobs SET state='running',fence=%s,attempts=1,lease_until=clock_timestamp()+interval '10 minutes' WHERE id=%s", fence, job['id'])
        return job

    def embed(self, item, version=1):
        job = self.running(item, 'embed', version)
        table, column = ('documents', 'body') if job['resource_type'] == 'document' else ('memory_items', 'payload')
        source = self.sql(f'SELECT {column} AS value FROM memory.{table} WHERE id=%s', item)[0]['value']
        whole = embedding_text(source['title'], source['content'])
        self.assertTrue(self.store.complete_job(job['id'], 5, {'vector': [1.0, 0.5], 'model': MODEL, 'verified': True, 'canonical_hash': job['canonical_hash'],
                                                               'chunks': [{'ordinal': 0, 'char_start': 0, 'char_end': len(whole), 'vector': [1.0, 0.5]}]}))

    @staticmethod
    def extraction(word):
        return {'payload': {'title': f'Extracted {word}', 'content': f'Content with {word} inside', 'validation_status': 'unverified',
                            'facts': [{'subject': word, 'predicate': 'is', 'object': 'inside', 'evidence_quote': f'Content with {word} inside'}]},
                'model': 'synthetic-model', 'prompt_version': 'fixture-v1', 'status': 'extracted', 'input_hash': digest(word)}

    def extract(self, item, word, version=1):
        """The memory the worker makes from one, with its vectors."""
        job = self.running(item, 'extract', version)
        self.assertTrue(self.store.complete_job(job['id'], 5, self.extraction(word)))
        child = self.sql('SELECT id,version FROM memory.memory_items WHERE parent_item_id=%s', item)[0]
        self.embed(child['id'], child['version'])
        return child['id']

    def corpus(self, name, question='content'):
        """A knowledge collection of the whole project, with a question and a generated answer."""
        self.agent.build_corpus(self.admin, 'p1', name)
        primed = self.agent.prime_corpus(self.admin, 'p1', name)
        self.agent.query_corpus(self.admin, 'p1', name, question)
        answer = asyncio.run(self.answers.answer(self.admin, 'p1', name, question, 'request-' + name, primed['session_id'], primed['version']))
        self.assertEqual(answer['status'], 'completed')
        return primed

    def dump(self):
        """Every row of every table of the schema, as PostgreSQL writes it."""
        found = {}
        for table in [row['name'] for row in self.sql("SELECT table_name AS name FROM information_schema.tables WHERE table_schema='memory' AND table_type='BASE TABLE' ORDER BY 1")]:
            found[table] = [row['line'] for row in self.sql(f'SELECT t::text AS line FROM memory.{table} t ORDER BY 1')]
        return found

    def tables_with(self, *needles):
        return sorted(table for table, rows in self.dump().items() if any(needle in row.lower() for row in rows for needle in needles))

    def hashes(self, *items):
        """What identifies the content of these memories or documents, before erasing them."""
        found = {row['h'] for item in items for row in self.sql("""SELECT canonical_hash AS h FROM memory.item_versions WHERE item_id=%(i)s UNION SELECT canonical_hash FROM memory.memory_items WHERE id=%(i)s
            UNION SELECT canonical_hash FROM memory.documents WHERE id=%(i)s UNION SELECT canonical_hash FROM memory.document_versions WHERE document_id=%(i)s
            UNION SELECT canonical_hash FROM memory.events WHERE body->>'item_id'=%(i)s UNION SELECT receipt->>'capture_hash' FROM memory.events WHERE body->>'item_id'=%(i)s""".replace('%(i)s', "'" + item + "'"))}
        return sorted(found - {None})

    def assert_gone(self, *hashes):
        self.assertEqual(self.tables_with(SECRET, *hashes), [])
        if shutil.which('pg_dump'):  # the whole database, large objects and definitions included
            output = subprocess.run(['pg_dump', '--dbname', self.dsn], check=True, capture_output=True).stdout.decode().lower()
            for needle in (SECRET, *hashes):
                self.assertNotIn(needle, output)

    def run_command(self, *argv):
        settings = Mock(dsn=self.dsn, project_maps={}, invite_ttl=259200)
        out, err = io.StringIO(), io.StringIO()
        with patch('memory_platform.admin.Settings.from_env', return_value=settings), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                main(['erase-text', *argv])
            except SystemExit as exit:
                self.assertEqual(out.getvalue(), '')
                return err.getvalue() if exit.code == 2 else exit.code
        return json.loads(out.getvalue())

    def erase(self, *argv):
        """The rehearsal changes nothing and announces exactly what the erasure does."""
        before = self.dump()
        rehearsal = self.run_command(*argv)
        self.assertEqual(rehearsal['status'], 'dry_run')
        self.assertEqual(self.dump(), before)
        self.assertNotIn(SECRET, json.dumps(rehearsal))
        done = self.run_command(*argv, '--confirm', '--as', 'root-user', '--reason', REASON)
        self.assertEqual(done, {**rehearsal, 'status': 'erased'})
        return done

    def audited(self):
        return [json.loads(row['resource_id']) for row in self.sql("SELECT resource_id FROM memory.audit_events WHERE action='text.erased' ORDER BY id")]


class InventoryTests(ErasureFixture):
    def test_every_column_that_can_hold_text_is_classified(self):
        """A migration that adds a text or JSON column fails here until somebody says what `erase-text` does with it."""
        self.maxDiff, found = None, {}
        for row in self.sql("SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='memory'"):
            if row['data_type'] not in erasure_schema.HARMLESS_TYPES:
                found.setdefault(row['table_name'], set()).add(row['column_name'])
        self.assertEqual({table: sorted(columns) for table, columns in found.items()}, {table: sorted(columns) for table, columns in erasure_schema.COLUMNS.items()})

    def test_a_new_text_column_would_be_noticed(self):
        self.sql('ALTER TABLE memory.events ADD COLUMN note text')
        with self.assertRaises(AssertionError):
            self.test_every_column_that_can_hold_text_is_classified()

    def test_every_table_with_text_or_its_hash_has_a_step(self):
        kinds = {erasure_schema.TEXT, erasure_schema.HASH}
        needed = {table for table, columns in erasure_schema.COLUMNS.items() if kinds & set(columns.values())}
        stepped = {step.table for step in erasure.STEPS['project']}
        self.assertEqual(needed - stepped, set())
        by_memory = {step.table for step in erasure.STEPS['memory']} | {step.table for step in erasure.STEPS['document']}
        self.assertEqual(stepped - by_memory, set(erasure_schema.PROJECT_ONLY) - {'agent_corpora'})  # of a corpus a memory only takes the hashes

    def test_there_is_no_other_table_nor_view_nor_schema_with_data(self):
        self.assertEqual(self.sql("SELECT table_schema,table_name FROM information_schema.tables WHERE table_schema NOT IN ('memory','pg_catalog','information_schema')"), [])
        self.assertEqual(self.sql("SELECT relname FROM pg_class WHERE relkind IN ('m','v') AND relnamespace='memory'::regnamespace"), [])


class EraseTests(ErasureFixture):
    def test_a_whole_memory_leaves_no_trace_of_its_text(self):
        """The decisive one: the text is everywhere it can be, and then nowhere."""
        clean, _ = self.ingest(OTHER)
        self.embed(clean['item_id'])
        first, receipt = self.ingest(SECRET, generate=True)
        item = first['item_id']
        child = self.extract(item, SECRET)
        self.embed(item)
        self.corpus('all')
        self.ingest(SECRET, item, 2)
        hashes = self.hashes(item, child)
        self.assertEqual(self.tables_with(SECRET), ['agent_corpus_queries', 'corpus_answers', 'events', 'item_versions', 'memory_items', 'projection_receipts'])
        done = self.erase('--project', 'p1', '--memory', item)
        self.assert_gone(*hashes)
        self.assertEqual({row['id']: row['versions'] for row in done['memories']}, {item: [1, 2], child: [1]})
        self.assertTrue(all(row['withdrawn'] for row in done['memories']))
        self.assertEqual(done['erased_whole'], {'agent_corpus_queries': 1, 'corpus_answers': 1})
        self.assertEqual({row['id'] for row in self.sql('SELECT id FROM memory.events WHERE erased_at IS NOT NULL')} >= {first['event_id']}, True)
        self.assertEqual(self.sql("SELECT count(*) AS n FROM memory.embeddings WHERE item_id=ANY(%s)", [item, child])[0]['n'], 0)
        self.assertEqual(self.sql("SELECT count(*) AS n FROM memory.embedding_chunks WHERE item_id=ANY(%s)", [item, child])[0]['n'], 0)
        # What is not of that memory stays as it was.
        self.assertEqual(self.store.get_item(self.admin, 'p1', clean['item_id'])['payload']['content'], text(OTHER)['content'])
        self.assertEqual(self.sql('SELECT count(*) AS n FROM memory.embeddings WHERE item_id=%s', clean['item_id'])[0]['n'], 1)
        self.assertEqual(self.run_command('--project', 'p1', '--memory', item)['status'], 'nothing_to_erase')
        with self.psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute(done['vacuum'])  # the order it gives is a valid one

    def test_only_an_old_version_and_the_memory_goes_on(self):
        first, _ = self.ingest(SECRET)
        item = first['item_id']
        self.embed(item)
        self.ingest(OTHER, item, 2)
        self.embed(item, 2)
        hashes = [self.sql('SELECT canonical_hash FROM memory.item_versions WHERE item_id=%s AND version=1', item)[0]['canonical_hash']]
        done = self.erase('--project', 'p1', '--memory', item, '--version', '1')
        self.assert_gone(*hashes)
        self.assertEqual((done['memories'][0]['withdrawn'], done['not_included']['versions']), (False, [2]))
        self.assertEqual(self.store.get_item(self.admin, 'p1', item)['version'], 2)
        self.assertEqual(self.sql('SELECT version FROM memory.embeddings WHERE item_id=%s', item), [{'version': 2}])
        self.ingest(OTHER, item, 3)  # it still takes new versions

    def test_the_current_version_withdraws_the_memory_and_keeps_the_others(self):
        first, _ = self.ingest(OTHER)
        item = first['item_id']
        self.ingest(SECRET, item, 2)
        done = self.erase('--project', 'p1', '--memory', item, '--version', '2')
        self.assert_gone()
        self.assertEqual((done['memories'][0]['withdrawn'], done['not_included']['versions']), (True, [1]))
        with self.assertRaises(NotFound):
            self.store.get_item(self.admin, 'p1', item)

    def test_an_event_is_the_version_it_wrote(self):
        first, _ = self.ingest(OTHER)
        second, _ = self.ingest(SECRET, first['item_id'], 2)
        done = self.erase('--event', second['event_id'])
        self.assert_gone()
        self.assertEqual((done['events'], done['target']['version']), ([second['event_id']], 2))
        self.assertIsNone(self.sql('SELECT erased_at FROM memory.events WHERE id=%s', first['event_id'])[0]['erased_at'])

    def test_what_was_extracted_from_a_later_version_stays(self):
        first, _ = self.ingest(SECRET, generate=True)
        item = first['item_id']
        child = self.extract(item, SECRET)
        self.ingest(OTHER, item, 2, generate=True)
        self.extract(item, OTHER, 2)
        self.erase('--project', 'p1', '--memory', item, '--version', '1')
        self.assert_gone()
        self.assertIn(OTHER, self.store.get_item(self.admin, 'p1', child)['payload']['content'])

    def test_a_document(self):
        value = document(SECRET)
        self.store.publish_document(self.admin, 'p1', value)
        self.embed(value['document_id'])
        hashes = self.hashes(value['document_id'])
        done = self.erase('--project', 'p1', '--document', value['document_id'])
        self.assert_gone(*hashes, value['source']['sha256'])
        self.assertEqual(done['documents'], [{'id': value['document_id'], 'versions': [1]}])
        with self.assertRaisesRegex(NotFound, 'erased'):
            self.store.get_document(self.admin, 'p1', value['document_id'])
        again = self.store.publish_document(self.admin, 'p1', value)
        self.assertEqual((again['status'], again['erased'], again['jobs']), ('accepted', True, []))
        with self.assertRaises(Conflict):
            self.store.publish_document(self.admin, 'p1', dict(value, version=2))
        content_manifest(self.store)
        self.assert_gone(*hashes)

    def test_a_whole_project(self):
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Other'})
        self.store.set_policy(self.admin, 'p2', {'capture_mode': 'full', 'temporal_projection': True})
        kept = event('p2', generate=False, payload=text('ajena'))
        self.store.ingest_event(self.admin, kept)
        self.sql("UPDATE memory.projects SET title=%s WHERE id='p1'", f'Project {SECRET}')
        first, _ = self.ingest(SECRET, generate=True)
        self.extract(first['item_id'], SECRET)
        self.embed(first['item_id'])
        self.store.publish_document(self.admin, 'p1', document(SECRET))
        self.agent.build_corpus(self.admin, 'p1', f'corpus {SECRET}', f'about {SECRET}', query=SECRET)
        self.corpus('all', SECRET)
        own, team = str(uuid.uuid4()), str(uuid.uuid4())
        fields = {'task': f'Task {SECRET}', 'status': 'doing'}
        mine = self.agent.work_write(self.admin, 'p1', f'list {SECRET}', fields, own)
        ours = self.team.team_write(self.admin, 'p1', f'team {SECRET}', fields, team)
        self.sql('UPDATE memory.team_work_lists SET updated_credential=%s::jsonb', json.dumps({'name': f'key {SECRET}'}))
        hashes = [mine['hash'], ours['hash'], *self.hashes(first['item_id'])]
        for table, columns in erasure_schema.COLUMNS.items():  # the fixture fills everything the inventory says there is, or the check below would prove little
            for column in [name for name, kind in columns.items() if kind == erasure_schema.TEXT]:
                holds = 'true' if 'embedding' in table else f"{column}::text LIKE '%{SECRET}%'"
                self.assertTrue(self.sql(f'SELECT 1 FROM memory.{table} WHERE {column} IS NOT NULL AND {holds} LIMIT 1'), (table, column))
        done = self.erase('--project', 'p1', '--whole-project')
        self.assert_gone(*hashes)
        self.assertEqual(self.store.get_item(self.admin, 'p2', kept['item_id'])['payload']['content'], text('ajena')['content'])
        self.assertTrue({'projects', 'agent_work_lists', 'team_work_entries', 'documents'} <= set(done['rows']))
        # The requests already made are recognised and store nothing.
        for write, name, request in ((self.agent.work_write, 'list', own), (self.team.team_write, 'team', team)):
            receipt = write(self.admin, 'p1', f'{name} {SECRET}', fields, request)
            self.assertEqual((receipt['erased'], receipt['request_id']), (True, request))
        self.assertTrue(self.store.ingest_event(self.admin, first)['erased'])
        self.assert_gone(*hashes)
        self.assertEqual((self.agent.work_read(self.admin, 'p1')['lists'], self.team.team_read(self.admin, 'p1')['lists']), ([], []))
        self.ingest(OTHER)  # and the project goes on
        self.agent.work_write(self.admin, 'p1', 'new', {'task': 'Go on'}, str(uuid.uuid4()))
        self.assertEqual(self.run_command('--project', 'p1', '--whole-project')['status'], 'dry_run')


class RetryTests(ErasureFixture):
    def erased(self, **changes):
        value, receipt = self.ingest(SECRET, **changes)
        self.erase('--project', 'p1', '--memory', value['item_id'])
        return value, receipt

    def test_the_same_event_again_is_accepted_and_not_stored(self):
        value, receipt = self.erased()
        before = self.dump()
        again = self.store.ingest_event(self.admin, value)
        self.assertEqual(again, {'event_id': value['event_id'], 'item_id': value['item_id'], 'version': 1, 'status': 'accepted', 'jobs': receipt['jobs'], 'erased': True})
        other = self.store.ingest_event(self.admin, dict(value, payload=text(SECRET, title='Another content')))
        self.assertEqual(other, again)
        self.assertEqual(self.dump(), before)
        self.assertEqual(self.store.get_event_receipt(self.admin, value['event_id']), again)

    def test_an_automatic_capture_gets_the_hash_it_sent(self):
        payload = {'title': 'Capture', 'content': f'Captured {SECRET}', 'tags': ['capture:full']}
        fingerprint = digest({'project': 'p1', 'runtime': 'fixture', 'session': 'synthetic-session', 'event': 'PostToolUse', 'payload': payload})
        value = event('p1', generate=False, payload=payload, capture={'hook_event': 'PostToolUse', 'mode': 'full', 'fingerprint': fingerprint})
        first = self.store.ingest_event(self.admin, value)
        self.erase('--event', value['event_id'])
        self.assert_gone(fingerprint)
        again = self.store.ingest_event(self.admin, value)
        self.assertEqual((again['capture_hash'], again['erased'], again['status']), (first['capture_hash'], True, 'accepted'))
        self.assert_gone(fingerprint)

    def test_a_new_version_of_what_was_erased_is_refused(self):
        value, _ = self.erased()
        with self.assertRaises(Conflict):
            self.ingest(SECRET, value['item_id'], 2)
        self.assert_gone()

    def test_nobody_else_learns_that_it_existed(self):
        value, _ = self.erased()
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Other'})
        with self.assertRaises(NotFound):
            self.store.ingest_event(self.admin, dict(value, project_id='p2'))
        ana = sign_in(self.auth, 'ana')['actor']
        with self.assertRaises(MemoryError):
            self.store.ingest_event(ana, value)

    def test_the_pruning_of_events_keeps_its_identifier(self):
        value, _ = self.erased()
        kept, _ = self.ingest(OTHER)
        self.sql("UPDATE memory.events SET created_at=clock_timestamp()-interval '900 days'")
        prune_tables(self.store, {**dict.fromkeys(RETENTION_TABLES), 'events': 30})
        self.assertEqual([row['id'] for row in self.sql('SELECT id FROM memory.events')], [value['event_id']])
        self.assertTrue(self.store.ingest_event(self.admin, value)['erased'])


class QueueTests(ErasureFixture):
    def test_queued_running_and_reprocessed_jobs_do_not_bring_it_back(self):
        value, receipt = self.ingest(SECRET, generate=True)
        job = self.running(value['item_id'], 'extract')
        waiting = self.sql("SELECT id FROM memory.jobs WHERE item_id=%s AND destination='embed'", value['item_id'])[0]['id']
        self.erase('--project', 'p1', '--memory', value['item_id'])
        self.assertFalse(self.store.complete_job(job['id'], 5, self.extraction(SECRET)))
        self.assertFalse(self.store.fail_job(job['id'], 5, 'provider_error'))
        self.assertIsNone(self.store.claim_job('worker'))
        for retried in (job['id'], waiting):
            with contextlib.suppress(MemoryError):
                self.store.retry_job(self.admin, retried)
        self.assertIsNone(self.store.claim_job('worker'))
        reprocess_extraction(self.store, self.admin, 'p1')
        self.assertIsNone(self.store.claim_job('worker'))
        self.assert_gone()
        self.assertEqual({row['state'] for row in self.sql('SELECT state FROM memory.jobs WHERE item_id=%s', value['item_id'])}, {'failed'})

    def test_the_backfill_of_vectors_finds_nothing_to_do(self):
        from memory_platform.admin import backfill_chunks
        value, _ = self.ingest(SECRET)
        self.embed(value['item_id'])
        self.erase('--project', 'p1', '--memory', value['item_id'])
        self.assertEqual(backfill_chunks(self.store, MODEL)['enqueued'], 0)

    def test_an_extracted_memory_erased_alone_is_not_extracted_again(self):
        value, _ = self.ingest(OTHER, generate=True)
        child = self.extract(value['item_id'], OTHER)
        done = self.erase('--project', 'p1', '--memory', child)
        self.assertEqual(done['not_included']['extracted_from'], value['item_id'])
        self.ingest(OTHER, value['item_id'], 2, generate=True)
        job = self.running(value['item_id'], 'extract', 2)
        self.assertFalse(self.store.complete_job(job['id'], 5, self.extraction(OTHER)))
        self.assertTrue(self.sql('SELECT deleted FROM memory.memory_items WHERE id=%s', child)[0]['deleted'])


class RaceTests(ErasureFixture):
    """The other writer holds its locks; the erasure (or the writer) waits for them and nothing survives, whoever is first."""
    def waiting(self, n=1):
        for _ in range(300):
            if self.sql("SELECT count(*) AS n FROM pg_stat_activity WHERE datname=current_database() AND wait_event_type='Lock'")[0]['n'] >= n:
                return
            threading.Event().wait(0.05)
        self.fail('nobody waited for a lock')

    def start(self, call):
        outcome = {}
        def run():
            try:
                outcome['result'] = call()
            except Exception as error:
                outcome['error'] = error
        thread = threading.Thread(target=run)
        thread.start()
        return thread, outcome

    def eraser(self, item):
        return lambda: erasure.erase(self.store, {'kind': 'memory', 'project_id': 'p1', 'id': item, 'version': None}, self.admin, REASON)

    def test_the_worker_ends_an_extraction_while_the_erasure_waits(self):
        value, _ = self.ingest(SECRET, generate=True)
        item = value['item_id']
        job = self.running(item, 'extract')
        real, inside, go = self.store._materialize_extract, threading.Event(), threading.Event()
        def slow(*args, **kwargs):
            inside.set()
            go.wait(30)
            return real(*args, **kwargs)
        with patch.object(self.store, '_materialize_extract', slow):
            worker, worked = self.start(lambda: self.store.complete_job(job['id'], 5, self.extraction(SECRET)))
            self.assertTrue(inside.wait(30))
            eraser, erased = self.start(self.eraser(item))
            self.waiting()
            go.set()
            worker.join(60)
            eraser.join(60)
        self.assertEqual(worked, {'result': True})
        self.assertEqual(erased['result']['status'], 'erased', erased)
        self.assertEqual(len(erased['result']['memories']), 2)  # what the worker made meanwhile goes as well
        self.assert_gone()

    def test_a_correction_that_is_being_written(self):
        value, _ = self.ingest(SECRET)
        item = value['item_id']
        with self.store.transaction() as c:  # the correction holds the project as every ingestion does
            c.execute("SELECT 1 FROM memory.projects WHERE id='p1' FOR SHARE")
            eraser, erased = self.start(self.eraser(item))
            self.waiting()
        eraser.join(60)
        self.assertEqual(erased['result']['status'], 'erased', erased)
        real, inside, go = erasure._counts, threading.Event(), threading.Event()
        value, _ = self.ingest(SECRET)
        item = value['item_id']
        def slow(c, plan):
            inside.set()
            go.wait(30)
            return real(c, plan)
        with patch.object(erasure, '_counts', slow):
            eraser, erased = self.start(self.eraser(item))
            self.assertTrue(inside.wait(30))
            writer, written = self.start(lambda: self.ingest(SECRET, item, 2))
            self.waiting()
            go.set()
            eraser.join(60)
            writer.join(60)
        self.assertEqual(erased['result']['status'], 'erased', erased)
        self.assertIsInstance(written.get('error'), Conflict, written)
        self.assert_gone()

    def test_many_corrections_and_erasures_at_once_never_leave_the_text(self):
        for _ in range(4):
            value, _ = self.ingest(SECRET, generate=True)
            item = value['item_id']
            job = self.running(item, 'extract')
            threads = [self.start(call) for call in (self.eraser(item), lambda: self.ingest(SECRET, item, 2), lambda: self.store.complete_job(job['id'], 5, self.extraction(SECRET)), self.eraser(item),
                                                     lambda: self.store.ingest_event(self.admin, value))]
            for thread, _ in threads:
                thread.join(60)
            for _, outcome in threads:
                self.assertTrue('result' in outcome or isinstance(outcome['error'], MemoryError), outcome)
            # A correction that was already queued may be first: then it is one of the versions erased. It can never be after.
            self.assertEqual(self.tables_with(SECRET), [])

    def test_an_answer_that_the_model_was_writing_is_not_stored(self):
        for whole in (False, True):
            value, _ = self.ingest(SECRET)
            name = f'corpus-{whole}'
            self.agent.build_corpus(self.admin, 'p1', name)
            primed = self.agent.prime_corpus(self.admin, 'p1', name)
            target = {'kind': 'project', 'project_id': 'p1'} if whole else {'kind': 'memory', 'project_id': 'p1', 'id': value['item_id'], 'version': None}
            class Slow(Provider):
                async def answer(provider, messages, sources, limits):
                    self.assertIn(SECRET, sources[0]['content'])
                    await asyncio.to_thread(erasure.erase, self.store, target, self.admin, REASON)
                    return await super().answer(messages, sources, limits)
            service = CorpusAnswers(self.store, ANSWERS, Slow())
            with self.assertRaises(MemoryError):
                asyncio.run(service.answer(self.admin, 'p1', name, 'content', f'request-{whole}', primed['session_id'], primed['version']))
            self.assert_gone()

    def test_a_document_that_is_being_published(self):
        paper = document(SECRET)
        self.store.publish_document(self.admin, 'p1', paper)
        target = {'kind': 'document', 'project_id': 'p1', 'id': paper['document_id']}
        with self.store.transaction() as c:  # a publication holds the row of its document
            c.execute('SELECT 1 FROM memory.documents WHERE id=%s FOR UPDATE', (paper['document_id'],))
            c.execute('INSERT INTO memory.document_versions(project_id,document_id,version,canonical_hash,body) SELECT project_id,document_id,2,canonical_hash,body FROM memory.document_versions WHERE document_id=%s', (paper['document_id'],))
            c.execute('UPDATE memory.documents SET version=2 WHERE id=%s', (paper['document_id'],))
            eraser, erased = self.start(lambda: erasure.erase(self.store, target, self.admin, REASON))
            self.waiting()
        eraser.join(60)
        self.assertEqual(erased['result']['documents'], [{'id': paper['document_id'], 'versions': [1, 2]}], erased)
        self.assert_gone()

    def test_a_busy_database_changes_nothing(self):
        value, _ = self.ingest(SECRET)
        before = self.dump()
        with patch.object(erasure, 'LOCK_TIMEOUT', '200ms'), self.store.transaction() as c:
            c.execute("SELECT 1 FROM memory.projects WHERE id='p1' FOR SHARE")
            with self.assertRaises(MemoryError) as caught:
                self.eraser(value['item_id'])()
        self.assertEqual(caught.exception.code, 'erase_busy')
        self.assertEqual(self.dump(), before)

    def test_a_step_that_leaves_something_undoes_everything(self):
        value, _ = self.ingest(SECRET)
        before = self.dump()
        steps = [step for step in erasure.STEPS['memory']]
        broken = erasure.Step('item_versions', 't.project_id=%(project)s', 'version=t.version')
        with patch.dict(erasure.STEPS, {'memory': [*steps, broken]}), self.assertRaises(RuntimeError):
            self.eraser(value['item_id'])()
        self.assertEqual(self.dump(), before)


class ReadTests(ErasureFixture):
    def test_every_reading_of_an_erased_memory_works_and_says_so(self):
        first, _ = self.ingest(OTHER)
        item = first['item_id']
        self.ingest(SECRET, item, 2)
        self.ingest(OTHER, item, 3)
        whole, receipt = self.ingest(SECRET, generate=True)
        self.extract(whole['item_id'], SECRET)
        paper = document(SECRET)
        self.store.publish_document(self.admin, 'p1', paper)
        self.agent.build_corpus(self.admin, 'p1', 'all')
        primed = self.agent.prime_corpus(self.admin, 'p1', 'all')
        asyncio.run(self.answers.answer(self.admin, 'p1', 'all', 'content', 'request-1', primed['session_id'], primed['version']))
        self.erase('--project', 'p1', '--memory', item, '--version', '2')
        self.erase('--project', 'p1', '--memory', whole['item_id'])
        self.erase('--project', 'p1', '--document', paper['document_id'])
        client = TestClient(create_app(Settings(self.dsn, allowed_origins=('https://memory.example',), mount_mcp=False), store=self.store), raise_server_exceptions=False)
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        key = self.store.create_key(sign_in(self.auth, 'root-user')['actor'], {'name': 'reader', 'project_ids': ['p1'], 'scopes': ['read', 'write']})
        headers = {'Authorization': 'Bearer ' + key['token']}
        seen = {}
        def get(path, expected=200, **params):
            response = client.get(path, params=params, headers=headers)
            self.assertEqual(response.status_code, expected, (path, response.text))
            self.assertNotIn(SECRET, response.text)
            seen[path] = response
            return response.json() if response.headers['content-type'].startswith('application/json') else None
        def post(path, body, expected=200):
            response = client.post(path, json=body, headers=headers)
            self.assertEqual(response.status_code, expected, (path, response.text))
            self.assertNotIn(SECRET, response.text)
            return response.json()
        for path in ('/v1/notes', '/v1/history', '/v1/sessions', '/v1/jobs', '/v1/observations', '/v1/rules', '/v1/activity-log'):
            get(path, project_id='p1')
        for path in ('/v1/history', '/v1/observations', '/v1/notes'):
            found = client.get(path, params={'project_id': 'p1', 'q': SECRET}, headers=headers)
            self.assertEqual((found.status_code, found.json()['items']), (200, []), path)  # the answer repeats the question
        self.assertIn(erasure.TITLE, seen['/v1/activity-log'].text + client.get('/v1/history', params={'project_id': 'p1'}, headers=headers).text)
        get('/v1/activity', project_id='p1')
        get('/v1/overview')
        get('/v1/stats', project_id='p1')
        get('/v1/projects/p1/manifest')
        get('/v1/projects/p1/corpora')
        get('/v1/projects/p1/observations/search', query=SECRET)
        get('/v1/projects/p1/observations/context')
        get('/v1/tool-uses', project_id='p1')
        self.assertTrue(get('/v1/events/' + whole['event_id'])['erased'])
        get(f"/v1/projects/p1/events/{whole['event_id']}/status")
        for job in receipt['jobs']:
            get('/v1/jobs/' + job)
        versions = get(f'/v1/notes/{item}/versions', project_id='p1')
        self.assertIn(erasure.TITLE, json.dumps(versions, ensure_ascii=False))
        gone = get(f"/v1/notes/{whole['item_id']}/versions", 404, project_id='p1')
        self.assertIn('erased', json.dumps(gone))
        get('/v1/projects/p1/documents/' + paper['document_id'])
        for path in ('/v1/search', '/v1/context', '/v1/graph'):
            post(path, {'project_ids': ['p1'], 'q': 'content', 'semantic': False} if path != '/v1/graph' else {'project_ids': ['p1'], 'q': 'content'})
        self.assertEqual(client.post('/v1/search', json={'project_ids': ['p1'], 'q': SECRET, 'semantic': False}, headers=headers).json()['items'], [])
        post('/v1/timeline', {'project_ids': ['p1']})
        for ref in (f"episodic:p1:{whole['item_id']}:1", f"documental:p1:{paper['document_id']}:1"):
            self.assertIn('erased this text', json.dumps(post('/v1/details', {'refs': [ref]}, 404)))
        post('/v1/details', {'refs': [f'episodic:p1:{item}:2']}, 409)  # an old version, as always
        get('/v1/sessions/synthetic-session/summary', project_id='p1')
        post('/v1/projects/p1/observations/get', {'ids': [whole['item_id'], item]})
        native = self.store.native_history(self.admin, 'p1', limit=20)
        self.assertNotIn(SECRET, json.dumps(native, default=str))
        for name in ('get_item', 'get_document'):
            with self.assertRaisesRegex(NotFound, 'An administrator erased this text'):
                getattr(self.store, name)(self.admin, 'p1', whole['item_id'] if name == 'get_item' else paper['document_id'])
        answer = self.sql('SELECT state,question,result FROM memory.corpus_answers')
        self.assertEqual(answer, [{'state': 'invalidated', 'question': '', 'result': None}])
        rebuilt = self.agent.rebuild_corpus(self.admin, 'p1', 'all', force=True)
        self.assertEqual(rebuilt['count'], 1)
        with contextlib.suppress(MemoryError):
            asyncio.run(self.answers.answer(self.admin, 'p1', 'all', 'content', 'request-1', primed['session_id'], primed['version']))
        self.assert_gone()

    def test_a_memory_that_was_only_withdrawn_says_nothing_new(self):
        value, _ = self.ingest(OTHER)
        self.ingest(OTHER, value['item_id'], 2, event_type='delete')
        with self.assertRaises(NotFound) as caught:
            self.store.get_item(self.admin, 'p1', value['item_id'])
        self.assertNotIn('erased', str(caught.exception))
        self.assertNotIn('erased', json.dumps(self.run_command('--project', 'p1', '--memory', value['item_id'])['memories']))


class UpgradeTests(ErasureFixture):
    def test_a_database_of_090_keeps_every_row_and_its_texts_can_be_erased(self):
        """Release 0.9.0 ends at version 20: the same schema without the three marks."""
        value, _ = self.ingest(SECRET, generate=True)
        self.extract(value['item_id'], SECRET)
        paper = document(SECRET)
        self.store.publish_document(self.admin, 'p1', paper)
        for table in ('events', 'memory_items', 'documents'):
            self.sql(f'ALTER TABLE memory.{table} DROP COLUMN erased_at')
        self.sql('DELETE FROM memory.schema_versions WHERE version=21')
        def rows():
            found = {}
            for table in erasure_schema.COLUMNS:
                found[table] = [{k: v for k, v in row['line'].items() if k != 'erased_at'} for row in self.sql(f'SELECT to_jsonb(t) AS line FROM memory.{table} t ORDER BY to_jsonb(t)::text')]
                found[table].sort(key=lambda row: json.dumps(row, sort_keys=True))
            return found
        before = rows()
        self.store.migrate()
        self.assertEqual(rows(), before)
        self.assertEqual(self.sql('SELECT max(version) AS v,count(*) AS n FROM memory.schema_versions'), [{'v': 21, 'n': 21}])
        self.erase('--project', 'p1', '--memory', value['item_id'])
        self.erase('--project', 'p1', '--document', paper['document_id'])
        self.assert_gone()


class CommandTests(ErasureFixture):
    def test_the_audit_says_who_what_and_why_but_not_the_text(self):
        value, _ = self.ingest(SECRET)
        hashes = self.hashes(value['item_id'])
        done = self.erase('--project', 'p1', '--memory', value['item_id'])
        row = self.sql("SELECT actor_id,project_id,happened_at FROM memory.audit_events WHERE action='text.erased'")
        self.assertEqual([(found['actor_id'], found['project_id']) for found in row], [(self.admin['id'], 'p1')])
        self.assertEqual(self.audited(), [{'target': done['target'], 'rows': done['rows'], 'reason': REASON, 'events': [value['event_id']], 'memories': done['memories']}])
        self.assertNotRegex(json.dumps(self.audited()), '|'.join([SECRET, *hashes, '[0-9a-f]{64}']))

    def test_without_what_it_needs_nothing_is_erased(self):
        value, _ = self.ingest(SECRET)
        item, before = value['item_id'], self.dump()
        confirm = ('--project', 'p1', '--memory', item, '--confirm')
        for argv, expected in ((confirm, '--confirm needs'), ((*confirm, '--as', 'root-user'), '--confirm needs'), (('--memory', item), '--project is needed'), (('--project', 'p1'), 'required'),
                               (('--project', 'p1', '--whole-project', '--version', '1'), '--version only'), (('--project', 'p1', '--memory', item, '--whole-project'), 'not allowed'),
                               ((*confirm, '--as', 'ana', '--reason', REASON), 'operator'), ((*confirm, '--as', 'nobody', '--reason', REASON), 'operator_unknown'),
                               ((*confirm, '--as', 'root-user', '--reason', 'x'), 'invalid_reason'), ((*confirm, '--as', 'root-user', '--reason', 'it was password=' + 'Hunter2Hunter2'), 'invalid_reason'),
                               (('--project', 'p1', '--memory', 'not-an-id'), 'invalid_id'), (('--project', 'p1', '--memory', str(uuid.uuid4())), 'not_found'),
                               (('--project', 'p1', '--memory', item, '--version', '7'), 'not_found'), (('--project', 'nope', '--memory', item), 'not_found'), (('--project', 'nope', '--whole-project'), 'not_found'),
                               (('--event', str(uuid.uuid4())), 'not_found'), (('--project', 'p2', '--event', value['event_id']), 'not_found')):
            with self.subTest(argv=argv):
                self.assertIn(expected, str(self.run_command(*argv)))
        self.assertEqual(self.dump(), before)
        self.assertEqual(self.audited(), [])

    def test_a_second_run_changes_nothing_and_leaves_no_second_audit(self):
        value, _ = self.ingest(SECRET)
        self.erase('--project', 'p1', '--memory', value['item_id'])
        before = self.dump()
        again = self.run_command('--project', 'p1', '--memory', value['item_id'], '--confirm', '--as', 'root-user', '--reason', REASON)
        self.assertEqual((again['status'], again['rows']), ('nothing_to_erase', {}))
        self.assertEqual(self.dump(), before)


if __name__ == '__main__':
    unittest.main()
