"""DC-09: the compatibility rule of the exported contracts, as pure functions (no database, no app, no network).

`compatible(base, new, direction, registry)` returns the list of violations of `new` with respect to `base` (empty = compatible).

`direction` says how a client sees the schema being compared:
- `input` (request bodies, parameters, `inputSchema`), `output` (responses, `outputSchema`, `result_schemas`) or `both` (a component reached from the two sides: the stricter rule);
- `openapi` and `mcp` compare a whole contract and decide the direction of every part by themselves; `tool` compares one tool definition.

What grows is allowed by G1-G7 and what changes is forbidden by F1-F6 (docs/roadmap/2026-12-16-identity-oauth/design.md, DC-09). The tools of an MCP contract are compared EXACTLY: any key they gain
(a property, a `$defs` entry, a `x-kairos-*` key) must be an entry of the registry (`contract_growth.json`), and an entry grants one path of one tool, nothing else.

This file is security code: a rule that lets a break through is worse than no rule. Keep it small and keep a test for every branch.
"""
import copy
import json
from pathlib import Path

RULES = ('G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7')
REGISTRY = Path(__file__).with_name('contract_growth.json')
ANNOTATIONS = ('description', 'deprecated', 'examples')  # G6, besides the `x-kairos-*` keys
MAP_KEYS = {'properties', '$defs', 'definitions', 'schemas', 'responses', 'headers', 'content', 'paths'}  # their children are named things that may grow
OUTPUT_GROWTH = ('headers', 'content')
COMBINATORS = ('anyOf', 'oneOf', 'allOf')
OPEN_ENUM = 'x-kairos-open-enum'
HTTP_METHODS = ('get', 'put', 'post', 'delete', 'options', 'head', 'patch', 'trace')  # the keys of a route that are operations: a new one is G1, any other new key is compared
ALIAS_REQUIRED = 'x-kairos-alias-required'
SCHEMA_REF = '#/components/schemas/'
# CA-19 (T-43) retires the passwords: these routes answer 410 and what these answers said is no longer true. The ONLY texts of a baseline that may change, one by one; no answer, header, schema
# or body of theirs is dropped, and everything else of these routes is compared like the rest.
RETIRED_BY_CA19 = {('/v1/auth/login', '429'), ('/v1/auth/login', '503'), ('/v1/auth/password', '403'), ('/v1/auth/password', '409'), ('/v1/auth/password', '422'),
                   ('/v1/auth/password', '429'), ('/v1/auth/password', '503'), ('/v1/users', '403'), ('/v1/users', '503')}


def layout(value):
    """Strings compare without layout: tool descriptions are docstrings, and Python 3.13 strips their indentation while 3.12 keeps it."""
    return ' '.join(value.split()) if isinstance(value, str) else value


def _numbers(left, right):
    return all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (left, right))


def same_scalar(left, right):
    return (type(left) is type(right) or _numbers(left, right)) and layout(left) == layout(right)


def load_registry(path=REGISTRY):
    """The declared growths of the tools: a list of `{rule, tool, path | alias+original, note}`; the file is declarative and validated here."""
    entries = json.loads(Path(path).read_text(encoding='utf-8'))['growth']
    for item in entries:
        if item.get('rule') not in RULES:
            raise ValueError(f'registry entry with an unknown rule: {item!r}')
        if item['rule'] == 'G3':
            if not (item.get('alias') and item.get('original')):
                raise ValueError(f'a G3 entry names its alias and its original: {item!r}')
        elif not isinstance(item.get('path'), list) or not item['path']:
            raise ValueError(f'a registry entry names the path it grows: {item!r}')
    return entries


def _where(keys):
    return '$' + ''.join(f'[{key}]' if isinstance(key, int) else f'.{key}' for key in keys)


def _core(schema):
    """A schema without its annotations: what G3(a) compares between an alias and its original."""
    if isinstance(schema, dict):
        return {key: _core(value) for key, value in schema.items() if key not in ANNOTATIONS and not key.startswith('x-kairos-')}
    if isinstance(schema, list):
        return [_core(item) for item in schema]
    return layout(schema)


class Walker:
    """One comparison. `exact` is the mode of a tool: nothing is added unless a grant names it."""

    def __init__(self, label='', exact=False, grants=None, drops=None):
        self.label, self.exact, self.grants, self.drops, self.out = label, exact, grants or {}, drops or {}, []

    def fail(self, rule, keys, message):
        self.out.append(f'{rule} {self.label}{_where(keys)}: {message}')

    def node(self, base, new, keys, kind, direction):
        if isinstance(base, dict):
            if not isinstance(new, dict):
                self.fail('F2', keys, 'was an object')
            else:
                self.mapping(base, new, keys, kind, direction)
        elif isinstance(base, list):
            if not isinstance(new, list) or len(new) != len(base):
                self.fail('F1', keys, 'list changed length')
            else:
                for index, (old, current) in enumerate(zip(base, new)):
                    self.node(old, current, keys + (index,), 'schema', direction)
        elif not same_scalar(base, new):
            self.fail('F2', keys, f'{base!r} became {new!r}')

    def mapping(self, base, new, keys, kind, direction):
        if not base and kind == 'schema' and direction == 'output' and not self.exact:
            return  # an output that was not described (`{}`) gets described: nothing a client relied on is removed
        for key, value in base.items():
            here = keys + (key,)
            if key not in new:
                self.fail('F1', here, 'removed')
                continue
            current = new[key]
            if kind == 'schema' and isinstance(value, list) and isinstance(current, list):
                if key == 'required':
                    self.required(value, current, here, direction)
                    continue
                if key == 'enum':
                    self.enum(value, current, new, here, direction)
                    continue
                if key == 'parameters':
                    self.parameters(value, current, here)
                    continue
            child = 'schema' if kind == 'map' else 'map' if key in MAP_KEYS else 'schema'
            if self.exact and here == ('outputSchema',) and isinstance(value, dict):
                self.exact = False  # G7: the output schema of a tool is compared as an output, it may gain optional properties
                self.node(value, current, here, 'schema', 'output')
                self.exact = True
            else:
                self.node(value, current, here, child, direction)
        for key, value in new.items():
            if key not in base:
                self.added(key, value, new, keys, kind, direction)

    def added(self, key, value, parent, keys, kind, direction):
        here = keys + (key,)
        grant = self.grants.get(here)
        if grant is not None:
            if grant['rule'] == 'G7' and 'result' not in (value.get('required') or []):
                self.fail('G7', here, '`result` must stay required in an output schema')
            return
        if kind == 'schema' and key in ANNOTATIONS and not self.exact:
            return  # G6; in a tool (exact) an annotation is one more key: the registry names it
        if self.exact:
            self.fail('F2', here, 'added, and it is not in the growth registry')
        elif kind == 'map':
            return  # a property, a definition, a response code, a header, a media type, a route or an operation (G1, G2, G4)
        elif key.startswith('x-kairos-'):
            return  # G6
        elif key in OUTPUT_GROWTH and direction == 'output':
            return  # G4: a response gains headers or a media type
        elif key == 'required':
            if value and direction != 'output':
                self.fail('F3', here, 'a new required in an input')
        else:
            self.fail('F3' if direction != 'output' else 'F2', here, 'new constraint or key')

    def required(self, base, new, keys, direction):
        if direction == 'output' and not self.exact:
            lost = [item for item in base if item not in new]
            if lost:
                self.fail('F4', keys, f'{lost} no longer required in an output')
        elif new != base:
            dropped = self.drops.get(keys, ())
            if new != [item for item in base if item not in dropped]:
                self.fail('F3', keys, f'required changed from {base} to {new}')

    def enum(self, base, new, parent, keys, direction):
        if self.exact and keys not in self.grants:
            if new != base:
                self.fail('F1', keys, 'enum changed')
            return
        if direction != 'output' and new[:len(base)] != base:
            self.fail('F3', keys, 'enum values may only be appended at the end of an input')
        if direction == 'output' and any(item not in new for item in base):
            self.fail('F1', keys, 'enum value removed')
        if len(new) > len(base) and direction != 'input' and parent.get(OPEN_ENUM) is not True:
            self.fail('G5', keys, f'an output enum grows only with `{OPEN_ENUM}: true`')

    def parameters(self, base, new, keys):
        identity = lambda item: (item.get('name'), item.get('in'))
        for index, old in enumerate(base):
            if index >= len(new) or identity(new[index]) != identity(old):
                self.fail('F1', keys, f'parameter {identity(old)} removed or moved (new ones go at the end)')
            else:
                self.node(old, new[index], keys + (f'{identity(old)[0]}:{identity(old)[1]}',), 'schema', 'input')
        for item in new[len(base):]:
            if item.get('required') is True:
                self.fail('G2', keys, f'the new parameter {identity(item)} cannot be required')


def root_combinators(contract):
    """F5: `oneOf`, `anyOf` or `allOf` at the root of the `inputSchema` of a tool (the API of Claude rejects them)."""
    return [f'F5 tools[{tool.get("name")}].inputSchema.{keyword}: not allowed at the root of an input schema'
            for tool in contract.get('tools', []) for keyword in COMBINATORS if keyword in tool.get('inputSchema', {})]


def _matches(item, name):
    wanted = item.get('tool', '*')
    return wanted == '*' or wanted == name or (isinstance(wanted, list) and name in wanted)


def _grants(name, registry, new=None):
    """What the registry lets the tool `name` gain. A G3 entry only counts when `new` really has the alias as a property: otherwise it would let the original leave `required` (or a key appear) for nothing."""
    grants, drops, aliases = {}, {}, []
    properties = ((new or {}).get('inputSchema') or {}).get('properties') or {}
    for item in registry or ():
        if not _matches(item, name):
            continue
        if item['rule'] == 'G3':
            alias, original = item['alias'], item['original']
            if alias not in properties:
                continue
            for path in (('inputSchema', 'properties', alias), ('x-kairos-aliases',), ('x-kairos-endpoint', 'args', alias),
                         ('inputSchema', 'properties', original, 'deprecated'), ('inputSchema', 'properties', original, 'description')):  # the last two: G3 (b), checked by `_alias_violations`
                grants[path] = item
            drops.setdefault(('inputSchema', 'required'), set()).add(original)
            aliases.append((alias, original))
        else:
            grants[tuple(item['path'])] = item
    return grants, drops, aliases


def _alias_violations(label, base, new, alias, original):
    """G3 conditions (a), (b), (c) and (e); (d) is the runtime of the two origins, tested with them."""
    found = []
    properties = new.get('inputSchema', {}).get('properties', {})
    old_properties = base.get('inputSchema', {}).get('properties', {})
    if alias not in properties or alias in old_properties:
        return found
    where = f'{label}.alias {alias}->{original}'
    if original not in properties or _core(properties[alias]) != _core(properties[original]):
        found.append(f'G3 {where}: the schema of the alias is not the one of the original (a)')
    elif properties[original].get('deprecated') is not True or alias not in str(properties[original].get('description', '')):
        found.append(f'G3 {where}: the original must be deprecated with a note that names the alias (b)')
    if alias in new.get('inputSchema', {}).get('required', []):
        found.append(f'G3 {where}: the alias cannot be required (c)')
    declared_aliases = new.get('x-kairos-aliases')
    if not isinstance(declared_aliases, dict) or declared_aliases.get(alias) != original:
        found.append(f'G3 {where}: the tool does not declare it in x-kairos-aliases')
    declared = new.get('x-kairos-endpoint')
    if isinstance(declared, dict) and isinstance(declared.get('args'), dict):
        args = declared['args']
        if args.get(alias) is None or args.get(alias) != args.get(original):
            found.append(f'G3 {where}: x-kairos-endpoint.args must send the alias where it sends the original (e)')
    return found


def compare_tool(base, new, registry, label=''):
    grants, drops, aliases = _grants(base.get('name'), registry, new)
    walker = Walker(label or f'tools[{base.get("name")}]', True, grants, drops)
    walker.node(base, new, (), 'schema', 'input')
    for alias, original in aliases:
        walker.out.extend(_alias_violations(walker.label, base, new, alias, original))
    if aliases and new.get('x-kairos-aliases') != dict(aliases) and 'x-kairos-aliases' not in base:
        walker.fail('G3', ('x-kairos-aliases',), f'it declares {new.get("x-kairos-aliases")!r} and the registry has {dict(aliases)!r}: they must be the same')
    if ALIAS_REQUIRED in new and ALIAS_REQUIRED not in base and new[ALIAS_REQUIRED] != base.get('inputSchema', {}).get('required', []):
        walker.fail('G6', (ALIAS_REQUIRED,), f'it must be the `required` list of the base, {base.get("inputSchema", {}).get("required", [])!r}')
    return walker.out


def compare_mcp(base, new, registry):
    found = []
    walker = Walker()
    for key, value in base.items():
        if key not in new:
            found.append(f'F1 $.{key}: removed')
        elif key == 'tools':
            found.extend(_compare_tools(value, new[key], registry))
        elif key == 'result_schemas':
            walker.node(value, new[key], (key,), 'map', 'output')
        else:
            walker.node(value, new[key], (key,), 'schema', 'both')
    return found + walker.out + root_combinators(new)  # a new top-level section (`result_schemas`, `x-kairos-translation`) is not a change of what a client already uses


def _compare_tools(base, new, registry):
    names, current = [tool.get('name') for tool in base], [tool.get('name') for tool in new]
    if len(names) != len(current):
        return [f'G1 $.tools: {len(base)} tools became {len(new)} (no tool is added or removed)']
    if names != current:
        return [f'F6 $.tools: the names or the order changed ({names} -> {current})']
    return [violation for old, tool in zip(base, new) for violation in compare_tool(old, tool, registry)]


def _references(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key == '$ref' and isinstance(child, str) and child.startswith(SCHEMA_REF):
                yield child[len(SCHEMA_REF):]
            else:
                yield from _references(child)
    elif isinstance(value, list):
        for child in value:
            yield from _references(child)


def _operations(contract):
    for path, item in contract.get('paths', {}).items():
        for method, operation in item.items():
            if isinstance(operation, dict):
                yield operation
        yield {'parameters': item.get('parameters', [])}


def component_directions(*contracts):
    """For each component schema: `input` if only requests reach it, `output` if only responses do, `both` if both (or nobody: the stricter rule)."""
    schemas = {}
    for contract in contracts:
        for name, schema in contract.get('components', {}).get('schemas', {}).items():
            schemas.setdefault(name, []).append(schema)
    reached = {'input': set(), 'output': set()}
    for side, parts in (('input', ('parameters', 'requestBody')), ('output', ('responses',))):
        pending = [name for contract in contracts for operation in _operations(contract) for part in parts for name in _references(operation.get(part))]
        while pending:
            name = pending.pop()
            if name not in reached[side]:
                reached[side].add(name)
                pending.extend(ref for schema in schemas.get(name, ()) for ref in _references(schema))
    return {name: 'input' if name in reached['input'] and name not in reached['output'] else 'output' if name in reached['output'] and name not in reached['input'] else 'both' for name in schemas}


def compare_openapi(base, new):
    walker = Walker()
    directions = component_directions(base, new)
    for key, value in base.items():
        if key not in new:
            walker.fail('F1', (key,), 'removed')
        elif key == 'paths':
            _paths(walker, value, new[key])
        elif key == 'components':
            for section, content in value.items():
                if section not in new[key]:
                    walker.fail('F1', (key, section), 'removed')
                elif section == 'schemas':
                    for name, schema in content.items():
                        if name not in new[key][section]:
                            walker.fail('F1', (key, section, name), 'removed')
                        else:
                            walker.node(schema, new[key][section][name], (key, section, name), 'schema', directions.get(name, 'both'))
                else:
                    walker.node(content, new[key][section], (key, section), 'schema', 'both')
            for section, content in new[key].items():
                if section not in value:
                    walker.added(section, content, new[key], (key,), 'schema', 'both')
        else:
            walker.node(value, new[key], (key,), 'schema', 'both')
    for key, value in new.items():
        if key not in base:
            walker.added(key, value, new, (), 'schema', 'both')  # `security`, `servers`, `tags`: a new key of the root is compared like any other
    return walker.out


def _paths(walker, base, new):
    for path, item in base.items():
        if path not in new:
            walker.fail('F1', ('paths', path), 'removed')
            continue
        for method, operation in item.items():
            here = ('paths', path, method)
            if method not in new[path]:
                walker.fail('F1', here, 'removed')
            elif isinstance(operation, dict):
                _operation(walker, operation, new[path][method], here)
            else:
                walker.node(operation, new[path][method], here, 'schema', 'both')
        for method, operation in new[path].items():
            if method not in item and method not in HTTP_METHODS:  # a new operation is G1; the other keys of a route (`parameters`, `servers`, texts) are compared
                walker.added(method, operation, new[path], ('paths', path), 'schema', 'both')


def _operation(walker, base, new, keys):
    for key, value in base.items():
        here = keys + (key,)
        if key not in new:
            walker.fail('F1', here, 'removed')
        elif key == 'parameters' and isinstance(value, list) and isinstance(new[key], list):
            walker.parameters(value, new[key], here)
        elif key == 'requestBody':
            walker.node(value, new[key], here, 'schema', 'input')
        elif key == 'responses':
            walker.node(value, new[key], here, 'map', 'output')
        else:
            walker.node(value, new[key], here, 'schema', 'both')
    for key, value in new.items():
        if key in base:
            continue
        if key == 'parameters':
            walker.parameters([], value, keys + (key,))
        elif key == 'requestBody':
            if isinstance(value, dict) and value.get('required') is True:
                walker.fail('F3', keys + (key,), 'a new request body cannot be required')
        elif key != 'responses':
            walker.added(key, value, new, keys, 'schema', 'both')


def retire(baseline, exported):
    """The baseline with the texts of `RETIRED_BY_CA19` as they are now, only on a route that says it is gone (`deprecated` and a 410)."""
    baseline = copy.deepcopy(baseline)
    for path, status in RETIRED_BY_CA19:
        old, new = (contract['paths'].get(path, {}).get('post', {'responses': {}}) for contract in (baseline, exported))
        if status in old['responses'] and status in new['responses'] and new.get('deprecated') is True and '410' in new['responses']:
            old['responses'][status]['description'] = new['responses'][status]['description']
    return baseline


def compatible(base, new, direction, registry=None):
    """The violations of `new` with respect to `base` (empty = compatible). See the module docstring."""
    if direction == 'openapi':
        return compare_openapi(base, new)
    if direction == 'mcp':
        return compare_mcp(base, new, registry)
    if direction == 'tool':
        return compare_tool(base, new, registry) + root_combinators({'tools': [new]})
    if direction not in ('input', 'output', 'both'):
        raise ValueError(f'unknown direction {direction!r}')
    walker = Walker()
    walker.node(base, new, (), 'schema', direction)
    return walker.out


def tool_differences(base, new, path='$'):
    """Exact comparison of two tool definitions (text modulo layout): any added, removed or changed key is a difference (the internal MCP against kairos-mcp)."""
    if isinstance(base, dict) and isinstance(new, dict):
        found = [f'{path}.{key}: added' for key in new if key not in base] + [f'{path}.{key}: removed' for key in base if key not in new]
        for key in base:
            if key in new:
                found.extend(tool_differences(base[key], new[key], f'{path}.{key}'))
        return found
    if isinstance(base, list) and isinstance(new, list):
        if len(base) != len(new):
            return [f'{path}: list changed length']
        return [item for index, (old, current) in enumerate(zip(base, new)) for item in tool_differences(old, current, f'{path}[{index}]')]
    return [] if layout(base) == layout(new) and type(base) is type(new) else [f'{path}: {base!r} became {new!r}']
