"""Synthetic Google endpoints. Patch egress.client with stub.client."""
import asyncio
from collections import Counter
import hmac
import json
from urllib.parse import parse_qsl

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


class GoogleStub:
    discovery_url = 'https://accounts.google.com/.well-known/openid-configuration'
    jwks_url = 'https://www.googleapis.com/oauth2/v3/certs'
    token_url = 'https://oauth2.googleapis.com/token'

    def __init__(self, clock):
        self.clock = clock
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public = jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
        self.jwks = {'keys': [dict(public, kid='first', use='sig', alg='RS256')]}
        self.discovery = dict(issuer='https://accounts.google.com', jwks_uri=self.jwks_url,
                              authorization_endpoint='https://accounts.google.com/o/oauth2/v2/auth',
                              token_endpoint=self.token_url)
        self.claims = dict(iss=self.discovery['issuer'], aud='test-client', sub='test-subject',
                           nonce='test-nonce', email='user@example.invalid', email_verified=True)
        self.omit = set()
        self.signing = {}
        self.calls = Counter()
        self.cache_control = 'public, max-age=3600'
        self.discovery_status = self.jwks_status = self.token_status = 200
        self.form = {}

    def token(self, *, alg='RS256', kid='first', foreign=False, **headers):
        now = int(self.clock())
        claims = {'iat': now, 'exp': now + 3600, **self.claims}
        for name in self.omit:
            claims.pop(name, None)
        key = self.key
        if foreign:
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        if alg == 'none':
            key = None
        if kid is not None:
            headers['kid'] = kid
        if alg.startswith('HS'):
            # By hand: PyJWT refuses to sign with a public key as the secret, which is what an attacker does.
            parts = [json.dumps(part).encode() for part in ({'alg': alg, 'typ': 'JWT', **headers}, claims)]
            signed = b'.'.join(jwt.utils.base64url_encode(part) for part in parts)
            signature = hmac.digest(self.public_der(), signed, 'sha' + alg[2:])
            return (signed + b'.' + jwt.utils.base64url_encode(signature)).decode()
        return jwt.encode(claims, key, algorithm=alg, headers=headers)

    def public_der(self):
        return self.key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)

    async def handle(self, request):
        url = str(request.url)
        self.calls[url] += 1
        await asyncio.sleep(0)  # allow overlapping callers to reach the cache
        if request.method == 'GET' and url == self.discovery_url:
            return httpx.Response(self.discovery_status, json=self.discovery)
        if request.method == 'GET' and url == self.jwks_url:
            return httpx.Response(self.jwks_status, json=self.jwks,
                                  headers={'Cache-Control': self.cache_control})
        if request.method == 'POST' and url == self.token_url:
            self.form = dict(parse_qsl(request.content.decode()))
            body = {'id_token': self.token(**self.signing)} if self.token_status == 200 else {'error': 'invalid_grant'}
            return httpx.Response(self.token_status, json=body)
        raise AssertionError('unexpected OIDC request')

    def client(self):
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handle), trust_env=False)
