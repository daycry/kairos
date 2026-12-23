"""The short tool list (`X-Kairos-Tool-Profile: agent`), in the internal MCP and through kairos-mcp: only `tools/list` changes."""
import asyncio
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

import httpx

from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.errors import Unauthorized
from memory_platform.tests.chain_harness import BASE, ChainMode, chain_app, chain_variant

AGENT = {'projects', 'search', 'context', 'get_observations', 'remember', 'event_status', 'timeline', 'details'}
NAME = 'X-Kairos-Tool-Profile'
HEADERS = {'Authorization': 'Bearer fixture', 'Accept': 'application/json, text/event-stream'}


def message(method, params=None):
    return {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}


class ToolProfileTests(ChainMode, unittest.TestCase):
    def setUp(self):
        auth = Mock()
        auth.authenticate_bearer.return_value = {'id': 'test', 'credential_type': 'bearer', 'scopes': ['read'], 'project_ids': []}
        auth.authenticate_session.side_effect = Unauthorized()
        store = Mock()
        store.list_projects.return_value = []
        store.capabilities.return_value = {'actions': [], 'delegate': {}, 'delegate_keys': {}, 'projects': {}}
        self.app = create_app(Settings('unused'), store=store, auth=auth, retrieval=Mock())

    def post(self, client, body, *values):
        response = client.post('/mcp/', headers=[*HEADERS.items(), *((NAME, value) for value in values)], json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['result']

    def test_the_header_selects_the_list_of_its_own_request_only(self):
        with self.open(self.app) as client:
            full = self.post(client, message('tools/list'))['tools']
            self.assertEqual(len(full), 34)
            expected = [tool for tool in full if tool['name'] in AGENT]
            self.assertEqual(len(expected), 8)
            for values, wanted in ((('agent',), expected), ((), full), (('AGENT',), expected), (('agent', 'agent'), expected),
                                   (('agent', 'other'), full), (('other',), full), (('',), full), (('agent',), expected)):
                with self.subTest(values=values):
                    self.assertEqual(self.post(client, message('tools/list'), *values)['tools'], wanted)
            self.assertLessEqual(len(json.dumps(expected)), 0.30 * len(json.dumps(full)))

    def test_a_tool_outside_the_profile_is_called_as_always(self):
        call = message('tools/call', {'name': 'important_workflow', 'arguments': {}})
        with self.open(self.app) as client:
            # The SDK warns of a tool missing from its cache: neither the first call, that fills it, nor the short list may leave it incomplete.
            with self.assertNoLogs('mcp.server.lowlevel.server', 'WARNING'):
                plain = self.post(client, call)
                self.post(client, message('tools/list'), 'agent')
                profiled = self.post(client, call, 'agent')
        self.assertFalse(plain.get('isError'), plain)
        self.assertEqual(profiled, plain)

    def test_concurrent_requests_get_the_list_each_one_asked_for(self):
        app = self.app if self.mode == 'internal' else chain_app(self.app)

        async def run():
            async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as client:
                return await asyncio.gather(*(client.post('/mcp/', headers={**HEADERS, **({NAME: 'agent'} if index % 2 else {})}, json=message('tools/list')) for index in range(40)))
        for index, response in enumerate(asyncio.run(run())):
            self.assertEqual(len(response.json()['result']['tools']), 8 if index % 2 else 34)

    def test_auth_me_announces_the_profiles(self):
        with self.open(self.app) as client:
            features = client.get('/v1/auth/me', headers=HEADERS).json()['capabilities']['features']
        self.assertEqual(features, {'observation_state': True, 'tool_profiles': ['agent']})


ToolProfileChainTests = chain_variant(ToolProfileTests)


class ToolProfileSourceTests(unittest.TestCase):
    def test_both_servers_have_the_same_header_and_profiles(self):
        from kairos_mcp import tool_profiles as front  # `chain_harness` puts `mcp/` on the path
        from memory_platform import tool_profiles as internal
        self.assertEqual((front.HEADER, front.TOOL_PROFILES), (internal.HEADER, internal.TOOL_PROFILES))
        self.assertEqual(set(internal.TOOL_PROFILES['agent']), AGENT)

    def test_the_web_proxy_neither_sets_nor_drops_the_header(self):
        conf = (Path(__file__).resolve().parents[3] / 'web' / 'nginx.conf').read_text(encoding='utf-8').lower()  # nginx forwards every header it is not told about
        self.assertNotIn(NAME.lower(), conf)
        self.assertNotIn('proxy_pass_request_headers', conf)

    def test_features_without_profiles_are_still_valid(self):
        from memory_platform.models import Features
        self.assertEqual(Features(observation_state=True).tool_profiles, [])


if __name__ == '__main__':
    unittest.main()
