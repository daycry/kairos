"""T-50: a NUL in a parameter of a path is the 422 of a wrong request in every route, as one in the query or in the body: PostgreSQL holds none.

One place answers it (`refused_text` of `create_app`), after the credential. The walk takes the routes from the application, so a new one is covered, or asks here for the query or the body it needs.
"""
import re
import unittest
from unittest.mock import patch
import uuid

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from psycopg.errors import DataError, InvalidTextRepresentation

from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_access_users import UsersFixture

OTHER = '00000000-0000-4000-8000-000000000000'  # an id with a good form that nothing has
WORK = {'list': 'l', 'fields': {'state': 'x'}, 'request_id': 'r'}
# What each route needs to be a good request but for its path.
BODIES = {
    'memory_transfer_project': {'actor_id': OTHER}, 'memory_set_member': {'level': 'read'}, 'memory_put_policy': {'capture_mode': 'off', 'temporal_projection': False},
    'kairos_work_state_write': WORK, 'kairos_team_work_write': WORK, 'kairos_get_observations': {'ids': [OTHER]}, 'kairos_build_corpus': {'name': 'c'}, 'kairos_prime_corpus': {},
    'kairos_query_corpus': {'question': 'q'}, 'kairos_rebuild_corpus': {'expected_version': 1},
    'kairos_corpus_answer': {'question': 'q', 'request_id': 'r', 'expected_session_id': 's', 'expected_generation': 1}, 'memory_rotate_key': {}, 'memory_update_user': {'disabled': True},
    'memory_replace_grants': {'grants': []},
    'memory_publish_document': {'document_id': OTHER, 'version': 1, 'title': 't', 'content': 'c', 'source': {'uri': 'fixture://t'}, 'validation': {'status': 'validated', 'evidence': [], 'validated_by': 't'}},
}
QUERIES = {'kairos_observation_search': {'query': 'q'}, 'kairos_corpus': {'name': 'c'}, 'memory_delete_document': {'version': 1}, 'kairos_session_summary': {'project_id': 'p1'}, 'kairos_note_versions': {'project_id': 'p1'}}

NOT_STORED = 'well_known_unknown'  # the operation_id of the 404 of any other `/.well-known` path: public, and it never reaches the store, so a NUL there is one more unknown path


class PathTextTests(UsersFixture):
    def test_a_nul_in_any_parameter_of_a_path(self):
        root, headers = self.root()
        walked = 0
        for route in self.app.routes:
            names = re.findall(r'\{(\w+)', route.path) if isinstance(route, APIRoute) and route.operation_id != NOT_STORED else []
            for spoiled in names:
                url = route.path
                for name in names:
                    url = re.sub(r'\{%s(:path)?\}' % name, 'a%00b' if name == spoiled else 'p1' if name == 'project_id' else OTHER, url)
                [method] = route.methods
                with self.subTest(route=(method, route.path), parameter=spoiled):
                    good = root.request(method, url.replace('a%00b', OTHER), params=QUERIES.get(route.operation_id), json=BODIES.get(route.operation_id), headers=headers)
                    self.assertNotEqual(good.status_code, 422, 'the walk needs the query or the body of this route: ' + good.text)
                    answer = root.request(method, url, params=QUERIES.get(route.operation_id), json=BODIES.get(route.operation_id), headers=headers)
                    self.assertEqual(answer.status_code, 422, answer.text)
                    self.assertRegex(answer.json()['error']['code'], '^invalid_(request|id|agent_input)$', 'the last two: the store refused the form of the id before')
                    self.assertNotIn(self.client().request(method, url, params=QUERIES.get(route.operation_id), json=BODIES.get(route.operation_id), headers={'Origin': headers['Origin']}).status_code, (200, 422, 503), 'the credential goes first')
                walked += 1
        self.assertGreaterEqual(walked, 45)

    def test_a_nul_in_an_unknown_well_known_path_is_a_404(self):
        self.assertIn(NOT_STORED, [route.operation_id for route in self.app.routes if isinstance(route, APIRoute)], 'the exception of the walk names a route that exists')
        root, headers = self.root()
        for path in ('/.well-known/a%00b', '/.well-known/oauth-protected-resource%00', '/.well-known%00'):
            for who, client, sent in (('nobody', self.client(), {}), ('a session', root, headers), ('a key', self.client(), {'Authorization': 'Bearer ' + self.key_of()})):
                with self.subTest(path=path, who=who):
                    answer = client.get(path, headers=sent)
                    self.assertEqual((answer.status_code, answer.json()['error']['code']), (404, 'not_found'), answer.text)


class DataErrorTests(UsersFixture):
    """What `refused_text` takes as a NUL of the request, with the real errors of PostgreSQL and of the driver, and what it leaves as a failure of the service."""

    def setUp(self):
        super().setUp()
        self.store.create_user(self.admin, {'username': 'eva', 'project_ids': ['p1'], 'scopes': ['read', 'write', 'admin']})
        key = self.store.create_key(sign_in(self.auth, 'eva', '198.51.100.200')['actor'], {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read', 'write']})
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'summary', 'temporal_projection': False})
        self.app.state.limits.quota.per_day = 100
        self.key, self.headers = key['id'], {'Authorization': 'Bearer ' + key['token']}

    def write(self, client, **changes):
        event = {'event_id': str(uuid.uuid4()), 'project_id': 'p1', 'session_id': 's', 'agent_id': 'test', 'event_type': 'note', 'occurred_at': '2026-12-11T00:00:00Z',
                 'item_id': str(uuid.uuid4()), 'version': 1, 'payload': {'title': 'x', 'content': 'x'}, **changes}
        return client.post('/v1/events', headers=self.headers, json=event)

    def test_a_write_refused_for_a_nul_stores_nothing_and_gives_its_write_back(self):
        client, seen, real = self.client(), [], self.store.ingest_event

        def ingest(*args, **kwargs):
            try:
                return real(*args, **kwargs)
            except DataError as exc:
                seen.append(exc.sqlstate)
                raise
        with patch.object(self.store, 'ingest_event', ingest):
            for changes in ({'payload': {'title': 'x', 'content': 'x', 'tags': ['a\x00b']}}, {'session_id': 'a\x00b'}):
                with self.subTest(changes=changes):
                    answer = self.write(client, **changes)
                    self.assertEqual((answer.status_code, answer.json()['error']['code']), (422, 'invalid_request'), answer.text)
                    self.assertEqual(self.app.state.limits.quota.used(self.key), 0)
            self.assertEqual(set(seen), {'22P05', None}, 'one refused by PostgreSQL (escaped in a jsonb) and one by the driver')
            self.assertEqual(self.count('SELECT count(*) FROM memory.events'), 0)
            self.assertLess(self.write(client).status_code, 300)
        self.assertEqual(self.app.state.limits.quota.used(self.key), 1, 'a good write keeps its unit')

    def test_any_other_data_error_is_a_failure_of_the_service(self):
        client = TestClient(self.app, raise_server_exceptions=False)
        for failure in (InvalidTextRepresentation('invalid input syntax'), DataError('cannot adapt')):
            with self.subTest(failure=repr(failure)), patch.object(self.store, 'ingest_event', side_effect=failure):
                answer = self.write(client)
                self.assertEqual((answer.status_code, answer.json()['error']['code']), (503, 'service_unavailable'), answer.text)
        self.assertEqual(self.app.state.limits.quota.used(self.key), 2, 'its write is not given back')


if __name__ == '__main__':
    unittest.main()
