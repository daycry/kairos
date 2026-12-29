"""How long a large database takes to restore, to compact and to erase in (the limits of section 5 of ready-for-vps). Not a test of the suite: the name keeps it out of the discovery.

It makes databases of its own next to the one of MEMORY_TEST_DSN, so it runs only with an isolated PostgreSQL, and drops them at the end: `python -m memory_platform.tests.measure_restore`.

MEASURE_ITEMS memories, each with its event, its version, one vector and one fragment of 768 dimensions, as in the advanced deployment. The vectors are random around a few centres.
"""
import json
import os
import statistics
import subprocess
import tempfile
import threading
import time
import uuid

import psycopg
from psycopg.conninfo import make_conninfo

from memory_platform import erasure
from memory_platform.admin import pg_environment, store_fingerprints
from memory_platform.config import migration_maintenance_work_mem
from memory_platform.passwords import EXTERNAL_PASSWORD_HASH
from memory_platform.store import Store
from memory_platform.store_vectors import migrate_vector_indexes
from memory_platform.vectors_prune import prune_vectors

ITEMS = int(os.environ.get('MEASURE_ITEMS', '10000'))
STALE = int(os.environ.get('MEASURE_STALE', '10000'))  # vectors that the clean-up deletes before the vacuum
ERASED = int(os.environ.get('MEASURE_ERASED', '10'))
ONLY = os.environ.get('MEASURE_ONLY', 'restore,erase,vacuum').split(',')
MODEL, DIMS = 'nomic-embed-text', 768
SEARCH = "SELECT item_id FROM memory.embeddings WHERE model='nomic-embed-text' AND dims=768 ORDER BY (embedding::vector(768)) <=> (%s::vector)::vector(768) LIMIT 20"


def say(what, **values):
    print('MEASURE', what, json.dumps({'items': ITEMS, **values}), flush=True)


def clock(call):
    begun = time.monotonic()
    result = call()
    return round(time.monotonic() - begun, 1), result


def seed(dsn):
    store = Store(dsn, embedding_enabled=True)
    store.migrate()
    actor = {'id': str(uuid.uuid4()), 'credential_type': 'bootstrap'}
    with store.transaction() as c:
        c.execute('INSERT INTO memory.actors(id,username,password_hash,is_admin) VALUES(%s,%s,%s,true)', (actor['id'], 'm-' + actor['id'][:8], EXTERNAL_PASSWORD_HASH))
    store.create_project(actor, {'id': 'p1', 'title': 'Project 1'})
    with psycopg.connect(dsn) as c:
        for (index,) in c.execute("SELECT indexname FROM pg_indexes WHERE schemaname='memory' AND indexdef LIKE '%hnsw%'").fetchall():
            c.execute(f'DROP INDEX memory.{index}')
        body = "jsonb_build_object('item_id','i'||n,'version',1,'event_type','note','payload',jsonb_build_object('title','Nota '||n,'content',repeat('texto '||n||' ',80)))"
        c.execute(f"INSERT INTO memory.events(id,project_id,canonical_hash,body,receipt) SELECT 'e'||n,'p1',repeat('b',64),{body},'{{\"jobs\":[]}}' FROM generate_series(1,%s) n", (ITEMS,))
        c.execute(f"INSERT INTO memory.item_versions(project_id,item_id,version,canonical_hash,body) SELECT 'p1','i'||n,1,repeat('b',64),{body} FROM generate_series(1,%s) n", (ITEMS,))
        c.execute("""INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector)
            SELECT 'p1','i'||n,1,repeat('b',64),'note',jsonb_build_object('title','Nota '||n,'content',repeat('texto '||n||' ',80)),'s','a',clock_timestamp(),to_tsvector('simple','x') FROM generate_series(1,%s) n""", (ITEMS,))
        c.execute(f'CREATE TEMP TABLE centre AS SELECT k,ARRAY(SELECT random()-0.5+k*0 FROM generate_series(1,{DIMS})) AS v FROM generate_series(0,49) k')
        c.execute("""INSERT INTO memory.embeddings(project_id,item_id,resource_type,version,canonical_hash,model,vector,chunked,created_at)
            SELECT 'p1','i'||n,'item',1,repeat('b',64),%s,ARRAY(SELECT x+(random()-0.5)*0.6+n*0 FROM unnest(centre.v) x),true,clock_timestamp()-interval '30 days'
            FROM generate_series(1,%s) n JOIN centre ON centre.k=n%%50""", (MODEL, ITEMS))
        c.execute('UPDATE memory.embeddings SET embedding=vector::vector WHERE embedding IS NULL')
        c.execute("""INSERT INTO memory.embedding_chunks(project_id,item_id,resource_type,version,canonical_hash,model,ordinal,char_start,char_end,embedding,created_at)
            SELECT project_id,item_id,resource_type,version,canonical_hash,model,0,0,100,embedding,created_at FROM memory.embeddings""")
        c.execute(f"SET maintenance_work_mem='{os.environ.get('MEASURE_SEED_MEMORY', '1500MB')}'; SET max_parallel_maintenance_workers=0")
        migrate_vector_indexes(c)
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute('VACUUM ANALYZE')
        size = {table: c.execute('SELECT pg_total_relation_size(%s)/1048576', ('memory.' + table,)).fetchone()[0] for table in ('embeddings', 'embedding_chunks', 'events', 'item_versions')}
    return store, actor, size


def restore(base, dsn, store, folder):
    """The same copy with what PostgreSQL gives by default, as before 0.14.0, and with the options of `restore-check`."""
    dump = folder + '/large.dump'
    with pg_environment(dsn) as environment:
        seconds, _ = clock(lambda: subprocess.run(['pg_dump', '--dbname=service=memory', '-Fc', '--compress=1', '--file', dump], env=environment, check=True))
    say('dump', seconds=seconds, megabytes=os.path.getsize(dump) // 1048576)
    say('fingerprints', seconds=clock(lambda: store_fingerprints(store))[0])
    ours = f'-c maintenance_work_mem={migration_maintenance_work_mem()} -c max_parallel_maintenance_workers=0'
    ways = {'default': '', 'ours': ours, **({'more memory': os.environ['MEASURE_MORE']} if os.environ.get('MEASURE_MORE') else {})}
    for name, options in ways.items():
        if name not in os.environ.get('MEASURE_WAYS', ','.join(ways)).split(','):
            continue
        target = 'restored_' + uuid.uuid4().hex[:8]
        with psycopg.connect(base, autocommit=True) as c:
            c.execute(f'CREATE DATABASE {target}')
        try:
            with pg_environment(make_conninfo(base, dbname=target)) as environment:
                environment['PGOPTIONS'] = options + ' -c log_min_duration_statement=2000'
                seconds, done = clock(lambda: subprocess.run(['pg_restore', '--dbname=service=memory', '--no-owner', '--no-acl', '--exit-on-error', dump], env=environment, capture_output=True, text=True))
            say('restore', way=name, options=options, seconds=seconds, ended=done.returncode, said=done.stderr[-300:])
        finally:
            with psycopg.connect(base, autocommit=True) as c:
                c.execute(f'DROP DATABASE {target} WITH (FORCE)')


def erase(store, actor):
    def one(n):
        return erasure.erase(store, {'kind': 'memory', 'project_id': 'p1', 'id': f'i{ITEMS - n}', 'version': None}, actor, 'measure', statistics=False)['status']
    taken = []
    for n in range(ERASED):
        seconds, status = clock(lambda: one(n))
        assert status == 'erased', status
        taken.append(seconds)
    say('erase', each_seconds=round(statistics.median(taken), 2), longest=max(taken), of=len(taken), statistics_seconds=clock(lambda: erasure.refresh_statistics(store, 'memory'))[0])


def vacuum(dsn, store):
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute('ALTER TABLE memory.embeddings SET (autovacuum_enabled=off); ALTER TABLE memory.embedding_chunks SET (autovacuum_enabled=off)')
        asked = [row[0] for row in c.execute('SELECT vector::vector::text FROM memory.embeddings ORDER BY item_id LIMIT 30').fetchall()]
        c.execute("UPDATE memory.memory_items SET deleted=true WHERE id IN (SELECT 'i'||n FROM generate_series(1,%s) n)", (STALE,))

    def look(until, taken):
        with psycopg.connect(dsn, autocommit=True) as c:
            while not until.is_set():
                for vector in asked:
                    begun = time.perf_counter()
                    c.execute(SEARCH, (vector,)).fetchall()
                    taken.append((time.perf_counter() - begun) * 1000)
                    if until.is_set():
                        break
                until.wait(.2)

    def middle(taken):
        taken = sorted(taken[3:])
        return {'median_ms': round(statistics.median(taken), 1), 'p95_ms': round(taken[int(len(taken) * .95)], 1), 'of': len(taken)}
    before, stop = [], threading.Event()
    threading.Timer(8, stop.set).start()
    look(stop, before)
    seconds, report = clock(lambda: prune_vectors(store, 7))
    say('clean-up', deleted=report['deleted'], seconds=seconds)
    for table in ('embeddings', 'embedding_chunks'):
        during, stop = [], threading.Event()
        thread = threading.Thread(target=look, args=(stop, during))
        thread.start()
        with psycopg.connect(dsn, autocommit=True) as c:  # the pace of autovacuum: it rests 2 ms each 200 units of cost
            c.execute('SET vacuum_cost_delay=2; SET vacuum_cost_limit=200')
            seconds, _ = clock(lambda: c.execute(f'VACUUM memory.{table}'))
        stop.set()
        thread.join()
        say('vacuum', table=table, dead=report['deleted'], live=ITEMS - report['deleted'], seconds=seconds, search_before=middle(before), search_during=middle(during) if len(during) > 5 else None)


def main():
    os.environ['MEMORY_VECTOR_INDEXES'] = f'{MODEL}:{DIMS}'
    base, name = os.environ['MEMORY_TEST_DSN'], 'large_' + uuid.uuid4().hex[:10]
    with psycopg.connect(base, autocommit=True) as c:
        c.execute(f'CREATE DATABASE {name}')
    dsn = make_conninfo(base, dbname=name)
    try:
        seconds, (store, actor, size) = clock(lambda: seed(dsn))
        say('seed', seconds=seconds, megabytes=size)
        if 'erase' in ONLY:
            erase(store, actor)
        if 'restore' in ONLY:
            with tempfile.TemporaryDirectory() as folder:
                restore(base, dsn, store, folder)
        if 'vacuum' in ONLY:
            vacuum(dsn, store)
    finally:
        with psycopg.connect(base, autocommit=True) as c:
            c.execute(f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')


if __name__ == '__main__':
    main()
