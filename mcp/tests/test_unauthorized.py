"""A credential that `/v1` refuses is a 401 of the MCP endpoint, as with the internal MCP, and not a successful call carrying an error (T-48, CA-12).

kairos-mcp does not know which tokens are valid: it learns it from the first answer of `/v1`. When that answer is 401 the HTTP response of the MCP request
becomes the 401 the internal MCP gives (same body), so a client re-authenticates instead of reading a tool error; any other refusal stays a tool error.
"""
import unittest

from support import BEARER, HEADERS, PROJECT, TOOLS, UUID1, Harness

UNAUTHORIZED = (401, {'error': {'code': 'unauthorized', 'message': 'Authentication required'}, 'request_id': 'r1'})
BODY = {'error': {'code': 'unauthorized', 'message': 'Authentication required'}, 'request_id': ''}


def rpc(harness, name, arguments=None, headers=None):
    return harness.client.post('/mcp/', headers=headers or HEADERS, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                                                                          'params': {'name': name, 'arguments': arguments or {}}})


class UpstreamUnauthorizedTests(unittest.TestCase):
    def test_a_401_from_the_api_is_a_401_of_the_endpoint_with_the_body_of_the_internal_mcp(self):
        with Harness({('GET', '/v1/projects'): UNAUTHORIZED}) as harness:
            response = rpc(harness, 'projects')
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), BODY)

    def test_a_refusal_that_is_not_a_401_stays_a_tool_error_with_status_200(self):
        with Harness({('GET', '/v1/projects'): (403, {'error': {'code': 'forbidden', 'message': 'Operation not permitted'}})}) as harness:
            response = rpc(harness, 'projects')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['result']['isError'])

    def test_the_decision_belongs_to_its_request_one_401_does_not_poison_the_next_call(self):
        replies = iter([UNAUTHORIZED, (200, {'projects': []})])
        with Harness({('GET', '/v1/projects'): lambda request: next(replies)}) as harness:
            self.assertEqual(rpc(harness, 'projects').status_code, 401)
            second = rpc(harness, 'projects')
        self.assertEqual(second.status_code, 200)
        self.assertFalse(second.json()['result'].get('isError'))

    def test_a_401_on_a_later_step_of_a_composition_is_the_401_of_the_endpoint(self):
        routes = {('GET', '/v1/events/' + UUID1): (200, {'status': 'accepted', 'jobs': ['j1']}), ('GET', '/v1/jobs/j1'): UNAUTHORIZED}
        with Harness(routes) as harness:
            response = rpc(harness, 'event_status', {'event_id': UUID1})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), BODY)

    def test_the_credential_the_api_refused_is_never_in_the_answer(self):
        with Harness({('GET', '/v1/projects'): UNAUTHORIZED}) as harness:
            response = rpc(harness, 'projects')
        self.assertNotIn(BEARER.split()[1], response.text)


class ChallengeTests(unittest.TestCase):
    """T-56 (CA-28, DC-07): the three 401 say where the metadata of `/mcp` are and, if a token came, that it is not valid."""
    PLAIN = 'Bearer resource_metadata="https://kairos.example.com/.well-known/oauth-protected-resource/mcp"'
    REFUSED = PLAIN + ', error="invalid_token"'
    LIST = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}

    def answers(self, **options):
        with Harness({('GET', '/v1/projects'): UNAUTHORIZED, ('GET', '/v1/auth/me'): UNAUTHORIZED}, **options) as harness:
            found = {'no credential': harness.client.post('/mcp/', json=self.LIST), 'another scheme': harness.client.post('/mcp/', headers={'Authorization': 'Basic dXNlcjpwYXNz'}, json=self.LIST),
                     'the check': harness.client.post('/mcp/', headers=HEADERS, json=self.LIST), 'a call': rpc(harness, 'projects')}
        for case, answer in found.items():
            with self.subTest(case=case):
                self.assertEqual((answer.status_code, answer.json()), (401, BODY))
        return {case: answer.headers.get('www-authenticate') for case, answer in found.items()}

    def test_every_401_names_the_metadata_of_the_mcp(self):
        self.assertEqual(self.answers(public_url='https://kairos.example.com'),
                         {'no credential': self.PLAIN, 'another scheme': self.PLAIN, 'the check': self.REFUSED, 'a call': self.REFUSED})

    def test_without_a_public_url_it_names_no_metadata(self):
        refused = 'Bearer error="invalid_token"'
        self.assertEqual(self.answers(), {'no credential': 'Bearer', 'another scheme': 'Bearer', 'the check': refused, 'a call': refused})

    def test_a_refusal_that_is_not_a_401_has_no_challenge(self):
        with Harness({('GET', '/v1/projects'): (403, {'error': {'code': 'forbidden', 'message': 'Operation not permitted'}})}, public_url='https://kairos.example.com') as harness:
            self.assertNotIn('www-authenticate', rpc(harness, 'projects').headers)


class WithoutTheSlashTests(unittest.TestCase):
    """`/mcp` is the address the metadata name and the one a client is given. A redirect to `/mcp/` would be built from `Host` with `http`: behind HTTPS the client drops its credential on the way."""
    LIST = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}
    CHALLENGE = 'Bearer resource_metadata="https://kairos.example.com/.well-known/oauth-protected-resource/mcp"'

    def ask(self, client, method, path, headers):
        return client.request(method, path, headers=headers, json=self.LIST if method == 'POST' else None, follow_redirects=False)

    def test_without_a_credential_it_is_the_401_and_not_a_redirect(self):
        with Harness(public_url='https://kairos.example.com') as harness:
            for method in ('GET', 'POST', 'DELETE'):
                with self.subTest(method=method):
                    answer = self.ask(harness.client, method, '/mcp', {})
                    self.assertEqual((answer.status_code, answer.headers.get('www-authenticate'), answer.headers.get('location')), (401, self.CHALLENGE, None))
                    self.assertEqual(answer.json(), BODY)

    def test_with_a_credential_it_answers_as_with_the_slash(self):
        with Harness({('GET', '/v1/auth/me'): (200, {}), ('GET', '/v1/projects'): (200, {'projects': []})}) as harness:
            # not GET: with a credential it opens a stream that this client would wait for
            for method in ('POST', 'DELETE'):
                with self.subTest(method=method):
                    plain, slash = (self.ask(harness.client, method, path, HEADERS) for path in ('/mcp', '/mcp/'))
                    self.assertEqual((plain.status_code, plain.text), (slash.status_code, slash.text))
            self.assertEqual(len(self.ask(harness.client, 'POST', '/mcp', HEADERS).json()['result']['tools']), len(TOOLS))
            called = harness.client.post('/mcp', headers=HEADERS, follow_redirects=False, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'projects', 'arguments': {}}})
            self.assertFalse(called.json()['result'].get('isError'))

    def test_no_other_path_is_a_redirect(self):
        with Harness() as harness:
            for path, status in (('/health/live/', 404), ('/mcpx', 404), ('/', 404)):
                with self.subTest(path=path):
                    self.assertEqual(self.ask(harness.client, 'GET', path, HEADERS).status_code, status)


class PublicUrlTests(unittest.TestCase):
    def test_without_the_variable_it_does_not_start(self):
        from unittest.mock import patch
        from kairos_mcp import app
        with patch.dict('os.environ', {'KAIROS_API_URL': 'http://x'}, clear=True), patch('uvicorn.run') as run:
            with self.assertRaisesRegex(ValueError, 'KAIROS_PUBLIC_URL is required'):
                app.main()
            run.assert_not_called()

    def test_it_is_an_origin_or_empty(self):
        from kairos_mcp.config import from_env
        for value, expected in (('', ''), (' ', ''), ('https://Kairos.example.com:443/', 'https://kairos.example.com'), ('http://127.0.0.1:5173', 'http://127.0.0.1:5173')):
            with self.subTest(value=value):
                self.assertEqual(from_env({'KAIROS_API_URL': 'http://x', 'KAIROS_PUBLIC_URL': value}).public_url, expected)
        for value in ('kairos.example.com', 'ftp://kairos.example.com', 'https://kairos.example.com/mcp', 'https://user@kairos.example.com', 'https://kairos.example.com?x', 'https://a"b.example.com',
                      'https://a.example.com\r\nX-Injected: 1', 'https://kairos.example.com:0443', 'https://', 'https://kairos.example.com//'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'KAIROS_PUBLIC_URL'):
                from_env({'KAIROS_API_URL': 'http://x', 'KAIROS_PUBLIC_URL': value})


if __name__ == '__main__':
    unittest.main()
