"""Store mixin: the one door for the changes of access (CA-01, design.md O2, DC-1, DC-10).

Every writer of a change of who may do what that this initiative adds lives here and ends in `_access_changed`, which audits the change and empties the permission cache of
the transaction. `tests/test_auth_cache.py` walks this module: a function that writes `actors`, `project_grants`, `api_keys` or `web_sessions` here and does not end in
`_access_changed` fails there. `admin.py` calls these methods and has no SQL of its own for them (DC-10), so the audit, the closing of sessions and the emptying of the cache
have one implementation.

What decides an access is NOT here: the resolver (`store_auth.py`) reads `is_admin`, `project_grants` and the permissions of a key. A function of this module that has to read one of
those to change an access is declared on `READ_EXCEPTIONS` of that walk, with its reason.
"""
import secrets

from psycopg import errors as pg_errors

from .config import DEFAULT_INVITE_TTL, DEFAULT_PROJECTS_PER_USER
from . import limits, oidc, passwords
from .auth import token_hash
from .auth_scope import invalidate_auth
from .errors import Conflict, Forbidden, MemoryError, NotFound, Unauthorized
from .store_auth import OWNED_PROJECTS, PROJECT_PERMISSIONS, SHARE_LEVELS, _require_public_metadata, audit_issuance_credential
from .store_common import as_dict, canonical, new_id
from .store_identity import normal_email

# The advisory lock that serialises every disabling and enabling (T-13): «the last active administrator» is a count over several rows, and two disablings of two different administrators at once
# would each see the other one still active. Under it the count is exact: each statement of READ COMMITTED sees what the previous holder committed.
ADMINS_LOCK = 'access-admins'

# `POST /v1/keys/{id}/rotate` (CA-07, decision 9.1): the old key keeps working this long after the rotation unless the request says otherwise (0 = it stops at once). The
# longest grace a request may ask for is ROTATION_GRACE_MAX (the model refuses more with 422): the point of a rotation is that the old key goes away.
ROTATION_GRACE = 86400
ROTATION_GRACE_MAX = 7 * 86400
TOKEN_DAYS = (90, 180, 365)  # the validities of a token (DC-06, DC-10)


def member_level(permissions):
    """The level (`read`, `write`, `read_write`) whose permissions are exactly the non-`admin` ones given, or None (an administrator with nothing else, or a mix an older route left)."""
    rest = set(permissions) - {'admin'}
    return next((name for name, granted in SHARE_LEVELS.items() if rest == set(granted)), None)


def personal_title(claims, email):
    """«Personal de <name>»: the name Google gives, else the local part of the address. It is text of a third party: one line, printable, short, and plain «Personal» when it looks like a secret."""
    name = claims.get('name')
    name = ' '.join(''.join(char if char.isprintable() else ' ' for char in name[:400]).split())[:120] if isinstance(name, str) else ''
    title = 'Personal de ' + (name or email.split('@')[0])
    try:
        _require_public_metadata(title)
    except MemoryError:
        return 'Personal'
    return title


def invalid_invitation():
    """One answer for every reason: whoever holds the link does not learn whether it was used or revoked, or whether a user has that name."""
    return MemoryError('invitation_invalid', 'The invitation is not valid', 403)


def live_sessions(c, actor, user_id):
    """The live sessions of `user_id` (not revoked, not expired) as the two lists show them: creation, expiry, client address and whether it is the caller's; never a token or a hash."""
    rows = c.execute('SELECT id,created_at,expires_at,client_ip FROM memory.web_sessions WHERE actor_id=%s AND revoked_at IS NULL AND expires_at>clock_timestamp() ORDER BY created_at,id', (user_id,)).fetchall()
    return [{'id': r['id'], 'created_at': r['created_at'].isoformat() if r['created_at'] else None, 'expires_at': r['expires_at'].isoformat(), 'client_ip': r['client_ip'],
             'current': r['id'] == actor.get('session_id')} for r in rows]


def close_access(store, c, closing):
    """Close in a restored database what was withdrawn after its copy (`restoring.to_close`); how many of each. Every session goes and every sign-in in course as well: to enter again costs a click."""
    done = {}
    done['disabled'] = c.execute('UPDATE memory.actors SET disabled=true WHERE id=ANY(%s) AND NOT disabled', (closing['disabled'],)).rowcount
    done['demoted'] = c.execute('UPDATE memory.actors SET is_admin=false WHERE id=ANY(%s) AND is_admin', (closing['demoted'],)).rowcount
    columns = [list(column) for column in zip(*closing['grants'])] or [[], [], []]
    done['grants'] = c.execute("""DELETE FROM memory.project_grants g USING unnest(%s::text[],%s::text[],%s::text[]) AS w(actor_id,project_id,permission)
        WHERE g.actor_id=w.actor_id AND g.project_id=w.project_id AND g.permission=w.permission""", columns).rowcount
    columns = [list(column) for column in zip(*closing['identities'])] or [[], [], []]
    done['identities'] = c.execute("""DELETE FROM memory.actor_identities i USING unnest(%s::text[],%s::text[],%s::text[]) AS w(issuer,subject,actor_id)
        WHERE i.issuer=w.issuer AND i.subject=w.subject AND i.actor_id=w.actor_id""", columns).rowcount
    done['keys'] = c.execute('UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE id=ANY(%s) AND revoked_at IS NULL', (closing['keys'],)).rowcount
    shorter = closing['shortened']
    done['shortened'] = c.execute("""UPDATE memory.api_keys k SET expires_at=w.until,replaced_by=COALESCE(k.replaced_by,w.replaced_by)
        FROM unnest(%s::text[],%s::timestamptz[],%s::text[]) AS w(id,until,replaced_by) WHERE k.id=w.id AND k.revoked_at IS NULL AND w.until<COALESCE(k.expires_at,'infinity'::timestamptz)""",
                                  (list(shorter), [state['until'] for state in shorter.values()], [state['replaced_by'] for state in shorter.values()])).rowcount
    done['invitations'] = c.execute('UPDATE memory.invitations SET revoked_at=clock_timestamp() WHERE id=ANY(%s) AND used_at IS NULL AND revoked_at IS NULL', (closing['invitations'],)).rowcount
    done['links'] = c.execute('UPDATE memory.pending_links SET revoked_at=clock_timestamp() WHERE id=ANY(%s) AND consumed_at IS NULL AND revoked_at IS NULL', (closing['links'],)).rowcount
    done['offers'] = c.execute('UPDATE memory.projects SET offer_to=NULL,offer_by=NULL,offer_at=NULL WHERE id=ANY(%s) AND offer_to IS NOT NULL', (closing['offers'],)).rowcount
    owners = closing['owners']
    done['owners'] = c.execute("""UPDATE memory.projects p SET owner_actor_id=(SELECT a.id FROM memory.actors a WHERE a.id=w.owner) FROM unnest(%s::text[],%s::text[]) AS w(id,owner)
        WHERE p.id=w.id""", (list(owners), list(owners.values()))).rowcount
    done['applications'] = c.execute("UPDATE memory.oauth_grants SET status='denied',decided_at=COALESCE(decided_at,clock_timestamp()) WHERE status IN ('pending','approved')").rowcount
    c.execute('DELETE FROM memory.oidc_states')
    done['sessions'] = c.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE revoked_at IS NULL').rowcount
    store._access_changed(c, {'id': None}, 'access.closed_after_restore', resource_id=canonical({name: count for name, count in done.items() if count}))
    return done


def issue_service_key(store, c, actor, owner, name, project, scopes, expires=None):
    """The key of a service of the server itself (`kind='service'`: the round-trip probe and `kairos-it`), for the operator commands alone: no route calls it. With the rotation and
    `issue_token` it is all that writes a new key (R26), and nothing else makes an `mp_` one. The caller authorized the operator; the event names `actor`. `(id, token)`."""
    token, kid = 'mp_' + secrets.token_urlsafe(48), new_id()
    c.execute("INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,kind,expires_at) VALUES(%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,'service',%s)",
              (kid, owner, name, token_hash(token), token[:10], canonical([project]), canonical(list(scopes)), expires))
    store._access_changed(c, actor, 'key.created', resource_id=kid)
    return kid, token


def adopt_service_key(store, c, actor, key_id):
    """R30: the key of the probe that a server up to 0.6.0 issued was of the kind of any other. Once its command recognizes it, it is of a service."""
    if c.execute("UPDATE memory.api_keys SET kind='service' WHERE id=%s AND kind='legacy'", (key_id,)).rowcount:
        store._access_changed(c, actor, 'key.kind_set', resource_id=key_id)


def provision_it_service(store, operator, project, destination):
    """Operator-only, on a fresh project. Never grant the service authority to issue keys."""
    owner = new_id()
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
        kid, token = issue_service_key(store, c, operator, owner, 'kairos-it', project, scopes, expires)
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

    def _accept_invitation(self, c, claims, invitation_id):
        """The account of a new Google subject (T-47, CA-23, CA-24, DC-03), in the transaction of its login: the user, its identity, its personal project and the accesses offered, or nothing.
        Returns the id of the user. `claims` are validated and `google_login` holds the lock of the subject, which has no identity.

        Order: the projects offered (one being deleted is waited for), whoever invited, then the invitation. Whoever invited must STILL be an active global administrator: an invitation is its
        word, and disabling it takes back the ones nobody accepted. The invitation is spent by one UPDATE, so of two acceptances at once, or of an acceptance and a revocation, the one that
        commits first wins and the other changes nothing. The e-mail only names the account: a user that already has that name is never touched, the acceptance fails."""
        row = c.execute('SELECT email,grants,created_by FROM memory.invitations WHERE id=%s', (invitation_id,)).fetchone()
        email = normal_email(claims.get('email'))
        if not row or not email:
            raise invalid_invitation()
        if row['email'] is not None and row['email'] != email:
            raise MemoryError('invitation_other_account', 'The invitation is for another account', 403)
        c.execute('SELECT 1 FROM memory.projects WHERE id=ANY(%s) ORDER BY id FOR KEY SHARE', ([grant['project_id'] for grant in row['grants']],))
        c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (row['created_by'],))
        invalidate_auth(c)
        inviter = {'id': row['created_by'], 'credential_type': 'bootstrap'}
        try:
            self._global_admin(c, inviter)
        except (Forbidden, Unauthorized):
            raise invalid_invitation() from None
        if not c.execute('UPDATE memory.invitations SET used_at=clock_timestamp() WHERE id=%s AND used_at IS NULL AND revoked_at IS NULL AND expires_at>clock_timestamp()', (invitation_id,)).rowcount:
            raise invalid_invitation()
        if c.execute('SELECT 1 FROM memory.actors WHERE lower(username)=%s', (email,)).fetchone():
            raise invalid_invitation()
        user_id = new_id()
        try:
            c.execute('INSERT INTO memory.actors(id,username,password_hash) VALUES(%s,%s,%s)', (user_id, email, passwords.EXTERNAL_PASSWORD_HASH))
        except pg_errors.UniqueViolation:  # another acceptance of the same address, at once
            raise invalid_invitation() from None
        c.execute('UPDATE memory.invitations SET used_by=%s WHERE id=%s', (user_id, invitation_id))
        c.execute('INSERT INTO memory.actor_identities(issuer,subject,actor_id,email,last_login_at) VALUES(%s,%s,%s,%s,clock_timestamp())', (oidc.ISSUER, claims['sub'], user_id, email))
        personal = None
        while not personal:  # eight hex digits: a taken one is tried again
            personal = c.execute('INSERT INTO memory.projects(id,title,policy,owner_actor_id,personal,mapping) VALUES(%s,%s,%s::jsonb,%s,true,%s::jsonb) ON CONFLICT (id) DO NOTHING RETURNING id',
                                 ('personal-' + secrets.token_hex(4), personal_title(claims, email), canonical({'capture_mode': 'off', 'temporal_projection': False}), user_id, '{}')).fetchone()
        granted = [(personal['id'], PROJECT_PERMISSIONS)]
        for grant in row['grants']:
            try:
                self._delegate(c, inviter, [grant['project_id']], SHARE_LEVELS[grant['level']])
            except (Forbidden, NotFound):  # what whoever invited may no longer give is left out, and the audit says so
                self._audit(c, {'id': user_id}, 'invitation.grant_omitted', grant['project_id'], invitation_id)
            else:
                granted.append((grant['project_id'], SHARE_LEVELS[grant['level']]))
        for project_id, permissions in granted:
            for permission in permissions:
                c.execute('INSERT INTO memory.project_grants(actor_id,project_id,permission) VALUES(%s,%s,%s)', (user_id, project_id, permission))
        self._access_changed(c, {'id': user_id}, 'invitation.accepted', resource_id=invitation_id)
        return user_id

    def _use_pending_link(self, c, claims):
        """The user to whom the operator promised this Google account (T-47, CA-25, DC-03; made by `memory-admin`), now linked to it, or None. Only for a subject without an identity
        (`google_login` looked, under the lock of the subject) whose VERIFIED e-mail is the one of a live link: the only time an e-mail finds a user. A disabled user is not linked and its
        link is not spent. One UPDATE spends it, so of two accounts with one address the first gets the user."""
        email = normal_email(claims.get('email'))
        link = email and c.execute('SELECT id,actor_id FROM memory.pending_links WHERE lower(email)=%s AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at>clock_timestamp()', (email,)).fetchone()
        if not link or not c.execute('SELECT 1 FROM memory.actors WHERE id=%s AND NOT disabled FOR SHARE', (link['actor_id'],)).fetchone():
            return None
        if not c.execute('UPDATE memory.pending_links SET consumed_at=clock_timestamp(),consumed_subject=%s WHERE id=%s AND consumed_at IS NULL AND revoked_at IS NULL '
                         'AND expires_at>clock_timestamp()', (claims['sub'], link['id'])).rowcount:
            return None
        c.execute('INSERT INTO memory.actor_identities(issuer,subject,actor_id,email,last_login_at) VALUES(%s,%s,%s,%s,clock_timestamp())', (oidc.ISSUER, claims['sub'], link['actor_id'], email))
        self._access_changed(c, {'id': link['actor_id']}, 'identity.linked', resource_id=link['actor_id'])
        return link['actor_id']

    def set_user_disabled(self, actor, user_id, disabled):
        """`PATCH /v1/users/{id}` (CA-03): the global administrator disables or enables a user. Disabling closes every session of the user and leaves the keys without value while it lasts
        (`actors.disabled` is checked by every credential); enabling brings back the keys that were not revoked, not the sessions. Never oneself, never the last active administrator that can enter (409, `_keep_an_administrator`).
        `disabled` None (a body without a change) is 422 `invalid_user_update`, decided AFTER the caller is authorized: someone who may not do it gets 403 whatever it sends."""
        with self.transaction() as c:
            self._global_admin(c, actor)  # 401/403 before anything is locked
            if disabled is None:
                raise MemoryError('invalid_user_update', 'Nothing to change', 422)
            return self._set_disabled(c, actor, user_id, disabled)

    def operator_set_disabled(self, username, disabled):
        """`admin disable-user`/`enable-user` (DC-10): the same writer, with no request actor (the operator is not an actor of the service, so «never oneself» does not apply; «never the last
        active administrator that can enter» does)."""
        with self.transaction() as c:
            row = c.execute('SELECT id FROM memory.actors WHERE username=%s', (username,)).fetchone()
            if not row:
                raise NotFound()
            return self._set_disabled(c, None, row['id'], disabled)

    def _set_disabled(self, c, actor, user_id, disabled):
        """The writer of `disabled`. Order: the advisory lock of every disabling (the count of active administrators is exact under it: only this and `operator_set_admin` write `disabled` or `is_admin` at run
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
        if disabled and target['is_admin']:
            self._keep_an_administrator(c, user_id)
        c.execute('UPDATE memory.actors SET disabled=%s WHERE id=%s', (disabled, user_id))
        closed = c.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE actor_id=%s AND revoked_at IS NULL AND expires_at>clock_timestamp()', (user_id,)).rowcount if disabled else 0
        if disabled:
            self._withdraw_offers(c, actor or {'id': None}, user_id)
        self._access_changed(c, actor or {'id': None}, 'user.disabled' if disabled else 'user.enabled', resource_id=user_id)
        return {'id': user_id, 'username': target['username'], 'disabled': disabled, 'sessions_revoked': closed}

    def _withdraw_offers(self, c, actor, user_id, projects=None):
        """The projects offered to a user whose access ends (T-92, CA-12): of `projects`, or all of them. An offer that outlived the access would let the person come back as the owner. The caller already
        holds the rows of those projects, taken BEFORE the ones of the actors (the order of every writer of offers), and writes its own event after this one.
        A lower level (`set_member`) withdraws nothing: the person keeps the access, and an offer never depended on a level."""
        for project in c.execute('UPDATE memory.projects SET offer_to=NULL,offer_by=NULL,offer_at=NULL WHERE offer_to=%s AND (%s::text[] IS NULL OR id=ANY(%s)) RETURNING id',
                                 (user_id, projects, projects)).fetchall():
            self._access_changed(c, actor, 'project.offer_withdrawn', project['id'], user_id)

    # The commands of the operator on the identities and the role of a user (T-48, CA-26, DC-03): who runs `memory-admin` is not an actor of the service, so their events have none.
    def _operator_target(self, c, username):
        """The user of a command, its row locked (`FOR NO KEY UPDATE`: a login or an issue of keys in progress is waited for, and one that comes after sees what the command left)."""
        row = c.execute('SELECT id,username,is_admin,disabled FROM memory.actors WHERE username=%s FOR NO KEY UPDATE', (username,)).fetchone()
        if not row:
            raise NotFound()
        invalidate_auth(c)
        return row

    def _keep_an_administrator(self, c, user_id):
        """409 when the instance would be left without an active global administrator besides this user or, if this user can enter today, without another one that can (a linked identity).
        While no administrator can enter (an instance just updated, before anybody links an account), only the first half decides. A pending link is not an identity: nobody proved that address.
        Under the lock of ADMINS_LOCK, which every writer of `is_admin` and `disabled` and the unlinking take."""
        row = c.execute("""SELECT count(*) FILTER (WHERE a.id<>%(user)s) AS others,count(*) FILTER (WHERE a.id<>%(user)s AND i.actor_id IS NOT NULL) AS others_enter,
                                  bool_or(a.id=%(user)s) AS administers,bool_or(a.id=%(user)s AND i.actor_id IS NOT NULL) AS enters
                           FROM memory.actors a LEFT JOIN (SELECT DISTINCT actor_id FROM memory.actor_identities) i ON i.actor_id=a.id
                           WHERE a.is_admin AND NOT a.disabled""", {'user': user_id}).fetchone()
        if row['administers'] and (not row['others'] or row['enters'] and not row['others_enter']):
            raise Conflict('The last active administrator that can enter cannot be disabled or lose the role or its last identity')

    def _promise_identity(self, c, user_id, email):
        """Leave a pending link: the first login of a new Google account with this verified address enters as the user (`_use_pending_link`). It replaces the open link of the address, whoever it
        was for, and the ones of the user: a mistyped address stops being an open door as soon as the operator corrects it."""
        address = normal_email(email)
        if not address:
            raise MemoryError('invalid_email', 'The e-mail is not valid', 422)
        c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('pending-link:' + address,))  # two commands for one address at once
        c.execute('UPDATE memory.pending_links SET revoked_at=clock_timestamp() WHERE (lower(email)=%s OR actor_id=%s) AND consumed_at IS NULL AND revoked_at IS NULL', (address, user_id))
        link = c.execute("INSERT INTO memory.pending_links(id,actor_id,email,created_by,expires_at) VALUES(%s,%s,%s,%s,clock_timestamp()+(%s * interval '1 second')) RETURNING email,expires_at",
                         (new_id(), user_id, address, user_id, getattr(self, 'invite_ttl', DEFAULT_INVITE_TTL))).fetchone()
        self._access_changed(c, {'id': None}, 'identity.link_promised', resource_id=user_id)
        return {'email': link['email'], 'expires_at': link['expires_at'].isoformat()}

    def operator_link_identity(self, username, email):
        """`admin link-identity`: the Google account with this address will enter as the user, who may be the administrator that lost its own. A disabled user is 409: enable it first."""
        with self.transaction() as c:
            user = self._operator_target(c, username)
            if user['disabled']:
                raise Conflict('The user is disabled')
            return {'username': username, **self._promise_identity(c, user['id'], email)}

    def operator_unlink_identities(self, username, email=None):
        """`admin unlink-identity`: the user loses the Google accounts with this address, or all of them, the pending links with it, and every session (a session does not say which account opened
        it). Its keys go on: `operator_revoke_keys`. 404 when there is nothing to take away; 409 for the last identity of the last administrator that can enter."""
        address = email if email is None else email.lower()
        with self.transaction() as c:
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (ADMINS_LOCK,))
            user = self._operator_target(c, username)
            left = c.execute('SELECT count(*) FILTER (WHERE lower(email) IS DISTINCT FROM %s) AS n,count(*) AS had FROM memory.actor_identities WHERE actor_id=%s', (address, user['id'])).fetchone()
            if left['had'] and not (address and left['n']):
                self._keep_an_administrator(c, user['id'])
            removed = c.execute('DELETE FROM memory.actor_identities WHERE actor_id=%s AND (%s::text IS NULL OR lower(email)=%s)', (user['id'], address, address)).rowcount
            links = c.execute('UPDATE memory.pending_links SET revoked_at=clock_timestamp() WHERE actor_id=%s AND (%s::text IS NULL OR lower(email)=%s) AND consumed_at IS NULL AND revoked_at IS NULL',
                              (user['id'], address, address)).rowcount
            if not removed and not links:
                raise NotFound()
            closed = c.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE actor_id=%s AND revoked_at IS NULL AND expires_at>clock_timestamp()', (user['id'],)).rowcount if removed else 0
            self._access_changed(c, {'id': None}, 'identity.unlinked', resource_id=user['id'])
        return {'username': username, 'identities_removed': removed, 'links_revoked': links, 'sessions_revoked': closed}

    def operator_set_admin(self, username, administrator):
        """`admin set-admin`: give or (`--off`) take away the role of global administrator. Never the last one (409). Again changes nothing and leaves no event."""
        with self.transaction() as c:
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (ADMINS_LOCK,))
            user = self._operator_target(c, username)
            if user['is_admin'] != administrator:
                if not administrator:
                    self._keep_an_administrator(c, user['id'])
                c.execute('UPDATE memory.actors SET is_admin=%s WHERE id=%s', (administrator, user['id']))
                self._access_changed(c, {'id': None}, 'user.admin_granted' if administrator else 'user.admin_withdrawn', resource_id=user['id'])
        return {'username': username, 'administrator': administrator}

    def operator_revoke_keys(self, username):
        """`admin revoke-keys`: every key of the user that is not revoked, also the ones in the grace of a rotation, and the approvals that no application has exchanged for its token yet.
        The approvals go before the row of the user, in the order of an exchange (`_issue_grant`): one in progress is waited for and its token is revoked below; a later one finds nothing."""
        with self.transaction() as c:
            c.execute("UPDATE memory.oauth_grants g SET status='denied' FROM memory.actors a WHERE a.id=g.actor_id AND a.username=%s AND g.status='approved' AND g.expires_at>clock_timestamp()", (username,))
            user = self._operator_target(c, username)
            revoked = c.execute('UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE actor_id=%s AND revoked_at IS NULL', (user['id'],)).rowcount
            self._access_changed(c, {'id': None}, 'keys.revoked', resource_id=user['id'])
        return {'username': username, 'keys_revoked': revoked}

    def operator_revoke_legacy_keys(self, dry_run=False):
        """`admin revoke-legacy-keys` (CA-44, R31): every `mp_` key of a person that still enters, also in the grace of a rotation, in one transaction. Not the tokens (`oauth`, `ci`) nor the keys
        of the server itself: the ones of `kind='service'`, and the ones of its accounts that `probe-provision` has not marked yet (R30), which are counted. `dry_run` only says which and whose."""
        with self.transaction() as c:
            if dry_run:
                c.execute('SET TRANSACTION READ ONLY')
            found = c.execute("SELECT k.id,k.name,a.username AS owner,a.password_hash=%s AS service FROM memory.api_keys k JOIN memory.actors a ON a.id=k.actor_id WHERE k.kind='legacy' "
                              'AND k.revoked_at IS NULL AND (k.expires_at IS NULL OR k.expires_at>clock_timestamp()) ORDER BY a.username,k.name,k.id', (passwords.SERVICE_PASSWORD_HASH,)).fetchall()
            keys, skipped = [{'id': key['id'], 'name': key['name'], 'owner': key['owner']} for key in found if not key['service']], sum(key['service'] for key in found)
            if dry_run:
                return {'status': 'dry_run', 'keys': keys, 'service_keys_skipped': skipped}
            ended = c.execute('UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE id=ANY(%s) AND revoked_at IS NULL', ([key['id'] for key in keys],)).rowcount
            done = {'keys_revoked': ended, 'service_keys_skipped': skipped}
            self._access_changed(c, {'id': None}, 'keys.legacy_revoked', resource_id=canonical(done))
        return done

    def operator_list_identities(self, username=None):
        """`admin list-identities`: who can enter and with which Google account; never the subject. Listing leaves an event as well (CA-26)."""
        with self.transaction() as c:
            rows = c.execute("""SELECT a.id,a.username,a.is_admin AS administrator,a.disabled,
                    COALESCE((SELECT jsonb_agg(jsonb_build_object('email',i.email,'linked_at',i.created_at,'last_login_at',i.last_login_at) ORDER BY i.created_at,i.subject)
                              FROM memory.actor_identities i WHERE i.actor_id=a.id),'[]'::jsonb) AS identities,
                    COALESCE((SELECT jsonb_agg(jsonb_build_object('email',l.email,'expires_at',l.expires_at) ORDER BY l.created_at)
                              FROM memory.pending_links l WHERE l.actor_id=a.id AND l.consumed_at IS NULL AND l.revoked_at IS NULL AND l.expires_at>clock_timestamp()),'[]'::jsonb) AS pending
                FROM memory.actors a WHERE %s::text IS NULL OR a.username=%s ORDER BY a.username""", (username, username)).fetchall()
            if username is not None and not rows:
                raise NotFound()
            self._access_changed(c, {'id': None}, 'identities.listed', resource_id=rows[0]['id'] if username is not None else None)
        return [{key: value for key, value in row.items() if key != 'id'} for row in rows]

    def replace_grants(self, actor, user_id, grants):
        """`PUT /v1/users/{id}/grants` (CA-04): the global administrator replaces the permissions per project of a user, all of them at once. The keys of the user are bounded by them
        (`_require` intersects a key with the grants of its owner), so the next request of a session or a key on a project taken away answers as a project without access. A project that
        does not exist, or one named twice, is 422 `invalid_grants` and nothing changes. The event `grants.replaced` carries the grants before and after: `audit_events` has no column for
        them and version 13 is closed, so they travel as canonical JSON in `resource_id`, as `retention_prune` does (`{"after": ..., "before": ..., "user": <id>}`; the event is in `docs/operations-access.md`, "Audit").
        The caller is authorized BEFORE the grants are judged (fix1 of the review of phase 3, gap 11): someone who may not do it gets 403, not the 422 of a project named twice.
        A project taken away that was offered to the user stops being offered (T-92): the order is the one of `_set_disabled`, and for its reason: the advisory lock (no offer is made meanwhile), the projects
        offered to the user, the actors."""
        with self.transaction() as c:
            self._global_admin(c, actor)  # 401/403 before anything is locked or judged
            wanted = {}
            for grant in grants:
                grant = as_dict(grant)
                if grant['project_id'] in wanted:
                    raise MemoryError('invalid_grants', 'A project is named more than once', 422)
                wanted[grant['project_id']] = sorted(set(grant['permissions']))
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (ADMINS_LOCK,))
            c.execute('SELECT id FROM memory.projects WHERE offer_to=%s ORDER BY id FOR NO KEY UPDATE', (user_id,))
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
            self._withdraw_offers(c, actor, user_id, sorted(set(before) - {project for project, permissions in wanted.items() if permissions}))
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
            return {'project_id': project_id, 'owner_offer': self._offer_info({**row, 'offer_by_username': actor.get('username')})}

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
        """`DELETE /v1/projects/{id}/members/{actor_id}` (T-16, CA-11, CA-12): every permission of the member on the project goes, `admin` too. For an administrator of the project, or for the member itself
        with its session, to leave (`_may_leave`, T-92). A project offered to the member stops being offered in the same transaction (`_withdraw_offers`). The owner is 409
        `project_owner` (a transfer is how it stops being one); a user that holds nothing there is 404, as one that does not exist (`user_not_found`). A disabled member may be removed. The session and
        the keys of the member answer 404 or 403 on that project on their next request (`_require` reads the grants, and the cache is emptied here). The event is `member.removed`."""
        def authorize(c):
            if member_id != actor['id'] or not self._may_leave(c, actor, project_id):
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
            self._withdraw_offers(c, actor, member_id, [project_id])
            self._access_changed(c, actor, 'member.removed', project_id, canonical({'user': member_id, 'before': before}))
        return {'project_id': project_id, 'actor_id': member_id, 'removed': True}

    def issue_token(self, c, actor, kind, name, projects, scopes, ttl_days, *, client_id=None, client_name=None, resource=None, grant_id=None):
        """An `mpo_` token (T-57, CA-35, DC-10), in the transaction `c` of the caller: what else changes with it (the grant it is exchanged for) is committed with it or not at all.
        `kind` is `oauth` (a client, for the user that approved it, valid only at `resource`: `Auth.authenticate_bearer`) or `ci`. It is a row of `api_keys`, so its limits, audit, use and
        revocation are those of a key. Shown once in this answer; only the hash is kept.

        `actor` is the user the token acts as: with its session, or as `bootstrap` when the user approved earlier and the request that issues has no session. Never a key. What it may hand
        out is decided here and now, with the row of the user locked first (a disabling of the user or the end of the session waits for this, or is seen by the check that follows): for `ci` by `_delegate`, `admin` on each project, asked for before anything of the request is judged (R27); for `oauth` by the
        permissions of the level on each project, without `admin` (CA-34), because the agent a user connects shares nothing with anybody else."""
        if kind not in ('oauth', 'ci') or (kind == 'oauth' and not (client_id and resource)):
            raise ValueError('A token is `ci`, or `oauth` with its client and its resource')
        c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (actor['id'],))
        invalidate_auth(c)
        if kind == 'ci':
            self._delegate(c, actor, projects, ['admin'])
        elif not projects or not scopes:
            raise Forbidden('Explicit projects and valid scopes are required')
        else:
            for project in projects:
                for scope in scopes:
                    self._require(c, actor, project, scope)
        if actor['credential_type'] == 'bearer':
            raise Forbidden('An API key cannot issue a token')
        if tuple(sorted(scopes)) not in SHARE_LEVELS.values():
            raise MemoryError('invalid_level', 'The permissions of a token are those of a level: read, write or read_write', 422)
        if ttl_days not in TOKEN_DAYS:
            raise MemoryError('invalid_key_expiry', 'A token is valid for 90, 180 or 365 days', 422)
        _require_public_metadata(name, client_name)
        token, kid = 'mpo_' + secrets.token_urlsafe(32), new_id()
        expires = c.execute("SELECT clock_timestamp()+(%s * interval '1 day') AS at", (ttl_days,)).fetchone()['at']
        c.execute('INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,expires_at,kind,client_id,client_name,resource,grant_id) '
                  'VALUES(%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s,%s,%s,%s,%s)',
                  (kid, actor['id'], name, token_hash(token), token[:10], canonical(projects), canonical(scopes), expires, kind, client_id, client_name, resource, grant_id))
        self._access_changed(c, actor, 'key.created', resource_id=kid)
        audit_issuance_credential(self._audit, c, actor, 'key.created', kid)
        return {'id': kid, 'token': token, 'project_ids': projects, 'scopes': scopes, 'expires_at': expires.isoformat()}

    def create_ci_token(self, actor, request):
        """`POST /v1/keys` (T-69, CA-42, DC-10): a token of a CI for a session that administers every project named, with the permissions of a level and 90, 180 or 365 days. Shown once.
        First who asks (403, or the 404 of a project it does not see), then what it asks for (422, R27): `expires_at` is what the servers up to 0.6.0 took."""
        data = as_dict(request)
        projects = list(dict.fromkeys(data['project_ids']))
        with self.transaction() as c:
            self._delegate(c, actor, projects, ['admin'])
            if data.get('expires_at') is not None:
                raise MemoryError('invalid_key_expiry', 'A token is valid for 90, 180 or 365 days: send ttl_days, not expires_at', 422)
            made = self.issue_token(c, actor, 'ci', data['name'], projects, data['scopes'], data.get('ttl_days'))
        return dict(made, name=data['name'], kind='ci', key=made['token'])

    def _revoke_token(self, c, key_id, action):
        """Revoke an `oauth` token, in the transaction `c` of the caller; `action` says why in the audit, in the name of its user. It asks for no permission: what the caller proved is the
        token itself, or the code it came from with its verifier (R2; `revoke_key` asks for `admin`, which most users do not have, and refuses a disabled one). One already revoked stays as it is."""
        row = c.execute("UPDATE memory.api_keys SET revoked_at=clock_timestamp() WHERE id=%s AND kind='oauth' AND revoked_at IS NULL RETURNING actor_id", (key_id,)).fetchone()
        if row:
            self._access_changed(c, {'id': row['actor_id']}, action, resource_id=key_id)

    def rotate_key(self, actor, key_id, grace_seconds=None, ttl_days=None):
        """`POST /v1/keys/{id}/rotate` (CA-07, CA-45): a token of a CI, valid for `ttl_days` (90 by default), that takes the place of a `legacy` or `ci` key: the SAME owner, name, projects,
        permissions (as they are, a level or not), limits and quota family, whoever of the two that may ask for it does (R28). Shown once in this answer. The old key stops at the end of
        the grace (`grace_seconds`, ROTATION_GRACE by default, 0 = at once; never later than its own expiry) and keeps the id of its successor in `replaced_by`.

        Who may: a session (never a key: R25, 403 before anything is said of the key) of the OWNER or of the global administrator. Anyone else gets the 404 of an unknown key: no answer tells
        a key of another user from an invented id, and a project administrator would otherwise get a token that acts as its owner. To those two the token of an application (`oauth`) and the key
        of a service are 409 whatever they administer (R29); then `_delegate`, `admin` on each project. A key with `admin` is 409: nothing hands `admin` to a new token.

        Order: the credential, the key and the caller WITHOUT a lock (a caller that may not rotate the key never waits for, nor makes wait, the rows of its owner); then the rows of the caller
        and of the owner of the key (`FOR SHARE`, in the order of their ids: a disabling or a logout that changes them waits for this rotation or makes it wait, never both) and the row of the
        key (`FOR NO KEY UPDATE`: two rotations of one key wait for each other and the second sees `replaced_by`), the cache emptied and the caller authorized AGAIN, and only then the 422 of
        the request and the state of the key: revoked, expired or already rotated is 409 and nothing is issued. The event `key.rotated` carries `{"key": <old id>, "replaced_by": <new id>}`
        (canonical JSON in `resource_id`, as `grants.replaced`), never the token."""
        grace = ROTATION_GRACE if grace_seconds is None else grace_seconds
        days = TOKEN_DAYS[0] if ttl_days is None else ttl_days

        def may_rotate(c, key):
            if key['actor_id'] != actor['id']:
                try:
                    self._global_admin(c, actor)
                except Forbidden:
                    raise NotFound() from None  # the answer of an unknown key
            if key['kind'] == 'oauth':  # its successor would be a key that no resource bounds (DC-10); the client signs in again
                raise MemoryError('reconnect_required', 'The token of an application is not rotated: connect the application again', 409)
            if key['kind'] == 'service':
                raise Conflict('The key of a service is not rotated: its command issues it')
            self._delegate(c, actor, key['project_ids'], key['scopes'])
        with self.transaction() as c:
            if self._active(c, actor)[1]:  # a dead credential is 401 and a key 403 before anything is said about the key
                raise Forbidden('An API key cannot rotate a key')
            found = c.execute('SELECT actor_id,project_ids,scopes,kind FROM memory.api_keys WHERE id=%s', (key_id,)).fetchone()
            if not found:
                raise NotFound()
            may_rotate(c, found)  # before any lock
            c.execute('SELECT id FROM memory.actors WHERE id=ANY(%s) ORDER BY id FOR SHARE', ([actor['id'], found['actor_id']],))
            key = c.execute("SELECT actor_id,name,project_ids,scopes,kind,revoked_at,replaced_by,expires_at IS NOT NULL AND expires_at<=clock_timestamp() AS expired FROM memory.api_keys WHERE id=%s FOR NO KEY UPDATE", (key_id,)).fetchone()
            invalidate_auth(c)
            may_rotate(c, key)  # again, after the waits: authorization before the 422 and the 409s
            if not isinstance(grace, int) or isinstance(grace, bool) or not 0 <= grace <= ROTATION_GRACE_MAX:  # the route's model refuses it first; this is for the other callers
                raise MemoryError('invalid_rotation', 'The grace of a rotation is a whole number of seconds between 0 and %d' % ROTATION_GRACE_MAX, 422)
            if days not in TOKEN_DAYS:
                raise MemoryError('invalid_key_expiry', 'A token is valid for 90, 180 or 365 days', 422)
            if key['revoked_at']:
                raise Conflict('A revoked key cannot be rotated')
            if key['expired']:
                raise Conflict('An expired key cannot be rotated')
            if key['replaced_by']:
                raise Conflict('This key was already rotated')
            if 'admin' in key['scopes']:
                raise Conflict('A key with admin is not rotated: issue a new token')
            token, kid = 'mpo_' + secrets.token_urlsafe(32), new_id()
            new = c.execute("INSERT INTO memory.api_keys(id,actor_id,name,token_hash,prefix,project_ids,scopes,kind,expires_at,limits,quota_root_id,write_quota_day,write_quota_used) "
                            "SELECT %s,old.actor_id,old.name,%s,%s,old.project_ids,old.scopes,'ci',clock_timestamp()+(%s * interval '1 day'),old.limits,"
                            "root.id,root.write_quota_day,root.write_quota_used FROM memory.api_keys old JOIN memory.api_keys root "
                            "ON root.id=COALESCE(old.quota_root_id,old.id) WHERE old.id=%s RETURNING expires_at",
                            (kid, token_hash(token), token[:10], days, key_id)).fetchone()
            old = c.execute("UPDATE memory.api_keys SET replaced_by=%s, expires_at=LEAST(COALESCE(expires_at,'infinity'::timestamptz),clock_timestamp()+(%s * interval '1 second')) WHERE id=%s RETURNING expires_at",
                            (kid, grace, key_id)).fetchone()
            self._access_changed(c, actor, 'key.rotated', resource_id=canonical({'key': key_id, 'replaced_by': kid}))
            audit_issuance_credential(self._audit, c, actor, 'key.rotated', kid)
        return {'id': kid, 'name': key['name'], 'token': token, 'kind': 'ci', 'project_ids': key['project_ids'], 'scopes': key['scopes'],
                'expires_at': new['expires_at'].isoformat(), 'previous_id': key_id, 'previous_expires_at': old['expires_at'].isoformat()}
