"""Login with Google (design.md DC-02): `POST /v1/auth/google/start` and `GET /oauth/google/callback`. Invitations of the global administrator (DC-03): `/v1/invitations`.

The browser that starts gets the cookie of the flow (`state_cookie`); the row of `oidc_states` keeps its hash and the hash of `state`, so the callback is good once, for ten minutes and in that browser
only. No transaction is open while Google is asked. The callback answers a navigation: always a 303, to a path of the portal or to `/login?error=<code>`. The code, the ID token, the state,
the secret and the e-mail of whoever is refused reach no log, no URL of ours and no error.
"""
import base64
import hashlib
import re
import secrets
from urllib.parse import urlencode, urlsplit

from fastapi import Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from . import limits, models as m, observability, oidc
from .errors import Forbidden, MemoryError
from .oauth_routes import CHALLENGE
from .store_identity import OIDC_STATE_TTL

CALLBACK = '/oauth/google/callback'
HOME = '/app'
# A closed form, not a list of what is forbidden: no scheme, host, backslash, control character, percent sign, dot segment or fragment fits in it.
PORTAL_PATH = re.compile(r'/app(?:/[A-Za-z0-9_-]+)*/?(?:\?[A-Za-z0-9_.~=&-]*)?')
MAX_RETURN_TO = 512
# The codes `/login?error=` may carry; anything else is `service_unavailable`.
LOGIN_ERRORS = frozenset({'access_denied', 'already_registered', 'email_unverified', 'google_unavailable', 'invitation_invalid', 'invitation_other_account', 'oidc_not_configured', 'rate_limited'})

START_ERRORS = {
    403: {'model': m.Error, 'description': 'forbidden: the request has no allowed origin. invitation_invalid: the invitation is unknown, used, revoked or expired'},
    409: {'model': m.UsePublicUrl, 'description': 'use_public_url: the origin is allowed but is another host than the public URL, where Google returns; start again at `public_url`'},
    429: {'model': m.Error, 'description': 'rate_limited: too many starts from the client, or too many failed logins',
          'headers': {'Retry-After': {'description': 'Seconds until the client can retry', 'schema': {'type': 'integer', 'minimum': 1}}}},
    503: {'model': m.Error, 'description': 'oidc_not_configured: the server has no Google client. google_unavailable: Google does not answer'},
}
INVITE_ERRORS = {
    401: {'model': m.Error, 'headers': CHALLENGE, 'description': 'Authentication required'},
    403: {'model': m.Error, 'description': 'The global administrator with a session is needed (a key is never enough), or the request fails the origin or CSRF check'},
}
INVITE_CREATE_ERRORS = {
    **INVITE_ERRORS,
    404: {'model': m.Error, 'description': 'not_found: no such project'},
    422: {'model': m.Error, 'description': 'invalid_email. invalid_grants: a project is named more than once. invalid_request'},
    503: {'model': m.Error, 'description': 'oidc_not_configured: nobody could accept it'},
}
INVITE_REVOKE_ERRORS = {
    **INVITE_ERRORS,
    404: {'model': m.Error, 'description': 'No such invitation'},
    409: {'model': m.Error, 'description': 'conflict: it was already accepted'},
}


class UsePublicUrl(MemoryError):
    """The cookie of the flow would stay on the host of the request and the callback arrives at the one of `public_url`: that login could never end."""
    def __init__(self, public_url):
        super().__init__('use_public_url', 'Google login starts at the public URL of the server', 409)
        self.public_url = public_url


def safe_return_to(value):
    """`value` when it is a path of the portal, else `/app`."""
    return value if isinstance(value, str) and len(value) <= MAX_RETURN_TO and PORTAL_PATH.fullmatch(value) else HOME


def state_cookie(secure):
    """Name and path of the cookie of the flow. With HTTPS the prefix `__Host-` (it needs `Secure` and the path `/`) keeps a sibling subdomain from planting its own; without, only this path sees it."""
    return ('__Host-kairos_oidc', '/') if secure else ('kairos_oidc', '/oauth/google/')


def loopback_twin(public_url):
    """The same address with the other name of this machine (`localhost` <-> `127.0.0.1`); None when the public URL is not one of them."""
    parts = urlsplit(public_url or '')
    other = {'127.0.0.1': 'localhost', 'localhost': '127.0.0.1'}.get(parts.hostname)
    return other and f'{parts.scheme}://{other}' + (f':{parts.port}' if parts.port else '')


def prefetched(request):
    """The browser asks on its own, before anybody goes there: it must not spend the login the user is about to finish."""
    return any('prefetch' in request.headers.get(name, '').lower() for name in ('sec-purpose', 'purpose'))


def add_google_routes(app, settings, store, auth, client_ip, set_session, close_old_session):
    cookie_name, cookie_path = state_cookie(settings.cookie_secure)
    window = app.state.ip_window = limits.IpWindow()

    @app.post('/v1/auth/google/start', operation_id='memory_google_start', response_model=m.GoogleAuthorize, responses=START_ERRORS)
    async def google_start(payload: m.GoogleStart, request: Request):
        origin = request.headers.get('origin')
        if origin not in settings.allowed_origins and (not origin or origin != loopback_twin(settings.public_url)):  # the twin is not allowed: it is only told where to go, below
            raise Forbidden('Invalid login origin')
        await run_in_threadpool(settings.require_google_oidc)
        if urlsplit(origin).hostname != urlsplit(settings.public_url).hostname:  # the host only: a cookie is shared by every port of its host
            raise UsePublicUrl(settings.public_url)
        ip = client_ip(request)
        window.charge('google_start', ip)
        invitation_id = await run_in_threadpool(store.open_invitation, payload.invitation_token or '') if payload.purpose == 'invitation' else None
        document = await oidc.discovery()
        state, binding, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(4))
        await run_in_threadpool(store.save_oidc_state, state, binding, nonce, verifier, safe_return_to(payload.return_to), ip, invitation_id)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        await run_in_threadpool(close_old_session, request)  # here and not in the callback: that cookie is `SameSite=Strict`, so it does not travel when the browser comes back from Google
        response = JSONResponse({'authorize_url': document['authorization_endpoint'] + '?' + urlencode({
            'response_type': 'code', 'scope': 'openid email profile', 'client_id': settings.oidc_google_client_id,
            'redirect_uri': settings.public_url + CALLBACK, 'state': state, 'nonce': nonce,
            'code_challenge': challenge, 'code_challenge_method': 'S256', 'prompt': 'select_account'})})
        response.set_cookie(cookie_name, binding, max_age=OIDC_STATE_TTL, httponly=True, secure=settings.cookie_secure, samesite='lax', path=cookie_path)
        return response

    @app.get(CALLBACK, operation_id='memory_google_callback', include_in_schema=False)
    async def google_callback(request: Request):
        query, ip = request.query_params, client_ip(request)
        token = flow = code = None
        stage = 'state'  # the step that refused, for the log
        try:
            # An image, a frame or a prefetch is not a login: refused before anything is spent.
            if request.headers.get('sec-fetch-dest', 'document') != 'document' or prefetched(request):
                raise MemoryError('access_denied', 'Access denied', 403)
            secret = await run_in_threadpool(settings.require_google_oidc)
            flow = await run_in_threadpool(store.consume_oidc_state, query.get('state', ''), request.cookies.get(cookie_name, ''), ip)
            # A state that is unknown, spent, expired or of another browser is refused and is NOT a failure of the IP: any page can send its visitors here with one, and ten would leave them
            # without a login. There is nothing to guess either: the state has 384 bits.
            if not flow:
                raise oidc.InvalidToken()
            try:
                if 'error' in query:  # the user went back, or Google refused: the state was good, so it is not a failure of the IP
                    raise MemoryError('access_denied', 'Access denied', 403)
                stage = 'token'
                if not query.get('code'):
                    raise oidc.InvalidToken()
                id_token = await oidc.exchange_code(query.get('code', ''), flow['code_verifier'], settings.public_url + CALLBACK, settings.oidc_google_client_id, secret)
                claims = await oidc.validate_id_token(id_token, settings.oidc_google_client_id, flow['nonce'], settings.oidc_allowed_domains)
                stage = 'account'
                # One transaction finds the identity or, for a new subject, accepts the invitation of the flow or uses a pending link (DC-03). What an invitation refuses is not a failure of
                # the IP: whoever gets here holds a link of 256 bits and an account that Google proved, and there is nothing to guess.
                token = await run_in_threadpool(auth.google_login, claims, ip, flow['invitation_id'])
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
            response.delete_cookie(cookie_name, path=cookie_path, httponly=True, secure=settings.cookie_secure, samesite='lax')
        if not code:
            set_session(response, token)
        return response


def add_invitation_routes(app, settings, store, identity):
    @app.get('/v1/invitations', operation_id='memory_invitations', response_model=m.Invitations, responses=INVITE_ERRORS)
    def invitations(actor=Depends(identity)):
        return {'items': store.list_invitations(actor)}

    @app.post('/v1/invitations', status_code=201, operation_id='memory_create_invitation', response_model=m.InvitationCreated, responses=INVITE_CREATE_ERRORS)
    def create_invitation(payload: m.InvitationInput, actor=Depends(identity)):
        made, token = store.create_invitation(actor, payload.email, payload.grants, settings.require_google_oidc)
        return {**made, 'url': settings.public_url + '/app/invite#' + token}  # the fragment reaches no server and no log

    @app.delete('/v1/invitations/{invitation_id}', operation_id='memory_revoke_invitation', response_model=m.InvitationRevoked, responses=INVITE_REVOKE_ERRORS)
    def revoke_invitation(invitation_id: str, actor=Depends(identity)):
        return store.revoke_invitation(actor, invitation_id)
