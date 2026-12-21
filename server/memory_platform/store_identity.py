"""Store mixin: what the identity of a user is asked for (design.md DC-04, DC-05). It decides and writes no access: the writers of access are `store_access.py`, and what decides an access is the resolver.

T-16: the exact search of the user to share a project with. Later phases add the rest of the identity here (the identities of a user, the invitations).
"""
from . import limits
from .auth_scope import invalidate_auth
from .errors import Forbidden, MemoryError

NOT_FOUND = ('user_not_found', 'User not found', 404)  # the one answer of every lookup that finds no user: absent, disabled, ambiguous


class IdentityMixin:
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
