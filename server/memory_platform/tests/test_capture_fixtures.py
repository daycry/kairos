"""Original client events, ingestion checks and isolated PostgreSQL replay."""
import hashlib
import json
import unittest
from unittest.mock import MagicMock, Mock, patch

import httpx
from fastapi import FastAPI

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.errors import MemoryError
from memory_platform.models import Event
from memory_platform.store import Store
from memory_platform.store_ingest import JOURNAL_LISTS, JOURNAL_RECORDS, JOURNAL_TEXTS
from memory_platform.tests.capture_fixtures import FOLDER, call, golden_events, rpc, session_fingerprint
from memory_platform.tests.chain_harness import ChainClient


class CaptureFixtureTests(unittest.TestCase):
    def test_original_events_are_accepted_by_ingest(self):
        # Supply the database read results only. Exercise the original payload, including
        # its fingerprint, structured schema, privacy checks, version and fact evidence.
        store = MagicMock()
        store._validate_facts = Store._validate_facts.__get__(store)
        store._jobs.return_value = []
        connection = store.transaction.return_value.__enter__.return_value
        current = {}
        for event in golden_events():
            with self.subTest(event=event['event_id']):
                connection.execute.return_value.fetchone.side_effect = [
                    None, {'policy': {'capture_mode': 'summary'}}, current.get(event['item_id'])]
                receipt = Store.ingest_event(store, {}, Event.model_validate(event))
                self.assertEqual(receipt['status'], 'accepted')
                self.assertEqual(receipt['event_id'], event['event_id'])
                # The columns of the row that the ingestion reads: the whole row in PostgreSQL.
                current[event['item_id']] = {'version': receipt['version'], 'deleted': event['event_type'] == 'delete',
                                             'archived_at': None, 'payload': event['payload'], 'canonical_hash': 'a' * 64}

    def test_pinned_corpus(self):
        index = json.loads((FOLDER / 'index.json').read_bytes())
        self.assertEqual(index['repo'], 'daycry/kairos-mem')
        self.assertEqual(index['commit'], 'afaed13460a7112eaa218f1cfc1536e0ee4bdd55')
        self.assertEqual(index['path'], 'contracts/events/v1/')
        self.assertEqual(set(index['sha256']), {p.name for p in FOLDER.iterdir()} - {'index.json'})
        self.assertEqual(len(index['sha256']), 7)
        for name, expected in index['sha256'].items():
            self.assertEqual(hashlib.sha256((FOLDER / name).read_bytes()).hexdigest(), expected)
        for event in golden_events():
            payload = event['payload']
            if 'source' in payload:
                self.assertEqual(hashlib.sha256(payload['content'].encode()).hexdigest(), payload['source']['sha256'])

    def test_the_full_session_carries_every_field_that_the_server_takes(self):
        # What the client sends today against the closed list of the server: a field that only one of the two knows shows here.
        bodies = [json.loads(event['payload']['content']) for event in golden_events() if event['session_id'] == 'ses-golden-2']
        self.assertEqual(len(bodies), 1)
        self.assertEqual(bodies[0].keys(), {'turnos'} | JOURNAL_TEXTS | JOURNAL_LISTS | JOURNAL_RECORDS.keys())
        self.assertEqual({name: set(bodies[0][name][0]) for name in JOURNAL_RECORDS}, JOURNAL_RECORDS)

    def test_remember_forwards_original_events_unchanged(self):
        received = []

        def upstream(request):
            if request.url.path == '/v1/events':
                received.append(json.loads(request.content))
                return httpx.Response(202, json={'status': 'accepted'})
            return httpx.Response(200, json={})

        events = list(golden_events())
        with ChainClient(FastAPI(), transport=httpx.MockTransport(upstream)) as client:
            for event in events:
                result = rpc(client, 'synthetic', 'tools/call', {'name': 'remember', 'arguments': {'event': event}})
                self.assertFalse(result.get('isError'), result)
        self.assertEqual(received, events)

    def test_journal_does_not_allow_modified_or_raw_input(self):
        for change in ('content', 'hook', 'raw'):
            event = next(golden_events())
            if change == 'hook':
                event['capture']['hook_event'] = 'Stop'
            elif change == 'content':
                event['payload']['title'] += ' modified'
            else:
                body = json.loads(event['payload']['content'])
                body['ficheros_tocados'][0]['input'] = 'raw'
                event['payload']['content'] = json.dumps(body)
                event['capture']['fingerprint'] = session_fingerprint(event)
            with self.subTest(change=change), self.assertRaises(MemoryError) as error:
                Store.ingest_event(Mock(), {}, Event.model_validate(event))
            self.assertEqual(error.exception.code, 'invalid_capture_summary' if change == 'raw' else 'invalid_capture_fingerprint')

    def test_postgres_accepts_and_replays_every_version_once(self):
        from memory_platform.app import create_app
        from memory_platform.config import Settings
        from memory_platform.tests.test_store import create_core

        store, admin, project = create_core()
        token = store.create_key(admin, {'name': 'Golden events', 'project_ids': [project], 'scopes': ['read', 'write']})['token']
        with ChainClient(create_app(Settings(store.dsn), store=store)) as client:
            for event in golden_events(project):
                receipt = call(client, token, 'remember', event=event)
                self.assertEqual(receipt['status'], 'accepted')
                for key in ('event_id', 'item_id', 'version'):
                    self.assertEqual(receipt[key], event[key])
                self.assertEqual(call(client, token, 'remember', event=event), receipt)
        with store.transaction() as c:
            rows = c.execute('SELECT version,deleted FROM memory.memory_items WHERE project_id=%s ORDER BY version', (project,)).fetchall()
            self.assertEqual([(r['version'], r['deleted']) for r in rows], [(1, False), (1, False), (3, True)])
            self.assertEqual(c.execute('SELECT count(*) AS n FROM memory.events WHERE project_id=%s', (project,)).fetchone()['n'], 5)

    def test_lifecycle_replays_the_same_id_and_detects_duplicate_or_private_storage(self):
        from memory_platform.tests import lifecycle_probe as probe

        from memory_platform.tests.capture_fixtures import synthetic_capture

        with self.assertRaises(MemoryError) as error:
            Store.ingest_event(Mock(), {}, Event.model_validate(synthetic_capture('fixture', probe.RAW, mode='full')))
        self.assertEqual(error.exception.code, 'invalid_private_block')
        capture = probe.lifecycle_capture('fixture')
        receipt = {'event_id': capture['event_id'], 'capture_hash': capture['capture']['fingerprint']}
        with patch.object(probe, 'call', side_effect=[None, receipt, {'complete': True, 'receipt': receipt}]) as send:
            probe.replay(None, 'key', capture)
        self.assertEqual([c.args[2] for c in send.call_args_list], ['remember', 'remember', 'event_status'])
        self.assertEqual(send.call_args_list[0], send.call_args_list[1])
        rows = [{'body': capture}]
        probe.persisted_capture(rows)
        with self.assertRaisesRegex(AssertionError, 'duplicate'):
            probe.persisted_capture(rows * 2)
        capture['payload']['content'] += 'PRIVATE-HIDDEN'
        with self.assertRaisesRegex(AssertionError, 'private'):
            probe.persisted_capture(rows)
