"""Reads of the portal that answer «what happened, what needs me, what is broken» (identity-oauth, DC-11): the overview (A1, A4), the filters of the collections (A2, A3), the summary of a session
(A5), the versions of a memory (A6) and the health of the queue (A9). Every read asks the resolver (`_require`, `_global_admin`) in the transaction that reads."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from typing import Annotated, Literal
import uuid

from fastapi import Depends, Query
from pydantic import AwareDatetime, Field

from . import models as m
from .errors import Forbidden, NotFound
from .portal_store import JOB_STATES, VALIDATION_STATUSES
from .store_auth import rotated_keys
from .store_graph import document_ids, tag_names


# ---- A2 and A3: the optional parameters each collection of the portal gains. Without them the answer is the one of before. ----
async def recent_filters(
        order: Annotated[Literal['recent'] | None, Query(description='`recent`: the newest first, by `(date, id)`, with a cursor of its own. Without it the order is by id, as before.')] = None,
        since: Annotated[AwareDatetime | None, Query(description='Only with `order=recent`: from this instant on (included), with timezone.')] = None):
    return {'order': order, 'since': since}


async def validation_filter(
        validation_status: Annotated[Literal['observed', 'unverified', 'validated'] | None, Query(description='Only the memories with this validation status, filtered in the server before the page.')] = None):
    return {'validation_status': validation_status}


async def job_filters(state: Annotated[Literal['pending', 'running', 'succeeded', 'failed', 'unknown'] | None, Query(description='Only the jobs in this state, filtered in the server before the page.')] = None,
                      recent: dict = Depends(recent_filters)):
    return {'state': state, **recent}


async def note_filters(validation: dict = Depends(validation_filter), recent: dict = Depends(recent_filters)):
    return {**validation, **recent}


async def no_filters():
    return {}


COLLECTION_FILTERS = {'notes': note_filters, 'rules': validation_filter, 'jobs': job_filters, 'sessions': recent_filters, 'activity-log': recent_filters, 'history': recent_filters}


def collection_filters(kind):
    """The dependency with the parameters of A2 and A3 of a collection: `{name: value}`, None for the ones that were not sent."""
    return COLLECTION_FILTERS.get(kind, no_filters)


# ---- A1 with A4: what happened, what needs me, what is broken ----
# The counts are bounded, so the answer costs the same in a project of a thousand memories and in one of a million (T-02: counting a whole project took 1.2 s). A count that stops says so.
OVERVIEW_PROJECTS = 100  # as many as `GET /v1/projects` lists
JOBS_CAP = 500  # jobs counted per project and state; from here on the count means «this many or more»
MEMORY_WINDOW, MEMORY_BUDGET = 5000, 20_000  # the newest live memories counted per project, and in the whole answer (shared among its projects)
EVENT_WINDOW, EVENT_BUDGET = 2000, 10_000  # the same for the events since `since`
WORK_ITEMS = 10  # entries of work shown per project (the counts are of all of them)
OVERVIEW_AGENTS = 20  # agents shown per project
ATTENTION_PER_KIND = 20
DEFAULT_SINCE = timedelta(hours=24)
TOKEN_EXPIRING, TOKEN_UNUSED = timedelta(days=7), timedelta(days=45)
EVENT_TYPES = ('note', 'summary', 'learning', 'correction', 'session_start', 'session_end', 'delete')

# One statement for every project (an index scan per project and state, never a statement per project). The jobs: index `jobs_state_created`.
JOBS_SQL = """SELECT p.id AS project_id,s.state,n.n,n.oldest FROM unnest(%s::text[]) AS p(id) CROSS JOIN unnest(%s::text[]) AS s(state)
    CROSS JOIN LATERAL (SELECT count(*) AS n,min(b.created_at) AS oldest FROM (
        SELECT j.created_at FROM memory.jobs j WHERE j.project_id=p.id AND j.state=s.state ORDER BY j.created_at,j.id LIMIT %s) b) n"""
# The newest live memories of each project: index `memory_items_occurred`.
MEMORIES_SQL = """SELECT p.id AS project_id,w.status,w.is_rule,count(*) FILTER (WHERE w.place<=%s) AS n,count(*) FILTER (WHERE w.place<=%s AND w.has_facts) AS with_facts,bool_or(w.place>%s) AS more
    FROM unnest(%s::text[]) AS p(id) CROSS JOIN LATERAL (
        SELECT COALESCE(i.payload->>'validation_status','observed') AS status,COALESCE((i.payload->'tags') ? 'kairos:rule',false) AS is_rule,i.payload->'facts'->0 IS NOT NULL AS has_facts,i.place FROM (
            SELECT m.payload,row_number() OVER (ORDER BY m.occurred_at DESC,m.id DESC) AS place FROM memory.memory_items m
            WHERE m.project_id=p.id AND NOT m.deleted AND m.superseded_by IS NULL ORDER BY m.occurred_at DESC,m.id DESC LIMIT %s) i) w
    GROUP BY p.id,w.status,w.is_rule"""
# The newest events since `since`, by agent: index `memory_events_activity`.
EVENTS_SQL = """SELECT p.id AS project_id,w.agent_id,count(*) FILTER (WHERE w.place<=%s) AS events,count(DISTINCT w.session_id) FILTER (WHERE w.place<=%s) AS sessions,max(w.created_at) AS last_at,
        array_agg(w.event_type) FILTER (WHERE w.place<=%s) AS types,bool_or(w.place>%s) AS more
    FROM unnest(%s::text[]) AS p(id) CROSS JOIN LATERAL (
        SELECT COALESCE(e.body->>'agent_id','') AS agent_id,e.body->>'session_id' AS session_id,e.body->>'event_type' AS event_type,e.created_at,e.place FROM (
            SELECT v.body,v.created_at,row_number() OVER (ORDER BY v.created_at DESC,v.id DESC) AS place FROM memory.events v
            WHERE v.project_id=p.id AND v.created_at>=%s ORDER BY v.created_at DESC,v.id DESC LIMIT %s) e) w
    GROUP BY p.id,w.agent_id"""
# The open work of the team and of the caller (never the private lists of anyone else), as `team-work` and `work-state` show it: a closed list hides its tasks.
WORK_SQL = """WITH lists AS (
        SELECT 'team' AS scope,t.project_id,t.name,t.state,t.updated_at FROM memory.team_work_lists t WHERE t.project_id=ANY(%s) AND t.archived_at IS NULL
        UNION ALL
        SELECT 'own',a.project_id,a.name,a.state,a.updated_at FROM memory.agent_work_lists a WHERE a.project_id=ANY(%s) AND a.actor_id=%s AND a.archived_at IS NULL
    ), entries AS (
        SELECT l.scope,l.project_id,l.name,l.updated_at,e.task,COALESCE(e.fields->>'status'='doing',false) AS doing,COALESCE(e.fields->'needs_input'='true'::jsonb,false) AS needs_input
        FROM lists l CROSS JOIN LATERAL (SELECT NULL::text AS task,l.state->'fields' AS fields UNION ALL SELECT k.key,k.value FROM jsonb_each(l.state->'tasks') k) e
        WHERE COALESCE(l.state->'fields'->>'status','') NOT IN ('done','dropped') AND COALESCE(e.fields->>'status','') NOT IN ('done','dropped')
    ), ranked AS (
        SELECT entries.*,count(*) FILTER (WHERE doing) OVER (PARTITION BY project_id) AS total_doing,count(*) FILTER (WHERE needs_input) OVER (PARTITION BY project_id) AS total_needs_input,
            row_number() OVER (PARTITION BY project_id ORDER BY needs_input DESC,updated_at DESC,name,task NULLS FIRST) AS place
        FROM entries WHERE doing OR needs_input
    ) SELECT * FROM ranked WHERE place<=%s ORDER BY project_id,place"""


def _may(store, c, actor, project_id, permission):
    """Whether the resolver admits the credential: what the route that does the action will answer."""
    try:
        store._require(c, actor, project_id, permission)
    except (Forbidden, NotFound):
        return False
    return True


def _token_attention(store, actor, now, project_ids):
    """A4 (CA-65): the credentials that expire soon or nobody uses, among the ones `GET /v1/keys` shows to the caller. One in the grace of a rotation already has its successor."""
    try:
        keys = store.list_keys(actor)
    except Forbidden:  # a credential that may not list keys sees none
        return []
    found = []
    for key in keys:
        expires, used = (datetime.fromisoformat(key[name]) if key[name] else None for name in ('expires_at', 'last_used_at'))
        if key['revoked_at'] or (expires and expires <= now) or (project_ids and not set(project_ids) & set(key['project_ids'])):
            continue
        shown = {'credential_id': key['id'], 'name': key['name'], 'expires_at': expires, 'last_used_at': used}
        if (used or datetime.fromisoformat(key['created_at'])) <= now-TOKEN_UNUSED:
            found.append({'kind': 'token_unused', 'action': 'revoke', **shown})
        elif expires and expires < now+TOKEN_EXPIRING:
            found.append({'kind': 'token_expiring', 'action': 'rotate', **shown})
    rotated = rotated_keys(store, actor, [alert['credential_id'] for alert in found]) if found else set()
    return sorted((alert for alert in found if alert['credential_id'] not in rotated), key=lambda alert: (alert['expires_at'] or alert['last_used_at'] or now, alert['credential_id']))


def overview(store, actor, project_ids=None, since=None):
    """`GET /v1/overview` (A1, CA-63): per project the credential reads, the jobs by state, the memories and rules by validation status, the open work and the activity by agent since `since`;
    and `attention`, only with what the caller can act on. The number of statements does not depend on the number of projects."""
    now = datetime.now(timezone.utc)
    since = since or now-DEFAULT_SINCE
    alerts = {kind: [] for kind in ('jobs_failed', 'token_expiring', 'capture_off', 'facts_off', 'token_unused')}  # the order they are shown in
    with store.transaction() as c:
        visible = {row['id']: row for row in store._visible_projects(c, actor)}
        for project_id in project_ids or ():
            store._require(c, actor, project_id, 'read')
        readable = [project_id for project_id in visible if (not project_ids or project_id in project_ids) and _may(store, c, actor, project_id, 'read')]
        ids = readable[:OVERVIEW_PROJECTS]
        found = {project_id: {'project_id': project_id, 'title': visible[project_id]['title'], 'capture_mode': visible[project_id]['policy'].get('capture_mode', 'off'),
                              'temporal_projection': bool(visible[project_id]['policy'].get('temporal_projection')),
                              'jobs': {'counts': dict.fromkeys(JOB_STATES, 0), 'capped': [], 'oldest_pending_at': None},
                              'memories': {'counts': dict.fromkeys(VALIDATION_STATUSES, 0), 'rules': dict.fromkeys(VALIDATION_STATUSES, 0), 'truncated': False},
                              'work': {'needs_input': 0, 'doing': 0, 'items': []}, 'activity': {'agents': [], 'truncated': False}} for project_id in ids}
        if ids:
            c.execute('SET LOCAL jit=off')  # the estimates of many projects would compile for longer than the bounded reads take
            for row in c.execute(JOBS_SQL, (ids, list(JOB_STATES), JOBS_CAP+1)):
                jobs = found[row['project_id']]['jobs']
                jobs['counts'][row['state']] = min(row['n'], JOBS_CAP)
                if row['n'] > JOBS_CAP:
                    jobs['capped'].append(row['state'])
                if row['state'] == 'pending':
                    jobs['oldest_pending_at'] = row['oldest']
            with_facts, window = Counter(), max(1, min(MEMORY_WINDOW, MEMORY_BUDGET//len(ids)))
            for row in c.execute(MEMORIES_SQL, (window, window, window, ids, window+1)):
                memories = found[row['project_id']]['memories']
                for counts in (memories['counts'], memories['rules']) if row['is_rule'] else (memories['counts'],):
                    counts[row['status']] = counts.get(row['status'], 0)+row['n']
                memories['truncated'] |= row['more']
                with_facts[row['project_id']] += row['with_facts']
            window = max(1, min(EVENT_WINDOW, EVENT_BUDGET//len(ids)))
            for row in c.execute(EVENTS_SQL, (window, window, window, window, ids, since, window+1)):
                activity = found[row['project_id']]['activity']
                activity['truncated'] |= row['more']
                if row['events']:
                    activity['agents'].append({'agent_id': row['agent_id'], 'events': row['events'], 'sessions': row['sessions'], 'last_at': row['last_at'],
                                               'by_type': dict(sorted(Counter(name for name in row['types'] if name in EVENT_TYPES).items()))})
            for row in c.execute(WORK_SQL, (ids, ids, actor['id'], WORK_ITEMS)):
                work = found[row['project_id']]['work']
                work.update(needs_input=row['total_needs_input'], doing=row['total_doing'])
                work['items'].append({name: row[column] for name, column in (('scope', 'scope'), ('list', 'name'), ('task', 'task'), ('needs_input', 'needs_input'), ('updated_at', 'updated_at'))})
        for project_id, project in found.items():
            agents = project['activity']['agents']
            agents.sort(key=lambda agent: (-agent['events'], agent['agent_id']))
            project['activity']['truncated'] |= len(agents) > OVERVIEW_AGENTS
            del agents[OVERVIEW_AGENTS:]
            if project['jobs']['counts']['failed']:
                alerts['jobs_failed'].append({'kind': 'jobs_failed', 'project_id': project_id, 'count': project['jobs']['counts']['failed'],
                                              'action': 'retry' if _may(store, c, actor, project_id, 'write') else 'review'})
            if _may(store, c, actor, project_id, 'admin'):  # who can turn them on; for anyone else they are fields of the project, not something to do
                if project['capture_mode'] == 'off':
                    alerts['capture_off'].append({'kind': 'capture_off', 'project_id': project_id, 'action': 'enable'})
                if not project['temporal_projection']:
                    alerts['facts_off'].append({'kind': 'facts_off', 'project_id': project_id, 'count': with_facts[project_id], 'action': 'enable'})
    for alert in _token_attention(store, actor, now, project_ids):
        alerts[alert['kind']].append(alert)
    return {'since': since, 'generated_at': now, 'projects': list(found.values()), 'projects_truncated': len(readable) > len(ids),
            'attention': [alert for kind in alerts.values() for alert in kind[:ATTENTION_PER_KIND]],
            'attention_more': {name: len(kind)-ATTENTION_PER_KIND for name, kind in alerts.items() if len(kind) > ATTENTION_PER_KIND}}


# ---- A5: what a session left ----
SESSION_WINDOW = 2000  # the newest live memories of the session that are read
SESSION_MEMORIES = 50  # and the ones shown
SESSION_LISTED = 100  # tasks and documents shown
TOOL_EVENTS = ('PostToolUse', 'PostToolUseFailure')  # the ones `GET /v1/tool-uses` counts
TOOL_CONTENT = 4000  # characters: a summary capture is far below; the content of a full one is not read here
TAG_KINDS = {'iniciativa': 'initiative', 'tarea': 'task', 'artefacto': 'artifact'}
# `item_versions` holds the event of each version (its primary key), so the hook of the capture needs no scan of `events`.
SESSION_SQL = """SELECT i.id,i.version,i.event_type,i.occurred_at,f.title,f.category,COALESCE(f.validation_status,'observed') AS validation_status,f.tags,f.evidence,v.hook,
        CASE WHEN v.hook=ANY(%s) AND char_length(f.content)<=%s THEN f.content END AS tool_content
    FROM (SELECT m.* FROM memory.memory_items m WHERE m.project_id=%s AND m.session_id=%s AND NOT m.deleted AND m.superseded_by IS NULL ORDER BY m.occurred_at DESC,m.id DESC LIMIT %s) i
    CROSS JOIN LATERAL jsonb_to_record(i.payload) AS f(title text,category text,validation_status text,tags jsonb,evidence jsonb,content text)
    LEFT JOIN LATERAL (SELECT x.body->'capture'->>'hook_event' AS hook FROM memory.item_versions x WHERE x.project_id=i.project_id AND x.item_id=i.id AND x.version=i.version) v ON true
    ORDER BY i.occurred_at DESC,i.id DESC"""


def _tool_use(row, tags):
    """(tool, failed) of a technical capture: from its JSON when it is short, else from its tag."""
    try:
        summary = json.loads(row['tool_content'] or '')
    except ValueError:
        summary = None
    summary = summary if isinstance(summary, dict) else {}
    tool = summary.get('tool') or next((tag.removeprefix('tool:') for tag in tags if tag.startswith('tool:')), 'unknown')
    return str(tool)[:200], row['hook'] == 'PostToolUseFailure' or summary.get('status') == 'failed' or (row['title'] or '').endswith(': failed')


def session_summary(store, actor, project_id, session_id):
    """`GET /v1/sessions/{id}/summary` (A5, CA-65): the memories of the session, its tool uses added up, the initiatives, tasks and artifacts its tags name and the documents its memories cite."""
    if '\x00' in session_id:
        raise NotFound()
    with store.transaction() as c:
        store._require(c, actor, project_id, 'read')
        session = c.execute('SELECT id,agent_id,started_at,ended_at FROM memory.sessions WHERE project_id=%s AND id=%s', (project_id, session_id)).fetchone()
        if not session:
            raise NotFound()
        rows = c.execute(SESSION_SQL, (list(TOOL_EVENTS), TOOL_CONTENT, project_id, session_id, SESSION_WINDOW+1)).fetchall()
        truncated, memories, technical = len(rows) > SESSION_WINDOW, [], 0
        uses, failures, touched, cited = Counter(), Counter(), Counter(), Counter()
        for row in rows[:SESSION_WINDOW]:
            tags = [tag for tag in row['tags'] or [] if isinstance(tag, str)]
            if row['hook'] in TOOL_EVENTS:
                tool, failed = _tool_use(row, tags)
                uses[tool] += 1
                failures[tool] += failed
                continue
            if row['category'] == 'agent-activity':  # the lifecycle of the client (a prompt admitted, a turn ended): counted, never listed as knowledge
                technical += 1
                continue
            memories.append({'item_id': row['id'], 'version': row['version'], 'title': row['title'] or '', 'event_type': row['event_type'], 'category': row['category'],
                             'validation_status': row['validation_status'], 'occurred_at': row['occurred_at'], 'ref': f"episodic:{project_id}:{row['id']}:{row['version']}"})
            touched.update({(TAG_KINDS[prefix], name) for prefix, name in tag_names(tags, TAG_KINDS)})
            cited.update(document_ids(project_id, row['evidence']))
        documents = c.execute("SELECT id,version,body->>'title' AS title FROM memory.documents WHERE project_id=%s AND id=ANY(%s) AND NOT deleted ORDER BY id LIMIT %s",
                              (project_id, list(cited), SESSION_LISTED)).fetchall() if cited else []
    return {'project_id': project_id, 'session_id': session['id'], 'agent_id': session['agent_id'], 'started_at': session['started_at'], 'ended_at': session['ended_at'],
            'memories': {'total': len(memories), 'items': memories[:SESSION_MEMORIES]}, 'technical_events': technical,
            'tools': [{'tool': tool, 'uses': count, 'failures': failures[tool]} for tool, count in sorted(uses.items(), key=lambda pair: (-pair[1], pair[0]))],
            'touched': [{'kind': kind, 'name': name, 'memories': count} for (kind, name), count in sorted(touched.items(), key=lambda pair: (-pair[1], pair[0]))][:SESSION_LISTED],
            'documents': [{'document_id': row['id'], 'version': row['version'], 'title': row['title'] or '', 'ref': f"documental:{project_id}:{row['id']}:{row['version']}", 'memories': cited[row['id']]} for row in documents],
            'truncated': truncated}


# ---- A6: the versions of a memory ----
VERSIONS_BYTES = 240_000  # of titles and contents in one answer, as the other bounded reads
CHAIN_DEPTH, CHAIN_ITEMS = 20, 50
# Both directions through `superseded_by`: the ones that replaced this memory (primary key) and the ones it replaced (index `memory_items_superseded`). The path stops a cycle, which two corrections
# of each other can make.
CHAIN_SQL = """WITH RECURSIVE newer AS (
        SELECT i.id,i.superseded_by,0 AS depth,ARRAY[i.id] AS path FROM memory.memory_items i WHERE i.project_id=%(project)s AND i.id=%(item)s
        UNION ALL
        SELECT i.id,i.superseded_by,n.depth+1,n.path||i.id FROM newer n JOIN memory.memory_items i ON i.project_id=%(project)s AND i.id=n.superseded_by
        WHERE NOT i.deleted AND n.depth<%(depth)s AND NOT i.id=ANY(n.path)
    ), older AS (
        SELECT i.id,0 AS depth,ARRAY[i.id] AS path FROM memory.memory_items i WHERE i.project_id=%(project)s AND i.id=%(item)s
        UNION ALL
        SELECT i.id,o.depth-1,o.path||i.id FROM older o JOIN memory.memory_items i ON i.project_id=%(project)s AND i.superseded_by=o.id
        WHERE NOT i.deleted AND o.depth>-%(depth)s AND NOT i.id=ANY(o.path)
    ), chain AS (SELECT DISTINCT ON (id) id,depth FROM (SELECT id,depth FROM newer WHERE depth>0 UNION ALL SELECT id,depth FROM older WHERE depth<0) b ORDER BY id,abs(depth))
    SELECT i.id,i.version,i.event_type,i.occurred_at,i.agent_id,i.payload->>'title' AS title,COALESCE(i.payload->>'validation_status','observed') AS validation_status,k.depth
    FROM (SELECT * FROM chain ORDER BY abs(depth),id LIMIT %(items)s) k JOIN memory.memory_items i ON i.project_id=%(project)s AND i.id=k.id ORDER BY k.depth DESC,i.occurred_at DESC,i.id"""


def note_versions(store, actor, project_id, item_id, limit=20, before=None):
    """`GET /v1/notes/{id}/versions` (A6, CA-65): the versions of a live memory, the newest first, and the memories it replaced or that replaced it."""
    if '\x00' in item_id:
        raise NotFound()
    with store.transaction() as c:
        store._require(c, actor, project_id, 'read')
        current = c.execute('SELECT version,superseded_by FROM memory.memory_items WHERE project_id=%s AND id=%s AND NOT deleted', (project_id, item_id)).fetchone()
        if not current:
            raise NotFound()
        rows = c.execute('SELECT version,canonical_hash,body FROM memory.item_versions WHERE project_id=%s AND item_id=%s AND version<%s ORDER BY version DESC LIMIT %s',
                         (project_id, item_id, before or 2147483647, limit+1)).fetchall()
        chain = c.execute(CHAIN_SQL, {'project': project_id, 'item': item_id, 'depth': CHAIN_DEPTH, 'items': CHAIN_ITEMS}).fetchall()
    versions, size = [], 0
    for row in rows[:limit]:
        body, payload = row['body'], row['body'].get('payload', {})
        size += len(payload.get('title', '').encode())+len(payload.get('content', '').encode())
        if versions and size > VERSIONS_BYTES:
            break
        versions.append({'version': row['version'], 'current': row['version'] == current['version'], 'event_type': body['event_type'], 'agent_id': body['agent_id'], 'session_id': body['session_id'],
                         'occurred_at': body['occurred_at'], 'title': payload.get('title', ''), 'content': payload.get('content', ''), 'category': payload.get('category'),
                         'tags': payload.get('tags') or [], 'validation_status': payload.get('validation_status') or 'observed', 'canonical_hash': row['canonical_hash']})
    return {'project_id': project_id, 'item_id': item_id, 'superseded_by': current['superseded_by'], 'versions': versions, 'has_more': len(rows) > len(versions),
            'chain': [{'item_id': row['id'], 'version': row['version'], 'title': row['title'] or '', 'event_type': row['event_type'], 'agent_id': row['agent_id'], 'occurred_at': row['occurred_at'],
                       'validation_status': row['validation_status'], 'relation': 'newer' if row['depth'] > 0 else 'older', 'distance': abs(row['depth']),
                       'ref': f"episodic:{project_id}:{row['id']}:{row['version']}"} for row in chain]}


# ---- A9: the health of the queue ----
QUEUE_WORKERS = 100
QUEUE_SQL = "SELECT state,destination,count(*) AS n,min(created_at) FILTER (WHERE state<>'running') AS oldest FROM memory.jobs WHERE state IN ('pending','running','unknown') GROUP BY state,destination"
QUEUE_FAILED_SQL = "SELECT destination,error_code,count(*) AS n FROM memory.jobs WHERE state='failed' GROUP BY destination,error_code ORDER BY n DESC,destination,error_code LIMIT 50"
QUEUE_WORKERS_SQL = "SELECT worker_id,count(*) AS running,max(lease_until) AS lease_until FROM memory.jobs WHERE state='running' GROUP BY worker_id ORDER BY lease_until DESC NULLS LAST,worker_id LIMIT %s"


def queue_health(store, actor):
    """`GET /v1/queue` (A9, CA-65): only for the global administrator. A worker is seen through the leases of the jobs it runs: an idle one leaves no trace in the database (its heartbeat is a
    file of its container, which its healthcheck reads), and the answer says so."""
    now = datetime.now(timezone.utc)
    with store.transaction() as c:
        store._global_admin(c, actor)
        live = c.execute(QUEUE_SQL).fetchall()
        failed = c.execute(QUEUE_FAILED_SQL).fetchall()
        workers = c.execute(QUEUE_WORKERS_SQL, (QUEUE_WORKERS,)).fetchall()
    return {'generated_at': now, 'depth': [{'state': row['state'], 'destination': row['destination'], 'count': row['n']} for row in sorted(live, key=lambda row: (row['state'], row['destination']))],
            'oldest_pending_at': min((row['oldest'] for row in live if row['oldest']), default=None),
            'failed': [{'destination': row['destination'], 'error_code': row['error_code'], 'count': row['n']} for row in failed],
            'workers': [{'worker_id': row['worker_id'], 'running': row['running'], 'lease_until': row['lease_until'], 'lease_expired': row['lease_until'] is None or row['lease_until'] <= now} for row in workers],
            'idle_workers_visible': False}


PROJECT_ID = Annotated[str, Query(max_length=64, pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]


def add_overview_routes(app, store, identity):
    """The routes of A1, A5, A6 and A9 on the application, with the credential dependency of the rest."""
    refused = {401: {'model': m.Error, 'description': 'No credential, or one that is revoked, expired or of a disabled user'}}
    unknown = {**refused, 403: {'model': m.Error, 'description': 'The credential does not read this project'}}

    @app.get('/v1/overview', operation_id='kairos_overview', response_model=m.Overview, response_model_exclude_none=True,
             responses={**unknown, 404: {'model': m.Error, 'description': 'A project asked for that this credential does not see'}})
    def get_overview(project_id: Annotated[list[Annotated[str, Field(pattern='^[a-z0-9][a-z0-9_-]{0,63}$')]] | None, Query(max_length=20, description='Repeatable. Without it, every project the credential reads.')] = None,
                     since: Annotated[AwareDatetime | None, Query(description='Start of `activity`, with timezone; the last 24 hours without it.')] = None, actor=Depends(identity)):
        return overview(store, actor, project_id, since)

    # `{session_id:path}`: the id of a session is free text and may hold `/`
    @app.get('/v1/sessions/{session_id:path}/summary', operation_id='kairos_session_summary', response_model=m.SessionSummary,
             responses={**unknown, 404: {'model': m.Error, 'description': 'No such project for this credential, or no such session in it'}})
    def get_session_summary(session_id: str, project_id: PROJECT_ID, actor=Depends(identity)):
        return session_summary(store, actor, project_id, session_id)

    @app.get('/v1/notes/{item_id}/versions', operation_id='kairos_note_versions', response_model=m.NoteVersions,
             responses={**unknown, 404: {'model': m.Error, 'description': 'No such project for this credential, or no such live memory in it'}})
    def get_note_versions(item_id: str, project_id: PROJECT_ID, limit: Annotated[int, Query(ge=1, le=100)] = 20,
                          before: Annotated[int | None, Query(ge=1, le=2147483647, description='Only the versions below this one: the next page after the last `version` received.')] = None, actor=Depends(identity)):
        try:
            item_id = str(uuid.UUID(item_id))
        except ValueError:
            pass  # not found, as in the other routes
        return note_versions(store, actor, project_id, item_id, limit, before)

    @app.get('/v1/queue', operation_id='kairos_queue', response_model=m.QueueHealth,
             responses={**refused, 403: {'model': m.Error, 'description': 'Only the global administrator, with a session; never a key'}})
    def get_queue(actor=Depends(identity)):
        return queue_health(store, actor)
