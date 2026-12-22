"""The exported contracts only GROW (CA-29, CA-33): `matched_chunk` is optional and the 34 MCP tools are untouched.

`contracts_base*/` hold the contracts of the commit each initiative started from (6008da0, 23ced03, 6d8590b); the exporter output is compared against all of them with the
rule of DC-09, `compatible(base, new, direction, registry)` (`contract_rule.py`, pure functions tested in `test_contract_rule.py`). The growth of the tools is declared in `contract_growth.json`.
"""
import importlib.util
import json
from pathlib import Path
import copy
import unittest
from unittest.mock import AsyncMock, Mock

from fastapi.testclient import TestClient

from memory_platform import models
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.errors import Unauthorized
from memory_platform.retrieval import hit
from memory_platform.tests.chain_harness import ChainClient
from memory_platform.tests.contract_rule import compatible, load_registry, tool_differences

HERE = Path(__file__).parent
BASE = HERE / 'contracts_base'
EXPORTER = Path(__file__).parents[3] / 'scripts' / 'export-contracts.py'
BASE_23CED03 = HERE / 'contracts_base_23ced03'
BASE_6D8590B = HERE / 'contracts_base_6d8590b'
BASELINES = {'6008da0': BASE, '23ced03': BASE_23CED03, '6d8590b': BASE_6D8590B}  # the contracts of the commit each initiative started from; all are kept
KINDS = {'kairos-mcp.json': 'mcp', 'memory-platform.openapi.json': 'openapi'}
REGISTRY = load_registry()
EXPECTED_TOOLS = 34
# CA-19 (T-43) retires the passwords: these routes answer 410 and what these answers said is no longer true. The ONLY texts of a baseline that may change, one by one; no answer, header, schema
# or body of theirs is dropped, and everything else of these routes is compared like the rest.
RETIRED_BY_CA19 = {('/v1/auth/login', '429'), ('/v1/auth/login', '503'), ('/v1/auth/password', '403'), ('/v1/auth/password', '409'), ('/v1/auth/password', '422'),
                   ('/v1/auth/password', '429'), ('/v1/auth/password', '503'), ('/v1/users', '403'), ('/v1/users', '503')}


def load_exporter():
    spec = importlib.util.spec_from_file_location('kairos_export_contracts', EXPORTER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BUDGET_TOOLS = ('search', 'context')
ENDPOINT_KEY = 'x-kairos-endpoint'  # added by C-02: where each tool lives in `/v1` (CA-04)


def endpoints(declared):
    """Every `{method, path}` object inside a declaration, nested ones included."""
    found = [declared] if 'path' in declared else []
    for value in declared.values():
        if isinstance(value, dict):
            found.extend(endpoints(value))
    return found


def retire(baseline, exported):
    """The baseline with the texts of `RETIRED_BY_CA19` as they are now, only on a route that says it is gone (`deprecated` and a 410)."""
    baseline = copy.deepcopy(baseline)
    for path, status in RETIRED_BY_CA19:
        old, new = (contract['paths'].get(path, {}).get('post', {'responses': {}}) for contract in (baseline, exported))
        if status in old['responses'] and status in new['responses'] and new.get('deprecated') is True and '410' in new['responses']:
            old['responses'][status]['description'] = new['responses'][status]['description']
    return baseline


class ContractAdditiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exported = load_exporter().contracts()
        cls.base = {path.name: json.loads(path.read_text(encoding='utf-8')) for path in BASE.glob('*.json')}

    def test_password_routes_document_the_429_codes_and_retry_after(self):
        paths = self.exported['memory-platform.openapi.json']['paths']
        # T-55: the creation of a user is a write, so it gains the 429 of the limits (the bucket of the credential and the quota of a key), not the ones of the password routes
        created = paths['/v1/users']['post']['responses']['429']['description']
        self.assertTrue('rate_limited' in created and 'quota_exceeded' in created and 'too_many_attempts' not in created, created)
        for route in ('/v1/auth/login', '/v1/auth/password'):
            with self.subTest(route=route):
                responses = paths[route]['post']['responses']
                self.assertIn('429', responses)
                limited = responses['429']
                self.assertIn('rate_limited', limited['description'])
                self.assertNotIn('too_many_attempts', limited['description'])
                self.assertEqual(limited['headers']['Retry-After']['schema'], {'type': 'integer', 'minimum': 1})
                self.assertEqual(limited['content']['application/json']['schema']['$ref'], '#/components/schemas/Error')

    def test_password_routes_document_login_busy_and_retry_after(self):
        paths = self.exported['memory-platform.openapi.json']['paths']
        for route in ('/v1/auth/login', '/v1/auth/password', '/v1/users'):
            with self.subTest(route=route):
                responses = paths[route]['post']['responses']
                self.assertIn('503', responses)
                busy = responses['503']
                self.assertIn('login_busy', busy['description'])
                self.assertEqual(busy['headers']['Retry-After']['schema'], {'type': 'integer', 'minimum': 1})
                self.assertEqual(busy['content']['application/json']['schema']['$ref'], '#/components/schemas/Error')

    def test_the_base_snapshot_is_the_contract_before_matched_chunk(self):
        self.assertEqual(set(self.base), {'kairos-mcp.json', 'memory-platform.openapi.json'})
        self.assertNotIn('matched_chunk', json.dumps(self.base))
        self.assertEqual(len(self.base['kairos-mcp.json']['tools']), EXPECTED_TOOLS)

    def assert_contract_additive(self, name, baseline, exported, context):
        if name == 'memory-platform.openapi.json' and context[0] != '6d8590b':
            # The first two snapshots advertised FastAPI's default for POST /v1/keys, but the
            # route already used the public Error envelope via its validation handler (6d8590b documents it).
            baseline = json.loads(json.dumps(baseline))
            responses = baseline['paths']['/v1/keys']['post']['responses']
            self.assertEqual(responses.pop('422'), {
                'description': 'Validation Error',
                'content': {'application/json': {'schema': {'$ref': '#/components/schemas/HTTPValidationError'}}},
            })
        exported = json.loads(json.dumps(exported))
        if name == 'memory-platform.openapi.json':
            baseline = retire(baseline, exported)
        self.assertEqual(compatible(baseline, exported, KINDS[name], REGISTRY), [], context)

    def test_ca19_only_the_declared_texts_of_the_retired_routes_change(self):
        name = 'memory-platform.openapi.json'
        base, exported = json.loads((BASE_6D8590B / name).read_text(encoding='utf-8')), self.exported[name]
        found = compatible(base, exported, 'openapi', REGISTRY)
        self.assertEqual({violation.split(': ', 1)[0] for violation in found}, {f'F2 $.paths.{path}.post.responses.{status}.description' for path, status in RETIRED_BY_CA19},
                         'an entry that is not needed leaves the list')

        def losses(change):
            contract = copy.deepcopy(exported)
            change(contract['paths'])
            return compatible(retire(base, contract), contract, 'openapi', REGISTRY)
        self.assertEqual(losses(lambda paths: None), [])
        for label, change in {
            'an answer of a retired route': lambda paths: paths['/v1/auth/login']['post']['responses'].pop('429'),
            'a header of it': lambda paths: paths['/v1/auth/password']['post']['responses']['429'].pop('headers'),
            'its body': lambda paths: paths['/v1/users']['post'].pop('requestBody'),
            'another text of it': lambda paths: paths['/v1/auth/password']['post']['responses']['401'].update(description='other'),
            'its 410': lambda paths: paths['/v1/auth/login']['post']['responses'].pop('410'),
            'the route': lambda paths: paths['/v1/users'].pop('post'),
            'the text of another route': lambda paths: paths['/v1/keys']['post']['responses']['422'].update(description='other'),
        }.items():
            with self.subTest(label):
                self.assertTrue(losses(change))

    def test_ca33_the_exported_contracts_only_gain_and_still_have_thirty_four_tools(self):
        for name, value in self.exported.items():
            self.assert_contract_additive(name, self.base[name], value, ('6008da0', name))
        tools = self.exported['kairos-mcp.json']['tools']
        self.assertEqual(len(tools), EXPECTED_TOOLS)
        self.assertEqual([tool['name'] for tool in tools], [tool['name'] for tool in self.base['kairos-mcp.json']['tools']])

    def test_ca29_matched_chunk_is_an_optional_field_of_the_exported_search_result(self):
        mcp = self.exported['kairos-mcp.json']['result_schemas']['search']
        for hit_schema in (mcp['$defs']['Hit'], self.exported['memory-platform.openapi.json']['components']['schemas']['Hit']):
            self.assertIn('matched_chunk', hit_schema['properties'])
            self.assertNotIn('matched_chunk', hit_schema.get('required', []))
        definition = mcp['$defs']['MatchedChunk']
        self.assertEqual(sorted(definition['properties']), ['char_end', 'char_start', 'ordinal'])
        self.assertEqual(sorted(definition['required']), ['char_end', 'char_start', 'ordinal'])
        # Fields of the public hit that were already optional keep that status.
        self.assertTrue({'ref', 'layer', 'project_id', 'item_id', 'title', 'excerpt'}.issubset(set(mcp['$defs']['Hit']['required'])))

    def test_t10_confidence_is_an_optional_output_and_the_extraction_has_its_own_status_and_route(self):
        """T-10 (CA-05 to CA-07): `confidence` is optional in the result of `search` (and so of `context`); the capture policy gains `extraction`; the reprocess route is new. All growth of outputs: no registry entry."""
        mcp = self.exported['kairos-mcp.json']['result_schemas']['search']
        openapi = self.exported['memory-platform.openapi.json']
        for result in (mcp, openapi['components']['schemas']['SearchResult']):
            self.assertIn('confidence', result['properties'])
            self.assertNotIn('confidence', result['required'])
        self.assertEqual(sorted(mcp['$defs']['Confidence']['required']), ['model', 'score'])
        schemas = openapi['components']['schemas']
        self.assertIn('extraction', schemas['CapturePolicy']['required'])
        self.assertEqual(sorted(schemas['ExtractionStatus']['properties']), ['disabled_jobs', 'pending_jobs', 'server_enabled'])
        post = openapi['paths']['/v1/projects/{project_id}/extraction/reprocess']['post']
        self.assertEqual((post['operationId'], sorted(post['responses'])), ('kairos_extraction_reprocess', ['200', '409', '422', '429']))
        self.assertEqual(len(self.exported['kairos-mcp.json']['tools']), EXPECTED_TOOLS)

    def test_ca29_hits_without_a_fragment_omit_the_field_and_ref_keeps_its_format(self):
        plain = hit({'ref': 'documental:p:i:1', 'layer': 'documental', 'project_id': 'p', 'item_id': 'i', 'title': 'T', 'excerpt': 'x', 'validation_status': 'validated', 'version': 1})
        self.assertNotIn('matched_chunk', plain)
        chunked = hit(dict(plain, matched_chunk={'ordinal': 3, 'char_start': 100, 'char_end': 200}))
        self.assertEqual(chunked['matched_chunk'], {'ordinal': 3, 'char_start': 100, 'char_end': 200})
        self.assertEqual(chunked['ref'], plain['ref'])
        with self.assertRaises(Exception):
            hit(dict(plain, matched_chunk={'ordinal': -1, 'char_start': 0, 'char_end': 1}))

    def test_every_tool_keeps_its_exact_contract_except_what_the_registry_declares(self):
        # Exact comparison (not only "additive"): a key that restricts the input (`maximum`, `additionalProperties`, `minLength`, `dependentRequired`...) would pass an additive rule and still break callers.
        # The tools are compared by `compatible(..., 'mcp', registry)`: whatever they gain (the optional `semantic_budget_ms` of `search` and `context`, `abstain`, `payload.structured`, `x-kairos-endpoint`)
        # is an entry of `contract_growth.json`.
        before = {tool['name']: tool for tool in self.base['kairos-mcp.json']['tools']}
        after = {tool['name']: tool for tool in self.exported['kairos-mcp.json']['tools']}
        self.assertEqual(list(before), list(after))
        self.assertEqual(compatible(self.base['kairos-mcp.json'], self.exported['kairos-mcp.json'], 'mcp', REGISTRY), [])
        for name in BUDGET_TOOLS:
            schema = after[name]['inputSchema']
            self.assertEqual(set(schema['properties']) - set(before[name]['inputSchema']['properties']), {'semantic_budget_ms'} | ({'abstain'} if name == 'search' else set()), name)
            self.assertNotIn('semantic_budget_ms', schema.get('required', []), name)
        self.assertIs(after['search']['inputSchema']['properties']['semantic']['default'], True)  # the existing default is not touched

    def test_structured_is_an_optional_object_in_every_tool_that_embeds_the_event(self):
        # C-05 (P-11): the new `payload.structured` never becomes required and appears wherever the event schema does.
        carriers = [tool for tool in self.exported['kairos-mcp.json']['tools'] if 'Payload' in tool['inputSchema'].get('$defs', {})]
        self.assertGreaterEqual({tool['name'] for tool in carriers}, {'observation_add', 'observation_record_event'})
        for tool in carriers:
            payload = tool['inputSchema']['$defs']['Payload']
            self.assertIn('structured', payload['properties'], tool['name'])
            self.assertNotIn('structured', payload.get('required', []), tool['name'])
        schemas = self.exported['memory-platform.openapi.json']['components']['schemas']
        self.assertNotIn('structured', schemas['Payload'].get('required', []))

    def test_ca04_every_tool_declares_an_endpoint_that_exists_in_the_openapi_or_is_local(self):
        paths = self.exported['memory-platform.openapi.json']['paths']
        tools = self.exported['kairos-mcp.json']['tools']
        self.assertEqual(len(tools), EXPECTED_TOOLS)
        local = []
        for tool in tools:
            declared = tool.get(ENDPOINT_KEY)
            self.assertIsNotNone(declared, tool['name'] + ' has no ' + ENDPOINT_KEY)
            if declared == 'local':
                local.append(tool['name'])
                continue
            self.assertTrue({'method', 'path'} <= set(declared), tool['name'])
            for endpoint in endpoints(declared):  # the endpoint itself and the alternatives it names (`event_status` without a project)
                self.assertIn(endpoint['path'], paths, tool['name'])
                self.assertIn(endpoint['method'].lower(), paths[endpoint['path']], tool['name'])
        self.assertEqual(local, ['important_workflow'])
        # the seven endpoints C-02 created are the ones their tools declare
        declared = {tool['name']: tool[ENDPOINT_KEY] for tool in tools}
        self.assertEqual({key: declared['capture_policy'][key] for key in ('method', 'path')}, {'method': 'GET', 'path': '/v1/projects/{project_id}/capture-policy'})
        self.assertEqual(declared['query_corpus']['path'], '/v1/projects/{project_id}/corpora/{name}/query')
        self.assertEqual(declared['team_search']['path'], '/v1/projects/{project_id}/team-search')
        self.assertEqual({key: declared['get_observations'][key] for key in ('method', 'path')}, {'method': 'POST', 'path': '/v1/projects/{project_id}/observations/get'})
        # the existing operations are not renamed: the declared endpoints never point at the portal listing
        self.assertNotEqual(declared['observation_search']['path'], '/v1/observations')

    def test_ca07_ca29_the_exported_contracts_only_gain_against_every_baseline_and_keep_every_tool_exact_against_the_latest(self):
        for commit, directory in BASELINES.items():
            base = {path.name: json.loads(path.read_text(encoding='utf-8')) for path in directory.glob('*.json')}
            self.assertEqual(set(base), {'kairos-mcp.json', 'memory-platform.openapi.json'}, commit)
            self.assertEqual(len(base['kairos-mcp.json']['tools']), EXPECTED_TOOLS, commit)
            for name, value in self.exported.items():
                self.assert_contract_additive(name, base[name], value, (commit, name))
            self.assertEqual([tool['name'] for tool in self.exported['kairos-mcp.json']['tools']], [tool['name'] for tool in base['kairos-mcp.json']['tools']], commit)
        # `23ced03` already had the optional budget of search and context: against it, no existing key of any tool changes at all and the tools only gain what the registry declares
        latest = {tool['name']: tool for tool in json.loads((BASE_23CED03 / 'kairos-mcp.json').read_text(encoding='utf-8'))['tools']}
        self.assertTrue(all('semantic_budget_ms' in latest[name]['inputSchema']['properties'] for name in BUDGET_TOOLS))
        for tool in self.exported['kairos-mcp.json']['tools']:
            self.assertEqual(compatible(latest[tool['name']], tool, 'tool', REGISTRY), [], tool['name'])
        # the existing routes keep their operations: every (path, method) of the baseline is still there with its parameters and body
        base_paths = json.loads((BASE_23CED03 / 'memory-platform.openapi.json').read_text(encoding='utf-8'))['paths']
        paths = self.exported['memory-platform.openapi.json']['paths']
        for path, operations in base_paths.items():
            for method, operation in operations.items():
                self.assertEqual(paths[path][method].get('parameters'), operation.get('parameters'), (path, method))
                self.assertEqual(paths[path][method].get('requestBody'), operation.get('requestBody'), (path, method))
        self.assertGreater(len(paths), len(base_paths))  # C-02 added the new ones

    def test_t16_the_access_routes_are_in_the_openapi_and_their_bodies_only_have_optional_or_closed_fields(self):
        # T-16 (CA-37): the routes of T-09, T-13, T-14 and T-15 are published, with their request and response models, and no tool of kairos-mcp points at them
        paths = self.exported['memory-platform.openapi.json']['paths']
        schemas = self.exported['memory-platform.openapi.json']['components']['schemas']
        routes = {('/v1/auth/password', 'post'): 'PasswordChange', ('/v1/users/{user_id}', 'patch'): 'UserUpdate', ('/v1/users/{user_id}/grants', 'put'): 'GrantsInput',
                  ('/v1/auth/sessions', 'get'): None, ('/v1/auth/sessions/revoke-others', 'post'): None, ('/v1/users/{user_id}/sessions/revoke', 'post'): None,
                  ('/v1/users/{user_id}/sessions', 'get'): None}
        for (path, method), body in routes.items():
            with self.subTest(route=(method, path)):
                self.assertIn(method, paths.get(path, {}))
                operation = paths[path][method]
                self.assertEqual(operation['responses']['200']['content']['application/json']['schema'].get('$ref', '').startswith('#/components/schemas/'), path != '/v1/auth/password')
                if body:
                    self.assertEqual(operation['requestBody']['content']['application/json']['schema']['$ref'], '#/components/schemas/' + body)
                else:
                    self.assertNotIn('requestBody', operation)
        # fix1 of the review of phase 3 (gap 9): the session routes publish their 401 and 403, with the error envelope (they had no 4xx at all)
        for path, method in (('/v1/auth/sessions', 'get'), ('/v1/auth/sessions/revoke-others', 'post'), ('/v1/users/{user_id}/sessions', 'get')):
            for status in ('401', '403'):
                with self.subTest(route=(method, path), status=status):
                    self.assertEqual(paths[path][method]['responses'][status]['content']['application/json']['schema'], {'$ref': '#/components/schemas/Error'})
        self.assertEqual(sorted(schemas['Error']['required']), ['error', 'request_id'])
        # T-26 (review of phase 3, attempt 2, outside the lens): the 404 of an unknown user is published, and `Error` declares the real envelope `{code, message}` (`retry_after` optional,
        # open to more fields: a refusal may grow), without making any answer stricter for a client
        self.assertEqual(paths['/v1/users/{user_id}/sessions']['get']['responses']['404']['content']['application/json']['schema'], {'$ref': '#/components/schemas/Error'})
        self.assertEqual(schemas['Error']['properties']['error'], {'$ref': '#/components/schemas/ErrorBody'})
        self.assertEqual(sorted(schemas['ErrorBody']['required']), ['code', 'message'])
        self.assertEqual(set(schemas['ErrorBody']['properties']), {'code', 'message', 'retry_after'})
        self.assertNotEqual(schemas['ErrorBody'].get('additionalProperties'), False)
        operation_ids = [operation['operationId'] for item in paths.values() for operation in item.values()]
        self.assertEqual(sorted({i for i in operation_ids if operation_ids.count(i) > 1}), [], 'an operationId names one operation (a generated client would merge two)')
        self.assertNotIn('required', schemas['UserUpdate'], 'every field of a PATCH is optional, so the body may grow')
        self.assertEqual(schemas['WebSession']['required'], ['id', 'expires_at', 'current'])
        self.assertFalse({'token', 'token_hash', 'csrf_hash', 'csrf_token'} & set(schemas['WebSession']['properties']))
        declared = {(tool['x-kairos-endpoint'].get('path'), tool['x-kairos-endpoint'].get('method', '').lower()) for tool in self.exported['kairos-mcp.json']['tools'] if tool['x-kairos-endpoint'] != 'local'}
        self.assertFalse(declared & set(routes), 'the MCP contract does not change: no tool reaches the access routes')

    def test_t33_access_errors_use_the_public_error_envelope(self):
        paths = self.exported['memory-platform.openapi.json']['paths']
        routes = {
            ('/v1/users/{user_id}', 'patch'): (401, 403, 404, 409, 422),
            ('/v1/users/{user_id}/grants', 'put'): (401, 403, 404, 422),
            ('/v1/users/{user_id}/sessions/revoke', 'post'): (401, 403, 404),
            ('/v1/auth/password', 'post'): (401, 403, 409, 422, 429, 503),
            ('/v1/keys', 'post'): (422,),
        }
        for (path, method), statuses in routes.items():
            responses = paths[path][method]['responses']
            for status in statuses:
                with self.subTest(path=path, method=method, status=status):
                    response = responses[str(status)]
                    self.assertEqual(response['content']['application/json']['schema'], {'$ref': '#/components/schemas/Error'})
                    if status in (429, 503):
                        self.assertEqual(response['headers']['Retry-After']['schema'], {'type': 'integer', 'minimum': 1})
        self.assertIn('invalid_key_expiry', paths['/v1/keys']['post']['responses']['422']['description'])

    def test_the_exact_check_rejects_a_restricting_key_anywhere_in_a_tool(self):

        before = next(tool for tool in self.base['kairos-mcp.json']['tools'] if tool['name'] == 'search')
        exported = next(tool for tool in self.exported['kairos-mcp.json']['tools'] if tool['name'] == 'search')
        self.assertEqual(compatible(before, exported, 'tool', REGISTRY), [])
        for name, damage in (('maximum', lambda s: s['properties']['limit'].update(maximum=3)),
                             ('additionalProperties', lambda s: s.update(additionalProperties=False)),
                             ('minLength', lambda s: s['properties']['q'].update(minLength=5)),
                             ('dependentRequired', lambda s: s.update(dependentRequired={'layers': ['q']}))):
            broken = json.loads(json.dumps(exported))
            damage(broken['inputSchema'])
            self.assertTrue(compatible(before, broken, 'tool', REGISTRY), name)

    def test_ca29_abstain_abstained_and_abstention_are_optional_in_both_contracts_and_the_search_result(self):
        # C-05 (P-04): the parameter and the two answer fields only appear when asked for; `result_schemas.search` has `additionalProperties: false`
        # at every level, so a strict client of the previous schema would reject `abstained` if it were on by default (R-09, note for Iniciativa 7).
        tools = {tool['name']: tool for tool in self.exported['kairos-mcp.json']['tools']}
        schema = tools['search']['inputSchema']
        self.assertEqual(schema['properties']['abstain']['anyOf'], [{'type': 'boolean'}, {'type': 'null'}])
        self.assertNotIn('abstain', schema['required'])
        self.assertEqual(tools['search']['x-kairos-endpoint']['args']['abstain'], {'in': 'body', 'name': 'abstain'})
        self.assertNotIn('abstain', tools['context']['inputSchema']['properties'])
        result = self.exported['kairos-mcp.json']['result_schemas']['search']
        openapi = self.exported['memory-platform.openapi.json']['components']['schemas']
        for definition in (result, openapi['SearchResult']):
            self.assertFalse(definition['additionalProperties'])
            self.assertTrue({'abstained', 'abstention'} <= set(definition['properties']))
            self.assertFalse({'abstained', 'abstention', 'abstain'} & set(definition.get('required', [])))
        self.assertIn('abstain', openapi['Search']['properties'])
        self.assertNotIn('abstain', openapi['Search'].get('required', []))
        self.assertEqual(result['properties']['abstention']['anyOf'][0], {'const': 'uncalibrated', 'type': 'string'})

    def test_the_models_module_defines_the_field_once(self):
        self.assertIn('matched_chunk', models.Hit.model_fields)
        self.assertIs(models.Hit.model_fields['matched_chunk'].is_required(), False)


PUBLIC_KEYS = ('name', 'description', 'inputSchema', 'annotations')  # what a client sees of a tool
LIST_HEADERS = {'Authorization': 'Bearer fixture', 'Accept': 'application/json, text/event-stream'}
INITIALIZE = {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-03-26', 'capabilities': {}, 'clientInfo': {'name': 'test', 'version': '1'}}}


def public(tool):
    return {key: tool[key] for key in PUBLIC_KEYS}


def listed_tools(chain):
    """`tools/list` as a client gets it: from the internal MCP of the server, or from kairos-mcp in front of the same server."""
    auth = Mock()
    auth.authenticate_bearer.return_value = {'id': 'test', 'credential_type': 'bearer'}
    auth.authenticate_session.side_effect = Unauthorized()
    app = create_app(Settings('unused'), store=Mock(), auth=auth, retrieval=Mock(search=AsyncMock()))
    with (ChainClient(app, base_url='http://localhost:8790') if chain else TestClient(app, base_url='http://localhost:8790')) as client:
        client.post('/mcp/', headers=LIST_HEADERS, json=INITIALIZE)
        return client.post('/mcp/', headers=LIST_HEADERS, json={'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}}).json()['result']['tools']


class ToolsListIdentityTests(unittest.TestCase):
    """T-69 (CA-10, CA-29): the same rule (`compatible`, DC-09) runs over `tools/list` of the internal MCP and of kairos-mcp against the contract of `23ced03`."""

    @classmethod
    def setUpClass(cls):
        cls.base = json.loads((BASE_23CED03 / 'kairos-mcp.json').read_text(encoding='utf-8'))['tools']
        cls.listings = {'internal': listed_tools(False), 'kairos-mcp': listed_tools(True)}
        exported = json.loads((Path(__file__).parents[3] / 'docs' / 'contracts' / 'kairos-mcp.json').read_text(encoding='utf-8'))['tools']
        cls.declared = {tool['name']: {key: value for key, value in tool.items() if key.startswith('x-kairos-alias')} for tool in exported}  # `tools/list` carries no `x-kairos-*`: the contract declares the aliases

    def test_both_origins_list_34_tools_in_the_order_of_the_baseline(self):
        for origin, listed in self.listings.items():
            self.assertEqual(len(listed), EXPECTED_TOOLS, origin)
            self.assertEqual([tool['name'] for tool in listed], [tool['name'] for tool in self.base], origin)

    def test_both_origins_pass_the_rule_and_keep_every_existing_key_against_the_baseline(self):
        for origin, listed in self.listings.items():
            for tool, base in zip(listed, self.base):
                with self.subTest(origin=origin, tool=base['name']):
                    self.assertEqual(compatible(public(base), {**public(tool), **self.declared[base['name']]}, 'tool', REGISTRY), [])

    def test_both_origins_list_the_same_content_name_description_input_schema_and_annotations(self):
        internal, kairos = self.listings['internal'], self.listings['kairos-mcp']
        for left, right in zip(internal, kairos):
            with self.subTest(tool=left['name']):
                self.assertEqual(tool_differences(public(left), public(right)), [])  # the text modulo layout (3.12 keeps the docstring indentation of the internal MCP)

    def test_both_origins_publish_the_same_output_schema_as_the_exported_contract(self):
        """CA-04 (T-09 fix1 B2): the `outputSchema` of a tool is the same in the internal MCP, in kairos-mcp and in the exported contract, the optional fields included."""
        exported = {tool['name']: tool.get('outputSchema') for tool in json.loads((Path(__file__).parents[3] / 'docs' / 'contracts' / 'kairos-mcp.json').read_text(encoding='utf-8'))['tools']}
        for origin, listed in self.listings.items():
            for tool in listed:
                with self.subTest(origin=origin, tool=tool['name']):
                    self.assertEqual(tool.get('outputSchema'), exported[tool['name']])
        schema = {tool['name']: tool.get('outputSchema') for tool in self.listings['internal']}
        self.assertIn('untrusted', schema['work_state_read']['properties'])  # a reading tool declares the envelope as optional
        self.assertIn('untrusted', schema['query_corpus']['properties'])  # and so does a write whose answer is retrieved content
        self.assertNotIn('untrusted', schema['work_state_write']['properties'])
        self.assertEqual(schema['work_state_read']['required'], ['result'])
        self.assertNotIn('additionalProperties', schema['work_state_read'])  # the other fields of the object depend on the tool: the schema does not close them

    def test_a_minimal_change_in_a_description_of_kairos_mcp_fails_the_rule(self):
        for index in (0, EXPECTED_TOOLS // 2, EXPECTED_TOOLS - 1):
            mutated = copy.deepcopy(self.listings['kairos-mcp'][index])
            mutated['description'] = mutated['description'][:-1] + ('!' if not mutated['description'].endswith('!') else '?')
            self.assertTrue(compatible(public(self.base[index]), public(mutated), 'tool', REGISTRY), self.base[index]['name'])

    def test_the_copy_of_the_baseline_kept_with_kairos_mcp_is_this_one(self):
        copied = Path(__file__).resolve().parents[3] / 'mcp' / 'tests' / 'contract_base_23ced03' / 'kairos-mcp.json'
        self.assertEqual(copied.read_bytes(), (BASE_23CED03 / 'kairos-mcp.json').read_bytes())


if __name__ == '__main__':
    unittest.main()
