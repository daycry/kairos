# Kairos OAuth clients contract

| | |
|---|---|
| **Status** | **draft until H3** («borrador hasta H3», milestone H3 of the identity-oauth initiative). It may still change; it becomes stable when its test passes |
| **Contract version** | 1 |
| **Source** | [`design.md` DC-13](../roadmap/2026-12-16-identity-oauth/design.md), with CA-09, CA-15, CA-28 to CA-48, CA-70, CA-71 and CA-73 of [`spec.md`](../roadmap/2026-12-16-identity-oauth/spec.md) |
| **Examples** | [`kairos-oauth-clients.examples.json`](kairos-oauth-clients.examples.json) |
| **Test** | CA-48: T-71 compares every example with the answer of an isolated server. Until then, the examples are only checked as valid JSON |
| **Implementers** | `kairos-mem` (DC-17), and custom-agents when it runs without `kairos-mem` |

This contract describes how a client of Kairos gets and uses an OAuth token. It is written for the two first-party clients, `kairos-mem` and custom-agents. Third-party MCP clients (Claude Code, Codex, OpenCode) follow the same RFCs, but they register through CIMD or DCR (CA-30, CA-31), which this contract does not cover.

Every value in this document and in the examples is synthetic: `https://kairos.example.test` stands for the public URL of an instance (`MEMORY_PUBLIC_URL`), and no token, code or identifier belongs to a real deployment.

## Clean cut, no fallback

`kairos-mem` 1.0.0 and custom-agents 5.0.0 only use `mpo_` tokens obtained through the flows below. Neither falls back to an `mp_` key. The server keeps accepting the `mp_` keys that already exist (CA-44), but these clients no longer use them.

With `kairos-mem` installed, custom-agents does not run OAuth itself. It uses the `kairos-mem` contract CLI, version 1 (CA-73): `kairos-mem status --json --root <dir>` to learn the state of the login, and `kairos-mem call <tool> --json` to call a tool. custom-agents never calls `kairos-mem token` and never reads the file where `kairos-mem` keeps its token. The token format and where it is stored are private to `kairos-mem`. The CLI contract itself is owned and published by the `kairos-mem` repository (`contracts/cli/v1/`, `contract: "1"`), not by this document.

> DC-13 said that custom-agents asks for the token with `kairos-mem token`. CA-73 (commit `b140fcb`) replaced that with `status` and `call`, as agreed between the `kairos-mem` and custom-agents sessions. This contract follows CA-73.

## 1. Discovery

| Request | Answer |
|---|---|
| `GET <url>/.well-known/oauth-authorization-server` | Authorization server metadata (RFC 8414): `issuer`, the endpoints, `response_types_supported: ["code"]`, `grant_types_supported` (authorization code and device code), `code_challenge_methods_supported: ["S256"]`, `token_endpoint_auth_methods_supported: ["none"]`, `scopes_supported: ["read", "write"]`, `authorization_response_iss_parameter_supported: true`, and `registration_endpoint` and `client_id_metadata_document_supported` depending on the configuration |
| `GET <url>/.well-known/oauth-protected-resource` | Protected resource metadata of `/v1` (RFC 9728): `resource: "<url>"`, `authorization_servers: ["<url>"]`, `scopes_supported: ["read", "write"]`, `bearer_methods_supported: ["header"]` |
| `GET <url>/.well-known/oauth-protected-resource/mcp` | The same for the MCP: `resource: "<url>/mcp"` |

- Every value derives from `MEMORY_PUBLIC_URL`, never from the `Host` header (CA-29). `issuer` is `<url>`.
- A client reads the endpoints from the metadata instead of building them. The paths in this document are the ones of DC-06 and may still change while the contract is a draft.
- The metadata may carry more RFC fields than the ones listed here. A client ignores what it does not know.

## 2. Resource

- The `resource` parameter (RFC 8707) is `<url>` for a token used against `/v1` (hooks, `/setup`, `kairos-mem call`) and `<url>/mcp` for a token used by an MCP client. Both name the same Kairos, so a token of either is accepted in `/v1` and in `/mcp`: `kairos-mcp` forwards to `/v1`.
- The server normalizes it (scheme and host in lower case, no default port, no trailing `/`, no query and no fragment) and binds the token to it.
- At the authorization, a missing `resource` is `invalid_request` and a foreign one is `invalid_target` (CA-33).
- At the device authorization, a missing `resource` means `<url>`; a foreign one is `invalid_target`.
- At `/oauth/token`, a missing `resource` takes the one of the grant; one that differs from the grant is `invalid_grant`.
- A token whose `resource` is not this instance gets 401 `invalid_token` in `/v1` and in `/mcp`, the same as an invalid token (CA-36).
- `kairos-mcp` only forwards to `/v1` the Bearer of the request it received, never another token.

## 3. First-party clients

| `client_id` | Who | Type | Flows |
|---|---|---|---|
| `kairos-mem` | The `kairos-mem` plugin and CLI (replaces `kairos-cli` of D-06) | Public, preregistered, no secret | Loopback with PKCE, device |
| `custom-agents` | custom-agents, only when it runs without `kairos-mem` | Public, preregistered, no secret | Loopback with PKCE, device |

- They are constants of the server: they are not registered with DCR and have no `client_secret` (`token_endpoint_auth_method: none`).
- Loopback redirect URIs follow RFC 8252: `http://127.0.0.1:<port>/callback` with any port. `127.0.0.1` is the recommended host; `[::1]` and `localhost` are also accepted. Any other redirect URI is refused.
- The consent page shows the client name (`Kairos Mem` or `custom-agents`) and its redirect URI.

## 4. Loopback flow with PKCE (default)

1. The client opens a listener on `127.0.0.1` with a free port and creates a random `state` and a PKCE verifier (RFC 7636, 43 to 128 characters).
2. It opens the browser on:

   ```
   GET <url>/oauth/authorize?response_type=code&client_id=<client>&redirect_uri=http://127.0.0.1:<port>/callback
       &code_challenge=<BASE64URL(SHA256(verifier))>&code_challenge_method=S256&state=<random>&scope=read%20write&resource=<url>
   ```

3. The server checks the parameters and redirects (302) to the consent page of the portal, `<url>/app/connect?request=<id>`. The user signs in with Google if there is no session, and approves the consent (CA-34): level, projects and validity. The pending grant lives 10 min.
4. The browser comes back to `http://127.0.0.1:<port>/callback?code=<code>&state=<state>&iss=<url>`. The client checks that `state` is its own and that `iss` is exactly `<url>`; otherwise it discards the answer.
5. It exchanges the code:

   ```
   POST <url>/oauth/token
   Content-Type: application/x-www-form-urlencoded

   grant_type=authorization_code&code=<code>&redirect_uri=http://127.0.0.1:<port>/callback&client_id=<client>&code_verifier=<verifier>&resource=<url>
   ```

Rules of the server (CA-33):

- `code_challenge_method=plain`, a missing challenge, or a missing or foreign `resource` are refused at the authorization. With a valid `redirect_uri`, the error goes back to it with `state` and `iss`; with an invalid one or an unknown client, the server shows an error page and does not redirect.
- The code is single use and lives 60 s. A second exchange answers `invalid_grant` and revokes the token issued with the first one.
- A wrong verifier, another client, another `redirect_uri` or another `resource` answer `invalid_grant`.
- If the user declines, the browser comes back with `error=access_denied`, `state` and `iss` (RFC 6749 §4.1.2.1).

## 5. Device flow (`--device`, RFC 8628)

For a client without a browser on the same machine.

1. Request:

   ```
   POST <url>/oauth/device_authorization
   Content-Type: application/x-www-form-urlencoded

   client_id=<client>&scope=read%20write&resource=<url>
   ```

2. Answer: `{device_code, user_code, verification_uri, verification_uri_complete, expires_in: 600, interval: 5}`. `user_code` has the form `XXXX-XXXX`, from an alphabet without vowels or ambiguous characters (CA-40). `verification_uri` is `<url>/app/device`, and `verification_uri_complete` adds `?user_code=<user_code>`.
3. The client shows `verification_uri` and `user_code` (or `verification_uri_complete`). The user signs in with Google, types the code and approves the same consent as in the loopback flow. The approval page warns to approve only a code the person started, and shows the client name (CA-41).
4. The client polls:

   ```
   POST <url>/oauth/token
   Content-Type: application/x-www-form-urlencoded

   grant_type=urn:ietf:params:oauth:grant-type:device_code&device_code=<device_code>&client_id=<client>
   ```

   | Answer | Meaning | What the client does |
   |---|---|---|
   | 200 with the token | Approved | Stores it; stops polling |
   | 400 `authorization_pending` | Not approved yet | Waits `interval` seconds and polls again |
   | 400 `slow_down` | It polled before the interval | Adds 5 s to its interval for this and every later poll (RFC 8628 §3.5) |
   | 400 `expired_token` | 600 s have passed | Stops; starts again from step 1 |
   | 400 `access_denied` | The user declined | Stops |
   | 400 `invalid_grant` | The `device_code` was already used or is unknown | Stops |

- The `device_code` is single use (CA-41).
- After five wrong user codes in 15 min, the session that types them gets 429 (CA-41).

## 6. Token

```json
{"access_token": "mpo_…", "token_type": "Bearer", "expires_in": 7776000, "scope": "read write"}
```

- There is no `refresh_token`. When the token expires or is revoked, the client runs the flow again.
- Validity: **90, 180 or 365 days**, chosen by the user in the consent (90 is preselected). `expires_in` is in seconds: 7 776 000, 15 552 000 or 31 536 000.
- The server stores only a hash of the token, with `kind=oauth`, `client_id`, `resource`, projects, permissions and `expires_at` (CA-35). The token never appears in `/v1/auth/me`, in a list, in an event or in a log.
- The token goes in `Authorization: Bearer <token>`. It goes through the same resolver, rate limits, quotas and audit as a key.
- `POST <url>/oauth/revoke` (RFC 7009) with `token` and `client_id` revokes a token of that client. It answers 200 even for an unknown token. The next request with the revoked token gets 401 (CA-37).
- A user can also revoke it from «Aplicaciones conectadas» in the portal (CA-43). An `oauth` token cannot be rotated: rotating it answers 409 `reconnect_required` (CA-45).

### Other kinds of credential

The clients of this contract only hold `oauth` tokens. They may still meet the other kinds in `key.kind` and must accept them:

| `key.kind` | Prefix | Origin |
|---|---|---|
| `oauth` | `mpo_` | The flows of this contract |
| `ci` | `mpo_` | Issued in the portal for a CI with projects, level and a validity of 90, 180 or 365 days (CA-42) |
| `legacy` | `mp_` | A key issued before the migration; marked «heredada» in the portal (CA-44) |
| `service` | `mp_` | The probe key of the deployment (`probe-provision`, CA-46) |

## 7. Scopes and permissions

| OAuth `scope` | Level in the consent | Permissions per project (`key.scopes`, `capabilities.projects.<id>.permissions`) |
|---|---|---|
| `read` | Lectura | `read` |
| `write` | Escritura | `write`, `publish`, `validate` |
| `read write` | Lectura y escritura | `read`, `write`, `publish`, `validate` |

- A request without `scope` preselects Lectura. No scope ever gives `admin`, and no token creates projects (CA-10) or keys (CA-42).
- The consent starts with no project selected, and only offers projects where the user has every permission of the level (CA-34). The token carries only the projects and the level the user chose.
- The `scope` of the token answer is the granted OAuth scope; `key.scopes` in `/v1/auth/me` is the list of permissions it maps to.
- Each user normally holds two tokens:
  - the MCP token, which the MCP client gets itself, with `resource=<url>/mcp`;
  - the token of the hooks and `/setup`, with `resource=<url>`, which asks for `read write` only if the plugin publishes or captures.

## 8. Endpoints

| Method and path | Auth | Purpose | Limit per IP (DC-15) |
|---|---|---|---|
| `GET /.well-known/oauth-authorization-server` | none | Metadata (RFC 8414) | — |
| `GET /.well-known/oauth-protected-resource` | none | Resource metadata of `/v1` (RFC 9728) | — |
| `GET /.well-known/oauth-protected-resource/mcp` | none | Resource metadata of the MCP | — |
| `GET /oauth/authorize` | none (the consent page `/app/connect` needs a session) | Authorization; redirects to the consent | 30/min |
| `POST /oauth/device_authorization` | none | Starts the device flow | 30/min |
| `GET /app/device` (`verification_uri`) | browser session (Google) | The user types and approves the code | 5 wrong codes in 15 min per session: 429 |
| `POST /oauth/token` | none (public client) | Code and device code exchange | 60/min |
| `POST /oauth/revoke` | none (public client) | Revocation (RFC 7009) | — |
| `POST /oauth/register` (`registration_endpoint`, only if DCR is on) | none | DCR (RFC 7591), for third-party clients only | 10/h |
| `GET /v1/auth/me` | Bearer | Identity, key and capabilities | identity bucket per credential |
| `/mcp` | Bearer | The MCP server (`kairos-mcp`) | as any tool call |

`web/nginx.conf` routes `/.well-known/oauth-protected-resource*`, `/.well-known/oauth-authorization-server` and `/oauth/` to `memory-api` (CA-50). If the instance sits behind Cloudflare, Browser Integrity Check must be off for `/mcp`, `/.well-known/` and `/oauth/` (CA-01); a 403 with `cf-ray` and a Cloudflare 1xxx error means «blocked by the proxy», not a rejected credential.

## 9. `GET /v1/auth/me` with a Bearer

```json
{
  "actor": {"id": "…", "username": "ana@ejemplo.org", "scopes": ["read", "write", "publish", "validate"], "project_ids": ["kairos"]},
  "csrf_token": "",
  "key": {"id": "…", "name": "Kairos Mem", "prefix": "mpo_AbCd", "expires_at": "2027-03-16T10:00:00Z",
          "kind": "oauth", "client_name": "Kairos Mem", "project_ids": ["kairos"], "scopes": ["read", "write", "publish", "validate"]},
  "capabilities": {"actions": [], "delegate": {}, "delegate_keys": {},
                   "projects": {"kairos": {"permissions": ["read", "write", "publish", "validate"]}},
                   "features": {"version": 1, "server_extraction": false, "fact_predicates": 1,
                                "projects": {"kairos": {"temporal_projection": true}}}}
}
```

| Field | Meaning |
|---|---|
| `actor` | The user behind the token. `actor.scopes` and `actor.project_ids` are the user's, not the token's: a client never decides with them |
| `csrf_token` | Always empty for a Bearer |
| `key.id`, `key.name`, `key.prefix` | The credential, never the token. `prefix` is a short start of the token, for people to recognize it |
| `key.expires_at` | ISO 8601 in UTC. Always present for `oauth` and `ci`; `null` only for a `legacy` or `service` key without expiry (CA-09) |
| `key.kind` | `oauth`, `ci`, `legacy` or `service` (§6) |
| `key.client_name` | The client name shown in the consent; only for `oauth` |
| `key.project_ids` | The projects the token may reach (CA-09) |
| `key.scopes` | The permissions of the token (§7) (CA-09) |
| `capabilities.actions` | Instance actions; empty for a Bearer, which never creates projects, users or keys |
| `capabilities.delegate`, `capabilities.delegate_keys` | `{}` for a Bearer: a token never issues keys (DC-10) |
| `capabilities.projects.<id>.permissions` | The effective permissions of the credential in each project (CA-15). **The client decides what it may do in each project with this field**, not with `actor.scopes` |
| `capabilities.features.version` | Version of the `features` object: `1` |
| `capabilities.features.server_extraction` | Whether the server extracts facts itself (`MEMORY_EXTRACT_ENABLED`) |
| `capabilities.features.fact_predicates` | Version of the closed list of structural predicates (§11): `1` |
| `capabilities.features.projects.<id>.temporal_projection` | Whether the project projects facts. With `false`, the facts a client sends are stored but not drawn on the Map (CA-71) |

- A session (cookie) gets no `key` (CA-09).
- **A client ignores the keys and values it does not know** (G4, G5): every object of this answer may grow.
- `kairos-mem login` stores what this answer returns in `credential.json` (DC-17), never the token.

## 10. Expiry and errors

### Expiry and reconnection

- A 401 with `WWW-Authenticate: Bearer resource_metadata="<url>/.well-known/oauth-protected-resource[/mcp]", error="invalid_token"` means the token expired, was revoked, belongs to another instance, or its user was disabled. The client runs the flow again. Without a token, the header has no `error` (CA-28).
- The body of the 401 is the usual one of Kairos: `{"error": {"code": "unauthorized", "message": "Authentication required"}, "request_id": "…"}`.
- Losing access to a project gives 404 or 403 in that project on the next request (CA-11, CA-35), not a 401.
- The client warns **14 days before `key.expires_at`** (`kairos-mem doctor`). No message ever shows the token.

### Errors of `/oauth/token` (RFC 6749 §5.2, RFC 8628 §3.5, RFC 8707)

Body: `{"error": "<code>", "error_description": "…"}`, with `Cache-Control: no-store`.

| `error` | HTTP | When |
|---|---|---|
| `invalid_request` | 400 | A required parameter is missing, repeated or malformed |
| `invalid_client` | 401 | Unknown `client_id`, or a client that may not use this grant |
| `invalid_grant` | 400 | Unknown, used or expired code; wrong verifier; another client, `redirect_uri` or `resource` than the grant; `device_code` already used; the user lost a permission of the grant before the exchange |
| `invalid_target` | 400 | A `resource` that is not this instance |
| `authorization_pending` | 400 | Device flow: not approved yet |
| `slow_down` | 400 | Device flow: polled before the interval |
| `expired_token` | 400 | Device flow: the `device_code` is older than 600 s |
| `access_denied` | 400 | Device flow: the user declined |

`error_description` is for people: a client decides with `error` only.

### Rate limits

The IP limits of §8 answer 429 with `Retry-After` in whole seconds. A client waits at least that long and decides with the status and the header, not with the body.

## 11. Structural predicates

The facts that clients send use a closed, versioned list of structural predicates (CA-70). Version 1 is documented in [`docs/integration.md`](../integration.md#predicados-estructurales-versión-1), and `capabilities.features.fact_predicates` says which version the server knows. An unknown predicate is accepted as free text; only those on the list get their own style and filter on the Map.

## 12. Contract artifacts that `kairos-mem` vendors

`kairos-mem` copies these files from this repository into `vendor/kairos/`, recording the source commit and the sha256 of each file:

- `docs/contracts/kairos-mcp.json`;
- `docs/contracts/mcp-write-tools.json`;
- `docs/contracts/redaction-cases.json`;
- the golden events of `docs/contracts/fixtures/` (their first version comes from this repository; from K8-b on, the `kairos-mem` CI regenerates them and this repository vendors them back, D-P5);
- `scripts/kairos-it.py`: run with `--base-url`, `--credential-file` and `--project`; prints a JSON with each check and the final line `OK N comprobaciones`; runs against the release stack pinned by digest with `--embed-stub` (DC-17).

Neither repository runs the other's code in its CI.

## 13. Server version

The version of the server comes from `server/VERSION`. A client may compare it with `kairos-mem version --json`, for information only: compatibility is decided by this contract and by ignoring unknown fields, not by the version number.
