"""Bounded HTTPS for OIDC and CIMD. Use with async with client() as http."""
import asyncio
import os

import httpx


MAX_BODY = 65536


class Refused(ValueError):
    """An answer that came and is not read; `status` is the one it had."""

    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


class _Transport(httpx.AsyncHTTPTransport):
    limit = MAX_BODY

    async def handle_async_request(self, request):
        if request.url.scheme != 'https' or request.url.port not in (None, 443):
            raise ValueError('HTTPS on port 443 required')
        request.headers['Accept-Encoding'] = 'identity'
        async with asyncio.timeout(30):
            response = await super().handle_async_request(request)
            try:
                # Reject compression before decoding to bound memory even for a tiny compressed body.
                if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                    raise Refused('unexpected content encoding', response.status_code)
                body = bytearray()
                async for chunk in response.aiter_raw():
                    if len(body) + len(chunk) > self.limit:
                        raise Refused('egress response too large', response.status_code)
                    body.extend(chunk)
                return httpx.Response(response.status_code, headers=response.headers, content=bytes(body),
                                      extensions=response.extensions)
            finally:
                await response.aclose()


def client(limit=MAX_BODY):
    """`limit`: the bytes of the longest answer."""
    proxy = os.environ.get('MEMORY_EGRESS_PROXY', 'http://memory-egress:3128')
    transport = _Transport(proxy=proxy, trust_env=False)
    transport.limit = limit
    return httpx.AsyncClient(transport=transport, trust_env=False,
                             follow_redirects=False, timeout=httpx.Timeout(30, connect=5))
