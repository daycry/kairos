"""What a refused call says and when it asks about the credential (identity-oauth, pending items M2 and M6 of the laboratory of phase 17).

A 403 names the permission that the credential does not have and what to do about it. A call that never reaches `/v1` asks whether the credential is still good, or the program would not
find out that its access ended. Neither adds a request to a call that works.
"""
import json
from pathlib import Path
import socket
import threading
import time
import unittest

from kairos_mcp.contract import PERMISSIONS
from support import BEARER, HEADERS, PROJECT, TOOLS, UUID1, Harness

ME = ('GET', '/v1/auth/me')
UNAUTHORIZED = (401, {'error': {'code': 'unauthorized', 'message': 'Authentication required'}, 'request_id': 'r1'})
FORBIDDEN = (403, {'error': {'code': 'forbidden', 'message': 'Operation not permitted'}, 'request_id': 'r'})
SEARCH, ADD = ('POST', '/v1/search'), ('POST', '/v1/observations')
GOOD_SEARCH = {'project_ids': [PROJECT], 'q': 'x'}
EVENT = {'event_id': UUID1, 'item_id': UUID1, 'version': 1, 'project_id': PROJECT, 'session_id': 's', 'agent_id': 'a', 'event_type': 'learning', 'occurred_at': '2026-01-01T00:00:00Z', 'payload': {'title': 't', 'content': 'c'}}


def identity(*scopes, kind='oauth'):
    return 200, {'actor': {'id': 'a', 'username': 'leo', 'scopes': list(scopes), 'project_ids': [PROJECT, 'canary-project']}, 'csrf_token': '',
                 'key': {'id': 'k', 'name': 'canary-name', 'prefix': 'mpo_x', 'kind': kind, 'client_name': 'Agent', 'project_ids': [PROJECT, 'canary-project'], 'scopes': list(scopes)}}


GOOD = {'name': 'projects', 'arguments': {}}


class MissingPermissionTests(unittest.TestCase):
    def said(self, me, tool='observation_add', arguments=None, route=ADD):
        with Harness({route: FORBIDDEN, ME: me}) as harness:
            result = harness.call(tool, arguments or {'event': EVENT})
            self.assertTrue(result.error)
            self.assertNotIn('canary', result.text, 'nothing of the projects or of the key')
            self.assertEqual([(request.method, request.route) for request in harness.stub.requests], [route, ME])
            self.assertEqual({request.headers['authorization'] for request in harness.stub.requests}, {BEARER})
        prefix = 'Error executing tool %s: Operation not permitted' % tool
        self.assertTrue(result.text.startswith(prefix), result.text)
        return result.text[len(prefix):]

    def test_an_application_that_only_reads_is_told_what_it_lacks_and_to_connect_again(self):
        self.assertEqual(self.said(identity('read')), ': this application does not have the "write" permission. Connect it to Kairos again and choose an access level that includes writing')

    def test_one_that_only_writes_cannot_read(self):
        self.assertEqual(self.said(identity('write', 'publish', 'validate'), 'search', GOOD_SEARCH, SEARCH),
                         ': this application does not have the "read" permission. Connect it to Kairos again and choose an access level that includes reading')

    def test_a_key_is_told_what_it_lacks(self):
        for kind in ('ci', 'legacy', 'service', None):
            with self.subTest(kind=kind):
                self.assertEqual(self.said(identity('read', kind=kind)), ': this key does not have the "write" permission. Use one that has it')

    def test_several_permissions(self):
        document = {'project_id': PROJECT, 'document': {'document_id': UUID1, 'version': 1, 'title': 't', 'content': 'c', 'source': {'uri': 'fixture://x'}, 'validation': {'status': 'validated', 'evidence': [], 'validated_by': 'x'}}}
        self.assertEqual(self.said(identity('read'), 'publish_document', document, ('POST', '/v1/projects/%s/documents' % PROJECT)),
                         ': this application does not have the "publish" and "validate" permissions. Connect it to Kairos again and choose an access level that includes writing')
        self.assertEqual(self.said(identity('read', kind='ci'), 'publish_document', document, ('POST', '/v1/projects/%s/documents' % PROJECT)),
                         ': this key does not have the "publish" and "validate" permissions. Use one that has them')

    def test_one_that_is_only_needed_sometimes_is_named_when_nothing_else_is_missing(self):
        self.assertEqual(self.said(identity('read', 'write', kind='legacy')), ': this key does not have the "validate" permission, which this call may need. Use one that has it')

    def test_when_the_credential_has_them_the_answer_is_the_one_of_the_server(self):
        # the user lost the permission in that project, or the refusal is about something else: this does not guess
        for me in (identity('read', 'write', 'publish', 'validate'), identity('admin'), (200, {}), (200, {'key': None}), (200, {'key': {'scopes': None}}), (200, []), (503, None), (404, None)):
            with self.subTest(me=me):
                self.assertEqual(self.said(me), '')

    def test_a_credential_that_ended_meanwhile_is_a_401(self):
        with Harness({ADD: FORBIDDEN, ME: UNAUTHORIZED}) as harness:
            answer = harness.client.post('/mcp/', headers=HEADERS, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'observation_add', 'arguments': {'event': EVENT}}})
        self.assertEqual(answer.status_code, 401)

    def test_another_refusal_asks_nothing(self):
        for reply in ((404, {'error': {'code': 'not_found', 'message': 'Resource not found'}}), (403, {'error': {'code': 'capture_disabled', 'message': 'Capture is off'}}), (409, {'error': {'code': 'conflict', 'message': 'x'}})):
            with self.subTest(reply=reply), Harness({ADD: reply, ME: identity('read')}) as harness:
                result = harness.call('observation_add', {'event': EVENT})
                self.assertNotIn('permission', result.text)
                self.assertEqual(len(harness.stub.requests), 1)

    def test_every_tool_has_its_permissions(self):
        self.assertEqual(set(PERMISSIONS), set(TOOLS))


class SilentApi:
    """A `/v1` that accepts the connection, says `first` to the first request (nothing without it) and never answers again."""

    def __init__(self, first=b''):
        self.first, self.heard, self.open = first, [], []
        self.listener = socket.create_server(('127.0.0.1', 0))
        self.url = 'http://127.0.0.1:%d' % self.listener.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                connection, _ = self.listener.accept()
                self.open.append(connection)
                self.heard.append(connection.recv(65536).split(b' HTTP')[0].decode())
                if len(self.heard) == 1 and self.first:
                    connection.sendall(self.first)
            except OSError:
                return

    def close(self):
        for each in (self.listener, *self.open):
            each.close()


class SilentApiTests(unittest.TestCase):
    """The question about the credential has a short time of its own: without an answer, the program gets the one it would have had without asking."""

    def ask(self, api, params):
        self.addCleanup(api.close)
        with Harness(api_url=api.url, timeout=20.0) as harness:
            started = time.monotonic()
            answer = harness.client.post('/mcp/', headers=HEADERS, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': params})
            self.assertLess(time.monotonic() - started, 8, 'and not the 20 s of a request')
        self.assertEqual(answer.status_code, 200)
        return answer.json()

    def test_a_wrong_call_does_not_wait_for_it(self):
        for tool, arguments, said in (('search', {'project_ids': [PROJECT], 'q': 7}, 'Input validation error'), ('nothing_like_it', {}, 'Unknown tool'), ('event_status', {'event_id': 'x'}, 'Error executing tool')):
            with self.subTest(tool=tool):
                api = SilentApi()
                self.assertIn(said, self.ask(api, {'name': tool, 'arguments': arguments})['result']['content'][0]['text'])
                self.assertEqual(api.heard, ['GET /v1/auth/me'])

    def test_nor_does_a_call_without_its_shape(self):
        self.assertEqual(self.ask(SilentApi(), {'name': 7})['error']['code'], -32602)

    def test_nor_does_a_refusal(self):
        body = b'{"error":{"code":"forbidden","message":"Operation not permitted"}}'
        api = SilentApi(b'HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\nConnection: close\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
        said = self.ask(api, {'name': 'observation_add', 'arguments': {'event': EVENT}})['result']
        self.assertEqual((said['isError'], said['content'][0]['text']), (True, 'Error executing tool observation_add: Operation not permitted'))
        self.assertEqual(api.heard, ['POST /v1/observations', 'GET /v1/auth/me'])


class CredentialOfAWrongCallTests(unittest.TestCase):
    WRONG = {'a missing argument': ('search', {'project_ids': [PROJECT]}), 'a wrong type': ('search', {'project_ids': [PROJECT], 'q': 7}), 'an unknown tool': ('nothing_like_it', {}),
             'a wrong UUID': ('event_status', {'event_id': 'x'}), 'a large input': ('details', {'refs': [7] * 5000})}

    def test_nor_is_one_without_its_envelope(self):
        good = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': GOOD}
        for change in ({'jsonrpc': '1.0'}, {'id': None}, {'id': {}}):
            with self.subTest(change=change), Harness({ME: UNAUTHORIZED}) as harness:
                self.assertEqual(harness.client.post('/mcp/', headers=HEADERS, json={**good, **change}).status_code, 401)

    def ask(self, harness, params):
        return harness.client.post('/mcp/', headers=HEADERS, json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': params})

    def test_with_a_credential_that_ended_it_is_the_401(self):
        for why, (name, arguments) in self.WRONG.items():
            with self.subTest(why=why), Harness({ME: UNAUTHORIZED}, public_url='https://kairos.example.com') as harness:
                answer = self.ask(harness, {'name': name, 'arguments': arguments})
                self.assertEqual((answer.status_code, answer.json()['error']['code']), (401, 'unauthorized'))
                self.assertIn('error="invalid_token"', answer.headers['www-authenticate'])

    def test_with_a_good_one_it_is_the_error_of_before(self):
        for me in (identity('read'), (503, None)):  # an API that cannot answer refuses nobody
            for why, (name, arguments) in self.WRONG.items():
                with self.subTest(why=why, me=me[0]), Harness({ME: me}) as harness:
                    answer = self.ask(harness, {'name': name, 'arguments': arguments})
                    self.assertEqual((answer.status_code, answer.json()['result']['isError']), (200, True))
                    self.assertEqual([request.route for request in harness.stub.requests], [ME[1]], 'one question, and none to the tool')

    def test_a_call_without_its_shape_is_checked_too(self):
        for params in (None, [], 'x', {}, {'name': 7}, {'name': 'search', 'arguments': []}, {'name': 'search', 'arguments': 'x'},
                       {**GOOD, '_meta': 7}, {**GOOD, '_meta': {'progressToken': {}}}, {**GOOD, 'task': 7}, {**GOOD, 'task': {'ttl': 'x'}}):
            with self.subTest(params=params), Harness({ME: UNAUTHORIZED}) as harness:
                self.assertEqual(self.ask(harness, params).status_code, 401)

    def test_a_call_that_works_makes_only_its_request(self):
        with Harness({('GET', '/v1/projects'): (200, {'projects': []}), ME: identity('read')}) as harness:
            for params in ({'name': 'projects', 'arguments': {}}, {'name': 'projects'}, {'name': 'projects', 'arguments': None},
                           {'name': 'projects', '_meta': {'progressToken': 'p', 'x': None}}, {'name': 'projects', '_meta': None, 'task': None, 'other': 1}):
                self.assertFalse(self.ask(harness, params).json()['result'].get('isError'))
            self.assertEqual([request.route for request in harness.stub.requests], ['/v1/projects'] * 5)


if __name__ == '__main__':
    unittest.main()
