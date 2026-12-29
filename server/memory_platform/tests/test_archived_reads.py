"""T-11 of memory-learning: no reading shows an archived memory unless it was asked for (design.md 4.4, S-I2). On isolated PostgreSQL."""
import ast
from collections import Counter
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from memory_platform import context_budget, store_common
from memory_platform.admin import mark_stale_unchunked
from memory_platform.errors import Conflict
from memory_platform.tests.test_erasure import MODEL
from memory_platform.tests.test_usage import UsageFixture

PACKAGE = Path(store_common.__file__).parent
SCHEMAS = {'erasure_schema.py', 'usage_schema.py', 'review_schema.py', 'trash_schema.py'}  # they create and complete the tables, they read nothing for anybody

# Every place of the server that names `memory.memory_items`: (times it names it, conditions on `archived_at` there, why the rest does without one). A new query fails here until somebody
# decides what it does with the archived. `unarchived(...)` counts as a condition: it is the one that `include_archived` removes.
PLACES = {
    # What people and agents read
    ('agent_store.py', 'AgentStore._select'): (1, 1, 'a corpus is built without the archived'),
    ('agent_store.py', 'AgentStore._verify_entries'): (2, 1, 'one that has an archived memory asks to be rebuilt; the other query only locks'),
    ('agent_store.py', 'AgentStore.query_corpus'): (1, 0, 'after `_verify_entries`, in its transaction'),
    ('agent_store.py', 'AgentStore.observations'): (1, 1, 'hidden in a search; shown and marked when its identifier is given'),
    ('agent_store.py', 'OBSERVATION_STATES'): (1, 0, 'by identifier: shown, and `observations` marks it'),
    ('corpus_answers.py', 'CorpusAnswers._reserve'): (2, 1, 'the other one runs after `_verify_entries`, in its transaction'),
    ('context_budget.py', 'NEWEST'): (1, 1, ''),
    ('context_budget.py', 'FOUND'): (1, 1, ''),
    ('extended_store.py', 'ExtendedStore.get_tool_uses'): (1, 1, ''),
    ('portal_store.py', 'PortalStore.page'): (4, 3, 'the list of jobs only takes the category and the session of the memory'),
    ('routes_overview.py', 'OLDER_FACTS_SQL'): (1, 1, ''),
    ('routes_overview.py', 'MEMORIES_SQL'): (1, 1, ''),
    ('routes_overview.py', 'SESSION_SQL'): (1, 1, ''),
    ('routes_overview.py', 'TOUCHED_SQL'): (1, 0, 'only the memories that SESSION_SQL gave'),
    ('routes_overview.py', 'CITED_SQL'): (1, 0, 'only the memories that SESSION_SQL gave'),
    ('routes_overview.py', 'CHAIN_SQL'): (5, 0, 'the versions of one memory, by identifier: what replaced it and what it replaced'),
    ('routes_overview.py', 'note_versions'): (2, 0, 'by identifier: shown and marked; `derived` counts what a withdrawal would take'),
    ('session_headings.py', 'HEADINGS'): (1, 1, ''),
    ('store_auth.py', 'AuthMixin.list_projects'): (2, 2, ''),
    ('store_documents.py', 'trigram_items'): (1, 1, ''),
    ('store_common.py', 'SUBJECTS'): (1, 0, 'by identifier, for the rows of jobs, history and activity-log: the title, marked as archived'),
    ('store_documents.py', 'ERASED_ITEM'): (1, 0, 'whether an identifier was erased'),
    ('store_documents.py', 'DocumentsMixin.search_items'): (1, 1, ''),
    ('store_documents.py', 'DocumentsMixin.get_item'): (1, 0, 'by identifier: shown, and `_item` marks it'),
    ('store_documents.py', 'DocumentsMixin.get_current_items'): (1, 1, ''),
    ('store_documents.py', 'DocumentsMixin.list_notes'): (1, 1, ''),
    ('store_documents.py', 'DocumentsMixin.stats'): (1, 1, ''),
    ('store_documents.py', 'DocumentsMixin.native_history'): (1, 1, ''),
    ('store_graph.py', '_related'): (1, 1, ''),
    ('store_graph.py', 'GraphMixin.timeline'): (2, 1, 'the anchor is given by identifier'),
    ('store_graph.py', 'GraphMixin.search_native_facts'): (2, 1, 'both share the condition'),
    ('store_graph.py', 'GraphMixin.get_native_fact'): (1, 0, 'by identifier: shown and marked'),
    ('store_vectors.py', 'CURRENT_RESOURCE'): (2, 1, 'the other one is the memory it was extracted from'),
    ('store_vectors.py', 'VectorsMixin._vector_candidates'): (2, 1, 'the other one is the memory it was extracted from'),
    ('restoring.py', 'erased_since'): (1, 0, 'whether a memory was extracted from another one, archived or not: what was erased is erased again'),
    ('review.py', 'page'): (1, 1, ''),
    # What writes, extracts and embeds
    ('store_ingest.py', 'IngestMixin._protect_validated'): (1, 0, 'a permission'),
    ('store_ingest.py', 'IngestMixin._materialize_extract'): (3, 0, 'it reads the whole row and refuses an archived source'),
    ('store_ingest.py', 'IngestMixin.ingest_event'): (6, 0, 'a new version stays archived and says so'),
    ('store_ingest.py', 'write_version'): (1, 0, 'the one insert of an ingestion and of a recovery: it does not touch `archived_at`'),
    ('trash.py', 'LIST'): (3, 0, 'what is withdrawn is listed archived or not; `archived_at` decides what is offered to extract'),
    ('trash.py', '_lock'): (5, 0, 'by identifier: a recovery keeps `archived_at`'),
    ('trash.py', '_restore'): (1, 0, 'by identifier: the link of an extracted memory'),
    ('trash.py', '_bring_back'): (1, 0, 'by identifier: what was extracted comes back archived if it was'),
    ('store_jobs.py', 'JobsMixin._job_payload'): (1, 0, 'the archived is embedded; `claim_job` refuses its extraction'),
    ('store_jobs.py', 'claim'): (1, 0, 'it reads `archived_at` and refuses an extraction'),
    ('store_jobs.py', 'JobsMixin._current_job'): (2, 0, 'the archived is embedded; `_materialize_extract` refuses its extraction'),
    ('store_jobs.py', 'JobsMixin.complete_job'): (1, 0, 'the text that was embedded'),
    ('usage.py', 'WRITE'): (1, 0, 'the use of a memory counts whether it is archived or not'),
    ('usage.py', 'FORGET'): (1, 0, 'erased memories'),
    ('usage.py', 'of_item'): (1, 0, 'by identifier'),
    ('review.py', 'MAINTAIN'): (5, 3, 'the archived is not proposed, but what it cites or came out of it still counts; one more only looks at what is withdrawn'),
    ('review.py', '_hold'): (1, 0, 'by identifier, to archive it or take it out'),
    ('review.py', 'decide'): (1, 0, 'it archives'),
    ('review.py', 'archive'): (1, 0, 'it archives'),
    # What an administrator runs over everything
    ('admin.py', 'content_manifest'): (1, 0, 'the whole database'),
    ('admin.py', 'BACKFILL_SOURCES'): (2, 0, 'the archived keeps its vectors, for the day it comes back'),
    ('admin.py', 'derive_single_fragment'): (1, 0, 'the same'),
    ('admin.py', 'JOBS_PREDICATE'): (1, 0, 'which jobs are orphans'),
    ('vectors_prune.py', 'LOCK_ITEMS'): (1, 0, 'by identifier, to lock it: `current_resource(include_archived=True)` decides, and the archived keeps its vectors'),
    ('vectors_prune.py', '_held'): (1, 0, 'by identifier: which memory it was extracted from'),
    ('erasure.py', '_memory_steps'): (2, 0, 'an erasure reaches everything'),
    ('erasure.py', '_closure'): (2, 0, 'an erasure reaches everything'),
    ('erasure.py', '_not_included'): (2, 0, 'an erasure reaches everything'),
    ('erasure.py', '_plan'): (2, 0, 'an erasure reaches everything'),
    ('erasure.py', '_lock'): (1, 0, 'an erasure reaches everything'),
    ('probe.py', 'purge_retired'): (2, 0, 'its own memories, already withdrawn'),
    ('store_access.py', 'retire_it_service'): (1, 0, 'the whole project of a test'),
}
NAMED = re.compile(r'\bmemory_items\b(?!\.)')
CONDITION = re.compile(r'\barchived_at IS (?:NOT )?NULL\b')


def places(root):
    """`{(module, function or constant): (times it names the table, conditions on `archived_at`)}`, read from the code and not from a list. Comments and docstrings do not count."""
    named, conditions = Counter(), Counter()

    def walk(node, module, name, inside):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.Expr) and isinstance(child.value, ast.Constant):
                continue
            scope, function = name, isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            if not inside and (function or isinstance(child, ast.ClassDef)):
                scope = f'{name}.{child.name}' if name else child.name
            elif not name and isinstance(child, ast.Assign):
                scope = ast.unparse(child.targets[0])
            if isinstance(child, ast.Constant) and isinstance(child.value, str):
                named[module, scope] += len(NAMED.findall(child.value))
                conditions[module, scope] += len(CONDITION.findall(child.value))
            elif isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id == 'unarchived':
                conditions[module, scope] += 1
            walk(child, module, scope, inside or function)
    for path in sorted(root.glob('*.py')):
        if path.name not in SCHEMAS:
            walk(ast.parse(path.read_text(encoding='utf-8')), path.name, '', False)
    return {place: (count, conditions[place]) for place, count in named.items() if count}


class PlacesTests(unittest.TestCase):
    def test_every_query_of_memories_says_what_it_does_with_the_archived(self):
        found = places(PACKAGE)
        self.assertEqual(sorted(found.keys() - PLACES.keys()), [], 'a new query of `memory_items`: decide what it does with the archived memories and add it to PLACES')
        self.assertEqual(sorted(PLACES.keys() - found.keys()), [], 'these no longer read the table')
        for place, (named, conditions, why) in PLACES.items():
            with self.subTest(place=place):
                self.assertEqual(found[place], (named, conditions))
                self.assertTrue(why or named == conditions, 'say why')

    def test_a_query_that_nobody_classified_is_seen(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'new.py').write_text('"""memory.memory_items"""\nSQL = f"""SELECT 1 FROM memory.memory_items i {unarchived(\'i.\')}"""\nclass A:\n    def read(self, c):\n'
                                              '        def inner():\n            return c.execute("SELECT 1 FROM memory.memory_items WHERE archived_at IS NULL")\n        c.execute("SELECT 1 FROM memory.memory_items")\n', encoding='utf-8')
            self.assertEqual(places(Path(folder)), {('new.py', 'SQL'): (1, 1), ('new.py', 'A.read'): (2, 1)})


WORD, KEPT, SOURCE = 'zq5archivo', 'visible8nota', 'otra6palabra'
SESSION = 'session-of-the-archived'


class ReadingTests(UsageFixture):
    """The same memories read by every route: before archiving one, archived, and back."""

    def setUp(self):
        super().setUp()
        self.item, self.kept = self.told(WORD), self.told(KEPT)
        self.embed(self.item), self.embed(self.kept)
        self.web = self.client()
        self.key_headers = self.key('p1', scopes=('read', 'write', 'validate'))[1]

    def told(self, word):
        payload = {'title': f'Title {word}', 'content': f'Content with {word} inside and common words', 'source': {'uri': f'fixture://{word}'}, 'tags': ['kairos:rule', f'iniciativa:{word}'],
                   'category': word, 'evidence': [f'fixture://{word}'], 'validation_status': 'validated',
                   'facts': [{'subject': f'subject {word}', 'predicate': 'is', 'object': 'inside', 'evidence_quote': f'Content with {word} inside'}]}
        return self.ingest(word, payload=payload, session_id=SESSION)[0]['item_id']

    def archive(self, item, on=True):
        self.sql('UPDATE memory.memory_items SET archived_at=CASE WHEN %s THEN clock_timestamp() END WHERE id=%s', on, item)

    def ask(self, method, path, **request):
        answer = self.web.request(method, path, headers=self.key_headers, **request)
        self.assertLess(answer.status_code, 300, answer.text)
        return answer.json()

    def readings(self, **asked):
        """`{name: answer}` of everything that lists, searches, counts or draws. With `include_archived`, only the two that admit it."""
        body, params = {'project_ids': ['p1'], 'q': 'common words', 'semantic': False, 'layers': ['episodic', 'documental', 'temporal'], **asked}, {'project_id': 'p1'}
        found = {'search': self.ask('POST', '/v1/search', json=body),
                 'search of facts': self.ask('POST', '/v1/search', json={**body, 'q': 'inside', 'layers': ['temporal']}),
                 'search by the title': self.ask('POST', '/v1/search', json={**body, 'q': WORD[:-1] + 'u'}),
                 'context': self.ask('POST', '/v1/context', json=body),
                 'context in a budget': self.ask('POST', '/v1/context', json={**body, 'max_tokens': 2000}),
                 'context without hits': self.ask('POST', '/v1/context', json={**body, 'q': 'nothing4here', 'max_tokens': 2000})}
        if asked:
            return found
        observations = '/v1/projects/p1/observations/'
        found |= {name: self.ask('GET', '/v1/' + name, params=params) for name in ('notes', 'observations', 'rules', 'sessions', 'projects')}
        return {**found,
                'graph': self.ask('POST', '/v1/graph', json=body),
                'graph without text': self.ask('POST', '/v1/graph', json={**body, 'q': ''}),
                'timeline': self.ask('POST', '/v1/timeline', json={'project_ids': ['p1']}),
                'recent notes': self.ask('GET', '/v1/notes', params={**params, 'order': 'recent'}),
                'validated notes': self.ask('GET', '/v1/notes', params={**params, 'validation_status': 'validated'}),
                'sessions of its category': self.ask('GET', '/v1/sessions', params={**params, 'category': WORD})['items'],
                'summary of the session': self.ask('GET', f'/v1/sessions/{SESSION}/summary', params=params),
                'search of observations': self.ask('GET', observations + 'search', params={'query': 'common'}),
                'context of observations': self.ask('GET', observations + 'context', params={'query': 'common'}),
                'history of the memories': self.store.native_history(self.admin, 'p1'),
                'current memories': self.store.get_current_items(self.admin, 'p1')}

    def counts(self):
        overview = self.ask('GET', '/v1/overview', params={'project_id': 'p1'})
        return {'stats': self.ask('GET', '/v1/stats', params={'project_id': 'p1'})['notes'], 'projects': self.ask('GET', '/v1/projects')['projects'][0]['counts']['notes'],
                'overview': json.dumps({key: value for key, value in overview.items() if key not in ('as_of', 'since', 'generated_at')}, sort_keys=True)}

    @staticmethod
    def showing(readings, word, item):
        """The readings that show a memory: its identifier, or its word, which is in its title, text, tags and category."""
        return {name for name, answer in readings.items() if item in (shown := json.dumps(answer, ensure_ascii=False)) or word in shown}

    def test_no_reading_shows_the_archived(self):
        before, counts = self.readings(), self.counts()
        self.assertEqual(self.showing(before, WORD, self.item), set(before), 'each reading showed it before')
        self.assertEqual((counts['stats'], counts['projects']), (2, 2))
        self.archive(self.item)
        after = self.readings()
        self.assertEqual(self.showing(after, WORD, self.item), set())
        self.assertEqual(self.showing(after, KEPT, self.kept), set(before) - {'search by the title', 'sessions of its category'}, 'the other one is still there')
        hidden = self.counts()
        self.assertEqual((hidden['stats'], hidden['projects']), (1, 1))
        self.assertNotEqual(hidden['overview'], counts['overview'])
        self.archive(self.item, False)
        self.assertEqual(self.counts(), counts)
        self.assertEqual(self.showing(self.readings(), WORD, self.item), set(before))

    def test_the_record_of_what_arrived_is_the_exception(self):
        """The events are not memories: what was withdrawn stays in them too. Only `erase-text` takes a text out."""
        self.archive(self.item)
        history, *others = (self.ask('GET', '/v1/' + name, params={'project_id': 'p1'})['items'] for name in ('history', 'activity-log', 'jobs'))
        self.assertIn(WORD, json.dumps(history))
        for rows in (history, *others):
            mine = [row for row in rows if (row.get('body') or row)['item_id'] == self.item]
            self.assertTrue(mine)
            for row in mine:
                self.assertEqual((row['subject']['state'], row['subject']['title']), ('archived', 'Title ' + WORD), 'the name of today, said as archived')
        for rows in others:  # identifiers and that title: nothing else of the text
            titles = [row.pop('subject')['title'] for row in rows]
            self.assertIn('Title ' + WORD, titles)
            self.assertNotIn(WORD, json.dumps(rows))

    def test_the_limit_of_a_page_is_read_from_the_index_alone(self):
        """It goes over up to 10,000 rows: with a column that the index does not have, it would visit the table for each one."""
        plans, execute = [], self.psycopg.Connection.execute
        def explained(c, query, *args, **kwargs):
            if isinstance(query, str) and ' OFFSET ' in query:
                for setting in ('enable_seqscan', 'enable_bitmapscan', 'enable_sort'):
                    execute(c, f'SET LOCAL {setting}=off')
                plans.append(json.dumps(execute(c, 'EXPLAIN ' + query, *args).fetchall()))
            return execute(c, query, *args, **kwargs)
        with patch.object(self.psycopg.Connection, 'execute', explained):
            self.ask('GET', '/v1/notes', params={'project_id': 'p1', 'order': 'recent', 'validation_status': 'validated'})
        self.assertEqual(len(plans), 1)
        self.assertIn('Index Only Scan', plans[0])

    def test_the_vectors_do_not_find_it_unless_asked(self):
        def found(**asked):
            return {hit['item_id'] for hit in self.store.search_vectors(self.admin, ['p1'], [1.0, 0.5], MODEL, **asked)}
        both = {self.item, self.kept}
        self.assertEqual(found(), both)
        self.archive(self.item)
        self.assertEqual((found(), found(include_archived=True)), ({self.kept}, both))
        self.sql('DELETE FROM memory.embedding_chunks')
        self.sql('UPDATE memory.embeddings SET chunked=false')
        self.assertEqual((found(), found(include_archived=True)), ({self.kept}, both), 'nor by the vector of the whole text')
        self.archive(self.kept)
        self.assertEqual([self.store.has_vectors(self.admin, ['p1'], MODEL, **asked) for asked in ({}, {'include_archived': True})], [False, True])

    def test_the_backfill_does_not_take_an_archived_one_for_an_old_version(self):
        """With a vector from before the fragments, flagged as if it had them, nothing would find it by meaning when it comes back."""
        self.sql('DELETE FROM memory.embedding_chunks')
        self.sql('UPDATE memory.embeddings SET chunked=false')
        self.archive(self.item)
        self.sql('UPDATE memory.memory_items SET superseded_by=%s WHERE id=%s', self.item, self.kept)
        self.assertEqual(mark_stale_unchunked(self.store, None, 100), 1, 'only the replaced one')
        self.archive(self.item, False)
        self.assertEqual([hit['item_id'] for hit in self.store.search_vectors(self.admin, ['p1'], [1.0, 0.5], MODEL)], [self.item])

    def test_the_tool_uses_do_not_show_it(self):
        self.sql("""UPDATE memory.events SET body=jsonb_set(body,'{capture}','{"hook_event":"PostToolUse"}') WHERE body->>'item_id'=%s""", self.item)
        for archived, uses in ((False, 1), (True, 0)):
            self.archive(self.item, archived)
            self.assertEqual(len(self.ask('GET', '/v1/tool-uses', params={'project_id': 'p1'})['items']), uses)

    def test_search_and_context_show_it_when_asked_and_the_search_says_that_it_is_archived(self):
        self.archive(self.item)
        asked = self.readings(include_archived=True)
        self.assertEqual(self.showing(asked, WORD, self.item), set(asked))
        hits = [hit for name in ('search', 'search of facts') for hit in asked[name]['items']]
        self.assertEqual({(hit['layer'], hit.get('archived')) for hit in hits if hit['item_id'] == self.item}, {('episodic', True), ('temporal', True)})
        self.assertEqual({hit.get('archived') for hit in hits if hit['item_id'] == self.kept}, {None})

    def test_the_list_of_the_archived(self):
        def listed(**params):
            return [(note['item_id'], note.get('archived')) for note in self.ask('GET', '/v1/notes', params={'project_id': 'p1', 'archived': 'only', **params})['items']]
        self.assertEqual(listed(), [])
        self.archive(self.item)
        for params in ({}, {'order': 'recent'}, {'q': 'common'}, {'validation_status': 'validated'}):
            with self.subTest(params=params):
                self.assertEqual(listed(**params), [(self.item, True)])
        self.assertEqual(self.web.get('/v1/notes', params={'project_id': 'p1', 'archived': 'yes'}, headers=self.key_headers).status_code, 422)
        self.sql('UPDATE memory.memory_items SET deleted=true WHERE id=%s', self.item)
        self.assertEqual(listed(), [])

    def test_a_cursor_of_the_archived_does_not_serve_the_others(self):
        self.archive(self.item), self.archive(self.kept)
        page = self.ask('GET', '/v1/notes', params={'project_id': 'p1', 'archived': 'only', 'order': 'recent', 'limit': 1})
        self.assertTrue(page['has_more'])
        self.assertEqual(self.web.get('/v1/notes', params={'project_id': 'p1', 'order': 'recent', 'cursor': page['next_cursor']}, headers=self.key_headers).status_code, 422)

    def test_by_identifier_it_is_shown_and_marked_and_its_state_is_still_live(self):
        """The state stays `live`: kairos-mem 1.9.0 checks the list of states, and one it does not know would stop its synchronisation."""
        def read(**more):
            return self.ask('POST', '/v1/projects/p1/observations/get', json={'ids': [self.item, self.kept], **more})
        self.archive(self.item)
        marks = {self.item: True, self.kept: None}
        stated = read(include_state=True)
        for answer in (read(), stated):
            self.assertEqual({item['id']: item.get('archived') for item in answer['items']}, marks)
        self.assertEqual([(state['id'], state['state'], state.get('archived')) for state in stated['states']], [(self.item, 'live', True), (self.kept, 'live', None)])
        self.assertNotIn('archived', stated['states'][1])
        only = read(include_state=True, include_content=False)
        self.assertEqual((only['items'], only['states'][0]['archived']), ([], True))
        detail = self.ask('POST', '/v1/details', json={'refs': [f'episodic:p1:{self.item}:1', f'episodic:p1:{self.kept}:1']})['items']
        self.assertEqual([item.get('archived') for item in detail], [True, None])
        self.assertEqual([self.ask('GET', f'/v1/notes/{item}/versions', params={'project_id': 'p1'})['archived'] for item in marks], [True, False])
        self.sql('UPDATE memory.memory_items SET deleted=true WHERE id=%s', self.item)
        self.assertNotIn('archived', read(include_state=True)['states'][0], 'a withdrawn memory says nothing else')

    def test_a_reference_to_a_fact_survives_the_archiving(self):
        body = {'project_ids': ['p1'], 'q': 'inside', 'semantic': False, 'layers': ['temporal']}
        ref = next(hit['ref'] for hit in self.ask('POST', '/v1/search', json=body)['items'] if hit['item_id'] == self.item)
        before = self.ask('POST', '/v1/details', json={'refs': [ref]})['items'][0]
        self.assertNotIn('archived', before)
        self.archive(self.item)
        again = next(hit['ref'] for hit in self.ask('POST', '/v1/search', json={**body, 'include_archived': True})['items'] if hit['item_id'] == self.item)
        self.assertEqual(again, ref)
        for given in (ref, f'native:p1:{self.item}:1:1'):
            after = self.ask('POST', '/v1/details', json={'refs': [given]})['items'][0]
            self.assertEqual((after['archived'], after['content']), (True, before['content']))

    def test_a_corpus_that_has_it_asks_to_be_rebuilt(self):
        self.agent.build_corpus(self.admin, 'p1', 'all')
        self.agent.prime_corpus(self.admin, 'p1', 'all')
        self.archive(self.item)
        for call in (lambda: self.agent.prime_corpus(self.admin, 'p1', 'all'), lambda: self.agent.query_corpus(self.admin, 'p1', 'all', 'common')):
            with self.assertRaisesRegex(Conflict, 'rebuild'):
                call()
        self.assertEqual(self.agent.rebuild_corpus(self.admin, 'p1', 'all')['count'], 1)
        self.agent.prime_corpus(self.admin, 'p1', 'all')
        self.assertEqual([item['id'] for item in self.agent.query_corpus(self.admin, 'p1', 'all', 'common')['items']], [self.kept])
        self.agent.build_corpus(self.admin, 'p1', 'new')
        self.assertFalse(self.sql('SELECT 1 FROM memory.agent_corpus_entries WHERE item_id=%s', self.item))

    def test_a_new_version_stays_archived_and_the_receipt_says_so(self):
        def receipt(version, **more):
            return self.ingest(WORD, self.item, version, **more)[1]
        self.assertNotIn('archived', receipt(2))
        self.archive(self.item)
        self.assertIs(receipt(3)['archived'], True)
        row = self.sql('SELECT version,archived_at IS NOT NULL AS archived FROM memory.memory_items WHERE id=%s', self.item)[0]
        self.assertEqual(row, {'version': 3, 'archived': True})
        self.assertNotIn('archived', receipt(4, event_type='delete'))

    def extractions(self, item):
        return {row['version']: (row['state'], row['error_code']) for row in self.sql("SELECT version,state,error_code FROM memory.jobs WHERE item_id=%s AND destination='extract'", item)}

    def test_nothing_is_extracted_from_the_archived_and_what_was_extracted_stays(self):
        source = self.ingest(SOURCE, generate=True)[0]['item_id']
        child = self.extract(source, SOURCE)
        self.archive(source)
        self.assertEqual([hit['item_id'] for hit in self.store.search_items(self.admin, ['p1'], SOURCE)], [child])
        self.ingest(SOURCE, source, 2, generate=True)
        self.assertEqual(set(self.extractions(source)), {1}, 'the new version asks for no extraction')

    def test_an_extraction_that_waits_or_runs_when_its_memory_is_archived_makes_nothing(self):
        waiting, running = (self.ingest(SOURCE, generate=True)[0]['item_id'] for _ in range(2))
        job = self.running(running, 'extract')
        self.archive(waiting), self.archive(running)
        self.assertFalse(self.store.complete_job(job['id'], 5, self.extraction(SOURCE)))
        claimed = set()
        while found := self.store.claim_job('w1'):
            claimed.add((found['item_id'], found['destination']))
        self.assertEqual(claimed, {(waiting, 'embed'), (running, 'embed')}, 'its vectors are made all the same')
        self.assertEqual([self.extractions(item)[1] for item in (waiting, running)], [('failed', 'superseded')] * 2)
        self.assertEqual(self.sql('SELECT 1 FROM memory.memory_items WHERE parent_item_id=ANY(%s)', [waiting, running]), [])

    def test_the_context_still_reads_its_groups_from_their_indexes(self):
        """`memory_items_validated` (version 22) does not know the archived: the condition is a filter over the same rows, in the same order."""
        self.sql("""INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector,archived_at)
            SELECT 'p1',gen_random_uuid()::text,1,'h','note',jsonb_build_object('title','t'||n,'content','c','validation_status',CASE WHEN n%50=0 THEN 'validated' ELSE 'observed' END),'s','a',
                now()-n*interval '1 minute',''::tsvector,CASE WHEN n%3=0 THEN now() END FROM generate_series(1,6000) n""")
        self.sql('ANALYZE memory.memory_items')
        wanted = {'projects': ['p1'], 'categories': None, 'tags': None, 'excluded': [], 'limit': context_budget.PER_PROJECT, 'archived': False}
        for sql, window, index in ((context_budget.VALIDATED_SQL, None, 'memory_items_validated'), (context_budget.RECENT_SQL, 2000, 'memory_items_occurred')):
            with self.subTest(index=index), self.store.transaction() as c:
                plan = json.dumps(c.execute('EXPLAIN (ANALYZE, FORMAT JSON) ' + sql, {**wanted, 'window': window}).fetchall())
                self.assertIn(index, plan)
                self.assertNotIn('Seq Scan', plan)
                read = [int(rows) for rows in re.findall(r'"Rows Removed by Filter": (\d+)', plan)]
                self.assertLess(sum(read), 100, 'it stops at the ones it needs')


if __name__ == '__main__':
    unittest.main()
