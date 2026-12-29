"""Deployment ordering, fail-closed behavior and read-only content fingerprints."""
import contextlib
from http.client import HTTPMessage
import importlib.util
import io
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

from memory_platform.tests.test_admin import workspace

spec = importlib.util.spec_from_file_location('kairos_deploy', Path(__file__).parents[3] / 'scripts/deploy-memory.py')
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


def rehearsal_override(root, project='kairos-rehearsal'):
    return root / '.private' / ('rehearsal-' + project) / 'compose.override.yml'


def arguments(**changes):
    return SimpleNamespace(apply=True, fresh=False, secret_dir=None, verify_key_file=None, **changes)


class DeploymentTests(unittest.TestCase):
    def test_google_secret_optional_on_upgrade(self):
        with workspace() as work:
            root, directory = work / 'checkout', work / 'secrets'
            root.mkdir()
            directory.mkdir()
            for name in ('postgres_password', 'dsn', 'bootstrap_password'):
                (directory / name).write_bytes(b'synthetic')
            args = arguments()
            args.secret_dir = str(directory)
            instance = deploy.Deployment(args, root)
            effective = {'secrets': {'memory_postgres': {'file': str(directory / 'postgres_password')}},
                         'volumes': {name: {'name': name} for name in instance.volumes}}
            with patch.object(instance, 'run', return_value=json.dumps(effective)):
                instance.prepare()
            secret = directory / 'google_client_secret'
            self.assertTrue(secret.is_file())
            self.assertEqual(secret.read_bytes(), b'')
            secret.unlink()
            secret.write_bytes(b'synthetic-secret\xff')
            with patch.object(instance, 'run') as run, self.assertRaises(deploy.DeploymentError) as caught:
                instance.prepare()
            run.assert_not_called()
            self.assertNotIn('synthetic-secret', str(caught.exception))

    def test_an_installation_from_before_the_alerts_gets_their_volume_and_no_other_one(self):
        """T-16: `memory-status` does not exist yet when an installation is updated, and the data volumes are still the ones of the installation."""
        import yaml
        written = {volume['name'] for volume in yaml.safe_load((Path(__file__).parents[3]/'docker-compose.yml').read_text(encoding='utf-8'))['volumes'].values()}
        with workspace() as work:
            root, directory = work / 'checkout', work / 'secrets'
            root.mkdir()
            directory.mkdir()
            for name in ('postgres_password', 'dsn'):
                (directory / name).write_bytes(b'synthetic')
            args = arguments()
            args.secret_dir = str(directory)
            instance = deploy.Deployment(args, root)
            self.assertEqual(written - set(instance.volumes), {'knowledge-graphs_memory-status'})
            for names, refused in ((written, False), (written | {'another_memory-status'}, True), (written - {instance.volumes[0]}, True)):
                effective = {'secrets': {'memory_postgres': {'file': str(directory / 'postgres_password')}}, 'volumes': {name: {'name': name} for name in names}}
                with self.subTest(names=sorted(names)), patch.object(instance, 'run', return_value=json.dumps(effective)):
                    if refused:
                        with self.assertRaisesRegex(deploy.DeploymentError, 'data volumes'):
                            instance.prepare()
                    else:
                        instance.prepare()

    def test_compose_matches_recorded_network_hashes_without_recreating_shared_networks(self):
        import yaml
        networks = yaml.safe_load((Path(__file__).parents[3]/'docker-compose.yml').read_text())['networks']
        recorded = {'webui': 'a34c5a4e713eec0a05343cc7032bc678d660fff906b23d5244b3cc54d450b071',
                    'inference': 'b98bb704e368c5d52ba904a5e3e77ea065bddc46c517dcde08a1e8613eb392c2'}
        for name, wanted in recorded.items():
            desired = dict(networks[name], ipam={})
            self.assertEqual(deploy.native_network_hash(desired), wanted)
            observed = {'Driver': 'bridge', 'Internal': name == 'inference', 'Labels': {'com.docker.compose.config-hash': wanted}}
            deploy.check_network(desired, observed)
            changed = {k:v for k,v in desired.items() if k != 'driver'}
            with self.assertRaises(deploy.DeploymentError):
                deploy.check_network(changed, observed)

    def test_default_is_a_plan_without_engine_network_or_filesystem_mutations(self):
        with patch.object(deploy.subprocess, 'run') as run, patch.object(deploy.Deployment, 'apply') as apply, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(deploy.main([]), 0)
        self.assertEqual(json.loads(output.getvalue())['mode'], 'dry-run')
        run.assert_not_called()
        apply.assert_not_called()

    def test_denied_engine_stops_before_private_files_or_mutations(self):
        with workspace() as root:
            instance = deploy.Deployment(arguments(), root)
            with patch.object(deploy.subprocess, 'run', return_value=Mock(returncode=1, stdout='', stderr='permission denied')) as run, contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(deploy.DeploymentError):
                    instance.apply()
            self.assertFalse((root / '.private').exists())
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0][:2], ['docker', 'version'])

    def test_existing_volume_with_empty_database_cannot_be_bootstrapped(self):
        with workspace() as work:
            root = work / 'checkout'
            root.mkdir()
            secrets = work / 'private-secrets'
            secrets.mkdir()
            secrets.chmod(0o700)
            for name in ('postgres_password', 'dsn', 'bootstrap_password'):
                (secrets/name).write_text('synthetic-only', encoding='utf-8')
            instance = deploy.Deployment(SimpleNamespace(fresh=False, secret_dir=str(secrets), verify_key_file=None), root)
            def run(command, **kwargs):
                if command[-3:] == ['config', '--format', 'json']:
                    return json.dumps({'secrets': {'memory_postgres': {'file': str(secrets / 'postgres_password')}}, 'volumes': {str(i): {'name': n} for i, n in enumerate(deploy.VOLUMES)}})
                if command[-1] == 'inspect':
                    return '{"tables":{}}'
                return ''
            with patch.object(instance, 'run', side_effect=run) as calls, contextlib.redirect_stdout(io.StringIO()), self.assertRaises(deploy.DeploymentError):
                instance.apply()
            operations = [call.args[0] for call in calls.call_args_list]
            self.assertFalse(any('migrate' in command or 'bootstrap' in command or 'start' in command for command in operations))
            self.assertFalse(any('--remove-orphans' in command or '-v' in command for command in operations))

    def test_changed_content_prevents_success(self):
        with self.assertRaises(deploy.DeploymentError):
            deploy.compare_content({'sha256': 'old'}, {'sha256': 'changed'})
        deploy.compare_content({'sha256': 'same'}, {'sha256': 'same'})

    def test_command_failure_preserves_redacted_diagnostic_for_recovery(self):
        with workspace() as root:
            instance = deploy.Deployment(arguments(), root)
            instance.phase = 'start'
            instance.secret_values = ['synthetic-password-only']
            output = Mock(returncode=1, stdout='', stderr='service failed: host unavailable; password=synthetic-password-only; postgresql://user:another-password@db/test')
            with patch.object(deploy.subprocess, 'run', return_value=output), self.assertRaises(deploy.DeploymentError):
                instance.run(['docker', 'compose', 'up'])
            diagnostic = instance.report['command_failure']
            self.assertIn('host unavailable', diagnostic['details'])
            self.assertNotIn('synthetic-password-only', json.dumps(diagnostic))
            self.assertNotIn('another-password', json.dumps(diagnostic))

    def test_symlink_paths_rejected_before_use(self):
        target = Mock(is_symlink=Mock(return_value=True))
        path = Mock(absolute=Mock(return_value=target))
        target.parents = []
        with self.assertRaises(deploy.DeploymentError):
            deploy.safe_path(path)

    def portal_networks(self):
        names = {net: {'name': f'knowledge-graphs_{net}', 'ipam': {'config': [{'subnet': subnet, 'gateway': gateway}]}}
                 for net, subnet, gateway in (('portal-api', '192.0.2.0/29', '192.0.2.1'),
                                              ('portal-edge', '192.0.2.8/29', '192.0.2.9'))}
        services = {service: {'networks': {'portal-api': {'ipv4_address': ip}}}
                    for service, ip in (('memory-web', '192.0.2.2'), ('memory-api', '192.0.2.3'))}
        return names, services

    def assert_portal_preflight_refuses(self, networks, services, message, docker_networks=()):
        with workspace() as work:
            root = work / 'checkout'
            root.mkdir()
            secrets = work / 'not-created'
            instance = deploy.Deployment(SimpleNamespace(fresh=True, secret_dir=str(secrets), verify_key_file=None), root)
            inspected = Mock(return_value=json.dumps([{'Name': name, 'IPAM': {'Config': [{'Subnet': subnet}]}}
                                                       for name, subnet in docker_networks]))
            mutations = []

            def run(command, **kwargs):
                if command[-3:] == ['config', '--format', 'json']:
                    return json.dumps({'networks': networks, 'services': services})
                if command[:3] == ['docker', 'network', 'ls']:
                    return '\n'.join(json.dumps({'ID': str(i), 'Name': name})
                                     for i, (name, _) in enumerate(docker_networks))
                if command[:3] == ['docker', 'network', 'inspect']:
                    return inspected(command)
                if command[:3] != ['docker', 'compose', 'version'] and command[:2] not in (['docker', 'version'], ['docker', 'ps']):
                    mutations.append(command)
                    raise deploy.DeploymentError('fixture stopped before mutation')
                return ''

            with patch.object(instance, 'run', side_effect=run), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(deploy.DeploymentError, message):
                    instance.apply()
            self.assertEqual(mutations, [])
            self.assertFalse(secrets.exists())
            self.assertFalse((root / '.private').exists())
            if docker_networks:
                inspected.assert_called()

    def test_portal_preflight_refuses_overlapping_portal_networks_before_secret_creation(self):
        networks, services = self.portal_networks()
        networks['portal-api']['ipam']['config'][0]['subnet'] = '192.0.2.0/28'
        self.assert_portal_preflight_refuses(networks, services, r'portal-api.*overlap.*portal-edge')

    def test_portal_preflight_refuses_invalid_or_duplicate_addresses(self):
        for field, value in (('subnet', '192.0.2.1/29'), ('gateway', '192.0.2.7'), ('gateway', '192.0.2.2'),
                             ('web', '192.0.2.0'), ('api', '192.0.2.10')):
            with self.subTest(field=field, value=value):
                networks, services = self.portal_networks()
                if field in ('web', 'api'):
                    services[f'memory-{field}']['networks']['portal-api']['ipv4_address'] = value
                else:
                    networks['portal-api']['ipam']['config'][0][field] = value
                self.assert_portal_preflight_refuses(networks, services, r'portal-api.*MEMORY_PORTAL')

    def test_portal_preflight_refuses_a_collision_with_a_docker_network_from_another_project(self):
        for portal, occupied in (('portal-api', '192.0.2.0/29'), ('portal-edge', '192.0.2.8/30')):
            with self.subTest(portal=portal):
                networks, services = self.portal_networks()
                self.assert_portal_preflight_refuses(
                    networks, services, rf'{portal}.*overlap.*another-project',
                    [('existing-v6', '2001:db8::/64'), ('another-project', occupied)])


class PortalVerificationTests(unittest.TestCase):
    def verify(self, client_ip, *, key_file=False):
        with workspace() as root:
            (root / 'bootstrap_password').write_text('only-a-test-password', encoding='utf-8')
            key = root / 'verify-key'
            key.write_text('only-a-test-key', encoding='utf-8')
            self.calls = []

            def exchange(portal, path, *args, **kwargs):
                self.calls.append((portal.origin, path, dict(portal.headers)))
                if path == '/v1/auth/login':
                    return 200, b'{"csrf_token":"test-csrf"}'
                if path == '/v1/auth/sessions':
                    return 200, json.dumps({'items': [{'current': False, 'client_ip': '198.51.100.40'},
                                                       {'current': True, 'client_ip': client_ip}]}).encode()
                if path == '/v1/auth/logout':
                    return 200, b'{}'
                raise deploy.DeploymentError('fixture stops at MCP')

            with patch.object(deploy.Portal, 'exchange', exchange):
                return deploy.verify_runtime({'projects': []}, root, key if key_file else None)

    def runtime_without_password(self, answers, *, file, **options):
        with workspace() as directory:
            if file:
                (Path(directory) / 'bootstrap_password').write_text('only-a-test-password', encoding='utf-8')
            paths = []

            def exchange(portal, path, *args, **kwargs):
                paths.append(path)
                return answers[path]

            with patch.object(deploy.Portal, 'exchange', exchange):
                return deploy.verify_runtime({'projects': [{'id': 'p1'}], 'documents': []}, Path(directory), **options), paths

    def test_an_update_neither_needs_nor_asks_for_a_bootstrap_password(self):
        """T-43: with the file of 0.5.0 (the new release answers 410) and without it, the check ends well and says that `/mcp` was not checked and what to pass."""
        gone = {'/v1/auth/login': (410, b'{"error":{"code":"password_auth_removed"}}'), '/health/ready': (200, b'{}')}
        for file, expected in ((True, ['/v1/auth/login', '/health/ready']), (False, ['/health/ready'])):
            with self.subTest(file=file):
                report, paths = self.runtime_without_password(gone, file=file)
                self.assertEqual(paths, expected)
                self.assertIs(report['mcp_checked'], False)
                self.assertIn('--verify-key-file', deploy.verified_message(report))

    def test_a_portal_that_does_not_answer_still_fails_without_a_password(self):
        with self.assertRaises(deploy.DeploymentError):
            self.runtime_without_password({'/health/ready': (503, b'')}, file=False)

    def test_a_password_that_an_older_release_refuses_is_a_failure(self):
        with self.assertRaises(deploy.DeploymentError):
            self.runtime_without_password({'/v1/auth/login': (401, b'{}'), '/health/ready': (200, b'{}')}, file=True)

    def test_a_rollback_is_not_a_failure_for_a_password_changed_since_the_file_was_written(self):
        """T-45 fix1: the service answers; only the old file is wrong. A service that is down, or that fails, is still a failure."""
        refused = {'/v1/auth/login': (401, b'{}'), '/health/ready': (200, b'{}')}
        report, paths = self.runtime_without_password(refused, file=True, check_client_ip=False, rollback=True)
        self.assertEqual((paths, report['mcp_checked'], report['reason']), (['/v1/auth/login', '/health/ready'], False, deploy.STALE_PASSWORD))
        self.assertNotIn('was changed', deploy.STALE_PASSWORD, 'the 401 does not say which it is')
        for reason in ('may be old', 'does not exist or is disabled', '--verify-key-file'):
            self.assertIn(reason, deploy.STALE_PASSWORD)
        for name, answers in (('not ready', {**refused, '/health/ready': (503, b'')}), ('login fails', {**refused, '/v1/auth/login': (500, b'')}), ('login blocked', {**refused, '/v1/auth/login': (403, b'')})):
            with self.subTest(name), self.assertRaises(deploy.DeploymentError):
                self.runtime_without_password(answers, file=True, check_client_ip=False, rollback=True)

    def test_a_rollback_with_a_key_file_still_checks_mcp(self):
        with workspace() as root:
            (root / 'bootstrap_password').write_text('only-a-test-password', encoding='utf-8')
            (root / 'verify-key').write_text('only-a-test-key', encoding='utf-8')
            paths = []
            with patch.object(deploy.Portal, 'exchange', lambda portal, path, *args, **kwargs: paths.append(path) or (401, b'{}')), self.assertRaises(deploy.DeploymentError):
                deploy.verify_runtime({'projects': []}, root, root / 'verify-key', check_client_ip=False, rollback=True)
        self.assertEqual(paths, ['/mcp/'])

    def test_a_rehearsal_session_is_refused_for_the_installed_project(self):
        for compose in (['docker', 'compose', '-p', deploy.DEFAULT_PROJECT], ['docker', 'compose']):
            run = Mock()
            with self.subTest(compose=compose), self.assertRaisesRegex(deploy.DeploymentError, 'isolated'):
                deploy.rehearsal_session(run, compose)
            run.assert_not_called()

    def test_an_open_session_is_sent_with_the_name_each_release_and_origin_reads(self):
        portal = deploy.Portal('http://127.0.0.1:5173')
        with patch.object(portal, 'request', return_value={'csrf_token': 'csrf'}):
            portal.enter('token')
        self.assertEqual(portal.headers['Cookie'], 'memory_session=token; __Host-memory_session=token')

    def test_runtime_checks_the_current_session_through_the_published_port_even_without_projects(self):
        self.assertFalse(self.verify('198.51.100.40')['mcp_checked'])
        self.assertEqual([path for _, path, _ in self.calls], ['/v1/auth/login', '/v1/auth/sessions', '/v1/auth/logout'])
        origin, _, headers = self.calls[0]
        self.assertEqual(origin, 'http://127.0.0.1:5173')
        self.assertEqual(headers.get('X-Forwarded-For'), '198.51.100.40')
        self.assertNotIn('X-Forwarded-For', self.calls[-1][2])

    def test_runtime_rejects_a_shared_proxy_bucket_and_still_closes_its_session(self):
        with self.assertRaisesRegex(deploy.DeploymentError, 'single.*bucket'):
            self.verify('192.0.2.9')
        self.assertEqual(self.calls[-1][1], '/v1/auth/logout')

    def test_runtime_with_a_read_key_does_not_attempt_a_password_login(self):
        with self.assertRaisesRegex(deploy.DeploymentError, 'fixture stops at MCP'):
            self.verify(None, key_file=True)
        self.assertEqual([path for _, path, _ in self.calls], ['/mcp/'])

    def test_runtime_session_supports_the_vps_https_origin_and_secure_cookie_on_loopback(self):
        portal = deploy.Portal('http://127.0.0.1:5173', login_origin='https://vps.example')
        self.assertEqual(portal.headers['Origin'], 'https://vps.example')
        jar = next(handler.cookiejar for handler in portal.client.handlers if hasattr(handler, 'cookiejar'))
        response = Mock()
        response.info.return_value = HTTPMessage()
        response.info.return_value.add_header('Set-Cookie', 'memory_session=test; Path=/; Secure; HttpOnly')
        local = deploy.urllib.request.Request(portal.origin + '/v1/auth/sessions')
        jar.extract_cookies(response, local)
        jar.add_cookie_header(local)
        self.assertEqual(local.get_header('Cookie'), 'memory_session=test')
        remote = deploy.urllib.request.Request('http://vps.example/v1/auth/sessions')
        jar.add_cookie_header(remote)
        self.assertIsNone(remote.get_header('Cookie'))


if __name__ == '__main__':
    unittest.main()

class BackfillPhaseTests(unittest.TestCase):
    """Decision P-07: the fragments of the existing content are queued at deployment, right after migrate and before the services start."""
    def run_phases(self, backfill_answer=None):
        from memory_platform.tests.test_deploy_isolation import IsolatedDeploymentTests
        helper = IsolatedDeploymentTests('migrate_run')
        return helper.migrate_run(backfill_answer=backfill_answer)

    def test_the_plan_lists_the_backfill_between_bootstrap_and_start(self):
        phases = list(deploy.PHASES)
        self.assertLess(phases.index('migrate'), phases.index('backfill'))
        self.assertEqual(phases[phases.index('bootstrap') + 1:phases.index('bootstrap') + 3], ['backfill', 'start'])
        with patch.object(deploy.subprocess, 'run') as run, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(deploy.main([]), 0)
        self.assertIn('backfill', json.loads(output.getvalue())['phases'])
        run.assert_not_called()  # the simulation only prints the plan

    def test_apply_queues_the_backfill_after_migrate_and_before_start_and_reports_counts_only(self):
        instance, commands = self.run_phases()
        names = [command[-1] for command in commands if 'memory-admin' in command]
        self.assertLess(names.index('migrate'), names.index('backfill-chunks'))
        started = next(n for n, command in enumerate(commands) if 'up' in command and 'ollama' in command)
        backfill = next(n for n, command in enumerate(commands) if command[-1] == 'backfill-chunks')
        self.assertLess(backfill, started)
        self.assertEqual(instance.report['backfill'], {'status': 'backfilled', 'enqueued': 7, 'remaining': 0, 'batches': 1, 'embedding_filled': 0})
        stop = next(n for n, command in enumerate(commands) if 'stop' in command and command[-1] == 'memory-worker')
        self.assertLess(stop, backfill)  # the previous worker never sees the queued jobs
        self.assertEqual(instance.report['phases'][instance.report['phases'].index('bootstrap') + 1], 'backfill')

    def test_fix1_a_running_memory_probe_is_recreated_with_the_new_image_and_one_that_is_not_running_is_not_started(self):
        """The profile `probe` is opt-in and the main `up` does not name it: a loop that was already running would go on with the image of the previous release."""
        from memory_platform.tests.test_deploy_isolation import IsolatedDeploymentTests
        helper = IsolatedDeploymentTests('migrate_run')
        _, without = helper.migrate_run(probe_running=False)
        self.assertFalse([c for c in without if 'memory-probe' in c], 'a service that was not running is not started')
        instance, commands = helper.migrate_run(probe_running=True)
        main_up = next(n for n, command in enumerate(commands) if 'up' in command and 'ollama' in command)
        recreate = [n for n, command in enumerate(commands) if 'up' in command and 'memory-probe' in command]
        self.assertEqual(len(recreate), 1)
        command = commands[recreate[0]]
        self.assertGreater(recreate[0], main_up)
        self.assertTrue({'--profile', 'probe', '--force-recreate', '--no-deps', '-d'} <= set(command), command)
        self.assertEqual(command[-1], 'memory-probe')
        self.assertNotIn('--wait', command)  # its healthcheck has a start period of 120 s: the deployment does not wait for it
        self.assertTrue(instance.report.get('probe_recreated'))
        verify = instance.report['phases'].index('verify')
        self.assertLess(instance.report['phases'].index('start'), verify)

    def test_milestone_b_review_a_running_memory_backup_is_recreated_too_and_the_report_says_so(self):
        """Both services of the `operator` image (`memory-probe`, `memory-backup`) are recreated when they run; `memory-backup` is SIGTERM-safe (the partial copy is dropped, the next cycle redoes it)."""
        from memory_platform.tests.test_deploy_isolation import IsolatedDeploymentTests
        helper = IsolatedDeploymentTests('migrate_run')
        _, without = helper.migrate_run(probe_running=True, backup_running=False)
        self.assertFalse([c for c in without if 'memory-backup' in c], 'a service that was not running is not started')
        instance, commands = helper.migrate_run(probe_running=True, backup_running=True)
        main_up = next(n for n, command in enumerate(commands) if 'up' in command and 'ollama' in command)
        recreate = [n for n, command in enumerate(commands) if 'up' in command and 'memory-backup' in command]
        self.assertEqual(len(recreate), 1)
        command = commands[recreate[0]]
        self.assertGreater(recreate[0], main_up)
        self.assertTrue({'--profile', 'backup', '--force-recreate', '--no-deps', '-d'} <= set(command), command)
        self.assertEqual(command[-1], 'memory-backup')
        self.assertNotIn('--wait', command)
        self.assertTrue(instance.report.get('backup_recreated'))
        self.assertTrue(instance.report.get('probe_recreated'))

    def alerts(self, **options):
        from memory_platform.tests.test_deploy_isolation import IsolatedDeploymentTests
        instance, commands = IsolatedDeploymentTests('migrate_run').migrate_run(alerts_running=True, **options)
        about = [command for command in commands if command[-1] == 'memory-alerts']
        return instance.report, [command for command in about if 'up' in command], [command for command in about if 'stop' in command]

    def test_memory_alerts_is_recreated_and_an_image_without_it_stops_it(self):
        """T-16: `--rollback` to 0.9.0 brings an image that has no `memory_platform.alerts`: recreated, it would start again for ever and nobody would be told of anything."""
        report, up, stop = self.alerts()
        self.assertEqual((len(up), stop, report.get('alerts_recreated')), (1, [], True))
        for label in (None, lambda root: '/other/compose.yml'):  # and it is stopped too when its Compose files are not known
            with self.subTest(label=label):
                report, up, stop = self.alerts(alerts_module='no', **({'config_files': {'memory-alerts': label}} if label else {}))
                self.assertEqual((up, len(stop)), ([], 1))
                self.assertIn('--profile', stop[0])
                self.assertNotIn('alerts_recreated', report)
                self.assertIn('has no alerts', report['alerts_stopped'])
        report, up, stop = self.alerts(alerts_module=None)
        self.assertEqual((len(up), stop), (1, []), 'an answer that did not come is not a no')
        self.assertNotIn('command_failure', report)

    def test_memory_alerts_keeps_the_override_of_its_private_network(self):
        label = lambda root: ','.join([str(root / 'docker-compose.yml'), str(root / 'docker-compose.alert-private.yml'), str(rehearsal_override(root))])
        report, up, _ = self.alerts(config_files={'memory-alerts': label})
        self.assertEqual([Path(up[0][n + 1]).name for n, part in enumerate(up[0]) if part == '-f'], ['docker-compose.yml', 'docker-compose.alert-private.yml', 'compose.override.yml'])
        self.assertTrue(report.get('alerts_recreated'))

    def recreation(self, label, backup_running=True, project='kairos-rehearsal'):
        """The `memory-backup` of an apply whose container was created with the Compose files `label` (a function of the root: `None` leaves the label empty, an Exception makes the question fail)."""
        from memory_platform.tests.test_deploy_isolation import IsolatedDeploymentTests
        instance, commands = IsolatedDeploymentTests('migrate_run').migrate_run(probe_running=False, backup_running=backup_running, project=project, config_files={'memory-backup': label})
        return instance, commands, [c for c in commands if 'up' in c and c[-1] == 'memory-backup']

    def test_milestone_b_review_n1_the_recreation_keeps_the_compose_files_the_container_was_created_with(self):
        """(a) with the rclone override, both `-f` in the order of the label (the container keeps its `egress` network); (b) with only `docker-compose.yml`; the rehearsal override stays in both."""
        for names in (['docker-compose.yml', 'docker-compose.backup-rclone.yml'], ['docker-compose.yml']):
            with self.subTest(names=names):
                instance, _, recreate = self.recreation(lambda root, names=names: ','.join([str(root / name) for name in names] + [str(rehearsal_override(root))]))
                self.assertEqual(len(recreate), 1)
                files = [Path(recreate[0][n + 1]).name for n, part in enumerate(recreate[0]) if part == '-f']
                self.assertEqual(files, names + ['compose.override.yml'], recreate[0])
                self.assertTrue(instance.report.get('backup_recreated'))
                self.assertNotIn('backup_recreate_skipped', instance.report)

    def manual_command(self, label, **options):
        """The `-f` list of the command that is printed for a `memory-backup` that is not recreated, and the whole text of stderr."""
        from memory_platform.tests import test_deploy_isolation as isolation
        helper = isolation.IsolatedDeploymentTests('migrate_run')
        instance, commands = helper.migrate_run(probe_running=False, backup_running=True, config_files={'memory-backup': label}, **options)
        text = helper.stderr.getvalue()
        manual = shlex.split(text.split('it was created with: ', 1)[1].strip().splitlines()[0])
        return instance, commands, text, [manual[n + 1] for n, part in enumerate(manual) if part == '-f']

    def test_milestone_b_review_fix3_r31_the_manual_command_reproduces_the_whole_label_in_its_order(self):
        names = ['docker-compose.yml', 'docker-compose.backup-rclone.yml', 'custom.yml']
        instance, commands, _, files = self.manual_command(lambda root: ','.join(str(root / name) for name in names))
        self.assertEqual([Path(f).name for f in files], names, files)
        self.assertEqual([c for c in commands if 'up' in c and c[-1] == 'memory-backup'], [])
        self.assertTrue(instance.report.get('backup_recreate_skipped'))

    def test_milestone_b_review_fix3_r31_without_a_reliable_label_the_manual_command_says_so_and_invents_no_file(self):
        from memory_platform.tests import test_deploy_isolation as isolation
        for name, label in {'empty': lambda root: '', 'unreadable': lambda root: isolation.deploy.DeploymentError('boom'),
                            'two containers': lambda root: str(root / 'docker-compose.yml') + chr(10) + str(root / 'docker-compose.backup-rclone.yml')}.items():
            with self.subTest(name):
                _, _, text, files = self.manual_command(label)
                self.assertEqual(files, ['<files it was created with>'])
                self.assertIn('could not be known', text)
                self.assertNotIn('docker-compose.yml', text.split('it was created with: ', 1)[1])

    def test_milestone_b_review_fix3_r32_a_rehearsal_container_without_the_rehearsal_override_is_not_recreated(self):
        instance, commands, recreate = self.recreation(lambda root: str(root / 'docker-compose.yml'))
        self.assertEqual(recreate, [])
        self.assertIn('created without the rehearsal override; recreating it would use the installation image and volumes', instance.report.get('backup_recreate_skipped', ''))
        self.assertNotIn('command_failure', instance.report)
        self.assertIn('verify', instance.report['phases'])

    def test_milestone_b_review_fix3_r32_the_manual_command_of_a_rehearsal_container_adds_the_rehearsal_override(self):
        """Following the printed command must never recreate a rehearsal service with the installation image and volumes: it carries the label and then the rehearsal override."""
        _, _, text, files = self.manual_command(lambda root: str(root / 'docker-compose.yml'))
        self.assertEqual([Path(f).name for f in files], ['docker-compose.yml', 'compose.override.yml'], files)
        self.assertIn('rehearsal override', text)

    def test_milestone_b_review_fix3_r33_a_one_off_container_is_left_out_and_identical_labels_count_once_but_different_ones_do_not(self):
        _, commands, recreate = self.recreation(lambda root: chr(10).join([','.join(str(root / n) for n in ('docker-compose.yml', '.private/rehearsal-kairos-rehearsal/compose.override.yml'))] * 2))
        self.assertEqual(len(recreate), 1)
        asked = next(c for c in commands if c[:2] == ['docker', 'ps'] and any('config_files' in part for part in c))
        self.assertIn('label=com.docker.compose.oneoff=False', asked)
        instance, _, recreate = self.recreation(lambda root: str(root / 'docker-compose.yml') + chr(10) + str(root / 'docker-compose.backup-rclone.yml'))
        self.assertEqual(recreate, [])
        self.assertIn('more than one container', instance.report['backup_recreate_skipped'])

    def test_milestone_b_review_fix3_r34_the_question_is_limited_to_the_project(self):
        _, commands, _ = self.recreation(lambda root: '', project='kairos-ops-r34')
        asked = [c for c in commands if c[:2] == ['docker', 'ps'] and any('config_files' in part for part in c)]
        self.assertTrue(asked)
        for command in asked:
            self.assertIn('label=com.docker.compose.project=kairos-ops-r34', command)

    def test_milestone_b_review_fix3_r35_control_characters_of_the_label_never_reach_stderr_or_the_report(self):
        dirty = '/etc/x' + chr(27) + '[2J' + chr(7) + chr(0x9b) + '31m' + chr(0x7f) + '.yml'
        instance, _, text, _ = self.manual_command(lambda root: str(root / 'docker-compose.yml') + ',' + dirty)
        bad = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f]')
        self.assertIsNone(bad.search(text), repr(text))
        self.assertIsNone(bad.search(json.dumps(instance.report, ensure_ascii=False)))
        self.assertIn('\\x1b', text)

    def test_milestone_b_review_n1_a_service_made_with_other_files_or_an_unreadable_label_is_not_recreated_and_the_deployment_still_succeeds(self):
        """(c) a file that is not ours, (d) a label that is empty or cannot be read: no `up` for it, `backup_recreate_skipped` in the report, the manual command on stderr, status ok."""
        from memory_platform.tests import test_deploy_isolation as isolation
        IsolatedDeploymentTests = isolation.IsolatedDeploymentTests  # the module of that file has its own copy of the script: its DeploymentError is the one the double raises
        cases = {'foreign file': lambda root: str(root / 'docker-compose.yml') + ',' + str(root / 'docker-compose.other.yml'),
                 'empty label': lambda root: '', 'question fails': lambda root: isolation.deploy.DeploymentError('boom')}
        for name, label in cases.items():
            with self.subTest(name):
                helper_stderr = IsolatedDeploymentTests('migrate_run')
                instance, commands = helper_stderr.migrate_run(probe_running=False, backup_running=True, config_files={'memory-backup': label})
                recreate = [c for c in commands if 'up' in c and c[-1] == 'memory-backup']
                errors = helper_stderr.stderr
                self.assertEqual(recreate, [])
                self.assertTrue(instance.report.get('backup_recreate_skipped'), instance.report)
                self.assertNotIn('backup_recreated', instance.report)
                self.assertNotIn('command_failure', instance.report)
                self.assertIn('--force-recreate', errors.getvalue())
                self.assertIn('memory-backup', errors.getvalue())
                self.assertIn('verify', instance.report['phases'])

    def test_milestone_b_review_n1_a_rehearsal_never_names_the_installed_project_when_it_recreates(self):
        _, commands, recreate = self.recreation(lambda root: str(root / 'docker-compose.yml') + ',' + str(rehearsal_override(root, 'kairos-ops-n1')), project='kairos-ops-n1')
        self.assertEqual(recreate[0][recreate[0].index('-p') + 1], 'kairos-ops-n1')
        self.assertFalse([c for c in commands if 'knowledge-graphs' in ' '.join(c) and 'knowledge-graphs-' in ' '.join(c).replace('knowledge-graphs/', '')])

    def test_the_report_keeps_only_the_known_count_keys(self):
        noisy = json.dumps({'status': 'backfilled', 'enqueued': 1, 'remaining': 0, 'batches': 1, 'embedding_filled': 0, 'dsn': 'postgresql://u:secret@h/db'})
        instance, _ = self.run_phases(noisy)
        self.assertNotIn('secret', json.dumps(instance.report))
        self.assertNotIn('dsn', instance.report['backfill'])

    def test_the_report_carries_pending_failed_and_stale_counts_and_nothing_else(self):
        answer = {'status': 'backfilled', 'enqueued': 2, 'derived': 1, 'failed': 3, 'pending': 4, 'remaining': 5, 'batches': 1, 'embedding_filled': 0, 'stale_marked': 6, 'token': 'x'}
        instance, _ = self.run_phases(json.dumps(answer))
        self.assertEqual(instance.report['backfill'], {key: value for key, value in answer.items() if key != 'token'})
        self.assertEqual((instance.report['backfill']['pending'], instance.report['backfill']['failed']), (4, 3))

    def test_a_failed_backfill_stops_the_deployment_before_the_services_start(self):
        with self.assertRaises(Exception) as raised:  # the helper loads its own copy of the script, hence its own exception class
            self.run_phases('not json')
        self.assertEqual(type(raised.exception).__name__, 'DeploymentError')


class PortalAccessWarningTests(unittest.TestCase):
    """A deployment that ends well but leaves nobody able to sign in with Google says so at the end: a warning, never an error, because a server only for agents is valid."""
    CLIENT, SECRET = 'synthetic-client.apps.googleusercontent.com', 'synthetic-google-secret'
    LOCAL, REMOTE = 'http://127.0.0.1:5173', 'https://kairos.example.com'

    def deploy(self, public_url=REMOTE, client_id=CLIENT, secret=SECRET, origins=REMOTE):
        """`--apply` over an installed project, with a fake Docker: (exit code, stdout, stderr, report)."""
        with workspace() as work:
            root, directory = work / 'checkout', work / 'secrets'
            root.mkdir()
            directory.mkdir(mode=0o700)
            for name in ('postgres_password', 'dsn'):
                (directory / name).write_text('synthetic-only', encoding='utf-8')
            (directory / 'google_client_secret').write_text(secret, encoding='utf-8')
            environment = {'MEMORY_PUBLIC_URL': public_url, 'MEMORY_OIDC_GOOGLE_CLIENT_ID': client_id, 'MEMORY_ALLOWED_ORIGINS': origins}
            effective = {'secrets': {'memory_postgres': {'file': str(directory / 'postgres_password')}}, 'services': {'memory-api': {'image': 'kairos-api:latest', 'environment': environment}},
                         'volumes': {name: {'name': name} for name in deploy.VOLUMES}}
            answers = {'inspect': '{"tables":{"actors":1}}', 'content-manifest': '{"sha256":"s","documents":[],"projects":[]}', 'migrate': '{"status":"migrated"}',
                       'backup': '{"status":"backed_up","path":"/backups/x.dump","bytes":1}', 'backfill-chunks': '{"status":"backfilled","enqueued":0}'}

            def run(instance, command, **options):
                if command[-3:] == ['config', '--format', 'json']:
                    return json.dumps(effective)
                if command[:2] == ['docker', 'run']:
                    return '{}'
                verb = next((part for part in command if part in answers), None) if 'memory-admin' in command else None
                return answers[verb] if verb else ''
            verification = {'mcp_checked': False, 'reason': deploy.NO_PASSWORD}
            with patch.object(deploy.Deployment, 'run', run), patch.object(deploy, 'verify_runtime', return_value=verification), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                code = deploy.main(['--apply', '--secret-dir', str(directory)], root)
            return code, out.getvalue(), err.getvalue(), json.loads((root / '.private/deployment-status.json').read_text(encoding='utf-8'))

    def warning(self, **changes):
        code, out, err, report = self.deploy(**changes)
        self.assertEqual((code, report['status']), (0, 'complete'), err)
        self.assertIn('Kairos deployment verified', out.splitlines()[-1])
        for value in (self.SECRET, self.CLIENT, self.LOCAL, self.REMOTE, 'example.com'):
            self.assertNotIn(value, err + json.dumps(report.get('warnings', [])), 'it names the settings, never their values')
        found = [text for text in report.get('warnings', []) if 'sign in' in text]
        self.assertEqual([line for line in err.splitlines() if 'sign in' in line], ['WARNING: ' + text for text in found], 'the report and the console say the same')
        return found

    def test_a_complete_configuration_has_no_warning(self):
        self.assertEqual(self.warning(), [])
        self.assertEqual(self.warning(public_url=self.REMOTE + '/', origins=self.LOCAL + ', ' + self.REMOTE), [])
        self.assertEqual(self.warning(public_url='https://KAIROS.example.com:443'), [], 'the server reads it as the same origin')

    def test_each_missing_setting_is_named_with_the_page_that_explains_it(self):
        names = {'public_url': 'MEMORY_PUBLIC_URL', 'client_id': 'MEMORY_OIDC_GOOGLE_CLIENT_ID', 'secret': 'google_client_secret'}
        for setting, name in names.items():
            for empty in ('', '  '):
                with self.subTest(setting=setting, empty=empty):
                    [text] = self.warning(**{setting: empty})
                    self.assertEqual([other for other in names.values() if other in text], [name])
                    self.assertIn('docs/configuration.md', text)
        [text] = self.warning(public_url='', client_id='', secret='')
        for name in names.values():
            self.assertIn(name, text)
        self.assertIn('API keys', text, 'a server only for agents is valid')

    def test_a_public_address_outside_the_allowed_origins_is_named(self):
        for public_url, origins in ((self.LOCAL, self.REMOTE), (self.REMOTE, self.LOCAL), (self.REMOTE, self.REMOTE + '.evil.test')):
            with self.subTest(public_url=public_url, origins=origins):
                [text] = self.warning(public_url=public_url, origins=origins)
                self.assertIn('MEMORY_PUBLIC_URL is not one of MEMORY_ALLOWED_ORIGINS', text)
                self.assertNotIn('google_client_secret', text)
                self.assertIn('docs/configuration.md', text)

    def test_it_is_the_last_thing_the_deployment_says(self):
        said = []
        with patch.object(deploy, 'print', lambda *values, **options: said.append(values[0]), create=True):
            self.deploy(client_id='')
        self.assertIn('Kairos deployment verified', said[-2])
        self.assertTrue(said[-1].startswith('WARNING: '), said[-1])


class SettingsPhaseTests(unittest.TestCase):
    """A value that a service refuses stops the deployment before the copy and the migration, not when the services start on a database that is already migrated."""
    ROOT = Path(__file__).parents[3]

    def deploy(self, **variables):
        """`--apply` with the environment that docker-compose.yml gives to each service with those variables in `.env`. The check really runs, in a Python of this machine."""
        from memory_platform.tests.test_compose_environment import environment
        images = {'memory-egress': 'api', 'memory-api': 'api', 'memory-worker': 'worker', 'memory-mcp': 'mcp', 'memory-admin': 'operator'}
        commands, checked = [], []
        with workspace() as work:
            root, directory = work / 'checkout', work / 'secrets'
            root.mkdir()
            directory.mkdir(mode=0o700)
            for name in ('postgres_password', 'dsn', 'google_client_secret'):
                (directory / name).write_text('synthetic-only', encoding='utf-8')
            services = {name: {'image': f'kairos-{image}:latest', 'environment': {key: value.split('${')[0] for key, value in environment(name, **variables).items()}}
                        for name, image in images.items()}
            for service in services.values():  # a file of the image
                service['environment'].pop('MEMORY_PROJECT_MAP_FILE', None)
            effective = {'secrets': {'memory_postgres': {'file': str(directory / 'postgres_password')}}, 'services': services, 'volumes': {name: {'name': name} for name in deploy.VOLUMES}}
            answers = {'inspect': '{"tables":{"actors":1}}', 'content-manifest': '{"sha256":"s","documents":[],"projects":[]}', 'migrate': '{"status":"migrated"}',
                       'backup': '{"status":"backed_up","path":"/backups/x.dump","bytes":1}', 'backfill-chunks': '{"status":"backfilled","enqueued":0}'}

            def run(instance, command, timeout=120, extra_env=None):
                commands.append(command)
                if command[-3:] == ['config', '--format', 'json']:
                    return json.dumps(effective)
                if command[:2] == ['docker', 'run']:
                    checked.append(command)
                    image = next(n for n, part in enumerate(command) if part.startswith('kairos-') and part.endswith(':latest'))
                    self.assertEqual({command[n + 1] for n, part in enumerate(command[:image]) if part == '-e'}, set(extra_env), 'the names in the command, the values in its environment')
                    kept = {name: value for name, value in deploy.os.environ.items() if not name.startswith(('MEMORY_', 'KAIROS_'))}
                    done = subprocess.run([sys.executable, *command[image + 1:]], capture_output=True, text=True, timeout=60,
                                          env=dict(kept, **extra_env, PYTHONPATH=deploy.os.pathsep.join((str(self.ROOT / 'server'), str(self.ROOT / 'mcp')))))
                    self.assertEqual(done.returncode, 0, done.stderr)
                    return done.stdout
                verb = next((part for part in command if part in answers), None) if 'memory-admin' in command else None
                return answers[verb] if verb else ''
            with patch.object(deploy.Deployment, 'run', run), patch.object(deploy, 'verify_runtime', return_value={'mcp_checked': False, 'reason': deploy.NO_PASSWORD}), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                code = deploy.main(['--apply', '--secret-dir', str(directory)], root)
            return code, err.getvalue(), json.loads((root / '.private/deployment-status.json').read_text(encoding='utf-8')), commands, checked

    def test_the_settings_are_checked_after_the_build_and_before_the_copy(self):
        self.assertEqual(deploy.PHASES[deploy.PHASES.index('build'):deploy.PHASES.index('backup') + 1], ('build', 'settings', 'database', 'inspect', 'backup'))
        code, err, report, commands, checked = self.deploy()
        self.assertEqual((code, report['status']), (0, 'complete'), err)
        self.assertEqual(tuple(report['phases']), deploy.PHASES)
        self.assertEqual([command[command.index('-c') - 1] for command in checked], ['kairos-api:latest', 'kairos-api:latest', 'kairos-worker:latest', 'kairos-operator:latest', 'kairos-mcp:latest'])
        for command in checked:
            self.assertEqual(command[command.index('--network') + 1], 'none')
            self.assertFalse({'-v', '--volume', '--mount'} & set(command))
        copy = next(n for n, command in enumerate(commands) if 'memory-admin' in command and 'backup' in command)
        self.assertLess(next(n for n, command in enumerate(commands) if 'build' in command), commands.index(checked[0]))
        self.assertLess(commands.index(checked[-1]), copy)

    def test_the_guide_has_a_row_for_each_phase_in_its_order(self):
        for name in ('operations-upgrade.md', 'operations-upgrade.es.md'):
            table = re.findall(r'^\| `([a-z_]+)` \|', (self.ROOT / 'docs' / name).read_text(encoding='utf-8'), re.MULTILINE)
            self.assertEqual([phase for phase in table if phase in deploy.PHASES], list(deploy.PHASES), name)

    def test_a_value_that_a_service_refuses_stops_there_and_is_named_without_the_value(self):
        for variables, services in (({'MEMORY_REQUEST_TIMEOUT': '-8191'}, ('memory-api',)), ({'MEMORY_MAX_ATTEMPTS': 'eight-thousand'}, ('memory-worker',)), ({'MEMORY_POOL_MIN': '40'}, ('memory-api, memory-worker',)),
                                    ({'MEMORY_CHUNK_MAX': '8191'}, ('memory-api, memory-worker, memory-admin',)), ({'MEMORY_VECTOR_INDEXES': 'synthetic-secret'}, ('memory-api, memory-worker, memory-admin',)),
                                    ({'KAIROS_API_TIMEOUT': '8191'}, ('memory-mcp',)), ({'MEMORY_SESSION_TTL': '8191d', 'MEMORY_WORKER_DB_BACKOFF_MAX': '-8191'}, ('memory-api', 'memory-worker'))):
            with self.subTest(variables=variables):
                code, err, report, commands, _ = self.deploy(**variables)
                self.assertEqual((code, report['status'], report['failed_phase']), (1, 'failed', 'settings'), err)
                for name, service in zip(variables, services):
                    self.assertIn(f'{name} ({service})', report['message'])
                self.assertNotRegex(err + json.dumps(report), '8191|eight-thousand|synthetic-secret')
                self.assertIn('was not migrated', err)
                self.assertIn('--rollback reads the same .env', err)
                self.assertFalse([command for command in commands if {'up', 'stop', 'memory-admin'} & set(command[command.index('compose') + 1:] if 'compose' in command else [])
                                  and not {'config', 'build', 'exec', 'ps'} & set(command)], 'neither the database nor a service was touched')

    def test_a_failure_to_start_says_that_a_rollback_reads_the_same_env(self):
        for phase in ('settings', 'start', 'rollback'):
            self.assertIn('--rollback reads the same .env', deploy.failure_hints({}, phase)[-1])


class BackupTimeoutTests(unittest.TestCase):
    """O-03 / CA-04: `content-manifest`, `backup` (and `verify-backup`) get `--backup-timeout` (3,600 s by default) instead of the 120 s of `operator()`; the other phases keep theirs."""
    LONG = ('content-manifest', 'backup', 'verify-backup')

    def phases(self, **changes):
        from memory_platform.tests.test_deploy_isolation import IsolatedDeploymentTests
        helper = IsolatedDeploymentTests('migrate_run')
        instance, commands = helper.migrate_run(**changes)
        verbs = []
        for command, timeout in zip(commands, helper.timeouts):
            if 'run' in command and 'memory-admin' in command[command.index('run'):]:  # the service after `run`, not the profile of every command
                verbs.append((next(part for part in command if part in ('inspect', 'content-manifest', 'backup', 'verify-backup', 'migrate', 'bootstrap', 'backfill-chunks')), timeout, command))
        return instance, verbs

    def test_the_default_is_3600_seconds_for_the_long_commands_and_it_is_in_the_report(self):
        instance, verbs = self.phases()
        long_ones = [(verb, timeout) for verb, timeout, _ in verbs if verb in self.LONG]
        self.assertEqual(long_ones, [('content-manifest', 3600), ('backup', 3600), ('verify-backup', 3600), ('content-manifest', 3600), ('content-manifest', 3600)])
        self.assertEqual(deploy.BACKUP_TIMEOUT_SECONDS, 3600)
        self.assertEqual(instance.report['backup_timeout_seconds'], 3600)

    def test_a_restore_reads_the_content_once_and_with_the_service_running(self):
        """Its database was compared and migrated before the service stopped. To read it all twice more would make the stop longer, and a failure there would leave Kairos stopped."""
        from memory_platform.tests.test_deploy_isolation import deploy as isolated  # the module that `phases` runs
        real = isolated.Deployment.start_phase
        with patch.object(isolated.Deployment, 'start_phase', lambda instance: real(instance, copy=False)):
            instance, verbs = self.phases()
        self.assertEqual([verb for verb, _, _ in verbs], ['inspect', 'migrate', 'backfill-chunks', 'content-manifest'])
        self.assertEqual(instance.report['status'], 'complete')

    def test_an_explicit_timeout_is_propagated_to_every_long_command(self):
        instance, verbs = self.phases(backup_timeout=7200)
        self.assertEqual({timeout for verb, timeout, _ in verbs if verb in self.LONG}, {7200})
        self.assertEqual(instance.report['backup_timeout_seconds'], 7200)

    def test_the_other_phases_keep_their_own_timeouts(self):
        _, verbs = self.phases(backup_timeout=7200)
        others = {verb: timeout for verb, timeout, _ in verbs if verb not in self.LONG}
        self.assertEqual(others, {'inspect': 120, 'migrate': deploy.MIGRATE_TIMEOUT_SECONDS, 'backfill-chunks': deploy.BACKFILL_TIMEOUT_SECONDS})

    def test_a_long_command_runs_in_a_named_container_that_the_deployment_can_stop(self):
        _, verbs = self.phases()
        for verb, _, command in verbs:
            if verb in self.LONG:
                name = command[command.index('--name') + 1]
                self.assertRegex(name, r'^kairos-deploy-' + verb + r'-[0-9a-f]{10}$')
                self.assertNotIn('knowledge-graphs', name)
                self.assertLess(command.index('--name'), command.index('memory-admin', command.index('run')))
            else:  # fix4 (gap 3): every `compose run` has a name its `reap` can stop, so an interruption never leaves a migration running next to a retry
                name = command[command.index('--name') + 1]
                self.assertRegex(name, r'^kairos-deploy-' + verb + r'-[0-9a-f]{10}$')

    def test_the_google_account_of_the_administrator_is_only_for_a_first_installation(self):
        for argv in (['--google-email', 'admin@example.com'], ['--apply', '--google-email', 'admin@example.com'], ['--apply', '--rollback', '--google-email', 'admin@example.com']):
            with self.subTest(argv=argv), patch.object(deploy.subprocess, 'run') as run, contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit):
                deploy.main(argv)
            run.assert_not_called()
            self.assertIn('link-identity', said.getvalue())

    def test_an_invalid_timeout_is_refused_by_the_deployment_and_by_the_command_line(self):
        for bad in (0, -5, True, 86401, '10', 1.5):
            with self.subTest(bad=bad), workspace() as root, self.assertRaises(deploy.DeploymentError):
                deploy.Deployment(arguments(backup_timeout=bad), root)
        with workspace() as root:
            self.assertEqual(deploy.Deployment(arguments(backup_timeout=86400), root).backup_timeout, 86400)
        for argv in (['--backup-timeout', '0'], ['--backup-timeout', '86401'], ['--backup-timeout', 'soon'], ['--apply', '--backup-timeout', '-1']):
            with self.subTest(argv=argv), patch.object(deploy.subprocess, 'run') as run, contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                deploy.main(argv)
            self.assertEqual(raised.exception.code, 2)
            run.assert_not_called()

    def test_the_plan_states_the_timeout(self):
        for argv, expected in (([], 3600), (['--backup-timeout', '90'], 90)):
            with patch.object(deploy.subprocess, 'run'), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(deploy.main(argv), 0)
            self.assertEqual(json.loads(output.getvalue())['backup_timeout_seconds'], expected)

    def test_a_retention_that_env_sets_is_named_in_the_plan_and_in_the_report_without_its_value(self):
        """Up to 0.8.0 it did nothing there. Now the next `prune-tables` deletes by it."""
        def run(argv, root):
            seen = []
            with patch.object(deploy.subprocess, 'run'), patch.object(deploy.Deployment, 'apply', lambda self: seen.append(self.report)), patch.object(deploy.Deployment, 'rollback', lambda self: seen.append(self.report)), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(deploy.main(argv, root), 0)
            return out.getvalue(), err.getvalue(), seen
        with workspace() as root, patch.dict(deploy.os.environ):
            for name in [name for name in deploy.os.environ if name.startswith('MEMORY_RETENTION_')]:
                del deploy.os.environ[name]
            for quiet in ('', 'MEMORY_POOL_MAX=20\n#MEMORY_RETENTION_EVENTS_DAYS=8191\nMEMORY_RETENTION_EVENTS_DAYS=\nMEMORY_RETENTION_JOBS_FAILED_DAYS= # not yet\nMEMORY_RETENTION_NO_SUCH_DAYS=5\n'):
                (root / '.env').write_text(quiet, encoding='utf-8')
                self.assertNotIn('RETENTION', run([], root)[1])
            (root / '.env').write_text('MEMORY_RETENTION_EVENTS_DAYS=8191\r\nexport MEMORY_RETENTION_AUDIT_EVENTS_DAYS="8192"\r\n', encoding='utf-8')
            for argv in ([], ['--rollback'], ['--apply'], ['--apply', '--rollback']):
                with self.subTest(argv=argv):
                    out, err, seen = run(argv, root)
                    self.assertEqual(err.count('WARNING: MEMORY_RETENTION_AUDIT_EVENTS_DAYS, MEMORY_RETENTION_EVENTS_DAYS: '), 2 if '--apply' in argv else 1)
                    for text in ('cannot be undone', 'prune-tables --dry-run'):
                        self.assertIn(text, err)
                    for report in seen:
                        self.assertIn('MEMORY_RETENTION_EVENTS_DAYS', report['warnings'][0])
                    self.assertEqual(len(seen), '--apply' in argv)
                    self.assertNotRegex(out + err + json.dumps(seen), '819[12]')
            known = set(re.findall(r'MEMORY_RETENTION_[A-Z_]+_DAYS', (Path(__file__).parents[3] / 'docker-compose.yml').read_text(encoding='utf-8')))
            (root / '.env').write_text(''.join(f'{name}=5\n' for name in known), encoding='utf-8')
            self.assertEqual(set(deploy.retention_warning(root, deploy.DEFAULT_PROJECT).split(': ')[0].split(', ')), known, 'the ones that Compose passes, and no other')
            self.assertIsNone(deploy.retention_warning(root, 'kairos-rehearsal-synthetic'), 'a rehearsal does not read the .env of the installation')

    def test_an_override_file_that_compose_would_read_is_never_ignored_in_silence(self):
        def run(argv, root):
            with patch.object(deploy.subprocess, 'run'), patch.object(deploy.Deployment, 'apply'), patch.object(deploy.Deployment, 'rollback'), \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(deploy.main(argv, root), 0)
            return out.getvalue(), err.getvalue()
        for name in deploy.OVERRIDE_FILES:
            with workspace() as root:
                self.assertNotIn('override', run([], root)[1])
                (root / name).write_text('services: {}', encoding='utf-8')
                for argv in ([], ['--rollback'], ['--apply'], ['--apply', '--rollback']):
                    with self.subTest(name=name, argv=argv):
                        out, err = run(argv, root)
                        self.assertEqual(err.count(name + ': not used.'), 2 if '--apply' in argv else 1, 'and again at the end of what changed the services')
                        self.assertIn('docker compose --profile memory up -d (', err)  # every service: the deployment recreates ollama too
                        self.assertIn('ollama', err)
                        self.assertIn('"Changes that are not a variable"', err)
                        if '--apply' not in argv:
                            self.assertNotIn('override', json.dumps(json.loads(out)))
                self.assertIsNone(deploy.override_warning(root, 'kairos-rehearsal-synthetic'), 'a rehearsal never touches the installation')

    def test_the_override_file_is_in_the_report_and_not_in_the_commands(self):
        with workspace() as root:
            (root / 'docker-compose.override.yml').write_text('services: {}', encoding='utf-8')
            seen = []
            with patch.object(deploy.subprocess, 'run'), patch.object(deploy.Deployment, 'apply', lambda self: seen.append((self.report['warnings'], self.compose))), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(deploy.main(['--apply'], root), 0)
            (warnings, command), = seen
            self.assertIn('docker-compose.override.yml', warnings[0])
            self.assertFalse([part for part in command if 'override' in str(part)])

    def test_a_command_that_times_out_has_its_container_stopped_and_removed_and_the_error_is_kept(self):
        with workspace() as root:
            instance = deploy.Deployment(arguments(), root)
            calls = []

            def record(command, **kwargs):
                calls.append(command)
                return Mock(returncode=0)
            with patch.object(instance, 'run', side_effect=deploy.DeploymentError('Command unavailable or timed out')) as run, patch.object(deploy.subprocess, 'run', side_effect=record):
                with self.assertRaises(deploy.DeploymentError) as raised:
                    instance.long_operator('backup', '--output', '/backups/x.dump')
            self.assertIn('timed out', str(raised.exception))
            self.assertEqual(run.call_args.kwargs['timeout'], 3600)
            compose = run.call_args.args[0]
            name = compose[compose.index('--name') + 1]
            self.assertEqual(calls, [['docker', 'stop', '--time', '20', name], ['docker', 'rm', '--force', '--volumes', name]])
            self.assertEqual(instance.report['reaped_containers'], [name])

    def test_a_failing_stop_does_not_hide_the_timeout_and_a_command_that_succeeds_is_not_reaped(self):
        with workspace() as root:
            instance = deploy.Deployment(arguments(), root)
            with patch.object(instance, 'run', side_effect=deploy.DeploymentError('timed out')), patch.object(deploy.subprocess, 'run', side_effect=OSError('docker is gone')):
                with self.assertRaises(deploy.DeploymentError):
                    instance.long_operator('content-manifest')
            instance = deploy.Deployment(arguments(), root)
            with patch.object(instance, 'run', return_value='{"sha256": "s"}'), patch.object(deploy.subprocess, 'run') as docker:
                self.assertEqual(instance.long_operator('content-manifest'), {'sha256': 's'})
            docker.assert_not_called()
            self.assertNotIn('reaped_containers', instance.report)


class McpServiceTests(unittest.TestCase):
    """T-40 (CA-09): `memory-mcp` lives on a network of its own with `memory-api` alone: no database, no secrets, no model proxy."""

    @classmethod
    def setUpClass(cls):
        import yaml
        cls.root = Path(__file__).parents[3]
        cls.compose = yaml.safe_load((cls.root / 'docker-compose.yml').read_text(encoding='utf-8'))
        cls.service = cls.compose['services']['memory-mcp']

    def test_the_service_has_no_secrets_no_dsn_and_only_the_api_address(self):
        self.assertNotIn('secrets', self.service)
        environment = self.service['environment']
        self.assertEqual(environment['KAIROS_API_URL'], 'http://memory-api:8790')
        self.assertEqual(sorted(environment), ['KAIROS_ALLOWED_ORIGINS', 'KAIROS_API_TIMEOUT', 'KAIROS_API_URL', 'KAIROS_MAX_BODY_BYTES', 'KAIROS_PUBLIC_URL', 'KAIROS_VALIDATION_THREADS'])  # the whole configuration of the component
        # An installation from before Google sign-in may have no MEMORY_PUBLIC_URL: the variable then arrives empty and kairos-mcp starts as before (T-56)
        self.assertEqual(environment['KAIROS_PUBLIC_URL'], '${MEMORY_PUBLIC_URL:-}')
        self.assertFalse([key for key in environment if key.startswith('MEMORY_')], 'kairos-mcp takes no MEMORY_* setting')
        self.assertFalse([key for key in environment if 'DSN' in key or 'PASSWORD' in key or 'SECRET' in key])

    def test_the_service_is_on_the_mcp_network_only_and_that_network_is_internal(self):
        networks = self.service['networks']
        self.assertEqual(list(networks), ['mcp'])
        for forbidden in ('memory-data', 'inference', 'egress', 'webui'):
            self.assertNotIn(forbidden, networks)
        self.assertIs(self.compose['networks']['mcp']['internal'], True)

    def test_only_memory_api_shares_the_mcp_network(self):
        members = {name for name, value in self.compose['services'].items() if 'mcp' in (value.get('networks') or [])}
        self.assertEqual(members, {'memory-api', 'memory-mcp', 'memory-web'})  # memory-web routes /mcp to this service (T-52)

    def test_the_image_is_built_from_the_component_alone_and_waits_for_the_api(self):
        self.assertEqual(self.service['image'], 'kairos-mcp:latest')
        self.assertEqual(self.service['build']['context'], './mcp')
        self.assertEqual(self.service['depends_on']['memory-api']['condition'], 'service_healthy')
        self.assertIn('memory', self.service['profiles'])
        self.assertIn('/health/live', json.dumps(self.service['healthcheck']))

    def test_the_deployment_script_builds_starts_and_plans_the_service(self):
        self.assertIn('memory-mcp', deploy.SERVICES)
        with patch.object(deploy.subprocess, 'run'), contextlib.redirect_stdout(io.StringIO()) as output:
            deploy.main([])
        self.assertIn('memory-mcp', json.loads(output.getvalue())['services'])

    def test_egress_starts_explicitly_and_shares_the_isolated_api_image(self):
        import yaml
        self.assertIn('memory-egress', deploy.SERVICES)
        override = yaml.safe_load(deploy.isolation_override('kairos-rehearsal', 18790, 15173).replace('!override', ''))
        self.assertEqual(override['services']['memory-egress']['image'], override['services']['memory-api']['image'])
        self.assertEqual(override['networks']['oidc-egress']['name'], 'kairos-rehearsal_oidc-egress')

    def test_a_rehearsal_gets_its_own_image_and_network_for_the_service(self):
        import yaml
        override = yaml.load(deploy.isolation_override('kairos-rehearsal', 18790, 15173).replace('!override', ''), Loader=yaml.SafeLoader)
        self.assertEqual(override['services']['memory-mcp']['image'], 'rehearsal-kairos-rehearsal-mcp:latest')
        self.assertEqual(override['networks']['mcp']['name'], 'kairos-rehearsal_mcp')

    def test_the_new_network_of_an_upgrade_is_created_by_the_start_not_a_missing_infrastructure_error(self):
        # The start creates these networks on upgrade; a missing pre-existing network still stops deployment.
        self.assertEqual(deploy.NEW_NETWORKS, ('mcp', 'portal-api', 'portal-edge', 'oidc-egress'))

    def test_the_diagnosis_knows_the_service_and_its_network(self):
        source = (self.root / 'scripts' / 'diagnose-deployment.py').read_text(encoding='utf-8')
        self.assertIn("'memory-mcp'", source)
        self.assertIn('knowledge-graphs_mcp', source)
        self.assertIn("'memory-egress'", source)
        self.assertIn('knowledge-graphs_oidc-egress', source)

    def test_the_diagnosis_hides_every_secret_of_the_directory(self):
        spec = importlib.util.spec_from_file_location('diagnose', self.root / 'scripts' / 'diagnose-deployment.py')
        diagnose = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(diagnose)
        with tempfile.TemporaryDirectory() as folder:
            values = {name: f'synthetic value of {name}' for name in ('postgres_password', 'dsn', 'bootstrap_password', 'google_client_secret')}
            for name, value in values.items():
                (Path(folder) / name).write_text(value + '\n', encoding='utf-8')
            with patch.object(diagnose.deploy, 'read_env', return_value={'MEMORY_SECRETS_DIR': folder}):
                redact = diagnose.redactor()
            for name, value in values.items():
                with self.subTest(secret=name):
                    self.assertNotIn(value, redact(f'log line with {value} in it'))

    def test_the_diagnosis_inspects_both_portal_networks(self):
        spec = importlib.util.spec_from_file_location('diagnose', self.root / 'scripts' / 'diagnose-deployment.py')
        diagnose = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(diagnose)
        result = Mock(returncode=0, stdout='', stderr='')
        with patch.object(diagnose.subprocess, 'run', return_value=result) as run, contextlib.redirect_stdout(io.StringIO()):
            diagnose.main()
        networks = [args[0][-1] for args, _ in run.call_args_list if args[0][:3] == ['docker', 'network', 'inspect']]
        for name in ('knowledge-graphs_portal-api', 'knowledge-graphs_portal-edge'):
            self.assertIn(name, networks)
