"""Audit production imports and network entry points, including aliased imports."""
import ast
from collections import Counter
from pathlib import Path
import unittest


SERVER = Path(__file__).resolve().parents[2]
# Count uses too, so another client inside a grandfathered module needs review.
ALLOWED = {
    'memory_platform/admin.py': ['import subprocess', 'subprocess.run:pg_restore'],
    'memory_platform/backup.py': [
        'import subprocess', 'subprocess.Popen:pg_dump', 'subprocess.Popen:age', 'subprocess.run:pg_dump',
        'subprocess.PIPE', 'subprocess.PIPE', 'subprocess.DEVNULL', 'subprocess.SubprocessError', 'subprocess.CalledProcessError()',
    ],
    'memory_platform/offsite.py': [
        'import subprocess', 'subprocess.run:rclone', 'subprocess.Popen:rclone',
        *(['subprocess.DEVNULL'] * 5), *(['subprocess.PIPE'] * 2), *(['subprocess.SubprocessError'] * 2),
    ],
    'memory_platform/providers.py': ['import httpx', 'httpx.AsyncClient()', 'httpx.TimeoutException', 'httpx.TransportError'],  # internal Ollama embeddings/chat
    'memory_platform/probe.py': ['import httpx', 'httpx.Client()'],  # operator's synthetic /v1 probe
    'memory_platform/worker.py': ['import socket', 'socket.gethostname()'],  # worker identity only
    'memory_platform/egress.py': ['import httpx', 'httpx.AsyncClient()', 'httpx.Response()', 'httpx.Timeout()', 'httpx.AsyncHTTPTransport'],  # outbound factory
    'memory_platform/egress_proxy.py': ['asyncio.open_connection()', 'import socket', 'socket.SOCK_STREAM'],  # pinned CONNECT
}
NETWORK = {'requests', 'httpx', 'httpcore', 'aiohttp', 'urllib3', 'urllib', 'http.client',
           'socket', 'socketserver', 'websockets', 'websocket', 'pycurl', 'httplib2', 'httpx_ws',
           'subprocess', 'smtplib', 'ftplib', 'telnetlib', 'os.system', 'os.popen', 'jwt.PyJWKClient',
           'jwt.jwks_client'}
DIAL = {'open_connection', 'create_connection', 'connect_tcp', 'sock_connect', 'create_datagram_endpoint',
        'create_subprocess_exec', 'create_subprocess_shell'}


CONSUMERS = {'memory_platform/oidc.py', 'memory_platform/oauth_clients.py'}


def restricted(name):
    if name == 'urllib.parse' or name.startswith('urllib.parse.'):
        return False
    return any(name == root or name.startswith(root + '.') for root in NETWORK)


def qualified(node, aliases):
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return qualified(node.value, aliases) + '.' + node.attr
    return ''


def literal_string(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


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
                if restricted(name):
                    yield 'import ' + name

    # Inspect references too: passing a module to getattr or saving a constructor
    # in a variable must not bypass the per-file symbol inventory.
    bases = {node.value for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    calls = {node.func: node for node in ast.walk(tree) if isinstance(node, ast.Call)}
    for node in ast.walk(tree):
        if node in bases or not isinstance(node, (ast.Name, ast.Attribute)) or not isinstance(node.ctx, ast.Load):
            continue
        name = qualified(node, aliases)
        call = calls.get(node)
        if name in ('__import__', 'builtins.__import__', 'importlib.import_module'):
            module = None
            if call:
                arg = call.args[0] if call.args else next((kw.value for kw in call.keywords if kw.arg == 'name'), None)
                module = literal_string(arg)
            if not module or restricted(module) or module in ('jwt', 'os', 'importlib', 'asyncio', 'http', 'builtins'):
                yield 'dynamic import'
        elif name == 'getattr' and call and len(call.args) >= 2:
            module = qualified(call.args[0], aliases)
            symbol = literal_string(call.args[1])
            if module in ('importlib', 'asyncio', 'builtins') or (module == 'os' and symbol in (None, 'system', 'popen')):
                yield 'dynamic access to ' + module
        elif name in ('subprocess.run', 'subprocess.Popen') and call:
            argv = call.args[0] if call.args else None
            if isinstance(argv, (ast.List, ast.Tuple)) and argv.elts and isinstance(argv.elts[0], ast.Constant):
                name += ':' + str(argv.elts[0].value)
            yield name
        elif restricted(name) or name.split('.')[-1] in DIAL:
            yield name + ('()' if call else '')
        elif name == 'jwt' or name.endswith('.PyJWKClient'):
            # PyJWKClient uses urllib internally. Fetch OIDC keys via egress.client().
            yield name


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

    def test_indirect_egress_is_red(self):
        for source in (
            'import subprocess; subprocess.run(["curl", "x"])',
            'from subprocess import Popen as spawn; spawn(["curl"])',
            'import os as o; o.system("curl x")', 'from os import popen as p; p("curl x")',
            'import importlib; importlib.import_module("ht" + "tpx")',
            'from importlib import import_module as load; load(name=module)',
            'import os; getattr(os, "system")("curl x")',
            'import importlib; getattr(importlib, "import_module")(module)',
            'import asyncio; asyncio.create_subprocess_exec("curl", "x")',
            '__import__(module)', 'import importlib as lib; lib.import_module("http.client")',
            'import smtplib; smtplib.SMTP("h")', 'import ftplib', 'import telnetlib',
            'import socket; socket.create_connection(addr)', 'import jwt; jwt.PyJWKClient(url)',
            'from jwt import PyJWKClient as keys; keys(url)', 'import jwt as j; getattr(j, "PyJWKClient")(url)',
        ):
            with self.subTest(source=source), self.assertRaises(AssertionError):
                check('memory_platform/new.py', source)

    def test_allowed_modules_cannot_add_or_replace_clients(self):
        for module, source in (
            ('providers', 'getattr(httpx, "Client")()'),
            ('providers', 'factory = httpx.Client; factory()'),
            ('providers', 'h = httpx; h.Client()'),
            ('worker', 'getattr(socket, "socket")()'),
            ('egress_proxy', 'dial = socket.socket; dial()'),
            ('admin', 'subprocess.run(["curl", "x"])'),
        ):
            path = f'memory_platform/{module}.py'
            original = (SERVER / path).read_text(encoding='utf-8-sig')
            with self.subTest(module=module, source=source), self.assertRaises(AssertionError):
                check(path, original + '\n' + source)
        path = 'memory_platform/providers.py'
        with self.assertRaises(AssertionError):
            check(path, 'import httpx; new = httpx.AsyncClient; new(); new(); httpx.TimeoutException; httpx.TransportError')
        path = 'memory_platform/admin.py'
        with self.assertRaises(AssertionError):
            check(path, (SERVER / path).read_text(encoding='utf-8-sig').replace("'pg_restore'", "'curl'"))
