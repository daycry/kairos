"""How many times each memory is used (T-03 of memory-learning, design.md 4.2 and 4.3): injected and cited, which a client sends in batches, and opened, which this server counts.

What is kept is a count per memory and day: never who, nor any text.

`WRITE` is the only statement that puts rows in `memory.item_usage`, and it locks each memory with `NOT deleted` before. The foreign key is not enough: `admin erase-text` keeps the row of the memory,
so without the lock a batch that arrives late would bring back the use of a text that was erased. Nobody here waits for a memory: the openings skip the ones that are taken (they try again later) and
a batch gives up whole (the client repeats it). Whoever touches a row of use holds its memory, so an erasure, which takes its memories first, meets nobody in the opposite order. The daily
cleaning takes only rows of use and skips the taken ones."""
from datetime import datetime, timedelta, timezone
import threading
import time

from psycopg import errors as pg_errors

from .errors import STORE_BUSY_MESSAGE, Forbidden, MemoryError, NotFound
from .limits import credential_of, utc_day
from .observability import USAGE_DROPPED, USAGE_FLUSH_FAILURES, log_event, log_failure

PERSON_OPENINGS = 2000  # remembered of one person in a day, with all of their credentials: nobody spends the room of the others
PROCESS_OPENINGS = 50000  # remembered in the process in a day
PENDING_ROWS = 50000  # memories and days waiting to be saved
BATCH = 500  # rows per transaction
FLUSH_EVERY = 30.0
CLOSE_WITHIN = 5.0
MAX_COUNT = 1000  # of one column in one row
DAYS_BACK, DAYS_AHEAD = 30, 1  # days that a batch may bring, from the UTC day of this server
KEEP_RECEIPTS, KEEP_USE = 90, 400  # days
SWEEP_BATCH = 1000

WRITE = f"""WITH incoming AS MATERIALIZED (
    SELECT * FROM unnest(%s::text[], %s::text[], %s::date[], %s::int[], %s::int[], %s::int[]) AS t(project_id, item_id, day, injected, cited, opened)),
alive AS MATERIALIZED (
    SELECT i.project_id, i.id FROM memory.memory_items i
    WHERE (i.project_id, i.id) IN (SELECT project_id, item_id FROM incoming) AND NOT i.deleted
    ORDER BY i.project_id, i.id FOR NO KEY UPDATE OF i {{wait}})
INSERT INTO memory.item_usage AS u(project_id, item_id, day, injected, cited, opened)
SELECT n.project_id, n.item_id, n.day, LEAST(n.injected, {MAX_COUNT}), LEAST(n.cited, {MAX_COUNT}), LEAST(n.opened, {MAX_COUNT})
FROM incoming n JOIN alive a ON a.project_id = n.project_id AND a.id = n.item_id ORDER BY 1, 2, 3
ON CONFLICT(project_id, item_id, day) DO UPDATE SET injected = LEAST(u.injected + EXCLUDED.injected, {MAX_COUNT}),
    cited = LEAST(u.cited + EXCLUDED.cited, {MAX_COUNT}), opened = LEAST(u.opened + EXCLUDED.opened, {MAX_COUNT})
RETURNING u.project_id, u.item_id, u.day"""

FORGET = """WITH gone AS MATERIALIZED (
    SELECT i.project_id, i.id FROM memory.memory_items i
    WHERE i.deleted AND (EXISTS (SELECT 1 FROM memory.item_usage u WHERE u.project_id = i.project_id AND u.item_id = i.id)
           OR EXISTS (SELECT 1 FROM memory.review_queue q WHERE q.project_id = i.project_id AND q.item_id = i.id AND q.kind IN ('archive', 'review')))
      AND (i.payload->'erased' = 'true'::jsonb OR EXISTS (SELECT 1 FROM memory.item_versions v
           WHERE v.project_id = i.project_id AND v.item_id = i.id AND v.body->'payload'->'erased' = 'true'::jsonb))
    ORDER BY i.project_id, i.id FOR NO KEY UPDATE OF i),
queued AS (DELETE FROM memory.review_queue q USING gone g WHERE q.project_id = g.project_id AND q.item_id = g.id)
DELETE FROM memory.item_usage u USING gone g WHERE u.project_id = g.project_id AND u.item_id = g.id"""

SWEEPS = (
    ("""DELETE FROM memory.usage_batches WHERE (project_id, event_id) IN (
        SELECT project_id, event_id FROM memory.usage_batches WHERE received_at < %s LIMIT %s FOR UPDATE SKIP LOCKED)""", KEEP_RECEIPTS),
    ("""DELETE FROM memory.item_usage WHERE (project_id, item_id, day) IN (
        SELECT project_id, item_id, day FROM memory.item_usage WHERE day < (%s::timestamptz AT TIME ZONE 'UTC')::date LIMIT %s FOR UPDATE SKIP LOCKED)""", KEEP_USE),
)


def _write(c, rows, wait):
    """Add `rows` (project, memory, day, injected, cited, opened) to the memories that live, and give back `(project, memory, day)` of the ones that were saved."""
    return [(row['project_id'], row['item_id'], row['day']) for row in c.execute(WRITE.format(wait=wait), [list(column) for column in zip(*rows)]).fetchall()]


def utc_now():
    return datetime.now(timezone.utc)


class UsageCounter:
    """The openings that this process has seen, kept in memory and saved every FLUSH_EVERY seconds, so a reading sends no statement for them. `create_app` hangs it from `store.usage`.

    What waits is known by its identifier only. If an extracted memory is opened, erased and extracted again with the same identifier before that is saved, the new one inherits the opening: a number, no text."""

    def __init__(self, store, *, wall=utc_now, clock=time.monotonic):
        self.store, self.wall, self.clock = store, wall, clock
        self._day, self._seen, self._people = None, set(), {}  # (credential, project, memory) counted today, and how many of each person
        self._pending = {}  # (project, memory, day) -> openings to save
        self._lock, self._flushing = threading.Lock(), threading.Lock()
        self._tried = self._completed = clock()
        self._swept = None
        self._stopping = threading.Event()

    def opened(self, actor, project_id, item_ids):
        """Somebody was given the whole text of these memories. Once per credential, memory and UTC day. It never raises: the reading is already answered."""
        try:
            if actor and actor.get('credential_type') == 'bearer':
                self._remember(actor['id'], credential_of(actor), project_id, item_ids)
        except Exception as exc:
            log_failure('usage_not_counted', exc, 'warning')

    def _remember(self, person, credential, project_id, item_ids):
        today, dropped = utc_day(self.wall()), 0
        with self._lock:
            if self._day != today:
                self._day, self._seen, self._people = today, set(), {}
            for item_id in item_ids:
                opening, row = (credential, project_id, item_id), (project_id, item_id, today)
                if opening in self._seen:
                    continue
                if self._people.get(person, 0) >= PERSON_OPENINGS or len(self._seen) >= PROCESS_OPENINGS or row not in self._pending and len(self._pending) >= PENDING_ROWS:
                    dropped += 1
                    continue
                self._seen.add(opening)
                self._people[person] = self._people.get(person, 0) + 1
                self._pending[row] = self._pending.get(row, 0) + 1
        if dropped:
            USAGE_DROPPED.inc(dropped)

    def pending(self):
        with self._lock:
            return len(self._pending)

    def age(self):
        """Seconds since the last time that everything was tried without a failure."""
        return max(0.0, self.clock() - self._completed)

    def flush(self, *, force=False, within=None):
        """Save what waits, if it is time, and once a day clean what is old. A failure ends it there: the next one is FLUSH_EVERY seconds later."""
        with self._flushing:
            if not force and self.clock() - self._tried < FLUSH_EVERY:
                return
            self._tried = self.clock()
            try:
                self._save(within)
                if within is None:
                    self._sweep()
            except Exception as exc:
                USAGE_FLUSH_FAILURES.inc()
                log_failure('usage_flush_failed', exc, 'warning', code=getattr(exc, 'sqlstate', None))
            else:
                self._completed = self.clock()

    def _save(self, within):
        started, today = self.clock(), utc_day(self.wall())
        with self._lock:
            expired = [row for row in self._pending if row[2] < today - timedelta(days=1)]
            if expired:
                USAGE_DROPPED.inc(sum(self._pending.pop(row) for row in expired))
            waiting = list(self._pending.items())
        for start in range(0, len(waiting), BATCH):
            if within is None and self._stopping.is_set():
                return  # `close` saves the rest
            left = None if within is None else within - (self.clock() - started)
            if left is not None and left <= 0:
                return
            batch = dict(waiting[start:start + BATCH])
            rows = [(*row, 0, 0, opened) for row, opened in batch.items()]
            with self.store.transaction() as c:
                if left is not None:
                    c.execute("SELECT set_config('statement_timeout', %s, true)", (str(max(1, int(left * 1000))),))
                c.execute("SET LOCAL lock_timeout = '1s'")
                saved = _write(c, rows, 'SKIP LOCKED')
            with self._lock:  # only what was saved leaves: a memory that somebody held is tried again, and one that no longer lives goes at the end of the next day
                for row in saved:
                    self._pending[row] -= batch[row]
                    if not self._pending[row]:
                        del self._pending[row]

    def _sweep(self):
        now = self.wall()
        if self._swept == utc_day(now):
            return
        for statement, days in SWEEPS:
            while True:
                if self._stopping.is_set():
                    return
                with self.store.transaction() as c:
                    c.execute("SET LOCAL lock_timeout = '1s'")
                    deleted = c.execute(statement, (now - timedelta(days=days), SWEEP_BATCH)).rowcount
                if deleted < SWEEP_BATCH:
                    break
        self._swept = utc_day(now)

    def stop(self):
        """The process is ending: a save or a cleaning in progress ends with its batch, so that `close` comes soon."""
        self._stopping.set()

    def close(self):
        self.flush(force=True, within=CLOSE_WITHIN)
        left = self.pending()
        if left:
            log_event('usage_not_saved', 'warning', count=left)


def count_opened(store, actor, project_id, item_ids):
    """What a reading calls when its transaction is over. Without a counter (the worker, `admin`) nothing counts."""
    counter = getattr(store, 'usage', None)
    if counter is not None:
        counter.opened(actor, project_id, item_ids)


def record(store, actor, project_id, batch):
    """`POST /v1/projects/{id}/usage`: the whole batch or nothing, and once per `event_id`. `ignored` adds up everything that does not count, without saying why."""
    if actor.get('credential_type') != 'bearer':
        raise Forbidden('A key or a connected application sends the use; a session has no daily quota')
    today, event_id = utc_day(utc_now()), str(batch.event_id)
    rows = [(project_id, item.item_id, item.day, item.injected, item.cited, item.opened) for item in batch.items if -DAYS_BACK <= (item.day - today).days <= DAYS_AHEAD]
    try:
        with store.transaction() as c:
            store._require(c, actor, project_id, 'read')
            c.execute("SET LOCAL lock_timeout = '1s'")  # the same batch twice at once: the second waits here for the first
            if not c.execute('INSERT INTO memory.usage_batches(project_id, event_id) VALUES(%s, %s) ON CONFLICT DO NOTHING', (project_id, event_id)).rowcount:
                return {'event_id': event_id, 'accepted': 0, 'ignored': 0, 'duplicate': True}
            accepted = len(_write(c, rows, 'NOWAIT')) if rows else 0
    except pg_errors.LockNotAvailable:
        raise MemoryError('store_busy', STORE_BUSY_MESSAGE, 503, retry_after=1) from None
    return {'event_id': event_id, 'accepted': accepted, 'ignored': len(batch.items) - accepted, 'duplicate': False}


def of_project(store, actor, project_id, days):
    with store.transaction() as c:
        store._require(c, actor, project_id, 'read')
        found = c.execute("""SELECT (SELECT min(day) FROM memory.item_usage WHERE project_id = %(project)s AND (injected > 0 OR cited > 0)) AS measured_since,
            COALESCE(sum(injected), 0) AS injected, COALESCE(sum(cited), 0) AS cited, COALESCE(sum(opened), 0) AS opened,
            count(DISTINCT item_id) FILTER (WHERE cited > 0 OR opened > 0) AS items_used
            FROM memory.item_usage WHERE project_id = %(project)s AND day > %(before)s""", {'project': project_id, 'before': utc_day(utc_now()) - timedelta(days=days)}).fetchone()
    return {'project_id': project_id, 'days': days, **found, 'rate': round(min(1.0, found['cited'] / found['injected']), 4) if found['injected'] else None}


def of_item(store, actor, project_id, item_id):
    with store.transaction() as c:
        store._require(c, actor, project_id, 'read')
        if not c.execute('SELECT 1 FROM memory.memory_items WHERE project_id = %s AND id = %s AND NOT deleted', (project_id, item_id)).fetchone():
            raise NotFound()  # also when it was erased: here nothing says so
        found = c.execute("""SELECT min(day) FILTER (WHERE injected > 0 OR cited > 0) AS measured_since, COALESCE(sum(injected), 0) AS injected, COALESCE(sum(cited), 0) AS cited,
            COALESCE(sum(opened), 0) AS opened, max(day) FILTER (WHERE cited > 0 OR opened > 0) AS last_used_at
            FROM memory.item_usage WHERE project_id = %s AND item_id = %s""", (project_id, item_id)).fetchone()
    return {'item_id': item_id, **found}


def forget_erased(store):
    """The end of every migration, in a transaction of its own: 0.10.0 erases texts without knowing these tables, nor 0.11.0 the queue, so what they erased between two updates is still there. It looks at the versions and
    not at `erased_at`, which an extracted memory does not get."""
    with store.transaction() as c:
        c.execute("SET LOCAL lock_timeout = '5s'")
        c.execute('SET LOCAL jit = off')  # most of its time was to compile the query
        c.execute(FORGET)
