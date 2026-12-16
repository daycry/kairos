"""The same fixed wire messages the client and the MCP facade test."""
import json
from pathlib import Path


FIXTURE = Path(__file__).resolve().parents[3] / 'mcp' / 'tests' / 'limit-messages.json'
MESSAGES = json.loads(FIXTURE.read_text(encoding='utf-8'))


def limit_message(code, seconds):
    return MESSAGES[code].format(seconds=seconds)
