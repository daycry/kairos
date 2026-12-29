"""Operator commands. Secrets are read from files, never command arguments."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import hashlib

from . import erasure, generation, observability, operation_status, restoring
from . import probe as round_trip
from .backup import BackupError, check_keep, create_backup, encrypted_name, encryption_plan, manifest_path, prune_backups, table_fingerprints, terminate_as_exit, verify_backup
from .chunking import chunk_text, embedding_text
from .config import (Settings, backup_destination, backup_interval_seconds, backup_keep, backup_recipients_file, backup_remote_keep, backup_require_encryption, migration_maintenance_work_mem, prune_vectors_days, retention_windows)
from .errors import MemoryError, StoreUnavailable
from .limits import KEY_LIMITS
from .offsite import CycleError, parse_destination, record_failure, run_cycle, run_loop
from .models import ProjectInput
from .store_access import provision_it_service, retire_it_service
from .store import Store
from .store_jobs import BACKFILL_ENQUEUE
from .store_vectors import current_resource
from .vectors_prune import DAILY_MAX, prune_vectors

MANIFEST_ITERSIZE = 20  # documents that `content_manifest` brings per round trip: each one may have megabytes
LOOP_CYCLES = None  # `backup-cycle --loop` runs for ever; a test sets a number
# The direct connections of `admin` (and the service file `pg_dump`/`pg_restore` read) of a service that lives for ever (`backup-cycle --loop`): a half-open connection must fail instead of
# hanging the cycle. NO statement_timeout: a dump or a prune is a long query on purpose. Whatever the operator put in the DSN wins. 10 s to connect; a dead peer is noticed after 30 + 3 * 10 s idle.
CONNECTION_GUARDS = {'connect_timeout': '10', 'keepalives': '1', 'keepalives_idle': '30', 'keepalives_interval': '10', 'keepalives_count': '3', 'tcp_user_timeout': '60000'}


def guarded_dsn(dsn):
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    return make_conninfo(**dict(CONNECTION_GUARDS, **conninfo_to_dict(dsn)))






def store_fingerprints(store):
    """Include provenance, grants, jobs, versions and tombstones in restore QA."""
    with store.transaction() as connection:
        return table_fingerprints(connection)


@contextmanager
def pg_environment(dsn):
    from psycopg.conninfo import conninfo_to_dict
    values = conninfo_to_dict(dsn)
    with tempfile.TemporaryDirectory(prefix='memory-pg-service-') as temporary:
        service = Path(temporary) / 'pg_service.conf'
        if any('\n' in str(v) or '\r' in str(v) for v in values.values()):
            raise ValueError('Invalid PostgreSQL connection parameter')
        service.write_text('[memory]\n' + '\n'.join(f'{k}={v}' for k, v in values.items()) + '\n', encoding='utf-8')
        service.chmod(0o600)
        yield dict(os.environ, PGSERVICEFILE=str(service), PGSERVICE='memory')


def inspect_store(store):
    with store.transaction() as connection:
        tables = connection.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='memory' ORDER BY table_name").fetchall()
        # Identifiers are from our schema inventory, not request input.
        from psycopg import sql
        return {row['table_name']: connection.execute(sql.SQL('SELECT count(*) AS n FROM memory.{}').format(sql.Identifier(row['table_name']))).fetchone()['n'] for row in tables}


def content_manifest(store):
    """Read canonical identities and hashes without document bodies or credentials."""
    with store.transaction() as connection:
        connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        items = connection.execute('SELECT project_id,id,version,canonical_hash,deleted,superseded_by FROM memory.memory_items ORDER BY project_id,id').fetchall()
        projects = connection.execute('SELECT id,title,policy FROM memory.projects ORDER BY id').fetchall()
        result = []
        with connection.cursor(name='kairos_manifest') as documents:  # a few texts in memory at a time: all of them did not fit in the container of a large database
            documents.itersize = MANIFEST_ITERSIZE
            documents.execute('SELECT project_id,id,version,canonical_hash,deleted,body FROM memory.documents ORDER BY project_id,id')
            for document in documents:
                body = document.pop('body')
                source_hash = hashlib.sha256(body.get('content', '').encode('utf-8')).hexdigest()
                expected = body.get('source', {}).get('sha256')
                if source_hash != expected:
                    raise RuntimeError('A document source hash does not match its exact UTF-8 content')
                tags = body.get('tags', [])
                if not isinstance(tags, list) or any(not isinstance(tag, str) for tag in tags):
                    raise RuntimeError('Document tags must remain a list of strings')
                result.append(dict(document, source_sha256=source_hash, title=body.get('title'), tags=tags, source=body.get('source', {})))
        manifest = {'projects': projects, 'documents': result, 'items': items}
        encoded = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=str)
        return dict(manifest, sha256=hashlib.sha256(encoded.encode('utf-8')).hexdigest())


# Current resources (the same notion of "current" as the semantic search) with no fragment for the model and no job in flight, that were
# meant to be embedded: an `embed` job exists at this version (any state) or an item-level embedding does. Technical items (captures,
# agent activity) never get one and stay out. Each source is read in key order starting after the last key already handled
# (`{after}`), so a run walks every table once instead of re-scanning what it already queued.
BACKFILL_SOURCES = {
    'document': """SELECT 'document'::text AS resource_type, d.project_id, d.id AS item_id, d.version, d.canonical_hash
        FROM memory.documents d WHERE NOT d.deleted AND (%(project)s::text IS NULL OR d.project_id=%(project)s){after}""",
    'item': """SELECT 'item'::text AS resource_type, i.project_id, i.id AS item_id, i.version, i.canonical_hash
        FROM memory.memory_items i LEFT JOIN memory.memory_items p ON p.project_id=i.project_id AND p.id=i.parent_item_id
        WHERE NOT i.deleted AND i.superseded_by IS NULL AND (%(project)s::text IS NULL OR i.project_id=%(project)s)
        AND (i.parent_item_id IS NULL OR (p.version=i.parent_version AND p.canonical_hash=i.parent_hash AND NOT p.deleted AND p.superseded_by IS NULL)){after}""",
}
BACKFILL_AFTER = {'document': ' AND (%(after_project)s::text IS NULL OR (d.project_id,d.id)>(%(after_project)s,%(after_item)s))',
                  'item': ' AND (%(after_project)s::text IS NULL OR (i.project_id,i.id)>(%(after_project)s,%(after_item)s))'}
BACKFILL_PENDING = """
WHERE NOT EXISTS (SELECT 1 FROM memory.embedding_chunks k WHERE k.project_id=r.project_id AND k.item_id=r.item_id
        AND k.resource_type=r.resource_type AND k.version=r.version AND k.model=%(model)s)
  AND NOT EXISTS (SELECT 1 FROM memory.jobs j WHERE j.project_id=r.project_id AND j.item_id=r.item_id AND j.resource_type=r.resource_type
        AND j.version=r.version AND j.destination='embed' AND j.operation='upsert' AND j.state IN ('pending','running','unknown'))
  AND (%(retry_failed)s OR NOT EXISTS (SELECT 1 FROM memory.jobs j WHERE j.project_id=r.project_id AND j.item_id=r.item_id AND j.resource_type=r.resource_type
        AND j.version=r.version AND j.destination='embed' AND j.operation='upsert' AND j.state='failed'))
  AND (EXISTS (SELECT 1 FROM memory.jobs j WHERE j.project_id=r.project_id AND j.item_id=r.item_id AND j.resource_type=r.resource_type
        AND j.version=r.version AND j.destination='embed' AND j.operation='upsert')
       OR EXISTS (SELECT 1 FROM memory.embeddings e WHERE e.project_id=r.project_id AND e.item_id=r.item_id AND e.resource_type=r.resource_type
        AND e.version=r.version AND e.canonical_hash=r.canonical_hash))
"""


def backfill_query(kind, *, after=True):
    """Candidates of one source, in key order: parameters project, model, after_project, after_item, limit."""
    source = BACKFILL_SOURCES[kind].format(after=BACKFILL_AFTER[kind] if after else '')
    return 'SELECT r.resource_type,r.project_id,r.item_id,r.version,r.canonical_hash FROM (' + source + ') r' + BACKFILL_PENDING +         ' ORDER BY r.project_id,r.item_id' + (' LIMIT %(limit)s' if after else '')


# Current resources without fragments whose embed job of this version FAILED (the worker already used its attempts): a run does not queue them
# again (`--retry-failed` does) and reports how many wait for a decision.
BACKFILL_FAILED = """
WHERE NOT EXISTS (SELECT 1 FROM memory.embedding_chunks k WHERE k.project_id=r.project_id AND k.item_id=r.item_id
        AND k.resource_type=r.resource_type AND k.version=r.version AND k.model=%(model)s)
  AND EXISTS (SELECT 1 FROM memory.jobs j WHERE j.project_id=r.project_id AND j.item_id=r.item_id AND j.resource_type=r.resource_type
        AND j.version=r.version AND j.destination='embed' AND j.operation='upsert' AND j.state='failed')
"""


def backfill_failed(connection, params):
    union = ' UNION ALL '.join(BACKFILL_SOURCES[kind].format(after='') for kind in BACKFILL_SOURCES)
    return connection.execute('SELECT count(*) AS n FROM (' + union + ') r' + BACKFILL_FAILED, params).fetchone()['n']


def backfill_remaining(connection, params):
    union = ' UNION ALL '.join(BACKFILL_SOURCES[kind].format(after='') for kind in BACKFILL_SOURCES)
    return connection.execute('SELECT count(*) AS n FROM (' + union + ') r' + BACKFILL_PENDING, params).fetchone()['n']


# A resource whose whole text is ONE fragment and that already has a current item vector of the model (the previous worker embedded exactly that
# text) needs no provider call: its fragment is that vector.
BACKFILL_DERIVE = """
INSERT INTO memory.embedding_chunks(project_id,item_id,resource_type,version,canonical_hash,model,ordinal,char_start,char_end,embedding)
SELECT e.project_id,e.item_id,e.resource_type,e.version,e.canonical_hash,e.model,0,0,%(length)s,e.embedding
FROM memory.embeddings e WHERE e.project_id=%(project_id)s AND e.item_id=%(item_id)s AND e.resource_type=%(resource_type)s AND e.version=%(version)s
  AND e.canonical_hash=%(canonical_hash)s AND e.model=%(model)s AND e.embedding IS NOT NULL AND vector_norm(e.embedding)>0
ON CONFLICT DO NOTHING RETURNING 1
"""


# Item vectors of resources that are no longer current (older versions, superseded, deleted: written before fragments existed, so still
# flagged unchunked) are derived data nobody can search. Flagging them keeps the partial index `memory_embeddings_unchunked` limited to live work.
# Never a DELETE. Parameters: project x2, after (project, item, type, version, model) x1 + x5 (or NULL), the eight of CURRENT_RESOURCE, limit.
# An archived memory is live work: it comes back as it was, and flagged without fragments no vector route would see it.
STALE_UNCHUNKED = '''WITH stale AS (SELECT e.project_id,e.item_id,e.resource_type,e.version,e.model FROM memory.embeddings e
    WHERE NOT e.chunked AND (%s::text IS NULL OR e.project_id=%s)
    AND (%s::text IS NULL OR (e.project_id,e.item_id,e.resource_type,e.version,e.model)>(%s,%s,%s,%s,%s))
    AND NOT ''' + current_resource(include_archived=True) + ''' ORDER BY e.project_id,e.item_id,e.resource_type,e.version,e.model LIMIT %s),
marked AS (UPDATE memory.embeddings e SET chunked=true FROM stale s WHERE e.project_id=s.project_id AND e.item_id=s.item_id AND e.resource_type=s.resource_type
    AND e.version=s.version AND e.model=s.model RETURNING 1)
SELECT project_id,item_id,resource_type,version,model FROM stale ORDER BY project_id,item_id,resource_type,version,model'''


def mark_stale_unchunked(store, project, batch):
    """Flag every non-current item vector as chunked, in batches of `batch` rows (one short transaction each); idempotent. Returns how many."""
    total, after = 0, (None,) * 5
    while True:
        with store.transaction() as connection:
            rows = connection.execute(STALE_UNCHUNKED, [project, project, after[0], *after, *(None,) * 8, batch]).fetchall()
        total += len(rows)
        if len(rows) < batch:
            return total
        after = tuple(rows[-1][key] for key in ('project_id', 'item_id', 'resource_type', 'version', 'model'))  # the database's own order, not Python's


def derive_single_fragment(connection, row, model):
    """True when the resource fitted one fragment and its fragment was derived from the item vector (no job needed)."""
    table, column = ('memory.documents', 'body') if row['resource_type'] == 'document' else ('memory.memory_items', 'payload')
    source = connection.execute('SELECT ' + column + ' AS source FROM ' + table + ' WHERE project_id=%s AND id=%s', (row['project_id'], row['item_id'])).fetchone()['source']
    text = embedding_text(source.get('title', ''), source.get('content', ''))
    chunks = chunk_text(text)
    if len(chunks) != 1 or chunks.truncated or (chunks[0].char_start, chunks[0].char_end) != (0, len(text)):
        return False
    if not connection.execute(BACKFILL_DERIVE, dict(row, model=model, length=len(text))).fetchone():
        return False
    connection.execute('UPDATE memory.embeddings SET chunked=true WHERE project_id=%s AND item_id=%s AND resource_type=%s AND version=%s AND model=%s',
                       (row['project_id'], row['item_id'], row['resource_type'], row['version'], model))
    return True


def backfill_chunks(store, model, *, batch=200, max_jobs=None, project=None, retry_failed=False):
    """Queue `embed` jobs for current resources without fragments, in short transactions of `batch` jobs.

    Idempotent (a resource with a job in flight, or with fragments, is not queued again), resumable (a run that stops at
    `max_jobs` or by a failure is continued by running it again) and bounded (every batch is its own transaction: no table is
    locked for the length of the run, only the rows of the jobs being queued; each source is walked once in key order). It also fills `embeddings.embedding` where the
    pgvector column is still empty. Jobs are queued at priority 1, behind every live write. A resource whose text is one fragment and
    already has its item vector is completed without a job (`derived`). Jobs that already FAILED are not queued again unless
    `retry_failed`; they are counted in `failed`. Returns counts only: {enqueued, derived, failed, pending, remaining, batches, embedding_filled, stale_marked}.
    """
    import uuid
    if not isinstance(batch, int) or not 1 <= batch <= 5000 or (max_jobs is not None and (not isinstance(max_jobs, int) or max_jobs < 1)):
        raise ValueError('batch must be 1..5000 and max_jobs a positive integer')
    params = {'project': project, 'model': model, 'retry_failed': bool(retry_failed)}
    enqueued = batches = filled = derived = 0
    for kind in BACKFILL_SOURCES:
        last = (None, None)
        while max_jobs is None or enqueued < max_jobs:
            with store.transaction() as connection:
                rows = connection.execute(backfill_query(kind), dict(params, after_project=last[0], after_item=last[1],
                                                                       limit=batch if max_jobs is None else min(batch, max_jobs - enqueued))).fetchall()
                queued = 0
                for row in rows:
                    if derive_single_fragment(connection, row, model):
                        derived += 1
                    elif connection.execute(BACKFILL_ENQUEUE, (str(uuid.uuid4()), row['project_id'], row['item_id'], row['version'],
                                                               row['canonical_hash'], row['resource_type'])).fetchone():
                        queued += 1
            if not rows:
                break  # this source is exhausted
            enqueued += queued
            batches += 1
            last = (rows[-1]['project_id'], rows[-1]['item_id'])
    while True:
        with store.transaction() as connection:
            done = len(connection.execute('UPDATE memory.embeddings SET embedding=vector::vector WHERE ctid=ANY(ARRAY(SELECT ctid FROM memory.embeddings WHERE embedding IS NULL LIMIT %s)) RETURNING 1', (batch,)).fetchall())
        filled += done
        if not done:
            break
    stale = mark_stale_unchunked(store, project, batch)
    with store.transaction() as connection:
        remaining = backfill_remaining(connection, params)
        failed = backfill_failed(connection, params)
        pending = connection.execute("SELECT count(*) AS n FROM memory.jobs WHERE destination='embed' AND priority=1 AND state IN ('pending','running','unknown') AND (%(project)s::text IS NULL OR project_id=%(project)s)", params).fetchone()['n']
    return {'enqueued': enqueued, 'derived': derived, 'failed': failed, 'pending': pending, 'remaining': remaining, 'batches': batches, 'embedding_filled': filled, 'stale_marked': stale}


def family_in_use():
    """The other keys that count their quota in the row `t` (`quota_root_id`) and are not dead yet: while there is one, `t` stays, because `_describe` needs it. A root that names itself does not count: it is dead.
    A function and not a constant: it reads `memory.api_keys`, and `test_auth_cache` lists the functions that may."""
    return ('SELECT 1 FROM memory.api_keys k WHERE k.quota_root_id = t.id '
            'AND (k.expires_at IS NULL OR k.expires_at >= %(cutoff)s) AND (k.revoked_at IS NULL OR k.revoked_at >= %(cutoff)s)')


# Retention (decision P-03): what `prune-tables` may delete, per table. `%(cutoff)s` is the instant that the window ends at (rows OLDER than it go; a row exactly at it stays).
# Nothing here is a migration, and every statement takes its values as parameters. Rows are walked in ascending key order with a cursor (`id > after`, `after` starting at the
# second element), so a batch never looks again at what an earlier one already deleted.
#   login_attempts  attempts older than the window.
#   web_sessions    sessions that EXPIRED or were REVOKED longer ago than the window; a live session (not expired, not revoked) is never touched.
#   audit_events    audit rows older than the window.
#   oidc_states     logins with Google that are spent or expired: they are good for nothing, so their window is 0 (FIXED_WINDOWS).
#   oauth_clients   OAuth clients that registered themselves and never got a token, 30 days after (FIXED_WINDOWS). Not one with a sign-in in course.
#                   It does not open a registration that is full: `OAuthMixin.register_client` makes room by itself, with the ones of more than a day.
#                   30 days and not less: a client keeps its identifier after a sign-in it did not finish, and once it is gone the next one fails (design.md DC-06).
#   oauth_grants    sign-ins of an OAuth client that are over (`expires_at`: 24 hours after it got its token, or the end of its time if it never did). The ones of a device, ten minutes after:
#                   it asks by itself, and has to find out that its time ended (`store_oauth.GRANT_SWEEP`).
#   api_keys        ONLY the tokens of OAuth applications (`kind='oauth'`), 90 days after they expired or were revoked (FIXED_WINDOWS): each sign-in leaves one. Never a `legacy`, `ci` or
#                   `service` one: somebody issued it and looks for it in the list. Nor a token that is the root of a quota family (`quota_root_id`) while another key of the family
#                   enters or ended less than 90 days ago: 0.6.0 could rotate a token into a `legacy` key, which does not enter without the row that holds its quota.
#   jobs            only `failed` jobs, last scheduled (created_at and available_at) before the window, that NO client can still reach (the MCP/REST contract stays as it is):
#                   no receipt in `projection_receipts` (the receipt references it and says the work was done), not cited by the receipt of any kept `events` row
#                   (`event_status` and the idempotent `ingest_event` read it), and not a job of the CURRENT version of its document or item (`document_status` lists those and
#                   `backfill-chunks` reads them). What goes is the orphan: a job of a past version, of a resource that no longer exists, cited by no kept event.
#   events          the capture journal: only when its window is set explicitly. The identifier of an erased event (`erase-text`) stays.
JOBS_PREDICATE = ("t.state = 'failed' AND t.created_at < %(cutoff)s AND t.available_at < %(cutoff)s "
                  "AND NOT EXISTS (SELECT 1 FROM memory.projection_receipts r WHERE r.job_id = t.id) "
                  "AND NOT EXISTS (SELECT 1 FROM memory.events e, jsonb_array_elements_text(CASE WHEN jsonb_typeof(e.receipt->'jobs') = 'array' THEN e.receipt->'jobs' ELSE '[]'::jsonb END) AS cited(job_id) WHERE cited.job_id = t.id) "
                  "AND NOT EXISTS (SELECT 1 FROM memory.documents d WHERE t.resource_type = 'document' AND d.project_id = t.project_id AND d.id = t.item_id AND d.version = t.version) "
                  "AND NOT EXISTS (SELECT 1 FROM memory.memory_items i WHERE t.resource_type <> 'document' AND i.project_id = t.project_id AND i.id = t.item_id AND i.version = t.version)")
RETENTION_TABLES = {
    'login_attempts': ('t.happened_at < %(cutoff)s', 0),
    'web_sessions': ('(t.expires_at < %(cutoff)s OR (t.revoked_at IS NOT NULL AND t.revoked_at < %(cutoff)s))', ''),
    'audit_events': ('t.happened_at < %(cutoff)s', 0),
    'oidc_states': ('(t.expires_at < %(cutoff)s OR t.consumed_at IS NOT NULL)', ''),
    'oauth_clients': ("t.kind = 'dcr' AND t.last_token_at IS NULL AND t.created_at < %(cutoff)s "
                      "AND NOT EXISTS (SELECT 1 FROM memory.oauth_grants g WHERE g.client_id = t.client_id AND g.expires_at > clock_timestamp())", ''),
    'oauth_grants': ("t.expires_at < %(cutoff)s AND (t.flow = 'code' OR t.expires_at < %(cutoff)s::timestamptz - interval '10 minutes')", ''),
    'api_keys': ("t.kind = 'oauth' AND (t.expires_at < %(cutoff)s OR (t.revoked_at IS NOT NULL AND t.revoked_at < %(cutoff)s)) "
                 'AND NOT EXISTS (' + family_in_use() + ')', ''),
    'events': ('t.created_at < %(cutoff)s AND t.erased_at IS NULL', ''),  # not an erased one: it is what a client that sends it again is recognised by. Before `jobs`: a job cited only by an event this run removes can go in the same run
    'jobs': (JOBS_PREDICATE, ''),
}
FIXED_WINDOWS = {'oidc_states': 0, 'oauth_clients': 30, 'oauth_grants': 0, 'api_keys': 90}  # days, not to be configured
RETENTION_KEYS = {'oauth_clients': 'client_id'}  # the primary key where it is not `id`
PRUNE_BATCH_MAX = 5000
PRUNE_AUDIT_ACTION = 'retention_prune'


def prune_tables(store, windows, *, batch=1000, dry_run=False, tables=None, now=None):
    """Delete the rows the retention `windows` ({table: days or None}) select, `batch` rows per transaction; with `dry_run` only count them, in a READ ONLY transaction.

    One `now` for the whole run (the database clock unless given) fixes every cutoff, so a run ends: rows inserted meanwhile are newer than any cutoff. Each batch is its own
    transaction (a failure rolls back that batch alone and leaves every earlier one committed), rows are claimed in ascending key order after a cursor with FOR UPDATE SKIP LOCKED
    (two runs at the same time share the work and never delete a row twice; a table is done when a batch removes fewer rows than `batch`) and a second run finds nothing to do.
    A table without a window (`events` by default) is reported and left alone. A real run ends by writing ONE `audit_events` row (action `retention_prune`, resource_id = JSON of
    the days and rows deleted per table), after `audit_events` was pruned so the run cannot erase its own trace; it is written even when the run failed half way (`complete: false`).
    Returns {status, dry_run, batch, now, tables: {table: {window_days, cutoff, would_delete, deleted, batches}}}."""
    from datetime import timedelta
    if isinstance(batch, bool) or not isinstance(batch, int) or not 1 <= batch <= PRUNE_BATCH_MAX:
        raise ValueError(f'batch must be an integer between 1 and {PRUNE_BATCH_MAX}')
    windows = {**windows, **FIXED_WINDOWS}
    selected = list(RETENTION_TABLES) if tables is None else list(tables)
    if any(table not in RETENTION_TABLES for table in selected) or any(table not in windows for table in RETENTION_TABLES):
        raise ValueError('prune-tables knows the tables ' + ', '.join(RETENTION_TABLES) + ' and needs a window (or None) for each')
    if now is None:
        with store.transaction() as connection:
            now = connection.execute('SELECT clock_timestamp() AS now').fetchone()['now']
    report = {}
    complete = False
    try:
        for table in selected:
            days = windows[table]
            entry = {'window_days': days, 'would_delete': 0, 'deleted': 0, 'batches': 0}
            report[table] = entry
            if days is None:
                entry['skipped'] = 'no_window'
                continue
            cutoff = now - timedelta(days=days)
            entry['cutoff'] = cutoff.isoformat()
            (predicate, after), key = RETENTION_TABLES[table], RETENTION_KEYS.get(table, 'id')
            if dry_run:
                with store.transaction() as connection:
                    connection.execute('SET TRANSACTION READ ONLY')
                    entry['would_delete'] = connection.execute(f'SELECT count(*) AS n FROM memory.{table} t WHERE {predicate}', {'cutoff': cutoff}).fetchone()['n']
                continue
            statement = (f'WITH gone AS (DELETE FROM memory.{table} WHERE {key} IN (SELECT t.{key} FROM memory.{table} t WHERE {predicate} AND t.{key} > %(after)s '
                         f'ORDER BY t.{key} LIMIT %(batch)s FOR UPDATE SKIP LOCKED) RETURNING {key} AS id) SELECT count(*) AS n, max(id) AS last FROM gone')
            while True:
                with store.transaction() as connection:
                    result = connection.execute(statement, {'cutoff': cutoff, 'batch': batch, 'after': after}).fetchone()
                removed = result['n']
                if removed:
                    entry['deleted'] += removed
                    entry['batches'] += 1
                    after = result['last']
                if removed < batch:
                    break
        complete = True
    finally:
        if not dry_run:
            summary = {table: {'days': info['window_days'], 'deleted': info['deleted']} for table, info in report.items() if info['window_days'] is not None}
            if not complete:
                summary['complete'] = False
            with store.transaction() as connection:
                connection.execute('INSERT INTO memory.audit_events(action,resource_id) VALUES(%s,%s)', (PRUNE_AUDIT_ACTION, json.dumps(summary, sort_keys=True, separators=(',', ':'))))
    return {'status': 'dry_run' if dry_run else 'pruned', 'dry_run': dry_run, 'batch': batch, 'now': now.isoformat(), 'tables': report}


def audit_pruned_vectors(store, days, report):
    """The trace of the vectors that a command deleted, as `prune_tables` leaves its own."""
    if report['deleted']:
        with store.transaction() as connection:
            connection.execute('INSERT INTO memory.audit_events(action,resource_id) VALUES(%s,%s)', (PRUNE_AUDIT_ACTION, json.dumps({'embeddings': {'days': days, 'deleted': report['deleted']}}, separators=(',', ':'))))


PASSWORD_AUTH_REMOVED = 'password_auth_removed: Kairos has no passwords; people sign in with a linked Google identity. Nothing was changed'


# The commands on the identities, the role and the keys of a user (T-48): the status they print and the writer of the store that they call.
IDENTITY_COMMANDS = {
    'link-identity': ('identity_link_pending', lambda store, args: store.operator_link_identity(args.username, args.email)),
    'unlink-identity': ('identity_unlinked', lambda store, args: store.operator_unlink_identities(args.username, args.email)),
    'set-admin': ('admin_set', lambda store, args: store.operator_set_admin(args.username, not args.off)),
    'list-identities': ('identities', lambda store, args: {'users': store.operator_list_identities(args.username)}),
    'revoke-keys': ('keys_revoked', lambda store, args: store.operator_revoke_keys(args.username)),
    'revoke-legacy-keys': ('legacy_keys_revoked', lambda store, args: store.operator_revoke_legacy_keys(args.dry_run)),
}


# The text generation of the quick package (CA-76): the same change as the panel; the job `reconfigure` applies it. No option takes a key.
GENERATION_COMMANDS = {
    'generation-status': ('generation', lambda store, settings, args: generation.operator_state(store, settings)),
    'generation-request': ('generation_requested', lambda store, settings, args: generation.operator_request(store, settings, {name: getattr(args, name) for name in generation.FIELDS})),
    'generation-cancel': ('generation_cancelled', lambda store, settings, args: generation.operator_cancel(store, settings)),
}


RESTORED_NAME = re.compile(r'memory_restore_[a-z0-9_]{1,40}|agent_memory_before_[a-z0-9_]{1,40}')


UNTOLD_SHOWN = 20  # of the versions that cannot be told, the ones that the report names


def _readable(read):
    """What a reading of the database in use says, or None when it cannot be read."""
    import psycopg
    try:
        return read()
    except (psycopg.Error, StoreUnavailable):
        return None


def _needed(restored, read):
    """A reading without which nobody knows what was withdrawn. `restore_in_use_unreadable` is said only of a database that is damaged: neither of one that is slow, nor when PostgreSQL itself does not
    answer (one that a damaged page brings down starts again: the other database says when)."""
    import psycopg
    try:
        return read()
    except psycopg.errors.QueryCanceled:
        raise
    except psycopg.Error:
        pass
    except StoreUnavailable:
        for attempt in range(10):
            if _readable(lambda: restoring.clock(restored)):
                break
            time.sleep(3)
        else:
            raise
    raise MemoryError('restore_in_use_unreadable', 'The database in use cannot be read', 409)


def withdraw_again(store, restored, args):
    """`restore-withdrawn`: `store` is the database in use and `restored` the one that takes its place. The erasures go first: they need an active administrator."""
    report = {'status': 'dry_run' if args.dry_run else 'closed', 'undecided': []}
    if args.unknown:
        there = restoring.open_state(restored)
        closing, targets = restoring.nothing_known(there, args.keep_keys), []
        now, found = _readable(lambda: restoring.open_state(store)), _readable(lambda: restoring.erasures(store))
        report['read'] = {'access': bool(now and now['users']), 'texts': found is not None}
        if report['read']['access']:
            closing = restoring.and_known(closing, there, now)
            report['users_only_in_use'] = restoring.missing_users(restored, now)
        if found:
            targets, report['undecided'], untold = restoring.erased_since(found, restored, args.project_erased, args.project_kept)
            report.update(untold=untold[:UNTOLD_SHOWN], untold_total=len(untold))
    else:
        now = _needed(restored, lambda: restoring.open_state(store))
        report['users_only_in_use'] = restoring.missing_users(restored, now)
        if args.since:
            saved = json.loads(args.since.read_text(encoding='utf-8'))
            closing = restoring.closed_since(store, restored, saved['at'], restoring.to_close(saved['open'], now))
            report['still_open'] = restoring.still_open(restored, now, closing)
            targets, report['undecided'], untold = restoring.erased_since(restoring.erasures(store, saved['at']), restored, args.project_erased, args.project_kept)
            report.update(untold=untold[:UNTOLD_SHOWN], untold_total=len(untold))
        else:
            closing = restoring.to_close(restoring.open_state(restored), now)
            was = json.loads(args.copy_erased.read_text(encoding='utf-8')) if args.copy_erased else restoring.erased_state(restored)
            if args.dry_run:
                report['copy_erased'] = was
            targets, report['undecided'] = restoring.to_erase(was, _needed(restored, lambda: restoring.erased_state(store)), args.project_erased, args.project_kept)
    if args.dry_run or report['undecided']:
        report['status'] = 'undecided' if report['undecided'] else 'dry_run'
        return {**report, 'erase': len(targets), 'close': {name: len(found) for name, found in closing.items()}}
    report['erased'] = restoring.erase_again(restored, targets)
    report['closed'] = restoring.withdraw(restored, closing, args.accept_no_admin)
    # What `--undo` compares with, one day: how this database was when it began to be used.
    report['saved'] = {'at': restoring.clock(restored), 'open': restoring.open_state(restored)}
    return report


def whole_number(highest):
    """An argparse type: a whole number from 0 to `highest` (a limit of `set-key-limits`)."""
    def parse(text):
        if not text.isascii() or not text.isdigit() or int(text) > highest:
            raise argparse.ArgumentTypeError(f'a whole number between 0 and {highest}')
        return int(text)
    return parse


def main(argv=None):
    parser = argparse.ArgumentParser(description='Manage only the isolated memory platform database')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('migrate')
    bootstrap = commands.add_parser('bootstrap', help='Create the first administrator on an empty database. The account has no password: it enters with the Google identity linked to it')
    bootstrap.add_argument('--username', default='admin')
    bootstrap.add_argument('--google-email', metavar='E', help='The first login with the Google account of this verified address enters as this administrator, within MEMORY_INVITE_TTL (72 hours). Without it nobody can enter until link-identity')
    bootstrap.add_argument('--password-file', help=argparse.SUPPRESS)  # refused: the account has no password (T-43)
    bootstrap.add_argument('--with-projects', action='store_true', help='Create allowlisted project shells; capture stays off')
    set_password = commands.add_parser('set-password', help='Removed: exits with password_auth_removed and changes nothing')
    for option in ('--username', '--password-file'):
        set_password.add_argument(option, help=argparse.SUPPRESS)
    for option in ('--legacy-cost', '--revoke-keys'):
        set_password.add_argument(option, action='store_true', help=argparse.SUPPRESS)
    for name, verb in (('disable-user', 'Disable --username: every session of the user is closed and its API keys stop working while it is disabled; never the last active administrator that can enter (link-identity gives another one an account)'),
                       ('enable-user', 'Enable --username again: the API keys that were not revoked work again, the sessions closed by disable-user do not')):
        commands.add_parser(name, help=verb).add_argument('--username', required=True)
    link = commands.add_parser('link-identity', help='Let the Google account of --email enter as --username: its first login within MEMORY_INVITE_TTL (72 hours) links it. Replaces the pending link of the address and the ones of the user')
    link.add_argument('--username', required=True)
    link.add_argument('--email', required=True)
    unlink = commands.add_parser('unlink-identity', help='Take the Google accounts of --username away and close its sessions; its API keys go on (revoke-keys). Never the last identity of the last administrator that can enter')
    unlink.add_argument('--username', required=True)
    which = unlink.add_mutually_exclusive_group(required=True)
    which.add_argument('--email', help='Only the accounts with this address')
    which.add_argument('--all', action='store_true', help='Every account of the user')
    set_admin = commands.add_parser('set-admin', help='Make --username a global administrator, or take the role away with --off; never the last administrator that can enter')
    set_admin.add_argument('--username', required=True)
    set_admin.add_argument('--off', action='store_true')
    commands.add_parser('list-identities', help='Users, their linked Google accounts and the links still pending').add_argument('--username')
    commands.add_parser('revoke-keys', help='Revoke every API key of --username').add_argument('--username', required=True)
    commands.add_parser('revoke-legacy-keys', help='Revoke at once every `mp_` key of a person, also in the grace of a rotation; not the tokens (`mpo_`) nor the keys of the server itself').add_argument(
        '--dry-run', action='store_true', help='Only list them, with their owner; change nothing')
    key_limits = commands.add_parser('set-key-limits', help='Give one API key limits of its own (CA-18), replacing the ones it had: the names given; the others take the global values. '
                                     '0 switches a limit off for the key. --clear takes the key back to the global values. There is no route of /v1 for it')
    key_limits.add_argument('--key-id', required=True)
    for name, highest in KEY_LIMITS.items():
        key_limits.add_argument('--' + name.replace('_', '-'), dest=name, type=whole_number(highest), metavar='N', help=f'0 to {highest}')
    key_limits.add_argument('--clear', action='store_true')
    commands.add_parser('generation-status', help='The provider and the model that write text, whether there is a key (never the key) and the change that waits')
    ask = commands.add_parser('generation-request', help='Leave a change of the text generation for the job `reconfigure` of the quick package, which applies it and asks for the key')
    ask.add_argument('--provider', required=True, choices=generation.PROVIDERS)
    ask.add_argument('--model', default='')
    ask.add_argument('--endpoint', default='', help='Base URL of a compatible server, only with --provider local')
    ask.add_argument('--extraction', action='store_true', help='Extract learnings from the captures')
    ask.add_argument('--answers', action='store_true', help='Generated answers over a corpus')
    commands.add_parser('generation-cancel', help='Withdraw the change that waits')
    backfill = commands.add_parser('backfill-chunks', help='Queue embed jobs for current resources without fragments (idempotent, resumable)')
    backfill.add_argument('--batch', type=int, default=200, help='Jobs queued per transaction (1..5000)')
    backfill.add_argument('--max-jobs', type=int, default=None, help='Stop after queueing this many jobs; run again to continue')
    backfill.add_argument('--project', default=None, help='Only this project id')
    backfill.add_argument('--retry-failed', action='store_true', help='Also queue again the jobs that already failed (otherwise they are only counted)')
    prune = commands.add_parser('prune-tables', help='Delete old rows of the tables that only grow, in batches, by the MEMORY_RETENTION_*_DAYS windows (P-03)')
    prune.add_argument('--dry-run', action='store_true', help='Only report what each table would lose; nothing is written')
    prune.add_argument('--batch', type=int, default=1000, help=f'Rows deleted per transaction (1..{PRUNE_BATCH_MAX})')
    prune.add_argument('--table', action='append', choices=sorted([*RETENTION_TABLES, 'embeddings']), help='Only this table (repeatable); default: every table that has a window. `embeddings`: the vectors, with their fragments, of what is no longer current, by MEMORY_PRUNE_VECTORS_DAYS')
    erase = commands.add_parser('erase-text', help='Erase for good the text of a memory, of one of its versions, of an event, of a document or of a whole project, with everything made from it. '
                                'Without --confirm it only shows what it would erase and changes nothing')
    erase.add_argument('--project', help='The project; an --event already says it')
    what = erase.add_mutually_exclusive_group(required=True)
    what.add_argument('--memory', metavar='ID', help='Every version of this memory, or only --version')
    what.add_argument('--event', metavar='ID', help='The version of the memory that this event wrote, with its copies recovered from the trash and the withdrawals on top of them')
    what.add_argument('--document', metavar='ID', help='Every version of this document')
    what.add_argument('--whole-project', action='store_true', help='Every text of the project; the project, its members and its identifiers stay')
    erase.add_argument('--version', type=int, metavar='N', help='With --memory: only this version, with its copies recovered from the trash and the withdrawals on top of them. If it reaches the current one the memory is withdrawn. '
                       'To erase what is in the trash, leave it out')
    erase.add_argument('--confirm', action='store_true', help='Erase. It cannot be undone; it needs --as and --reason')
    erase.add_argument('--as', dest='operator', metavar='USER', help='The active administrator who answers for the erasure: the audit keeps it')
    erase.add_argument('--reason', help='Why, for the audit. Never write in it what you are erasing')
    retire = commands.add_parser('kairos-it-retire', help='Remove an isolated integration project and its service actor')
    retire.add_argument('--project', required=True)
    integration = commands.add_parser('kairos-it-provision', help='Create a fresh isolated project and a two-hour read/write service key')
    integration.add_argument('--project', required=True)
    integration.add_argument('--credential-file', required=True, type=Path, help='New private file for the token (0600)')
    provision = commands.add_parser('probe-provision', help='Make the project kairos-probe and a key that reaches only it (read and write), idempotent; the token goes to --key-file, never to the output')
    provision.add_argument('--key-file', default=os.environ.get('MEMORY_PROBE_KEY_FILE', round_trip.DEFAULT_KEY_FILE), help='Where the token of the probe key is kept (0600)')
    provision.add_argument('--as', dest='operator', default=None, help='Username of the administrator that makes the project kairos-probe (default: the first enabled administrator); the key is owned by the service account kairos-probe, never by this user')
    probe = commands.add_parser('probe', help='Round trip through /v1 with the probe key: write a synthetic note, wait for its embed receipt, search for it, retire it; exit 1 with probe_failed and the stage when any fails')
    probe.add_argument('--url', default=None, help='Where /v1 answers (default MEMORY_PROBE_URL or http://memory-api:8790)')
    probe.add_argument('--key-file', default=os.environ.get('MEMORY_PROBE_KEY_FILE', round_trip.DEFAULT_KEY_FILE), help='The probe key written by probe-provision')
    probe.add_argument('--metrics-file', default=os.environ.get('MEMORY_PROBE_METRICS_FILE', round_trip.DEFAULT_METRICS_FILE), help='Where kairos_probe_* are written for a textfile collector (empty: nowhere)')
    probe.add_argument('--loop', action='store_true', help='Repeat the probe: one run, then MEMORY_PROBE_INTERVAL seconds (default 300) of wait, so the period is the duration of a run plus the interval: what the memory-probe service runs. A failed run is reported (probe_failed, queue_stuck) and the next one runs; only a stop of the service ends it (probe_interrupted)')
    probe.add_argument('--heartbeat-file', default=None, help='With --loop: the file the loop touches at the start and the end of every cycle, which the healthcheck of memory-probe reads (default MEMORY_PROBE_HEARTBEAT_FILE, else next to the metrics file with the suffix .heartbeat)')
    commands.add_parser('inspect')
    commands.add_parser('content-manifest')
    backup = commands.add_parser('backup', help='pg_dump to a new file with its manifest <file>.json (sha256, bytes, schema version, time, counts)')
    backup.add_argument('--output', required=True)
    backup.add_argument('--prune', action='store_true', help='After the copy, delete the older verified copies of this tool beyond the --keep newest (never anything else)')
    backup.add_argument('--keep', default=None, help='With --prune: copies to keep, 1 or more (default MEMORY_BACKUP_KEEP, 7)')
    cycle = commands.add_parser('backup-cycle', help='A copy, encrypted, verified, sent to MEMORY_BACKUP_DESTINATION (dir: or rclone:) and verified there, with the retention of both places (--loop: every MEMORY_BACKUP_INTERVAL)')
    cycle.add_argument('--output-dir', default='/backups', help='Where the local copies are written and kept (default /backups, the volume of the service)')
    cycle.add_argument('--loop', action='store_true', help='Repeat the cycle every MEMORY_BACKUP_INTERVAL (default 24h); a failed cycle is reported and the next one retries')
    cycle.add_argument('--prune-tables', action='store_true', help='At the end of each cycle also run prune-tables with the MEMORY_RETENTION_*_DAYS windows')
    verify = commands.add_parser('verify-backup', help='Recompute the sha256 of a copy and compare it with its manifest (never decrypts)')
    verify.add_argument('--backup', required=True)
    verify.add_argument('--manifest', default=None, help='The manifest of the ENCRYPTED copy (<copy>.age.json) when --backup is its decrypted dump: its sha256 is compared with content_sha256')
    withdrawn = commands.add_parser('restore-withdrawn', help='For scripts/restore-memory.py: in a restored database that nobody uses yet, close again the access and erase again the texts that '
                                    'were withdrawn after its copy, as the current database (MEMORY_DSN) says. It never gives access')
    withdrawn.add_argument('--target-dsn-file', required=True, help='The restored database')
    withdrawn.add_argument('--since', type=Path, metavar='FILE', help='To go back: what was open when the databases were exchanged; only what was withdrawn since counts')
    withdrawn.add_argument('--unknown', action='store_true', help='The current database cannot be read: close every session, key, invitation and sign-in in course')
    withdrawn.add_argument('--keep-keys', action='store_true', help='With --unknown: the keys stay as in the copy, also one that was revoked after it')
    withdrawn.add_argument('--accept-no-admin', action='store_true', help='Go on when no administrator that can sign in would be left')
    withdrawn.add_argument('--project-erased', action='append', default=[], metavar='ID', help='This project was erased whole after the copy: erase it again')
    withdrawn.add_argument('--project-kept', action='append', default=[], metavar='ID', help='This project was not erased whole: only the memories and documents that were')
    withdrawn.add_argument('--copy-erased', type=Path, metavar='FILE', help='`copy_erased` of a --dry-run on the same database, so as not to read all of its versions again')
    withdrawn.add_argument('--dry-run', action='store_true', help='Only say how many of each there are')
    restore = commands.add_parser('restore-check')
    restore.add_argument('--backup', required=True)
    restore.add_argument('--target-dsn-file', required=True)
    restore.add_argument('--from-manifest', nargs='?', const='auto', default=None, metavar='MANIFEST',
                         help='Verify the copy against <backup>.json (or against MANIFEST, the manifest of the ciphertext, when --backup is its decrypted dump) and compare the restored tables with the counts recorded there (one snapshot with the dump) instead of with the live database, which is then never read')
    args = parser.parse_args(argv)
    if args.command == 'set-password' or (args.command == 'bootstrap' and args.password_file):
        raise SystemExit(PASSWORD_AUTH_REMOVED)  # before any file or database is opened
    if args.command == 'erase-text':
        if not args.event and not args.project:
            parser.error('--project is needed')
        if args.version is not None and not args.memory:
            parser.error('--version only applies with --memory')
        if args.confirm and not (args.operator and args.reason):
            parser.error('--confirm needs --as USER and --reason TEXT, for the audit; nothing was erased')
    if args.command == 'prune-tables':
        if not 1 <= args.batch <= PRUNE_BATCH_MAX:
            parser.error(f'--batch must be an integer between 1 and {PRUNE_BATCH_MAX}')
        try:
            windows, vectors_days = retention_windows(), prune_vectors_days()
        except ValueError as error:
            parser.error(str(error))  # a clear message and nothing touched
    if args.command == 'backup-cycle':  # every setting is validated before a copy exists
        try:
            def setting(read, code):
                try:
                    return read()
                except ValueError as error:
                    raise BackupError(code, str(error)) from None
            destination = parse_destination(backup_destination())
            remote_keep, keep = setting(backup_remote_keep, 'backup_keep_invalid'), setting(backup_keep, 'backup_keep_invalid')
            interval = setting(backup_interval_seconds, 'backup_config_invalid')
            require_encryption = setting(backup_require_encryption, 'backup_config_invalid')
            recipients_file = backup_recipients_file()
            if encryption_plan(recipients_file, require_encryption) is None:  # whatever MEMORY_BACKUP_REQUIRE_ENCRYPTION says: an external copy is never sent in the clear
                raise BackupError('backup_encryption_required', 'backup-cycle sends the copies to an external destination and only sends encrypted ones: set MEMORY_BACKUP_RECIPIENTS_FILE (public recipients); nothing was written or sent')
        except BackupError as error:
            record_failure(Path(args.output_dir).resolve())  # a restarting service must not leave the metric of its last good cycle at 1
            operation_status.finished('backup', False, error.code)  # and the alerts and the portal have to hear that it does not start
            raise SystemExit(f'{error.code}: {error}') from None
        if args.prune_tables:
            try:
                windows, vectors_days = retention_windows(), prune_vectors_days()
            except ValueError as error:
                record_failure(Path(args.output_dir).resolve())  # the same refusal at start as the settings above: the metric of the last good cycle is not left at 1
                operation_status.finished('backup', False, 'retention_invalid')
                parser.error(str(error))
    if args.command == 'verify-backup':  # needs no database: it reads the copy and its manifest
        try:
            manifest = verify_backup(Path(args.backup), backup_recipients_file(), args.manifest)
        except BackupError as error:
            raise SystemExit(f'{error.code}: {error}') from None
        content = manifest['verified'] == 'content'  # a decrypted dump: what was checked is the content, not the ciphertext
        print(json.dumps({'status': 'verified', 'verified': manifest['verified'], 'path': str(Path(args.backup).resolve()),
                          'bytes': manifest['content_bytes' if content else 'bytes'], 'sha256': manifest['content_sha256' if content else 'sha256'],
                          'encrypted': manifest['encrypted'], 'schema_version': manifest['schema_version'], 'created_at': manifest['created_at']}, sort_keys=True))
        return
    if args.command == 'probe':  # needs no database: it only speaks /v1 with its own key
        observability.configure_logging()  # `probe_failed` goes to stderr as one JSON line
        def open_store():  # the retired notes of kairos-probe are purged through the database this command already has settings for; no database is no failure of the probe
            settings = Settings.from_env()
            return Store(guarded_dsn(settings.dsn), project_maps=settings.project_maps, embedding_enabled=True)
        def run_once():
            """One probe: its report is printed and the verdict is the message an exit would carry (None: all fine)."""
            report = round_trip.probe_command(args.url, args.key_file, args.metrics_file, store_factory=open_store)
            if report.get('code') not in ('interrupted', 'busy'):  # those two did not get to check anything
                operation_status.finished('probe', report['status'] == 'probe_ok', report.get('code'))
            print(json.dumps(report, sort_keys=True), flush=True)
            if report['status'] != 'probe_ok':
                hint = ' (the proxy in front of the API refused the request, not the key: see Cloudflare in docs/server-install.md)' if report['code'] == 'blocked_by_proxy' else ''  # T-11 (CA-01)
                return report, 'probe_failed: stage=%s code=%s%s' % (report['stage'], report['code'], hint)
            if report.get('metrics_written') is False:  # the probe worked but the file a monitor reads did not change: that is a failure of the check
                return report, 'probe_metrics_failed: the metrics file could not be written'
            if (report.get('queue') or {}).get('stuck'):  # the round trip worked but the jobs queue holds a job that has waited longer than MEMORY_QUEUE_STUCK_SECONDS
                return report, 'queue_stuck: oldest_pending_seconds=%s threshold_seconds=%s' % (report['queue']['oldest_pending_seconds'], report['queue']['threshold_seconds'])
            return report, None
        if not args.loop:
            report, verdict = run_once()
            if verdict:
                raise SystemExit(verdict)
            return
        try:
            interval = round_trip.probe_interval()
        except round_trip.ProbeError as error:
            operation_status.finished('probe', False, error.code)
            raise SystemExit('%s: %s' % (error.code, error)) from None
        try:
            limit = round_trip.probe_timeout()
        except round_trip.ProbeError:  # each run fails and says so; the longest one allowed gives the margin
            limit = round_trip.TIMEOUT_RANGE[1]
        beat = round_trip.heartbeat_path(args.metrics_file, args.heartbeat_file)
        done, stopped = 0, False
        try:
            with round_trip.terminate_as_interrupt():  # SIGTERM is Ctrl-C for the whole life of the loop, the wait between runs included (it is where the loop spends nearly all its time)
                while LOOP_CYCLES is None or done < LOOP_CYCLES:
                    done += 1
                    operation_status.started('probe', interval, 3 * interval + round_trip.cycle_bound(limit))  # each time: the file may have been lost, and without it nobody would know that it is late
                    round_trip.write_heartbeat(beat)  # the healthcheck reads this file, which only the loop writes (a manual `admin probe` also writes the .prom)
                    report, verdict = run_once()
                    round_trip.write_heartbeat(beat)
                    if verdict:
                        print(verdict, file=sys.stderr, flush=True)  # the service stays up: the metric, the event and this line are the alert; the next run retries
                    if report.get('code') == 'interrupted' or report.get('interrupted'):  # a stop reached the run or what follows it: the note is retired and the result is in the file
                        stopped = True
                        break
                    if LOOP_CYCLES is None or done < LOOP_CYCLES:
                        time.sleep(interval)
        except KeyboardInterrupt:  # a stop of the service in the wait, or between two lines of the loop
            stopped = True
        if stopped:
            raise SystemExit('probe_interrupted: the service was stopped')
        return
    try:
        settings = Settings.from_env()
        dsn = guarded_dsn(settings.dsn)
        store = Store(dsn, project_maps=settings.project_maps, embedding_enabled=True)
    except Exception:
        if args.command == 'backup-cycle':  # a setting of the environment that is invalid (MEMORY_MAX_ATTEMPTS=0): nothing ran, and the metric of the last good cycle must not stay at 1
            record_failure(Path(args.output_dir).resolve())
            operation_status.finished('backup', False, 'settings_invalid')
        raise
    if args.command == 'migrate':
        store.migrate()
        print(json.dumps({'status': 'migrated'}))
    elif args.command == 'backfill-chunks':
        if not getattr(settings, 'embed_enabled', True):
            print(json.dumps({'status': 'skipped', 'reason': 'embeddings_disabled', 'enqueued': 0}))
        else:
            print(json.dumps(dict(backfill_chunks(store, settings.embedding_model, batch=args.batch, max_jobs=args.max_jobs, project=args.project, retry_failed=args.retry_failed), status='backfilled'), sort_keys=True))
    elif args.command == 'erase-text':
        observability.configure_logging()  # `erase_statistics_failed` and `erase_watch_failed` go to stderr as one JSON line
        try:
            target = erasure.resolve(store, project=args.project, event=args.event, memory=args.memory, version=args.version, document=args.document, whole_project=args.whole_project)
            report = erasure.erase(store, target, round_trip.admin_actor(store, args.operator), args.reason) if args.confirm else erasure.rehearse(store, target)
        except (MemoryError, round_trip.ProbeError) as error:
            raise SystemExit(f'erase_text_failed: {error.code}: {error}. Nothing was erased') from None
        print(json.dumps(report, sort_keys=True))
    elif args.command == 'kairos-it-retire':
        try:
            project = ProjectInput(id=args.project, title='Kairos integration test')
            retire_it_service(store, round_trip.admin_actor(store), project.id)
        except Exception:
            raise SystemExit('kairos_it_retire_failed') from None
        print(json.dumps({'status': 'retired'}))
    elif args.command == 'kairos-it-provision':
        try:
            project = ProjectInput(id=args.project, title='Kairos integration test')
            operator = round_trip.admin_actor(store)
            with open(args.credential_file, 'x', encoding='ascii', opener=lambda path, flags: os.open(path, flags, 0o600)) as destination:
                try:
                    expires = provision_it_service(store, operator, project.id, destination)
                except Exception:
                    destination.close()
                    args.credential_file.unlink()
                    raise
        except Exception:
            raise SystemExit('kairos_it_provision_failed: requires a new project and a new private file') from None
        print(json.dumps({'status': 'provisioned', 'expires_at': expires}))
    elif args.command == 'probe-provision':
        try:
            print(json.dumps(round_trip.provision(store, args.key_file, operator=args.operator), sort_keys=True))
        except round_trip.ProbeError as error:
            raise SystemExit(f'{error.code}: {error}') from None
    elif args.command == 'prune-tables':
        wanted = None if args.table is None else [table for table in args.table if table != 'embeddings']
        report = prune_tables(store, windows, batch=args.batch, dry_run=args.dry_run, tables=wanted)
        if args.table is None or 'embeddings' in args.table:
            vectors = report['tables']['embeddings'] = prune_vectors(store, vectors_days, dry_run=args.dry_run)
            audit_pruned_vectors(store, vectors_days, vectors)
        print(json.dumps(report, sort_keys=True))
    elif args.command == 'bootstrap':
        store.invite_ttl = settings.invite_ttl
        try:
            actor = store.bootstrap_user(args.username, args.google_email)
        except MemoryError as error:
            raise SystemExit(f'bootstrap_failed: {error.code}') from None
        projects = []
        if args.with_projects:
            for project_id in settings.project_maps:
                store.create_project(actor, {'id': project_id, 'title': project_id})
                projects.append(project_id)
        print(json.dumps({'status': 'bootstrapped', 'username': args.username, 'projects': projects, 'capture': 'off', 'login': 'google_link_pending' if args.google_email else 'google_identity_required'}))
    elif args.command in IDENTITY_COMMANDS:
        store.invite_ttl = settings.invite_ttl
        status, change = IDENTITY_COMMANDS[args.command]
        try:
            result = change(store, args)
        except MemoryError as error:
            raise SystemExit(f"{args.command.replace('-', '_')}_failed: {error.code}") from None
        print(json.dumps({'status': status, **result}, sort_keys=True))
    elif args.command in GENERATION_COMMANDS:
        status, change = GENERATION_COMMANDS[args.command]
        try:
            result = change(store, settings, args)
        except MemoryError as error:
            raise SystemExit(f"{args.command.replace('-', '_')}_failed: {error.code}") from None
        print(json.dumps({'status': status, **result}, sort_keys=True))
    elif args.command in ('disable-user', 'enable-user'):
        try:
            result = store.operator_set_disabled(args.username, args.command == 'disable-user')
        except MemoryError as error:
            raise SystemExit(f"{args.command.replace('-', '_')}_failed: {error.code}") from None
        print(json.dumps({'status': 'user_disabled' if result['disabled'] else 'user_enabled', **result}, sort_keys=True))
    elif args.command == 'set-key-limits':
        given = {name: getattr(args, name) for name in KEY_LIMITS if getattr(args, name) is not None}
        if args.clear == bool(given):
            parser.error('set-key-limits takes --clear or at least one limit, not both')
        try:
            result = store.set_key_limits(args.key_id, None if args.clear else given)
        except MemoryError as error:
            raise SystemExit(f'set_key_limits_failed: {error.code}') from None
        print(json.dumps({'status': 'key_limits_cleared' if result['limits'] is None else 'key_limits_set', **result}, sort_keys=True))
    elif args.command == 'inspect':
        print(json.dumps({'tables': inspect_store(store)}, sort_keys=True))
    elif args.command == 'content-manifest':
        print(json.dumps(content_manifest(store), sort_keys=True, default=str))
    elif args.command == 'backup':
        output = Path(args.output).resolve()
        try:
            keep = None
            if args.keep is not None and not args.prune:
                raise BackupError('backup_keep_invalid', '--keep only applies with --prune')
            if args.prune:  # validated before anything is written or deleted
                if args.keep is None:
                    try:
                        keep = backup_keep()
                    except ValueError as error:
                        raise BackupError('backup_keep_invalid', str(error)) from None
                else:
                    if not args.keep.strip().isascii() or not args.keep.strip().isdigit():
                        raise BackupError('backup_keep_invalid', '--keep must be a whole number of 1 or more')
                    keep = check_keep(int(args.keep))
            # Before any file exists: a copy that must be encrypted and cannot be fails here, in the clear it is never written.
            recipients_file = backup_recipients_file()
            try:
                require_encryption = backup_require_encryption()
            except ValueError as error:  # a typo in the requirement fails closed, with a code a script can test
                raise BackupError('backup_config_invalid', str(error)) from None
            recipients = encryption_plan(recipients_file, require_encryption)
            output = encrypted_name(output, recipients)
            plain = output.with_name(output.name[:-4]) if output.name.endswith('.age') else output  # the name is taken in either form
            if any(os.path.lexists(name) or os.path.lexists(manifest_path(name)) for name in (plain, plain.with_name(plain.name + '.age'))):
                parser.error('Backup destination already exists; choose a new filename')
            with pg_environment(dsn) as environment:
                report = create_backup(store, output, environment=environment, recipients=recipients)
                if keep is not None:
                    try:
                        report['prune'] = prune_backups(output.parent, keep, protect=output)
                    except (BackupError, OSError) as error:  # the copy exists and is valid: its report is printed whatever stopped the prune
                        code = error.code if isinstance(error, BackupError) else 'backup_prune_failed'
                        print(json.dumps(dict(report, prune={'status': 'failed', 'code': code}), sort_keys=True))
                        raise BackupError(code, str(error) if isinstance(error, BackupError) else f'the prune failed ({type(error).__name__})') from None
                print(json.dumps(report, sort_keys=True))
        except BackupError as error:
            raise SystemExit(f'{error.code}: {error}') from None
    elif args.command == 'backup-cycle':
        observability.configure_logging()  # `backup_offsite_failed` goes to stderr as one JSON line
        output_dir = Path(args.output_dir).resolve()

        def one_cycle():
            if args.loop:  # each time: the file may have been lost, and without it nobody would know that it is late
                operation_status.started('backup', interval, 2 * interval + 3600)
            try:
                report = cycle_body()
            except Exception as error:  # a failure before `run_cycle` took over (the recipients, the service file): the metric of the cycle says so too
                if not getattr(error, 'offsite_recorded', False):
                    record_failure(output_dir)
                operation_status.finished('backup', False, getattr(error, 'code', None))
                raise
            operation_status.finished('backup', True)
            return report

        def cycle_body():
            recipients = encryption_plan(recipients_file, require_encryption)  # each cycle: a rotated recipients file is picked up
            if recipients is None:
                raise BackupError('backup_encryption_required', 'backup-cycle only sends encrypted copies and MEMORY_BACKUP_RECIPIENTS_FILE lists no recipients')
            tables = {}

            def end_with_tables():
                if args.prune_tables:
                    try:
                        tables['prune_tables'] = {'status': prune_tables(store, windows)['status']}
                        vectors = prune_vectors(store, vectors_days, limit=DAILY_MAX)  # as the worker each day: the first time there may be years of them
                        audit_pruned_vectors(store, vectors_days, vectors)
                        tables['prune_tables']['vectors'] = vectors['deleted']
                    except Exception as error:  # the copy is made: what stopped the retention of the tables is a field of its report
                        tables['prune_tables'] = {'status': 'failed', 'error': type(error).__name__}
            with pg_environment(dsn) as environment:
                try:
                    report = run_cycle(lambda output: create_backup(store, encrypted_name(output, recipients), environment=environment, recipients=recipients),
                                       output_dir, destination, keep=keep, remote_keep=remote_keep, recipients_file=recipients_file)
                except CycleError as error:
                    end_with_tables()
                    error.report.update(tables)
                    raise
            end_with_tables()
            return dict(report, **tables)
        try:
            if args.loop:
                with terminate_as_exit():
                    run_loop(one_cycle, interval, cycles=LOOP_CYCLES)
            else:
                print(json.dumps(one_cycle(), sort_keys=True))
        except CycleError as error:
            print(json.dumps(error.report, sort_keys=True))
            raise SystemExit(f'{error.code}: {error}') from None
        except BackupError as error:
            raise SystemExit(f'{error.code}: {error}') from None
    elif args.command == 'restore-withdrawn':
        from psycopg.conninfo import conninfo_to_dict
        target = Path(args.target_dsn_file).read_text(encoding='utf-8').strip()
        if not RESTORED_NAME.fullmatch(conninfo_to_dict(target).get('dbname', '')):
            parser.error('The target must be a database that scripts/restore-memory.py made or put aside; the one in use is never changed')
        if args.keep_keys and not args.unknown or args.unknown and args.since:
            parser.error('--keep-keys needs --unknown, and --unknown does not go with --since')
        restored = Store(guarded_dsn(target))
        try:
            print(json.dumps(withdraw_again(store, restored, args), sort_keys=True))
        except MemoryError as error:
            raise SystemExit(f'{error.code}: {error}. The database in use has not changed') from None
    elif args.command == 'restore-check':
        target = Path(args.target_dsn_file).read_text(encoding='utf-8').strip()
        if target == settings.dsn:
            parser.error('Restore target must be a separate, freshly created memory_restore* database')
        from psycopg.conninfo import conninfo_to_dict
        source_info, target_info = conninfo_to_dict(settings.dsn), conninfo_to_dict(target)
        if target == settings.dsn or not target_info.get('dbname', '').startswith('memory_restore') or (target_info.get('dbname') == source_info.get('dbname') and target_info.get('host') == source_info.get('host')):
            parser.error('Restore target must be a separate, freshly created memory_restore* database')
        restored = Store(guarded_dsn(target))
        with restored.transaction() as connection:
            if connection.execute("SELECT 1 FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema') LIMIT 1").fetchone():
                parser.error('Restore target must be empty; no cleanup or overwrite is performed')
        if args.from_manifest:
            try:
                manifest = verify_backup(Path(args.backup), manifest_file=None if args.from_manifest == 'auto' else args.from_manifest)
                if manifest['encrypted'] and manifest['verified'] != 'content':
                    raise BackupError('backup_encrypted', 'This copy is encrypted: decrypt it with the private key (which is not on this host) and restore the plain dump')
            except BackupError as error:
                raise SystemExit(f'{error.code}: {error}') from None
            before = manifest['fingerprints']
        else:
            before = store_fingerprints(store)
        with pg_environment(guarded_dsn(target)) as environment:
            # As in the migration: with the memory that PostgreSQL gives by default the indexes of the vectors are built on disk, and in parallel they ask for more shared memory than the container has.
            environment['PGOPTIONS'] = f'-c maintenance_work_mem={migration_maintenance_work_mem()} -c max_parallel_maintenance_workers=0'
            subprocess.run(['pg_restore', '--dbname=service=memory', '--no-owner', '--no-acl', '--exit-on-error', str(Path(args.backup).resolve())], env=environment, check=True, capture_output=True)
        after = store_fingerprints(restored)
        if before != after:
            if args.from_manifest:
                differing = sorted(table for table in set(before) | set(after) if before.get(table) != after.get(table))
                raise SystemExit('backup_restore_mismatch: the restored tables differ from the manifest of the copy: ' + ', '.join(differing))
            raise RuntimeError('Restore data fingerprints differ; inspect the isolated restored database')
        with restored.transaction() as connection:
            connection.execute('ANALYZE')  # a restored database has no statistics, and what is withdrawn in it and the first searches would go without them
        print(json.dumps({'status': 'restored_and_content_verified', 'tables': after}, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Connection/provider errors may contain passwords or DSNs. Do not print them.
        raise SystemExit(f'Administration failed ({type(exc).__name__}); no credentials are printed.') from None
