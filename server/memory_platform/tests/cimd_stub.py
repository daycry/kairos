"""A simulated HTTPS host of client documents (CIMD), reached as in an installation: `egress.client()` -> the real `memory-egress` proxy -> TLS. Only the DNS and the last hop are simulated.

`answers` maps a path to `(status, headers, body)`, where a header without a value is not sent; `asked` are the paths it served; `addresses` is what the DNS says of HOST. Nothing leaves the loopback."""
import asyncio
from contextlib import asynccontextmanager
import os
import socket
import ssl
import tempfile
from unittest.mock import patch

from memory_platform import egress_proxy
from memory_platform.tests.google_server import certificates

HOST = 'app.example.com'
PUBLIC = '8.8.8.8'


class CimdHost:
    def __init__(self):
        made = certificates([HOST])
        self.folder = tempfile.TemporaryDirectory()
        self.ca = os.path.join(self.folder.name, 'ca.pem')
        chain = os.path.join(self.folder.name, 'server.pem')
        for path, text in ((self.ca, made['ca']), (chain, made['server'])):
            with open(path, 'w', encoding='ascii') as file:
                file.write(text)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(chain)
        self.answers, self.asked, self.dialled, self.looked_up = {}, [], [], []
        self.addresses, self.wait = [PUBLIC], 0
        self.active = self.most = 0

    async def serve(self, reader, writer):
        self.active += 1
        self.most = max(self.most, self.active)
        try:
            path = (await reader.readuntil(b'\r\n\r\n')).split()[1].decode()
            self.asked.append(path)
            await asyncio.sleep(self.wait)
            status, headers, body = self.answers.get(path, (404, {}, b''))
            head = ''.join('%s: %s\r\n' % item for item in {'Content-Length': len(body), **headers}.items() if item[1] is not None)
            writer.write(('HTTP/1.1 %d Answer\r\n%sConnection: close\r\n\r\n' % (status, head)).encode() + body)
            await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            self.active -= 1
            writer.close()

    @asynccontextmanager
    async def open(self, allowed=(HOST,)):
        loop = asyncio.get_running_loop()
        dial, lookup = asyncio.open_connection, loop.getaddrinfo

        async def getaddrinfo(host, *args, **kwargs):
            if host != HOST:
                return await lookup(host, *args, **kwargs)
            self.looked_up.append(host)
            return [(socket.AF_INET6 if ':' in address else socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443)) for address in self.addresses]

        async with await asyncio.start_server(self.serve, '127.0.0.1', 0, ssl=self.context) as host:
            async def open_connection(address, port, *args, **kwargs):
                self.dialled.append((address, port))
                return await dial('127.0.0.1', host.sockets[0].getsockname()[1])
            async with await asyncio.start_server(egress_proxy.Proxy(set(allowed)).handle, '127.0.0.1', 0) as proxy:
                address = 'http://127.0.0.1:%d' % proxy.sockets[0].getsockname()[1]
                with patch.dict(os.environ, MEMORY_EGRESS_PROXY=address), patch('certifi.where', return_value=self.ca), patch.object(loop, 'getaddrinfo', getaddrinfo), \
                        patch('memory_platform.egress_proxy.asyncio.open_connection', open_connection):
                    yield self
