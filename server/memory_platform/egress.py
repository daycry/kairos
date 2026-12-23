"""Bounded HTTPS for OIDC and CIMD. Use with async with client() as http."""
import asyncio
import os

import httpx


class _Transport(httpx.AsyncHTTPTransport):
    async def handle_async_request(self, request):
        if request.url.scheme != 'https' or request.url.port not in (None, 443):
            raise ValueError('HTTPS on port 443 required')
        request.headers['Accept-Encoding'] = 'identity'
        async with asyncio.timeout(30):
            response = await super().handle_async_request(request)
            try:
                # Reject compression before decoding to bound memory even for a tiny compressed body.
                if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                    raise ValueError('unexpected content encoding')
                body = bytearray()
                async for chunk in response.aiter_raw():
                    if len(body) + len(chunk) > 65536:
                        raise ValueError('egress response too large')
                    body.extend(chunk)
                return httpx.Response(response.status_code, headers=response.headers, content=bytes(body),
                                      extensions=response.extensions)
            finally:
                await response.aclose()


def client():
    proxy = os.environ.get('MEMORY_EGRESS_PROXY', 'http://memory-egress:3128')
    return httpx.AsyncClient(transport=_Transport(proxy=proxy, trust_env=False), trust_env=False,
                             follow_redirects=False, timeout=httpx.Timeout(30, connect=5))
