"""Google discovery and ID token validation. One shared cache per API process."""
import asyncio
import hmac
import re
import time

import jwt

from . import egress
from .errors import DomainError


ISSUER = 'https://accounts.google.com'
DISCOVERY = ISSUER + '/.well-known/openid-configuration'
MIN_TTL = 300
DAY = 86400
LEEWAY = 60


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
    async with egress.client() as http:
        response = await http.get(url)
        response.raise_for_status()
        if len(response.content) > 65536:
            raise ValueError
        return response.json(), response.headers.get('cache-control', '')


def _keys(document):
    entries = document['keys']
    if not isinstance(entries, list) or not 1 <= len(entries) <= 20:
        raise ValueError
    keys = {}
    for entry in entries:
        kid = entry['kid']
        if (not isinstance(kid, str) or not kid or kid in keys or entry['kty'] != 'RSA'
                or entry['use'] != 'sig' or entry.get('alg', 'RS256') != 'RS256'
                or 'd' in entry or entry.get('key_ops', ['verify']) != ['verify']):
            raise ValueError
        keys[kid] = jwt.PyJWK.from_dict(entry, algorithm='RS256').key
    return keys


class _Cache:
    def __init__(self, clock):
        self.clock = clock
        self.discovery_lock = asyncio.Lock()
        self.keys_lock = asyncio.Lock()
        self.document = {}
        self.discovery_until = self.keys_until = self.retry_at = 0
        self.keys = {}

    async def discovery(self):
        async with self.discovery_lock:
            if self.clock() < self.discovery_until:
                return self.document.copy()
            try:
                doc, _ = await _fetch(DISCOVERY)
                if doc['issuer'] != ISSUER or not doc['jwks_uri'].startswith('https://'):
                    raise ValueError
            except Exception:
                pass  # Never chain a provider exception into a public error.
            else:
                self.document = doc
                self.discovery_until = self.clock() + DAY
                return doc.copy()
            raise GoogleUnavailable()

    async def key(self, kid):
        async with self.keys_lock:
            now = self.clock()
            fresh = now < self.keys_until
            if fresh and kid in self.keys:
                return self.keys[kid]
            if now < self.retry_at:
                if fresh:
                    raise InvalidToken()
                raise GoogleUnavailable()

            # Reserve the window even on failure. Publish only a complete validated set.
            self.retry_at = now + MIN_TTL
            doc = await self.discovery()
            try:
                document, header = await _fetch(doc['jwks_uri'])
                keys = _keys(document)
                ttl = _ttl(header)
            except Exception:
                pass
            else:
                self.keys = keys
                self.keys_until = self.clock() + ttl
                if kid not in keys:
                    raise InvalidToken()
                return keys[kid]
            raise GoogleUnavailable()


_cache = _Cache(time.time)


async def discovery():
    return await _cache.discovery()


def _decode(token, key, client_id, now):
    # PyJWT's decode() reads system time. Use its date validators with our injected clock.
    verifier = jwt.PyJWT()
    claims = verifier.decode(token, key, algorithms=['RS256'], audience=client_id, options={
        'require': ['aud', 'iat', 'exp', 'sub'], 'strict_aud': True,
        'verify_iat': False, 'verify_exp': False, 'verify_nbf': False,
    })
    for name in ('iat', 'exp', 'nbf'):
        if name in claims and type(claims[name]) is not int:
            raise InvalidToken()
    verifier._validate_exp(claims, now, LEEWAY)
    verifier._validate_iat(claims, now, LEEWAY)
    if 'nbf' in claims:
        verifier._validate_nbf(claims, now, LEEWAY)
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
