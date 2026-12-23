"""Primary-database authentication and scoped authorization."""
import hashlib
import hmac
import secrets
import time

from .config import LOGIN_USERNAME_MAX_LENGTH
from .errors import Forbidden, MemoryError, Unauthorized
from .auth_scope import invalidate_auth
from . import observability, oidc
from .store_pool import connection_wait

SCOPES = frozenset({'read', 'write', 'publish', 'validate', 'admin'})
# `last_used_at` of a key (CA-06, DC-7): written by the authentication of the key at most once per LAST_USED_EVERY seconds and key, in a short transaction of its own whose
# `lock_timeout` is LAST_USED_LOCK_TIMEOUT and that waits for a connection of the pool at most LAST_USED_POOL_WAIT seconds. A row held by another transaction (the `FOR SHARE` of
# `extended_store.py` and `corpus_answers.py`) or a full pool makes the write give up, not the request. The clock of the process moves BEFORE every attempt (fix1 of the review of
# phase 4, gap 8: requests in between never try again): a minute after a write that got in, LAST_USED_RETRY seconds after one that gave up (fix2, attempt 2, row 2, CWE-778: a
# minute after a failure let whoever holds one write a minute freeze the last use of a stolen key). A write that gives up warns at most once per LAST_USED_WARN_EVERY seconds and key,
# with the id of the key (public; never its token or prefix). The statement also skips a row written less than a minute ago (by another process). `last_used_at` is best effort:
# it may lag the real use by a minute plus the failed attempts; it is not an audit record.
LAST_USED_EVERY = 60
LAST_USED_RETRY = 5
LAST_USED_WARN_EVERY = 60
LAST_USED_LOCK_TIMEOUT = '50ms'
LAST_USED_POOL_WAIT = 0.05
# The latest expiry a key may have (fix1 of the review of phase 4, gap 5). The database stores later ones, but the driver loads a `timestamptz` into a Python datetime, whose last year
# is 9999: a later expiry was a 503 when created and made the key impossible to rotate or list. A day short of the end of 9999 in UTC, so that it loads in any session time zone. A
# creation past it is 422 `invalid_key_expiry`; a rotation gives the new key at most this expiry.
KEY_EXPIRY_MAX = '9999-12-31T00:00:00+00:00'
TOUCH_KEY = "UPDATE memory.api_keys SET last_used_at=clock_timestamp() WHERE id=%s AND (last_used_at IS NULL OR last_used_at<=clock_timestamp()-interval '1 minute')"
# The count of the daily quota of writes of a key (CA-18; `limits.QuotaCounter` decides when): never lowered within a day and never taken back to an earlier day, whatever the order in
# which two saves arrive. The save goes to the row of the root of the family, whichever key wrote, so it records no use (T-100): the authentication records the use of the key of the
# request, and only of that one.
QUOTA_SAVE = ("UPDATE memory.api_keys SET write_quota_used=CASE WHEN write_quota_day=%(day)s THEN GREATEST(write_quota_used, %(used)s) ELSE %(used)s END, "
              "write_quota_day=%(day)s WHERE id=%(id)s AND (write_quota_day IS NULL OR write_quota_day<=%(day)s)")


def save_write_quota(store, key_id, day, used):
    """Save the count in a short transaction of its own, using the same timeouts as a key's last use (DC-7): LAST_USED_POOL_WAIT and LAST_USED_LOCK_TIMEOUT
    (a `FOR SHARE` held on the row by `extended_store.py` or `corpus_answers.py`), or it raises and `limits.QuotaCounter` tries again later; the request goes on."""
    with connection_wait(LAST_USED_POOL_WAIT), store.transaction() as c:
        c.execute("SELECT set_config('lock_timeout', %s, true)", (LAST_USED_LOCK_TIMEOUT,))
        c.execute(QUOTA_SAVE, {'id': key_id, 'day': day, 'used': used})
        invalidate_auth(c)  # nothing was resolved in this transaction; every writer of `api_keys` ends like this


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def login_name_digest(username):
    """The name a failed login is stored under (`login_attempts.username`), never the name itself."""
    return 'h1:' + token_hash(username[:LOGIN_USERNAME_MAX_LENGTH])


class Auth:
    def __init__(self, store, allowed_origins=(), session_ttl=43200, clock=None, record_use=True, resources=()):
        self.store = store
        self.allowed_origins = frozenset(allowed_origins)
        self.session_ttl = session_ttl
        self.clock = clock or time.monotonic  # injected by the tests of `last_used_at`
        self.next_use = {}  # key id -> clock from which this process may try again to write its `last_used_at`
        self.warned = {}  # key id -> clock of the last `key_last_used_deferred` of the key by this process
        self.resources = list(resources)  # what a token issued by OAuth may be for (`oauth_routes.resources`); without any, none of them is accepted
        self.record_use = record_use  # False: a check of a key that is not a request (`probe.valid_key`) leaves its last use alone (fix1 of the review of phase 4, gap 9)

    def _actor(self, c, row, credential_type, credential_id=None):
        return self.store._describe(c, row, credential_type, credential_id)  # permissions are resolved in one place (store_auth.py)

    def authenticate_bearer(self, token):
        if not token:
            raise Unauthorized()
        with self.store.transaction() as c:
            # A token issued by OAuth for another server is as unknown as one nobody issued (T-57, CA-36): nothing here or in the answer tells them apart.
            row = c.execute("SELECT a.*, k.id AS credential_id FROM memory.api_keys k JOIN memory.actors a ON a.id=k.actor_id WHERE k.token_hash=%s AND k.revoked_at IS NULL AND (k.expires_at IS NULL OR k.expires_at>clock_timestamp()) AND NOT a.disabled "
                            "AND (k.kind<>'oauth' OR k.resource=ANY(%s::text[]))", (token_hash(token), self.resources)).fetchone()
            if not row:
                raise Unauthorized()
            actor = self._actor(c, row, 'bearer', row['credential_id'])
        # The last use of the key, at most once a minute per key, in a short transaction of its own (DC-7). It never fails the request: a connection it cannot get within
        # LAST_USED_POOL_WAIT, a lock it cannot get within LAST_USED_LOCK_TIMEOUT, or any other failure, leaves it for LAST_USED_RETRY seconds later (the clock moves before the
        # attempt, so the requests that come meanwhile do not try again); a write that got in, for a minute later.
        now, kid = self.clock(), actor['key_id']
        if self.record_use and now >= self.next_use.get(kid, now):
            self.next_use[kid] = now + LAST_USED_RETRY
            try:
                with connection_wait(LAST_USED_POOL_WAIT), self.store.transaction() as c:
                    c.execute("SELECT set_config('lock_timeout', %s, true)", (LAST_USED_LOCK_TIMEOUT,))
                    c.execute(TOUCH_KEY, (kid,))
                    invalidate_auth(c)  # nothing was resolved in this transaction; the walk of the writers asks every writer of `api_keys` to end like this
            except Exception as exc:
                if kid not in self.warned or now - self.warned[kid] >= LAST_USED_WARN_EVERY:
                    self.warned[kid] = now
                    observability.log_failure('key_last_used_deferred', exc, 'warning', key_id=kid)  # the type and the id of the key only; the request goes on
            else:
                self.next_use[kid] = now + LAST_USED_EVERY
        return actor

    def authenticate_session(self, token):
        if not token:
            raise Unauthorized()
        with self.store.transaction() as c:
            row = c.execute('SELECT a.*, s.id AS credential_id FROM memory.web_sessions s JOIN memory.actors a ON a.id=s.actor_id WHERE s.token_hash=%s AND s.revoked_at IS NULL AND s.expires_at>clock_timestamp() AND NOT a.disabled', (token_hash(token),)).fetchone()
            if not row:
                raise Unauthorized()
            return self._actor(c, row, 'session', row['credential_id'])

    def _open_session(self, c, actor_id, client_ip):
        """A new web session of the actor, whose row the caller holds and has checked: (token, CSRF token, id, expiry)."""
        session, csrf, sid = secrets.token_urlsafe(48), secrets.token_urlsafe(32), secrets.token_hex(16)
        saved = c.execute("INSERT INTO memory.web_sessions(id,actor_id,token_hash,csrf_hash,expires_at,client_ip) VALUES(%s,%s,%s,%s,clock_timestamp()+(%s * interval '1 second'),%s) RETURNING expires_at", (sid, actor_id, token_hash(session), token_hash(csrf), self.session_ttl, client_ip)).fetchone()
        invalidate_auth(c)
        return session, csrf, sid, saved['expires_at']

    def google_login(self, claims, client_ip='', invitation_id=None):
        """The token of a new session for the user whose Google identity is the `sub` of these VALIDATED claims (`oidc.validate_id_token`), or None: unknown subject and disabled user alike.
        The identity is (issuer, subject); the e-mail is kept for information only and never finds a user (DC-03), except once and by order of the operator: a pending link.

        With `invitation_id` (the callback of a login that began at an invitation) a subject without an identity gets an account (`_accept_invitation`), and one that has it is refused with
        `already_registered`, whatever the state of its user: no session, and the invitation stays as it was. The invitation never falls back to a pending link, nor the other way round."""
        identity, email = (oidc.ISSUER, claims['sub']), claims.get('email')
        linked_to = 'SELECT actor_id FROM memory.actor_identities WHERE issuer=%s AND subject=%s'
        with self.store.transaction() as c:
            found = c.execute(linked_to, identity).fetchone()
            if not found:  # two callbacks of one new subject at once: the second waits here and finds what the first one linked
                c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('identity:' + claims['sub'],))
                found = c.execute(linked_to, identity).fetchone()
            if invitation_id is not None and found:
                raise MemoryError('already_registered', 'The account is already registered', 403)
            if not found:
                actor_id = self.store._accept_invitation(c, claims, invitation_id) if invitation_id is not None else self.store._use_pending_link(c, claims)
                return self._open_session(c, actor_id, client_ip)[0] if actor_id else None
            # The row of the user first: it waits for whoever is disabling the user, and the identity is read again after the wait.
            if not c.execute('SELECT 1 FROM memory.actors WHERE id=%s AND NOT disabled FOR SHARE', (found['actor_id'],)).fetchone():
                return None
            invalidate_auth(c)
            linked = c.execute('UPDATE memory.actor_identities SET last_login_at=clock_timestamp(), email=COALESCE(%s,email) WHERE issuer=%s AND subject=%s AND actor_id=%s RETURNING actor_id',
                               (email if isinstance(email, str) else None, *identity, found['actor_id'])).fetchone()
            return self._open_session(c, linked['actor_id'], client_ip)[0] if linked else None

    def logout(self, token):
        with self.store.transaction() as c:
            # The row of the owner of the session first (T-22; revision of phase 3, attempt 2, gap 1): a `create_key` or `create_user` in progress with this session holds
            # `FOR SHARE` on it, so the logout waits for it; one that comes after waits for the logout and is refused with 401.
            owner = c.execute('SELECT actor_id FROM memory.web_sessions WHERE token_hash=%s', (token_hash(token),)).fetchone()
            if owner:
                c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR NO KEY UPDATE', (owner['actor_id'],))
            c.execute('UPDATE memory.web_sessions SET revoked_at=clock_timestamp() WHERE token_hash=%s', (token_hash(token),))
            invalidate_auth(c)

    def refresh_csrf(self,actor):
        if actor.get('credential_type')!='session':
            return ''
        token=secrets.token_urlsafe(32)
        with self.store.transaction() as c:
            self.store._active(c,actor)
            c.execute('UPDATE memory.web_sessions SET csrf_hash=%s WHERE id=%s',(token_hash(token),actor['session_id']))
            invalidate_auth(c)
        return token

    def require_csrf(self, actor, token, origin):
        if actor.get('credential_type') != 'session':
            return
        if not origin or origin not in self.allowed_origins or not token:
            raise Forbidden('Invalid origin or CSRF token')
        with self.store.transaction() as c:
            row = c.execute('SELECT csrf_hash FROM memory.web_sessions WHERE id=%s AND revoked_at IS NULL AND expires_at>clock_timestamp()', (actor.get('session_id'),)).fetchone()
        if not row or not hmac.compare_digest(row['csrf_hash'], token_hash(token)):
            raise Forbidden('Invalid origin or CSRF token')

    def require_permission(self, actor, project_id, permission):
        with self.store.transaction() as c:
            return self.store._require(c, actor, project_id, permission)
