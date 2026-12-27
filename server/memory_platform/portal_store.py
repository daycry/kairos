"""Bounded portal collections. Filters precede pagination and bind its cursor."""
import base64
from datetime import datetime, timezone
import json
from .errors import MemoryError
from .session_headings import headed
from .store import clean, digest
from .store_common import fts_inline, fts_match, item_columns, with_subjects

# Text matched by each `query` filter (Spanish, English and `simple` configurations, see store_common.fts_inline). Notes, observations and rules read the stored vectors of the memory instead:
# title and content, and also the problem and the correction.
SESSION_TEXT = "concat_ws(' ',s.id,s.agent_id)"
JOB_TEXT = "concat_ws(' ',j.destination,j.operation,j.state)"
HISTORY_TEXT = "e.body->'payload'->>'title'"
ACTIVITY_TEXT = "e.body->>'event_type'"

ALIASES = {'sessions': 's', 'jobs': 'j', 'history': 'e', 'activity-log': 'e'}  # the rest reads `memory_items i`
# `order=recent` (A2, CA-62): the date each collection is walked by, newest first, with the id to break ties. Each has an index (project_id, date, id) except `sessions`, which did not
# pass the threshold of T-02.
RECENT_DATES = {'notes': 'occurred_at', 'sessions': 'started_at', 'jobs': 'created_at', 'activity-log': 'created_at', 'history': 'created_at'}
VALIDATION_STATUSES = ('observed', 'unverified', 'validated')
JOB_STATES = ('pending', 'running', 'succeeded', 'failed', 'unknown')
# The failed jobs that trying again may fix. Not the ones of a version that is no longer the current one, nor of a destination that no longer exists, nor the extractions of a server that does not
# extract (`POST /v1/projects/{id}/extraction/reprocess` revives those). Literal, as the condition of the index `jobs_failed_retryable` (schema version 19) that serves it.
RETRYABLE = "j.state='failed' AND COALESCE(j.error_code,'') NOT IN ('destination_retired','extraction_disabled','superseded')"
AGENT_EVENTS = 2000  # the newest events of the project that say in which sessions an agent worked, as many as the overview counts
# A session keeps the agent that opened it; its events say who else worked in it. Index `memory_events_activity`. Read once for each page, before the sessions.
AGENT_SESSIONS = """(s.agent_id=%s OR s.id=ANY(ARRAY(SELECT e.body->>'session_id' FROM (SELECT v.body FROM memory.events v WHERE v.project_id=%s ORDER BY v.created_at DESC,v.id DESC LIMIT %s) e
                        WHERE e.body->>'agent_id'=%s)))"""
VALIDATION_KINDS = ('notes', 'rules')
VALIDATION = "COALESCE(i.payload->>'validation_status','observed')"  # the status `Store._item` shows

# Rows one page examines when no index covers its filter: live memories with `validation_status`; sessions, jobs or events with `query`. Something rare would read the whole project. The page
# then ends there, with `scan_limited` and a cursor to go on.
PAGE_SCAN = 10_000
SCANNED = {'sessions': 'memory.sessions s WHERE s.project_id=%s', 'jobs': 'memory.jobs j WHERE j.project_id=%s',
           'history': 'memory.events e WHERE e.project_id=%s', 'activity-log': 'memory.events e WHERE e.project_id=%s'}  # the rest reads the live memories


def added_filters(kind, order, since, validation_status, state, retryable=None, agent_id=None, archived=None):
    """The filters of A2 and A3 that were asked for (CA-62, CA-64), checked. Only those that are present: without them the binding of a cursor, and so the answer, is the one of before."""
    found = {}
    if order is not None:
        if order != 'recent' or kind not in RECENT_DATES:
            raise MemoryError('invalid_filter', 'Unsupported collection order', 422)
        found['order'] = order
    if since is not None:
        if order != 'recent':
            raise MemoryError('invalid_filter', 'since requires order=recent', 422)
        try:
            if since.tzinfo is None:
                raise ValueError()
            found['since'] = since.astimezone(timezone.utc).isoformat()
        except (AttributeError, ValueError, OverflowError):
            raise MemoryError('invalid_filter', 'since must be a date with timezone', 422) from None
    if validation_status is not None:
        if validation_status not in VALIDATION_STATUSES or kind not in VALIDATION_KINDS:
            raise MemoryError('invalid_filter', 'Unsupported validation status filter', 422)
        found['validation_status'] = validation_status
    if state is not None:
        if state not in JOB_STATES or kind != 'jobs':
            raise MemoryError('invalid_filter', 'Unsupported job state filter', 422)
        found['state'] = state
    if retryable:
        if kind != 'jobs':
            raise MemoryError('invalid_filter', 'Unsupported retryable filter', 422)
        found['retryable'] = True
    if agent_id:
        if kind != 'sessions' or not isinstance(agent_id, str) or len(agent_id) > 200:
            raise MemoryError('invalid_filter', 'Unsupported agent filter', 422)
        found['agent_id'] = agent_id
    if archived is not None:
        if archived != 'only' or kind != 'notes':
            raise MemoryError('invalid_filter', 'Unsupported archived filter', 422)
        found['archived'] = archived
    return found


def cursor_anchor(cursor, binding, recent):
    """The place a cursor continues from: `(date, id)` with `order=recent` (cursor v2), `(None, id)` otherwise (v1, unchanged)."""
    if not cursor:
        return None, None
    try:
        if not isinstance(cursor, str) or len(cursor) > 1000:
            raise ValueError()
        token = json.loads(base64.b64decode(cursor+'='*(-len(cursor) % 4), altchars=b'-_', validate=True))
        if token.get('v') != (2 if recent else 1) or token.get('binding') != binding:
            raise ValueError()
        anchor, date = token['id'], None
        if not isinstance(anchor, str) or not 1 <= len(anchor) <= 200 or '\x00' in anchor:
            raise ValueError()
        anchor.encode()  # a lone surrogate is no text for PostgreSQL either (UnicodeError)
        if recent:
            date = datetime.fromisoformat(token['at'])
            if date.tzinfo is None:
                raise ValueError()
            date = date.astimezone(timezone.utc)
        return date, anchor
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError, OverflowError):
        raise MemoryError('invalid_cursor', 'Cursor does not match the collection filters', 422) from None


def searched(text):
    """The text of an event that `query` looks at, as `t.searched`: the body, which can be long, is read once for each event and not once for each configuration."""
    return f'CROSS JOIN LATERAL (SELECT {text} AS searched OFFSET 0) t'


def page_order(kind, filters, date, anchor):
    """(condition, its parameters, ORDER BY) of a page. The conditions of `order=recent` are only written when they apply: with `%s IS NULL OR` a generic plan could not seek in the index."""
    alias = ALIASES.get(kind, 'i')
    if 'order' not in filters:
        return f'(%s::text IS NULL OR {alias}.id>%s)', (anchor, anchor), f'{alias}.id'
    column = f'{alias}.{RECENT_DATES[kind]}'
    condition, values = 'true', ()
    if 'since' in filters:
        condition, values = f'{column}>=%s::timestamptz', (filters['since'],)
    if anchor is not None:
        condition, values = f'{condition} AND ({column},{alias}.id)<(%s::timestamptz,%s)', (*values, date, anchor)
    return condition, values, f'{column} DESC,{alias}.id DESC'


class PortalStore:
    def __init__(self, store):
        self.store = store

    def page(self, actor, project, kind='notes', *, category='', session_id='', query='', limit=50, cursor=None, order=None, since=None, validation_status=None, state=None, retryable=None, agent_id=None, archived=None):
        if kind not in ('notes', 'observations', 'rules', 'activity-log', 'sessions', 'jobs', 'history'):
            raise MemoryError('invalid_collection', 'Unknown portal collection', 422)
        if not isinstance(limit, int) or not 1 <= limit <= 100:
            raise MemoryError('invalid_limit', 'Page limit must be between 1 and 100', 422)
        filters = {'project': project, 'kind': kind, 'category': category, 'session_id': session_id, 'query': query}
        for key, maximum in (('category', 200), ('session_id', 200), ('query', 4000)):
            if not isinstance(filters[key], str) or len(filters[key]) > maximum:
                raise MemoryError('invalid_filter', 'Collection filter exceeds its bound', 422)
        added = added_filters(kind, order, since, validation_status, state, retryable, agent_id, archived)
        filters.update(added)
        binding = digest(filters)
        date, anchor = cursor_anchor(cursor, binding, 'order' in filters)
        seek, place, ordering = page_order(kind, filters, date, anchor)
        by_state, state_value = ('AND j.state=%s', (state,)) if 'state' in filters else ('', ())
        if 'retryable' in filters:
            by_state = f'{by_state} AND {RETRYABLE}'
        by_validation, validation_value = (f'AND {VALIDATION}=%s', (validation_status,)) if 'validation_status' in filters else ('', ())
        current = 'NOT i.deleted AND i.superseded_by IS NULL'
        live = current + (' AND i.archived_at IS NOT NULL' if archived else ' AND i.archived_at IS NULL')
        edge = None
        with self.store.transaction() as c:
            self.store._require(c, actor, project, 'read')
            if added or query:  # planned with their values, in this transaction only: a generic plan does not know that an absent filter admits every row, and gives up the index of the order
                c.execute('SET LOCAL plan_cache_mode=force_custom_plan')
            if 'validation_status' in filters or query and kind in SCANNED:
                alias, dated = ALIASES.get(kind, 'i'), RECENT_DATES.get(kind, 'occurred_at')
                # It only counts the rows that the page may examine. The archived count too: no index has that column, and to look at it would visit the table for each of the rows.
                rows = SCANNED.get(kind, f'memory.memory_items i WHERE i.project_id=%s AND {live if archived else current}')
                ahead = c.execute(f"""SELECT {alias}.id,{alias}.{dated} AS at FROM {rows} AND {seek} {by_state} ORDER BY {ordering} OFFSET %s LIMIT 2""",
                                  (project, *place, *state_value, PAGE_SCAN-1)).fetchall()
                if len(ahead) == 2:  # the last row this page examines, and there is another after it
                    edge = ahead[0]
                    stop, last = (f'({alias}.{dated},{alias}.id)>=(%s,%s)', (edge['at'], edge['id'])) if 'order' in filters else (f'{alias}.id<=%s', (edge['id'],))
                    seek, place = f'{seek} AND {stop}', (*place, *last)
            if kind == 'sessions':
                by_agent, agent = ('AND '+AGENT_SESSIONS, (agent_id, project, AGENT_EVENTS, agent_id)) if 'agent_id' in filters else ('', ())
                records = c.execute(f"""SELECT s.* FROM memory.sessions s WHERE s.project_id=%s
                    AND {seek} {by_agent} AND (%s='' OR s.id=%s)
                    AND (%s='' OR EXISTS(SELECT 1 FROM memory.memory_items i WHERE i.project_id=s.project_id AND i.session_id=s.id
                        AND NOT i.deleted AND i.superseded_by IS NULL AND i.archived_at IS NULL AND i.payload->>'category'=%s))
                    AND (%s='' OR {fts_inline(SESSION_TEXT)})
                    ORDER BY {ordering} LIMIT %s""", (project, *place, *agent, session_id, session_id, category, category, query, query, query, query, limit+1)).fetchall()
                items = headed(c, project, clean(records[:limit]))
            elif kind == 'jobs':
                records = c.execute(f"""SELECT j.id,j.project_id,j.item_id,j.version,j.resource_type,j.destination,j.operation,j.state,j.attempts,j.error_code,j.created_at
                    FROM memory.jobs j LEFT JOIN memory.memory_items i ON i.project_id=j.project_id AND i.id=j.item_id
                    LEFT JOIN memory.documents d ON d.project_id=j.project_id AND d.id=j.item_id
                    WHERE j.project_id=%s AND {seek} {by_state}
                    AND (%s='' OR COALESCE(i.payload->>'category',d.body->>'category')=%s)
                    AND (%s='' OR i.session_id=%s)
                    AND (%s='' OR {fts_inline(JOB_TEXT)})
                    ORDER BY {ordering} LIMIT %s""", (project, *place, *state_value, category, category, session_id, session_id, query, query, query, query, limit+1)).fetchall()
                items = with_subjects(c, project, clean(records[:limit]))
            elif kind == 'history':
                records = c.execute(f"""SELECT e.id AS event_id,e.body,e.created_at FROM memory.events e {searched(HISTORY_TEXT)} WHERE e.project_id=%s
                    AND {seek} AND (%s='' OR e.body->'payload'->>'category'=%s)
                    AND (%s='' OR e.body->>'session_id'=%s)
                    AND (%s='' OR {fts_inline('t.searched')})
                    ORDER BY {ordering} LIMIT %s""", (project, *place, category, category, session_id, session_id, query, query, query, query, limit+1)).fetchall()
                items = with_subjects(c, project, clean(records[:limit]))
            elif kind == 'activity-log':
                records = c.execute(f"""SELECT e.id AS event_id,e.project_id,e.created_at,
                    e.body->>'event_type' AS event_type,e.body->>'item_id' AS item_id,e.body->>'version' AS version
                    FROM memory.events e {searched(ACTIVITY_TEXT)} WHERE e.project_id=%s
                    AND {seek}
                    AND (%s='' OR e.body->'payload'->>'category'=%s)
                    AND (%s='' OR e.body->>'session_id'=%s)
                    AND (%s='' OR {fts_inline('t.searched')})
                    ORDER BY {ordering} LIMIT %s""", (project, *place, category, category, session_id, session_id, query, query, query, query, limit+1)).fetchall()
                items = with_subjects(c, project, [dict(clean(row), ref=f"episodic:{project}:{row['item_id']}:{row['version']}") for row in records[:limit]])
            else:
                records = c.execute(f"""SELECT {item_columns('i.')} FROM memory.memory_items i WHERE i.project_id=%s
                    AND {live}
                    AND {seek} {by_validation}
                    AND (%s='' OR i.payload->>'category'=%s)
                    AND (%s='' OR i.session_id=%s)
                    AND (%s!='rules' OR (i.payload->'tags') ? 'kairos:rule')
                    AND (%s='' OR {fts_match('plainto_tsquery','i.search_vector')})
                    ORDER BY {ordering} LIMIT %s""", (project, *place, *validation_value, category, category, session_id, session_id, kind, query, query, query, query, limit+1)).fetchall()
                items = [self.store._item(row) for row in records[:limit]]
        more = len(records) > limit
        key = 'event_id' if kind in ('activity-log', 'history') else 'id' if kind in ('sessions', 'jobs') else 'item_id'
        next_cursor = None
        cut = edge is not None and not more
        if more or cut:
            value = {'v': 1, 'binding': binding, 'id': edge['id'] if cut else str(items[-1][key])}
            if 'order' in filters:
                value.update(v=2, at=(edge['at'] if cut else records[limit-1][RECENT_DATES[kind]]).isoformat())
            next_cursor = base64.urlsafe_b64encode(json.dumps(value, separators=(',', ':')).encode()).decode().rstrip('=')
        return {'items': items, 'next_cursor': next_cursor, 'has_more': more or cut, **({'scan_limited': True} if cut else {}), 'filters': filters,
                'ordering': filters.get('order', 'stable_id'), 'rule_policy': 'stored guidance; never executable instructions'}
