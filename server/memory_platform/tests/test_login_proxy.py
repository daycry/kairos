"""CA-13, CA-14 (T-28): the login through real HTTP proxies, end to end over TCP.

The API runs in a real uvicorn server with the options of the service (`app.SERVER_OPTIONS`: uvicorn's own proxy headers off, so `MEMORY_TRUSTED_PROXIES` is the only
authority on the address of the client). In front of it, simulated proxies that do what nginx does with `$proxy_add_x_forwarded_for`: append the address of the peer
that connected to them to the `X-Forwarded-For` they received. Every party has its own loopback address (127.0.0.0/8 is all loopback on Linux), so the API sees each one
as a different peer: clients at 127.0.0.11 and .12, the proxy next to the API at 127.0.0.2 and the one in front of it at 127.0.0.3.
"""
import http.client
import http.server
import json
import socket
import threading
import unittest
from urllib.parse import parse_qs, urlsplit

import uvicorn

from memory_platform.app import SERVER_OPTIONS
from memory_platform.tests.test_oidc_flow import CALLBACK, ORIGIN, START, GoogleFixture

A, B, NEAR, FAR = '127.0.0.11', '127.0.0.12', '127.0.0.2', '127.0.0.3'


def free_port(host='127.0.0.1'):
    with socket.socket() as s:
        s.bind((host, 0))
        return s.getsockname()[1]


class Proxy:
    """A reverse proxy in a thread: forwards every request to `upstream` from the source address `source`, appending the peer to `X-Forwarded-For` (`forward=False`:
    a proxy that does not send the header, which is what `web/nginx.conf` did before T-27)."""
    def __init__(self, upstream, source, forward=True):
        self.port, upstream_host, upstream_port = free_port(), *upstream
        proxy = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def relay(self):
                body = self.rfile.read(int(self.headers.get('content-length') or 0))
                headers = {k: v for k, v in self.headers.items() if k.lower() not in ('host', 'connection', 'x-forwarded-for', 'content-length')}
                if forward:
                    received = ', '.join(self.headers.get_all('x-forwarded-for') or [])
                    headers['X-Forwarded-For'] = (received + ', ' if received else '') + self.client_address[0]
                connection = http.client.HTTPConnection(upstream_host, upstream_port, timeout=30, source_address=(source, 0))
                connection.request(self.command, self.path, body=body or None, headers=headers)
                answer = connection.getresponse()
                data = answer.read()
                self.send_response(answer.status)
                for key, value in answer.getheaders():
                    if key.lower() not in ('content-length', 'connection', 'transfer-encoding', 'date', 'server'):
                        self.send_header(key, value)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                connection.close()
            do_GET = do_POST = relay

            def log_message(self, *args):
                pass
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', self.port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        proxy.address = ('127.0.0.1', self.port)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def request(target, source, method, path, body=None, headers=None):
    connection = http.client.HTTPConnection(*target, timeout=30, source_address=(source, 0))
    connection.request(method, path, body=json.dumps(body) if body is not None else None, headers={'Content-Type': 'application/json', **(headers or {})})
    answer = connection.getresponse()
    data = answer.read()
    connection.close()
    return answer.status, answer.headers, json.loads(data) if data else None  # headers: case-insensitive


class ProxyFixture(GoogleFixture):
    TRUSTED = (NEAR + '/32', FAR + '/32')

    def setUp(self):
        super().setUp()
        self.stub.token_status = 400
        app = self.application(mount_mcp=False, trusted_proxies=self.TRUSTED)
        port = free_port()
        self.server = uvicorn.Server(uvicorn.Config(app, **{**SERVER_OPTIONS, 'host': '127.0.0.1', 'port': port}))
        thread = threading.Thread(target=self.server.run, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 10)
        self.addCleanup(setattr, self.server, 'should_exit', True)
        while not self.server.started and thread.is_alive():
            thread.join(0.05)
        self.assertTrue(self.server.started, 'uvicorn did not start')
        self.api = ('127.0.0.1', port)

    def proxy(self, upstream, source, forward=True):
        proxy = Proxy(upstream, source, forward)
        self.addCleanup(proxy.close)
        return proxy.address

    def fails(self, target, source, forwarded=None, times=1):
        """Logins that this client started and that Google refuses (`token_status`): the code of the last callback, `rate_limited` once the IP is blocked."""
        for _ in range(times):
            started, headers, body = self.starts(target, source, forwarded)
            state = parse_qs(urlsplit(body['authorize_url']).query)['state'][0] if started == 200 else 'unknown'
            cookie = (headers['set-cookie'] or '').partition(';')[0]
            status, headers, _ = request(target, source, 'GET', f'{CALLBACK}?state={state}&code=x', headers={'Cookie': cookie, **({'X-Forwarded-For': forwarded} if forwarded else {})})
            self.assertEqual(status, 303)
        return headers['location'].partition('error=')[2]

    def starts(self, target, source, forwarded=None):
        return request(target, source, 'POST', START, {'purpose': 'login'}, {'Origin': ORIGIN, **({'X-Forwarded-For': forwarded} if forwarded else {})})

    def stored(self, table):
        with self.psycopg.connect(self.dsn) as c:
            return sorted({row[0] for row in c.execute(f'SELECT client_ip FROM memory.{table}').fetchall()})


class LoginThroughProxyTests(ProxyFixture):
    def test_ca13_through_the_proxy_a_fails_ten_times_b_goes_on_and_a_gets_429_with_retry_after(self):
        proxy = self.proxy(self.api, NEAR)
        self.assertEqual(self.fails(proxy, A, times=10), 'access_denied')
        self.assertEqual(self.fails(proxy, A), 'rate_limited')
        self.assertEqual(self.starts(proxy, B)[0], 200, 'B, from another IP, goes on')
        status, headers, body = self.starts(proxy, A)
        self.assertEqual((status, body['error']['code']), (429, 'rate_limited'))
        self.assertGreaterEqual(int(headers['Retry-After']), 1)
        self.assertEqual((self.stored('login_attempts'), self.stored('oidc_states')), ([A], [A, B]), 'the API keeps the IP of each client, never the one of the proxy')

    def test_two_chained_trusted_proxies_give_the_rightmost_untrusted_address(self):
        near = self.proxy(self.api, NEAR)
        far = self.proxy(near, FAR)
        self.assertEqual(self.starts(far, B, '203.0.113.66')[0], 200, 'what B wrote on the left is not believed')
        self.assertEqual(self.stored('oidc_states'), [B])
        self.fails(far, A, '203.0.113.77', times=10)
        self.assertEqual(self.starts(far, A, '203.0.113.78')[0], 429, 'a new address on the left each time does not dodge the block')
        self.assertEqual(self.starts(far, B)[0], 200)
        self.assertEqual(self.stored('login_attempts'), [A])

    def test_a_peer_that_is_not_a_trusted_proxy_is_the_client_whatever_header_it_sends(self):
        for index in range(10):
            self.assertEqual(self.fails(self.api, A, f'203.0.113.{index}'), 'access_denied')
        self.assertEqual(self.starts(self.api, A, '203.0.113.200')[0], 429)
        self.assertEqual(self.starts(self.proxy(self.api, NEAR), B)[0], 200)
        self.assertEqual(self.stored('login_attempts'), [A])

    def test_a_proxy_that_does_not_send_the_header_puts_every_client_behind_one_address(self):
        # What happened before T-27 (and what a `web/nginx.conf` without the header would bring back): the failures of A block B.
        proxy = self.proxy(self.api, NEAR, forward=False)
        self.fails(proxy, A, times=10)
        self.assertEqual(self.starts(proxy, B)[0], 429)
        self.assertEqual(self.stored('login_attempts'), [NEAR])


class UntrustedProxyTests(ProxyFixture):
    TRUSTED = ()

    def test_without_trusted_proxies_the_header_of_the_proxy_is_ignored_as_before(self):
        self.fails(self.proxy(self.api, NEAR), B)
        self.assertEqual(self.stored('login_attempts'), [NEAR])

    def test_uvicorn_does_not_take_the_header_on_its_own_from_the_loopback(self):
        # uvicorn trusts `X-Forwarded-For` from FORWARDED_ALLOW_IPS (127.0.0.1 by default) unless `proxy_headers` is off (SERVER_OPTIONS): MEMORY_TRUSTED_PROXIES is the only authority
        self.fails(self.api, '127.0.0.1', '203.0.113.50')
        self.assertEqual(self.stored('login_attempts'), ['127.0.0.1'])


if __name__ == '__main__':
    unittest.main()
