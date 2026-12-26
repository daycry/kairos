"""T-05 (memory-learning, CA-19, CA-20): the simulated agent and the gate on what it uses, with a fake `context` (no database, no Docker)."""
import asyncio
import json
import unittest
from unittest import mock

from memory_platform.tests.retrieval_eval import simulated_agent as sa
from memory_platform.tests.retrieval_eval.run import FAKE_LABEL, HERE, STRUCTURAL_KEYS, evaluate_usage, load_dataset, run


def section(key, title='Title', excerpt='text'):
    return '[episodic:proj:i-%s:1] %s\n%s\n' % (key, title, excerpt)


class Fake:
    """Answers `context` with the text written for each question; its `items` always name m1, so a test sees whether only the text counts."""

    def __init__(self, texts):
        self.texts, self.requests = texts, []

    async def context(self, actor, request):
        self.requests.append(request)
        return {'items': [{'item_id': 'i-m1'}], 'context': self.texts[request['q']]}


IDS = {'i-m%d' % n: 'm%d' % n for n in range(1, 10)}


def questions(*pairs):
    return [{'id': q, 'q': q, 'subset': 'es', 'expected': expected} for q, expected in pairs]


def measure(texts, asked, **options):
    fake = Fake(texts)
    return asyncio.run(sa.measure_usage(fake, {}, 'proj', IDS, asked, **options)), fake


class SimulatedAgentTests(unittest.TestCase):
    def test_the_metrics_of_two_questions_computed_by_hand(self):
        texts = {'a': section('m2') + section('m1'), 'b': section('m3') + section('m4')}
        row, fake = measure(texts, questions(('a', ['m1']), ('b', ['m5'])))
        tokens = sum(-(-len(text) // 4) for text in texts.values())
        self.assertEqual(row, {'max_tokens': None, 'questions': 2, 'recall@5': 0.5, 'mrr': 0.25, 'injected': 4, 'used': 1, 'injected_tokens': tokens,
                               'usage_rate': 0.25, 'answered_rate': 0.5, 'tokens_per_useful': float(tokens)})
        self.assertNotIn('max_tokens', fake.requests[0])  # without a budget the request is the one of today

    def test_a_memory_is_used_only_when_the_text_names_it(self):
        # `items` names m1 in every answer of the fake: it is not what the agent reads
        for text in ('', section('m2'), section('m2', excerpt='about m1 and i-m1'), '[episodic:proj:i-m1', '[episodic:proj:i-m1:1] '):
            with self.subTest(text=text):
                self.assertEqual(measure({'a': text}, questions(('a', ['m1'])))[0]['used'], 0)
        self.assertEqual(measure({'a': '[episodic:proj:i-m1:1] T'}, questions(('a', ['m1'])))[0]['used'], 1)

    def test_a_memory_named_twice_counts_once_and_one_outside_the_corpus_counts_as_injected(self):
        row, _ = measure({'a': section('m1') + section('m1') + section('other')}, questions(('a', ['m1'])))
        self.assertEqual((row['injected'], row['used'], row['usage_rate']), (2, 1, 0.5))

    def test_nothing_useful_has_no_cost_per_useful_memory(self):
        row, _ = measure({'a': ''}, questions(('a', ['m1'])))
        self.assertEqual((row['injected_tokens'], row['usage_rate'], row['tokens_per_useful']), (0, 0.0, None))

    def test_the_estimate_rounds_up(self):
        self.assertEqual([sa.estimate_tokens('x' * n) for n in (0, 1, 4, 5)], [0, 1, 1, 2])

    def test_a_budget_reaches_the_request(self):
        row, fake = measure({'a': section('m1')}, questions(('a', ['m1'])), max_tokens=800)
        self.assertEqual((row['max_tokens'], fake.requests[0]['max_tokens']), (800, 800))


class UsageGateTests(unittest.TestCase):
    THRESHOLDS = {'max_usage_drop_points': 10}

    @staticmethod
    def report(usage_rate, answered_rate, name='no_budget'):
        return {'usage': {name: {'usage_rate': usage_rate, 'answered_rate': answered_rate}}}

    def checks(self, report, baseline, thresholds=None):
        return [f['check'] for f in evaluate_usage(report, self.THRESHOLDS if thresholds is None else thresholds, baseline)]

    def test_a_drop_of_more_than_ten_points_fails_and_exactly_ten_does_not(self):
        base = self.report(0.5, 0.9)
        self.assertEqual(self.checks(self.report(0.4, 0.8), base), [])
        self.assertEqual(self.checks(self.report(0.3999, 0.9), base), ['usage_drop:no_budget:usage_rate'])
        self.assertEqual(self.checks(self.report(0.5, 0.7999), base), ['usage_drop:no_budget:answered_rate'])
        self.assertEqual(self.checks(self.report(0.9, 1.0), base), [])

    def test_a_missing_threshold_measurement_or_reference_fails(self):
        base = self.report(0.5, 0.9)
        self.assertEqual(self.checks(base, base, {}), ['threshold_missing:max_usage_drop_points'])
        self.assertEqual(self.checks({}, base), ['usage_missing:no_budget'])
        self.assertEqual(self.checks({'usage': {}}, {'usage': {}}), ['usage_missing'])
        for baseline in (None, {}):
            self.assertEqual(self.checks(base, baseline), ['usage_baseline_missing:no_budget'])
        # a budget added to the measurement needs its own reference
        both = {'usage': {**base['usage'], 'budget_800': {'usage_rate': 1.0, 'answered_rate': 1.0}}}
        self.assertEqual(self.checks(both, base), ['usage_baseline_missing:budget_800'])

    def test_losing_the_expected_memory_of_eight_questions_makes_the_whole_gate_fail(self):
        # The frozen corpus and the published thresholds and baseline: only the text the agent receives gets worse.
        records, digest = load_dataset(HERE / 'dataset-v1.jsonl')
        asked = [r for r in records if r['type'] == 'question']
        corpus = [r['id'] for r in records if r['type'] != 'question']
        ids = {'i-' + key: key for key in corpus}
        published = json.loads((HERE / 'baseline.json').read_text(encoding='utf-8'))['usage']['no_budget']
        self.assertEqual((published['questions'], published['answered_rate']), (len(asked), 1.0))

        def gate(lost):
            texts = {}
            for position, question in enumerate(asked):
                others = [key for key in corpus if key not in question['expected']][:9]
                texts[question['q']] = ''.join(section(key) for key in ([] if position < lost else question['expected']) + others)
            usage = asyncio.run(sa.measure_usage(Fake(texts), {}, 'proj', ids, asked))
            report = {key: key for key in STRUCTURAL_KEYS}
            report.update({'dataset_sha256': digest, 'embedding_provider': FAKE_LABEL, 'usage': {'no_budget': usage}})
            module = 'memory_platform.tests.retrieval_eval.run.'
            with mock.patch(module + 'build_report', side_effect=[report, dict(report)]), mock.patch(module + 'evaluate_gate', return_value=[]), \
                    mock.patch(module + 'evaluate_abstention', return_value=[]):
                return run(dsn='d', test_dsn='d')['gate']
        self.assertTrue(gate(7)['passed'])  # 9.7 points
        failed = gate(8)  # 11.1 points
        self.assertFalse(failed['passed'])
        self.assertEqual([f['check'] for f in failed['failures']], ['usage_drop:no_budget:answered_rate'])

    def test_two_runs_that_use_different_memories_are_not_deterministic(self):
        self.assertIn('usage', STRUCTURAL_KEYS)


if __name__ == '__main__':
    unittest.main()
