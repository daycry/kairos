"""K-13: with `match_mode=any`, a query without words (signs, emoji) finds nothing lexical, instead of everything; the list without text stays as it was."""
import hashlib
import unittest
import uuid

from memory_platform.tests.test_store import create_core, event

WORDLESS = ('🎉', '?!', '🎉 … ¿?', '   ', '"" -')


class WordlessSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store, cls.actor, cls.pid = create_core()
        for title in ('Database locking', 'Party notes 🎉'):
            cls.store.ingest_event(cls.actor, event(cls.pid, generate=False, payload={'title': title, 'content': 'Use fencing before projection', 'source': {'uri': 'fixture://public'}}))
            content = 'Approved text of ' + title
            cls.store.publish_document(cls.actor, cls.pid, {'document_id': str(uuid.uuid4()), 'version': 1, 'title': title, 'content': content,
                                                            'source': {'uri': 'fixture://d', 'sha256': hashlib.sha256(content.encode()).hexdigest()},
                                                            'validation': {'status': 'validated', 'evidence': ['e'], 'validated_by': 't'}})
        cls.searches = (cls.store.search_items, cls.store.search_documents)

    def found(self, search, q, match_mode):
        return len(search(self.actor, [self.pid], q, match_mode=match_mode))

    def test_a_query_without_words_finds_nothing(self):
        for search in self.searches:
            for q in WORDLESS:
                with self.subTest(search=search.__name__, q=q):
                    self.assertEqual(self.found(search, q, 'any'), 0)

    def test_all_never_showed_everything(self):
        """`all` hands the text to PostgreSQL, which may keep an emoji as a word (it depends on the locale of the database): then it finds the memory that has it, and only that one."""
        for search in self.searches:
            for q in WORDLESS:
                with self.subTest(search=search.__name__, q=q):
                    self.assertLessEqual(self.found(search, q, 'all'), 1 if '🎉' in q else 0)

    def test_the_list_without_text_stays(self):
        for search in self.searches:
            for match_mode in ('all', 'any'):
                with self.subTest(search=search.__name__, match_mode=match_mode):
                    self.assertEqual(self.found(search, '', match_mode), 2)

    def test_the_words_next_to_a_sign_still_count(self):
        for search in self.searches:
            with self.subTest(search=search.__name__):
                self.assertEqual(self.found(search, '🎉 locking unknownword', 'any'), 1)


if __name__ == '__main__':
    unittest.main()
