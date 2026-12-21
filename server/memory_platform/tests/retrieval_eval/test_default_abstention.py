"""T-03 (identity-oauth, CA-07): the measurement of recall with and without abstention by default, with fakes (no database, no Docker)."""
import asyncio
import json
import unittest

from memory_platform.tests.retrieval_eval import default_abstention as da


class Fake:
    """A `search`/`context` that abstains below `threshold` when `default` is on; `best` maps each question to its cosine; `protected` questions never abstain."""

    def __init__(self, default, best, threshold=0.5, protected=()):
        self.default, self.best, self.threshold, self.protected = default, best, threshold, set(protected)
        self.requests = []

    async def search(self, actor, request):
        self.requests.append(request)
        assert 'abstain' not in request  # the client says nothing: the server default decides
        q = request['q']
        gone = self.default and self.best.get(q, 0.0) < self.threshold and q not in self.protected
        items = [] if gone else [{'item_id': 'i-' + q, 'title': 'T ' + q}]
        return {'items': items, 'abstained': gone} if self.default else {'items': items}

    async def context(self, actor, request):
        answer = await self.search(actor, request)
        return {**answer, 'context': ''}


IDS = {'i-p1': 'm1', 'i-p2': 'm2'}
POSITIVES = [{'q': 'p1', 'subset': 'es', 'expected': ['m1']}, {'q': 'p2', 'subset': 'es', 'expected': ['m2']}]
NEGATIVES = [{'q': 'n1'}, {'q': 'n2'}]
BEST = {'p1': 0.9, 'p2': 0.3, 'n1': 0.1, 'n2': 0.8, da.REPORT_QUERY: 0.1}


class DefaultAbstentionTests(unittest.TestCase):
    def measure(self, best=BEST, protected=()):
        retrievals = {'off': Fake(False, best), 'on': Fake(True, best, protected=protected)}
        return asyncio.run(da.measure_default_abstention({}, 'proj', IDS, POSITIVES, NEGATIVES, retrievals)), retrievals

    def test_both_tools_and_both_variants_are_measured_without_saying_abstain(self):
        section, retrievals = self.measure()
        self.assertEqual(set(section['results']), {'search', 'context'})
        self.assertEqual(set(section['results']['search']), {'off', 'on'})
        off, on = section['results']['search']['off'], section['results']['search']['on']
        self.assertEqual((off['recall@5'], off['correct_abstention'], off['false_abstention']), (1.0, 0.0, 0.0))
        self.assertEqual((on['recall@5'], on['correct_abstention'], on['false_abstention']), (0.5, 0.5, 0.5))  # p2 (0.3) is a false abstention, n1 a correct one
        self.assertEqual(section['results']['context'], section['results']['search'])
        self.assertTrue(retrievals['on'].requests)  # and Fake.search asserted that `abstain` was never sent

    def test_the_comparison_flags_a_recall_drop_and_none_when_nothing_is_lost(self):
        dropped, _ = self.measure()
        self.assertTrue(dropped['comparison']['search']['recall_drops'])
        self.assertEqual(dropped['comparison']['search']['delta']['recall@5'], -0.5)
        kept, _ = self.measure(best={**BEST, 'p2': 0.9})
        self.assertFalse(kept['comparison']['context']['recall_drops'])
        self.assertEqual(kept['comparison']['context']['delta'], {'recall@1': 0.0, 'recall@5': 0.0, 'recall@10': 0.0, 'mrr': 0.0})

    def test_without_a_threshold_the_recall_drop_is_unknown_not_false(self):
        from types import SimpleNamespace
        best = {**BEST, 'p2': 0.9, 'n1': 0.9}  # nothing abstains: the variants coincide
        off, on = Fake(False, best), Fake(True, best)
        for fake, thresholds in ((off, {}), (on, {})):
            fake.settings = SimpleNamespace(abstain_thresholds=thresholds)
        section = asyncio.run(da.measure_default_abstention({}, 'proj', IDS, POSITIVES, NEGATIVES, {'off': off, 'on': on}))
        self.assertTrue(section['uncalibrated'])
        for tool in ('search', 'context'):
            comparison = section['comparison'][tool]
            self.assertTrue(comparison['uncalibrated'])
            self.assertIsNone(comparison['recall_drops'])
            self.assertIn('threshold', comparison['recall_drops_reason'])
        line = da.result_line(section, 'm', None, False)
        self.assertTrue(line['uncalibrated'])
        self.assertEqual(line['recall_drops'], {'search': None, 'context': None})
        self.assertEqual(json.loads(json.dumps(line))['recall_drops']['search'], None)

    def test_with_a_threshold_the_flags_are_calibrated_booleans(self):
        from types import SimpleNamespace
        on = Fake(True, BEST)
        on.settings = SimpleNamespace(abstain_thresholds={'model': 0.5})
        section = asyncio.run(da.measure_default_abstention({}, 'proj', IDS, POSITIVES, NEGATIVES, {'off': Fake(False, BEST), 'on': on}))
        self.assertFalse(section['uncalibrated'])
        self.assertIs(section['comparison']['search']['recall_drops'], True)
        self.assertFalse(da.result_line(section, 'm', 0.5, True)['uncalibrated'])

    def test_the_question_of_the_report_is_asked_in_every_tool_and_variant(self):
        section, _ = self.measure()
        query = section['report_query']
        self.assertEqual(query['q'], 'Pinterest permisos')
        self.assertIs(query['search']['off']['abstained'], False)
        self.assertIs(query['search']['on']['abstained'], True)
        self.assertEqual((query['context']['on']['items'], query['context']['off']['items']), (0, 1))
        self.assertIsNone(query['search']['on']['confidence'])  # the fake retrieval has none; the real one is checked in test_confidence.py (T-10)

    def test_the_printed_line_is_flat_comparable_json(self):
        section, _ = self.measure()
        line = da.result_line(section, 'm', 0.5, True)
        text = json.dumps(line, sort_keys=True)
        self.assertEqual(json.loads(text), line)
        self.assertEqual(set(line['results']['search']['on']), {'recall@5', 'recall@10', 'mrr', 'correct_abstention', 'false_abstention'})
        self.assertEqual(line['recall_drops'], {'search': True, 'context': True})
        self.assertEqual(line['report_query']['search']['on']['abstained'], True)
        self.assertEqual((line['model'], line['threshold'], line['simulated']), ('m', 0.5, True))

    def test_an_abstention_that_still_carries_items_is_reported(self):
        class Leaky(Fake):
            async def search(self, actor, request):
                return {'items': [{'item_id': 'i-p1', 'title': 'x'}], 'abstained': True}
        retrievals = {'off': Fake(False, BEST), 'on': Leaky(True, BEST)}
        section = asyncio.run(da.measure_default_abstention({}, 'proj', IDS, POSITIVES, NEGATIVES, retrievals))
        self.assertEqual(section['results']['search']['on']['abstained_with_items'], 4)


if __name__ == '__main__':
    unittest.main()
