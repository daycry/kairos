"""A1, A4, A5, A6 and A9 of the portal (identity-oauth T-84, CA-63 and CA-65), on isolated PostgreSQL and over HTTP."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import uuid

from fastapi.testclient import TestClient

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import operation_status, routes_overview, store_graph
from memory_platform.errors import Forbidden
from memory_platform.agent_store import AgentStore
from memory_platform.app import create_app
from memory_platform.config import Settings
from memory_platform.extended_store import ExtendedStore
from memory_platform.tests.accounts import Fixture, sign_in
from memory_platform.tests.test_store import event

NOW = datetime.now(timezone.utc)
SINCE = (NOW-timedelta(hours=1)).isoformat()


def document(content='Synthetic source', **changes):
    return {'document_id': str(uuid.uuid4()), 'version': 1, 'title': 'Design', 'content': content, 'source': {'uri': 'fixture://design', 'sha256': hashlib.sha256(content.encode()).hexdigest()},
            'validation': {'status': 'validated', 'evidence': ['fixture://review'], 'validated_by': 'fixture'}, **changes}


class OverviewFixture(Fixture):
    """Projects p1, p2 and p3 with capture on. ana: `read` on p1. bea: the administrator of p1, `write` without `read` on p2, nothing on p3."""
    def setUp(self):
        super().setUp()
        for project in ('p2', 'p3'):
            self.store.create_project(self.admin, {'id': project, 'title': 'Project '+project[1]})
        for project in ('p1', 'p2', 'p3'):
            self.store.set_policy(self.admin, project, {'capture_mode': 'summary', 'temporal_projection': True})
        self.bea = self.store.create_user(self.admin, {'username': 'bea', 'project_ids': ['p1'], 'scopes': ['read', 'write', 'validate', 'publish', 'admin']})['id']
        with self.store.transaction() as c:
            c.execute("INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,'p2','write')", (self.bea,))
        self.client = TestClient(create_app(Settings(self.dsn, allowed_origins=('https://memory.example',), mount_mcp=False), store=self.store))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.logins = 0

    def actor(self, username):
        self.logins += 1
        return sign_in(self.auth, username, '198.51.100.%d' % self.logins)

    def session(self, username):
        return {'Cookie': 'memory_session='+self.actor(username)['session_token']}

    def key(self, username='root-user', projects=('p1',), scopes=('read',), **changes):
        return self.store.create_key(self.actor(username)['actor'], {'name': 'key of '+username, 'project_ids': list(projects), 'scopes': list(scopes), **changes})

    def bearer(self, *args, **kwargs):
        return {'Authorization': 'Bearer '+self.key(*args, **kwargs)['token']}

    def get(self, path, headers, status=200, **params):
        response = self.client.get(path, params=params, headers=headers)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def ingest(self, project='p1', **changes):
        payload = changes.pop('payload', {})
        value = event(project, generate=False, **{'payload': {'title': 'Memory', 'content': 'Synthetic evidence', **payload}, **changes})
        self.store.ingest_event(self.admin, value)
        return value

    def job(self, project, state, created_at=NOW, **changes):
        row = {'id': str(uuid.uuid4()), 'project_id': project, 'item_id': str(uuid.uuid4()), 'version': 1, 'canonical_hash': 'h', 'resource_type': 'item', 'destination': 'embed', 'operation': 'upsert',
               'state': state, 'created_at': created_at, **changes}
        with self.store.transaction() as c:
            c.execute('INSERT INTO memory.jobs(%s) VALUES(%s)' % (','.join(row), ','.join(['%s']*len(row))), tuple(row.values()))
        return row['id']

    @contextmanager
    def statements(self):
        """Every SQL statement the store runs meanwhile."""
        seen, original = [], self.store.transaction

        @contextmanager
        def spied():
            with original() as connection:
                class Spy:
                    def execute(_, query, params=None):
                        seen.append(query)
                        return connection.execute(query, params) if params is not None else connection.execute(query)

                    def __getattr__(_, name):
                        return getattr(connection, name)

                    def __setattr__(_, name, value):
                        setattr(connection, name, value)
                yield Spy()
        with patch.object(self.store, 'transaction', spied):
            yield seen


class OverviewTests(OverviewFixture):
    def fill(self, project, factor=1):
        """Jobs in every state, memories and rules in every status, open and closed work and events of two agents."""
        for state, count in (('pending', 2), ('running', 1), ('succeeded', 3), ('failed', 2), ('unknown', 1)):
            for index in range(count*factor):
                self.job(project, state, NOW-timedelta(days=index+1))
        for agent, session, extra in (('claude', 's1', {}), ('claude', 's1', {'validation_status': 'observed'}), ('claude', 's2', {'validation_status': 'unverified', 'tags': ['kairos:rule']}),
                                      ('codex', 's3', {'validation_status': 'validated', 'evidence': ['fixture://review']}), ('codex', 's3', {'validation_status': 'validated', 'evidence': ['fixture://review'], 'tags': ['kairos:rule']})):
            for _ in range(factor):
                self.ingest(project, agent_id=agent, session_id=session, payload=extra)
        gone = self.ingest(project, agent_id='codex', session_id='s3')
        self.ingest(project, agent_id='codex', session_id='s3', event_type='correction', payload={'supersedes': gone['item_id']})
        team, own = ExtendedStore(self.store), AgentStore(self.store)
        writes = ((team, 'team_write', 'Release', {'needs_input': True}), (team, 'team_write', 'Release', {'task': 'Build', 'status': 'doing'}), (team, 'team_write', 'Release', {'task': 'Old', 'status': 'done'}),
                  (team, 'team_write', 'Closed', {'task': 'Hidden', 'status': 'doing'}), (team, 'team_write', 'Closed', {'status': 'done'}), (own, 'work_write', 'Mine', {'task': 'Review', 'status': 'doing', 'needs_input': True}))
        for target, method, name, fields in writes:
            getattr(target, method)(self.admin, project, name, fields, str(uuid.uuid4()))

    def listed(self, path, headers, project, **params):
        items, cursor = [], None
        while True:
            page = self.get(path, headers, project_id=project, limit=3, **params, **({'cursor': cursor} if cursor else {}))
            items, cursor = items+page['items'], page['next_cursor']
            if not cursor:
                return items

    def test_every_figure_is_the_length_of_its_filtered_listing(self):
        self.fill('p1')
        headers = self.bearer()
        found = self.get('/v1/overview', headers, since=SINCE)
        self.assertEqual([project['project_id'] for project in found['projects']], ['p1'])
        project = found['projects'][0]
        for state, count in project['jobs']['counts'].items():
            with self.subTest(jobs=state):
                rows = self.listed('/v1/jobs', headers, 'p1', state=state)
                self.assertEqual(count, len(rows))
                self.assertGreater(count, 0)
                if state == 'pending':
                    self.assertEqual(datetime.fromisoformat(project['jobs']['oldest_pending_at']), min(datetime.fromisoformat(row['created_at']) for row in rows))
        self.assertEqual(sorted(project['jobs']['counts']), ['failed', 'pending', 'running', 'succeeded', 'unknown'])
        for name, path in (('counts', '/v1/notes'), ('rules', '/v1/rules')):
            for status, count in project['memories'][name].items():
                with self.subTest(path=path, status=status):
                    self.assertEqual(count, len(self.listed(path, headers, 'p1', validation_status=status)))
        self.assertEqual(project['memories']['counts'], {'observed': 3, 'unverified': 1, 'validated': 2})
        self.assertEqual(project['memories']['rules'], {'observed': 0, 'unverified': 1, 'validated': 1})
        events = self.listed('/v1/activity-log', headers, 'p1', order='recent', since=SINCE)
        agents = {agent['agent_id']: agent for agent in project['activity']['agents']}
        self.assertEqual(sum(agent['events'] for agent in agents.values()), len(events))
        self.assertEqual({name: (agent['events'], agent['sessions'], agent['by_type']) for name, agent in agents.items()},
                         {'claude': (3, 2, {'note': 3}), 'codex': (4, 1, {'correction': 1, 'note': 3})})
        self.assertFalse(project['jobs']['capped'] or project['memories']['truncated'] or project['activity']['truncated'])

    def test_the_sessions_an_agent_worked_in_are_the_ones_its_figure_leads_to(self):
        self.fill('p1')
        self.ingest('p1', agent_id='reviewer', session_id='s1')  # a session that another agent opened
        self.ingest('p1', agent_id='reviewer', session_id='s3')
        headers = self.bearer()
        agents = self.get('/v1/overview', headers, since=SINCE)['projects'][0]['activity']['agents']
        self.assertEqual({agent['agent_id']: agent['sessions'] for agent in agents}, {'claude': 2, 'codex': 1, 'reviewer': 2})
        for agent in agents:
            with self.subTest(agent=agent['agent_id']):
                self.assertEqual(len(self.listed('/v1/sessions', headers, 'p1', order='recent', agent_id=agent['agent_id'])), agent['sessions'])

    def test_the_open_work_is_the_one_of_the_team_and_of_the_caller_as_the_boards_show_it(self):
        self.fill('p1')
        headers = self.session('root-user')
        work = self.get('/v1/overview', headers, project_id='p1')['projects'][0]['work']
        self.assertEqual((work['needs_input'], work['doing']), (2, 2))
        self.assertEqual({(item['scope'], item['list'], item.get('task'), item['needs_input']) for item in work['items']},
                         {('team', 'Release', None, True), ('own', 'Mine', 'Review', True), ('team', 'Release', 'Build', False)})
        self.assertEqual([item['needs_input'] for item in work['items']], [True, True, False], 'what needs an answer goes first')
        boards = [self.get('/v1/projects/p1/'+path, headers)['lists'] for path in ('team-work', 'work-state')]
        shown = [task for lists in boards for entry in lists for task in entry['state']['tasks'].values()]
        self.assertEqual(work['doing'], sum(task['status'] == 'doing' for task in shown))
        # ana reads the project and its team work, never the private list of the administrator
        self.assertEqual({item['scope'] for item in self.get('/v1/overview', self.session('ana'))['projects'][0]['work']['items']}, {'team'})
        self.assertNotIn('Review', json.dumps(self.get('/v1/overview', self.session('ana'))))

    def test_the_open_work_says_how_much_of_it_is_of_the_caller(self):
        self.fill('p1')
        work = self.get('/v1/overview', self.session('root-user'), project_id='p1')['projects'][0]['work']
        self.assertEqual((work['needs_input'], work['doing'], work['own']), (2, 2, {'needs_input': 1, 'doing': 1}))
        self.assertEqual(self.get('/v1/overview', self.session('ana'), project_id='p1')['projects'][0]['work']['own'], {'needs_input': 0, 'doing': 0})

    def test_only_the_projects_the_credential_reads_are_in_any_figure(self):
        for project in ('p1', 'p2', 'p3'):
            self.fill(project, factor=int(project[1]))
        expected = self.get('/v1/overview', self.bearer(projects=['p1']), since=SINCE)['projects']
        everything = self.get('/v1/overview', self.session('root-user'), since=SINCE)
        self.assertEqual([project['project_id'] for project in everything['projects']], ['p1', 'p2', 'p3'])
        self.assertEqual([project['jobs']['counts']['failed'] for project in everything['projects']], [2, 4, 6])
        callers = {'a session with read on p1': self.session('ana'), 'a key of the administrator limited to p1': self.bearer(projects=['p1']),
                   'a session with write but not read on p2': self.session('bea'), 'a key with read of bea on p1': self.bearer('bea')}
        for name, headers in callers.items():
            with self.subTest(caller=name):
                found = self.get('/v1/overview', headers, since=SINCE)
                self.assertEqual([project['project_id'] for project in found['projects']], ['p1'])
                self.assertEqual({key: found['projects'][0][key] for key in ('jobs', 'memories', 'activity')}, {key: expected[0][key] for key in ('jobs', 'memories', 'activity')})
                self.assertLessEqual({alert.get('project_id', 'p1') for alert in found['attention']}, {'p1'})
                for other in ('p2', 'p3', 'Project 2', 'Project 3'):
                    self.assertNotIn(other, json.dumps(found))
                self.get('/v1/overview', headers, 404, project_id=['p1', 'p3'])
                self.get('/v1/overview', headers, 404, project_id='unknown')
        self.get('/v1/overview', self.session('bea'), 403, project_id='p2')
        self.assertEqual(self.get('/v1/overview', self.bearer(projects=['p1', 'p2'], scopes=['write']))['projects'], [])
        self.assertEqual([project['project_id'] for project in self.get('/v1/overview', self.session('root-user'), project_id=['p3', 'p1'])['projects']], ['p1', 'p3'])
        self.client.cookies.clear()
        self.get('/v1/overview', {}, 401)

    def test_attention_only_has_what_the_caller_can_do_and_with_the_action_it_may_run(self):
        self.job('p1', 'failed')
        self.job('p2', 'failed')
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'summary', 'temporal_projection': False})
        self.ingest('p1', payload={'content': 'T-30 toca lib/cli.mjs', 'facts': [{'subject': 'T-30', 'predicate': 'toca', 'object': 'lib/cli.mjs', 'evidence_quote': 'T-30 toca lib/cli.mjs'}]})
        self.store.set_policy(self.admin, 'p1', {'capture_mode': 'off', 'temporal_projection': False})
        def alerts(headers):
            return [(alert['kind'], alert.get('project_id'), alert.get('count'), alert['action']) for alert in self.get('/v1/overview', headers)['attention'] if not alert['kind'].startswith('token')]
        off = [('capture_off', 'p1', None, 'enable'), ('facts_off', 'p1', 1, 'enable')]
        self.assertEqual(alerts(self.session('root-user')), [('jobs_failed', 'p1', 1, 'retry'), ('jobs_failed', 'p2', 1, 'retry'), *off])
        self.assertEqual(alerts(self.session('bea')), [('jobs_failed', 'p1', 1, 'retry'), *off])
        self.assertEqual(alerts(self.session('ana')), [('jobs_failed', 'p1', 1, 'review')])
        self.assertEqual(alerts(self.bearer('bea', scopes=['read'])), [('jobs_failed', 'p1', 1, 'review')])
        # what the alert offers is what the route admits
        project = self.get('/v1/overview', self.session('ana'))['projects'][0]
        self.assertEqual((project['capture_mode'], project['temporal_projection']), ('off', False), 'a reader sees the state of the project, not something to do')

    def test_the_jobs_that_trying_again_does_not_fix_raise_no_alert_and_the_figure_is_the_length_of_the_listing_it_leads_to(self):
        def alerts():
            return [(alert['count'], alert.get('capped')) for alert in self.get('/v1/overview', self.session('bea'))['attention'] if alert['kind'] == 'jobs_failed' and alert['project_id'] == 'p1']
        for index, code in enumerate(('superseded', 'destination_retired', 'extraction_disabled')*3):
            self.job('p1', 'failed', NOW-timedelta(minutes=index), error_code=code)
        self.assertEqual(alerts(), [])
        old = [self.job('p1', 'failed', NOW-timedelta(days=400)), self.job('p1', 'failed', NOW-timedelta(days=300), error_code='provider_error')]
        self.assertEqual(alerts(), [(2, None)])
        listed = self.listed('/v1/jobs', self.bearer(), 'p1', state='failed', retryable='true', order='recent')
        self.assertEqual([job['id'] for job in listed], old[::-1])
        everything = self.listed('/v1/jobs', self.bearer(), 'p1', state='failed')
        self.assertEqual(len(everything), 11, 'Diagnostics still shows every failure')
        project = next(project for project in self.get('/v1/overview', self.session('bea'))['projects'] if project['project_id'] == 'p1')
        self.assertEqual(project['jobs']['counts']['failed'], 11)

    def test_the_alerts_of_tokens_are_only_of_the_credentials_the_caller_sees(self):
        def age(key, **columns):
            with self.store.transaction() as c:
                for column, value in columns.items():
                    c.execute('UPDATE memory.api_keys SET %s=%%s WHERE id=%%s' % column, (value, key['id']))
            return key['id']
        soon, old = NOW+timedelta(days=3), NOW-timedelta(days=50)
        expiring = age(self.key('bea'), expires_at=soon)
        unused = age(self.key('bea'), created_at=old)
        quiet = age(self.key('bea'), created_at=NOW-timedelta(days=90), last_used_at=old)
        age(self.key('bea'), created_at=old, last_used_at=NOW-timedelta(days=1))  # in use
        age(self.key('bea'), expires_at=NOW+timedelta(days=8))  # not yet
        age(self.key('bea'), expires_at=NOW-timedelta(minutes=1), created_at=old)  # already dead
        age(self.key('bea'), revoked_at=NOW, created_at=old)
        rotated = self.key('bea')
        self.store.rotate_key(self.actor('bea')['actor'], rotated['id'], 3600)  # expires in an hour, and its successor is already there
        root = age(self.key('root-user', ['p2']), expires_at=soon)
        def tokens(headers, **params):
            return {(alert['kind'], alert['credential_id'], alert['action']) for alert in self.get('/v1/overview', headers, **params)['attention'] if alert['kind'].startswith('token')}
        of_bea = {('token_expiring', expiring, 'rotate'), ('token_unused', unused, 'revoke'), ('token_unused', quiet, 'revoke')}
        self.assertEqual(tokens(self.session('bea')), of_bea)
        self.assertEqual(tokens(self.session('root-user')), of_bea | {('token_expiring', root, 'rotate')})
        self.assertEqual(tokens(self.session('root-user'), project_id='p2'), {('token_expiring', root, 'rotate')})
        self.assertEqual(tokens(self.session('ana')), set())
        self.assertEqual(tokens(self.bearer('bea')), set(), 'a key without `admin` lists no key')
        seen = {key['id'] for key in self.get('/v1/keys', self.session('bea'))['items']}
        self.assertLessEqual({identity for _, identity, _ in of_bea}, seen)
        alert = next(alert for alert in self.get('/v1/overview', self.session('bea'))['attention'] if alert.get('credential_id') == expiring)
        self.assertEqual((alert['name'], datetime.fromisoformat(alert['expires_at'])), ('key of bea', soon))
        self.assertNotIn('mp_', json.dumps(self.get('/v1/overview', self.session('root-user'))))

    def test_a_count_that_stops_says_so(self):
        self.fill('p1')
        with patch.multiple(routes_overview, JOBS_CAP=2, MEMORY_WINDOW=4, EVENT_WINDOW=3, WORK_ITEMS=1, OVERVIEW_AGENTS=1, ATTENTION_PER_KIND=0):
            found = self.get('/v1/overview', self.session('root-user'), project_id='p1', since=SINCE)
        project = found['projects'][0]
        self.assertEqual(project['jobs']['counts'], {'pending': 2, 'running': 1, 'succeeded': 2, 'failed': 2, 'unknown': 1})
        self.assertEqual(project['jobs']['capped'], ['succeeded'], 'exactly the cap is not «more»')
        self.assertEqual((sum(project['memories']['counts'].values()), project['memories']['truncated']), (4, True))
        self.assertEqual((project['activity']['truncated'], len(project['activity']['agents'])), (True, 1))
        self.assertEqual((project['work']['needs_input'], project['work']['doing'], len(project['work']['items'])), (2, 2, 1))
        self.assertEqual((found['attention'], found['attention_more']), ([], {'jobs_failed': 1}))
        with patch.object(routes_overview, 'OVERVIEW_PROJECTS', 2):
            found = self.get('/v1/overview', self.session('root-user'))
        self.assertEqual(([project['project_id'] for project in found['projects']], found['projects_truncated']), (['p1', 'p2'], True))
        with patch.object(routes_overview, 'MEMORY_BUDGET', 6):  # three projects share it
            self.assertEqual([sum(project['memories']['counts'].values()) for project in self.get('/v1/overview', self.session('root-user'))['projects']], [2, 0, 0])

    def test_the_oldest_pending_job_is_the_oldest_of_all_and_the_memories_counted_are_the_newest(self):
        """With the caps of the counts reached: which rows are read decides the date and the figures."""
        old = NOW-timedelta(days=9)
        for index in range(4):
            self.job('p1', 'pending', old+timedelta(days=index))
        for index, status in enumerate(('unverified', 'unverified', 'observed')):
            self.ingest(occurred_at=f'2026-11-02T1{index}:00:00Z', payload={'validation_status': status})
        with patch.multiple(routes_overview, JOBS_CAP=2, MEMORY_WINDOW=1):
            project = self.get('/v1/overview', self.bearer())['projects'][0]
        self.assertEqual((datetime.fromisoformat(project['jobs']['oldest_pending_at']), project['jobs']['capped']), (old, ['pending']))
        self.assertEqual((project['memories']['counts'], project['memories']['truncated']), ({'observed': 1, 'unverified': 0, 'validated': 0}, True))

    def test_an_archived_list_is_no_open_work_of_the_team_nor_of_the_caller(self):
        self.fill('p1')
        headers = self.session('root-user')
        with self.store.transaction() as c:
            c.execute("UPDATE memory.team_work_lists SET archived_at=now() WHERE project_id='p1' AND name='Release'")
        self.assertEqual({(item['scope'], item['list']) for item in self.get('/v1/overview', headers, project_id='p1')['projects'][0]['work']['items']}, {('own', 'Mine')})
        with self.store.transaction() as c:
            c.execute("UPDATE memory.agent_work_lists SET archived_at=now() WHERE project_id='p1'")
        self.assertEqual(self.get('/v1/overview', headers, project_id='p1')['projects'][0]['work'], {'needs_input': 0, 'doing': 0, 'own': {'needs_input': 0, 'doing': 0}, 'items': [], 'truncated': False})

    def test_only_the_newest_work_lists_of_a_project_are_read_and_the_answer_says_it(self):
        team = ExtendedStore(self.store)
        for index in range(3):
            team.team_write(self.admin, 'p1', f'List {index}', {'task': 'Build', 'status': 'doing'}, str(uuid.uuid4()))
        def work(**bounds):
            with patch.multiple(routes_overview, **bounds):
                found = self.get('/v1/overview', self.session('root-user'), project_id='p1')['projects'][0]['work']
            return found['doing'], [item['list'] for item in found['items']], found['truncated']
        self.assertEqual(work(WORK_LISTS=2), (2, ['List 2', 'List 1'], True))
        self.assertEqual(work(WORK_LISTS=3), (3, ['List 2', 'List 1', 'List 0'], False), 'exactly the bound is not «more»')
        self.assertEqual(work(WORK_LISTS=3, WORK_BUDGET=1), (1, ['List 2'], True))
        for index in (1, 2):
            team.team_write(self.admin, 'p1', f'List {index}', {'status': 'done'}, str(uuid.uuid4()))
        self.assertEqual(work(WORK_LISTS=2), (0, [], True), 'nothing open among the ones read, and still not the whole')

    def test_an_alert_with_a_capped_count_says_it_and_none_counts_zero(self):
        for _ in range(3):
            self.job('p1', 'failed')
        fact = {'content': 'T-30 toca lib/cli.mjs', 'facts': [{'subject': 'T-30', 'predicate': 'toca', 'object': 'lib/cli.mjs', 'evidence_quote': 'T-30 toca lib/cli.mjs'}]}
        for project in ('p1', 'p2'):
            self.store.set_policy(self.admin, project, {'capture_mode': 'summary', 'temporal_projection': False})
        for _ in range(3):
            self.ingest('p1', payload=fact)
        self.ingest('p2')  # no projection either, and no fact waiting for it: nothing to act on
        def alerts():
            return [(alert['kind'], alert['project_id'], alert['count'], alert.get('capped')) for alert in self.get('/v1/overview', self.session('root-user'))['attention']]
        self.assertEqual(alerts(), [('jobs_failed', 'p1', 3, None), ('facts_off', 'p1', 3, None)])
        with patch.multiple(routes_overview, JOBS_CAP=2, MEMORY_WINDOW=2):
            self.assertEqual(alerts(), [('jobs_failed', 'p1', 2, True), ('facts_off', 'p1', 2, True)])

    def test_facts_older_than_the_memories_counted_still_raise_the_alert(self):
        fact = {'content': 'T-30 toca lib/cli.mjs', 'facts': [{'subject': 'T-30', 'predicate': 'toca', 'object': 'lib/cli.mjs', 'evidence_quote': 'T-30 toca lib/cli.mjs'}]}
        for project in ('p1', 'p2', 'p3'):
            self.store.set_policy(self.admin, project, {'capture_mode': 'summary', 'temporal_projection': project == 'p3'})
            for index in range(4):
                self.ingest(project, occurred_at=f'2026-11-02T1{index}:00:00Z', payload=fact if index == 0 and project != 'p2' else {})
        def alerts(**bounds):
            with patch.multiple(routes_overview, **bounds):
                return [(alert['kind'], alert['project_id'], alert['count'], alert.get('capped')) for alert in self.get('/v1/overview', self.session('root-user'))['attention']]
        self.assertEqual(alerts(MEMORY_WINDOW=2), [('facts_off', 'p1', 1, True)], 'one or more, and nothing for the project without facts or with its projection on')
        with patch.object(routes_overview, 'MEMORY_WINDOW', 2), self.statements() as seen:
            routes_overview.overview(self.store, self.actor('ana')['actor'], ['p1'])
        self.assertNotIn(routes_overview.OLDER_FACTS_SQL, seen, 'who cannot turn the projection on is not asked to pay for it')
        self.assertEqual(alerts(MEMORY_WINDOW=2, FACTS_SCAN=2), [], 'shared between the two projects asked: one more memory each, and the fact is the second')

    def test_an_expiring_token_the_caller_may_not_rotate_is_offered_for_review(self):
        issued = self.key('bea')
        with self.store.transaction() as c:
            c.execute('UPDATE memory.api_keys SET expires_at=%s WHERE id=%s', (datetime.now(timezone.utc)+timedelta(days=3), issued['id']))
        def offered(username):
            return [(alert['credential_id'], alert['action']) for alert in self.get('/v1/overview', self.session(username))['attention'] if alert['kind'] == 'token_expiring']
        self.assertEqual(offered('bea'), [(issued['id'], 'rotate')])
        self.store.replace_grants(self.admin, self.bea, [{'project_id': 'p1', 'permissions': ['read']}])
        self.assertEqual(offered('bea'), [(issued['id'], 'review')])
        with self.assertRaises(Forbidden):
            self.store.rotate_key(self.actor('bea')['actor'], issued['id'])
        self.assertEqual(offered('root-user'), [(issued['id'], 'rotate')], 'the global administrator may')

    def test_a_key_is_offered_no_rotation_and_a_key_with_admin_none_to_anybody(self):
        scopes = ('read', 'admin')
        caller, other = self.key('bea', scopes=scopes), self.key('bea', scopes=scopes)
        with self.store.transaction() as c:
            c.execute('UPDATE memory.api_keys SET expires_at=%s WHERE id=ANY(%s)', (datetime.now(timezone.utc)+timedelta(days=3), [caller['id'], other['id']]))
        found = self.get('/v1/overview', {'Authorization': 'Bearer '+caller['token']})['attention']
        self.assertEqual({alert['credential_id']: alert['action'] for alert in found if alert['kind'] == 'token_expiring'}, {caller['id']: 'review', other['id']: 'review'})
        found = self.get('/v1/overview', self.session('bea'))['attention']
        self.assertEqual({alert['action'] for alert in found if alert['kind'] == 'token_expiring'}, {'review'}, 'R28: `POST .../rotate` answers 409')
        with self.assertRaises(Forbidden):
            self.store.rotate_key(self.auth.authenticate_bearer(caller['token']), other['id'])

    def test_the_number_of_statements_does_not_grow_with_the_projects(self):
        with self.store.transaction() as c:
            for index in range(20):
                c.execute("INSERT INTO memory.projects(id,title) VALUES(%s,'More')", ('more%02d' % index,))
                c.execute("INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,%s,'read')", (self.bea, 'more%02d' % index))
        everything = ['p1', *('more%02d' % index for index in range(20))]
        callers = {'session': self.actor('bea')['actor'], 'administrator': self.actor('root-user')['actor'],
                   'key': self.auth.authenticate_bearer(self.key(projects=everything, scopes=['read', 'admin'])['token'])}
        for name, actor in callers.items():
            with self.subTest(caller=name):
                counted = []
                for projects in (['p1'], everything):
                    with self.statements() as seen:
                        self.assertEqual(len(routes_overview.overview(self.store, actor, projects)['projects']), len(projects))
                    counted.append(len(seen))
                self.assertEqual(counted[0], counted[1])
                with self.statements() as seen:
                    self.assertGreaterEqual(len(routes_overview.overview(self.store, actor)['projects']), len(everything))
                self.assertLessEqual(len(seen), counted[0])

    def test_the_default_window_is_the_last_day_and_a_bad_value_is_refused(self):
        self.ingest('p1')
        headers = self.bearer()
        found = self.get('/v1/overview', headers)
        self.assertAlmostEqual((datetime.fromisoformat(found['generated_at'])-datetime.fromisoformat(found['since'])).total_seconds(), 86400, delta=1)
        self.assertEqual(found['projects'][0]['activity']['agents'][0]['events'], 1)
        self.assertEqual(self.get('/v1/overview', headers, since=(NOW+timedelta(days=1)).isoformat())['projects'][0]['activity']['agents'], [])
        for params in ({'since': 'yesterday'}, {'since': '2026-01-01T00:00:00'}, {'project_id': 'NOT VALID'}, {'project_id': ['p%d' % index for index in range(21)]}):
            with self.subTest(params=params):
                self.get('/v1/overview', headers, 422, **params)


class SessionSummaryTests(OverviewFixture):
    def capture(self, tool, failed=False, session='folder/session 1', project='p1', **payload):
        """A technical capture as the client sends it: the event says which hook it comes from."""
        value = event(project, session_id=session, agent_id='claude', payload={'title': f"{tool}: {'failed' if failed else 'completed'}", 'content': json.dumps({'status': 'failed' if failed else 'completed', 'tool': tool}),
                                                                             'category': 'agent-activity', 'tags': ['runtime:claude', 'capture:summary', 'tool:'+tool], 'validation_status': 'observed', **payload})
        value.update(generate=False)
        fingerprint = hashlib.sha256(json.dumps({'project': project, 'runtime': 'claude', 'session': session, 'event': 'PostToolUseFailure' if failed else 'PostToolUse', 'payload': value['payload']},
                                                sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()
        value['capture'] = {'mode': 'summary', 'hook_event': 'PostToolUseFailure' if failed else 'PostToolUse', 'fingerprint': fingerprint}
        self.store.ingest_event(self.admin, value)
        return value

    def test_a_session_shows_its_memories_tools_what_it_touched_and_the_documents_it_cites(self):
        source, foreign, gone = document(), document(), document(title='Gone')
        self.store.publish_document(self.admin, 'p1', source)
        self.store.publish_document(self.admin, 'p2', foreign)
        self.store.publish_document(self.admin, 'p1', gone)
        self.store.delete_document(self.admin, 'p1', gone['document_id'], 2)
        session = 'folder/session 1'
        first = self.ingest(session_id=session, agent_id='claude', occurred_at='2026-11-02T10:00:00Z', payload={'title': 'First', 'tags': ['iniciativa:demo', 'tarea:T-1'],
                            'evidence': [f"documental:p1:{source['document_id']}:1", f"documental:p2:{foreign['document_id']}:1", f"documental:p1:{gone['document_id']}:1", 'plain text']})
        last = self.ingest(session_id=session, agent_id='claude', occurred_at='2026-11-02T11:00:00Z', payload={'title': 'Last', 'tags': ['iniciativa:demo', 'iniciativa: ', 'artefacto:plan.md']})
        self.ingest(session_id='another', payload={'title': 'Elsewhere', 'tags': ['tarea:T-9']})
        self.ingest('p2', session_id=session, payload={'title': 'Same id, another project', 'tags': ['tarea:T-8']})
        self.ingest(session_id=session, payload={'title': 'Task prompt admitted', 'content': '{"event":"prompt_admitted"}', 'category': 'agent-activity'})
        for tool, failed in (('bash', False), ('bash', True), ('edit', False)):
            self.capture(tool, failed)
        self.capture('bash', session='another')
        found = self.get('/v1/sessions/folder%2Fsession%201/summary', self.bearer(), project_id='p1')
        self.assertEqual((found['session_id'], found['agent_id'], found['technical_events'], found['truncated']), (session, 'claude', 1, False))
        self.assertEqual([item['item_id'] for item in found['memories']['items']], [last['item_id'], first['item_id']])
        self.assertEqual(found['memories']['total'], 2)
        self.assertEqual(found['tools'], [{'tool': 'bash', 'uses': 2, 'failures': 1}, {'tool': 'edit', 'uses': 1, 'failures': 0}])
        self.assertEqual([(row['kind'], row['name'], row['memories']) for row in found['touched']], [('initiative', 'demo', 2), ('artifact', 'plan.md', 1), ('task', 'T-1', 1)])
        self.assertEqual([(row['document_id'], row['title'], row['memories']) for row in found['documents']], [(source['document_id'], 'Design', 1)])
        uses = self.get('/v1/tool-uses', self.bearer(), project_id='p1', session_id=session, limit=100)['items']
        self.assertEqual(sum(row['uses'] for row in found['tools']), len(uses), 'the same uses `GET /v1/tool-uses` lists')

    def test_a_session_is_only_read_with_read_on_its_project_and_an_unknown_one_is_404(self):
        self.ingest('p2', session_id='private', payload={'title': 'Private'})
        self.ingest('p1', session_id='open')
        for headers, project, session, status in ((self.session('ana'), 'p2', 'private', 404), (self.session('ana'), 'p1', 'private', 404), (self.session('bea'), 'p2', 'private', 403),
                                                  (self.bearer(projects=['p1']), 'p2', 'private', 404), (self.session('ana'), 'p1', 'open', 200), (self.session('ana'), 'p1', 'nul%00', 422),
                                                  (self.session('root-user'), 'p2', 'private', 200)):
            with self.subTest(project=project, session=session, status=status):
                self.get(f'/v1/sessions/{session}/summary', headers, status, project_id=project)

    def test_a_replaced_or_withdrawn_memory_is_not_in_the_summary(self):
        gone, old = self.ingest(session_id='s', payload={'title': 'Gone', 'tags': ['tarea:gone']}), self.ingest(session_id='s', payload={'title': 'Old', 'tags': ['tarea:old']})
        self.store.ingest_event(self.admin, dict(gone, event_id=str(uuid.uuid4()), version=2, event_type='delete'))
        self.ingest(session_id='s', event_type='correction', payload={'title': 'New', 'supersedes': old['item_id'], 'tags': ['tarea:new']})
        found = self.get('/v1/sessions/s/summary', self.bearer(), project_id='p1')
        self.assertEqual(([item['title'] for item in found['memories']['items']], [row['name'] for row in found['touched']]), (['New'], ['new']))

    def test_what_is_touched_and_cited_is_cut_at_its_bound_and_the_answer_says_it(self):
        sources = [document(title=f'Design {index}') for index in range(3)]
        for source in sources:
            self.store.publish_document(self.admin, 'p1', source)
        self.ingest(session_id='s', payload={'tags': ['tarea:a', 'tarea:b', 'tarea:c']})
        self.ingest(session_id='s', payload={'tags': ['tarea:c'], 'evidence': [f"documental:p1:{source['document_id']}:1" for source in sources]})
        self.ingest(session_id='s', payload={'evidence': [f"see documental:p1:{sources[2]['document_id'].upper()}:1, and documental:p1:{sources[2]['document_id']}:1"]})
        def summary(listed):
            with patch.object(routes_overview, 'SESSION_LISTED', listed):
                found = self.get('/v1/sessions/s/summary', self.bearer(), project_id='p1')
            return [(row['name'], row['memories']) for row in found['touched']], [(row['title'], row['memories']) for row in found['documents']][:1], len(found['documents']), found['truncated']
        self.assertEqual(summary(3), ([('c', 2), ('a', 1), ('b', 1)], [('Design 2', 2)], 3, False))
        self.assertEqual(summary(2), ([('c', 2), ('a', 1)], [('Design 2', 2)], 2, True))

    def test_each_bound_of_the_summary_says_it_on_its_own_and_a_cited_id_has_no_case(self):
        sources = [document(document_id=f'abcdef00-0000-4000-8000-00000000000{index}', title=f'Design {index}') for index in range(3)]
        for source in sources:
            self.store.publish_document(self.admin, 'p1', source)
        self.ingest(session_id='tags', payload={'tags': ['tarea:a', 'tarea:b', 'tarea:c']})
        self.ingest(session_id='cites', payload={'evidence': [f"documental:p1:{source['document_id'].upper()}:1" for source in sources]})
        for listed, truncated in ((2, True), (3, False)):
            for session, counts in (('tags', (listed, 0)), ('cites', (0, listed))):
                with self.subTest(session=session, listed=listed), patch.object(routes_overview, 'SESSION_LISTED', listed):
                    found = self.get(f'/v1/sessions/{session}/summary', self.bearer(), project_id='p1')
                    self.assertEqual((len(found['touched']), len(found['documents']), found['truncated']), (*counts, truncated))

    def test_the_names_of_the_tags_are_trimmed_as_the_map_trims_them(self):
        tags = ['tarea:\u00a0', 'tarea:\u3000\u2003', 'tarea:\x1c', 'tarea:\u00a0T-1\u2009', 'tarea: T-1', 'tarea:T 2', 'tarea:\u200bT-3']
        self.ingest(session_id='s', payload={'tags': tags})
        found = self.get('/v1/sessions/s/summary', self.bearer(), project_id='p1')['touched']
        self.assertEqual({row['name'] for row in found}, {name for _, name in store_graph.tag_names(tags, ('tarea',))})
        self.assertEqual({row['name'] for row in found}, {'T-1', 'T 2', '\u200bT-3'})

    def test_tags_or_evidence_that_are_no_list_do_not_break_the_summary(self):
        self.ingest(session_id='s', payload={'tags': ['tarea:ok']})
        odd = [self.ingest(session_id='s')['item_id'] for _ in range(4)]
        with self.store.transaction() as c:
            for identity, value in zip(odd, ('"text"', 'null', '{"a": 1}', '7')):  # rows of another release: the contract of today refuses them
                c.execute("UPDATE memory.memory_items SET payload=payload||jsonb_build_object('tags',%s::jsonb,'evidence',%s::jsonb) WHERE project_id='p1' AND id=%s", (value, value, identity))
        found = self.get('/v1/sessions/s/summary', self.bearer(), project_id='p1')
        self.assertEqual((found['memories']['total'], [row['name'] for row in found['touched']], found['documents']), (5, ['ok'], []))

    def test_a_capture_nested_too_deep_is_a_tool_use_and_no_failure(self):
        row = {'tool_content': '['*200_000, 'tool_tag': 'tool:Bash', 'hook': 'PostToolUse', 'title': 'Bash'}
        self.assertEqual(routes_overview._tool_use(row), ('Bash', False))

    def test_a_citation_of_another_project_is_not_one_of_the_document_with_the_same_id_here(self):
        source = document()
        for project in ('p1', 'p2'):
            self.store.publish_document(self.admin, project, source)
        self.ingest(session_id='s', payload={'evidence': [f"documental:p2:{source['document_id']}:1"]})
        self.assertEqual(self.get('/v1/sessions/s/summary', self.bearer(), project_id='p1')['documents'], [])

    def test_the_evidence_and_the_tags_of_a_session_never_reach_the_api(self):
        """2,000 memories may hold 80 MB of evidence: what the summary needs of it is worked out in the database."""
        source = document()
        self.store.publish_document(self.admin, 'p1', source)
        self.ingest(session_id='s', payload={'tags': ['tarea:T-1', 'plain-tag'], 'evidence': ['secret-evidence '*200, f"documental:p1:{source['document_id']}:1"]})
        received, original = [], self.store.transaction

        @contextmanager
        def spied():
            with original() as connection:
                class Spy:
                    def execute(_, query, params=None):
                        rows = connection.execute(query, params).fetchall()
                        received.extend(rows)
                        return SimpleNamespace(fetchone=lambda: rows[0] if rows else None, fetchall=lambda: rows)

                    def __getattr__(_, name):
                        return getattr(connection, name)

                    def __setattr__(_, name, value):
                        setattr(connection, name, value)
                yield Spy()
        actor = self.actor('root-user')['actor']
        with patch.object(self.store, 'transaction', spied):
            found = routes_overview.session_summary(self.store, actor, 'p1', 's')
        self.assertEqual((len(found['touched']), len(found['documents'])), (1, 1))
        self.assertNotIn('secret-evidence', str(received))
        self.assertNotIn('plain-tag', str(received))

    def test_a_long_session_is_bounded_and_says_so_and_a_full_capture_is_not_read(self):
        for index in range(4):
            self.ingest(session_id='long', occurred_at=f'2026-11-02T1{index}:00:00Z', payload={'title': str(index)})
        with patch.multiple(routes_overview, SESSION_WINDOW=3, SESSION_MEMORIES=2):
            found = self.get('/v1/sessions/long/summary', self.bearer(), project_id='p1')
        self.assertEqual(([item['title'] for item in found['memories']['items']], found['memories']['total'], found['truncated']), (['3', '2'], 3, True))
        self.capture('grep', session='long', failed=True)
        with patch.object(routes_overview, 'TOOL_CONTENT', 5):  # longer than what is read: the tag and the hook still tell the tool and its result
            self.assertEqual(self.get('/v1/sessions/long/summary', self.bearer(), project_id='p1')['tools'], [{'tool': 'grep', 'uses': 1, 'failures': 1}])


class NoteVersionTests(OverviewFixture):
    def versions(self, item, count, project='p1'):
        for version in range(2, count+1):
            self.store.ingest_event(self.admin, dict(item, event_id=str(uuid.uuid4()), version=version, payload={'title': f'Version {version}', 'content': f'Content {version}'}))

    def test_the_versions_come_newest_first_in_pages(self):
        item = self.ingest(payload={'title': 'Version 1', 'tags': ['a,b']})
        self.versions(item, 3)
        path = f"/v1/notes/{item['item_id']}/versions"
        found = self.get(path, self.bearer(), project_id='p1')
        self.assertEqual([(row['version'], row['current'], row['title']) for row in found['versions']], [(3, True, 'Version 3'), (2, False, 'Version 2'), (1, False, 'Version 1')])
        self.assertEqual((found['versions'][2]['content'], found['versions'][2]['tags'], found['versions'][2]['validation_status']), ('Synthetic evidence', ['a,b'], 'observed'))
        self.assertEqual((found['has_more'], found['chain'], found['superseded_by']), (False, [], None))
        first = self.get(path, self.bearer(), project_id='p1', limit=2)
        self.assertEqual(([row['version'] for row in first['versions']], first['has_more']), ([3, 2], True))
        rest = self.get(path, self.bearer(), project_id='p1', limit=2, before=2)
        self.assertEqual(([row['version'] for row in rest['versions']], rest['has_more']), ([1], False))
        with patch.object(routes_overview, 'VERSIONS_BYTES', 10):  # one version at least, and the rest is said
            cut = self.get(path, self.bearer(), project_id='p1')
        self.assertEqual(([row['version'] for row in cut['versions']], cut['has_more']), ([3], True))
        self.assertEqual(self.get(path.replace(item['item_id'], item['item_id'].upper()), self.bearer(), project_id='p1')['item_id'], item['item_id'])

    def test_the_answer_counts_the_live_memories_extracted_from_it_and_not_the_ones_another_replaced(self):
        item = self.ingest()
        path = f"/v1/notes/{item['item_id']}/versions"
        self.assertEqual(self.get(path, self.bearer(), project_id='p1')['derived'], {'total': 0, 'validated': 0})
        for status, deleted, replaced in (('unverified', False, None), ('validated', False, None), ('validated', True, None), ('validated', False, 'another')):
            child = self.ingest(payload={'validation_status': status, 'evidence': ['fixture://review']})
            with self.store.transaction() as c:
                c.execute('UPDATE memory.memory_items SET parent_item_id=%s,parent_version=1,deleted=%s,superseded_by=%s WHERE project_id=%s AND id=%s', (item['item_id'], deleted, replaced, 'p1', child['item_id']))
        self.assertEqual(self.get(path, self.bearer(), project_id='p1')['derived'], {'total': 2, 'validated': 1})

    def test_the_chain_goes_both_ways_and_a_cycle_ends(self):
        oldest = self.ingest(payload={'title': 'Oldest'})
        middle = self.ingest(event_type='correction', payload={'title': 'Middle', 'supersedes': oldest['item_id']})
        newest = self.ingest(event_type='correction', payload={'title': 'Newest', 'supersedes': middle['item_id']})
        def chain(item):
            return [(row['title'], row['relation'], row['distance']) for row in self.get(f"/v1/notes/{item['item_id']}/versions", self.bearer(), project_id='p1')['chain']]
        self.assertEqual(chain(newest), [('Middle', 'older', 1), ('Oldest', 'older', 2)])
        self.assertEqual(chain(middle), [('Newest', 'newer', 1), ('Oldest', 'older', 1)])
        self.assertEqual(chain(oldest), [('Newest', 'newer', 2), ('Middle', 'newer', 1)])
        self.assertEqual(self.get(f"/v1/notes/{middle['item_id']}/versions", self.bearer(), project_id='p1')['superseded_by'], newest['item_id'])
        with self.store.transaction() as c:
            c.execute('UPDATE memory.memory_items SET superseded_by=%s WHERE id=%s', (oldest['item_id'], newest['item_id']))
        self.assertEqual({title for title, _, _ in chain(middle)}, {'Newest', 'Oldest'})

    def test_a_withdrawn_memory_is_not_in_the_chain_in_either_direction(self):
        oldest = self.ingest(payload={'title': 'Oldest'})
        middle = self.ingest(event_type='correction', payload={'title': 'Middle', 'supersedes': oldest['item_id']})
        newest = self.ingest(event_type='correction', payload={'title': 'Newest', 'supersedes': middle['item_id']})
        with self.store.transaction() as c:  # the two ends, withdrawn without touching who replaced whom
            c.execute('UPDATE memory.memory_items SET deleted=true WHERE id=ANY(%s)', ([oldest['item_id'], newest['item_id']],))
        self.assertEqual(self.get(f"/v1/notes/{middle['item_id']}/versions", self.bearer(), project_id='p1')['chain'], [])

    def test_the_versions_respect_the_permissions_of_the_project_and_a_withdrawn_memory_is_404(self):
        private = self.ingest('p2', payload={'title': 'Private'})
        self.versions(private, 2)
        withdrawn = self.ingest('p1')
        self.store.ingest_event(self.admin, dict(withdrawn, event_id=str(uuid.uuid4()), version=2, event_type='delete'))
        for headers, project, item, status in ((self.session('ana'), 'p2', private, 404), (self.session('ana'), 'p1', private, 404), (self.session('bea'), 'p2', private, 403),
                                               (self.bearer(projects=['p1']), 'p2', private, 404), (self.bearer(projects=['p1']), 'p1', private, 404), (self.session('root-user'), 'p2', private, 200),
                                               (self.session('root-user'), 'p1', withdrawn, 404)):
            with self.subTest(project=project, status=status):
                response = self.client.get(f"/v1/notes/{item['item_id']}/versions", params={'project_id': project}, headers=headers)
                self.assertEqual(response.status_code, status)
                if status != 200:
                    self.assertNotIn('Private', response.text)
        self.get('/v1/notes/nul%00/versions', self.session('ana'), 422, project_id='p1')


class QueueHealthTests(OverviewFixture):
    def test_only_the_global_administrator_with_a_session_sees_the_queue(self):
        self.job('p2', 'failed', error_code='provider_error')
        for name, headers in (('user', self.session('ana')), ('project administrator', self.session('bea')), ('key of the administrator', self.bearer(projects=['p1', 'p2', 'p3'], scopes=['read', 'admin']))):
            with self.subTest(caller=name):
                self.assertNotIn('provider_error', json.dumps(self.get('/v1/queue', headers, 403)))
        self.assertEqual(self.get('/v1/queue', self.session('root-user'))['failed'], [{'destination': 'embed', 'error_code': 'provider_error', 'count': 1}])

    def test_the_depth_the_oldest_waiting_job_and_the_workers_that_hold_one(self):
        now = datetime.now(timezone.utc)  # not the one of the import: the leases would be over in a long suite
        self.job('p1', 'pending', now-timedelta(hours=3))
        self.job('p2', 'pending', now-timedelta(hours=1), destination='extract')
        self.job('p2', 'unknown', now-timedelta(hours=2))
        self.job('p1', 'running', now-timedelta(hours=9), worker_id='worker-a', lease_until=now+timedelta(minutes=5))
        self.job('p2', 'running', now, worker_id='worker-a', lease_until=now+timedelta(minutes=9))
        self.job('p2', 'running', now, worker_id='worker-b', lease_until=now-timedelta(minutes=5))
        self.job('p1', 'succeeded', now-timedelta(days=9), worker_id='worker-c')
        found = self.get('/v1/queue', self.session('root-user'))
        self.assertEqual({(row['state'], row['destination']): row['count'] for row in found['depth']}, {('pending', 'embed'): 1, ('pending', 'extract'): 1, ('unknown', 'embed'): 1, ('running', 'embed'): 3})
        self.assertEqual(datetime.fromisoformat(found['oldest_pending_at']), now-timedelta(hours=3))
        self.assertEqual([(row['worker_id'], row['running'], row['lease_expired']) for row in found['workers']], [('worker-a', 2, False), ('worker-b', 1, True)])
        self.assertEqual(datetime.fromisoformat(found['workers'][0]['lease_until']), now+timedelta(minutes=9))
        self.assertIs(found['idle_workers_visible'], False)
        self.assertEqual({kind: check['state'] for kind, check in found['checks'].items()}, {'backup': 'not_scheduled', 'probe': 'not_scheduled'}, 'an installation that repeats neither')

    def test_the_last_copy_and_the_last_probe_are_for_a_general_administrator(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, MEMORY_STATUS_DIR=folder):
            operation_status.started('backup', 86400, 2*86400+3600)
            operation_status.finished('backup', False, 'backup_offsite_failed')
            operation_status.finished('probe', True)
            found = self.get('/v1/queue', self.session('root-user'))['checks']
            self.assertEqual((found['backup']['state'], found['backup']['code'], found['backup']['interval_seconds'], found['backup']['last_success_at']), ('failed', 'backup_offsite_failed', 86400, None))
            self.assertLess(abs(datetime.now(timezone.utc)-datetime.fromisoformat(found['backup']['last_run_at'])), timedelta(minutes=1))
            self.assertEqual((found['probe']['state'], found['probe']['code']), ('ok', None))
