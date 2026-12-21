"""Integrity of the vendored capture corpus, independent of PostgreSQL."""
import hashlib
import json
import unittest

import httpx
from fastapi import FastAPI

from memory_platform.models import Event
from memory_platform.tests.capture_fixtures import FOLDER, captures, rpc
from memory_platform.tests.chain_harness import ChainClient


class CaptureFixtureTests(unittest.TestCase):
    def test_index_covers_every_capture_and_pins_its_source(self):
        index = json.loads((FOLDER / 'index.json').read_bytes())
        self.assertEqual(set(index), {'chain-limits.json', 'lifecycle.json', 'redaction.json'})
        self.assertEqual(set(index), {p.name for p in FOLDER.glob('*.json')} - {'index.json'})
        for name, metadata in index.items():
            with self.subTest(name=name):
                for row in captures(name, 'isolated'):
                    payload = row['event']['payload']
                    self.assertEqual(hashlib.sha256(payload['content'].encode()).hexdigest(), payload['source']['sha256'])
                self.assertRegex(metadata['commit'], r'^[0-9a-f]{40}$')
                self.assertEqual(metadata['sha256'], hashlib.sha256((FOLDER / name).read_bytes()).hexdigest())

    def test_remember_forwards_every_golden_event_to_the_api(self):
        received = []

        def upstream(request):
            if request.url.path == '/v1/events':
                received.append(json.loads(request.content))
                return httpx.Response(202, json={'status': 'accepted'})
            return httpx.Response(200, json={})

        with ChainClient(FastAPI(), transport=httpx.MockTransport(upstream)) as client:
            for name in json.loads((FOLDER / 'index.json').read_bytes()):
                for row in json.loads((FOLDER / name).read_bytes()):
                    with self.subTest(case=row['id']):
                        event = row['event']
                        result = rpc(client, 'synthetic', 'tools/call', {'name': 'remember', 'arguments': {'event': event}})
                        self.assertFalse(result.get('isError'), result)
                        self.assertEqual(received.pop(), event)
                        Event.model_validate(event)
