"""Golden full capture through kairos-mcp, the server and isolated PostgreSQL."""
import asyncio
import hashlib
import json
import os
from unittest.mock import Mock, AsyncMock

from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.tests.capture_fixtures import call, captures, rpc
from memory_platform.tests.chain_harness import ChainClient
from memory_platform.tests.test_store import create_core, event
from memory_platform.worker import Worker


REQUIRED = {'projects', 'search', 'details', 'context', 'timeline', 'remember', 'event_status',
            'publish_document', 'document_status', 'document_manifest', 'revoke_document'}


def run():
    store, actor, project = create_core()
    store.embedding_enabled=True
    store.set_policy(actor, project, {'capture_mode': 'full', 'temporal_projection': False})
    settings=Settings(os.environ['MEMORY_TEST_DSN'],embed_enabled=True)
    providers={'embed':Mock(embed=AsyncMock(return_value={'embedding':[1.0,0.0,0.0],'model':settings.embedding_model})),
               'extract':Mock(extract=AsyncMock())}
    worker=Worker(store,settings,providers)
    seed=event(project,generate=False,payload={'title':'Árbol: "índice" 🌳','content':'Useful correction for Árbol índice','tags':['nota:uno,dos']})
    control=store.ingest_event(actor,seed)
    assert len(control['jobs'])==1 and asyncio.run(worker.run_once())
    assert store.get_job(actor,control['jobs'][0])['state']=='succeeded'
    baseline=providers['embed'].embed.await_count+providers['extract'].extract.await_count
    assert baseline==1
    key = store.create_key(actor, {'name': 'Owned lifecycle probe', 'project_ids': [project], 'scopes': ['read', 'write']})['token']
    import kairos_mcp
    capture = captures('lifecycle.json', project)[0]['event']
    with ChainClient(create_app(settings, store=store)) as client:
        info = rpc(client, key, 'initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                                               'clientInfo': {'name': 'lifecycle-probe', 'version': '1'}})
        assert info['serverInfo']['version'] == kairos_mcp.__version__
        names = {tool['name'] for tool in rpc(client, key, 'tools/list', {})['tools']}
        assert len(names) == 34 and REQUIRED <= names
        assert project in [row['id'] for row in call(client, key, 'projects')['projects']]
        assert call(client, key, 'capture_policy', project_id=project)['capture_mode'] == 'full'
        # Discard the acknowledgement and recover it from the server by event ID.
        call(client, key, 'remember', event=capture)
        status = call(client, key, 'event_status', project_id=project, event_id=capture['event_id'])
        assert status['complete'] and status['receipt']['capture_hash'] == capture['capture']['fingerprint']
        assert status['receipt']['event_id'] == capture['event_id']
    with store.transaction() as c:
        events = c.execute("SELECT body, receipt FROM memory.events WHERE project_id=%s AND body->>'agent_id'='codex'", (project,)).fetchall()
    assert len(events) == 1, 'Lost acknowledgement must not duplicate ingestion'
    body = events[0]['body']
    assert body['payload']['tags'] == ['runtime:codex', 'capture:full', 'tool:bash']
    assert '\u00c1rbol' in body['payload']['content']
    assert 'PRIVATE-HIDDEN' not in body['payload']['content']
    assert hashlib.sha256(body['payload']['content'].encode()).hexdigest() == body['payload']['source']['sha256']
    saved = store.get_item(actor, project, body['item_id'])
    assert saved['tags'] == body['payload']['tags']
    assert saved['version'] == 1
    assert not asyncio.run(worker.run_once())
    measured=providers['embed'].embed.await_count+providers['extract'].extract.await_count-baseline
    assert measured==0
    print('KAIROS_LIFECYCLE_RESULT ' + json.dumps({'passed': True, 'database': 'PostgreSQL', 'golden_capture': True,
          'kairos_mcp': True, 'persisted_events': 1, 'lost_ack_reconciled': True, 'provider_calls': measured,
          'control_provider_calls': baseline, 'tools': len(names)}, sort_keys=True), flush=True)
