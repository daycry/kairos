"""Store mixin: the one door for the changes of access (CA-01, design.md O2, DC-1, DC-10).

Every writer of a change of who may do what that this initiative adds lives here and ends in `_access_changed`, which audits the change and empties the permission cache of
the transaction. `tests/test_auth_cache.py` walks this module: a function that writes `actors`, `project_grants`, `api_keys` or `web_sessions` here and does not end in
`_access_changed` fails there. `admin.py` calls these methods and has no SQL of its own for them (DC-10), so the audit, the closing of sessions and the emptying of the cache
have one implementation.

What decides an access is NOT here: the resolver (`store_auth.py`) reads `is_admin`, `project_grants` and the permissions of a key. A function of this module that has to read one of
those to change an access is declared on `READ_EXCEPTIONS` of that walk, with its reason.
"""
import secrets
from contextlib import nullcontext

from .config import DEFAULT_PROJECTS_PER_USER
from . import limits, passwords
from .auth import cleanup_attempt, lock_attempts, token_hash
from .auth_scope import invalidate_auth
from .errors import Conflict, Forbidden, MemoryError, NotFound
from .store_auth import OWNED_PROJECTS, SHARE_LEVELS, audit_issuance_credential
from .store_common import as_dict, canonical, new_id

# `POST /v1/auth/password`: at most this many CORRECT changes per user in the last 15 minutes (fix1 of the review of phase 2, gap 1). The failures have their own limit (10 per user or per IP,
# the one of the login). A person changes a password once; five leave room for a typing mistake that was accepted, a password manager and a second device, and bound what a stolen session
# can make the service derive (two derivations of 128 MB per change) to a handful per quarter of an hour.
PASSWORD_CHANGES_PER_WINDOW = 5
# The count does not read `audit_events` whole (fix2 of the review of phase 2, gap 2: 1 M old rows cost 190 ms per request). There is no index on `happened_at` and the schema is closed (version 13), so it
# is bounded by the primary key: `id` is an identity that the same INSERT assigns together with `happened_at`, so both grow together. LAST_OLD_EVENT is a backward walk of the key that stops at the first row
# older than the window (a few buffers however large the table is) and CHANGES_WAIT reads only the `id` above it, still filtering by `happened_at`. Limit declared in design.md DC-5: the order by `id` is the
# order of the clock only to the microsecond, so a row whose `id` and `happened_at` disagree at the very edge of the window (two sessions inserting in the same microsecond, or a clock stepped back by minutes)
# may be counted or missed by that margin.
LAST_OLD_EVENT = "SELECT id FROM memory.audit_events WHERE happened_at<=clock_timestamp()-interval '15 minutes' ORDER BY id DESC LIMIT 1"
# The seconds until the oldest of the last PASSWORD_CHANGES_PER_WINDOW changes leaves the window (the `Retry-After` of the 429), or no row when there are fewer.
CHANGES_WAIT = ("SELECT ceil(extract(epoch FROM happened_at + interval '15 minutes' - clock_timestamp()))::bigint AS wait FROM memory.audit_events WHERE id>%s AND actor_id=%s "
                "AND action='password.changed' AND happened_at>clock_timestamp()-interval '15 minutes' ORDER BY happened_at DESC OFFSET %s LIMIT 1")


# The advisory lock that serialises every disabling and enabling (T-13): «the last active administrator» is a count over several rows, and two disablings of two different administrators at once
# would each see the other one still active. Under it the count is exact: each statement of READ COMMITTED sees what the previous holder committed.
ADMINS_LOCK = 'access-admins'

# `POST /v1/keys/{id}/rotate` (CA-07, decision 9.1): the old key keeps working this long after the rotation unless the request says otherwise (0 = it stops at once). The
# longest grace a request may ask for is ROTATION_GRACE_MAX (the model refuses more with 422): the point of a rotation is that the old key goes away.
ROTATION_GRACE = 86400
ROTATION_GRACE_MAX = 7 * 86400


def password_changes_left(c, actor):
    """429 `too_many_attempts` (`limits.too_many`, with `Retry-After`) when the user already made `PASSWORD_CHANGES_PER_WINDOW` correct changes in the last 15 minutes (counted in the audit
    events of `password.changed`, bounded by the key: see above)."""
    old = c.execute(LAST_OLD_EVENT).fetchone()
    row = c.execute(CHANGES_WAIT, (old['id'] if old else 0, actor['id'], PASSWORD_CHANGES_PER_WINDOW - 1)).fetchone()
    if row:
        raise limits.too_many('too_many_attempts', row['wait'])


def member_level(permissions):
    """The level (`read`, `write`, `read_write`) whose permissions are exactly the non-`admin` ones given, or None (an administrator with nothing else, or a mix an older route left)."""
    rest = set(permissions) - {'admin'}
    return next((name for name, granted in SHARE_LEVELS.items() if rest == set(granted)), None)


def live_sessions(c, actor, user_id):
    """The live sessions of `user_id` (not revoked, not expired) as the two lists show them: creation, expiry, client address and whether it is the caller's; never a token or a hash."""
    rows = c.execute('SELECT id,created_at,expires_at,client_ip FROM memory.web_sessions WHERE actor_id=%s AND revoked_at IS NULL AND expires_at>clock_timestamp() ORDER BY created_at,id', (user_id,)).fetchall()
    return [{'id': r['id'], 'created_at': r['created_at'].isoformat() if r['created_at'] else None, 'expires_at': r['expires_at'].isoformat(), 'client_ip': r['client_ip'],
             'current': r['id'] == actor.get('session_id')} for r in rows]


def provision_it_service(store, operator, project, destination):
    """Operator-only, on a fresh project. Never grant the service authority to issue keys."""
    owner, kid = new_id(), new_id()
    token = 'mp_' + secrets.token_urlsafe(48)
    with store.transaction() as c:
        store._global_admin(c, operator)
        c.execute('INSERT INTO memory.projects(id,title,policy,mapping) VALUES(%s,%s,%s::jsonb,%s::jsonb)',
                  (project, 'Kairos integration test', canonical({'capture_mode': 'summary', 'temporal_projection': False}), '{}'))
        c.execute('INSERT INTO memory.actors(id,username,password_hash) VALUES(%s,%s,%s)',
                  (owner, 'kairos-it-' + owner, passwords.SERVICE_PASSWORD_HASH))
        scopes = ['read', 'write']
        for permission in scopes:
            c.execute('INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,%s,%s)', (owner, project, permission))
        expires = c.execute("SELECT clock_timestamp()+interval '2 hours' AS deadline").fetchone()['deadline']
        c.execute("INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,kind,expires_at) "
                  "VALUES(%s,%s,'kairos-it',%s,%s,%s::jsonb,%s::jsonb,'service',%s)",
                  (kid, owner, token_hash(token), token[:10], canonical([project]), canonical(scopes), expires))
        store._access_changed(c, operator, 'kairos-it.provisioned', project, kid)
        destination.write(token + '\n')
        destination.flush()  # a failed write rolls back the project, grants and key together
    return expires.isoformat()


def retire_it_service(store, operator, project):
    """Only retire the original service and its isolated synthetic data, in one transaction."""
    with store.transaction() as c:
        store._global_admin(c, operator)
        service = c.execute(
            "SELECT k.id, a.id AS owner FROM memory.projects p "
            "JOIN memory.audit_events e ON e.project_id=p.id AND e.action='kairos-it.provisioned' "
            "JOIN memory.api_keys k ON k.id=e.resource_id AND k.kind='service' AND k.name='kairos-it' "
            "JOIN memory.actors a ON a.id=k.actor_id AND a.username='kairos-it-' || a.id "
            "WHERE p.id=%s AND p.title='Kairos integration test' AND p.owner_actor_id IS NULL "
            "AND k.project_ids=jsonb_build_array(p.id) AND NOT a.is_admin AND a.password_hash=%s "
            "FOR UPDATE OF p,k,a", (project, passwords.SERVICE_PASSWORD_HASH)).fetchone()
        if not service:
            raise NotFound()
        invalidate_auth(c)
        store._global_admin(c, operator)
        if c.execute("SELECT 1 FROM memory.events WHERE project_id=%s AND "
                     "(body->>'agent_id' IS DISTINCT FROM 'kairos-it' OR "
                     "body#>>'{payload,source,uri}' IS DISTINCT FROM 'fixture://kairos-it') LIMIT 1", (project,)).fetchone():
            raise Conflict('Project contains non-test events')
        c.execute('DELETE FROM memory.projection_receipts WHERE project_id=%s', (project,))
        c.execute('DELETE FROM memory.embedding_chunks WHERE project_id=%s', (project,))
        c.execute('DELETE FROM memory.embeddings WHERE project_id=%s', (project,))
        c.execute('DELETE FROM memory.jobs WHERE project_id=%s', (project,))
        c.execute('DELETE FROM memory.item_versions WHERE project_id=%s', (project,))
        c.execute('DELETE FROM memory.events WHERE project_id=%s', (project,))
        c.execute('DELETE FROM memory.memory_items WHERE project_id=%s', (project,))
        c.execute('DELETE FROM memory.sessions WHERE project_id=%s', (project,))
        c.execute('DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id=%s', (service['owner'], project))
        c.execute('DELETE FROM memory.api_keys WHERE id=%s', (service['id'],))
        # Foreign keys block retirement if the project or actor acquired unrelated dependencies.
        c.execute('DELETE FROM memory.projects WHERE id=%s', (project,))
        c.execute('DELETE FROM memory.actors WHERE id=%s', (service['owner'],))
        store._access_changed(c, operator, 'kairos-it.retired', project, service['id'])


class AccessMixin:
    def _access_changed(self, c, actor, action, project_id=None, resource_id=None):
        """The end of every writer of access: the audit event of the change, then the permission cache of this transaction emptied (what was resolved before the change must not outlive it)."""
        self._audit(c, actor, action, project_id, resource_id)
        invalidate_auth(c)

    def change_password(self, actor, current, new, client_ip='', slot=None):
        """`POST /v1/auth/password`: with the right current password, replace the hash, close every OTHER session of the user and keep this one and the keys.

        Check the live session, new password and limits before taking a gate slot. Under the user and IP advisory locks, check the failure limits again and reserve
        one attempt before deriving, outside any transaction. A wrong password keeps the reservation and is audited. An internal error removes the reservation when
        the database is reachable. A success removes it in the transaction that replaces the hash and closes the other sessions.
        """
        bucket = limits.ip_bucket(client_ip)
        with self.transaction() as c:
            self._active(c, actor)  # the credential is alive: a revoked one is 401 before anything else is said about the request
            if actor.get('credential_type') != 'session':
                raise Forbidden('Only a signed-in session may change the password')
            passwords.check_length(new)  # before anything is derived
            limits.check_user_or_ip(c, actor['id'], bucket)
            password_changes_left(c, actor)
            stored = c.execute('SELECT password_hash FROM memory.actors WHERE id=%s', (actor['id'],)).fetchone()['password_hash']
        key = limits.password_change_key(actor['id'])
        attempt = None
        verified_wrong = False
        try:
            with (slot or nullcontext)():
                with self.transaction() as c:
                    lock_attempts(c, key, bucket)
                    limits.check_user_or_ip(c, actor['id'], bucket)
                    attempt = c.execute(
                        'INSERT INTO memory.login_attempts(username,client_ip) VALUES(%s,%s) RETURNING id', (key, bucket),
                    ).fetchone()['id']
                right = passwords.verify_password(current, stored)
                verified_wrong = not right
                fresh = passwords.hash_password(new) if right else None
            if not right:
                with self.transaction() as c:
                    self._audit(c, actor, 'password.change_failed', resource_id=actor['id'])
            else:
                with self.transaction() as c:
                    # The row of the user is locked first (`admin set-password`, the login that replaces an old hash and another change take it too): the count of changes is exact for two requests at once, and
                    # `WHERE password_hash=<the one verified>` keeps a password changed meanwhile from being overwritten. The session is checked AFTER the lock, with the cache emptied (fix1 of the review of
                    # phase 3, gap 2): a disabling, `users/{id}/sessions/revoke` or `revoke-others` that closed it while this derived holds that row until it commits, and then this request is 401, with
                    # nothing changed and no event. Only the other LIVE sessions are closed (gap 5): an expired one is already dead.
                    c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR NO KEY UPDATE', (actor['id'],))
                    invalidate_auth(c)
                    self._active(c, actor)
                    password_changes_left(c, actor)
                    if not c.execute('UPDATE memory.actors SET password_hash=%s WHERE id=%s AND password_hash=%s', (fresh, actor['id'], stored)).rowcount:
                        raise Conflict('The password changed while this request was running')
                    c.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE actor_id=%s AND id<>%s AND revoked_at IS NULL AND expires_at>clock_timestamp()', (actor['id'], actor['session_id']))
                    c.execute('DELETE FROM memory.login_attempts WHERE id=%s', (attempt,))
                    self._access_changed(c, actor, 'password.changed', resource_id=actor['id'])
                return {'changed': True}
        except Exception:
            # Once verified wrong, this attempt must count even if auditing fails.
            if not verified_wrong:
                cleanup_attempt(self, attempt)
            raise
        raise MemoryError('invalid_current_password', 'The current password is not correct', 403)

    def set_password(self, username, new, revoke_keys=False, *, legacy_cost=False):
        """`admin set-password`: the recovery of an account by the operator (no actor, no current password). The user's hash is replaced and EVERY session of the user is closed, the
        current one too: whoever knew the old password may be the one holding a session. The API keys of the user stay (they are credentials of their own) unless `revoke_keys`: then
        they are revoked in the same transaction, which is what recovering an account that someone else had access to needs (a key that person made would otherwise keep working).
        The audit event is `password.reset`, with no actor (the operator is not an actor of the service) and the user as the resource, plus `keys.revoked` when keys were revoked.
        Returns what the command may print: the user and how many sessions and keys it closed (the live ones: an expired session is already dead and is not rewritten), never the password or its hash.
        Derive once outside the transaction. Legacy mode also reports other accounts whose hashes cannot be read by 0.4.1."""
        fresh = passwords.hash_password(new, legacy_cost=legacy_cost)
        with self.transaction() as c:
            row = c.execute('SELECT id FROM memory.actors WHERE username=%s', (username,)).fetchone()
            if not row:
                raise NotFound()
            c.execute('UPDATE memory.actors SET password_hash=%s WHERE id=%s', (fresh, row['id']))
            closed = c.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE actor_id=%s AND revoked_at IS NULL AND expires_at>clock_timestamp()', (row['id'],)).rowcount
            keys = c.execute('UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE actor_id=%s AND revoked_at IS NULL', (row['id'],)).rowcount if revoke_keys else 0
            if keys:
                self._audit(c, {'id': None}, 'keys.revoked', resource_id=row['id'])
            self._access_changed(c, {'id': None}, 'password.reset', resource_id=row['id'])
            result = {'username': username, 'sessions_revoked': closed, 'keys_revoked': keys}
            if legacy_cost:
                others = c.execute('SELECT username,password_hash FROM memory.actors WHERE id<>%s AND password_hash<>%s ORDER BY username',
                                   (row['id'], passwords.SERVICE_PASSWORD_HASH)).fetchall()
                result['incompatible_users'] = [other['username'] for other in others if not passwords.legacy_hash_compatible(other['password_hash'])]
        return result

    def set_key_limits(self, key_id, value):
        """`admin set-key-limits` (CA-18, T-57): the limits of one key (`limits.check_key_limits`; None = the global values again), replacing what it had. The only writer of
        `api_keys.limits`: there is no route of `/v1` for it. An operator command, so the audit event (`key.limits_set` or `key.limits_cleared`, the key as the resource) has no actor.
        The next request of the key reads the new value with its row: nothing is cached across requests."""
        try:
            checked = limits.check_key_limits(value)
        except ValueError as error:
            raise MemoryError('invalid_key_limits', str(error), 422) from None
        with self.transaction() as c:
            if not c.execute('UPDATE memory.api_keys SET limits=%s::jsonb WHERE id=%s', (canonical(checked) if checked is not None else None, key_id)).rowcount:
                raise NotFound()
            self._access_changed(c, {'id': None}, 'key.limits_set' if checked is not None else 'key.limits_cleared', resource_id=key_id)
        return {'key_id': key_id, 'limits': checked}

    def set_user_disabled(self, actor, user_id, disabled):
        """`PATCH /v1/users/{id}` (CA-03): the global administrator disables or enables a user. Disabling closes every session of the user and leaves the keys without value while it lasts
        (`actors.disabled` is checked by every credential); enabling brings back the keys that were not revoked, not the sessions. Never oneself, never the last active administrator (409).
        `disabled` None (a body without a change) is 422 `invalid_user_update`, decided AFTER the caller is authorized: someone who may not do it gets 403 whatever it sends."""
        with self.transaction() as c:
            self._global_admin(c, actor)  # 401/403 before anything is locked
            if disabled is None:
                raise MemoryError('invalid_user_update', 'Nothing to change', 422)
            return self._set_disabled(c, actor, user_id, disabled)

    def operator_set_disabled(self, username, disabled):
        """`admin disable-user`/`enable-user` (DC-10): the same writer, with no request actor (the operator is not an actor of the service, so «never oneself» does not apply; «never the last
        active administrator» does)."""
        with self.transaction() as c:
            row = c.execute('SELECT id FROM memory.actors WHERE username=%s', (username,)).fetchone()
            if not row:
                raise NotFound()
            return self._set_disabled(c, None, row['id'], disabled)

    def _set_disabled(self, c, actor, user_id, disabled):
        """The writer of `disabled`. Order: the advisory lock of every disabling (the count of active administrators is exact under it: nothing else writes `disabled` or `is_admin` at run
        time), then the projects offered to the target, then the rows of the target and of the caller under `FOR NO KEY UPDATE` in the order of their ids, then the
        cache emptied and the credential of the caller checked AGAIN (it may have been disabled, or its session closed, while this waited), then the checks and the writes. The row of the
        user is locked BEFORE the closing of its sessions: a login of the user in progress holds `FOR SHARE` on that row, so the lock waits for it and the closing that follows (a new
        statement) sees the session it opened; a login that comes after sees `disabled` under its own lock and opens none. Only the live sessions are closed (gap 5): an expired one is
        already dead, and `sessions_revoked` counts what `users/{id}/sessions/revoke` counts.
        Offer writers take the advisory lock in shared mode before locking the project. This keeps new offers out of the gap between
        locking pending projects and locking actors, while preserving the project-first order of acceptance and withdrawal."""
        c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (ADMINS_LOCK,))
        if disabled:
            c.execute('SELECT id FROM memory.projects WHERE offer_to=%s ORDER BY id FOR NO KEY UPDATE', (user_id,))
        c.execute('SELECT id FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR NO KEY UPDATE', ([user_id] + ([actor['id']] if actor else []),))
        invalidate_auth(c)
        if actor:
            self._global_admin(c, actor)
        target = c.execute('SELECT id,username,is_admin,disabled FROM memory.actors WHERE id=%s', (user_id,)).fetchone()
        if not target:
            raise NotFound()
        if disabled and actor and user_id == actor['id']:
            raise Conflict('An administrator cannot disable itself')
        if disabled and target['is_admin'] and not target['disabled'] and c.execute('SELECT count(*) AS n FROM memory.actors WHERE is_admin AND NOT disabled').fetchone()['n'] <= 1:
            raise Conflict('The last active administrator cannot be disabled')
        c.execute('UPDATE memory.actors SET disabled=%s WHERE id=%s', (disabled, user_id))
        closed = c.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE actor_id=%s AND revoked_at IS NULL AND expires_at>clock_timestamp()', (user_id,)).rowcount if disabled else 0
        if disabled:
            withdrawn = c.execute('UPDATE memory.projects SET offer_to=NULL,offer_by=NULL,offer_at=NULL WHERE offer_to=%s RETURNING id',
                                  (user_id,)).fetchall()
            for project in withdrawn:
                self._access_changed(c, actor or {'id': None}, 'project.offer_withdrawn', project['id'], user_id)
        self._access_changed(c, actor or {'id': None}, 'user.disabled' if disabled else 'user.enabled', resource_id=user_id)
        return {'id': user_id, 'username': target['username'], 'disabled': disabled, 'sessions_revoked': closed}

    def replace_grants(self, actor, user_id, grants):
        """`PUT /v1/users/{id}/grants` (CA-04): the global administrator replaces the permissions per project of a user, all of them at once. The keys of the user are bounded by them
        (`_require` intersects a key with the grants of its owner), so the next request of a session or a key on a project taken away answers as a project without access. A project that
        does not exist, or one named twice, is 422 `invalid_grants` and nothing changes. The event `grants.replaced` carries the grants before and after: `audit_events` has no column for
        them and version 13 is closed, so they travel as canonical JSON in `resource_id`, as `retention_prune` does (`{"after": ..., "before": ..., "user": <id>}`; format in `docs/operations.md`).
        The caller is authorized BEFORE the grants are judged (fix1 of the review of phase 3, gap 11): someone who may not do it gets 403, not the 422 of a project named twice."""
        with self.transaction() as c:
            self._global_admin(c, actor)  # 401/403 before anything is locked or judged
            wanted = {}
            for grant in grants:
                grant = as_dict(grant)
                if grant['project_id'] in wanted:
                    raise MemoryError('invalid_grants', 'A project is named more than once', 422)
                wanted[grant['project_id']] = sorted(set(grant['permissions']))
            # The rows of the target and of the caller, in the order of their ids: two replacements of one user wait for each other (the second reads the grants the first left), and a
            # disabling of the caller that commits meanwhile is seen by the check that follows the wait.
            rows = c.execute('SELECT id,username FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR NO KEY UPDATE', ([user_id, actor['id']],)).fetchall()
            invalidate_auth(c)
            self._global_admin(c, actor)
            target = next((r for r in rows if r['id'] == user_id), None)
            if not target:
                raise NotFound()
            known = {r['id'] for r in c.execute('SELECT id FROM memory.projects WHERE id=ANY(%s)', (list(wanted),)).fetchall()}
            if set(wanted) - known:
                raise MemoryError('invalid_grants', 'Unknown project', 422)
            before = {}
            for row in c.execute('SELECT project_id,permission FROM memory.project_grants WHERE actor_id=%s ORDER BY project_id,permission', (user_id,)).fetchall():
                before.setdefault(row['project_id'], []).append(row['permission'])
            # The target actor lock serializes incoming transfers and grant changes.
            for project in c.execute('SELECT id FROM memory.projects WHERE owner_actor_id=%s', (user_id,)).fetchall():
                pid = project['id']
                if set(before.get(pid, ())).difference(wanted.get(pid, ())):
                    raise MemoryError('project_owner', 'Cannot remove permissions of the project owner', 409)
            c.execute('DELETE FROM memory.project_grants WHERE actor_id=%s', (user_id,))
            for project, permissions in sorted(wanted.items()):
                for permission in permissions:
                    c.execute('INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,%s,%s)', (user_id, project, permission))
            self._access_changed(c, actor, 'grants.replaced', resource_id=canonical({'user': user_id, 'before': before, 'after': wanted}))
        return {'id': user_id, 'username': target['username'], 'grants': [{'project_id': p, 'permissions': wanted[p]} for p in sorted(wanted)]}

    def list_own_sessions(self, actor):
        """`GET /v1/auth/sessions` (CA-05): the sessions of the user that are still alive, with their creation, expiry, client address and which one is the current; never a token or a hash.
        Only a session may ask (a key is a credential of a machine, not of the person signed in: 403)."""
        with self.transaction() as c:
            self._active(c, actor)
            if actor.get('credential_type') != 'session':
                raise Forbidden('Only a signed-in session may list the sessions')
            return live_sessions(c, actor, actor['id'])

    def list_user_sessions(self, actor, user_id):
        """`GET /v1/users/{id}/sessions` (CA-42; fix1 of the review of phase 3, gap 10): the global administrator with a session lists the live sessions of a user, with the fields of
        `GET /v1/auth/sessions` (`current` is true only for the caller's own session, when it names itself); never a token or a hash. A key or anyone else gets 403 (`_global_admin`), an
        unknown user 404. It reads `web_sessions`, which decides no access: no entry on the closed lists of the guard."""
        with self.transaction() as c:
            self._global_admin(c, actor)
            if not c.execute('SELECT 1 FROM memory.actors WHERE id=%s', (user_id,)).fetchone():
                raise NotFound()
            return live_sessions(c, actor, user_id)

    def revoke_other_sessions(self, actor):
        """`POST /v1/auth/sessions/revoke-others` (CA-05): close every other session of the user and keep this one. The row of the user is locked first (a login in progress holds `FOR SHARE`
        on it: the session it opens is closed here too) and the credential is checked again after the wait."""
        with self.transaction() as c:
            self._active(c, actor)
            if actor.get('credential_type') != 'session':
                raise Forbidden('Only a signed-in session may close the other sessions')
            c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR NO KEY UPDATE', (actor['id'],))
            invalidate_auth(c)
            self._active(c, actor)
            closed = c.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE actor_id=%s AND id<>%s AND revoked_at IS NULL AND expires_at>clock_timestamp()', (actor['id'], actor['session_id'])).rowcount
            self._access_changed(c, actor, 'sessions.revoked', resource_id=actor['id'])
        return {'revoked': closed}

    def revoke_user_sessions(self, actor, user_id):
        """`POST /v1/users/{id}/sessions/revoke` (CA-05): the global administrator closes every session of a user (the caller's own too when it names itself). Rows of the target and of the caller
        under `FOR NO KEY UPDATE` in the order of their ids, then the credential checked again."""
        with self.transaction() as c:
            self._global_admin(c, actor)
            rows = c.execute('SELECT id FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR NO KEY UPDATE', ([user_id, actor['id']],)).fetchall()
            invalidate_auth(c)
            self._global_admin(c, actor)
            if user_id not in {r['id'] for r in rows}:
                raise NotFound()
            closed = c.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE actor_id=%s AND revoked_at IS NULL AND expires_at>clock_timestamp()', (user_id,)).rowcount
            self._access_changed(c, actor, 'sessions.revoked', resource_id=user_id)
        return {'id': user_id, 'revoked': closed}

    def _transfer_authorize(self, c, actor, project_id):
        """The one rule of `PUT /v1/projects/{id}/owner` and of the `owner` of `capabilities` (T-17): a session (or the bootstrap actor), never a key, that `_delegate` admits for `admin` on the project (404 for
        one it does not see, 403 for one without `admin`), and then the owner or the global administrator (403). Returns whether it is the global administrator (it has no quota)."""
        _, key = self._active(c, actor)
        if key or actor.get('credential_type') not in ('session', 'bootstrap'):
            raise Forbidden('Only a signed-in session may transfer a project')
        self._delegate(c, actor, [project_id], ['admin'])
        try:
            self._global_admin(c, actor)
        except Forbidden:
            if c.execute('SELECT owner_actor_id FROM memory.projects WHERE id=%s', (project_id,)).fetchone()['owner_actor_id'] != actor['id']:
                raise Forbidden('Only the owner of the project or the global administrator may transfer it') from None
            return False
        return True  # the global administrator: no quota

    def _may_transfer(self, c, actor, project_id):
        """Whether `_transfer_authorize` admits the caller (what `capabilities` publishes as `owner`)."""
        try:
            self._transfer_authorize(c, actor, project_id)
        except (Forbidden, NotFound):
            return False
        return True

    def _may_share(self, c, actor, project_id, level):
        """Whether `_share_authorize` admits the caller to hand on `level` on the project (what `capabilities` publishes as `share`)."""
        try:
            self._share_authorize(c, actor, project_id, SHARE_LEVELS[level])
        except (Forbidden, NotFound):
            return False
        return True

    def _project_quota(self, c, actor):
        """`capabilities.project_quota`: the projects the caller owns (the personal one does not count) against `MEMORY_PROJECTS_PER_USER`, for the callers `create_project` applies the quota to: a
        session or the bootstrap actor that is not the global administrator, with a quota (0 switches it off). None for anyone else: a key creates no project and the administrator has no quota."""
        _, key = self._active(c, actor)
        if key or actor.get('credential_type') not in ('session', 'bootstrap'):
            return None
        try:
            self._global_admin(c, actor)
        except Forbidden:
            pass
        else:
            return None
        quota = getattr(self, 'projects_per_user', DEFAULT_PROJECTS_PER_USER)
        if not quota:
            return None
        return {'used': c.execute(OWNED_PROJECTS, (actor['id'],)).fetchone()['n'], 'limit': quota}

    def offer_project(self, actor, project_id, new_owner):
        def authorize(c):
            self._transfer_authorize(c, actor, project_id)

        with self.transaction() as c:
            authorize(c)
            c.execute('SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))', (ADMINS_LOCK,))
            receiver = self._lock_member(c, actor, project_id, new_owner, authorize)
            project = c.execute('SELECT personal,owner_actor_id FROM memory.projects WHERE id=%s', (project_id,)).fetchone()
            if project['owner_actor_id'] == new_owner:
                raise MemoryError('offer_to_owner', 'The receiver already owns the project', 409)
            if not receiver or receiver['disabled']:
                raise MemoryError('user_not_found', 'User not found', 404)
            if project['personal']:
                raise MemoryError('personal_project_not_transferable', 'A personal project cannot be transferred', 409)
            row = c.execute('UPDATE memory.projects SET offer_to=%s,offer_by=%s,offer_at=clock_timestamp() WHERE id=%s '
                            'RETURNING offer_to,offer_by,offer_at', (new_owner, actor['id'], project_id)).fetchone()
            self._access_changed(c, actor, 'project.offered', project_id, new_owner)
            return {'project_id': project_id, 'owner_offer': self._offer_info(row)}

    def _receiver_session(self, c, actor):
        _, key = self._active(c, actor)
        if key or actor.get('credential_type') != 'session':
            raise Forbidden('Only the receiving user session may answer an offer')

    def _lock_offer(self, c, actor, project_id):
        self._receiver_session(c, actor)
        project = c.execute('SELECT owner_actor_id,offer_by FROM memory.projects WHERE id=%s AND offer_to=%s FOR NO KEY UPDATE',
                            (project_id, actor['id'])).fetchone()
        if not project:
            raise MemoryError('invalid_owner_offer', 'No pending offer for this user', 409)
        c.execute('SELECT id FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR NO KEY UPDATE',
                  ([project['offer_by'], actor['id']],))
        return project

    def transfer_project(self, actor, project_id):
        """Accept under the project, actor and receiver quota locks. Never inherit the sender's quota exemption."""
        with self.transaction() as c:
            current = self._lock_offer(c, actor, project_id)
            new_owner = actor['id']
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('project-quota:' + new_owner,))
            invalidate_auth(c)
            self._receiver_session(c, actor)
            offer = self._received_offers(c, actor, project_id)
            if not offer or not offer['valid']:
                raise MemoryError('invalid_owner_offer', 'Offer no longer valid', 409)
            quota = self._project_quota(c, actor)
            if not self._has_owner_room(quota, current['owner_actor_id'], new_owner):
                raise MemoryError('project_quota_exceeded', 'The project quota of the receiver is spent', 409)
            c.execute('UPDATE memory.projects SET owner_actor_id=%s,offer_to=NULL,offer_by=NULL,offer_at=NULL WHERE id=%s', (new_owner, project_id))
            c.execute("INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,%s,'admin') ON CONFLICT DO NOTHING", (new_owner, project_id))
            self._access_changed(c, actor, 'project.transferred', project_id, canonical({'from': current['owner_actor_id'], 'to': new_owner}))
        return {'project_id': project_id, 'owner_actor_id': new_owner}

    def decline_project(self, actor, project_id):
        with self.transaction() as c:
            self._lock_offer(c, actor, project_id)
            invalidate_auth(c)
            self._receiver_session(c, actor)
            c.execute('UPDATE memory.projects SET offer_to=NULL,offer_by=NULL,offer_at=NULL WHERE id=%s', (project_id,))
            self._access_changed(c, actor, 'project.declined', project_id)

    def withdraw_project_offer(self, actor, project_id):
        with self.transaction() as c:
            self._transfer_authorize(c, actor, project_id)
            project = c.execute('SELECT offer_to FROM memory.projects WHERE id=%s FOR NO KEY UPDATE', (project_id,)).fetchone()
            c.execute('SELECT id FROM memory.actors WHERE id=%s FOR NO KEY UPDATE', (actor['id'],))
            invalidate_auth(c)
            self._transfer_authorize(c, actor, project_id)
            if not project['offer_to']:
                raise MemoryError('invalid_owner_offer', 'No pending offer', 409)
            c.execute('UPDATE memory.projects SET offer_to=NULL,offer_by=NULL,offer_at=NULL WHERE id=%s', (project_id,))
            self._access_changed(c, actor, 'project.offer_withdrawn', project_id, project['offer_to'])

    def _share_authorize(self, c, actor, project_id, permissions):
        """The one rule of the routes of the members of a project (T-16, CA-12, DC-04), and of the `share` of `capabilities`: a session (or the bootstrap actor), never a key, that `_delegate` admits
        to hand on `permissions` on the project, which asks for `admin` there and for each permission (404 for a project the caller does not see, 403 for one without `admin`). So nobody hands on
        more than it has, and no level includes `admin`."""
        _, key = self._active(c, actor)
        if key or actor.get('credential_type') not in ('session', 'bootstrap'):
            raise Forbidden('Only a signed-in session may share a project')
        self._delegate(c, actor, [project_id], list(permissions))

    def list_members(self, actor, project_id):
        """`GET /v1/projects/{id}/members` (T-16): whoever holds a permission on the project, with the level it amounts to and whether it is the owner; for an administrator of the project (the
        rule of `_share_authorize`) and for it alone: no user outside the project is listed. An invited user may have an e-mail address as its username."""
        with self.transaction() as c:
            self._share_authorize(c, actor, project_id, ['admin'])
            owner = c.execute('SELECT owner_actor_id FROM memory.projects WHERE id=%s', (project_id,)).fetchone()['owner_actor_id']
            rows = c.execute('SELECT a.id,a.username,array_agg(g.permission ORDER BY g.permission COLLATE "C") AS permissions FROM memory.project_grants g JOIN memory.actors a ON a.id=g.actor_id '
                             'WHERE g.project_id=%s GROUP BY a.id,a.username ORDER BY a.username COLLATE "C",a.id', (project_id,)).fetchall()
        return [{'actor_id': r['id'], 'username': r['username'], 'level': member_level(r['permissions']), 'permissions': r['permissions'], 'admin': 'admin' in r['permissions'], 'owner': r['id'] == owner} for r in rows]

    def _lock_member(self, c, actor, project_id, member_id, authorize):
        """The locks of a change of one member, in the order the other writers of this module use: the row of the project (`transfer_project` takes it first), then the rows of the member and of the
        caller in the order of their ids (`FOR NO KEY UPDATE`: two changes of one member wait for each other and the second reads what the first left, and a disabling of the caller waits for this one).
        Then the cache is emptied and the caller is authorized AGAIN: a revocation that committed while this waited is seen (CWE-367). Returns the row of the member, or None."""
        c.execute('SELECT 1 FROM memory.projects WHERE id=%s FOR NO KEY UPDATE', (project_id,))
        rows = c.execute('SELECT id,username,disabled FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR NO KEY UPDATE', ([member_id, actor['id']],)).fetchall()
        invalidate_auth(c)
        authorize(c)
        return next((r for r in rows if r['id'] == member_id), None)

    def set_member(self, actor, project_id, member_id, level):
        """`PUT /v1/projects/{id}/members/{actor_id}` (T-16, CA-11, CA-12, DC-04): the member holds exactly the permissions of `level` on the project (`SHARE_LEVELS`: never `admin`), replacing the others
        it had; an `admin` it already had is not touched (taking it away is `DELETE`). Authorized by `_share_authorize` with the permissions of the level BEFORE any lock, and again after the locks
        of `_lock_member`. The owner is 409 `project_owner` (its permissions are not a level); a user that does not exist or is disabled is 404 `user_not_found`, said only to someone already
        authorized. The event `member.set` carries `{"after": [...], "before": [...], "user": <id>}` in `resource_id`, as `grants.replaced` does."""
        if level not in SHARE_LEVELS:
            raise MemoryError('invalid_level', 'The level of a member is read, write or read_write', 422)
        wanted = SHARE_LEVELS[level]

        def authorize(c):
            self._share_authorize(c, actor, project_id, wanted)
        with self.transaction() as c:
            authorize(c)  # before any lock: a caller that may not never waits for, nor makes wait, anyone
            member = self._lock_member(c, actor, project_id, member_id, authorize)
            if not member or member['disabled']:
                raise MemoryError('user_not_found', 'User not found', 404)
            if c.execute('SELECT owner_actor_id FROM memory.projects WHERE id=%s', (project_id,)).fetchone()['owner_actor_id'] == member_id:
                raise MemoryError('project_owner', 'The owner of a project keeps all its permissions', 409)
            before = sorted(r['permission'] for r in c.execute('SELECT permission FROM memory.project_grants WHERE actor_id=%s AND project_id=%s', (member_id, project_id)).fetchall())
            c.execute("DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id=%s AND permission<>'admin'", (member_id, project_id))
            for permission in wanted:
                c.execute('INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING', (member_id, project_id, permission))
            after = sorted(set(wanted) | ({'admin'} if 'admin' in before else set()))
            self._access_changed(c, actor, 'member.set', project_id, canonical({'user': member_id, 'before': before, 'after': after}))
        return {'actor_id': member_id, 'username': member['username'], 'level': member_level(after), 'permissions': after, 'admin': 'admin' in after, 'owner': False}

    def remove_member(self, actor, project_id, member_id):
        """`DELETE /v1/projects/{id}/members/{actor_id}` (T-16, CA-11, CA-12): every permission of the member on the project goes, `admin` too. For an administrator of the project. The owner is 409
        `project_owner` (a transfer is how it stops being one); a user that holds nothing there is 404, as one that does not exist (`user_not_found`). A disabled member may be removed. The session and
        the keys of the member answer 404 or 403 on that project on their next request (`_require` reads the grants, and the cache is emptied here). The event is `member.removed`."""
        def authorize(c):
            self._share_authorize(c, actor, project_id, ['admin'])
        with self.transaction() as c:
            authorize(c)
            member = self._lock_member(c, actor, project_id, member_id, authorize)
            if not member:
                raise MemoryError('user_not_found', 'User not found', 404)
            if c.execute('SELECT owner_actor_id FROM memory.projects WHERE id=%s', (project_id,)).fetchone()['owner_actor_id'] == member_id:
                raise MemoryError('project_owner', 'The owner of a project keeps all its permissions', 409)
            before = sorted(r['permission'] for r in c.execute('SELECT permission FROM memory.project_grants WHERE actor_id=%s AND project_id=%s', (member_id, project_id)).fetchall())
            if not before:
                raise MemoryError('user_not_found', 'User not found', 404)
            c.execute('DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id=%s', (member_id, project_id))
            self._access_changed(c, actor, 'member.removed', project_id, canonical({'user': member_id, 'before': before}))
        return {'project_id': project_id, 'actor_id': member_id, 'removed': True}

    def rotate_key(self, actor, key_id, grace_seconds=None):
        """`POST /v1/keys/{id}/rotate` (CA-07): a new key with the name, projects and permissions of the old one and the SAME owner (`actor_id`: the rotation replaces the key of
        a machine, whichever of the two that may do it asks for it), shown once in this answer. The old key stops at the end of the grace (`grace_seconds`, ROTATION_GRACE by default,
        0 = at once; never later than its own expiry) and keeps the id of its successor in `replaced_by`. The successor is bounded by the original expiry and by the expiry of a
        bearer performing the rotation, if either has one. Its limits are those of the old key; rotated by a key, the strictest of the old key and of that key (T-100).

        Who may (decision of the user, 2026-11-27; fix1 of the review of phase 4, gap 1): the OWNER of the key or the global administrator (a session or the bootstrap, never a key:
        `_global_admin`), with a credential that may issue the key (`_delegate`: admin and each scope on each project of the key; a key, only a key of its own quota family, or 403:
        T-100). Anyone else gets the 404 of an unknown key
        (gap 3: no answer tells a key of another user from an invented id); a project administrator who could issue a key like it would otherwise get a token that acts as its owner.

        Order: the credential is alive (401), the key exists (404) and the caller may rotate it (404/403), all WITHOUT a lock (gap 4: a caller that may not rotate the key never waits
        for, nor makes wait, the rows of its owner); then the rows of the caller and of the owner of the key (`FOR SHARE`, in the order of their ids: a disabling, `set-password
        --revoke-keys`, a logout or a revocation that changes them waits for this rotation or makes it wait, never both) and the row of the key (`FOR NO KEY UPDATE`: two rotations of
        one key wait for each other and the second sees `replaced_by`), the cache emptied and the caller authorized AGAIN (401/403/404), and only then the state of the key: revoked,
        expired or already rotated is 409 and nothing is issued. The event `key.rotated` carries `{"key": <old id>, "replaced_by": <new id>}` (canonical JSON in `resource_id`, as
        `grants.replaced`), never the token."""
        grace = ROTATION_GRACE if grace_seconds is None else grace_seconds

        def may_rotate(c, key):
            if key['actor_id'] != actor['id']:
                try:
                    self._global_admin(c, actor)
                except Forbidden:
                    raise NotFound() from None  # the answer of an unknown key
            self._delegate(c, actor, key['project_ids'], key['scopes'], family=key['family'])  # a key, only keys of its own quota family (T-100)
        with self.transaction() as c:
            self._active(c, actor)  # a dead credential is 401 before anything is said about the key
            found = c.execute('SELECT actor_id,project_ids,scopes,COALESCE(quota_root_id,id) AS family FROM memory.api_keys WHERE id=%s', (key_id,)).fetchone()
            if not found:
                raise NotFound()
            may_rotate(c, found)  # before any lock
            c.execute('SELECT id FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR SHARE', ([actor['id'], found['actor_id']],))
            key = c.execute("SELECT actor_id,name,project_ids,scopes,COALESCE(quota_root_id,id) AS family,limits,revoked_at,replaced_by,expires_at IS NOT NULL AND expires_at<=clock_timestamp() AS expired FROM memory.api_keys WHERE id=%s FOR NO KEY UPDATE", (key_id,)).fetchone()
            invalidate_auth(c)
            may_rotate(c, key)  # again, after the waits: authorization before the 422 and the 409s
            if not isinstance(grace, int) or isinstance(grace, bool) or not 0 <= grace <= ROTATION_GRACE_MAX:  # the route's model refuses it first; this is for the other callers
                raise MemoryError('invalid_rotation', 'The grace of a rotation is a whole number of seconds between 0 and %d' % ROTATION_GRACE_MAX, 422)
            if key['revoked_at']:
                raise Conflict('A revoked key cannot be rotated')
            if key['expired']:
                raise Conflict('An expired key cannot be rotated')
            if key['replaced_by']:
                raise Conflict('This key was already rotated')
            token, kid = 'mp_'+secrets.token_urlsafe(48), new_id()
            _, issuer = self._active(c, actor)
            # The limits of the successor: those of the old key; rotated by a key (of its family), the strictest of the two (T-100; fix3: a limit that only one has is kept only if stricter
            # than the global value, else it follows it; the global value of the process, `key_limit_defaults` that `create_app` sets, or of the environment). A session or the bootstrap copies them.
            successor = None
            if issuer:
                defaults = getattr(self, 'key_limit_defaults', None) or limits.global_key_limits()
                successor = limits.strictest_key_limits(key['limits'], issuer['limits'], defaults)
                successor = canonical(successor) if successor is not None else None
            # LEAST ignores NULL in PostgreSQL: either finite expiry bounds the successor.
            new = c.execute("INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,expires_at,limits,quota_root_id,write_quota_day,write_quota_used) "
                            "SELECT %s,old.actor_id,old.name,%s,%s,old.project_ids,old.scopes,LEAST(old.expires_at,%s::timestamptz),CASE WHEN %s THEN %s::jsonb ELSE old.limits END,"
                            "root.id,root.write_quota_day,root.write_quota_used FROM memory.api_keys old JOIN memory.api_keys root "
                            "ON root.id=COALESCE(old.quota_root_id,old.id) WHERE old.id=%s RETURNING expires_at",
                            (kid, token_hash(token), token[:10], issuer['expires_at'] if issuer else None, bool(issuer), successor, key_id)).fetchone()
            old = c.execute("UPDATE memory.api_keys SET replaced_by=%s, expires_at=LEAST(COALESCE(expires_at,'infinity'::timestamptz),clock_timestamp()+(%s * interval '1 second')) WHERE id=%s RETURNING expires_at",
                            (kid, grace, key_id)).fetchone()
            self._access_changed(c, actor, 'key.rotated', resource_id=canonical({'key': key_id, 'replaced_by': kid}))
            audit_issuance_credential(self._audit, c, actor, 'key.rotated', kid)
        return {'id': kid, 'name': key['name'], 'token': token, 'project_ids': key['project_ids'], 'scopes': key['scopes'],
                'expires_at': new['expires_at'].isoformat() if new['expires_at'] else None, 'previous_id': key_id, 'previous_expires_at': old['expires_at'].isoformat()}
