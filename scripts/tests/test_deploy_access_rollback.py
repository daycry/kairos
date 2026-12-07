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

    def test_the_destination_operator_does_not_reset_admin_after_a_build_failure(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        obj.image.side_effect = lambda name: previous['operator'] if name == 'operator' else 'live:' + name
        obj.served_images.return_value = {service: previous[name] for name, service in deploy.ROLLBACK_SERVICES.items()}
        obj.operator.side_effect = deploy.DeploymentError('invalid choice: set-password')
        with contextlib.redirect_stdout(io.StringIO()) as output:
            obj.rollback()
        obj.operator.assert_not_called()
        self.assertFalse(obj.report['rollback']['admin_password_reset'])
        self.assertIsNone(obj.report['rollback']['operator_image'])
        self.assertIsNone(obj.report['rollback']['incompatible_users'])
        self.assertIn('newer operator', obj.report['rollback']['warning'])
        self.assertIn(obj.report['rollback']['warning'], output.getvalue())
        obj.run.assert_any_call(['docker', 'tag', previous['api'], 'live:api'])
        self.assertFalse(any('up' in call.args[0] for call in obj.run.call_args_list))

    def test_a_newer_operator_resets_admin_even_if_all_services_already_run_the_destination(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        obj.served_images.return_value = {service: previous[name] for name, service in deploy.ROLLBACK_SERVICES.items()}
        obj.rollback()
        obj.operator.assert_called_once()
        report = obj.report['rollback']
        self.assertTrue(report['admin_password_reset'])
        self.assertEqual(report['operator_image'], 'live:operator')
        self.assertEqual(report['recreated'], [])

    def test_missing_latest_operator_uses_destination_for_the_initial_manifest_only(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        obj.served_images.return_value = {service: previous[name] for name, service in deploy.ROLLBACK_SERVICES.items()}
        obj.probe.side_effect = lambda command: None if command[-1] == 'live:operator' else command[-1]
        obj.rollback()
        first, final = obj.long_operator.call_args_list
        self.assertEqual((first.args, first.kwargs), (('content-manifest',), {'image': previous['operator']}))
        self.assertEqual((final.args, final.kwargs), (('content-manifest',), {}))
        obj.operator.assert_not_called()

    def test_missing_live_and_destination_operator_aborts_before_manifest_and_save(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        previous.pop('operator')
        obj.served_images.return_value = {service: previous[name] for name, service in deploy.ROLLBACK_SERVICES.items()}
        obj.probe.side_effect = lambda command: None if command[-1] == 'live:operator' else command[-1]
        with self.assertRaisesRegex(deploy.DeploymentError, 'rollback_password_reset_failed.*image is unavailable'):
            obj.rollback()
        obj.long_operator.assert_not_called()
        obj.operator.assert_not_called()
        obj.save_report.assert_not_called()

    def test_save_pins_the_operator_before_the_first_tag_even_if_interrupted(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        saved = []
        obj.save_report.side_effect = lambda: saved.append(json.loads(json.dumps(obj.report)))

        def interrupted(command, **kwargs):
            if command[:2] == ['docker', 'tag']:
                raise KeyboardInterrupt

        obj.run.side_effect = interrupted
        with self.assertRaises(KeyboardInterrupt):
            obj.rollback()
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]['status'], 'in_progress')
        self.assertEqual(saved[0]['rollback']['operator_image'], 'live:operator')
        self.assertEqual(saved[0]['rollback']['to'], previous)

    def test_reset_result_must_report_only_a_list_of_usernames(self):
        obj = self.instance
        for reset in ({'status': 'password_set', 'incompatible_users': 'anna'},
                      {'status': 'password_set', 'incompatible_users': [123]},
                      {'status': 'unexpected', 'incompatible_users': []}):
            with self.subTest(reset=reset), self.assertRaisesRegex(deploy.DeploymentError, 'rollback_password_reset_failed'):
                obj.operator.return_value = reset
                obj.rollback()
        self.assertFalse(any(call.args[0][:2] == ['docker', 'tag'] for call in obj.run.call_args_list))

    def test_retry_ignores_a_saved_destination_id_and_finds_the_recorded_newer_operator(self):
        self.check_retry_candidate(saved_destination=True)

    def test_retry_uses_the_recorded_newer_operator_when_no_prior_rollback_saved_it(self):
        self.check_retry_candidate(saved_destination=False)

    def check_retry_candidate(self, *, saved_destination):
        obj = self.instance
        previous = obj.report['images']['previous']
        newer, destination = 'sha256:' + 'a' * 64, 'sha256:' + 'b' * 64
        previous['operator'] = destination
        obj.report['images']['current'] = {'operator': newer}
        if saved_destination:
            obj.load_status.return_value = {'rollback': {'to': previous, 'operator_image': destination}}
        obj.image.side_effect = lambda name: destination if name == 'operator' else 'live:' + name
        obj.rollback()
        self.assertEqual(obj.operator.call_args.kwargs['image'], newer)

    def test_no_operator_image_aborts_before_reset_or_manifest_if_services_differ(self):
        obj = self.instance
        obj.probe.side_effect = lambda command: None if command[-1] == 'live:operator' else command[-1]
        with self.assertRaisesRegex(deploy.DeploymentError, 'rollback_password_reset_failed.*image is unavailable'):
            obj.rollback()
        obj.operator.assert_not_called()
        obj.long_operator.assert_not_called()
        obj.run.assert_called_once_with(['docker', 'version', '--format', '{{.Server.Version}}'])
