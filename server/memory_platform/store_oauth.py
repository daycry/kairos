"""Store mixin: the registered clients of the authorization server (`oauth_clients`, design.md DC-05 and DC-06). What they may say of themselves is checked by `oauth_clients.py` before it gets here."""
import secrets

from . import limits
from .auth import token_hash
from .auth_scope import invalidate_auth
from .errors import Forbidden, MemoryError, NotFound
from .store_auth import SHARE_LEVELS
from .store_common import canonical

# Expired copies of client documents that a new one takes away with it: whoever asks chooses the address, so the copies must not add up.
CIMD_SWEEP = ("DELETE FROM memory.oauth_clients WHERE client_id IN (SELECT client_id FROM memory.oauth_clients WHERE kind='cimd' AND fresh_until<statement_timestamp() AND client_id<>%s "
              'ORDER BY fresh_until LIMIT 20 FOR UPDATE SKIP LOCKED)')

# The same rule as `prune-tables` (`admin.RETENTION_TABLES`): nobody has to run it for the table to stay small.
UNUSED_CLIENT_SWEEP = ("DELETE FROM memory.oauth_clients WHERE client_id IN (SELECT t.client_id FROM memory.oauth_clients t WHERE t.kind='dcr' AND t.last_token_at IS NULL "
                       "AND t.created_at<statement_timestamp()-interval '30 days' "
                       'AND NOT EXISTS (SELECT 1 FROM memory.oauth_grants g WHERE g.client_id=t.client_id AND g.expires_at>statement_timestamp()) ORDER BY t.created_at LIMIT 20 FOR UPDATE SKIP LOCKED)')
UNUSED_CLIENTS_MAX = 10_000  # registered clients that never got a token: nobody has to be anybody to add one

GRANT_SWEEP = 'DELETE FROM memory.oauth_grants WHERE id IN (SELECT id FROM memory.oauth_grants WHERE expires_at<statement_timestamp() ORDER BY expires_at LIMIT 20 FOR UPDATE SKIP LOCKED)'
REQUEST_SECONDS, CODE_SECONDS = 600, 60  # for the user to decide, and for the client to exchange its code


def level_of(scope):
    """The sharing level (`SHARE_LEVELS`) of a requested scope; without one, the least."""
    asked = set((scope or '').split())
    return 'read_write' if {'read', 'write'} <= asked else 'write' if 'write' in asked else 'read'


class OAuthMixin:
    def register_client(self, client, client_ip):
        """Store a client that registered itself; the instant of its registration, in whole seconds. `prune-tables`, or a later registration, takes it away if it never gets a token.
        503 while there are UNUSED_CLIENTS_MAX of those."""
        with self.transaction() as c:
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('oauth-register',))  # the count below is exact
            c.execute(UNUSED_CLIENT_SWEEP)
            if c.execute("SELECT count(*) AS n FROM memory.oauth_clients WHERE kind='dcr' AND last_token_at IS NULL").fetchone()['n'] >= UNUSED_CLIENTS_MAX:
                raise MemoryError('temporarily_unavailable', 'Too many applications are registered and not used; try again later', 503, retry_after=3600)
            return c.execute("INSERT INTO memory.oauth_clients(client_id,kind,client_name,redirect_uris,grant_types,registered_ip) VALUES(%s,'dcr',%s,%s::jsonb,%s::jsonb,%s) "
                             'RETURNING floor(extract(epoch FROM created_at))::bigint AS at',
                             (client.client_id, client.name, canonical(client.redirect_uris), canonical(client.grant_types), limits.ip_bucket(client_ip))).fetchone()['at']

    def oauth_client(self, client_id, kind):
        """The stored client of this identifier and kind, or None; the copy of a document (`cimd`), only while it is fresh."""
        with self.transaction() as c:
            return c.execute("SELECT client_name,redirect_uris,grant_types FROM memory.oauth_clients WHERE client_id=%s AND kind=%s AND (kind='dcr' OR fresh_until>clock_timestamp())", (client_id, kind)).fetchone()

    def create_oauth_request(self, client, redirect_uri, state, challenge, resource, scope):
        """A grant that waits for the user, with everything already checked by `oauth_routes`; its identifier. Whoever has no credential can make one, so each takes away up to twenty expired ones."""
        request_id = secrets.token_urlsafe(32)
        with self.transaction() as c:
            c.execute(GRANT_SWEEP)
            c.execute('INSERT INTO memory.oauth_grants(id,flow,client_id,client_name,redirect_uri,client_state,code_challenge,resource,requested_scope,expires_at) '
                      "VALUES(%s,'code',%s,%s,%s,%s,%s,%s,%s,now()+(%s * interval '1 second'))",
                      (request_id, client.client_id, client.name, redirect_uri, state, challenge, resource, scope, REQUEST_SECONDS))
        return request_id

    def _consenting(self, c, actor):
        """The row of a user with its session (R1). Never a key: an agent would give itself another one with everything its owner has."""
        row, key = self._active(c, actor)
        if key or actor.get('credential_type') != 'session':
            raise Forbidden('Only a user with a session may connect an application')
        return row

    def _has(self, c, actor, project_id, scopes):
        try:
            for scope in scopes:
                self._require(c, actor, project_id, scope)
        except (Forbidden, NotFound):
            return False
        return True

    def oauth_request(self, actor, request_id):
        """The pending grant and what this user may give it: each project with the levels whose every permission it has there. 404 the same for one that never was, expired or was decided."""
        with self.transaction() as c:
            account = self._consenting(c, actor)['username']
            grant = c.execute('SELECT id,flow,client_id,client_name,redirect_uri,requested_scope,expires_at FROM memory.oauth_grants '
                              "WHERE id=%s AND status='pending' AND expires_at>clock_timestamp()", (request_id,)).fetchone()
            if not grant:
                raise NotFound()
            projects = [{'id': project['id'], 'title': project['title'], 'levels': [level for level, scopes in SHARE_LEVELS.items() if self._has(c, actor, project['id'], scopes)]}
                        for project in self._visible_projects(c, actor)]
        return {**grant, 'level': level_of(grant['requested_scope']), 'account': account, 'projects': [project for project in projects if project['levels']]}

    def decide_oauth_request(self, actor, request_id, approve, project_ids=None, level=None, ttl_days=None):
        """The decision of the user, once: of two at the same time the second waits for the row and finds it decided (404). Only the one that decides gets the code, of which the hash is kept.
        403 for a project or a level it does not have, also for a project that does not exist: 404 is only the grant that is gone. What is given here is checked again when it is exchanged."""
        with self.transaction() as c:
            self._consenting(c, actor)
            grant = c.execute("SELECT flow,redirect_uri,client_state FROM memory.oauth_grants WHERE id=%s AND status='pending' AND expires_at>clock_timestamp() FOR UPDATE", (request_id,)).fetchone()
            if not grant:
                raise NotFound()
            invalidate_auth(c)  # it may have waited for the row
            self._active(c, actor)
            code = None
            if approve:
                scopes = SHARE_LEVELS[level]
                if not project_ids or not all(self._has(c, actor, project, scopes) for project in project_ids):
                    raise Forbidden()
                if grant['flow'] == 'code':
                    code = secrets.token_urlsafe(32)
                c.execute("UPDATE memory.oauth_grants SET status='approved',actor_id=%s,project_ids=%s::jsonb,scopes=%s::jsonb,ttl_days=%s,code_hash=%s,client_state=NULL,decided_at=statement_timestamp(),"
                          "expires_at=CASE WHEN flow='code' THEN statement_timestamp()+(%s * interval '1 second') ELSE expires_at END WHERE id=%s",
                          (actor['id'], canonical(project_ids), canonical(scopes), ttl_days, code and token_hash(code), CODE_SECONDS, request_id))
            else:
                c.execute("UPDATE memory.oauth_grants SET status='denied',actor_id=%s,client_state=NULL,decided_at=statement_timestamp() WHERE id=%s", (actor['id'], request_id))
            self._audit(c, actor, 'oauth.approved' if approve else 'oauth.denied', resource_id=request_id)
        return {'flow': grant['flow'], 'redirect_uri': grant['redirect_uri'], 'state': grant['client_state'], 'code': code}

    def save_client_document(self, client, seconds):
        """Keep the document of a client for so many seconds; whether it could: the identifier of a registered client is never replaced."""
        with self.transaction() as c:
            c.execute(CIMD_SWEEP, (client.client_id,))
            return c.execute('INSERT INTO memory.oauth_clients(client_id,kind,client_name,redirect_uris,grant_types,fetched_at,fresh_until) '
                      "VALUES(%s,'cimd',%s,%s::jsonb,%s::jsonb,statement_timestamp(),statement_timestamp()+(%s * interval '1 second')) "
                      'ON CONFLICT (client_id) DO UPDATE SET client_name=EXCLUDED.client_name,redirect_uris=EXCLUDED.redirect_uris,grant_types=EXCLUDED.grant_types,fetched_at=EXCLUDED.fetched_at,'
                      "fresh_until=EXCLUDED.fresh_until WHERE oauth_clients.kind='cimd'",
                      (client.client_id, client.name, canonical(client.redirect_uris), canonical(client.grant_types), seconds)).rowcount == 1
