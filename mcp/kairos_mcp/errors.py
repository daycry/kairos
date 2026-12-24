"""What a tool call says when `/v1` refuses or cannot answer: the same texts the internal MCP gives (`mcp.py` `safe`)."""

CODE_KEY = 'kairos/code'  # in `_meta` of a refused call: the `error.code` of the HTTP API (`docs/integration.md`); the internal MCP uses the same (`mcp.py` of the server)
UNAVAILABLE = 'Memory service temporarily unavailable'
UNAUTHORIZED = {'code': 'unauthorized', 'message': 'Authentication required'}


class ToolError(ValueError):
    """A failed tool call: `str(error)` is the message the client sees and `code` the one its program reads (`CODE_KEY`)."""

    def __init__(self, message, code='service_unavailable'):
        super().__init__(message)
        self.code = code


def unavailable():
    return ToolError(UNAVAILABLE)


def unauthorized_body():
    """The 401 body of the internal MCP (`AuthenticatedMCP`): a domain error plus an empty request id."""
    return {'error': dict(UNAUTHORIZED), 'request_id': ''}
