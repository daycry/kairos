"""The authorization server (design.md DC-06): its metadata (RFC 9728 and RFC 8414), which clients read before they have a credential.

Every address comes from MEMORY_PUBLIC_URL and none from the request (`Host` and the headers of a proxy are written by whoever asks). Without a public URL there is nothing true to say: 404.
Every 401 of `/v1` sends a client to them (`challenge`, RFC 6750).
Like the callback of Google, these routes are not in the OpenAPI: their form is the one of the RFCs and of `docs/contracts/kairos-oauth-clients.md`."""
from .errors import NotFound

PROTECTED_RESOURCE = '/.well-known/oauth-protected-resource'
AUTHORIZATION_SERVER = '/.well-known/oauth-authorization-server'
MCP = '/mcp'  # the second name of the same resource: a client of the MCP names the address it calls
SCOPES = ['read', 'write']
CHALLENGE = {'WWW-Authenticate': {'description': 'Bearer, with `resource_metadata` (where an OAuth client finds out how to sign in) and, if a token came, `error="invalid_token"`', 'schema': {'type': 'string'}}}


def resources(public_url):
    """The resources a token of this server may name (RFC 8707; `Auth.authenticate_bearer`): two names of the same one, because kairos-mcp forwards to `/v1`."""
    return (public_url, public_url + MCP) if public_url else ()


def challenge(public_url, authorization):
    """The `WWW-Authenticate` of a 401 of `/v1`. Without a public URL there are no metadata to name."""
    scheme, _, token = (authorization or '').partition(' ')
    said = ['resource_metadata="%s"' % (public_url + PROTECTED_RESOURCE)] if public_url else []
    if scheme.lower() == 'bearer' and token.strip():
        said.append('error="invalid_token"')
    return ' '.join(['Bearer', ', '.join(said)]).strip()


def add_metadata_routes(app, settings):
    def issuer():
        if not settings.public_url:
            raise NotFound()
        return settings.public_url

    def protected_resource(path):
        url = issuer()
        return {'resource': url + path, 'authorization_servers': [url], 'scopes_supported': SCOPES, 'bearer_methods_supported': ['header']}

    @app.get(PROTECTED_RESOURCE, operation_id='oauth_protected_resource', include_in_schema=False)
    async def api_resource():
        return protected_resource('')

    @app.get(PROTECTED_RESOURCE + MCP, operation_id='oauth_protected_resource_mcp', include_in_schema=False)
    async def mcp_resource():
        return protected_resource(MCP)

    @app.get(AUTHORIZATION_SERVER, operation_id='oauth_authorization_server', include_in_schema=False)
    async def authorization_server():
        url = issuer()
        return {
            'issuer': url,
            'authorization_endpoint': url + '/oauth/authorize',
            'token_endpoint': url + '/oauth/token',
            'registration_endpoint': url + '/oauth/register',
            'revocation_endpoint': url + '/oauth/revoke',
            'device_authorization_endpoint': url + '/oauth/device_authorization',
            'response_types_supported': ['code'],
            'grant_types_supported': ['authorization_code', 'urn:ietf:params:oauth:grant-type:device_code'],
            'code_challenge_methods_supported': ['S256'],
            'token_endpoint_auth_methods_supported': ['none'],
            'scopes_supported': SCOPES,
            'authorization_response_iss_parameter_supported': True,
            'client_id_metadata_document_supported': False,
        }

    @app.get('/.well-known{other:path}', operation_id='well_known_unknown', include_in_schema=False)
    async def unknown(other):
        """Without it, one of the paths above with a final slash would be a redirect to an address made from `Host`."""
        raise NotFound()
