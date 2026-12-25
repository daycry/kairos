"""The Map draws relations from the data it already has (identity-oauth T-86, DC-12, CA-69 and CA-70): one test per kind of edge, the two passes and their bounds."""
from contextlib import contextmanager
import json
import tracemalloc
import unittest
from unittest.mock import patch
import uuid

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import store_graph
from memory_platform.auth import Auth
from memory_platform.errors import Forbidden, NotFound
from memory_platform.tests.test_overview import document
from memory_platform.tests.test_store import create_core, event

KINDS = ('fact', 'supersedes', 'evidence', 'mentions', 'session', 'initiative', 'artifact')
FACT = {'subject': 'T-30', 'predicate': 'toca', 'object': 'lib/cli.mjs', 'evidence_quote': 'T-30 toca lib/cli.mjs'}


@contextmanager
def statements():
    """The queries sent while it is open, also the ones read row by row."""
    import psycopg
    sent = []

    def counted(run):
        return lambda cursor, query, *args, **kw: sent.append(query) or run(cursor, query, *args, **kw)
    with patch.object(psycopg.Cursor, 'execute', counted(psycopg.Cursor.execute)), patch.object(psycopg.Cursor, 'stream', counted(psycopg.Cursor.stream)):
        yield sent


class GraphFixture(unittest.TestCase):
    def setUp(self):
        self.store, self.actor, self.project = create_core()

    def ingest(self, title='Memory', *, project=None, session='session-1', event_type='note', at='2026-11-04T10:00:00Z', **payload):
        """A memory; its title and content hold the quote of its facts, so they are grounded."""
        value = event(project or self.project, generate=False, session_id=session, event_type=event_type, occurred_at=at,
                      payload={'title': title, 'content': ' '.join([title, *(fact['evidence_quote'] for fact in payload.get('facts', []))]), **payload})
        self.store.ingest_event(self.actor, value)
        return f"episodic:{value['project_id']}:{value['item_id']}:1"

    def seed(self, count, *, session=lambda index: 's%d' % index, payload=lambda index: {}):
        """Many memories in one statement, newest first by index."""
        rows = [{'id': str(uuid.uuid4()), 'index': index, 'session': session(index), 'payload': {'title': f'Memory {index}', 'content': 'x', **payload(index)}} for index in range(count)]
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,search_vector) "
                      "SELECT %s,r->>'id',1,'h','note',r->'payload',r->>'session','agent',timestamptz '2026-11-04 10:00+00'-(r->>'index')::int*interval '1 minute',''::tsvector FROM jsonb_array_elements(%s::jsonb) r",
                      (self.project, json.dumps(rows)))

    def graph(self, actor=None, **request):
        return self.store.graph_data(actor or self.actor, {'project_ids': [self.project], 'q': '', 'limit': 100, **request})

    def edges(self, graph, kind):
        """`(name of the source, name of the target, type of the target)` of the edges of a kind; both ends must be nodes of the answer."""
        nodes = {node['id']: node for node in graph['nodes']}
        return [(nodes[link['source']]['name'], nodes[link['target']]['name'], nodes[link['target']]['type']) for link in graph['links'] if link['kind'] == kind]

    def isolated(self, graph):
        linked = {end for link in graph['links'] for end in (link['source'], link['target'])}
        return [node['name'] for node in graph['nodes'] if node['type'] == 'memory' and node['id'] not in linked]


class EdgeKindTests(GraphFixture):
    def test_a_fact_joins_its_two_entities_and_says_its_kind(self):
        self.ingest(facts=[FACT])
        graph = self.graph()
        self.assertEqual(self.edges(graph, 'fact'), [('T-30', 'lib/cli.mjs', 'entity')])
        link = next(link for link in graph['links'] if link['kind'] == 'fact')
        self.assertEqual((link['label'], link['evidence_quote'], len(link['evidence_refs'])), ('toca', FACT['evidence_quote'], 1))

    def test_a_memory_mentions_the_entities_of_its_facts(self):
        self.ingest('Mentions', facts=[FACT])
        self.assertEqual(self.edges(self.graph(), 'mentions'), [('Mentions', 'T-30', 'entity'), ('Mentions', 'lib/cli.mjs', 'entity')])

    def test_a_memory_leans_on_the_documents_its_evidence_cites(self):
        cited, untouched = document(title='Cited'), document(title='Untouched')
        for value in (cited, untouched):
            self.store.publish_document(self.actor, self.project, value)
        self.ingest('Leans', evidence=[f"See documental:{self.project}:{cited['document_id'].upper()}:1.", f'documental:{self.project}:{uuid.uuid4()}:1', 'fixture://plain'])
        self.assertEqual(self.edges(self.graph(), 'evidence'), [('Leans', 'Cited', 'document')])

    def test_a_memory_replaces_the_previous_one(self):
        old = self.ingest('Old')
        self.ingest('New', event_type='correction', supersedes=old.split(':')[2])
        graph = self.graph()
        self.assertEqual(self.edges(graph, 'supersedes'), [('New', 'Old', 'memory')])
        node = next(node for node in graph['nodes'] if node['name'] == 'Old')
        self.assertEqual((node['ref'], node['superseded']), (old, True))

    def test_a_memory_hangs_from_its_session(self):
        self.ingest('One', session='folder/session')
        self.ingest('Two', session='folder/session')
        graph = self.graph()
        self.assertEqual(sorted(self.edges(graph, 'session')), [('One', 'folder/session', 'session'), ('Two', 'folder/session', 'session')])
        self.assertEqual([node['agent_id'] for node in graph['nodes'] if node['type'] == 'session'], ['fixture'])

    def test_a_memory_hangs_from_the_initiative_and_the_artifact_of_its_tags(self):
        self.ingest('Tagged', tags=['iniciativa:identity-oauth', 'artefacto:plan.md', 'iniciativa: ', 'runtime:claude', 'iniciativa'])
        graph = self.graph()
        self.assertEqual(self.edges(graph, 'initiative'), [('Tagged', 'identity-oauth', 'initiative')])
        self.assertEqual(self.edges(graph, 'artifact'), [('Tagged', 'plan.md', 'artifact')])

    def test_every_edge_has_its_project_a_label_and_its_evidence_and_the_figures_are_the_ones_of_the_answer(self):
        old = self.ingest('Old')
        ref = self.ingest('New', event_type='correction', supersedes=old.split(':')[2], facts=[FACT], tags=['iniciativa:x', 'artefacto:y'])
        graph = self.graph()
        self.assertEqual({link['kind'] for link in graph['links']}, set(KINDS)-{'evidence'})
        for link in graph['links']:
            self.assertEqual(link['project_id'], self.project)
            self.assertTrue(link['label'])
            if link['kind'] != 'fact':
                self.assertEqual((link['source'], link['evidence_refs']), (ref, [ref]))
        self.assertEqual(sorted(graph['stats']['links_by_kind']), sorted(KINDS))
        self.assertEqual(sum(graph['stats']['links_by_kind'].values()), graph['stats']['links'])
        self.assertEqual((graph['stats']['links'], graph['stats']['nodes']), (len(graph['links']), len(graph['nodes'])))
        self.assertEqual((graph['stats']['truncated'], graph['partial']), ({'links': False, 'anchors': False}, False))

    def test_only_the_predicates_of_the_closed_list_are_structural_and_the_list_is_the_agreed_one(self):
        predicates = [*store_graph.STRUCTURAL_PREDICATES, 'Toca', 'toca a', 'depende de']
        self.ingest(facts=[{'subject': 'T-30', 'predicate': predicate, 'object': 'Thing '+predicate, 'evidence_quote': 'T-30'} for predicate in predicates])
        marked = {link['label']: link.get('structural') for link in self.graph()['links'] if link['kind'] == 'fact'}
        self.assertEqual(marked, {predicate: True if predicate in store_graph.STRUCTURAL_PREDICATES else None for predicate in predicates})
        # version 1, as `docs/integration.md` («Predicados estructurales, versión 1») agrees with the clients: a version only adds
        self.assertEqual((store_graph.STRUCTURAL_PREDICATES_VERSION, set(store_graph.STRUCTURAL_PREDICATES)), (1, {'tiene_tarea', 'toca', 'pertenece_a', 'tiene_artefacto', 'se_apoya_en', 'afecta_a'}))


class BoundsAndPassesTests(GraphFixture):
    def test_no_memory_with_a_relation_is_isolated_with_a_hundred_of_them_and_as_many_sessions(self):
        self.seed(120)
        graph = self.graph()
        self.assertEqual(self.isolated(graph), [])
        self.assertEqual(sum(node['type'] == 'memory' for node in graph['nodes']), 100)
        self.assertEqual(graph['stats']['links_by_kind']['session'], 100)

    def test_the_first_edge_of_each_memory_goes_before_the_second_of_any_other(self):
        """100 memories, each with a session of its own and three initiatives of its own: filling by kind alone would spend the anchors on the first memories."""
        self.seed(100, session=lambda index: 's%d' % index if index % 2 else '', payload=lambda index: {'tags': ['iniciativa:%d-%d' % (index, n) for n in range(3)]})
        graph = self.graph()
        self.assertEqual(self.isolated(graph), [])
        self.assertEqual(len(graph['nodes']), 100+store_graph.MAX_ANCHOR_NODES)
        self.assertEqual(graph['stats']['truncated'], {'links': False, 'anchors': True})

    def test_what_several_memories_share_goes_before_the_session_of_only_one(self):
        """A full map where every memory has a session of its own: the initiative ten of them share and the document five cite are the relations worth a place."""
        source = document(title='Cited by five')
        self.store.publish_document(self.actor, self.project, source)
        self.seed(100, payload=lambda index: {'tags': ['iniciativa:shared'] if index % 10 == 0 else [], 'evidence': [f"documental:{self.project}:{source['document_id']}:1"] if index % 20 == 1 else []})
        graph = self.graph()
        self.assertEqual(self.isolated(graph), [])
        self.assertEqual((graph['stats']['links_by_kind']['initiative'], graph['stats']['links_by_kind']['evidence']), (10, 5))

    def test_a_memory_whose_only_relation_is_a_mention_is_joined_while_there_is_room(self):
        self.seed(100, session=lambda index: '', payload=lambda index: {'facts': [{'subject': f's{index}', 'predicate': 'toca', 'object': f'o{index}', 'evidence_quote': 'x'}]})
        graph = self.graph()
        self.assertEqual(self.isolated(graph), [])
        self.assertTrue(graph['stats']['truncated']['anchors'], 'the other entity of each one did not fit')
        self.assertTrue(graph['stats']['truncated']['links'], 'nor did its fact')

    def test_a_map_without_every_fact_never_says_it_is_whole(self):
        facts = [{'subject': 'hub', 'predicate': f'r{n}', 'object': 'thing', 'evidence_quote': 'x'} for n in range(20)]
        self.seed(5, payload=lambda index: {'facts': facts})
        graph = self.graph()
        self.assertEqual((graph['stats']['links_by_kind']['fact'], graph['stats']['truncated']['links']), (store_graph.MAX_FACT_LINKS, False), 'exactly the bound is not «more»')
        self.seed(1, payload=lambda index: {'facts': facts[:1]})
        graph = self.graph()
        self.assertEqual((graph['stats']['links_by_kind']['fact'], graph['stats']['truncated']['links']), (store_graph.MAX_FACT_LINKS, True))

    def test_a_search_of_facts_examines_a_bounded_text_and_says_so(self):
        """No index covers the text of the facts: the validated memories first, then the newest, as many as fit; nothing is computed for the rest."""
        self.seed(6, payload=lambda index: {'validation_status': 'validated' if index == 5 else 'observed', 'facts': [{'subject': f's{index}', 'predicate': 'toca', 'object': 'zzzhub', 'evidence_quote': 'x'}]})
        with self.store.transaction() as c:
            size = c.execute("SELECT max(length((payload->'facts')::text)) AS size FROM memory.memory_items WHERE project_id=%s", (self.project,)).fetchone()['size']

        def found(q='zzzhub'):
            facts = self.store.search_native_facts(self.actor, [self.project], q)
            return [fact['subject'] for fact in facts], facts.scan_limited
        self.assertEqual(found(), (['s5', 's0', 's1', 's2', 's3', 's4'], False))
        with patch.object(store_graph, 'FACTS_SEARCH_CHARS', size*3):
            self.assertEqual(found(), (['s5', 's0', 's1'], True))
            self.assertEqual(found('s4'), ([], True))
            self.assertEqual(found(''), (['s5', 's0', 's1', 's2', 's3', 's4'], False), 'without a text nothing is computed, so nothing is bounded')
            self.assertTrue(self.graph(q='zzzhub', layers=['temporal'])['stats']['truncated']['links'])
        with patch.object(store_graph, 'FACTS_SEARCH_MEMORIES', 2):
            self.assertEqual(found(), (['s0', 's1'], True))
        with patch.object(store_graph, 'FACTS_SEARCH_MEMORIES', 6):
            self.assertEqual(found()[1], False)

    def test_a_search_of_facts_reads_again_only_the_memories_that_have_some(self):
        self.seed(6, payload=lambda index: {'facts': [{'subject': f's{index}', 'predicate': 'toca', 'object': 'zzzhub', 'evidence_quote': 'x'}]} if index == 4 else {'facts': []} if index % 2 else {})
        import psycopg
        run, examined = psycopg.Cursor.execute, []

        def execute(cursor, query, params=None, **kw):
            if 'unnest' in str(query):
                examined.append(params[5:7])
            return run(cursor, query, params, **kw)
        with patch.object(psycopg.Cursor, 'execute', execute):
            facts = self.store.search_native_facts(self.actor, [self.project], 'zzzhub')
            self.assertEqual(([fact['subject'] for fact in facts], facts.scan_limited), (['s4'], False))
            self.assertEqual(examined, [([self.project], [facts[0]['item_id']])])
            with patch.object(store_graph, 'FACTS_SEARCH_MEMORIES', 4):
                facts = self.store.search_native_facts(self.actor, [self.project], 'zzzhub')
            self.assertEqual((list(facts), facts.scan_limited, len(examined)), ([], True, 1), 'without facts there is nothing to read again')

    def test_a_fact_whose_entities_did_not_fit_is_said(self):
        self.seed(1, payload=lambda index: {'facts': [{'subject': 'a', 'predicate': 'toca', 'object': 'b', 'evidence_quote': 'x'}]})
        graph = self.graph(limit=1)
        self.assertEqual((graph['stats']['links_by_kind']['fact'], graph['stats']['truncated']['links']), (0, True))

    def test_more_replaced_memories_than_the_links_are_said(self):
        ref = self.ingest('New')
        self.seed(3)
        with self.store.transaction() as c:
            c.execute("UPDATE memory.memory_items SET superseded_by=%s WHERE project_id=%s AND id<>%s", (ref.split(':')[2], self.project, ref.split(':')[2]))
        with patch.object(store_graph, 'MAX_LINKS', 3):
            self.assertFalse(store_graph._related(self.store, self.actor, [self.project], self.store.search_items(self.actor, [self.project], '', 10), {}, False)[1])
        with patch.object(store_graph, 'MAX_LINKS', 2):
            self.assertTrue(self.graph()['stats']['truncated']['links'])
            self.assertTrue(store_graph._related(self.store, self.actor, [self.project], self.store.search_items(self.actor, [self.project], '', 10), {}, False)[1])

    def test_replaced_memories_that_were_not_read_are_said_though_every_link_of_the_map_fits(self):
        """The ones read are dropped by the bound of the anchors, so no link is ever refused: only the read itself knows that there were more."""
        ref = self.ingest('New')
        self.seed(4, session=lambda index: '')
        with self.store.transaction() as c:
            c.execute("UPDATE memory.memory_items SET superseded_by=%s WHERE project_id=%s AND id<>%s", (ref.split(':')[2], self.project, ref.split(':')[2]))
        with patch.multiple(store_graph, MAX_LINKS=3, MAX_ANCHOR_NODES=1):
            stats = self.graph()['stats']
        self.assertLess(stats['links'], 3)
        self.assertEqual(stats['truncated'], {'links': True, 'anchors': True})

    def test_a_withdrawn_memory_or_document_is_not_in_the_map_though_someone_points_to_it(self):
        gone = document(title='Gone')
        self.store.publish_document(self.actor, self.project, gone)
        self.store.delete_document(self.actor, self.project, gone['document_id'], 2)
        old = self.ingest('Old')
        self.ingest('New', event_type='correction', supersedes=old.split(':')[2], evidence=[f"documental:{self.project}:{gone['document_id']}:1"])
        with self.store.transaction() as c:
            c.execute('UPDATE memory.memory_items SET deleted=true WHERE project_id=%s AND id=%s', (self.project, old.split(':')[2]))
        graph = self.graph()
        self.assertEqual(({node['name'] for node in graph['nodes']}, {link['kind'] for link in graph['links']}), ({'New', 'session-1'}, {'session'}))

    def test_the_links_stop_at_their_bound_and_the_facts_keep_their_place(self):
        facts = [{'subject': 'hub', 'predicate': 'toca', 'object': 'thing %d' % n, 'evidence_quote': 'x'} for n in range(4)]
        self.seed(60, session=lambda index: 'shared', payload=lambda index: {'facts': facts, 'tags': ['iniciativa:%d' % n for n in range(8)]})
        graph = self.graph()
        self.assertEqual(len(graph['links']), store_graph.MAX_LINKS)
        self.assertEqual(graph['stats']['links_by_kind']['fact'], store_graph.MAX_FACT_LINKS)
        self.assertEqual(graph['stats']['truncated'], {'links': True, 'anchors': False})
        self.assertEqual(self.isolated(graph), [])

    def test_the_limit_keeps_its_meaning_for_memories_documents_and_entities(self):
        self.store.publish_document(self.actor, self.project, document())
        self.seed(8, payload=lambda index: {'facts': [{'subject': 'only %d' % index, 'predicate': 'toca', 'object': 'also %d' % index, 'evidence_quote': 'x'}]})
        graph = self.graph(limit=5)
        self.assertEqual([node['name'] for node in graph['nodes'] if node['type'] in ('memory', 'document', 'entity')], ['Memory %d' % index for index in range(5)])
        self.assertEqual(self.isolated(graph), [])

    def test_what_joins_two_memories_enters_as_an_anchor_when_the_limit_is_full(self):
        """With as many memories as the limit there was no place for any entity, and so no relation: what joins two memories now enters, what hangs from one does not."""
        source = document(title='Shared source')
        self.store.publish_document(self.actor, self.project, source)
        self.seed(10, payload=lambda index: {'facts': [{'subject': 'hub', 'predicate': 'toca', 'object': 'single %d' % index, 'evidence_quote': 'x'}],
                                             'evidence': [f"documental:{self.project}:{source['document_id']}:1"] if index < 2 else []})
        graph = self.graph(limit=10)
        self.assertEqual({node['name'] for node in graph['nodes'] if node['type'] in ('entity', 'document')}, {'hub', 'Shared source'})
        self.assertEqual((len(self.edges(graph, 'mentions')), len(self.edges(graph, 'evidence'))), (10, 2))
        self.assertTrue(graph['stats']['truncated']['anchors'], 'the entities that were left out are said')

    def test_the_layers_and_the_projection_of_the_project_decide_what_is_drawn(self):
        cited = document()
        self.store.publish_document(self.actor, self.project, cited)
        self.ingest(facts=[FACT], evidence=[f"documental:{self.project}:{cited['document_id']}:1"])
        self.assertEqual({link['kind'] for link in self.graph(layers=['temporal'])['links']}, {'fact'})
        self.assertEqual({link['kind'] for link in self.graph(layers=['episodic'])['links']}, {'session'})
        self.assertEqual({link['kind'] for link in self.graph(layers=['episodic', 'documental'])['links']}, {'session', 'evidence'})
        self.store.set_policy(self.actor, self.project, {'capture_mode': 'summary', 'temporal_projection': False})
        graph = self.graph()
        self.assertEqual({link['kind'] for link in graph['links']}, {'session', 'evidence'}, 'without projection the facts are stored and not drawn (CA-71)')
        self.assertFalse([node for node in graph['nodes'] if node['type'] == 'entity'])

    def test_an_empty_project_and_a_search_without_memories_have_no_edges(self):
        self.assertEqual((self.graph()['nodes'], self.graph()['links']), ([], []))
        self.ingest()
        self.assertEqual(self.graph(q='zzzunrelated')['links'], [])


class GraphPermissionTests(GraphFixture):
    def test_nothing_of_a_project_the_credential_does_not_read_is_in_the_map(self):
        other = self.project+'-b'
        self.store.create_project(self.actor, {'id': other, 'title': 'Other'})
        self.store.set_policy(self.actor, other, {'capture_mode': 'summary', 'temporal_projection': True})
        foreign = document(title='Foreign document')
        self.store.publish_document(self.actor, other, foreign)
        mine = self.ingest('Mine', evidence=[f"documental:{other}:{foreign['document_id']}:1"], tags=['iniciativa:x'], facts=[FACT])
        self.ingest('Foreign', project=other, tags=['iniciativa:x'], facts=[FACT])
        with self.store.transaction() as c:  # a memory of the other project replaced by the id of this one: the pair (project, id) is what counts
            c.execute("INSERT INTO memory.memory_items(project_id,id,version,canonical_hash,event_type,payload,session_id,agent_id,occurred_at,superseded_by,search_vector) "
                      "VALUES(%s,'old',1,'h','note','{\"title\":\"Foreign old\"}','session-1','a',now(),%s,''::tsvector)", (other, mine.split(':')[2]))
        token = self.store.create_key(self.actor, {'name': 'one', 'project_ids': [self.project], 'scopes': ['read']})['token']
        reader = Auth(self.store).authenticate_bearer(token)
        for actor, projects in ((reader, [self.project]), (self.actor, [self.project])):
            graph = self.graph(actor, project_ids=projects)
            self.assertEqual({node['project_id'] for node in graph['nodes']}, {self.project})
            self.assertNotIn('Foreign', json.dumps(graph))
            self.assertEqual({link['kind'] for link in graph['links']}, {'fact', 'mentions', 'session', 'initiative'})
        with self.assertRaises(NotFound):
            self.graph(reader, project_ids=[self.project, other])
        writer = Auth(self.store).authenticate_bearer(self.store.create_key(self.actor, {'name': 'two', 'project_ids': [self.project], 'scopes': ['write']})['token'])
        with self.assertRaises(Forbidden):
            self.graph(writer)
        both = self.graph(project_ids=[self.project, other])
        nodes = {node['id']: node for node in both['nodes']}
        self.assertEqual(len(both['links']), 10)
        for link in both['links']:
            self.assertEqual({nodes[link['source']]['project_id'], nodes[link['target']]['project_id']}, {link['project_id']}, 'a session, an initiative or an entity of the same name never joins two projects')

    def test_the_added_reads_do_not_ask_per_project_and_check_each_of_them(self):
        projects = [self.project, *(f'{self.project}-{n}' for n in range(5))]
        for project in projects[1:]:
            self.store.create_project(self.actor, {'id': project, 'title': 'P'})

        def issue(scope, ids):
            return Auth(self.store).authenticate_bearer(self.store.create_key(self.actor, {'name': scope, 'project_ids': ids, 'scopes': [scope]})['token'])
        original = self.store.transaction
        for name, actor in (('administrator', self.actor), ('key', issue('read', projects))):
            counted = []
            for ids in (projects[:1], projects):
                executed = []

                @contextmanager
                def spied():
                    with original() as c, patch.object(c, 'execute', lambda *args, run=c.execute, **kw: executed.append(args) or run(*args, **kw)):
                        yield c
                with patch.object(self.store, 'transaction', spied):
                    store_graph._related(self.store, actor, ids, [], {}, False)
                counted.append(len(executed))
            with self.subTest(actor=name):
                self.assertEqual(counted[0], counted[1])
        for actor, ids, refusal in ((self.actor, [self.project, 'nowhere'], NotFound), (issue('read', projects[:1]), projects, NotFound), (issue('write', projects), projects, Forbidden)):
            with self.subTest(refusal=refusal.__name__, projects=len(ids)), self.assertRaises(refusal):
                store_graph._related(self.store, actor, ids, [], {}, False)

    def test_the_whole_map_does_not_ask_per_project(self):
        """The reads of a map with 20 projects are the ones of a map with two, for whoever asks and with or without a search; a project that may not be read refuses it all."""
        projects = [self.project, *(f'{self.project}-{n:02d}' for n in range(19))]
        for project in projects[1:]:
            self.store.create_project(self.actor, {'id': project, 'title': 'P'})
            self.store.set_policy(self.actor, project, {'capture_mode': 'summary', 'temporal_projection': True})
        for project in projects:
            self.store.publish_document(self.actor, project, document(title='Doc of ' + project))
            self.ingest('Memory of ' + project, project=project, facts=[FACT])

        def key(scope, ids):
            return Auth(self.store).authenticate_bearer(self.store.create_key(self.actor, {'name': scope, 'project_ids': ids, 'scopes': [scope]})['token'])
        person = {**self.store.create_user(self.actor, {'username': self.project + '-reader', 'project_ids': projects, 'scopes': ['read']}), 'credential_type': 'bootstrap'}
        for name, actor in (('administrator', self.actor), ('person', person), ('key', key('read', projects))):
            for q in ('', 'of'):
                counted = []
                for ids in (projects[:2], projects):
                    with statements() as executed:
                        graph = self.graph(actor, project_ids=ids, q=q)
                    counted.append(len(executed))
                    self.assertEqual([node['project_id'] for node in graph['nodes'] if node['type'] == 'document'], ids, 'the documents come project by project, in the order asked for')
                with self.subTest(actor=name, q=q):
                    self.assertEqual(counted[0], counted[1])
                    self.assertLessEqual(counted[1], 30)
        for actor, ids, refusal in ((self.actor, [*projects, 'nowhere'], NotFound), (person, [*projects, 'nowhere'], NotFound), (key('read', projects[:-1]), projects, NotFound), (key('write', projects), projects, Forbidden)):
            for layers in (['episodic'], ['documental'], ['temporal'], ['episodic', 'documental', 'temporal']):
                with self.subTest(refusal=refusal.__name__, layers=layers), self.assertRaises(refusal):
                    self.graph(actor, project_ids=ids, layers=layers)

    def test_each_project_gives_up_to_the_limit_of_its_documents_and_the_search_reads_their_text(self):
        other = self.project + '-z'
        self.store.create_project(self.actor, {'id': other, 'title': 'Other'})
        for project in (self.project, other):
            for number in range(3):
                self.store.publish_document(self.actor, project, document(f'Text with asterion {number}', title=f'{project} {number}'))
        gone = document(title='Gone')
        self.store.publish_document(self.actor, other, gone)
        self.store.delete_document(self.actor, other, gone['document_id'], 2)
        for q in ('', 'ASTERION'):
            for limit in (1, 2, 4, 100):
                expected = [f"documental:{project}:{doc['document_id']}:1" for project in (other, self.project) for doc in self.store.list_documents(self.actor, project, limit)][:limit]
                with self.subTest(q=q, limit=limit):
                    self.assertEqual([node['ref'] for node in self.graph(project_ids=[other, self.project], q=q, limit=limit, layers=['documental'])['nodes']], expected)
        self.assertEqual(self.graph(q='nothing like this', layers=['documental'])['nodes'], [])

    def test_the_search_of_the_map_holds_one_text_at_a_time(self):
        """The texts of the documents are only compared: what the map keeps in memory does not grow with them, nor with the projects."""
        size, projects = 180_000, [self.project + suffix for suffix in ('', '-b', '-c', '-d')]
        for project in projects[1:]:
            self.store.create_project(self.actor, {'id': project, 'title': 'P'})
        for project in projects:
            for number in range(12):
                self.store.publish_document(self.actor, project, document(('asterion %s %d ' % (project, number)).ljust(size, 'x')))
        self.graph(project_ids=projects, q='asterion', layers=['documental'])  # what is loaded only once
        for q, limit, drawn in (('asterion', 100, 48), ('asterion', 5, 5), ('nothing like this', 100, 0)):
            tracemalloc.start()
            try:
                graph = self.graph(project_ids=projects, q=q, limit=limit, layers=['documental'])
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            with self.subTest(q=q, limit=limit):
                self.assertEqual(len(graph['nodes']), drawn)
                self.assertLess(peak, 10 * size, 'a few copies of one text, and not the 48')

    def test_the_search_of_the_map_stops_reading_when_the_map_is_full(self):
        import psycopg
        for number in range(12):
            self.store.publish_document(self.actor, self.project, document('asterion %d' % number))
        read, original = [], psycopg.Cursor.stream

        def counted(cursor, *args, **kw):
            for row in original(cursor, *args, **kw):
                read.append(row)
                yield row
        for q, limit, rows in (('asterion', 5, 5), ('', 3, 3), ('asterion 1', 100, 12)):
            read.clear()
            with self.subTest(q=q, limit=limit), patch.object(psycopg.Cursor, 'stream', counted):
                self.graph(q=q, limit=limit, layers=['documental', 'temporal'])  # what comes after still works
                self.assertEqual(len(read), rows)

    def test_the_search_of_the_map_compares_as_python_does_and_filters_after_the_bound_of_each_project(self):
        other = self.project + '-z'
        self.store.create_project(self.actor, {'id': other, 'title': 'Other'})
        for project in (self.project, other):
            for number in range(6):
                self.store.publish_document(self.actor, project, document('Die Straße %d' % number if number % 2 else 'none', title='T%d' % number, category='AB'[number % 2], tags=[['x'], ['y', 'z'], []][number % 3]))
        for q in ('', 'STRASSE', 'T1'):
            for limit in (2, 3, 100):
                for extra in ({}, {'categories': ['B']}, {'tags': ['x', 'z']}, {'categories': ['B'], 'tags': ['z']}):
                    expected = [f"documental:{project}:{doc['document_id']}:1" for project in (other, self.project) for doc in self.store.list_documents(self.actor, project, limit)
                                if q.casefold() in (doc['title'] + ' ' + doc['content']).casefold() and doc['category'] in extra.get('categories', 'AB') and (not extra.get('tags') or set(doc['tags']) & set(extra['tags']))][:limit]
                    with self.subTest(q=q, limit=limit, **extra):
                        self.assertEqual([node['ref'] for node in self.graph(project_ids=[other, self.project], q=q, limit=limit, layers=['documental'], **extra)['nodes']], expected)

    def test_a_project_asked_for_twice_does_not_take_the_place_of_another(self):
        other = self.project + '-z'
        self.store.create_project(self.actor, {'id': other, 'title': 'Other'})
        for project in (self.project, other):
            for number in range(3):
                self.store.publish_document(self.actor, project, document(f'Text with asterion {number}'))
        for q in ('', 'asterion'):
            for limit in (2, 4, 5, 100):
                with self.subTest(q=q, limit=limit):
                    once, twice = (self.graph(project_ids=asked, q=q, limit=limit, layers=['documental'])['nodes'] for asked in ([other, self.project], [other, other, self.project, other]))
                    self.assertEqual(twice, once)
                    self.assertEqual(len(once), min(limit, 6))

    def test_the_map_does_not_ask_per_memory(self):
        original, counted = self.store.transaction, []

        @contextmanager
        def spied():
            with original() as connection:
                class Spy:
                    def execute(_, query, params=None):
                        counted[-1] += 'memory.' in query
                        return connection.execute(query, params) if params is not None else connection.execute(query)

                    def __getattr__(_, name):
                        return getattr(connection, name)

                    def __setattr__(_, name, value):
                        setattr(connection, name, value)
                yield Spy()
        for count in (2, 60):
            self.seed(count, payload=lambda index: {'facts': [{'subject': 'a%d' % index, 'predicate': 'toca', 'object': 'b', 'evidence_quote': 'x'}], 'evidence': [f'documental:{self.project}:{uuid.uuid4()}:1']})
            counted.append(0)
            with patch.object(self.store, 'transaction', spied):
                self.assertGreaterEqual(len(self.graph()['links']), count)
        self.assertEqual(counted[0], counted[1])


if __name__ == '__main__':
    unittest.main()
