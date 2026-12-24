"""A work list is archived and brought back without removing a row, and it says who edited it last and with which credential (T-92, CA-08 points 5 and 6)."""
from contextlib import nullcontext
from pathlib import Path
import re
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from memory_platform.agent_store import AgentStore
from memory_platform.app import create_app
from memory_platform.auth import Auth
from memory_platform.config import Settings
from memory_platform.errors import Conflict, Forbidden, NotFound
from memory_platform.extended_store import ExtendedStore, credential_used, last_edit
from memory_platform.models import WorkListArchived
from memory_platform.store import canonical
from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.tests.test_store import create_core

PACKAGE = Path(__file__).resolve().parents[1]
STORES = ((AgentStore, 'agent_work_lists', 'work'), (ExtendedStore, 'team_work_lists', 'team'))


class Rows(list):
    def fetchall(self):
        return list(self)

    def fetchone(self):
        return self[0] if self else None


class Database:
    """One list, at version 3. It keeps the statements that change something."""
    def __init__(self, exists=True, archived_at=None):
        self.row = {'name': 'Release', 'version': 3, 'archived_at': archived_at} if exists else None
        self.writes = []

    def execute(self, query, params=()):
        sql = ' '.join(query.split())
        if re.match('(INSERT|UPDATE|DELETE|TRUNCATE)', sql):
            self.writes.append((sql, params))
            self.row['archived_at'] = '2026-12-24T10:00:00+00:00' if 'clock_timestamp()' in sql else None
            return Rows([dict(self.row)])
        return Rows([dict(self.row)] if self.row and 'work_lists' in sql else [])


class Store:
    def __init__(self, database, permissions=('read', 'write')):
        self.database, self.permissions, self.events = database, permissions, []

    def transaction(self):
        return nullcontext(self.database)

    def _require(self, c, actor, project, permission):
        if permission not in self.permissions:
            raise Forbidden()

    def _audit(self, c, actor, action, project_id=None, resource_id=None):
        self.events.append((action, project_id, resource_id))


class ArchiveStatementsTests(unittest.TestCase):
    """Without a database: what the store asks for."""
    actor = {'id': 'ana', 'credential_type': 'session', 'session_id': 's'}

    def setUp(self):
        change = patch('memory_platform.extended_store.invalidate_auth')
        change.start()
        self.addCleanup(change.stop)

    def archive(self, domain, kind, store, *args):
        return getattr(domain(store), kind + '_archive')(self.actor, 'p', 'Release', *args)

    def test_archiving_only_dates_the_row_and_bringing_it_back_only_clears_the_date(self):
        for domain, table, kind in STORES:
            with self.subTest(table=table):
                store = Store(Database())
                answer = self.archive(domain, kind, store, True, 3)
                self.assertEqual((answer['list'], answer['version']), ('Release', 3))
                WorkListArchived.model_validate(answer)  # a field the model does not have is a 500 after the change is saved
                self.assertTrue(answer['archived_at'])
                self.assertIsNone(self.archive(domain, kind, store, False)['archived_at'])
                self.assertEqual(len(store.database.writes), 2)
                for sql, _params in store.database.writes:
                    self.assertRegex(sql, r'^UPDATE memory\.%s SET archived_at=\S+ WHERE ' % table)
                scope = 'team.work' if kind == 'team' else 'work'
                self.assertEqual(store.events, [(scope + '.archived', 'p', 'Release'), (scope + '.restored', 'p', 'Release')])

    def test_what_is_already_so_changes_nothing(self):
        for domain, table, kind in STORES:
            with self.subTest(table=table):
                store = Store(Database(archived_at='2026-12-20T10:00:00+00:00'))
                self.assertEqual(self.archive(domain, kind, store, True)['archived_at'], '2026-12-20T10:00:00+00:00')
                self.assertEqual((store.database.writes, store.events), ([], []))

    def test_it_is_refused_without_write_without_the_list_and_after_a_change_nobody_saw(self):
        for domain, table, kind in STORES:
            for store, args, error in ((Store(Database(), ('read',)), (True,), Forbidden), (Store(Database(exists=False)), (True,), NotFound), (Store(Database()), (True, 2), Conflict)):
                with self.subTest(table=table, error=error.__name__), self.assertRaises(error):
                    self.archive(domain, kind, store, *args)
                self.assertEqual(store.database.writes, [])

    def test_the_credential_of_an_edit_is_kept_by_its_name_and_never_by_its_id(self):
        keys = {'k-oauth': {'kind': 'oauth', 'name': 'Unnamed', 'client_name': 'Codex'}, 'k-ci': {'kind': 'ci', 'name': 'Nightly build', 'client_name': None}}

        class Keys:
            def execute(self, query, params):
                return Rows([keys[params[0]]] if params[0] in keys else [])
        for actor, expected in ((self.actor, {'kind': 'session', 'name': None}), ({'credential_type': 'bearer', 'key_id': 'k-oauth'}, {'kind': 'oauth', 'name': 'Codex'}),
                                ({'credential_type': 'bearer', 'key_id': 'k-ci'}, {'kind': 'ci', 'name': 'Nightly build'}), ({'credential_type': 'bootstrap'}, None)):
            with self.subTest(actor=actor):
                self.assertEqual(credential_used(Keys(), actor), expected)

    def test_the_credential_of_another_edit_is_not_the_one_of_the_last(self):
        # A server of 0.7.0 edits the list and leaves the column of the edit before; `version` never leaves this module.
        row = {'updated_by': 'ana', 'username': 'Ana', 'updated_at': 'now', 'version': 4}
        for kept, shown in (({'kind': 'ci', 'name': 'Nightly', 'version': 4}, {'kind': 'ci', 'name': 'Nightly'}), ({'kind': 'ci', 'name': 'Nightly', 'version': 3}, None), ({'kind': 'ci', 'name': 'Nightly'}, None), (None, None)):
            with self.subTest(kept=kept):
                self.assertEqual(last_edit({**row, 'updated_credential': kept}, lambda person: True)['updated_with'], shown)

    def test_the_name_of_a_credential_is_for_its_owner_and_for_whoever_administers_the_project(self):
        row = {'updated_by': 'ana', 'username': 'Ana', 'updated_at': 'now', 'version': 4, 'updated_credential': {'kind': 'ci', 'name': 'Nightly', 'version': 4}}

        class Grants:
            def __init__(self, *permissions):
                self.permissions = permissions

            def _require(self, _c, _actor, _project, permission):
                if permission not in self.permissions:
                    raise Forbidden()
        for person, permissions, name in (('ana', ('read',), 'Nightly'), ('bea', ('read', 'write'), None), ('bea', ('read', 'admin'), 'Nightly')):
            with self.subTest(person=person, permissions=permissions):
                shown = last_edit(row, ExtendedStore(Grants(*permissions))._names(None, {'id': person}, 'p1'))
                self.assertEqual((shown['updated_with'], shown['updated_by_username']), ({'kind': 'ci', 'name': name}, 'Ana'))

    def test_a_write_in_a_team_list_locks_the_project_before_the_person_and_keeps_the_version_of_the_credential(self):
        """`remove_member`, `set_member` and `offer_project` lock the project and then the persons: the other way round here, one of the two ends in a deadlock."""
        statements = []

        class Writes:
            def execute(self, query, params=()):
                sql = ' '.join(query.split())
                statements.append((sql, params))
                return Rows([{'policy': {'capture_mode': 'summary'}, 'lists': 0, 'entries': 0, 'bytes': 0}] if 'policy' in sql or 'count(*)' in sql else [])
        store = Store(Writes())
        ExtendedStore(store).team_write(self.actor, 'p', 'Release', {'status': 'doing'}, 'r')
        locks = [re.search(r'FROM memory\.(\w+)', sql)[1] for sql, _params in statements if 'FOR SHARE' in sql]
        self.assertEqual(locks[:2], ['projects', 'actors'])
        [params] = [params for sql, params in statements if sql.startswith('INSERT INTO memory.team_work_lists')]
        self.assertIn(canonical({'kind': 'session', 'name': None, 'version': 1}), params)

        statements.clear()
        with self.assertRaises(Forbidden):
            ExtendedStore(Store(Writes(), ('read',))).team_write(self.actor, 'p', 'Release', {'status': 'doing'}, 'r')
        self.assertEqual(statements, [], 'who may not write makes nobody wait')

    def test_the_archived_lists_never_push_out_the_open_ones(self):
        asked = []

        class Lists:
            def execute(self, query, params=()):
                sql = ' '.join(query.split())
                asked.append(sql)
                return Rows()
        ExtendedStore(Store(Lists())).team_read(self.actor, 'p', include_archived=True)
        self.assertRegex(next(sql for sql in asked if 'team_work_lists' in sql), r'ORDER BY t\.archived_at IS NOT NULL,t\.name LIMIT 100$')

    def test_nothing_of_the_service_removes_a_row_of_the_lists(self):
        for path in PACKAGE.glob('*.py'):
            self.assertNotRegex(path.read_text(encoding='utf-8'), r'(?is)(DELETE\s+FROM|TRUNCATE)\s+(TABLE\s+)?memory\.(agent|team)_work', path.name)


class WorkArchiveTests(unittest.TestCase):
    def setUp(self):
        self.store, self.admin, self.project = create_core()
        self.token = self.store.create_key(self.admin, {'name': 'Laptop agent', 'project_ids': [self.project], 'scopes': ['read', 'write']})['token']
        client = TestClient(create_app(Settings('unused'), store=self.store, auth=Auth(self.store)), headers={'Authorization': 'Bearer ' + self.token})
        self.client = client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        self.at = '/v1/projects/' + self.project

    def write(self, path, request_id, name='Release', **more):
        answer = self.client.post(self.at + path, json={'list': name, 'fields': {'task': 'Review ' + request_id, 'status': 'doing'}, 'request_id': request_id, **more})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def lists(self, path, **params):
        answer = self.client.get(self.at + path, params=params)
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()['lists']

    def test_with_the_archived_ones_the_open_ones_come_first_and_the_cut_is_told(self):
        text = {f'field {n}': 'x' * 7900 for n in range(2)}
        for name in ('A old', 'B old', 'Z open'):
            for task in range(1 if name == 'Z open' else 8):
                answer = self.client.post(self.at + '/team-work', json={'list': name, 'fields': {'task': f't{task}', **text}, 'request_id': f'{name}-{task}'})
                self.assertEqual(answer.status_code, 200, answer.text)
        for name in ('A old', 'B old'):
            self.client.post(self.at + '/team-work/archive', json={'list': name}).raise_for_status()
        answer = self.client.get(self.at + '/team-work', params={'include_archived': True}).json()
        self.assertEqual(([row['list'] for row in answer['lists']], answer['truncated']), (['Z open', 'A old'], True))

    def rows(self):
        with self.store.transaction() as c:
            return {table: c.execute('SELECT count(*) AS n FROM memory.' + table + ' WHERE project_id=%s', (self.project,)).fetchone()['n'] for table in ('agent_work_lists', 'agent_work_entries', 'team_work_lists', 'team_work_entries')}

    def test_an_archived_list_leaves_the_boards_keeps_its_rows_and_comes_back(self):
        for path in ('/work-state', '/team-work'):
            with self.subTest(path=path):
                self.write(path, 'one')
                self.write(path, 'other', name='Other')
                before = self.rows()
                done = self.client.post(self.at + path + '/archive', json={'list': 'Release', 'expected_version': 1})
                self.assertEqual(done.status_code, 200, done.text)
                self.assertTrue(done.json()['archived_at'])
                self.assertEqual(self.rows(), before)
                self.assertEqual([found['list'] for found in self.lists(path)], ['Other'])
                shown = self.lists(path, include_archived=True)
                self.assertEqual([(found['list'], bool(found.get('archived_at'))) for found in shown], [('Other', False), ('Release', True)])
                named = self.lists(path, list='Release')  # an agent that asks for it by name still finds the version it has to give
                self.assertEqual((named[0]['version'], bool(named[0]['archived_at'])), (1, True))
                back = self.client.post(self.at + path + '/archive', json={'list': 'Release', 'archived': False})
                self.assertEqual((back.status_code, back.json()['archived_at']), (200, None))
                self.assertEqual([found['list'] for found in self.lists(path)], ['Other', 'Release'])

    def test_a_new_task_brings_the_list_back(self):
        for path in ('/work-state', '/team-work'):
            with self.subTest(path=path):
                self.write(path, 'one')
                self.client.post(self.at + path + '/archive', json={'list': 'Release'}).raise_for_status()
                self.write(path, 'two', expected_version=1)
                self.assertEqual([(found['list'], found['version'], found.get('archived_at')) for found in self.lists(path)], [('Release', 2, None)])

    def test_the_search_and_the_brief_leave_it_out(self):
        self.write('/team-work', 'one')
        self.client.post(self.at + '/team-work/archive', json={'list': 'Release'}).raise_for_status()
        self.assertEqual((self.lists('/team-search', query='Review'), self.lists('/team-brief')), ([], []))

    def test_a_shared_list_says_who_edited_it_last_and_with_what(self):
        self.write('/team-work', 'one')
        with self.store.transaction() as c:
            username = c.execute('SELECT username FROM memory.actors WHERE id=%s', (self.admin['id'],)).fetchone()['username']
        for path, params in (('/team-work', {}), ('/team-search', {'query': 'Review'})):
            with self.subTest(path=path):
                [found] = self.lists(path, **params)
                self.assertEqual((found['updated_by_username'], found['updated_with']), (username, {'kind': 'legacy', 'name': 'Laptop agent'}))
        for change in ('version=version+1', 'updated_credential=NULL'):  # an edit of a server of 0.7.0, which leaves the column as it was, and a list from before the column
            with self.store.transaction() as c:
                c.execute(f'UPDATE memory.team_work_lists SET {change} WHERE project_id=%s', (self.project,))
            [found] = self.lists('/team-work')
            self.assertEqual((found['updated_by_username'], found['updated_with']), (username, None))

    def test_a_reader_cannot_and_a_stale_version_or_an_unknown_list_is_refused(self):
        self.write('/team-work', 'one')
        reader = self.store.create_key(self.admin, {'name': 'reader', 'project_ids': [self.project], 'scopes': ['read']})['token']
        for body, headers, status in (({'list': 'Release'}, {'Authorization': 'Bearer ' + reader}, 403), ({'list': 'Release', 'expected_version': 7}, None, 409), ({'list': 'Nobody made it'}, None, 404)):
            with self.subTest(status=status):
                self.assertEqual(self.client.post(self.at + '/team-work/archive', json=body, headers=headers).status_code, status)
        self.assertEqual(len(self.lists('/team-work')), 1)

    def test_the_own_list_of_another_person_with_the_same_name_is_not_touched(self):
        self.write('/work-state', 'one')
        other = 'other-' + uuid.uuid4().hex
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.actors(id,username,password_hash) VALUES(%s,%s,'x')", (other, other))
            c.execute('INSERT INTO memory.agent_work_lists(project_id,actor_id,name,version,canonical_hash,state) SELECT project_id,%s,name,version,canonical_hash,state FROM memory.agent_work_lists WHERE project_id=%s',
                      (other, self.project))
        self.client.post(self.at + '/work-state/archive', json={'list': 'Release'}).raise_for_status()
        with self.store.transaction() as c:
            self.assertEqual(c.execute('SELECT actor_id FROM memory.agent_work_lists WHERE project_id=%s AND archived_at IS NULL', (self.project,)).fetchall(), [{'actor_id': other}])


if __name__ == '__main__':
    unittest.main()
