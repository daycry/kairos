"""Replay client captures in isolated projects without a client installation."""
import hashlib
import json
from pathlib import Path
from uuid import UUID, uuid5

from memory_platform.store import digest
from memory_platform.tests.chain_harness import tool_data

FOLDER = Path(__file__).resolve().parents[3] / 'docs/contracts/fixtures/kairos-mem'


def fingerprint(event):
    return digest({'project': event['project_id'], 'runtime': event['agent_id'], 'session': event['session_id'],
                   'event': event['capture']['hook_event'], 'payload': event['payload']})


def session_fingerprint(event):
    return digest({'projectId': event['project_id'], 'runtime': event['agent_id'],
                   'session': event['session_id'], 'payload': event['payload']})


def golden_events(project=None):
    """Check original bytes before optionally isolating IDs in a shared database."""
    index = json.loads((FOLDER / 'index.json').read_bytes())
    for name in ('session-summary', 'session-full', 'session-changed', 'milestone', 'forget'):
        filename = name + '.remember.json'
        data = (FOLDER / filename).read_bytes()
        if hashlib.sha256(data).hexdigest() != index['sha256'][filename]:
            raise ValueError(f'Invalid SHA-256 for {filename}')
        request = json.loads(data)
        event = request['arguments']['event']
        if request['tool'] != 'remember' or ('capture' in event and event['capture']['fingerprint'] != session_fingerprint(event)):
            raise ValueError(f'Invalid remember request in {filename}')
        if project is not None:
            event['project_id'] = project
            for field in ('event_id', 'item_id'):
                event[field] = str(uuid5(UUID(event[field]), project))
            if 'capture' in event:
                event['capture']['fingerprint'] = session_fingerprint(event)
        yield event


def synthetic_capture(project, content, *, mode='summary', runtime='codex', hook='PostToolUse'):
    from memory_platform.tests.test_store import event

    tags = ['runtime:' + runtime, 'capture:' + mode]
    if hook == 'PostToolUse':
        tags.append('tool:bash')
    payload = {'title': 'Synthetic capture', 'content': content, 'category': 'agent-activity', 'tags': tags,
               'validation_status': 'observed',
               'source': {'uri': 'fixture://capture', 'sha256': hashlib.sha256(content.encode()).hexdigest()}}
    value = event(project, generate=hook == 'Stop', agent_id=runtime, event_type='summary' if hook == 'Stop' else 'note',
                  payload=payload, capture={'mode': mode, 'hook_event': hook})
    value['capture']['fingerprint'] = fingerprint(value)
    return value


def rpc(client, token, method, params):
    response = client.post('/mcp/', headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/json, text/event-stream'},
                           json={'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})
    response.raise_for_status()
    return response.json()['result']


def call(client, token, name, **arguments):
    result = rpc(client, token, 'tools/call', {'name': name, 'arguments': arguments})
    if result.get('isError'):
        raise AssertionError(result['content'][0]['text'])
    return tool_data(result)
