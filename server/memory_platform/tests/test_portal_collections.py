"""Current, filter-bound portal pages on isolated PostgreSQL."""
import base64
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import patch
import uuid
from fastapi.testclient import TestClient
import psycopg
from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.app import create_app
from memory_platform.auth import Auth
from memory_platform.config import Settings
from memory_platform.errors import MemoryError, NotFound
from memory_platform import erasure, portal_store, review, store_common
from memory_platform.portal_store import PortalStore
from memory_platform.store import digest
from memory_platform.tests.test_store import create_core, event


class PortalCollectionsTests(unittest.TestCase):
    def test_category_filters_sessions_jobs_and_history_before_paging_and_http(self):
        store, actor, project = create_core(extraction=True)
        service, source = PortalStore(store), {}
        for category, session in [('other', 'excluded'), ('API', 'session-a'), ('API', 'session-b')]:
            value = event(project, session_id=session, payload={'title': 'Selected '+session,
                          'content': 'Synthetic evidence', 'category': category})
            receipt = store.ingest_event(actor, value)
            source[session] = (value, receipt)
        first = service.page(actor, project, 'sessions', category='API', limit=1)
        second = service.page(actor, project, 'sessions', category='API', limit=1, cursor=first['next_cursor'])
        self.assertEqual({item['id'] for item in first['items']+second['items']}, {'session-a', 'session-b'})
        self.assertTrue(first['has_more'])
        self.assertFalse(second['has_more'])
        expected_ids = {'sessions': 'session-a', 'jobs': source['session-a'][1]['jobs'][0],
                        'history': source['session-a'][0]['event_id']}
        for kind in ('sessions', 'jobs', 'history'):
            with self.subTest(collection=kind):
                result = service.page(actor, project, kind, category='API', session_id='session-a')
                self.assertEqual(len(result['items']), 1)
                item = result['items'][0]
                self.assertEqual(item['event_id'] if kind == 'history' else item['id'], expected_ids[kind])
                self.assertEqual(service.page(actor, project, kind, category='other', session_id='session-a')['items'], [])
                with self.assertRaises(MemoryError):
                    wrong_category = 'other' if kind == 'sessions' else 'API'
                    service.page(actor, project, kind, category=wrong_category, cursor=first['next_cursor'])
        token = store.create_key(actor, {'name': 'filtered-read', 'project_ids': [project], 'scopes': ['read']})['token']
        with TestClient(create_app(Settings('unused'), store=store, auth=Auth(store))) as client:
            for kind in ('sessions', 'jobs', 'history'):
                response = client.get('/v1/'+kind, params={'project_id': project, 'category': 'API', 'session_id': 'session-a'}, headers={'Authorization': 'Bearer '+token})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(len(response.json()['items']), 1)

    def test_each_text_filter_matches_a_query_without_accent_or_inflection(self):
        """Decision P-03: the five text filters use the Spanish/English configurations too (all failed before)."""
        store, actor, project = create_core(extraction=True)
        service = PortalStore(store)
        value = event(project, session_id='session-fts', agent_id='configuración-ágil', payload={
            'title': 'Configuración de las canciones', 'content': 'La configuración vive en el servidor', 'category': 'API'})
        store.ingest_event(actor, value)
        other = event(project, session_id='session-other', agent_id='fixture', payload={'title': 'Sin relación', 'content': 'Texto distinto', 'category': 'API'})
        store.ingest_event(actor, other)
        expected = {'sessions': ('configuracion agil', 'id', 'session-fts'), 'jobs': ('upserting', 'item_id', value['item_id']),
                    'history': ('configuracion cancion', 'event_id', value['event_id']), 'activity-log': ('notes', 'item_id', value['item_id']),
                    'notes': ('configuracion cancion', 'item_id', value['item_id'])}
        for kind, (query, key, wanted) in expected.items():
            with self.subTest(collection=kind):
                found = [item[key] for item in service.page(actor, project, kind, query=query, limit=50)['items']]
                self.assertIn(wanted, found)
        self.assertEqual([i['item_id'] for i in service.page(actor, project, 'notes', query='configuracion cancion')['items']], [value['item_id']])
        self.assertEqual(service.page(actor, project, 'notes', query='zzzunrelated')['items'], [])

    def test_notes_filter_reads_the_stored_language_vectors(self):
        """The notes filter uses the three stored vectors, which are indexed: nothing is computed for each row."""
        from contextlib import contextmanager
        from unittest.mock import patch
        store, actor, project = create_core()
        service = PortalStore(store)
        statements = []
        original = store.transaction

        @contextmanager
        def spied():
            with original() as connection:
                class Spy:
                    def execute(_, query, params=None, **kw):
                        statements.append(str(query))
                        return connection.execute(query, params, **kw) if params is not None else connection.execute(query, **kw)

                    def __getattr__(_, name):
                        return getattr(connection, name)
                yield Spy()
        with patch.object(store, 'transaction', spied):
            service.page(actor, project, 'notes', query='configuracion cancion')
        notes = next(s for s in statements if 'FROM memory.memory_items i' in s)
        self.assertIn('i.search_vector_es @@', notes)
        self.assertIn('i.search_vector_en @@', notes)
        self.assertIn('i.search_vector @@', notes)
        self.assertNotIn('to_tsvector(', notes)
        self.assertNotIn('i.*', notes)

    def test_filters_precede_paging_cursor_is_bound_and_withdrawal_hides_rule(self):
        store, actor, project = create_core()
        service = PortalStore(store)
        ids = []
        for category, session, title in [('other', 'old', 'Excluded'), ('API', 'older-session', 'First'), ('API', 'older-session', 'Second')]:
            value = event(project, generate=False, session_id=session,
                          payload={'title': title, 'content': 'Evidence', 'category': category, 'tags': ['kairos:rule', 'note:one,two']})
            store.ingest_event(actor, value)
            if category == 'API':
                ids.append(value['item_id'])
        first = service.page(actor, project, 'rules', category='API', session_id='older-session', limit=1)
        self.assertEqual(len(first['items']), 1)
        self.assertTrue(first['has_more'])
        second = service.page(actor, project, 'rules', category='API', session_id='older-session', limit=1, cursor=first['next_cursor'])
        self.assertFalse(second['has_more'])
        self.assertEqual({row['item_id'] for row in first['items']+second['items']}, set(ids))
        with self.assertRaises(MemoryError):
            service.page(actor, project, 'notes', category='API', session_id='older-session', cursor=first['next_cursor'])
        with self.assertRaises(MemoryError):
            service.page(actor, project, 'rules', category='other', session_id='older-session', cursor=first['next_cursor'])
        store.ingest_event(actor, event(project, item_id=ids[0], version=2, event_type='delete', generate=False))
        self.assertEqual(len(service.page(actor, project, 'rules', category='API')['items']), 1)
        with self.assertRaises(NotFound):
            service.page(actor, 'unknown-project', 'rules')

    def test_http_session_filter_and_activity_metadata_only(self):
        store, actor, project = create_core()
        value = event(project, generate=False, session_id='selected-session',
                      payload={'title': '<script>text only</script>', 'content': 'Private fixture body', 'category': 'API'})
        store.ingest_event(actor, value)
        token = store.create_key(actor, {'name': 'read', 'project_ids': [project], 'scopes': ['read']})['token']
        headers = {'Authorization': 'Bearer '+token}
        with TestClient(create_app(Settings('unused'), store=store, auth=Auth(store))) as client:
            result = client.get('/v1/notes', params={'project_id': project, 'session_id': 'selected-session', 'category': 'API'}, headers=headers)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()['items'][0]['item_id'], value['item_id'])
            empty = client.get('/v1/observations', params={'project_id': project, 'session_id': 'different-session'}, headers=headers)
            self.assertEqual(empty.json()['items'], [])
            activity = client.get('/v1/activity-log', params={'project_id': project}, headers=headers)
            self.assertEqual(activity.status_code, 200)
            self.assertNotIn('Private fixture body', activity.text)
            first = activity.json()['items'][0]
            self.assertEqual(first.pop('subject')['title'], '<script>text only</script>')  # the title and nothing else of the text (T-14): the portal shows it as text
            self.assertNotIn('<script>', json.dumps(first))
            self.assertEqual(first['event_id'], value['event_id'])


class DiagnosticSubjectsTests(unittest.TestCase):
    """T-14 of memory-learning: each row of jobs, history and activity-log says what it is about, with the name of today and never the text of its own version."""

    def setUp(self):
        self.store, self.actor, self.project = create_core(extraction=True)
        self.service = PortalStore(self.store)

    def save(self, title, item=None, version=1, *, supersedes=None, **changes):
        payload = {'content': 'Synthetic body %s' % uuid.uuid4().hex, **({} if title is None else {'title': title}), **({'supersedes': supersedes} if supersedes else {})}
        value = event(self.project, item_id=item or str(uuid.uuid4()), version=version, generate=False, payload=payload, **changes)
        receipt = self.store.ingest_event(self.actor, value)
        return value['item_id'], value['event_id'], receipt

    def job(self, item, version=1, kind='item'):
        with self.store.transaction() as c:
            identity = str(uuid.uuid4())
            c.execute("INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation,state) VALUES(%s,%s,%s,%s,'h',%s,'embed','upsert','failed')",
                      (identity, self.project, item, version, kind))
        return identity

    def document(self, title, *, deleted=False):
        identity = str(uuid.uuid4())
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.documents(project_id,id,version,canonical_hash,body,deleted) VALUES(%s,%s,2,'h',%s::jsonb,%s)",
                      (self.project, identity, json.dumps({'content': 'Synthetic', **({} if title is None else {'title': title})}), deleted))
        return identity

    def subjects(self, kind):
        """`{row: subject}` as the plain collection and as the portal page answer it: the two have to say the same."""
        key = 'id' if kind == 'jobs' else 'event_id'
        listed = {'jobs': self.store.list_jobs, 'history': self.store.history}
        paged = {row[key]: row.get('subject') for row in self.service.page(self.actor, self.project, kind, limit=100)['items']}
        if kind in listed:
            self.assertEqual({row[key]: row.get('subject') for row in listed[kind](self.actor, self.project, limit=100)}, paged)
        return paged

    def test_each_row_says_the_name_of_today_and_its_state(self):
        named = lambda title, state='live', older=False, type='memory': {'type': type, 'state': state, 'title': title, 'older': older}
        gone = {'type': 'memory', 'state': 'removed'}
        live, first, receipt = self.save('The first name')
        _, second, _ = self.save('The name of today', live, 2)
        untitled, of_untitled, _ = self.save(None)
        blank, of_blank, _ = self.save('   ')
        archived, of_archived, _ = self.save('Put away')
        review.archive(self.store, self.actor, self.project, archived, True, 180)
        retired, of_retired, _ = self.save('Withdrawn title')
        _, retiring, _ = self.save('Withdrawn title', retired, 2, event_type='delete')
        erased, of_erased, _ = self.save('Erased title')
        erasure.erase(self.store, {'kind': 'memory', 'project_id': self.project, 'id': erased, 'version': None}, self.actor, 'requested removal')
        old, of_old, _ = self.save('Replaced title')
        new, of_new, _ = self.save('Its replacement', supersedes=old, event_type='correction')
        expected = {first: named('The name of today', older=True), second: named('The name of today'), of_untitled: named(None), of_blank: named(None),
                    of_archived: named('Put away', 'archived'), of_retired: gone, retiring: gone, of_erased: gone, of_old: named('Replaced title', 'replaced'), of_new: named('Its replacement')}
        for kind in ('history', 'activity-log'):
            with self.subTest(collection=kind):
                found = self.subjects(kind)
                self.assertEqual({key: found[key] for key in expected}, expected)
        told = {row['event_id']: row['body'] for row in self.store.history(self.actor, self.project, limit=100)}  # what «Ver contenido» shows
        self.assertEqual(told[of_erased]['payload'], erasure.NOTE, 'of an erased memory there is no text to show, only the notice')
        self.assertNotIn('Erased title', json.dumps(told))
        self.assertEqual(told[of_retired]['payload']['title'], 'Withdrawn title', 'what was withdrawn stays in the record')
        jobs = {self.job(live, 1): named('The name of today', older=True), self.job(live, 2): named('The name of today'), self.job(archived): named('Put away', 'archived'),
                self.job(retired): gone, self.job(erased): gone}
        paper, plain, withdrawn = self.document('A manual'), self.document(None), self.document('Withdrawn paper', deleted=True)
        jobs.update({self.job(paper, 2, 'document'): named('A manual', type='document'), self.job(paper, 1, 'document'): named('A manual', older=True, type='document'),
                     self.job(plain, 2, 'document'): named(None, type='document'), self.job(withdrawn, 2, 'document'): {'type': 'document', 'state': 'removed'}})
        missing = self.job(str(uuid.uuid4()))  # of nothing that is stored: the row stays with its identifiers
        jobs[missing] = None
        other = create_core()[2]  # the same identifier in another project is another thing, and its title stays there
        foreign = str(uuid.uuid4())
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.documents(project_id,id,version,canonical_hash,body) VALUES(%s,%s,1,'h','{}')", (other, foreign))
        jobs[self.job(foreign, 1, 'document')] = None
        found = self.subjects('jobs')
        self.assertEqual({key: found[key] for key in jobs}, jobs)
        for row in self.store.list_jobs(self.actor, self.project, limit=100):
            self.assertNotIn('resource_type', row, 'the answer only gains `subject`')

    def test_the_same_identifier_of_a_memory_and_a_document_is_not_confused(self):
        item, _, _ = self.save('The memory')
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.documents(project_id,id,version,canonical_hash,body) VALUES(%s,%s,1,'h','{\"title\": \"The document\"}')", (self.project, item))
        of_item, of_document = self.job(item), self.job(item, 1, 'document')
        found = self.subjects('jobs')
        self.assertEqual((found[of_item]['title'], found[of_document]['title']), ('The memory', 'The document'))

    def test_whoever_cannot_read_the_project_gets_no_title(self):
        item, _, _ = self.save('Confidential heading')
        self.job(item)
        elsewhere = create_core()[2]
        blind = self.store.create_key(self.actor, {'name': 'writes-only', 'project_ids': [self.project], 'scopes': ['write']})['token']
        foreign = self.store.create_key(self.actor, {'name': 'another-project', 'project_ids': [self.project], 'scopes': ['read']})['token']
        with TestClient(create_app(Settings('unused'), store=self.store, auth=Auth(self.store))) as client:
            for kind in ('jobs', 'history', 'activity-log'):
                for filters in ({}, {'order': 'recent'}):
                    for token, project in ((blind, self.project), (foreign, elsewhere)):
                        with self.subTest(collection=kind, filters=filters, project=project == self.project):
                            response = client.get('/v1/'+kind, params={'project_id': project, **filters}, headers={'Authorization': 'Bearer '+token})
                            self.assertIn(response.status_code, (403, 404), response.text)
                            self.assertNotIn('Confidential', response.text)
                    allowed = client.get('/v1/'+kind, params={'project_id': self.project, **filters}, headers={'Authorization': 'Bearer '+foreign})
                    self.assertIn('Confidential heading', allowed.text)

    def test_a_page_runs_the_same_statements_with_one_row_as_with_a_hundred(self):
        ran, execute = [], psycopg.Connection.execute

        def counted(connection, query, *args, **kwargs):
            ran.append(str(query))
            return execute(connection, query, *args, **kwargs)

        def statements():
            found = {}
            calls = {'jobs': lambda: self.store.list_jobs(self.actor, self.project, limit=100), 'history': lambda: self.store.history(self.actor, self.project, limit=100),
                     **{'page of '+kind: (lambda kind=kind: self.service.page(self.actor, self.project, kind, limit=100, order='recent')['items']) for kind in ('jobs', 'history', 'activity-log')}}
            for name, call in calls.items():
                ran.clear()
                with patch.object(psycopg.Connection, 'execute', counted):
                    rows = call()
                self.assertTrue(all(row['subject']['title'] for row in rows), name)
                found[name] = (len(rows), list(ran))
            return found
        item, _, _ = self.save('The only one')
        with self.store.transaction() as c:  # one row in each collection
            c.execute('DELETE FROM memory.jobs WHERE project_id=%s', (self.project,))
        self.job(item)
        one = statements()
        for index in range(99):
            if index % 3:
                self.job(self.save('Memory %d' % index)[0])
            else:
                self.save('Memory %d' % index)
                self.job(self.document('Paper %d' % index), 2, 'document')
        with self.store.transaction() as c:
            c.execute("DELETE FROM memory.jobs j WHERE project_id=%s AND id NOT IN (SELECT id FROM memory.jobs WHERE project_id=%s ORDER BY created_at DESC LIMIT 100)", (self.project, self.project))
        hundred = statements()
        for name, (rows, queries) in one.items():
            with self.subTest(collection=name):
                self.assertEqual((rows, hundred[name][0]), (1, 100))
                self.assertEqual(len(hundred[name][1]), len(queries), hundred[name][1])
        # With volume and fresh statistics, and nothing forced: each table is entered by its primary key, not by walking the memories of the project.
        class Undo(Exception):
            pass
        with self.assertRaises(Undo), self.store.transaction() as c:
            c.execute("""INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector)
                SELECT %s,gen_random_uuid()::text,1,'h','note','{}','s','a',now(),''::tsvector FROM generate_series(1,20000)""", (self.project,))
            c.execute("INSERT INTO memory.documents(project_id,id,version,canonical_hash,body) SELECT %s,gen_random_uuid()::text,1,'h','{}' FROM generate_series(1,20000)", (self.project,))
            c.execute('ANALYZE memory.memory_items')
            c.execute('ANALYZE memory.documents')
            ids = [row['id'] for row in c.execute('SELECT id FROM memory.memory_items WHERE project_id=%s LIMIT 100', (self.project,)).fetchall()]
            plan = [row['QUERY PLAN'] for row in c.execute('EXPLAIN ' + store_common.SUBJECTS, (self.project, ids, self.project, ids)).fetchall()]
            raise Undo()  # neither the rows nor their statistics stay
        said = chr(10).join(plan)
        self.assertIn('memory_items_pkey', said)
        self.assertIn('documents_pkey', said)
        self.assertNotIn('Seq Scan', said)


RECENT_KINDS = {'notes': ('item_id', 'occurred_at'), 'sessions': ('id', 'started_at'), 'jobs': ('id', 'created_at'), 'activity-log': ('event_id', 'created_at'), 'history': ('event_id', 'created_at')}
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def seed_recent(store, project, total=200, *, offset=0):
    """`total` rows per collection with random ids, one second apart and every fourth one tied with the previous date; what each collection must answer, newest first."""
    expected = {kind: [] for kind in RECENT_KINDS}
    with store.transaction() as c:
        for index in range(offset, offset+total):
            at = START+timedelta(seconds=index-(1 if index % 4 == 3 else 0))
            ids = {kind: str(uuid.uuid4()) for kind in RECENT_KINDS}
            payload = json.dumps({'title': 'Seeded %d' % index, 'content': 'Synthetic', 'category': 'API', **({'validation_status': 'validated'} if index == offset else {})})
            c.execute("INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector) VALUES(%s,%s,1,'h','note',%s::jsonb,'s','a',%s,to_tsvector('simple','x'))",
                      (project, ids['notes'], payload, at))
            c.execute("INSERT INTO memory.sessions(project_id,id,agent_id,started_at) VALUES(%s,%s,'a',%s)", (project, ids['sessions'], at))
            c.execute("INSERT INTO memory.jobs(id,project_id,item_id,version,canonical_hash,resource_type,destination,operation,state,created_at) VALUES(%s,%s,%s,1,'h','item','embed','upsert','succeeded',%s)",
                      (ids['jobs'], project, ids['jobs'], at))
            for kind in ('activity-log', 'history'):  # one table: the two collections read the same events
                ids[kind] = ids['history']
            c.execute("INSERT INTO memory.events(id,project_id,canonical_hash,body,receipt,created_at) VALUES(%s,%s,'h',%s::jsonb,'{}',%s)",
                      (ids['history'], project, json.dumps({'event_type': 'note', 'item_id': ids['notes'], 'version': 1, 'session_id': 's', 'payload': json.loads(payload)}), at))
            for kind in RECENT_KINDS:
                expected[kind].append((at, ids[kind]))
    return {kind: [identity for _, identity in sorted(rows, reverse=True)] for kind, rows in expected.items()}


class RecentOrderTests(unittest.TestCase):
    """CA-62 (A2) and CA-64 (A3): the newest first with a `(date, id)` cursor, `since`, and the filters by state in the server."""

    def setUp(self):
        self.store, self.actor, self.project = create_core()
        self.service = PortalStore(self.store)

    def client(self):
        token = self.store.create_key(self.actor, {'name': 'recent-read', 'project_ids': [self.project], 'scopes': ['read']})['token']
        client = TestClient(create_app(Settings('unused'), store=self.store, auth=Auth(self.store)), headers={'Authorization': 'Bearer '+token})
        client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        return client

    def walk(self, client, kind, between=None, **params):
        found, cursor = [], None
        while True:
            response = client.get('/v1/'+kind, params={'project_id': self.project, 'limit': 30, **params, **({'cursor': cursor} if cursor else {})})
            self.assertEqual(response.status_code, 200, response.text)
            page = response.json()
            found.extend(item[RECENT_KINDS[kind][0]] for item in page['items'])
            cursor = page['next_cursor']
            self.assertEqual(bool(cursor), page['has_more'])
            if not cursor:
                return found
            if between:
                between()

    def test_two_hundred_random_ids_come_newest_first_and_the_cursor_neither_repeats_nor_skips(self):
        expected = seed_recent(self.store, self.project)
        client = self.client()
        for kind in RECENT_KINDS:
            with self.subTest(collection=kind):
                self.assertEqual(self.walk(client, kind, order='recent'), expected[kind])
                first = client.get('/v1/'+kind, params={'project_id': self.project, 'order': 'recent', 'limit': 5}).json()
                self.assertEqual(first['ordering'], 'recent')

    def test_rows_that_arrive_between_two_pages_neither_repeat_nor_hide_the_ones_already_there(self):
        expected = seed_recent(self.store, self.project, 100)
        client, arrived = self.client(), []
        for kind in RECENT_KINDS:
            with self.subTest(collection=kind):
                def arrives():
                    arrived.append(seed_recent(self.store, self.project, 3, offset=1000+4*len(arrived)))
                known = [identity for rows in reversed(arrived) for identity in rows[kind]]
                self.assertEqual(self.walk(client, kind, arrives, order='recent'), known+expected[kind])

    def test_since_keeps_the_rows_from_that_instant_on(self):
        expected = seed_recent(self.store, self.project, 80)
        client = self.client()
        since = (START+timedelta(seconds=40)).isoformat()
        for kind in RECENT_KINDS:
            with self.subTest(collection=kind):
                self.assertEqual(self.walk(client, kind, order='recent', since=since), expected[kind][:40])
                # the same instant written in another offset is the same page
                self.assertEqual(self.walk(client, kind, order='recent', since='2026-01-01T02:00:40+02:00'), expected[kind][:40])

    def test_without_the_new_parameters_the_answer_and_its_cursor_are_the_ones_of_before(self):
        seed_recent(self.store, self.project, 12)
        client = self.client()
        for kind in RECENT_KINDS:
            with self.subTest(collection=kind):
                plain = client.get('/v1/'+kind, params={'project_id': self.project, 'limit': 5}).json()
                identities = [item[RECENT_KINDS[kind][0]] for item in plain['items']]
                self.assertEqual(identities, sorted(identities))
                if kind == 'activity-log':  # the only one of the five that always answered through the portal pages
                    self.assertEqual(sorted(plain), ['filters', 'has_more', 'items', 'next_cursor', 'ordering', 'rule_policy'])
                    self.assertEqual(plain['ordering'], 'stable_id')
                    self.assertEqual(sorted(plain['filters']), ['category', 'kind', 'project', 'query', 'session_id'])
                else:
                    self.assertEqual(sorted(plain), ['has_more', 'items', 'next_cursor'])
        # a cursor handed out by the previous release (binding of the five filters) still opens its next page
        filters = {'project': self.project, 'kind': 'notes', 'category': 'API', 'session_id': '', 'query': ''}
        first = client.get('/v1/notes', params={'project_id': self.project, 'category': 'API', 'limit': 5}).json()
        old = base64.urlsafe_b64encode(json.dumps({'v': 1, 'binding': digest(filters), 'id': first['items'][-1]['item_id']}, separators=(',', ':')).encode()).decode().rstrip('=')
        self.assertEqual(first['next_cursor'], old)

    def test_a_cursor_only_opens_the_order_and_the_filters_it_was_made_for(self):
        seed_recent(self.store, self.project, 12)
        client = self.client()
        base = {'project_id': self.project, 'limit': 5}
        recent = client.get('/v1/notes', params={**base, 'order': 'recent'}).json()['next_cursor']
        stable = client.get('/v1/notes', params=base).json()['next_cursor']
        since = START.isoformat()
        forged = json.loads(base64.urlsafe_b64decode(recent+'='*(-len(recent) % 4)))
        def token(source=forged, **changes):
            return base64.urlsafe_b64encode(json.dumps({**source, **changes}).encode()).decode().rstrip('=')
        first = json.loads(base64.urlsafe_b64decode(stable+'='*(-len(stable) % 4)))
        paged = {'v': 1, 'binding': digest({'project': self.project, 'kind': 'notes', 'category': 'API', 'session_id': '', 'query': ''}), 'id': 'x'}
        refused = [{'cursor': recent}, {'cursor': stable, 'order': 'recent'}, {'cursor': recent, 'order': 'recent', 'since': since},
                   {'cursor': recent, 'order': 'recent', 'validation_status': 'validated'},
                   *({'cursor': token(**changes), 'order': 'recent'} for changes in ({'v': 1}, {'at': '2026-01-01T00:00:00'}, {'at': 'nonsense'}, {'at': 7}, {'at': None}, {'id': ''}, {'id': 'x'*201},
                                                                                            {'id': 'a\x00b'}, {'id': '\ud800'}, {'at': '0001-01-01T00:00:00+23:59'}, {'at': '9999-12-31T23:59:59-23:59'})),
                   *({'cursor': token(first, last_id=identity)} for identity in ('a\x00b', '\ud800')), *({'cursor': token(paged, id=identity), 'category': 'API'} for identity in ('a\x00b', '\ud800'))]  # text PostgreSQL does not hold: a refused cursor, never a 500
        for params in refused:
            with self.subTest(params=params):
                response = client.get('/v1/notes', params={**base, **params})
                self.assertEqual((response.status_code, response.json()['error']['code']), (422, 'invalid_cursor'))
        self.assertEqual(client.get('/v1/notes', params={**base, 'order': 'recent', 'cursor': token()}).status_code, 200)

    def test_values_outside_the_vocabulary_and_since_without_the_order_are_refused(self):
        client = self.client()
        for path, params in (('notes', {'order': 'oldest'}), ('notes', {'order': 'recent', 'since': '2026-01-01T00:00:00'}), ('notes', {'order': 'recent', 'since': 'yesterday'}),
                             ('notes', {'since': START.isoformat()}), ('jobs', {'state': 'broken'}), ('notes', {'validation_status': 'maybe'}), ('rules', {'validation_status': 'maybe'}),
                             ('notes', {'order': 'recent', 'since': '0001-01-01T00:00:00+14:00'})):
            with self.subTest(path=path, params=params):
                self.assertEqual(client.get('/v1/'+path, params={'project_id': self.project, **params}).status_code, 422)
        self.assertEqual(client.get('/v1/jobs', params={'project_id': self.project, 'retryable': 'maybe'}).status_code, 422)
        for arguments in ({'kind': 'notes', 'retryable': True}, {'kind': 'notes', 'agent_id': 'claude'}, {'kind': 'rules', 'order': 'recent'}, {'kind': 'notes', 'state': 'failed'}, {'kind': 'jobs', 'validation_status': 'validated'}, {'kind': 'jobs', 'state': 'broken'}, {'kind': 'notes', 'order': 'oldest'}):
            with self.subTest(arguments=arguments), self.assertRaises(MemoryError):
                self.service.page(self.actor, self.project, **arguments)

    def test_a_failure_of_page_seven_is_in_the_first_page_filtered_by_state(self):
        seed_recent(self.store, self.project, 200)
        client = self.client()
        jobs = self.walk(client, 'jobs')
        target = jobs[6*30+4]
        self.assertEqual(jobs.index(target)//30, 6, 'the failure is in page 7 of the list without filter')
        with self.store.transaction() as c:
            c.execute("UPDATE memory.jobs SET state='failed',error_code='fixture' WHERE id=%s", (target,))
        for order in ({}, {'order': 'recent'}):
            with self.subTest(order=order):
                page = client.get('/v1/jobs', params={'project_id': self.project, 'limit': 30, 'state': 'failed', **order}).json()
                self.assertEqual([item['id'] for item in page['items']], [target])
                self.assertFalse(page['has_more'])

    def test_the_sessions_of_an_agent_are_all_of_them_and_only_its_own(self):
        seed_recent(self.store, self.project, 120)
        with self.store.transaction() as c:
            oldest = c.execute('SELECT id FROM memory.sessions WHERE project_id=%s ORDER BY started_at,id LIMIT 1', (self.project,)).fetchone()['id']
            c.execute("UPDATE memory.sessions SET agent_id='claude-code' WHERE project_id=%s", (self.project,))
            c.execute("UPDATE memory.sessions SET agent_id='claude' WHERE project_id=%s AND id=%s", (self.project, oldest))
        client = self.client()
        self.assertEqual(self.walk(client, 'sessions', order='recent', agent_id='claude'), [oldest])
        self.assertEqual(len(self.walk(client, 'sessions', order='recent', agent_id='claude-code')), 119)
        self.assertEqual(client.get('/v1/sessions', params={'project_id': self.project, 'agent_id': 'x'*201}).status_code, 422)
        self.assertEqual(client.get('/v1/sessions', params={'project_id': self.project, 'agent_id': 'nul\0'}).status_code, 422)

    def test_the_sessions_an_agent_worked_in_come_from_a_bounded_read_of_the_newest_events(self):
        seed_recent(self.store, self.project, 120)
        with self.store.transaction() as c:
            visited, old = (row['id'] for row in c.execute('SELECT id FROM memory.sessions WHERE project_id=%s ORDER BY started_at,id LIMIT 2', (self.project,)).fetchall())
            newest, oldest = (c.execute('SELECT id FROM memory.events WHERE project_id=%s ORDER BY created_at '+way+',id LIMIT 1', (self.project,)).fetchone()['id'] for way in ('DESC', 'ASC'))
            for identity, session in ((newest, visited), (oldest, old)):
                c.execute("UPDATE memory.events SET body=body||jsonb_build_object('agent_id','visitor','session_id',%s::text) WHERE id=%s", (session, identity))
            c.execute('ANALYZE memory.events')
        plans = []
        with explained(self.store, plans), patch('memory_platform.portal_store.AGENT_EVENTS', 50):
            page = self.service.page(self.actor, self.project, 'sessions', limit=30, order='recent', agent_id='visitor')
        self.assertEqual([item['id'] for item in page['items']], [visited], 'the oldest event is out of the ones that are read')
        self.assertIn('memory_events_activity', plans[0])
        self.assertEqual({item['id'] for item in self.service.page(self.actor, self.project, 'sessions', order='recent', agent_id='visitor')['items']}, {visited, old})

    def test_an_old_failure_that_can_be_retried_is_in_the_first_page_behind_hundreds_that_cannot(self):
        seed_recent(self.store, self.project, 300)
        client = self.client()
        target = self.walk(client, 'jobs', order='recent')[-1]
        with self.store.transaction() as c:
            c.execute("UPDATE memory.jobs SET state='failed',error_code='superseded' WHERE project_id=%s", (self.project,))
            c.execute("UPDATE memory.jobs SET error_code='provider_error' WHERE id=%s", (target,))
            c.execute('ANALYZE memory.jobs')
        plans = []
        with explained(self.store, plans):
            page = self.service.page(self.actor, self.project, 'jobs', limit=30, order='recent', state='failed', retryable=True)
        self.assertEqual([item['id'] for item in page['items']], [target])
        self.assertIn('jobs_failed_retryable', plans[0])  # its own index: the cost does not grow with the failures that cannot be retried
        self.assertNotIn('Sort', plans[0])
        self.assertEqual(len(client.get('/v1/jobs', params={'project_id': self.project, 'limit': 100, 'state': 'failed', 'retryable': 'false'}).json()['items']), 100)

    def test_the_stored_vector_finds_every_word_of_the_title_and_the_content(self):
        content = 'Uno-dos 3.14 src/app/main.py v0.9.0 user@example.invalid https://example.invalid/a?b=c <b>negrita</b> niño L\'été 10:30 snake_case CamelCase'
        value = event(self.project, generate=False, payload={'title': 'Título de prueba (1/2)', 'content': content, 'tags': ['kairos:rule']})
        self.store.ingest_event(self.actor, value)
        with self.store.transaction() as c:
            missing = c.execute("""SELECT w.lexeme FROM memory.memory_items i, unnest(to_tsvector('simple',concat_ws(' ',i.payload->>'title',i.payload->>'content'))) w
                WHERE i.project_id=%s AND NOT w.lexeme=ANY(tsvector_to_array(i.search_vector))""", (self.project,)).fetchall()
        self.assertEqual(missing, [])
        for kind in ('notes', 'rules'):
            for word in content.split():
                with self.subTest(kind=kind, word=word):
                    self.assertEqual([item['item_id'] for item in self.service.page(self.actor, self.project, kind, query=word)['items']], [value['item_id']])

    def test_a_page_by_text_examines_a_bounded_stretch_and_its_cursor_goes_on_from_there(self):
        """No index covers the text of these four: a page stops after `PAGE_SCAN` rows, says so, and the walk still finds everything."""
        expected = seed_recent(self.store, self.project, 40)
        rare = {kind: {expected[kind][index] for index in (3, 4, 30)} for kind in ('sessions', 'jobs', 'history')}
        rare['activity-log'] = rare['history']
        with self.store.transaction() as c:
            c.execute("UPDATE memory.sessions SET agent_id='zzzrare' WHERE project_id=%s AND id=ANY(%s)", (self.project, list(rare['sessions'])))
            c.execute("UPDATE memory.jobs SET destination='extract',operation='zzzrare' WHERE project_id=%s AND id=ANY(%s)", (self.project, list(rare['jobs'])))
            c.execute("""UPDATE memory.events SET body=jsonb_set(jsonb_set(body,'{event_type}','"zzzrare"'),'{payload,title}','"zzzrare"') WHERE project_id=%s AND id=ANY(%s)""", (self.project, list(rare['history'])))
        client = self.client()
        for kind, wanted in rare.items():
            with self.subTest(kind=kind), patch.object(portal_store, 'PAGE_SCAN', 7):
                self.assertEqual(self.walk(client, kind, q='zzzrare', order='recent'), [identity for identity in expected[kind] if identity in wanted])
                self.assertEqual(self.walk(client, kind, q='zzzrare'), sorted(wanted))
                page = client.get('/v1/'+kind, params={'project_id': self.project, 'q': 'zzzrare', 'order': 'recent'}).json()
                self.assertEqual((len(page['items']), page['has_more'], page['scan_limited']), (2, True, True))
                self.assertNotIn('scan_limited', client.get('/v1/'+kind, params={'project_id': self.project}).json(), 'without a text nothing is bounded')
            with self.subTest(kind=kind), patch.object(portal_store, 'PAGE_SCAN', 40):  # exactly the project: there is nothing beyond
                self.assertFalse(client.get('/v1/'+kind, params={'project_id': self.project, 'q': 'zzzrare'}).json()['has_more'])

    def test_validation_status_filters_notes_and_rules_by_the_status_they_show(self):
        statuses = {'validated': {'validation_status': 'validated', 'evidence': ['fixture://review']}, 'unverified': {'validation_status': 'unverified'}, 'observed': {'validation_status': 'observed'}, 'unset': {}}
        ids = {}
        for name, extra in statuses.items():
            for tags in ([], ['kairos:rule']):
                value = event(self.project, generate=False, payload={'title': name, 'content': 'Synthetic evidence', 'tags': tags, **extra})
                self.store.ingest_event(self.actor, value)
                ids[name, bool(tags)] = value['item_id']
        client = self.client()
        expected = {'validated': ['validated'], 'unverified': ['unverified'], 'observed': ['observed', 'unset']}  # a memory without the field is shown as `observed`
        for status, names in expected.items():
            for path in ('notes', 'rules'):
                with self.subTest(status=status, path=path):
                    page = client.get('/v1/'+path, params={'project_id': self.project, 'validation_status': status}).json()
                    self.assertEqual({item['item_id'] for item in page['items']}, {ids[name, rule] for name in names for rule in ((True,) if path == 'rules' else (True, False))})
                    self.assertEqual({item['validation_status'] for item in page['items']}, {status})

    def test_a_cursor_nested_too_deep_is_refused(self):
        deep = base64.urlsafe_b64encode(b'['*2999).decode().rstrip('=')
        response = self.client().get('/v1/notes', params={'project_id': self.project, 'cursor': deep})
        self.assertEqual((response.status_code, response.json()['error']['code']), (422, 'invalid_cursor'))

    def test_a_text_that_postgresql_does_not_hold_is_a_refused_request_in_every_read(self):
        client = self.client()
        refused = [('/v1/'+kind, {'project_id': self.project, name: 'a\x00b'}) for kind in ('notes', 'sessions', 'jobs', 'history', 'observations', 'rules', 'activity-log') for name in ('category', 'session_id', 'q')]
        refused += [('/v1/jobs/a%00b', {}), ('/v1/events/a%00b', {})]
        for path, params in refused:
            with self.subTest(path=path, params=params):
                response = client.get(path, params=params)
                self.assertEqual((response.status_code, response.json()['error']['code']), (422, 'invalid_request'))

    def test_any_other_data_error_of_the_database_is_still_a_failure_of_the_service(self):
        with patch.object(self.store, 'stats', side_effect=psycopg.errors.NumericValueOutOfRange('integer out of range')):
            client = self.client()
            response = TestClient(client.app, headers=client.headers, raise_server_exceptions=False).get('/v1/stats', params={'project_id': self.project})
        self.assertEqual((response.status_code, response.json()['error']['code']), (503, 'service_unavailable'))

    def test_a_page_by_validation_status_examines_a_bounded_stretch_and_its_cursor_goes_on_from_there(self):
        """No index covers the status: a rare one would read the whole project (4.5 s with 400,000 memories). A page stops after `PAGE_SCAN` of them, says so and the walk still finds them all."""
        expected = seed_recent(self.store, self.project, 40)['notes']
        rare = {expected[index] for index in (3, 4, 30)}
        with self.store.transaction() as c:
            c.execute("UPDATE memory.memory_items SET payload=jsonb_set(payload,'{validation_status}','\"unverified\"') WHERE project_id=%s AND id=ANY(%s)", (self.project, list(rare)))
        client = self.client()
        for order, wanted in (({'order': 'recent'}, [identity for identity in expected if identity in rare]), ({}, sorted(rare))):
            for path in ('notes', 'rules') if not order else ('notes',):
                with self.subTest(order=order, path=path), patch.object(portal_store, 'PAGE_SCAN', 7):
                    self.assertEqual(self.walk(client, path, validation_status='unverified', **order), wanted if path == 'notes' else [])
        with patch.object(portal_store, 'PAGE_SCAN', 7):
            page = client.get('/v1/notes', params={'project_id': self.project, 'validation_status': 'unverified', 'order': 'recent'}).json()
            self.assertEqual(([item['item_id'] for item in page['items']], page['has_more'], page['scan_limited']), (expected[3:5], True, True))
            full = client.get('/v1/notes', params={'project_id': self.project, 'validation_status': 'unverified', 'order': 'recent', 'limit': 1}).json()
            self.assertEqual(([item['item_id'] for item in full['items']], 'scan_limited' in full), ([expected[3]], False))
        with patch.object(portal_store, 'PAGE_SCAN', 40):  # exactly the project: there is nothing beyond
            self.assertFalse(client.get('/v1/notes', params={'project_id': self.project, 'validation_status': 'unverified'}).json()['has_more'])

    def test_the_new_order_keeps_the_filters_of_before_and_the_permissions_of_the_project(self):
        store, service = self.store, self.service
        wanted = event(self.project, generate=False, session_id='wanted', occurred_at='2026-11-02T10:00:00Z', payload={'title': 'Older', 'content': 'x', 'category': 'API'})
        newest = event(self.project, generate=False, session_id='wanted', occurred_at='2026-11-03T10:00:00Z', payload={'title': 'Newest', 'content': 'x', 'category': 'API'})
        other = event(self.project, generate=False, session_id='other', occurred_at='2026-11-04T10:00:00Z', payload={'title': 'Other', 'content': 'x', 'category': 'else'})
        for value in (wanted, newest, other):
            store.ingest_event(self.actor, value)
        page = service.page(self.actor, self.project, 'notes', category='API', session_id='wanted', order='recent')
        self.assertEqual([item['item_id'] for item in page['items']], [newest['item_id'], wanted['item_id']])
        self.assertEqual([item['id'] for item in service.page(self.actor, self.project, 'sessions', category='API', order='recent')['items']], ['wanted'])
        self.assertEqual({item['event_id'] for item in service.page(self.actor, self.project, 'history', session_id='wanted', order='recent')['items']}, {wanted['event_id'], newest['event_id']})
        foreign = create_core()[2]
        client = self.client()
        for kind in RECENT_KINDS:
            with self.subTest(collection=kind):
                self.assertEqual(client.get('/v1/'+kind, params={'project_id': foreign, 'order': 'recent'}).status_code, 404)

    def test_the_pages_of_the_new_order_read_their_index_and_never_sort_the_project(self):
        """The plan of each page of `order=recent` that has an index for its dates: an index scan and no sort (the volume is measured outside the suite)."""
        seed_recent(self.store, self.project, 400)
        with self.store.transaction() as c:  # the plan must not depend on when the autovacuum looked at the tables
            c.execute('ANALYZE memory.memory_items, memory.jobs, memory.events')
        indexes = {'notes': 'memory_items_occurred', 'jobs': 'jobs_created', 'history': 'memory_events_activity', 'activity-log': 'memory_events_activity'}
        for kind, index in indexes.items():
            for extra in ({}, {'state': 'succeeded'}) if kind == 'jobs' else ({},):
                with self.subTest(collection=kind, **extra):
                    plans = []
                    with explained(self.store, plans):
                        first = self.service.page(self.actor, self.project, kind, limit=20, order='recent', since=START, **extra)
                        self.service.page(self.actor, self.project, kind, limit=20, order='recent', since=START, cursor=first['next_cursor'], **extra)
                    self.assertEqual(len(plans), 2)
                    for plan in plans:
                        self.assertRegex(plan, 'jobs_(state_)?created' if extra else index)  # with every job in that state both indexes cost the same
                        self.assertNotIn('Sort', plan)


@contextmanager
def explained(store, plans):
    """Every page statement of `store` is also explained, without sequential scans (the fixture is small), and its plan kept in `plans`."""
    original = store.transaction

    @contextmanager
    def spied():
        with original() as connection:
            class Spy:
                def execute(_, query, params=None, **kw):
                    if 'ORDER BY' in query and 'LIMIT' in query:
                        connection.execute('SET LOCAL enable_seqscan=off')
                        connection.execute('SET LOCAL enable_bitmapscan=off')
                        plans.append('\n'.join(row['QUERY PLAN'] for row in connection.execute('EXPLAIN '+query, params).fetchall()))
                    return connection.execute(query, params, **kw)

                def __getattr__(_, name):
                    return getattr(connection, name)
            yield Spy()
    with patch.object(store, 'transaction', spied):
        yield
