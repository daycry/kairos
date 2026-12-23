"""Store mixin: what the identity of a user is asked for (design.md DC-04, DC-05). It decides and writes no access: the writers of access are `store_access.py`, and what decides an access is the resolver.

T-16: the exact search of the user to share a project with. T-40: the state of a login with Google. Later phases add the rest of the identity here (the identities of a user, the invitations).
"""
from . import limits
from .auth import login_name_digest, token_hash
from .auth_scope import invalidate_auth
from .errors import Forbidden, MemoryError
from .store_common import new_id

NOT_FOUND = ('user_not_found', 'User not found', 404)  # the one answer of every lookup that finds no user: absent, disabled, ambiguous


OIDC_STATE_TTL = 600  # seconds between `google/start` and its callback: the row and the cookie of the flow
OIDC_STATE_SWEEP = 20  # expired rows that a new login takes away with it: more than it adds, and few enough to cost nothing


class IdentityMixin:
    # The three steps below are transactions of their own: nothing is open while Google is asked (DC-02).
    def save_oidc_state(self, state, binding, nonce, verifier, return_to, client_ip):
        """The row of one login with Google. Of `state` and of `binding` (the cookie) only the hashes are stored. 429 for an IP blocked by its failures.
        It takes some expired rows away: nobody has to run `prune-tables` for the table to stay small."""
        with self.transaction() as c:
            limits.check_ip(c, limits.ip_bucket(client_ip))
            c.execute('DELETE FROM memory.oidc_states WHERE id IN (SELECT id FROM memory.oidc_states WHERE expires_at<clock_timestamp() ORDER BY expires_at LIMIT %s FOR UPDATE SKIP LOCKED)',
                      (OIDC_STATE_SWEEP,))
            c.execute("INSERT INTO memory.oidc_states(id,state_hash,binding_hash,nonce,code_verifier,purpose,return_to,client_ip,expires_at) "
                      "VALUES(%s,%s,%s,%s,%s,'login',%s,%s,clock_timestamp()+(%s * interval '1 second'))",
                      (new_id(), token_hash(state), token_hash(binding), nonce, verifier, return_to, client_ip, OIDC_STATE_TTL))

    def consume_oidc_state(self, state, binding, client_ip):
        """Spend the state of a callback and return its row, or None: unknown, already spent, expired, or of another browser (which does not spend it). One UPDATE, so of two callbacks
        at once one gets the row. 429 for an IP blocked by its failures."""
        with self.transaction() as c:
            limits.check_ip(c, limits.ip_bucket(client_ip))
            return c.execute('UPDATE memory.oidc_states SET consumed_at=clock_timestamp() WHERE state_hash=%s AND binding_hash=%s AND consumed_at IS NULL AND expires_at>clock_timestamp() '
                             'RETURNING nonce,code_verifier,purpose,return_to', (token_hash(state), token_hash(binding))).fetchone()

    def record_google_failure(self, client_ip):
        """A login that this browser really started and was refused is a failure of its IP, under the fixed name `oidc`: nothing of the request or of the account is kept."""
        with self.transaction() as c:
            limits.record_failure(c, login_name_digest('oidc'), limits.ip_bucket(client_ip))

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
