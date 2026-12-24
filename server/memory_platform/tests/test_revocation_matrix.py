"""CA-11 (T-22): the revocation matrix. A key that answers 200 on `/v1`, on the internal `/mcp` and on the `/mcp` of kairos-mcp, and that keeps an activity stream open, gets 401
on the NEXT request of each route once it is revoked, once it expires and once its owner is disabled; the open stream closes within one poll interval and a margin. A session of the
portal that is closed, or whose user is disabled, gets 401 too. The same matrix runs with a token issued by OAuth (T-57, CA-35) in the place of the key.

Where each route is: `/v1` and the internal `/mcp` are the server application (the internal MCP authenticates with the same functions as `/v1`, `mcp.py` `AuthenticatedMCP`: this
matrix confirms the hypothesis of the spec); the `/mcp` of kairos-mcp is kairos-mcp in process in front of that application (`chain_harness.py`: every call it makes is the real `/v1`
request, its credential check is `GET /v1/auth/me`). The hop through the web proxy is `location /mcp` -> `memory-mcp:8791`, which drops the cookie: its rules are checked as text in
`test_nginx_routes.py` and with a real nginx by `nginx_portal_probe.py`; the proxy adds nothing to the credential, so the matrix does not need a Docker daemon.

The store has a pool of ONE connection: what a transaction resolved about permissions must not outlive it, and a single connection is where a cache that did would show.
No sleep: the stream is driven over ASGI and its frames are timed as they are sent.
"""
import asyncio
import json
import time
import unittest
import uuid

from memory_platform.tests import issued_keys  # noqa: F401  (gives Store.create_key)
from memory_platform.app import create_app
from memory_platform.auth import Auth
from memory_platform.config import Settings
from memory_platform.store_pool import close_pool
from memory_platform.tests.accounts import sign_in
from memory_platform.tests.chain_harness import ChainClient
from memory_platform.tests.test_access_users import ORIGIN, UsersFixture
from memory_platform.tests.test_store_pool import pool_store

BASE = 'http://localhost:8790'
URL = 'https://kairos.example.com'
POLL = 0.05  # the poll interval of the stream in these tests (2 s in a deployment)
MARGIN = 2.0  # what a busy test container may add to one poll before the closing frame is sent
ACCEPT = 'application/json, text/event-stream'
CALL = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'projects', 'arguments': {}}}
CAUSES = ('revoked', 'expired', 'disabled')
ROUTES = ('/v1', '/mcp internal', '/mcp kairos-mcp')


class MatrixFixture(UsersFixture):
    kind = 'legacy'

    def setUp(self):
        super().setUp()
        self.pooled = pool_store(self.dsn, minimum=1, maximum=1)
        self.addCleanup(close_pool, self.pooled)
        self.auth = Auth(self.pooled, [ORIGIN, BASE], resources=(URL,))
        self.app = create_app(Settings(self.dsn, allowed_origins=(ORIGIN, BASE), mount_mcp=True), store=self.pooled, auth=self.auth,
                              activity_duration=20.0, activity_poll_interval=POLL)
        self.chain = ChainClient(self.app, base_url=BASE)
        self.chain.__enter__()
        self.addCleanup(self.chain.__exit__, None, None, None)
        self.root_actor = sign_in(self.auth, 'root-user', '198.51.100.200')['actor']

    def credential(self, actor, project, scopes):
        if self.kind == 'legacy':
            return self.pooled.create_key(actor, {'name': 'matrix', 'project_ids': [project], 'scopes': scopes})
        with self.pooled.transaction() as c:
            return self.pooled.issue_token(c, actor, 'oauth', 'matrix', [project], scopes, 90, client_id='c1', client_name='Client', resource=URL)

    def owner(self):
        """A fresh user, administrator of p1, and a key of it (each cause kills a credential of its own)."""
        name = 'm-' + uuid.uuid4().hex[:10]
        user = self.store.create_user(self.admin, {'username': name, 'project_ids': ['p1'], 'scopes': ['read', 'admin']})
        actor = sign_in(self.auth, name, '198.51.100.%d' % (uuid.uuid4().int % 200 + 1))['actor']
        return user['id'], self.credential(actor, 'p1', ['read'])

    def kill(self, cause, user_id, key):
        if cause == 'revoked':
            return self.pooled.revoke_key(self.root_actor, key['id'])
        if cause == 'expired':  # the row dated back: the clock of the database says it expired
            return self.observer.execute("UPDATE memory.api_keys SET expires_at=clock_timestamp()-interval '1 second' WHERE id=%s", (key['id'],))
        return self.pooled.set_user_disabled(self.root_actor, user_id, True)

    def request(self, route, token=None, client=None, headers=None):
        sent = {'Authorization': 'Bearer ' + token} if token else {}
        sent.update(headers or {})
        if route == '/v1':
            response = (client or self.chain).get('/v1/projects', headers=sent)
        elif route == '/mcp internal':
            response = (client or self.chain.server_mcp).post('/mcp/', headers={**sent, 'Accept': ACCEPT}, json=CALL)
        else:
            response = self.chain.post('/mcp/', headers={**sent, 'Accept': ACCEPT}, json=CALL)
        if response.status_code == 200 and route != '/v1':
            self.assertFalse(response.json()['result'].get('isError'), response.text[:300])
        return response.status_code

    def stream(self, token, kill, project='p1'):
        """Open `GET /v1/activity` of `project` with the key over ASGI, kill the credential once the stream is connected, and return (status, seconds from the kill to the closing frame, text)."""
        async def run():
            connected, done, frames, status = asyncio.Event(), asyncio.Event(), [], []
            first = [True]

            async def receive():
                if first[0]:
                    first[0] = False
                    return {'type': 'http.request', 'body': b'', 'more_body': False}
                await done.wait()
                return {'type': 'http.disconnect'}

            async def send(message):
                if message['type'] == 'http.response.start':
                    status.append(message['status'])
                elif message['type'] == 'http.response.body':
                    body = message.get('body', b'')
                    frames.append((time.monotonic(), body))
                    if b': connected' in body:
                        connected.set()
                    if not message.get('more_body', False):
                        done.set()
            scope = {'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.0'}, 'http_version': '1.1', 'method': 'GET', 'scheme': 'http', 'path': '/v1/activity',
                     'raw_path': b'/v1/activity', 'query_string': ('project_id=' + project).encode(), 'root_path': '',
                     'headers': [(b'host', b'localhost'), (b'authorization', ('Bearer ' + token).encode())], 'client': ('127.0.0.1', 50000), 'server': ('localhost', 8790)}
            served = asyncio.create_task(self.app(scope, receive, send))
            await asyncio.wait_for(connected.wait(), 30)
            await asyncio.to_thread(kill)
            killed = time.monotonic()
            await asyncio.wait_for(done.wait(), 30)
            await asyncio.wait_for(served, 30)
            closing = [at for at, body in frames if b'event: error' in body]
            return status[0], (closing[0] - killed) if closing else None, b''.join(body for _, body in frames).decode()
        return asyncio.run(run())


class RevocationMatrixTests(MatrixFixture):
    def test_three_causes_by_three_routes_get_401_on_the_next_request(self):
        for cause in CAUSES:
            user_id, key = self.owner()
            with self.subTest(cause=cause, moment='alive'):
                self.assertEqual([self.request(route, key['token']) for route in ROUTES], [200, 200, 200])
            self.kill(cause, user_id, key)
            for route in ROUTES:
                with self.subTest(cause=cause, route=route):
                    self.assertEqual(self.request(route, key['token']), 401)

    def test_an_open_stream_closes_within_one_poll_and_a_margin_for_each_cause(self):
        for cause in CAUSES:
            user_id, key = self.owner()
            with self.subTest(cause=cause):
                status, seconds, text = self.stream(key['token'], lambda: self.kill(cause, user_id, key))
                self.assertEqual(status, 200)
                self.assertIsNotNone(seconds, 'the stream ended without the closing frame: ' + text[-300:])
                self.assertLessEqual(seconds, POLL + MARGIN, 'the stream outlived the credential for %.2f s' % seconds)
                self.assertIn('"code":"unauthorized"', text)
                self.assertEqual(self.request('/v1', key['token']), 401, 'and the next request is refused')

    def test_a_closed_session_and_a_session_of_a_disabled_user_get_401(self):
        api = self.chain.api  # the server application; the cookie travels with each request, so each session is its own
        for cause in ('closed', 'disabled'):
            user_id, _ = self.owner()
            name = self.count('SELECT username FROM memory.actors WHERE id=%s', user_id)
            cookies = {'memory_session': sign_in(self.auth, name, '198.51.100.%d' % (uuid.uuid4().int % 200 + 1))['session_token']}

            def csrf():  # `me` gives a session a new token each time
                return {'Origin': ORIGIN, 'X-CSRF-Token': api.get('/v1/auth/me', cookies=cookies).json()['csrf_token']}

            def routes(headers):
                return [api.get('/v1/projects', cookies=cookies).status_code, api.post('/mcp/', cookies=cookies, headers={**headers, 'Accept': ACCEPT}, json=CALL).status_code,
                        api.get('/v1/auth/me', cookies=cookies).status_code]
            with self.subTest(cause=cause, moment='alive'):
                self.assertEqual(routes(csrf()), [200, 200, 200])
            headers = csrf()
            if cause == 'closed':
                self.assertEqual(api.post('/v1/auth/logout', cookies=cookies, headers=headers).status_code, 200)
            else:
                self.pooled.set_user_disabled(self.root_actor, user_id, True)
            with self.subTest(cause=cause):
                self.assertEqual(routes(headers), [401, 401, 401])

CAPTURE = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'capture_policy', 'arguments': {'project_id': 'k1'}}}
STATES = {'allowed': ('visible', True), 'read only': ('visible', False), 'gone': ('gone', None)}


class K1MatrixTests(MatrixFixture):
    """K1 end to end (CA-10 to CA-12, T-18), over the pool of ONE connection of the matrix: what a transaction resolved about permissions must not outlive it.

    A user who is not the administrator makes a project with its session, shares it, lowers the level and removes the member; after each step the credentials of the member (its session and its
    key) are asked on `/v1`, on the internal `/mcp` and on the `/mcp` of kairos-mcp, and the answer of the NEXT request is the new state: `allowed` (the policy of the project lets it capture), `read only`
    (it sees the project and may not capture) and `gone` (the project does not exist for it). A cache that a writer forgot to empty shows here as the old state.
    """

    def setUp(self):
        super().setUp()
        self.api = self.chain.api
        self.ids = {name: self.store.create_user(self.admin, {'username': name, 'project_ids': ['p1'], 'scopes': ['read']})['id'] for name in ('owner', 'member')}
        self.cookies = {name: {'memory_session': sign_in(self.auth, name, '198.51.100.%d' % (110 + n))['session_token']} for n, name in enumerate(('owner', 'member'))}

    def as_user(self, name, method, path, **kwargs):
        """A request of the session of `name`, with the CSRF token a state change needs (`me` gives a new one each time)."""
        cookies = self.cookies[name]
        token = self.api.get('/v1/auth/me', cookies=cookies).json()['csrf_token']
        return self.api.request(method, path, cookies=cookies, headers={'Origin': ORIGIN, 'X-CSRF-Token': token}, **kwargs)

    def start(self):
        """The owner makes `k1` with its session, lets it capture and shares it with the member at `read_write`; the member has a key for it (an administrator issues it: the member is one for an instant)."""
        self.assertEqual(self.as_user('owner', 'POST', '/v1/projects', json={'id': 'k1', 'title': 'K1'}).status_code, 200)
        self.assertEqual(self.as_user('owner', 'PUT', '/v1/projects/k1/policy', json={'capture_mode': 'summary', 'temporal_projection': False}).status_code, 200)
        self.share('read_write')
        self.observer.execute("INSERT INTO memory.project_grants VALUES(%s,'k1','admin')", (self.ids['member'],))
        actor = sign_in(self.auth, 'member', '198.51.100.120')['actor']
        key = self.credential(actor, 'k1', ['publish', 'read', 'validate', 'write'])
        self.observer.execute("DELETE FROM memory.project_grants WHERE actor_id=%s AND project_id='k1' AND permission='admin'", (self.ids['member'],))
        return key

    def share(self, level):
        done = self.as_user('owner', 'PUT', '/v1/projects/k1/members/%s' % self.ids['member'], json={'level': level})
        self.assertEqual(done.status_code, 200, done.text)

    def state(self, response, route):
        """`allowed`, `read only` or `gone` from the answer of a capture-policy call on `route`."""
        if route == '/v1':
            if response.status_code in (403, 404):
                return 'gone'
            self.assertEqual(response.status_code, 200, response.text[:200])
            return 'allowed' if response.json()['capture_allowed'] else 'read only'
        self.assertEqual(response.status_code, 200, response.text[:200])
        result = response.json()['result']
        if result.get('isError'):
            return 'gone'
        found = result.get('structuredContent') or json.loads(result['content'][0]['text'])
        found = found.get('result', found)
        return 'allowed' if found['capture_allowed'] else 'read only'

    def asks(self, key):
        """What each credential of the member sees of `k1` now: the key on the three routes, the session on `/v1` and on the internal `/mcp`."""
        sent = {'Authorization': 'Bearer ' + key['token']}
        cookies = self.cookies['member']
        csrf = {'Origin': ORIGIN, 'X-CSRF-Token': self.api.get('/v1/auth/me', cookies=cookies).json()['csrf_token']}
        return {
            'key on /v1': self.state(self.chain.get('/v1/projects/k1/capture-policy', headers=sent), '/v1'),
            'key on internal /mcp': self.state(self.chain.server_mcp.post('/mcp/', headers={**sent, 'Accept': ACCEPT}, json=CAPTURE), '/mcp'),
            'key on kairos-mcp': self.state(self.chain.post('/mcp/', headers={**sent, 'Accept': ACCEPT}, json=CAPTURE), '/mcp'),
            'session on /v1': self.state(self.api.get('/v1/projects/k1/capture-policy', cookies=cookies), '/v1'),
            'session on internal /mcp': self.state(self.api.post('/mcp/', cookies=cookies, headers={**csrf, 'Accept': ACCEPT}, json=CAPTURE), '/mcp'),
        }

    def assert_everywhere(self, key, state):
        seen = self.asks(key)
        self.assertEqual(seen, {name: state for name in seen}, 'every credential of the member must see `%s` on its next request' % state)

    def test_sharing_lowering_and_removing_are_seen_on_the_next_request_by_every_credential_of_the_member(self):
        before = self.as_user('member', 'GET', '/v1/projects')
        self.assertEqual(before.status_code, 200)
        key = self.start()
        self.assertIn('k1', [p['id'] for p in self.as_user('member', 'GET', '/v1/projects').json()['projects']])
        self.assert_everywhere(key, 'allowed')
        self.share('read')
        self.assert_everywhere(key, 'read only')
        self.share('read_write')
        self.assert_everywhere(key, 'allowed')
        removed = self.as_user('owner', 'DELETE', '/v1/projects/k1/members/%s' % self.ids['member'])
        self.assertEqual((removed.status_code, removed.json()['removed']), (200, True), removed.text)
        self.assert_everywhere(key, 'gone')
        self.assertNotIn('k1', [p['id'] for p in self.as_user('member', 'GET', '/v1/projects').json()['projects']])
        self.share('read')  # shared again: the same key and the same session come back at the level it has now, never above
        self.assert_everywhere(key, 'read only')

    def test_the_new_owner_of_a_transferred_project_is_seen_at_once_and_the_old_one_keeps_what_it_had(self):
        key = self.start()
        done = self.as_user('owner', 'PUT', '/v1/projects/k1/owner', json={'actor_id': self.ids['member']})
        self.assertEqual(done.status_code, 202, done.text)
        self.assertEqual(self.as_user('member', 'POST', '/v1/projects/k1/owner/accept').status_code, 200)
        # the member is the owner now: `admin` on the project, at once, on the same session; the former owner is no longer one
        self.assertEqual(self.as_user('member', 'PUT', '/v1/projects/k1/policy', json={'capture_mode': 'off', 'temporal_projection': False}).status_code, 200)
        self.assertEqual(self.as_user('owner', 'PUT', '/v1/projects/k1/owner', json={'actor_id': self.ids['owner']}).status_code, 403)
        self.assert_everywhere(key, 'read only')  # the policy is off now: the member sees the project and capture is not allowed
        self.assertEqual(self.as_user('member', 'PUT', '/v1/projects/k1/policy', json={'capture_mode': 'summary', 'temporal_projection': False}).status_code, 200)
        self.assert_everywhere(key, 'allowed')

    def test_an_open_stream_of_the_member_closes_when_the_project_is_taken_away(self):
        key = self.start()
        status, seconds, text = self.stream(key['token'], lambda: self.pooled.remove_member(sign_in(self.auth, 'owner', '198.51.100.121')['actor'], 'k1', self.ids['member']), project='k1')
        self.assertEqual(status, 200)
        self.assertIsNotNone(seconds, 'the stream ended without the closing frame: ' + text[-300:])
        self.assertLessEqual(seconds, POLL + MARGIN, 'the stream outlived the access for %.2f s' % seconds)
        self.assertEqual(self.state(self.chain.get('/v1/projects/k1/capture-policy', headers={'Authorization': 'Bearer ' + key['token']}), '/v1'), 'gone')


class OAuthRevocationMatrixTests(RevocationMatrixTests):
    kind = 'oauth'


class OAuthK1MatrixTests(K1MatrixTests):
    kind = 'oauth'


if __name__ == '__main__':
    unittest.main()
