"""`confidence` (T-10, CA-07, DC-16): `search` and `context` say how good the best semantic match was, with abstention off or on.

The decision of T-03 (improvement-plan.md, «Valores medidos»): abstention is NOT on by default (the recall of the bench would drop from 1.000 to 0.958), so a client
that wants the answer «nothing relevant» asks for it (`abstain: true`) and one that wants to judge by itself reads `confidence`. No database and no web framework.
"""
import asyncio
import unittest
from unittest.mock import AsyncMock, Mock

from memory_platform import models as m
from memory_platform.config import Settings
from memory_platform.retrieval import Retrieval

MODEL = 'nomic-embed-text'
ROW = {'ref': 'episodic:a:lex:1', 'project_id': 'a', 'item_id': 'lex', 'version': 1, 'layer': 'episodic', 'title': 'Lexical', 'excerpt': 'x', 'validation_status': 'validated'}


def semantic(score, item):
    return {'ref': 'episodic:a:%s:1' % item, 'project_id': 'a', 'item_id': item, 'version': 1, 'layer': 'episodic', 'title': 'Semantic', 'excerpt': 'x',
            'validation_status': 'validated', 'score': score, 'embedding_model': MODEL, 'candidates_truncated': False, 'candidate_limit': 10000}


def make(thresholds=None, scores=(0.2,), lexical=False, vectors=True, truncated=False, default=False):
    store = Mock()
    store.search_items.return_value = [dict(ROW)] if lexical else []
    store.search_documents.return_value = []
    store.search_native_facts.return_value = []
    store.has_vectors.return_value = vectors
    store.search_vectors.return_value = [dict(semantic(score, 'sem%d' % number), candidates_truncated=truncated) for number, score in enumerate(scores)]
    settings = Settings('unused', request_timeout=5, abstain_thresholds=thresholds or {}, abstain_default=default, embedding_model=MODEL)
    return Retrieval(store, settings, Mock(embed=AsyncMock(return_value={'embedding': [1.0, 0.0], 'model': MODEL, 'verified': True})))


def ask(retrieval, tool='search', **extra):
    return asyncio.run(getattr(retrieval, tool)({}, getattr(m, tool.capitalize())(project_ids=['a'], q='question', layers=['episodic'], **extra)))


class ConfidenceTests(unittest.TestCase):
    def test_it_is_the_best_semantic_score_with_its_model_and_threshold(self):
        answer = ask(make({MODEL: 0.5}, scores=(0.1, 0.7, 0.3)))
        self.assertEqual(answer['confidence'], {'score': 0.7, 'model': MODEL, 'threshold': 0.5, 'low': False})

    def test_below_the_threshold_it_is_low_and_the_items_are_still_there_without_abstain(self):
        answer = ask(make({MODEL: 0.5}, scores=(0.2,)))
        self.assertEqual(answer['confidence'], {'score': 0.2, 'model': MODEL, 'threshold': 0.5, 'low': True})
        self.assertEqual([item['item_id'] for item in answer['items']], ['sem0'])
        self.assertNotIn('abstained', answer)  # abstention is off by default: the answer of today plus `confidence`

    def test_a_model_without_threshold_has_the_score_and_no_judgement(self):
        answer = ask(make({}, scores=(0.2,)))
        self.assertEqual(answer['confidence'], {'score': 0.2, 'model': MODEL})

    def test_the_score_is_rounded_to_four_decimals(self):
        self.assertEqual(ask(make({}, scores=(0.123456789,)))['confidence']['score'], 0.1235)

    def test_low_and_abstention_judge_the_published_score_at_the_boundary(self):
        # 0.49996 is published as 0.5: the threshold is 0.5, so it is not low and it does not abstain; 0.49994 is published as 0.4999 and does both.
        for best, score, low in ((0.49996, 0.5, False), (0.49994, 0.4999, True), (0.5, 0.5, False), (0.50004, 0.5, False)):
            with self.subTest(best=best):
                answer = ask(make({MODEL: 0.5}, scores=(best,)), abstain=True)
                self.assertEqual(answer['confidence'], {'score': score, 'model': MODEL, 'threshold': 0.5, 'low': low})
                self.assertIs(answer['abstained'], low)
                self.assertEqual(answer['confidence']['score'] < answer['confidence']['threshold'], low)

    def test_with_abstain_the_question_of_the_report_answers_abstained_and_a_low_confidence(self):
        answer = ask(make({MODEL: 0.5}, scores=(0.2,)), abstain=True)
        self.assertIs(answer['abstained'], True)
        self.assertEqual(answer['items'], [])
        self.assertIs(answer['confidence']['low'], True)
        self.assertLess(answer['confidence']['score'], answer['confidence']['threshold'])

    def test_a_lexical_hit_keeps_the_items_and_the_confidence_says_what_the_vectors_found(self):
        answer = ask(make({MODEL: 0.5}, scores=(0.2,), lexical=True), abstain=True)
        self.assertIs(answer['abstained'], False)
        self.assertIs(answer['confidence']['low'], True)

    def test_there_is_no_confidence_without_a_complete_semantic_answer(self):
        cases = {'layer not asked for': ask(make({MODEL: 0.5}), semantic=False), 'no vectors': ask(make({MODEL: 0.5}, vectors=False)),
                 'truncated': ask(make({MODEL: 0.5}, truncated=True)), 'no candidate': ask(make({MODEL: 0.5}, scores=()))}
        broken = make({MODEL: 0.5})
        broken.store.search_vectors.side_effect = RuntimeError('boom')
        cases['store error'] = ask(broken)
        for name, answer in cases.items():
            self.assertNotIn('confidence', answer, name)

    def test_context_carries_the_same_confidence(self):
        answer = ask(make({MODEL: 0.5}, scores=(0.9,)), 'context')
        self.assertEqual(answer['confidence'], {'score': 0.9, 'model': MODEL, 'threshold': 0.5, 'low': False})
        self.assertIn('context', answer)

    def test_abstention_stays_off_by_default(self):
        self.assertIs(Settings('unused').abstain_default, False)

    def test_the_model_of_the_answer_describes_confidence_as_optional(self):
        self.assertFalse(m.SearchResult.model_fields['confidence'].is_required())
        self.assertIn('confidence', m.SearchResult.model_json_schema()['properties'])
        m.SearchResult.model_validate({'items': [], 'backends': {}, 'partial': False, 'confidence': {'score': 0.2, 'model': MODEL}})
        m.SearchResult.model_validate({'items': [], 'backends': {}, 'partial': False})


if __name__ == '__main__':
    unittest.main()
