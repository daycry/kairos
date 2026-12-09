import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


SOURCE = Path(__file__).resolve().parents[1] / 'measure-request-profile.py'


class RequestProfileTests(unittest.TestCase):
    def profile_module(self):
        self.assertTrue(SOURCE.is_file(), 'The executable request profile is missing')
        spec = importlib.util.spec_from_file_location('measure_request_profile', SOURCE)
        profile = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(profile)
        return profile

    def test_scenario_reads_the_server_log_and_counts_identity_separately(self):
        profile = self.profile_module()
        logs = '\n'.join([
            'memory-api-1 | {"event":"http_request","ts":"2026-01-01T00:00:01Z","method":"POST","route":"/v1/events","status":200}',
            'memory-api-1 | {"event":"http_request","ts":"2026-01-01T00:00:03Z","method":"GET","route":"/v1/auth/me","status":200}',
            'memory-api-1 | {"event":"http_request","ts":"2026-01-01T00:00:59Z","method":"GET","route":"/v1/activity","status":200}',
            'memory-api-1 | {"event":"http_request","ts":"2026-01-01T00:01:02Z","method":"POST","route":"/v1/search","status":200}',
            'memory-api-1 | {"event":"http_request","ts":"2026-01-01T00:01:03Z","method":"GET","route":"/health/ready","status":200}',
        ])
        runner = Mock(return_value=logs)
        action = Mock(return_value=None)
        result = profile.measure(action, runner, 600, now=Mock(side_effect=[1767225600, 1767225720]))
        action.assert_called_once_with()
        runner.assert_called_once_with(1767225600)
        self.assertEqual(result['peak_per_minute'], 2)
        self.assertEqual(result['mean_per_minute'], 1.5)
        self.assertEqual(result['identity']['requests'], 1)
        self.assertEqual(result['writes_per_day'], 144)
        self.assertEqual(result['open_streams'], 1)
        self.assertEqual(result['timestamps'], [1767225601, 1767225659, 1767225662])
        self.assertEqual(result['identity']['timestamps'], [1767225603])
        self.assertEqual(result['bucket']['rate_limited'], 0)

    def test_simulates_burst_at_actual_request_times(self):
        profile = self.profile_module()
        bucket = getattr(profile, 'simulate_bucket', None)
        self.assertTrue(callable(bucket), 'token bucket simulation is missing')
        self.assertEqual(bucket([2, 0, 0, 0], per_minute=60, burst=2),
                         {'rate_limited': 1, 'minimum_tokens': 0.0})
        base = [12.7 * offset / 52 for offset in range(53)]
        three = [time + start for start in (0, 12.7, 25.4) for time in base]
        self.assertGreater(bucket(three, per_minute=160, burst=20)['rate_limited'], 0)
        self.assertEqual(bucket(three, per_minute=160, burst=60)['rate_limited'], 0)

    def test_scenario_clock_is_read_in_the_api_container(self):
        profile = self.profile_module()
        runner = profile.Profile(SimpleNamespace(project_name=profile.PROJECT, embed_stub=True))
        runner.compose_run = Mock(return_value='1767225600.125')
        server_time = getattr(runner, 'server_time', None)
        self.assertTrue(callable(server_time), 'the API container clock is missing')
        self.assertEqual(server_time(), 1767225600.125)
        self.assertEqual(runner.compose_run.call_args.args[:3], ('exec', '-T', 'memory-api'))

    def test_cleanup_revokes_keys_and_removes_work_when_docker_fails(self):
        profile = self.profile_module()
        runner = profile.Profile(SimpleNamespace(project_name=profile.PROJECT, embed_stub=True))
        runner.web = Mock()
        runner.key_ids = ['synthetic-one', 'synthetic-two']
        runner.image_references = Mock(side_effect=RuntimeError('Docker fixture failed'))
        with tempfile.TemporaryDirectory() as work:
            runner.private = Path(work) / 'private'
            runner.work = Path(work) / 'work'
            runner.work.mkdir()
            (runner.work / 'bootstrap_password').write_text('synthetic-fixture', encoding='utf-8')
            self.assertIn('incomplete', runner.cleanup())
            self.assertFalse(runner.work.exists())
        for key_id in runner.key_ids:
            runner.web.request.assert_any_call('/v1/keys/' + key_id, method='DELETE')

    def test_cleanup_failure_does_not_replace_the_scenario_error(self):
        profile = self.profile_module()
        runner = profile.Profile(SimpleNamespace(project_name=profile.PROJECT, embed_stub=True))
        runner.remaining = Mock(return_value=[])
        runner.step = runner.check_subnet = runner.fixtures = Mock()
        runner.deploy = Mock(side_effect=profile.RehearsalError('original failure'))
        runner.cleanup = Mock(side_effect=RuntimeError('cleanup fixture'))
        runner.select_ports = Mock(return_value=(12345, 12346))
        with tempfile.TemporaryDirectory() as work:
            runner.private = Path(work).resolve() / 'private'
            with patch.object(profile.tempfile, 'mkdtemp', return_value=work):
                with self.assertRaisesRegex(profile.RehearsalError, 'original failure'):
                    runner.rehearse()
        self.assertIn('incomplete', runner.report['cleanup'])

    def test_fixture_explicitly_enables_server_capture_policy(self):
        profile = self.profile_module()
        runner = profile.Profile.__new__(profile.Profile)
        runner.web = Mock()
        runner.web.request.return_value = {'id': 'synthetic-key-id', 'token': 'synthetic-profile-test-token'}
        runner.probe_provision = Mock(return_value={'key': 'created', 'key_id': 'synthetic-probe-id'})
        with tempfile.TemporaryDirectory() as work, patch.object(profile.access, 'bootstrap_password', return_value='fixture'):
            runner.work = Path(work)
            runner.fixtures()
        runner.web.request.assert_any_call('/v1/projects/profile/policy',
                                           {'capture_mode': 'full', 'temporal_projection': False}, method='PUT')
        self.assertIn('synthetic-probe-id', runner.key_ids)

    def test_hooks_wait_for_dispatcher_receipts_without_portal_streams_or_manual_sync(self):
        profile = self.profile_module()
        runner = profile.Profile(SimpleNamespace(project_name=profile.PROJECT, embed_stub=True))
        runner.web = Mock()
        runner.web_origin = 'http://127.0.0.1:12345'
        runner.sleep = Mock()
        runner.key_files = {'hooks': 'synthetic.key'}
        hooks = []
        initial_status = True

        def client(command, *args, data=None, check=True):
            nonlocal initial_status
            if command == 'status':
                if initial_status:
                    initial_status = False
                    return SimpleNamespace(returncode=1, stderr='kairos: dispatcher_unavailable')
                status = {'records': len(hooks), 'phases': {'complete': len(hooks)}}
                return SimpleNamespace(returncode=0, stdout=json.dumps(status))
            if command == 'hook':
                hooks.append(args[-1])
                return SimpleNamespace(stderr='')
            self.assertEqual(command, 'install')

        runner.client = Mock(side_effect=client)
        with tempfile.TemporaryDirectory() as work, patch.object(profile.subprocess, 'Popen') as popen:
            runner.work = Path(work)
            popen.return_value.poll.return_value = None
            self.assertEqual(runner.hooks(), {'hooks': 10})

        self.assertEqual(hooks, ['SessionStart', 'UserPromptSubmit', *['PostToolUse'] * 6, 'Stop', 'SessionEnd'])
        self.assertEqual(runner.report['hook_diagnostics'], {'dispatcher_unavailable': 1})
        runner.web.activity.assert_not_called()
