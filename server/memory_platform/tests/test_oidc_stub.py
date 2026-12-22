import hmac
import unittest

import jwt
from cryptography.hazmat.primitives import serialization

from . import oidc_stub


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
