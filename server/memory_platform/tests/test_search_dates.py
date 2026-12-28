"""T-02 of search-and-worker: a search between two dates shows nothing of another day, whatever route finds it. On isolated PostgreSQL."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from memory_platform import models as m, store_vectors
from memory_platform.store_common import within
from memory_platform.tests.test_erasure import MODEL
from memory_platform.tests.test_usage import UsageFixture
from memory_platform.tests.test_vector_search_paths import MODEL as INDEXED_MODEL, VectorSearchPathTests, cosine, vectors

OLD, MIDDLE, NEW = 'antigua7zq', 'mediana7zq', 'reciente7zq'
DAYS = {OLD: '2026-01-10T09:00:00Z', MIDDLE: '2026-03-03T23:30:00Z', NEW: '2026-06-20T09:00:00Z'}


def moment(text):
    return datetime.fromisoformat(text)


MARCH = (moment('2026-03-01T00:00:00+00:00'), moment('2026-03-31T23:59:59+00:00'))


class RequestTests(unittest.TestCase):
    def test_a_date_needs_its_zone_and_the_order_counts(self):
        base = {'project_ids': ['p1'], 'q': 'x'}
        for wrong in ({'occurred_from': '2026-03-01T00:00:00'}, {'occurred_to': '2026-03-01'}, {'occurred_from': '2026-03-02T00:00:00Z', 'occurred_to': '2026-03-01T00:00:00Z'}, {'occurred_from': "2026-03-01' OR true --"}, {'occurred_to': '9999-12-31T23:59:59-14:00'}):
            with self.subTest(wrong=wrong), self.assertRaises(ValidationError):
                m.Search.model_validate({**base, **wrong})
        same = m.Search.model_validate({**base, 'occurred_from': '2026-03-01T00:00:00+02:00', 'occurred_to': '2026-02-28T22:00:00Z'})
        self.assertEqual(same.between[0], same.between[1], 'the same moment in two zones is not out of order')
        self.assertIsNone(m.Search.model_validate(base).between)

    def test_the_condition_only_has_digits_and_signs_of_a_date(self):
        for between in (MARCH, (MARCH[0], None), (None, MARCH[1]), (datetime.min.replace(tzinfo=timezone.utc), datetime.max.replace(tzinfo=timezone.utc)), (moment('2026-03-01T00:00:00+20:00'), None)):
            self.assertRegex(within('i.', between), r"^( AND i\.occurred_at(>=|<=)'[-0-9:T.]+\+00:00'::timestamptz){1,2}$", 'in UTC: PostgreSQL does not take a zone of more than 15 hours')
        self.assertEqual((within('i.', None), store_vectors.current_resource()), ('', store_vectors.CURRENT_RESOURCE))


class RouteTests(UsageFixture):
    def setUp(self):
        super().setUp()
        self.items = {word: self.told(word, day) for word, day in DAYS.items()}
        for item in self.items.values():
            self.embed(item)
        self.web = self.client()
        self.headers = self.key('p1', scopes=('read', 'write'))[1]

    def told(self, word, day):
        payload = {'title': f'Title {word}', 'content': f'Content with {word} inside and common words', 'source': {'uri': f'fixture://{word}'}, 'category': 'notes', 'tags': ['t'],
                   'facts': [{'subject': f'subject {word}', 'predicate': 'is', 'object': 'inside', 'evidence_quote': f'Content with {word} inside'}]}
        return self.ingest(word, payload=payload, occurred_at=day)[0]['item_id']

    def named(self, found):
        by_id = {item: word for word, item in self.items.items()}
        return {by_id[hit['item_id']] for hit in found}

    def ask(self, path='/v1/search', status=200, **body):
        answer = self.web.post(path, headers=self.headers, json={'project_ids': ['p1'], 'q': 'common words', 'semantic': False, **body})
        self.assertEqual(answer.status_code, status, answer.text)
        return answer.json()

    def test_every_route_by_itself(self):
        def by_vector(between):
            return self.store.search_vectors(self.admin, ['p1'], [1.0, 0.5], MODEL, between=between)

        routes = {'text': lambda between: self.store.search_items(self.admin, ['p1'], 'common words', between=between),
                  'list': lambda between: self.store.search_items(self.admin, ['p1'], '', between=between),
                  'title': lambda between: self.store.search_items(self.admin, ['p1'], 'antigua7zu mediana7zu reciente7zu', match_mode='any', between=between),
                  'facts': lambda between: self.store.search_native_facts(self.admin, ['p1'], 'inside', between=between),
                  'all the facts': lambda between: self.store.search_native_facts(self.admin, ['p1'], between=between),
                  'fragments': by_vector}
        cases = {(None, None): {OLD, MIDDLE, NEW}, MARCH: {MIDDLE}, (MARCH[0], None): {MIDDLE, NEW}, (None, MARCH[1]): {OLD, MIDDLE}, (moment('2027-01-01T00:00:00+00:00'), None): set()}
        for name, route in routes.items():
            for between, expected in cases.items():
                with self.subTest(route=name, between=between):
                    self.assertEqual(self.named(route(between if any(between) else None)), expected)
        self.sql('DELETE FROM memory.embedding_chunks')
        self.sql('UPDATE memory.embeddings SET chunked=false')
        for between, expected in cases.items():
            with self.subTest(route='the vector of the whole text', between=between):
                self.assertEqual(self.named(by_vector(between if any(between) else None)), expected)
        self.assertEqual([self.store.has_vectors(self.admin, ['p1'], MODEL, between=between) for between in (MARCH, (moment('2027-01-01T00:00:00+00:00'), None))], [True, False])

    def test_both_ends_are_inside(self):
        exact = moment('2026-03-03T23:30:00+00:00')
        self.assertEqual(self.named(self.store.search_items(self.admin, ['p1'], 'common', between=(exact, exact))), {MIDDLE})
        self.assertEqual(self.named(self.store.search_items(self.admin, ['p1'], 'common', between=(exact + timedelta(microseconds=1), None))), {NEW})

    def test_the_last_day_is_the_one_of_who_asks(self):
        """23:30 in UTC on the 3rd is already the 4th in Madrid."""
        def until(moment_text):
            return self.named(self.ask(occurred_to=moment_text)['items'])
        self.assertEqual((until('2026-03-03T23:59:59+01:00'), until('2026-03-04T23:59:59+01:00')), ({OLD}, {OLD, MIDDLE}))

    def test_a_document_has_no_date_and_the_answer_says_it(self):
        document = {'document_id': '11111111-1111-4111-8111-111111111111', 'version': 1, 'title': 'Document of common words', 'content': 'Common words of a document', 'category': 'spec',
                    'source': {'uri': 'fixture://doc', 'sha256': hashlib.sha256(b'Common words of a document').hexdigest()}, 'validation': {'status': 'validated', 'evidence': ['read'], 'validated_by': 'fixture'}}
        self.store.publish_document(self.admin, 'p1', document)
        layers = ['episodic', 'documental']
        without = self.ask(layers=layers)
        self.assertEqual((without['backends']['documental']['status'], sum(hit['layer'] == 'documental' for hit in without['items'])), ('ok', 1))
        dated = self.ask(layers=layers, occurred_from='2020-01-01T00:00:00Z')
        self.assertEqual(dated['backends']['documental'], {'status': 'off', 'count': 0, 'reason': 'no_dates'})
        self.assertEqual((dated['partial'], self.named(dated['items'])), (False, {OLD, MIDDLE, NEW}))
        self.assertEqual(self.ask(layers=['documental'], occurred_to='2030-01-01T00:00:00Z')['items'], [])
        self.embed('11111111-1111-4111-8111-111111111111')
        def by_vector(**asked):
            return {hit['layer'] for hit in self.store.search_vectors(self.admin, ['p1'], [1.0, 0.5], MODEL, **asked)}
        self.assertEqual((by_vector(), by_vector(between=(moment('2020-01-01T00:00:00+00:00'), None))), ({'episodic', 'documental'}, {'episodic'}), 'nor by its vector')

    def test_without_dates_the_answer_is_the_same_as_before(self):
        answer = self.ask(layers=['episodic', 'temporal'])
        self.assertEqual({key for hit in answer['items'] for key in hit} & {'occurred_at', 'highlight'}, set())
        self.assertEqual(answer['backends']['episodic'], {'status': 'ok', 'count': 3})

    def test_the_context_and_the_map_do_not_take_them(self):
        self.assertEqual(self.ask('/v1/context', 422, occurred_from='2026-03-01T00:00:00Z')['error']['code'], 'invalid_request')
        drawn = self.ask('/v1/graph', occurred_from='2026-03-01T00:00:00Z')
        self.assertIn(self.items[OLD], json.dumps(drawn), 'the Map ignores the dates, and its description says so')

    def test_the_server_says_that_it_takes_them(self):
        features = self.web.get('/v1/auth/me', headers=self.headers).json()['capabilities']['features']
        self.assertEqual((features['search_dates'], features['search_highlight']), (True, True))


class IndexedTests(VectorSearchPathTests):
    """A narrow time in a large project: the index of the vectors goes over a part of the rows, and the answer has to be the one of the exact search all the same."""

    def add_items(self, corpus, chunks):
        start = moment('2026-01-01T00:00:00+00:00')
        with self.store.transaction() as c:
            for number, vector in enumerate(corpus):
                ident = f'item-{number:04d}'
                c.execute("""INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector)
                    VALUES(%s,%s,1,repeat('a',64),'note',jsonb_build_object('title',%s::text,'content','x'),'s','a',%s,'')""", (self.pid, ident, ident, start + timedelta(days=number)))
                c.execute("INSERT INTO memory.embeddings(project_id,item_id,resource_type,version,canonical_hash,model,vector) VALUES(%s,%s,'item',1,repeat('a',64),%s,%s)", (self.pid, ident, INDEXED_MODEL, vector))
                if chunks:
                    c.execute("""INSERT INTO memory.embedding_chunks(project_id,item_id,resource_type,version,canonical_hash,model,ordinal,char_start,char_end,embedding)
                        VALUES(%s,%s,'item',1,repeat('a',64),%s,0,0,11,%s::vector)""", (self.pid, ident, INDEXED_MODEL, str(vector)))
            if chunks:
                c.execute('UPDATE memory.embeddings SET chunked=true WHERE project_id=%s', (self.pid,))
        return lambda first, last: (start + timedelta(days=first), start + timedelta(days=last))

    def narrow(self, chunks, route):
        corpus = vectors(400, 768, 21)
        days, query = self.add_items(corpus, chunks), vectors(1, 768, 22)[0]
        with patch.object(store_vectors, route, wraps=getattr(store_vectors, route)) as used:
            for first, last in ((100, 106), (0, 399), (399, 399)):
                with self.subTest(route=route, days=(first, last)):
                    found = self.store.search_vectors(self.actor, [self.pid], query, INDEXED_MODEL, limit=10, between=days(first, last))
                    expected = [f'item-{i:04d}' for i in sorted(range(first, last + 1), key=lambda i: -cosine(query, corpus[i]))[:10]]
                    if last - first < 10:
                        self.assertEqual([hit['item_id'] for hit in found], expected)
                    else:
                        self.assertGreaterEqual(len({hit['item_id'] for hit in found} & set(expected)), 8, 'the index is approximate')
        self.assertTrue(used.called)

    def test_a_narrow_time_by_the_vector_of_the_whole(self):
        self.narrow(False, 'rank_ann')

    def test_a_narrow_time_by_fragments(self):
        self.narrow(True, 'rank_chunks_ann')


for inherited in [name for name in dir(VectorSearchPathTests) if name.startswith('test_')]:
    setattr(IndexedTests, inherited, None)  # only the fixture of that class is wanted here: its tests already run in their module
del VectorSearchPathTests, inherited


if __name__ == '__main__':
    unittest.main()
