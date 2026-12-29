**English** · [Español](kairos-oauth-clients.es.md)

# Kairos OAuth clients contract

| | |
|---|---|
| **Status** | **stable** since server 0.7.0 (milestone H3 of the identity-oauth initiative). A change that breaks a client raises the version of the contract |
| **Contract version** | 1 |
| **Source** | [`design.md` DC-13](../roadmap/2026-12-16-identity-oauth/design.md), with CA-09, CA-15, CA-28 to CA-48, CA-70, CA-71 and CA-73 of [`spec.md`](../roadmap/2026-12-16-identity-oauth/spec.md) |
| **Examples** | [`kairos-oauth-clients.examples.json`](kairos-oauth-clients.examples.json) |
| **Test** | CA-48: `server/memory_platform/tests/test_oauth_contract_examples.py` compares every example with the answer of an isolated server |
| **Implementers** | `kairos-mem` (DC-17), the only first-party client. custom-agents 5.0.0 does not implement it (see «Clean cut») |
| **Related contracts** | CLI v1 (`contracts/cli/v1/`) and memory provider v1 (`contracts/memory/v1/README.md`), both published by [`daycry/kairos-mem`](https://github.com/daycry/kairos-mem), not by this repository |

This contract describes how a client of Kairos gets and uses an OAuth token. It is written for the only first-party client, `kairos-mem`. Third-party MCP clients (Claude Code, Codex, OpenCode) follow the same RFCs, but they register through CIMD or DCR (CA-30, CA-31), which this contract does not cover.

Every value in this document and in the examples is synthetic: `https://kairos.example.test` stands for the public URL of an instance (`MEMORY_PUBLIC_URL`), and no token, code or identifier belongs to a real deployment.

## Clean cut, no fallback

`kairos-mem`, from 1.0.0, only uses `mpo_` tokens obtained through the flows below and never falls back to an `mp_` key. The server keeps accepting `mp_` keys (CA-44).

**How custom-agents 5.x reaches Kairos** depends on the configuration of the project, not on whether `kairos-mem` is installed:

- **Without `read_key_file` or `write_key_file`**, everything goes through the CLI of `kairos-mem` (contract `cli` v1). If `kairos-mem` is missing or fails, custom-agents reports the error and never falls back to a key.
- **With either of those fields**, it keeps the earlier mode: it calls Kairos directly with the `mp_` key. It exists so that current configurations keep working, and this contract does not cover it. Removing the two fields is the manual move to the first mode.

**custom-agents never runs OAuth**, with or without `kairos-mem`: it has no `client_id`, no login and no token of its own. Version 5.0.0 uses three commands of the CLI v1: `version`, `status` and `call`. A later version will talk to a **memory provider**, and the rest of this section describes that agreement, which 5.0.0 does not include yet. The provider answers through a versioned contract agreed between `kairos-mem` and custom-agents (CA-81): save, search, context, status and candidates (with `ack`), plus the enricher extension. That contract is owned and published by the `kairos-mem` repository, in `contracts/memory/v1/README.md` (draft agreed at commit `0e3496a` of `daycry/kairos-mem`, or later); this document does not duplicate it. `kairos-mem` is the native provider; claude-mem is the alternative one, through an adapter on the custom-agents side, and it never reaches Kairos. Without a provider, custom-agents keeps working with its ledger and its curated canon, without session memory.

What this contract needs from that provider contract, and nothing else:

- **Local first (CA-78).** Logging in is optional. `kairos-mem` saves, searches and injects context on the user's disk without an account, and syncs with Kairos only after `kairos-mem login`. `logged_in: false` is a normal state of local-only memory, never an error, and the provider operations never return `expired`, `insufficient_scope`, `rejected` or `uncertain`: a sync problem shows in `status.sync` and in `kairos-mem doctor`, and does not block custom-agents.
- **What custom-agents sends to Kairos (CA-74).** custom-agents no longer sends sessions. Only the curated canon, the milestones and the relations of the ledger reach Kairos, always through the provider and with an idempotent `event_id`. The canon goes through `kairos-mem call publish_document` (CLI v1); milestones and relations go through `memory save`, which the provider translates to `facts` (§11) and `payload.category`.
- **Discovery and calls.** custom-agents finds `kairos-mem` as the CLI v1 says, negotiates with `kairos-mem version --json` (`contracts.memory: "1"`), and keeps using `kairos-mem status --json --root <dir>` (§9) and `kairos-mem call <tool> --json` for what only makes sense with Kairos. It never calls `kairos-mem token`, never calls `/v1/auth/me` and never reads the store where `kairos-mem` keeps its token. The token format and where it is stored are private to `kairos-mem`.
- **Who owns each contract.** The CLI contract (`contracts/cli/v1/`, `contract: "1"`) and the memory provider contract (`contracts/memory/v1/`) belong to the `kairos-mem` repository, not to this document.

> DC-13 said that custom-agents asks for the token with `kairos-mem token`, and that it runs OAuth itself with its own `client_id` when `kairos-mem` is missing. CA-73 (commit `b140fcb`) replaced the first with `status` and `call`, and the custom-agents session of 2026-12-16 dropped the second: custom-agents 5.0.0 does no OAuth at all. The agreement of 2026-12-17 (CA-81) then put a memory provider contract between custom-agents and `kairos-mem`, so in the version that adopts it the custom-agents adapter named `kairos` becomes the provider `kairos-mem`. This contract follows all three.

## 1. Discovery

| Request | Answer |
|---|---|
| `GET <url>/.well-known/oauth-authorization-server` | Authorization server metadata (RFC 8414): `issuer`, the endpoints, `response_types_supported: ["code"]`, `grant_types_supported` (authorization code and device code), `code_challenge_methods_supported: ["S256"]`, `token_endpoint_auth_methods_supported: ["none"]`, `scopes_supported: ["read", "write"]`, `authorization_response_iss_parameter_supported: true`, and `registration_endpoint` and `client_id_metadata_document_supported` depending on the configuration |
| `GET <url>/.well-known/oauth-protected-resource` | Protected resource metadata of `/v1` (RFC 9728): `resource: "<url>"`, `authorization_servers: ["<url>"]`, `scopes_supported: ["read", "write"]`, `bearer_methods_supported: ["header"]` |
| `GET <url>/.well-known/oauth-protected-resource/mcp` | The same for the MCP: `resource: "<url>/mcp"` |

- Every value derives from `MEMORY_PUBLIC_URL`, never from the `Host` header (CA-29). `issuer` is `<url>`.
- A client reads the endpoints from the metadata instead of building them. The paths in this document are the ones of DC-06.
- The metadata may carry more RFC fields than the ones listed here. A client ignores what it does not know.

## 2. Resource

- The `resource` parameter (RFC 8707) is `<url>` for a token used against `/v1` (the hooks and processes of `kairos-mem`, and `kairos-mem call`) and `<url>/mcp` for a token used by an MCP client. Both name the same Kairos, so a token of either is accepted in `/v1` and in `/mcp`: `kairos-mcp` forwards to `/v1`.
- **`<url>` is the canonical resource of Kairos.** `kairos-mem login` always asks for `resource=<url>`, the base of the server, never `<url>/mcp`. `<url>/mcp` is accepted as a second name of the same resource because the MCP authorization specification makes an MCP client name the endpoint it calls; the server treats both as this instance (DC-06).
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

- `kairos-mem` is the only first-party client. It is a constant of the server: it is not registered with DCR and has no `client_secret` (`token_endpoint_auth_method: none`).
- **`custom-agents` is not issued.** It is not a client of this server, and no `client_id=custom-agents` exists. `/oauth/authorize` with it shows the error page of an unknown client and does not redirect (example `authorize-custom-agents-refused`); `/oauth/device_authorization` and `/oauth/token` answer 401 `invalid_client` (examples `device-custom-agents-refused`, `token-custom-agents-refused`).
- **Loopback redirect URIs (RFC 8252 §7.3).** A loopback redirect URI matches a registered one when the scheme is `http`, the host is `127.0.0.1` or `[::1]` (`localhost` is also accepted, for third-party clients registered with it, although RFC 8252 §8.3 advises against it), and the path is **identical** to the registered one. **Only the port is free**, because the client picks it at run time. Any other path, scheme or host is an invalid redirect URI.
- **The registered path of `kairos-mem` is `/callback`.** Its redirect URIs are `http://127.0.0.1:<port>/callback` and `http://[::1]:<port>/callback`, with any port. `kairos-mem` uses `127.0.0.1` and falls back to `[::1]` only when it cannot listen on IPv4. `/callback/`, `/cb` or any other path is refused: an exact path keeps the code away from any other handler listening on the machine.
- The consent page shows the client name (`Kairos Mem`, or the name of a third-party client) and its redirect URI.

## 4. Loopback flow with PKCE (default)

1. `kairos-mem` opens a listener on `127.0.0.1` with a free port, at the path `/callback` (§3), and creates a random `state` and a PKCE verifier (RFC 7636, 43 to 128 characters).
2. It opens the browser on:

   ```
   GET <url>/oauth/authorize?response_type=code&client_id=kairos-mem&redirect_uri=http://127.0.0.1:<port>/callback
       &code_challenge=<BASE64URL(SHA256(verifier))>&code_challenge_method=S256&state=<random>&scope=read%20write&resource=<url>
   ```

3. The server checks the parameters and redirects (302) to the consent page of the portal, `<url>/app/connect?request=<id>`. The user signs in with Google if there is no session, and approves the consent (CA-34): level, projects and validity. The pending grant lives 10 min.
4. The browser comes back to `http://127.0.0.1:<port>/callback?code=<code>&state=<state>&iss=<url>`. The client checks that `state` is its own and that `iss` is exactly `<url>`; otherwise it discards the answer.
5. It exchanges the code:

   ```
   POST <url>/oauth/token
   Content-Type: application/x-www-form-urlencoded

   grant_type=authorization_code&code=<code>&redirect_uri=http://127.0.0.1:<port>/callback&client_id=kairos-mem&code_verifier=<verifier>&resource=<url>
   ```

Rules of the server (CA-33):

- `code_challenge_method=plain`, a missing challenge, or a missing or foreign `resource` are refused at the authorization. With a valid `redirect_uri`, the error goes back to it with `state` and `iss`; with an invalid one or an unknown client, the server answers 400 with an error page and no `Location`: it does not redirect.
- The code is single use and lives 60 s. A second exchange answers `invalid_grant` and revokes the token issued with the first one.
- A wrong verifier, another client, another `redirect_uri` or another `resource` answer `invalid_grant`. They neither spend the code nor revoke anything: only a second exchange with everything right does. `<url>` and `<url>/mcp` are the same `resource` here, and the token keeps the one of the authorization.
- If the user declines, the browser comes back with `error=access_denied`, `error_description`, `state` and `iss` (RFC 6749 §4.1.2.1).
- `state` is required: 1 to 1,024 printable ASCII characters. `scope` has at most 256, and the server ignores the ones it does not know. A parameter without a value counts as missing, and a repeated one gets the error page.
- `resource` may end with one `/`. A client that registered itself (DCR) with an `https` return address always gets the error page instead of an error in its address.

### Consent of the user

The portal shows the request and answers for the user. Both routes need a session: any Bearer token gets 403, whoever owns it. They are in the [OpenAPI](memory-platform.openapi.json) with every field.

`GET /v1/oauth/requests/{request_id}` answers 200:

```json
{
  "id": "synthetic-request-0001",
  "flow": "code",
  "client": {"name": "Kairos Mem", "kind": "first_party", "host": null},
  "redirect_uri": "http://127.0.0.1:53682/callback",
  "level": "read_write",
  "projects": [{"id": "demo", "title": "Demo", "levels": ["read", "write", "read_write"]}],
  "ttl_days": [90, 180, 365],
  "default_ttl_days": 90,
  "account": "lucia",
  "expires_at": "2026-01-01T00:10:00Z"
}
```

- `client.name` is what the application says of itself, or `null`. `client.kind` says how far to trust it: `first_party` (`kairos-mem`; its identifier is public, so any program can use it), `cimd` (`host` publishes its document) or `dcr` (nobody checked it).
- `projects` only has the ones where the user can give something, with the levels it can give in each. It may be empty. `level` is what the application asks for.

`POST /v1/oauth/requests/{request_id}/decision` needs the origin and the CSRF token of the session:

```json
{"approve": true, "project_ids": ["demo"], "level": "read", "ttl_days": 90}
```

To refuse, `{"approve": false}` is enough. It answers 200 with `{"status": "approved", "redirect_to": "http://127.0.0.1:53682/callback?code=…&state=…&iss=…"}`, or with `"status": "denied"` and the address with `error=access_denied`. The browser goes there at once. `redirect_to` is `null` in the device flow. It is also `null` when the user refuses an application that the server no longer knows or allows: the request is closed and the browser goes nowhere. Refusing downloads nothing, so it works also while the document of the application cannot be read.

| Status | `error.code` | When |
|---|---|---|
| 401 | `unauthorized` | There is no session |
| 403 | `forbidden` | The credential is not a session, the origin or the CSRF token is wrong, or the user cannot give that level in one of the projects. The request is still pending |
| 404 | `not_found` | The request does not exist, expired (10 min) or was already decided, or the user approves an application that is no longer allowed. The application has to start again. Also for the request of a device whose code this user was not the last one to write (section 5) |
| 422 | `invalid_request` | The body is wrong: something is missing to approve, a project is repeated, or `ttl_days` is not 90, 180 or 365 |
| 429 | `rate_limited`, `quota_exceeded` | As in the rest of `/v1`, with `Retry-After` |
| 503 | `temporarily_unavailable` | Only when approving: the document of the application cannot be downloaded now, with `Retry-After`. The request is still pending |

## 5. Device flow (`--device`, RFC 8628)

For a client without a browser on the same machine. Only `kairos-mem` may use it: any other client, also one of DCR or CIMD, gets 401 `invalid_client` here and when it polls, and a registration that asks only for this grant is `invalid_client_metadata`. With a browser, an application that nobody checked can only get its answer on the computer of the user or on an allowed host; with a device, the token would go to any machine.

1. Request:

   ```
   POST <url>/oauth/device_authorization
   Content-Type: application/x-www-form-urlencoded

   client_id=kairos-mem&scope=read%20write&resource=<url>
   ```

2. Answer: `{device_code, user_code, verification_uri, verification_uri_complete, expires_in: 600, interval: 5}`. `user_code` has the form `XXXX-XXXX`, with 8 letters of `BCDFGHJKLMNPQRSTVWXZ`: no vowels or ambiguous characters (CA-40). When the user writes it, small letters, spaces and hyphens do not matter. `verification_uri` is `<url>/app/device`, and `verification_uri_complete` adds `?user_code=<user_code>`.
3. The client shows `verification_uri` and `user_code` (or `verification_uri_complete`). The user signs in with Google, types the code and approves the same consent as in the loopback flow. With `verification_uri_complete` the code is already in the field, but nothing is sent until the user presses the button. The approval page warns to approve only a code the person started, and shows the client name and the code, to compare it with the one of the client (CA-41).
4. The client polls. A `resource` here is optional; one that is not this instance is `invalid_grant`:

   ```
   POST <url>/oauth/token
   Content-Type: application/x-www-form-urlencoded

   grant_type=urn:ietf:params:oauth:grant-type:device_code&device_code=<device_code>&client_id=kairos-mem
   ```

   | Answer | Meaning | What the client does |
   |---|---|---|
   | 200 with the token | Approved | Stores it; stops polling |
   | 400 `authorization_pending` | Not approved yet | Waits `interval` seconds and polls again |
   | 400 `slow_down` | It polled before the interval | Adds 5 s to its interval for this and every later poll (RFC 8628 §3.5). The server does the same, up to 30 s |
   | 400 `expired_token` | 600 s have passed without an answer, or 60 s since the user approved | Stops; starts again from step 1 |
   | 400 `access_denied` | The user declined | Stops |
   | 400 `invalid_grant` | The `device_code` was already used, is unknown or is of another client, or the user lost a permission after approving | Stops |
   | 429 `rate_limited`, 503 | The limit of the IP, or the server cannot answer now | Waits what `Retry-After` says and polls again |

- The `device_code` is single use (CA-41). A poll after the one that gave the token revokes that token, because somebody else has the code. A client whose answer was lost starts again from step 1.
- Once approved, the next poll gets the token, also if it comes before the interval. The client has 60 s to ask.
- The server remembers a request that ended for 10 min more. After that, its `device_code` is unknown: `invalid_grant`.
- After five wrong user codes in 15 min, the user that typed them gets 429 in all its sessions, also with a good code (CA-41).

The portal sends the code to `POST /v1/oauth/device/verify`, with the session, its origin and its CSRF token: `{"user_code": "BCDF-GHJK"}`. It answers 200 with `{"request_id": "…"}`, for the consent of section 4. From then on, only that user sees the request and decides it; if another user writes the code later, the request becomes theirs.

| Status | `error.code` | When |
|---|---|---|
| 401 | `unauthorized` | There is no session |
| 403 | `forbidden` | The credential is not a session, or the origin or the CSRF token is wrong |
| 404 | `not_found` | No request waits with this code. The answer is the same for a code that is malformed, unknown, expired or already answered; the malformed one does not count as an attempt |
| 429 | `too_many_codes` | Five wrong codes in 15 min, with `Retry-After`. It stops nothing else of the user |
| 429 | `rate_limited`, `quota_exceeded` | As in the rest of `/v1`, with `Retry-After` |

## 6. Token

```json
{"access_token": "mpo_…", "token_type": "Bearer", "expires_in": 7776000, "scope": "read write"}
```

- There is no `refresh_token`. When the token expires or is revoked, the client runs the flow again.
- Validity: **90, 180 or 365 days**, chosen by the user in the consent (90 is preselected). `expires_in` is in seconds: 7 776 000, 15 552 000 or 31 536 000.
- The server stores only a hash of the token, with `kind=oauth`, `client_id`, `resource`, projects, permissions and `expires_at` (CA-35). The token never appears in `/v1/auth/me`, in a list, in an event or in a log.
- The token goes in `Authorization: Bearer <token>`. It goes through the same resolver, rate limits, quotas and audit as a key.
- `POST <url>/oauth/revoke` (RFC 7009) with `token` and `client_id` revokes a token of that client. It answers 200 with `{}` even for an unknown token, one of another client or a request without a token. Only a limit (429) or a failure (503) answers anything else. The next request with the revoked token gets 401 (CA-37).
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

- The user may approve a lower level than the one asked for. The token then carries the approved level, and `scope` in the token answer says which: a client that asked for `read write` and got `scope: "read"` holds a read-only token (example `token-scope-reduced`). The client decides with the answer, never with what it asked for.
- A request without `scope` preselects Lectura. No scope ever gives `admin`, and no token creates projects (CA-10) or keys (CA-42).
- The consent starts with no project selected, and only offers projects where the user has every permission of the level (CA-34). The token carries only the projects and the level the user chose.
- The `scope` of the token answer is the granted OAuth scope; `key.scopes` in `/v1/auth/me` is the list of permissions it maps to.
- Each user holds at most two tokens on a machine, for one Kairos, and they belong to two different clients:
  - **the token of `kairos-mem`**, from `kairos-mem login`, with `resource=<url>`. It is the only token of `kairos-mem` and serves its hooks, its outbox, its processes and `kairos-mem call`. It asks for `read write`, because syncing is capturing (it uploads local memory through the outbox) and, when the user curates, it also needs the permissions of §7 «Memory curation». A user who never logs in keeps memory in local only (CA-78) and has no token at all;
  - **the MCP token**, which the MCP client (Claude Code, Codex, OpenCode) gets itself with its own OAuth, as a third-party client. `kairos-mem` registers the MCP without a header and never hands it its token (DC-17).
- **custom-agents has no token.** Its `/setup` does not run OAuth: it asks the memory provider for its state, checks the login with `kairos-mem status` and reaches Kairos through the provider and `kairos-mem call`, which use the token of `kairos-mem`. With claude-mem as provider there is no Kairos token at all.
- **Memory curation (CA-80).** Validating or correcting an observation, replacing what is obsolete and forgetting it, done from `kairos-mem`, ask Kairos for `validate` (to change `validation_status`) and for the permission that covers deleting in the project, which the user must hold and approve in the consent. Today that is `write`, because a delete is an event of type `delete`; if CA-80 adds a separate delete permission, this table and the consent will list it. A token approved with a lower level gets 403 on those calls, and the answer is exit 6 `insufficient_scope` (§10). Promoting a candidate to the canon is not a Kairos action: only `knowledge-curator` writes `docs/knowledge/approved/`.
- **There is exactly one login: `kairos-mem login`.** No other plugin, hook or process implements a second login, a second `client_id` or a copy of the token; one that needs Kairos outside the MCP goes through `kairos-mem call`.

## 8. Endpoints

| Method and path | Auth | Purpose | Limit per IP (DC-15) |
|---|---|---|---|
| `GET /.well-known/oauth-authorization-server` | none | Metadata (RFC 8414) | — |
| `GET /.well-known/oauth-protected-resource` | none | Resource metadata of `/v1` (RFC 9728) | — |
| `GET /.well-known/oauth-protected-resource/mcp` | none | Resource metadata of the MCP | — |
| `GET /oauth/authorize` | none (the consent page `/app/connect` needs a session) | Authorization; redirects to the consent | 30/min |
| `POST /oauth/device_authorization` | none | Starts the device flow | 30/min |
| `GET /app/device` (`verification_uri`) | browser session (Google) | The user types and approves the code | 5 wrong codes in 15 min per user: 429 |
| `POST /oauth/token` | none (public client) | Code and device code exchange | 60/min; the polls of a device apart, 300/min |
| `POST /oauth/revoke` | none (public client) | Revocation (RFC 7009) | 60/min |
| `POST /oauth/register` (`registration_endpoint`, only if DCR is on) | none | DCR (RFC 7591), for third-party clients only | 30/h |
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
| `capabilities.features.usage`, `.review`, `.trash`, `.search_dates`, `.search_highlight`, `.observation_state`, `.tool_profiles` | What this server offers besides: absent in an older one. What each one means is in [`docs/integration.md`](../integration.md) |

- A session (cookie) gets no `key` (CA-09).
- **A client ignores the keys and values it does not know** (G4, G5): every object of this answer may grow.
- `kairos-mem` keeps this answer, and the token, in its private store; neither is an interface.
- **custom-agents does not call `/v1/auth/me`.** What it needs reaches it through `kairos-mem status --json --root <dir>` (CA-73), which `kairos-mem` fills from this answer for the project linked to `<dir>`:
  - `permissions`: `capabilities.projects.<id>.permissions` of that project;
  - `features`: `server_extraction`, `fact_predicates` (from `capabilities.features.fact_predicates`) and `temporal_projection` (from `capabilities.features.projects.<id>.temporal_projection`);
  - `kind` and `expires_at`: `key.kind` and `key.expires_at`;
  - `checked_at`: when `kairos-mem` last read this answer.

  The exact shape of `status` belongs to the CLI contract of `kairos-mem` (`contracts/cli/v1/`), not to this document.

## 10. Expiry and errors

### Expiry and reconnection

- A 401 with `WWW-Authenticate: Bearer resource_metadata="<url>/.well-known/oauth-protected-resource[/mcp]", error="invalid_token"` means the token expired, was revoked, belongs to another instance, or its user was disabled. The client runs the flow again. Without a token, the header has no `error` (CA-28).
- The body of the 401 is the usual one of Kairos: `{"error": {"code": "unauthorized", "message": "Authentication required"}, "request_id": "…"}`.
- **Losing access to a project** is not a 401: the token stays valid for its other projects. The next request in that project gets (CA-11, CA-35):
  - **404** `not_found` when the project is not in `key.project_ids` of the token, or when the user no longer holds any permission in it (access removed, project transferred or deleted). The 404 does not tell an unknown project from one the credential may not see;
  - **403** `forbidden` when the user still holds some permission in the project but not the one the request needs (the level was lowered, for example from Lectura y escritura to Lectura).
- **A 404 or a 403 of that kind is a permanent rejection of that send, not a transient failure**: `kairos-mem` ends with exit 7 (`rejected`, CA-73), not exit 5 (`transient`), and does not retry it, because the same request gets the same answer until someone shares the project again. Running the login again does not change it, unless the project was shared again and approved in a new consent. **What the queue already holds for that project is kept in local and never deleted**: the entries stay in the local store (CA-78), searchable and injected as context as before, and the client marks them rejected for the server instead of dropping them. They go up again only if access to the project returns. A 403 with `cf-ray` and a Cloudflare 1xxx body is the proxy (§8), not this case.
- **403 `capture_disabled`** means the project policy has disabled capture. Pause capture until the policy changes. The internal MCP and `kairos-mcp` append `[code=capture_disabled]` to the tool error. A new login cannot enable capture.
- **A 403 for lack of a permission of the token** (`key.scopes` does not include what the request needs, for example a token approved with Lectura used to write or to validate) is **not** the case above: it is exit 6 `insufficient_scope`, and a new login with «Lectura y escritura» (`kairos-mem login --scope write`) solves it. The client tells the two 403 apart with the permissions it already has (`key.scopes` and `capabilities.projects.<id>.permissions` of `/v1/auth/me`), never with the body text.
- **Without a valid token, `kairos-mem` goes on in local.** An expired or revoked token (401, exit 3 `expired`), or no token at all (exit 2 `not_logged_in`), stops the sync, not the memory: hooks keep capturing, search and context keep working on the local store, and the queue keeps everything pending until the next `kairos-mem login`. The login is optional and `logged_in: false` is a normal state (CA-78), not an error to show to the user.
- The client warns **14 days before `key.expires_at`** (`kairos-mem doctor`). No message ever shows the token.

### Errors of `/oauth/token` (RFC 6749 §5.2, RFC 8628 §3.5, RFC 8707)

Body: `{"error": "<code>", "error_description": "…"}`, with `Cache-Control: no-store`.

| `error` | HTTP | When |
|---|---|---|
| `invalid_request` | 400 | A required parameter is missing, repeated or malformed |
| `invalid_client` | 401 | Unknown `client_id`, or a client that may not use this grant |
| `invalid_grant` | 400 | Unknown, used or expired code; wrong verifier; another client, `redirect_uri` or `resource` than the grant (also one that is not this instance); `device_code` already used; the user lost a permission of the grant before the exchange |
| `unsupported_grant_type` | 400 | Another `grant_type`, such as `refresh_token`: there is none |
| `authorization_pending` | 400 | Device flow: not approved yet |
| `slow_down` | 400 | Device flow: polled before the interval |
| `expired_token` | 400 | Device flow: 600 s passed without an answer, or 60 s since the approval |
| `access_denied` | 400 | Device flow: the user declined |

The whole of `/oauth/` answers its errors in this form, also `rate_limited` (429), `body_too_large` (413), and `store_busy`, `store_timeout` or `service_unavailable` (503). A 503 says nothing about the code: the client may try again within its 60 s.

`error_description` is for people: a client decides with `error` only.

### Rate limits

The IP limits of §8 answer 429 with `Retry-After` in whole seconds. A client waits at least that long and decides with the status and the header, not with the body.

## 11. Structural predicates

The facts that clients send use a closed, versioned list of structural predicates (CA-70). Version 1 is documented in [`docs/integration.md`](../integration.md#structural-predicates-version-1), and `capabilities.features.fact_predicates` says which version the server knows. An unknown predicate is accepted as free text; only those on the list get their own style and filter on the Map.

**Versions.** A client sends only the predicates of the version it knows, even if the server announces a higher one. If the server announces a lower one, the client sends them all the same: the ones the server does not know are stored as free text. There is no negotiation.

## 12. Contract artifacts that `kairos-mem` vendors

The vendoring chain is **Kairos → `kairos-mem` → custom-agents**. `kairos-mem` copies these files from this repository into `vendor/kairos/`. Its `SOURCE.json` records the source commit, the sha256 of each file and the digest of the GHCR images its tests run against:

- `docs/contracts/kairos-mcp.json`;
- `docs/contracts/mcp-write-tools.json` and `docs/contracts/mcp-tool-permissions.json`;
- `docs/contracts/redaction-cases.json` (custom-agents does not receive it through `kairos-mem`: see below);
- `docs/contracts/privacy-budget-cases.json`;
- `mcp/tests/limit-messages.json` (it can be copied from there; `kairos-mem` 1.14.1 does not copy it);
- this contract, `docs/contracts/kairos-oauth-clients.md`, and its `docs/contracts/kairos-oauth-clients.examples.json`;
- the schemas `docs/contracts/observation.v1.schema.json`, `docs/contracts/session-summary.v1.schema.json` and `docs/contracts/session-journal.v1.schema.json`;
- the golden events of `docs/contracts/fixtures/` (their first version comes from this repository; from K8-b on, the `kairos-mem` CI regenerates them and this repository vendors them back, D-P5);
- `scripts/kairos-it.py`: run with `--base-url`, `--credential-file` and `--project`; prints a JSON with each check and the final line `OK N comprobaciones`; runs against the release stack pinned by digest with `--embed-stub` (DC-17).

custom-agents vendors what it needs from `kairos-mem` (the CLI contract `contracts/cli/v1/` and the memory contract `contracts/memory/v1/`), with its own record of source commit and hashes. Neither repository runs the other's code in its CI.

**The exception is `redaction-cases.json`.** custom-agents redacts secrets outside the memory too (CA-81), with its own redaction, so it must pass the same corpus even when `kairos-mem` is not installed. It therefore vendors `docs/contracts/redaction-cases.json` **directly from this repository**, with its own record of source commit and sha256, and does not read it from the `vendor/kairos/` of `kairos-mem`. Both plugins pass the same corpus, from the same source, and a change in the corpus reaches each of them by its own vendoring.

## 13. Server version

The version of the server comes from `server/VERSION`. A client may compare it with `kairos-mem version --json`, for information only: compatibility is decided by this contract and by ignoring unknown fields, not by the version number.
