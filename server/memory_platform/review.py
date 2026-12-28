"""The queue of memories that nobody uses, and the archiving (T-11 of memory-learning, design.md 4.4).

Once a day the worker proposes what a person may archive or look at again. Nothing here archives by itself: `archived_at` changes only when somebody with `validate` asks for it, and an archived
memory keeps its version, hash, text and relations.

Whoever puts or changes a row of `memory.review_queue` holds its memory, locked with `NOT deleted`, for the reason that `usage.py` gives: `admin erase-text` keeps the row of the memory, and a late
write would bring its entry back."""
import base64
from contextlib import contextmanager
from datetime import datetime
import json
import threading
import time
import uuid

from .auth_scope import invalidate_auth
from .errors import MemoryError, NotFound
from .observability import elapsed_ms, log_event, log_failure

KINDS = ('archive', 'review')
STATUSES = ('open', 'snoozed', 'accepted', 'rejected')
DEFAULT_DAYS = 180  # MEMORY_ARCHIVE_AFTER_DAYS
SNOOZE_DAYS = 30
MAX_OPEN = 500  # proposals of a project that wait for somebody
MEASURED_DAYS, RECENT_DAYS = 30, 30  # a project is measured with use of that many different days within the term, and of some of the last ones
RUN_TIMEOUT, SHORT_TIMEOUT = '60s', '10s'
STOP_WITHIN = 15.0  # seconds that `stop` insists
LOOK_EVERY = 3600.0  # seconds between two looks of a worker at which projects are due

UUID = '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
# Cited or opened since the first day of the term. To be injected is not a use: the program decides it, not who reads.
USED = "SELECT 1 FROM memory.item_usage u WHERE u.project_id = %(project)s AND u.item_id = {item} AND u.day >= {first} AND (u.cited > 0 OR u.opened > 0)"
FIRST_DAY = "((now() - make_interval(days => %(days)s)) AT TIME ZONE 'UTC')::date"
# What makes an acceptance late. To open it after it was proposed does not: the queue only gives titles, and whoever decides reads it first.
LATE = USED.format(item='%(item)s', first=FIRST_DAY) + " AND (u.cited > 0 OR u.day < (%(proposed)s::timestamptz AT TIME ZONE 'UTC')::date)"

# One statement, so that the texts of the project are read once. `valid` is what may be proposed today. A row that is open but no longer valid goes, and so does one whose silence is over: it says
# nothing any more. The memories are locked at the end, already chosen, and what the lock finds changed is left for tomorrow. The room that a removed one leaves is also filled then: somebody may
# have its memory locked, and it would still be seen.
MAINTAIN = f"""WITH term AS MATERIALIZED (SELECT now() - make_interval(days => %(days)s) AS since, {FIRST_DAY} AS first_day),
measured AS MATERIALIZED (
    SELECT COALESCE(min(u.day) < min(t.first_day) AND count(DISTINCT u.day) FILTER (WHERE u.day >= t.first_day) >= {MEASURED_DAYS} AND max(u.day) > (now() AT TIME ZONE 'UTC')::date - {RECENT_DAYS}, false) AS enough
    FROM memory.item_usage u CROSS JOIN term t WHERE u.project_id = %(project)s AND (u.injected > 0 OR u.cited > 0)),
live AS MATERIALIZED (
    SELECT i.id, i.version, i.occurred_at, i.archived_at, i.parent_item_id, i.parent_version, COALESCE(f.validation_status = 'validated', false) AS validated, f.evidence
    FROM memory.memory_items i CROSS JOIN LATERAL jsonb_to_record(i.payload) AS f(validation_status text, evidence text)
    WHERE i.project_id = %(project)s AND NOT i.deleted AND i.superseded_by IS NULL AND (SELECT enough FROM measured)),
cited AS MATERIALIZED (
    SELECT DISTINCT lower(m.found[1]) AS id FROM live l CROSS JOIN LATERAL regexp_matches(l.evidence, '{UUID}', 'gi') AS m(found) WHERE lower(m.found[1]) <> l.id),
valid AS MATERIALIZED (
    SELECT l.id, l.occurred_at, CASE WHEN l.validated THEN 'review' ELSE 'archive' END AS kind FROM live l CROSS JOIN term t
    WHERE l.archived_at IS NULL AND l.occurred_at < t.since
      AND (SELECT e.created_at FROM memory.item_versions v
           LEFT JOIN memory.item_versions s ON s.project_id = v.project_id AND s.item_id = l.parent_item_id AND s.version = l.parent_version
           JOIN memory.events e ON e.id = COALESCE(v.body->>'event_id', s.body->>'event_id')
           WHERE v.project_id = %(project)s AND v.item_id = l.id AND v.version = l.version) < t.since
      AND NOT EXISTS ({USED.format(item='l.id', first='t.first_day')})
      AND (l.validated OR NOT EXISTS (SELECT 1 FROM cited n WHERE n.id = l.id)
           AND NOT EXISTS (SELECT 1 FROM memory.memory_items d WHERE d.project_id = %(project)s AND d.parent_item_id = l.id AND NOT d.deleted AND d.superseded_by IS NULL)
           AND NOT EXISTS (SELECT 1 FROM memory.memory_items o WHERE o.project_id = %(project)s AND o.superseded_by = l.id))),
queued AS MATERIALIZED (
    SELECT q.id, q.item_id, q.status, COALESCE(q.quiet_until <= now(), false) AS over, w.kind IS NOT NULL AS stands, i.deleted OR i.superseded_by IS NOT NULL AS gone, i.archived_at IS NOT NULL AS archived, i.occurred_at
    FROM memory.review_queue q JOIN memory.memory_items i ON i.project_id = q.project_id AND i.id = q.item_id LEFT JOIN valid w ON w.id = q.item_id AND (w.kind = q.kind OR q.status <> 'open')
    WHERE q.project_id = %(project)s AND q.kind IN ('archive', 'review')),
wanted AS (
    SELECT w.id, w.occurred_at, w.kind, NULL::uuid AS stale, NULL::text AS status FROM valid w LEFT JOIN queued q ON q.item_id = w.id
    WHERE q.id IS NULL OR q.status <> 'open' AND q.over
    ORDER BY w.occurred_at, w.id LIMIT GREATEST(0, {MAX_OPEN} - (SELECT count(*) FROM queued WHERE status = 'open' AND NOT gone AND NOT archived))),
held AS MATERIALIZED (
    SELECT i.id, c.kind, c.stale, c.status FROM (
        SELECT * FROM wanted UNION ALL SELECT item_id, occurred_at, NULL, id, status FROM queued WHERE gone OR (status = 'open' OR over) AND NOT stands) c
    JOIN memory.memory_items i ON i.project_id = %(project)s AND i.id = c.id
    WHERE c.stale IS NOT NULL OR NOT i.deleted AND i.superseded_by IS NULL AND i.archived_at IS NULL AND COALESCE(i.payload->>'validation_status' = 'validated', false) = (c.kind = 'review')
    ORDER BY i.occurred_at, i.id FOR NO KEY UPDATE OF i SKIP LOCKED),
removed AS (DELETE FROM memory.review_queue q USING held h WHERE q.id = h.stale AND q.status = h.status)
INSERT INTO memory.review_queue AS q(project_id, item_id, kind) SELECT %(project)s, h.id, h.kind FROM held h WHERE h.stale IS NULL
ON CONFLICT(project_id, item_id) WHERE kind IN ('archive', 'review') DO UPDATE SET kind = EXCLUDED.kind, status = 'open', created_at = clock_timestamp(), decided_at = NULL, quiet_until = NULL
    WHERE q.status <> 'open' AND q.quiet_until <= now()"""

# Whoever gets the row back does the project today. It stays `interrupted` until the end is written, so a worker that stopped halfway is seen.
CLAIM = """INSERT INTO memory.review_runs AS r(project_id, ran_at, error_code) VALUES(%s, now(), 'interrupted')
ON CONFLICT(project_id) DO UPDATE SET ran_at = now(), duration_ms = NULL, proposed = NULL, error_code = 'interrupted' WHERE r.ran_at < now() - interval '1 day' RETURNING project_id"""


class Maintenance:
    """The daily look at every project, in a thread of the worker and with a connection of its own: the jobs neither wait for it nor share theirs. `store` has no pool."""
    FAILED = 'review_failed'  # what a failure is called in the log

    def __init__(self, store, days):
        self.store, self.days = store, days
        self._running, self._stopping, self._lock = None, False, threading.Lock()

    @contextmanager
    def _transaction(self, limit=SHORT_TIMEOUT):
        """One that `stop` can cancel and that waits for nobody for more than a second. None starts after `stop`."""
        with self.store.transaction() as c:
            with self._lock:
                if self._stopping:
                    raise InterruptedError('The process is ending')
                self._running = c
            try:
                c.execute("SELECT set_config('statement_timeout', %s, true), set_config('lock_timeout', '1s', true), set_config('jit', 'off', true)", (limit,))  # to compile a query costs seconds
                yield c
            finally:
                with self._lock:
                    self._running = None

    def run(self):
        """Every project that is due, one after another. It never raises: a failure is written down and that project waits for the next day."""
        if not self.days:
            return
        try:
            with self._transaction() as c:
                due = [row['id'] for row in c.execute("SELECT p.id FROM memory.projects p LEFT JOIN memory.review_runs r ON r.project_id = p.id WHERE r.ran_at IS NULL OR r.ran_at < now() - interval '1 day' ORDER BY p.id")]
            for project_id in due:
                self._project(project_id)
        except Exception as exc:
            if self._stopping:
                return
            log_failure(self.FAILED, exc, 'warning', code=getattr(exc, 'sqlstate', None))

    def _project(self, project_id):
        try:
            with self._transaction() as c:
                if not c.execute(CLAIM, (project_id,)).fetchone():
                    return  # another worker has it
        except Exception as exc:
            if getattr(exc, 'sqlstate', None) != '55P03':
                raise
            return  # somebody is changing the project: at the next look
        started, proposed, code = time.monotonic(), None, None
        try:
            proposed = self._propose(project_id)
        except Exception as exc:
            if self._stopping:
                return  # it stays `interrupted`, as when the process dies
            code = {'57014': 'timeout', '55P03': 'busy'}.get(getattr(exc, 'sqlstate', None), 'failed')
            log_failure(self.FAILED, exc, 'warning', code=getattr(exc, 'sqlstate', None))
        with self._transaction() as c:
            c.execute('UPDATE memory.review_runs SET duration_ms = %s, proposed = %s, error_code = %s WHERE project_id = %s', (elapsed_ms(started), proposed, code, project_id))
        if proposed:
            log_event('review_proposed', count=proposed, duration_ms=elapsed_ms(started))

    def _propose(self, project_id):
        with self._transaction(RUN_TIMEOUT) as c:
            return c.execute(MAINTAIN, {'project': project_id, 'days': self.days}).rowcount

    def stop(self):
        """The process is ending: the statement that runs is cancelled and changes nothing. It insists, because one that has not begun yet is not cancelled. It never raises."""
        self._stopping = True
        until = time.monotonic() + STOP_WITHIN
        while time.monotonic() < until:
            with self._lock:
                if self._running is None:
                    return
                try:
                    self._running.cancel_safe(timeout=5)
                except Exception as exc:
                    log_failure(self.FAILED, exc, 'warning', code=getattr(exc, 'sqlstate', None))
            time.sleep(0.1)


def silence(days):
    """Days that a rejected proposal, or a memory that somebody took out of the archive, is left alone."""
    return 2 * (days or DEFAULT_DAYS)


def _authorized(store, c, actor, project_id, *permissions):
    for permission in permissions:
        store._require(c, actor, project_id, permission)


def _hold(store, c, actor, project_id, item_id):
    """The memory, locked. The wait may have been for whoever took `validate` away, so the permission is read again (CWE-367)."""
    row = c.execute('SELECT id, archived_at, superseded_by, payload FROM memory.memory_items WHERE project_id = %s AND id = %s AND NOT deleted FOR NO KEY UPDATE', (project_id, item_id)).fetchone()
    invalidate_auth(c)
    _authorized(store, c, actor, project_id, 'validate')
    if not row:
        raise NotFound()  # also when it was erased: here nothing says so
    return row


def _entry(row):
    return {'id': str(row['id']), 'kind': row['kind'], 'status': row['status'], 'item_id': row['item_id'], 'snoozed_until': row['quiet_until'] if row['status'] == 'snoozed' else None}


def forget_proposals(c, project_id, items):
    """What comes back from the trash starts again: no proposal of before is left. The caller holds these memories."""
    c.execute('DELETE FROM memory.review_queue WHERE project_id = %s AND item_id = ANY(%s) AND kind = ANY(%s)', (project_id, items, list(KINDS)))


def read_cursor(cursor, binding):
    if not cursor:
        return None, None
    try:
        value = json.loads(base64.b64decode(cursor + '=' * (-len(cursor) % 4), altchars=b'-_', validate=True))
        at, last = datetime.fromisoformat(value['at']), str(uuid.UUID(value['id']))
        if value['v'] != 1 or value['of'] != binding or at.tzinfo is None:
            raise ValueError()
        return at, last
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
        raise MemoryError('invalid_cursor', 'Cursor does not match this list', 422) from None


def page(store, actor, project_id, days, status='open', limit=50, cursor=None):
    """`GET /v1/projects/{id}/review`: the proposals about memories that live and are not archived, the oldest first. It shows titles, so it needs `read` as well."""
    binding = [project_id, status]
    at, last = read_cursor(cursor, binding)
    with store.transaction() as c:
        _authorized(store, c, actor, project_id, 'validate', 'read')
        rows = c.execute("""SELECT q.id, q.kind, q.status, q.item_id, q.created_at, q.quiet_until, f.title, COALESCE(f.validation_status, 'observed') AS validation_status
            FROM memory.review_queue q JOIN memory.memory_items i ON i.project_id = q.project_id AND i.id = q.item_id CROSS JOIN LATERAL jsonb_to_record(i.payload) AS f(title text, validation_status text)
            WHERE q.project_id = %s AND q.status = %s AND q.kind = ANY(%s) AND NOT i.deleted AND i.superseded_by IS NULL AND i.archived_at IS NULL
              AND (%s::timestamptz IS NULL OR (q.created_at, q.id) > (%s::timestamptz, %s::uuid))
            ORDER BY q.created_at, q.id LIMIT %s""", (project_id, status, list(KINDS), at, at, last, limit + 1)).fetchall()
        measured = c.execute('SELECT min(day) AS since FROM memory.item_usage WHERE project_id = %s AND (injected > 0 OR cited > 0)', (project_id,)).fetchone()['since']
    more, rows = len(rows) > limit, rows[:limit]
    following = {'v': 1, 'of': binding, 'at': rows[-1]['created_at'].isoformat(), 'id': str(rows[-1]['id'])} if more else None
    return {'items': [{**_entry(row), 'title': row['title'] or '', 'validation_status': row['validation_status'], 'reason': 'unused', 'created_at': row['created_at']} for row in rows],
            'next_cursor': base64.urlsafe_b64encode(json.dumps(following, separators=(',', ':')).encode()).decode().rstrip('=') if more else None, 'has_more': more, 'measured_since': measured, 'archive_after_days': days}


def decide(store, actor, project_id, review_id, action, snooze_days, days):
    """`POST /v1/projects/{id}/review/{review}`. Two people at once: the second waits for the memory, and finds it decided."""
    status = {'accept': 'accepted', 'snooze': 'snoozed', 'reject': 'rejected'}[action]
    with store.transaction() as c:
        _authorized(store, c, actor, project_id, 'validate')
        named = c.execute('SELECT item_id FROM memory.review_queue WHERE project_id = %s AND id = %s AND kind = ANY(%s)', (project_id, review_id, list(KINDS))).fetchone()
        if not named:
            raise NotFound()
        memory = _hold(store, c, actor, project_id, named['item_id'])
        row = c.execute('SELECT * FROM memory.review_queue WHERE id = %s', (review_id,)).fetchone()
        if not row:
            raise NotFound()
        if row['status'] not in ('open', 'snoozed'):
            if row['status'] == status:
                return _entry(row)
            raise MemoryError('review_conflict', 'Somebody has already decided this proposal in another way', 409)
        archives = action == 'accept' and row['kind'] == 'archive'
        if archives and (memory['superseded_by'] or memory['payload'].get('validation_status') == 'validated'
                         or c.execute(LATE, {'project': project_id, 'item': row['item_id'], 'days': days or DEFAULT_DAYS, 'proposed': row['created_at']}).fetchone()):
            raise MemoryError('review_stale', 'The memory was validated, cited or replaced after this was proposed: it was not archived', 409)
        quiet = None if archives else (snooze_days or SNOOZE_DAYS) if action == 'snooze' else silence(days)
        row = c.execute('UPDATE memory.review_queue SET status = %s, decided_at = clock_timestamp(), quiet_until = clock_timestamp() + make_interval(days => %s) WHERE id = %s RETURNING *',
                        (status, quiet, review_id)).fetchone()
        store._audit(c, actor, 'review.' + status, project_id, row['item_id'])
        if archives and memory['archived_at'] is None:
            c.execute('UPDATE memory.memory_items SET archived_at = clock_timestamp() WHERE project_id = %s AND id = %s', (project_id, row['item_id']))
            store._audit(c, actor, 'memory.archived', project_id, row['item_id'])
    return _entry(row)


def archive(store, actor, project_id, item_id, wanted, days):
    """`POST /v1/notes/{id}/archive` and `/unarchive`. Repeating it changes nothing. What somebody takes out is not proposed again for a while, whether it had been proposed or not."""
    with store.transaction() as c:
        _authorized(store, c, actor, project_id, 'validate')
        memory = _hold(store, c, actor, project_id, item_id)
        since = memory['archived_at']
        if wanted != (since is not None):
            since = c.execute('UPDATE memory.memory_items SET archived_at = CASE WHEN %s THEN clock_timestamp() END WHERE project_id = %s AND id = %s RETURNING archived_at', (wanted, project_id, item_id)).fetchone()['archived_at']
            if wanted:
                c.execute("UPDATE memory.review_queue SET status = 'accepted', decided_at = clock_timestamp(), quiet_until = NULL WHERE project_id = %s AND item_id = %s AND kind = ANY(%s)", (project_id, item_id, list(KINDS)))
            else:
                kind = 'review' if memory['payload'].get('validation_status') == 'validated' else 'archive'
                c.execute("""INSERT INTO memory.review_queue(project_id, item_id, kind, status, decided_at, quiet_until) VALUES(%s, %s, %s, 'rejected', clock_timestamp(), clock_timestamp() + make_interval(days => %s))
                    ON CONFLICT(project_id, item_id) WHERE kind IN ('archive', 'review') DO UPDATE SET status = EXCLUDED.status, decided_at = EXCLUDED.decided_at, quiet_until = EXCLUDED.quiet_until""",
                          (project_id, item_id, kind, silence(days)))
            store._audit(c, actor, 'memory.archived' if wanted else 'memory.unarchived', project_id, item_id)
    return {'item_id': item_id, 'archived': wanted, 'archived_at': since}
