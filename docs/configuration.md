**English** · [Español](configuration.es.md)

# Kairos configuration

There are two ways to run the server, and each one is configured in its own way:

- The **quick package** (Docker or Portainer) works with its defaults. You only need to read [its variables](#variables-of-the-quick-package) and the [connection with Google](#google-setup-in-memory-api).
- The **advanced deployment** uses the Compose file of the repository and the `MEMORY_*` variables. The rest of the page is about it.

The configuration of the server, the policy of each project and the configuration of a client are different things. Changing one does not change the others.

The portal is in Spanish. This page writes its labels as they appear, with a translation the first time.

## Variables of the quick package

You can start with the defaults. If you need changes, create a `.env` file next to `kairos-compose.yaml`. In the offline package you can copy `variables.env` to `.env` next to `compose.yaml`. In Portainer use the variables of the stack.

| Variable | Initial value | When to change it |
|---|---|---|
| `KAIROS_BIND` | `127.0.0.1` | If the HTTPS proxy connects from another machine, choose a private IP that it can reach |
| `KAIROS_PORT` | `5173` | When the port is taken |
| `KAIROS_NET` | `10.245.238` | If the networks ending in `.0/29` and `.8/29` overlap another network |
| `KAIROS_EMBED_THREADS` | `2` | To set the CPU of the search, between 1 and 32 threads |
| `KAIROS_TRUSTED_PROXIES` | `<KAIROS_NET>.2/32,<KAIROS_NET>.9/32` | Only if your proxy arrives from another address and you want to record the real IP of the client. It follows the rules of [`MEMORY_TRUSTED_PROXIES`](#proxies-and-portal-networks) |

`MEMORY_OAUTH_DCR`, `MEMORY_OAUTH_REDIRECT_HOSTS` and `MEMORY_OAUTH_CIMD_HOSTS` also work here, as in the advanced deployment: see [OAuth applications](#oauth-applications).

So do those of sessions, deadlines, jobs, database connections, the archive, the clean-up of vectors and the memory of equal searches. The [guide of the package](../packaging/standalone/README.md#optional-variables) lists them, and [Process options](#process-options) explains them.

Decide the final address before the first setup: the wizard saves the origin you open the browser with, and changing the port or the domain later stops people from signing in until you run [`configure-google`](../packaging/standalone/README.md#change-the-client-the-e-mail-or-the-address) with the new address.

### Choose the provider

Search uses the Multilingual E5 Small model on the CPU and needs no provider. Leave **Generación de texto** (Text generation) off to work only with retrieval. If you turn on answers or extraction, both share the model you choose.

| Option | What to enter |
|---|---|
| Compatible server | Base URL with the API path, for example `http://host.docker.internal:8080/v1`, and the model ID. If you use a key, it requires HTTPS |
| OpenAI | API key, and a model that supports Chat Completions and JSON schemas |
| Anthropic | API key, and a Claude model with tool use |
| OpenCode Cloud | Console key, and a paid ID without a prefix that supports Chat Completions and `json_schema` |

Answers send the question and the selected sources to the provider. Extraction sends it the text of the capture. The setup makes no paid call, so it checks neither credit nor compatibility: try the first answer with sample data. The key stays in the private volume `provider`, without application encryption.

## Configuration of the advanced deployment

The server is `memory-api` and `memory-worker`; [kairos-mcp](#kairos-mcp) (`memory-mcp`) has its own minimal configuration. Everything is declared in `docker-compose.yml` and adjusted with `.env`.

### Files that are kept

| File | Use | Published in Git? |
|---|---|---|
| `docker-compose.yml` | The only definition of services, networks, volumes and secrets of the distribution | Yes |
| `.env.example` | Template without credentials for an installation | Yes |
| `.env` | Preferences of this installation | No |
| `.private/memory-platform.env` | Private, generated reference to the secrets directory; the deployment uses it | No |
| External secrets directory | PostgreSQL password, DSN and secret of the Google client | No |

Set `MEMORY_SECRETS_DIR` before you use Docker Compose, for `docker compose config` too. Choose a private directory outside the repository and outside synchronised folders. The deployment resolves links and refuses an unsafe place with `secrets_dir_unsafe` before it starts. It recognises OneDrive, Dropbox, Google Drive (My Drive and shared drives too) and iCloud Drive, by their names and by the settings of those applications on the machine.

The script reads `.env` and then `.private/memory-platform.env`. If the secrets directory is already set, another path in `--secret-dir` is refused: credentials are not replaced. Deleting the code folder is no reason to delete volumes or secrets.

### Access from the portal

The [identity guide](identity.md) explains how to manage people, projects and keys. The portal gets the available actions and the permissions you can delegate from `GET /v1/auth/me`. To configure a key in an external client, use the origin that **Proyecto → Conectar agente** (Project → Connect an agent) copies. The web entry sends `/mcp/` to kairos-mcp and `/v1/` to the API.

<a id="configuración-de-google-en-memory-api"></a>

## Google setup in `memory-api`

People only sign in with Google. In the quick package you give these data during the installation; follow [Install the server](server-install.md). In the advanced deployment they are variables of `memory-api`:

| Variable | Default | Use |
|---|---|---|
| `MEMORY_PUBLIC_URL` | Empty | Fixed public origin, for example `https://kairos.example.com`. `localhost` and `127.0.0.1` are declared with HTTP; any other name, with HTTPS. It can include a port. A final slash and the usual port of the scheme (`:443` with HTTPS, `:80` with HTTP) are removed. Credentials, paths, queries and fragments are refused. The [OAuth metadata](#oauth-metadata) is built from it |
| `MEMORY_OIDC_GOOGLE_CLIENT_ID` | Empty | Public identifier of the Google web client, for example `123-abc.apps.googleusercontent.com` (made up) |
| `MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE` | No path outside Compose | Compose sets `/run/secrets/memory_google_client_secret`, only in the API. It is the path inside the container |
| `MEMORY_OIDC_ALLOWED_DOMAINS` | Empty | Google Workspace domains that may enter, separated by commas, for example `example.com`. They are compared with the domain (`hd`) that Google declares, exactly and without subdomains. A Gmail account has no domain, so it stays out. Empty: no restriction. An invalid value stops the start |

Put `MEMORY_PUBLIC_URL` and `MEMORY_OIDC_GOOGLE_CLIENT_ID` in `.env`. In the Google console, register that origin plus `/oauth/google/callback` as the redirect URI, for example `https://kairos.example.com/oauth/google/callback`. An invalid URL stops the start with an error that names the variable.

The sign-in always ends at `MEMORY_PUBLIC_URL`, so that origin must also be in `MEMORY_ALLOWED_ORIGINS`. If somebody opens the portal at another allowed host (for example `localhost` when the public URL uses `127.0.0.1`), the button takes them to the public URL and they press it again there.

**The secret goes in a file.** Save it in `google_client_secret` inside `MEMORY_SECRETS_DIR`: only the value, in one line of UTF-8 text without BOM. Use a secret manager or a private editor: do not paste it in commands, environment variables or Compose files. If the file is missing, `deploy-memory.py` and `memory-admin.py prepare` create an empty one; if it exists, they keep its value. To set it later or rotate it, replace the file and deploy the API again.

**Permissions.** On Linux use a directory that only its owner can open (`0700`). With the secret in place, the deployment stops if it is not; with an empty file it only warns. The deployment leaves the file read-only (`0444`) so that the user of the container (UID 10001) can read it. On Windows restrict the ACL of the directory to its owner and allow access to Docker Desktop.

**Without Google nobody enters the portal.** The API still starts, but if the origin, the identifier or a valid secret is missing, **Entrar con Google** (Sign in with Google) answers 503 `oidc_not_configured`. Open sessions last until they expire, and API keys keep working.

**Way out to the Internet.** `memory-api` does not go out directly: it talks to Google through `memory-egress`, a proxy that only accepts `accounts.google.com`, `oauth2.googleapis.com` and `www.googleapis.com`, plus the hosts you add with `MEMORY_OAUTH_CIMD_HOSTS` and `MEMORY_ALERT_WEBHOOK_HOST`. Compose sets it up by itself; see [operations](operations-access.md#way-out-to-google).

### OAuth metadata

An OAuth client finds out where to sign in from three public documents, which need no credential: `/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp` and `/.well-known/oauth-authorization-server`. Every address in them comes from `MEMORY_PUBLIC_URL`, never from the request. While it is empty, the three answer 404. Any other path of `/.well-known/` is a 404 too.

Every 401 of `/v1` and `/mcp/` carries the header `WWW-Authenticate: Bearer resource_metadata="…"`, which sends the client to those documents, and adds `error="invalid_token"` when a token came. The body does not change. Without `MEMORY_PUBLIC_URL` the header names no document.

A token issued by OAuth (`mpo_`) is only valid at the address it was issued for: `MEMORY_PUBLIC_URL` or that address plus `/mcp`. Anywhere else it is an unknown token. If you change the address, every application has to connect again. CI tokens and `mp_` keys do not depend on it.

### OAuth applications

An application needs an identifier before it asks a user for access. `kairos-mem` has a fixed one. The others register themselves at `POST /oauth/register` (RFC 7591), without a credential, or use the address of a document that they publish (CIMD). Neither gives any access.

| Variable | Default | Use |
|---|---|---|
| `MEMORY_OAUTH_DCR` | `1` | `0` closes the registration: the route answers 404 and the metadata do not announce it. The applications already registered stay |
| `MEMORY_OAUTH_CIMD_HOSTS` | Empty | Hosts whose documents the server may download, separated by commas and with exact names. Empty: none, and the metadata say so. An invalid value stops the start |
| `MEMORY_OAUTH_REDIRECT_HOSTS` | Empty | Hosts that an application may send the browser back to, separated by commas, for example `app.example.com`. Exact names, with HTTPS on its usual port. Empty: only the computer of the user (`http://127.0.0.1`, `http://[::1]` and `http://localhost`, any port). An invalid value stops the start |

- **What is accepted.** Only public applications (`token_endpoint_auth_method: none`), up to 10 return addresses (2,048 characters in total, and none with `code`, `state`, `iss` or `error` in its query) and a name of up to 120 characters, with a letter or a digit and without invisible characters. The rest gets 400 `invalid_redirect_uri` or `invalid_client_metadata`. Of the `grant_types`, the server keeps the ones it gives and ignores the rest, such as `refresh_token`.
- **Cursor.** According to its documentation, it registers two return addresses at once: one on the computer of the user and `https://www.cursor.com/agents/mcp/oauth/callback`. The server refuses the whole registration (400 `invalid_redirect_uri`) if one of them is not allowed, so Cursor needs `MEMORY_OAUTH_REDIRECT_HOSTS=www.cursor.com`. With that host, any application that registers itself can ask to return to that site; the page of the portal shows where it goes back to. Tested with a registration like that one, not with a real Cursor.
- **Limits.** 30 registrations per hour and IP; 30 sign-ins (`/oauth/authorize`), 60 exchanges (`/oauth/token`), 60 revocations (`/oauth/revoke`) and 30 codes for a [computer without a browser](identity.md#5-add-an-integration) (`/oauth/device_authorization`) per minute and IP; then 429 with `Retry-After`. While it waits, that computer asks at `/oauth/token` with a limit of its own, 300 per minute and IP. A user that writes five wrong codes in 15 minutes gets 429 `too_many_codes` for the next ones, and nothing else of it stops. OpenCode spends two registrations per sign-in. The server downloads at most 5 documents per minute for each IP, and 30 in total.
- **Cleaning.** The ones that never got a token are deleted after 30 days, by [`prune-tables`](operations-tuning.md) and, 20 at a time, by each new registration. There may be 100 of those for each IP and 10,000 in total. When there is no room, a new registration takes the place of the oldest one that has more than a day and no sign-in in course; without one, it gets 429 (the IP) or 503 (the total), with `Retry-After`. `prune-tables` does not make room before the 30 days. `kairos-mem`, the documents and the applications already in use go on working.
- **Documents (CIMD).** The server downloads `https://<host>/<path>` only if the host is on the list, through [`memory-egress`](operations-access.md#way-out-to-google), which refuses private addresses. It follows no redirects and takes at most 5 KB and 5 seconds. The `client_id` of the document must be its own address. The copy lasts as long as its host says, between 5 minutes and 24 hours. A document that is not valid, or that its host says it no longer has (404 or 410), leaves its application out. While a document cannot be downloaded (its host does not answer or gives any other answer, such as the 403 of a firewall, or the limit is spent), an expired copy is good until 24 hours after its download; without one, the user sees that Kairos cannot answer now.
- **Before you fill in `MEMORY_OAUTH_CIMD_HOSTS`.** The announcement is for everyone: Claude Code and Codex then use their document, and the one whose host is missing stays out. Put the hosts of both, `claude.ai,chatgpt.com`, and leave `MEMORY_OAUTH_DCR` on for OpenCode, which only registers. With only one of the two, the server writes the warning `oauth_cimd_host_missing` in its log when it starts, with the missing host in `code`.
- **If you empty `MEMORY_OAUTH_CIMD_HOSTS` after using it.** Claude Code goes on using the identifier it had, and does not get in when it has to sign in again. Each user has to sign out of the Kairos MCP server in Claude Code and sign in again: it then registers itself, if `MEMORY_OAUTH_DCR` is on.
- **The token.** The user chooses the projects, the level and 90, 180 or 365 days. There is no refresh token: when it expires, the application asks again. The code that the browser takes back is good once, for 60 seconds; if somebody uses it a second time, the token stops. The application can end its own token at `/oauth/revoke`, and the user can revoke it like a key.
- **If an application shows «Kairos does not know this application».** Its registration was deleted, or `MEMORY_OAUTH_CIMD_HOSTS` was emptied. Sign out of the Kairos MCP server in that program and connect it again: it registers itself once more.
- **If it shows «Kairos does not accept this application on this server».** The host of its document is not in `MEMORY_OAUTH_CIMD_HOSTS`. Connecting again changes nothing: whoever runs the server has to add the host.

## Options in `.env`

These are the options people change most. Compose reads them from `.env`: after a change, deploy the services again; reloading the browser is not enough.

| Variable | Default | Meaning |
|---|---|---|
| `MEMORY_SECRETS_DIR` | Required, for example `C:/docker-secrets/knowledge-memory` | External folder of secrets. On Linux, a path of the server |
| `MEMORY_ALLOWED_ORIGINS` | `http://127.0.0.1:5173,http://localhost:5173` | Exact origins separated by commas, without paths or a final slash |
| `MEMORY_COOKIE_SECURE` | `0` | Set `1` with HTTPS. A remote origin requires HTTPS and this value. The session cookie is then called `__Host-memory_session`; without it, `memory_session` |
| `MEMORY_EMBEDDING_MODEL` | `nomic-embed-text` | Embeddings model. Its vectors must be compatible with the existing indexes |
| `OLLAMA_UPSTREAM` | `host.docker.internal:11434` | The `host:port` that the internal Ollama proxy connects to |
| `OLLAMA_ALLOW_CHAT` | `0` | With `0`, the proxy only lets `/api/embed` and `/api/version` through; the rest gets 403. With `1`, `/api/chat` too |
| `MEMORY_LLM_MODEL` | No value | Language model for extraction and generated answers |
| `MEMORY_EXTRACT_ENABLED` | `0` | Extraction of learnings in the server (`0` or `1`) |
| `MEMORY_CORPUS_ANSWER` | `off` | Generated answers over a corpus (`on` or `off`) |
| `MEMORY_MOUNT_MCP` | `1` | The [deprecated internal MCP](integration.md#the-internal-mcp-deprecated-removed-in-100) of `memory-api`. Deprecated since 0.4.0, it will be removed in 1.0.0. With `0` it is not mounted and `/mcp` of the API answers 404. It does not affect `/mcp/` of the portal, which kairos-mcp serves |

Changing the embeddings model does not convert the vectors already stored: plan and check an index migration first. The Ollama proxy does not sign in or download models; the provider must have them ready.

<a id="servidor-sin-modelo-de-lenguaje"></a>

### Server without a language model

By default the server only uses the embeddings model: it neither extracts nor generates text. Three variables control this:

- **`MEMORY_EXTRACT_ENABLED=0`.** An event with `generate: true` is accepted with 202, stored as it is, and creates no `extract` job; the receipt adds `extraction: "disabled"`. The `extract` jobs that were already in the queue end `failed` with the `error_code` `extraction_disabled`, without a call to any provider. If you turn extraction on later, `POST /v1/jobs/{id}/retry` puts them back in the queue.
- **`MEMORY_CORPUS_ANSWER=off`.** `corpus_answer` is still in the list of tools, but a new request answers `corpus_answer_disabled`. `corpus_answer_status` still reads the stored answers. Repeating a stored `request_id` with the same request and the same `MEMORY_LLM_MODEL` returns its answer; with another request or another model it is a conflict.
- **`MEMORY_LLM_MODEL` without a value.** You only need it if you turn on one of the other two: without it, `memory-api` and `memory-worker` do not start, and the message names the variable.

If you turn on either function, also set `OLLAMA_ALLOW_CHAT=1`: without it the internal proxy answers 403 to `/api/chat`. Any value that is not accepted stops the start.

The portal shows these values, read only, in **Diagnóstico → Salud** (Diagnostics → Health). To change them, edit `.env` and deploy again. In the quick package they are not variables: an administrator asks for the change in that panel and [`reconfigure`](../packaging/standalone/README.md#change-it-after-the-setup) applies it.

## Process options

`server/memory_platform/config.py` reads them. The defaults suit most installations. An invalid value, or one outside the range in each table, stops the start and the message names the variable, unless the text says otherwise.

### Which variables reach the containers

Set the value in `.env` and [recreate the service](operations-tuning.md#how-to-change-a-value). Compose passes each variable only to the services that read it:

| Variables | Service |
|---|---|
| Those of [`.env`](#options-in-env), `MEMORY_INVITE_TTL`, `MEMORY_EMBED_BATCH`, `MEMORY_EMBED_BATCH_TIMEOUT`, `MEMORY_EMBED_JOB_MAX_TIMEOUT`, `MEMORY_CHUNK_*`, `MEMORY_VECTOR_*`, `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM`, `MEMORY_FUSION_*`, `MEMORY_ABSTAIN_*`, `MEMORY_METRICS` and `MEMORY_LOG_LEVEL`, except the ones of the rows below | All those of the server; `MEMORY_LOG_LEVEL`, `memory-alerts` too |
| `MEMORY_ARCHIVE_AFTER_DAYS`, `MEMORY_PROVIDER_TIMEOUT`, `MEMORY_POOL_*`, `MEMORY_CONNECT_TIMEOUT`, `MEMORY_STATEMENT_TIMEOUT_MS` and `MEMORY_TCP_*` | `memory-api` and `memory-worker` |
| Those of Google, `MEMORY_OAUTH_DCR`, `MEMORY_OAUTH_REDIRECT_HOSTS`, `MEMORY_SESSION_TTL`, `MEMORY_REQUEST_TIMEOUT`, `MEMORY_MAX_BODY_BYTES`, `MEMORY_EMBED_QUERY_*`, `MEMORY_LOGIN_*`, `MEMORY_TRUSTED_PROXIES`, `MEMORY_PROJECTS_PER_USER` and all those of the [request limits](#limits-of-requests-quota-and-streams) | `memory-api` |
| `MEMORY_OAUTH_CIMD_HOSTS` | `memory-api` and `memory-egress` |
| `MEMORY_LEASE_SECONDS`, `MEMORY_MAX_ATTEMPTS`, `MEMORY_WORKER_*` and `MEMORY_EMBED_WORKER_TIMEOUT` | `memory-worker` |
| `MEMORY_RETENTION_*_DAYS` | `memory-admin` and `memory-backup` |
| `MEMORY_PRUNE_VECTORS_DAYS` | `memory-api`, `memory-worker`, `memory-admin` and `memory-backup` |
| `MEMORY_BACKUP_*` | `memory-backup` |
| `MEMORY_PROBE_URL`, `MEMORY_PROBE_INTERVAL`, `MEMORY_PROBE_TIMEOUT` and `MEMORY_QUEUE_STUCK_SECONDS` | `memory-admin` and `memory-probe`; the last one, `memory-alerts` too |
| `MEMORY_ALERT_WEBHOOK_URL`, `MEMORY_ALERT_NAME` and `MEMORY_ALERT_REMINDER_HOURS` | `memory-alerts` |
| `MEMORY_ALERT_WEBHOOK_HOST` | `memory-alerts` and `memory-egress` |
| `OLLAMA_UPSTREAM` and `OLLAMA_ALLOW_CHAT` | Only `ollama` |
| `MEMORY_PUBLIC_URL` | `memory-api` and `memory-mcp` |
| `MEMORY_ALLOWED_ORIGINS` | All those of the server, and `memory-mcp` |
| `KAIROS_API_TIMEOUT`, `KAIROS_MAX_BODY_BYTES` and `KAIROS_VALIDATION_THREADS` | `memory-mcp` |

**Until 0.8.0, many of these did nothing in `.env`.** If you wrote one there and forgot it, it counts from the next version on. Check yours before you update:

- **A `MEMORY_RETENTION_*_DAYS` deletes data.** The next `prune-tables`, or `backup-cycle --prune-tables`, deletes the rows older than your value, and it cannot be undone. Take the variable away if you do not want that, or see first how much it would delete:

  ```bash
  docker compose --profile memory-admin run --rm --no-deps memory-admin prune-tables --dry-run
  ```

- **A value out of range stops the start.** `deploy-memory.py` checks them before it migrates, and names the one that is wrong.

**The `MEMORY_BACKUP_*` of `.env` are only for the scheduled copy.** `memory-admin` does not receive them: with them, a copy made by hand would fail because it has no public keys, or `--prune` would keep another number of copies. To use one in a copy made by hand, give it with `-e`; [encrypt a manual copy](operations-backup.md#encrypt-a-manual-copy) has the whole command.

These do not come from `.env`: `MEMORY_DSN_FILE`, `MEMORY_OIDC_GOOGLE_CLIENT_SECRET_FILE`, `MEMORY_PROJECT_MAP_FILE`, `MEMORY_OLLAMA_URL`, `MEMORY_EMBED_ENABLED`, `MEMORY_STATUS_DIR`, `MEMORY_ALERT_SECRET_FILE` and `MEMORY_ALERT_PRIVATE`, which the Compose files fix, and the paths of the probe, which are options of its command.

For one command of `memory-admin`, `-e` wins over `.env`:

```bash
docker compose --profile memory-admin run --rm --no-deps -e MEMORY_RETENTION_AUDIT_EVENTS_DAYS=730 memory-admin prune-tables --dry-run
```

### Database, sessions and providers

| Variable | Default | Use |
|---|---|---|
| `MEMORY_DSN_FILE` | `/run/secrets/memory_dsn` in Compose | Mounted file that contains the DSN |
| `MEMORY_PROJECT_MAP_FILE` | `projects.example.json` in Compose | JSON map of the server. It does not replace the project permissions |
| `MEMORY_OLLAMA_URL` | `http://ollama:11434` | URL of the provider. In Compose it is the internal proxy, and the value is fixed |
| `MEMORY_SESSION_TTL` | `43200` seconds (60 to 31536000) | How long a portal session lasts (12 hours) |
| `MEMORY_REQUEST_TIMEOUT` | `30` seconds (0.1 to 3600) | Deadline of a search. The web entry cuts any request at 45 seconds, so a higher value changes nothing there |
| `MEMORY_PROVIDER_TIMEOUT` | `180` seconds (0.1 to 3600) | Deadline of the language model. Corpus answers cap it at 180 seconds |
| `MEMORY_MAX_BODY_BYTES` | `262144` bytes (1024 to 104857600) | Largest HTTP body. It is also the limit of the web entry, so a higher value changes nothing there |

### Archive of unused memories

| Variable | Default | Use |
|---|---|---|
| `MEMORY_ARCHIVE_AFTER_DAYS` | `180` days (0, or 90 to 365) | Days without being cited or opened after which a memory is proposed for the archive. `0` proposes nothing; people can still archive by hand and decide what was already proposed |
| `MEMORY_PRUNE_VECTORS_DAYS` | `7` days (0 to 36500) | Days since a vector was computed after which the worker deletes it, **only if it is of nothing current any more**. `0` deletes none. No text is lost: [how it works](operations-tuning.md#the-vectors-that-nobody-uses-any-more) |

Kairos only proposes, once a day, and only in the projects whose clients send what they inject and cite. A person decides: see [the review queue](integration.md#archive-what-nobody-uses).

### Jobs of the worker

What happens when the database goes down is in [operations](operations-tuning.md#the-worker-and-its-retries).

| Variable | Default | Use |
|---|---|---|
| `MEMORY_LEASE_SECONDS` | `240` seconds (1 to 86400) | How long the worker holds a job before it returns to the queue |
| `MEMORY_MAX_ATTEMPTS` | `3` (1 or more) | Attempts of a job. If its lease expires and it has spent them all, it becomes `failed` with `attempts_exhausted`. It does not retry generated corpus answers |
| `MEMORY_WORKER_WRITE_RETRY_SECONDS` | That of `MEMORY_LEASE_SECONDS` (1 to 86400) | How long the worker repeats the write of a result after a database failure, with at most 5 failures in a row. Then it lets the job go (`job_write_abandoned`), and the job returns to the queue. If you expect long outages, raise `MEMORY_LEASE_SECONDS` |
| `MEMORY_WORKER_DB_BACKOFF_MAX` | `60` seconds (1 to 3600) | Longest wait between two attempts while the database does not answer: it grows 1, 2, 4… seconds up to this limit |
| `MEMORY_WORKER_LANES` | `2` (1 or 2) | Jobs that the worker does at once. With `2`, one lane does the extractions and the other everything else, so a new memory does not wait for them. With `1`, a single job of any kind. [When to choose `1`](operations-tuning.md#one-lane-or-two) |

### Connections and deadlines of the database

API and worker have one pool each; `admin` connects without a pool. How each failure is classified is in [operations](operations-tuning.md#database-connections-and-time-limits).

| Variable | Default | Use |
|---|---|---|
| `MEMORY_POOL_MIN` | `1` (1 to `MEMORY_POOL_MAX`) | Connections that each pool keeps open |
| `MEMORY_POOL_MAX` | `10` (1 to 100) | Most connections of each pool. A hybrid search uses up to 3 at once. If you raise it, check `max_connections` in PostgreSQL: API and worker add up to twice this value |
| `MEMORY_POOL_TIMEOUT` | `5` seconds (0.1 to 300) | Longest wait for a free connection. If it runs out while the database is healthy, the API answers 503 `store_busy`; if the database does not answer, 503 `service_unavailable`. It must differ from `MEMORY_CONNECT_TIMEOUT` by at least 1 second |
| `MEMORY_CONNECT_TIMEOUT` | `3` seconds (2 to 120, whole numbers) | Deadline to open a connection |
| `MEMORY_STATEMENT_TIMEOUT_MS` | `15000` in the API and `30000` in the worker (100 to 3600000) | Deadline of each query. With a value, the same in both. A cancelled query is 503 `store_timeout`. It does not affect `admin`, or the vector and trigram searches, which set their own |
| `MEMORY_TCP_KEEPALIVES_IDLE` | `30` seconds (1 to 7200) | Idle time after which it checks whether the connection is still alive |
| `MEMORY_TCP_KEEPALIVES_INTERVAL` | `10` seconds (1 to 600) | Interval between checks without an answer |
| `MEMORY_TCP_KEEPALIVES_COUNT` | `3` (1 to 20) | Failed checks after which it counts as dead (about 60 seconds in total by default) |
| `MEMORY_TCP_USER_TIMEOUT_MS` | `30000` ms (1000 to 3600000) | How long sent data can stay unconfirmed before the connection is cut |

### Sign-in and invitations

| Variable | Default | Use |
|---|---|---|
| `MEMORY_LOGIN_MAX_FAILURES` | `10` (1 to 1000) | Refused Google sign-ins from one IP that block it: the next attempt gets 429 `rate_limited` with `Retry-After`. The block is per IP, never per user, and a successful sign-in does not clear the failures |
| `MEMORY_LOGIN_WINDOW` | `900` seconds (60 to 86400) | Window in which those failures count |
| `MEMORY_LOGIN_IPV6_PREFIX` | `64` (32 to 128) | IPv6 addresses that share these bits share the block. IPv4, IPv4-mapped, 6to4 and Teredo count by their IPv4 address |
| `MEMORY_INVITE_TTL` | `259200` seconds, 72 hours (300 to 2592000) | How long an invitation, or a link made with `link-identity`, is valid. Changing it does not alter the existing ones |
| `MEMORY_PROJECTS_PER_USER` | `10` (0 to 10000; `0` turns it off) | Non-personal projects that someone who is not a general administrator can own. The next one gets 409 `project_quota_exceeded`, also when they accept a transfer |

### Limits of requests, quota and streams

They protect the server from a client that insists too much. What the client must do is in [Retry after a 429](integration.md#retry-after-a-429); how to diagnose them, in [operations](operations-troubleshooting.md#429-answers).

- **Who shares a limit.** Each portal session has its own. A key shares it with its successors after a rotation. The two limits per user add up all the sessions and keys of the person.
- **Tokens.** Each credential has a bucket of tokens in the memory of `memory-api`. Every request spends one, and tokens come back with time. Without tokens, 429 `rate_limited`.
- **Exempt.** `/health/*`, `/metrics`, sign-in and sign-out. `GET /v1/auth/me` has a bucket of its own.
- **Per key.** `admin set-key-limits` gives a key its own values.

| Variable | Default | Use |
|---|---|---|
| `MEMORY_RATE_LIMIT_PER_MINUTE` | `160` (0 to 1000000; `0` turns it off) | Tokens that come back per minute |
| `MEMORY_RATE_LIMIT_BURST` | `60` (0 to 1000000; `0` turns it off) | Size of the bucket: requests in a row before waiting |
| `MEMORY_RATE_LIMIT_AUTH_ME_PER_MINUTE` | `12` (0 to 1000000; `0` turns it off) | Tokens per minute of the bucket of `GET /v1/auth/me`, which kairos-mcp uses to check the key |
| `MEMORY_RATE_LIMIT_AUTH_ME_BURST` | `12` (0 to 1000000; `0` turns it off) | Size of that bucket |
| `MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES` | `32768` bytes (0 to 1048576; `0` turns it off) | A write spends one more token for each whole block of this size (one of 262,144 bytes spends 9), never more than the burst. Reads spend one |
| `MEMORY_LARGE_BODY_CONCURRENCY` | `1` (0 to 1000; `0` turns it off) | Writes of 32 KiB or more that the API serves at once, over all credentials. Another one waits up to 1 second and then gets 429 `rate_limited` with `Retry-After: 2`. Do not raise it to gain speed: the redaction of large texts uses all the CPU of the process, and one more slot delays the reads of everyone else |
| `MEMORY_WRITE_QUOTA_PER_DAY` | `9000` (0 to 2147483647; `0` turns it off) | Writes of a key per UTC day. It does not apply to portal sessions. When it is spent, 429 `quota_exceeded` until 00:00 UTC; reads go on. See [quota during a rotation](operations-access.md#keys-that-share-a-limit) |
| `MEMORY_WRITE_QUOTA_BATCH` | `32` (1 to 10000) | How many writes pass before the count is saved in the database. It is also saved when the quota is spent, every minute and in an orderly stop. After a sudden crash, up to the writes of one batch can be lost |
| `MEMORY_STREAMS_PER_CREDENTIAL` | `4` (0 to 10000; `0` turns it off) | Activity streams that a credential has open at once. The portal opens one for each tab that is seen and follows the activity of a project; a hidden tab gives its own back after 10 seconds. Above it, 429 `too_many_streams` |
| `MEMORY_STREAMS_PER_USER` | `12` (0 to 10000; `0` turns it off) | The same for a user, adding up all their sessions and keys. The limit of a key does not raise it |
| `MEMORY_STREAMS_MAX` | `50` (0 to 100000; `0` turns it off) | Simultaneous streams in total |
| `MEMORY_READS_PER_USER` | `3` (0 to 1000; `0` turns it off) | Reads of a user that the API serves at once, adding up all their sessions and keys. Another one waits up to 12 seconds for its turn and then gets 429 `rate_limited` with `Retry-After: 2`. It never exceeds a third of `MEMORY_POOL_MAX` less one, so one user always leaves connections for the others: to raise it, raise both |

Refusals are counted in `/metrics` as `kairos_limit_rejections_total{class, reason}`, without key or user. The log records `limit_rejected` with the id of the key, at most once per minute, credential and reason.

### Proxies and portal networks

**`MEMORY_TRUSTED_PROXIES`** says which proxies are believed about the `X-Forwarded-For` header, that is, which IP is recorded and blocked.

- **By default**, in Compose, they are nginx and the entry gateway: `10.245.237.2/32,10.245.237.9/32`. Outside Compose it is empty, and the IP of the connection counts.
- **A value of yours replaces the whole list.** Use the exact addresses of your proxies. It accepts aligned CIDR networks of /24 or narrower in IPv4, and of /64 or narrower in IPv6.
- **How it chooses.** It goes through up to 16 hops from the right and takes the first IP that is not in the list. If it cannot decide, it uses the IP of the connection.
- **Possible mistakes.** If you include clients, they can choose the IP that is recorded and escape the block. If you leave the proxy out, all its clients share its IP. Do not put the whole subnet of `portal-edge`.
- **Known limit.** With the default, a process on the server itself that connects to `127.0.0.1:5173` can choose its IP. That is acceptable on a VPS without other local users.

| Variable | Default | Use |
|---|---|---|
| `MEMORY_TRUSTED_PROXIES` | `10.245.237.2/32,10.245.237.9/32` | Proxies whose `X-Forwarded-For` counts, with the rules above |
| `MEMORY_PORTAL_SUBNET`, `MEMORY_PORTAL_GATEWAY`, `MEMORY_PORTAL_WEB_IP`, `MEMORY_PORTAL_API_IP` | `10.245.237.0/29`, `10.245.237.1`, `10.245.237.2`, `10.245.237.3` | Internal network `portal-api`, between nginx and the API |
| `MEMORY_PORTAL_EDGE_SUBNET`, `MEMORY_PORTAL_EDGE_GATEWAY` | `10.245.237.8/29`, `10.245.237.9` | Entry network `portal-edge`, where your HTTPS proxy arrives |

If they overlap another network of Docker or of the server, choose free segments and set different addresses inside them. Recreate `memory-api` and `memory-web`, and review your trusted list if you have one.

### Embeddings and fragments

How long texts are split is in [operations](operations-tuning.md#search-and-fragments).

| Variable | Default | Use |
|---|---|---|
| `MEMORY_EMBED_ENABLED` | `1`, fixed in Compose | Semantic indexing |
| `MEMORY_EMBED_QUERY_TIMEOUT` | `10` seconds (0.1 to 3600) | Deadline of the embeddings of a search. Keep it below 12 seconds: the search keeps its turn meanwhile (`MEMORY_READS_PER_USER`), and that is what another read of the same user waits |
| `MEMORY_EMBED_QUERY_SLOTS` | `1` search (1 to 8) | How many searches at a time ask Ollama for their vector. More than 1 only helps if Ollama serves several, with `OLLAMA_NUM_PARALLEL`: [searches at the same time](operations-tuning.md#several-searches-at-the-same-time). It does not exist in the quick package |
| `MEMORY_EMBED_QUERY_CACHE_SECONDS` | `300` seconds (0 to 3600) | How long an equal search of the same person, with the same application, does not compute its vector again. `0` always computes it |
| `MEMORY_EMBED_WORKER_TIMEOUT` | `120` seconds (0.1 to 3600) | Deadline of a single-text embedding in the worker |
| `MEMORY_EMBED_BATCH` | `8` (1 to 64) | Fragments per request to `/api/embed` |
| `MEMORY_EMBED_BATCH_TIMEOUT` | `60` seconds (1 to 600) | Deadline of each batch |
| `MEMORY_EMBED_JOB_MAX_TIMEOUT` | `900` seconds (1 to 3600; not less than that of a batch) | Cap of the fragment requests of a job. The whole job can last a little longer: up to 1,030 seconds with the defaults |
| `MEMORY_CHUNK_CHARS` | `1500` (200 to 6000) | Size of a fragment, in characters |
| `MEMORY_CHUNK_OVERLAP` | `200` | Overlap between fragments; less than half of `MEMORY_CHUNK_CHARS` |
| `MEMORY_CHUNK_MAX` | `200` (1 to 500) | Fragments per resource. A text over it says so in its receipt (`chunks_truncated`) |
| `MEMORY_VECTOR_INDEXES` | `nomic-embed-text:768` | Pairs `model:dimensions`, separated by commas, with an HNSW index (1 to 2,000 dimensions). Empty is the same as the default. For no index, and everything by the exact route, write a single comma: `,` |
| `MEMORY_VECTOR_EXACT_FALLBACK_MS` | `1500` (1 to 600000) | Cap of the exact check that follows a short answer of the index. See [Vector search](#vector-search-pgvector) |
| `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM` | `256MB` | Memory that `admin migrate` uses to build the HNSW indexes, for example `1GB` |

The quick package uses its own values: E5 Small with 384 dimensions, batches of 4, and fragments of 750 characters with an overlap of 110.

### Logs and metrics of the server

| Variable | Default | Use |
|---|---|---|
| `MEMORY_METRICS` | `internal` | Who can read `GET /metrics`. `internal`: only requests that do not come through a proxy. `admin`: an administrator credential. `off`: nobody. nginx never publishes it |
| `MEMORY_LOG_LEVEL` | `INFO` | Level of Kairos's own JSON logs (`DEBUG`, `INFO`, `WARNING` or `ERROR`; any other value means `INFO`). Libraries never go below `INFO`, because at `DEBUG` one of them would write the queries |

See [observability](operations-monitoring.md#logs).

### Retention of tables

**Up to 0.8.0 they did nothing in `.env`; now they delete.** None of these tables is deleted by itself, unlike [the vectors that nobody uses](operations-tuning.md#the-vectors-that-nobody-uses-any-more). These variables count when you run `admin prune-tables` or `backup-cycle --prune-tables`. They accept 1 to 36500 days. An invalid value stops the command with code 2 and deletes nothing; the API and the worker still start. Read [operations](operations-tuning.md#delete-old-data-prune-tables) before you use them.

| Variable | Default | What it deletes |
|---|---|---|
| `MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS` | `30` days | Sign-in attempts |
| `MEMORY_RETENTION_WEB_SESSIONS_DAYS` | `30` days | Expired or revoked portal sessions, never a live one |
| `MEMORY_RETENTION_AUDIT_EVENTS_DAYS` | `365` days | Audit log |
| `MEMORY_RETENTION_JOBS_FAILED_DAYS` | `90` days | Orphan `failed` jobs: those that no receipt cites and that do not belong to the current version of a document or note |
| `MEMORY_RETENTION_EVENTS_DAYS` | No value: they are not pruned | Capture events. **It changes visible answers**: `event_status`, the activity, `get_tool_uses` and the recognition of retries. Turn it on only if you have decided to |

### Backups

`backup`, `verify-backup` and `backup-cycle` read them. From `.env` they only reach `memory-backup`; for a command of `memory-admin`, use `-e`. The commands and the restore are in [operations](operations-backup.md#make-a-copy-now).

| Variable | Default | Use |
|---|---|---|
| `MEMORY_BACKUP_RECIPIENTS_FILE` | No value: the copy is not encrypted | Path, inside the container, of a file of `age` **public** keys, one per line. In `memory-backup` it is always `/config/recipients.txt`. In `memory-admin`, give it with `-e`, with the file in `/backups` or mounted with `-v`. With it, the copy is encrypted and published as `<name>.age`. A file that is unreadable, has no keys or has a private key stops the copy. The private key goes neither to the server nor to the repository |
| `MEMORY_BACKUP_REQUIRE_ENCRYPTION` | `0` | With `1`, `backup` fails (`backup_encryption_required`) if there are no recipients. `backup-cycle` always requires them. The copy that `deploy-memory.py` makes before a migration takes neither of these two variables: it is always in the clear, inside the volume |
| `MEMORY_BACKUP_KEEP` | `7` (1 to 100000) | Local copies that `backup --prune` keeps without `--keep N`. It never deletes other files or the last verified copy |
| `MEMORY_BACKUP_DESTINATION` | No value: `backup-cycle` does not run | External destination: `dir:<absolute path>` or `rclone:<remote>:<path>`. **For one installation only**, because the retention deletes by the manifests it finds. It only receives encrypted copies |
| `MEMORY_BACKUP_INTERVAL` | `24h` | Time between two cycles of `backup-cycle --loop`: a whole number with `s`, `m`, `h` or `d`, from 1 second to 30 days |
| `MEMORY_BACKUP_REMOTE_KEEP` | `30` (1 to 100000) | Copies kept in the external destination. It only deletes after checking the copy just uploaded |

### Scheduled external copy (`memory-backup`)

Optional service of the `backup` profile. In each cycle it makes an encrypted copy, verifies it, uploads it to the destination, checks its sha256 there and applies the local and remote retention. It publishes no port.

```bash
docker compose --profile backup up -d memory-backup
```

| Variable of `.env` | Default | Use |
|---|---|---|
| `MEMORY_BACKUP_DESTINATION`, `MEMORY_BACKUP_INTERVAL`, `MEMORY_BACKUP_REMOTE_KEEP`, `MEMORY_BACKUP_KEEP` | Those of the table above | Compose passes them to this service |
| `MEMORY_BACKUP_REQUIRE_ENCRYPTION` | `1` in this service | It refuses to write a copy that is not encrypted |
| `MEMORY_BACKUP_CONFIG_DIR` | `./backup-config` | Directory of the server mounted read-only at `/config`: `recipients.txt` and, with `rclone:`, `rclone.conf` |
| `MEMORY_BACKUP_OFFSITE_DIR` | `./offsite` | Directory of the server mounted at `/offsite`, for `dir:/offsite` |

**An `rclone:` destination needs a way out to the Internet**, and this service has none. Add it with the separate file; without it, the cycle fails with `backup_offsite_failed`:

```bash
docker compose -f docker-compose.yml -f docker-compose.backup-rclone.yml --profile backup up -d memory-backup
```

**`rclone.conf` contains credentials.** Only the user of the container (UID 10001) must read it, never `644` or `666`:

```bash
chown 10001:10001 backup-config backup-config/rclone.conf
chmod 0500 backup-config
chmod 0400 backup-config/rclone.conf
```

The directory is read-only, so a remote that renews its token by rewriting the file (Google Drive, Dropbox, OneDrive) does not work: the token expires and the cycle fails. Use static credentials (S3 compatible, SFTP, B2 or WebDAV), or renew the token on the server with `rclone config reconnect` and copy the file.

**If something fails**, no local copy is deleted, and the next cycle sends what is missing. `kairos_backup_offsite_success` becomes 0 in `kairos-offsite.prom`, inside the volume of copies; `memory-api` does not expose it. The `age` private key is in no service: the server encrypts and cannot decrypt.

### Round-trip probe (`admin probe`)

It writes a test note, waits until it is indexed, searches for it and retires it. The `memory-probe` service (profile `probe`) repeats it and gets the first four variables from `.env`, like `memory-admin`. The three paths are options of the command. The stages, the codes and the setup of its key are in [operations](operations-monitoring.md#round-trip-probe-and-queue).

| Variable | Default | Use |
|---|---|---|
| `MEMORY_PROBE_URL` | `http://memory-api:8790` | Where `/v1` answers, without a path or credentials. Option `--url` |
| `MEMORY_PROBE_INTERVAL` | `300` seconds (whole, 10 to 86400) | Wait between the end of a run of `probe --loop` and the start of the next |
| `MEMORY_PROBE_TIMEOUT` | `120` seconds (1 to 3600) | Budget of the round trip. A run lasts at most `MEMORY_PROBE_TIMEOUT` + 20 s, plus the purge that follows (at most 25 s in total) |
| `MEMORY_QUEUE_STUCK_SECONDS` | `900` seconds | How long the oldest job of the queue can wait before the probe warns with `queue_stuck`. A value that is not a positive number is ignored |
| `MEMORY_PROBE_KEY_FILE` | `/backups/probe/kairos-probe.key` | File with the key of the probe, which `probe-provision` writes. Option `--key-file` |
| `MEMORY_PROBE_METRICS_FILE` | `/backups/probe/kairos-probe.prom` | Metrics file for Prometheus. Option `--metrics-file`; empty: it is not written |
| `MEMORY_PROBE_HEARTBEAT_FILE` | `/backups/probe/kairos-probe.heartbeat` | File that `probe --loop` touches and the healthcheck of the service reads. Option `--heartbeat-file` |

The budgets of generated answers are not variables: they are in `AnswerLimits`, in `corpus_answers.py`. See [answers over a corpus](corpus-generated-answers.md).

<a id="límites-de-memoria-y-cpu-de-los-servicios"></a>

### Alerts by webhook (`memory-alerts`)

Off by default. The optional service `memory-alerts` (profile `alerts`) tells a webhook of yours about failures; how to start it and what it sends are in [monitoring](operations-monitoring.md#alerts-by-webhook). An invalid address or host stops this service and no other one; without the rest it goes on and logs it. Neither the portal nor the API can read or change any of this.

| Variable | Default | Use |
|---|---|---|
| `MEMORY_ALERT_WEBHOOK_URL` | Empty: it alerts nobody | Address of the webhook, with `https://`, a host name and port 443. Treat it as a secret: it may carry a token. It never appears in the logs |
| `MEMORY_ALERT_WEBHOOK_HOST` | Empty | The host of that address, such as `hooks.example.com`: the name alone. It is the only one `memory-egress` adds for the alerts, so recreate it after a change. If it is not a host name, `memory-egress` ignores it and logs it, and the sign-in with Google goes on. Empty with a private webhook |
| `MEMORY_ALERT_NAME` | Empty | Name of the installation in the notices: at most 60 letters, digits, spaces, dots, hyphens or brackets |
| `MEMORY_ALERT_REMINDER_HOURS` | `24` | Hours between reminders while the failure goes on, from 0 to 999. `0`: none |
| `MEMORY_ALERT_SECRET_FILE` | `/run/secrets/memory_alert_webhook_secret` | Compose fixes it: it is the file `alert_webhook_secret` of `MEMORY_SECRETS_DIR`, which has to exist. Empty: unsigned. The notices are signed with what it has: use at least 16 characters |
| `MEMORY_ALERT_PRIVATE` | Off | `docker-compose.alert-private.yml` sets it, for a webhook in your private network |

The service also uses `MEMORY_QUEUE_STUCK_SECONDS`, from the table above. `MEMORY_STATUS_DIR` (`/status`, fixed by Compose) is where `memory-backup` and `memory-probe` write how they ended, for the alerts and the portal.

## Memory and CPU limits of the services

Each service of the Compose file has two variables: `MEMORY_<SERVICE>_MEM_LIMIT` (a size such as `512m` or `2g`) and `MEMORY_<SERVICE>_CPUS` (a decimal such as `0.5`). If a container goes over its memory, Docker kills it and starts it again.

By default there is no CPU quota (`0`), so the stack starts on any machine. If you set `cpus` above the CPUs of the machine, Docker refuses the container and the service does not start.

The VPS column is a proposal for 4 GB of memory and 2 vCPUs. An installation that is already deployed takes the changes at its next `up`.

| Variable | Default (32 GB machine) | Small VPS (4 GB, 2 vCPUs) | Service |
|---|---|---|---|
| `MEMORY_OLLAMA_MEM_LIMIT` | `256m` | `128m` | `ollama`: the internal proxy, not the model |
| `MEMORY_OLLAMA_CPUS` | `0` | `0.5` | |
| `MEMORY_POSTGRES_MEM_LIMIT` | `4g` | `1536m` | `memory-postgres`: see "Backfill" |
| `MEMORY_POSTGRES_CPUS` | `0` | `1.5` | |
| `MEMORY_MIGRATE_MEM_LIMIT` | `512m` | `384m` | `memory-migrate`: the client of the migration |
| `MEMORY_MIGRATE_CPUS` | `0` | `1` | |
| `MEMORY_BOOTSTRAP_MEM_LIMIT` | `256m` | `128m` | `memory-bootstrap`: the first setup |
| `MEMORY_BOOTSTRAP_CPUS` | `0` | `0.5` | |
| `MEMORY_FILES_MEM_LIMIT` | `128m` | `64m` | `memory-files`: sets the owner of the volume of copies |
| `MEMORY_FILES_CPUS` | `0` | `0.25` | |
| `MEMORY_EGRESS_MEM_LIMIT` | `128m` | `128m` | `memory-egress`: the way out to Google |
| `MEMORY_EGRESS_CPUS` | `0` | `0.5` | |
| `MEMORY_API_MEM_LIMIT` | `2g` | `1g` | `memory-api`: see "Memory of `memory-api`" |
| `MEMORY_API_CPUS` | `0` | `1` | |
| `MEMORY_MCP_MEM_LIMIT` | `1g` | `512m` | `memory-mcp`: below `512m`, a very large answer can kill it |
| `MEMORY_MCP_CPUS` | `0` | `1` | With half a CPU, a large answer delays the others twice as long |
| `MEMORY_WORKER_MEM_LIMIT` | `1g` | `512m` | `memory-worker`: see "Backfill" |
| `MEMORY_WORKER_CPUS` | `0` | `1` | |
| `MEMORY_WEB_MEM_LIMIT` | `256m` | `128m` | `memory-web`: nginx with the portal and the handbook |
| `MEMORY_WEB_CPUS` | `0` | `0.5` | |
| `MEMORY_ADMIN_MEM_LIMIT` | `1g` | `512m` | `memory-admin`: copies, restores and maintenance |
| `MEMORY_ADMIN_CPUS` | `0` | `1` | |
| `MEMORY_BACKUP_MEM_LIMIT` | `1g` | `512m` | `memory-backup` (profile `backup`) |
| `MEMORY_BACKUP_CPUS` | `0` | `0.5` | |
| `MEMORY_PROBE_MEM_LIMIT` | `256m` | `256m` | `memory-probe` (profile `probe`) |
| `MEMORY_PROBE_CPUS` | `0` | `0.5` | |
| `MEMORY_ALERTS_MEM_LIMIT` | `128m` | `128m` | `memory-alerts` (profile `alerts`) |
| `MEMORY_ALERTS_CPUS` | `0` | `0.5` | |

**Limits are caps, not reservations.** Docker does not set that memory aside. In the VPS column the long-running services add up to 4.5 GB of caps (4 GB without `memory-backup`), more than the machine has, and that is on purpose: the peaks do not coincide. At rest the whole takes about 1.3 GB, and the realistic worst case is around 3.2 GB. On a 4 GB VPS add 1-2 GB of *swap*, and do not start the vector backfill during heavy use. With less than 4 GB, make the copies on another machine, and do not lower `memory-postgres` below `1536m` or `memory-worker` below `512m`.

**Backfill (`memory-postgres` and `memory-worker`).** If a limit kills one of the two while the vectors are created, the job returns to the queue and can repeat for ever. PostgreSQL needs about 1.5 GB while it builds the indexes with 256 MB of `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM`. If you raise that variable or `MEMORY_CHUNK_MAX`, raise these two limits too.

**Memory of `memory-api`.** The largest possible answer (200 observations of about 300 KB) is a JSON of about 120 MB, with a peak of about 360 MB while it is built. The limit stands about 14 of those answers at once with `2g` and about 5 with `1g`, plenty for normal use. **The connection pool does not bound that count**: the connection is released before the answer is built. To bound it, limit the simultaneous requests per client in your proxy.

The healthchecks, the rotation of logs (3 files of 10 MB per service) and the case of `host.docker.internal` on Linux are in [operations](operations-monitoring.md#healthchecks-of-the-services).

## kairos-mcp

The `memory-mcp` service of the Compose file has no secrets, no DSN and no `MEMORY_*` variables. It listens on port `8791` of an internal network. This is all its configuration, and all but the first come from `.env`:

| Variable | Default | Use |
|---|---|---|
| `KAIROS_API_URL` | `http://memory-api:8790`, fixed in Compose | Base URL of the API. Required |
| `KAIROS_PUBLIC_URL` | The value of `MEMORY_PUBLIC_URL` | Address of the server for its clients. Every 401 names the [OAuth metadata](#oauth-metadata) with it. Required: without the variable kairos-mcp does not start. Empty is valid: the 401 then names no metadata |
| `KAIROS_API_TIMEOUT` | `30` seconds | Deadline of each request to the API (at most 600). A whole call lasts at most 4 times this |
| `KAIROS_ALLOWED_ORIGINS` | The value of `MEMORY_ALLOWED_ORIGINS` | Origins whose host names are accepted |
| `KAIROS_MAX_BODY_BYTES` | `262144` bytes (at most 16 MiB) | Largest request. Keep it equal to `MEMORY_MAX_BODY_BYTES`, which accepts more: above 16 MiB `memory-mcp` does not start |
| `KAIROS_VALIDATION_THREADS` | `1` (1 to 64) | Large inputs validated at once |

The detail is in the [kairos-mcp README](../mcp/README.md), and what a client sees is in [Integration](integration.md#connect-with-kairos-mcp).

<a id="búsqueda-vectorial-pgvector"></a>
<a id="busqueda-vectorial-pgvector"></a>

## Vector search (pgvector)

The semantic search compares vectors by cosine distance with the pgvector extension. There are two routes, depending on the model and the dimension of the vector:

- **Index route (HNSW).** Each pair of `MEMORY_VECTOR_INDEXES` has a partial index. The scan keeps reading until it has enough hits, even if the filters of permissions, version, categories and tags discard rows, up to 20,000 tuples. Its parameters (`ef_search` 100, `relaxed_order`) are constants of `config.py`.
- **Exact route.** Any other model or dimension calculates the exact cosine over the first 10,000 current candidates, in a stable order.

**If the index returns fewer hits than requested**, the exact route runs once over the authorised vectors that match the filters, because an approximate index may not reach heavily repeated vectors. Up to 10,000 candidates, that result replaces the one of the index. Above that, or if it spends `MEMORY_VECTOR_EXACT_FALLBACK_MS`, the rows of the index are returned with `candidates_truncated: true` and `backends.semantic` in `partial`. `candidate_limit` gives the limit of the route used.

**Changing the indexes.** Run `admin migrate` to create the new ones, and remove by hand those you no longer need. Building one blocks the writes of embeddings while it lasts. Above about 65,000 rows of 768 dimensions, raise `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM`: the index no longer fits in 256 MB and takes much longer. See [operations](operations-upgrade.md#postgresql-image-and-pgvector).

<a id="fusión-de-capas-de-la-búsqueda"></a>
<a id="fusion-de-capas-de-la-busqueda"></a>

## How search layers are combined

The search combines the layers by reciprocal rank fusion: each hit adds `weight / (k + position)` per layer and, if it is validated and current, a bonus. The three variables come from `.env`.

| Variable | Default | Effect |
|---|---|---|
| `MEMORY_FUSION_VALIDATED_BONUS` | `0.0001` (0 to 1) | What a validated hit that was not replaced adds. `0` removes the preference for validated content. With the other defaults, above 0.0667 validated content always goes first |
| `MEMORY_FUSION_K` | `60` (1 to 1000) | Constant `k` |
| `MEMORY_FUSION_WEIGHTS` | Empty: weight 1 in all | Weights `layer=weight,...`, with the layers `episodic`, `documental`, `temporal` and `semantic` and weights above 0 and up to 10 |

The values come from `server/memory_platform/tests/retrieval_eval/fusion-tuning.json`. Check any change with the [`retrieval-eval`](operations-tuning.md#measure-retrieval-quality-retrieval-eval) gate, which requires recall@5 ≥ 0.80, MRR ≥ 0.60 and that no subset loses more than 2 points of recall@5.

<a id="abstención"></a>

### Abstention

With abstention, the search can answer "nothing relevant" (`items: []`, `abstained: true`) instead of its best weak results. It happens when the best semantic similarity is below the threshold of the model and no lexical layer returned anything. It is off by default, and **no model comes with a threshold**.

| Variable | Default | Effect |
|---|---|---|
| `MEMORY_ABSTAIN_DEFAULT` | `off` | With `on`, it also abstains when the request does not carry `abstain`. If it does, the request decides |
| `MEMORY_ABSTAIN_THRESHOLDS` | empty (no thresholds) | Threshold per model, `model=threshold,...`, between -1 and 1 (cosine). A repeated model or a badly written name stops the start |

- The name of the model is compared without the suffix `:latest` on both sides. Another tag (`:v2`) is another model.
- With `abstain` and no threshold for the model, the search answers as usual and adds `abstention: "uncalibrated"`.
- If a layer is off, incomplete or failed, there is no reliable signal and it never abstains.
- After a change, deploy `memory-api` again. The full rules are in [architecture](architecture.md#abstention-the-signal-design-of-t-81).

<a id="calibración-de-nomic-embed-text-t-89-2026-11-18"></a>

#### Calibration of `nomic-embed-text` (T-89, 2026-11-18)

It was measured with the real model, in an isolated Ollama (`kairos-calib-*`), with 72 questions that have an answer and 24 that do not. The tool is `python -m memory_platform.tests.retrieval_eval.measure_abstention`, from `server/`. An abstention is **correct** if the question had no answer, and **false** if it had one:

| Threshold | 0.45 | 0.50 | 0.55 | 0.60 | 0.65 | 0.70 | 0.75 |
|---|---|---|---|---|---|---|---|
| Correct | 4.2 % | 20.8 % | 33.3 % | 50.0 % | 62.5 % | 95.8 % | 95.8 % |
| False | 0 % | 0 % | 1.4 % | 2.8 % | 8.3 % | 13.9 % | 16.7 % |

No threshold meets both goals (correct ≥ 70 % and false ≤ 5 %), so the model stays **`uncalibrated`**. You can accept the trade-off yourself, for example with `MEMORY_ABSTAIN_THRESHOLDS=nomic-embed-text=0.60`: it is your decision, not a recommended value. These are only 96 synthetic questions: the table is a guide, not a guarantee.

**Risk R-07: simulated embeddings are no good for calibration.** The `retrieval-eval` gate of the CI uses simulated embeddings and its own threshold (`abstention.simulated`: 0.2022, in `thresholds.json`). It is not valid for a real model.

## Projects, categories and permissions

Whoever has `admin` on a project manages it in **Proyecto** (Project): **Captura** (Capture) and **Compartir** (Share). The categories come from the content.

- **Capture policy.** `off` accepts no new captures, `summary` accepts summaries, and `full` requires explicit consent for the full content. Changing it does not delete records or pending queues.
- **Permissions.** `read`, `write`, `publish`, `validate` and `admin`, limited to the projects of the key. Use one key per integration with the fewest permissions. An agent key does not open the portal.
- **Revocation.** It counts from the next operation on the database of any request. See [architecture](architecture.md#permissions-per-transaction).
- **Expiry of a key.** There is no environment variable: a CI token is valid for 90, 180 or 365 days (`ttl_days`), and the earlier `mp_` keys keep theirs, or none. When you rotate one, the old one is valid for 24 more hours, or for the grace you give (0 to 7 days). See [keys and access](operations-access.md#keys-of-the-agents).
- **Categories and tags.** They come from the metadata of the content; keep the names consistent. Rules are notes with the exact tag `kairos:rule`: they are not executable instructions, and they do not validate themselves.

## Client configuration

The options of a client are in the client. This server only decides what its credential can do, the capture policy of the project and [the limits](#limits-of-requests-quota-and-streams).

- [`kairos-mem`](https://github.com/daycry/kairos-mem) is the recommended plugin for agents. Its variables and files are in [its configuration](https://github.com/daycry/kairos-mem/blob/main/docs/configuration.md).
- Without the plugin, [connect the agent](install.md) by signing in or with a key.
- The earlier client, `@daycry/kairos`, still connects with its key. Its options are in the [configuration of version 0.8.0](https://github.com/daycry/kairos/blob/v0.8.0/docs/configuration.md#client-configuration), and [here is how to leave it](install.md#leave-the-earlier-client).

[Integration](integration.md) defines tools, identities, receipts and retries.

## Redaction of secrets

Kairos looks for data that looks like a secret and replaces it with a marker before it stores anything. The client does it before it queues a capture; the server, when it receives it. Approved documents and work fields with sensitive data are not changed: they are refused. What happens on each route is in [operations](operations-troubleshooting.md#redaction-on-write-routes), and the codes of refusal are in [Integration](integration.md#what-the-redaction-refuses).

**It is a safety net, not a guarantee.** Do not put secrets in the memory. The test cases that client and server share are in `docs/contracts/redaction-cases.json`.

### Tokens and formats that are recognised

| Prefix or format | Minimum length and alphabet of the body |
|---|---|
| `sk-`, `sk-proj-`, `sk-svcacct-` | 32 ASCII letters, digits, hyphens or underscores |
| `sk_live_`, `sk_test_`, `rk_live_` | 24 ASCII letters or digits |
| `glpat-` | 20 ASCII letters, digits, hyphens or underscores |
| `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_` | 20 ASCII letters or digits |
| `github_pat_` | 20 ASCII letters, digits or underscores |
| `hf_` | 30 ASCII letters or digits |
| `npm_` | 36 ASCII letters or digits |
| `xoxb-`, `xoxa-`, `xoxp-`, `xoxr-`, `xoxs-` | 16 ASCII letters, digits or hyphens |
| `AKIA` | 16 ASCII upper-case letters or digits |
| `AIza` | 30 ASCII letters, digits, hyphens or underscores |
| `mp_` (Kairos key), `mpo_` (Kairos OAuth token), `kinv_` (Kairos invitation) | 43 ASCII letters, digits, hyphens or underscores |
| `GOCSPX-` (secret of a Google client) | 20 ASCII letters, digits, hyphens or underscores |
| `Bearer` followed by a space or a tab | 16 token characters, or a JWT of the next format |
| JWT whose first segment starts with `eyJ` | 8 base64url characters after `eyJ` and 8 in each of the other two segments |

The token must start at the beginning of the text or after a recognised boundary: a space, a delimiter or an escape sequence such as `\n`, `\xNN`, `\uNNNN`, `%NN` or `%25NN`. A letter right before it can prevent the match. What counts as a letter depends on the Unicode version of Python and of Node, so client and server can differ with very recent characters.

It also protects `<private>` blocks, PEM private keys, `PGP PRIVATE KEY BLOCK` blocks and DSNs with credentials.

### Assignments, commands and files that are recognised

**Names.** `password`, `passwd`, `pwd`, `passphrase`, `secret`, `token`, `credential`, `api_key`, `access_key`, `client_secret`, `private_key`, `authorization`, `cookie`, `connection_string`, `dsn`, `PGPASSWORD` and those that end in `*_key` or `*_pass`, whatever the case, camelCase, dots or hyphens. These do not count: `public_key`, `cache_key`, `partition_key`, `foreign_key`, `idempotency_key`, `primary_key`, `sort_key`, `hash_key`, `range_key`, `row_key` and `cluster_key`, or a `*_pass` with the value `true` or `false`.

**Where they are recognised:**

| Form | Examples |
|---|---|
| Assignments | `password=value`, `password: value`, `token => value`, `NAME += value`, `os.environ['NAME'] = value`, `ENV["X"] \|\|= value` |
| JSON and YAML | Members with any kind of quotes, `\|` and `>` blocks, lists of items and whole `[…]` or `{…}` containers |
| Calls | `setenv`, `putenv`, `os.Setenv("NAME", "value")`, `System.setProperty(…)`, `os.getenv("X", value)`, `ENV.fetch` |
| Shell and PowerShell | `export`, `set -gx NAME value`, `setx NAME value`, `SET "NAME=a b"`, `Set-Item Env:NAME value`, `${env:NAME} = value`, `${X:-token=value}` |
| Docker, XML and HTML | `ENV NAME value`, `ARG NAME value`, `<password>value</password>`, `<add key="NAME" value="value"/>`, `<property name="db.password">value</property>`, `<meta name="csrf-token" content="value">` |
| Command-line options | `--password=value`, `--token value`, `-Dspring.datasource.password=value` |
| Known programs | `curl -u user:password` (also `--user`, `--proxy-user` and argv lists), `mysql -pvalue` and its family, `docker login -p`, `sshpass -p`, `openssl -pass pass:value`, `npm config set`, `yarn config set`, `aws configure set` |
| Files | Lines of `.pgpass`, `.netrc` and `.env` |
| Headers | `Authorization`, `Proxy-Authorization` and `X-*-Authorization` with `Basic`, `Bearer`, `Token`, `ApiKey`, `Negotiate`, `SharedKey`… With `Digest`, `Hawk`, `OAuth` and `AWS4-HMAC-SHA256`, the whole rest of the line |

**How far the value goes:**

- The value is the whole shell word: it includes attached quoted parts (`"a"'b'`), escaped blanks, `$(…)` and `${…}`.
- On a line that starts with the assignment (`.env`, ini, YAML), an attached comma or semicolon is part of the value. In inline text `, ) } ]` end it.
- What has no known end (a quote or a `$(` that is not closed) is redacted up to the next separator or the end of the line. When in doubt, it redacts too much.
- A name followed by `[` or `{` redacts the whole value up to its closing; if it does not close, up to the end of the text.
- A YAML list under a secret name is redacted item by item, and the dashes stay.
- A name with Markdown marks, in bold, italics or a code span, is read as the name without them, even if they close after the colon (`**password**: value`, `**password:** value`). The next line, code blocks, quotes (`>`) and lists (`-`, `*`, `+`, `•`, `1.`, `1)`) after the name are read too. The mark or the bullet right before the value can end up inside `[REDACTADO]`.
- The anchor (`&a`) and the tag (`!t`) of YAML can be on lines of their own between the name and the value, with comments and blank lines between them.
- A line under a name that is itself a field (`user: ana`) is not the value of that name. A word that only starts a sentence (`` `token`: the value of… ``) is not one either, nor is the type of a field (`` `token`: string, required ``; `optional`, `boolean` and other words of a closed list) if it is the whole value up to the next punctuation mark.
- Under the title of a procedure that ends in a name (`**Create a token:**`, `How to rotate the token:`; it starts with a phrase or a verb of a closed list, in English or Spanish) come its steps: in numbered lists or lists with `*`, code blocks and the next line, the lines with three plain words or more and nothing that looks like a value stay. The others are redacted. Any other word before the name is part of it (`New password:`).
- A placeholder such as `${PW}` stays only if it is the whole value.

<a id="límites-conocidos-de-la-redacción"></a>

### Known limits of the redaction

When it does not understand a text, the redaction refuses it, hides it or removes too much. But it does not cover everything. The tests in `server/memory_platform/tests/test_privacy_cost.py` declare these limits in detail.

**What stays readable:**

- Passwords that other programs take in an option: `redis-cli -a`, `ldapsearch -w`, `ssh-keygen -N`, `unzip -P`, `7z -p`, `htpasswd -b`, `smbclient -U user%password`, `net use`, `mongosh -p`, `mysql -p value` (with a space), `rclone config create`, `openssl -pass "pass:a b"`, and those given on standard input.
- `set` with a lower-case name (`set password value`), and the command written `Set`.
- Calls whose value is a variable, `ENV.store('NAME', value)` and `os.environ.__setitem__('NAME', value)`.
- XML: a `<NAME>` element with children or comments inside its text, one with escaped quotes inside a string, compound prefixes (`<a:b:password>`), and a `value` between two `key` or `name` attributes.
- Markdown without a separator next to the name: a row of a table (`| password | value |`), a heading with the value under it, `**password** - value`, `**password (prod):** value`, and prose.
- Markdown: a name in a code span that ends in `=` (`` `password=` value ``), a name in quotes inside the bold with the colon inside too (`**"password:"** "value"`), and the next lines of a code block or a string that starts indented under `*name:*` and goes on without the indentation.
- Names of two words, such as `**API key:** value`, unless the [entropy](#contextual-entropy) of the value gives it away.
- Markdown: a JSON key with the marks inside its quotes, zero-width spaces next to the marks, and bullets other than the ones listed above.
- A code block under a name whose first line is a field: in the rest, only the names it contains are read.
- A value that starts with `&` is read as an anchor of YAML.
- A sentence of three plain words or more under the title of a procedure: it is taken for text.
- The type of a field after a name (`**password**: required`): what comes on the lines below, even if it is indented, is not read as its value.
- Too much: the first word of a description that is neither in the list of types nor in the one of words that start a sentence is redacted, and so are the steps of one or two words under the title of a procedure. A publication with such a case is refused.
- Cost: a text dense with names with format takes several times as long as the same text without them, up to some ten seconds of processor time for 240 KB. It grows in proportion to the size and is not refused for it.
- Names with escaped quotes in raw text (`[\"NAME\"] =`).
- A YAML value written as a comment without a space (`#value`) between the name and its items, or an item indented with a tab that falls to the left of the name.

**What is read in another way:**

- After a Markdown code span closes, what follows is text: `` `set -x K a Qx7a`Wv8b `` leaves `Wv8b`.
- A line continuation (backslash and line break) is not joined, and an `eval` with nested escaped quotes is not rebuilt.
- A Dockerfile `ENV` instruction is only recognised at the start of a line.
- A quote or an apostrophe of prose inside `[…]` can open a string and move the end of the value, above all in log lines.
- With more than 200 spaces of indentation the rules for the start of a line do not apply.
- Some innocent text is redacted too, such as `compose.yaml:7:image:redis:7`, which looks like `.pgpass`.

**Cost:**

- Each text has a budget of work in proportion to its size (256 units per character plus 20,000). A text that spends it gets 422 `redaction_budget_exceeded`, and nothing is stored. It does not depend on the clock: the same text always ends the same way. Ordinary texts spend less than half.
- The worst accepted text takes about 4 seconds per MB in the tests: a little over 1 second for the largest body of 256 KiB.
- The rules read at most 4,096 characters from the start of each form. Whatever goes past that is treated as not closed.
- An unexpected failure of the redaction also fails closed: 422 in a capture, the line replaced in a log. It is counted in `kairos_redaction_unexpected_errors_total` and `kairos_redaction_budget_exceeded_total`.

### Contextual entropy

It finds keys without a known prefix. It applies next to `key`, `auth`, `sig`, `signature`, `hmac`, `pat` or `credential`, in JSON members or assignments with `=`, `=>`, `%3D` or `:`. It redacts a value of 24 or more characters of a base64-like alphabet, with at least two classes among upper case, lower case and digits, if its Shannon entropy is at least `0.84 × log2(min(n,64))` bits per character.

It leaves out hexadecimal strings, UUIDs, ULIDs, paths and values made mostly of recognisable words. A base64 hash or a KSUID can be redacted. In the calibration, between 1 and 4 % of random tokens were not detected, depending on the alphabet.

### Logs

Each line of the log goes through the same rules, including property names and the JSON inside it.

- Up to 4,096 characters are analysed and up to 2,000 are written, without cutting a token in half.
- A JSON-shaped line of more than 4,096 characters is replaced whole by the marker.
- The marker is `[REDACTADO]` in the server and `[REDACTED]` in the client. If two keys of an object are the same after the redaction, they get the suffixes `#2`, `#3`…
- If the formatter fails, it never writes the original text.

**JSON inside a text.** When a capture contains JSON as a string, it is opened and redacted inside:

- It accepts 8 levels of JSON inside JSON and 10,000 nodes, with a reading budget of four times the size of the text. When that is spent, 422 `invalid_capture_text`. A small JSON with objects nested as strings and repeated keys can spend it.
- Members with the same key, which a normal parser would discard, are checked too.
- An integer of more than 4,300 digits gets `invalid_capture_text`. A text that is too deep, such as thousands of unclosed `[`, gets `capture_tree_too_large`.
- JSON with a syntax error is treated as plain text, and there a `\uXXXX` escape can hide part of a name.
- The client refuses keys of more than 500 bytes; the server accepts them.
- Client and server write some numbers differently (`1e-6`). In rare cases the client hides a capture that the server would keep.

### Sign-in attempts

`memory.login_attempts` stores the IP and the time of each refused Google sign-in, under the fixed name `oidc` as a digest (`h1:` is a SHA-256): never the address or the name of whoever tried. It also counts there how often each user looks up other people. Rows of earlier versions, which had passwords, can keep the digest of what someone typed in the user field. They are deleted when you run [`admin prune-tables`](#retention-of-tables); without pruning they stay.

## Apply and check the changes

1. Keep a private copy of the configuration, and review which processes read each option.
2. Run `python scripts/deploy-memory.py` to review the plan. It changes nothing.
3. Apply it with `python scripts/deploy-memory.py --apply`.
4. Check the final result, the list of MCP tools and a known search. The health state only confirms that the services answer.

Do not run `down -v` to change the configuration: it deletes the volumes. Copies, restore and diagnosis are in [operations](operations.md).
