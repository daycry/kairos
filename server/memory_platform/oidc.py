"""Google discovery and ID token validation. One shared cache per API process."""
import asyncio
import hmac
import re
import time

import jwt

from . import egress, observability
from .errors import DomainError


ISSUER = 'https://accounts.google.com'
AUTHORIZE = ISSUER + '/'  # where the browser is sent: only Google, whatever the discovery document says
DISCOVERY = ISSUER + '/.well-known/openid-configuration'
MIN_TTL = 300
DAY = 86400
EXCHANGE_ERRORS = ('invalid_client', 'invalid_request', 'redirect_uri_mismatch', 'unauthorized_client')  # the ones the log may name
LEEWAY = 60
MIN_KEY_BITS = 2048
TIMEOUT = 10  # seconds per request to Google: a callback makes three at most, below the 45 s of nginx
KEYS_MAX_AGE = DAY  # since the last good download: the longest life a good answer may have, so a failure never makes a key live longer than Google could have asked for
DISCOVERY_RETRY = 60  # seconds between two attempts after a failed discovery
FIRST_KEYS_RETRY = 60  # the same for the keys while there are none in memory (a start): nobody can enter until they come. With keys, MIN_TTL
DISCOVERY_MAX_AGE = 2 * DAY  # its life is a day; a day more while it cannot be renewed


class InvalidToken(DomainError):
    def __init__(self):
        super().__init__('access_denied', 'Access denied', 401)


class EmailUnverified(DomainError):
    def __init__(self):
        super().__init__('email_unverified', 'Email unverified', 401)


class GoogleUnavailable(DomainError):
    def __init__(self):
        super().__init__('google_unavailable', 'Google unavailable', 503)


def _ttl(header):
    match = re.search(r'(?:^|,)\s*max-age\s*=\s*"?(\d+)"?\s*(?:,|$)', header, re.I)
    if not match:
        return MIN_TTL
    seconds = match[1].lstrip('0') or '0'
    return DAY if len(seconds) > 5 else min(DAY, max(MIN_TTL, int(seconds)))


async def _fetch(url):
    async with asyncio.timeout(TIMEOUT), egress.client() as http:
        response = await http.get(url)
        response.raise_for_status()
        if len(response.content) > 65536:
            raise ValueError
        return response.json(), response.headers.get('cache-control', '')


async def exchange_code(code, verifier, redirect_uri, client_id, client_secret):
    """The ID token Google gives for the code of a callback, with the PKCE verifier of its flow. Google's access token is dropped here.
    `invalid_grant` is the fault of the code (InvalidToken); any other answer is not of the user: a wrong secret, a redirect URI that is not registered, an outage."""
    document = await discovery()
    status = error = token = None
    try:
        async with asyncio.timeout(TIMEOUT), egress.client() as http:
            response = await http.post(document['token_endpoint'], data={
                'grant_type': 'authorization_code', 'code': code, 'code_verifier': verifier, 'redirect_uri': redirect_uri,
                'client_id': client_id, 'client_secret': client_secret})
            status = response.status_code
            body = response.json()
            if status == 200:
                token = body['id_token']
            else:
                error = body.get('error')
    except Exception as exc:  # Only its type is told: the request carries the code and the secret.
        observability.log_failure('google_download_failed', exc, 'warning', stage='token')
    if isinstance(token, str):
        return token
    if status == 400 and error == 'invalid_grant':
        raise InvalidToken()
    if status is not None:
        observability.log_event('google_exchange_failed', 'warning', status=status, code=error if error in EXCHANGE_ERRORS else 'other')
    raise GoogleUnavailable()


def _usable(entry):
    """The RSA public key of an entry of the key set that may sign an ID token, or None: other type, use or algorithm, a private key, less than MIN_KEY_BITS, or malformed."""
    try:
        if (not isinstance(entry['kid'], str) or not entry['kid'] or entry['kty'] != 'RSA' or 'd' in entry
                or entry.get('use', 'sig') != 'sig' or entry.get('alg', 'RS256') != 'RS256' or entry.get('key_ops', ['verify']) != ['verify']):
            return None
        key = jwt.PyJWK.from_dict(entry, algorithm='RS256').key
        return key if key.key_size >= MIN_KEY_BITS else None
    except (KeyError, TypeError, ValueError, jwt.PyJWTError):
        return None


def _keys(document):
    """The signing keys by `kid`. An entry that is no use is skipped, not an error: Google may publish another kind of key, and refusing the whole set would leave nobody able to enter.
    Of two usable entries with one `kid` neither is kept: nothing says which one it names."""
    entries = document['keys']
    if not isinstance(entries, list) or not 1 <= len(entries) <= 20:
        raise ValueError
    keys = [(entry['kid'], key) for entry in entries if (key := _usable(entry))]
    named = [kid for kid, _ in keys]
    keys = {kid: key for kid, key in keys if named.count(kid) == 1}
    if not keys:
        raise ValueError
    return keys


class _Cache:
    """Discovery and signing keys of the process. A download is ONE task that every caller waits for: a caller that goes away (its client closed) does not cancel it, so the
    reload it asked for still serves the others. The state changes only between awaits of one event loop, so it needs no lock.
    A failed download keeps what there was: a known key is good for KEYS_MAX_AGE since the last good download, the discovery document for DISCOVERY_MAX_AGE."""

    def __init__(self, clock):
        self.clock = clock
        self.flights = {}
        self.document = {}
        self.keys, self.keys_known = {}, False  # `keys_known`: the last download went well, so what is not in `keys` does not exist
        self.discovery_until = self.discovery_retry_at = self.discovery_loaded = 0
        self.keys_until = self.retry_at = self.keys_loaded = 0

    async def _join(self, download, retry_at):
        """Wait for the download in flight, or start one when `retry_at` has come."""
        flight = self.flights.get(download.__name__)
        if flight is None or flight.done():
            if self.clock() < retry_at:
                return
            flight = self.flights[download.__name__] = asyncio.create_task(download())
        await asyncio.wait({flight})  # cancelling the caller leaves the task alone (`await flight` would cancel it)

    async def _load_discovery(self):
        self.discovery_retry_at = self.clock() + DISCOVERY_RETRY
        try:
            document, _ = await _fetch(DISCOVERY)
            if document['issuer'] != ISSUER or not document['authorization_endpoint'].startswith(AUTHORIZE) or not all(
                    document[name].startswith('https://') for name in ('token_endpoint', 'jwks_uri')):
                raise ValueError
        except Exception as exc:  # Only its type is told, and it is never chained into a public error.
            observability.log_failure('google_download_failed', exc, 'warning', stage='discovery')
            return
        self.document = document
        self.discovery_loaded = self.clock()
        self.discovery_until = self.discovery_loaded + DAY

    async def discovery(self):
        if self.clock() >= self.discovery_until:
            await self._join(self._load_discovery, self.discovery_retry_at)
        if not self.document or self.clock() >= self.discovery_loaded + DISCOVERY_MAX_AGE:
            raise GoogleUnavailable()
        return self.document.copy()

    async def _load_keys(self):
        # Reserve the window even on failure. Publish only a complete validated set.
        self.retry_at = self.clock() + MIN_TTL
        self.keys_known = False
        try:
            document = await self.discovery()
            document, header = await _fetch(document['jwks_uri'])
            keys, ttl = _keys(document), _ttl(header)
        except Exception as exc:
            observability.log_failure('google_download_failed', exc, 'warning', stage='keys')
            if not self.keys:
                self.retry_at = self.clock() + FIRST_KEYS_RETRY
            return
        self.keys, self.keys_known = keys, True
        self.keys_loaded = self.clock()
        self.keys_until = self.keys_loaded + ttl

    async def key(self, kid):
        if self.clock() >= self.keys_until or kid not in self.keys:
            await self._join(self._load_keys, self.retry_at)
        now = self.clock()
        if kid in self.keys and now < self.keys_loaded + KEYS_MAX_AGE:
            return self.keys[kid]
        if now < self.keys_until and self.keys_known:  # after a failed download an unknown key may be a new one of Google: it is not the fault of the token
            raise InvalidToken()
        raise GoogleUnavailable()


_cache = _Cache(time.time)


async def discovery():
    return await _cache.discovery()


def _decode(token, key, client_id, now):
    # PyJWT checks dates against the system time only: it checks the rest, and the dates are compared here with the injected clock.
    claims = jwt.decode(token, key, algorithms=['RS256'], audience=client_id, options={
        'require': ['aud', 'iat', 'exp', 'sub'], 'strict_aud': True,
        'verify_iat': False, 'verify_exp': False, 'verify_nbf': False,
    })
    if any(type(claims[name]) is not int for name in ('iat', 'exp', 'nbf') if name in claims):
        raise InvalidToken()
    if claims['exp'] <= now - LEEWAY or claims['iat'] > now + LEEWAY or claims.get('nbf', 0) > now + LEEWAY:
        raise InvalidToken()
    return claims


async def validate_id_token(token: str, client_id: str, nonce: str, allowed_domains=()) -> dict:
    """Verify Google's ID token against the configured client and saved nonce."""
    try:
        header = jwt.get_unverified_header(token)
        kid = header.get('kid')
        if header.get('alg') != 'RS256' or not isinstance(kid, str) or not kid:
            raise InvalidToken()
        key = await _cache.key(kid)
        claims = _decode(token, key, client_id, _cache.clock())
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError, RecursionError):
        claims = None
    if claims is None:
        raise InvalidToken()

    if not claims['sub'] or claims.get('iss') not in (ISSUER, 'accounts.google.com'):
        raise InvalidToken()
    if claims.get('azp', client_id) != client_id:
        raise InvalidToken()
    received = claims.get('nonce')
    if not isinstance(received, str) or not received.isascii() or not hmac.compare_digest(received, nonce):
        raise InvalidToken()
    if claims.get('email_verified') is not True:
        raise EmailUnverified()
    domain = claims.get('hd')
    if allowed_domains and (not isinstance(domain, str) or domain not in allowed_domains):
        raise InvalidToken()
    return claims
