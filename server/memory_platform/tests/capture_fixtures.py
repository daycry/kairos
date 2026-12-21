"""Replay client captures in isolated projects without a client installation."""
import json
from pathlib import Path
from uuid import UUID, uuid5

from memory_platform.store import digest
from memory_platform.tests.chain_harness import tool_data

FOLDER = Path(__file__).resolve().parents[3] / 'docs/contracts/fixtures'


def fingerprint(event):
    return digest({'project': event['project_id'], 'runtime': event['agent_id'], 'session': event['session_id'],
                   'event': event['capture']['hook_event'], 'payload': event['payload']})


def captures(name, project):
    rows = json.loads((FOLDER / name).read_bytes())
    for row in rows:
        event = row['event']
        if event['capture']['fingerprint'] != fingerprint(event):
            raise ValueError(f'Invalid capture fingerprint in {name}: {row["id"]}')
        # The suite shares one database. Keep retries stable but IDs unique across projects.
        event['project_id'] = project
        for field in ('event_id', 'item_id'):
            event[field] = str(uuid5(UUID(event[field]), project))
        event['capture']['fingerprint'] = fingerprint(event)
    return rows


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
