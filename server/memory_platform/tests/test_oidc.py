import asyncio
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import rsa
import jwt

from memory_platform import egress, oidc
from memory_platform.tests.oidc_stub import GoogleStub


class GoogleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 1700000000
        self.stub = GoogleStub(lambda: self.now)
        self.enterContext(patch.object(egress, 'client', self.stub.client))
        self.enterContext(patch.object(oidc, '_cache', oidc._Cache(lambda: self.now)))

    async def verify(self, token=None, domains=()):
        return await oidc.validate_id_token(token if token is not None else self.stub.token(),
                                            'test-client', 'test-nonce', domains)

    async def test_valid(self):
        for issuer in ('accounts.google.com', 'https://accounts.google.com'):
            self.stub.claims.update(iss=issuer, azp='test-client', hd='example.invalid',
                                    iat=self.now + 60, exp=self.now - 59)
            token = self.stub.token(jku='https://other.invalid', x5u='https://other.invalid', jwk={})
            claims = await self.verify(token, ('example.invalid',))
            self.assertEqual(claims['sub'], 'test-subject')
        self.assertEqual(self.stub.calls, {self.stub.discovery_url: 1, self.stub.jwks_url: 1})

    async def test_header_before_network(self):
        for token in ('malformed', self.stub.token(alg='none'), self.stub.token(alg='HS256'),
                      self.stub.token(alg='RS512'), self.stub.token(kid=None), self.stub.token(kid='')):
            with self.assertRaises(oidc.InvalidToken):
                await self.verify(token)
            self.assertFalse(self.stub.calls)

    async def test_signature(self):
        with self.assertRaises(oidc.InvalidToken):
            await self.verify(self.stub.token(foreign=True))

    async def test_claim_mutants(self):
        for field, value in [('iss', 'other'), ('aud', 'other'), ('aud', ['test-client', 'other']),
                             ('azp', 'other'), ('azp', None), ('nonce', 'other'), ('nonce', 1),
                             ('iat', self.now + 61), ('exp', self.now - 60), ('iat', True),
                             ('exp', '9999999999'), ('sub', ''), ('nbf', self.now + 61)]:
            with self.subTest(field=field, value=value), patch.dict(self.stub.claims, {field: value}):
                with self.assertRaises(oidc.InvalidToken):
                    await self.verify()
        for field in ('iss', 'aud', 'nonce', 'exp', 'iat', 'sub'):
            self.stub.omit = {field}
            with self.subTest(missing=field), self.assertRaises(oidc.InvalidToken):
                await self.verify()

    async def test_email_and_domain(self):
        for value in (False, 'true', 1, None):
            with patch.dict(self.stub.claims, email_verified=value), self.assertRaises(oidc.EmailUnverified):
                await self.verify()
        for domain in (None, 'other.invalid', 'sub.example.invalid'):
            with patch.dict(self.stub.claims, hd=domain), self.assertRaises(oidc.InvalidToken):
                await self.verify(domains=('example.invalid',))
        await self.verify()

    async def test_unknown_burst_and_rotation(self):
        async def unknown(token):
            with self.assertRaises(oidc.InvalidToken):
                await self.verify(token)

        tokens = [self.stub.token(kid=str(i)) for i in range(100)]
        await asyncio.gather(*(unknown(token) for token in tokens))
        self.assertEqual(self.stub.calls[self.stub.jwks_url], 1)
        self.now += 299
        await unknown(tokens[0])
        self.assertEqual(self.stub.calls[self.stub.jwks_url], 1)
        self.now += 1
        self.stub.jwks['keys'][0]['kid'] = '0'
        await asyncio.gather(self.verify(tokens[0]), *(unknown(t) for t in tokens[1:]))
        self.assertEqual(self.stub.calls[self.stub.jwks_url], 2)

    async def test_failed_reload_retains_fresh_keys_and_throttles(self):
        await self.verify()
        self.now += 300
        self.stub.jwks_status = 503
        with self.assertRaises(oidc.GoogleUnavailable):
            await self.verify(self.stub.token(kid='new'))
        await self.verify()
        with self.assertRaises(oidc.GoogleUnavailable):
            await self.verify(self.stub.token(kid='other'))
        self.assertEqual(self.stub.calls[self.stub.jwks_url], 2)

    async def test_without_keys_a_failed_download_is_repeated_after_a_minute(self):
        self.stub.jwks_status = 503
        for start in range(2):  # every failure waits the same: one download per window, however many requests come
            results = await asyncio.gather(*(self.verify() for _ in range(20)), return_exceptions=True)
            self.assertEqual({type(result) for result in results}, {oidc.GoogleUnavailable})
            self.now += 59
            with self.assertRaises(oidc.GoogleUnavailable):
                await self.verify()
            self.assertEqual(self.stub.calls[self.stub.jwks_url], start + 1)
            self.now += 1
        self.stub.jwks_status = 200
        await self.verify()
        self.assertEqual(self.stub.calls[self.stub.jwks_url], 3)
        self.now += 299  # with keys the window is the one of always
        with self.assertRaises(oidc.InvalidToken):
            await self.verify(self.stub.token(kid='new'))
        self.assertEqual(self.stub.calls[self.stub.jwks_url], 3)

    async def test_a_known_key_outlives_its_expiry_while_google_fails(self):
        await self.verify()
        start = self.now
        self.now += 3600  # the end of max-age
        self.stub.jwks_status = 503
        for _ in range(3):
            await self.verify()
        with self.assertRaises(oidc.GoogleUnavailable):
            await self.verify(self.stub.token(kid='other'))
        self.assertEqual(self.stub.calls[self.stub.jwks_url], 2, 'one attempt per window')
        self.now += 300
        await self.verify()
        self.assertEqual(self.stub.calls[self.stub.jwks_url], 3)
        self.now = start + 86399
        await self.verify()
        self.now += 1  # a day after the last good download
        with self.assertRaises(oidc.GoogleUnavailable):
            await self.verify()

    async def test_a_key_withdrawn_by_google_stops_with_the_next_good_download(self):
        await self.verify()
        old = self.stub.token()
        self.now += 3600
        self.stub.jwks['keys'][0]['kid'] = 'second'
        with self.assertRaises(oidc.InvalidToken):
            await self.verify(old)

    async def test_a_cancelled_request_does_not_cancel_the_download_of_the_others(self):
        release, handle = asyncio.Event(), self.stub.handle

        async def slow(request):
            await release.wait()
            return await handle(request)

        with patch.object(self.stub, 'handle', slow):
            first = asyncio.create_task(self.verify())
            await asyncio.sleep(0.01)
            first.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await first
            second = asyncio.create_task(self.verify())  # joins the download in flight, inside the window
            await asyncio.sleep(0.01)
            release.set()
            await second
        await self.verify()
        self.assertEqual(self.stub.calls, {self.stub.discovery_url: 1, self.stub.jwks_url: 1})

    async def test_a_hung_download_ends(self):
        async def hang(request):
            await asyncio.Event().wait()

        with patch.object(oidc, 'TIMEOUT', 0.01), patch.object(self.stub, 'handle', hang):
            with self.assertRaises(oidc.GoogleUnavailable):
                await asyncio.wait_for(self.verify(), 5)

    async def test_discovery_failures_keep_the_document_for_a_day_and_are_throttled(self):
        await oidc.discovery()
        self.now += 86400
        self.stub.discovery_status = 503
        for _ in range(5):
            await oidc.discovery()
        self.assertEqual(self.stub.calls[self.stub.discovery_url], 2)
        self.now += 60
        await oidc.discovery()
        self.assertEqual(self.stub.calls[self.stub.discovery_url], 3)
        self.now += 86400 - 60
        with self.assertRaises(oidc.GoogleUnavailable):
            await oidc.discovery()

    async def test_discovery_needs_every_endpoint_over_https(self):
        for name in ('authorization_endpoint', 'token_endpoint', 'jwks_uri'):
            foreign = ('https://evil.invalid/x', 'https://accounts.google.com.evil.invalid/x', 'https://accounts.google.com@evil.invalid/x', 'https://accounts.google.com:8443/x')
            for value in ('http://accounts.google.com/x', None, *(foreign if name == 'authorization_endpoint' else ())):
                self.now += 60
                with self.subTest(name=name, value=value), patch.dict(self.stub.discovery, {name: value}):
                    with self.assertRaises(oidc.GoogleUnavailable):
                        await oidc.discovery()

    async def test_cache_lifetimes(self):
        self.stub.cache_control = 'max-age=1'
        for delta, count, header in [(0, 1, '1'), (299, 1, '1'), (1, 2, '620'),
                                     (619, 2, '620'), (1, 3, '999999'), (86399, 3, '999999'),
                                     (1, 4, '999999')]:
            self.now += delta
            self.stub.cache_control = 'public, MAX-AGE=' + header
            await self.verify()
            self.assertEqual(self.stub.calls[self.stub.jwks_url], count)
        self.assertEqual(self.stub.calls[self.stub.discovery_url], 2)

    async def test_discovery_issuer(self):
        self.stub.discovery['issuer'] = 'accounts.google.com'
        with self.assertRaises(oidc.GoogleUnavailable):
            await self.verify()
        self.assertFalse(self.stub.calls[self.stub.jwks_url])

    async def test_invalid_key_sets(self):
        key = self.stub.jwks['keys'][0]
        for keys in ([], [key, key], [dict(key, kid=str(i)) for i in range(21)],
                     [dict(key, use='enc')], [dict(key, kty='EC')], [dict(key, alg='RS512')],
                     [dict(key, n='')], [dict(key, padding='x' * 65536)]):
            self.now += 300
            self.stub.jwks['keys'] = keys
            with self.subTest(count=len(keys)), self.assertRaises(oidc.GoogleUnavailable):
                await self.verify()

    async def test_a_key_that_is_no_use_is_skipped_and_the_good_one_still_signs(self):
        def jwk(size, **changes):
            key = rsa.generate_private_key(public_exponent=65537, key_size=size)
            return {**jwt.algorithms.RSAAlgorithm.to_jwk(key if changes else key.public_key(), as_dict=True), 'kid': 'other', 'use': 'sig', 'alg': 'RS256', **changes}
        good, other = self.stub.jwks['keys'][0], jwk(2048)
        useless = {'elliptic curve': {'kty': 'EC', 'kid': 'other', 'use': 'sig', 'crv': 'P-256', 'x': 'x', 'y': 'y'}, 'to encrypt': dict(other, use='enc'), 'another algorithm': dict(other, alg='RS512'),
                   'private': jwk(2048, key_ops=['verify']), 'small': jwk(1024), 'no type': {'kid': 'other'}, 'no kid': {k: v for k, v in other.items() if k != 'kid'}, 'to sign': dict(other, key_ops=['sign']),
                   'empty modulus': dict(other, n=''), 'text': 'other', 'nothing': None}
        for label, entry in useless.items():
            with self.subTest(label):
                self.now += 86400  # what is known from the case before is gone
                self.stub.jwks['keys'] = [entry]
                with self.assertRaises(oidc.GoogleUnavailable):
                    await self.verify()
                self.now += 300
                self.stub.jwks['keys'] = [entry, good]
                await self.verify()
                self.assertEqual(list(oidc._cache.keys), ['first'])
        self.now += 86400
        self.stub.jwks['keys'] = [dict(other, kid='first'), good, other]
        with self.assertRaises(oidc.InvalidToken):  # two keys of one name: neither is known
            await self.verify()

    async def test_a_key_that_does_not_say_its_use_or_its_algorithm_is_good(self):
        good = self.stub.jwks['keys'][0]
        self.stub.jwks['keys'] = [{k: v for k, v in good.items() if k not in ('use', 'alg')}]
        await self.verify()

    async def test_safe_errors(self):
        token = self.stub.token()
        with patch.object(egress, 'client', side_effect=ValueError(token + ' secret user@example.invalid')), self.assertLogs('kairos', 'WARNING') as logs:
            with self.assertRaises(oidc.GoogleUnavailable) as caught:
                await self.verify(token)
        said = [record.__dict__['kairos_fields'] for record in logs.records]
        self.assertEqual([(fields['stage'], fields['exc_type']) for fields in said], [('discovery', 'ValueError'), ('keys', 'GoogleUnavailable')])
        self.assertNotIn('secret', str([record.__dict__ for record in logs.records]))
        self.assertEqual(str(caught.exception), 'Google unavailable')
        self.assertIsNone(caught.exception.__context__)

    async def test_discovery_lifetime(self):
        doc = await oidc.discovery()
        doc['issuer'] = 'changed'
        self.now += 86399
        self.assertEqual((await oidc.discovery())['issuer'], self.stub.discovery['issuer'])
        self.assertEqual(self.stub.calls[self.stub.discovery_url], 1)
        self.now += 1
        await oidc.discovery()
        self.assertEqual(self.stub.calls[self.stub.discovery_url], 2)

    async def test_invalid_domain_type(self):
        self.stub.claims['hd'] = ['example.invalid']
        with self.assertRaises(oidc.InvalidToken):
            await self.verify(domains={'example.invalid'})

    async def test_invalid_token_does_not_chain_decoder_errors(self):
        with self.assertRaises(oidc.InvalidToken) as caught:
            await self.verify('not-a-token')
        self.assertIsNone(caught.exception.__context__)

    async def test_jwk_operations_are_for_verification(self):
        self.stub.jwks['keys'][0]['key_ops'] = ['sign', 'verify']
        with self.assertRaises(oidc.GoogleUnavailable):
            await self.verify()
