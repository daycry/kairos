"""CA-80: HTTP and both MCP transports, without a database."""
import json
import unittest
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from memory_platform.tests.test_api import fake_app
from memory_platform.tests.chain_harness import open_client


class ObservationStateTests(unittest.TestCase):
    def setUp(self):
        self.app, self.store, auth, _ = fake_app()
        auth.authenticate_bearer.side_effect = None
        auth.authenticate_bearer.return_value = {'id': 'test', 'credential_type': 'bearer'}
        self.store.capabilities.return_value = {}
        self.headers = {'Authorization': 'Bearer fixture', 'Accept': 'application/json, text/event-stream'}
        self.connection = MagicMock()
        self.store.transaction.return_value = self.connection
        self.connection.__enter__.return_value = self.connection
        self.connection.execute.return_value.fetchall.return_value = []

    def test_feature(self):
        with TestClient(self.app) as client:
            identity = client.get('/v1/auth/me', headers=self.headers).json()
            self.assertNotIn('features', identity)
            self.assertTrue(identity['capabilities']['features']['observation_state'])

    def test_detail_budget_keeps_only_the_text(self):
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from memory_platform.agent_tools import DETAIL_BYTES
        from memory_platform.mcp import structured_objects
        text = '{"x":"' + 'é' * ((DETAIL_BYTES - 8) // 2) + '"}'
        self.assertEqual(len(text.encode()), DETAIL_BYTES)
        manager = MagicMock()
        manager.call_tool = AsyncMock(return_value=([], {'result': text}))
        structured_objects(SimpleNamespace(_tool_manager=manager))
        _, data = asyncio.run(manager.call_tool('get_observations', {}))
        self.assertIs(data.get('structured_omitted'), True)
        self.assertEqual(data['result'], text)
        self.assertNotIn('x', data)

    def test_unknown_in_one_query(self):
        with TestClient(self.app) as client:
            path = '/v1/projects/example/observations/get'
            response = client.post(path, headers=self.headers, json={'ids': ['b', 'a', 'b'], 'include_state': True})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['states'], [{'id': i, 'state': 'unknown'} for i in 'bab'])
            self.connection.execute.assert_called_once()

    def test_extracted_state_uses_generation_key(self):
        child = dict(id='child', version=2, parent_item_id='parent', parent_version=7,
                     deleted=False, superseded_by=None, validation_status='unverified',
                     payload={}, canonical_hash='hash', event_type='learning', session_id='s',
                     occurred_at='2026-11-01T10:00:00Z', event_at=None, updated_at=None)
        generated = '2026-12-01T10:00:00Z'
        self.connection.execute.return_value.fetchall.side_effect = [
            [child], [dict(id='child', updated_at=generated)]]
        with TestClient(self.app) as client:
            response = client.post('/v1/projects/example/observations/get', headers=self.headers,
                                   json={'ids': ['child'], 'include_state': True}).json()
        self.assertEqual(self.connection.execute.call_count, 2)
        first, second = self.connection.execute.call_args_list
        self.assertNotIn('receipt', first.args[0])
        self.assertIn(['7611f2a5-5dc0-57d0-96f1-c2d25d5d8720'], second.args[1])
        self.assertIn('g.id=child.generation_id', second.args[0])
        self.assertEqual(response['states'][0]['updated_at'], generated)

    def test_known_states_keep_nonlive_content_out(self):
        rows = [dict(id=i, version=2, deleted=i == 'gone', superseded_by='new' if i == 'old' else None,
                     validation_status='validated' if i == 'new' else None, updated_at='2026-12-01T10:00:00Z',
                     payload={'content': i}, canonical_hash='hash', event_type='note', session_id='s',
                     occurred_at='2026-11-01T10:00:00Z') for i in ('new', 'gone', 'old')]
        self.connection.execute.return_value.fetchall.return_value = rows
        with TestClient(self.app) as client:
            response = client.post('/v1/projects/example/observations/get', headers=self.headers,
                                   json={'ids': ['old', 'gone', 'new', 'old'], 'include_state': True}).json()
        self.assertEqual([x['content'] for x in response['items']], ['new'])
        self.assertEqual([x['state'] for x in response['states']], ['superseded', 'deleted', 'live', 'superseded'])
        self.assertEqual(response['states'][0]['superseded_by'], 'new')
        self.assertEqual(response['states'][2]['validation_status'], 'validated')
        self.assertEqual(response['states'][0]['validation_status'], 'observed')
        for state in response['states']:
            self.assertEqual(set(state), {'id', 'state', 'version', 'validation_status', 'superseded_by', 'deleted', 'updated_at'})

    def test_large_observation_internal(self):
        self.check_large_observation('internal')

    def test_large_observation_chain(self):
        self.check_large_observation('chain')

    def check_large_observation(self, mode):
        from memory_platform.agent_tools import DETAIL_BYTES
        value = 'é' * (DETAIL_BYTES // 3)
        row = dict(id='a', version=1, deleted=False, superseded_by=None, validation_status=None,
                   updated_at='2026-12-01T10:00:00Z', payload={'content': value}, canonical_hash='hash',
                   event_type='note', session_id='s', occurred_at='2026-11-01T10:00:00Z')
        self.connection.execute.return_value.fetchall.return_value = [row]
        with open_client(self.app, mode) as client:
            result = client.post('/mcp/', headers=self.headers, json={
                'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                'params': {'name': 'get_observations', 'arguments': {'projectId': 'example', 'ids': ['a']}}}).json()['result']
            text = result['content'][0]['text']
            self.assertEqual(set(result['structuredContent']), {'result', 'structured_omitted'})
            self.assertIs(result['structuredContent']['structured_omitted'], True)
            self.assertEqual(result['structuredContent']['result'], text)
            self.assertEqual(json.loads(text)['items'][0]['content'], value)

    def test_internal_tool(self):
        self.check_tool('internal')

    def test_public_tool(self):
        self.check_tool('chain')

    def check_tool(self, mode):
        with open_client(self.app, mode) as client:
            def rpc(method, **params):
                return client.post('/mcp/', headers=self.headers, json={
                    'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).json()['result']
            tool = next(t for t in rpc('tools/list')['tools'] if t['name'] == 'get_observations')
            for flag in ({}, {'include_state': True}):
                result = rpc('tools/call', name=tool['name'], arguments={'projectId': 'example', 'ids': ['a'], **flag})
                self.assertFalse(result.get('isError'), result)
                data = result['structuredContent']
                self.assertEqual(data['items'], [])
                self.assertEqual(json.loads(data['result']), {k: v for k, v in data.items() if k != 'result'})
                if flag:
                    self.assertEqual(data['states'], [{'id': 'a', 'state': 'unknown'}])
                else:
                    self.assertNotIn('states', data)
            self.assertFalse(tool['inputSchema']['properties']['include_state']['default'])
            for field in ('items', 'states'):
                self.assertEqual(tool['outputSchema']['properties'][field]['type'], 'array')
