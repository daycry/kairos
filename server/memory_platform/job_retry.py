"""Retry the failed jobs of a project, or have the ones without a confirmed result checked, with one request (T-06 of ready-for-vps)."""
import base64
import json

from .auth_scope import invalidate_auth
from .portal_store import RETRYABLE, cursor_anchor
from .store_common import digest

BATCH_MAX = 50
# What each `state` of the request takes: `failed`, the same ones that `GET /v1/jobs?retryable=true` lists.
CHOSEN = {'failed': RETRYABLE, 'unknown': "j.state='unknown'"}


def retry_jobs(store, actor, project_id, state, limit=BATCH_MAX, cursor=None):
    """One page, the newest first, and the cursor of the next one: an `unknown` job stays `unknown` until the worker has checked it, so without a cursor the same ones would come again.

    The page is chosen without a lock. Its jobs are then locked by `id`, the order of the trash and of `erase-text`, and without waiting: one that somebody else holds, or that is no longer in that
    state, is `skipped`. `attempts` stays as it is, as in `Store.retry_job`."""
    condition = CHOSEN[state]
    binding = digest({'retry': state, 'project': project_id})
    date, anchor = cursor_anchor(cursor, binding, True)
    seek, place = ('AND (j.created_at,j.id)<(%s::timestamptz,%s)', (date, anchor)) if anchor is not None else ('', ())
    with store.transaction() as c:
        store._require(c, actor, project_id, 'write')
        c.execute('SET LOCAL plan_cache_mode=force_custom_plan')  # as in the page of the portal: a generic plan gives up the index of the order
        found = c.execute(f'SELECT j.id,j.created_at FROM memory.jobs j WHERE j.project_id=%s AND {condition} {seek} ORDER BY j.created_at DESC,j.id DESC LIMIT %s',
                          (project_id, *place, limit + 1)).fetchall()
        page = found[:limit]
        held = [row['id'] for row in c.execute(f'SELECT j.id FROM memory.jobs j WHERE j.id=ANY(%s) AND {condition} ORDER BY j.id FOR UPDATE SKIP LOCKED', ([row['id'] for row in page],)).fetchall()]
        invalidate_auth(c)  # what was read before the locks may be old: the permission is read again, and a refusal undoes everything (CWE-367)
        store._require(c, actor, project_id, 'write')
        if held:
            # `unknown` stays: the worker checks whether the content arrived before it sends it again.
            c.execute("UPDATE memory.jobs SET state=CASE WHEN state='unknown' THEN 'unknown' ELSE 'pending' END,available_at=clock_timestamp() WHERE id=ANY(%s)", (held,))
    more = len(found) > limit
    after = None
    if more:  # of the page, not of what was locked: the skipped ones must not come back in the next one
        after = base64.urlsafe_b64encode(json.dumps({'v': 2, 'binding': binding, 'id': page[-1]['id'], 'at': page[-1]['created_at'].isoformat()}, separators=(',', ':')).encode()).decode().rstrip('=')
    return {'retried': len(held), 'skipped': len(page) - len(held), 'has_more': more, 'next_cursor': after}
