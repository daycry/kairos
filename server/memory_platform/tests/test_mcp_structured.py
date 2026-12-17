"""T-09 fix1 (DC-09): the internal MCP gives a tool declared `-> str` the same structured content as kairos-mcp: the object of its text next to `result`."""
import asyncio
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from memory_platform import mcp as internal
from memory_platform.agent_tools import WARNING, NORMAL_BYTES, TRUNCATION
from memory_platform.mcp import create_mcp


def call(name, arguments=None):
    """`(content, structured)` of one tool of the internal MCP, as the SDK hands them to the protocol layer."""
    server = create_mcp(Mock(), store=Mock())
    token = internal._actor.set({'id': 'fixture', 'credential_type': 'bearer'})
    try:
        return asyncio.run(server.call_tool(name, arguments or {}))
    finally:
        internal._actor.reset(token)


class StructuredContentTests(unittest.TestCase):
    def test_a_reading_tool_gives_the_object_with_its_envelope_and_result_last(self):
        with patch('memory_platform.agent_tools.AgentStore.work_read', return_value={'lists': [], 'count': 0}):
            content, structured = call('work_state_read', {'project': 'p'})
        text = content[0].text
        self.assertEqual(list(structured), ['untrusted', 'warning', 'lists', 'count', 'result'])
        self.assertIs(structured['untrusted'], True)
        self.assertEqual(structured['warning'], WARNING)
        self.assertEqual(structured['result'], text)
        self.assertEqual({key: value for key, value in structured.items() if key != 'result'}, json.loads(text))

    def test_a_writing_tool_gives_its_object_without_the_envelope(self):
        with patch('memory_platform.agent_tools.AgentStore.rebuild_corpus', return_value={'version': 2}):
            content, structured = call('rebuild_corpus', {'project': 'p', 'name': 'c'})
        self.assertEqual(structured, {'version': 2, 'result': content[0].text})

    def test_result_stays_the_text_even_when_the_answer_has_a_field_of_that_name(self):
        with patch('memory_platform.agent_tools.AgentStore.list_corpora', return_value={'items': [], 'result': 'server value'}):
            content, structured = call('list_corpora', {'project': 'p'})
        self.assertEqual(structured['result'], content[0].text)

    def test_an_answer_cut_at_the_budget_gives_only_result_with_the_cut_text(self):
        big = {'items': [{'id': str(n), 'content': 'x' * 100} for n in range(2000)]}
        with patch('memory_platform.agent_tools.AgentStore.list_corpora', return_value=big):
            content, structured = call('list_corpora', {'project': 'p'})
        self.assertTrue(content[0].text.endswith(TRUNCATION))
        self.assertLessEqual(len(content[0].text.encode('utf-8')), NORMAL_BYTES)
        self.assertEqual(structured, {'result': content[0].text})

    def test_important_workflow_gives_only_result(self):
        content, structured = call('important_workflow')
        self.assertEqual(structured, {'result': content[0].text})

    def test_a_tool_that_returns_an_object_is_not_touched(self):
        self.assertNotIsInstance(call('projects'), tuple)  # no outputSchema: only the content, as before


OPENAPI = Path(__file__).resolve().parents[3] / 'docs' / 'contracts' / 'memory-platform.openapi.json'


class NoResponseModelHasResultTests(unittest.TestCase):
    """DC-09: kairos-mcp (and now the internal MCP) puts the text of a `-> str` tool in `result`, last: a response model of `/v1` with a field of that name of its own would
    lose it in the structured content. None has one."""

    def test_no_response_model_of_v1_has_a_result_field(self):
        document = json.loads(OPENAPI.read_text(encoding='utf-8'))
        schemas, seen, found = document['components']['schemas'], set(), []

        def walk(node, where):
            if isinstance(node, list):
                for index, item in enumerate(node):
                    walk(item, '%s/%d' % (where, index))
            elif isinstance(node, dict):
                reference = node.get('$ref')
                if reference:
                    name = reference.rsplit('/', 1)[-1]
                    if name not in seen:
                        seen.add(name)
                        walk(schemas[name], 'schema ' + name)
                    return
                if 'result' in (node.get('properties') or {}):
                    found.append(where)
                for key, item in node.items():
                    walk(item, where + '/' + key)

        for path, operations in document['paths'].items():
            for method, operation in operations.items():
                if isinstance(operation, dict):
                    walk(operation.get('responses', {}), method.upper() + ' ' + path)
        self.assertTrue(seen, 'the walk found no response model at all')
        self.assertEqual(found, [])


if __name__ == '__main__':
    unittest.main()
