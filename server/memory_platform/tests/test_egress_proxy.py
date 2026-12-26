"""Loopback fixtures and simulated DNS only. Never contact an identity provider."""
import asyncio
import os
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx

from memory_platform import egress, egress_proxy


HOST = 'accounts.google.com'
PUBLIC = '8.8.8.8'


class ProxyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.reader = asyncio.StreamReader()
        self.writer = Mock()
        self.writer.is_closing.return_value = False
        self.writer.drain = AsyncMock()
        self.dns = self.enterContext(patch.object(asyncio.get_running_loop(), 'getaddrinfo', new_callable=AsyncMock))
        self.answers(PUBLIC)
        self.dial = self.enterContext(patch('asyncio.open_connection', new_callable=AsyncMock))
        self.upstream = asyncio.StreamReader()
        self.upstream.feed_eof()
        self.remote = Mock()
        self.remote.drain = AsyncMock()
        self.dial.return_value = (self.upstream, self.remote)

    def answers(self, *addresses):
        self.dns.return_value = [(2, 1, 6, '', (ip, 443)) for ip in addresses]

    async def request(self, target=HOST + ':443', method='CONNECT'):
        self.reader.feed_data(f'{method} {target} HTTP/1.1\r\nHost: {target}\r\n\r\n'.encode())
        await asyncio.wait_for(egress_proxy.Proxy({HOST}).handle(self.reader, self.writer), 2)
        return self.writer.write.call_args_list[0].args[0].split()[1]

    async def test_exact_authority_only_and_safe_log(self):
        for target in ('other.invalid:443', HOST + '.invalid:443', HOST + ':80', HOST + ':0443',
                       'secret@' + HOST + ':443', HOST + ':443/path?secret', '127.0.0.1:443'):
            with self.subTest(target=target), self.assertLogs('memory-egress') as logs:
                self.assertEqual(await self.request(target), b'403')
                self.assertNotIn('secret', str(logs.output))
        self.assertEqual(await self.request(method='GET'), b'403')
        self.dns.assert_not_called()
        self.dial.assert_not_called()

    async def test_any_non_global_answer_denies_the_entire_set(self):
        for ip in ('10.0.0.1', '127.0.0.1', '169.254.169.254', '100.64.0.1', '224.0.0.1',
                   '::', '::1', 'fd00::1', 'fe80::1', 'ff02::1', '::ffff:127.0.0.1', '::ffff:8.8.8.8'):
            with self.subTest(ip=ip):
                self.answers(PUBLIC, ip)
                self.assertEqual(await self.request(), b'403')
        self.dial.assert_not_called()

    async def test_pin_once_and_recheck_next_tunnel(self):
        self.assertEqual(await self.request(), b'200')
        self.dns.assert_awaited_once()
        self.dial.assert_awaited_once_with(PUBLIC, 443)
        self.answers('192.168.1.1')
        self.writer.reset_mock()
        self.assertEqual(await self.request(), b'403')
        self.dial.assert_awaited_once()

    async def test_duplex_relay_does_not_forward_connect_headers(self):
        upstream = asyncio.StreamReader()
        self.dial.return_value = (upstream, self.remote)
        self.reader.feed_data(b'CONNECT accounts.google.com:443 HTTP/1.1\r\nX-Test: secret\r\n\r\nhello')
        self.remote.write.side_effect = lambda data: upstream.feed_data(b'reply')
        self.writer.write.side_effect = lambda data: upstream.feed_eof() if data == b'reply' else None
        await asyncio.wait_for(egress_proxy.Proxy({HOST}).handle(self.reader, self.writer), 2)
        self.remote.write.assert_called_once_with(b'hello')
        self.writer.write.assert_called_with(b'reply')

    def test_exact_host_configuration(self):
        self.assertEqual(egress_proxy.allowed_hosts('accounts.google.com, other.invalid'), {HOST, 'other.invalid'})
        for value in ('*', '*.invalid', '127.0.0.1', 'https://other.invalid', '', 'other.invalid:443'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                egress_proxy.allowed_hosts(value)

    def test_a_wrong_host_for_the_alerts_does_not_stop_the_sign_in(self):
        """`memory-egress` is also the way out to Google: a mistake in an optional setting closes only its own door."""
        base = {'MEMORY_EGRESS_ALLOW': 'accounts.google.com,oauth2.googleapis.com'}
        for value in ('192.168.1.5', 'gotify', 'https://hooks.example.com', 'hooks.example.com:443', 'hooks.example.com/', 'hooks.example.com,evil.example.com', 'x'*300 + '.com'):
            with self.subTest(value=value), self.assertLogs('memory-egress', 'WARNING') as logs:
                self.assertEqual(egress_proxy.configured(dict(base, MEMORY_EGRESS_ALERT_HOST=value)), {HOST, 'oauth2.googleapis.com'})
            self.assertIn('MEMORY_ALERT_WEBHOOK_HOST', logs.output[0])
            self.assertNotIn(value, logs.output[0])
        for value in ({}, {'MEMORY_EGRESS_ALERT_HOST': ''}, {'MEMORY_EGRESS_ALERT_HOST': '  '}):
            self.assertEqual(egress_proxy.configured(dict(base, **value)), {HOST, 'oauth2.googleapis.com'})
        self.assertEqual(egress_proxy.configured(dict(base, MEMORY_EGRESS_ALERT_HOST=' Hooks.example.com ')), {HOST, 'oauth2.googleapis.com', 'hooks.example.com'})
        with self.assertRaises(ValueError):
            egress_proxy.configured({'MEMORY_EGRESS_ALLOW': 'http://x'})

    async def test_slow_connect(self):
        async def stall(*args):
            await asyncio.sleep(10)
        self.dial.side_effect = stall
        with patch.object(egress_proxy, 'CONNECT', .05):
            self.assertEqual(await self.request(), b'504')

    async def test_idle_and_absolute_deadlines_close_tunnel(self):
        for limit in ('IDLE', 'TOTAL'):
            self.dial.return_value = (asyncio.StreamReader(), self.remote)
            self.remote.reset_mock()
            self.writer.reset_mock()
            with patch.object(egress_proxy, limit, .05):
                self.assertEqual(await self.request(), b'200')
            self.remote.close.assert_called_once()
            self.writer.close.assert_called_once()

    async def test_capacity(self):
        proxy = egress_proxy.Proxy({HOST})
        proxy.active = 32
        await proxy.handle(self.reader, self.writer)
        self.assertIn(b'503', self.writer.write.call_args.args[0])
        self.dial.assert_not_called()


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_no_redirect_or_plaintext(self):
        response = httpx.Response(302, stream=httpx.ByteStream(b''), headers={'location': 'https://other.invalid/'})
        with patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', return_value=response) as send:
            async with egress.client() as client:
                self.assertFalse(client.trust_env)
                self.assertEqual((await client.get('https://' + HOST)).status_code, 302)
                with self.assertRaises(ValueError):
                    await client.get('http://' + HOST)
            send.assert_awaited_once()

    async def test_body_limit(self):
        class Body(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'a' * 65536
                yield b'b'
                raise AssertionError('read past limit')

        with patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', return_value=httpx.Response(200, stream=Body())):
            async with egress.client() as client:
                with self.assertRaises(ValueError):
                    await client.get('https://' + HOST)

    async def test_real_connect_to_local_proxy(self):
        received = []
        async def reject(reader, writer):
            received.append(await reader.readline())
            writer.write(b'HTTP/1.1 403 Forbidden\r\n\r\n')
            await writer.drain()
            writer.close()

        async with await asyncio.start_server(reject, '127.0.0.1', 0) as server:
            url = 'http://127.0.0.1:' + str(server.sockets[0].getsockname()[1])
            with patch.dict(os.environ, MEMORY_EGRESS_PROXY=url, NO_PROXY='*'):
                async with egress.client() as client:
                    with self.assertRaises(httpx.ProxyError):
                        await client.get('https://' + HOST)
        self.assertEqual(received, [b'CONNECT accounts.google.com:443 HTTP/1.1\r\n'])
