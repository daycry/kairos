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

    def test_fixture_explicitly_enables_server_capture_policy(self):
        profile = self.profile_module()
        runner = profile.Profile.__new__(profile.Profile)
        runner.web = Mock()
        runner.web.request.return_value = {'token': 'synthetic-profile-test-token'}
        runner.probe_provision = Mock()
        with tempfile.TemporaryDirectory() as work, patch.object(profile.access, 'bootstrap_password', return_value='fixture'):
            runner.work = Path(work)
            runner.fixtures()
        runner.web.request.assert_any_call('/v1/projects/profile/policy',
                                           {'capture_mode': 'full', 'temporal_projection': False}, method='PUT')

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
