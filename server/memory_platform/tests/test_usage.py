"""T-03 of memory-learning: how many times each memory is injected, cited and opened. On isolated PostgreSQL; the erasures are the real `erasure.erase`."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import threading
import time
import unittest
from unittest.mock import MagicMock, call, patch
import uuid

from fastapi.testclient import TestClient
from psycopg import errors as pg_errors
from psycopg.conninfo import make_conninfo

from memory_platform import erasure, limits, mcp, observability, usage
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.errors import MemoryError
from memory_platform.models import UsageBatch
from memory_platform.retrieval import Retrieval
from memory_platform.store import Store
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.schema_history import SCHEMA_V21
from memory_platform.tests.test_erasure import OTHER, REASON, SECRET, ErasureFixture
from memory_platform.tests.test_migrations_additive import additive_violations, assert_contiguous_versions, catalog_snapshot, latest_version

ORIGIN = 'https://memory.example'
PACKAGE = Path(usage.__file__).parent
DAY = timedelta(days=1)


def total(name):
    return observability.REGISTRY.get_sample_value(name) or 0.0


def reader(key='k1', person='u1', **more):
    return {'id': person, 'credential_type': 'bearer', 'key_id': key, **more}


class UsageFixture(ErasureFixture):
    def setUp(self):
        super().setUp()
        self.store.create_project(self.admin, {'id': 'p2', 'title': 'Project 2'})
        self.store.set_policy(self.admin, 'p2', {'capture_mode': 'full', 'temporal_projection': False})
        self.counter = self.store.usage = usage.UsageCounter(self.store)
        self.root = sign_in(self.auth, 'root-user')['actor']
        self.today = datetime.now(timezone.utc).date()

    def key(self, *projects, scopes=('read',)):
        """A new key: `(actor, headers)`."""
        made = self.store.create_key(self.root, {'name': 'reader', 'project_ids': list(projects or ('p1',)), 'scopes': list(scopes)})
        return self.auth.authenticate_bearer(made['token']), {'Authorization': 'Bearer ' + made['token']}

    def memory(self, word=OTHER, **changes):
        return self.ingest(word, **changes)[0]['item_id']

    def rows(self, *items):
        """`{(memory, day): (injected, cited, opened)}` as the table has it."""
        found = self.sql('SELECT item_id,day,injected,cited,opened FROM memory.item_usage')
        return {(row['item_id'], row['day']): (row['injected'], row['cited'], row['opened']) for row in found if not items or row['item_id'] in items}

    def upload(self, actor, *items, project='p1', event_id=None, day=None, **counts):
        """A batch with the same counts for each memory."""
        batch = {'event_id': event_id or str(uuid.uuid4()), 'items': [{'item_id': item, 'day': str(day or self.today), **(counts or {'injected': 3, 'cited': 1})} for item in items]}
        return usage.record(self.store, actor, project, UsageBatch.model_validate(batch))

    def opened(self, *items):
        """Somebody else opens them."""
        self.counter.opened(reader(uuid.uuid4().hex, uuid.uuid4().hex), 'p1', items)

    def client(self, **settings):
        client = TestClient(create_app(Settings(self.dsn, allowed_origins=(ORIGIN,), mount_mcp=False, write_quota_per_day=1000, **settings), store=self.store), raise_server_exceptions=False)
        self.counter = self.store.usage
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        return client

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

    def waiting(self, sessions):
        """Until that many sessions wait for a lock."""
        deadline = time.monotonic() + 30
        while self.sql('SELECT count(DISTINCT pid) AS n FROM pg_locks WHERE NOT granted')[0]['n'] < sessions:
            self.assertLess(time.monotonic(), deadline, 'nobody waits')
            time.sleep(0.02)

    def eraser(self, item, version=None):
        return lambda: erasure.erase(self.store, {'kind': 'memory', 'project_id': 'p1', 'id': item, 'version': version}, self.admin, REASON)


class RouteTests(UsageFixture):
    def setUp(self):
        super().setUp()
        self.web = self.client()
        self.actor, self.headers = self.key()

    def post(self, body, headers=None, project='p1'):
        return self.web.post(f'/v1/projects/{project}/usage', json=body, headers=headers or self.headers)

    def of_project(self, **params):
        return self.web.get('/v1/projects/p1/usage', params=params, headers=self.headers)

    def of_note(self, item, project='p1'):
        return self.web.get(f'/v1/notes/{item}/usage', params={'project_id': project}, headers=self.headers)

    def batch(self, *items, **changes):
        return {'event_id': str(uuid.uuid4()), 'items': [{'item_id': item, 'day': str(self.today), 'injected': 3, 'cited': 1} for item in items], **changes}

    def test_a_batch_is_counted_and_read_back(self):
        first, second = self.memory(), self.memory()
        body = self.batch(first, second)
        body['items'].append({'item_id': first, 'day': str(self.today - 2 * DAY), 'opened': 2})
        answer = self.post(body)
        self.assertEqual((answer.status_code, answer.json()), (200, {'event_id': body['event_id'], 'accepted': 3, 'ignored': 0, 'duplicate': False}))
        self.assertEqual(self.rows(), {(first, self.today): (3, 1, 0), (first, self.today - 2 * DAY): (0, 0, 2), (second, self.today): (3, 1, 0)})
        self.assertEqual(self.of_project().json(), {'project_id': 'p1', 'days': 30, 'measured_since': str(self.today), 'injected': 6, 'cited': 2, 'opened': 2, 'items_used': 2, 'rate': 0.3333})
        self.assertEqual(self.of_note(first).json(), {'item_id': first, 'measured_since': str(self.today), 'injected': 3, 'cited': 1, 'opened': 2, 'last_used_at': str(self.today)})

    def test_without_measures_it_says_so(self):
        """What Kairos counts by itself (`opened`) is not a measure: only a client says what was injected and cited."""
        item, other = self.memory(), self.memory()
        self.opened(item)
        self.counter.flush(force=True)
        self.assertEqual(self.of_project().json(), {'project_id': 'p1', 'days': 30, 'measured_since': None, 'injected': 0, 'cited': 0, 'opened': 1, 'items_used': 1, 'rate': None})
        self.assertEqual(self.of_note(item).json(), {'item_id': item, 'measured_since': None, 'injected': 0, 'cited': 0, 'opened': 1, 'last_used_at': str(self.today)})
        self.upload(self.actor, other, injected=2)  # injected and never used
        self.assertEqual(self.of_note(other).json(), {'item_id': other, 'measured_since': str(self.today), 'injected': 2, 'cited': 0, 'opened': 0, 'last_used_at': None})

    def test_the_days_bound_the_counts_and_not_since_when_it_is_measured(self):
        item = self.memory()
        for back in (0, 1, 6, 7, 30):
            self.upload(self.actor, item, day=self.today - back * DAY, injected=1, cited=2)
        self.assertEqual([self.of_project(days=days).json()['injected'] for days in (1, 7, 8, 180)], [1, 3, 4, 5])
        found = self.of_project(days=1).json()
        self.assertEqual((found['measured_since'], found['rate']), (str(self.today - 30 * DAY), 1.0))  # more citations than injections is never above 1
        self.assertEqual([self.of_project(days=days).status_code for days in (0, 181)], [422, 422])

    def test_what_the_contract_does_not_admit(self):
        item = self.memory()
        good = self.batch(item)
        def change(**fields):
            return {**good, 'items': [{**good['items'][0], **fields}]}
        refused = {
            'no items': {**good, 'items': []}, '201 items': self.batch(*map(str, range(201))), 'repeated': self.batch(item, item), 'another field': {**good, 'actor': 'x'},
            'another field in an item': change(text='x'), 'nothing counted': change(injected=0, cited=0), 'negative': change(injected=-1), 'over 100': change(cited=101), 'no uuid': {**good, 'event_id': 'x'},
            'no day': change(day='yesterday'), 'no id': change(item_id=''), 'a long id': change(item_id='x' * 201), 'without event': {'items': good['items']}, 'a nul': change(item_id='a\x00b')}
        for name, body in refused.items():
            with self.subTest(name):
                answer = self.post(body)
                self.assertEqual((answer.status_code, answer.json()['error']['code']), (422, 'invalid_request'))
        self.assertEqual((self.rows(), self.sql('SELECT * FROM memory.usage_batches')), ({}, []))
        self.assertEqual(self.post(self.batch(*(str(uuid.uuid4()) for _ in range(200)))).json()['ignored'], 200)
        both = self.batch(item)
        both['items'].append({**both['items'][0], 'day': str(self.today - DAY)})  # the same memory on another day is not a repetition
        self.assertEqual(self.post(both).json()['accepted'], 2)

    def test_what_does_not_count_never_says_why(self):
        """A memory of another project, one that never existed, one withdrawn, one erased and a day out of the window: the same answer, alone and together."""
        live, theirs, withdrawn, erased = self.memory(), self.memory(project_id='p2'), self.memory(), self.memory(SECRET)
        self.ingest(OTHER, withdrawn, 2, event_type='delete')
        self.eraser(erased)()
        cases = [(theirs, self.today), (str(uuid.uuid4()), self.today), (withdrawn, self.today), (erased, self.today), (live, self.today - 31 * DAY), (live, self.today + 2 * DAY), (live, date.min), (live, date.max)]
        def send(*chosen):
            answer = self.post({'event_id': str(uuid.uuid4()), 'items': [{'item_id': item, 'day': day.isoformat(), 'cited': 1} for item, day in chosen]})
            return answer.status_code, {**answer.json(), 'event_id': None}
        self.assertEqual([send(case) for case in cases], [(200, {'event_id': None, 'accepted': 0, 'ignored': 1, 'duplicate': False})] * len(cases))
        self.assertEqual(send(*cases, (live, self.today)), (200, {'event_id': None, 'accepted': 1, 'ignored': len(cases), 'duplicate': False}))
        self.assertEqual(self.rows(), {(live, self.today): (0, 1, 0)})
        notes = [*(self.of_note(item) for item in (theirs, str(uuid.uuid4()), withdrawn, erased, 'not-an-id')), self.of_note(theirs, 'p2')]  # the last: a project that the key does not reach
        self.assertEqual({(note.status_code, json.dumps(note.json()['error'])) for note in notes}, {(404, json.dumps({'code': 'not_found', 'message': 'Resource not found'}))})

    def test_who_may_send_and_read(self):
        item = self.memory()
        _, writer = self.key(scopes=('write',))
        self.store.create_user(self.admin, {'username': 'bea', 'project_ids': ['p1'], 'scopes': ['write']})
        ana, bea = ({'Cookie': 'memory_session=' + found['session_token'], 'X-CSRF-Token': found['csrf_token'], 'Origin': ORIGIN} for found in (sign_in(self.auth, name) for name in ('ana', 'bea')))
        def codes(headers, project='p1'):
            return (self.post(self.batch(item), headers, project).status_code, self.web.get(f'/v1/projects/{project}/usage', headers=headers).status_code,
                    self.web.get(f'/v1/notes/{item}/usage', params={'project_id': project}, headers=headers).status_code)
        self.assertEqual(codes(self.headers), (200, 200, 200))
        self.assertEqual(codes(writer), (403, 403, 403))
        self.assertEqual(codes(ana), (403, 200, 200))  # a session never sends: it has no daily quota
        self.assertEqual(codes(bea), (403, 403, 403))
        self.assertEqual(codes(ana, 'nope'), (403, 404, 404))
        self.assertEqual(codes({'Authorization': 'Bearer nothing'}), (401, 401, 401))
        self.assertEqual((codes(self.headers, 'p2'), codes(self.headers, 'nope')), ((404, 404, 404),) * 2)

    def test_the_server_says_that_it_counts(self):
        self.assertIs(self.web.get('/v1/auth/me', headers=self.headers).json()['capabilities']['features']['usage'], True)

    def test_a_batch_is_one_write_of_the_quota_and_a_busy_one_says_when_to_come_back(self):
        item, other = self.memory(), self.memory()
        self.assertEqual(self.post(self.batch(item, other)).status_code, 200)
        self.assertEqual(self.web.app.state.limits.quota.used(self.actor['key_id']), 1)
        body = self.batch(item, other)
        with self.store.transaction() as c:
            c.execute('SELECT 1 FROM memory.memory_items WHERE id=%s FOR SHARE', (item,))
            answer = self.post(body)
        self.assertEqual((answer.status_code, answer.json()['error']['code'], answer.headers['Retry-After']), (503, 'store_busy', '1'))
        self.assertEqual(self.sql('SELECT count(*) AS n FROM memory.usage_batches')[0]['n'], 1)  # all or nothing: its receipt went back too
        self.assertEqual(self.post(body).json(), {'event_id': body['event_id'], 'accepted': 2, 'ignored': 0, 'duplicate': False})


class BatchTests(UsageFixture):
    def setUp(self):
        super().setUp()
        self.actor, _ = self.key('p1', 'p2')
        self.item, self.event_id = self.memory(), str(uuid.uuid4())

    def test_a_repeated_batch_changes_no_count(self):
        self.assertEqual(self.upload(self.actor, self.item, event_id=self.event_id), {'event_id': self.event_id, 'accepted': 1, 'ignored': 0, 'duplicate': False})
        before, again = self.rows(), {'event_id': self.event_id, 'accepted': 0, 'ignored': 0, 'duplicate': True}
        self.assertEqual(self.upload(self.actor, self.item, event_id=self.event_id), again)
        self.assertEqual(self.upload(self.actor, self.item, self.memory(), event_id=self.event_id, cited=50), again)  # with another body as well
        self.assertEqual(self.rows(), before)
        self.assertFalse(self.upload(self.actor, self.item, event_id=self.event_id, project='p2')['duplicate'])  # a receipt is of its project and says nothing to the others

    def test_the_same_batch_many_times_at_once_counts_once(self):
        with ThreadPoolExecutor(8) as pool:
            answers = list(pool.map(lambda _: self.upload(self.actor, self.item, event_id=self.event_id), range(8)))
        self.assertEqual(sorted((answer['accepted'], answer['duplicate']) for answer in answers), [(0, True)] * 7 + [(1, False)])
        self.assertEqual(self.rows(), {(self.item, self.today): (3, 1, 0)})

    def test_the_second_waits_a_second_for_the_first(self):
        with self.store.transaction() as c:
            c.execute('INSERT INTO memory.usage_batches(project_id,event_id) VALUES(%s,%s)', ('p1', self.event_id))
            with self.assertRaises(MemoryError) as caught:
                self.upload(self.actor, self.item, event_id=self.event_id)
        self.assertEqual((caught.exception.code, caught.exception.status_code, caught.exception.retry_after), ('store_busy', 503, 1))

    def test_a_count_stops_at_a_thousand(self):
        for _ in range(12):
            self.assertEqual(self.upload(self.actor, self.item, injected=100, cited=99)['accepted'], 1)
        self.assertEqual(self.rows(), {(self.item, self.today): (1000, 1000, 0)})

    def test_a_corrected_memory_goes_on_with_its_counts(self):
        self.upload(self.actor, self.item)
        self.ingest(OTHER, self.item, 2)
        self.assertEqual(self.upload(self.actor, self.item)['accepted'], 1)
        self.assertEqual(self.rows(), {(self.item, self.today): (6, 2, 0)})


class OpeningTests(UsageFixture):
    """What counts as opening a memory, and that counting costs the reading nothing."""
    def setUp(self):
        super().setUp()
        self.retrieval = Retrieval(self.store, Settings(self.dsn))
        self.addCleanup(self.retrieval.close)
        self.item = self.memory()
        self.ref = f'episodic:p1:{self.item}:1'

    def details(self, actor, *refs, **options):
        return asyncio.run(self.retrieval.details(actor, {'refs': list(refs or (self.ref,)), **options}))

    def observations(self, actor, **options):
        return self.agent.observations(actor, 'p1', ids=[self.item], limit=100, **options)

    def count(self, item=None):
        self.counter.flush(force=True)
        return self.rows().get((item or self.item, self.today), (0, 0, 0))[2]

    def test_opening_it_counts_once_a_day_for_each_credential(self):
        first, _ = self.key()
        self.details(first)
        self.assertEqual(self.count(), 1)
        self.details(first)
        self.observations(first)
        self.assertEqual(self.count(), 1)
        second, _ = self.key()
        self.observations(second)
        self.assertEqual(self.count(), 2)
        self.observations({**first, **self.key()[0], 'key_quota': {'root': first['key_id']}})  # the key that replaced the first one
        self.assertEqual(self.count(), 2)

    def test_the_routes_and_the_tools_count(self):
        client = self.client()
        for path, body in (('/v1/details', {'refs': [self.ref]}), ('/v1/projects/p1/observations/get', {'ids': [self.item]})):
            before, (_, headers) = self.count(), self.key()
            self.assertEqual(client.post(path, json=body, headers=headers).status_code, 200)
            self.assertEqual(self.count(), before + 1, path)
        server = mcp.create_mcp(self.retrieval, store=self.store)
        for tool, arguments in (('details', {'refs': [self.ref]}), ('get_observations', {'projectId': 'p1', 'ids': [self.item]})):
            before, (actor, _) = self.count(), self.key()
            token = mcp._actor.set(actor)
            try:
                asyncio.run(server.call_tool(tool, arguments))
            finally:
                mcp._actor.reset(token)
            self.assertEqual(self.count(), before + 1, tool)

    def test_what_is_not_opening_it(self):
        actor, headers = self.key(scopes=('read', 'write'))
        self.observations(actor, include_state=True)  # how kairos-mem synchronises
        self.observations(actor, include_state=True, include_content=False)
        self.observations(actor, include_content=False)
        self.agent.observations(actor, 'p1', 'content')
        self.observations(self.root)  # a session of the portal
        self.details(self.root)
        self.agent.build_corpus(actor, 'p1', 'all')
        self.agent.prime_corpus(actor, 'p1', 'all')
        self.agent.query_corpus(actor, 'p1', 'all', 'content')
        self.assertEqual((self.counter.pending(), self.count()), (0, 0))  # here, because `client()` brings another counter
        client = self.client()
        asked = {'project_ids': ['p1'], 'q': 'content'}
        for path, body in (('/v1/search', {**asked, 'semantic': False}), ('/v1/context', {**asked, 'semantic': False}), ('/v1/graph', asked), ('/v1/timeline', {'project_ids': ['p1']})):
            self.assertEqual(client.post(path, json=body, headers=headers).status_code, 200, path)
        for path in ('/v1/notes', '/v1/observations', '/v1/history', f'/v1/notes/{self.item}/versions', f'/v1/notes/{self.item}/usage'):
            self.assertEqual(client.get(path, params={'project_id': 'p1'}, headers=headers).status_code, 200, path)
        self.assertEqual((self.counter.pending(), self.count()), (0, 0))

    def test_only_what_is_given_back_counts(self):
        actor, _ = self.key()
        long, other = self.memory(OTHER + ' word' * 100), self.memory()
        self.assertEqual(len(self.details(actor, f'episodic:p1:{long}:1', f'episodic:p1:{other}:1', max_chars=100)['items']), 1)  # the budget ended with the first one
        self.assertEqual((self.count(long), self.count(other)), (1, 0))
        with self.assertRaises(MemoryError):
            self.details(actor, f'episodic:p1:{other}:9')
        self.agent.observations(actor, 'p1', ids=[str(uuid.uuid4())])
        self.assertEqual(self.counter.pending(), 0)

    def statements(self, read):
        """What it sends to PostgreSQL, in order, and what it answers."""
        sent, real = [], self.psycopg.Cursor.execute
        def execute(cursor, query, *args, **kwargs):
            sent.append(' '.join(str(query).split()))
            return real(cursor, query, *args, **kwargs)
        with patch.object(self.psycopg.Cursor, 'execute', execute):
            answer = read()
        return sent, answer

    def test_reading_sends_the_same_statements_and_gives_the_same_answer(self):
        actor, _ = self.key()
        for name, read in {'details': lambda: self.details(actor), 'observations': lambda: self.observations(actor)}.items():
            with self.subTest(name):
                with patch.object(self.store, 'usage', None):  # nothing counts, as in 0.10.0
                    before = self.statements(read)
                self.assertTrue(before[0])
                self.assertFalse([sql for sql in before[0] if 'usage' in sql])
                self.assertEqual(self.statements(read), before)
        self.assertEqual(self.counter.pending(), 1)

    def test_with_the_tables_locked_it_answers_the_same(self):
        actor, _ = self.key()
        expected = self.details(self.root), self.observations(self.root)
        with self.store.transaction() as c, ThreadPoolExecutor(1) as pool:
            c.execute('LOCK TABLE memory.item_usage, memory.usage_batches IN ACCESS EXCLUSIVE MODE')
            self.assertEqual((pool.submit(self.details, actor).result(5), pool.submit(self.observations, actor).result(5)), expected)
            failures = total('kairos_usage_flush_failures_total')
            pool.submit(self.counter.flush, force=True).result(10)  # it gives up after a second and keeps what it had
            self.assertEqual((total('kairos_usage_flush_failures_total'), self.counter.pending()), (failures + 1, 1))
        self.assertEqual(self.count(), 1)

    def test_a_failure_of_the_counter_never_reaches_who_reads(self):
        actor, _ = self.key()
        expected = self.details(self.root)
        with patch.object(self.counter, 'wall', side_effect=RuntimeError('broken')):
            self.assertEqual(self.details(actor), expected)


class CounterTests(unittest.TestCase):
    """The limits of what a process remembers, without a database."""
    def setUp(self):
        self.now, self.today = 0.0, datetime(2026, 12, 26, 12, tzinfo=timezone.utc)
        self.dropped = total('kairos_usage_dropped_total')

    def counter(self, **limits):
        for name, value in limits.items():
            self.enterContext(patch.object(usage, name, value))
        return usage.UsageCounter(MagicMock(), wall=lambda: self.today, clock=lambda: self.now)

    def lost(self):
        return total('kairos_usage_dropped_total') - self.dropped

    def test_the_limit_is_of_the_person_and_not_of_the_credential(self):
        counter = self.counter(PERSON_OPENINGS=3)
        for n in range(5):
            counter.opened(reader(f'key-{n}', 'ana'), 'p1', [f'm{n}'])
        self.assertEqual((counter.pending(), self.lost()), (3, 2))
        counter.opened(reader('key-0', 'ana'), 'p1', ['m0'])  # it was counted already: nothing is lost
        counter.opened(reader('key-9', 'bea'), 'p1', ['m9'])  # what ana spent is only hers
        self.assertEqual((counter.pending(), self.lost()), (4, 2))
        self.today += DAY
        counter.opened(reader('key-4', 'ana'), 'p1', ['m4'])
        self.assertEqual((counter.pending(), self.lost()), (5, 2))

    def test_the_process_has_a_limit(self):
        counter = self.counter(PROCESS_OPENINGS=2)
        for n in range(3):
            counter.opened(reader(person=f'u{n}'), 'p1', [f'm{n}'])
        self.assertEqual((counter.pending(), self.lost()), (2, 1))

    def test_what_waits_to_be_saved_has_a_limit(self):
        counter = self.counter(PENDING_ROWS=2)
        counter.opened(reader(), 'p1', ['m0', 'm1', 'm2'])
        self.assertEqual((counter.pending(), self.lost()), (2, 1))

    def test_only_keys_and_applications_open(self):
        counter = self.counter()
        for actor in ({'id': 'u1', 'credential_type': 'session', 'session_id': 's'}, {'id': 'u1', 'credential_type': 'bootstrap'}, {}, None):
            counter.opened(actor, 'p1', ['m1'])
        self.assertEqual(counter.pending(), 0)

    def test_it_saves_every_thirty_seconds_and_says_how_long_ago(self):
        counter = self.counter()
        with patch.object(counter, '_save') as save, patch.object(counter, '_sweep'):
            self.now = 29
            counter.flush()
            self.assertEqual((save.call_count, counter.age()), (0, 29))
            self.now = 30
            counter.flush()
            counter.flush()
            self.assertEqual((save.call_count, counter.age()), (1, 0))
            save.side_effect = RuntimeError('down')
            self.now = 75
            counter.flush()
            counter.flush()
            self.assertEqual((save.call_count, counter.age()), (2, 45))

    def test_at_the_end_it_takes_five_seconds_at_most(self):
        counter = self.counter(BATCH=1)
        counter.opened(reader(), 'p1', ['m1', 'm2', 'm3'])
        def write(c, rows, wait):
            self.now += 3
            return []
        with patch.object(usage, '_write', write):
            counter.close()
        self.assertEqual((self.now, counter.pending()), (6, 3))

    def test_what_could_not_be_saved_at_the_end_is_said_with_a_number_only(self):
        counter = self.counter()
        counter.opened(reader(), 'p1', ['m1', 'm2', 'm3'])
        with patch.object(usage, '_write', return_value=[('p1', 'm1', self.today.date())]), patch.object(usage, 'log_event') as log:
            counter.close()
        self.assertEqual(log.mock_calls, [call('usage_not_saved', 'warning', count=2)])
        with patch.object(usage, '_write', lambda c, rows, wait: [row[:3] for row in rows]), patch.object(usage, 'log_event') as log:
            counter.close()
        self.assertEqual((log.mock_calls, counter.pending()), ([], 0))

    def test_when_the_process_ends_the_save_in_progress_stops_after_its_batch(self):
        counter, calls = self.counter(BATCH=1), []
        counter.opened(reader(), 'p1', ['m1', 'm2', 'm3'])
        def write(c, rows, wait):
            calls.append(rows)
            counter.stop()
            return [row[:3] for row in rows]
        with patch.object(usage, '_write', write):
            counter.flush(force=True)
            self.assertEqual((len(calls), counter.pending()), (1, 2))
            self.assertEqual(counter.store.transaction.call_count, 1)  # the cleaning did not begin
            counter.close()
        self.assertEqual((len(calls), counter.pending()), (3, 0))

    def test_when_the_process_ends_the_cleaning_stops_after_its_batch(self):
        counter = self.counter(SWEEP_BATCH=1)
        def execute(statement, *args):
            if 'DELETE' in statement:
                counter.stop()
            return MagicMock(rowcount=1)  # there is always more
        counter.store.transaction.return_value.__enter__.return_value.execute.side_effect = execute
        thread = threading.Thread(target=counter.flush, kwargs={'force': True}, daemon=True)
        thread.start()
        thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(counter.store.transaction.call_count, 1)

    def test_the_log_of_a_failure_says_neither_who_nor_which_memory(self):
        counter, error = self.counter(), pg_errors.LockNotAvailable('memory m1 of u1')
        counter.opened(reader(), 'p1', ['m1'])
        with patch.object(usage, '_write', side_effect=error), patch.object(usage, 'log_failure') as log:
            counter.flush(force=True)
        self.assertEqual(log.mock_calls, [call('usage_flush_failed', error, 'warning', code='55P03')])
        with patch.object(counter, 'wall', side_effect=error), patch.object(usage, 'log_failure') as log:
            counter.opened(reader(), 'p1', ['m2'])
        self.assertEqual(log.mock_calls, [call('usage_not_counted', error, 'warning')])


class FlushTests(UsageFixture):
    def test_only_what_was_saved_leaves_and_the_rest_is_tried_again(self):
        free, busy = self.memory(), self.memory()
        self.opened(free, busy)
        with self.store.transaction() as c:
            c.execute('SELECT 1 FROM memory.memory_items WHERE id=%s FOR SHARE', (busy,))
            self.counter.flush(force=True)
            self.assertEqual((self.rows(), self.counter.pending()), ({(free, self.today): (0, 0, 1)}, 1))
        self.opened(busy)
        self.counter.flush(force=True)
        self.assertEqual((self.rows(), self.counter.pending()), ({(free, self.today): (0, 0, 1), (busy, self.today): (0, 0, 2)}, 0))

    def test_an_opening_that_arrives_while_it_saves_is_not_lost(self):
        item, real = self.memory(), usage._write
        self.opened(item)
        def write(c, rows, wait):
            self.opened(item)
            return real(c, rows, wait)
        with patch.object(usage, '_write', write):
            self.counter.flush(force=True)
        self.assertEqual((self.rows(), self.counter.pending()), ({(item, self.today): (0, 0, 1)}, 1))
        self.counter.flush(force=True)
        self.assertEqual(self.rows(), {(item, self.today): (0, 0, 2)})

    def test_a_batch_that_fails_stops_there_and_keeps_the_rest(self):
        self.opened(*(self.memory() for _ in range(5)))
        real, calls = usage._write, []
        def write(c, rows, wait):
            calls.append(len(rows))
            if len(calls) == 2:
                raise self.psycopg.errors.LockNotAvailable()
            return real(c, rows, wait)
        with patch.object(usage, '_write', write), patch.object(usage, 'BATCH', 2):
            self.counter.flush(force=True)
            self.assertEqual((calls, self.counter.pending(), len(self.rows())), ([2, 2], 3, 2))
            self.counter.flush(force=True)
        self.assertEqual((calls, self.counter.pending(), len(self.rows())), ([2, 2, 2, 1], 0, 5))

    def test_what_nobody_could_save_goes_when_the_next_day_ends(self):
        moment, item = [datetime.now(timezone.utc)], self.memory()
        self.counter.wall = lambda: moment[0]
        self.opened(item)
        self.ingest(OTHER, item, 2, event_type='delete')
        before = total('kairos_usage_dropped_total')
        for left in (1, 1, 0):
            self.counter.flush(force=True)
            self.assertEqual(self.counter.pending(), left)
            moment[0] += DAY
        self.assertEqual((self.rows(), total('kairos_usage_dropped_total') - before), ({}, 1))

    def test_the_application_saves_when_it_ends(self):
        item, (_, headers) = self.memory(), self.key()
        with TestClient(create_app(Settings(self.dsn, allowed_origins=(ORIGIN,), mount_mcp=False), store=self.store)) as client:
            self.assertEqual(client.post('/v1/details', json={'refs': [f'episodic:p1:{item}:1']}, headers=headers).status_code, 200)
            self.assertEqual(self.rows(), {})
        self.assertEqual(self.rows(), {(item, self.today): (0, 0, 1)})

    def test_at_the_end_the_database_cuts_a_statement_that_takes_too_long(self):
        self.opened(self.memory())
        real, found = usage._write, []
        def write(c, rows, wait):
            found.append(c.execute("SELECT setting::int AS ms FROM pg_settings WHERE name='statement_timeout'").fetchone()['ms'])
            return real(c, rows, wait)
        with patch.object(usage, '_write', write):
            self.counter.close()
        self.assertEqual(len(found), 1)
        self.assertTrue(1 <= found[0] <= usage.CLOSE_WITHIN * 1000, found)

    def test_the_application_tells_the_save_in_progress_that_it_ends(self):
        item, inside, told = self.memory(), threading.Event(), []
        app = create_app(Settings(self.dsn, allowed_origins=(ORIGIN,), mount_mcp=False), store=self.store)
        counter = self.counter = self.store.usage
        self.opened(item)
        def write(c, rows, wait):
            if not told:
                inside.set()
                told.append(counter._stopping.wait(10))
            return []
        with patch.object(usage, '_write', write), patch.object(usage, 'FLUSH_EVERY', 0), patch.object(limits, 'QUOTA_SAVE_RETRY', 0.05):
            with TestClient(app):
                self.assertTrue(inside.wait(30))
        self.assertEqual(told, [True])

    def test_the_metrics_are_published(self):
        text = self.client().get('/metrics').text
        for name in ('kairos_usage_dropped_total', 'kairos_usage_flush_failures_total', 'kairos_usage_flush_age_seconds'):
            self.assertRegex(text, rf'(?m)^{name} \d')

    def test_the_old_receipts_and_counts_go_by_themselves(self):
        """Once a day, in the same loop and in batches. What somebody holds is skipped, and nothing depends on `prune-tables`."""
        item, today = self.memory(), "(now() AT TIME ZONE 'UTC')::date"
        self.sql("INSERT INTO memory.usage_batches(project_id,event_id,received_at) SELECT 'p1',gen_random_uuid(),now()-d*interval '1 day' FROM unnest(ARRAY[0,89,91,92,300]) d")
        self.sql(f"INSERT INTO memory.item_usage(project_id,item_id,day,cited) SELECT 'p1',%s,{today}-d,1 FROM unnest(ARRAY[0,399,402,500,900]) d", item)
        ages = lambda: [row['d'] for row in self.sql(f'SELECT {today}-day AS d FROM memory.item_usage ORDER BY 1')]
        with patch.object(usage, 'SWEEP_BATCH', 1), self.store.transaction() as c:
            c.execute(f'SELECT 1 FROM memory.item_usage WHERE day={today}-900 FOR UPDATE')
            self.counter.flush(force=True)
        self.assertEqual([row['d'] for row in self.sql("SELECT round(extract(epoch FROM now()-received_at)/86400)::int AS d FROM memory.usage_batches ORDER BY 1")], [0, 89])
        self.assertEqual(ages(), [0, 399, 900])
        self.counter.flush(force=True)  # the same day: not again
        self.assertEqual(ages(), [0, 399, 900])
        self.counter.wall = lambda: datetime.now(timezone.utc) + DAY
        self.counter.flush(force=True)
        self.assertEqual(ages(), [0, 399])


class ErasureTests(UsageFixture):
    """After `erase-text` nothing keeps the use of what was erased, whatever arrives and whenever it does (CA-28)."""
    def setUp(self):
        super().setUp()
        self.actor, _ = self.key()

    def used(self, *items):
        """Counts of the three kinds for each memory, and the receipt of the batch."""
        self.upload(self.actor, *items)
        self.opened(*items)
        self.counter.flush(force=True)
        self.assertEqual({item: self.rows()[item, self.today] for item in items}, dict.fromkeys(items, (3, 1, 1)))

    def test_a_memory_takes_its_counts_and_only_its_own(self):
        item, other = self.memory(SECRET), self.memory()
        self.used(item, other)
        done = self.erase('--project', 'p1', '--memory', item)  # it also compares the rehearsal with the erasure
        self.assertEqual(done['rows']['item_usage'], 1)
        self.assertNotIn('usage_batches', done['rows'])
        self.assertEqual(self.upload(self.actor, item)['ignored'], 1)
        self.opened(item)
        self.counter.flush(force=True)
        self.assertEqual(self.rows(), {(other, self.today): (3, 1, 1)})

    def test_what_was_extracted_from_it_loses_them_too(self):
        parent = self.memory(SECRET, generate=True)
        child = self.extract(parent, SECRET)
        self.used(parent, child)
        self.erase('--project', 'p1', '--memory', parent)
        self.assertEqual(self.rows(), {})

    def test_what_a_person_wrote_over_an_extraction_is_withdrawn_and_loses_them(self):
        parent = self.memory(SECRET, generate=True)
        child = self.extract(parent, SECRET)
        self.ingest(OTHER, child, 2)
        self.used(parent, child)
        done = self.erase('--project', 'p1', '--memory', parent)
        self.assertEqual({row['id']: row['withdrawn'] for row in done['memories']}, {parent: True, child: True})
        self.assertEqual(self.rows(), {})

    def test_an_old_version_of_what_goes_on_keeps_them(self):
        item = self.memory(SECRET)
        self.ingest(OTHER, item, 2)
        self.used(item)
        self.assertNotIn('item_usage', self.erase('--project', 'p1', '--memory', item, '--version', '1')['rows'])
        self.assertEqual(self.rows(), {(item, self.today): (3, 1, 1)})

    def test_withdrawn_first_and_the_version_before_erased_after(self):
        """S-M1: to withdraw is not to erase, and the counts of what is withdrawn go with the erasure of the version before it, which takes the withdrawal too (T-13: it may hold the title)."""
        item = self.memory(SECRET)
        self.used(item)
        self.ingest(OTHER, item, 2, event_type='delete')
        self.assertEqual(len(self.rows(item)), 1)  # to withdraw is not to erase
        done = self.erase('--project', 'p1', '--memory', item, '--version', '1')
        self.assertEqual((done['memories'][0]['versions'], done['memories'][0]['withdrawn']), ([1, 2], True))
        self.assertEqual((done['rows']['item_usage'], self.rows()), (1, {}))

    def test_a_whole_project_takes_its_receipts_as_well(self):
        here, there, (other, _) = self.memory(SECRET), self.memory(project_id='p2'), self.key('p2')
        self.used(here)
        self.upload(other, there, project='p2')
        done = self.erase('--project', 'p1', '--whole-project')
        self.assertEqual((done['rows']['item_usage'], done['rows']['usage_batches']), (1, 1))
        self.assertEqual((self.rows(), self.sql('SELECT project_id FROM memory.usage_batches')), ({(there, self.today): (3, 1, 0)}, [{'project_id': 'p2'}]))

    def test_a_receipt_that_arrives_does_not_stop_the_repetition_that_ends_the_statistics(self):
        """The samples of one table could not be refreshed. The same command finishes it, also with a new receipt, and adds nothing to the audit."""
        self.used(self.memory(SECRET), self.memory())
        with self.psycopg.connect(self.dsn, autocommit=True) as c:
            c.execute('ANALYZE')
        self.assertIn('item_versions', self.statistics_with(SECRET))
        whole = {'kind': 'project', 'project_id': 'p1'}
        with patch.object(erasure, 'STATISTICS_TIMEOUT', '200ms'), self.store.transaction() as c:
            c.execute('LOCK TABLE memory.item_versions IN SHARE UPDATE EXCLUSIVE MODE')
            done = erasure.erase(self.store, whole, self.admin, REASON)
        self.assertEqual((done['status'], done['statistics'], self.statistics_with(SECRET)), ('erased', 'failed', ['item_versions']))
        self.upload(self.actor, str(uuid.uuid4()))
        rehearsal = erasure.rehearse(self.store, whole)
        self.assertEqual((rehearsal['status'], rehearsal['rows']), ('nothing_to_erase', {}))
        done = erasure.erase(self.store, whole, self.admin, REASON)
        self.assertEqual((done['status'], done['rows'], done['statistics'], self.statistics_with(SECRET)), ('nothing_to_erase', {}, 'refreshed', []))
        self.assertEqual(self.sql('SELECT count(*) AS n FROM memory.audit_events WHERE action=%s', erasure.AUDIT_ACTION), [{'n': 1}])

    def test_a_receipt_without_memories_does_not_undo_the_erasure_of_a_project(self):
        """Nothing stops it: it arrives between the two counts."""
        self.used(self.memory(SECRET))
        real, calls = erasure._counts, []
        def counts(c, plan):
            calls.append(plan)
            if len(calls) == 2:
                self.assertEqual(self.upload(self.actor, str(uuid.uuid4()))['ignored'], 1)
            return real(c, plan)
        with patch.object(erasure, '_counts', counts):
            done = erasure.erase(self.store, {'kind': 'project', 'project_id': 'p1'}, self.admin, REASON)
        self.assertEqual((done['status'], self.rows()), ('erased', {}))

    def held(self, item, meanwhile):
        """The real erasure of the memory, stopped with everything changed and before its COMMIT, and `meanwhile` then."""
        inside, go, real = threading.Event(), threading.Event(), self.store._audit
        def audit(c, actor, action, *args):
            if action == erasure.AUDIT_ACTION:
                inside.set()
                go.wait(30)
            return real(c, actor, action, *args)
        with patch.object(self.store, '_audit', audit):
            thread, outcome = self.start(self.eraser(item))
            try:
                self.assertTrue(inside.wait(30), outcome)
                meanwhile()
            finally:
                go.set()
                thread.join(60)
        self.assertEqual(outcome['result']['status'], 'erased', outcome)

    def test_what_arrives_while_it_is_being_erased(self):
        item, other, event_id = self.memory(SECRET), self.memory(), str(uuid.uuid4())
        self.used(item)
        self.opened(item, other)
        def meanwhile():
            with ThreadPoolExecutor(1) as pool:
                pool.submit(self.counter.flush, force=True).result(5)  # it does not wait: it saves the other one
                self.assertEqual(self.counter.pending(), 1)
                with self.assertRaises(MemoryError) as caught:
                    pool.submit(self.upload, self.actor, item, other, event_id=event_id).result(5)
                self.assertEqual((caught.exception.code, caught.exception.status_code), ('store_busy', 503))
        self.held(item, meanwhile)
        self.assertEqual(self.rows(), {(other, self.today): (0, 0, 1)})
        self.counter.flush(force=True)
        # The client sends the same batch again, after the erasure.
        self.assertEqual(self.upload(self.actor, item, other, event_id=event_id), {'event_id': event_id, 'accepted': 1, 'ignored': 1, 'duplicate': False})
        self.assertEqual(self.rows(), {(other, self.today): (3, 1, 1)})

    def test_without_the_lock_the_row_would_come_back(self):
        """The control of the test above: the foreign key alone does not stop it, because `erase-text` keeps the row of the memory."""
        item, sender = self.memory(SECRET), []
        naive = usage.WRITE.replace('FOR NO KEY UPDATE OF i {wait}', '')
        self.assertNotEqual(naive, usage.WRITE)
        def meanwhile():
            sender.append(self.start(lambda: self.upload(self.actor, item)))
            self.waiting(1)
        with patch.object(usage, 'WRITE', naive):
            self.held(item, meanwhile)
            sender[0][0].join(30)
        self.assertEqual(len(self.rows(item)), 1, sender[0][1])

    def test_a_batch_that_was_writing_when_the_erasure_began(self):
        item, real, inside, go = self.memory(SECRET), usage._write, threading.Event(), threading.Event()
        def write(c, rows, wait):
            saved = real(c, rows, wait)
            inside.set()
            go.wait(30)
            return saved
        with patch.object(usage, '_write', write):
            sender, sent = self.start(lambda: self.upload(self.actor, item))
            self.assertTrue(inside.wait(30), sent)
            eraser, erased = self.start(self.eraser(item))
            eraser.join(0.7)
            self.assertTrue(eraser.is_alive())  # it waits for the memory
            go.set()
            sender.join(30)
            eraser.join(60)
        self.assertEqual((sent['result']['accepted'], erased['result']['status'], erased['result']['rows']['item_usage']), (1, 'erased', 1))
        self.assertEqual(self.rows(), {})

    def test_a_statement_that_began_before_the_erasure_ended(self):
        """It saw the memory alive: PostgreSQL looks at `NOT deleted` again when it takes the lock."""
        item = self.memory(SECRET)
        gated, real = usage.WRITE.replace('SELECT * FROM unnest(', 'SELECT t.* FROM (SELECT pg_advisory_xact_lock_shared(CASE \'{wait}\' WHEN \'NOWAIT\' THEN 1 ELSE 2 END)) gate, unnest('), usage._write
        self.assertNotEqual(gated, usage.WRITE)
        self.opened(item)
        def write(c, rows, wait):
            c.execute("SET LOCAL lock_timeout = '60s'")  # for the gate: neither statement waits for a memory
            return real(c, rows, wait)
        with patch.object(usage, 'WRITE', gated), patch.object(usage, '_write', write), self.psycopg.connect(self.dsn, autocommit=True) as gate:
            gate.execute('SELECT pg_advisory_lock(1), pg_advisory_lock(2)')
            sender, sent = self.start(lambda: self.upload(self.actor, item))
            saver, _ = self.start(lambda: self.counter.flush(force=True))
            self.waiting(2)  # both have begun, and see the memory alive
            self.eraser(item)()
            self.assertTrue(sender.is_alive() and saver.is_alive())
            for key, thread in ((1, sender), (2, saver)):  # one after the other: together, the batch may find the memory in the hands of the openings and give up
                gate.execute('SELECT pg_advisory_unlock(%s)', (key,))
                thread.join(30)
        self.assertEqual((sent.get('result', {}).get('accepted'), self.rows()), (0, {}), sent)

    def test_erasures_with_batches_and_openings_that_never_stop(self):
        items, actors = [self.memory(SECRET) for _ in range(12)], [self.key()[0] for _ in range(3)]
        stop, broken, failures = threading.Event(), [], total('kairos_usage_flush_failures_total')
        def repeat(call):
            while not stop.is_set():
                try:
                    call()
                except Exception as error:
                    if getattr(error, 'code', None) != 'store_busy':
                        broken.append(error)
        def save():
            self.opened(*items)
            self.counter.flush(force=True)
        threads = [threading.Thread(target=repeat, args=(call,)) for call in [*(lambda actor=actor: self.upload(actor, *items) for actor in actors), save]]
        for thread in threads:
            thread.start()
        try:
            for item in items[:8]:
                self.assertEqual(self.eraser(item)()['status'], 'erased')
        finally:
            stop.set()
            for thread in threads:
                thread.join(30)
        self.assertEqual((broken, total('kairos_usage_flush_failures_total')), ([], failures))
        self.assertEqual({item for item, _ in self.rows()}, set(items[8:]))
        self.assertEqual(self.sql('SELECT deadlocks FROM pg_stat_database WHERE datname=current_database()'), [{'deadlocks': 0}])

    def test_the_new_tables_hold_only_identifiers_dates_and_numbers(self):
        self.used(self.memory(SECRET))
        columns = self.sql("SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema='memory' AND table_name IN ('item_usage','usage_batches') ORDER BY 1,ordinal_position")
        self.assertEqual([tuple(row.values()) for row in columns],
                         [('item_usage', 'project_id', 'text'), ('item_usage', 'item_id', 'text'), ('item_usage', 'day', 'date'), ('item_usage', 'injected', 'integer'), ('item_usage', 'cited', 'integer'),
                          ('item_usage', 'opened', 'integer'), ('usage_batches', 'project_id', 'text'), ('usage_batches', 'event_id', 'uuid'), ('usage_batches', 'received_at', 'timestamp with time zone')])
        found = self.dump()
        dump = '\n'.join(found['item_usage'] + found['usage_batches'])
        self.assertTrue(dump)
        for text in (SECRET, self.actor['id'], self.actor['key_id'], 'reader', 'root-user'):
            self.assertNotIn(text, dump)


class UpgradeTests(UsageFixture):
    def test_what_the_previous_release_erased_loses_its_counts(self):
        """Up, back to 0.10.0, erasures there (without the new steps) and up again."""
        whole, partly, corrected, withdrawn, live = (self.memory(word) for word in (SECRET, SECRET, SECRET, OTHER, OTHER))
        parent = self.memory(SECRET, generate=True)
        child = self.extract(parent, SECRET)
        everything = {whole, partly, corrected, withdrawn, live, parent, child}
        self.upload(self.key()[0], *everything)
        self.ingest(OTHER, partly, 2, event_type='delete')
        self.ingest(OTHER, corrected, 2)
        self.ingest(OTHER, withdrawn, 2, event_type='delete')
        with patch.dict(erasure.STEPS, {kind: [step for step in steps if step.table not in ('item_usage', 'usage_batches')] for kind, steps in erasure.STEPS.items()}):
            for item, version in ((whole, None), (partly, 1), (corrected, 1), (parent, None)):
                self.eraser(item, version)()
        self.assertEqual({item for item, _ in self.rows()}, everything)
        self.store.migrate()
        self.assertEqual({item for item, _ in self.rows()}, {corrected, withdrawn, live})  # of `corrected` only an old version was erased

    def test_the_cleaning_is_another_transaction_after_the_migration(self):
        order, transaction = [], Store.transaction
        def counted(store):
            order.append('transaction')
            return transaction(store)
        with patch.object(Store, 'transaction', counted), patch.object(usage, 'forget_erased', side_effect=lambda store: order.append('forget')):
            self.store.migrate()
        self.assertEqual(order, ['transaction', 'forget'])

    def database(self):
        name = 'v21_' + uuid.uuid4().hex[:12]
        def admin(statement):
            with self.psycopg.connect(self.base_dsn, autocommit=True) as c:
                c.execute(statement)
        admin(f'CREATE DATABASE {name}')
        self.addCleanup(admin, f'DROP DATABASE IF EXISTS {name} WITH (FORCE)')
        return make_conninfo(self.base_dsn, dbname=name)

    def test_a_database_of_0100_with_data_keeps_every_row(self):
        """Its schema, frozen, with the rows of memories, versions, extractions, collections and an erasure."""
        dsn = self.database()
        with self.psycopg.connect(dsn) as c:
            c.execute(SCHEMA_V21)
        with self.psycopg.connect(dsn) as c:
            assert_contiguous_versions(self, c, 21)
            catalog = catalog_snapshot(c)
        self.assertFalse([key for key in catalog['columns'] if key[0] in ('item_usage', 'usage_batches')])
        item = self.memory(SECRET, generate=True)
        self.extract(item, SECRET)
        self.ingest(OTHER, item, 2)
        self.corpus('all')
        self.eraser(self.memory(SECRET))()
        tables = sorted({table for table, _ in catalog['columns']} - {'schema_versions'})
        with self.psycopg.connect(self.dsn) as source, self.psycopg.connect(dsn) as c:
            c.execute('SET session_replication_role=replica')  # the order of the foreign keys does not matter
            for table in tables:
                columns = ','.join(row[0] for row in c.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='memory' AND table_name=%s AND is_generated='NEVER'", (table,)))
                with source.cursor().copy(f'COPY memory.{table}({columns}) TO STDOUT') as out, c.cursor().copy(f'COPY memory.{table}({columns}) FROM STDIN') as into:
                    for data in out:
                        into.write(data)
        def rows():  # with the columns that it had
            with self.psycopg.connect(dsn) as c:
                return {table: c.execute(f'SELECT ROW({",".join(sorted(column for name, column in catalog["columns"] if name == table))})::text FROM memory.{table} ORDER BY 1').fetchall() for table in tables}
        before = rows()
        self.assertGreater(sum(map(bool, before.values())), 12)
        for _ in range(2):
            Store(dsn).migrate()
            self.assertEqual(rows(), before)
        with self.psycopg.connect(dsn) as c, self.psycopg.connect(self.dsn) as fresh:
            after = catalog_snapshot(c)
            self.assertEqual(after, catalog_snapshot(fresh))  # an upgrade and a new installation end alike
        self.assertEqual(max(after['versions']), latest_version())
        self.assertEqual(additive_violations(catalog, after), [])

    def test_the_previous_release_may_delete_a_memory_with_counts(self):
        """The probe of 0.10.0 deletes rows of `memory_items`: without the cascade it would fail after going back."""
        item = self.memory()
        self.upload(self.key()[0], item)
        self.sql('DELETE FROM memory.jobs WHERE item_id=%s', item)
        self.sql('DELETE FROM memory.memory_items WHERE id=%s', item)
        self.assertEqual(self.rows(), {})


class StaticTests(unittest.TestCase):
    WRITES = re.compile(r'\b(INSERT\s+INTO|MERGE\s+INTO|UPDATE|COPY)\s+(?:ONLY\s+)?memory\s*\.\s*item_usage\b', re.IGNORECASE)

    def test_one_statement_writes_the_use_and_it_locks_the_memory_first(self):
        root = PACKAGE.parents[1]
        files = {path.relative_to(root).as_posix(): path.read_text(encoding='utf-8') for folder in ('server', 'scripts', 'packaging') for path in (root / folder).rglob('*')
                 if path.suffix in ('.py', '.sql', '.sh', '.ps1') and 'tests' not in path.parts}
        mine = PACKAGE.relative_to(root).as_posix() + '/usage.py'
        self.assertGreater(len(files), 40)
        self.assertEqual({name: self.WRITES.findall(text) for name, text in files.items() if self.WRITES.search(text)}, {mine: ['INSERT INTO']})
        # A name put together with a format would escape the search: the table is only named where it is created, read, erased or written.
        self.assertEqual({name.rsplit('/', 1)[-1] for name, text in files.items() if 'item_usage' in text}, {'usage.py', 'usage_schema.py', 'erasure.py', 'erasure_schema.py', 'review.py'})
        self.assertRegex(' '.join(usage.WRITE.split()), r'NOT i\.deleted ORDER BY i\.project_id, i\.id FOR NO KEY UPDATE OF i \{wait\}\) INSERT INTO memory\.item_usage .* JOIN alive a ')
        self.assertEqual(sorted(re.findall(r"_write\(c, \w+, '([A-Z ]+)'\)", files[mine])), ['NOWAIT', 'SKIP LOCKED'])

    def test_the_search_sees_another_writer(self):
        for sql in ('INSERT INTO memory.item_usage(project_id) VALUES(1)', 'insert  into\n memory.item_usage AS u', 'UPDATE memory.item_usage SET cited=1', 'COPY memory.item_usage FROM STDIN', 'MERGE INTO memory.item_usage u'):
            self.assertTrue(self.WRITES.search(sql), sql)
        self.assertFalse(self.WRITES.search('DELETE FROM memory.item_usage t; SELECT 1 FROM memory.item_usage'))


if __name__ == '__main__':
    unittest.main()
