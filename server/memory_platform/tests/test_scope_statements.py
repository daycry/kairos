"""K-05: a search asks for the permission of all its projects at once. The number of statements does not grow with the projects, and a project out of reach is refused as before."""
import asyncio
import unittest
import uuid
from unittest.mock import AsyncMock, Mock, patch

import psycopg

from memory_platform import models as m
from memory_platform.auth import Auth
from memory_platform.config import Settings
from memory_platform.errors import Forbidden, NotFound
from memory_platform.retrieval import Retrieval
from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.tests.test_store import create_core, event

MODEL = 'synthetic-model'


class ScopeStatementTests(unittest.TestCase):
    def setUp(self):
        self.store, self.admin, first = create_core()
        self.projects = [first]
        for _ in range(5):
            name = 'scope-' + uuid.uuid4().hex[:12]
            self.store.create_project(self.admin, {'id': name, 'title': name})
            self.projects.append(name)
        value = event(first, generate=False)
        self.store.ingest_event(self.admin, value)
        with self.store.transaction() as c:  # something for the vectors to find: the payload is fetched after a second check of the permissions
            c.execute("""INSERT INTO memory.embeddings(project_id,item_id,resource_type,version,canonical_hash,model,vector)
                         SELECT project_id,id,'item',version,canonical_hash,%s,ARRAY[1,0]::float8[] FROM memory.memory_items WHERE project_id=%s""", (MODEL, first))
        self.retrieval = Retrieval(self.store, Settings(self.store.dsn), Mock(embed=AsyncMock()))
        self.addCleanup(self.retrieval.close)
        self.calls = {
            'search_items': lambda actor, ids: self.store.search_items(actor, ids, 'locking'),
            'search_documents': lambda actor, ids: self.store.search_documents(actor, ids, 'locking'),
            'has_vectors': lambda actor, ids: self.store.has_vectors(actor, ids, MODEL),
            'search_vectors': lambda actor, ids: self.store.search_vectors(actor, ids, [1.0, 0.0], MODEL),
            'scope': lambda actor, ids: asyncio.run(self.retrieval._scope(actor, ids)),
            'search': lambda actor, ids: asyncio.run(self.retrieval.search(actor, m.Search(project_ids=ids, q='locking', semantic=False))),
        }

    def actors(self):
        """The three ways the resolver decides: an administrator, a person with grants, and a key."""
        user = self.store.create_user(self.admin, {'username': 'u-' + uuid.uuid4().hex[:12], 'project_ids': self.projects, 'scopes': ['read']})
        key = self.store.create_key(self.admin, {'name': 'scope', 'project_ids': self.projects, 'scopes': ['read']})
        return {'admin': self.admin, 'user': {'id': user['id'], 'credential_type': 'bootstrap'}, 'key': Auth(self.store).authenticate_bearer(key['token'])}

    def statements(self, call):
        seen, real = [], psycopg.Cursor.execute

        def execute(cursor, query, *args, **kwargs):
            seen.append(str(query))
            return real(cursor, query, *args, **kwargs)
        with patch.object(psycopg.Cursor, 'execute', execute):
            call()
        return seen

    def test_the_statements_do_not_grow_with_the_projects(self):
        for who, actor in self.actors().items():
            for name, call in self.calls.items():
                with self.subTest(actor=who, call=name):
                    few, many = (self.statements(lambda: call(actor, self.projects[:count])) for count in (2, 6))
                    self.assertGreater(len(few), 0)
                    self.assertEqual(len(many), len(few), '\n'.join(many))

    def test_only_the_projects_of_the_search_are_read(self):
        """An administrator sees every project of the server: what is prepared for the check is what was asked for, once per transaction."""
        for who, actor in self.actors().items():
            for name, call in self.calls.items():
                with self.subTest(actor=who, call=name):
                    seen = [' '.join(query.split()) for query in self.statements(lambda: call(actor, self.projects[:3]))]
                    transactions = sum('FROM memory.actors WHERE id=' in query for query in seen)
                    projects = [query for query in seen if 'FROM memory.projects' in query and 'FROM memory.memory_items' not in query]
                    grants = [query for query in seen if 'FROM memory.project_grants' in query]
                    self.assertEqual([query for query in projects if 'WHERE id=' not in query], [])
                    self.assertEqual([query for query in grants if 'project_id=' not in query], [])
                    self.assertEqual(len(projects) + len(grants), transactions, 'one statement for all the projects of each transaction')

    def test_the_vectors_are_found_over_several_projects(self):
        self.assertEqual([hit['project_id'] for hit in self.calls['search_vectors'](self.admin, self.projects)], self.projects[:1])

    def test_a_project_out_of_reach_is_refused_as_when_it_is_asked_alone(self):
        foreign, writable = self.projects[4:]
        readable = self.projects[:4]
        user = self.store.create_user(self.admin, {'username': 'u-' + uuid.uuid4().hex[:12], 'project_ids': readable, 'scopes': ['read']})
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,%s,'write')", (user['id'], writable))
        actor = {'id': user['id'], 'credential_type': 'bootstrap'}
        for name, call in self.calls.items():
            for ids, refusal in (([*readable, foreign], NotFound), ([*readable, 'does-not-exist'], NotFound), ([*readable, writable], Forbidden),
                                 ([readable[0], writable, foreign], Forbidden), ([readable[0], foreign, writable], NotFound)):  # the first one refused decides
                with self.subTest(call=name, ids=ids):
                    with self.assertRaises(refusal) as alone:
                        call(actor, [next(pid for pid in ids if pid not in readable)])
                    with self.assertRaises(refusal) as together:
                        call(actor, ids)
                    self.assertEqual((type(together.exception), together.exception.code, together.exception.message), (type(alone.exception), alone.exception.code, alone.exception.message))
            with self.subTest(call=name, ids='administrator'), self.assertRaises(NotFound):
                call(self.admin, [*readable, 'does-not-exist'])


if __name__ == '__main__':
    unittest.main()
