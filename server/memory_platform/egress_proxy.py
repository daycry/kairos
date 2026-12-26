"""Small CONNECT gateway. Only the API-facing network has the listener alias."""
import asyncio
import ipaddress
import logging
import os
import re
import socket


LOG = logging.getLogger('memory-egress')
CONNECT, IDLE, TOTAL = 5, 30, 60
MAX_TUNNELS = 32
LABEL = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'


def allowed_hosts(value):
    hosts = {item.strip().lower() for item in value.split(',')}
    for host in hosts:
        if len(host) > 253 or not re.fullmatch(rf'{LABEL}(?:\.{LABEL})+', host) or host.split('.')[-1].isdigit():
            raise ValueError('invalid MEMORY_EGRESS_ALLOW')
    return hosts


def configured(environ):
    """The hosts of the sign-in, which have to be right, and the one of the alerts, which is optional: if it is not one host name, it is left out and Google goes on."""
    hosts, alerts = allowed_hosts(environ['MEMORY_EGRESS_ALLOW']), environ.get('MEMORY_EGRESS_ALERT_HOST', '').strip()
    if alerts:
        try:
            more = allowed_hosts(alerts)
            if len(more) != 1 or ',' in alerts:
                raise ValueError
            hosts |= more
        except ValueError:
            LOG.warning('MEMORY_ALERT_WEBHOOK_HOST is not one host name and is ignored: the alerts have no way out')
    return hosts


async def connect(host):
    answers = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(row[4][0]) for row in answers]
    for ip in addresses:
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local
                or (ip.version == 6 and (ip.ipv4_mapped or ip.is_site_local or ip.sixtofour or ip.teredo))):
            raise PermissionError
    for ip in addresses:
        try:
            return await asyncio.open_connection(str(ip), 443)
        except OSError:
            continue
    raise OSError('no reachable address')


async def relay(reader, writer, upstream, remote):
    loop = asyncio.get_running_loop()
    async with asyncio.timeout(IDLE) as idle:
        async def pump(source, destination):
            while data := await source.read(16384):
                destination.write(data)
                await destination.drain()
                idle.reschedule(loop.time() + IDLE)

        tasks = [asyncio.create_task(pump(reader, remote)), asyncio.create_task(pump(upstream, writer))]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


class Proxy:
    def __init__(self, hosts):
        self.hosts = hosts
        self.active = 0

    async def handle(self, reader, writer):
        host = '-'
        status = '503 Busy'
        remote = None
        self.active += 1
        try:
            if self.active > MAX_TUNNELS:
                return
            async with asyncio.timeout(TOTAL):
                async with asyncio.timeout(CONNECT):
                    header = await reader.readuntil(b'\r\n\r\n')
                    match = re.fullmatch(rb'CONNECT ([A-Za-z0-9.-]+):443 HTTP/1\.[01]', header.split(b'\r\n', 1)[0])
                    if not match or match[1].decode().lower() not in self.hosts:
                        raise PermissionError
                    host = match[1].decode().lower()
                    upstream, remote = await connect(host)
                status = '200 Established'
                writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                await writer.drain()
                await relay(reader, writer, upstream, remote)
        except PermissionError:
            status = '403 Forbidden'
        except TimeoutError:
            status = '504 Timeout'
        except (asyncio.LimitOverrunError, asyncio.IncompleteReadError, ValueError):
            status = '400 Bad Request'
        except OSError:
            status = '502 Bad Gateway'
        finally:
            self.active -= 1
            LOG.info('host=%s result=%s', host, status.split()[0])
            if remote is not None:
                remote.close()
            elif not writer.is_closing():
                writer.write(f'HTTP/1.1 {status}\r\nConnection: close\r\nContent-Length: 0\r\n\r\n'.encode())
            writer.close()


async def main():
    proxy = Proxy(configured(os.environ))
    async with await asyncio.start_server(proxy.handle, 'oidc-listener', 3128, limit=8192) as server:
        await server.serve_forever()


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
