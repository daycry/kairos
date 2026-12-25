"""CA-51 (T-96): an installation of 0.4.2 updates to this release and loses nothing. The database is `release_042.sql`, which the code of the tag wrote (`release_042_seed.py`), and not a
reconstruction: users, keys, sessions, memories, documents and jobs as that release left them, also the ones that an update finds halfway."""
import json
import os
from pathlib import Path
import unittest
import uuid

from fastapi.testclient import TestClient

from memory_platform.app import create_app
from memory_platform.auth import Auth
from memory_platform.config import Settings
from memory_platform.store import Store
from memory_platform.tests.chain_harness import ChainClient

ORIGIN = 'https://kairos.example.com'
RELEASE = Path(__file__).with_name('release_042.sql')
# The tokens that `release_042_seed.py` gave: the first four are the ones of the two sessions and their CSRF.
SESSIONS = {name: f'synthetic-042-{number:02d}-' + 'x' * 40 for name, number in (('ana', 0), ('berto', 2))}
KEYS = {name: f'mp_synthetic-042-{number:02d}-' + 'x' * 40 for number, name in enumerate(('ana reads', 'berto writes', 'dated', 'to rotate', 'revoked', 'rotated'), 4)}
GUIDE, FENCING = '00000000-0000-4000-8000-000000004206', '00000000-0000-4000-8000-000000004201'


class UpgradeFrom042Tests(unittest.TestCase):
    def setUp(self):
        dsn = os.getenv('MEMORY_TEST_DSN')
        if not dsn:
            raise unittest.SkipTest('MEMORY_TEST_DSN must point to an isolated PostgreSQL test database')
        import psycopg
        from psycopg.conninfo import make_conninfo
        self.psycopg, self.base_dsn, self.name = psycopg, dsn, 'up042_' + uuid.uuid4().hex[:12]
        with psycopg.connect(dsn, autocommit=True) as admin:
            admin.execute(f'CREATE DATABASE {self.name}')
        self.addCleanup(self.drop)
        self.dsn = make_conninfo(dsn, dbname=self.name)
        with psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute(RELEASE.read_text(encoding='utf-8'))
        with psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute('SELECT array_agg(version ORDER BY version) FROM memory.schema_versions').fetchone()[0], list(range(1, 16)), 'the fixture must be release 0.4.2')
            # The update is made the same day: the sessions and the grace of the rotated key would have ended by now.
            c.execute("UPDATE memory.web_sessions SET expires_at=clock_timestamp()+interval '6 hours'")
            c.execute("UPDATE memory.api_keys SET expires_at=clock_timestamp()+interval '23 hours' WHERE replaced_by IS NOT NULL")
            self.columns = {table: names for table, names in c.execute("SELECT table_name,array_agg(column_name::text ORDER BY ordinal_position) FROM information_schema.columns "
                                                                       "WHERE table_schema='memory' GROUP BY table_name")}
        self.before = self.content()
        self.store = Store(self.dsn)

    def drop(self):
        with self.psycopg.connect(self.base_dsn, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS {self.name} WITH (FORCE)')

    def content(self):
        """Every row of every table of 0.4.2, with the columns of 0.4.2."""
        with self.psycopg.connect(self.dsn) as c:
            return {table: sorted(json.dumps(row, sort_keys=True) for row, in c.execute(f'SELECT to_jsonb(t) FROM (SELECT {",".join(names)} FROM memory.{table}) t'))
                    for table, names in self.columns.items()}

    def test_every_row_of_every_table_is_still_there_with_the_same_content(self):
        empty = {table for table, rows in self.before.items() if not rows}
        self.assertEqual(empty, {'corpus_answers'}, 'only the generated answers, which need a language model, have no data in the fixture')
        for attempt in ('the update', 'the same update again'):
            self.store.migrate()
            after = self.content()
            added = set(after.pop('schema_versions')) - set(self.before['schema_versions'])
            self.assertEqual({json.loads(row)['version'] for row in added}, set(range(16, 16 + len(added))))
            self.assertTrue(added)
            for table, rows in after.items():
                with self.subTest(attempt=attempt, table=table):
                    self.assertEqual(len(rows), len(self.before[table]))
                    self.assertEqual(rows, self.before[table])

    def test_the_keys_and_the_open_sessions_still_enter_and_the_dead_ones_do_not(self):
        self.store.migrate()
        with TestClient(create_app(Settings(self.dsn, allowed_origins=(ORIGIN,)), store=self.store), base_url=ORIGIN) as client:
            for name, username in (('ana reads', 'ana'), ('berto writes', 'berto'), ('dated', 'ana'), ('to rotate', 'ana'), ('rotated', 'ana')):
                with self.subTest(key=name):
                    answer = client.get('/v1/auth/me', headers={'Authorization': 'Bearer ' + KEYS[name]})
                    self.assertEqual((answer.status_code, answer.json().get('actor', {}).get('username'), answer.json().get('actor', {}).get('project_ids')), (200, username, ['atlas']))
            self.assertEqual(client.get('/v1/auth/me', headers={'Authorization': 'Bearer ' + KEYS['revoked']}).status_code, 401)
            read = {'Authorization': 'Bearer ' + KEYS['ana reads']}
            self.assertEqual(client.get(f'/v1/projects/atlas/documents/{GUIDE}', headers=read).json()['version'], 2)
            for words, item, content in (('fencing plazo', FENCING, 'La proyección usa fencing y un plazo.'),
                                         ('migración comprobación', GUIDE, 'Primero la copia, después la migración y al final la comprobación.')):
                with self.subTest(search=words):
                    found = client.post('/v1/search', headers=read, json={'project_ids': ['atlas'], 'q': words, 'semantic': False}).json()['items']
                    self.assertEqual([content in json.dumps(row, ensure_ascii=False) for row in found if row['item_id'] == item], [True], found)
            self.assertEqual(client.post('/v1/search', headers=read, json={'project_ids': ['brujula'], 'q': 'Brújula', 'semantic': False}).status_code, 404, 'no key gains a project')
        auth = Auth(self.store, [ORIGIN])
        self.assertEqual({name: auth.authenticate_session(token)['username'] for name, token in SESSIONS.items()}, {'ana': 'ana', 'berto': 'berto'})

    def test_a_key_of_042_reads_and_writes_through_kairos_mcp(self):
        self.store.migrate()
        with ChainClient(create_app(Settings('unused'), store=self.store, auth=Auth(self.store))) as client:
            def call(key, tool, **arguments):
                answer = client.chain.post('/mcp/', headers={'Authorization': 'Bearer ' + KEYS[key], 'Accept': 'application/json, text/event-stream'},
                                           json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': tool, 'arguments': arguments}}).json()['result']
                return answer.get('isError', False), answer['content'][0]['text']
            self.assertEqual(call('berto writes', 'work_state_write', project='atlas', list='release', fields={'task': 'Comprobar', 'status': 'doing'}, request_id='after-the-update')[0], False)
            refused, text = call('ana reads', 'work_state_read', project='atlas', list='release', includeClosed=True)
            self.assertFalse(refused, text)

    def test_the_worker_goes_on_with_the_jobs_that_were_waiting(self):
        self.store.migrate()
        with self.store.transaction() as c:
            left = {row['id']: (row['state'], row['attempts']) for row in c.execute("SELECT id,state,attempts FROM memory.jobs WHERE state='running' OR state='unknown' OR (state='pending' AND available_at<now())")}
        self.assertEqual(sorted(left.values()), [('pending', 0), ('running', 1), ('unknown', 1)], 'never started, cut by the stop of the worker, and without an answer of the provider')
        for _ in range(len(left)):
            job = self.store.claim_job('worker-now')
            self.assertEqual(job['attempts'], left.pop(job['id'])[1] + 1)
            self.assertTrue(self.store.complete_job(job['id'], job['fence'], {'vector': [1.0] + [0.0] * 767, 'model': 'nomic-embed-text', 'canonical_hash': job['canonical_hash'], 'verified': True}))
        self.assertEqual(left, {})

    def test_the_administrator_links_a_google_account_and_the_password_is_not_needed(self):
        """CA-51: nobody loses the entry, because the operator prepares it before or after the update."""
        self.store.migrate()
        self.store.operator_link_identity('ana', 'ana@example.com')
        ana, = self.store.operator_list_identities('ana')
        self.assertEqual((ana['administrator'], ana['disabled'], [link['email'] for link in ana['pending']]), (True, False, ['ana@example.com']))
        carla, = self.store.operator_list_identities('carla')
        self.assertTrue(carla['disabled'], 'a disabled user is still disabled')


if __name__ == '__main__':
    unittest.main()
