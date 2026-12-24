"""T-96: a variable written in `.env` reaches the container that reads it. Three lists are compared: what the code reads, what docs/configuration.md documents and what `docker-compose.yml`
passes. Read from the files, never from a running Docker."""
import dataclasses
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

import yaml

from memory_platform import config, probe
from memory_platform.config import Settings

ROOT = Path(__file__).resolve().parents[3]
COMPOSE = ROOT / 'docker-compose.yml'
CONFIGURATIONS = ROOT / 'docs/configuration.md', ROOT / 'docs/configuration.es.md'
NAME = r'MEMORY_[A-Z0-9_]*[A-Z0-9]'

# The variables that `.env` does not change, each one with its reason. A name that is passed after all, or that nobody reads or documents, does not belong here: the test says so.
FIXED = 'Compose fixes the value: '
NOT_FROM_ENV = {
    'MEMORY_DSN_FILE': FIXED + 'where it mounts the secret',
    'MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE': FIXED + 'where it mounts the secret',
    'MEMORY_PROJECT_MAP_FILE': FIXED + 'the map is a file of the image',
    'MEMORY_OLLAMA_URL': FIXED + 'the internal proxy; OLLAMA_UPSTREAM says where that one goes',
    'MEMORY_EMBED_ENABLED': FIXED + 'without vectors half of the search is off',
    'MEMORY_EGRESS_PROXY': FIXED + 'the only way out of memory-api',
    'MEMORY_EGRESS_ALLOW': 'Compose makes it from MEMORY_OAUTH_CIMD_HOSTS: a list written by hand would open the way out',
    'MEMORY_DSN': 'it holds the password of the database: only for tools outside Compose, which passes the file',
    'MEMORY_GENERATION': 'the quick package writes it in its sealed settings (`reconfigure`)',
    'MEMORY_SCHEMA_DIR': 'for the tests: the image has the schemas in their place',
    'MEMORY_PROBE_KEY_FILE': 'memory-probe only mounts /backups/probe, where the default is; by hand, --key-file',
    'MEMORY_PROBE_METRICS_FILE': 'as the key; by hand, --metrics-file',
    'MEMORY_PROBE_HEARTBEAT_FILE': 'as the key; the healthcheck reads the same default',
}


def interpolate(value, environment):
    """`${NAME:-default}` as Compose resolves it, also one inside another."""
    value, found = str(value), 1
    while found:
        value, found = re.subn(r'\$\{([A-Z0-9_]+):-([^${}]*)\}', lambda match: environment.get(match[1]) or match[2], value)
    return value


def services():
    return yaml.safe_load(COMPOSE.read_text(encoding='utf-8'))['services']


def environment(service, **variables):
    """The environment of a service with those variables in `.env`."""
    return {name: interpolate(value, variables) for name, value in services()[service].get('environment', {}).items()}


def settings(values):
    """What a process reads of that environment. The files of Compose do not exist here."""
    values = {name: value for name, value in values.items() if name not in ('MEMORY_DSN_FILE', 'MEMORY_PROJECT_MAP_FILE')}
    with patch.dict(os.environ, dict(values, MEMORY_DSN='postgresql://memory@database.invalid/agent_memory'), clear=True):
        return dataclasses.asdict(Settings.from_env())


class EnvironmentTests(unittest.TestCase):
    def test_every_variable_that_is_read_or_documented_reaches_a_container_or_has_a_reason(self):
        code = {name for module in (ROOT / 'server/memory_platform').glob('*.py') for name in re.findall(rf'[\'"]({NAME})[\'"]', module.read_text(encoding='utf-8'))}
        documented = [set(re.findall(rf'`({NAME})(?:=[^`]*)?`', page.read_text(encoding='utf-8'))) for page in CONFIGURATIONS]
        self.assertEqual(documented[0], documented[1], 'the two languages document the same variables')
        self.assertIn('MEMORY_POOL_MAX', code & documented[0])
        passed = set(re.findall(rf'\$\{{({NAME})[:}}]', COMPOSE.read_text(encoding='utf-8')))
        self.assertEqual((code | documented[0]) - passed, set(NOT_FROM_ENV))
        self.assertEqual(passed - documented[0], set(), 'Compose passes a variable that nobody explains')

    def test_every_variable_of_the_settings_reaches_the_service_that_uses_it(self):
        both, api, worker = ('memory-api', 'memory-worker'), ('memory-api',), ('memory-worker',)
        for name, value, field, expected, used_by in (
                ('MEMORY_PROVIDER_TIMEOUT', '90', 'provider_timeout', 90.0, both), ('MEMORY_POOL_MIN', '2', 'pool_min', 2, both), ('MEMORY_POOL_MAX', '20', 'pool_max', 20, both),
                ('MEMORY_POOL_TIMEOUT', '8', 'pool_timeout', 8.0, both), ('MEMORY_CONNECT_TIMEOUT', '7', 'connect_timeout', 7, both),
                ('MEMORY_STATEMENT_TIMEOUT_MS', '20000', 'statement_timeout_ms', 20000, both), ('MEMORY_TCP_KEEPALIVES_IDLE', '40', 'keepalives_idle', 40, both),
                ('MEMORY_TCP_KEEPALIVES_INTERVAL', '11', 'keepalives_interval', 11, both), ('MEMORY_TCP_KEEPALIVES_COUNT', '4', 'keepalives_count', 4, both),
                ('MEMORY_TCP_USER_TIMEOUT_MS', '40000', 'tcp_user_timeout_ms', 40000, both), ('MEMORY_SESSION_TTL', '3600', 'session_ttl', 3600, api),
                ('MEMORY_REQUEST_TIMEOUT', '45', 'request_timeout', 45.0, api), ('MEMORY_MAX_BODY_BYTES', '65536', 'max_body_bytes', 65536, api),
                ('MEMORY_EMBED_QUERY_TIMEOUT', '12', 'embedding_query_timeout', 12.0, api), ('MEMORY_LOGIN_IPV6_PREFIX', '56', 'login_ipv6_prefix', 56, api),
                ('MEMORY_LEASE_SECONDS', '600', 'lease_seconds', 600, worker), ('MEMORY_MAX_ATTEMPTS', '5', 'max_attempts', 5, worker),
                ('MEMORY_WORKER_DB_BACKOFF_MAX', '30', 'worker_db_backoff_max', 30.0, worker),
                ('MEMORY_WORKER_WRITE_RETRY_SECONDS', '100', 'worker_write_retry_seconds', 100, worker), ('MEMORY_EMBED_WORKER_TIMEOUT', '200', 'embedding_worker_timeout', 200.0, worker)):
            for service in used_by:
                with self.subTest(name=name, service=service):
                    self.assertEqual(settings(environment(service, **{name: value}))[field], expected)

    def test_the_operator_reads_the_retention_the_copies_and_the_probe(self):
        days = {name: str(400 + number) for number, name in enumerate(config.RETENTION_VARIABLES.values())}
        for service in ('memory-admin', 'memory-backup'):
            with self.subTest(service=service):
                self.assertEqual(config.retention_windows(environment(service, **days)), {table: int(days[name]) for table, name in config.RETENTION_VARIABLES.items()})
                self.assertEqual(config.retention_windows(environment(service)), config.retention_windows({}), 'the defaults do not change')
        for name, value, read, expected in (
                ('MEMORY_BACKUP_KEEP', '3', config.backup_keep, 3), ('MEMORY_BACKUP_RECIPIENTS_FILE', '/backups/recipients.txt', config.backup_recipients_file, '/backups/recipients.txt'),
                ('MEMORY_BACKUP_REQUIRE_ENCRYPTION', '1', config.backup_require_encryption, True), ('MEMORY_BACKUP_DESTINATION', 'dir:/offsite', config.backup_destination, 'dir:/offsite'),
                ('MEMORY_BACKUP_INTERVAL', '12h', config.backup_interval_seconds, 43200), ('MEMORY_BACKUP_REMOTE_KEEP', '9', config.backup_remote_keep, 9),
                ('MEMORY_PROBE_URL', 'http://other:8790', probe.probe_url, 'http://other:8790'),
                ('MEMORY_PROBE_TIMEOUT', '60', probe.probe_timeout, 60.0), ('MEMORY_PROBE_INTERVAL', '600', probe.probe_interval, 600),
                ('MEMORY_QUEUE_STUCK_SECONDS', '120', probe.queue_stuck_threshold, 120.0)):
            with self.subTest(name=name):
                self.assertEqual(read(environment('memory-admin', **{name: value})), expected)
                self.assertEqual(read(environment('memory-admin')), read({}), 'the default does not change')

    def test_no_default_of_compose_differs_from_the_one_of_the_code(self):
        """An installation that says nothing in `.env` runs with the same values as before. The origins and the proxies depend on the networks of Compose."""
        for service in ('memory-api', 'memory-worker', 'memory-admin'):
            values = environment(service)
            complete = settings(values)
            for name in set(values) - {'MEMORY_ALLOWED_ORIGINS', 'MEMORY_TRUSTED_PROXIES', 'MEMORY_DSN_FILE', 'MEMORY_PROJECT_MAP_FILE', 'MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE'}:
                with self.subTest(service=service, name=name):
                    self.assertEqual(settings({key: value for key, value in values.items() if key != name}), complete)


if __name__ == '__main__':
    unittest.main()
