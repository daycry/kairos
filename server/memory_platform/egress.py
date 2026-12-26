"""Bounded HTTPS for OIDC, CIMD and the alerts. Use with async with client() as http."""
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
    private = False

    async def handle_async_request(self, request):
        if not self.private and (request.url.scheme != 'https' or request.url.port not in (None, 443)):
            raise ValueError('HTTPS on port 443 required')
        request.headers['Accept-Encoding'] = 'identity'
        async with asyncio.timeout(30):
            response = await super().handle_async_request(request)
            try:
                headers, body = None, bytearray()
                if self.limit is not None:
                    headers = response.headers
                    # Reject compression before decoding to bound memory even for a tiny compressed body.
                    if headers.get('content-encoding', 'identity').lower() != 'identity':
                        raise Refused('unexpected content encoding', response.status_code)
                    async for chunk in response.aiter_raw():
                        if len(body) + len(chunk) > self.limit:
                            raise Refused('egress response too large', response.status_code)
                        body.extend(chunk)
                return httpx.Response(response.status_code, headers=headers, content=bytes(body),
                                      extensions=response.extensions)
            finally:
                await response.aclose()


def client(limit=MAX_BODY, private=False):
    """`limit`: the bytes of the longest answer; None: only its status, as soon as it comes, and the rest is not read. `private`: straight to the address, without `memory-egress` and also with http; only for one that the operator wrote and said that is private."""
    proxy = None if private else os.environ.get('MEMORY_EGRESS_PROXY', 'http://memory-egress:3128')
    transport = _Transport(proxy=proxy, trust_env=False)
    transport.limit, transport.private = limit, private
    return httpx.AsyncClient(transport=transport, trust_env=False,
                             follow_redirects=False, timeout=httpx.Timeout(30, connect=5))
