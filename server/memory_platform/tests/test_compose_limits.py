"""C-04 / CA-20..CA-22, CA-25: what `docker-compose.yml` declares for every service (limits, log rotation, healthchecks, `extra_hosts`), read from the YAML
and from the documentation, never from a running Docker. The deployed installation picks any of it up only at its next `up`."""
import os
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[3]
COMPOSE = ROOT / 'docker-compose.yml'
RCLONE_OVERRIDE = ROOT / 'docker-compose.backup-rclone.yml'
ENGLISH, SPANISH = CONFIGURATIONS = ROOT / 'docs/configuration.md', ROOT / 'docs/configuration.es.md'
ACCESS = ROOT / 'docs/operations-access.es.md'
BACKUP = ROOT / 'docs/operations-backup.es.md'
MONITORING = ROOT / 'docs/operations-monitoring.es.md'
TUNING = ROOT / 'docs/operations-tuning.es.md'
LIMIT = re.compile(r'^\$\{(?P<name>MEMORY_[A-Z]+_(?:MEM_LIMIT|CPUS)):-(?P<default>[0-9][0-9.]*[mg]?)\}$')


def compose():
    return yaml.safe_load(COMPOSE.read_text(encoding='utf-8'))


class SecretFileTests(unittest.TestCase):
    def test_no_service_needs_a_bootstrap_password(self):
        """A bind of a missing file stops the start: an installation without that file has to update like any other (T-43)."""
        self.assertNotIn('bootstrap_password', COMPOSE.read_text(encoding='utf-8').lower())
        self.assertNotIn('memory_bootstrap}', COMPOSE.read_text(encoding='utf-8'))

    def test_every_binding_requires_the_external_secret_directory(self):
        for secret, filename in {'memory_postgres': 'postgres_password', 'memory_dsn': 'dsn'}.items():
            path = compose()['secrets'][secret]['file']
            self.assertRegex(path, r'^\$\{MEMORY_SECRETS_DIR:\?[^}]*MEMORY_SECRETS_DIR[^}]*\}/' + filename + '$')


class PortalNetworkTests(unittest.TestCase):
    def test_other_networks_do_not_overlap_either_portal_subnet(self):
        from ipaddress import ip_network

        def subnets(network):
            for entry in network.get('ipam', {}).get('config', ()):
                if 'subnet' in entry:
                    value = entry['subnet']
                    default = re.fullmatch(r'\$\{[A-Z_]+:-([^{}]+)\}', value)
                    yield ip_network(default[1] if default else value)

        networks = compose()['networks']
        portal = ('portal-api', 'portal-edge')
        for key in portal:
            expected, = subnets(networks[key])
            for name, network in networks.items():
                if name in portal:
                    continue
                for other in subnets(network):
                    with self.subTest(portal=key, network=name):
                        self.assertFalse(expected.overlaps(other), f'{key} {expected} overlaps {name} {other}')


def mebibytes(size):
    found = re.fullmatch(r'(\d+(?:\.\d+)?)([mg])', size)
    return float(found[1])*(1024 if found[2] == 'g' else 1)


def prefix(service):
    """`memory-worker` -> `MEMORY_WORKER`; `ollama` -> `MEMORY_OLLAMA`."""
    return 'MEMORY_' + service.removeprefix('memory-').upper()


class LimitTests(unittest.TestCase):
    def setUp(self):
        self.services = compose()['services']

    def test_every_service_declares_mem_limit_and_cpus_with_its_own_variable_and_a_default(self):
        for name, service in self.services.items():
            for key, suffix in (('mem_limit', 'MEM_LIMIT'), ('cpus', 'CPUS')):
                value = service.get(key)
                self.assertIsNotNone(value, f'{name} has no {key}')
                found = LIMIT.match(str(value))
                self.assertTrue(found, f'{name}.{key} = {value!r} is not ${{MEMORY_<SERVICE>_{suffix}:-default}}')
                self.assertEqual(found['name'], f'{prefix(name)}_{suffix}', name)

    def test_the_variables_are_unique_per_service(self):
        names = [LIMIT.match(str(s[k]))['name'] for s in self.services.values() for k in ('mem_limit', 'cpus')]
        self.assertEqual(len(names), len(set(names)))

    def test_the_database_and_the_worker_have_room_for_the_backfill(self):
        """A kill during the backfill would repeat it for ever: PostgreSQL builds the HNSW indexes with 256 MB per worker of `maintenance_work_mem` on top of
        its buffers and sessions, and the worker holds the vectors of the 200 fragments of one resource several times over (docs/configuration.md)."""
        def megabytes(name):
            found = re.match(r'^(\d+(?:\.\d+)?)([mg])$', LIMIT.match(str(self.services[name]['mem_limit']))['default'])
            return float(found[1])*(1024 if found[2] == 'g' else 1)
        self.assertGreaterEqual(megabytes('memory-postgres'), 2048)
        self.assertGreaterEqual(megabytes('memory-worker'), 1024)

    def test_no_default_cpus_can_stop_the_stack_from_starting_on_a_one_vcpu_host(self):
        """Docker refuses a container whose `cpus` is above the CPUs of the host (`NanoCPUs > NumCPU`): the defaults are 0 (no quota) or at most 1."""
        for name, service in self.services.items():
            default = float(LIMIT.match(str(service['cpus']))['default'])
            self.assertTrue(default == 0 or default <= 1, f'{name}: cpus default {default} may not start on a host with one CPU')

    def test_memory_api_has_room_for_its_largest_answers(self):
        """One answer of 200 observations of ~300 KB (`context` repeats the content) is a ~120 MB JSON and a ~360 MB peak while it is rendered (tracemalloc); the base is
        ~100 MB. The pool does not bound the answers held in memory (the connection is released before the answer is built), so the floor is a count of answers, not the pool."""
        for page, title, unbounded, advice in ((ENGLISH, '**Memory of `memory-api`.**', 'does not bound', 'can go down with it'), (SPANISH, '**Memoria de `memory-api`.**', 'no acota', 'puede bajar con él')):
            with self.subTest(page=page.name):
                text = page.read_text(encoding='utf-8')
                row = next(l for l in text.splitlines() if l.startswith('| `MEMORY_API_MEM_LIMIT`'))
                default, vps = [c.strip().strip('`') for c in row.split('|')[2:4]]
                self.assertEqual(default, '2g')
                base, peak, held = 100, 360, 120
                self.assertGreaterEqual(mebibytes(LIMIT.match(self.services['memory-api']['mem_limit'])['default']), base+peak+13*held, 'one answer rendering and 13 held at once (~14)')
                self.assertGreaterEqual(mebibytes(vps), base+peak+4*held, 'one answer rendering and 4 held at once (~5)')
                section = text.split(title, 1)[1].split(chr(10)+chr(10), 1)[0]
                self.assertIn(unbounded, section, 'the pool does not bound the answers in memory')
                self.assertNotIn(advice, section, 'the false advice: a smaller pool does not allow a smaller limit')

    def test_the_documentation_says_that_the_limits_are_caps_and_not_reservations_and_what_to_do_in_four_gigabytes(self):
        for page, title, total in ((ENGLISH, '**Limits are caps, not reservations.**', '4.5 GB'), (SPANISH, '**Los límites son topes, no reservas.**', '4,5 GB')):
            section = page.read_text(encoding='utf-8').split(title, 1)[1].split(chr(10)+chr(10), 1)[0]
            self.assertIn('swap', section, page.name)
            self.assertIn(total, section, page.name)

    def test_the_vps_column_asks_for_no_more_cpus_than_the_vps_has_and_memory_mcp_gets_a_whole_one(self):
        for page in CONFIGURATIONS:
            rows = {m['name']: m['vps'].strip().strip('`') for m in (re.match(r'\| `(?P<name>MEMORY_[A-Z]+_CPUS)` \| `[^`]*` \| (?P<vps>[^|]*)\|', l) for l in page.read_text(encoding='utf-8').splitlines()) if m}
            self.assertEqual(set(rows), {prefix(name) + '_CPUS' for name in self.services}, page.name)
            for name, value in rows.items():
                self.assertLessEqual(float(value), 2, f'{page.name}, {name}: the VPS column assumes 2 vCPU')
            self.assertGreaterEqual(float(rows['MEMORY_MCP_CPUS']), 1, 'memory-mcp reserializes up to 64 MiB in its event loop: half a CPU doubles the stall')

    def test_the_documentation_warns_that_cpus_above_the_host_make_docker_refuse_the_container(self):
        self.assertRegex(ENGLISH.read_text(encoding='utf-8'), r'(?s)`cpus`[^.]*above[^.]*CPUs[^.]*(refuses|does not start)')
        self.assertRegex(SPANISH.read_text(encoding='utf-8'), r'(?s)`cpus`[^.]*(mayor|superior|por encima)[^.]*(CPU|núcleos)[^.]*(rechaza|no arranca)')

    def test_the_documentation_lists_every_variable_with_the_default_of_the_compose_file(self):
        for page in CONFIGURATIONS:
            text = page.read_text(encoding='utf-8')
            for name, service in self.services.items():
                for key in ('mem_limit', 'cpus'):
                    found = LIMIT.match(str(service[key]))
                    row = next((line for line in text.splitlines() if f'`{found["name"]}`' in line and line.lstrip().startswith('|')), None)
                    self.assertIsNotNone(row, f'docs/{page.name} has no row for {found["name"]}')
                    self.assertIn(f'`{found["default"]}`', row, f'{page.name}, {found["name"]}: the documented default is not {found["default"]}')


class BackupEgressTests(unittest.TestCase):
    """The scheduled copy reaches the outside only when the destination needs it (`rclone:`): with `dir:` it has no network but the database's."""

    def test_memory_backup_is_only_on_the_database_network_by_default(self):
        self.assertEqual(compose()['services']['memory-backup']['networks'], ['memory-data'])

    def test_the_rclone_override_adds_egress_and_nothing_else_to_memory_backup(self):
        self.assertTrue(RCLONE_OVERRIDE.is_file(), 'docker-compose.backup-rclone.yml is missing')
        override = yaml.safe_load(RCLONE_OVERRIDE.read_text(encoding='utf-8'))
        self.assertEqual(list(override['services']), ['memory-backup'])
        self.assertEqual(override['services']['memory-backup'], {'networks': ['egress']})
        self.assertEqual(set(override), {'services'}, 'the override declares no network, volume or secret of its own')
        self.assertIn('egress', compose()['networks'])

    def test_the_documentation_explains_the_choice(self):
        for path in (*CONFIGURATIONS, BACKUP):
            self.assertIn('docker-compose.backup-rclone.yml', path.read_text(encoding='utf-8'), path.name)


class LoggingAndHostsTests(unittest.TestCase):
    def setUp(self):
        self.services = compose()['services']

    def test_every_service_rotates_its_logs(self):
        for name, service in self.services.items():
            logging = service.get('logging')
            self.assertIsNotNone(logging, f'{name} has no logging')
            self.assertEqual(logging['driver'], 'json-file', name)
            self.assertTrue(re.fullmatch(r'\d+[kmg]', str(logging['options'].get('max-size'))), f'{name}: no max-size')
            self.assertTrue(str(logging['options'].get('max-file', '')).isdigit(), f'{name}: no max-file')

    def test_ollama_reaches_host_docker_internal_on_linux_too(self):
        self.assertEqual(self.services['ollama']['extra_hosts'], ['host.docker.internal:host-gateway'])
        self.assertIn('host.docker.internal', self.services['ollama']['environment']['OLLAMA_UPSTREAM'], 'the default upstream is the one that name resolves')

    def test_only_ollama_maps_the_docker_host_gateway(self):
        names = [name for name, service in self.services.items()
                 if any(host.startswith('host.docker.internal') for host in service.get('extra_hosts', ()))]
        self.assertEqual(names, ['ollama'])

    def test_the_documentation_explains_the_linux_case(self):
        text = TUNING.read_text(encoding='utf-8')
        self.assertIn('host-gateway', text)
        self.assertIn('extra_hosts', text)

    def test_the_documentation_does_not_claim_that_listening_on_a_gateway_protects_ollama(self):
        """An Ollama without authentication is reachable from every bridge network through the INPUT chain of the host, whatever host IP it listens on (`host-gateway` is the
        gateway of docker0, not of `egress`, and DOCKER-USER only filters FORWARD): `/api/pull` and `/api/delete` would skip the allow list of the proxy. The manual must give
        the INPUT rule (iptables and ufw) that admits only loopback and the subnet of `egress`, how to read that subnet and that it must be persisted and re-applied."""
        text = TUNING.read_text(encoding='utf-8')
        section = text.split('### Ollama en un equipo Linux', 1)[1].split(chr(10)+'## ', 1)[0]
        self.assertNotIn('OLLAMA_HOST=0.0.0.0', section)
        self.assertNotIn('Haz que escuche solo en la IP de la pasarela', section)
        self.assertNotIn('pasarela de `egress` (la que usa `host-gateway`)', section)
        # Review of phase 9, attempt 3 (n.º 1): a wildcard listen also opens [::]:11434, which the IPv4 rules do not cover; the manual must forbid it.
        self.assertNotIn('también vale escuchar en todas las interfaces', section)
        self.assertIn('IPv6', section)
        self.assertIn('`INPUT`', section)
        self.assertIn('DOCKER-USER', section)
        self.assertIn('FORWARD', section)
        self.assertIn('iptables -I INPUT', section)
        self.assertIn('--dport 11434', section)
        self.assertIn('ufw allow from', section)
        self.assertIn('ufw deny 11434', section)
        self.assertIn('docker network inspect <proyecto>_egress', section)
        self.assertIn("(index .IPAM.Config 0).Subnet", section)
        self.assertIn('netfilter-persistent', section)
        self.assertIn('otra subred', section)
        self.assertIn('/api/pull', section)
        self.assertIn('/api/delete', section)


class WebHealthcheckTests(unittest.TestCase):
    def test_memory_web_asks_the_proxy_for_its_own_live_route(self):
        check = compose()['services']['memory-web']['healthcheck']
        command = ' '.join(check['test'])
        self.assertIn('http://127.0.0.1:8080/health/live', command)
        self.assertTrue(check['test'][0] == 'CMD-SHELL' or check['test'][0] == 'CMD')
        for key in ('interval', 'timeout', 'retries'):
            self.assertIn(key, check)

    def test_the_route_is_served_by_the_existing_proxy_configuration(self):
        nginx = (ROOT / 'web/nginx.conf').read_text(encoding='utf-8')
        self.assertIn('location = /health/live { access_log off; return 200', nginx)
        self.assertRegex(nginx, r'listen 8080;')


def healthcheck_section():
    text = MONITORING.read_text(encoding='utf-8')
    return text.split('## Healthchecks de los servicios', 1)[1].split(chr(10) + '## ', 1)[0]


class DocumentedHealthchecksTests(unittest.TestCase):
    def test_the_table_of_docs_operations_repeats_every_healthcheck_of_the_compose_file(self):
        rows = {m['name']: m['rest'] for m in (re.match(r'\| `(?P<name>[\w-]+)` \|(?P<rest>.*)', line) for line in healthcheck_section().splitlines()) if m}
        checked = 0
        for name, service in compose()['services'].items():
            check = service.get('healthcheck')
            if not check:
                continue
            checked += 1
            self.assertIn(name, rows, f'docs/operations-monitoring.es.md has no row for {name}')
            cells = [c.strip() for c in rows[name].split('|')]
            self.assertIn(str(check['interval']).replace('s', ' s'), cells[1:], (name, 'interval'))
            self.assertIn(str(check['timeout']).replace('s', ' s'), cells[1:], (name, 'timeout'))
            self.assertIn(str(check['retries']), cells[1:], (name, 'retries'))
        self.assertEqual(checked, 8, 'ollama, memory-postgres, memory-api, memory-mcp, memory-web, memory-worker, memory-probe and memory-alerts')

    def test_the_unhealthy_time_is_interval_times_retries(self):
        for name, service in compose()['services'].items():
            check = service.get('healthcheck')
            if check:
                seconds = int(check['interval'].rstrip('s'))*check['retries']
                line = next(l for l in healthcheck_section().splitlines() if l.startswith(f'| `{name}` |'))
                self.assertIn(f'{seconds} s', line, name)


class ProbeServiceTests(unittest.TestCase):
    """T-75 (CA-30): the `memory-probe` service is optional (a profile of its own), publishes nothing, holds no credential of its own and changes no file the installation mounts."""
    CREDENTIAL = re.compile(r'PASSWORD|TOKEN|SECRET|KEY', re.I)
    # The host files the installation mounts today (the proxy's template, the nginx configuration, the secrets): the probe adds none and changes none.
    MOUNTED_BEFORE = {'./ollama-proxy/default.conf.template:/etc/nginx/templates/default.conf.template:ro'}

    def setUp(self):
        self.document = compose()
        self.services = self.document['services']
        self.probe = self.services['memory-probe']

    def test_it_has_a_profile_of_its_own_and_the_common_hardening_limits_logs_and_a_healthcheck(self):
        self.assertEqual(self.probe['profiles'], ['probe'])
        self.assertEqual([name for name, service in self.services.items() if 'probe' in service.get('profiles', [])], ['memory-probe'])
        for key in ('read_only', 'cap_drop', 'security_opt', 'tmpfs', 'logging', 'restart', 'init', 'stop_grace_period', 'healthcheck'):
            self.assertIn(key, self.probe, key)
        self.assertEqual(self.probe['stop_grace_period'], '15s')  # the retirement after a signal has 8 s (docs/operations-monitoring.md)
        self.assertEqual(self.probe['command'], ['probe', '--loop'])
        self.assertEqual(self.probe['environment']['MEMORY_PROBE_INTERVAL'], '${MEMORY_PROBE_INTERVAL:-300}')
        self.assertEqual(self.probe['environment']['MEMORY_QUEUE_STUCK_SECONDS'], '${MEMORY_QUEUE_STUCK_SECONDS:-900}')
        self.assertEqual(self.probe['environment']['MEMORY_PROBE_TIMEOUT'], '${MEMORY_PROBE_TIMEOUT:-120}')

    def test_it_publishes_no_port_and_is_only_on_the_database_network(self):
        self.assertNotIn('ports', self.probe)
        self.assertNotIn('expose', self.probe)
        self.assertEqual(self.probe['networks'], ['memory-data'])  # internal: it reaches memory-api there, and nothing reaches it

    def test_no_service_mounts_a_credential_outside_the_documented_variables(self):
        documented = [page.read_text(encoding='utf-8') for page in CONFIGURATIONS]
        declared = set(self.document['secrets'])
        for name, service in self.services.items():
            self.assertLessEqual(set(service.get('secrets', [])), declared, name)
            for variable in service.get('environment', {}):
                if self.CREDENTIAL.search(variable):
                    self.assertTrue(variable.endswith('_FILE'), f'{name}: {variable} carries a credential in a variable, not a file')
            for volume in service.get('volumes', []):
                source = str(volume).split(':')[0]
                self.assertFalse(re.search(r'secret|\.key|\.pem|credential|id_rsa|\.ssh', source, re.I), f'{name}: {volume}')
        for variable in self.probe['environment']:
            if variable.startswith('MEMORY_PROBE_') and self.CREDENTIAL.search(variable):
                self.assertTrue(all(f'`{variable}`' in page for page in documented), variable)  # the probe's own variables are documented
        self.assertEqual(self.probe['secrets'], ['memory_dsn'])
        self.assertNotIn('MEMORY_PROBE_KEY_FILE', self.probe['environment'])  # the command reads /backups/probe/kairos-probe.key by default: no key path in the compose file
        self.assertNotIn('--key-file', self.probe['command'])

    def test_fix1_it_mounts_only_its_own_subdirectory_of_the_backup_volume_never_the_copies(self):
        """Least privilege (CWE-250/732): the service needs its key and its .prom, not the encrypted copies of `memory-backup`. Compose `volume.subpath` mounts one directory of the volume, at the
        path the defaults of the command already use, so the command line and the variables do not change."""
        from memory_platform import probe
        self.assertEqual(self.probe['volumes'], [{'type': 'volume', 'source': 'memory-backups', 'target': '/backups/probe', 'volume': {'subpath': 'probe'}}, 'memory-status:/status'])  # and how it ended, for the portal and the alerts
        for default in (probe.DEFAULT_KEY_FILE, probe.DEFAULT_METRICS_FILE, probe.DEFAULT_HEARTBEAT_FILE):
            self.assertEqual(os.path.dirname(default), '/backups/probe', default)  # all three live inside the one directory the service can see
        self.assertEqual(self.services['memory-admin']['volumes'], ['memory-backups:/backups'])  # `probe-provision` writes /backups/probe/kairos-probe.key through the whole volume

    def test_fix1_the_healthcheck_asks_the_heartbeat_of_the_loop_with_the_margin_of_the_code(self):
        self.assertEqual(self.probe['healthcheck']['test'], ['CMD', 'python', '-m', 'memory_platform.probe', 'health'])  # not a .prom that `admin probe` by hand also writes
        for name in ('MEMORY_PROBE_INTERVAL', 'MEMORY_PROBE_TIMEOUT'):
            self.assertIn(name, self.probe['environment'])  # the margin is computed from the same variables the loop runs with

    def test_the_files_the_installation_mounts_do_not_change(self):
        host = {str(v) for name, service in self.services.items() if name != 'memory-probe' for v in service.get('volumes', []) if str(v).startswith(('.', '$', '/'))}
        self.assertTrue(self.MOUNTED_BEFORE <= host)
        self.assertFalse([v for v in self.probe.get('volumes', []) if str(v).startswith(('.', '$', '/'))], 'the probe mounts no host file')
        self.assertEqual(self.services['ollama']['volumes'], ['./ollama-proxy/default.conf.template:/etc/nginx/templates/default.conf.template:ro'])

    def test_the_variables_of_the_service_are_documented_with_the_defaults_of_the_compose_file(self):
        for page in CONFIGURATIONS:
            text = page.read_text(encoding='utf-8')
            for name, default in (('MEMORY_PROBE_INTERVAL', '300'), ('MEMORY_QUEUE_STUCK_SECONDS', '900'), ('MEMORY_PROBE_TIMEOUT', '120')):
                row = next((line for line in text.splitlines() if line.startswith(f'| `{name}`')), None)
                self.assertIsNotNone(row, f'{page.name}: {name}')
                self.assertIn(f'`{default}`', row, f'{page.name}: {name}')

    def test_only_nginx_and_the_published_port_gateway_are_trusted(self):
        from ipaddress import ip_address, ip_network
        import re
        from memory_platform.app import client_address
        from memory_platform.config import trusted_proxies

        def resolve(value, **environment):
            # Compose applies inner defaults before the outer one.
            while '$' in value:
                result = re.sub(r'\$\{([A-Z_]+):-([^{}]*)\}', lambda m: environment.get(m[1]) or m[2], value)
                self.assertNotEqual(result, value)
                value = result
            return value

        api, web = (self.services[name] for name in ('memory-api', 'memory-web'))
        networks = compose()['networks']
        edge, link = 'portal-edge', 'portal-api'
        self.assertEqual([name for name, service in self.services.items() if edge in service.get('networks', ())], ['memory-web'])
        self.assertEqual([name for name, service in self.services.items() if link in service.get('networks', ())], ['memory-api', 'memory-web'])
        self.assertTrue(networks[link]['internal'])
        self.assertFalse(networks[edge].get('internal', False))
        self.assertGreater(web['networks'][edge]['gw_priority'], max(config.get('gw_priority', 0) for name, config in web['networks'].items() if name != edge))
        link_config, = networks[link]['ipam']['config']
        edge_config, = networks[edge]['ipam']['config']
        link_subnet, edge_subnet = (ip_network(resolve(config['subnet'])) for config in (link_config, edge_config))
        gateway, ingress = (resolve(config['gateway']) for config in (link_config, edge_config))
        nginx_ip, api_ip = (resolve(service['networks'][link]['ipv4_address']) for service in (web, api))
        self.assertEqual(web['extra_hosts']['memory-api'], api['networks'][link]['ipv4_address'])
        self.assertEqual(len({gateway, nginx_ip, api_ip}), 3)
        for address in (gateway, nginx_ip, api_ip):
            self.assertIn(ip_address(address), link_subnet)
        self.assertIn(ip_address(ingress), edge_subnet)
        self.assertFalse(link_subnet.overlaps(edge_subnet))

        setting = api['environment']['MEMORY_TRUSTED_PROXIES']
        trusted = trusted_proxies(resolve(setting))
        self.assertEqual([str(net) for net in trusted], [nginx_ip + '/32', ingress + '/32'])
        self.assertEqual(resolve(setting, MEMORY_PORTAL_WEB_IP='10.1.1.2', MEMORY_PORTAL_EDGE_GATEWAY='10.2.2.1'), '10.1.1.2/32,10.2.2.1/32')
        self.assertEqual(resolve(setting, MEMORY_TRUSTED_PROXIES='10.3.3.2/32'), '10.3.3.2/32')
        caller = '198.51.100.7'
        self.assertEqual(client_address(nginx_ip, [f'{caller}, {ingress}'], trusted), caller)
        self.assertEqual(client_address(nginx_ip, [caller], trusted), caller)
        self.assertEqual(client_address(nginx_ip, [caller + ',172.26.0.1'], trusted), '172.26.0.1')
        for peer in (gateway, api_ip, '172.26.0.1', '172.26.0.4', '192.168.1.40', '127.0.0.1'):
            self.assertEqual(client_address(peer, [caller], trusted), peer)
        for page in CONFIGURATIONS:
            text = page.read_text(encoding='utf-8')
            for name, default in (('MEMORY_TRUSTED_PROXIES', resolve(setting)), ('MEMORY_LOGIN_MAX_FAILURES', '10'), ('MEMORY_LOGIN_WINDOW', '900')):
                row = next((line for line in text.splitlines() if line.startswith(f'| `{name}`')), None)
                self.assertIsNotNone(row, f'{page.name}: {name}')
                self.assertIn(f'`{default}`', row, f'{page.name}: {name}')

    def test_the_manual_explains_shared_login_buckets(self):
        text = ACCESS.read_text(encoding='utf-8')
        self.assertTrue(all(term in text for term in ('NAT, CGNAT', '/64 IPv6', 'se bloquea entera')),
                        'document the full shared bucket block')
