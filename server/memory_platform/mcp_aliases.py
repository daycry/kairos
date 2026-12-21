"""The aliases of the MCP tools (DC-09, G3; CA-02): one table for the internal MCP and the exporter of the contract.

A tool that names its arguments `project`, `projectId`, `query` or `includeClosed` also accepts the names the rest of the API uses (`project_id`, `q`,
`include_closed`). The old name stays, marked as obsolete, and means exactly what it meant. 23 entries in 18 tools; no tool changes its name.

What this module does, and where each rule of G3 lives:
- (a), (b), (c) `publish`: the schema a client sees. The alias has the schema of the original, the original is `deprecated` with a note that names the alias, and `required` loses the original.
- (d) `normalize`: the call, before anything validates it. The alias becomes the original, so the tool runs the code of today; two names with different values are an input
  validation error; no name at all is left alone, so the message is the one of today. kairos-mcp does the same with the contract's `x-kairos-aliases` (`mcp/kairos_mcp/tools.py`).
- (e) the exporter (`scripts/export-contracts.py`) sends the alias where the original goes in `x-kairos-endpoint.args`.

This module has no imports of the server: the exporter and the tests use it without a database.
"""
import copy

# `{original: alias}` of each group of tools, the groups of DC-09.
PROJECT = ('project', 'project_id')
PROJECT_ID = ('projectId', 'project_id')
QUERY = ('query', 'q')
INCLUDE_CLOSED = ('includeClosed', 'include_closed')

_GROUPS = (
    (PROJECT, ('work_state_write', 'work_state_read', 'build_corpus', 'list_corpora', 'rebuild_corpus', 'prime_corpus', 'reprime_corpus', 'query_corpus',
               'get_tool_uses', 'team_work_write', 'team_work_read', 'team_search', 'team_brief', 'corpus_answer', 'corpus_answer_status')),
    (PROJECT_ID, ('get_observations', 'observation_search', 'observation_context')),
    (QUERY, ('build_corpus', 'observation_search', 'observation_context', 'team_search')),
    (INCLUDE_CLOSED, ('work_state_read',)),
)


def _table():
    table = {}
    for (original, alias), tools in _GROUPS:
        for tool in tools:
            table.setdefault(tool, {})[alias] = original
    return table


ALIASES = _table()  # {tool: {alias: original}}, the `x-kairos-aliases` of the contract


def entries():
    """Every alias as `(tool, alias, original)`; there are 23."""
    return [(tool, alias, original) for tool, pairs in ALIASES.items() for alias, original in pairs.items()]


def aliases_of(tool):
    return ALIASES.get(tool, {})


def conflict_message(alias, original):
    """The refusal of a call that names the same argument twice with different values (the same text in kairos-mcp)."""
    return f"Input validation error: '{alias}' and '{original}' are the same argument and were given different values"


def deprecation_note(alias):
    """The note added to the description of an original (G3 (b)); an existing description is never rewritten."""
    return f'Obsoleto: usa `{alias}`.'


def _same(left, right):
    """Two values are the same when they have the same type at every level and are equal (`1` is not `true`, `1` is not `1.0`, `{"a": 1}` is not `{"a": true}`): two containers of the same type
    have the same length and the same keys, and their values are the same in turn. It is walked with a stack, never serialized and never recursive (the check runs in the event loop before the
    input is validated, C1), so the same wrong value under both names reaches the validation. The same function is in `mcp/kairos_mcp/tools.py`."""
    pending = [(left, right)]
    while pending:
        left, right = pending.pop()
        if type(left) is not type(right):
            return False
        if isinstance(left, dict):
            if len(left) != len(right) or any(key not in right for key in left):
                return False
            pending.extend((value, right[key]) for key, value in left.items())
        elif isinstance(left, list):
            if len(left) != len(right):
                return False
            pending.extend(zip(left, right))
        elif left != right:
            return False
    return True


def normalize(tool, arguments):
    """`(arguments, None)` with every alias renamed to its original, or `(None, message)` when a name and its alias carry different values."""
    pairs = aliases_of(tool)
    if not pairs or not any(alias in arguments for alias in pairs):
        return arguments, None
    normalized = dict(arguments)
    for alias, original in pairs.items():
        if alias not in normalized:
            continue
        value = normalized.pop(alias)
        if original in normalized and not _same(normalized[original], value):
            return None, conflict_message(alias, original)
        normalized[original] = value
    return normalized, None


def publish(tool, schema):
    """The input schema of the tool as G3 publishes it: `schema` is the one of the tool with its original names (not modified)."""
    pairs = aliases_of(tool)
    if not pairs:
        return schema
    schema = copy.deepcopy(schema)
    properties = {}
    for name, value in schema.get('properties', {}).items():
        properties[name] = value
        for alias, original in pairs.items():
            if original == name:
                if 'description' in value:
                    raise ValueError(f'{tool}.{original} already has a description: a text that exists is never changed (G3 (b))')
                properties[alias] = copy.deepcopy(value)
                value['deprecated'] = True
                value['description'] = deprecation_note(alias)
    schema['properties'] = properties
    if 'required' in schema:
        schema['required'] = [name for name in schema['required'] if name not in pairs.values()]  # an empty list stays: a key is never removed from a published schema (F1)
    return schema
