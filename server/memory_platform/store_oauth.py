"""Store mixin: the registered clients of the authorization server (`oauth_clients`, design.md DC-05 and DC-06). What they may say of themselves is checked by `oauth_clients.py` before it gets here."""
from . import limits
from .store_common import canonical


class OAuthMixin:
    def register_client(self, client, client_ip):
        """Store a client that registered itself; the instant of its registration, in whole seconds. `prune-tables` takes it away if it never gets a token."""
        with self.transaction() as c:
            return c.execute("INSERT INTO memory.oauth_clients(client_id,kind,client_name,redirect_uris,grant_types,registered_ip) VALUES(%s,'dcr',%s,%s::jsonb,%s::jsonb,%s) "
                             'RETURNING floor(extract(epoch FROM created_at))::bigint AS at',
                             (client.client_id, client.name, canonical(client.redirect_uris), canonical(client.grant_types), limits.ip_bucket(client_ip))).fetchone()['at']

    def oauth_client(self, client_id, kind):
        """The stored client of this identifier and kind, or None."""
        with self.transaction() as c:
            return c.execute('SELECT client_name,redirect_uris,grant_types FROM memory.oauth_clients WHERE client_id=%s AND kind=%s', (client_id, kind)).fetchone()
