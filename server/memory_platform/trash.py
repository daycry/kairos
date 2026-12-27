"""The trash of a project: what a person withdrew, and how it comes back (T-13 of memory-learning, design.md 4.10).

To withdraw puts a new version on top and deletes no text, so there is no table of its own: N is the version that has the text and N+1 the withdrawal. To recover writes N+2 with what N says, after
the same checks as an ingestion, and brings back what was extracted from it. A text that `admin erase-text` took away is neither listed nor recovered, and an identifier of it answers as one that
never existed."""
import base64
import json
import uuid

from psycopg import errors as pg_errors

from .auth_scope import invalidate_auth
from .errors import STORE_BUSY_MESSAGE, MemoryError, NotFound
from .review import forget_proposals, read_cursor
from .store_common import canonical, digest
from .store_ingest import admit_capture, capture_mode_of, is_technical, keeps_extracted, screen, write_version
from .store_jobs import BACKFILL_ENQUEUE

LOCK_TIMEOUT = '10s'  # of each wait of a recovery: past it the client is told to repeat it

# The predicate of the index `memory_items_trash` (`trash_schema.py`): the query has to say it for the planner to use it.
TRASHED = "deleted AND event_type = 'delete' AND superseded_by IS NULL AND version > 1 AND NOT payload ? 'erased'"

# In two steps: first the rows of the page, from the index; then, by key, what each one needs. With a plain JOIN PostgreSQL reads every version of every memory, index or not.
LIST = f"""WITH page AS MATERIALIZED (
    SELECT project_id, id, version, occurred_at, parent_item_id, archived_at FROM memory.memory_items
    WHERE project_id = %(project)s AND {TRASHED}
      AND (occurred_at, id) < (COALESCE(%(at)s::timestamptz, 'infinity'), %(last)s::text)
    ORDER BY occurred_at DESC, id DESC LIMIT %(limit)s)
SELECT p.id, p.version, p.occurred_at, p.parent_item_id, p.archived_at, n.title, n.validation_status, n.canonical_hash, n.asked,
       k.id AS child, k.deleted AS child_deleted, k.parent_version, k.parent_hash, k.event_type AS child_event, k.archived_at AS child_archived, k.superseded_by AS child_replaced, k.erased AS child_erased, s.live
FROM page p
LEFT JOIN LATERAL (
    SELECT v.body->'payload'->>'title' AS title, v.body->'payload'->>'validation_status' AS validation_status, v.canonical_hash, v.body->'generate' = 'true'::jsonb AS asked
    FROM memory.item_versions v WHERE v.project_id = p.project_id AND v.item_id = p.id AND v.version = p.version - 1 AND NOT v.body->'payload' ? 'erased' OFFSET 0) n ON true
LEFT JOIN LATERAL (
    SELECT k.id, k.deleted, k.parent_version, k.parent_hash, k.event_type, k.archived_at, k.superseded_by,
           EXISTS(SELECT 1 FROM memory.item_versions h WHERE h.project_id = p.project_id AND h.item_id = k.id AND h.body->'payload' ? 'erased') AS erased
    FROM memory.memory_items k WHERE k.project_id = p.project_id AND k.parent_item_id = p.id OFFSET 0) k ON true
LEFT JOIN LATERAL (
    SELECT s.deleted IS FALSE AND s.superseded_by IS NULL AS live FROM memory.memory_items s WHERE s.project_id = p.project_id AND s.id = p.parent_item_id OFFSET 0) s ON true
ORDER BY p.occurred_at DESC, p.id DESC"""


def _fate(version, content_hash, asked, archived, child, returns=True):
    """What happens to what was extracted from a memory whose version `version` comes back: `returns`, `stays_out` (there was one, or one was asked for, and it can be asked again) or None
    (nothing to offer). `child`: the extracted memory, or None; one that another memory had replaced was not to be seen before the withdrawal either. `returns`: false when the filter of today would
    change it."""
    if child and (child['erased'] or not child['deleted'] or child['superseded_by']):
        return None
    fell = child and child['parent_version'] == version and child['parent_hash'] == content_hash and child['event_type'] != 'delete'
    if fell and returns:
        return 'returns'
    if (child or asked) and not (archived or child and child['archived_at']):
        return 'stays_out'
    return None


def page(store, actor, project_id, limit=50, cursor=None):
    """`GET /v1/projects/{id}/trash`: the newest withdrawal first. It shows titles, so it needs `read` as well as `write`."""
    at, last = read_cursor(cursor, [project_id])
    with store.transaction() as c:
        for permission in ('write', 'read'):
            store._require(c, actor, project_id, permission)
        rows = c.execute(LIST, {'project': project_id, 'limit': limit + 1, 'at': at, 'last': last}).fetchall()
    more, rows = len(rows) > limit, rows[:limit]
    items = []
    for row in rows:
        if row['canonical_hash'] is None:
            continue  # nothing under the withdrawal
        child = row['child'] and {'deleted': row['child_deleted'], 'parent_version': row['parent_version'], 'parent_hash': row['parent_hash'], 'event_type': row['child_event'],
                                  'archived_at': row['child_archived'], 'superseded_by': row['child_replaced'], 'erased': row['child_erased']}
        items.append({'item_id': row['id'], 'version': row['version'], 'title': row['title'] or '', 'validation_status': row['validation_status'] or 'observed', 'withdrawn_at': row['occurred_at'],
                      'extracted_from': row['parent_item_id'], 'source': None if row['parent_item_id'] is None else 'live' if row['live'] else 'gone',
                      'extracted': _fate(row['version'] - 1, row['canonical_hash'], row['asked'], row['archived_at'], child)})
    following = {'v': 1, 'of': [project_id], 'at': rows[-1]['occurred_at'].isoformat(), 'id': rows[-1]['id']} if more else None
    return {'items': items, 'next_cursor': base64.urlsafe_b64encode(json.dumps(following, separators=(',', ':')).encode()).decode().rstrip('=') if more else None, 'has_more': more}


def restore(store, actor, project_id, item_id, version, extract=False):
    """`POST /v1/projects/{id}/trash/{item}/restore`. `version`: the one of the withdrawal, which the list gives. Repeating it answers the same and writes nothing."""
    try:
        with store.transaction() as c:
            store._require(c, actor, project_id, 'write')
            return _restore(store, c, actor, project_id, item_id, version, extract)
    except (pg_errors.LockNotAvailable, pg_errors.DeadlockDetected):
        raise MemoryError('store_busy', STORE_BUSY_MESSAGE, 503, retry_after=1) from None


def _version(c, project_id, item_id, version):
    row = c.execute('SELECT canonical_hash, body FROM memory.item_versions WHERE project_id = %s AND item_id = %s AND version = %s', (project_id, item_id, version)).fetchone()
    return row if row and 'erased' not in row['body'].get('payload', {}) else None


def _lock(c, project_id, item_id):
    """The memory, its source and what was extracted from it, locked in the order of the writers they can meet. Returns `(memory, source, extracted)`, each one None when there is none."""
    # The worker locks its job before the memory: the jobs of the vector of what was extracted go first, or both wait for each other.
    c.execute("""SELECT 1 FROM memory.jobs WHERE project_id = %s AND item_id = ANY(ARRAY(SELECT id FROM memory.memory_items WHERE project_id = %s AND parent_item_id = %s))
        AND destination = 'embed' AND resource_type = 'item' ORDER BY id FOR UPDATE""", (project_id, project_id, item_id))
    named = c.execute('SELECT parent_item_id FROM memory.memory_items WHERE project_id = %s AND id = %s', (project_id, item_id)).fetchone()
    source = None
    if named and named['parent_item_id']:  # a source before what was extracted from it, as an ingestion and an extraction do
        source = c.execute('SELECT * FROM memory.memory_items WHERE project_id = %s AND id = %s FOR SHARE', (project_id, named['parent_item_id'])).fetchone()
    memory = c.execute('SELECT * FROM memory.memory_items WHERE project_id = %s AND id = %s FOR UPDATE', (project_id, item_id)).fetchone()
    child = c.execute('SELECT * FROM memory.memory_items WHERE project_id = %s AND parent_item_id = %s FOR UPDATE', (project_id, item_id)).fetchone()
    return memory, source, child


def _passes(payload, session_id, agent_id, capture=None):
    """Whether the filter of today would leave all of it as it is."""
    try:
        return not screen(payload, session_id, agent_id, capture)[1]
    except MemoryError:
        return False


def _restore(store, c, actor, project_id, item_id, version, extract):
    c.execute("SELECT set_config('lock_timeout', %s, true)", (LOCK_TIMEOUT,))
    c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('item:' + project_id + ':' + item_id,))
    project = c.execute('SELECT * FROM memory.projects WHERE id = %s FOR SHARE', (project_id,)).fetchone()
    memory, source, child = _lock(c, project_id, item_id)
    invalidate_auth(c)  # the locks may have waited for a revocation: what follows reads the database again (CWE-367)
    store._require(c, actor, project_id, 'write')

    # Everything that cannot come back is one 404, decided before any 409.
    if not memory or 'erased' in memory['payload']:
        raise NotFound()
    done = c.execute('SELECT body FROM memory.item_versions WHERE project_id = %s AND item_id = %s AND version = %s', (project_id, item_id, version + 1)).fetchone()
    if done and done['body'].get('restored_from') is not None:  # this was done already: the key of the versions is what keeps a repetition from writing again
        body = done['body']
        if 'erased' in body.get('payload', {}):
            raise NotFound()
        return {'item_id': item_id, 'version': body['version'], 'event_id': body['event_id'], 'extracted': body.get('restored_extracted'), 'archived': bool(body.get('restored_archived'))}
    if not (memory['deleted'] and memory['event_type'] == 'delete' and memory['superseded_by'] is None and memory['version'] > 1):
        raise NotFound()
    number = memory['version'] - 1
    previous = _version(c, project_id, item_id, number)
    if not previous:
        raise NotFound()
    if memory['version'] != version:
        raise MemoryError('trash_conflict', 'The memory changed since it was listed', 409)
    old = previous['body']
    payload = {name: value for name, value in old['payload'].items() if name != 'validated_by'}

    if memory['parent_item_id']:  # an extracted memory that somebody withdrew by itself
        number_read = (payload.get('provenance') or {}).get('parent_version') or memory['parent_version']
        read = _version(c, project_id, memory['parent_item_id'], number_read)
        if not source or source['deleted'] or source['superseded_by'] or not read or not keeps_extracted(read['body']['payload'], source['payload']):
            raise MemoryError('trash_source_changed', 'The memory it was extracted from is withdrawn or says something else now', 409)

    capture = old.get('capture') and {name: old['capture'][name] for name in ('mode', 'hook_event')}
    if not _passes(payload, old['session_id'], old['agent_id'], capture):
        # A clean copy would mislead: the version that comes back keeps its text, and erasing it would take the copy with it.
        raise MemoryError('sensitive_source_requires_review', 'The secret filter would change this memory today, so it cannot come back', 422)
    auto_mode = capture_mode_of(capture, payload)

    if child:
        erased = c.execute("SELECT 1 FROM memory.item_versions WHERE project_id = %s AND item_id = %s AND body->'payload' ? 'erased' LIMIT 1", (project_id, child['id'])).fetchone()
        child = dict(child, erased=bool(erased))
    asked = old.get('generate') is True
    fate = _fate(number, previous['canonical_hash'], asked, memory['archived_at'], child)
    if fate == 'returns' and not _passes(child['payload'], child['session_id'], child['agent_id']):
        fate = _fate(number, previous['canonical_hash'], asked, memory['archived_at'], child, returns=False)

    admit_capture(project['policy'], old['event_type'], auto_mode)
    validated = payload.get('validation_status') == 'validated'
    if validated or fate == 'returns' and child['payload'].get('validation_status') == 'validated':
        store._require(c, actor, project_id, 'validate')

    requested = bool(extract) and fate == 'stays_out'
    extraction = bool(getattr(store, 'extraction_enabled', False))
    outcome = 'restored' if fate == 'returns' else ('requested' if extraction else 'disabled') if requested else fate
    archived = memory['archived_at'] is not None
    new, event_id = memory['version'] + 1, str(uuid.uuid4())
    body = {'event_id': event_id, 'project_id': project_id, 'item_id': item_id, 'version': new, 'event_type': old['event_type'], 'session_id': old['session_id'], 'agent_id': old['agent_id'],
            'occurred_at': old['occurred_at'], 'payload': payload, 'generate': requested,
            # Written by the server only: the input model admits none of these. The erasure follows `restored_from`, and a repetition answers from here.
            'restored_from': number, 'restored_extracted': outcome, **({'restored_archived': True} if archived else {}), **({'capture': capture} if capture else {})}
    content_hash = digest(body)
    write_version(c, body, content_hash, {**payload, **({'validated_by': actor['id']} if validated else {})}, occurred=old['occurred_at'], deleted=False, latest_end=True)
    returned = [item_id]
    if memory['parent_item_id']:
        c.execute('UPDATE memory.memory_items SET parent_version = %s, parent_hash = %s WHERE project_id = %s AND id = %s', (source['version'], source['canonical_hash'], project_id, item_id))
    if fate == 'returns':
        returned.append(child['id'])
        _bring_back(store, c, project_id, child, new, content_hash)
    forget_proposals(c, project_id, returned)  # the queue starts again for what comes back
    jobs = store._jobs(c, project_id, item_id, new, content_hash, 'item', ['extract'] if requested and extraction and not archived else [], 'upsert', embed=not is_technical(capture, auto_mode, payload))
    receipt = {'event_id': event_id, 'item_id': item_id, 'version': new, 'status': 'accepted', 'jobs': jobs, **({'archived': True} if archived else {}),
               **({'extraction': 'disabled'} if outcome == 'disabled' else {})}
    c.execute('INSERT INTO memory.events(id,project_id,canonical_hash,body,receipt) VALUES(%s,%s,%s,%s::jsonb,%s::jsonb)', (event_id, project_id, content_hash, canonical(body), canonical(receipt)))
    store._audit(c, actor, 'memory.restored', project_id, item_id)
    return {'item_id': item_id, 'version': new, 'event_id': event_id, 'extracted': outcome, 'archived': archived}


def _bring_back(store, c, project_id, child, version, content_hash):
    """What was extracted comes back as it was, linked to the version `version` of its source. Its vector is always asked again: withdrawing the source while its job waited ended it, and a row
    of `memory.embeddings` does not say that search finds it (no fragments yet, or another model). A good one serves meanwhile."""
    c.execute('UPDATE memory.memory_items SET deleted = false, parent_version = %s, parent_hash = %s WHERE project_id = %s AND id = %s', (version, content_hash, project_id, child['id']))
    if store.embedding_enabled:
        c.execute(BACKFILL_ENQUEUE, (str(uuid.uuid4()), project_id, child['id'], child['version'], child['canonical_hash'], 'item'))
