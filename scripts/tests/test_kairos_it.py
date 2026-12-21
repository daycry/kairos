"""Exercise the vendorable CLI over loopback, without a stack."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest


ROOT = Path(__file__).resolve().parents[2]
TOKEN = 'mp_synthetic-private-value'
PROJECT = 'kairos-ci'


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, status=200):
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        if self.path != '/v1/auth/me' or self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            return self.reply({}, 401)
        scopes = ['read', 'write']
        self.reply({'actor': {'id': 'fixture'}, 'key': {'project_ids': [PROJECT], 'scopes': scopes},
                    'capabilities': {'projects': {PROJECT: {'permissions': scopes}}, 'features': {'observation_state': True}}})

    def do_POST(self):
        if self.path != '/mcp/' or self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            return self.reply({}, 401)
        req = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if req['method'] == 'initialize':
            result = {'capabilities': {'tools': {}}}
        elif req['method'] == 'tools/list':
            tools = json.loads((ROOT / 'docs/contracts/kairos-mcp.json').read_text(encoding='utf-8'))['tools']
            if self.server.failure == 'tools/list':
                tools[0]['inputSchema'] = {}
            if self.server.failure == 'order':
                tools.reverse()
            result = {'tools': tools}
        else:
            name, args = req['params']['name'], req['params']['arguments']
            if self.server.failure == name:
                return self.reply({'error': TOKEN}, 500)
            data = self.tool(name, args)
            result = {'content': [{'type': 'text', 'text': json.dumps(data)}]}
        self.reply({'jsonrpc': '2.0', 'id': req['id'], 'result': result})

    def tool(self, name, args):
        if name == 'remember':
            self.server.event = args['event']
        event = self.server.event
        item = event['item_id']
        receipt = {'event_id': event['event_id'], 'item_id': item, 'status': 'accepted'}
        if name == 'remember' and event['project_id'] == PROJECT:
            return receipt
        if name == 'event_status' and args == {'project_id': PROJECT, 'event_id': event['event_id']}:
            self.server.polls += 1
            done = self.server.polls > 1
            return {'receipt': receipt, 'complete': done, 'jobs': [{'state': 'succeeded' if done else 'pending'}]}
        if name in ('search', 'context') and args['project_ids'] == [PROJECT] and args['q'] == event['payload']['title']:
            return {'items': [{'project_id': PROJECT, 'item_id': item}], 'context': event['payload']['content']}
        if name == 'get_observations' and args['project_id'] == PROJECT and args['ids'] == [item] and args['include_state']:
            return {'states': [{'id': item, 'state': 'live', 'version': 1}],
                    'items': [{'id': item, **event['payload']}] if args['include_content'] else []}
        return {}


class ContractTests(unittest.TestCase):
    def exercise(self, failure=None):
        with HTTPServer(('127.0.0.1', 0), Peer) as server, tempfile.NamedTemporaryFile(delete=False) as key:
            key.write((TOKEN + '\n').encode())
            key.close()
            self.addCleanup(Path(key.name).unlink)
            server.failure = failure
            server.polls = 0 if not failure else 1
            thread = threading.Thread(target=server.serve_forever, args=(0.05,))
            thread.start()
            try:
                result = subprocess.run([sys.executable, str(ROOT / 'scripts/kairos-it.py'), '--base-url',
                                         f'http://127.0.0.1:{server.server_port}', '--credential-file', key.name,
                                         '--project', PROJECT], capture_output=True, text=True, timeout=15)
            finally:
                server.shutdown()
                thread.join()
            if not failure:
                self.assertEqual(server.polls, 2)
        self.assertNotIn(TOKEN, result.stdout + result.stderr)
        return result

    def test_order_is_part_of_the_contract(self):
        result = self.exercise('order')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)['failed'], 'tools/list')

    def test_remote_plaintext_is_rejected_before_credentials(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/kairos-it.py'), '--base-url',
                                 'http://localhost.example.org', '--credential-file', 'missing.key',
                                 '--project', PROJECT], capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout)['failed'], 'base-url')

    def test_round_trip(self):
        result = self.exercise()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report, summary = result.stdout.splitlines()
        checks = json.loads(report)['checks']
        self.assertTrue(all(checks.values()))
        self.assertTrue({'remember', 'event_status', 'search', 'context', 'get_observations/state',
                         'get_observations/content', 'tools/list', 'capabilities', '/v1/auth/me'} <= checks.keys())
        self.assertEqual(summary, f'OK {len(checks)} comprobaciones')

    def test_failure_names_the_check_without_echoing_the_peer(self):
        for failure in ('search', 'tools/list'):
            with self.subTest(failure=failure):
                result = self.exercise(failure)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(json.loads(result.stdout)['failed'], failure)
                self.assertNotIn('OK ', result.stdout)
