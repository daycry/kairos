"""T-92: a refused tool says why with a stable code, `_meta["kairos/code"]`, the same in the internal MCP and through kairos-mcp. Without a database: the store is a double."""
import unittest
from unittest.mock import AsyncMock, Mock

from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.errors import CaptureDisabled, Conflict, Forbidden, MemoryError, NotFound, StoreBusy, Unauthorized
from memory_platform.mcp import CODE_KEY
from memory_platform.tests.chain_harness import ChainMode, chain_variant

GOOD = {'project_ids': ['a'], 'q': 'fixture'}


class RefusalCodeTests(ChainMode, unittest.TestCase):
    def call(self, name, arguments, failure=None):
        auth = Mock()
        auth.authenticate_bearer.return_value = {'id': 'test', 'credential_type': 'bearer'}
        auth.authenticate_session.side_effect = Unauthorized()
        search = AsyncMock(side_effect=failure) if failure else AsyncMock(return_value={'items': [], 'backends': {}, 'partial': False})
        with self.open(create_app(Settings('unused'), store=Mock(), auth=auth, retrieval=Mock(search=search))) as client:
            answer = client.post('/mcp/', headers={'Authorization': 'Bearer fixture', 'Accept': 'application/json, text/event-stream'},
                                 json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': arguments}})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()['result']

    def test_each_refusal_carries_the_code_of_the_api_and_keeps_its_text(self):
        for failure, code, text in ((Forbidden(), 'forbidden', 'Operation not permitted'), (NotFound(), 'not_found', 'Resource not found'), (Conflict(), 'conflict', 'Conflicting event or version'),
                                    (CaptureDisabled(), 'capture_disabled', 'Capture is disabled for this project [code=capture_disabled]'), (MemoryError('too_big', 'Too big', 422), 'too_big', 'Too big'),
                                    (StoreBusy(), 'store_busy', 'The store is busy; retry shortly'), (RuntimeError('secret'), 'service_unavailable', 'Memory service temporarily unavailable')):
            with self.subTest(code=code):
                result = self.call('search', GOOD, failure)
                self.assertIs(result['isError'], True)
                self.assertEqual(result['content'], [{'type': 'text', 'text': 'Error executing tool search: ' + text}])
                self.assertEqual(result.get('_meta'), {CODE_KEY: code})

    def test_wrong_arguments_and_a_tool_that_does_not_exist(self):
        for name, arguments, code in (('search', {'q': 'without projects'}, 'invalid_request'), ('list_corpora', {'project': 'a', 'project_id': 'b'}, 'invalid_request'), ('nothing_like_it', {}, 'unknown_tool')):
            with self.subTest(name=name):
                result = self.call(name, arguments)
                self.assertIs(result['isError'], True)
                self.assertEqual(result.get('_meta'), {CODE_KEY: code})

    def test_an_answer_that_works_has_no_code(self):
        self.assertNotIn('_meta', self.call('search', GOOD))


RefusalCodeChainTests = chain_variant(RefusalCodeTests)


if __name__ == '__main__':
    unittest.main()
