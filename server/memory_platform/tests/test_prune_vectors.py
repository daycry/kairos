"""T-02 and T-03 of ready-for-vps: the vectors of what is no longer current go away, and nothing else does. Against the real PostgreSQL of the suite, in a database of its own."""
import contextlib
import hashlib
import io
import json
import os
import threading
import time
import unittest
from unittest.mock import patch
import uuid

import psycopg
from psycopg.conninfo import make_conninfo

from memory_platform import admin, config, trash, vectors_prune
from memory_platform.chunking import embedding_text
from memory_platform.passwords import EXTERNAL_PASSWORD_HASH
from memory_platform.review import archive
from memory_platform.store import Store
from memory_platform.tests.test_store import event, extraction_receipt
from memory_platform.vectors_prune import Daily, prune_vectors

MODEL = 'fixture'


def embedded(job, vector):
    """What the worker sends of a text in two fragments."""
    end = len(embedding_text(job['payload'].get('title', ''), job['payload'].get('content', '')))
    return {'vector': vector, 'model': MODEL, 'verified': True, 'chunks': [{'ordinal': n, 'char_start': start, 'char_end': stop, 'vector': vector} for n, (start, stop) in enumerate(((0, 4), (4, end)))]}


class VectorDatabase(unittest.TestCase):
    def setUp(self):
        base = os.getenv('MEMORY_TEST_DSN')
        if not base:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        name = 'vectors_' + uuid.uuid4().hex[:12]
        with psycopg.connect(base, autocommit=True) as c:
            c.execute(f'CREATE DATABASE {name}')
        self.addCleanup(self.drop, base, name)
        self.dsn = make_conninfo(base, dbname=name)
        self.store = Store(self.dsn, embedding_enabled=True)
        self.store.extraction_enabled = True
        self.store.migrate()
        self.admin = {'id': str(uuid.uuid4()), 'credential_type': 'bootstrap'}
        with self.store.transaction() as c:
            c.execute('INSERT INTO memory.actors(id,username,password_hash,is_admin) VALUES(%s,%s,%s,true)', (self.admin['id'], 'admin', EXTERNAL_PASSWORD_HASH))
        self.store.create_project(self.admin, {'id': 'p', 'title': 'Project'})
        self.store.set_policy(self.admin, 'p', {'capture_mode': 'summary', 'temporal_projection': True})

    @staticmethod
    def drop(base, name):
        with psycopg.connect(base, autocommit=True) as c:
            c.execute(f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')

    def work(self):
        """What the worker does with what waits: a vector with two fragments, that depends on the text."""
        while job := self.store.claim_job('w'):
            if job['destination'] == 'extract':
                receipt = extraction_receipt()
            else:
                seed = int(job['canonical_hash'][:6], 16) % 97 + 1
                receipt = embedded(job, [float(seed), 1.0, 2.0])
            self.assertTrue(self.store.complete_job(job['id'], job['fence'], receipt), job)

    def note(self, item=None, version=1, **changes):
        item = item or str(uuid.uuid4())
        self.store.ingest_event(self.admin, event('p', item_id=item, version=version, **{'generate': False, **changes}))
        self.work()
        return item

    def document(self, item=None, version=1):
        item = item or str(uuid.uuid4())
        text = f'texto del documento {item} en la version {version}'
        self.store.publish_document(self.admin, 'p', {'document_id': item, 'version': version, 'title': 'Documento', 'content': text, 'validation': {'status': 'validated', 'evidence': ['x'], 'validated_by': 'x'},
                                                      'source': {'uri': 'fixture://d', 'sha256': hashlib.sha256(text.encode()).hexdigest()}})
        self.work()
        return item

    def sql(self, query, *values):
        with self.store.transaction() as c:
            found = c.execute(query, values)
            return [dict(row) for row in found.fetchall()] if found.description else found.rowcount

    def age(self, days=8):
        for table in ('embeddings', 'embedding_chunks'):
            self.sql(f'UPDATE memory.{table} SET created_at=clock_timestamp()-make_interval(days=>%s)', days)

    def groups(self):
        """{(item, version): fragments} of what has a vector; -1 fragments when the fragments are alone."""
        found = {(row['item_id'], row['version']): row['n'] for row in self.sql('SELECT e.item_id,e.version,(SELECT count(*) FROM memory.embedding_chunks f WHERE f.item_id=e.item_id AND f.version=e.version AND f.model=e.model) AS n FROM memory.embeddings e')}
        for row in self.sql('SELECT DISTINCT f.item_id,f.version FROM memory.embedding_chunks f WHERE NOT EXISTS (SELECT 1 FROM memory.embeddings e WHERE e.item_id=f.item_id AND e.version=f.version AND e.model=f.model)'):
            found[row['item_id'], row['version']] = -1
        return found

    def prune(self, days=7, **options):
        return prune_vectors(self.store, days, **options)

    def child(self, item):
        return self.sql('SELECT id,version FROM memory.memory_items WHERE parent_item_id=%s', item)[0]


class WhatGoes(VectorDatabase):
    def test_only_what_is_not_current_goes_and_what_is_archived_stays(self):
        plain, corrected, withdrawn, archived, two = self.note(), self.note(), self.note(), self.note(), self.note()
        corrector = self.note(event_type='correction', payload={**event('p')['payload'], 'supersedes': corrected})
        self.note(withdrawn, 2, event_type='delete')
        archive(self.store, self.admin, 'p', archived, True, 180)
        self.note(two, 2)
        source = self.note(generate=True)
        kept, gone = self.document(), self.document()
        self.document(kept, 2)
        self.store.delete_document(self.admin, 'p', gone, 2)
        self.work()
        extracted = self.child(source)
        everything = set(self.groups())
        current = {(plain, 1), (corrector, 1), (archived, 1), (two, 2), (source, 1), (extracted['id'], extracted['version']), (kept, 2)}
        stale = {(corrected, 1), (withdrawn, 1), (two, 1), (kept, 1), (gone, 1)}
        self.assertEqual(everything, current | stale)
        self.assertEqual(self.prune()['deleted'], 0, 'none of them is old enough')
        self.age()
        self.assertEqual((self.prune(dry_run=True)['would_delete'], set(self.groups())), (len(stale), everything), 'a dry run counts and deletes nothing')
        self.assertEqual(self.prune()['deleted'], len(stale))
        self.assertEqual(self.groups(), dict.fromkeys(current, 2), 'each one with its two fragments')
        self.assertEqual(self.prune()['deleted'], 0, 'a second run finds nothing to do')

    def test_what_was_extracted_from_a_memory_that_changed_goes(self):
        source = self.note(generate=True)
        extracted = self.child(source)
        self.note(source, 2, payload={**event('p')['payload'], 'content': 'Otro texto, que ya no dice lo mismo'})
        self.age()
        self.prune()
        self.assertEqual(set(self.groups()), {(source, 2)})
        self.assertNotIn((extracted['id'], extracted['version']), self.groups())

    def test_a_vector_and_its_fragments_go_together_or_stay_together(self):
        old, orphan = self.note(), self.note()
        for item in (old, orphan):
            self.note(item, 2, event_type='delete')
        self.age()
        # Computed again and the same: the row of the vector keeps its date and the fragments are new.
        self.sql('UPDATE memory.embedding_chunks SET created_at=clock_timestamp() WHERE item_id=%s AND ordinal=1', old)
        self.sql('DELETE FROM memory.embeddings WHERE item_id=%s', orphan)
        self.assertEqual(self.groups(), {(old, 1): 2, (orphan, 1): -1})
        self.assertEqual(self.prune()['deleted'], 1, 'fragments without a vector go as well')
        self.assertEqual(self.groups(), {(old, 1): 2}, 'as old as its newest row')

    def test_zero_days_and_a_limit(self):
        for _ in range(5):
            self.note(self.note(), 2, event_type='delete')
        self.age()
        self.assertEqual(self.prune(0), {'window_days': None, 'would_delete': 0, 'deleted': 0, 'batches': 0, 'skipped': 'no_window'})
        self.assertEqual(self.prune(limit=2)['deleted'], 2)
        self.assertEqual(len(self.groups()), 3)

    def test_it_goes_over_every_page(self):
        for _ in range(7):
            self.note(self.note(), 2, event_type='delete')
        live = self.note()
        self.age()
        with patch.object(vectors_prune, 'PAGE', 2), patch.object(vectors_prune, 'BATCH', 1):
            self.assertEqual(self.prune(dry_run=True)['would_delete'], 7)
            self.assertEqual(self.prune()['deleted'], 7)
        self.assertEqual(set(self.groups()), {(live, 1)})

    def test_the_search_answers_the_same_before_and_after(self):
        for n in range(12):
            item = self.note(payload={**event('p')['payload'], 'content': f'Contenido numero {n}'})
            if n % 3 == 0:
                self.note(item, 2, payload={**event('p')['payload'], 'content': f'Contenido corregido {n}'})
            if n % 4 == 1:
                self.note(item, 3 if n % 3 == 0 else 2, event_type='delete')
        self.age()

        def ask():
            return [[(row['item_id'], row['version'], round(float(row['score']), 9)) for row in self.store.search_vectors(self.admin, ['p'], [float(seed), 1.0, 2.0], MODEL, 20)] for seed in (3, 40, 90)]
        before = ask()
        self.assertTrue(all(before))
        self.assertGreater(self.prune()['deleted'], 0)
        self.assertEqual(ask(), before)


class WhoeverComesBack(VectorDatabase):
    def withdrawn(self):
        source = self.note(generate=True)
        self.note(source, 2, event_type='delete')
        self.age()
        return source, self.child(source)

    def found(self):
        return {row['item_id'] for row in self.store.search_vectors(self.admin, ['p'], [1.0, 1.0, 2.0], MODEL, 20)}

    def test_out_of_the_trash_it_is_found_again_without_doing_anything(self):
        source, extracted = self.withdrawn()
        self.assertEqual(self.prune()['deleted'], 2)
        self.assertEqual(self.groups(), {})
        trash.restore(self.store, self.admin, 'p', source, 2)
        self.work()
        self.assertEqual(self.found(), {source, extracted['id']})

    def test_what_comes_back_between_the_look_and_the_deletion_stays(self):
        """The extracted memory comes back with the SAME version: the row that the clean-up chose is the one the worker writes again, and it keeps its old date."""
        source, extracted = self.withdrawn()
        real, seen = vectors_prune._delete, []

        def late(store, groups, cutoff):
            if not seen:
                seen.extend(groups)
                trash.restore(self.store, self.admin, 'p', source, 2)
                self.work()
                self.sql("UPDATE memory.embedding_chunks SET created_at=clock_timestamp()-interval '8 days' WHERE item_id=%s", extracted['id'])
            return real(store, groups, cutoff)
        with patch.object(vectors_prune, '_delete', late):
            self.prune()
        self.assertIn(extracted['id'], {group[1] for group in seen}, 'it was chosen')
        self.assertEqual(self.groups()[extracted['id'], extracted['version']], 2)
        self.assertEqual(self.found(), {source, extracted['id']})

    def test_what_somebody_is_changing_is_left_and_nothing_waits(self):
        source, extracted = self.withdrawn()
        document = self.document()
        self.document(document, 2)
        self.age()
        for table, held in (('memory_items', source), ('memory_items', extracted['id']), ('documents', document)):
            for lock in ('FOR UPDATE', 'FOR SHARE'):  # an ingestion, and the worker while it writes the vectors
                with self.subTest(held=held, lock=lock), psycopg.connect(self.dsn) as other:
                    other.execute(f'SELECT 1 FROM memory.{table} WHERE id=%s {lock}', (held,))
                    before, started = self.groups(), time.monotonic()
                    with self.store.transaction() as c:
                        groups = [('p', item, 'document' if item == document else 'item', version, MODEL) for item, version in before]
                        free = {group[1] for group in vectors_prune._held(c, groups)}
                    self.assertLess(time.monotonic() - started, 5)
                    # What was extracted follows its source: whoever changes the source may bring it back.
                    self.assertEqual(free, {source, extracted['id'], document} - ({source, extracted['id']} if held == source else {held}))
                    other.rollback()

    def test_beside_the_trash_and_the_worker_no_vector_is_ever_missing(self):
        items = [self.note(generate=True) for _ in range(6)]
        stop, errors = threading.Event(), []

        def attempt(call):
            while not stop.is_set():
                try:
                    call()
                except Exception as exc:
                    if getattr(exc, 'code', None) not in ('store_busy', 'not_found', 'version_conflict', 'conflict'):
                        errors.append(exc)

        def turn():
            for item in items:
                row = self.sql('SELECT version,deleted FROM memory.memory_items WHERE id=%s', item)[0]
                if row['deleted']:
                    trash.restore(self.store, self.admin, 'p', item, row['version'])
                else:
                    self.store.ingest_event(self.admin, event('p', item_id=item, version=row['version'] + 1, event_type='delete', generate=False))

        def work():
            job = self.store.claim_job('w')
            if job:
                self.store.complete_job(job['id'], job['fence'], extraction_receipt() if job['destination'] == 'extract' else embedded(job, [1.0, 1.0, 2.0]))

        def clean():
            self.sql("UPDATE memory.embeddings SET created_at='2020-01-01'")
            self.sql("UPDATE memory.embedding_chunks SET created_at='2020-01-01'")
            self.prune(1)
        threads = [threading.Thread(target=attempt, args=(call,)) for call in (turn, work, work, clean)]
        for thread in threads:
            thread.start()
        stop.wait(12)
        stop.set()
        for thread in threads:
            thread.join(60)
        errors = [exc for exc in errors if getattr(exc, 'sqlstate', None) != '40P01']  # the dates are changed by the test itself, without any order
        self.assertEqual(errors, [])
        self.work()
        for item in items:
            row = self.sql('SELECT version,deleted FROM memory.memory_items WHERE id=%s', item)[0]
            if row['deleted']:
                trash.restore(self.store, self.admin, 'p', item, row['version'])
        self.work()
        live = {(row['id'], row['version']) for row in self.sql('SELECT id,version FROM memory.memory_items WHERE NOT deleted')}
        self.assertEqual(len(live), 12)
        groups = self.groups()
        self.assertEqual({key for key in live if groups.get(key, 0) < 1}, set(), 'live, and without a vector or without its fragments')


class EachDay(VectorDatabase):
    def setUp(self):
        super().setUp()
        for _ in range(3):
            self.note(self.note(), 2, event_type='delete')
        self.age()
        self.apart = Store(self.dsn)

    def runs(self):
        return [json.loads(row['resource_id']) for row in self.sql("SELECT resource_id FROM memory.audit_events WHERE action='vectors_prune' ORDER BY id")]

    def yesterday(self):
        self.sql("UPDATE memory.audit_events SET happened_at=happened_at-interval '25 hours' WHERE action='vectors_prune'")

    def test_once_a_day_however_often_the_worker_starts(self):
        Daily(self.apart, 7).run()
        self.assertEqual((self.runs(), self.groups()), ([{'days': 7, 'deleted': 3}], {}))
        self.note(self.note(), 2, event_type='delete')
        self.age()
        Daily(self.apart, 7).run()
        self.assertEqual((len(self.runs()), len(self.groups())), (1, 1), 'another process, the same day')
        self.yesterday()
        Daily(self.apart, 7).run()
        self.assertEqual((self.runs()[-1], self.groups()), ({'days': 7, 'deleted': 1}, {}))
        self.yesterday()
        Daily(self.apart, 7).run()
        self.assertEqual(self.runs()[-1], {'days': 7, 'deleted': 0}, 'a run that deletes nothing says so as well')

    def test_two_workers_at_once_do_it_once(self):
        """Many times, with both at the claim together and an audit that takes a while to read: whoever gets the turn when the other one has just ended has to see it (with the turn and the look
        in one statement it did not)."""
        real = Daily._prune
        self.sql("INSERT INTO memory.audit_events(action,resource_id) SELECT 'x','y' FROM generate_series(1,60000)")
        for turn in range(12):
            gate = threading.Barrier(2)

            class Together(Daily):
                waited = False

                @contextlib.contextmanager
                def _transaction(self, *limit):
                    with super()._transaction(*limit) as c:
                        if not self.waited:
                            self.waited = True
                            gate.wait(10)
                        yield c
            with self.subTest(turn=turn), patch.object(Daily, '_prune', autospec=True, side_effect=real) as pruned:
                threads = [threading.Thread(target=Together(Store(self.dsn), 7).run) for _ in range(2)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(30)
                self.assertEqual(pruned.call_count, 1)
                self.assertEqual(self.runs(), [{'days': 7, 'deleted': 0 if turn else 3}])
            self.sql("DELETE FROM memory.audit_events WHERE action='vectors_prune'")

    def test_with_zero_days_it_does_nothing_and_the_review_does_not_turn_it_off(self):
        Daily(self.apart, 0).run()
        self.assertEqual((self.runs(), len(self.groups())), ([], 3))
        with patch.dict(os.environ, {'MEMORY_DSN': self.dsn, 'MEMORY_ARCHIVE_AFTER_DAYS': '0'}):
            settings = config.Settings.from_env()
        self.assertEqual((settings.archive_after_days, settings.prune_vectors_days), (0, 7))

    def test_a_failure_is_written_down_and_waits_for_the_next_day(self):
        with patch.object(vectors_prune, 'prune_vectors', side_effect=RuntimeError('x')), self.assertLogs('kairos', 'WARNING') as logs:
            Daily(self.apart, 7).run()
        self.assertEqual(self.runs(), [{'days': 7, 'error': 'failed'}])
        self.assertIn('vectors_prune_failed', ' '.join(logs.output))
        Daily(self.apart, 7).run()
        self.assertEqual(len(self.runs()), 1)

    def test_to_stop_ends_it_at_once_and_it_stays_interrupted(self):
        daily = Daily(self.apart, 7)

        def slow(store, *_, **__):
            with store.transaction() as c:
                c.execute('SELECT pg_sleep(30)')
        with patch.object(vectors_prune, 'prune_vectors', slow):
            thread = threading.Thread(target=daily.run)
            thread.start()
            time.sleep(1)
            started = time.monotonic()
            daily.stop()
            thread.join(20)
        self.assertFalse(thread.is_alive())
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual(self.runs(), [{'error': 'interrupted'}])

    def test_the_cap_of_the_day(self):
        with patch.object(vectors_prune, 'DAILY_MAX', 2):
            Daily(self.apart, 7).run()
        self.assertEqual((self.runs(), len(self.groups())), ([{'days': 7, 'deleted': 2}], 1))

    def command(self, *argv, **environ):
        out = io.StringIO()
        with patch.dict(os.environ, {'MEMORY_DSN': self.dsn, **environ}), contextlib.redirect_stdout(out):
            admin.main(['prune-tables', *argv])
        return json.loads(out.getvalue())['tables']

    def test_the_command_has_them_as_one_more_table(self):
        self.assertEqual(self.command('--dry-run')['embeddings']['would_delete'], 3)
        self.assertNotIn('embeddings', self.command('--table', 'jobs'))
        self.assertEqual(self.command('--table', 'embeddings', MEMORY_PRUNE_VECTORS_DAYS='0')['embeddings']['skipped'], 'no_window')
        self.assertEqual(len(self.groups()), 3)
        only = self.command('--table', 'embeddings')
        self.assertEqual((list(only), only['embeddings']['deleted'], self.groups()), (['embeddings'], 3, {}))


class TheSetting(unittest.TestCase):
    def test_the_days(self):
        for given, days in (({}, 7), ({'MEMORY_PRUNE_VECTORS_DAYS': ''}, 7), ({'MEMORY_PRUNE_VECTORS_DAYS': '0'}, 0), ({'MEMORY_PRUNE_VECTORS_DAYS': ' 36500 '}, 36500)):
            self.assertEqual(config.prune_vectors_days(given), days)
        for bad in ('-1', '36501', '1.5', 'siete', '٣', '99999999'):
            with self.assertRaisesRegex(ValueError, 'MEMORY_PRUNE_VECTORS_DAYS'):
                config.prune_vectors_days({'MEMORY_PRUNE_VECTORS_DAYS': bad})


if __name__ == '__main__':
    unittest.main()
