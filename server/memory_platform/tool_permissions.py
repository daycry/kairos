"""Which project permission each MCP tool asks of the server (T-23, advance): `docs/contracts/mcp-tool-permissions.json`.

NOT IMPORTED BY THE APPLICATION: `scripts/export-contracts.py` writes the contract and `tests/test_tool_permissions.py` checks it. The permissions are READ FROM THE CODE, never
listed by hand: the tool functions of `mcp.py`, `agent_tools.py`, `extended_tools.py` and `corpus_answer_tools.py` are parsed, the store method each one calls is found
(`stored('x')`, `call('x')`, `service.x`, `store.x`, `retrieval.x`) and the literal permission of every `_require(c, actor, project, '<permission>')` and
`require_permission(actor, project, '<permission>')` reachable from it (following the calls between methods of the application) is collected. A static analysis
over-approximates: it cannot tell which of the permissions of a method are demanded always and which only for some arguments. That classification is `SHAPE`, the only
hand-written part, and `build()` refuses a tool whose `SHAPE` names a permission the code never asks, or whose code asks one that `SHAPE` does not classify as conditional or
probed: the declared set must equal the extracted one.

Entry of the contract, per tool:
  `scope`: `project` (the permission is checked on the project(s) of the call), `resource` (the project is the one of the receipt or job named by the call), `none` (no
           project permission: the tool answers from the credential alone).
  `requires`: permissions that EVERY successful call needs on each project it touches (`admin` on the project also satisfies any of them, as the resolver does).
  `conditional`: `{permission, when}`: needed only when `when` holds; otherwise the call succeeds without it.
  `probed`: permissions the call looks at without demanding them (the answer reports them; a call without them still succeeds).
"""
import ast
import functools
import json
from pathlib import Path

SCHEMA = 'kairos/mcp-tool-permissions/v1'
PACKAGE = Path(__file__).resolve().parent
TOOL_MODULES = {'mcp': 'Store', 'agent_tools': 'AgentStore', 'extended_tools': 'ExtendedStore', 'corpus_answer_tools': 'CorpusAnswers'}
# Where the object a tool module calls lives: the variable it holds -> the modules whose classes answer for it.
IMPLEMENTATION = {
    'Store': ['store', 'store_auth', 'store_access', 'store_ingest', 'store_documents', 'store_graph', 'store_jobs', 'store_vectors'],
    'AgentStore': ['agent_store'], 'ExtendedStore': ['extended_store'], 'CorpusAnswers': ['corpus_answers'], 'Retrieval': ['retrieval'],
}
OBJECTS = {'store': 'Store', 'retrieval': 'Retrieval'}  # `service` is the class of the module (TOOL_MODULES)
PERMISSION_CALLS = {'_require', 'require_permission'}
CALLERS = {'stored', 'call'}

# The classification the code cannot give (see the docstring). Anything not listed has `requires` = every extracted permission and `scope: project`.
SHAPE = {
    'projects': {'scope': 'none'},
    'important_workflow': {'scope': 'none'},
    'remember': {'conditional': {'validate': 'the event payload has validation_status=validated, or it replaces or withdraws an item that is validated'}},
    'observation_add': {'conditional': {'validate': 'the event payload has validation_status=validated'}},
    'observation_record_event': {'conditional': {'validate': 'the event payload has validation_status=validated, or it replaces or withdraws an item that is validated'}},
    'capture_policy': {'probed': ['write']},
    **{name: {'probed': ['admin']} for name in ('team_brief', 'team_search', 'team_work_read')},  # whoever administers sees the names of the credentials of the others; the rest read the same without them
    'event_status': {'conditional': {'write': 'project_id is given (the receipt is read with the project, which asks for read and write); without it the project is the one of the receipt'}},
    'revoke_document': {'conditional': {'validate': 'the document being withdrawn is validated'}},
    'observation_generation_status': {'scope': 'resource'},
}


@functools.lru_cache(maxsize=256)
def _parse(text):
    return ast.parse(text)


def _tree(read, module):
    return _parse(read(module))


def default_read(module):
    return (PACKAGE / (module + '.py')).read_text(encoding='utf-8')


def _methods(read, modules):
    """name -> [FunctionDef] of every function defined inside a class of `modules`."""
    found = {}
    for module in modules:
        for node in ast.walk(_tree(read, module)):
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        found.setdefault(item.name, []).append(item)
    return found


def _names(node):
    """Every attribute the code mentions as `x.name` (a method of the application is always reached through an object), called or only referenced (`asyncio.to_thread(self.store.search_items, ...)` calls through a reference)."""
    for item in ast.walk(node):
        if isinstance(item, ast.Attribute):
            yield item.attr


def _literal(call):
    last = call.args[-1] if call.args else None
    return last.value if isinstance(last, ast.Constant) and isinstance(last.value, str) else None


def _asked(function):
    """The literal permissions this function asks directly: `_require(c, actor, p, 'x')` or a reference to it passed with its arguments (`to_thread(store.require_permission, actor, p, 'x')`)."""
    for call in ast.walk(function):
        if isinstance(call, ast.Call):
            func = call.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, 'id', '')
            referenced = any(isinstance(arg, ast.Attribute) and arg.attr in PERMISSION_CALLS for arg in call.args)
            if name in PERMISSION_CALLS or referenced:
                if (literal := _literal(call)) is not None:
                    yield literal


def _permissions(function, index, seen):
    """Every literal permission asked by `function` or by any application method it mentions."""
    if id(function) in seen:
        return set()
    seen.add(id(function))
    found = set(_asked(function))
    for name in set(_names(function)):
        for target in index.get(name, ()):
            found |= _permissions(target, index, seen)
    return found


def _tool_targets(function, default_class):
    """(class, method) pairs a tool function calls or hands to another function."""
    pairs = set()
    for item in ast.walk(function):
        if isinstance(item, ast.Call) and isinstance(item.func, ast.Name) and item.func.id in CALLERS and item.args and isinstance(item.args[0], ast.Constant):
            pairs.add((default_class, item.args[0].value))
        elif isinstance(item, ast.Attribute) and isinstance(item.value, ast.Name):
            if item.value.id == 'service':
                pairs.add((default_class, item.attr))
            elif item.value.id in OBJECTS:
                pairs.add((OBJECTS[item.value.id], item.attr))
    return pairs


def extract(read=default_read):
    """tool name -> sorted list of the permissions its code can ask, read from the source returned by `read(module)`."""
    every = sorted({module for modules in IMPLEMENTATION.values() for module in modules})
    index = _methods(read, every)
    groups = {cls: _methods(read, modules) for cls, modules in IMPLEMENTATION.items()}
    result = {}
    for module, default_class in TOOL_MODULES.items():
        for node in ast.walk(_tree(read, module)):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            names = [keyword.value.value for decorator in node.decorator_list if isinstance(decorator, ast.Call) and getattr(decorator.func, 'attr', '') == 'tool'
                     for keyword in decorator.keywords if keyword.arg == 'name' and isinstance(keyword.value, ast.Constant)]
            for name in names:
                found = set()
                for cls, method in _tool_targets(node, default_class):
                    scope = groups[cls]
                    if method not in scope:
                        raise SystemExit('tool %s calls %s.%s, which is not defined' % (name, cls, method))
                    for target in scope[method]:
                        found |= _permissions(target, index, set())
                result[name] = sorted(found)
    return result


def build(read=default_read):
    """The contract: raises SystemExit if SHAPE and the code disagree."""
    extracted = extract(read)
    tools, problems = {}, []
    for name in sorted(extracted):
        shape, asked = SHAPE.get(name, {}), set(extracted[name])
        conditional, probed = shape.get('conditional', {}), list(shape.get('probed', []))
        declared = set(conditional) | set(probed)
        if not declared <= asked:
            problems.append('%s: SHAPE names %s, which the code never asks' % (name, sorted(declared - asked)))
        requires = sorted(asked - declared)
        scope = shape.get('scope', 'project')
        if scope == 'none' and asked:
            problems.append('%s: scope none, but the code asks %s' % (name, sorted(asked)))
        if scope != 'none' and not requires:
            problems.append('%s: the code asks no permission that is always required' % name)
        tools[name] = {'scope': scope, 'requires': requires, 'conditional': [{'permission': p, 'when': conditional[p]} for p in sorted(conditional)], 'probed': sorted(probed)}
    if problems:
        raise SystemExit('Tool permissions: ' + '; '.join(problems))
    return {'schema': SCHEMA, 'tools': tools}


def dumps(value):
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + '\n'
