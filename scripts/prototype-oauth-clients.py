"""Simulated MCP server with OAuth, to see how real clients walk through it (T-54).

A prototype for measuring, not a product: it approves every authorization by itself,
keeps everything in memory and only listens on loopback. It answers like DC-06 and
DC-07 of docs/roadmap/2026-12-16-identity-oauth/design.md (issuer and resource on the
same origin, opaque tokens, no refresh token) and the options change one thing at a time.

    python scripts/prototype-oauth-clients.py --port 8765 --log run.json
    claude mcp add --transport http probe http://127.0.0.1:8765/mcp

Every request is written to the log. Secrets (codes, tokens, verifiers, state) are never
written: only that they came and their length. POST /_prototype/revoke kills the issued
tokens, to see what a client does with a later 401; /_prototype/forget also drops the
registered clients, as a purge would.
"""

import argparse
import base64
import hashlib
import json
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import parse_qsl, urlencode, urlsplit

SECRET = {
    "code", "code_verifier", "code_challenge", "state", "nonce",
    "refresh_token", "access_token", "token", "client_secret", "client_assertion",
}
HEADERS = ("user-agent", "accept", "mcp-protocol-version", "mcp-method", "origin")
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"


def hide(params):
    return {k: f"<{len(str(v))} chars>" if k in SECRET else v for k, v in params.items()}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, options):
        super().__init__((options.host, options.port), Handler)
        self.options = options
        self.base = f"http://{options.host}:{self.server_port}"
        self.lock, self.started, self.log = Lock(), time.monotonic(), []
        self.clients, self.codes, self.access, self.refresh = {}, {}, set(), {}

    def record(self, entry):
        with self.lock:
            entry = {"n": len(self.log) + 1, "ms": round((time.monotonic() - self.started) * 1000), **entry}
            self.log.append(entry)
            Path(self.options.log).write_text(json.dumps(self.log, indent=1), encoding="utf-8")

    def metadata(self, path):
        """The well-known documents; None is a 404."""
        o, base = self.options, self.base
        if any(name in path for name in o.hide):
            return None
        if path in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-protected-resource/mcp"):
            return {
                "resource": base + path.removeprefix("/.well-known/oauth-protected-resource"),
                "authorization_servers": [base],
                "scopes_supported": ["read", "write"],
                "bearer_methods_supported": ["header"],
            }
        known = ["/.well-known/oauth-authorization-server"]
        if o.openid_configuration:
            known.append("/.well-known/openid-configuration")
        if path not in known:
            return None
        document = {
            "issuer": base,
            "authorization_endpoint": base + "/oauth/authorize",
            "token_endpoint": base + "/oauth/token",
            "revocation_endpoint": base + "/oauth/revoke",
            "device_authorization_endpoint": base + "/oauth/device_authorization",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", DEVICE_GRANT],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none"],
            "scopes_supported": ["read", "write"],
            "authorization_response_iss_parameter_supported": o.iss != "unannounced",
            "client_id_metadata_document_supported": o.cimd,
        }
        if o.refresh:
            document["grant_types_supported"].append("refresh_token")
        if not o.no_dcr:
            document["registration_endpoint"] = base + "/oauth/register"
        return document

    def resources(self):
        return {self.base, self.base + "/mcp"}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: Server

    def log_message(self, *args):
        pass

    def answer(self, status, body=None, headers=(), **notes):
        data = b"" if body is None else json.dumps(body).encode()
        entry = {"method": self.command, "path": self.url.path, **self.seen, "status": status, **notes}
        self.server.record(entry)
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def handle_any(self):
        self.url = urlsplit(self.path)
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        query = dict(parse_qsl(self.url.query, keep_blank_values=True))
        self.seen = {"headers": {h: self.headers[h] for h in HEADERS if self.headers[h]}}
        scheme, _, credential = (self.headers["Authorization"] or "").partition(" ")
        if scheme:
            self.seen["authorization"] = scheme
        if query:
            self.seen["query"] = hide(query)
        path = self.url.path
        if path == "/mcp":
            return self.mcp(raw, credential)
        if path == "/oauth/register" and self.command == "POST" and not self.server.options.no_dcr:
            return self.register(json.loads(raw))
        if path == "/oauth/authorize" and self.command == "GET":
            return self.authorize(query)
        if path in ("/oauth/token", "/oauth/revoke") and self.command == "POST":
            form = dict(parse_qsl(raw.decode(), keep_blank_values=True))
            self.seen["form"] = hide(form)
            return self.token(form) if path == "/oauth/token" else self.answer(200, {})
        if path in ("/_prototype/revoke", "/_prototype/forget"):
            self.server.access.clear()
            if path.endswith("forget"):
                self.server.clients.clear()
            return self.answer(200, {})
        document = self.server.metadata(path) if self.command == "GET" else None
        return self.answer(200, document) if document else self.answer(404, {"error": "not_found"})

    do_GET = do_POST = do_DELETE = do_HEAD = do_OPTIONS = handle_any

    def register(self, body):
        self.seen["registration"] = hide(body)
        policy, grants = self.server.options.dcr_grants, body.get("grant_types", ["authorization_code"])
        allowed = [grant for grant in grants if grant in ("authorization_code", DEVICE_GRANT)]
        if policy == "reject" and allowed != grants:
            return self.answer(400, {"error": "invalid_client_metadata", "error_description": "grant_types"})
        client_id = "dcr-" + secrets.token_hex(4)
        self.server.clients[client_id] = body.get("redirect_uris", [])
        registered = {**body, "client_id": client_id, "token_endpoint_auth_method": "none"}
        self.answer(201, {**registered, "grant_types": allowed if policy == "trim" else grants})

    def authorize(self, query):
        """Approves by itself; `dc06` lists what DC-06 would refuse."""
        client_id, redirect = query.get("client_id", ""), query.get("redirect_uri", "")
        cimd = self.server.options.cimd and client_id.startswith("https://")
        problems = [f"missing {name}" for name in ("state", "resource", "code_challenge") if not query.get(name)]
        if query.get("code_challenge_method") != "S256":
            problems.append("code_challenge_method is not S256")
        if query.get("resource", self.server.base) not in self.server.resources():
            problems.append("foreign resource")
        if not cimd and client_id not in self.server.clients:
            return self.answer(400, {"error": "invalid_client"}, dc06=["unknown client"])
        if not cimd and redirect not in self.server.clients[client_id]:
            problems.append("redirect_uri differs from the registered one")
        code = secrets.token_urlsafe(24)
        self.server.codes[code] = query
        back = {"code": code, "state": query.get("state", "")}
        if self.server.options.iss == "sent":
            back["iss"] = self.server.base
        self.answer(302, headers=[("Location", redirect + "?" + urlencode(back))], dc06=problems)

    def token(self, form):
        grant, problems = form.get("grant_type"), []
        if grant == "authorization_code":
            asked = self.server.codes.pop(form.get("code"), None)
            digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
            if asked is None:
                problems.append("unknown code")
            else:
                if base64.urlsafe_b64encode(digest).rstrip(b"=").decode() != asked.get("code_challenge"):
                    problems.append("PKCE does not match")
                for name in ("client_id", "redirect_uri"):
                    if form.get(name) != asked.get(name):
                        problems.append(f"{name} differs")
                if form.get("resource", asked.get("resource")) != asked.get("resource"):
                    problems.append("resource differs")
            scope = (asked or {}).get("scope", "read")
        elif grant == "refresh_token" and self.server.options.refresh:
            scope = self.server.refresh.pop(form.get("refresh_token"), None)
            if scope is None:
                problems.append("unknown refresh token")
        else:
            return self.answer(400, {"error": "unsupported_grant_type"})
        if problems:
            return self.answer(400, {"error": "invalid_grant"}, dc06=problems)
        token = "mpo_" + secrets.token_urlsafe(32)
        self.server.access.add(token)
        scope = self.server.options.grant_scope or scope
        body = {"access_token": token, "token_type": "Bearer", "scope": scope,
                "expires_in": self.server.options.expires_in}
        if self.server.options.refresh:
            body["refresh_token"] = secrets.token_urlsafe(32)
            self.server.refresh[body["refresh_token"]] = scope
        self.answer(200, body, [("Cache-Control", "no-store")], granted=scope)

    def mcp(self, raw, credential):
        message = json.loads(raw) if raw else {}
        self.seen["rpc"] = message.get("method")
        if credential not in self.server.access:
            challenge = f'Bearer resource_metadata="{self.server.base}/.well-known/oauth-protected-resource/mcp"'
            if self.server.options.no_hint:
                challenge = "Bearer"
            elif self.server.options.challenge_scope:
                challenge += f', scope="{self.server.options.challenge_scope}"'
            if credential:
                challenge += ', error="invalid_token"'
            return self.answer(401, {"error": "unauthorized"}, [("WWW-Authenticate", challenge)])
        if self.command != "POST":
            return self.answer(405, {"error": "method_not_allowed"}, [("Allow", "POST")])
        if "id" not in message:
            return self.answer(202)
        if message["method"] == "initialize":
            result = {
                "protocolVersion": message["params"]["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "prototype", "version": "0"},
            }
        elif message["method"] == "tools/list":
            result = {"tools": [{"name": "ping", "description": "Answers pong", "inputSchema": {"type": "object"}}]}
        elif message["method"] == "tools/call":
            result = {"content": [{"type": "text", "text": "pong"}]}
        elif message["method"] == "ping":
            result = {}
        else:
            error = {"code": -32601, "message": "Method not found"}
            return self.answer(200, {"jsonrpc": "2.0", "id": message["id"], "error": error})
        self.answer(200, {"jsonrpc": "2.0", "id": message["id"], "result": result})


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1", choices=("127.0.0.1", "localhost"))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--log", required=True, help="JSON file with every request")
    parser.add_argument("--cimd", action="store_true", help="announce and accept CIMD client ids (not downloaded)")
    parser.add_argument("--no-dcr", action="store_true", help="no dynamic registration")
    parser.add_argument("--dcr-grants", default="echo", choices=("echo", "trim", "reject"),
                        help="what to do with a grant type DC-06 does not admit, such as refresh_token")
    parser.add_argument("--refresh", action="store_true", help="issue refresh tokens (DC-06 does not)")
    parser.add_argument("--expires-in", type=int, default=7776000, help="seconds; 90 days by default")
    parser.add_argument("--grant-scope", help="grant this scope whatever the client asks")
    parser.add_argument("--iss", default="sent", choices=("sent", "missing", "unannounced"),
                        help="RFC 9207: announced and sent, announced but missing, or neither")
    parser.add_argument("--challenge-scope", help="add this scope to the WWW-Authenticate of the 401")
    parser.add_argument("--no-hint", action="store_true", help="401 without resource_metadata")
    parser.add_argument("--hide", action="append", default=[], metavar="TEXT",
                        help="404 for the well-known paths that contain it, to see the fallbacks (repeatable)")
    parser.add_argument("--openid-configuration", action="store_true", help="serve it; 404 by default")
    server = Server(parser.parse_args())
    print(f"listening on {server.base}/mcp", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
