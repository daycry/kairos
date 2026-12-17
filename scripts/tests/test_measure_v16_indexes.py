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
        with mock.patch.object(m, 'start_server', side_effect=RuntimeError('boom')), mock.patch.object(m, 'in_use', return_value=[]), \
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


class ImageAndReuseTests(unittest.TestCase):
    def test_remove_image_checks_the_result_of_rmi(self):
        m = load()
        with mock.patch.object(m, 'docker', return_value=mock.Mock(returncode=1, stdout='', stderr='conflict: image is being used')):
            with self.assertRaises(RuntimeError):
                m.remove_image('kairos-oauth-idx:ab12')

    def test_remove_image_calls_rmi_for_the_own_tag_and_refuses_others(self):
        m = load()
        with mock.patch.object(m, 'docker', return_value=mock.Mock(returncode=0, stdout='', stderr='')) as d:
            m.remove_image('kairos-oauth-idx:ab12')
            d.assert_called_once_with('rmi', 'kairos-oauth-idx:ab12')
            with self.assertRaises(ValueError):
                m.remove_image('knowledge-graphs-memory-postgres:latest')
            self.assertEqual(d.call_count, 1)

    def test_in_use_reports_the_container_and_the_image_of_another_run(self):
        m = load()

        def fake(*a, **k):
            if a[:1] == ('ps',):
                return mock.Mock(returncode=0, stdout='kairos-oauth-idx-ab12\n', stderr='')
            return mock.Mock(returncode=0, stdout='[{}]', stderr='')  # `image inspect` finds it
        with mock.patch.object(m, 'docker', fake):
            self.assertEqual(m.in_use('kairos-oauth-idx-ab12', 'kairos-oauth-idx:ab12', True), ['container kairos-oauth-idx-ab12', 'image kairos-oauth-idx:ab12'])
            self.assertEqual(m.in_use('kairos-oauth-idx-zz99', 'kairos-oauth-idx:zz99', False), [])

    def test_a_suffix_already_in_use_is_refused_and_nothing_is_removed(self):
        m = load()
        with mock.patch.object(m, 'in_use', return_value=['container kairos-oauth-idx-ab12']), mock.patch.object(m, 'remove_container') as rc, \
                mock.patch.object(m, 'remove_image') as ri, mock.patch.object(m, 'build_image') as bi, mock.patch.object(m, 'start_server') as ss:
            with self.assertRaises(RuntimeError):
                m.run(m.parse_args(['--suffix', 'ab12']))
        for mocked in (rc, ri, bi, ss):
            mocked.assert_not_called()

    def run_ok(self, extra=()):
        m = load()
        with mock.patch.object(m, 'in_use', return_value=[]), mock.patch.object(m, 'build_image'), mock.patch.object(m, 'start_server'), \
                mock.patch.object(m, 'psql', return_value=''), mock.patch.object(m, 'measure_all', side_effect=lambda n, qs, r: {q: 5.0 for q in qs}), \
                mock.patch.object(m, 'remove_container') as rc, mock.patch.object(m, 'remove_image') as ri:
            report = m.run(m.parse_args(['--suffix', 'ab12', *extra]))
        return report, rc, ri

    def test_run_removes_the_image_it_built_and_keeps_it_on_request(self):
        _, rc, ri = self.run_ok()
        rc.assert_called_once_with('kairos-oauth-idx-ab12')
        ri.assert_called_once_with('kairos-oauth-idx:ab12')
        _, _, kept = self.run_ok(['--keep-image'])
        kept.assert_not_called()

    def test_the_report_carries_the_informative_measures_with_their_candidate_or_why_none(self):
        report, _, _ = self.run_ok()
        info = report['informative']
        self.assertEqual(info['A1_jobs_by_state']['best_candidate'], 'jobs_state_created_at')
        self.assertEqual(info['A1_jobs_by_state']['with_candidate_p95_ms'], 5.0)
        self.assertIsNone(info['A1_validation_counts']['best_candidate'])
        self.assertIn('no candidate', info['A1_validation_counts']['note'])
        self.assertIn('events', info['A1_activity_since_by_agent']['note'])
        self.assertTrue(set(info) <= set(load().QUERIES))


class QueryShapeTests(unittest.TestCase):
    def test_every_candidate_query_exists_and_each_query_is_either_decisive_or_informative(self):
        m = load()
        decisive = {q for _, _, qs in m.CANDIDATES.values() for q in qs}
        self.assertTrue(decisive <= set(m.QUERIES))
        self.assertFalse(decisive & set(m.INFORMATIVE))
        for q in set(m.QUERIES) - decisive - set(m.INFORMATIVE):
            self.fail(f'{q} neither decides a candidate nor is informative')

    def test_the_candidates_are_tied_to_the_queries_dc05_assigns_them(self):
        c = load().CANDIDATES
        self.assertEqual(set(c['memory_items_recent_at'][2]), {'A2_notes_recent', 'A2_notes_since', 'A3_notes_by_validation'})
        self.assertEqual(set(c['jobs_state_created_at'][2]), {'A1_oldest_pending', 'A3_jobs_by_state'})
        self.assertEqual(set(c['jobs_created_at'][2]), {'A2_jobs_recent', 'A2_jobs_since'})

    def test_the_activity_of_a1_is_measured_on_events_and_the_validation_counts_on_live_memories(self):
        q = load().QUERIES
        self.assertIn('memory.events', q['A1_activity_since_by_agent'])
        self.assertIn("agent_id", q['A1_activity_since_by_agent'])
        self.assertIn('GROUP BY', q['A1_validation_counts'])
        self.assertIn('NOT deleted', q['A1_validation_counts'])


class SeedTests(unittest.TestCase):
    def test_sizes_are_configurable_and_reach_the_sql(self):
        sql = load().seed_sql(memories=123, jobs=456, sessions=78)
        for n in ('123', '456', '78'):
            self.assertIn(n, sql)

    def test_density_is_spread_over_the_span_and_configurable(self):
        m = load()
        self.assertIn('* 730 * interval', m.seed_sql(10, 10, 10))
        self.assertIn('* 365 * interval', m.seed_sql(10, 10, 10, span_days=365))
        self.assertNotIn("i * interval '2 seconds'", m.seed_sql(10, 10, 10))
        with self.assertRaises(ValueError):
            m.seed_sql(10, 10, 10, span_days=0)

    def test_events_follow_the_memories_unless_told_otherwise(self):
        m = load()
        self.assertIn('memory.events', m.seed_sql(777, 1, 1))
        self.assertIn('777 AS n', m.seed_sql(777, 1, 1).split('INSERT INTO memory.events')[1])
        self.assertIn('55 AS n', m.seed_sql(777, 1, 1, events=55).split('INSERT INTO memory.events')[1])

    def test_the_seed_does_not_vacuum_inside_the_script_and_run_vacuums_after_it(self):
        m = load()
        self.assertNotIn('VACUUM', m.seed_sql(1, 1, 1))
        seen = []
        with mock.patch.object(m, 'in_use', return_value=[]), mock.patch.object(m, 'build_image'), mock.patch.object(m, 'start_server'), \
                mock.patch.object(m, 'psql', side_effect=lambda n, sql, check=True: seen.append(sql) or ''), mock.patch.object(m, 'measure_all', return_value={}), \
                mock.patch.object(m, 'remove_container'), mock.patch.object(m, 'remove_image'):
            try:
                m.run(m.parse_args(['--suffix', 'ab12']))
            except KeyError:
                pass  # measure_all is empty here; only the order of the psql calls matters
        seeded = [i for i, sql in enumerate(seen) if 'INSERT INTO memory.events' in sql]
        vacuumed = [i for i, sql in enumerate(seen) if sql.startswith('VACUUM ANALYZE')]
        self.assertTrue(seeded and vacuumed and vacuumed[0] == seeded[0] + 1)


if __name__ == '__main__':
    unittest.main()
