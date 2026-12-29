"""Delete the vectors that no search can use any more (T-02 and T-03 of ready-for-vps, design.md 1).

What is no longer current keeps its vector: an earlier version, a withdrawn or superseded memory, a withdrawn document. They are computed from the text and everything that comes back asks for its
own again, so they may go. What is archived is current: it can be searched when somebody asks for it.

The unit is a GROUP: one vector and all its fragments (project, item, type, version and model). It goes whole or it stays, and its age is the one of the newest of its rows: when a vector is computed
again and is the same, its row keeps the date and the fragments are written anew."""
from datetime import timedelta
import json
import time

from .observability import elapsed_ms, log_event, log_failure
from .review import RUN_TIMEOUT, Maintenance
from .store_vectors import current_resource

AUDIT_ACTION = 'vectors_prune'
DAILY_MAX = 10_000  # groups in one daily run: to delete them takes less than a second, and the vacuum of the index after it a minute with 15,000 vectors (measured, plan of ready-for-vps). With more it takes longer, and autovacuum joins several days
PAGE = 2_000  # rows that one statement reads
BATCH = 200  # groups of one transaction
PAUSE = 0.05  # seconds between two of them, and between two pages, for whoever waits
LOOKED_AT = 100_000  # the newest rows of the audit in which the last run is looked for: no index has the action. In a day with more, it runs again, and finds nothing to do
KEYS = ('project_id', 'item_id', 'resource_type', 'version', 'model')

_columns = ','.join(KEYS)
_same = ' AND '.join(f'{{0}}.{key}=g.{key}' for key in KEYS)
# Whether nothing of the group `g` is current nor recent. The same condition chooses the group and, with its memory locked, decides again.
_STALE = f"""NOT EXISTS (SELECT 1 FROM (
        SELECT {_columns},canonical_hash,created_at FROM memory.embeddings v WHERE {_same.format('v')}
        UNION ALL SELECT {_columns},canonical_hash,created_at FROM memory.embedding_chunks f WHERE {_same.format('f')}) e
    WHERE e.created_at>=%s OR {current_resource(include_archived=True)})"""
_NOBODY = (None,) * 8  # the filters of `current_resource`: category and tags, for memories and for documents


_CHOOSE = f"""g AS MATERIALIZED (SELECT DISTINCT {_columns} FROM read)
    SELECT {_columns},(SELECT count(*) FROM read) AS rows,"""
_AFTER = f'WHERE ({_columns})>(%s,%s,%s,%s,%s)'
# One page of each table in the order of its key, and which of its groups are stale: from the start, and after a group. The groups of the fragments are only those without a vector: the others came
# with it, and that is asked first, because it is the cheap question. The tables are spelled out: `test_auth_cache` reads here which ones this module touches.
PAGES = (
    [f"""WITH read AS MATERIALIZED (SELECT {_columns} FROM memory.embeddings {seek} ORDER BY {_columns} LIMIT %s),
        {_CHOOSE}{_STALE} AS stale FROM g ORDER BY {_columns}""" for seek in ('', _AFTER)],
    [f"""WITH read AS MATERIALIZED (SELECT {_columns} FROM memory.embedding_chunks {seek} ORDER BY {_columns} LIMIT %s),
        {_CHOOSE}NOT EXISTS (SELECT 1 FROM memory.embeddings v WHERE {_same.format('v')}) AND {_STALE} AS stale FROM g ORDER BY {_columns}""" for seek in ('', _AFTER)],
)


def _stale_groups(store, cutoff):
    """The stale groups, page by page: each page is a statement with an end, however long the table is."""
    for first, following in PAGES:
        after = None
        while True:
            with store.transaction() as c:
                c.execute("SELECT set_config('jit','off',true)")  # to compile each page costs more than to read it
                page = c.execute(following if after else first, (*(after or ()), PAGE, cutoff, *_NOBODY)).fetchall()
            if page:
                after = tuple(page[-1][key] for key in KEYS)
                yield [tuple(row[key] for key in KEYS) for row in page if row['stale']]
            if not page or page[0]['rows'] < PAGE:
                break
            time.sleep(PAUSE)


# Never waits. Not FOR SHARE: the worker holds the memory with it while it writes its vectors, and both would come in.
LOCK_ITEMS = """SELECT t.project_id,t.id FROM memory.memory_items t JOIN unnest(%s::text[],%s::text[]) AS w(project_id,id) ON w.project_id=t.project_id AND w.id=t.id
    ORDER BY t.project_id,t.id FOR NO KEY UPDATE OF t SKIP LOCKED"""
LOCK_DOCUMENTS = """SELECT t.project_id,t.id FROM memory.documents t JOIN unnest(%s::text[],%s::text[]) AS w(project_id,id) ON w.project_id=t.project_id AND w.id=t.id
    ORDER BY t.project_id,t.id FOR NO KEY UPDATE OF t SKIP LOCKED"""


def _arrays(identities):
    return tuple(list(column) for column in zip(*sorted(identities))) or ([], [])


def _lock(c, statement, identities):
    """The (project, id) of those rows that this transaction holds now."""
    return {(row['project_id'], row['id']) for row in c.execute(statement, _arrays(identities)).fetchall()}


def _held(c, groups):
    """The groups whose memory or document nobody else is changing, nor the memory it was extracted from. A group that has neither any more needs no lock."""
    items = {(group[0], group[1]) for group in groups if group[2] == 'item'}
    documents = {(group[0], group[1]) for group in groups if group[2] == 'document'}
    source = {(row['project_id'], row['id']): row['parent_item_id'] and (row['project_id'], row['parent_item_id']) for row in c.execute(
        'SELECT i.project_id,i.id,i.parent_item_id FROM memory.memory_items i JOIN unnest(%s::text[],%s::text[]) AS w(project_id,id) ON w.project_id=i.project_id AND w.id=i.id',
        _arrays(items)).fetchall()}
    sources = {parent for parent in source.values() if parent}
    # The sources first, as an ingestion and an extraction do.
    locked = _lock(c, LOCK_ITEMS, sources) | _lock(c, LOCK_ITEMS, items)
    there = {(row['project_id'], row['id']) for row in c.execute('SELECT d.project_id,d.id FROM memory.documents d JOIN unnest(%s::text[],%s::text[]) AS w(project_id,id) ON w.project_id=d.project_id AND w.id=d.id',
                                                              _arrays(documents)).fetchall()}
    taken = _lock(c, LOCK_DOCUMENTS, documents)

    def free(group):
        identity = (group[0], group[1])
        if group[2] == 'document':
            return identity not in there or identity in taken
        return identity not in source or identity in locked and (not source[identity] or source[identity] in locked)
    return [group for group in groups if free(group)]


DELETE = f"""WITH g AS MATERIALIZED (SELECT * FROM unnest(%s::text[],%s::text[],%s::text[],%s::integer[],%s::text[]) AS g({_columns})),
    gone AS MATERIALIZED (SELECT g.* FROM g WHERE {_STALE}),
    fragments AS (DELETE FROM memory.embedding_chunks t USING gone g WHERE {_same.format('t')}),
    vectors AS (DELETE FROM memory.embeddings t USING gone g WHERE {_same.format('t')})
    SELECT count(*) AS n FROM gone"""


def _delete(store, groups, cutoff):
    """How many went. To look and to delete are two statements: the second one sees what was committed before the locks (somebody may have taken the memory out of the trash, and the worker may have
    computed its vector again under the same key), and the locks keep it so. With only one, PostgreSQL would look again at the row it deletes and not at the memory."""
    from psycopg import errors
    try:
        with store.transaction() as c:
            c.execute("SELECT set_config('lock_timeout','1s',true)")
            held = _held(c, groups)
            return c.execute(DELETE, (*(list(column) for column in zip(*held)), cutoff, *_NOBODY)).fetchone()['n'] if held else 0
    except (errors.LockNotAvailable, errors.DeadlockDetected):
        return 0  # tomorrow


def prune_vectors(store, days, *, limit=None, dry_run=False, now=None):
    """Delete the groups that are not current and were computed more than `days` days ago; `limit`, at most so many. Of `store` it only uses `transaction()`. The report has the shape of the
    ones of `admin.prune_tables`, and counts groups. What somebody is changing stays for the next run, and to run it again after a cut goes on with what is left."""
    entry = {'window_days': days or None, 'would_delete': 0, 'deleted': 0, 'batches': 0}
    if not days:
        return {**entry, 'skipped': 'no_window'}
    if now is None:
        with store.transaction() as c:
            now = c.execute('SELECT clock_timestamp() AS now').fetchone()['now']
    cutoff = now - timedelta(days=days)
    entry['cutoff'] = cutoff.isoformat()
    for groups in _stale_groups(store, cutoff):
        if dry_run:
            entry['would_delete'] += len(groups)
            continue
        for first in range(0, len(groups), BATCH):
            room = BATCH if limit is None else min(BATCH, limit - entry['deleted'])
            if room <= 0:
                return entry
            entry['deleted'] += _delete(store, groups[first:first + room], cutoff)
            entry['batches'] += 1
            time.sleep(PAUSE)
    return entry


# Whoever gets a row back does the run of the day. The lock is of this transaction only; the row, which stays `interrupted` until the end is written, is what keeps the other workers out, and a worker
# that starts again and again from cleaning again and again. They are two statements: with only one, whoever gets the turn when the other one has just ended would look at the audit as it was before.
TURN = f"SELECT pg_try_advisory_xact_lock(hashtextextended('{AUDIT_ACTION}',0)) AS mine"
CLAIM = f"""INSERT INTO memory.audit_events(action,resource_id) SELECT '{AUDIT_ACTION}','{{"error":"interrupted"}}'
    WHERE NOT EXISTS (SELECT 1 FROM (SELECT action,happened_at FROM memory.audit_events ORDER BY id DESC LIMIT {LOOKED_AT}) recent
                      WHERE recent.action='{AUDIT_ACTION}' AND recent.happened_at>clock_timestamp()-interval '1 day') RETURNING id"""


class Daily(Maintenance):
    """The clean-up of each day, in a thread of the worker and with a connection of its own, as the review of unused memories; it does not depend on its setting."""
    FAILED = 'vectors_prune_failed'

    def transaction(self):
        return self._transaction(RUN_TIMEOUT)

    def run(self):
        """It never raises: a failure is written down, and it is tried again the next day."""
        if not self.days:
            return
        try:
            with self._transaction() as c:
                row = c.execute(TURN).fetchone()['mine'] and c.execute(CLAIM).fetchone()
            if row:
                self._prune(row['id'])
        except Exception as exc:
            if not self._stopping:
                log_failure(self.FAILED, exc, 'warning', code=getattr(exc, 'sqlstate', None))

    def _prune(self, run):
        started, ended = time.monotonic(), {}
        try:
            report = prune_vectors(self, self.days, limit=DAILY_MAX)
            ended = {'days': self.days, 'deleted': report['deleted']}
        except Exception as exc:
            if self._stopping:
                return  # it stays `interrupted`, as when the process dies
            ended = {'days': self.days, 'error': {'57014': 'timeout'}.get(getattr(exc, 'sqlstate', None), 'failed')}
            log_failure(self.FAILED, exc, 'warning', code=getattr(exc, 'sqlstate', None))
        with self._transaction() as c:
            c.execute('UPDATE memory.audit_events SET resource_id=%s WHERE id=%s', (json.dumps(ended, sort_keys=True, separators=(',', ':')), run))
        if ended.get('deleted'):
            log_event('vectors_pruned', count=ended['deleted'], duration_ms=elapsed_ms(started))
