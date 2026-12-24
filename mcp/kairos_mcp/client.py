"""HTTP client of `/v1`: one persistent connection pool, the caller's credential per request (never stored), bounded time and size."""
import asyncio
import json

import httpx

from .errors import UNAVAILABLE, ToolError
from .logs import log_event

# The largest answer `/v1` produces with its default limits is about 52 MB: `observation_search` with 200 observations, each with its text, its `facts`
# and its `evidence` (measured by the review of phase 5; the 80 MB of 200 x 100 000 characters x 4 bytes is not reachable); `get_observations` with 100
# ids is half of it. The bound sits above that, so that an answer the server produced is cut with the marker of the tool's byte budget, never turned
# into UNAVAILABLE; it only guards against a server that answers without end. Such an answer is held about five times over while it is joined, parsed,
# serialized and cut, and parsing and serializing it blocks the event loop for one to two seconds (`json` holds the GIL during a call, so a thread would
# not free the loop: measured). That is why the bound is no higher and why the container has `mem_limit` in the Compose file.
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
CHECK_SECONDS = 3.0  # for the question about the credential that is asked only to say more in an answer: without it, the answer goes out as it was
GENERIC_5XX_CODES = frozenset({'service_unavailable'})


def parse(chunks):
    raw = b''.join(chunks)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def domain_error(body):
    """The server's `{error: {code, message}}` body when it is a domain refusal; `None` for anything else, the generic 5xx included."""
    error = body.get('error') if isinstance(body, dict) else None
    if isinstance(error, dict) and isinstance(error.get('code'), str) and isinstance(error.get('message'), str) \
            and error['code'] not in GENERIC_5XX_CODES:
        return body
    return None


def fail(status, body):
    """The failure of a refused request: the server's own message, or the generic text when the answer carries none."""
    known = domain_error(body)
    if not known:
        raise ToolError(UNAVAILABLE)
    error = known['error']
    message = error['message']
    if error['code'] == 'capture_disabled':
        message += ' [code=capture_disabled]'
    # Arguments that do not fit have one code in a tool, whoever refuses them: the schema of the contract, the API or its store (`invalid_agent_input`). The internal MCP does the same.
    raise ToolError(message, 'invalid_request' if error['code'] == 'invalid_agent_input' else error['code'])


class ApiClient:
    def __init__(self, base_url, timeout=30.0, transport=None):
        self.timeout = timeout
        # Redirects are never followed: the credential must not travel to a place `/v1` did not name.
        self._http = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(timeout), transport=transport, follow_redirects=False,
                                       trust_env=False,  # a proxy of the environment (Docker injects them) must never receive the Bearer
                                       limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=30.0))

    async def aclose(self):
        await self._http.aclose()

    async def send(self, method, path, authorization, params=None, body=None, seconds=None):
        """One request: `(status, parsed JSON or None)` for any answer below 500; `ToolError(UNAVAILABLE)` for a timeout, a dropped
        connection, a redirect, an answer that is too large or a 5xx without a domain refusal. `authorization` is the caller's header,
        forwarded as it came and kept nowhere. `seconds` shortens the time of this request, never lengthens it."""
        headers = {'Authorization': authorization, 'Accept': 'application/json'}
        loop = asyncio.get_running_loop()
        started = loop.time()
        try:
            async with asyncio.timeout(min(self.timeout, seconds or self.timeout)):
                request = self._http.build_request(method, path, params=params, headers=headers, **({'json': body} if body is not None else {}))
                response = await self._http.send(request, stream=True)
                try:
                    chunks, size = [], 0
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > MAX_RESPONSE_BYTES:
                            raise ValueError('response too large')
                        chunks.append(chunk)
                finally:
                    await response.aclose()
        except (httpx.HTTPError, asyncio.TimeoutError, OSError, ValueError) as exc:
            reason = 'timeout' if isinstance(exc, (asyncio.TimeoutError, httpx.TimeoutException)) else type(exc).__name__
            log_event('api_unavailable', 'warning', method=method, reason=reason, duration_ms=round((loop.time() - started) * 1000, 1))
            raise ToolError(UNAVAILABLE) from None
        status, parsed = response.status_code, parse(chunks)
        del chunks
        if 300 <= status < 400:
            log_event('api_unavailable', 'warning', method=method, status=status, reason='redirect')
            raise ToolError(UNAVAILABLE)
        if status >= 500:
            log_event('api_unavailable', 'warning', method=method, status=status, reason='status')
            # A domain refusal that is a 5xx (`semantic_deadline_exceeded`, 503) keeps its message, as in the internal MCP; the generic
            # envelope of an unhandled failure, a bare 500 or a gateway page does not.
            if domain_error(parsed):
                return status, parsed
            raise ToolError(UNAVAILABLE)
        return status, parsed
