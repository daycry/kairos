"""CA-80: HTTP and both MCP transports, without a database."""
import json
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from memory_platform.agent_store import _resolve_state_dates
from memory_platform.tests.test_api import fake_app
from memory_platform.tests.chain_harness import open_client


class ObservationStateTests(unittest.TestCase):
    def setUp(self):
        self.app, self.store, auth, _ = fake_app()
        self.auth = auth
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
                     deleted=False, superseded_by=None, archived_at=None, validation_status='unverified',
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

    def test_a_link_that_moved_keeps_the_event_of_the_version_that_was_read(self):
        # A validation of the parent moved the link to version 9 (T-90); the event of the extraction still has the name of version 7.
        self.connection.execute.return_value.fetchall.return_value = [dict(id='child', updated_at='2026-12-01T10:00:00Z')]
        row = dict(id='child', parent_item_id='parent', parent_version=9, extracted_from=7, deleted=False, event_type='learning', event_at=None, updated_at=None)
        _resolve_state_dates(self.connection, 'example', [row])
        parameters = self.connection.execute.call_args.args[1]
        self.assertIn(['7611f2a5-5dc0-57d0-96f1-c2d25d5d8720'], parameters)
        self.assertIn([9], parameters)

    def test_known_states_keep_nonlive_content_out(self):
        rows = [dict(id=i, version=2, deleted=i == 'gone', superseded_by='new' if i == 'old' else None, archived_at=None,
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

    def test_rest_without_content(self):
        self.connection.execute.return_value.fetchall.return_value = [self.live_row('a', 'body')]
        with TestClient(self.app) as client:
            def get(**flags):
                return client.post('/v1/projects/example/observations/get', headers=self.headers,
                                   json={'ids': ['a'], **flags}).json()
            full = get(include_state=True)
            self.assertEqual(full['items'][0]['content'], 'body')
            self.assertEqual(get(include_state=True, include_content=False), {**full, 'items': []})
            self.assertEqual(get(include_content=False), {'project': 'example', 'mode': 'lexical', 'items': []})

    @staticmethod
    def live_row(key, value):
        return dict(id=key, version=1, deleted=False, superseded_by=None, archived_at=None, validation_status=None,
                    updated_at='2026-12-01T10:00:00Z', payload={'content': value}, canonical_hash='hash',
                    event_type='note', session_id='s', occurred_at='2026-11-01T10:00:00Z')

    def fetch_states(self, mode, ids, **flags):
        from memory_platform.app import create_app
        from memory_platform.config import Settings
        # Each MCP lifespan needs its own manager and the normal request limit (fake_app caps it at 256 bytes).
        app = create_app(Settings('unused'), self.store, self.auth)
        with open_client(app, mode) as client:
            result = client.post('/mcp/', headers=self.headers, json={
                'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                'params': {'name': 'get_observations', 'arguments': {
                    'projectId': 'example', 'ids': ids, 'include_state': True, **flags}}}).json()['result']
        self.assertFalse(result.get('isError'), result)
        data = result['structuredContent']
        self.assertEqual(result['content'][0]['text'], data['result'])
        self.assertEqual([s['id'] for s in data['states']], ids)
        self.assertTrue(all(s['state'] == 'live' for s in data['states']))
        self.assertEqual(json.loads(data['result'])['states'], data['states'])
        return data

    def test_states_survive_budget(self):
        from memory_platform.agent_tools import DETAIL_BYTES
        for mode in ('internal', 'chain'):
            for size in (DETAIL_BYTES // 2, DETAIL_BYTES):
                with self.subTest(mode=mode, size=size):
                    self.connection.execute.return_value.fetchall.return_value = [self.live_row('a', 'x' * size)]
                    data = self.fetch_states(mode, ['a'])
                    self.assertNotIn('items', data)
                    self.assertNotIn('items', json.loads(data['result']))
                    self.assertIs(data['structured_omitted'], True)

    def test_internal_structured_budget_keeps_states_without_prior_reduction(self):
        from memory_platform.agent_tools import DETAIL_BYTES, WARNING
        self.connection.execute.return_value.fetchall.return_value = [self.live_row('a', 'x' * (DETAIL_BYTES // 2))]
        # Give structured_objects the full JSON even though the tool normally reduces it first.
        with patch('memory_platform.agent_tools.render', side_effect=lambda value, budget: json.dumps(value)):
            data = self.fetch_states('internal', ['a'])
        self.assertNotIn('items', data)
        self.assertIs(data['structured_omitted'], True)
        self.assertIs(data['untrusted'], True)
        self.assertEqual(data['warning'], WARNING)
        self.assertEqual(json.loads(data['result']), {k: v for k, v in data.items() if k != 'result'})

    def test_states_only_at_id_limit(self):
        from memory_platform.agent_tools import DETAIL_BYTES
        ids = [str(i).rjust(200, '"') for i in range(100)]
        self.connection.execute.return_value.fetchall.return_value = [self.live_row(i, 'body') for i in ids]
        for mode in ('internal', 'chain'):
            with self.subTest(mode=mode):
                data = self.fetch_states(mode, ids, include_content=False)
                self.assertEqual(data['items'], [])
                self.assertEqual(json.loads(data['result'])['items'], [])
                self.assertNotIn('structured_omitted', data)
                self.assertLessEqual(2 * len(data['result'].encode()), DETAIL_BYTES)

    def test_large_observation_internal(self):
        self.check_large_observation('internal')

    def test_large_observation_chain(self):
        self.check_large_observation('chain')

    def check_large_observation(self, mode):
        from memory_platform.agent_tools import DETAIL_BYTES
        value = 'é' * (DETAIL_BYTES // 3)
        row = self.live_row('a', value)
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
            self.assertTrue(tool['inputSchema']['properties']['include_content']['default'])
            for field in ('items', 'states'):
                self.assertEqual(tool['outputSchema']['properties'][field]['type'], 'array')
