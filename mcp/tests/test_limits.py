"""The MCP endpoint of kairos-mcp bounds the request body like the server does (T-48): a body over the limit is a 413 before anything is parsed or called."""
import json
import unittest
from pathlib import Path

from support import BASE, HEADERS, Harness, PROJECT, UUID1
from stub_api import Reply
from test_tools_t41 import EVENT


class UpstreamLimitTests(unittest.TestCase):
    def test_each_429_survives_as_one_tool_error_even_when_auth_me_is_limited(self):
        messages = json.loads(Path(__file__).with_name('limit-messages.json').read_text(encoding='utf-8'))
        self.assertEqual(set(messages), {'rate_limited', 'quota_exceeded', 'too_many_streams'})
        with Harness({('GET', '/v1/auth/me'): (429, None)}) as harness:
            response = harness.client.post('/mcp/', headers=HEADERS, json={
                'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                'params': {'protocolVersion': '2025-03-26', 'capabilities': {},
                           'clientInfo': {'name': 'test', 'version': '1'}},
            })
            self.assertEqual(response.status_code, 200)
            self.assertIn('protocolVersion', response.json()['result'])
            for code, template in messages.items():
                with self.subTest(code=code):
                    fixed = template.format(seconds=17)
                    harness.route('POST', '/v1/events', Reply(429, {
                        'error': {'code': code, 'message': fixed, 'retry_after': 17},
                    }, headers={'Retry-After': '17'}))
                    result = harness.call('remember', {'event': EVENT})
                    self.assertIs(result.raw['isError'], True)
                    self.assertEqual(result.text, f'Error executing tool remember: {fixed}')
            self.assertEqual([(request.method, request.route) for request in harness.stub.requests],
                             [('GET', '/v1/auth/me')] + [('POST', '/v1/events')] * len(messages))


class BodyLimitTests(unittest.TestCase):
    def post(self, harness, size, headers=None):
        body = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'search', 'arguments': {'project_ids': [PROJECT], 'q': 'x' * size}}}
        return harness.client.post('/mcp/', headers=headers or HEADERS, json=body)

    def test_a_body_over_the_limit_is_a_413_with_the_servers_error_and_no_call_to_the_api(self):
        with Harness({}, max_body_bytes=2048) as harness:
            response = self.post(harness, 5000)
            self.assertEqual(response.status_code, 413)
            self.assertEqual(response.json()['error'], {'code': 'body_too_large', 'message': 'Request body exceeds limit'})
            self.assertEqual(harness.stub.requests, [])

    def test_a_body_within_the_limit_is_served(self):
        with Harness({('POST', '/v1/search'): (200, {'items': []})}, max_body_bytes=2048) as harness:
            self.assertEqual(self.post(harness, 100).status_code, 200)
            self.assertEqual(len(harness.stub.requests), 1)

    def test_a_limit_above_the_one_of_the_mcp_library_is_the_one_that_counts(self):
        from mcp.server.transport_security import DEFAULT_MAX_REQUEST_BODY_SIZE
        with Harness({}, max_body_bytes=2 * DEFAULT_MAX_REQUEST_BODY_SIZE) as harness:
            self.assertEqual(self.post(harness, DEFAULT_MAX_REQUEST_BODY_SIZE).status_code, 200)

    def test_a_chunked_body_is_counted_while_it_arrives_not_trusted_from_its_header(self):
        def chunks():
            for _ in range(10):
                yield b'x' * 1000
        with Harness({}, max_body_bytes=2048) as harness:
            response = harness.client.post('/mcp/', headers={**HEADERS, 'Content-Type': 'application/json'}, content=chunks())
            self.assertEqual(response.status_code, 413)

    def test_the_default_limit_is_the_servers_262144_bytes(self):
        from kairos_mcp.config import DEFAULT_MAX_BODY_BYTES, from_env
        self.assertEqual(DEFAULT_MAX_BODY_BYTES, 262144)
        self.assertEqual(from_env({'KAIROS_API_URL': 'http://x', 'KAIROS_PUBLIC_URL': ''}).max_body_bytes, 262144)
        self.assertEqual(from_env({'KAIROS_API_URL': 'http://x', 'KAIROS_PUBLIC_URL': '', 'KAIROS_MAX_BODY_BYTES': '1000'}).max_body_bytes, 1000)
        for bad in ('0', '-5', 'lots', '999999999999'):
            with self.subTest(value=bad), self.assertRaises(ValueError) as caught:
                from_env({'KAIROS_API_URL': 'http://x', 'KAIROS_PUBLIC_URL': '', 'KAIROS_MAX_BODY_BYTES': bad})
            self.assertIn('KAIROS_MAX_BODY_BYTES', str(caught.exception))

    def test_the_liveness_probe_is_not_affected(self):
        with Harness({}, max_body_bytes=16) as harness:
            self.assertEqual(harness.client.get('/health/live').status_code, 200)


if __name__ == '__main__':
    unittest.main()
