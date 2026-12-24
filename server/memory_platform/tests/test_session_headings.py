"""The list of sessions says what each one was about: its title and its initiatives, besides its id (T-92, CA-08 point 1)."""
import json
import unittest

from memory_platform.portal_store import PortalStore
from memory_platform.session_headings import headed
from memory_platform.tests.test_store import create_core, event


class Answer:
    """A connection that gives these rows and keeps what it was asked."""
    def __init__(self, *rows):
        self.rows, self.asked = list(rows), []

    def execute(self, query, params):
        self.asked.append(params)
        return self

    def fetchall(self):
        return self.rows


class HeadedTests(unittest.TestCase):
    """Without a database: what the page adds to each session."""
    def test_each_session_receives_its_own_and_one_without_memories_says_so(self):
        found = Answer({'session_id': 'a', 'title': 'Close phase 9', 'summary': None, 'initiatives': ['oauth', 'portal']})
        rows = headed(found, 'p', [{'id': 'b', 'agent_id': 'codex'}, {'id': 'a', 'agent_id': 'claude'}])
        self.assertEqual(rows, [{'id': 'b', 'agent_id': 'codex', 'title': None, 'initiatives': []}, {'id': 'a', 'agent_id': 'claude', 'title': 'Close phase 9', 'initiatives': ['oauth', 'portal']}])
        self.assertEqual(found.asked[0]['sessions'], ['b', 'a'], 'one query for the page, not one per session')

    def test_the_initiative_of_the_summary_counts_when_no_tag_names_one(self):
        for summary, expected in ((json.dumps({'iniciativa': 'demo'}), ['demo']), (json.dumps({'iniciativa': '  '}), []), (json.dumps({'iniciativa': 7}), []), (json.dumps(['demo']), []), ('plain text', []), ('[' * 100_000, [])):
            with self.subTest(summary=summary[:30]):
                [row] = headed(Answer({'session_id': 'a', 'title': 'x', 'summary': summary, 'initiatives': None}), 'p', [{'id': 'a'}])
                self.assertEqual(row['initiatives'], expected)

    def test_an_empty_page_asks_nothing(self):
        found = Answer()
        self.assertEqual((headed(found, 'p', []), found.asked), ([], []))


class SessionHeadingsTests(unittest.TestCase):
    def test_the_page_names_the_sessions_from_their_live_memories(self):
        store, actor, project = create_core()

        def save(session, minute, title, category=None, tags=(), content='Synthetic', **more):
            payload = {'title': title, 'content': content, 'tags': list(tags), **({'category': category} if category else {})}
            store.ingest_event(actor, event(project, session_id=session, occurred_at=f'2026-11-04T10:{minute:02}:00Z', generate=False, payload=payload, **more))
        save('tagged', 1, 'Close phase 9', 'hito', ['iniciativa:oauth'])
        save('tagged', 2, 'Another step', 'hito', ['iniciativa:oauth', 'iniciativa:portal'])
        save('tagged', 3, 'Session 2026-11-04', 'agent-session', content=json.dumps({'iniciativa': 'ignored'}))  # the summary closes it, but a memory says more
        save('tagged', 4, 'PostToolUse: ok', 'agent-activity', ['iniciativa:noise'])
        save('summary', 1, 'Session 2026-11-04', 'agent-session', content=json.dumps({'iniciativa': 'demo'}))
        save('technical', 1, 'PostToolUse: ok', 'agent-activity')
        lists = {'by id': lambda: PortalStore(store).page(actor, project, 'sessions')['items'], 'recent': lambda: PortalStore(store).page(actor, project, 'sessions', order='recent')['items'],
                 'the route without filters': lambda: store.list_sessions(actor, project)}
        for name, items in lists.items():
            with self.subTest(name):
                found = {item['id']: (item['title'], item['initiatives']) for item in items()}
                self.assertEqual(found, {'tagged': ('Another step', ['oauth', 'portal']), 'summary': ('Session 2026-11-04', ['demo']), 'technical': (None, [])})

    def test_a_session_of_another_project_with_the_same_id_lends_nothing(self):
        store, actor, project = create_core()
        store.ingest_event(actor, event(project, session_id='same', payload={'title': 'Mine', 'content': 'Synthetic', 'tags': ['iniciativa:mine']}))
        other, other_actor, other_project = create_core()
        other.ingest_event(other_actor, event(other_project, session_id='same', payload={'title': 'Theirs', 'content': 'Synthetic', 'tags': ['iniciativa:theirs']}))
        [item] = PortalStore(store).page(actor, project, 'sessions', order='recent')['items']
        self.assertEqual((item['title'], item['initiatives']), ('Mine', ['mine']))


if __name__ == '__main__':
    unittest.main()
