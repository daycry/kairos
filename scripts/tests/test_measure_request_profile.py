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

    def test_each_bucket_replays_timestamps_and_offsets_each_copy(self):
        profile = self.profile_module()
        records = [
            {'event': 'http_request', 'ts': '2026-01-01T00:00:01Z', 'route': '/v1/search', 'method': 'POST', 'status': 200},
            {'event': 'http_request', 'ts': '2026-01-01T00:00:03Z', 'route': '/v1/auth/me', 'method': 'GET', 'status': 200},
        ]
        start = 1767225600
        with patch.object(profile, 'simulate_bucket', wraps=profile.simulate_bucket) as simulate:
            profile.measure(lambda: None, lambda _: '\n'.join(map(json.dumps, records)), 60,
                            now=Mock(side_effect=[start, start + 10]), repeats=3)
        from unittest.mock import call
        self.assertEqual(simulate.call_args_list, [
            call([start + 1, start + 11, start + 21], per_minute=160, burst=60),
            call([start + 3, start + 13, start + 23], per_minute=12, burst=12),
        ])

    def test_bucket_caps_refill_and_rejects_fractional_token(self):
        profile = self.profile_module()
        self.assertEqual(profile.simulate_bucket([0, 0.5, 100, 100], per_minute=60, burst=1),
                         {'rate_limited': 2, 'minimum_tokens': 0.0})

    def test_scenario_clock_uses_fastest_round_trip_and_keeps_boundary_requests(self):
        profile = self.profile_module()
        runner = profile.Profile(SimpleNamespace(project_name=profile.PROJECT, embed_stub=True))
        runner.compose_run = Mock(side_effect=['1767225600.250', '1767225601.060', '1767225602.650'])
        runner.clock = Mock(side_effect=[10, 10.5, 11, 11.1, 12, 12.5, 13, 14])
        records = [
            {'event': 'http_request', 'ts': '2026-01-01T00:00:02.950Z', 'route': '/v1/search', 'method': 'POST', 'status': 200},
            {'event': 'http_request', 'ts': '2026-01-01T00:00:02.990Z', 'route': '/v1/search', 'method': 'POST', 'status': 200},
            {'event': 'http_request', 'ts': '2026-01-01T00:00:04.040Z', 'route': '/v1/search', 'method': 'POST', 'status': 200},
            {'event': 'http_request', 'ts': '2026-01-01T00:00:04.090Z', 'route': '/v1/search', 'method': 'POST', 'status': 200},
        ]
        reader = Mock(return_value='\n'.join(map(json.dumps, records)))
        runner.read_log = reader
        result = profile.measure(lambda: None, reader, 60, now=runner.server_time,
                                 clock_uncertainty=lambda: runner._server_clock_uncertainty)
        self.assertEqual(runner.compose_run.call_count, 3)
        self.assertAlmostEqual(reader.call_args.args[0], 1767225602.96, places=5)
        self.assertAlmostEqual(runner._server_clock_uncertainty, 0.05)
        for args in runner.compose_run.call_args_list:
            self.assertEqual(args.args, ('exec', '-T', 'memory-api', 'python', '-c', 'import time; print(time.time())'))
        self.assertEqual(result['requests'], 2)
        self.assertEqual(result['timestamps'], [1767225602.99, 1767225604.04])

    def test_rehearsal_uses_calibrated_clock_and_repeats_publication(self):
        profile = self.profile_module()
        runner = profile.Profile(SimpleNamespace(project_name=profile.PROJECT, embed_stub=True))
        runner.remaining = Mock(return_value=[])
        runner.step = runner.check_subnet = runner.fixtures = runner.deploy = Mock()
        runner.select_ports = Mock(return_value=(12345, 12346))
        runner.cleanup = Mock(return_value='complete')
        with tempfile.TemporaryDirectory() as work, patch.object(profile, 'measure', return_value={}) as measure:
            runner.private = Path(work).resolve() / 'private'
            with patch.object(profile.tempfile, 'mkdtemp', return_value=work):
                runner.rehearse()
        self.assertEqual([entry.kwargs['repeats'] for entry in measure.call_args_list], [1, 1, 1, 3])
        self.assertTrue(all(entry.kwargs['now'] == runner.server_time for entry in measure.call_args_list))

    def test_scenario_failure_takes_precedence_over_a_reported_cleanup_failure(self):
        profile = self.profile_module()
        runner = profile.Profile(SimpleNamespace(project_name=profile.PROJECT, embed_stub=True))
        runner.remaining = Mock(return_value=[])
        runner.step = runner.check_subnet = runner.fixtures = runner.deploy = Mock()
        runner.select_ports = Mock(return_value=(12345, 12346))
        runner.cleanup = Mock(return_value='incomplete: cleanup fixture')
        with tempfile.TemporaryDirectory() as work, patch.object(profile, 'measure', side_effect=[
            {}, {}, {}, profile.RehearsalError('publication fixture'),
        ]):
            runner.private = Path(work).resolve() / 'private'
            with patch.object(profile.tempfile, 'mkdtemp', return_value=work):
                with self.assertRaisesRegex(profile.RehearsalError, 'One or more scenarios failed'):
                    runner.rehearse()
        self.assertEqual(runner.report['scenario_failures'], {'publication': 'publication fixture'})
        self.assertEqual(runner.report['cleanup'], 'incomplete: cleanup fixture')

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
        with tempfile.TemporaryDirectory() as work, patch.object(runner, 'sign_in') as sign_in:
            runner.work = Path(work)
            runner.fixtures()
        sign_in.assert_called_once_with(runner.web)
        runner.web.request.assert_any_call('/v1/projects/profile/policy',
                                           {'capture_mode': 'full', 'temporal_projection': False}, method='PUT')
        self.assertIn('synthetic-probe-id', runner.key_ids)

    def agent_runner(self, tool):
        """A profile whose agent answers with `tool(name, arguments)`, and the calls it receives."""
        profile = self.profile_module()
        runner = profile.Profile(SimpleNamespace(project_name=profile.PROJECT, embed_stub=True))
        runner.web, runner.web_origin, runner.sleep = Mock(), 'http://127.0.0.1:12345', Mock()
        runner.keys = {'capture': 'synthetic-capture', 'publication': 'synthetic-publication'}
        agent = Mock()
        agent.tool.side_effect = tool
        self.enterContext(patch.object(profile.deployment, 'McpClient', return_value=agent))
        return profile, runner, agent

    def test_capture_is_a_full_pass_of_kairos_mem_and_checks_what_kairos_has(self):
        for state in ('live', 'unknown'):
            calls, sent = [], []

            def tool(name, arguments):
                calls.append(name)
                if name == 'remember':
                    sent.append(arguments['event'])
                    return {}
                self.assertEqual(arguments, {'project_id': 'profile', 'ids': [event['item_id'] for event in sent], 'include_state': True, 'include_content': False})
                return {'states': [{'id': item_id, 'state': 'live'} for item_id in arguments['ids'][:-1]] + [{'id': arguments['ids'][-1], 'state': state}]}

            with self.subTest(state=state):
                profile, runner, agent = self.agent_runner(tool)
                if state == 'live':
                    self.assertEqual(runner.capture(), {'captures': 50})
                else:
                    with self.assertRaisesRegex(profile.RehearsalError, 'every entry'):
                        runner.capture()
                portal, key = profile.deployment.McpClient.call_args.args
                self.assertEqual((portal.origin, key), ('http://127.0.0.1:12345', 'synthetic-capture'))
                self.assertIsNot(portal, runner.web)
                agent.initialize.assert_called_once_with('request-profile')
                agent.portal.exchange.assert_called_once_with('/mcp/', {'jsonrpc': '2.0', 'method': 'notifications/initialized'}, bearer=agent.bearer)
                self.assertEqual(calls, ['remember'] * 50 + ['get_observations'])  # one after another, and no wait for the jobs
                self.assertEqual((len({event['event_id'] for event in sent}), len({event['item_id'] for event in sent})), (50, 50))
                runner.web.request.assert_not_called()

    def test_the_daily_writes_of_a_pass_follow_the_pace_of_the_quota(self):
        """Ten entries every five minutes, 2,880 a day: the daily quota of 9,000 was chosen with that."""
        profile = self.profile_module()
        runner = profile.Profile(SimpleNamespace(project_name=profile.PROJECT, embed_stub=True))
        runner.step = runner.fixtures = Mock()
        with patch.object(profile, 'measure', return_value={}) as measure:
            runner.measure_scenarios()
        period = next(entry.args[2] for entry in measure.call_args_list if entry.args[0] == runner.capture)
        self.assertEqual(profile.SYNC_PASS * 86400 / period, 2880)

    def test_publication_waits_for_the_index_and_checks_the_manifest(self):
        for listed in (10, 9):
            documents = {}

            def tool(name, arguments):
                if name == 'publish_document':
                    documents[arguments['document']['document_id']] = arguments['document']
                if name == 'document_status':
                    return {'source_sha256': documents[arguments['document_id']]['source']['sha256'], 'version': 1, 'jobs': [{'state': 'succeeded'}]}
                return {'items': [{}] * listed}

            with self.subTest(listed=listed):
                profile, runner, _ = self.agent_runner(tool)
                if listed == 10:
                    self.assertEqual(runner.publish(), {'documents': 10})
                else:
                    with self.assertRaisesRegex(profile.RehearsalError, 'ten published documents'):
                        runner.publish()
                self.assertEqual(profile.deployment.McpClient.call_args.args[1], 'synthetic-publication')
                self.assertEqual(len(documents), 10)


if __name__ == '__main__':
    unittest.main()
