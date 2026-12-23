"""The portal e2e fixture (`Dockerfile.e2e` -> `e2e_portal.py`) seeds against an isolated PostgreSQL, so CI notices when it breaks."""
import os
import tempfile
import unittest
import uuid
from unittest.mock import patch

import httpx

from memory_platform.tests import e2e_fixture
from memory_platform.tests.test_store import create_core


class E2EFixtureSeedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        from psycopg.conninfo import make_conninfo
        shared, _, _ = create_core()  # only to read MEMORY_TEST_DSN (skips without an isolated PostgreSQL)
        # The fixture bootstraps the first admin, so it needs an empty database of its own, never the shared test one.
        name = 'e2e_fixture_' + uuid.uuid4().hex[:12]
        with psycopg.connect(shared.dsn, autocommit=True) as admin_connection:
            admin_connection.execute('CREATE DATABASE ' + name)
        cls.addClassCleanup(cls.drop_database, shared.dsn, name)
        web = tempfile.TemporaryDirectory()
        cls.addClassCleanup(web.cleanup)
        with patch.dict(os.environ, {'KAIROS_E2E_WEB_ROOT': web.name}):
            cls.store, _, server = e2e_fixture.start(make_conninfo(shared.dsn, dbname=name))
        cls.server = server
        cls.addClassCleanup(server.fixture_secret.close)
        for replaced in server.fixture_patches:
            cls.addClassCleanup(replaced.stop)
        cls.addClassCleanup(setattr, server, 'should_exit', True)

    def enter(self, client, username):
        """The login the browser does: start, the simulated Google, and the callback at the root of the site."""
        started = client.post('/v1/auth/google/start', json={'purpose': 'login'})
        self.assertEqual(started.status_code, 200, started.text)
        answer = client.get(self.server.fixture_google.sign_in_as(username, started.json()['authorize_url']))
        self.assertEqual((answer.status_code, answer.headers['location']), (303, '/app'))

    def test_start_seeds_the_synthetic_failed_job_with_extraction_off_by_default(self):
        with self.store.transaction() as c:
            jobs = c.execute("SELECT project_id FROM memory.jobs WHERE destination='extract' AND state='failed' AND error_code='synthetic_unavailable'").fetchall()
        self.assertEqual([row['project_id'] for row in jobs], ['project-a'])
        self.assertIs(self.store.extraction_enabled, False)  # seeded, then back to the default: the running portal does not extract

    def test_access_control_profiles_and_key_are_ready_for_chromium(self):
        for username, scopes in (('account-user', ['read']), ('project-manager', ['admin', 'read'])):
            with self.subTest(username=username), httpx.Client(base_url=e2e_fixture.BASE + '/memory-api',
                    headers={'Origin': e2e_fixture.BASE}, timeout=10) as client:
                self.enter(client, username)
                identity = client.get('/v1/auth/me').json()
                actor = identity['actor']
                self.assertNotIn('users.manage', identity['capabilities']['actions'])
                self.assertEqual(list(identity['capabilities']['delegate']), ['project-a'] if 'admin' in scopes else [])
                self.assertEqual(actor['project_ids'], ['project-a'])
                self.assertEqual(actor['scopes'], scopes)
                keys = client.get('/v1/keys').json()['items']
                self.assertEqual([(k['name'], k['project_ids'], k['scopes']) for k in keys],
                                 [('fixture-read', ['project-a'], ['read'])] if username == 'project-manager' else [])

    def test_the_portal_api_answers_a_corpus_question_with_the_synthetic_provider(self):
        # `e2e_portal.py` (A06-corpus-grounded-followup-refresh) sends a corpus question from the browser. Generated answers are off by
        # default (MEMORY_CORPUS_ANSWER=off, D-4), so the fixture opts in; the provider is the synthetic patch, never a model.
        with httpx.Client(base_url=e2e_fixture.BASE + '/memory-api', headers={'Origin': e2e_fixture.BASE}, timeout=10) as client:
            self.enter(client, 'alice')
            client.headers['X-CSRF-Token'] = client.get('/v1/auth/me').json()['csrf_token']
            built = client.post('/v1/projects/project-a/corpora', json={'name': 'fixture-answer', 'query': 'fencing'})
            self.assertEqual(built.status_code, 200, built.text)
            primed = client.post('/v1/projects/project-a/corpora/fixture-answer/prime', json={})
            self.assertEqual(primed.status_code, 200, primed.text)
            answer = client.post('/v1/projects/project-a/corpora/fixture-answer/answers', json={
                'question': 'fencing', 'request_id': 'fixture-request-1',
                'expected_session_id': primed.json()['session_id'], 'expected_generation': primed.json()['version']})
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(answer.json()['status'], 'completed')
        self.assertEqual(answer.json()['result']['answer'], 'Asterion uses the cited safeguard.')

    @staticmethod
    def drop_database(dsn, name):
        import psycopg
        with psycopg.connect(dsn, autocommit=True) as connection:
            connection.execute('DROP DATABASE IF EXISTS ' + name + ' WITH (FORCE)')


if __name__ == '__main__':
    unittest.main()
