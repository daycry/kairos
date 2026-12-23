"""Store mixin: the registered clients of the authorization server (`oauth_clients`, design.md DC-05 and DC-06). What they may say of themselves is checked by `oauth_clients.py` before it gets here."""
from . import limits
from .errors import MemoryError
from .store_common import canonical

# Expired copies of client documents that a new one takes away with it: whoever asks chooses the address, so the copies must not add up.
CIMD_SWEEP = ("DELETE FROM memory.oauth_clients WHERE client_id IN (SELECT client_id FROM memory.oauth_clients WHERE kind='cimd' AND fresh_until<statement_timestamp() AND client_id<>%s "
              'ORDER BY fresh_until LIMIT 20 FOR UPDATE SKIP LOCKED)')

# The same rule as `prune-tables` (`admin.RETENTION_TABLES`): nobody has to run it for the table to stay small.
UNUSED_CLIENT_SWEEP = ("DELETE FROM memory.oauth_clients WHERE client_id IN (SELECT t.client_id FROM memory.oauth_clients t WHERE t.kind='dcr' AND t.last_token_at IS NULL "
                       "AND t.created_at<statement_timestamp()-interval '30 days' "
                       'AND NOT EXISTS (SELECT 1 FROM memory.oauth_grants g WHERE g.client_id=t.client_id AND g.expires_at>statement_timestamp()) ORDER BY t.created_at LIMIT 20 FOR UPDATE SKIP LOCKED)')
UNUSED_CLIENTS_MAX = 10_000  # registered clients that never got a token: nobody has to be anybody to add one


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

    def save_client_document(self, client, seconds):
        """Keep the document of a client for so many seconds; whether it could: the identifier of a registered client is never replaced."""
        with self.transaction() as c:
            c.execute(CIMD_SWEEP, (client.client_id,))
            return c.execute('INSERT INTO memory.oauth_clients(client_id,kind,client_name,redirect_uris,grant_types,fetched_at,fresh_until) '
                      "VALUES(%s,'cimd',%s,%s::jsonb,%s::jsonb,statement_timestamp(),statement_timestamp()+(%s * interval '1 second')) "
                      'ON CONFLICT (client_id) DO UPDATE SET client_name=EXCLUDED.client_name,redirect_uris=EXCLUDED.redirect_uris,grant_types=EXCLUDED.grant_types,fetched_at=EXCLUDED.fetched_at,'
                      "fresh_until=EXCLUDED.fresh_until WHERE oauth_clients.kind='cimd'",
                      (client.client_id, client.name, canonical(client.redirect_uris), canonical(client.grant_types), seconds)).rowcount == 1
