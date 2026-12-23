"""T-06 (DC-09): the contract rule `compatible(base, new, direction, registry)`, tested as pure functions (no database, no app).

Three kinds of proof:
- the damages the old rule (`additive_violations`, kept here only as an oracle) detected are still detected, mutant by mutant, on the real contracts;
- one allowed case per G1-G7 and one forbidden case per F1-F6 (and the damage that breaks each G condition);
- the growth registry holds the four filters the old test had and the real contracts pass against every baseline.
"""
import copy
import json
import unittest
from pathlib import Path

from memory_platform.tests import contract_rule
from memory_platform.tests.contract_rule import compatible, load_registry, retire

HERE = Path(__file__).parent
DOCS = Path(__file__).parents[3] / 'docs' / 'contracts'
BASELINES = {'6008da0': HERE / 'contracts_base', '23ced03': HERE / 'contracts_base_23ced03', '6d8590b': HERE / 'contracts_base_6d8590b'}
KINDS = {'kairos-mcp.json': 'mcp', 'memory-platform.openapi.json': 'openapi'}


def load(directory):
    return {name: json.loads((directory / name).read_text(encoding='utf-8')) for name in KINDS}


def legacy_additive_violations(base, new, path='$'):
    """The rule T-06 replaces, copied verbatim as an ORACLE: whatever it detects on a mutant, `compatible` must detect too."""
    layout = contract_rule.layout
    if isinstance(base, dict):
        if not isinstance(new, dict):
            return [f'{path}: was an object']
        found = []
        for key, value in base.items():
            if key not in new:
                found.append(f'{path}.{key}: removed')
            else:
                found.extend(legacy_additive_violations(value, new[key], f'{path}.{key}'))
        return found
    if isinstance(base, list):
        if not isinstance(new, list) or len(new) != len(base):
            return [f'{path}: list changed length']
        if path.endswith('.required'):
            return [] if new == base else [f'{path}: required fields changed']
        found = []
        for index, (old, current) in enumerate(zip(base, new)):
            found.extend(legacy_additive_violations(old, current, f'{path}[{index}]'))
        return found
    return [] if layout(base) == layout(new) else [f'{path}: {base!r} became {new!r}']


def locations(value, path=()):
    """Every (path, container, key) of a JSON document, depth first."""
    if isinstance(value, dict):
        for key, child in value.items():
            yield path + (key,), value, key
            yield from locations(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield path + (index,), value, index
            yield from locations(child, path + (index,))


def mutants(document, stride):
    """Damages of a contract: a key removed, a list element removed, a scalar changed. Yields (name, mutated document); the document is restored after each."""
    work = copy.deepcopy(document)
    for number, (path, container, key) in enumerate(list(locations(work))):
        if number % stride:
            continue
        original = container[key]
        if isinstance(container, dict):
            del container[key]
            yield 'removed ' + '.'.join(map(str, path)), work
            container[key] = original  # dict order is irrelevant to the rule
            if not isinstance(original, (dict, list)):
                container[key] = (not original) if isinstance(original, bool) else original + 1 if isinstance(original, (int, float)) else 'x' if original is None else original + ' changed'
                yield 'changed ' + '.'.join(map(str, path)), work
                container[key] = original
        else:
            removed = container.pop(key)
            yield 'dropped ' + '.'.join(map(str, path)), work
            container.insert(key, removed)
            if not isinstance(original, (dict, list)):
                container[key] = (not original) if isinstance(original, bool) else original + 1 if isinstance(original, (int, float)) else 'x' if original is None else original + ' changed'
                yield 'changed ' + '.'.join(map(str, path)), work
                container[key] = original


def tool(name='t', properties=None, required=None, **extra):
    schema = {'type': 'object', 'properties': properties if properties is not None else {'q': {'type': 'string'}}, 'required': required if required is not None else ['q']}
    return {'name': name, 'description': 'Does it.', 'inputSchema': schema, 'annotations': {'readOnlyHint': True}, **extra}


def mcp(*tools, **extra):
    return {'name': 'kairos', 'tools': list(tools), 'result_schemas': {}, **extra}


def entry(rule, tools='*', path=None, **more):
    return dict({'rule': rule, 'tool': tools}, **({'path': path} if path else {}), **more)


class DifferentialTests(unittest.TestCase):
    """The new rule never lets through a damage the old one detected."""

    def check(self, name, document, direction, stride):
        checked = detected = 0
        for label, mutated in mutants(document, stride):
            checked += 1
            if legacy_additive_violations(document, mutated):
                detected += 1
                self.assertTrue(compatible(document, mutated, direction, load_registry()), f'{name}: {label} passes the new rule')
        self.assertGreater(detected, 100, name)
        return checked

    def test_every_damage_of_the_old_rule_is_a_violation_in_the_mcp_contract(self):
        self.check('mcp', load(BASELINES['6d8590b'])['kairos-mcp.json'], 'mcp', 17)

    def test_every_damage_of_the_old_rule_is_a_violation_in_the_openapi(self):
        self.check('openapi', load(BASELINES['6d8590b'])['memory-platform.openapi.json'], 'openapi', 53)

    def test_the_contract_against_itself_has_no_violations(self):
        for name, document in load(BASELINES['6d8590b']).items():
            self.assertEqual(compatible(document, copy.deepcopy(document), KINDS[name], load_registry()), [], name)

    def test_the_old_damage_lists_still_fail(self):
        # the cases of `test_the_rule_detects_removals_changes_and_new_required_fields`, now through the new rule
        base = mcp(tool('a', {'x': {'default': True}}, ['x']))
        grown = copy.deepcopy(base)
        grown['tools'][0]['inputSchema']['properties']['y'] = {'type': 'string'}
        grown['x-kairos-extra'] = {'new': 1}
        self.assertTrue(compatible(base, grown, 'mcp', []))  # a property of a tool needs a registry entry now (exact comparison of the tools)
        registry = [entry('G2', 'a', ['inputSchema', 'properties', 'y'])]
        self.assertEqual(compatible(base, grown, 'mcp', registry), [])
        for damage in (lambda v: v['tools'].append(tool('b')), lambda v: v['tools'].pop(),
                       lambda v: v['tools'][0]['inputSchema']['properties']['x'].update(default=False),
                       lambda v: v['tools'][0]['inputSchema']['properties'].pop('x'),
                       lambda v: v['tools'][0]['inputSchema']['required'].append('y'),
                       lambda v: v['tools'][0].update(name='renamed')):
            broken = copy.deepcopy(grown)
            damage(broken)
            self.assertTrue(compatible(base, broken, 'mcp', registry), broken)


class AllowedGrowthTests(unittest.TestCase):
    """G1-G7: each one passes, and the damage that breaks its condition does not."""

    def test_g1_new_routes_and_operations_pass_but_a_new_tool_does_not(self):
        base = {'paths': {'/a': {'get': {'responses': {'200': {'description': 'ok'}}}}}}
        grown = copy.deepcopy(base)
        grown['paths']['/b'] = {'get': {'responses': {'200': {'description': 'ok'}}}}
        grown['paths']['/a']['post'] = {'responses': {'200': {'description': 'ok'}}}
        self.assertEqual(compatible(base, grown, 'openapi', []), [])
        one, two = tool('a'), tool('b')
        self.assertEqual(compatible(mcp(one, two), mcp(one, two), 'mcp', []), [])
        self.assertTrue(compatible(mcp(one), mcp(one, two), 'mcp', []))  # G1: the 34 tools stay 34
        self.assertTrue(compatible(mcp(one, two), mcp(two, one), 'mcp', []))  # in the same order (F6)

    def test_g2_an_optional_property_or_parameter_passes_a_required_or_misplaced_one_does_not(self):
        base = {'type': 'object', 'properties': {'a': {'type': 'string'}}, 'required': ['a']}
        grown = copy.deepcopy(base)
        grown['properties']['b'] = {'type': 'integer'}
        self.assertEqual(compatible(base, grown, 'input', []), [])
        grown['required'].append('b')
        self.assertTrue(compatible(base, grown, 'input', []))
        params = [{'name': 'p', 'in': 'query', 'required': False}]
        op = lambda ps: {'paths': {'/a': {'get': {'parameters': ps, 'responses': {}}}}}
        self.assertEqual(compatible(op(params), op(params + [{'name': 'q', 'in': 'query', 'required': False}]), 'openapi', []), [])
        self.assertEqual(compatible(op(params), op(params + [{'name': 'p', 'in': 'header'}]), 'openapi', []), [])  # (name, in) is the key
        self.assertTrue(compatible(op(params), op(params + [{'name': 'q', 'in': 'query', 'required': True}]), 'openapi', []))
        self.assertTrue(compatible(op(params), op([{'name': 'q', 'in': 'query'}] + params), 'openapi', []))  # new ones go at the end
        self.assertTrue(compatible(op(params), op([{'name': 'p', 'in': 'path', 'required': False}]), 'openapi', []))  # a different (name, in) is another parameter: p/query is gone

    def alias_pair(self):
        base = tool('t', {'project_id': {'type': 'string'}, 'q': {'type': 'string'}}, ['project_id', 'q'], **{'x-kairos-endpoint': {'method': 'GET', 'path': '/p/{project_id}', 'args': {'project_id': {'in': 'path', 'name': 'project_id'}}}})
        new = copy.deepcopy(base)
        schema = new['inputSchema']
        schema['properties']['project'] = {'type': 'string', 'description': 'The project.'}
        schema['properties']['project_id']['deprecated'] = True
        schema['properties']['project_id']['description'] = 'Obsoleto: usa `project`.'
        schema['required'] = ['q']
        new['x-kairos-aliases'] = {'project': 'project_id'}
        new['x-kairos-endpoint']['args']['project'] = {'in': 'path', 'name': 'project_id'}
        return base, new, [entry('G3', 't', alias='project', original='project_id'), entry('G6', '*', ['x-kairos-endpoint'])]

    def test_g3_an_alias_passes_with_its_registry_entry_and_every_condition(self):
        base, new, registry = self.alias_pair()
        self.assertEqual(compatible(mcp(base), mcp(new), 'mcp', registry), [])
        self.assertTrue(compatible(mcp(base), mcp(new), 'mcp', []))  # without the entry the new property is a violation

    def test_g3_each_condition_broken_is_a_violation(self):
        damages = {
            'a: schema of the alias differs': lambda s, t: t['inputSchema']['properties']['project'].update(type='integer'),
            'b: the original is not deprecated': lambda s, t: t['inputSchema']['properties']['project_id'].pop('deprecated'),
            'b: the original gets no note': lambda s, t: t['inputSchema']['properties']['project_id'].pop('description'),
            'c: another required field is lost': lambda s, t: t['inputSchema'].update(required=[]),
            'c: the alias becomes required': lambda s, t: t['inputSchema'].update(required=['q', 'project']),
            'e: the endpoint lacks the alias': lambda s, t: t['x-kairos-endpoint']['args'].pop('project'),
            'e: the alias goes elsewhere': lambda s, t: t['x-kairos-endpoint']['args']['project'].update(name='other'),
            'x-kairos-aliases is not declared': lambda s, t: t.pop('x-kairos-aliases'),
        }
        for label, damage in damages.items():
            with self.subTest(label):
                base, new, registry = self.alias_pair()
                damage(base, new)
                self.assertTrue(compatible(mcp(base), mcp(new), 'mcp', registry))
        base, new, registry = self.alias_pair()
        base['inputSchema']['properties']['project_id']['description'] = 'Existing text.'
        new['inputSchema']['properties']['project_id']['description'] = 'Existing text. Obsoleto: usa `project`.'
        self.assertTrue(compatible(mcp(base), mcp(new), 'mcp', registry), 'an existing text is never changed')

    def test_g3_the_registry_entry_alone_does_not_let_the_original_leave_required(self):
        # T-07: the entry grants the loss of `required` only for a tool that really gained the alias (a damage that drops the same name must still fail)
        base, new, registry = self.alias_pair()
        stripped = copy.deepcopy(base)
        stripped['inputSchema']['required'] = ['q']
        self.assertTrue(compatible(mcp(base), mcp(stripped), 'mcp', registry))
        stripped['x-kairos-aliases'] = {'project': 'project_id'}
        self.assertTrue(compatible(mcp(base), mcp(stripped), 'mcp', registry))  # declaring the alias is not having it

    def test_g4_a_new_field_code_or_header_in_an_output_passes_and_losing_a_required_field_does_not(self):
        base = {'type': 'object', 'properties': {'a': {'type': 'string'}}, 'required': ['a']}
        grown = copy.deepcopy(base)
        grown['properties']['b'] = {'type': 'string'}
        grown['required'].append('b')
        self.assertEqual(compatible(base, grown, 'output', []), [])
        self.assertTrue(compatible(base, grown, 'input', []))  # the same growth in an input is F3
        self.assertTrue(compatible(grown, base, 'output', []))  # F4 (and F1)
        shorter = copy.deepcopy(base)
        shorter['required'] = []
        self.assertTrue(compatible(base, shorter, 'output', []))  # F4
        op = lambda responses: {'paths': {'/a': {'get': {'responses': responses}}}}
        ok = {'200': {'description': 'ok'}}
        more = {'200': {'description': 'ok', 'headers': {'X-New': {'schema': {'type': 'string'}}}}, '401': {'description': 'no'}}
        self.assertEqual(compatible(op(ok), op(more), 'openapi', []), [])
        self.assertTrue(compatible(op(more), op(ok), 'openapi', []))

    def test_g5_an_enum_grows_at_the_end_of_an_input_and_in_an_open_output(self):
        base = {'type': 'string', 'enum': ['a', 'b']}
        self.assertEqual(compatible(base, {'type': 'string', 'enum': ['a', 'b', 'c']}, 'input', []), [])
        self.assertTrue(compatible(base, {'type': 'string', 'enum': ['a', 'c', 'b']}, 'input', []))  # not at the end
        self.assertTrue(compatible(base, {'type': 'string', 'enum': ['a']}, 'input', []))  # shorter (F3)
        self.assertTrue(compatible(base, {'type': 'string', 'enum': ['a', 'b', 'c']}, 'output', []))  # a closed output enum cannot grow
        opened = {'type': 'string', 'enum': ['a', 'b', 'c'], 'x-kairos-open-enum': True}
        self.assertEqual(compatible(base, opened, 'output', []), [])
        self.assertTrue(compatible(base, dict(opened, **{'x-kairos-open-enum': False}), 'output', []))
        self.assertTrue(compatible(base, dict(opened, enum=['a', 'c']), 'output', []))  # F1

    def test_g5_a_component_reached_from_both_sides_gets_the_stricter_rule(self):
        base = {'type': 'string', 'enum': ['a', 'b']}
        opened = {'type': 'string', 'enum': ['a', 'b', 'c'], 'x-kairos-open-enum': True}
        self.assertEqual(compatible(base, opened, 'both', []), [])  # end of the list AND open: both hold
        self.assertTrue(compatible(base, dict(opened, enum=['a', 'c', 'b']), 'both', []))
        self.assertTrue(compatible(base, {'type': 'string', 'enum': ['a', 'b', 'c']}, 'both', []))
        shared = lambda extra: {'paths': {'/a': {'post': {'requestBody': {'content': {'application/json': {'schema': {'$ref': '#/components/schemas/S'}}}},
                                                           'responses': {'200': {'content': {'application/json': {'schema': {'$ref': '#/components/schemas/S'}}}}}}}},
                                'components': {'schemas': {'S': {'type': 'object', 'properties': {'a': {'type': 'string'}}, 'required': ['a'], **extra}}}}
        grown = shared({})
        grown['components']['schemas']['S']['properties']['b'] = {'type': 'string'}
        self.assertEqual(compatible(shared({}), grown, 'openapi', []), [])
        grown['components']['schemas']['S']['required'] = ['a', 'b']  # fine as an output, F3 as an input: the component is both
        self.assertTrue(compatible(shared({}), grown, 'openapi', []))

    def test_g6_annotations_are_added_and_an_existing_text_never_changes(self):
        base = {'type': 'string', 'description': 'Does   it.'}
        self.assertEqual(compatible(base, {'type': 'string', 'description': 'Does it.', 'deprecated': True, 'examples': ['x'], 'x-kairos-note': 1}, 'input', []), [])  # layout does not count
        self.assertEqual(compatible({'type': 'string'}, {'type': 'string', 'description': 'new'}, 'output', []), [])
        self.assertTrue(compatible(base, {'type': 'string', 'description': 'Does it!'}, 'input', []))
        self.assertTrue(compatible(base, {'type': 'string', 'description': 'Does it. And more.'}, 'output', []))

    def test_g7_an_optional_property_of_an_output_schema_passes_while_result_stays_required(self):
        out = {'type': 'object', 'properties': {'result': {'type': 'string'}}, 'required': ['result']}
        grown = copy.deepcopy(out)
        grown['properties']['items'] = {'type': 'array'}
        self.assertEqual(compatible(mcp(tool('t', outputSchema=out)), mcp(tool('t', outputSchema=grown)), 'mcp', []), [])
        gone = copy.deepcopy(grown)
        gone['required'] = []
        self.assertTrue(compatible(mcp(tool('t', outputSchema=out)), mcp(tool('t', outputSchema=gone)), 'mcp', []))
        # a tool that had no outputSchema gains one through the registry, and `result` must be required in it
        registry = [entry('G7', 't', ['outputSchema'])]
        self.assertEqual(compatible(mcp(tool('t')), mcp(tool('t', outputSchema=grown)), 'mcp', registry), [])
        self.assertTrue(compatible(mcp(tool('t')), mcp(tool('t', outputSchema=gone)), 'mcp', registry))
        self.assertTrue(compatible(mcp(tool('t')), mcp(tool('t', outputSchema=grown)), 'mcp', []))


class ForbiddenTests(unittest.TestCase):
    """F1-F6."""

    def test_f1_nothing_is_removed_or_renamed(self):
        base = {'paths': {'/a': {'get': {'parameters': [{'name': 'p', 'in': 'query'}], 'responses': {'200': {'description': 'ok'}}}, 'post': {'responses': {}}}}}
        for damage in (lambda d: d['paths'].pop('/a'), lambda d: d['paths']['/a'].pop('post'), lambda d: d['paths']['/a']['get'].pop('parameters'),
                       lambda d: d['paths']['/a']['get']['parameters'][0].update(name='renamed'), lambda d: d['paths']['/a']['get']['responses'].pop('200')):
            broken = copy.deepcopy(base)
            damage(broken)
            self.assertTrue(compatible(base, broken, 'openapi', []))
        schema = {'type': 'object', 'properties': {'a': {'type': 'string'}}, 'required': []}
        self.assertTrue(compatible(schema, {'type': 'object', 'properties': {'b': {'type': 'string'}}, 'required': []}, 'output', []))
        self.assertTrue(compatible({'enum': ['a', 'b']}, {'enum': ['a']}, 'output', []))
        self.assertTrue(compatible(mcp(tool('a')), mcp(tool('b')), 'mcp', []))

    def test_f2_type_format_pattern_default_limits_and_texts_do_not_change(self):
        for key, before, after in (('type', 'string', 'integer'), ('format', 'date', 'date-time'), ('pattern', '^a$', '^b$'), ('default', 1, 2),
                                   ('minimum', 0, 1), ('maximum', 10, 5), ('minLength', 1, 2), ('maxLength', 10, 5), ('description', 'old', 'new')):
            for direction in ('input', 'output', 'both'):
                with self.subTest(key=key, direction=direction):
                    self.assertTrue(compatible({'type': 'x', key: before}, {'type': 'x', key: after}, direction, []))
        # a narrowed type: string -> integer in a response field
        self.assertTrue(compatible({'properties': {'a': {'type': 'string'}}}, {'properties': {'a': {'type': 'integer'}}}, 'output', []))

    def test_f3_an_input_gets_no_stricter(self):
        base = {'type': 'object', 'properties': {'a': {'type': 'string', 'enum': ['x', 'y']}}, 'required': ['a']}
        for damage in (lambda s: s['required'].append('b') or s['properties'].update(b={'type': 'string'}), lambda s: s['properties']['a']['enum'].pop(),
                       lambda s: s.update(additionalProperties=False), lambda s: s['properties']['a'].update(maxLength=3), lambda s: s['properties']['a'].update(minLength=1),
                       lambda s: s['properties']['a'].update(pattern='^x'), lambda s: s.update(dependentRequired={'a': ['b']}), lambda s: s.update(required=[])):
            broken = copy.deepcopy(base)
            damage(broken)
            self.assertTrue(compatible(base, broken, 'input', []), broken)

    def test_f3_a_required_list_that_did_not_exist_is_still_a_new_required_in_an_input(self):
        base = {'type': 'object', 'properties': {'a': {'type': 'string'}}}
        grown = dict(base, required=['a'])
        self.assertTrue(compatible(base, grown, 'input', []))
        self.assertTrue(compatible(base, grown, 'both', []))
        self.assertEqual(compatible(base, grown, 'output', []), [])
        self.assertEqual(compatible(base, dict(base, required=[]), 'input', []), [])

    def test_f4_a_required_field_stays_required_in_an_output(self):
        base = {'type': 'object', 'properties': {'a': {'type': 'string'}, 'b': {'type': 'string'}}, 'required': ['a', 'b']}
        broken = copy.deepcopy(base)
        broken['required'] = ['a']
        self.assertTrue(compatible(base, broken, 'output', []))
        self.assertEqual(compatible(base, dict(base, required=['b', 'a']), 'output', []), [])  # the order of a required list is not part of the contract in an output

    def test_f5_no_combinator_at_the_root_of_an_input_schema_of_a_tool(self):
        for keyword in ('anyOf', 'oneOf', 'allOf'):
            new = tool('t')
            new['inputSchema'][keyword] = [{'required': ['q']}]
            with self.subTest(keyword=keyword):
                self.assertTrue(compatible(mcp(tool('t')), mcp(new), 'mcp', [entry('G2', 't', ['inputSchema', keyword])]))  # not even a registry entry allows it
        nested = tool('t', {'q': {'anyOf': [{'type': 'string'}, {'type': 'null'}]}})
        self.assertEqual(compatible(mcp(nested), mcp(copy.deepcopy(nested)), 'mcp', []), [])  # inside a property it is fine
        self.assertTrue(contract_rule.root_combinators(mcp(dict(tool('t'), inputSchema={'anyOf': []}))))

    def test_f6_annotations_name_and_order_of_a_tool_do_not_change(self):
        base = mcp(tool('a'), tool('b'))
        renamed = copy.deepcopy(base)
        renamed['tools'][1]['name'] = 'c'
        self.assertTrue(compatible(base, renamed, 'mcp', []))
        flipped = copy.deepcopy(base)
        flipped['tools'][0]['annotations']['readOnlyHint'] = False
        self.assertTrue(compatible(base, flipped, 'mcp', []))
        more = copy.deepcopy(base)
        more['tools'][0]['annotations']['idempotentHint'] = True
        self.assertTrue(compatible(base, more, 'mcp', []))
        self.assertTrue(compatible(base, mcp(base['tools'][1], base['tools'][0]), 'mcp', []))


def api(**operation):
    return {'paths': {'/a': {'get': {'responses': {'200': {'description': 'ok'}}, **operation}}}}


def rules(found):
    return sorted({item.split()[0] for item in found})


class ControlTests(unittest.TestCase):
    """B1-B4 (T-06 fix1): one test for each control of the rule that no other test breaks (each one was verified by removing the control: the test turns red)."""

    def test_a_request_body_added_to_an_existing_operation_cannot_be_required(self):
        self.assertEqual(compatible(api(), api(requestBody={'content': {}}), 'openapi', []), [])
        self.assertEqual(compatible(api(), api(requestBody={'required': False, 'content': {}}), 'openapi', []), [])
        self.assertEqual(rules(compatible(api(), api(requestBody={'required': True, 'content': {}}), 'openapi', [])), ['F3'])

    def test_a_new_key_of_an_existing_operation_is_a_violation_unless_it_is_an_annotation(self):
        self.assertEqual(compatible(api(), api(description='New text.'), 'openapi', []), [])
        self.assertEqual(rules(compatible(api(), api(security=[{'key': []}]), 'openapi', [])), ['F3'])
        self.assertEqual(rules(compatible(api(), api(callbacks={}), 'openapi', [])), ['F3'])

    def test_a_route_gains_methods_and_texts_but_no_parameters_servers_or_other_keys(self):
        base = api()
        grown = copy.deepcopy(base)
        grown['paths']['/a'].update(post={'responses': {}}, description='The route.')
        self.assertEqual(compatible(base, grown, 'openapi', []), [])
        for key, value in (('parameters', [{'name': 'p', 'in': 'query'}]), ('servers', [{'url': 'https://other'}]), ('x-other', 1)):
            with self.subTest(key=key):
                broken = copy.deepcopy(base)
                broken['paths']['/a'][key] = value
                self.assertEqual(rules(compatible(base, broken, 'openapi', [])), ['F3'])
        broken = copy.deepcopy(base)
        broken['paths']['/a']['x-kairos-note'] = 1
        self.assertEqual(compatible(base, broken, 'openapi', []), [])

    def test_the_root_of_the_openapi_gains_no_security_or_servers(self):
        base = {'openapi': '3.1.0', 'paths': {}}
        for key, value in (('security', [{'key': []}]), ('servers', [{'url': 'https://other'}]), ('tags', [{'name': 'a'}]), ('x-other', 1)):
            with self.subTest(key=key):
                self.assertEqual(rules(compatible(base, dict(base, **{key: value}), 'openapi', [])), ['F3'])
        self.assertEqual(compatible(base, dict(base, **{'x-kairos-note': 1}), 'openapi', []), [])

    def test_a_new_section_of_components_is_a_violation(self):
        base = {'paths': {}, 'components': {'schemas': {}}}
        grown = {'paths': {}, 'components': {'schemas': {}, 'securitySchemes': {'key': {'type': 'http'}}}}
        self.assertEqual(rules(compatible(base, grown, 'openapi', [])), ['F3'])
        self.assertEqual(compatible(base, {'paths': {}, 'components': {'schemas': {}, 'x-kairos-note': 1}}, 'openapi', []), [])

    def test_an_enum_of_a_tool_input_does_not_grow_without_a_registry_entry(self):
        base = tool('t', {'mode': {'type': 'string', 'enum': ['a', 'b']}}, [])
        grown = copy.deepcopy(base)
        grown['inputSchema']['properties']['mode']['enum'].append('c')
        found = compatible(mcp(base), mcp(grown), 'mcp', [])
        self.assertEqual(rules(found), ['F1'])
        self.assertIn('enum changed', found[0])
        self.assertEqual(compatible(mcp(base), mcp(grown), 'mcp', [entry('G2', 't', ['inputSchema', 'properties', 'mode', 'enum'])]), [])  # granted: the rule of an input enum (at the end)
        flipped = copy.deepcopy(base)
        flipped['inputSchema']['properties']['mode']['enum'] = ['b', 'a']
        self.assertEqual(rules(compatible(mcp(base), mcp(flipped), 'mcp', [])), ['F1'])
        self.assertEqual(rules(compatible(mcp(base), mcp(flipped), 'mcp', [entry('G2', 't', ['inputSchema', 'properties', 'mode', 'enum'])])), ['F3'])

    def test_headers_and_content_are_growth_of_an_output_only(self):
        for key in ('headers', 'content'):
            for direction in ('input', 'both'):
                with self.subTest(key=key, direction=direction):
                    self.assertEqual(rules(compatible({'type': 'object'}, {'type': 'object', key: {}}, direction, [])), ['F3'])
            self.assertEqual(compatible({'type': 'object'}, {'type': 'object', key: {}}, 'output', []), [])

    def test_one_is_not_true_and_a_key_of_another_vendor_is_not_growth(self):
        self.assertTrue(contract_rule.same_scalar(1, 1.0))
        self.assertFalse(contract_rule.same_scalar(1, True))
        self.assertFalse(contract_rule.same_scalar(True, 1))
        self.assertFalse(contract_rule.same_scalar(0, False))
        for direction in ('input', 'output', 'both'):
            with self.subTest(direction=direction):
                self.assertEqual(rules(compatible({'default': 1}, {'default': True}, direction, [])), ['F2'])
                self.assertEqual(rules(compatible({'default': False}, {'default': 0}, direction, [])), ['F2'])
                self.assertEqual(compatible({'default': 1}, {'default': 1.0}, direction, []), [])
        self.assertEqual(rules(compatible({'type': 'string'}, {'type': 'string', 'x-other': 1}, 'input', [])), ['F3'])
        self.assertEqual(rules(compatible({'type': 'string'}, {'type': 'string', 'x-other': 1}, 'output', [])), ['F2'])
        self.assertEqual(compatible({'type': 'string'}, {'type': 'string', 'x-kairos-other': 1}, 'input', []), [])

    def test_a_malformed_entry_of_the_registry_is_an_error(self):
        import tempfile
        good = {'rule': 'G2', 'tool': 't', 'path': ['inputSchema', 'properties', 'x']}
        alias = {'rule': 'G3', 'tool': 't', 'alias': 'a', 'original': 'b'}
        bad = (('no rule', {'tool': 't', 'path': ['x']}), ('unknown rule', dict(good, rule='G9')), ('F-rule', dict(good, rule='F1')),
               ('G3 without alias', {key: value for key, value in alias.items() if key != 'alias'}), ('G3 without original', {key: value for key, value in alias.items() if key != 'original'}),
               ('G3 with empty alias', dict(alias, alias='')), ('no path', {'rule': 'G2', 'tool': 't'}), ('empty path', dict(good, path=[])),
               ('path is a text', dict(good, path='inputSchema')), ('G6 without path', {'rule': 'G6', 'tool': 't'}))
        with tempfile.TemporaryDirectory() as directory:
            for label, item in bad:
                with self.subTest(label):
                    path = Path(directory) / 'growth.json'
                    path.write_text(json.dumps({'growth': [good, item]}), encoding='utf-8')
                    with self.assertRaises(ValueError):
                        load_registry(path)
            path = Path(directory) / 'growth.json'
            path.write_text(json.dumps({'growth': [good, alias]}), encoding='utf-8')
            self.assertEqual(load_registry(path), [good, alias])

    def test_an_exact_tool_gains_no_annotation_without_a_registry_entry(self):
        # B2: the registry decides in a tool, also for the annotations (the oracle only deleted and changed values, it never added)
        base = tool('t', {'q': {'type': 'string'}})
        for key, value in (('deprecated', True), ('description', 'New text.'), ('examples', ['x'])):
            grown = copy.deepcopy(base)
            grown['inputSchema']['properties']['q'][key] = value
            path = ['inputSchema', 'properties', 'q', key]
            with self.subTest(key=key):
                self.assertEqual(rules(compatible(mcp(base), mcp(grown), 'mcp', [])), ['F2'])
                self.assertEqual(rules(compatible(mcp(base), mcp(grown), 'mcp', [entry('G6', 'other', path)])), ['F2'])  # another tool
                self.assertEqual(compatible(mcp(base), mcp(grown), 'mcp', [entry('G6', 't', path)]), [])
        grown = copy.deepcopy(base)
        grown['inputSchema']['description'] = 'The input.'
        self.assertEqual(rules(compatible(mcp(base), mcp(grown), 'mcp', [])), ['F2'])
        undescribed = {key: value for key, value in base.items() if key != 'description'}
        self.assertEqual(rules(compatible(mcp(undescribed), mcp(base), 'mcp', [])), ['F2'])
        self.assertEqual(compatible(mcp(undescribed), mcp(base), 'mcp', [entry('G6', 't', ['description'])]), [])
        output = tool('t', outputSchema={'type': 'object', 'properties': {'result': {'type': 'string'}}, 'required': ['result']})
        described = copy.deepcopy(output)
        described['outputSchema']['properties']['result']['description'] = 'The result.'
        self.assertEqual(compatible(mcp(output), mcp(described), 'mcp', []), [])  # an output is not exact (G7): it may be described

    def test_only_the_original_of_a_real_alias_may_gain_its_deprecation(self):
        base, new, registry = AllowedGrowthTests.alias_pair(None)
        self.assertEqual(compatible(mcp(base), mcp(new), 'mcp', registry), [])
        other = copy.deepcopy(new)
        other['inputSchema']['properties']['q'].update(deprecated=True, description='Obsoleto: usa `project`.')
        self.assertEqual(rules(compatible(mcp(base), mcp(other), 'mcp', registry)), ['F2'])
        lonely = copy.deepcopy(base)
        lonely['inputSchema']['properties']['project_id'].update(deprecated=True, description='Obsoleto: usa `project`.')
        self.assertEqual(rules(compatible(mcp(base), mcp(lonely), 'mcp', registry)), ['F2'])  # the entry is there but the tool has no alias

    def test_the_aliases_of_a_tool_are_the_ones_of_the_registry_and_the_required_list_is_the_one_of_the_base(self):
        # B3: a grant of a key is not a grant of any content
        base, new, registry = AllowedGrowthTests.alias_pair(None)
        registry = registry + [entry('G6', 't', ['x-kairos-alias-required'])]
        new['x-kairos-alias-required'] = ['project_id', 'q']
        self.assertEqual(compatible(mcp(base), mcp(new), 'mcp', registry), [])
        for label, damage in (('another alias', lambda t: t['x-kairos-aliases'].update(q='project_id')), ('an unknown one', lambda t: t['x-kairos-aliases'].update(extra='q')),
                              ('a text', lambda t: t.update({'x-kairos-aliases': 'project'})), ('empty', lambda t: t.update({'x-kairos-aliases': {}}))):
            with self.subTest(aliases=label):
                broken = copy.deepcopy(new)
                damage(broken)
                self.assertTrue(compatible(mcp(base), mcp(broken), 'mcp', registry))
        for label, value in (('shorter', ['q']), ('longer', ['project_id', 'q', 'extra']), ('other order', ['q', 'project_id']), ('empty', []), ('a text', 'q')):
            with self.subTest(required=label):
                broken = copy.deepcopy(new)
                broken['x-kairos-alias-required'] = value
                found = compatible(mcp(base), mcp(broken), 'mcp', registry)
                self.assertTrue(found)
                self.assertTrue(any('x-kairos-alias-required' in item for item in found), found)


class AliasComparisonTests(unittest.TestCase):
    """C1 (T-07 fix1): two values of an alias pair are compared without serializing them (the check runs in the event loop, before the input is validated)."""

    def test_two_equal_values_are_one_value_but_one_is_not_true_and_a_container_is_a_conflict(self):
        from unittest.mock import patch
        from memory_platform import mcp_aliases
        conflict = mcp_aliases.conflict_message('project_id', 'project')
        with patch('json.dumps', side_effect=AssertionError('the values are compared without serializing')):
            for left, right, same in (('a', 'a', True), ('a', 'b', False), (1, 1, True), (1, True, False), (True, 1, False), (True, True, True), (0, False, False),
                                      (1, 1.0, False), (1.5, 1.5, True), (None, None, True), (None, 0, False), ('1', 1, False)):
                with self.subTest(left=left, right=right):
                    self.assertIs(mcp_aliases._same(left, right), same)
            for container in ({'a': 1}, ['a'], {}, []):
                with self.subTest(container=container):
                    self.assertTrue(mcp_aliases._same(container, copy.deepcopy(container)))
                    self.assertFalse(mcp_aliases._same(container, 'a'))
                    self.assertEqual(mcp_aliases.normalize('list_corpora', {'project': container, 'project_id': copy.deepcopy(container)})[1], None)
            self.assertFalse(mcp_aliases._same({'a': 1}, {'a': 2}))
            self.assertFalse(mcp_aliases._same({'a': 1}, ['a']))
            self.assertFalse(mcp_aliases._same([], {}))
            for left, right in (({'a': 1}, {'a': True}), ([1], [True]), ({'a': [1, {'b': 0}]}, {'a': [1, {'b': False}]}), ([1.0], [1]), ({'a': {'b': [None]}}, {'a': {'b': [0]}}),
                                ({'a': 1}, {'b': 1}), ({'a': 1, 'b': 2}, {'a': 1}), ([[1, 2]], [[1, 2, 3]]), ([{'a': 1}], [{'a': '1'}])):
                with self.subTest(nested_left=left, nested_right=right):
                    self.assertFalse(mcp_aliases._same(left, right))
                    self.assertFalse(mcp_aliases._same(right, left))
            self.assertTrue(mcp_aliases._same({'a': [1, {'b': None, 'c': 'x'}], 'd': True}, {'d': True, 'a': [1, {'c': 'x', 'b': None}]}))  # the order of the keys is not a difference
            deep_left = deep_right = 1
            for _ in range(5000):
                deep_left, deep_right = [deep_left], [deep_right]
            self.assertTrue(mcp_aliases._same(deep_left, deep_right))  # a nested input is compared without recursion
            self.assertEqual(mcp_aliases.normalize('list_corpora', {'project': ['a'], 'project_id': ['b']}), (None, conflict))
            self.assertEqual(mcp_aliases.normalize('work_state_read', {'project': 'a', 'includeClosed': True, 'include_closed': True})[1], None)
            self.assertIsNotNone(mcp_aliases.normalize('work_state_read', {'project': 'a', 'includeClosed': True, 'include_closed': 1})[1])


class RegistryTests(unittest.TestCase):
    def test_the_four_filters_of_the_old_test_are_registry_entries(self):
        registry = load_registry()
        seen = {(item['rule'], tuple(item['path'])) for item in registry if item['rule'] != 'G3'}  # a G3 entry names an alias and its original, not a path
        self.assertIn(('G2', ('inputSchema', 'properties', 'semantic_budget_ms')), seen)
        self.assertIn(('G2', ('inputSchema', 'properties', 'abstain')), seen)
        self.assertIn(('G2', ('inputSchema', '$defs', 'Payload', 'properties', 'structured')), seen)
        self.assertIn(('G6', ('x-kairos-endpoint',)), seen)
        self.assertTrue(all(item['rule'] in contract_rule.RULES for item in registry))

    def test_an_entry_grants_only_its_own_tool_and_path(self):
        base = load(BASELINES['6d8590b'])['kairos-mcp.json']
        registry = load_registry()
        grown = copy.deepcopy(base)
        grown['tools'][0]['inputSchema']['properties']['semantic_budget_ms'] = {'type': 'integer'}
        self.assertNotIn(grown['tools'][0]['name'], ('search', 'context'))
        self.assertTrue(compatible(base, grown, 'mcp', registry))  # the entry names `search` and `context`
        other = copy.deepcopy(base)
        other['tools'][0]['inputSchema']['properties']['abstain_x'] = {'type': 'boolean'}
        self.assertTrue(compatible(base, other, 'mcp', registry))  # and that path only

    def test_a_registry_without_the_entries_rejects_the_real_growth_of_the_old_baseline(self):
        base = load(BASELINES['6008da0'])['kairos-mcp.json']
        current = load(BASELINES['6d8590b'])['kairos-mcp.json']
        self.assertTrue(compatible(base, current, 'mcp', []))
        self.assertEqual(compatible(base, current, 'mcp', load_registry()), [])


class RealContractsTests(unittest.TestCase):
    def test_the_published_contracts_pass_against_every_baseline(self):
        published = {name: json.loads((DOCS / name).read_text(encoding='utf-8')) for name in KINDS}
        registry = load_registry()
        for commit, directory in BASELINES.items():
            base = load(directory)
            for name, kind in KINDS.items():
                document = copy.deepcopy(base[name])
                if commit != '6d8590b' and kind == 'openapi':
                    # both snapshots advertised FastAPI's default 422 for POST /v1/keys, but the route already used the public Error envelope
                    removed = document['paths']['/v1/keys']['post']['responses'].pop('422')
                    self.assertEqual(removed, {'description': 'Validation Error', 'content': {'application/json': {'schema': {'$ref': '#/components/schemas/HTTPValidationError'}}}})  # B6: it is FastAPI's default, nothing else
                if kind == 'openapi':
                    document = retire(document, published[name])
                with self.subTest(commit=commit, contract=name):
                    self.assertEqual(compatible(document, published[name], kind, registry), [])

    def test_the_34_tools_stay_and_the_published_mcp_has_no_root_combinator(self):
        published = json.loads((DOCS / 'kairos-mcp.json').read_text(encoding='utf-8'))
        self.assertEqual(len(published['tools']), 34)
        self.assertEqual(contract_rule.root_combinators(published), [])


if __name__ == '__main__':
    unittest.main()
