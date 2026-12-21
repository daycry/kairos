"""Audit production imports and network entry points, including aliased imports."""
import ast
from collections import Counter
from pathlib import Path
import unittest


SERVER = Path(__file__).resolve().parents[2]
# Count uses too, so another client inside a grandfathered module needs review.
ALLOWED = {
    'memory_platform/providers.py': ['import httpx', 'httpx.AsyncClient'],  # internal Ollama embeddings/chat
    'memory_platform/probe.py': ['import httpx', 'httpx.Client'],  # operator's synthetic /v1 probe
    'memory_platform/worker.py': ['import socket', 'socket.gethostname'],  # worker identity only
    'memory_platform/egress.py': ['import httpx', 'httpx.AsyncClient', 'httpx.Response', 'httpx.Timeout'],  # outbound factory
    'memory_platform/egress_proxy.py': ['asyncio.open_connection', 'import socket'],  # pinned CONNECT
}
NETWORK = {'requests', 'httpx', 'httpcore', 'aiohttp', 'urllib3', 'urllib', 'http.client',
           'socket', 'socketserver', 'websockets', 'websocket', 'pycurl', 'httplib2', 'httpx_ws'}
DIAL = {'open_connection', 'create_connection', 'connect_tcp', 'sock_connect', 'create_datagram_endpoint'}


CONSUMERS = {'memory_platform/oidc.py', 'memory_platform/oauth_clients.py'}


def uses(path, source):
    tree = ast.parse(source)
    aliases = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for item in node.names:
                if isinstance(node, ast.ImportFrom):
                    name = '.'.join(filter(None, (node.module, item.name)))
                    aliases[item.asname or item.name] = name
                else:
                    name = item.name
                    aliases[item.asname or name.split('.')[0]] = name if item.asname else name.split('.')[0]
                if 'egress' in name.split('.') and path not in CONSUMERS:
                    yield name
                if name == 'urllib.parse' or name.startswith('urllib.parse.'):
                    continue
                if any(name == root or name.startswith(root + '.') for root in NETWORK):
                    yield 'import ' + name
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = ast.unparse(node.func)
            root, _, rest = func.partition('.')
            name = aliases.get(root, root) + ('.' + rest if rest else '')
            if name.startswith(('httpx.', 'socket.')) or name.split('.')[-1] in DIAL:
                yield name
            if func in ('__import__', 'importlib.import_module') and node.args and isinstance(node.args[0], ast.Constant):
                if str(node.args[0].value).split('.')[0] in NETWORK:
                    yield node.args[0].value


def check(path, source):
    expected = ALLOWED.get(path, [])
    actual = Counter(uses(path, source))
    if actual != Counter(expected):
        raise AssertionError(f'{path}: unexpected network inventory {actual}')


class StaticTests(unittest.TestCase):
    def test_server(self):
        for path in SERVER.rglob('*.py'):
            relative = path.relative_to(SERVER)
            if 'tests' not in relative.parts:
                with self.subTest(path=relative):
                    check(relative.as_posix(), path.read_text(encoding='utf-8-sig'))
        for path in ALLOWED:
            self.assertTrue((SERVER / path).is_file(), path)

    def test_consumers_use_the_factory(self):
        for path in CONSUMERS:
            check(path, 'from . import egress; egress.client()')

    def test_new_client_is_red(self):
        for source in ('import httpx as h; h.AsyncClient()', 'from requests import get', 'import aiohttp',
                       'from urllib import request', 'from http import client', 'import socket as s; s.socket()',
                       'from asyncio import open_connection as dial; dial()', 'import urllib3',
                       'from . import egress; egress.client()', 'from .egress import client as new; new()'):
            with self.subTest(source=source), self.assertRaises(AssertionError):
                check('memory_platform/new.py', source)
        with self.assertRaises(AssertionError):
            check('memory_platform/providers.py', 'import httpx; httpx.AsyncClient(); httpx.Client()')
