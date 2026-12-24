"""T-23 (advance): `docs/contracts/mcp-tool-permissions.json` says which project permission each of the 34 MCP tools asks, and it comes from the code.

kairos-mem compares it with `key.scopes` and `capabilities.projects.<id>.permissions` of `/v1/auth/me` to tell a 403 `insufficient_scope` from a `rejected`. The map is not a list
kept by hand: `memory_platform/tool_permissions.py` reads the `_require`/`require_permission` literals the code of each tool reaches. These tests need no PostgreSQL: they parse the
source. The mutants change the permission in the code (as text, in memory) and prove that the map follows it, or that the build refuses it when the hand-written classification
(`SHAPE`) no longer matches.
"""
import json
import unittest
from pathlib import Path

from memory_platform import tool_permissions as tp

CONTRACT = Path(__file__).resolve().parents[3] / 'docs/contracts/mcp-tool-permissions.json'
MCP = CONTRACT.with_name('kairos-mcp.json')
KNOWN = {'read', 'write', 'publish', 'validate', 'admin'}


def mutated(module, old, new, times=None):
    """A `read` that serves the source of `module` with `old` replaced by `new` (it must change something)."""
    def read(name):
        text = tp.default_read(name)
        if name == module:
            if old not in text or (times is not None and text.count(old) != times):
                raise AssertionError('the mutant does not apply: %r in %s (%d)' % (old, module, text.count(old)))
            text = text.replace(old, new)
        return text
    return read


class ToolPermissionsTest(unittest.TestCase):
    def test_the_contract_is_what_the_code_says(self):
        committed = CONTRACT.read_text(encoding='utf-8').replace('\r\n', '\n')
        self.assertEqual(tp.dumps(tp.build()), committed, 'run `python scripts/export-contracts.py`')

    def test_it_has_the_34_tools_of_the_mcp_contract(self):
        tools = json.loads(MCP.read_text(encoding='utf-8'))['tools']
        self.assertEqual(len(tools), 34)
        contract = json.loads(CONTRACT.read_text(encoding='utf-8'))
        self.assertEqual(contract['schema'], 'kairos/mcp-tool-permissions/v1')
        self.assertEqual(sorted(contract['tools']), sorted(tool['name'] for tool in tools))
        self.assertEqual(sorted(tp.extract()), sorted(contract['tools']))

    def test_every_entry_is_explicit(self):
        for name, entry in json.loads(CONTRACT.read_text(encoding='utf-8'))['tools'].items():
            self.assertEqual(sorted(entry), ['conditional', 'probed', 'requires', 'scope'], name)
            self.assertIn(entry['scope'], {'project', 'resource', 'none'}, name)
            self.assertEqual(bool(entry['requires']), entry['scope'] != 'none', name)
            asked = set(entry['requires']) | set(entry['probed']) | {c['permission'] for c in entry['conditional']}
            self.assertLessEqual(asked, KNOWN, name)
            self.assertTrue(all(c['when'] for c in entry['conditional']), name)

    def test_known_values(self):
        tools = tp.build()['tools']
        self.assertEqual(tools['publish_document']['requires'], ['publish', 'validate'])
        self.assertEqual(tools['search']['requires'], ['read'])
        self.assertEqual(tools['work_state_write']['requires'], ['read', 'write'])
        self.assertEqual(tools['projects'], {'scope': 'none', 'requires': [], 'conditional': [], 'probed': []})
        self.assertEqual([c['permission'] for c in tools['remember']['conditional']], ['validate'])
        self.assertEqual(tools['capture_policy']['probed'], ['write'])
        for name in ('team_brief', 'team_search', 'team_work_read'):  # who does not administer reads them too, without the names of the credentials of the others
            self.assertEqual((tools[name]['requires'], tools[name]['probed']), (['read'], ['admin']), name)

    def test_mutant_a_permission_changed_in_the_code_changes_the_map(self):
        # the four read checks of the team tools and `get_tool_uses` become `validate`, which none of them looks at
        read = mutated('extended_store', "self._require(c, actor, project, 'read')", "self._require(c, actor, project, 'validate')")
        tools = tp.build(read)['tools']
        for name in ('team_search', 'team_brief', 'team_work_read', 'get_tool_uses'):
            self.assertEqual(tools[name]['requires'], ['validate'], name)
        self.assertEqual(tp.build()['tools']['team_search']['requires'], ['read'])
        self.assertNotEqual(tp.build(read), tp.build())

    def test_mutant_publishing_asks_another_permission(self):
        read = mutated('store_documents', "self.require_permission(actor, project_id, 'publish')", "self.require_permission(actor, project_id, 'admin')", times=1)
        # `publish` is still asked below by the transaction; `admin` is added
        self.assertEqual(tp.build(read)['tools']['publish_document']['requires'], ['admin', 'publish', 'validate'])

    def test_mutant_a_permission_the_classification_does_not_know_is_refused(self):
        # `remember` no longer asks `validate`: `SHAPE` still says it is conditional, so the build refuses instead of publishing a map that is wrong
        read = mutated('store_ingest', "'validate'", "'write'")
        with self.assertRaises(SystemExit) as caught:
            tp.build(read)
        self.assertIn('never asks', str(caught.exception))

    def test_mutant_a_new_permission_is_refused_until_it_is_classified(self):
        # an extra `publish` in the capture-policy check: `SHAPE` does not know it, so it lands in `requires` (not silently dropped)
        read = mutated('store_auth', "self._require(c, actor, project_id, 'read')\n            allowed = True", "self._require(c, actor, project_id, 'publish')\n            allowed = True")
        self.assertEqual(tp.build(read)['tools']['capture_policy']['requires'], ['publish'])


if __name__ == '__main__':
    unittest.main()
