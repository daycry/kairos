"""`GET /v1/projects?view=summary` (K-14): the projects without counting their memories, saying when there are more than the 100 it gives."""
import unittest
import uuid
from unittest.mock import patch

import psycopg
from fastapi.testclient import TestClient

from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.tests.test_store import create_core, event


class ProjectSummaryTests(unittest.TestCase):
    def setUp(self):
        self.store, self.admin, self.pid = create_core()
        self.store.ingest_event(self.admin, event(self.pid, generate=False))
        self.client = TestClient(create_app(Settings(self.store.dsn), store=self.store))

    def headers(self, projects):
        return {'Authorization': 'Bearer ' + self.store.create_key(self.admin, {'name': 'reader', 'project_ids': projects, 'scopes': ['read']})['token']}

    def get(self, headers, **params):
        response = self.client.get('/v1/projects', params=params, headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def more_projects(self, count):
        names = ['s-%s-%03d' % (uuid.uuid4().hex[:10], index) for index in range(count)]
        with self.store.transaction() as c:
            for name in names:
                c.execute("""INSERT INTO memory.projects(id,title,policy,mapping) VALUES(%s,%s,'{"capture_mode":"off","temporal_projection":false}','{}')""", (name, name))
        self.addCleanup(self.drop, names)  # the other tests of this database list its first 100 projects
        return names

    def drop(self, names):
        with self.store.transaction() as c:
            c.execute('DELETE FROM memory.projects WHERE id=ANY(%s)', (names,))

    def test_the_summary_is_the_list_without_counts_and_categories(self):
        headers = self.headers([self.pid, *self.more_projects(1)])
        full, summary = self.get(headers), self.get(headers, view='summary')
        self.assertEqual(set(full), {'projects'}, 'without the parameter the answer does not change')
        self.assertEqual(next(p for p in full['projects'] if p['id'] == self.pid)['counts']['notes'], 1)
        self.assertEqual(summary, {'projects': [{key: value for key, value in project.items() if key not in ('counts', 'categories')} for project in full['projects']],
                                   'total': 2, 'truncated': False})
        self.assertEqual(set(summary['projects'][0]), {'id', 'title', 'capture_mode', 'temporal_projection'})

    def test_the_summary_reads_no_memory(self):
        headers, seen, real = self.headers([self.pid]), [], psycopg.Cursor.execute

        def execute(cursor, query, *args, **kwargs):
            seen.append(str(query))
            return real(cursor, query, *args, **kwargs)
        with patch.object(psycopg.Cursor, 'execute', execute):
            self.get(headers, view='summary')
            summary = '\n'.join(seen)
            self.get(headers)
        for table in ('memory_items', 'memory.documents', 'memory.sessions', 'memory.jobs'):
            self.assertNotIn(table, summary)
            self.assertIn(table, '\n'.join(seen), 'the list with counts does read it')

    def test_it_says_when_there_are_more_than_it_gives(self):
        names = self.more_projects(101)
        for projects, truncated in ((names[:100], False), (names, True)):
            with self.subTest(visible=len(projects)):
                found = self.get(self.headers(projects), view='summary')
                self.assertEqual((len(found['projects']), found['total'], found['truncated']), (100, len(projects), truncated))

    def test_another_view_is_refused_and_so_is_nobody(self):
        self.assertEqual(self.client.get('/v1/projects', params={'view': 'other'}, headers=self.headers([self.pid])).status_code, 422)
        self.assertEqual(self.client.get('/v1/projects', params={'view': 'summary'}).status_code, 401)


if __name__ == '__main__':
    unittest.main()
