"""Store mixin: the registered clients of the authorization server (`oauth_clients`, design.md DC-05 and DC-06). What they may say of themselves is checked by `oauth_clients.py` before it gets here."""
import base64
import hashlib
import hmac
import re
import secrets

from . import limits
from .auth import token_hash
from .auth_scope import invalidate_auth
from .errors import Forbidden, MemoryError, NotFound, Unauthorized
from .store_auth import SHARE_LEVELS
from .store_common import canonical

# Copies of client documents that a new one takes away with it, when they are of no use even while the document cannot be downloaded (`oauth_client`): whoever asks chooses the address, so the
# copies must not add up.
CIMD_SWEEP = ("DELETE FROM memory.oauth_clients WHERE client_id IN (SELECT client_id FROM memory.oauth_clients WHERE kind='cimd' AND fetched_at<statement_timestamp()-interval '24 hours' "
              'AND client_id<>%s ORDER BY fetched_at LIMIT 20 FOR UPDATE SKIP LOCKED)')

# Registered clients that never got a token and are not getting one now, the oldest first: `most` of those with `days` or more, of the IP `ip` or of all.
UNUSED_CLIENT_SWEEP = ("DELETE FROM memory.oauth_clients WHERE client_id IN (SELECT t.client_id FROM memory.oauth_clients t WHERE t.kind='dcr' AND t.last_token_at IS NULL "
                       "AND t.created_at<statement_timestamp()-%(days)s*interval '1 day' AND (%(ip)s::text IS NULL OR t.registered_ip=%(ip)s) "
                       'AND NOT EXISTS (SELECT 1 FROM memory.oauth_grants g WHERE g.client_id=t.client_id AND g.expires_at>statement_timestamp()) ORDER BY t.created_at LIMIT %(most)s FOR UPDATE SKIP LOCKED)')
# How many of those there may be, in total and of each IP (`limits.ip_bucket`): nobody has to be anybody to add one. `prune-tables` takes away only the ones of thirty days, so it does not
# make room: a new registration does, with the oldest ones of more than a day.
UNUSED_CLIENTS_MAX, UNUSED_CLIENTS_PER_IP = 10_000, 100
REGISTER_RETRY = 3600  # seconds, for whoever finds no room

# Grants that are over. A device asks by itself what became of its request, so the ones of that flow stay ten minutes more (R24; the same in `admin.RETENTION_TABLES`).
GRANT_SWEEP = ("DELETE FROM memory.oauth_grants WHERE id IN (SELECT id FROM memory.oauth_grants WHERE expires_at<statement_timestamp() "
               "AND (flow='code' OR expires_at<statement_timestamp()-interval '10 minutes') ORDER BY expires_at LIMIT 20 FOR UPDATE SKIP LOCKED)")
REQUEST_SECONDS, CODE_SECONDS = 600, 60  # for the user to decide, and for the client to come for its token once it did
DEVICE_INTERVAL, DEVICE_SLOWER, DEVICE_INTERVAL_MAX = 5, 5, 30  # seconds between two questions of a device, how much each one that comes too early adds, and up to how much
USER_ALPHABET = 'BCDFGHJKLMNPQRSTVWXZ'  # RFC 8628 section 6.1: no vowels, so no words, and nothing that looks like something else
_USER_CODE = re.compile('[%s]{8}' % USER_ALPHABET)
UNNAMED = 'Unnamed application'  # the name of the token of a client that gave none


def level_of(scope):
    """The sharing level (`SHARE_LEVELS`) of a requested scope; without one, the least."""
    asked = set((scope or '').split())
    return 'read_write' if {'read', 'write'} <= asked else 'write' if 'write' in asked else 'read'


def new_user_code():
    return ''.join(secrets.choice(USER_ALPHABET) for _ in range(8))


def typed_user_code(typed):
    """The code that somebody wrote, without what people add to it (small letters, hyphens, spaces), or None: it cannot be one."""
    code = ''.join(typed.upper().replace('-', '').split())
    return code if _USER_CODE.fullmatch(code) else None


class OAuthMixin:
    def register_client(self, client, client_ip):
        """Store a client that registered itself; the instant of its registration, in whole seconds. If it never gets a token, it goes after thirty days (`prune-tables`, or any later
        registration), or after one day if its room is needed. Without room, 429 for an IP that has UNUSED_CLIENTS_PER_IP of those, and 503 when there are UNUSED_CLIENTS_MAX in total."""
        ip = limits.ip_bucket(client_ip)
        with self.transaction() as c:
            c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', ('oauth-register',))  # the counts below are exact
            c.execute(UNUSED_CLIENT_SWEEP, {'days': 30, 'ip': None, 'most': 20})
            count = c.execute("SELECT count(*) AS total,count(*) FILTER (WHERE registered_ip=%s) AS own FROM memory.oauth_clients WHERE kind='dcr' AND last_token_at IS NULL", (ip,)).fetchone()
            freed = self._make_room(c, count['own'] - UNUSED_CLIENTS_PER_IP + 1, ip, limits.too_many('rate_limited', REGISTER_RETRY))
            self._make_room(c, count['total'] - freed - UNUSED_CLIENTS_MAX + 1, None,
                            MemoryError('temporarily_unavailable', 'Too many applications are registered and not used; try again later', 503, retry_after=REGISTER_RETRY))
            return c.execute("INSERT INTO memory.oauth_clients(client_id,kind,client_name,redirect_uris,grant_types,registered_ip) VALUES(%s,'dcr',%s,%s::jsonb,%s::jsonb,%s) "
                             'RETURNING floor(extract(epoch FROM created_at))::bigint AS at',
                             (client.client_id, client.name, canonical(client.redirect_uris), canonical(client.grant_types), ip)).fetchone()['at']

    @staticmethod
    def _make_room(c, most, ip, refusal):
        """Delete that many clients without a token, of more than a day; how many it deleted. With fewer, the refusal, and the transaction leaves everything as it was."""
        if most <= 0:
            return 0
        if c.execute(UNUSED_CLIENT_SWEEP, {'days': 1, 'ip': ip, 'most': most}).rowcount < most:
            raise refusal
        return most

    def oauth_client(self, client_id, kind, stale=False):
        """The stored client of this identifier and kind, or None; the copy of a document (`cimd`), only while it is fresh or, with `stale`, for 24 hours since it was downloaded."""
        with self.transaction() as c:
            return c.execute("SELECT client_name,redirect_uris,grant_types FROM memory.oauth_clients WHERE client_id=%s AND kind=%s AND (kind='dcr' OR fresh_until>clock_timestamp() "
                             "OR (%s AND fetched_at>clock_timestamp()-interval '24 hours'))", (client_id, kind, stale)).fetchone()

    def create_oauth_request(self, client, redirect_uri, state, challenge, resource, scope):
        """A grant that waits for the user, with everything already checked by `oauth_routes`; its identifier. Whoever has no credential can make one, so each takes away up to twenty expired ones."""
        request_id = secrets.token_urlsafe(32)
        with self.transaction() as c:
            c.execute(GRANT_SWEEP)
            c.execute('INSERT INTO memory.oauth_grants(id,flow,client_id,client_name,redirect_uri,client_state,code_challenge,resource,requested_scope,expires_at) '
                      "VALUES(%s,'code',%s,%s,%s,%s,%s,%s,%s,now()+(%s * interval '1 second'))",
                      (request_id, client.client_id, client.name, redirect_uri, state, challenge, resource, scope, REQUEST_SECONDS))
        return request_id

    def create_device_request(self, client, resource, scope):
        """The grant of a program without a browser, with everything already checked by `oauth_routes`: `(device_code, user_code)`, of which only the hashes are kept. A code for people that
        another request has is made again, three times at most."""
        device_code = secrets.token_urlsafe(32)
        with self.transaction() as c:
            c.execute(GRANT_SWEEP)
            for _ in range(4):
                user_code = new_user_code()
                if c.execute('INSERT INTO memory.oauth_grants(id,flow,client_id,client_name,resource,requested_scope,device_code_hash,user_code_hash,interval_seconds,expires_at) '
                             "VALUES(%s,'device',%s,%s,%s,%s,%s,%s,%s,now()+(%s * interval '1 second')) ON CONFLICT (user_code_hash) DO NOTHING",
                             (secrets.token_urlsafe(32), client.client_id, client.name, resource, scope, token_hash(device_code), token_hash(user_code), DEVICE_INTERVAL, REQUEST_SECONDS)).rowcount:
                    return device_code, user_code
        raise MemoryError('temporarily_unavailable', 'No code is free now; try again later', 503, retry_after=DEVICE_INTERVAL)

    def verify_device_code(self, actor, typed):
        """The request that waits with this code, which from now on is of this user: only it sees it and decides it (R20). The same 404 for whatever is wrong with the code. Five that could be
        one and are not stop the user for a while (`limits.check_device_codes`): the count is stored in this transaction, and the 404 is said once it has ended."""
        code, found = typed_user_code(typed), None
        with self.transaction() as c:
            self._consenting(c, actor)
            if code:
                c.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))', (limits.code_key(actor['id']),))
                invalidate_auth(c)
                self._active(c, actor)  # the session may have been closed while this waited
                limits.check_device_codes(c, actor['id'])
                found = c.execute("UPDATE memory.oauth_grants SET actor_id=%s WHERE user_code_hash=%s AND flow='device' AND status='pending' AND expires_at>clock_timestamp() RETURNING id",
                                  (actor['id'], token_hash(code))).fetchone()
                if not found:
                    limits.record_device_code(c, actor['id'])
        if not found:
            raise NotFound()
        return found['id']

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
        """The pending grant and what this user may give it: each project with the levels whose every permission it has there. 404 the same for one that never was, expired or was decided, and
        for the one of a device whose code this user did not write."""
        with self.transaction() as c:
            account = self._consenting(c, actor)['username']
            grant = c.execute('SELECT id,flow,client_id,client_name,redirect_uri,requested_scope,expires_at FROM memory.oauth_grants '
                              "WHERE id=%s AND status='pending' AND expires_at>clock_timestamp() AND (flow='code' OR actor_id=%s)", (request_id, actor['id'])).fetchone()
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
            grant = c.execute("SELECT flow,redirect_uri,client_state FROM memory.oauth_grants WHERE id=%s AND status='pending' AND expires_at>clock_timestamp() AND (flow='code' OR actor_id=%s) FOR UPDATE",
                              (request_id, actor['id'])).fetchone()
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
                          "expires_at=statement_timestamp()+(%s * interval '1 second') WHERE id=%s",
                          (actor['id'], canonical(project_ids), canonical(scopes), ttl_days, code and token_hash(code), CODE_SECONDS, request_id))
            else:
                c.execute("UPDATE memory.oauth_grants SET status='denied',actor_id=%s,client_state=NULL,decided_at=statement_timestamp() WHERE id=%s", (actor['id'], request_id))
            self._audit(c, actor, 'oauth.approved' if approve else 'oauth.denied', resource_id=request_id)
        return {'flow': grant['flow'], 'redirect_uri': grant['redirect_uri'], 'state': grant['client_state'], 'code': code}

    def _issue_grant(self, c, grant):
        """The token of an approved grant that is locked, which is `exchanged` from now on. The user decided with its session; the permissions are the ones it has now."""
        client_id = grant['client_id']
        issued = self.issue_token(c, {'id': grant['actor_id'], 'credential_type': 'bootstrap'}, 'oauth', grant['client_name'] or UNNAMED, grant['project_ids'], grant['scopes'], grant['ttl_days'],
                                  client_id=client_id, client_name=grant['client_name'], resource=grant['resource'], grant_id=grant['id'])
        if client_id.startswith('dcr_') and not c.execute("UPDATE memory.oauth_clients SET last_token_at=statement_timestamp() WHERE client_id=%s AND kind='dcr'", (client_id,)).rowcount:
            raise NotFound()  # it was deleted meanwhile: nothing of this is kept
        c.execute("UPDATE memory.oauth_grants SET status='exchanged',key_id=%s,exchanged_at=statement_timestamp(),expires_at=statement_timestamp()+interval '24 hours' WHERE id=%s", (issued['id'], grant['id']))
        return {'token': issued['token'], 'scopes': grant['scopes'], 'ttl_days': grant['ttl_days']}

    def exchange_code(self, code, client_id, redirect_uri, verifier):
        """The token of an approved grant, or None: `invalid_grant`, and the caller says it once this transaction has ended, because it may have revoked something (R2).

        The row is found only by the code and locked first, so of two exchanges at the same time the second sees what the first did. A wrong client, address or verifier changes nothing (R13):
        whoever finds a code in a history cannot spend it, nor disconnect the user. With all of them right, a code that was already exchanged is a stolen one: its token stops."""
        try:
            with self.transaction() as c:
                grant = c.execute('SELECT id,client_id,client_name,redirect_uri,code_challenge,resource,status,actor_id,project_ids,scopes,ttl_days,key_id,expires_at>clock_timestamp() AS live '
                                  "FROM memory.oauth_grants WHERE code_hash=%s AND flow='code' FOR UPDATE", (token_hash(code),)).fetchone()
                if not grant or grant['client_id'] != client_id or grant['redirect_uri'] != redirect_uri:
                    return None
                challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=')
                if not hmac.compare_digest(challenge, grant['code_challenge'].encode()):
                    return None
                if grant['status'] == 'exchanged':
                    self._revoke_token(c, grant['key_id'], 'oauth.code_reused')
                    return None
                if grant['status'] != 'approved' or not grant['live']:
                    return None
                return self._issue_grant(c, grant)
        except (Unauthorized, Forbidden, NotFound):  # the user was disabled or lost a permission after it decided (R9)
            return None

    def poll_device(self, device_code, client_id):
        """What became of the request of a device: `(token, None)`, or `(None, error)` with the error of RFC 8628, said by the caller once this transaction has ended, because it may have revoked
        something (R2). The order is the one of R22. The row is locked first, so of two questions at the same time the second sees what the first did. One that waits costs one UPDATE."""
        try:
            with self.transaction() as c:
                grant = c.execute('SELECT id,client_id,client_name,resource,status,actor_id,project_ids,scopes,ttl_days,key_id,interval_seconds,expires_at>clock_timestamp() AS live,'
                                  "last_poll_at+interval_seconds*interval '1 second'>clock_timestamp() AS early FROM memory.oauth_grants WHERE device_code_hash=%s AND flow='device' FOR UPDATE",
                                  (token_hash(device_code),)).fetchone()
                if not grant or grant['client_id'] != client_id:
                    return None, 'invalid_grant'
                if grant['status'] == 'exchanged':  # whoever asks now has a copy of the code
                    self._revoke_token(c, grant['key_id'], 'oauth.code_reused')
                    return None, 'invalid_grant'
                if grant['status'] == 'denied':
                    return None, 'access_denied'
                if not grant['live']:
                    return None, 'expired_token'
                if grant['status'] == 'approved':
                    return self._issue_grant(c, grant), None
                interval = min(grant['interval_seconds'] + DEVICE_SLOWER, DEVICE_INTERVAL_MAX) if grant['early'] else grant['interval_seconds']
                c.execute('UPDATE memory.oauth_grants SET last_poll_at=clock_timestamp(),interval_seconds=%s WHERE id=%s', (interval, grant['id']))
                return None, 'slow_down' if grant['early'] else 'authorization_pending'
        except (Unauthorized, Forbidden, NotFound):  # as in `exchange_code`
            return None, 'invalid_grant'

    def revoke_oauth_token(self, token, client_id):
        """Revoke a token of this client (RFC 7009). Whoever has the token may: nothing says whether there was one."""
        with self.transaction() as c:
            key = c.execute("SELECT id FROM memory.api_keys WHERE token_hash=%s AND kind='oauth' AND client_id=%s", (token_hash(token), client_id)).fetchone()
            if key:
                self._revoke_token(c, key['id'], 'oauth.revoked')

    def forget_client_document(self, client_id):
        """The document is no longer good: its copy must not be used later, when it cannot be downloaded."""
        with self.transaction() as c:
            c.execute("DELETE FROM memory.oauth_clients WHERE client_id=%s AND kind='cimd'", (client_id,))

    def save_client_document(self, client, seconds):
        """Keep the document of a client for so many seconds; whether it could: the identifier of a registered client is never replaced."""
        with self.transaction() as c:
            c.execute(CIMD_SWEEP, (client.client_id,))
            return c.execute('INSERT INTO memory.oauth_clients(client_id,kind,client_name,redirect_uris,grant_types,fetched_at,fresh_until) '
                      "VALUES(%s,'cimd',%s,%s::jsonb,%s::jsonb,statement_timestamp(),statement_timestamp()+(%s * interval '1 second')) "
                      'ON CONFLICT (client_id) DO UPDATE SET client_name=EXCLUDED.client_name,redirect_uris=EXCLUDED.redirect_uris,grant_types=EXCLUDED.grant_types,fetched_at=EXCLUDED.fetched_at,'
                      "fresh_until=EXCLUDED.fresh_until WHERE oauth_clients.kind='cimd'",
                      (client.client_id, client.name, canonical(client.redirect_uris), canonical(client.grant_types), seconds)).rowcount == 1
