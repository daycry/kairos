"""A rollback touches no credential, and keeps the newer operator for its manifest and for a retry (T-43)."""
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
        obj.operator = self.calls.operator
        obj.long_operator = self.calls.manifest
        obj.long_operator.return_value = {'sha256': 'x', 'documents': [], 'projects': []}
        obj.refresh_operator_services = Mock()
        obj.step = Mock()
        obj.verify_deployed_runtime = self.calls.verify
        obj.verify_deployed_runtime.return_value = {'mcp_checked': False, 'reason': 'fixture'}
        obj.promote_images = Mock()
        obj.save_report = self.calls.save_report
        obj.load_status = Mock(return_value={})

    def test_no_password_is_reset_before_nor_after_the_images_change(self):
        """This release never changes a stored hash, so the accounts of the previous one enter there with the password they had."""
        self.instance.rollback()
        self.instance.operator.assert_not_called()
        self.assertFalse(any('set-password' in call.args[0] for call in self.instance.run.call_args_list))
        self.assertFalse({'admin_password_reset', 'incompatible_users', 'warning'} & set(self.instance.report['rollback']))

    def test_a_password_file_that_the_previous_release_refuses_is_a_warning_of_a_rollback_that_ends_well(self):
        """T-45 fix1: 401 of the login with an old `bootstrap_password`. Any other failure of the check still reaches the caller."""
        obj = self.instance
        obj.verify_deployed_runtime.return_value = {'mcp_checked': False, 'reason': deploy.STALE_PASSWORD}
        with contextlib.redirect_stderr(io.StringIO()) as said:
            obj.rollback()
        self.assertEqual((obj.report['status'], obj.report['verification']['mcp_checked']), ('rolled_back', False))
        self.assertIs(obj.verify_deployed_runtime.call_args.kwargs['rollback'], True)
        obj.promote_images.assert_called_once()
        self.assertIn('--verify-key-file', said.getvalue())
        obj.verify_deployed_runtime.side_effect = deploy.DeploymentError('down')
        with self.assertRaises(deploy.DeploymentError):
            obj.rollback()

    def test_retry_uses_the_saved_new_operator_after_latest_has_been_retagged(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        current_operator = 'sha256:' + 'a' * 64
        obj.load_status.return_value = {'rollback': {'to': previous, 'operator_image': current_operator}}
        obj.image.side_effect = lambda name: previous['operator'] if name == 'operator' else 'live:' + name
        obj.rollback()
        self.assertEqual(obj.long_operator.call_args_list[0].kwargs['image'], current_operator)
        self.assertEqual(obj.report['rollback']['operator_image'], current_operator)

    def test_with_only_the_destination_operator_no_newer_one_is_recorded(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        obj.image.side_effect = lambda name: previous['operator'] if name == 'operator' else 'live:' + name
        obj.served_images.return_value = {service: previous[name] for name, service in deploy.ROLLBACK_SERVICES.items()}
        obj.rollback()
        self.assertIsNone(obj.report['rollback']['operator_image'])
        obj.run.assert_any_call(['docker', 'tag', previous['api'], 'live:api'])
        self.assertFalse(any('up' in call.args[0] for call in obj.run.call_args_list))

    def test_a_newer_operator_is_recorded_even_if_all_services_already_run_the_destination(self):
        obj = self.instance
        previous = obj.report['images']['previous']
        obj.served_images.return_value = {service: previous[name] for name, service in deploy.ROLLBACK_SERVICES.items()}
        obj.rollback()
        report = obj.report['rollback']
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
        with self.assertRaisesRegex(deploy.DeploymentError, 'operator image is unavailable'):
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
        self.assertEqual(obj.long_operator.call_args_list[0].kwargs['image'], newer)

    def test_the_destination_operator_reads_the_manifest_when_it_is_the_only_one_and_services_differ(self):
        obj = self.instance
        obj.probe.side_effect = lambda command: None if command[-1] == 'live:operator' else command[-1]
        obj.rollback()
        self.assertEqual(obj.long_operator.call_args_list[0].kwargs['image'], obj.report['images']['previous']['operator'])
        self.assertIsNone(obj.report['rollback']['operator_image'])
