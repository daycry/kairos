"""An OAuth client of Kairos for the tests (T-66), and the server it talks to: real HTTP on the loopback, with the API and kairos-mcp behind one address, as nginx serves them.

`OAuthTestClient` knows nothing of the server but the address of its MCP: it finds the rest as Claude Code, Codex or OpenCode do. `Person` is who has the browser: the routes of the consent page,
with a session. In the device flow the application shows a code (`device_code`), the person writes it (`request_of`) and the application asks until there is an answer (`poll`)."""
import base64
from contextlib import AsyncExitStack, asynccontextmanager
import hashlib
import secrets
import socket
import threading
import time
from urllib.parse import parse_qsl, urlencode, urlsplit

import httpx
import uvicorn

from memory_platform.app import SERVER_OPTIONS, create_app
from memory_platform.tests.chain_harness import MCP_ROOT  # importing it puts `mcp/` on the path

ACCEPT = 'application/json, text/event-stream'
DEVICE = 'urn:ietf:params:oauth:grant-type:device_code'
BACK = 'http://127.0.0.1:53682/callback'  # nobody listens: the tests read the address the browser would open


def answer_of(address, back=BACK):
    """What the browser takes back to the application."""
    if not address.startswith(back + '?'):
        raise AssertionError('the answer goes to another address')
    return dict(parse_qsl(urlsplit(address).query, strict_parsing=True))


class LiveServer:
    """`settings(url)` gives the settings once the address is known. `around` are functions that give async context managers, which live in the loop of the server (the host of a client document).
    `served` are the addresses asked for, with their query, and the ones the server redirected to."""

    def __init__(self, store, settings, around=()):
        if not MCP_ROOT.is_dir():
            raise RuntimeError('kairos-mcp is not next to the server')
        from kairos_mcp.app import create_app as create_mcp
        self.socket = socket.create_server(('127.0.0.1', 0))
        self.url = 'http://127.0.0.1:%d' % self.socket.getsockname()[1]
        self.api = create_app(settings(self.url), store=store)
        self.mcp = create_mcp(api_url=self.url, public_url=self.url)
        self.around, self.served = around, []
        self.server = uvicorn.Server(uvicorn.Config(self, **{**SERVER_OPTIONS, 'loop': 'asyncio'}))
        self.thread = threading.Thread(target=self.server.run, args=([self.socket],), daemon=True)

    @asynccontextmanager
    async def running(self):
        async with AsyncExitStack() as stack:
            for context in (self.api.router.lifespan_context(self.api), self.mcp.router.lifespan_context(self.mcp), *(given() for given in self.around)):
                await stack.enter_async_context(context)
            yield

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'lifespan':
            await receive()
            async with self.running():
                await send({'type': 'lifespan.startup.complete'})
                await receive()
            await send({'type': 'lifespan.shutdown.complete'})
            return
        self.served.append(scope['path'] + '?' + scope['query_string'].decode('latin-1'))

        async def watched(message):
            self.served.extend(value.decode('latin-1') for name, value in message.get('headers', ()) if name.lower() == b'location')
            await send(message)
        await (self.mcp if scope['path'] in ('/mcp', '/mcp/') else self.api)(scope, receive, watched)

    def __enter__(self):
        self.thread.start()
        deadline = time.monotonic() + 30
        while not self.server.started:
            if not self.thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError('the server of the test did not start')
            time.sleep(.01)
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(30)
        self.socket.close()
        if self.thread.is_alive():
            raise RuntimeError('the server of the test did not stop')


class Person:
    """A user with a session of the portal."""

    def __init__(self, url, session_token):
        self.url = url
        self.http = httpx.Client(base_url=url, cookies={'memory_session': session_token}, trust_env=False, timeout=60)
        self.http.headers.update({'Origin': url, 'X-CSRF-Token': self.http.get('/v1/auth/me').json()['csrf_token']})

    def open(self, address):
        """Go to the address of the authorization: the identifier of the request, from the address of the consent page."""
        answer = self.http.get(address)
        page, _, request_id = answer.headers.get('location', '').partition('?request=')
        if (answer.status_code, page) != (302, self.url + '/app/connect'):
            raise AssertionError('no consent page: %d %s' % (answer.status_code, page))
        return request_id

    def write(self, user_code):
        return self.http.post('/v1/oauth/device/verify', json={'user_code': user_code})

    def request_of(self, user_code):
        """The identifier of the request that waits with this code, once the person has written it."""
        answer = self.write(user_code)
        if answer.status_code != 200:
            raise AssertionError(answer.text)
        return answer.json()['request_id']

    def asked(self, request_id):
        return self.http.get('/v1/oauth/requests/' + request_id).json()

    def decide(self, request_id, **decision):
        return self.http.post('/v1/oauth/requests/%s/decision' % request_id, json=decision)

    def approve(self, address, projects, level='read', days=90):
        answer = self.decide(self.open(address), approve=True, project_ids=list(projects), level=level, ttl_days=days)
        if answer.status_code != 200:
            raise AssertionError(answer.text)
        return answer.json()['redirect_to']


class OAuthTestClient:
    def __init__(self, url, client_id=None, back=BACK, endpoint='/mcp'):
        self.url, self.client_id, self.back, self.endpoint = url, client_id, back, endpoint
        self.http = httpx.Client(trust_env=False, timeout=60)  # it follows no redirect: a client with a credential must not need one
        self.verifier = self.state = None

    def discover(self):
        """From the 401 of the MCP to the metadata of the server (RFC 9728 and RFC 8414)."""
        refused = self.http.post(self.url + self.endpoint, json={}, headers={'Accept': ACCEPT})
        if refused.status_code != 401:
            raise AssertionError('the MCP asked for no credential: %d' % refused.status_code)
        self.protected = self.http.get(refused.headers['www-authenticate'].split('resource_metadata="')[1].split('"')[0]).json()
        issuer = self.protected['authorization_servers'][0]
        self.metadata = self.http.get(issuer + '/.well-known/oauth-authorization-server').json()
        if self.metadata['issuer'] != issuer:
            raise AssertionError('another issuer')
        return self

    def register(self, name='Agent', **changed):
        """DCR, with what the three measured clients send (T-54)."""
        answer = self.http.post(self.metadata['registration_endpoint'], json={
            'client_name': name, 'redirect_uris': [self.back], 'grant_types': ['authorization_code', 'refresh_token'], 'response_types': ['code'], 'token_endpoint_auth_method': 'none', 'scope': 'read write', **changed})
        if answer.status_code != 201:
            raise AssertionError(answer.text)
        self.client_id = answer.json()['client_id']
        return self

    def authorization(self, resource=None, scope='read write'):
        """The address to open in the browser, with a new verifier and state."""
        self.verifier, self.state = secrets.token_urlsafe(48), secrets.token_urlsafe(16)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).rstrip(b'=').decode()
        return self.metadata['authorization_endpoint'] + '?' + urlencode({
            'response_type': 'code', 'client_id': self.client_id, 'redirect_uri': self.back, 'code_challenge': challenge, 'code_challenge_method': 'S256', 'state': self.state, 'scope': scope,
            'resource': resource or self.protected['resource']})

    def code(self, address):
        """The code of an answer that is ours: its `state`, and who gives it (RFC 9207)."""
        found = answer_of(address, self.back)
        if (found['state'], found['iss']) != (self.state, self.metadata['issuer']):
            raise AssertionError('the answer is not the one of this request')
        return found['code']

    def device_code(self, **changed):
        """RFC 8628 section 3.1, as `kairos-mem` asks for it."""
        return self.http.post(self.metadata['device_authorization_endpoint'], data={'client_id': self.client_id, 'scope': 'read write', 'resource': self.protected['resource'], **changed})

    def poll(self, device):
        """One question, with only what the RFC names: `kairos-mem` sends no `resource` here."""
        return self.ask_token(DEVICE, device_code=device['device_code'])

    def ask_token(self, grant_type, **fields):
        """`POST /oauth/token` of any grant, as it answers."""
        return self.http.post(self.metadata['token_endpoint'], data={'grant_type': grant_type, 'client_id': self.client_id, **fields})

    def exchange(self, code, **changed):
        return self.ask_token('authorization_code', **{'code': code, 'redirect_uri': self.back, 'code_verifier': self.verifier, 'resource': self.protected['resource'], **changed})

    def revoke(self, token):
        return self.http.post(self.metadata['revocation_endpoint'], data={'token': token, 'client_id': self.client_id})

    def v1(self, token, path='/v1/projects', method='GET', **kwargs):
        return self.http.request(method, self.url + path, headers={'Authorization': 'Bearer ' + token}, **kwargs)

    def mcp(self, token, tool='projects', endpoint=None, **arguments):
        return self.http.post(self.url + (endpoint or self.endpoint), headers={'Authorization': 'Bearer ' + token, 'Accept': ACCEPT},
                              json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': tool, 'arguments': arguments}})
