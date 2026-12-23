"""Store mixin: the registered clients of the authorization server (`oauth_clients`, design.md DC-05 and DC-06). What they may say of themselves is checked by `oauth_clients.py` before it gets here."""
from . import limits
from .store_common import canonical

# Expired copies of client documents that a new one takes away with it: whoever asks chooses the address, so the copies must not add up.
CIMD_SWEEP = ("DELETE FROM memory.oauth_clients WHERE client_id IN (SELECT client_id FROM memory.oauth_clients WHERE kind='cimd' AND fresh_until<statement_timestamp() AND client_id<>%s "
              'ORDER BY fresh_until LIMIT 20 FOR UPDATE SKIP LOCKED)')


class OAuthMixin:
    def register_client(self, client, client_ip):
        """Store a client that registered itself; the instant of its registration, in whole seconds. `prune-tables` takes it away if it never gets a token."""
        with self.transaction() as c:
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
