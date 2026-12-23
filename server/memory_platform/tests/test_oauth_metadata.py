"""T-55 (CA-29, DC-06): the OAuth metadata. Every address in it comes from MEMORY_PUBLIC_URL, whatever the request says, and any other path of `/.well-known/` is a 404."""
from pathlib import Path
import unittest
from unittest.mock import Mock

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from memory_platform.app import create_app
from memory_platform.config import Settings

URL = 'https://kairos.example.com'
RESOURCE = '/.well-known/oauth-protected-resource'
SERVER = '/.well-known/oauth-authorization-server'
# Announced already and still without a route, with the task that adds it. The branch of H3 is not published until this is empty: a new version does not pass the test below.
PENDING = {'/oauth/authorize': 'T-62', '/oauth/token': 'T-63', '/oauth/register': 'T-59', '/oauth/revoke': 'T-64', '/oauth/device_authorization': 'T-68'}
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
                     SERVER + '/', SERVER + '/mcp', '/mcp' + RESOURCE):
            with self.subTest(path=path):
                self.assertEqual(TestClient(create_app(Settings('unused', public_url=URL, mount_mcp=False), Mock(), Mock(), Mock())).get(path, follow_redirects=False).status_code, 404)

    def test_without_a_public_url_there_is_no_metadata(self):
        client = TestClient(application(''))
        for path in (RESOURCE, RESOURCE + '/mcp', SERVER):
            with self.subTest(path=path):
                self.assertEqual(client.get(path).status_code, 404)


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


if __name__ == '__main__':
    unittest.main()
