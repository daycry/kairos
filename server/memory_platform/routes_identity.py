"""Login with Google (design.md DC-02): `POST /v1/auth/google/start` and `GET /oauth/google/callback`.

The browser that starts gets the cookie `kairos_oidc`; the row of `oidc_states` keeps its hash and the hash of `state`, so the callback is good once, for ten minutes and in that browser
only. No transaction is open while Google is asked. The callback answers a navigation: always a 303, to a path of the portal or to `/login?error=<code>`. The code, the ID token, the state,
the secret and the e-mail of whoever is refused reach no log, no URL of ours and no error.
"""
import base64
import hashlib
import re
import secrets
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from . import limits, models as m, observability, oidc
from .errors import Forbidden, MemoryError
from .store_identity import OIDC_STATE_TTL

STATE_COOKIE = 'kairos_oidc'
CALLBACK = '/oauth/google/callback'
COOKIE_PATH = '/oauth/google/'
HOME = '/app'
# A closed form, not a list of what is forbidden: no scheme, host, backslash, control character, percent sign, dot segment or fragment fits in it.
PORTAL_PATH = re.compile(r'/app(?:/[A-Za-z0-9_-]+)*/?(?:\?[A-Za-z0-9_.~=&-]*)?')
MAX_RETURN_TO = 512
# The codes `/login?error=` may carry; anything else is `service_unavailable`. Phase 13 adds the ones of the invitations.
LOGIN_ERRORS = frozenset({'access_denied', 'email_unverified', 'google_unavailable', 'oidc_not_configured', 'rate_limited'})

START_ERRORS = {
    403: {'model': m.Error, 'description': 'forbidden: the request has no allowed origin. access_denied: the invitation is not valid'},
    429: {'model': m.Error, 'description': 'rate_limited: too many starts from the client, or too many failed logins',
          'headers': {'Retry-After': {'description': 'Seconds until the client can retry', 'schema': {'type': 'integer', 'minimum': 1}}}},
    503: {'model': m.Error, 'description': 'oidc_not_configured: the server has no Google client. google_unavailable: Google does not answer'},
}


def safe_return_to(value):
    """`value` when it is a path of the portal, else `/app`."""
    return value if isinstance(value, str) and len(value) <= MAX_RETURN_TO and PORTAL_PATH.fullmatch(value) else HOME


def add_google_routes(app, settings, store, auth, client_ip, set_session):
    window = app.state.ip_window = limits.IpWindow()

    @app.post('/v1/auth/google/start', operation_id='memory_google_start', response_model=m.GoogleAuthorize, responses=START_ERRORS)
    async def google_start(payload: m.GoogleStart, request: Request):
        if request.headers.get('origin') not in settings.allowed_origins:
            raise Forbidden('Invalid login origin')
        await run_in_threadpool(settings.require_google_oidc)
        ip = client_ip(request)
        window.charge('google_start', ip)
        if payload.purpose != 'login':
            raise MemoryError('access_denied', 'Access denied', 403)  # the invitations are of phase 13 (DC-03): until then none is valid
        document = await oidc.discovery()
        state, binding, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(4))
        await run_in_threadpool(store.save_oidc_state, state, binding, nonce, verifier, safe_return_to(payload.return_to), ip)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        response = JSONResponse({'authorize_url': document['authorization_endpoint'] + '?' + urlencode({
            'response_type': 'code', 'scope': 'openid email profile', 'client_id': settings.oidc_google_client_id,
            'redirect_uri': settings.public_url + CALLBACK, 'state': state, 'nonce': nonce,
            'code_challenge': challenge, 'code_challenge_method': 'S256', 'prompt': 'select_account'})})
        response.set_cookie(STATE_COOKIE, binding, max_age=OIDC_STATE_TTL, httponly=True, secure=settings.cookie_secure, samesite='lax', path=COOKIE_PATH)
        return response

    @app.get(CALLBACK, operation_id='memory_google_callback', include_in_schema=False)
    async def google_callback(request: Request):
        query, ip = request.query_params, client_ip(request)
        token = flow = code = None
        stage = 'state'  # the step that refused, for the log
        try:
            # An image or a frame of another page is not a login: refused before anything, so no page can spend the failures of the IP of who visits it.
            if request.headers.get('sec-fetch-dest', 'document') != 'document':
                raise MemoryError('access_denied', 'Access denied', 403)
            secret = await run_in_threadpool(settings.require_google_oidc)
            try:
                flow = await run_in_threadpool(store.consume_oidc_state, query.get('state', ''), request.cookies.get(STATE_COOKIE, ''), ip)
                if not flow:
                    raise oidc.InvalidToken()
                if 'error' in query:  # the user went back, or Google refused: the state was good, so it is not a failure of the IP
                    raise MemoryError('access_denied', 'Access denied', 403)
                stage = 'token'
                if not query.get('code'):
                    raise oidc.InvalidToken()
                id_token = await oidc.exchange_code(query.get('code', ''), flow['code_verifier'], settings.public_url + CALLBACK, settings.oidc_google_client_id, secret)
                claims = await oidc.validate_id_token(id_token, settings.oidc_google_client_id, flow['nonce'], settings.oidc_allowed_domains)
                stage = 'account'
                # Phase 13 (DC-02, DC-03) resolves here the invitation and the pending link, in the transaction that finds the identity; until then they are refused like an unknown subject.
                if flow['purpose'] == 'login':
                    token = await run_in_threadpool(auth.google_login, claims, ip)
                if not token:
                    raise oidc.InvalidToken()
            except (oidc.InvalidToken, oidc.EmailUnverified):
                await run_in_threadpool(store.record_google_failure, ip)
                observability.LOGIN_USER_FAILURES.inc()
                raise
        except MemoryError as exc:
            code = exc.code if exc.code in LOGIN_ERRORS else 'service_unavailable'
            observability.log_event('google_login_refused', 'warning', stage=stage, code=code)
            if code in limits.LIMIT_REASONS:
                observability.LIMIT_REJECTIONS.labels(limits.route_class('memory_google_callback'), code).inc()
        except Exception as exc:
            code = 'service_unavailable'
            observability.log_failure('google_callback_failed', exc, stage=stage)  # the type only
        response = RedirectResponse('/login?error=' + code if code else safe_return_to(flow['return_to']), 303, headers={'Referrer-Policy': 'no-referrer'})
        if flow:
            response.delete_cookie(STATE_COOKIE, path=COOKIE_PATH, httponly=True, secure=settings.cookie_secure, samesite='lax')
        if not code:
            set_session(response, token)
        return response
