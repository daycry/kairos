"""`scripts/measure-v16-indexes.py`: decision logic, p95, safe resource names and cleanup, with Docker mocked (nothing here runs Docker)."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / 'measure-v16-indexes.py'


def load():
    spec = importlib.util.spec_from_file_location('measure_v16_indexes', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class P95Tests(unittest.TestCase):
    def test_nearest_rank_over_twenty_samples_is_the_nineteenth(self):
        self.assertEqual(load().p95(list(range(20, 0, -1))), 19)

    def test_single_sample_and_unsorted_input(self):
        m = load()
        self.assertEqual(m.p95([7.5]), 7.5)
        self.assertEqual(m.p95([5, 1, 100, 3]), 100)

    def test_no_samples_is_an_error(self):
        with self.assertRaises(ValueError):
            load().p95([])

    def test_explain_times_are_parsed(self):
        out = 'Planning Time: 0.1 ms\nExecution Time: 12.50 ms\nPlanning Time: 0.2 ms\nExecution Time: 3.25 ms\n'
        self.assertEqual(load().execution_times(out), [12.5, 3.25])


class DecisionTests(unittest.TestCase):
    def test_enters_when_it_drops_from_over_50_to_under_10_and_builds_in_60s(self):
        d = load().decide({'q': 80.0}, {'q': 4.0}, 59.9)
        self.assertTrue(d['enters'])

    def test_edges_are_strict_on_latency_and_inclusive_on_build(self):
        m = load()
        self.assertFalse(m.decide({'q': 50.0}, {'q': 4.0}, 10)['enters'])   # not over 50 ms
        self.assertFalse(m.decide({'q': 80.0}, {'q': 10.0}, 10)['enters'])  # not under 10 ms
        self.assertTrue(m.decide({'q': 80.0}, {'q': 9.99}, 60.0)['enters'])  # 60 s is allowed
        self.assertFalse(m.decide({'q': 80.0}, {'q': 4.0}, 60.01)['enters'])

    def test_every_query_of_the_candidate_must_qualify_and_reasons_say_why(self):
        d = load().decide({'a': 80.0, 'b': 80.0}, {'a': 2.0, 'b': 30.0}, 5)
        self.assertFalse(d['enters'])
        self.assertTrue(any('b' in r for r in d['reasons']))

    def test_a_candidate_without_queries_never_enters(self):
        self.assertFalse(load().decide({}, {}, 1)['enters'])


class SafeNameTests(unittest.TestCase):
    def test_name_is_prefix_plus_suffix(self):
        self.assertEqual(load().resource_name('a1b2'), 'kairos-oauth-idx-a1b2')

    def test_unsafe_suffixes_are_refused(self):
        m = load()
        for bad in ('', 'UP', 'a b', 'a/b', '../x', 'a;rm', 'x' * 40, 'a_b', '-x'):
            with self.assertRaises(ValueError, msg=bad):
                m.resource_name(bad)

    def test_deployed_project_resources_are_never_touched(self):
        m = load()
        for bad in ('knowledge-graphs-memory-postgres-1', 'knowledge-graphs_memory-postgres-data', 'kairos-measure-x', 'x-kairos-oauth-idx-a', 'kairos-oauth-idx', ''):
            with self.assertRaises(ValueError, msg=bad):
                m.assert_own(bad)
        m.assert_own('kairos-oauth-idx-ab12')


class CleanupTests(unittest.TestCase):
    def test_remove_container_removes_only_the_exact_own_name(self):
        m = load()
        calls = []

        def fake(*args, **kw):
            calls.append(args)
            out = 'kairos-oauth-idx-ab12\nknowledge-graphs-memory-postgres-1\n' if args[:1] == ('ps',) and not any('rm' == a for a in args) else ''
            return mock.Mock(returncode=0, stdout=out if len(calls) == 1 else '', stderr='')

        with mock.patch.object(m, 'docker', fake):
            m.remove_container('kairos-oauth-idx-ab12')
        removed = [c for c in calls if c[:1] == ('rm',)]
        self.assertEqual(removed, [('rm', '-f', '-v', 'kairos-oauth-idx-ab12')])

    def test_remove_container_refuses_a_foreign_name_without_calling_docker(self):
        m = load()
        with mock.patch.object(m, 'docker') as d:
            with self.assertRaises(ValueError):
                m.remove_container('knowledge-graphs-memory-postgres-1')
        d.assert_not_called()

    def test_remove_container_fails_loudly_if_it_is_still_listed(self):
        m = load()
        fake = lambda *a, **k: mock.Mock(returncode=0, stdout='kairos-oauth-idx-ab12\n', stderr='')
        with mock.patch.object(m, 'docker', fake):
            with self.assertRaises(RuntimeError):
                m.remove_container('kairos-oauth-idx-ab12')

    def test_run_removes_the_container_even_when_the_measurement_fails(self):
        m = load()
        removed = []
        with mock.patch.object(m, 'start_server', side_effect=RuntimeError('boom')), \
                mock.patch.object(m, 'remove_container', side_effect=removed.append), \
                mock.patch.object(m, 'remove_image'), mock.patch.object(m, 'build_image'):
            with self.assertRaises(RuntimeError):
                m.run(m.parse_args(['--suffix', 'ab12']))
        self.assertEqual(removed, ['kairos-oauth-idx-ab12'])

    def test_run_refuses_a_bad_suffix_before_touching_docker(self):
        m = load()
        with mock.patch.object(m, 'docker') as d, self.assertRaises(ValueError):
            m.run(m.parse_args(['--suffix', 'knowledge-graphs-x']))
        d.assert_not_called()

    def test_the_container_has_no_network_and_no_fixed_foreign_resources(self):
        m = load()
        seen = []
        fake = lambda *a, **k: (seen.append(a), mock.Mock(returncode=0, stdout='', stderr=''))[1]
        with mock.patch.object(m, 'docker', fake), mock.patch.object(m, 'wait_ready'):
            m.start_server('kairos-oauth-idx-ab12', 'kairos-oauth-idx:ab12')
        run = [a for a in seen if a[:1] == ('run',)][0]
        self.assertIn('--network=none', run)
        self.assertIn('kairos-oauth-idx-ab12', run)
        self.assertNotIn('-v', run)
        self.assertFalse(any('knowledge-graphs' in str(a) for a in run))


class SeedTests(unittest.TestCase):
    def test_sizes_are_configurable_and_reach_the_sql(self):
        sql = load().seed_sql(memories=123, jobs=456, sessions=78)
        for n in ('123', '456', '78'):
            self.assertIn(n, sql)


if __name__ == '__main__':
    unittest.main()
