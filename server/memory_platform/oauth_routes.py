"""The authorization server (design.md DC-06): its metadata (RFC 9728 and RFC 8414), which clients read before they have a credential, their registration (RFC 7591), the authorization (RFC 6749
and 7636), the consent of the user, which the portal shows and answers for it with its session (`/v1/oauth/requests/{id}`, in the OpenAPI), the exchange of the code for a token, its revocation
(RFC 7009), and the device flow (RFC 8628) for our own client where there is no browser.

Every address comes from MEMORY_PUBLIC_URL and none from the request (`Host` and the headers of a proxy are written by whoever asks). Without a public URL there is nothing true to say: 404.
Every 401 of `/v1` sends a client to them (`challenge`, RFC 6750).
Like the callback of Google, the rest of these routes are not in the OpenAPI: their form is the one of the RFCs and of `docs/contracts/kairos-oauth-clients.md`."""
import base64
import hashlib
import re
from urllib.parse import parse_qsl, quote, urlencode

from fastapi import Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from . import limits, models as m, oauth_clients, observability
from .errors import MemoryError, NotFound
from .store_access import TOKEN_DAYS
from .store_oauth import DEVICE_INTERVAL, REQUEST_SECONDS

PROTECTED_RESOURCE = '/.well-known/oauth-protected-resource'
AUTHORIZATION_SERVER = '/.well-known/oauth-authorization-server'
PREFIX = '/oauth/'
REGISTER, AUTHORIZE, TOKEN, REVOKE, DEVICE_AUTHORIZATION = (PREFIX + name for name in ('register', 'authorize', 'token', 'revoke', 'device_authorization'))
CONNECT = '/app/connect'  # the page of the portal that shows the consent
DEVICE_PAGE = '/app/device'  # the one where the user writes the code of a device
MCP = '/mcp'  # the second name of the same resource: a client of the MCP names the address it calls
SCOPES = ['read', 'write']
CHALLENGE = {'WWW-Authenticate': {'description': 'Bearer, with `resource_metadata` (where an OAuth client finds out how to sign in) and, if a token came, `error="invalid_token"`', 'schema': {'type': 'string'}}}
MAX_STATE, MAX_SCOPE = 1024, 256
BAD_SCOPE = 'scope must include read or write'
_STATE = re.compile('[ -~]{1,%d}' % MAX_STATE)
_CHALLENGE = re.compile('[A-Za-z0-9_-]{43}')  # a SHA-256 in base64url
_VERIFIER = re.compile('[A-Za-z0-9._~-]{43,128}')  # RFC 7636 section 4.1
MAX_FORM = 16384  # bytes
_RESOURCE = re.compile(r'(https?)://(\[[0-9a-f:]+\]|[a-z0-9.-]+)(?::([0-9]+))?(/mcp)?/?', re.I)
CONSENT_ERRORS = {
    401: {'model': m.Error, 'headers': CHALLENGE, 'description': 'Authentication required'},
    403: {'model': m.Error, 'description': 'forbidden: only a session may ask (never a key, whoever owns it)'},
    404: {'model': m.Error, 'description': 'not_found: the request does not exist, expired or was already decided, or it is of a device whose code this user did not write; the application has to start again'},
}
DECISION_ERRORS = {
    **CONSENT_ERRORS,
    403: {'model': m.Error, 'description': 'forbidden: only a session may decide (never a key), the request fails the origin or CSRF check, or the user cannot give that level in one of the projects (the request is still pending)'},
    404: {'model': m.Error, 'description': 'not_found: the request does not exist, expired or was already decided, its application is no longer allowed, or it is of a device whose code this user did not write; the application has to start again'},
    503: {'model': m.Error, 'description': 'temporarily_unavailable: the document of the application cannot be downloaded now; try again after `Retry-After`'},
}
VERIFY_ERRORS = {
    401: CONSENT_ERRORS[401],
    403: {'model': m.Error, 'description': 'forbidden: only a session may do it (never a key), or the request fails the origin or CSRF check'},
    404: {'model': m.Error, 'description': 'not_found: no request waits with this code (it is wrong, it expired or its request was already decided)'},
    429: {'model': m.Error, 'description': 'too_many_codes: the user wrote 5 wrong codes in 15 minutes, in any of its sessions; nothing else of it stops. ' + '. '.join(limits.LIMIT_CODES[code] for code in limits.CLASS_CODES['write']),
          'headers': {'Retry-After': {'description': 'Seconds until the client can retry', 'schema': {'type': 'integer', 'minimum': 1}}}},
}
# What the device is told while there is no token (RFC 8628 section 3.5).
DEVICE_ERRORS = {
    'authorization_pending': 'The user has not decided yet', 'slow_down': 'Too soon: wait 5 seconds more between two requests', 'access_denied': 'The user refused',
    'expired_token': 'The time of the code ended; ask for another one', 'invalid_grant': 'The device_code is unknown or used, or it does not belong to this client',
}
# What the browser shows when there is nowhere safe to send it back to: (Spanish, English). Fixed text: nothing of the request is repeated.
PAGES = {
    'invalid_client': ('Kairos no conoce esta aplicaci\u00f3n. En el programa que la abri\u00f3, cierra la sesi\u00f3n del servidor MCP de Kairos y vuelve a conectarlo.',
                       'Kairos does not know this application. In the program that opened this page, sign out of the Kairos MCP server and connect it again.'),
    'host_not_allowed': ('Kairos no admite esta aplicaci\u00f3n en este servidor. Pide a quien lo administra que la permita.',
                         'Kairos does not accept this application on this server. Ask whoever runs it to allow it.'),
    'invalid_redirect_uri': ('La direcci\u00f3n de vuelta de la aplicaci\u00f3n no est\u00e1 permitida. Actualiza el programa o pregunta a quien administra este servidor.',
                             'The return address of the application is not allowed. Update the program, or ask whoever runs this server.'),
    'invalid_request': ('El programa ha hecho una petici\u00f3n que no es v\u00e1lida. Vuelve a \u00e9l e int\u00e9ntalo otra vez.', 'The program made a request that is not valid. Go back to it and try again.'),
    'rate_limited': ('Demasiados intentos. Espera un minuto y vuelve a conectar desde el programa.', 'Too many attempts. Wait a minute and connect again from the program.'),
    'unavailable': ('Kairos no puede responder ahora. Espera un minuto y vuelve a conectar desde el programa.', 'Kairos cannot answer now. Wait a minute and connect again from the program.'),
}
_STYLE = 'body{font:16px/1.5 system-ui,sans-serif;max-width:36rem;margin:15vh auto;padding:0 1.5rem;color:#1c1c1c;background:#fff}'
_HEAD = '<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Kairos</title><style>' + _STYLE + '</style></head>'
_BODY = '<body><h1>No se ha podido conectar</h1><p>%s</p><div lang="en"><h2>Could not connect</h2><p>%s</p></div></body></html>'
PAGE_POLICY = ("default-src 'none'; style-src 'sha256-" + base64.b64encode(hashlib.sha256(_STYLE.encode()).digest()).decode() + "'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Refused(Exception):
    """An authorization that is answered with a page (`PAGES`), never with a redirect."""


def page(name, status, retry_after=None):
    headers = {'Content-Security-Policy': PAGE_POLICY, 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff', **({'Retry-After': str(int(retry_after))} if retry_after else {})}
    return HTMLResponse(_HEAD + _BODY % PAGES[name], status_code=status, headers=headers)


def one_by_one(pairs):
    """The parameters as a dict, those without a value left out (RFC 6749 section 3.1); None if one comes twice."""
    names = [name for name, _ in pairs]
    return {name: value for name, value in pairs if value} if len(set(names)) == len(names) else None


async def form(request):
    """The body of a request of a client, in the form the RFCs ask for (`one_by_one`), or None. Never the query: it is written in logs."""
    body = await request.body()
    if request.headers.get('content-type', '').partition(';')[0].strip().lower() != 'application/x-www-form-urlencoded' or len(body) > MAX_FORM:
        return None
    try:
        return one_by_one(parse_qsl(body.decode(), keep_blank_values=True, errors='strict', max_num_fields=50))
    except ValueError:
        return None


def canonical_resource(value, public_url):
    """The resource of this server that `value` names (`resources`), or None. A client may write it with one final slash, capitals in the host or the port that the scheme has anyway (RFC 3986)."""
    found = _RESOURCE.fullmatch(value)
    if not found:
        return None
    scheme, host, port, path = found[1].lower(), found[2].lower(), found[3], found[4] or ''
    resource = scheme + '://' + host + (':' + port if port and (scheme, port) not in (('https', '443'), ('http', '80')) else '') + path
    return resource if resource in resources(public_url) else None


def asked_scopes(scope):
    """The scopes of this server that a request names, in one order, None without any; False for a `scope` that is not valid."""
    known = [name for name in SCOPES if name in scope.split(' ')]
    return False if len(scope) > MAX_SCOPE or (scope and not known) else ' '.join(known) or None


def client_redirect(uri, issuer, state, **answer):
    """The address that takes the answer of the authorization back to the client, with who answers (RFC 9207)."""
    # `%20` and not `+`: Codex shows an `error_description` as it comes
    return uri + ('&' if '?' in uri else '?') + urlencode({**answer, **({'state': state} if state else {}), 'iss': issuer}, quote_via=quote)


def resources(public_url):
    """The resources a token of this server may name (RFC 8707; `Auth.authenticate_bearer`): two names of the same one, because kairos-mcp forwards to `/v1`."""
    return (public_url, public_url + MCP) if public_url else ()


def error_body(path, code, message):
    """The body of an error of `/oauth/`, in the form of the RFCs (RFC 6749 section 5.2), or None for any other path: those have the envelope of the API."""
    return {'error': code, 'error_description': message} if path.startswith(PREFIX) else None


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
            'authorization_endpoint': url + AUTHORIZE,
            'token_endpoint': url + TOKEN,
            **({'registration_endpoint': url + REGISTER} if settings.oauth_dcr else {}),
            'revocation_endpoint': url + REVOKE,
            'device_authorization_endpoint': url + DEVICE_AUTHORIZATION,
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
    oauth_clients.warn_of_missing_hosts(settings)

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

    @app.get(AUTHORIZE, operation_id='oauth_authorize', include_in_schema=False)
    async def authorize(request: Request):
        """The order is the one of R10: until the client and its address are known to be good, nobody is sent anywhere."""
        if not settings.public_url:
            raise NotFound()
        try:
            ip = client_ip(request)
            app.state.ip_window.charge('authorize', ip)
            return RedirectResponse(await authorized(one_by_one(request.query_params.multi_items()), ip), status_code=302)
        except Refused as exc:
            return page(exc.args[0], 400)
        except Exception as exc:
            code = exc.code if isinstance(exc, MemoryError) else None
            if code == 'invalid_client':
                return page('host_not_allowed' if oauth_clients.host_not_allowed(request.query_params.get('client_id'), settings) else 'invalid_client', 400)
            if code == 'rate_limited':
                observability.LIMIT_REJECTIONS.labels('exempt', code).inc()
                return page('rate_limited', 429, exc.retry_after)
            observability.log_failure('oauth_authorize_failed', exc, 'warning', request_id=getattr(request.state, 'request_id', None))
            return page('unavailable', 503, getattr(exc, 'retry_after', None))

    async def authorized(asked, ip):
        """Where the browser goes: the consent page, or back to the client with its error."""
        if asked is None:
            raise Refused('invalid_request')
        client = await app.state.oauth_clients.resolve(asked.get('client_id'), ip)
        redirect_uri = asked.get('redirect_uri')
        if not client.accepts(redirect_uri, settings.oauth_redirect_hosts):
            raise Refused('invalid_redirect_uri')
        state = asked.get('state', '')
        if not _STATE.fullmatch(state):
            state = None
        resource = canonical_resource(asked.get('resource', ''), settings.public_url)
        scope = asked_scopes(asked.get('scope', ''))
        refused = None
        if state is None:
            refused = 'invalid_request', 'state is required: 1 to %d printable ASCII characters' % MAX_STATE
        elif 'response_type' not in asked:
            refused = 'invalid_request', 'response_type is required'
        elif asked['response_type'] != 'code':
            refused = 'unsupported_response_type', 'response_type must be code'
        elif 'authorization_code' not in client.grant_types:
            refused = 'unauthorized_client', 'The client did not register for authorization_code'
        elif asked.get('code_challenge_method') != 'S256' or not _CHALLENGE.fullmatch(asked.get('code_challenge', '')):
            refused = 'invalid_request', 'PKCE is required: code_challenge, with code_challenge_method S256'
        elif 'resource' not in asked:
            refused = 'invalid_request', 'resource is required'
        elif resource is None:
            refused = 'invalid_target', 'resource is not the one of this server'
        elif scope is False:
            refused = 'invalid_scope', BAD_SCOPE
        if refused:
            if client.kind == 'dcr' and redirect_uri.startswith('https://'):
                raise Refused('invalid_request')  # anybody registers: Kairos would send whoever follows a link to an address of theirs, without a decision of the user
            return client_redirect(redirect_uri, settings.public_url, state, error=refused[0], error_description=refused[1])
        request_id = await run_in_threadpool(store.create_oauth_request, client, redirect_uri, state, asked['code_challenge'], resource, scope)
        return settings.public_url + CONNECT + '?' + urlencode({'request': request_id})

    @app.post(TOKEN, operation_id='oauth_token', include_in_schema=False)
    async def token(request: Request):
        """No document is downloaded here (R11): the identifier of the client is compared with the one of the grant. A device asks again and again, so its limit is another one (R23)."""
        if not settings.public_url:
            raise NotFound()
        sent = await form(request) or {}
        device = sent.get('grant_type') == oauth_clients.DEVICE
        app.state.ip_window.charge('device_poll' if device else 'token', client_ip(request))
        if not sent.get('grant_type') or not sent.get('client_id'):
            raise oauth_clients.OAuthError('invalid_request', 'A form with grant_type and client_id, each once, is required', 400)
        if not (oauth_clients.may_use_a_device(sent['client_id']) if device else oauth_clients.well_formed(sent['client_id'])):
            raise oauth_clients.OAuthError('invalid_client', 'Unknown client', 401)
        if device:
            return issued_token(await polled(sent))
        if sent['grant_type'] != 'authorization_code':
            raise oauth_clients.OAuthError('unsupported_grant_type', 'grant_type must be authorization_code or the one of a device code', 400)
        if not all(sent.get(name) for name in ('code', 'redirect_uri', 'code_verifier')):
            raise oauth_clients.OAuthError('invalid_request', 'code, redirect_uri and code_verifier are required', 400)
        # The two names of this server are the same resource; without one, it is the one of the grant (R12).
        good = _VERIFIER.fullmatch(sent['code_verifier']) and ('resource' not in sent or canonical_resource(sent['resource'], settings.public_url))
        issued = good and await run_in_threadpool(store.exchange_code, sent['code'], sent['client_id'], sent['redirect_uri'], sent['code_verifier'])
        if not issued:
            raise oauth_clients.OAuthError('invalid_grant', 'The code is unknown, used or expired, or it does not belong to this request', 400)
        return issued_token(issued)

    async def polled(sent):
        """The token of the device, or the error that says what it has to do now."""
        if not sent.get('device_code'):
            raise oauth_clients.OAuthError('invalid_request', 'device_code is required', 400)
        issued, error = None, 'invalid_grant'
        if 'resource' not in sent or canonical_resource(sent['resource'], settings.public_url):
            issued, error = await run_in_threadpool(store.poll_device, sent['device_code'], sent['client_id'])
        if error:
            raise oauth_clients.OAuthError(error, DEVICE_ERRORS[error], 400)
        return issued

    def issued_token(issued):
        return JSONResponse({'access_token': issued['token'], 'token_type': 'Bearer', 'expires_in': issued['ttl_days'] * 86400, 'scope': ' '.join(name for name in SCOPES if name in issued['scopes'])},
                            headers={'Pragma': 'no-cache'})

    @app.post(DEVICE_AUTHORIZATION, operation_id='oauth_device_authorization', include_in_schema=False)
    async def device_authorization(request: Request):
        """Only for a client of ours, which is known without asking the database (R15)."""
        if not settings.public_url:
            raise NotFound()
        app.state.ip_window.charge('device_authorization', client_ip(request))
        sent = await form(request) or {}
        if not sent.get('client_id'):
            raise oauth_clients.OAuthError('invalid_request', 'A form with client_id, and each parameter once, is required', 400)
        if not oauth_clients.may_use_a_device(sent['client_id']):
            raise oauth_clients.OAuthError('invalid_client', 'Only the client of Kairos may use a device code', 401)
        resource, scope = canonical_resource(sent.get('resource', settings.public_url), settings.public_url), asked_scopes(sent.get('scope', ''))
        if resource is None:
            raise oauth_clients.OAuthError('invalid_target', 'resource is not the one of this server', 400)
        if scope is False:
            raise oauth_clients.OAuthError('invalid_scope', BAD_SCOPE, 400)
        device_code, user_code = await run_in_threadpool(store.create_device_request, oauth_clients.FIRST_PARTY[sent['client_id']], resource, scope)
        page, user_code = settings.public_url + DEVICE_PAGE, user_code[:4] + '-' + user_code[4:]
        return JSONResponse({'device_code': device_code, 'user_code': user_code, 'verification_uri': page, 'verification_uri_complete': page + '?' + urlencode({'user_code': user_code}),
                             'expires_in': REQUEST_SECONDS, 'interval': DEVICE_INTERVAL}, headers={'Pragma': 'no-cache'})

    @app.post(REVOKE, operation_id='oauth_revoke', include_in_schema=False)
    async def revoke(request: Request):
        """200 whatever came: whoever asks learns nothing of a token that is not its own (RFC 7009 section 2.2)."""
        if not settings.public_url:
            raise NotFound()
        app.state.ip_window.charge('revoke', client_ip(request))
        sent = await form(request) or {}
        if sent.get('token') and oauth_clients.well_formed(sent.get('client_id', '')):
            await run_in_threadpool(store.revoke_oauth_token, sent['token'], sent['client_id'])
        return {}


def add_consent_routes(app, settings, store, identity, client_ip):
    @app.get('/v1/oauth/requests/{request_id}', operation_id='memory_oauth_request', response_model=m.OAuthRequest, responses=CONSENT_ERRORS)
    def oauth_request(request_id: str, actor=Depends(identity)):
        found = store.oauth_request(actor, request_id)
        return {**{name: found[name] for name in ('id', 'flow', 'redirect_uri', 'level', 'projects', 'account', 'expires_at')}, 'client': oauth_clients.shown(found['client_id'], found['client_name']),
                'ttl_days': TOKEN_DAYS, 'default_ttl_days': TOKEN_DAYS[0]}

    @app.post('/v1/oauth/device/verify', operation_id='memory_oauth_device_verify', response_model=m.OAuthDeviceRequest, responses=VERIFY_ERRORS)
    def oauth_device_verify(body: m.OAuthDeviceCode, actor=Depends(identity)):
        return {'request_id': store.verify_device_code(actor, body.user_code)}

    @app.post('/v1/oauth/requests/{request_id}/decision', operation_id='memory_oauth_decision', response_model=m.OAuthDecided, responses=DECISION_ERRORS)
    async def oauth_decision(request_id: str, body: m.OAuthDecision, request: Request, actor=Depends(identity)):
        """Refusing also goes back to the application, with `access_denied`. It always works and downloads nothing: if the application is not known any more, the browser is sent nowhere."""
        found = await run_in_threadpool(store.oauth_request, actor, request_id)
        back = False
        if found['flow'] == 'code':  # it may have changed since it asked
            clients = app.state.oauth_clients
            try:
                client = await (clients.resolve(found['client_id'], client_ip(request)) if body.approve else clients.known(found['client_id'], stale=True))
            except oauth_clients.OAuthError:
                raise NotFound() from None  # its 401 would close the session of the portal
            back = bool(client) and client.accepts(found['redirect_uri'], settings.oauth_redirect_hosts)
            if body.approve and not back:
                raise NotFound()
        decided = await run_in_threadpool(store.decide_oauth_request, actor, request_id, body.approve, body.project_ids, body.level, body.ttl_days)
        answer = {'code': decided['code']} if body.approve else {'error': 'access_denied', 'error_description': 'The user refused'}
        return {'status': 'approved' if body.approve else 'denied',
                'redirect_to': client_redirect(decided['redirect_uri'], settings.public_url, decided['state'], **answer) if back else None}
