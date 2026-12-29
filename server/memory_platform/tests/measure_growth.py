"""What the vectors that nobody uses cost, and which finished jobs could go (T-01 of ready-for-vps). Not a test of the suite: the name keeps it out of the discovery.

It writes to a database of its own next to the one of MEMORY_TEST_DSN, so it runs only with the isolated PostgreSQL of the tests (`run_postgres`), and drops it at the end.

ITEMS memories, each with VERSIONS versions: one vector is current and the others are not. The vectors are random around a few centres, as the ones of real texts of one subject are.
"""
import hashlib
import json
import os
import statistics
import time
import unittest
import uuid

import psycopg
from psycopg.conninfo import make_conninfo

from memory_platform.config import vector_indexes
from memory_platform.passwords import EXTERNAL_PASSWORD_HASH
from memory_platform.store import Store
from memory_platform.store_vectors import migrate_vector_indexes
from memory_platform.tests.test_store import create_core, event, extraction_receipt
from memory_platform.vectors_prune import prune_vectors

ITEMS = int(os.environ.get('MEASURE_ITEMS', '10000'))
VERSIONS = int(os.environ.get('MEASURE_VERSIONS', '3'))
SEARCHES = 40
SIZES = ('embeddings', 'embedding_chunks', 'memory_items')
EXACT = """SELECT e.item_id FROM memory.embeddings e JOIN memory.memory_items i ON i.project_id=e.project_id AND i.id=e.item_id AND i.version=e.version
    WHERE e.model=%s ORDER BY e.embedding <=> %s::vector,e.item_id LIMIT 20"""


class MeasureGrowth(unittest.TestCase):
    def test_the_vectors_that_nobody_uses(self):
        os.environ['MEMORY_VECTOR_INDEXES'] = 'multilingual-e5-small:384'  # the model of the quick package
        self.addCleanup(os.environ.pop, 'MEMORY_VECTOR_INDEXES')
        model, dims = vector_indexes()[0]
        base, name = os.environ['MEMORY_TEST_DSN'], 'growth_' + uuid.uuid4().hex[:10]
        with psycopg.connect(base, autocommit=True) as admin:
            admin.execute(f'CREATE DATABASE {name}')
        dsn = make_conninfo(base, dbname=name)
        try:
            store = Store(dsn, embedding_enabled=True)
            store.migrate()
            actor = {'id': str(uuid.uuid4()), 'credential_type': 'bootstrap'}
            with store.transaction() as c:
                c.execute('INSERT INTO memory.actors(id,username,password_hash,is_admin) VALUES(%s,%s,%s,true)', (actor['id'], 'm-' + actor['id'][:8], EXTERNAL_PASSWORD_HASH))
            store.create_project(actor, {'id': 'p1', 'title': 'Project 1'})
            started = time.monotonic()
            with psycopg.connect(dsn) as c:
                c.execute('SELECT setseed(0.5)')
                c.execute("""INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector)
                    SELECT 'p1','i'||n,%s,repeat('b',64),'note',jsonb_build_object('title','Nota '||n,'content','texto '||n),'s','a',clock_timestamp(),to_tsvector('simple','x') FROM generate_series(1,%s) n""", (VERSIONS, ITEMS))
                c.execute(f'CREATE TEMP TABLE centre AS SELECT k,ARRAY(SELECT random()-0.5+k*0 FROM generate_series(1,{dims})) AS v FROM generate_series(0,49) k')
                for (index,) in c.execute("SELECT indexname FROM pg_indexes WHERE schemaname='memory' AND tablename='embeddings' AND indexdef LIKE '%hnsw%'").fetchall():
                    c.execute(f'DROP INDEX memory.{index}')  # built after the load, which is faster
                c.execute(f"""INSERT INTO memory.embeddings(project_id,item_id,resource_type,version,canonical_hash,model,vector,chunked)
                    SELECT 'p1','i'||n,'item',number,repeat('b',64),%s,ARRAY(SELECT x+(random()-0.5)*0.6+n*0 FROM unnest(centre.v) x),false
                    FROM generate_series(1,%s) n CROSS JOIN generate_series(1,%s) number JOIN centre ON centre.k=n%%50""", (model, ITEMS, VERSIONS))
                c.execute("SET maintenance_work_mem='512MB'; SET max_parallel_maintenance_workers=0")  # a container has 64 MB of shared memory
                migrate_vector_indexes(c)
            with psycopg.connect(dsn, autocommit=True) as c:
                c.execute('ANALYZE')
                asked = [row[0] for row in c.execute("SELECT vector FROM memory.embeddings WHERE version=%s ORDER BY item_id LIMIT %s", (VERSIONS, SEARCHES)).fetchall()]
            seeded = round(time.monotonic() - started, 1)

            def look():
                taken, found = [], []
                for vector in asked[:3]:
                    store.search_vectors(actor, ['p1'], vector, model, 20)
                for vector in asked:
                    begun = time.perf_counter()
                    rows = store.search_vectors(actor, ['p1'], vector, model, 20)
                    taken.append((time.perf_counter() - begun) * 1000)
                    found.append([row['item_id'] if 'item_id' in row else row['id'] for row in rows])
                with psycopg.connect(dsn) as c:
                    size = {table: round(c.execute('SELECT pg_total_relation_size(%s)', ('memory.' + table,)).fetchone()[0] / 1048576, 1) for table in SIZES}
                taken.sort()
                return {'median_ms': round(statistics.median(taken), 1), 'p95_ms': round(taken[int(len(taken) * .95)], 1), 'megabytes': size}, found
            with psycopg.connect(dsn) as c:
                c.execute('SET LOCAL enable_indexscan=off')
                exact = [{row[0] for row in c.execute(EXACT, (model, str(vector))).fetchall()} for vector in asked]

            def right(found):
                """The part of the exact answer that the index gives."""
                return round(sum(len(set(one) & wanted) for one, wanted in zip(found, exact)) / sum(map(len, exact)), 4)
            before, first = look()
            with psycopg.connect(dsn, autocommit=True) as c:
                begun = time.monotonic()
                c.execute("UPDATE memory.embeddings SET created_at=created_at-interval '8 days'")
                begun = time.monotonic()
                gone = prune_vectors(store, 7)['deleted']
                deleted = round(time.monotonic() - begun, 2)
                begun = time.monotonic()
                c.execute('VACUUM ANALYZE memory.embeddings')
                vacuum = round(time.monotonic() - begun, 1)
            after, second = look()
            print('MEASURE vectors', json.dumps({'items': ITEMS, 'versions': VERSIONS, 'dims': dims, 'seed_seconds': seeded, 'before': before, 'after': after, 'deleted_rows': gone, 'delete_seconds': deleted,
                                                 'vacuum_seconds': vacuum, 'right_before': right(first), 'right_after': right(second), 'same_answer': sum(a == b for a, b in zip(first, second)), 'of': len(first)}), flush=True)
        finally:
            with psycopg.connect(base, autocommit=True) as admin:
                admin.execute(f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')

    def test_the_finished_jobs_that_could_go(self):
        """40 memories of three versions, extracted, and 40 documents of three versions: every job is finished as the worker does it."""
        store, admin, project = create_core(extraction=True)
        store.embedding_enabled = True
        for n in range(40):
            item, document = str(uuid.uuid4()), str(uuid.uuid4())
            for version in (1, 2, 3):
                store.ingest_event(admin, event(project, generate=True, item_id=item, version=version))
                text = 'texto %d de la version %d' % (n, version)
                store.publish_document(admin, project, {'document_id': document, 'version': version, 'title': 'Documento', 'content': text, 'validation': {'status': 'validated', 'evidence': ['fixture'], 'validated_by': 'test'},
                                                        'source': {'uri': 'fixture://%d' % n, 'sha256': hashlib.sha256(text.encode()).hexdigest()}})
                while job := store.claim_job('measure'):
                    store.complete_job(job['id'], job['fence'], extraction_receipt() if job['destination'] == 'extract' else {'vector': [0.1, 0.2, 0.3], 'embedding': [0.1, 0.2, 0.3], 'model': 'fixture', 'verified': True, 'status': 'verified'})
        with store.transaction() as c:
            rows = c.execute("""SELECT t.resource_type,t.destination,t.state,count(*) AS jobs,
                count(*) FILTER (WHERE EXISTS (SELECT 1 FROM memory.events e, jsonb_array_elements_text(e.receipt->'jobs') AS cited(id) WHERE e.project_id=t.project_id AND cited.id=t.id)) AS cited,
                count(*) FILTER (WHERE EXISTS (SELECT 1 FROM memory.memory_items i WHERE t.resource_type<>'document' AND i.project_id=t.project_id AND i.id=t.item_id AND i.version=t.version)
                    OR EXISTS (SELECT 1 FROM memory.documents d WHERE t.resource_type='document' AND d.project_id=t.project_id AND d.id=t.item_id AND d.version=t.version)) AS of_the_current_version
                FROM memory.jobs t WHERE t.project_id=%s GROUP BY 1,2,3 ORDER BY 1,2,3""", (project,)).fetchall()
        print('MEASURE jobs', json.dumps([dict(row) for row in rows]), flush=True)
