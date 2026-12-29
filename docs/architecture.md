**English** · [Español](architecture.es.md)

# How Kairos is built

## Two ways to run the server

The **quick package** derives its services from Compose and publishes a single web port. The **advanced deployment** uses the Compose file of the repository, an external Ollama server and the operator scripts.

In the quick package, `prepare` initializes the connection files. After the migration, the API serves the assistant until the administrator is created. Then the `seal` job, as root and without a network, makes read-only the volumes with the key of the provider, the secret of the Google client and the settings, and the API starts serving the application only when it owns none of them. From the settings file, the API and the worker apply only the variables that the assistant writes. Later, `configure-google`, a root job that only someone with access to Docker can start, changes the Google client without opening the volumes again. If sealed volumes lack the installation mark, `prepare` stops instead of opening them again. The worker and MCP wait for the installation mark in the shared volume. On later starts they read the stored settings.

The `inference` service produces vectors of 384 dimensions with E5 Small. It processes batches of up to four inputs, with fragments of 750 characters and an overlap of 110. The API and the worker reuse the internal embeddings protocol. The package sends those requests to the local service and does without the Ollama proxy. Generation requests are enabled only for the selected functions.

The references to the Ollama proxy and the general fragment values in this guide describe the advanced deployment. See the [configuration of each kind](configuration.md).

## Components and path of an operation

```mermaid
flowchart LR
  A[Claude Code / Codex / OpenCode] --> C[Authenticated web entry]
  D[Web portal] --> C
  C -->|/mcp/| M[memory-mcp]
  M -->|/v1| E[Kairos API]
  C -->|Portal| E
  E --> F[(PostgreSQL)]
  F --> G[Worker]
  G --> H[Inference service]
  E --> H
  G --> F
```

The agent sends authenticated MCP requests over HTTP. The server checks the permissions per project and stores the operation together with its jobs. The worker produces the derived representations. Searches and entries read the central memory; the client needs no access to folders of the server.

| Unit | Responsibility | Source |
|---|---|---|
| `memory_platform` | API, authentication, models, storage, retrieval and processing | [package](../server/memory_platform/__init__.py) |
| `server/memory_platform/mcp.py`, `agent_tools.py`, `extended_tools.py` and `corpus_answer_tools.py` | Internal MCP: the 34 tools on the server, with a key or a portal session as credential | [MCP](../server/memory_platform/mcp.py) |
| `mcp` (`kairos_mcp`) | kairos-mcp: the same 34 tools as a client of `/v1`, with the credential of the caller; no database and no secrets | [README](../mcp/README.md) |
| `server/memory_platform/store.py` and `store_*.py` | `Store` is a facade over mixins per domain (authentication, ingestion, documents, graph, jobs and vectors); the code that uses `Store` did not change | [facade](../server/memory_platform/store.py) |
| `server/memory_platform/observability.py` | JSON logs with redaction, and Prometheus metrics with closed values | [observability](../server/memory_platform/observability.py) |
| `server/memory_platform/admin.py` | Migration, initial user, inspection, copies, filling of fragments and restore check | [administration](../server/memory_platform/admin.py) |
| `server/memory_platform/backup.py` and `offsite.py` | Copy with a SHA-256 manifest and fingerprints per table, `age` encryption, local retention and the scheduled `backup-cycle` to an external destination (`dir:` or `rclone:`) | [copies](../server/memory_platform/backup.py) |
| `server/memory_platform/alerts.py` | Alerts by webhook, in a process of its own: `memory-alerts` service. `operation_status.py` keeps how the last copy and the last probe ended | [alerts](../server/memory_platform/alerts.py) |
| `server/memory_platform/probe.py` | Round-trip probe (`admin probe`): it writes, indexes, searches for and retires a marked note; `memory-probe` service | [probe](../server/memory_platform/probe.py) |
| `scripts/deploy-memory.py` | Deployment with a lock per project, image tags, check of the copy before migrating and `--rollback` | [deployment](../scripts/deploy-memory.py) |
| `server/memory_platform/limits.py` | Request rate and daily write quota per credential; limits of streams and of simultaneous reads per user | [limits](../server/memory_platform/limits.py) |
| `server/memory_platform/usage.py`, `review.py`, `trash.py`, `erasure.py` and `vectors_prune.py` | Life of a memory: use, review and archive, trash, erasure for good and clean-up of vectors | [use](../server/memory_platform/usage.py) |
| `server/memory_platform/routes_identity.py`, `oidc.py` and `egress_proxy.py` | Sign-in with Google, and the outgoing proxy that lets through only the necessary destinations | [routes](../server/memory_platform/routes_identity.py) |
| `server/memory_platform/oauth_routes.py`, `oauth_clients.py` and `store_oauth.py` | [Authorization server](#the-authorization-server) for the programs that sign in with OAuth | [routes](../server/memory_platform/oauth_routes.py) |
| `packaging/standalone` | Quick package: setup assistant, E5 engine and generation of the Compose file | [stack](../packaging/standalone/stack.py) |
| `web` | Public site, access and private panel, filters, lists and map | [portal](../web/src/memory-portal.ts) |
| `docker-compose.yml` | Services, networks and persistent storage | [Compose](../docker-compose.yml) |

## Three components: server, kairos-mcp and client

```mermaid
flowchart LR
  A[MCP agent] -- "Bearer key" --> M[kairos-mcp :8791]
  M -- "/v1, same header" --> S[memory-api :8790]
  P[Web portal] --> S
  S --> D[(PostgreSQL)]
  W[Worker] --> D
```

- **Server** (`memory-api` and `memory-worker`): the only one with access to PostgreSQL. It authenticates, applies the permissions per project and exposes the `/v1` REST API. It also keeps the internal MCP (`memory-api:8790/mcp/`), with its session and CSRF headers, deprecated since 0.4.0. Version 0.14.1 keeps it: the `/mcp/` of the web proxy no longer reaches it, but it is still available at `/memory-api/mcp/`; it answers with `Deprecation` and `Sunset`, and `MEMORY_MOUNT_MCP=0` unmounts it. The quick package always unmounts it.
- **kairos-mcp** (`memory-mcp`, port `8791`): it publishes `/mcp/` with the 34 tools of the contract `docs/contracts/kairos-mcp.json` and turns each call into a `/v1` request with the same `Authorization: Bearer` header. It has no access to the database and no credential of its own, it decides no permissions and it imports no server code. It lives in an internal network that it shares only with `memory-api`. It adds the fields `untrusted` and `warning` (untrusted data) to read answers and applies the byte limits of the tools. Details in [mcp/README.md](../mcp/README.md).
- **Client** (the agent and the portal): the agent, with [`kairos-mem`](https://github.com/daycry/kairos-mem) or without it, talks to the `/mcp/` of the web entry, which the proxy routes to kairos-mcp (`memory-web` is in the internal network `mcp` and waits for `memory-mcp`). Both servers give the same results except for the differences in [integration](integration.md#connect-with-kairos-mcp) (the MCP behaviour tests run against both while the internal one exists).

Who talks to whom: the agent talks only to an MCP; kairos-mcp talks only to `/v1`; only the server talks to the database and to the embeddings server. The API reaches Google through `memory-egress`, in the quick package too. It accepts only `CONNECT` to port 443 of a closed list of names: those of Google, the ones of `MEMORY_OAUTH_CIMD_HOSTS` and, in the advanced deployment, the one of the webhook of the alerts. A key without permission gets the same error from either MCP, and a 401 of `/v1` is the 401 of the MCP request.

For an OAuth client, `/v1` and `/mcp/` are two names of the same resource, with one authorization server: `MEMORY_PUBLIC_URL`. The hop from kairos-mcp to `/v1` stays inside that resource: it forwards the Bearer of the request, only to `KAIROS_API_URL`, and never obtains or keeps a token of its own.

## Stack and configuration

The backend uses Python, FastAPI, Pydantic and PostgreSQL through psycopg. MCP uses FastMCP. The web uses TypeScript and Vite; the map loads its renderer when you use it. The exact versions are the ones declared in the manifests of the code, not in this document.

The configured embeddings model is `nomic-embed-text`; `MEMORY_LLM_MODEL` has no default, and a language model is needed only if you enable extraction or generated answers. The model engine is still necessary for the embeddings. Storage and authentication are responsibilities of the central service. Changing the model needs an operational decision and compatibility checks; installing a client does not change it.

## Connections to the database: the pool

`Store.transaction()` is the only point that hands out a connection. The API and the worker give it a `psycopg-pool` pool (`MEMORY_POOL_*`) at start: connections are reused between requests, checked on delivery, reset on return and closed at shutdown. Each connection starts with a connection timeout and a `statement_timeout` (`MEMORY_CONNECT_TIMEOUT`, `MEMORY_STATEMENT_TIMEOUT_MS`), while `admin` connects directly, without a pool and without a timeout.

- A pool that gives no connection within the wait, with no connection or check failure recorded since the last delivery (all in use, or growing under load with a healthy database), ends in `StoreBusy` (503 `store_busy` in the API; a database outage for the worker).
- With a recorded failure (the database does not answer) it ends in `StoreUnavailable` (503 `service_unavailable`), without looking at how many connections are in use at that instant and without depending on any timer.
- A query cancelled by its timeout ends in 503 `store_timeout` (a transient error for the worker).

The detail, the values and the measurement are in [operations](operations-tuning.md#database-connections-and-time-limits).

## Permissions per transaction

Inside a transaction, `Store._active` (actor and credential) and `Store._require` (grants of the project) read each piece of data **only once**. The result lives in a dictionary attached to the connection, which `Store.transaction()` creates at the start and deletes before the `COMMIT` or the `ROLLBACK` (`auth_scope.py`). **The cache dies with the `COMMIT`:** it is not in the module, in the `Store` or in the pool, so a connection that returns to the pool carries nothing.

A revocation confirmed by another request (another connection) is seen by the **next transaction** of any request, even if it reuses the same connection. Inside a transaction that is already open (READ COMMITTED: there is no snapshot of the transaction), the answer is the one of the **first read** of that data in it, not the one of its start.

**After waiting for a lock** (advisory lock `pg_advisory_xact_lock`, `FOR UPDATE`, `FOR SHARE`, `FOR NO KEY UPDATE`, `FOR KEY SHARE`), the cache is emptied and the next check reads the database again, so a revocation confirmed during the wait is seen (check-wait-check, CWE-367; `tests/test_auth_race.py` proves it with two connections, and `tests/test_auth_cache.py` walks the package so that no new lock is left without emptying it). After that second read, ingestion, publication, deletion of documents and retry of jobs demand their permission again and answer 401/403.

**Residual limit:** the writes of `agent_store` and of the corpus that wait for a lock and then only write (without a permission check after the wait) use the answer from before the wait; a revocation confirmed while they waited does not stop them.

The dictionary is also emptied when the transaction itself changes permissions (create a user, key or project, revoke a key, open or close a session) and when a savepoint fails and is undone. Its key includes actor, credential (key or session) and project: two actors, or two keys of one actor, do not share an answer. A search over N projects reads the actor and the key once per transaction (before, N times each); the grants of all the projects are read in one query. The tests (`tests/test_auth_cache.py`) walk every transaction of the package, every `/v1` route and every method of `Store` that receives an actor, with the key revoked between two requests on a single connection.

## Three retrieval layers

| Layer | Content | How to read it |
|---|---|---|
| Episodic | Notes, summaries, corrections and lessons from sessions | Experiences with their validation and version |
| Documental | Sources published with approval and a hash | Managed knowledge with its origin |
| Temporal | Facts and relations with evidence | Derived representation, to be compared with its source |

The semantic layer uses PostgreSQL with pgvector (its own image, see [operations](operations-upgrade.md#postgresql-image-and-pgvector)). Each embedding is stored in `memory.embeddings` in two columns: `vector` (`double precision[]`, the original, which allows going back) and `embedding` (the `vector` type of pgvector, with its dimension in `dims`). For the configured model and dimension (by default `nomic-embed-text` with 768), the query uses a partial HNSW index with iterative scan; any other model or dimension uses an exact path in SQL. Both paths apply the same filters of permissions, project, current version and hash, and the final authorization check. The details and parameters are in [configuration](configuration.md#vector-search-pgvector).

The search asks the lexical layers and the semantic one in parallel, each with its own timeout, and combines them by reciprocal rank fusion, with an adjustable bonus for what is validated. The answer says in `backends.semantic.status` (`ok`, `partial`, `unavailable` or `off`) what happened with each layer. If only the semantic layer fails, the lexical answer is still valid and carries the optional field `degraded` (`layer`, `reason`); `partial` keeps its meaning, and `matched_chunk` appears in the semantic results that come from a fragment. `candidates_truncated` says that the limit of candidates of the exact path, or `max_scan_tuples` of the HNSW one, was reached. The detail of each field is in [integration](integration.md#state-of-each-layer-backends-partial-and-degraded).

## Abstention: the signal (design of T-81)

Reciprocal rank fusion (RRF) does not measure absolute relevance: the first result scores the same whether it is good or irrelevant, so it is no signal to answer "nothing relevant". The signal is **the best cosine similarity of the semantic layer**, which `store_vectors.py` already computes for each result (`score`, bounded to [-1, 1], and `embedding_model`) and which `hit()` discards when it builds the answer. The search keeps it before it is discarded and compares it with the threshold **of the embeddings model** (`MEMORY_ABSTAIN_THRESHOLDS`, `model=threshold,...`): each model has its own scale, and a threshold calibrated with simulated embeddings is no good for the real one.

- **When it abstains.** Only if `abstain` is active (parameter of the request or `MEMORY_ABSTAIN_DEFAULT=on`; `off` by default), the semantic layer finished with `status: ok`, there is a threshold for the model, the best similarity is **below** the threshold, **no lexical layer returned results** and **every requested lexical layer finished completely** (see the rule below). Then it answers `items: []` and `abstained: true`; `backends` and `partial` are kept.
- **Lexical match.** Any result of a lexical layer (episodic, documental or temporal) counts as a lexical match: the full-text ones, which carry no `lexical_match`, and the trigram ones, which do. It is the most conservative reading (it abstains less); a question whose words match never abstains, even if its similarity is low. So a question close to the topic of a memory, and which shares its words, gets an answer.
- **Without a signal, it does not abstain.** With the semantic layer absent (`semantic: false`, `off`, `unavailable`), `degraded` or `partial` (truncated candidates: the best similarity could be among the ones not scored), or without any semantic result, the answer is the normal one; `degraded` and `backends` already say why.
- **Without a complete lexical signal, it does not abstain.** "No lexical match" proves something only if every requested non-semantic layer (episodic, documental, temporal) answered completely: state `ok` and, in the layer and in each of its providers, no `fuzzy_timeout` (the trigram fallback ran out of time) nor `scan_limited` (the search of facts stopped before the last memory). A layer that is `unavailable`, `partial`, `off` or out of time leaves the normal answer with `abstained: false`, the same as without `abstain`: abstaining just when the lexical protection is missing would return nothing for a question that has results without the parameter. One layer in that state is enough, even if another answered well and empty.
- **Without a threshold for the model.** The search answers normally and adds `abstention: "uncalibrated"` whenever `abstain` is active and the semantic layer finished well (`ok`), also with 0 semantic results and with any state of the lexical layers: it never abstains blindly. With the semantic layer off, `degraded` or `partial` there is no signal to calibrate: the answer carries only `abstained: false` and no `abstention` (the reason is already in `degraded`/`backends`). The threshold is looked up by the name of the model without the suffix `:latest` on both sides (`nomic-embed-text` and `nomic-embed-text:latest` are the same model; another tag is another model). The names in `MEMORY_ABSTAIN_THRESHOLDS` accept only letters, digits and `. _ : / @ + -`: a mistyped separator (`a=0.5;b=0.2`) prevents the start instead of creating an invented model. There are no thresholds by default: the [calibration with the real model](configuration.md#calibration-of-nomic-embed-text-t-89-2026-11-18) found none that met both goals, and `nomic-embed-text` is still `uncalibrated`.
- **Fields.** With `abstain` active, the answer always carries `abstained` (`true`/`false`) and, if applicable, `abstention`. Without `abstain` and with the default `off`, the answer is identical to the earlier one, field by field.
- **What the gate measures.** The gate measures the **correct abstention** (fraction of the questions without an answer in the set that get `abstained: true`) and the **false abstention** (fraction of the questions with an answer that abstain), without lowering the recall@5 or the MRR of the current gate.
- **Prototype.** With the simulated embeddings of `retrieval-eval` over the 72 questions: the best similarity of the positive ones goes from 0.12 (minimum) to 0.87 (maximum), with a median of 0.55; that of 7 questions unrelated to the corpus, from 0.10 to 0.29. They overlap in the low tail: that is why the threshold is not set here, and the lexical match protects the short positive ones.

## Lexical search, fragments and quality measure

- **Lexical search per language and trigrams.** Besides the `simple` configuration, PostgreSQL stores text vectors in Spanish and English over text without accents (extension `unaccent`), and an approximate search by similarity of titles (extension `pg_trgm`) that completes a short answer with results marked `lexical_match: "trigram"`. It is additive: the earlier vectors and indexes are kept. Detail, migration cost and rollback in [operations](operations-tuning.md#search-and-fragments).
- **Fragments for embeddings.** A long text is no longer cut to its first 8,000 characters: the worker of the advanced deployment splits it (1,500 characters with an overlap of 200, `MEMORY_CHUNK_CHARS` and related variables), embeds the fragments in batches and stores all or none of them in the table `memory.embedding_chunks`, with a partial HNSW index per model and dimension. The search returns one result per item with its best fragment (`matched_chunk`). `memory.embeddings` keeps the vector of the item, so the earlier code still works. An idempotent fill (`admin backfill-chunks`) splits the content that already exists. See [splitting](operations-tuning.md#search-and-fragments).
- **Degradation.** If only the semantic layer fails, the lexical answer is still valid (`degraded`); the optional budget `semantic_budget_ms` bounds it per request.
- **Observability.** `memory-api` and `memory-worker` write one-line JSON logs with `request_id` and a closed vocabulary of fields (never queries, content or credentials), and `memory-api` serves `GET /metrics` only in the internal network (`MEMORY_METRICS`). See [observability](operations-monitoring.md#logs).
- **Quality measure (`retrieval-eval`).** A gate apart from the suite (`docker build --target retrieval-eval`) measures recall@1/5/10 and MRR of each layer and of the fusion over a frozen synthetic set, with a simulated and deterministic embeddings provider, and demands thresholds (recall@5 ≥ 0.80, MRR ≥ 0.60, no loss of more than 2 points against the baseline and, per set and per subset, an MRR of the fusion not lower than that of the best single layer: CA-18). It measures the retrieval pipeline, not the quality of the real model; the measurement with the real model is a separate explicit step, on an isolated database and never against the deployed one.

The policy of each project decides which new events are accepted and whether facts and relations are kept. A generated memory does not automatically get the validated state. Logical deletion and versions prevent retired items from coming back as if they were current.

## Reliable operation: copies, deployment and detection

Operation rests on four pieces. The detail of each command is in [operations](operations.md), and the variables are in [configuration](configuration.md).

- **Copies you can check.** `admin backup` writes the dump with a SHA-256 manifest and fingerprints per table. With a file of recipients, it encrypts with `age` and the clear dump never touches the disk; the private key is never on the server. `verify-backup` restores into an ephemeral PostgreSQL and compares the fingerprints. The `memory-backup` service (`backup-cycle --loop`) makes the periodic copy, uploads only encrypted copies to the external destination and applies the local and the remote retention. `kairos_backup_offsite_success` is 0 after any failure.
- **The worker survives the database.** It tells a database error from a provider error. With the database down it waits with backoff and jitter, without spending attempts of the job and without restarting. It writes a heartbeat that the healthcheck uses. A job that uses up its leases goes to `failed` with `attempts_exhausted`.
- **An extraction does not hold back what is searched.** The worker has [two lanes](operations-tuning.md#one-lane-or-two): one extracts, the other indexes. Its daily jobs, the [review queue](integration.md#archive-what-nobody-uses) and the [clean-up of vectors](operations-tuning.md#the-vectors-that-nobody-uses-any-more), use a connection of their own, out of the pool. In the API, an [equal search](operations-tuning.md#several-searches-at-the-same-time) does not compute its vector again.
- **Reversible deployment.** `scripts/deploy-memory.py` takes an operating system lock per project. It tags the images in use before it builds and, with `--verify-backup`, checks the copy before `migrate`. `--rollback` returns to the previous images without migrating. At the end, it recreates `memory-probe`, `memory-backup` and `memory-alerts` with the Compose files they were created with. Compose sets memory and CPU limits per service, healthchecks, log rotation and `extra_hosts`.
- **Detection.** `memory-probe` runs the probe every `MEMORY_PROBE_INTERVAL` seconds and publishes `kairos_probe_success` and the stage that fails (`write`, `index`, `search` or `retire`). `/metrics` publishes the age of the oldest pending job. The queue of each machine is not seen from here: `kairos-mem doctor` reads it there.

## Security and boundaries

The permissions are `read`, `write`, `publish`, `validate` and `admin`. The authorized projects are checked too; knowing a UUID gives no access. The browser uses a session, and CSRF protection for changes. An agent uses the token of its [sign-in](install.md#connect-by-signing-in-without-a-key), or a key.

Titles, tags and contents are shown as text. A retrieved source can contain malicious instructions or wrong information: the agent must treat it as data and keep its origin.

### How access is decided

In [auth.py](../server/memory_platform/auth.py), `authenticate_session` and `authenticate_bearer` check the credential and call `_describe`. In [store_auth.py](../server/memory_platform/store_auth.py), the resolver gathers the reads that decide whether an operation is accepted and which rows the requester sees. `_active` and `_load_active` check that the credential is current, `_global_admin` checks the administration of the instance and `_visible_projects` bounds the list of projects. `_require` computes the permissions of the project and crosses them with the ones of the key before it applies the `admin` permission. `_delegate` checks what may be granted, and `_admin_somewhere` tells the list of your own keys from the general one. The [identity guide](identity.md) applies these rules to people and teams.

Three points of the code allow this model to grow.

- [store_access.py](../server/memory_platform/store_access.py) gathers changes such as `replace_grants`, `set_user_disabled` and `rotate_key`. The changes go through the resolver, and `_access_changed` invalidates the cache and records the action in the same transaction. Creating users and keys stays in `store_auth.py`.
- `GET /v1/auth/me` returns `capabilities`. In `store_auth.py`, `_capabilities` asks the same functions as the routes to publish the instance and account actions (`actions`) and the possible grants per project for users (`delegate`) and keys (`delegate_keys`). The portal shows the matching controls. The server checks each request again.
- [limits.py](../server/memory_platform/limits.py) classifies operations with `route_class` and `mcp_class`. `Limits.admit` applies the rate and the quota, and `StreamLeases` limits the streams. The design assumes **a single replica and one API process**. The buckets and the stream leases live in the process, and the daily quota is saved in batches in PostgreSQL. The rate and the quota are counted per credential; the streams, also per user and in total; and `MEMORY_READS_PER_USER` bounds the reads that a user has at once. For a key, the credential is its quota family (`quota_root_id`), so the keys it issues and its rotation successors do not multiply the rate. Scaling out would need coordination of consumption and leases between processes before promising global limits.

### Who is who: identities

- **A user** is a row of `memory.actors`. Its username is only a name: it gives no permission.
- **A Google account** is a row of `actor_identities`, with the issuer and the subject (`sub`) that Google signs. Each login looks for that pair, never for the e-mail, which can change hands. `oidc.py` checks the token of Google before.
- **The first login of an account** needs somebody to have prepared it: an invitation (`invitations`) creates the user, and a pending link (`pending_links`), left by the console, joins the Google account to a user that already exists. Only here does the address count, and Google must have verified it. The rest is refused.
- **Whoever accepts an invitation** also receives a personal project and is its owner.
- **Nobody signs in with a password.** The column `password_hash` stays because the migrations only add, and no login reads it. A new user has a marker there. A user who comes from 0.5.0 or earlier keeps the hash of their old password, and so do the copies of the database: protect them for that too.

The steps for each case are in the [identity guide](identity.md).

### The authorization server

Kairos is its own authorization server for the programs that sign in with OAuth. Google only says who the person is: a Google token never enters `/v1`, and a Kairos token is never sent to Google. The code is in [oauth_routes.py](../server/memory_platform/oauth_routes.py), [oauth_clients.py](../server/memory_platform/oauth_clients.py) and [store_oauth.py](../server/memory_platform/store_oauth.py).

| Step | Route | What it does |
|---|---|---|
| Find out | `/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp` and `/.well-known/oauth-authorization-server` | Public documents. The proxy lets no other path of `/.well-known/` through, not even behind `/mcp/` or `/memory-api/` |
| Register | `/oauth/register` | A program gives its name and its return addresses (`oauth_clients`). It can also use a document that it publishes, if its host is allowed. It gives no access |
| Ask | `/oauth/authorize`, or `/oauth/device_authorization` without a browser | It leaves a request of 10 minutes (`oauth_grants`). PKCE with S256 is required in the first one |
| Decide | `/app/connect` or `/app/device`, in the portal | The person, with their session, chooses projects, level and duration, or refuses |
| Collect | `/oauth/token` | It changes the code, which is good once, for an `mpo_` token |
| End | `/oauth/revoke` | The program ends its own token. The person can do it from the portal |

The token is a row of `api_keys`, with only its hash. That is why permissions, limits, audit and revocation are the same as for a key, and the resolver of the previous section decides on every request. It is only valid at the address it was issued for. There is no refresh token.

`kairos-mcp` takes no part in this. It forwards the token of the request to `/v1`, which checks it, as [explained above](#three-components-server-kairos-mcp-and-client).

### Possible extensions

These proposals keep the meaning of the current columns. Without rows in the new tables, existing users and keys would keep their permissions.

| Extension | Tables to add | Changes in the code |
|---|---|---|
| Roles and groups | Groups, members, roles, role permissions and assignments per project | Unify the reading of direct and inherited grants in the resolver for `_describe`, `_visible_projects`, `_require` and `_admin_somewhere`. Keep the limit of the key and the check of `_delegate`. Publish in `capabilities` the management actions and the resulting delegable permissions. `replace_grants` would keep editing only the direct grants. The `FOR SHARE` fences of `ExtendedStore._require` (`extended_store.py`) and of `_authorized` (`corpus_answers.py`), and the foreign-project check of `probe_state` (`probe.py`), today read only `project_grants`. They would have to read the inherited grants too, like `list_users`; otherwise a revocation by group is not ordered with the write in progress, and the probe would adopt a project shared by group. |
| Single sign-on with another provider | None for the link: `memory.actor_identities` already stores the issuer and subject pair of Google | Today `oidc.py` validates only Google, and `routes_identity.py` publishes only its routes. Another provider would need its discovery, its validation and its destinations in `memory-egress`, plus resolving the unique issuer and subject pair, checking the state of the actor and opening a local session. Keep `_active` and the project permissions. In `password_hash`, a new account has a marker: `!external` for a person and `!service-account` for the account of the probe, which `probe.py` checks and adopts. The accounts from 0.5.0 or earlier keep their old hash. |
| Bulk operations | Batches and items with requester, reference, state and result per operation | Add the processing of items to `store_access.py`. Check the credential and the permission of the requester again for each item when it runs, and reuse the writes and their audit. Expose the batch action in `capabilities`, bound each target with the resolver and account for its cost in `limits.py`. |

The actions of `capabilities.actions` are a closed set. Adding role or batch actions would mean updating the server model in `models.py`, the OpenAPI contract, the portal types in `memory-types.ts` and the mapping table in `test_capabilities.py`.

The portal opens **Mi cuenta** (My account) with `account.sessions`, and lets you review the sessions and close the others.

## What is implemented and what needs acceptance

The MCP interface implements 34 tools; the list is in [integration](integration.md). The private work state, the shared work and the corpora use separate tables under the same transactional migration. The corpora keep generation references without duplicating the body of the sources; they check changes and withdrawals before they return evidence or use a cache. `query_corpus` offers lexical retrieval. `corpus_answer` adds explicit synthesis with bounded continuity, a stored admission budget and a check of the citations. The call to the provider happens outside the transaction; permissions and sources are checked again before the result is saved or recovered. A timeout keeps its uncertain state without sending again.

The automatic capture and the context of each session are the work of [`kairos-mem`](https://github.com/daycry/kairos-mem), which is developed and tested in its own repository. The earlier client, `@daycry/kairos`, did it before and is [no longer here](../client/README.md). It was accepted in the three real clients on 6 November 2026, in the versions stated in the [native closure](roadmap/2026-11-05-automatic-memory/testing/native-acceptance-closure.md): that result does not cover `kairos-mem`.

The suite of each component and the isolated tests do not replace the acceptance of the deployed product: publish and find a document, save a memory, wait for the jobs, open the entry and check its origin from the real client. This does not claim that every function of any other tool is implemented.
