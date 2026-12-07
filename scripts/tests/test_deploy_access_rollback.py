"""Rollback prepares credentials with the current operator before changing images."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest.mock import Mock


spec = importlib.util.spec_from_file_location('access_rollback_deploy', Path(__file__).parents[1] / 'deploy-memory.py')
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class RollbackCredentialTests(unittest.TestCase):
    def setUp(self):
        self.instance = deploy.Deployment.__new__(deploy.Deployment)
        obj = self.instance
        obj.report = {'images': {'previous': {name: 'old:' + name for name in deploy.IMAGE_NAMES}}}
        obj.invalid_previous = Mock(return_value=[])
        obj.image = Mock(side_effect=lambda name: 'live:' + name)
        obj.probe = Mock(side_effect=lambda command: command[-1])
        obj.served_images = Mock(return_value={})
        obj.compose = ['docker', 'compose']
        obj.roundtrip = obj.embed_stub = False
        obj.secret_dir = Path('secrets')
        obj.isolated, obj.project = True, 'kairos-acc-a'
        obj.container_name = Mock(return_value='kairos-deploy-rollback-test')
        obj.preflight_portal_networks = obj.prepare = Mock()
        self.calls = Mock()
        obj.run = self.calls.run
        obj.run.return_value = 'usage: admin set-password --username USERNAME --password-file PASSWORD_FILE'
        obj.operator = self.calls.operator
        obj.operator.return_value = {'status': 'password_set', 'incompatible_users': []}
        obj.long_operator = self.calls.manifest
        obj.long_operator.return_value = {'sha256': 'x', 'documents': [], 'projects': []}
        obj.refresh_operator_services = Mock()
        obj.step = Mock()
        obj.verify_deployed_runtime = self.calls.verify
        obj.verify_deployed_runtime.return_value = {'mcp_checked': False, 'reason': 'fixture'}
        obj.promote_images = Mock()
        obj.save_report = self.calls.save_report
        obj.load_status = Mock(return_value={})

    def test_current_operator_resets_admin_before_any_tag_or_up_even_without_old_cli(self):
        def run(command, **kwargs):
            if command[-2:] == ['set-password', '--help']:
                raise deploy.DeploymentError('invalid choice: set-password')

        self.instance.run.side_effect = run
        self.instance.rollback()
        commands = self.calls.mock_calls
        reset, = [call for call in commands if call[0] == 'operator']
        self.assertEqual(reset.args, ('set-password', '--username', 'admin',
                                      '--password-file', '/run/secrets/memory_bootstrap', '--legacy-cost'))
        self.assertIsNone(reset.kwargs['image'])
        changes = [i for i, call in enumerate(commands) if call[0] == 'run'
                   and (call.args[0][:2] == ['docker', 'tag'] or 'up' in call.args[0])]
        self.assertEqual(len(changes), len(deploy.IMAGE_NAMES) + 1)
        self.assertLess(commands.index(reset), min(changes))

    def test_failed_reset_has_a_clear_error_before_tags_or_service_changes(self):
        self.instance.operator.side_effect = deploy.DeploymentError('operator failed')
        with self.assertRaisesRegex(deploy.DeploymentError, r'rollback_password_reset_failed.*no service was changed'):
            self.instance.rollback()
        self.instance.operator.assert_called_once()
        self.instance.run.assert_called_once_with(['docker', 'version', '--format', '{{.Server.Version}}'])
        self.instance.refresh_operator_services.assert_not_called()
        self.instance.verify_deployed_runtime.assert_not_called()

    def test_rollback_reports_only_the_affected_usernames(self):
        self.instance.operator.return_value = {'status': 'password_set', 'incompatible_users': ['anna', 'zoe'],
                                               'unexpected': 'sensitive fixture'}
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.instance.rollback()
        report = self.instance.report
        self.instance.save_report.assert_called()
        self.assertEqual(report['rollback']['incompatible_users'], ['anna', 'zoe'])
        self.assertTrue(report['rollback']['admin_password_reset'])
        self.assertIn('anna, zoe', output.getvalue())
        for result in (json.dumps(report), output.getvalue()):
            self.assertNotIn('sensitive fixture', result)

    def test_retry_uses_the_saved_new_operator_after_latest_has_been_retagged(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        current_operator = 'sha256:' + 'a' * 64
        obj.load_status.return_value = {'rollback': {'to': previous, 'operator_image': current_operator}}
        obj.image.side_effect = lambda name: previous['operator'] if name == 'operator' else 'live:' + name
        obj.rollback()
        self.assertEqual(obj.operator.call_args.kwargs['image'], current_operator)

    def test_a_current_operator_that_already_matches_the_destination_can_reset_admin(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        obj.image.side_effect = lambda name: previous['operator'] if name == 'operator' else 'live:' + name
        obj.rollback()
        self.assertIsNone(obj.operator.call_args.kwargs['image'])
        self.assertTrue(obj.report['rollback']['admin_password_reset'])
