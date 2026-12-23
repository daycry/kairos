"""T-50: a NUL in a parameter of a path is the 422 of a wrong request in every route, as one in the query or in the body: PostgreSQL holds none.

One place answers it (`refused_text` of `create_app`), after the credential. The walk takes the routes from the application, so a new one is covered, or asks here for the query or the body it needs.
"""
import re
import unittest

from fastapi.routing import APIRoute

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


class PathTextTests(UsersFixture):
    def test_a_nul_in_any_parameter_of_a_path(self):
        root, headers = self.root()
        walked = 0
        for route in self.app.routes:
            names = re.findall(r'\{(\w+)', route.path) if isinstance(route, APIRoute) else []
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


if __name__ == '__main__':
    unittest.main()
