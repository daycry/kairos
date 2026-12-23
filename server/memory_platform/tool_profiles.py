"""`X-Kairos-Tool-Profile`: a request may ask for a short `tools/list`. Calls, permissions and limits do not change.

`GET /v1/auth/me` announces the names of this table. kairos-mcp has the same one (`mcp/kairos_mcp/tool_profiles.py`): `tests/test_tool_profiles.py` keeps both equal.
"""
HEADER = 'X-Kairos-Tool-Profile'
# `projects` is in the profile because `search`, `context` and `timeline` ask for `project_ids`: without it an agent cannot find out which ones it has.
TOOL_PROFILES = {'agent': ('projects', 'search', 'context', 'get_observations', 'remember', 'event_status', 'timeline', 'details')}


def requested(headers):
    """The tool names of the profile, or `None` (the whole list) without the header, with an unknown value or with values that differ. Case is ignored."""
    values = {value.strip().lower() for line in headers.getlist(HEADER) for value in line.split(',')}
    return TOOL_PROFILES.get(values.pop()) if len(values) == 1 else None


def install(server):
    """Shortens the answer after the SDK has built it. The SDK keeps what the `list_tools` function returns in a cache shared by every request, and `call_tool` reads
    the output schema from there (with `None` as the request when it refreshes it), so that function must always return the whole list."""
    from mcp import types
    whole = server.request_handlers[types.ListToolsRequest]

    async def listed(message):
        answer = await whole(message)
        request = server.request_context.request if message is not None else None
        names = requested(request.headers) if request is not None else None
        if names is None:
            return answer
        return types.ServerResult(answer.root.model_copy(update={'tools': [tool for tool in answer.root.tools if tool.name in names]}))
    server.request_handlers[types.ListToolsRequest] = listed
