"""Store mixin: what the identity of a user is asked for (design.md DC-04, DC-05). It decides and writes no access: the writers of access are `store_access.py`, and what decides an access is the resolver.

T-16: the exact search of the user to share a project with. T-40: the state of a login with Google. T-46: the invitations of the global administrator (accepting one is `store_access.py`).
"""
import re
import secrets

from . import limits
from .auth import login_name_digest, token_hash
from .auth_scope import invalidate_auth
from .config import DEFAULT_INVITE_TTL
from .errors import Conflict, Forbidden, MemoryError, NotFound
from .store_auth import SHARE_LEVELS, audit_issuance_credential
from .store_common import as_dict, canonical, new_id

NOT_FOUND = ('user_not_found', 'User not found', 404)  # the one answer of every lookup that finds no user: absent, disabled, ambiguous


OIDC_STATE_TTL = 600  # seconds between `google/start` and its callback: the row and the cookie of the flow
OIDC_STATE_SWEEP = 20  # expired rows that a new login takes away with it: more than it adds, and few enough to cost nothing
# `statement_timestamp()` and not `clock_timestamp()`: a volatile bound is no index condition, and with nothing expired every login would read all the live rows.
OIDC_SWEEP = ('DELETE FROM memory.oidc_states WHERE id IN (SELECT id FROM memory.oidc_states WHERE expires_at<statement_timestamp() ORDER BY expires_at LIMIT %s '
              'FOR UPDATE SKIP LOCKED)')

EMAIL_MAX_LENGTH = 254
EMAIL = re.compile('[!-?A-~]+@[!-?A-~]+')  # printable ASCII, one @ and no space: no letter that only looks like another one
INVITATIONS_LISTED = 200


def normal_email(value):
    """The address in lower case, or None when it is not one. The form is checked BEFORE the case: a Kelvin sign in lower case is a plain `k`."""
    return value.lower() if isinstance(value, str) and len(value) <= EMAIL_MAX_LENGTH and EMAIL.fullmatch(value) else None


class IdentityMixin:
    # The three steps below are transactions of their own: nothing is open while Google is asked (DC-02).
    def open_invitation(self, token):
        """The id of the invitation of this token while it is good, else 403 `invitation_invalid`. Only so that nobody goes to Google in vain: `_accept_invitation` decides."""
        with self.transaction() as c:
            row = c.execute('SELECT id FROM memory.invitations WHERE token_hash=%s AND used_at IS NULL AND revoked_at IS NULL AND expires_at>clock_timestamp()', (token_hash(token),)).fetchone()
        if not row:
            raise MemoryError('invitation_invalid', 'The invitation is not valid', 403)
        return row['id']

    def save_oidc_state(self, state, binding, nonce, verifier, return_to, client_ip, invitation_id=None):
        """The row of one login with Google. Of `state` and of `binding` (the cookie) only the hashes are stored. 429 for an IP blocked by its failures.
        It takes some expired rows away: nobody has to run `prune-tables` for the table to stay small."""
        with self.transaction() as c:
            limits.check_ip(c, limits.ip_bucket(client_ip))
            c.execute(OIDC_SWEEP, (OIDC_STATE_SWEEP,))
            c.execute("INSERT INTO memory.oidc_states(id,state_hash,binding_hash,nonce,code_verifier,purpose,return_to,client_ip,invitation_id,expires_at) "
                      "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,clock_timestamp()+(%s * interval '1 second'))",
                      (new_id(), token_hash(state), token_hash(binding), nonce, verifier, 'login' if invitation_id is None else 'invitation', return_to, client_ip, invitation_id, OIDC_STATE_TTL))

    def consume_oidc_state(self, state, binding, client_ip):
        """Spend the state of a callback and return its row, or None: unknown, already spent, expired, or of another browser (which does not spend it). One UPDATE, so of two callbacks
        at once one gets the row. 429 for an IP blocked by its failures."""
        with self.transaction() as c:
            limits.check_ip(c, limits.ip_bucket(client_ip))
            return c.execute('UPDATE memory.oidc_states SET consumed_at=clock_timestamp() WHERE state_hash=%s AND binding_hash=%s AND consumed_at IS NULL AND expires_at>clock_timestamp() '
                             'RETURNING nonce,code_verifier,invitation_id,return_to', (token_hash(state), token_hash(binding))).fetchone()

    def record_google_failure(self, client_ip):
        """A login that this browser really started and was refused is a failure of its IP, under the fixed name `oidc`: nothing of the request or of the account is kept."""
        with self.transaction() as c:
            limits.record_failure(c, login_name_digest('oidc'), limits.ip_bucket(client_ip))

    def create_invitation(self, actor, email=None, grants=(), ready=None):
        """`POST /v1/invitations` (T-46, CA-22): the global administrator invites whoever holds the link, or only the Google account of `email`, with `grants` (`{project_id, level}`) on
        projects it may delegate; accepting checks them again. `ready` raises when nobody could accept it (no Google client); only the administrator learns that. `(row, token)`: the token is shown by this answer and nowhere else, the database keeps its hash. No e-mail is sent."""
        token, iid = 'kinv_' + secrets.token_urlsafe(32), new_id()
        with self.transaction() as c:
            self._global_admin(c, actor)
            if ready:
                ready()
            c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (actor['id'],))  # a disabling of the caller waits, or is seen by the check that follows
            invalidate_auth(c)
            self._global_admin(c, actor)
            address = None if email is None else normal_email(email)
            if email is not None and not address:
                raise MemoryError('invalid_email', 'The e-mail of the invitation is not valid', 422)
            offered = [as_dict(grant) for grant in grants]
            if len({grant['project_id'] for grant in offered}) != len(offered):
                raise MemoryError('invalid_grants', 'A project is named more than once', 422)
            for grant in offered:
                self._delegate(c, actor, [grant['project_id']], SHARE_LEVELS[grant['level']])
            row = c.execute("INSERT INTO memory.invitations(id,token_hash,created_by,email,grants,expires_at) VALUES(%s,%s,%s,%s,%s::jsonb,clock_timestamp()+(%s * interval '1 second')) "
                            'RETURNING id,email,grants,expires_at', (iid, token_hash(token), actor['id'], address, canonical(offered), getattr(self, 'invite_ttl', DEFAULT_INVITE_TTL))).fetchone()
            self._access_changed(c, actor, 'invitation.created', resource_id=iid)
            audit_issuance_credential(self._audit, c, actor, 'invitation.created', iid)
        return dict(row), token

    def list_invitations(self, actor):
        """`GET /v1/invitations` (T-46): for the global administrator, the last `INVITATIONS_LISTED`, the ones that still open the door first; never a token or its hash.
        `suspended`: whoever made it is no longer an active global administrator, so it opens nothing until it is one again."""
        with self.transaction() as c:
            self._global_admin(c, actor)
            return c.execute("""SELECT id,email,grants,status,created_by,created_at,expires_at,used_at,used_by FROM (
                SELECT i.id,i.email,i.grants,a.username AS created_by,i.created_at,i.expires_at,i.used_at,u.username AS used_by,
                CASE WHEN i.used_at IS NOT NULL THEN 'used' WHEN i.revoked_at IS NOT NULL THEN 'revoked' WHEN i.expires_at<=clock_timestamp() THEN 'expired'
                     WHEN a.disabled OR NOT a.is_admin THEN 'suspended' ELSE 'pending' END AS status
                FROM memory.invitations i JOIN memory.actors a ON a.id=i.created_by LEFT JOIN memory.actors u ON u.id=i.used_by) listed
                ORDER BY status='pending' DESC,created_at DESC,id LIMIT %s""", (INVITATIONS_LISTED,)).fetchall()

    def revoke_invitation(self, actor, invitation_id):
        """`DELETE /v1/invitations/{id}` (T-46): the link opens nothing from now on. One already used is 409 (the account exists: disable it); one already revoked stays as it is.
        One UPDATE against the one of the acceptance: whichever commits first wins, and the other sees it."""
        with self.transaction() as c:
            self._global_admin(c, actor)
            c.execute('SELECT 1 FROM memory.actors WHERE id=%s FOR SHARE', (actor['id'],))
            invalidate_auth(c)
            self._global_admin(c, actor)
            if c.execute('UPDATE memory.invitations SET revoked_at=clock_timestamp() WHERE id=%s AND used_at IS NULL AND revoked_at IS NULL', (invitation_id,)).rowcount:
                self._access_changed(c, actor, 'invitation.revoked', resource_id=invitation_id)
            else:
                row = c.execute('SELECT used_at FROM memory.invitations WHERE id=%s', (invitation_id,)).fetchone()
                if not row:
                    raise NotFound()
                if row['used_at']:
                    raise Conflict('The invitation was already accepted; disable the user instead')
        return {'id': invitation_id, 'revoked': True}

    def list_own_identities(self, actor):
        """`GET /v1/auth/identities` (T-44, CA-20): the external accounts linked to the user who asks, the oldest first; never those of another user, and without the subject.
        Only a session may ask (a key is a credential of a machine: 403)."""
        with self.transaction() as c:
            self._active(c, actor)
            if actor.get('credential_type') != 'session':
                raise Forbidden('Only a signed-in session may list the linked identities')
            return c.execute('SELECT email,created_at,last_login_at FROM memory.actor_identities WHERE actor_id=%s ORDER BY created_at,subject', (actor['id'],)).fetchall()

    def lookup_user(self, actor, q):
        """`GET /v1/users/lookup?q=` (T-16, CA-13, DC-04): the ONE user whose e-mail (in `actor_identities`, without distinguishing case) or username is exactly `q`, as `{actor_id, username}`.
        There is no way to ask for more than one: no prefix, no pattern, no list. A session only (a key, whatever it carries, is 403), for any user, and a limit per user (`limits.check_lookups`,
        429 `rate_limited`: a miss counts like a hit, it is an oracle of existence that the number of questions bounds).

        `actor_identities.email` is NOT unique (T-13: several issuers or subjects, and several users, may carry one): rows of one user are one answer; an e-mail of two users is NO answer, and it
        gets the fixed 404 like one that does not exist, because there is no safe way to choose. An e-mail goes before a username that spells like it: the provider proved the e-mail, an administrator
        chose the username, so a username cannot take over an address. A disabled user is not found (it cannot receive a project). An invited user may have an e-mail address as its username."""
        with self.transaction() as c:
            _, key = self._active(c, actor)
            if key or actor.get('credential_type') != 'session':
                raise Forbidden('Only a signed-in session may look a user up')
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (limits.lookup_key(actor['id']),))
            invalidate_auth(c)
            self._active(c, actor)  # the session may have been closed while this waited: 401
            limits.check_lookups(c, actor['id'])
            # Always run both queries, even for an ambiguous e-mail. Only fall back to the username for an empty e-mail result.
            by_email = c.execute('SELECT DISTINCT a.id,a.username FROM memory.actor_identities i JOIN memory.actors a ON a.id=i.actor_id WHERE lower(i.email)=lower(%s) AND NOT a.disabled', (q,)).fetchall()
            by_name = c.execute('SELECT id,username FROM memory.actors WHERE username=%s AND NOT disabled', (q,)).fetchall()
            found = by_email if '@' in q and by_email else by_name
        # The 404 is raised AFTER the transaction commits: a miss must leave its row in the count (a rollback would let anyone ask without limit about what does not exist).
        if len(found) != 1:
            raise MemoryError(*NOT_FOUND)
        return {'actor_id': found[0]['id'], 'username': found[0]['username']}
