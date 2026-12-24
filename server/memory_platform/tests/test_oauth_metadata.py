"""T-55 (CA-29, DC-06): the OAuth metadata. Every address in it comes from MEMORY_PUBLIC_URL, whatever the request says, and any other path of `/.well-known/` is a 404."""
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from memory_platform.app import create_app
from memory_platform.config import Settings, public_url_from_env
from memory_platform.errors import Unauthorized
from memory_platform.oauth_routes import canonical_resource
from memory_platform.tests.chain_harness import MCP_ROOT, chain_app

URL = 'https://kairos.example.com'
RESOURCE = '/.well-known/oauth-protected-resource'
SERVER = '/.well-known/oauth-authorization-server'
# Announced already and still without a route, with the task that adds it. The branch of H3 is not published until this is empty: a new version does not pass the test below.
PENDING = {}
VERSION_BEFORE_H3 = '0.6.0'


def application(public_url=URL):
    return create_app(Settings('unused', public_url=public_url), Mock(), Mock(), Mock())


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(application(), base_url='http://127.0.0.1:8790')

    def test_the_two_resources_name_this_server(self):
        for path, resource in ((RESOURCE, URL), (RESOURCE + '/mcp', URL + '/mcp')):
            with self.subTest(path=path):
                answer = self.client.get(path)
                self.assertEqual(answer.status_code, 200, answer.text)
                self.assertEqual(answer.headers['content-type'], 'application/json')
                self.assertEqual(answer.json(), {'resource': resource, 'authorization_servers': [URL], 'scopes_supported': ['read', 'write'], 'bearer_methods_supported': ['header']})

    def test_the_authorization_server(self):
        answer = self.client.get(SERVER)
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(answer.json(), {
            'issuer': URL,
            'authorization_endpoint': URL + '/oauth/authorize',
            'token_endpoint': URL + '/oauth/token',
            'registration_endpoint': URL + '/oauth/register',
            'revocation_endpoint': URL + '/oauth/revoke',
            'device_authorization_endpoint': URL + '/oauth/device_authorization',
            'response_types_supported': ['code'],
            'grant_types_supported': ['authorization_code', 'urn:ietf:params:oauth:grant-type:device_code'],
            'code_challenge_methods_supported': ['S256'],
            'token_endpoint_auth_methods_supported': ['none'],
            'scopes_supported': ['read', 'write'],
            'authorization_response_iss_parameter_supported': True,
            'client_id_metadata_document_supported': False,
        })

    def test_nothing_of_the_request_changes_an_address(self):
        sent = {'Host': 'evil.example', 'X-Forwarded-Host': 'evil.example', 'X-Forwarded-Proto': 'http', 'X-Forwarded-Port': '81', 'Forwarded': 'host=evil.example;proto=http'}
        for path in (RESOURCE, RESOURCE + '/mcp', SERVER):
            with self.subTest(path=path):
                answer = self.client.get(path + '?resource=https://evil.example', headers=sent)
                self.assertEqual(answer.status_code, 200)
                self.assertNotIn('evil', answer.text)
                self.assertEqual(answer.json(), self.client.get(path).json())

    def test_any_other_path_is_a_404(self):
        for path in ('/.well-known', '/.well-known/', '/.well-known/openid-configuration', '/.well-known/jwks.json', RESOURCE + '/', RESOURCE + '/v1', RESOURCE + '/mcp/', RESOURCE + '/mcp/x',
                     SERVER + '/', SERVER + '/mcp', '/mcp' + RESOURCE, '/.well-known/a%00b', RESOURCE + '%00'):
            with self.subTest(path=path):
                self.assertEqual(TestClient(create_app(Settings('unused', public_url=URL, mount_mcp=False), Mock(), Mock(), Mock())).get(path, follow_redirects=False).status_code, 404)

    def test_without_a_public_url_there_is_no_metadata(self):
        client = TestClient(application(''))
        for path in (RESOURCE, RESOURCE + '/mcp', SERVER):
            with self.subTest(path=path):
                self.assertEqual(client.get(path).status_code, 404)


class NoRedirectTests(unittest.TestCase):
    """The redirect of Starlette for a final slash is an address made from `Host`, which whoever asks writes, and with `http` behind a proxy."""

    def test_a_final_slash_more_or_less_is_not_a_redirect(self):
        client = TestClient(application(), base_url='http://127.0.0.1:8790')
        for path in ('/oauth/google/callback/', RESOURCE + '/', SERVER + '/', '/v1/projects/', '/health/live/'):
            with self.subTest(path=path):
                answer = client.get(path, headers={'Host': 'evil.example'}, follow_redirects=False)
                self.assertEqual((answer.status_code, answer.headers.get('location')), (404, None))

    def test_the_internal_mcp_answers_without_the_slash_too(self):
        auth = Mock()
        auth.authenticate_bearer.side_effect = auth.authenticate_session.side_effect = Unauthorized()
        with TestClient(create_app(Settings('unused', public_url=URL), Mock(), auth, Mock()), base_url='http://127.0.0.1:8790') as client:
            for method in ('GET', 'POST', 'DELETE'):
                with self.subTest(method=method):
                    plain, slash = (client.request(method, path, headers={'Authorization': 'Bearer x'}, follow_redirects=False) for path in ('/mcp', '/mcp/'))
                    self.assertEqual((plain.status_code, plain.headers.get('location'), plain.headers.get('deprecation')), (401, None, 'true'))
                    self.assertEqual({**plain.json(), 'request_id': ''}, {**slash.json(), 'request_id': ''})


class AnnouncedRoutesTests(unittest.TestCase):
    """A client goes to what the metadata names: nothing may be announced and not exist."""

    def missing(self):
        app = application()
        announced = {value.removeprefix(URL) for key, value in TestClient(app).get(SERVER).json().items() if key.endswith('_endpoint')}
        return announced - {route.path for route in app.routes if isinstance(route, APIRoute)}

    def test_what_is_announced_without_a_route_is_only_what_h3_still_has_to_add(self):
        self.assertEqual(self.missing(), set(PENDING), 'a new endpoint needs its route; a route that already exists leaves PENDING')

    def test_no_version_is_published_with_an_endpoint_that_does_not_exist(self):
        version = (Path(__file__).parents[3] / 'server/VERSION').read_text(encoding='utf-8').strip()
        if version != VERSION_BEFORE_H3:
            self.assertEqual(self.missing(), set(), 'the version %s announces routes that it does not have' % version)


class ChallengeTests(unittest.TestCase):
    """T-56 (CA-28, DC-07): every 401 of `/v1` says where the metadata are and, if a token came, that it is not valid. The body is the one of always."""
    PLAIN = 'Bearer resource_metadata="%s%s"' % (URL, RESOURCE)
    REFUSED = PLAIN + ', error="invalid_token"'

    def client(self, public_url=URL):
        auth = Mock()
        auth.authenticate_bearer.side_effect = auth.authenticate_session.side_effect = Unauthorized()
        return TestClient(create_app(Settings('unused', public_url=public_url), Mock(), auth, Mock()), base_url='http://127.0.0.1:8790')

    def test_every_401_of_v1_carries_the_header(self):
        client = self.client()
        seen = 0
        for route in client.app.routes:
            if not getattr(route, 'path', '').startswith('/v1/'):
                continue
            for method in route.methods - {'HEAD', 'OPTIONS'}:
                url = route.path.replace('{', '').replace('}', '').replace(':path', '')
                bare = client.request(method, url)
                if bare.status_code != 401:
                    self.assertIn(route.operation_id, ('memory_login', 'memory_google_start'), 'only these two take no credential')
                    continue
                seen += 1
                with self.subTest(method=method, route=route.path):
                    self.assertEqual(bare.headers.get('www-authenticate'), self.PLAIN)
                    refused = client.request(method, url, headers={'Authorization': 'bearer mpo_unknown'})
                    self.assertEqual((refused.status_code, refused.headers.get('www-authenticate')), (401, self.REFUSED))
                    for answer in (bare, refused):
                        self.assertEqual(answer.json(), {'error': {'code': 'unauthorized', 'message': 'Authentication required'}, 'request_id': answer.headers['x-request-id']})
        self.assertGreaterEqual(seen, 60)

    def test_only_a_bearer_token_is_an_invalid_token(self):
        client = self.client()
        for sent in ({'Authorization': 'Basic dXNlcjpwYXNz'}, {'Authorization': 'Bearer'}, {'Authorization': 'Bearer  '}, {'Cookie': 'memory_session=closed'}):
            with self.subTest(sent=sent):
                self.assertEqual(client.get('/v1/auth/me', headers=sent).headers.get('www-authenticate'), self.PLAIN)

    def test_nothing_of_the_request_is_in_the_header(self):
        answer = self.client().get('/v1/auth/me', headers={'Host': 'evil.example', 'X-Forwarded-Host': 'evil.example', 'Authorization': 'Bearer evil-token'})
        self.assertEqual(answer.headers.get('www-authenticate'), self.REFUSED)

    def test_without_a_public_url_it_names_no_metadata(self):
        client = self.client('')
        self.assertEqual(client.get('/v1/auth/me').headers.get('www-authenticate'), 'Bearer')
        self.assertEqual(client.get('/v1/auth/me', headers={'Authorization': 'Bearer x'}).headers.get('www-authenticate'), 'Bearer error="invalid_token"')

    def test_the_internal_mcp_announces_no_oauth(self):
        with self.client() as client:
            answer = client.post('/mcp/', headers={'Authorization': 'Bearer x'}, json={})
        self.assertEqual(answer.status_code, 401)
        self.assertNotIn('www-authenticate', answer.headers)

    def test_the_openapi_declares_it_in_every_401(self):
        schema = application().openapi()
        declared = [answers['401'] for item in schema['paths'].values() for method in item.values() if '401' in (answers := method['responses'])]
        self.assertGreaterEqual(len(declared), 20)
        for answer in declared:
            self.assertEqual(answer['headers']['WWW-Authenticate']['schema'], {'type': 'string'})


class KairosMcpTests(unittest.TestCase):
    """kairos-mcp shares no code with the server: what both build from the same address has to be the same."""

    def test_the_401_of_kairos_mcp_names_metadata_that_the_server_serves(self):
        server = application()
        with TestClient(chain_app(server, public_url=URL), base_url='http://127.0.0.1:8790') as client:
            sent = client.post('/mcp/', json={}).headers.get('www-authenticate', '')
        self.assertEqual(sent, 'Bearer resource_metadata="%s%s/mcp"' % (URL, RESOURCE))
        self.assertEqual(TestClient(server).get(sent.split('"')[1].removeprefix(URL)).json()['resource'], URL + '/mcp')

    def test_both_read_the_public_url_in_the_same_way(self):
        self.assertTrue(MCP_ROOT.is_dir())
        from kairos_mcp.config import parse_public_url
        for value in ('', '  ', URL, URL + '/', ' HTTPS://Kairos.Example.com:443/ ', URL + ':8443', URL + ':80', 'http://127.0.0.1:5173', 'http://localhost:5173/', 'http://localhost:443', 'http://localhost:80/',
                      'http://127.0.0.1:80', 'https://127.example.com'):
            with self.subTest(value=value), patch.dict(os.environ, {'MEMORY_PUBLIC_URL': value}):
                public_url = public_url_from_env()
                self.assertEqual(parse_public_url(value), public_url)
                if public_url:  # with the port of the scheme in it, no resource would be the one of this server
                    self.assertEqual(canonical_resource(public_url, public_url), public_url)


if __name__ == '__main__':
    unittest.main()
