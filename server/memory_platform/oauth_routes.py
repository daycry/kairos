"""The authorization server (design.md DC-06): its metadata (RFC 9728 and RFC 8414), which clients read before they have a credential, and their registration (RFC 7591).

Every address comes from MEMORY_PUBLIC_URL and none from the request (`Host` and the headers of a proxy are written by whoever asks). Without a public URL there is nothing true to say: 404.
Every 401 of `/v1` sends a client to them (`challenge`, RFC 6750).
Like the callback of Google, these routes are not in the OpenAPI: their form is the one of the RFCs and of `docs/contracts/kairos-oauth-clients.md`."""
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import oauth_clients
from .errors import NotFound

PROTECTED_RESOURCE = '/.well-known/oauth-protected-resource'
AUTHORIZATION_SERVER = '/.well-known/oauth-authorization-server'
REGISTER = '/oauth/register'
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
            **({'registration_endpoint': url + REGISTER} if settings.oauth_dcr else {}),
            'revocation_endpoint': url + '/oauth/revoke',
            'device_authorization_endpoint': url + '/oauth/device_authorization',
            'response_types_supported': ['code'],
            'grant_types_supported': list(oauth_clients.GRANT_TYPES),
            'code_challenge_methods_supported': ['S256'],
            'token_endpoint_auth_methods_supported': ['none'],
            'scopes_supported': SCOPES,
            'authorization_response_iss_parameter_supported': True,
            'client_id_metadata_document_supported': bool(settings.oauth_cimd_hosts),
        }


def add_client_routes(app, settings, store, client_ip):
    app.state.oauth_clients = oauth_clients.Clients(store, settings)

    @app.exception_handler(oauth_clients.OAuthError)
    async def refused(request, exc):
        """The errors of `/oauth/` have the form of the RFCs, not the envelope of the API."""
        return JSONResponse({'error': exc.code, 'error_description': exc.message}, status_code=exc.status_code)

    @app.post(REGISTER, operation_id='oauth_register', include_in_schema=False, status_code=201)
    async def register(request: Request):
        if not (settings.public_url and settings.oauth_dcr):
            raise NotFound()
        ip = client_ip(request)
        app.state.ip_window.charge('register', ip)
        client = oauth_clients.registration(request.headers.get('content-type', ''), await request.body(), settings.oauth_redirect_hosts)
        issued_at = await run_in_threadpool(store.register_client, client, ip)
        return {'client_id': client.client_id, 'client_id_issued_at': issued_at, **({'client_name': client.name} if client.name else {}), 'redirect_uris': client.redirect_uris,
                'grant_types': client.grant_types, 'response_types': ['code'], 'token_endpoint_auth_method': 'none'}
