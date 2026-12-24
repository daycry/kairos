"""T-64 (CA-37 to CA-39; R2 and R14 of DC-06): `POST /oauth/revoke` (RFC 7009) answers 200 whatever it finds, and what is left of the authorization once it ends."""
from unittest.mock import patch

from fastapi.testclient import TestClient

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform import egress, limits
from memory_platform.auth import token_hash
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.test_oauth_token import TokenFixture


class RevokeTests(TokenFixture):
    def revoke(self, token, client_id='kairos-mem', **more):
        return self.post('/oauth/revoke', {'token': token, 'client_id': client_id, **more})

    def test_the_next_request_with_the_token_is_401(self):
        token = self.token()
        self.assertTrue(self.works(token))
        answer = self.revoke(token, token_type_hint='access_token')
        self.assertEqual((answer.status_code, answer.json(), answer.headers['cache-control']), (200, {}, 'no-store'))
        found = TestClient(self.app).get('/v1/projects', headers={'Authorization': 'Bearer ' + token})
        self.assertEqual(found.status_code, 401)
        self.assertIn('error="invalid_token"', found.headers['www-authenticate'])
        key = self.count('SELECT id FROM memory.api_keys WHERE token_hash=%s', token_hash(token))
        self.assertEqual(self.revoke(token).status_code, 200)
        self.assertEqual(self.events('oauth.revoked', key), 1)

    def test_a_member_and_a_disabled_user_can_too(self):
        tokens = [self.token(who='ana', level='read'), self.token()]
        self.observer.execute('UPDATE memory.actors SET disabled=true WHERE id=%s', (self.leo,))
        for token in tokens:
            self.assertEqual(self.revoke(token).status_code, 200)
        self.assertEqual(self.count("SELECT count(*) FROM memory.api_keys WHERE kind='oauth' AND revoked_at IS NULL"), 0)

    def test_what_is_not_a_token_of_that_client_stays(self):
        token = self.token()
        root = sign_in(self.auth, 'root-user', '198.51.100.7')['actor']
        legacy = self.store.create_key(root, {'name': 'k', 'project_ids': ['p1'], 'scopes': ['read']})['token']
        with self.store.transaction() as c:
            ci = self.store.issue_token(c, root, 'ci', 'CI', ['p1'], ['read'], 90)['token']
        for sent, client_id in ((token, 'dcr_' + 'x' * 32), (token, ...), (token, ''), (legacy, 'kairos-mem'), (ci, 'kairos-mem'), ('mpo_' + 'x' * 43, 'kairos-mem'), (..., 'kairos-mem'), ('', 'kairos-mem'), ('\x00', 'kairos-mem'), ('\u00f1', 'kairos-mem'),
                                ([token, token], 'kairos-mem'), (token, 'x\x00')):
            with self.subTest(sent=str(sent)[:8], client_id=str(client_id)):
                answer = self.revoke(sent, client_id)
                self.assertEqual((answer.status_code, answer.json()), (200, {}))
        self.assertEqual(TestClient(self.app).post('/oauth/revoke', json={'token': token, 'client_id': 'kairos-mem'}).status_code, 200)
        for kept in (token, legacy, ci):
            self.assertTrue(self.works(kept))

    def test_sixty_a_minute_for_each_ip(self):
        self.assertEqual(limits.IP_WINDOWS['revoke'], (60, 60))
        web = TestClient(self.app)
        for _ in range(60):
            self.assertEqual(web.post('/oauth/revoke').status_code, 200)
        self.refused(web.post('/oauth/revoke'), 'rate_limited', 429)

    def test_a_failure_is_not_a_200(self):
        with patch.object(self.store, 'revoke_oauth_token', side_effect=RuntimeError('canary')):
            self.refused(self.revoke('mpo_' + 'x' * 43), 'service_unavailable', 503)

    def test_no_document_is_downloaded(self):
        self.app = self.server(oauth_cimd_hosts=('app.example.com',))
        with patch.object(egress, 'client', side_effect=AssertionError('a download')):
            self.assertEqual(self.revoke('mpo_' + 'x' * 43, 'https://app.example.com/client.json').status_code, 200)
