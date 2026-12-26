"""Export contracts from native app/tool definitions without contacting services."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))
from memory_platform import mcp_aliases  # no imports of the server inside: the table of the aliases of the MCP tools (DC-09 G3)

P = '/v1/projects/{project_id}'
C = P + '/corpora'


def path(name):
    return {'in': 'path', 'name': name}


def query(name, **extra):
    return {'in': 'query', 'name': name, **extra}


def body(name=None, **extra):
    """A body field by name; without a name the argument IS the whole JSON body (`remember`'s `event`, `publish_document`'s `document`)."""
    return {'in': 'body', **({'name': name} if name else {}), **extra}


def same(where, *names, **extra):
    """Arguments that keep their name in the request (`limit` is `limit` in the query or in the body)."""
    return {name: {'in': where, 'name': name, **extra} for name in names}


PROJECT = {'project': path('project_id')}
CORPUS = {**PROJECT, 'name': path('name')}
CSV = {'transform': 'csv-list'}
# Where each of the 34 MCP tools lives in the REST API (C-02, CA-04): the `x-kairos-endpoint` key added to every tool of the exported
# contract, so that a client of `/v1` (kairos-mcp) translates a call mechanically and needs no knowledge of the server code. `'local'` is a
# tool answered without the server. NOTHING IS ASSIGNED BY NAME: `args` lists EVERY argument of the tool's input schema and says where it goes
# (`in`: `path`, `query` or `body`) and under which REST name (`name`; `project`, `projectId` and `project_id` are the `{project_id}` of the
# path, `includeClosed` is `include_closed`, `jobId` is `{job_id}`). An `in: body` argument without a `name` is the whole request body. `fixed`
# are values the tool always sends (`reprime_corpus` is `prime` with `fresh: true`). `transform` is a value conversion (`csv-list`: a string
# is split on commas, trimmed, empties dropped and duplicates removed; a list passes as it is). The rules of the translation itself (omitted
# arguments, booleans, a POST always carrying a JSON object, the URL encoding of path values) are in `TRANSLATION`, put once in the contract.
ENDPOINTS = {
    'projects': ('GET', '/v1/projects', {}),
    'remember': ('POST', '/v1/events', {'event': body()}),
    'capture_policy': ('GET', P + '/capture-policy', {'project_id': path('project_id')}),
    # With `project_id` the reconciliation is one call; without it the tool reads the receipt and each of its jobs and composes the answer
    # (`mcp.py`): `without_project_id` says how, with `complete` as the rule the tool applies (a superseded receipt is never complete).
    'event_status': ('GET', P + '/events/{event_id}/status', {'event_id': path('event_id'), 'project_id': path('project_id')},
                     {'without_project_id': {
                         'receipt': {'method': 'GET', 'path': '/v1/events/{event_id}', 'args': {'event_id': path('event_id')}},
                         'jobs': {'for_each': 'receipt.jobs', 'method': 'GET', 'path': '/v1/jobs/{job_id}', 'args': {'job_id': path('job_id')}},
                         'result': {'receipt': {'from': 'receipt'}, 'jobs': {'from': 'jobs'},
                                    'complete': {'all_of': [{'path': 'receipt.status', 'is_not': 'superseded'},
                                                            {'each': 'jobs', 'path': 'state', 'is': 'succeeded'}]}}}}),
    'publish_document': ('POST', P + '/documents', {'project_id': path('project_id'), 'document': body()}),
    'document_status': ('GET', P + '/documents/{document_id}', {'project_id': path('project_id'), 'document_id': path('document_id')}),
    'document_manifest': ('GET', P + '/manifest', {'project_id': path('project_id'), **same('query', 'limit', 'cursor')}),
    'revoke_document': ('DELETE', P + '/documents/{document_id}', {'project_id': path('project_id'), 'document_id': path('document_id'), 'version': query('version')}),
    'search': ('POST', '/v1/search', same('body', 'project_ids', 'q', 'layers', 'limit', 'semantic', 'semantic_budget_ms', 'abstain')),
    'details': ('POST', '/v1/details', same('body', 'refs', 'max_chars')),
    'context': ('POST', '/v1/context', same('body', 'project_ids', 'q', 'layers', 'limit', 'max_chars', 'semantic', 'match_mode', 'exclude_categories', 'semantic_budget_ms', 'max_tokens')),
    'timeline': ('POST', '/v1/timeline', same('body', 'project_ids', 'anchor_ref', 'before', 'after', 'limit')),
    'work_state_write': ('POST', P + '/work-state', {**PROJECT, **same('body', 'list', 'fields', 'request_id', 'expected_version')}),
    'work_state_read': ('GET', P + '/work-state', {**PROJECT, 'list': query('list'), 'includeClosed': query('include_closed')}),
    'build_corpus': ('POST', C, {**PROJECT, **same('body', 'name', 'description', 'query', 'limit'), **same('body', 'types', 'concepts', 'files', **CSV),
                                 'dateStart': body('date_start'), 'dateEnd': body('date_end')}),
    'list_corpora': ('GET', C, PROJECT),
    # The endpoint requires `expected_version` (>= 1, a field the published schema already marks `required`, which cannot be relaxed
    # additively); the tool makes it optional and, without it, rebuilds whatever version the corpus has (it only takes the row lock). So a call
    # without it (absent or null) reads the corpus by name (`GET .../corpus?name=`, not the list: that one stops at 100; the read asks for `read`
    # only, like every other read) and sends that version: the same guard the endpoint wants, with the version the tool would have compared against.
    # A read that answers 404 or 422 (no corpus of that name for the caller, a name the tool refuses) is not the answer: the request is sent with a
    # version no corpus can have (`send_instead_on_status`) and the rebuild endpoint refuses in the order of the tool, write permission first (a
    # read-only key gets the tool's 403 for any name, existing or not), then the name, then the corpus. Any other failure of the read is the answer of the call. A
    # rebuild that lands between the read and the POST makes the POST answer 409; the tool has no such conflict, so the client reads again and, only
    # if the version changed, sends again (`retry`); an unchanged version means the 409 is real (a rebuild that would remove more than half the
    # corpus without `force`) and it is the answer. `untranslatable`: a value the endpoint cannot receive (0 is a version no corpus has; the endpoint
    # refuses it with 422): the client sends `send_instead`, a version no corpus can have, so the endpoint answers in the order of the tool (403, 404
    # or 422 first) and, when the corpus is the caller's, with the conflict the tool gives for a version that is not the corpus's.
    'rebuild_corpus': ('POST', C + '/{name}/rebuild', {**CORPUS, **same('body', 'force'), 'expected_version': body('expected_version', when_absent={
        'read': {'method': 'GET', 'path': P + '/corpus', 'args': {'project': path('project_id'), 'name': query('name')}},
        'take': 'version', 'on_read_error': 'answer', 'send_instead_on_status': {'statuses': [404, 422], 'value': 2147483646},
        'retry': {'on_status': 409, 'reread': True, 'only_if_value_changed': True, 'max': 3}})},
        {'untranslatable': [{'argument': 'expected_version', 'value': 0, 'send_instead': 2147483646,
                             'reason': 'the endpoint refuses a version below 1 with 422, the tool answers a conflict because no corpus has version 0; the '
                                       'request goes with a version no corpus can have, so the 403 or 404 the tool gives for a corpus the caller cannot see or '
                                       'does not have comes first and the conflict is the answer for the own corpus of the caller'}]}),
    'prime_corpus': ('POST', C + '/{name}/prime', CORPUS),
    'reprime_corpus': ('POST', C + '/{name}/prime', CORPUS, {'fixed': [{'in': 'body', 'name': 'fresh', 'value': True}]}),
    # Annotated as a write, but its answer is retrieved content (S-05): the internal MCP puts the untrusted-data envelope on it (`reading=True`), and
    # `untrusted` in the endpoint says the same to a client of `/v1` (the annotation of the tool cannot change).
    'query_corpus': ('POST', C + '/{name}/query', {**CORPUS, **same('body', 'question', 'limit')}, {'untrusted': True}),
    'get_observations': ('POST', P + '/observations/get', {'projectId': path('project_id'), 'ids': body('ids'), 'include_state': body('include_state'), 'include_content': body('include_content')}),
    'observation_search': ('GET', P + '/observations/search', {'projectId': path('project_id'), **same('query', 'query', 'limit')}),
    'observation_context': ('GET', P + '/observations/context', {'projectId': path('project_id'), **same('query', 'query', 'limit')}),
    'observation_generation_status': ('GET', '/v1/jobs/{job_id}', {'jobId': path('job_id')}),
    'important_workflow': 'local',
    'observation_add': ('POST', '/v1/observations', {'event': body()}),
    'observation_record_event': ('POST', '/v1/observations/events', {'event': body()}),
    'get_tool_uses': ('GET', '/v1/tool-uses', {'project': query('project_id'), **same('query', 'session_id', 'tool', 'limit', 'cursor')}),
    'team_work_write': ('POST', P + '/team-work', {**PROJECT, **same('body', 'list', 'fields', 'request_id', 'expected_version')}),
    'team_work_read': ('GET', P + '/team-work', {**PROJECT, **same('query', 'list', 'include_closed')}),
    'team_search': ('GET', P + '/team-search', {**PROJECT, **same('query', 'query', 'limit')}),
    'team_brief': ('GET', P + '/team-brief', {**PROJECT, **same('query', 'limit')}),
    'corpus_answer': ('POST', C + '/{name}/answers', {**CORPUS, **same('body', 'question', 'request_id', 'expected_session_id', 'expected_generation')}),
    'corpus_answer_status': ('GET', C + '/{name}/answers/{request_id}', {**CORPUS, 'request_id': path('request_id')}),
}
TRANSLATION = [
    'A tool call becomes one HTTP request to `method` + `path` (the first request; `event_status` without `project_id` follows `without_project_id`).',
    'Each tool argument that is present and not null is placed by its entry in `args`: `in: path` replaces `{name}` in the path with the value URL-encoded in full (a `/` becomes `%2F`), `in: query` adds a query parameter, `in: body` adds a JSON body field; an `in: body` entry without `name` makes the value the whole body.',
    'An absent or null argument is omitted: the server applies its default. A boolean query value is written `true` or `false`; a list query value repeats the parameter.',
    '`transform: csv-list` turns a string into a list (split on commas, trimmed, empties dropped, duplicates removed) and passes a list as it is.',
    '`when_absent` fills an argument that is absent or null (both count as omitted): `read` is one request (same rules, over the arguments of the call that it names in its `args`), `take` is the field of its JSON answer that becomes the argument. `on_read_error: answer` means a read that fails answers the call with that status and error, except a status listed in `send_instead_on_status.statuses`: the request is then sent with `send_instead_on_status.value` (a value no resource can have) as the argument, and the server answers in its own order of checks. `retry` (`on_status`, `reread`, `only_if_value_changed`, `max`): if the request carrying a value obtained with `when_absent` answers that status, read again; if the value read differs from the one sent, send the request again with it (at most `max` more times), otherwise the answer is the real one.',
    '`untranslatable` lists argument values that the endpoint cannot receive: the client sends the request with `send_instead` as the value of the argument (a value no resource can have), so that the server refuses in the order the tool does (access, name and existence first) and, when none of those applies, with the answer the tool gives for a value that is not the current one.',
    '`without_project_id` (`event_status` without `project_id`) is a composition. Step `receipt` is one request as any entry. Step `jobs` is repeated: `for_each` is a dotted path into the scope (`receipt` is the answer of the first step), each element is the value of the argument its `args` names (`job_id`), and the answers form the list `jobs` (a failed request answers the call). `result` builds the answer: each key is `{from: receipt|jobs}` (that value as it is) or `{all_of: [condition, ...]}`, a boolean true when every condition holds; a condition is `{path, is}` (the value at the dotted `path` of the scope equals `is`), `{path, is_not}` (it differs) or `{each, path, is}` (every item of the list `each` has, at `path`, the value `is`; an empty list holds).',
    '`fixed` entries are always added (`in: body`, `name`, `value`). A POST or PUT always carries a JSON object body, `{}` when no field is set.',
    'The response of the endpoint is the result of the tool; an error status carries `{"error": {"code", "message"}}`. A success status whose body is not a JSON object is a failure of the call.',
    '`untrusted: true` in an `x-kairos-endpoint` marks an answer that carries retrieved content although the tool is annotated as a write (`query_corpus`): its answer gets the untrusted-data envelope (`untrusted: true` and `warning`) like the tools annotated read-only; a `warning` already in the answer stays as it is.',
]


def endpoint(name):
    value = ENDPOINTS[name]
    if value == 'local':
        return value
    args = dict(value[2])
    for alias, original in mcp_aliases.aliases_of(name).items():
        args[alias] = dict(args[original])  # G3 (e): the alias goes where the original goes
    return {'method': value[0], 'path': value[1], 'args': args, **(value[3] if len(value) > 3 else {})}


def with_output_fields(tool, endpoint_rule):
    """CA-04 (T-09): the `outputSchema` of a `-> str` tool also describes the object its structured content carries next to `result`: the same declaration the internal MCP publishes
    (`memory_platform.mcp.with_output_fields`), with the envelope of untrusted data where the tool is wrapped (it reads, or its endpoint says `untrusted`)."""
    from memory_platform.mcp import with_output_fields as declare
    schema = tool.get('outputSchema')
    if not schema or endpoint_rule == 'local':
        return tool
    wrapped = bool((tool.get('annotations') or {}).get('readOnlyHint') or endpoint_rule.get('untrusted'))
    return {**tool, 'outputSchema': declare(schema, wrapped, tool['name'])}


def alias_keys(name, server):
    """The keys a tool with aliases gains (G3): `x-kairos-aliases` (`{alias: original}`) and `x-kairos-alias-required`, the `required` list it had before its original names left it, in its order."""
    pairs = mcp_aliases.aliases_of(name)
    return {'x-kairos-aliases': pairs, 'x-kairos-alias-required': server.kairos_alias_required[name]} if pairs else {}


def contracts():
    from memory_platform.app import create_app
    from memory_platform.config import Settings
    app = create_app(Settings('unused'))
    from memory_platform.models import SearchResult
    tools = asyncio.run(app.state.mcp.list_tools())
    if sorted(tool.name for tool in tools) != sorted(ENDPOINTS):
        raise SystemExit('ENDPOINTS and the MCP tools differ: ' + ', '.join(sorted(set(tool.name for tool in tools) ^ set(ENDPOINTS))))
    # Result shape of the search (the hits, with their optional fields such as `matched_chunk`): additive, new keys only. Tool and
    # route definitions are untouched; the OpenAPI schemas are added to `components.schemas` without replacing an existing one.
    result = SearchResult.model_json_schema(ref_template='#/components/schemas/{model}')
    openapi = app.openapi()
    schemas = openapi.setdefault('components', {}).setdefault('schemas', {})
    for name, schema in {**result.pop('$defs', {}), 'SearchResult': result}.items():
        schemas.setdefault(name, schema)
    return {'memory-platform.openapi.json': openapi,
            'kairos-mcp.json': {'name': 'Kairos', 'transport': 'streamable-http',
                                'path': '/mcp/', 'x-kairos-translation': TRANSLATION, 'tools': [{**with_output_fields(tool.model_dump(mode='json', exclude_none=True), endpoint(tool.name)), 'x-kairos-endpoint': endpoint(tool.name), **alias_keys(tool.name, app.state.mcp)} for tool in tools],
                                'result_schemas': {'search': SearchResult.model_json_schema()}}}


def generated_files():
    from memory_platform.limits import MCP_TOOL_CLASSES
    from memory_platform.tool_permissions import build, dumps

    for name, value in contracts().items():
        text = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n'
        # Pydantic versions serialize a zero lower bound as either 0 or 0.0.
        if name == 'memory-platform.openapi.json':
            text = text.replace('"minimum": 0.0,', '"minimum": 0,')
        yield name, text
    writes = sorted(name for name, kind in MCP_TOOL_CLASSES.items() if kind == 'write')
    yield 'mcp-write-tools.json', json.dumps(writes, indent=2) + '\n'
    yield 'mcp-tool-permissions.json', dumps(build())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Report missing or stale files without writing')
    args = parser.parse_args()
    destination = ROOT / 'docs/contracts'
    if not args.check:
        destination.mkdir(parents=True, exist_ok=True)
    stale = []
    for name, text in generated_files():
        target = destination / name
        if args.check:
            if not target.is_file() or target.read_text(encoding='utf-8') != text:
                stale.append(name)
        else:
            newline = '\r\n' if name in ('memory-platform.openapi.json', 'kairos-mcp.json') else '\n'
            target.write_text(text, encoding='utf-8', newline=newline)
    if stale:
        raise SystemExit('Missing or stale contracts: ' + ', '.join(stale))
    print('Contracts checked.' if args.check else 'Contracts exported.')


if __name__ == '__main__':
    main()
