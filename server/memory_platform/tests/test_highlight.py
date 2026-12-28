"""T-03 of search-and-worker: the part of the text that matched, in pieces. The rules on their own, and the whole search on isolated PostgreSQL."""
import asyncio
import json
import time
import unittest
from unittest.mock import patch

from memory_platform import highlight, models as m, retrieval
from memory_platform.tests.test_erasure import MODEL
from memory_platform.tests.test_usage import UsageFixture

ROOTS = {'factura': {'factur'}, 'facturas': {'factur'}, 'casa': {'cas'}, 'castillo': {'castill'}, 'de': set(), 'la': set(), 'study': {'studi'}, 'studies': {'studi'}, 'lote': {'lot'}}


def marked(q, content, title='', excerpt=None, more=(False, False)):
    """`(title, text)` with the marked pieces between brackets, and the whole answer. The roots come from ROOTS, without a database."""
    with patch.object(highlight, 'roots', lambda _store, words: {word: ROOTS.get(word, {word}) for word in words}):
        one = highlight.highlights(None, q, [{'title': title, 'content': content, 'excerpt': content[:500] if excerpt is None else excerpt, 'more': more}])[0]
    return *(''.join(f"[{piece['text']}]" if piece.get('match') else piece['text'] for piece in one[key]) for key in ('title', 'text')), one


class PiecesTests(unittest.TestCase):
    def test_accents_capitals_and_the_forms_that_the_search_takes_as_the_same(self):
        self.assertEqual(marked('factura', 'Las FACTURAS y la Fáctura del lote', 'Factura')[:2], ('[Factura]', 'Las [FACTURAS] y la [Fáctura] del lote'))
        self.assertEqual(marked('studies', 'A study here')[1], 'A [study] here')
        self.assertEqual(marked('casa', 'La casa del castillo, en casapuerta')[1], 'La [casa] del castillo, en casapuerta', 'a word that only starts the same is another one')

    def test_empty_words_only_count_when_there_is_nothing_else(self):
        self.assertEqual(marked('la casa de', 'la casa de la esquina')[1], 'la [casa] de la esquina')
        self.assertEqual(marked('de la', 'la casa de la esquina')[1], '[la] casa [de] [la] esquina')

    def test_the_part_shown_has_the_match_wherever_it_is(self):
        text = 'relleno ' * 1000 + 'aquí está la factura buscada ' + 'cola ' * 1000
        _, shown, one = marked('factura', text)
        self.assertIn('la [factura] buscada', shown)
        self.assertEqual((one['before'], one['after']), (True, True))
        self.assertLessEqual(len(shown), highlight.WINDOW + 2)
        self.assertNotRegex(shown, r'^elleno|col$')
        self.assertIn(''.join(piece['text'] for piece in one['text']), text)

    def test_the_part_with_more_words_of_the_query_goes_first(self):
        text = 'factura sola. ' + 'x ' * 400 + 'lote de la factura completo ' + 'y ' * 400
        self.assertIn('[lote] de la [factura]', marked('factura lote', text)[1])

    def test_an_emoji_before_the_match_moves_nothing(self):
        self.assertEqual(marked('factura', '👩‍🚀🎉 İstanbul ß ﬁ la factura')[1], '👩‍🚀🎉 İstanbul ß ﬁ la [factura]')

    def test_tags_are_text(self):
        text = '<img src=x onerror=alert(1)> factura <b>'
        self.assertEqual(marked('factura', text)[1], '<img src=x onerror=alert(1)> [factura] <b>')
        self.assertEqual(marked('img', text)[1], '<[img] src=x onerror=alert(1)> factura <b>')

    def test_without_a_match_it_shows_the_fragment_and_marks_nothing(self):
        _, shown, one = marked('invoice', 'Principio. ' + 'medio ' * 200, excerpt='el fragmento que respondió', more=(True, True))
        self.assertEqual((shown, one['before'], one['after']), ('el fragmento que respondió', True, True))
        self.assertEqual(marked('factura', '')[2], {'title': [], 'text': [], 'before': False, 'after': False})
        self.assertEqual(marked('🎉 --- !!', 'texto')[1], 'texto', 'a query without words')

    def test_past_its_time_the_last_hits_go_without_it_and_what_was_done_is_given(self):
        hit = {'title': 't', 'content': 'la factura', 'excerpt': 'x', 'more': (False, False)}
        for reached in (0, 1, 2, 3):
            clock = iter([0] + [0.1] * reached + [0.7] + [9] * 20)  # the time ends while it looks for the words, which has 60 % of it
            with self.subTest(reached=reached), patch.object(highlight, 'roots', lambda _store, words: {word: {word} for word in words}), patch.object(highlight.time, 'monotonic', lambda: next(clock)):
                found = highlight.highlights(None, 'factura', [hit] * 3, until=1)
                self.assertEqual([bool(one) for one in found], [place < reached for place in range(3)])

    def test_a_long_text_among_short_ones_is_looked_at_whole(self):
        long, short = 'relleno ' * 2500 + 'la factura', 'nota'
        with patch.object(highlight, 'roots', lambda _store, words: {word: {word} for word in words}):
            found = highlight.highlights(None, 'factura', [{'title': 't', 'content': text, 'excerpt': 'x', 'more': (False, True)} for text in [short] * 99 + [long]])
        self.assertEqual([piece['text'] for piece in found[-1]['text'] if piece.get('match')], ['factura'])
        self.assertEqual(highlight.shares([10, 1000, 5, 1000], 115), [10, 50, 5, 50])
        self.assertEqual((highlight.shares([3, 4], 100), highlight.shares([], 9)), ([3, 4], []))

    def test_with_more_different_words_than_are_asked_nothing_else_is_looked_at(self):
        text = 'factura ' + ' '.join(f'factur{number}' for number in range(600))
        asked = []
        def roots(_store, words):
            asked.append(len(words))
            return {word: {word} for word in words}
        with patch.object(highlight, 'roots', roots), patch.object(highlight, 'MAX_WORDS', 50), patch.object(highlight.Query, 'meant', autospec=True, side_effect=highlight.Query.meant) as meant:
            found = highlight.highlights(None, 'factura', [{'title': '', 'content': text, 'excerpt': 'x', 'more': (False, True)}])
        self.assertEqual((asked, meant.call_count), ([1, 50], 51))
        self.assertEqual([piece['text'] for piece in found[0]['text'] if piece.get('match')], ['factura'])

    def test_the_text_is_of_the_version_of_the_hit(self):
        texts, hit = {}, {'layer': 'episodic', 'project_id': 'p', 'item_id': 'i', 'title': 't', 'excerpt': 'x'}
        retrieval.keep(texts, [{**hit, 'version': 1, 'content': 'antes'}])
        retrieval.keep(texts, [{**hit, 'version': 1, 'content': 'la misma'}])
        self.assertEqual(texts['episodic', 'p', 'i']['content'], 'antes')
        retrieval.keep(texts, [{**hit, 'version': 2, 'content': 'corregida mientras se buscaba'}])
        self.assertEqual(texts['episodic', 'p', 'i']['content'], 'corregida mientras se buscaba')

    def test_words_with_signs_and_the_ones_of_a_pattern(self):
        self.assertEqual(marked('store.mjs T-30', 'lib/store.mjs cierra T-30 y T-301')[1], 'lib/[store].[mjs] cierra [T]-[30] y [T]-301')
        self.assertEqual(marked('a+b (c|d', 'a+b (c|d')[1], '[a]+[b] ([c]|[d]')
        self.assertEqual(marked('casa', 'mi_casa_nueva')[1], 'mi_[casa]_nueva')

    def test_a_very_long_word_is_not_cut_in_the_middle_of_the_match(self):
        word = 'z' * 900
        self.assertEqual(marked(word, 'antes ' + word + ' después')[1], f'antes [{word}]')

    def test_the_most_hits_with_the_longest_texts(self):
        hit = {'title': 't', 'content': 'factura de una casa normal ' * 3704, 'excerpt': 'x', 'more': (False, True)}
        started = time.perf_counter()
        with patch.object(highlight, 'roots', lambda _store, words: {word: ROOTS.get(word, {word}) for word in words}):
            self.assertEqual(len(highlight.highlights(None, 'factura casa lote', [hit] * 100)), 100)
        self.assertLess(time.perf_counter() - started, 3, 'it is bounded, also in a slow machine: it took 5 s when the window was chosen again for each match')


class SearchTests(UsageFixture):
    def setUp(self):
        super().setUp()
        self.far = self.ingest('x', payload={'title': 'Cierre del mes', 'content': 'Introducción larga. ' * 250 + 'Las facturas pendientes se cierran el viernes. ' + 'Resto. ' * 100, 'source': {'uri': 'fixture://1'},
                               'facts': [{'subject': 'facturas', 'predicate': 'se cierran', 'object': 'viernes', 'evidence_quote': 'Las facturas pendientes se cierran el viernes.'}]}, occurred_at='2026-03-03T10:00:00Z')[0]['item_id']
        self.web = self.client()
        self.headers = self.key('p1', scopes=('read', 'write'))[1]

    def ask(self, path='/v1/search', **body):
        answer = self.web.post(path, headers=self.headers, json={'project_ids': ['p1'], 'q': 'factura', 'semantic': False, **body})
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def test_the_word_far_from_the_start_with_the_dictionaries_of_the_search(self):
        hit = self.ask(highlight=True)['items'][0]
        text = ''.join(piece['text'] for piece in hit['highlight']['text'])
        self.assertIn('Las facturas pendientes', text)
        self.assertNotIn('facturas', hit['excerpt'], 'the start of the memory does not have it')
        self.assertEqual([piece['text'] for piece in hit['highlight']['text'] if piece.get('match')], ['facturas'])
        self.assertEqual((hit['occurred_at'][:19], hit['highlight']['before'], hit['highlight']['after']), ('2026-03-03T10:00:00', True, True))

    def test_the_empty_words_are_the_ones_of_the_dictionaries(self):
        hit = self.ask(q='las facturas se cierran', highlight=True)['items'][0]
        self.assertEqual([piece['text'] for piece in hit['highlight']['text'] if piece.get('match')], ['facturas', 'cierran'])

    def test_the_facts_mark_their_quote_and_have_the_date_of_the_memory(self):
        hit = self.ask(highlight=True, layers=['temporal'])['items'][0]
        self.assertEqual(([piece['text'] for piece in hit['highlight']['text'] if piece.get('match')], hit['occurred_at'][:10]), (['facturas'], '2026-03-03'))

    def test_who_does_not_ask_gets_nothing_new_and_the_context_neither(self):
        for answer in (self.ask(), self.ask(highlight=False), self.ask('/v1/context'), self.ask(layers=['temporal'])):
            self.assertTrue(answer['items'])
            for hit in answer['items']:
                self.assertEqual(set(hit) & {'occurred_at', 'highlight'}, set())
        plain, asked = self.ask(), self.ask(highlight=True)
        for hit in asked['items']:
            del hit['occurred_at'], hit['highlight']
        self.assertEqual(asked, plain, 'the same hits in the same order')

    def test_by_meaning_alone_it_shows_the_fragment_that_answered(self):
        content = self.sql('SELECT payload FROM memory.memory_items WHERE id=%s', self.far)[0]['payload']['content']
        start = len('Cierre del mes') + 1 + content.index('Las facturas')
        job = self.running(self.far, 'embed')
        self.assertTrue(self.store.complete_job(job['id'], 5, {'vector': [1.0, 0.5], 'model': MODEL, 'verified': True, 'canonical_hash': job['canonical_hash'],
                        'chunks': [{'ordinal': 0, 'char_start': 0, 'char_end': start, 'vector': [0.0, 1.0]}, {'ordinal': 1, 'char_start': start, 'char_end': start + 47, 'vector': [1.0, 0.5]},
                                   {'ordinal': 2, 'char_start': start + 47, 'char_end': len('Cierre del mes') + 1 + len(content), 'vector': [0.0, 1.0]}]}))
        found = retrieval.Retrieval(self.store, type('S', (), {'embedding_model': MODEL, 'embed_enabled': True, 'embedding_query_timeout': 10, 'request_timeout': 30, 'fusion_weights': {}, 'fusion_k': 60, 'fusion_validated_bonus': 0,
                                                              'abstain_default': False, 'abstain_thresholds': {}})(), self.Meaning())
        self.addCleanup(found.close)
        hit = asyncio.run(found.search(self.admin, m.Search(project_ids=['p1'], q='invoices', highlight=True)))['items'][0]
        self.assertEqual((hit['highlight']['text'], hit['highlight']['before'], hit['highlight']['after']), ([{'text': 'Las facturas pendientes se cierran el viernes.'}], True, True))

    class Meaning:
        async def embed(self, _text, query=False):
            return {'embedding': [1.0, 0.5], 'model': MODEL}

    def test_a_marking_that_fails_or_takes_long_leaves_the_search_as_it_is(self):
        plain = self.ask()['items']
        def slow(*_):
            time.sleep(0.3)
        for broken in (patch.object(highlight, 'highlights', side_effect=RuntimeError('broken')), patch.object(highlight, 'highlights', slow)):
            with broken, patch.object(retrieval, 'HIGHLIGHT_SECONDS', 0.02):
                items = self.ask(highlight=True)['items']
            self.assertEqual([hit['item_id'] for hit in items], [hit['item_id'] for hit in plain])
            self.assertNotIn('highlight', json.dumps(items))

    def test_a_search_without_hits(self):
        self.assertEqual(self.ask(q='nadaqueverzz', highlight=True)['items'], [])


if __name__ == '__main__':
    unittest.main()
