"""`X-Kairos-Tool-Profile: agent` shortens `tools/list` of kairos-mcp and nothing else: the default list and every call stay as they are."""
import asyncio
import json
from pathlib import Path
import sys
import unittest

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import BASE, CONTRACT, HEADERS, Harness

AGENT = {'projects', 'search', 'context', 'get_observations', 'remember', 'event_status', 'timeline', 'details'}
NAME = 'X-Kairos-Tool-Profile'
LIST = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}
FULL = [tool['name'] for tool in CONTRACT['tools']]
SHORT = [name for name in FULL if name in AGENT]
ROUTES = {('GET', '/v1/auth/me'): (200, {}), ('GET', '/v1/projects'): (200, {'projects': []})}


def names(response):
    return [tool['name'] for tool in response.json()['result']['tools']]


class ToolProfileTests(unittest.TestCase):
    def setUp(self):
        self.harness = Harness(ROUTES)
        self.harness.__enter__()
        self.addCleanup(self.harness.__exit__, None, None, None)

    def listed(self, *values, name=NAME):
        response = self.harness.client.post('/mcp/', headers=[*HEADERS.items(), *((name, value) for value in values)], json=LIST)
        self.assertEqual(response.status_code, 200, response.text)
        return response

    def test_the_agent_profile_lists_its_eight_tools_with_the_definitions_of_the_full_list(self):
        full = {tool['name']: tool for tool in self.listed().json()['result']['tools']}
        short = self.listed('agent').json()['result']['tools']
        self.assertEqual({tool['name'] for tool in short}, AGENT)
        self.assertEqual(short, [full[name] for name in SHORT])

    def test_without_the_header_or_with_an_unknown_value_the_list_is_complete(self):
        for values in ((), ('',), ('admin',), ('agents',), ('agent;q=1',), ('agent full',)):
            with self.subTest(values=values):
                self.assertEqual(names(self.listed(*values)), FULL)

    def test_the_name_and_the_value_ignore_case_and_outer_spaces(self):
        self.assertEqual(names(self.listed('agent', name=NAME.upper())), SHORT)
        self.assertEqual(names(self.listed('agent', name=NAME.lower())), SHORT)
        self.assertEqual(names(self.listed(' AGENT ')), SHORT)

    def test_a_repeated_header_counts_only_when_every_value_is_the_same_profile(self):
        self.assertEqual(names(self.listed('agent', 'agent')), SHORT)
        self.assertEqual(names(self.listed('agent, agent')), SHORT)  # as a proxy may join the two lines
        self.assertEqual(names(self.listed('agent', 'other')), FULL)
        self.assertEqual(names(self.listed('other, agent')), FULL)

    def test_a_tool_outside_the_profile_is_called_as_always_and_a_short_list_does_not_reach_the_cache_of_the_sdk(self):
        headers = {**HEADERS, NAME: 'agent'}
        with self.assertNoLogs('mcp.server.lowlevel.server', 'WARNING'):  # it warns of a tool missing from its cache, and then skips the output schema
            plain = self.harness.call('important_workflow')
            self.listed('agent')
            profiled = self.harness.call('important_workflow', headers=headers)
        self.assertFalse(profiled.error, profiled.text)
        self.assertEqual(profiled.raw, plain.raw)
        self.assertEqual(names(self.listed()), FULL)

    def test_concurrent_requests_get_the_list_each_one_asked_for(self):
        from kairos_mcp.app import create_app
        app = create_app(api_url=self.harness.stub.url)

        async def run():
            async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as client:
                return await asyncio.gather(*(client.post('/mcp/', headers={**HEADERS, **({NAME: 'agent'} if index % 2 else {})}, json=LIST) for index in range(40)))
        for index, response in enumerate(asyncio.run(run())):
            self.assertEqual(names(response), SHORT if index % 2 else FULL)

    def test_the_profile_takes_at_most_30_percent_of_the_characters_of_the_full_list(self):
        full, short = (len(json.dumps(response.json()['result']['tools'], ensure_ascii=False)) for response in (self.listed(), self.listed('agent')))
        self.assertLessEqual(short, 0.30 * full)


if __name__ == '__main__':
    unittest.main()
