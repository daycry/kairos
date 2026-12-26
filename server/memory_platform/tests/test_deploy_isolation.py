"""An isolated rehearsal (--project-name) can never reach the installed project's names, volumes or ports."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from memory_platform.tests.test_admin import workspace as temporary_workspace

spec = importlib.util.spec_from_file_location('kairos_deploy_isolation', Path(__file__).parents[3] / 'scripts/deploy-memory.py')
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)

COMPOSE = Path(__file__).parents[3] / 'docker-compose.yml'


@contextlib.contextmanager
def workspace():
    with temporary_workspace() as parent:
        root = parent / 'checkout'
        root.mkdir()
        yield root


def arguments(**changes):
    values = dict(apply=True, fresh=False, secret_dir=None, verify_key_file=None)
    values.update(changes)
    return SimpleNamespace(**values)


class IsolationValidationTests(unittest.TestCase):
    def test_the_rehearsal_portal_subnet_must_be_an_aligned_ipv4_slash_28(self):
        for subnet in ('192.0.2.0/30', '192.0.2.1/28'):
            with self.subTest(subnet=subnet), self.assertRaisesRegex(deploy.DeploymentError, 'aligned IPv4 /28'):
                deploy.isolation_override('kairos-rehearsal', 18790, 15173, portal_subnet=subnet)

    def test_default_project_keeps_its_names_and_rejects_rehearsal_ports(self):
        deploy.validate_isolation('knowledge-graphs', 8790, 5173)
        self.assertEqual(deploy.project_volumes('knowledge-graphs'), deploy.VOLUMES)
        with self.assertRaises(deploy.DeploymentError):
            deploy.validate_isolation('knowledge-graphs', 18790, 15173)

    def test_isolated_names_and_ports_are_checked(self):
        deploy.validate_isolation('kairos-rehearsal', 18790, 15173)
        for name in ('knowledge-graphs-two', 'knowledge', 'Kairos', 'kairos_rehearsal', '-x', 'a' * 41, ''):
            with self.assertRaises(deploy.DeploymentError, msg=name):
                deploy.validate_isolation(name, 18790, 15173)
        for ports in ((8790, 15173), (18790, 5173), (18790, 18790), (80, 15173), (18790, 70000)):
            with self.assertRaises(deploy.DeploymentError, msg=str(ports)):
                deploy.validate_isolation('kairos-rehearsal', *ports)

    def test_override_replaces_every_fixed_name_port_and_installed_image_of_the_compose_file(self):
        import yaml
        base = yaml.safe_load(COMPOSE.read_text(encoding='utf-8'))
        text = deploy.isolation_override('kairos-rehearsal', 18790, 15173)
        override = yaml.load(text.replace('!override', ''), Loader=yaml.SafeLoader)
        self.assertNotIn('knowledge-graphs', text)
        for kind in ('networks', 'volumes'):
            for key, value in (base.get(kind) or {}).items():
                if isinstance(value, dict) and str(value.get('name', '')).startswith('knowledge-graphs'):
                    self.assertTrue(override[kind][key]['name'].startswith('kairos-rehearsal_'), (kind, key))
        for service, value in base['services'].items():
            if str(value.get('image', '')).startswith('kairos-'):
                self.assertTrue(override['services'][service]['image'].startswith('rehearsal-kairos-rehearsal-'), service)
            if value.get('ports'):
                self.assertEqual(len(override['services'][service]['ports']), len(value['ports']), service)
        self.assertEqual(override['services']['memory-api']['ports'], ['127.0.0.1:18790:8790'])
        self.assertEqual(override['services']['memory-web']['ports'], ['127.0.0.1:15173:8080'])
        self.assertEqual(base['services']['memory-postgres']['build']['target'], 'postgres-pgvector')


    def test_isolated_portal_subnets_and_addresses_differ_from_the_installed_ones(self):
        import ipaddress
        import yaml

        base = yaml.safe_load(COMPOSE.read_text(encoding='utf-8'))
        override = yaml.load(deploy.isolation_override('kairos-rehearsal', 18790, 15173).replace('!override', ''), Loader=yaml.SafeLoader)
        for name in ('portal-api', 'portal-edge'):
            self.assertIn(name, override['networks'])
        installed = [ipaddress.ip_network(base['networks'][link]['ipam']['config'][0]['subnet'].split(':-')[1][:-1])
                     for link in ('portal-api', 'portal-edge')]
        api, web = (override['services'][service] for service in ('memory-api', 'memory-web'))
        edge, link = (override['networks'][name]['ipam']['config'][0] for name in ('portal-edge', 'portal-api'))
        for new in (edge, link):
            subnet = ipaddress.ip_network(new['subnet'])
            self.assertFalse(any(subnet.overlaps(old) for old in installed))
            self.assertIn(ipaddress.ip_address(new['gateway']), subnet)
        self.assertFalse(ipaddress.ip_network(edge['subnet']).overlaps(ipaddress.ip_network(link['subnet'])))
        nginx, upstream = (service['networks']['portal-api']['ipv4_address'] for service in (web, api))
        self.assertEqual(web['extra_hosts']['memory-api'], upstream)
        self.assertEqual(api['environment']['MEMORY_TRUSTED_PROXIES'], f"{nginx}/32,{edge['gateway']}/32")
        self.assertEqual(len({nginx, upstream, link['gateway']}), 3)
        for address in (nginx, upstream):
            self.assertIn(ipaddress.ip_address(address), ipaddress.ip_network(link['subnet']))


class IsolatedDeploymentTests(unittest.TestCase):
    def secrets(self, root):
        (root / 'docker-compose.yml').write_text(COMPOSE.read_text(encoding='utf-8'), encoding='utf-8')
        folder = root.parent / 'rehearsal-secrets'
        folder.mkdir()
        folder.chmod(0o700)
        for name in ('postgres_password', 'dsn', 'bootstrap_password'):
            (folder / name).write_text('synthetic-only', encoding='utf-8')
        return folder

    def test_prepare_uses_the_rehearsal_portal_subnet_from_its_environment_file(self):
        import yaml

        with workspace() as root:
            secrets = self.secrets(root)
            instance = deploy.Deployment(arguments(secret_dir=str(secrets), project_name='kairos-rehearsal',
                                                   api_port=18790, web_port=15173), root)
            instance.private.mkdir(parents=True)
            (instance.private / 'memory-platform.env').write_text(
                f'MEMORY_SECRETS_DIR={secrets.as_posix()}\nMEMORY_REHEARSAL_PORTAL_SUBNET=192.0.2.32/28\n',
                encoding='utf-8')
            effective = {'secrets': {'memory_postgres': {'file': str(secrets / 'postgres_password')}},
                         'volumes': {str(i): {'name': name} for i, name in enumerate(instance.volumes)}}
            with patch.object(instance, 'run', return_value=json.dumps(effective)), contextlib.redirect_stdout(io.StringIO()):
                instance.prepare()
            override_path = instance.private / 'compose.override.yml'
            override = yaml.safe_load(override_path.read_text(encoding='utf-8').replace('!override', ''))
            for name, subnet in (('portal-api', '192.0.2.32/29'), ('portal-edge', '192.0.2.40/29')):
                self.assertEqual(override['networks'][name]['ipam']['config'][0]['subnet'], subnet)

    def test_isolated_run_uses_only_its_own_project_files_names_and_environment(self):
        with workspace() as root:
            (root / '.env').write_text('MEMORY_SECRETS_DIR=/installed/secrets\n', encoding='utf-8')
            (root / '.private').mkdir()
            (root / '.private' / 'memory-platform.env').write_text('MEMORY_SECRETS_DIR=/installed/secrets\n', encoding='utf-8')
            secrets = self.secrets(root)
            own = root / '.private' / 'rehearsal-kairos-rehearsal'
            own.mkdir()
            (own / 'memory-platform.env').write_text('MEMORY_SECRETS_DIR=' + secrets.as_posix() + '\n', encoding='utf-8')
            instance = deploy.Deployment(arguments(secret_dir=str(secrets), project_name='kairos-rehearsal', api_port=18790, web_port=15173), root)
            self.assertEqual(instance.private, own)
            self.assertEqual(instance.environment['MEMORY_ALLOWED_ORIGINS'], 'http://127.0.0.1:15173,http://localhost:15173')

            def run(command, **kwargs):
                if command[-3:] == ['config', '--format', 'json']:
                    return json.dumps({'secrets': {'memory_postgres': {'file': str(secrets / 'postgres_password')}}, 'volumes': {str(i): {'name': n} for i, n in enumerate(instance.volumes)}})
                if command[-1] == 'inspect':
                    return '{"tables":{}}'
                return ''
            with patch.object(instance, 'run', side_effect=run) as calls, contextlib.redirect_stdout(io.StringIO()), self.assertRaises(deploy.DeploymentError):
                instance.apply()
            commands = [call.args[0] for call in calls.call_args_list]
            joined = '\n'.join(' '.join(command) for command in commands)
            self.assertNotIn('knowledge-graphs', joined)
            self.assertNotIn(str(root / '.env'), joined)
            self.assertNotIn(str(root / '.private' / 'memory-platform.env'), joined)
            override = own / 'compose.override.yml'
            preflight = next(command for command in commands if command[-3:] == ['config', '--format', 'json'])
            temporary_override = Path(preflight[max(i for i, part in enumerate(preflight) if part == '-f') + 1])
            self.assertEqual(temporary_override.name, override.name)
            self.assertNotEqual(temporary_override, override)
            self.assertFalse(temporary_override.exists())
            compose = next(command for command in commands if 'build' in command)
            self.assertEqual(compose[2:4], ['-p', 'kairos-rehearsal'])
            self.assertEqual(compose.count('--env-file'), 1)
            self.assertEqual(compose[compose.index('--env-file') + 1], str(own / 'memory-platform.env'))
            self.assertIn(str(override), compose)
            self.assertIn('kairos-rehearsal_memory-postgres-data', joined)
            self.assertIn('memory-postgres', next(c for c in commands if 'build' in c))
            self.assertFalse((root / '.private' / 'deployment-status.json').exists())

    def test_default_run_is_unchanged_and_passes_no_environment_override(self):
        with workspace() as root:
            instance = deploy.Deployment(arguments(), root)
            self.assertEqual((instance.project, instance.private, instance.volumes, instance.environment), ('knowledge-graphs', root / '.private', deploy.VOLUMES, None))
            self.assertEqual(instance.compose[:4], ['docker', 'compose', '-p', 'knowledge-graphs'])
            with patch.object(deploy.subprocess, 'run') as run:
                run.return_value = SimpleNamespace(returncode=0, stdout='ok\n', stderr='')
                instance.run(['docker', 'version'])
            self.assertIsNone(run.call_args.kwargs['env'])

    def test_build_phase_includes_the_postgres_image(self):
        source = (Path(__file__).parents[3] / 'scripts/deploy-memory.py').read_text(encoding='utf-8')
        self.assertRegex(source, re.compile(r"\['build', 'memory-postgres', \*SERVICES, 'memory-admin'\]"))

    def isolated(self, root, project='kairos-rehearsal', with_env=True):
        secrets = self.secrets(root)
        own = root / '.private' / ('rehearsal-' + project)
        own.mkdir(parents=True)
        if with_env:
            (own / 'memory-platform.env').write_text('MEMORY_SECRETS_DIR=' + secrets.as_posix() + '\n', encoding='utf-8')
        return deploy.Deployment(arguments(secret_dir=str(secrets), project_name=project, api_port=18790, web_port=15173), root), secrets

    def test_project_named_kairos_cannot_produce_installed_image_tags(self):
        import yaml
        text = deploy.isolation_override('kairos', 18790, 15173)
        override = yaml.load(text.replace('!override', ''), Loader=yaml.SafeLoader)
        base = yaml.safe_load(COMPOSE.read_text(encoding='utf-8'))
        installed = {value['image'] for value in base['services'].values() if 'image' in value}
        generated = {value['image'] for value in override['services'].values()}
        self.assertFalse(installed & generated)
        self.assertTrue(all(tag.startswith('rehearsal-kairos-') for tag in generated))
        deploy.validate_isolation('kairos', 18790, 15173)
        deploy.check_isolation_names('kairos', COMPOSE.read_text(encoding='utf-8'))

    def test_a_colliding_generated_name_is_refused(self):
        forced = COMPOSE.read_text(encoding='utf-8') + '\n  x:\n    image: rehearsal-clash-api:latest\n'
        with self.assertRaises(deploy.DeploymentError):
            deploy.check_isolation_names('clash', forced)

    def test_existing_private_subdirectory_of_somebody_else_is_never_adopted(self):
        with workspace() as root:
            stray = root / '.private' / 'rehearsal-clash'
            stray.mkdir(parents=True)
            (stray / 'notes.txt').write_text('not ours', encoding='utf-8')
            with self.assertRaises(deploy.DeploymentError):
                deploy.Deployment(arguments(project_name='clash', api_port=18790, web_port=15173), root)
            (stray / 'notes.txt').unlink()
            (stray / 'compose.override.yml').write_text('x', encoding='utf-8')
            deploy.Deployment(arguments(project_name='clash', api_port=18790, web_port=15173), root)

    def test_isolated_environment_drops_memory_compose_and_kairos_variables(self):
        with workspace() as root, patch.dict('os.environ', {'MEMORY_SECRETS_DIR': '/installed/secrets', 'MEMORY_DSN_FILE': '/x', 'COMPOSE_FILE': 'other.yml', 'KAIROS_X': '1', 'PATH_KEEP': 'yes'}):
            instance, _ = self.isolated(root)
            for name in ('MEMORY_SECRETS_DIR', 'MEMORY_DSN_FILE', 'COMPOSE_FILE', 'KAIROS_X'):
                self.assertNotIn(name, instance.environment)
            self.assertEqual(instance.environment['PATH_KEEP'], 'yes')
            self.assertIn('MEMORY_ALLOWED_ORIGINS', instance.environment)

    def test_isolated_run_needs_its_own_env_file_before_any_compose_call(self):
        with workspace() as root, patch.dict('os.environ', {'MEMORY_SECRETS_DIR': '/installed/secrets'}):
            instance, secrets = self.isolated(root, with_env=False)
            commands = []
            with patch.object(instance, 'run', side_effect=lambda command, **kw: commands.append(command) or ''), contextlib.redirect_stdout(io.StringIO()), self.assertRaises(deploy.DeploymentError) as raised:
                instance.apply()
            self.assertIn('needs its own', str(raised.exception))
            self.assertFalse(any(command[:2] == ['docker', 'compose'] for command in commands))

    def migrate_run(self, backfill_answer=None, fail_stop=False, fail_when=None, verify_answer=None, restore_answer=None, expect_failure=False, project='kairos-rehearsal', probe_running=None, backup_running=None, config_files=None, alerts_running=None, alerts_module='yes', **changes):
        """Run the isolated apply() with a fake runner; returns (instance, ordered compose/operator commands)."""
        with workspace() as root:
            secrets = self.secrets(root)
            own = root / '.private' / ('rehearsal-' + project)
            own.mkdir(parents=True)
            (own / 'memory-platform.env').write_text('MEMORY_SECRETS_DIR=' + secrets.as_posix() + '\n', encoding='utf-8')
            instance = deploy.Deployment(arguments(secret_dir=str(secrets), project_name=project, api_port=18790, web_port=15173, **changes), root)
            commands = []
            self.timeouts = []  # the timeout of each call of `commands`, in step
            self.extra_envs = []  # the extra environment of each call (where a secret may travel), in step
            answers = {'inspect': '{"tables":{"actors":1}}', 'content-manifest': '{"sha256":"s","documents":[],"projects":[]}',
                       'backup': '{"status":"backed_up","path":"/backups/kairos-before-20261116T090000000000Z.dump","bytes":1}', 'migrate': '{"status":"migrated"}',
                       'verify-backup': verify_answer or '{"status":"verified","encrypted":false,"bytes":1}',
                       'backfill-chunks': backfill_answer or '{"status":"backfilled","enqueued":7,"remaining":0,"batches":1,"embedding_filled":0}'}

            def run(command, **kwargs):
                commands.append(command)
                self.timeouts.append(kwargs.get('timeout'))
                self.extra_envs.append(kwargs.get('extra_env'))
                if fail_stop and 'stop' in command:
                    raise RuntimeError('stop failed')
                if fail_when and fail_when(command):
                    raise deploy.DeploymentError('simulated failure')
                if command[:2] == ['docker', 'ps'] and any('config_files' in part for part in command):  # the Compose files a running operator service was created with: by default those of this deployment
                    assert 'label=com.docker.compose.project=' + project in command and 'label=com.docker.compose.oneoff=False' in command, command  # only the question of this project is answered
                    answer = (config_files or {}).get(next(part.rsplit('=', 1)[1] for part in command if part.startswith('label=com.docker.compose.service=')), ','.join(str(root / name) for name in ('docker-compose.yml', '.private/rehearsal-' + project + '/compose.override.yml')))
                    answer = answer(root) if callable(answer) else answer  # a label that names files of the temporary root
                    if isinstance(answer, Exception):
                        raise answer
                    return answer
                if command[:2] == ['docker', 'run'] and any('memory_platform.alerts' in part for part in command):  # whether the operator image has the module of the alerts
                    if alerts_module is None:
                        raise deploy.DeploymentError('simulated failure')
                    return alerts_module
                if command[-1] == '--services':  # `compose ps --status running --services`: which services of the project are up (fix1 of phase 12: a running memory-probe is recreated)
                    return '\n'.join(['memory-api', 'memory-worker'] + (['memory-probe'] if probe_running else []) + (['memory-backup'] if backup_running else []) + (['memory-alerts'] if alerts_running else []))
                if any('restore-check' in part for part in command):
                    return restore_answer or '{"status":"restored_and_content_verified","tables":{"actors":{"rows":1,"sha256":"a"}}}'
                if command[-3:] == ['config', '--format', 'json']:
                    return json.dumps({'secrets': {'memory_postgres': {'file': str(secrets / 'postgres_password')}}, 'volumes': {str(i): {'name': n} for i, n in enumerate(instance.volumes)}})
                if 'memory-admin' in command and command[-1] in answers or 'backup' in command or 'verify-backup' in command:
                    return answers[next(part for part in command if part in answers)]
                return ''
            sleeps = []

            def sleep_guard(seconds):
                sleeps.append(seconds)
                if len(sleeps) > 200:
                    raise AssertionError('a wait that never ends')
            with patch.object(instance, 'run', side_effect=run), patch.object(deploy, 'verify_runtime', return_value={}), patch.object(deploy.time, 'sleep', side_effect=sleep_guard), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as self.stderr:
                if fail_stop:
                    with self.assertRaises(RuntimeError):
                        instance.apply()
                elif fail_when or expect_failure:
                    with self.assertRaises(deploy.DeploymentError):
                        instance.apply()
                else:
                    instance.apply()
            return instance, commands

    def test_services_are_left_running_during_migrate_by_default(self):
        instance, commands = self.migrate_run()
        stops = [n for n, command in enumerate(commands) if 'stop' in command]
        migrate = next(n for n, command in enumerate(commands) if 'memory-admin' in command and command[-1] == 'migrate')
        backfill = next(n for n, command in enumerate(commands) if 'memory-admin' in command and command[-1] == 'backfill-chunks')
        # Nothing stops before migrate; only the memory-worker stops, after migrate and right before the backfill (gap 4).
        self.assertEqual(len(stops), 1)
        self.assertTrue(migrate < stops[0] < backfill)
        self.assertEqual(commands[stops[0]][-1:], ['memory-worker'])
        self.assertNotIn('services_stopped_before_migrate', instance.report)
        self.assertTrue(instance.report['worker_stopped_before_backfill'])

    def test_opt_in_stops_api_and_worker_right_before_migrate(self):
        instance, commands = self.migrate_run(stop_services_before_migrate=True)
        stops = [n for n, command in enumerate(commands) if 'stop' in command]
        migrate = next(n for n, command in enumerate(commands) if 'memory-admin' in command and command[-1] == 'migrate')
        self.assertEqual(len(stops), 2)  # api + worker before migrate, the worker again right before the backfill
        self.assertLess(stops[0], migrate)
        self.assertEqual(commands[stops[0]][-2:], ['memory-api', 'memory-worker'])
        self.assertTrue(instance.report['services_stopped_before_migrate'])

    def test_a_failure_after_stopping_the_services_says_they_are_still_stopped(self):
        self.assertEqual(deploy.failure_hints({}, 'migrate'), [])
        self.assertNotIn('stopped before', ''.join(deploy.failure_hints({'services_stopped_before_migrate': True}, 'start')))
        hints = deploy.failure_hints({'worker_stopped_before_backfill': True}, 'backfill')
        self.assertEqual(len(hints), 1)
        self.assertIn('memory-worker was stopped before the backfill', hints[0])
        self.assertEqual(deploy.failure_hints({'worker_stopped_before_backfill': True}, 'migrate'), [])
        for phase in ('migrate', 'bootstrap'):
            hints = deploy.failure_hints({'services_stopped_before_migrate': True}, phase)
            self.assertEqual(len(hints), 1)
            self.assertIn('still stopped', hints[0])

    def test_a_backfill_failure_with_both_stops_names_the_api_too_and_a_failed_stop_is_still_reported(self):
        both = {'services_stopped_before_migrate': True, 'worker_stopped_before_backfill': True}
        hints = deploy.failure_hints(both, 'backfill')
        self.assertEqual(len(hints), 1)
        self.assertIn('memory-api', hints[0])
        self.assertEqual(len(deploy.failure_hints({'services_stopped_before_migrate': True}, 'backfill')), 1)
        self.assertIn('memory-worker was stopped', deploy.failure_hints({'worker_stopped_before_backfill': True}, 'start')[0])
        instance, _ = self.migrate_run(fail_stop=True, stop_services_before_migrate=True)  # the stop itself fails: it may have stopped one of them
        self.assertTrue(instance.report['services_stopped_before_migrate'])
        self.assertTrue(deploy.failure_hints(instance.report, 'migrate'))

    def test_migrate_phase_has_its_own_long_timeout_recorded_in_the_report(self):
        with workspace() as root:
            instance, secrets = self.isolated(root)
            instance.verify_backup = False  # this test is about the migrate timeout; the verify phase has its own tests
            timeouts = {}
            answers = {'inspect': '{"tables":{"actors":1}}', 'content-manifest': '{"sha256":"s","documents":[],"projects":[]}',
                       'backup': '{"status":"backed_up"}', 'migrate': '{"status":"migrated"}',
                       'backfill-chunks': '{"status":"backfilled","enqueued":0,"remaining":0,"batches":0,"embedding_filled":0}'}

            def run(command, **kwargs):
                if command[-3:] == ['config', '--format', 'json']:
                    return json.dumps({'secrets': {'memory_postgres': {'file': str(secrets / 'postgres_password')}}, 'volumes': {str(i): {'name': n} for i, n in enumerate(instance.volumes)}})
                if 'memory-admin' in command and command[-1] in answers or 'backup' in command:
                    verb = next(part for part in command if part in answers)
                    timeouts[verb] = kwargs.get('timeout')
                    return answers[verb]
                return ''
            with patch.object(instance, 'run', side_effect=run), patch.object(deploy, 'verify_runtime', return_value={}), contextlib.redirect_stdout(io.StringIO()):
                instance.apply()
            self.assertEqual(timeouts['migrate'], deploy.MIGRATE_TIMEOUT_SECONDS)
            self.assertGreaterEqual(deploy.MIGRATE_TIMEOUT_SECONDS, 1800)
            self.assertEqual(instance.report['migrate_timeout_seconds'], deploy.MIGRATE_TIMEOUT_SECONDS)
            saved = json.loads((instance.private / 'deployment-status.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['migrate_timeout_seconds'], deploy.MIGRATE_TIMEOUT_SECONDS)


def label(command):
    """What a recorded command of the apply() double is, for the order assertions of the verify phase."""
    if 'run' in command and 'memory-admin' in command[command.index('run'):]:
        return 'operator:' + command[-1] if command[-1] in ('migrate', 'inspect', 'content-manifest') else 'operator:' + next((p for p in command if p in ('backup', 'verify-backup', 'backfill-chunks', 'bootstrap')), '?')
    if command[:3] == ['docker', 'network', 'create']:
        return 'network-create'
    if command[:3] == ['docker', 'network', 'rm']:
        return 'network-rm'
    if command[:3] == ['docker', 'run', '--detach']:
        return 'database-start'
    if command[:2] == ['docker', 'exec'] and 'pg_isready' in command:
        return 'database-ready'
    if command[:2] == ['docker', 'exec'] and 'psql' in command:
        return 'create-database'
    if command[:3] == ['docker', 'run', '--rm'] and '--entrypoint' in command:
        return 'restore'
    if command[:3] == ['docker', 'rm', '--force']:
        return 'remove:' + command[-1].split('-')[2]
    return 'other'


class VerifyBackupPhaseTests(unittest.TestCase):
    """O-02 / CA-05: the copy made before `migrate` is restored in an ephemeral, isolated PostgreSQL and compared with its manifest; a difference stops the deployment before `migrate`."""

    def run_phases(self, **changes):
        helper = IsolatedDeploymentTests('migrate_run')
        instance, commands = helper.migrate_run(**changes)
        return instance, commands, [label(command) for command in commands]

    def positions(self, labels, *wanted):
        found = []
        for name in wanted:
            found.append(next(n for n, value in enumerate(labels) if value == name or value.startswith(name)))
        return found

    def test_the_sequence_is_copy_verify_ephemeral_restore_compare_remove_then_migrate(self):
        instance, commands, labels = self.run_phases()
        order = self.positions(labels, 'operator:backup', 'operator:verify-backup', 'network-create', 'database-start', 'database-ready', 'create-database', 'restore', 'remove:op', 'remove:pg', 'network-rm', 'operator:migrate')
        self.assertEqual(order, sorted(order))
        self.assertEqual(len(set(order)), len(order))
        report = instance.report['verify_backup']
        self.assertEqual((report['status'], report['cleanup']), ('verified', 'complete'))
        self.assertRegex(report['database'], r'^memory_restore_[0-9a-f]{12}$')
        self.assertGreaterEqual(report['duration_seconds'], 0)
        self.assertEqual(report['tables'], 1)
        self.assertEqual(instance.report['phases'][instance.report['phases'].index('backup') + 1:instance.report['phases'].index('backup') + 3], ['verify_backup', 'migrate'])

    def test_the_ephemeral_resources_are_isolated_named_apart_and_never_the_projects(self):
        instance, commands, labels = self.run_phases(backup_timeout=7200)
        verify = [command for command, name in zip(commands, labels) if name in ('network-create', 'database-start', 'database-ready', 'create-database', 'restore') or name.startswith('remove:') or name == 'network-rm']
        joined = '\n'.join(' '.join(command) for command in verify)
        self.assertNotIn('knowledge-graphs', joined)
        self.assertNotIn('--publish', joined)
        self.assertNotIn(' -p ', joined)
        self.assertNotIn('compose', joined)
        network = commands[labels.index('network-create')]
        self.assertIn('--internal', network)
        start = commands[labels.index('database-start')]
        self.assertEqual(start[start.index('--network') + 1], network[-1])
        self.assertEqual(start[-3], 'rehearsal-kairos-rehearsal-postgres:latest')  # then its server options
        self.assertIn('no-new-privileges:true', start)
        restore = commands[labels.index('restore')]
        self.assertEqual(restore[restore.index('--network') + 1], network[-1])
        self.assertIn(f'{instance.volumes[1]}:/backups:ro', restore)  # the project's backups, read only
        self.assertIn('rehearsal-kairos-rehearsal-operator:latest', restore)
        self.assertIn('--from-manifest', restore[-1])
        self.assertIn(f"TARGET_HOST={start[start.index('--name') + 1]}", restore)
        self.assertIn(f"TARGET_DATABASE={instance.report['verify_backup']['database']}", restore)
        self.assertIn('TARGET_PASSWORD', restore)  # the name only: the value goes through the environment of the process
        self.assertIn('MEMORY_DSN=postgresql://unused@127.0.0.1:1/unused', restore)  # the live database is not even named
        for name in (start[start.index('--name') + 1], restore[restore.index('--name') + 1], network[-1]):
            self.assertRegex(name, r'^kairos-verify-(pg-|op-)?kairos-rehearsal-[0-9a-f]{12}$')  # the project is in the name (CA-05)
        for command in (network, start, restore):
            self.assertIn('com.kairos.project=kairos-rehearsal', command)

    def test_a_long_project_name_keeps_every_ephemeral_name_within_a_hostname_and_the_labels_keep_the_whole_project(self):
        project = 'kairos-rehearsal-of-a-long-project-name'  # 39 characters: `kairos-verify-pg-<project>-<mark>` would be 69
        self.assertGreaterEqual(len(project), 39)
        instance, commands = IsolatedDeploymentTests('migrate_run').migrate_run(project=project)
        labels = [label(command) for command in commands]
        network, start, restore = (commands[labels.index(name)] for name in ('network-create', 'database-start', 'restore'))
        names = [network[-1], start[start.index('--name') + 1], restore[restore.index('--name') + 1]]
        for name in names:
            self.assertLessEqual(len(name), 63, name)
            self.assertRegex(name, r'^kairos-verify-(pg-|op-)?kairos-rehearsa-[0-9a-f]{8}-[0-9a-f]{12}$')
        self.assertIn(f"TARGET_HOST={names[1]}", restore)
        for command in (network, start, restore):
            self.assertIn('com.kairos.project=' + project, command)
        self.assertEqual(deploy.verify_name_part('short'), 'short')
        self.assertNotEqual(deploy.verify_name_part('x' * 40 + 'a'), deploy.verify_name_part('x' * 40 + 'b'), 'two projects that share a start do not share a name')
        self.assertEqual(instance.report['verify_backup']['cleanup'], 'complete')

    def test_the_ephemeral_postgres_has_a_password_of_this_run_that_never_travels_in_an_argument_or_the_report(self):
        helper = IsolatedDeploymentTests('migrate_run')
        instance, commands = helper.migrate_run()
        labels = [label(command) for command in commands]
        envs = dict(zip(labels, helper.extra_envs))
        password = envs['database-start']['POSTGRES_PASSWORD']
        self.assertGreaterEqual(len(password), 24)
        self.assertEqual((envs['create-database']['PGPASSWORD'], envs['restore']['TARGET_PASSWORD']), (password, password))
        joined = chr(10).join(' '.join(command) for command in commands)
        self.assertNotIn(password, joined)
        self.assertNotIn(password, json.dumps(instance.report))
        self.assertNotIn('trust', joined.lower(), 'no HOST_AUTH_METHOD=trust any more')
        start = commands[labels.index('database-start')]
        self.assertEqual(start[start.index('POSTGRES_PASSWORD') - 1:start.index('POSTGRES_PASSWORD') + 1], ['-e', 'POSTGRES_PASSWORD'])  # the name alone: docker takes the value from the environment
        again = IsolatedDeploymentTests('migrate_run')
        _, other = again.migrate_run()
        self.assertNotEqual(dict(zip([label(c) for c in other], again.extra_envs))['database-start']['POSTGRES_PASSWORD'], password, 'a password per run')

    def test_the_ephemeral_postgres_runs_unprivileged_without_capabilities_and_with_enough_memory_to_index(self):
        instance, commands, labels = self.run_phases()
        start = commands[labels.index('database-start')]
        for pair in (['--cap-drop', 'ALL'], ['--user', 'postgres'], ['--security-opt', 'no-new-privileges:true']):
            self.assertEqual(start[start.index(pair[0]):start.index(pair[0]) + 2], pair, pair)
        self.assertIn('--init', start)
        image = start.index('rehearsal-kairos-rehearsal-postgres:latest')
        self.assertEqual(start[image + 1:], ['-c', 'maintenance_work_mem=256MB'])
        self.assertIn('--init', commands[labels.index('restore')])  # python is not PID 1 there either: SIGTERM reaches it

    def test_a_removal_of_something_that_is_not_there_is_not_a_failure_in_either_wording_of_docker(self):
        with workspace() as root:
            instance = deploy.Deployment(arguments(project_name='kairos-rehearsal', api_port=18790, web_port=15173), root)
            for details, expected in (('Error response from daemon: No such container: x', True), ('Error response from daemon: network x not found', True), ('permission denied', False)):
                done = SimpleNamespace(returncode=1, stdout='', stderr=details)
                with patch.object(deploy.subprocess, 'run', return_value=done):
                    self.assertIs(instance.quietly(['docker', 'network', 'rm', 'x']), expected, details)

    def test_the_operator_service_runs_under_an_init_process_so_that_python_is_not_pid_1(self):
        text = COMPOSE.read_text(encoding='utf-8')
        block = text.split('  memory-admin:' + chr(10), 1)[1].split(chr(10) + 'networks:', 1)[0]
        self.assertRegex(block, r'(?m)^    init: true')

    def test_the_verify_and_restore_commands_get_the_backup_timeout(self):
        helper = IsolatedDeploymentTests('migrate_run')
        instance, commands = helper.migrate_run(backup_timeout=7200)
        by_label = {label(command): timeout for command, timeout in zip(commands, helper.timeouts)}
        self.assertEqual((by_label['operator:verify-backup'], by_label['restore']), (7200, 7200))
        verify = next(command for command in commands if label(command) == 'operator:verify-backup')
        self.assertIn('--name', verify)

    def test_a_difference_stops_the_deployment_before_migrate_and_everything_ephemeral_is_removed(self):
        instance, commands, labels = self.run_phases(fail_when=lambda command: label(command) == 'restore')
        self.assertNotIn('operator:migrate', labels)
        self.assertFalse(any(name in ('operator:backfill-chunks', 'operator:bootstrap') for name in labels))
        for name in ('remove:op', 'remove:pg', 'network-rm'):
            self.assertIn(name, labels)
        report = instance.report
        self.assertEqual(report['verify_backup']['status'], 'failed')
        self.assertIn('duration_seconds', report['verify_backup'])
        self.assertEqual(report['verify_backup']['cleanup'], 'complete')
        self.assertNotIn('migrate', report['phases'])

    def test_whichever_step_fails_the_containers_and_the_network_are_removed_and_migrate_never_runs(self):
        for step in ('network-create', 'database-start', 'create-database', 'restore'):
            with self.subTest(step=step):
                instance, commands, labels = self.run_phases(fail_when=lambda command, step=step: label(command) == step)
                self.assertNotIn('operator:migrate', labels)
                created = {'network-create': (), 'database-start': ('network-rm', 'remove:pg'), 'create-database': ('network-rm', 'remove:pg'),
                           'restore': ('remove:op', 'remove:pg', 'network-rm')}[step]
                for name in ('remove:op', 'remove:pg', 'network-rm'):
                    if name in created:
                        self.assertIn(name, labels, step)
                    else:
                        self.assertNotIn(name, labels, step + ': what was never created is not removed')
                self.assertEqual(instance.report['verify_backup']['status'], 'failed')
                self.assertEqual(instance.report['verify_backup'].get('cleanup'), 'complete', step)

    def test_an_ephemeral_database_that_never_answers_is_a_failure_after_the_wait_and_is_removed(self):
        ticks = iter(range(0, 10000, 40))
        with patch.object(deploy.time, 'monotonic', side_effect=lambda: next(ticks)):
            instance, commands, labels = self.run_phases(fail_when=lambda command: label(command) == 'database-ready')
        self.assertNotIn('operator:migrate', labels)
        self.assertNotIn('restore', labels)
        self.assertIn('network-rm', labels)
        self.assertEqual(instance.report['verify_backup']['status'], 'failed')

    def test_a_failing_cleanup_does_not_hide_the_real_error_and_is_reported(self):
        instance, commands, labels = self.run_phases(fail_when=lambda command: label(command) in ('restore', 'network-rm'))
        self.assertEqual(instance.report['verify_backup']['status'], 'failed')
        self.assertTrue(instance.report['verify_backup']['cleanup'].startswith('incomplete: remove kairos-verify-'))
        self.assertNotIn('operator:migrate', labels)
        self.assertNotIn('command_failure', instance.report, 'a clean-up failure is not the failure of the deployment')

    def test_an_encrypted_copy_is_checked_without_decrypting_and_nothing_is_started(self):
        instance, commands, labels = self.run_phases(verify_answer='{"status":"verified","encrypted":true}')
        self.assertFalse([name for name in labels if name in ('network-create', 'database-start', 'restore')])
        self.assertEqual(instance.report['verify_backup']['status'], 'integrity_only')
        self.assertEqual(instance.report['verify_backup']['restore'], 'skipped')
        self.assertIn('operator:migrate', labels)

    def test_an_answer_that_is_not_a_verified_restore_is_a_failure_too(self):
        instance, commands, labels = self.run_phases(restore_answer='{"status":"restored","tables":{}}', expect_failure=True)
        self.assertNotIn('operator:migrate', labels)
        self.assertEqual(instance.report['verify_backup']['status'], 'failed')
        self.assertIn('network-rm', labels)

    def test_a_verify_answer_that_is_not_verified_stops_before_anything_is_started(self):
        instance, commands, labels = self.run_phases(verify_answer='{"status":"unverified","encrypted":false}', expect_failure=True)
        self.assertFalse([name for name in labels if name in ('network-create', 'database-start', 'restore')])
        self.assertNotIn('operator:migrate', labels)
        self.assertEqual(instance.report['verify_backup']['status'], 'failed')

    def test_a_copy_that_does_not_verify_stops_before_anything_is_started(self):
        instance, commands, labels = self.run_phases(fail_when=lambda command: label(command) == 'operator:verify-backup')
        self.assertFalse([name for name in labels if name in ('network-create', 'database-start', 'restore')])
        self.assertNotIn('operator:migrate', labels)
        self.assertEqual(instance.report['verify_backup']['status'], 'failed')

    def test_it_can_be_switched_off_and_the_default_depends_on_the_project(self):
        instance, commands, labels = self.run_phases(verify_backup=False)
        self.assertNotIn('verify_backup', instance.report)
        self.assertNotIn('operator:verify-backup', labels)
        self.assertNotIn('verify_backup', instance.report['phases'])
        self.assertIn('operator:migrate', labels)
        with workspace() as root:
            self.assertIs(deploy.Deployment(arguments(), root).verify_backup, False)  # the installed project: opt-in
            self.assertIs(deploy.Deployment(arguments(verify_backup=True), root).verify_backup, True)
            self.assertIs(deploy.Deployment(arguments(project_name='kairos-rehearsal', api_port=18790, web_port=15173), root).verify_backup, True)  # a rehearsal: on
            self.assertIs(deploy.Deployment(arguments(project_name='kairos-rehearsal', api_port=18790, web_port=15173, verify_backup=False), root).verify_backup, False)

    def test_the_plan_lists_the_phase_between_backup_and_migrate_only_when_it_will_run(self):
        base = ['--project-name', 'kairos-rehearsal', '--api-port', '18790', '--web-port', '15173']
        for argv, expected in ((base, True), (base + ['--no-verify-backup'], False), (['--verify-backup'], True), ([], False)):
            with patch.object(deploy.subprocess, 'run'), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(deploy.main(argv), 0)
            plan = json.loads(output.getvalue())
            self.assertEqual(plan['verify_backup'], expected, argv)
            self.assertEqual('verify_backup' in plan['phases'], expected, argv)
            if expected:
                phases = plan['phases']
                self.assertEqual(phases[phases.index('backup') + 1:phases.index('backup') + 3], ['verify_backup', 'migrate'])

    def test_the_first_installation_names_the_google_account_of_the_administrator(self):
        self.test_a_fresh_installation_has_no_previous_copy_and_nothing_to_verify('admin@example.com')

    def test_a_fresh_installation_has_no_previous_copy_and_nothing_to_verify(self, email=None):
        with workspace() as root:
            instance, secrets = IsolatedDeploymentTests('migrate_run').isolated(root, with_env=False)
            instance.args.fresh, instance.args.google_email = True, email
            commands = []
            own_env = instance.private / 'memory-platform.env'
            preflight_env_files = []

            def run(command, **kwargs):
                commands.append(command)
                if 'prepare' in command:
                    own_env.write_text(f'MEMORY_SECRETS_DIR={secrets.as_posix()}\n', encoding='utf-8')
                if command[-3:] == ['config', '--format', 'json']:
                    env_file = Path(command[command.index('--env-file') + 1])
                    self.assertTrue(env_file.is_file())
                    if not own_env.exists():
                        preflight_env_files.append(env_file)
                        self.assertNotEqual(env_file, root / '.env')
                    return json.dumps({'secrets': {'memory_postgres': {'file': str(secrets / 'postgres_password')}}, 'volumes': {str(i): {'name': n} for i, n in enumerate(instance.volumes)}})
                if command[-1] == 'inspect':
                    return '{"tables":{}}'
                if command[-1] == 'content-manifest':
                    return '{"sha256":"s","documents":[],"projects":[]}'
                if command[-1] == 'migrate' or 'bootstrap' in command:
                    return '{"status":"ok"}'
                if command[-1] == 'backfill-chunks':
                    return '{"status":"backfilled","enqueued":0,"remaining":0,"batches":0,"embedding_filled":0}'
                return ''
            with patch.object(instance, 'run', side_effect=run), patch.object(deploy, 'verify_runtime', return_value={}), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                instance.apply()
            [bootstrap] = [command for command in commands if 'bootstrap' in command]
            self.assertEqual(bootstrap[bootstrap.index('bootstrap') + 1:], ['--google-email', email] if email else [])
            warned = [text for text in instance.report.get('warnings', []) if 'link-identity' in str(text)]
            self.assertEqual(len(warned), 0 if email else 1, 'without an address nobody can enter yet, and the deployment says what to do')
            self.assertNotIn(str(email), json.dumps(instance.report))
            self.assertNotIn('verify_backup', instance.report)
            self.assertEqual(len(preflight_env_files), 1)
            self.assertFalse(preflight_env_files[0].exists())
            self.assertFalse([label(command) for command in commands if label(command) in ('network-create', 'database-start', 'operator:verify-backup')])
