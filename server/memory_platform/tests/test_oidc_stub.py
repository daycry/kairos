import base64
import hashlib
import hmac
import unittest
from urllib.parse import urlencode

import jwt
from cryptography.hazmat.primitives import serialization

from . import google_server, oidc_stub


class StubTests(unittest.IsolatedAsyncioTestCase):
    async def test_provider(self):
        now = 1234567890
        stub = oidc_stub.GoogleStub(lambda: now)
        stub.discovery['extra'] = True
        stub.claims.update(nonce='different', email_verified=False)
        async with stub.client() as http:
            doc = (await http.get(stub.discovery_url)).json()
            self.assertTrue(doc['extra'])
            keys = (await http.get(doc['jwks_uri'])).json()
            response = await http.post(doc['token_endpoint'], data={'code': 'example'})
            token = response.json()['id_token']
            self.assertEqual(stub.form, {'code': 'example'})
            key = jwt.PyJWK.from_dict(keys['keys'][0]).key
            claims = jwt.decode(token, key, algorithms=['RS256'], audience='test-client',
                                options={'verify_exp': False})
            self.assertEqual(claims['iat'], now)
            self.assertEqual(claims['nonce'], 'different')
            self.assertIs(claims['email_verified'], False)
            stub.token_status = 400
            self.assertEqual((await http.post(doc['token_endpoint'])).status_code, 400)
            with self.assertRaises(AssertionError):
                await http.get('https://unexpected.invalid')

    def test_signing_controls(self):
        stub = oidc_stub.GoogleStub(lambda: 1234567890)
        key = jwt.PyJWK.from_dict(stub.jwks['keys'][0]).key
        with self.assertRaises(jwt.InvalidSignatureError):
            jwt.decode(stub.token(foreign=True), key, algorithms=['RS256'])
        self.assertEqual(jwt.get_unverified_header(stub.token(alg='none'))['alg'], 'none')
        der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        token = stub.token(alg='HS256')
        signed, _, signature = token.rpartition('.')
        self.assertEqual(hmac.digest(der, signed.encode(), 'sha256'), jwt.utils.base64url_decode(signature))
        self.assertEqual(jwt.get_unverified_header(token), {'alg': 'HS256', 'typ': 'JWT', 'kid': 'first'})
        self.assertEqual(jwt.decode(token, options={'verify_signature': False})['sub'], 'test-subject')
        self.assertEqual(jwt.get_unverified_header(stub.token(kid='other'))['kid'], 'other')


class GoogleServerTests(unittest.TestCase):
    def test_the_exchange_of_the_rehearsal_refuses_what_google_refuses(self):
        """T-51: without this, the rehearsal would pass with a server that sends another secret, another address or no PKCE."""
        verifier, callback = 'v' * 64, 'https://kairos.example.com/oauth/google/callback'
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        url = 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode(dict(client_id='client', redirect_uri=callback, nonce='n', code_challenge=challenge))
        google = google_server.GoogleServer(lambda: 1234567890, 'client', 'synthetic')
        good = dict(client_id='client', client_secret='synthetic', grant_type='authorization_code', redirect_uri=callback, code_verifier=verifier, code=google_server.make_code(url, dict(sub='s', email='a@example.com')))
        other = google_server.make_code(url.replace('client_id=client', 'client_id=other'), dict(sub='s'))
        for wrong, status in ((dict(client_secret='x'), 401), (dict(client_id='x'), 401), (dict(redirect_uri=callback + '/'), 400), (dict(code='x'), 400), (dict(code=other), 400), (dict(grant_type='password'), 400)):
            self.assertEqual(google.exchange({**good, **wrong})[0], status, wrong)
        fresh = lambda sub: google_server.make_code(url, dict(sub=sub))
        self.assertEqual(google.exchange({**good, 'code': fresh('a'), 'code_verifier': 'w' * 64})[0], 400)
        code = fresh('b')
        status, body = google.exchange({**good, 'code': code})
        claims = jwt.decode(body['id_token'], options={'verify_signature': False})
        self.assertEqual((status, claims['sub'], claims['nonce'], claims['aud']), (200, 'b', 'n', 'client'))
        self.assertEqual(google.exchange({**good, 'code': code})[0], 400, 'a code works once')
