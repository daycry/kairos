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
from psycopg.conninfo import make_conninfo

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import erasure, erasure_schema, observability, trash
from memory_platform.admin import RETENTION_TABLES, content_manifest, main, prune_tables
from memory_platform.agent_store import AgentStore
from memory_platform.app import create_app
from memory_platform.chunking import embedding_text
from memory_platform.config import Settings
from memory_platform.corpus_answers import CorpusAnswers
from memory_platform.errors import STORE_TIMEOUT_MESSAGE, Conflict, MemoryError, NotFound, public_store_failure
from memory_platform.extended_store import ExtendedStore
from memory_platform.store import Store
from memory_platform.store_common import digest
from memory_platform.store_jobs import reprocess_extraction
from memory_platform.store_pool import StorePool
from memory_platform.tests.accounts import Fixture, sign_in
from memory_platform.tests.test_migrations_additive import latest_version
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

    def owner(self):
        """A store that enters as the owner of the tables, who is not a superuser."""
        with self.psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute("CREATE ROLE erasure_owner LOGIN PASSWORD 'synthetic'")
            c.execute('ALTER SCHEMA memory OWNER TO erasure_owner')
            for (name,) in c.execute("SELECT tablename FROM pg_tables WHERE schemaname='memory'").fetchall():
                c.execute(f'ALTER TABLE memory.{name} OWNER TO erasure_owner')

        def forget():
            with self.psycopg.connect(self.dsn, autocommit=True) as c:
                c.execute('REASSIGN OWNED BY erasure_owner TO CURRENT_USER')
                c.execute('DROP OWNED BY erasure_owner')
                c.execute('DROP ROLE erasure_owner')
        self.addCleanup(forget)
        return Store(make_conninfo(self.dsn, user='erasure_owner', password='synthetic'))

    def traces(self, stream):
        """(event, type, code, table) of each line of a log, which never has the text."""
        self.assertNotIn(SECRET, stream.getvalue())
        return [tuple(json.loads(line).get(name) for name in ('event', 'exc_type', 'code', 'reason')) for line in stream.getvalue().splitlines()]

    def statistics_with(self, *needles):
        """The samples of the columns that the planner of PostgreSQL keeps."""
        found = self.sql("SELECT tablename,attname,concat(most_common_vals::text,histogram_bounds::text,most_common_elems::text) AS sample FROM pg_stats WHERE schemaname='memory'")
        return sorted({row['tablename'] for row in found if any(needle in row['sample'].lower() for needle in needles)})

    def run_command(self, *argv):
        settings = Mock(dsn=self.dsn, project_maps={}, invite_ttl=259200)
        out, err = io.StringIO(), io.StringIO()
        self.stderr = err
        self.addCleanup(observability.remove_logging)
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
        self.assertEqual(done, {**rehearsal, 'status': 'erased', 'statistics': 'refreshed'})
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
        self.assertEqual((done['memories'][0]['withdrawn'], done['not_included']['versions']), (False, [{'id': item, 'version': 2, 'extracted': False}]))
        self.assertEqual(self.store.get_item(self.admin, 'p1', item)['version'], 2)
        self.assertEqual(self.sql('SELECT version FROM memory.embeddings WHERE item_id=%s', item), [{'version': 2}])
        self.ingest(OTHER, item, 3)  # it still takes new versions

    def test_the_current_version_withdraws_the_memory_and_keeps_the_others(self):
        first, _ = self.ingest(OTHER)
        item = first['item_id']
        self.ingest(SECRET, item, 2)
        done = self.erase('--project', 'p1', '--memory', item, '--version', '2')
        self.assert_gone()
        self.assertEqual((done['memories'][0]['withdrawn'], done['not_included']['versions']), (True, [{'id': item, 'version': 1, 'extracted': False}]))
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
        receipts = {row['version']: row['receipt'] for row in self.sql("SELECT version,receipt FROM memory.projection_receipts WHERE item_id=%s AND destination='extract'", item)}
        self.assertEqual((receipts[1], receipts[2]['derived_item_id']), ({'status': 'erased', 'erased': True}, child))  # the receipt of the other extraction stays whole

    def test_the_receipt_of_an_extraction_goes_with_the_memory_it_made(self):
        first, _ = self.ingest(OTHER, generate=True)
        job = self.running(first['item_id'], 'extract')
        self.assertTrue(self.store.complete_job(job['id'], 5, {**self.extraction(SECRET), 'payload': {'title': 'Extracted', 'content': f'The model wrote {SECRET}', 'facts': []}}))
        child = self.sql('SELECT id FROM memory.memory_items WHERE parent_item_id=%s', first['item_id'])[0]['id']
        self.erase('--project', 'p1', '--memory', child, '--version', '1')
        self.assert_gone()
        self.assertIn(OTHER, self.store.get_item(self.admin, 'p1', first['item_id'])['payload']['content'])

    def test_what_a_person_wrote_over_an_extracted_memory_is_named_and_not_erased(self):
        first, _ = self.ingest(SECRET, generate=True)
        item = first['item_id']
        child = self.extract(item, SECRET)
        self.ingest(OTHER, child, 2)
        parent_hashes = self.hashes(item)
        done = self.erase('--project', 'p1', '--memory', item)
        self.assert_gone(*parent_hashes)  # the link of the child held the hash of its parent
        self.assertEqual(done['memories'], [{'id': item, 'versions': [1], 'withdrawn': True, 'extracted': False}, {'id': child, 'versions': [1], 'withdrawn': True, 'extracted': True}])
        self.assertEqual(done['not_included']['versions'], [{'id': child, 'version': 2, 'extracted': False}])
        row = self.sql('SELECT version,payload,deleted,erased_at FROM memory.memory_items WHERE id=%s', child)[0]  # withdrawn with its source, as `Withdraw` does; its text stays
        self.assertEqual((row['version'], row['payload']['content'], row['deleted'], row['erased_at']), (2, text(OTHER)['content'], True, None))
        again = self.run_command('--project', 'p1', '--memory', item)
        self.assertEqual((again['status'], again['not_included']), ('nothing_to_erase', done['not_included']))
        self.erase('--project', 'p1', '--memory', child, '--version', '2')  # the other order
        self.assertNotIn(child, [found['id'] for found in self.run_command('--project', 'p1', '--memory', item)['not_included']['versions']])

    def test_a_version_with_the_same_text_as_an_extracted_one_goes_with_it(self):
        """A person who only validates an extracted memory writes no text: that version is the extracted one again."""
        first, _ = self.ingest(SECRET, generate=True)
        item = first['item_id']
        child = self.extract(item, SECRET)
        made = {name: value for name, value in self.sql('SELECT payload FROM memory.memory_items WHERE id=%s', child)[0]['payload'].items() if name != 'provenance'}
        self.ingest('', child, 2, payload={**made, 'validation_status': 'validated', 'evidence': ['reviewed'], 'category': 'checked', 'tags': ['mine']})
        self.ingest(OTHER, child, 3, payload={**text(OTHER), 'validation_status': 'validated'})
        self.ingest('', child, 4, payload={**made, 'validation_status': 'validated', 'evidence': ['reviewed'], 'facts': []}, generate=True)  # neither the one before nor with everything
        grandchild = self.extract(child, SECRET, 4)
        done = self.erase('--project', 'p1', '--memory', item)
        self.assert_gone()
        self.assertEqual({row['id']: row['versions'] for row in done['memories']}, {item: [1], child: [1, 2, 4], grandchild: [1]})
        self.assertEqual(done['not_included']['versions'], [{'id': child, 'version': 3, 'extracted': False}])
        self.assertEqual(self.run_command('--project', 'p1', '--memory', item)['status'], 'nothing_to_erase')

    def test_a_version_with_any_other_text_is_of_the_person(self):
        changes = ({'title': 'Mine'}, {'content': f'Content with {SECRET} inside, and mine'}, {'problem': 'Mine'}, {'correction': 'Mine'},
                   {'facts': [{'subject': 'Mine', 'predicate': 'is', 'object': 'inside', 'evidence_quote': f'Content with {SECRET} inside'}]})
        for change in changes:
            with self.subTest(change=change):
                first, _ = self.ingest(SECRET, generate=True)
                child = self.extract(first['item_id'], SECRET)
                made = {name: value for name, value in self.sql('SELECT payload FROM memory.memory_items WHERE id=%s', child)[0]['payload'].items() if name != 'provenance'}
                self.ingest('', child, 2, payload={**made, **change})
                done = self.erase('--project', 'p1', '--memory', first['item_id'])
                self.assertEqual(done['not_included']['versions'], [{'id': child, 'version': 2, 'extracted': False}])

    def test_the_whole_project_takes_what_a_person_wrote_too(self):
        first, _ = self.ingest(OTHER, generate=True)
        self.ingest(SECRET, self.extract(first['item_id'], OTHER), 2)
        self.erase('--project', 'p1', '--whole-project')
        self.assert_gone()

    def test_the_corrections_of_everything_it_reaches_are_named(self):
        first, _ = self.ingest(SECRET, generate=True)
        item = first['item_id']
        child = self.extract(item, SECRET)
        before, _ = self.ingest(OTHER)
        correction, _ = self.ingest(SECRET, event_type='correction', payload=text(SECRET, supersedes=child))
        chain, _ = self.ingest(OTHER, event_type='correction', payload=text(OTHER, supersedes=before['item_id']))
        done = self.erase('--project', 'p1', '--memory', item)
        self.assertEqual(done['not_included'], {'versions': [], 'replaced': [], 'replaced_by': [{'id': correction['item_id'], 'replaces': child}], 'extracted_from': None})
        self.assertEqual(self.tables_with(SECRET), ['events', 'item_versions', 'memory_items'])  # the correction repeats it: that is why it is named
        done = self.erase('--project', 'p1', '--memory', correction['item_id'])
        self.assertEqual(done['not_included']['replaced'], [])  # what it replaced is erased already
        self.assert_gone()
        done = self.erase('--project', 'p1', '--memory', chain['item_id'])
        self.assertEqual(done['not_included']['replaced'], [{'id': before['item_id'], 'replaced_by': chain['item_id']}])

    def test_the_link_of_a_child_erased_before_its_source_loses_the_hash(self):
        first, _ = self.ingest(SECRET, generate=True)
        child = self.extract(first['item_id'], SECRET)
        hashes = self.hashes(first['item_id'], child)
        self.erase('--project', 'p1', '--memory', child)
        self.erase('--project', 'p1', '--memory', first['item_id'])
        self.assert_gone(*hashes)

    def test_a_document_with_the_identifier_of_the_memory_is_not_touched(self):
        same = str(uuid.uuid4())
        self.ingest(SECRET, same)
        self.store.publish_document(self.admin, 'p1', document(OTHER, document_id=same))
        job = self.sql("SELECT * FROM memory.jobs WHERE item_id=%s AND resource_type='document' AND destination='embed'", same)[0]
        self.sql("UPDATE memory.jobs SET state='running',fence=5,attempts=1,lease_until=clock_timestamp()+interval '10 minutes' WHERE id=%s", job['id'])
        self.store.complete_job(job['id'], 5, {'vector': [1.0, 0.5], 'model': MODEL, 'verified': True, 'canonical_hash': job['canonical_hash']})
        look = lambda: (self.sql('SELECT * FROM memory.projection_receipts WHERE job_id=%s', job['id']), self.sql('SELECT * FROM memory.documents'))
        before = look()
        self.erase('--project', 'p1', '--memory', same)
        self.assert_gone()
        self.assertEqual(look(), before)

    def test_the_questions_to_a_collection_and_its_hashes(self):
        """A question that found nothing, and the hash of a collection: with the rest known, either confirms a guess."""
        first, _ = self.ingest('content')
        self.agent.build_corpus(self.admin, 'p1', 'kept', query='nothing-has-this')
        self.agent.prime_corpus(self.admin, 'p1', 'kept')
        self.agent.query_corpus(self.admin, 'p1', 'kept', 'another question')
        self.agent.build_corpus(self.admin, 'p1', 'all')
        primed = self.agent.prime_corpus(self.admin, 'p1', 'all')
        self.agent.query_corpus(self.admin, 'p1', 'all', f'nada {SECRET}')
        answer = asyncio.run(self.answers.answer(self.admin, 'p1', 'all', f'zzz {SECRET}', 'request-1', primed['session_id'], primed['version']))
        self.assertEqual(answer['status'], 'no_evidence')
        self.ingest(OTHER)
        self.agent.build_corpus(self.admin, 'p1', 'stale')
        self.agent.prime_corpus(self.admin, 'p1', 'stale')
        self.ingest(OTHER, first['item_id'], 2)
        self.agent.rebuild_corpus(self.admin, 'p1', 'stale')  # primed for a generation that held version 1, and no longer
        stale = self.sql("SELECT primed_hash FROM memory.agent_corpora WHERE name='stale'")[0]['primed_hash']
        self.erase('--project', 'p1', '--memory', first['item_id'], '--version', '1')
        self.assert_gone(primed['hash'], stale)
        self.assertEqual(self.sql("SELECT k.name FROM memory.agent_corpus_queries q JOIN memory.agent_corpora k ON k.id=q.corpus_id"), [{'name': 'kept'}])

    def test_the_statistics_of_the_planner_forget_it(self):
        value, _ = self.ingest(SECRET)
        self.ingest(OTHER)
        for name in ('all', 'more'):
            self.corpus(name, f'content {SECRET}')
        with self.psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute('ANALYZE')
        self.assertTrue({'memory_items', 'item_versions', 'events', 'corpus_answers'} <= set(self.statistics_with(SECRET)), self.statistics_with(SECRET))
        done = self.erase('--project', 'p1', '--memory', value['item_id'])
        self.assertEqual(self.statistics_with(SECRET), [])
        self.assertIn('pg_catalog.pg_statistic', done['vacuum'])

    def test_without_superuser_it_only_fails_while_there_are_samples(self):
        value, _ = self.ingest(SECRET)
        self.ingest(OTHER)
        target = {'kind': 'memory', 'project_id': 'p1', 'id': value['item_id'], 'version': None}
        self.corpus('one')
        owner = self.owner()
        done = erasure.erase(owner, target, self.admin, REASON)
        self.assertEqual((done['status'], done['rows']['agent_corpus_queries'], done['statistics']), ('erased', 1, 'refreshed'))  # that table is empty now, and it had no samples
        self.agent.build_corpus(self.admin, 'p1', 'kept', f'about {OTHER}')
        self.agent.build_corpus(self.admin, 'p1', 'more', f'about {SECRET}')
        with self.psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute('ANALYZE')
        whole = {'kind': 'project', 'project_id': 'p1'}
        self.assertEqual(erasure.erase(owner, whole, self.admin, REASON)['statistics'], 'failed')
        self.assertIn('agent_corpora', self.statistics_with(SECRET))
        self.assertEqual(erasure.erase(self.store, whole, self.admin, REASON)['statistics'], 'refreshed')
        self.assertEqual(self.statistics_with(SECRET), [])

    def test_what_is_erased_already_does_not_count_the_collections_of_the_others(self):
        value, _ = self.ingest(SECRET)
        self.ingest(OTHER)
        self.erase('--project', 'p1', '--memory', value['item_id'])
        self.corpus('all')
        self.ingest(OTHER)
        self.agent.rebuild_corpus(self.admin, 'p1', 'all')  # primed, asked and answered for an earlier generation, which could not hold it
        before = self.dump()
        again = self.run_command('--project', 'p1', '--memory', value['item_id'])
        self.assertEqual((again['status'], again['rows']), ('nothing_to_erase', {}))
        self.run_command('--project', 'p1', '--memory', value['item_id'], '--confirm', '--as', 'root-user', '--reason', REASON)
        self.assertEqual(self.dump(), before)

    def finished_by_the_same_order(self, table, target, meanwhile, changed):
        """The samples of `table` could not be refreshed, and before the order is repeated something else appears in another table (`changed`): it refreshes the pending ones as well."""
        with self.psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute('ANALYZE')
        with patch.object(erasure, 'STATISTICS_TIMEOUT', '200ms'), self.store.transaction() as c:
            c.execute(f'LOCK TABLE memory.{table} IN SHARE UPDATE EXCLUSIVE MODE')
            done = erasure.erase(self.store, target, self.admin, REASON)
        self.assertEqual((done['status'], done['statistics']), ('erased', 'failed'))
        self.assertIn(table, self.statistics_with(SECRET))
        meanwhile()
        done = erasure.erase(self.store, target, self.admin, REASON)
        self.assertEqual((done['status'], done['statistics']), ('erased', 'refreshed'))
        self.assertIn(changed, done['rows'])
        self.assertNotIn(table, done['rows'])
        self.assertEqual(self.statistics_with(SECRET), [])

    def written(self, kind):
        """A memory or a document with the text, and another without it."""
        if kind == 'memory':
            return [self.ingest(word)[0]['item_id'] for word in (SECRET, OTHER)][0]
        pages = [document(word) for word in (SECRET, OTHER)]
        for page in pages:
            self.store.publish_document(self.admin, 'p1', page)
        return pages[0]['document_id']

    def test_repeating_it_finishes_the_statistics_also_with_a_new_memory(self):
        self.written('memory'), self.written('document')
        self.finished_by_the_same_order('documents', {'kind': 'project', 'project_id': 'p1'}, lambda: self.ingest(OTHER), 'memory_items')

    def test_repeating_it_finishes_the_statistics_also_with_a_new_title(self):
        self.written('memory'), self.written('document')
        self.finished_by_the_same_order('item_versions', {'kind': 'project', 'project_id': 'p1'}, lambda: self.sql("UPDATE memory.projects SET title='Another' WHERE id='p1'"), 'projects')

    def test_repeating_it_for_one_memory_or_one_document_finishes_them_too(self):
        for kind, table in (('memory', 'item_versions'), ('document', 'documents')):
            with self.subTest(kind):
                identifier = self.written(kind)
                self.finished_by_the_same_order(table, {'kind': kind, 'project_id': 'p1', 'id': identifier, 'version': None},
                                                lambda: self.sql("UPDATE memory.jobs SET state='failed',error_code='store_error' WHERE item_id=%s", identifier), 'jobs')  # as a worker of an earlier release

    def test_the_statistics_that_fail_do_not_undo_the_erasure(self):
        value, _ = self.ingest(SECRET)
        self.ingest(OTHER)
        with self.psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute('ANALYZE')
        argv = ('--project', 'p1', '--memory', value['item_id'], '--confirm', '--as', 'root-user', '--reason', REASON)
        with patch.object(erasure, 'STATISTICS_TIMEOUT', '200ms'), self.store.transaction() as c:
            c.execute('LOCK TABLE memory.item_versions IN SHARE UPDATE EXCLUSIVE MODE')  # another ANALYZE or a VACUUM
            done = self.run_command(*argv)
        self.assertEqual((done['status'], done['statistics']), ('erased', 'failed'))
        self.assertEqual(self.traces(self.stderr), [('erase_statistics_failed', 'LockNotAvailable', '55P03', 'item_versions')])
        self.assert_gone()
        self.assertEqual(self.statistics_with(SECRET), ['item_versions'])
        done = self.run_command(*argv)  # the same order again finishes it
        self.assertEqual((done['status'], done['statistics']), ('nothing_to_erase', 'refreshed'))
        self.assertEqual(self.statistics_with(SECRET), [])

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
        self.assertTrue(self.store.delete_document(self.admin, 'p1', value['document_id'], 1)['erased'])
        with self.assertRaises(Conflict):
            self.store.delete_document(self.admin, 'p1', value['document_id'], 2)
        self.assertEqual(self.sql('SELECT version FROM memory.document_versions'), [{'version': 1}])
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
        with self.psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute('ANALYZE')
        self.assertIn('agent_corpora', self.statistics_with(SECRET))
        done = self.erase('--project', 'p1', '--whole-project')
        self.assert_gone(*hashes)
        self.assertEqual(self.statistics_with(SECRET, *hashes), [])  # also of the tables that were left empty, which ANALYZE does not touch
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


class CostTests(ErasureFixture):
    def test_no_statement_of_an_erasure_is_compiled(self):
        """With 40,000 memories, to compile one of them took 7 of the 9 seconds of each erasure, and a restore repeats them with the service stopped."""
        real, seen = erasure._counts, []

        def counts(c, plan):
            seen.append(c.execute('SHOW jit').fetchone()['jit'])
            return real(c, plan)
        item = self.ingest(SECRET)[0]['item_id']
        target = erasure.resolve(self.store, project='p1', memory=item)
        with patch.object(erasure, '_counts', counts):
            self.assertEqual(erasure.rehearse(self.store, target)['status'], 'dry_run')
            self.assertEqual(erasure.erase(self.store, target, self.admin, REASON)['status'], 'erased')
        self.assertEqual((len(seen) >= 3, set(seen)), (True, {'off'}))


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
        with patch.object(erasure, '_counts', slow), patch.object(erasure, 'WAIT', '60s'):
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

    def test_a_document_or_a_collection_made_meanwhile_waits(self):
        """Both take the project as an ingestion does: neither can add a row the erasure does not see."""
        self.ingest(SECRET)
        paper, gone = document(SECRET), document(SECRET)
        self.store.publish_document(self.admin, 'p1', gone)
        self.agent.build_corpus(self.admin, 'p1', 'old')
        writers = {'publish': lambda: self.store.publish_document(self.admin, 'p1', paper), 'delete': lambda: self.store.delete_document(self.admin, 'p1', gone['document_id'], 2),
                   'build': lambda: self.agent.build_corpus(self.admin, 'p1', 'new'), 'rebuild': lambda: self.agent.rebuild_corpus(self.admin, 'p1', 'old', force=True)}
        for name, write in writers.items():
            with self.subTest(name), patch.object(erasure, 'WAIT', '60s'):
                with self.store.transaction() as c:
                    c.execute("SELECT 1 FROM memory.projects WHERE id='p1' FOR NO KEY UPDATE")
                    writer, written = self.start(write)
                    self.waiting()
                    self.assertEqual(written, {})
                writer.join(60)
                self.assertIn('result', written)

    def test_a_document_published_while_the_whole_project_is_erased(self):
        self.ingest(SECRET)
        self.store.publish_document(self.admin, 'p1', document(SECRET))
        real, started = erasure._counts, []
        def counts(c, plan):
            if not started:
                started.append(self.start(lambda: self.store.publish_document(self.admin, 'p1', document(OTHER))))
                self.waiting()
            return real(c, plan)
        with patch.object(erasure, '_counts', counts), patch.object(erasure, 'WAIT', '60s'):
            done = erasure.erase(self.store, {'kind': 'project', 'project_id': 'p1'}, self.admin, REASON)
        started[0][0].join(60)
        self.assertEqual((done['status'], started[0][1]['result']['status']), ('erased', 'accepted'))
        self.assert_gone()

    def test_who_waits_for_the_project_is_told_to_try_again(self):
        """The writes of a project being erased must not keep every connection of the API: its other projects would stop."""
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Other'})
        self.ingest(SECRET)
        api = Store(self.dsn)
        api.pool = StorePool(self.dsn, min_size=1, max_size=4, timeout=5.0, connect_timeout=5, statement_timeout_ms=15000)
        self.addCleanup(api.pool.close)
        real, seen, writers = erasure._counts, {}, []
        def counts(c, plan):
            if not writers:
                writers.extend(self.start(lambda: api.ingest_event(self.admin, event('p1', generate=False, payload=text(OTHER)))) for _ in range(4))
                self.waiting(4)
                seen['other'] = api.search_items(self.admin, ['p2'], 'x')
                for thread, _ in writers:  # all of them are told while the erasure still holds the project
                    thread.join(60)
            return real(c, plan)
        with patch.object(erasure, '_counts', counts), patch.object(erasure, 'WAIT', '300ms'):
            done = erasure.erase(self.store, {'kind': 'project', 'project_id': 'p1'}, self.admin, REASON)
        self.assertEqual((done['status'], list(seen['other'])), ('erased', []))
        for _, outcome in writers:
            self.assertEqual(public_store_failure(outcome['error']), ('store_timeout', STORE_TIMEOUT_MESSAGE))  # a 503 for the client
        self.ingest(OTHER)

    def held(self, store, wait, meanwhile):
        """Erase the whole project and call `meanwhile` with everything changed and not committed."""
        real, calls = erasure._counts, []
        def counts(c, plan):
            calls.append(plan)
            if len(calls) == 2:
                meanwhile()
            return real(c, plan)
        with patch.object(erasure, '_counts', counts), patch.object(erasure, 'WAIT', wait):
            return erasure.erase(store, {'kind': 'project', 'project_id': 'p1'}, self.admin, REASON)

    def statement(self, query):
        def run():
            with self.psycopg.connect(self.dsn, autocommit=True) as c:
                c.execute(query)
        return self.start(run)

    def test_only_the_time_that_it_waits_counts(self):
        self.ingest(SECRET)
        started = []
        def meanwhile():  # works for 4 seconds and then waits for the project
            started.append(self.statement("DO $$BEGIN PERFORM pg_sleep(4); PERFORM 1 FROM memory.projects WHERE id='p1' FOR SHARE; END$$"))
            self.waiting()
            threading.Event().wait(1)
        self.assertEqual(self.held(self.store, '3s', meanwhile)['status'], 'erased')
        started[0][0].join(60)
        self.assertEqual(started[0][1], {'result': None})

    def test_who_waits_for_a_whole_table_is_left_alone(self):
        """`VACUUM FULL` and the ALTER TABLE of a migration."""
        self.ingest(SECRET)
        started = []
        def meanwhile():
            started.append(self.statement('VACUUM (FULL, ANALYZE) memory.item_versions'))
            self.waiting()
            threading.Event().wait(1.5)
        self.assertEqual(self.held(self.store, '300ms', meanwhile)['status'], 'erased')
        started[0][0].join(60)
        self.assertEqual(started[0][1], {'result': None})

    def test_one_that_cannot_be_cancelled_does_not_save_the_others(self):
        self.ingest(SECRET)
        owner, started = self.owner(), []
        def meanwhile():
            for store in (self.store, owner):  # who erases may not cancel the statement of a superuser
                started.append(self.start(lambda store=store: store.ingest_event(self.admin, event('p1', generate=False, payload=text(OTHER)))))
                self.waiting(len(started))
                threading.Event().wait(1)
            started[1][0].join(20)
        stream = io.StringIO()
        observability.configure_logging(stream)
        self.addCleanup(observability.remove_logging)
        self.assertEqual(self.held(owner, '300ms', meanwhile)['status'], 'erased')
        self.assertEqual([trace for trace in self.traces(stream) if trace[0] == 'erase_watch_failed'], [('erase_watch_failed', 'InsufficientPrivilege', '42501', None)])  # once
        started[0][0].join(60)
        self.assertIn('result', started[0][1])
        self.assertIsInstance(started[1][1].get('error'), self.psycopg.errors.QueryCanceled)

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
        with patch.dict(erasure.STEPS, {'memory': [*steps, broken]}), self.assertRaises(MemoryError) as caught:
            self.eraser(value['item_id'])()
        self.assertEqual(caught.exception.code, 'erase_incomplete')
        self.assertIn('item_versions', str(caught.exception))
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

    def test_the_state_of_an_observation_says_that_its_current_version_was_erased(self):
        old, _ = self.ingest(SECRET)
        self.ingest(OTHER, old['item_id'], 2)
        whole, _ = self.ingest(SECRET, generate=True)
        child = self.extract(whole['item_id'], SECRET)
        withdrawn, _ = self.ingest(OTHER)
        self.ingest(OTHER, withdrawn['item_id'], 2, event_type='delete')
        ids = [old['item_id'], whole['item_id'], child, withdrawn['item_id'], str(uuid.uuid4())]
        ask = lambda **options: self.agent.observations(self.admin, 'p1', ids=ids, include_state=True, **options)['states']
        before = ask()
        self.assertFalse([state for state in before if 'erased' in state])
        self.erase('--project', 'p1', '--memory', old['item_id'], '--version', '1')
        self.erase('--project', 'p1', '--memory', whole['item_id'])
        after = ask()
        self.assertEqual([state.get('erased') for state in after], [None, True, True, None, None])
        self.assertEqual([('erased' in state, state['state']) for state in after], [(False, 'live'), (True, 'deleted'), (True, 'deleted'), (False, 'deleted'), (False, 'unknown')])
        self.assertEqual((after[0], after[3]), (before[0], before[3]))
        self.assertEqual(ask(include_content=False), after)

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
        self.sql('DELETE FROM memory.schema_versions WHERE version>20')
        def rows():
            found = {}
            for table in erasure_schema.COLUMNS:
                found[table] = [{k: v for k, v in row['line'].items() if k != 'erased_at'} for row in self.sql(f'SELECT to_jsonb(t) AS line FROM memory.{table} t ORDER BY to_jsonb(t)::text')]
                found[table].sort(key=lambda row: json.dumps(row, sort_keys=True))
            return found
        before = rows()
        self.store.migrate()
        self.assertEqual(rows(), before)
        self.assertEqual(self.sql('SELECT max(version) AS v,count(*) AS n FROM memory.schema_versions'), [{'v': latest_version(), 'n': latest_version()}])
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

    def test_a_reason_that_repeats_the_text_is_refused(self):
        value, _ = self.ingest(SECRET, payload=text(SECRET, title='Teléfono de Gumersindo', content=f'Line\n{SECRET} belongs to a person'))
        item, before = value['item_id'], self.dump()
        confirm = ('--project', 'p1', '--memory', item, '--confirm', '--as', 'root-user', '--reason')
        for reason in (f'It held {SECRET}', f'It held {SECRET.upper()}.', 'Lo pidió Gumersindo', 'Data of GUMERSÍNDO'):
            with self.subTest(reason):
                answer = str(self.run_command(*confirm, reason))
                self.assertIn('invalid_reason', answer)
                self.assertNotIn(SECRET, answer.lower())
        self.assertEqual(self.dump(), before)
        self.assertEqual(self.run_command(*confirm, 'A person asked for it: personal data, teléfono')['status'], 'erased')  # common words say nothing

    def test_a_second_run_changes_nothing_and_leaves_no_second_audit(self):
        value, _ = self.ingest(SECRET)
        self.erase('--project', 'p1', '--memory', value['item_id'])
        before = self.dump()
        again = self.run_command('--project', 'p1', '--memory', value['item_id'], '--confirm', '--as', 'root-user', '--reason', REASON)
        self.assertEqual((again['status'], again['rows']), ('nothing_to_erase', {}))
        self.assertEqual(self.dump(), before)


class TrashCopyTests(ErasureFixture):
    """A recovery from the trash copies a text (`restored_from`) and a withdrawal may carry its title: erasing one version reaches them (T-13 of memory-learning)."""

    def cycle(self, restorations=1):
        """A memory withdrawn with its own title and recovered, so many times: versions 1, 2 (withdrawal), 3 (copy), 4, 5..."""
        first, _ = self.ingest(SECRET)
        item = first['item_id']
        for number in range(restorations):
            version = 2 + 2 * number
            self.ingest(OTHER, item, version, event_type='delete', payload={'title': f'Withdrawn {SECRET}', 'content': ''})
            trash.restore(self.store, self.admin, 'p1', item, version)
        return item, first['event_id']

    def test_one_version_of_a_chain_takes_every_copy_and_every_withdrawal(self):
        for named in ('1', '3', '5'):
            with self.subTest(version=named):
                item, _ = self.cycle(2)
                hashes = self.hashes(item)
                done = self.erase('--project', 'p1', '--memory', item, '--version', named)
                self.assertEqual(done['memories'][0]['versions'], [1, 2, 3, 4, 5])
                self.assert_gone(*hashes)
                self.assertEqual({row['version']: row['body'].get('restored_from') for row in self.sql('SELECT version,body FROM memory.item_versions WHERE item_id=%s', item)},
                                 {1: None, 2: None, 3: 1, 4: None, 5: 3}, 'the chain stays')

    def test_the_event_of_the_first_version_takes_the_title_of_the_withdrawal_and_the_copy(self):
        item, event = self.cycle()
        self.ingest(OTHER, item, 4, event_type='delete', payload={'title': f'Withdrawn {SECRET}', 'content': ''})
        hashes = self.hashes(item)
        self.erase('--event', event)
        self.assert_gone(*hashes)
        self.assertIs(self.sql('SELECT payload FROM memory.memory_items WHERE id=%s', item)[0]['payload']['erased'], True)
        self.assertEqual(trash.page(self.store, self.admin, 'p1')['items'], [], 'it left the trash')

    def test_naming_a_withdrawal_says_that_the_text_stays_under_it(self):
        """The version that the trash gives is the one of the withdrawal."""
        first, _ = self.ingest(SECRET)
        item = first['item_id']
        withdrawal, _ = self.ingest(OTHER, item, 2, event_type='delete', payload={'title': 'Withdrawn', 'content': ''})
        for argv in (('--project', 'p1', '--memory', item, '--version', '2'), ('--event', withdrawal['event_id'])):
            done = self.run_command(*argv)
            self.assertEqual(done['text_left'], {'id': item, 'version': 1})
            self.assertIn('--memory', done['warning'])
        self.assertEqual(self.erase('--project', 'p1', '--memory', item, '--version', '2')['text_left'], {'id': item, 'version': 1})
        for argv in (('--project', 'p1', '--memory', item), ('--project', 'p1', '--memory', item, '--version', '1')):
            self.assertNotIn('warning', self.run_command(*argv))
        self.erase('--project', 'p1', '--memory', item, '--version', '1')
        self.assertNotIn('warning', self.run_command('--project', 'p1', '--memory', item, '--version', '2'), 'nothing is under it any more')

    def test_a_long_chain_is_followed_from_either_end_in_a_few_passes(self):
        reads = []

        class Row(dict):
            def __getitem__(self, name):
                reads.append(name)
                return dict.__getitem__(self, name)
        history = [Row(version=v, restored_from=v - 2 if v % 2 and v > 1 else None, event_type='note' if v % 2 else 'delete') for v in range(1, 802)]
        for start in (1, 401, 801):
            del reads[:]
            self.assertEqual(erasure._linked(history, {start}), set(range(1, 802)))
            self.assertLess(len(reads), 40 * len(history), start)

    def test_the_query_of_the_guide_finds_the_titles_that_an_older_erasure_left(self):
        """0.11.0 with `--version` leaves the title of the withdrawal (operations-upgrade): the same command again takes it."""
        left = """SELECT w.project_id, w.item_id, v.version
            FROM memory.item_versions v JOIN memory.item_versions w ON w.project_id = v.project_id AND w.item_id = v.item_id AND w.version = v.version + 1
            WHERE v.body->'payload' ? 'erased' AND w.body->>'event_type' = 'delete' AND NOT w.body->'payload' ? 'erased'"""
        first, _ = self.ingest(SECRET)
        item = first['item_id']
        self.ingest(OTHER, item, 2, event_type='delete', payload={'title': f'Withdrawn {SECRET}', 'content': ''})
        self.sql("""UPDATE memory.item_versions SET body=jsonb_set(body,'{payload}','{"erased":true,"title":"t","content":"c"}') WHERE item_id=%s AND version=1""", item)
        self.store.migrate()
        self.assertEqual(self.sql(left), [{'project_id': 'p1', 'item_id': item, 'version': 1}])
        self.erase('--project', 'p1', '--memory', item, '--version', '1')
        self.assertEqual(self.sql(left), [])
        self.assert_gone()

    def test_a_withdrawal_does_not_take_what_is_under_it(self):
        first, _ = self.ingest(OTHER)
        self.ingest(SECRET, first['item_id'], 2, event_type='delete', payload={'title': f'Withdrawn {SECRET}', 'content': ''})
        done = self.erase('--project', 'p1', '--memory', first['item_id'], '--version', '2')
        self.assertEqual(done['memories'][0]['versions'], [2])


if __name__ == '__main__':
    unittest.main()
