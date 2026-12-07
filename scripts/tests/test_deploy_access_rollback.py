"""Rollback must prepare the admin credential using the destination release."""
import importlib.util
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
        obj.long_operator = self.calls.manifest
        obj.long_operator.return_value = {'sha256': 'x', 'documents': [], 'projects': []}
        obj.refresh_operator_services = Mock()
        obj.step = Mock()
        obj.verify_deployed_runtime = self.calls.verify
        obj.verify_deployed_runtime.return_value = {'mcp_checked': False, 'reason': 'fixture'}
        obj.promote_images = obj.save_report = Mock()

    def test_password_is_reset_from_bootstrap_with_the_old_operator_before_verifying(self):
        self.instance.rollback()
        commands = self.calls.mock_calls
        reset, = [call for call in commands if call[0] == 'operator']
        self.assertEqual(reset.args, ('set-password', '--username', 'admin',
                                      '--password-file', '/run/secrets/memory_bootstrap'))
        self.assertLess(commands.index(reset), next(i for i, call in enumerate(commands) if call[0] == 'verify'))
        probe, = [call for call in commands if call[0] == 'run' and 'set-password' in call.args[0]]
        self.assertIn('old:operator', probe.args[0])

    def test_image_without_set_password_is_rejected_before_tags_and_services(self):
        def run(command, **kwargs):
            if 'set-password' in command:
                raise deploy.DeploymentError('invalid choice')
            self.assertEqual(command[:2], ['docker', 'version'])

        self.instance.run.side_effect = run
        with self.assertRaisesRegex(deploy.DeploymentError, r'rollback_password_reset_unavailable.*set-password'):
            self.instance.rollback()
        self.instance.operator.assert_not_called()
        self.instance.verify_deployed_runtime.assert_not_called()
