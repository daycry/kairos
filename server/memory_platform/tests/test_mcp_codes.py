"""T-92: a refused tool says why with a stable code, `_meta["kairos/code"]`, the same in the internal MCP and through kairos-mcp. Without a database: the store is a double."""
import json
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, Mock

from psycopg import DataError

from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.errors import CaptureDisabled, Conflict, Forbidden, MemoryError, NotFound, StoreBusy, Unauthorized
from memory_platform.mcp import CODE_KEY
from memory_platform.tests.chain_harness import ChainMode, chain_variant

REFUSALS = json.loads((Path(__file__).resolve().parents[3]/'docs/contracts/fixtures/mcp-refusals.json').read_text(encoding='utf-8'))['cases']
EVENT = {'event_id': '11111111-1111-4111-8111-111111111111', 'item_id': '22222222-2222-4222-8222-222222222222', 'project_id': 'a', 'session_id': 's', 'agent_id': 'fixture', 'version': 1,
         'event_type': 'note', 'occurred_at': '2026-12-24T10:00:00+00:00', 'payload': {'title': 'T', 'content': 'C'}}
GOOD = {'project_ids': ['a'], 'q': 'fixture'}
LIST = {'project': 'a', 'list': 'L', 'request_id': 'r'}
CORPUS = {'project': 'a', 'name': 'c'}
WRONG = (  # what kairos-mcp learns from the API and the internal MCP from the store: one code for both
    ('observation_generation_status', {'jobId': 'a\x00b'}), ('work_state_write', {**LIST, 'fields': {}}), ('team_work_write', {**LIST, 'fields': {}}), ('team_search', {'project': 'a', 'query': 'x' * 3000}),
    ('query_corpus', {**CORPUS, 'question': ''}), ('build_corpus', {**CORPUS, 'description': 'x' * 3000}), ('get_observations', {'projectId': 'a', 'ids': ['']}),
    ('get_observations', {'projectId': 'a', 'ids': ['x' * 300]}), ('get_tool_uses', {'project': 'a', 'cursor': 'x' * 2000}),
    # refused by the store through either
    ('work_state_write', {**LIST, 'fields': {'a': [1]}}), ('work_state_write', {**LIST, 'fields': {'status': 'nope'}}), ('work_state_write', {**LIST, 'list': '  ', 'fields': {'a': 1}}),
    ('team_work_write', {**LIST, 'fields': {'a': 'x' * 9000}}), ('team_work_write', {**LIST, 'fields': {'password': 'hunter2-Fixture'}}), ('build_corpus', {**CORPUS, 'dateStart': 'yesterday'}))


class RefusalCodeTests(ChainMode, unittest.TestCase):
    def serve(self, failure=None):
        auth = Mock()
        auth.authenticate_bearer.return_value = {'id': 'test', 'credential_type': 'bearer'}
        auth.authenticate_session.side_effect = Unauthorized()
        store = Mock()
        store.get_job.side_effect = DataError('PostgreSQL text fields cannot contain NUL (0x00) bytes')  # what the driver says
        store.ingest_event.side_effect = failure
        search = AsyncMock(side_effect=failure) if failure else AsyncMock(return_value={'items': [], 'backends': {}, 'partial': False})
        return self.open(create_app(Settings('unused'), store=store, auth=auth, retrieval=Mock(search=search)))

    def ask(self, client, name, arguments):
        answer = client.post('/mcp/', headers={'Authorization': 'Bearer fixture', 'Accept': 'application/json, text/event-stream'},
                             json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': name, 'arguments': arguments}})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()['result']

    def call(self, name, arguments, failure=None):
        with self.serve(failure) as client:
            return self.ask(client, name, arguments)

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

    def test_arguments_that_do_not_fit_have_one_code_wherever_they_are_refused(self):
        with self.serve() as client:
            for name, arguments in WRONG:
                with self.subTest(name=name, arguments=str(arguments)[:60]):
                    result = self.ask(client, name, arguments)
                    self.assertIs(result['isError'], True)
                    self.assertEqual(result.get('_meta'), {CODE_KEY: 'invalid_request'})
                    self.assertNotIn('temporarily unavailable', result['content'][0]['text'])

    def test_the_examples_of_the_contract_are_what_both_answer(self):
        self.assertEqual([(case['code'], case['coded']) for case in REFUSALS], [('forbidden', True), ('forbidden', False), ('capture_disabled', True), ('capture_disabled', False)])
        for case in REFUSALS:
            with self.subTest(code=case['code'], coded=case['coded']):
                answer = self.call('remember', {'event': EVENT}, {'forbidden': Forbidden, 'capture_disabled': CaptureDisabled}[case['code']]())
                if not case['coded']:
                    del answer['_meta']  # a server up to 0.7.0
                self.assertEqual(answer, case['result'])

    def test_an_answer_that_works_has_no_code(self):
        self.assertNotIn('_meta', self.call('search', GOOD))


RefusalCodeChainTests = chain_variant(RefusalCodeTests)


if __name__ == '__main__':
    unittest.main()
