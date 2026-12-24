**English** · [Español](install.es.md)

# Connect a client through MCP

If you use the [Docker or Portainer package](server-install.md), finish the setup before you install the client. To connect without a key, **Proyecto → Conectar agente** (Project → Connect an agent) gives you the commands to copy. With a key, copy the origin of the portal from **Otro programa, o una automatización** (Another program, or an automation) of that page, create a token in **Proyecto → Claves** (Project → Keys) and use it in the client. The temporary code of the assistant expires when the installation ends.

## Connect by signing in, without a key

Claude Code, Codex and OpenCode can enter Kairos from 0.7.0 with your account. You need the address of your Kairos followed by `/mcp`, and access to a project. You do not need the installer of this guide.

| Client | Commands |
|---|---|
| Claude Code | `claude mcp add --transport http kairos https://kairos.example.com/mcp`, then `claude mcp login kairos` |
| Codex | `codex mcp add kairos --url https://kairos.example.com/mcp`, then `codex mcp login kairos` |
| OpenCode | Add the server to `opencode.json`, then `opencode mcp auth kairos` |

For OpenCode, the entry is:

```json
{"mcp": {"kairos": {"type": "remote", "url": "https://kairos.example.com/mcp"}}}
```

1. The browser opens Kairos. If you have no session, sign in with Google.
2. Check which application asks. Choose the projects, reading or writing, and 90, 180 or 365 days. Press **Permitir acceso** (Allow access).
3. Go back to the client. `claude mcp list`, `codex mcp list` or `opencode mcp list` shows the connection.

**When the time ends**, or if you revoke the access, the client gets a 401: sign in again. OpenCode asks first whether to do it: answer **Yes**. To revoke it, open **Mi cuenta** (My account). Signing out of Codex or OpenCode only forgets the token on that computer: revoke it in the portal too.

**Other cases:**

- To show the agent only the eight usual tools, use the [short list](integration.md#short-list-of-tools-for-agents).
- For the automatic memory of each session, use [kairos-mem](https://github.com/daycry/kairos-mem).
- For CI, or a program that cannot sign in, create a token in the portal and continue with this guide.
- Which applications may register, and Cursor: [OAuth applications](configuration.md#oauth-applications).

## Requirements

The rest of this guide is about the installer, which connects with a key.

You need Node `>=20.12.0`, an existing consumer project, a reachable Kairos address, an authorized remote project and a key with its permissions. An administrator creates the project and the key from the panel. If you are going to capture memory, they must also enable a compatible policy.

This guide covers the `@daycry/kairos` client, which connects to the server with a key. For a memory on your computer, which can also sync with this server, look at the [kairos-mem](https://github.com/daycry/kairos-mem) plugin.

The package configures Claude Code, Codex or OpenCode. It does not configure other desktop applications, even if they share a brand with a client. It does not change their trust or approval decisions. It needs neither Python nor access to the disk of the server.

The address for the installer is the base, for example `http://127.0.0.1:5173` on the local machine or `https://kairos.example.com` on a remote server. Do not add `/app/`, `/v1` or `/mcp/`; the bridge builds the MCP path. Remote access requires HTTPS. Local HTTP is allowed only for loopback.

Save the key without the `Bearer` prefix, quotes or JSON in a private file outside the consumer repository, for example `C:/Private/kairos-agent.key`. Only the user of the client and the relevant administrators should be able to read the file. Do not paste its value into a command line.

## Available distribution

The package is `@daycry/kairos`, version `0.4.2`. **Version 0.4.2 is not published on npm**, and it works with the 0.7.0 server. A new clone does not contain the generated package, because `client/artifacts/` is in `.gitignore`. To install from a clone, first generate the tarball and then install that file.

Clone the repository and move to the last published version, because `main` can be ahead of it:

```sh
git clone https://github.com/daycry/kairos.git
cd kairos
git checkout $(git describe --tags --abbrev=0 --match "v*")
```

From its `client` folder, generate the local tarball (it publishes nothing). On Linux and macOS, use `mkdir -p artifacts` instead of `New-Item …`:

```powershell
New-Item -ItemType Directory -Force ./artifacts | Out-Null
npm pack --ignore-scripts --offline --pack-destination ./artifacts
```

Then, from the root of this repository, check its version:

```powershell
npx --offline --yes --package ./client/artifacts/daycry-kairos-0.4.2.tgz kairos --version
```

`--offline` avoids the registry. The file must exist (the previous command creates it); this option does not download it or replace the delivery of the tarball. Version 0.4.2 passed `npm run release:check` locally, including the installation without a network and with an empty cache. Repeat the check if you change the files of the package.

## Preview and install

Example for the three clients of a consumer project:

```powershell
npx --offline --yes --package ./client/artifacts/daycry-kairos-0.4.2.tgz kairos install --client all --root C:/projects/my-project --url http://127.0.0.1:5173 --project my-project --key-file C:/Private/kairos-agent.key --opencode-version 2 --dry-run
```

Review the target, the remote project and the planned files. To apply, replace the final `--dry-run` with `--yes`. The first `--yes`, before `--package`, belongs to npx; the last one confirms the Kairos installer. `--dry-run` wins over `--yes`, and neither changes files nor calls the server.

You can install a single client by changing `all` to `claude`, `codex` or `opencode`. `--root` is the folder of the consumer project, not the one of the server. For a new OpenCode, give its format with `--opencode-version 1` or `2`. In an existing configuration, the installer can infer the format when it is unambiguous.

In an interactive terminal, `kairos install` asks for the missing data and shows the preview. Without an interactive terminal and without confirmation, it stays in preview. A conflict with an existing Kairos entry needs an explicit replacement with `--replace`, which keeps a previous copy; do not force conflicts without reviewing the existing configuration.

## Files it generates

| Client | File | Entry |
|---|---|---|
| Claude Code | `.mcp.json` | `mcpServers.kairos` |
| Codex | `.codex/config.toml` | `[mcp_servers.kairos]` |
| OpenCode 1 | `opencode.json` | `mcp.kairos` |
| OpenCode 2 | `opencode.json` | `mcp.servers.kairos` |

The configuration runs Node with a stable copy of the bridge in `.kairos/runtime/0.4.2/`. It does not depend on the temporary npx cache. `.kairos/installation.json` stores the address, the project, the path of the key and the hashes of the runtime; it does not store the secret.

The copies are in `.kairos/backups/`. They can contain earlier sensitive configurations: protect them. The installer keeps the entries of other MCP servers and foreign settings. If it finds JSONC, or a TOML structure it cannot update safely, it rejects the change before writing; adapt the configuration yourself and preview again.

## Check the connection

After you install, you can run the persistent runtime from the consumer project:

```powershell
node .kairos/runtime/0.4.2/bin/kairos.mjs doctor --root .
node .kairos/runtime/0.4.2/bin/kairos.mjs doctor --root . --online
```

The first check validates files, hashes and local configuration. The second one initializes MCP and asks for tools and projects. It only reads: it creates no memories, publishes no documents and does not test the generation worker. A `ready` state means that those checks finished; it does not certify the full acceptance of your client.

Reopen the client if it needs to reload its servers. Check that `kairos` appears, authorize its connection with the rules of the client and ask it to list projects. Then search in an authorized project and open a detail. To check writing, use only a test project with capture allowed, record an authorized summary, wait for `event_status` and find it again. [Integration](integration.md) describes the steps.

## The three components and the MCP path

Kairos is three components: the server (`memory-api` and `memory-worker`, the only one with access to PostgreSQL), **kairos-mcp** (`memory-mcp`, the service that publishes the 34 MCP tools and translates them to `/v1`) and the client (this package, the CLI and its stdio bridge). The server and kairos-mcp share a version, today 0.7.0; the client has its own, today 0.4.2. To install a client you only need the base address of the server and a key: the bridge builds `/mcp/`, and the web proxy routes it to kairos-mcp, which uses your same key against `/v1`. `doctor --online` checks that path.

The internal MCP of `memory-api` (`:8790/mcp/`) has been deprecated since 0.4.0. Version 0.7.0 keeps it in the advanced deployment, mounted while `MEMORY_MOUNT_MCP` is `1` (its default); the quick package unmounts it. Version 1.0.0 will remove it. A client installed with this version does not use it. If you have an old connection that points to `http://127.0.0.1:8790/mcp/` or to `/memory-api/mcp/`, install again with the base address of the web (`install --replace`); the migration guide and the way to find the stragglers are in [Integration](integration.md#the-internal-mcp-deprecated-removed-in-100) and [Operations](operations-upgrade.md#retire-the-internal-mcp).

## Recover a local installation

```powershell
node .kairos/runtime/0.4.2/bin/kairos.mjs recover --root . --dry-run
node .kairos/runtime/0.4.2/bin/kairos.mjs recover --root . --yes
```

The recovery checks hashes and targets. If someone edited the file after the installation, it can refuse the restore to avoid overwriting that work. Solve that conflict by reviewing the copy, not by deleting the whole configuration of the clients.

`recover --unlock` is only for an installation lock whose process is no longer alive. It does not automatically remove locks that are corrupt or have an unknown owner. It has nothing to do with database locks or with central processing.

## Optional automatic capture and context

The basic MCP connection stays without capture. To install the lifecycle too, add `--capture summary --context auto` to the preview. To update an existing installation, select all its clients and add `--replace`. The server must allow capture in that project, and the key needs `read` and `write`; the installer does not change that policy.

```powershell
npx --offline --yes --package ./client/artifacts/daycry-kairos-0.4.2.tgz kairos install --client all --root C:/projects/my-project --url http://127.0.0.1:5173 --project my-project --key-file C:/Private/kairos-agent.key --opencode-version 2 --capture summary --context auto --dry-run
```

Replace the final `--dry-run` with `--yes` after you review it. The effective policy is the stricter one of client and server.

| Option | What it keeps or asks for |
|---|---|
| `--capture off` | No new event; the default |
| `--capture summary` | Technical metadata of tools and sessions; summaries only when the sender explicitly provides `summary` |
| `--capture full` | Also inputs and results of accepted tools, prompts and the final answer when the native event provides them; it requires `full` on server and client |
| `--context off` | Injects no context automatically; the default |
| `--context auto` | Finds up to five current sources of the project, without calling the model and without a local cache of context |

`summary` does not transcribe conversations, and does not turn a final answer into a summary on its own. A technical event requests neither LLM extraction nor embeddings, even with embeddings enabled on the server. An explicit summary, or a final answer accepted in `full`, requests generation in the worker; the derived lessons can produce embeddings and stay without automatic human validation. Manual notes and documents keep their usual indexing. The OpenCode adapters do not read the history to make up a summary when they receive `session.idle`. Recognised credential fields, prefixed assignments such as `DB_PASSWORD`, nested or serialized JSON and `<private>` blocks are redacted before they are stored. This does not guarantee that every arbitrary secret is recognised. Review which tools a project can use before you authorize `full`.

The hooks are merged into `.claude/settings.json` and `.codex/hooks.json`. OpenCode 1 loads `.opencode/plugins/kairos-memory.js`; OpenCode 2 loads `.opencode/plugins/kairos-memory/index.js`. Keep the native trust review: in Codex, review `/hooks`; Kairos does not approve hooks or change the trust store. The local Codex hooks need local orchestration. If there are inline hooks in `.codex/config.toml`, the installation stops so that you merge them yourself. Do not delete that configuration to force it.

To validate the full cycle in this checkout there is a rehearsal separate from your work projects: [context and capture in the three clients](roadmap/2026-11-05-automatic-memory/testing/native-automation-matrix.md). It tests a temporary marker through the initial context without allowing tools, and compares the capture with stored events and receipts. The helper creates limited keys, keeps private journals and retires only its synthetic marker. A ready doctor, an answer of the model or exit 0 do not replace that acceptance.

The queue is stored outside the project: by default in `%LOCALAPPDATA%/Kairos/memory/<binding>` on Windows and `~/.local/state/Kairos/memory/<binding>` on other systems. You can choose another private base with `--state-dir`. Do not place it in a shared or synchronized folder; protect it with the permissions of the system. The preview does not create the queue. Each combination of folder, server, project and key file has a different queue; changing that combination does not silently migrate old deliveries.

A local Node process receives authenticated IPC only on `127.0.0.1`, keeps the queue and talks to MCP. The hook does not call the server directly and does not wait for the model. It does wait for a bounded IPC answer, which can include remote checks of permissions and context; a slow network can use up that budget. The dispatcher limits its network time and ends after fifteen minutes without hook activity. Accepted deliveries survive on disk and resume at the next event or with `sync`:

```powershell
node .kairos/runtime/0.4.2/bin/kairos.mjs sync --root .
node .kairos/runtime/0.4.2/bin/kairos.mjs status --root .
```

`sync` starts the dispatcher if it is missing and requests background processing; its answer does not mean that the whole queue has finished. `status` asks an active dispatcher and shows counters and the twenty most recent local receipts, without bodies or keys. If the dispatcher has already ended for lack of activity, run `sync` first.

| State | Meaning |
|---|---|
| `pending` | Waiting to be sent |
| `unknown` | An uncertain delivery needs reconciliation |
| `accepted` | It has a receipt; it may be waiting for central jobs |
| `complete` | All the jobs of the receipt were verified |
| `retired` | The version was superseded |
| `failed` | It reached the limit of attempts or a central job failed; it stays out of the automatic rotation |
| `processing_failed` | Counter of accepted receipts with failed jobs; look up their IDs with `event_status` |

The queue holds 200 pending bodies, 10,000 records and 8 MiB. When it needs room, it compacts only finished receipts without a body. It never evicts deliveries that are uncertain, failed with content or pending. Without recoverable room, it refuses new entries with a diagnosis. Sending is limited to five attempts per event; the wait is per record, so the rest of the queue moves on. It first reconciles with `event_status(event_id, project_id)` and only repeats the original event after a confirmed absence. A permission or network failure never counts as an absence. After a receipt is compacted, another call with the same event must verify its remote `capture_hash` before reusing it. An old receipt without that hash needs a review; it does not cause a blind resend.

The v2 outbox keeps private bodies in `sources/`, apart from the metadata journal. It confirms the receipt on disk before it removes the body, and recovers that order after a crash. Periodic checkpoints avoid rewriting the whole queue on each acceptance. A v1 queue is migrated with its original event, date and identity. Do not edit those files by hand.

If the policy goes down from `full` to `summary`, the pending full bodies are not sent and wait for another check. If the server is unavailable before permissions are checked, no new content is accepted. There is no offline capture with assumed permissions, and no injection from a copy of the context after a revocation. If the client gives no stable event identifier, one is assigned per call; retransmissions of the same entry keep that identifier, but two indistinguishable native calls are not deduplicated by content.

To solve `failed`, first look at `event_status` and at the error of the job. These local operations need the original UUID and an explicit confirmation:

```powershell
node .kairos/runtime/0.4.2/bin/kairos.mjs queue-retry --root . --event-id UUID --yes
node .kairos/runtime/0.4.2/bin/kairos.mjs queue-retire --root . --event-id UUID --yes
```

`queue-retry` reconciles again: an event that was already accepted only asks for its receipt, without publishing the body again or relaunching a failed central job. `queue-retire` accepts `pending`, `unknown` and `failed`; it abandons the local delivery and removes its body. It also works with automation off and without a dispatcher: it takes the exclusive lock of the queue. It does not delete memory from the server, and an `unknown` delivery may have been accepted there. Keep its identifier to investigate. It neither changes nor reactivates consent.

When you withdraw consent, the bodies accepted earlier are kept until you reconcile or retire them explicitly. If you allow `full` again, compatible pending ones can be sent; review their IDs and use `queue-retire` before you reactivate if you no longer want to deliver them. A privacy update does not rewrite pending events: they must keep their identity and content for the reconciliation.

If a body is missing, or its hash or JSON fails, only that row goes to `failed` with `capture_source_corrupt`. The context and other deliveries can go on. No invented content is rebuilt or resent; `queue-retry` requires you to repair the source, or you can retire that row. A corrupt journal or corrupt global metadata still stop the queue, to protect identities and authorization.

The API answers 422 `invalid_capture_text` when embedded JSON exceeds the rescan budget of four times the length of each string, or eight levels of nesting. The client applies the same budget to the serialized `content`. A 422 `invalid_capture_text` on delivery is counted, and the capture is retired without a retry.

The dispatcher accepts up to 64 captures and 8 MiB in memory. If either limit is reached, it answers `ipc_busy` and counts the discard. `kairos status` and `kairos doctor` show `capture_discarded` and `capture_discard_error_code` of the active process. `doctor` stays in `degraded` while there is an `admission_error_code`, which clears after a correct entry.

The automatic context searches for alternative terms (`match_mode=any`), excludes `agent-activity` and limits the result to five sources and 5,000 characters. Normal search keeps `match_mode=all`. Since version 0.3.0 the automatic context also asks for the semantic layer (`semantic: true`, the hybrid combination of the server). The client makes a single request to the server and waits 1.8 s at most (the hook, 8 s). With it, it sends `semantic_budget_ms: 1100`, the budget of the semantic layer: if it runs out, the server itself answers with the lexical results and `degraded` (`reason: timeout`), without a retry of the client. The server only stops waiting for the provider (it cancels its own HTTP request); Ollama can finish the computation it had started. If the server reports `degraded` (`timeout`, `provider_error`, `store_error`, `no_vectors` or `embeddings_disabled`), the field travels as it is in the evidence. Any other failure (authorization, network, timeout of the client) still makes the context fail; it is not hidden. The server limits its own wait for query embeddings with `MEMORY_EMBED_QUERY_TIMEOUT` (10 s). The sources are untrusted text, with their origin; the client must not turn them into instructions. This delimitation does not guarantee immunity to malicious instructions inside a document.

## Update an earlier installation

First update the server and verify the contract with `doctor --online`. Then close the affected agent sessions and let the previous dispatcher end (fifteen minutes without activity). Check that no active owner process remains before you migrate a queue. Do not run different dispatcher versions on the same partition.

You can update to 0.4.2 from versions 0.1.0 to 0.1.6, 0.2.0, 0.3.0, 0.4.0 and 0.4.1 with `install --replace`, selecting all the managed clients. The preview and the apply step check that the previous dispatcher has stopped; an active owner produces `dispatcher_upgrade_requires_stop` before the configuration changes. Keep the clients closed during the whole operation. Preview and apply with the same URL, project, key file and private folder. Keep the previous runtime for recovery. Unknown versions are rejected. The physical Node executable chosen at installation is recorded; OpenCode can use its own runtime without changing that Node. If the location of Node changes, repeat the installation explicitly.

IPC v2 ties the endpoint to the version of the runtime. `doctor` reports `version_mismatch`, and the hooks reject `dispatcher_version_mismatch` without contacting the old daemon or keeping it alive. Wait until it closes, with the clients stopped; do not remove its lock or start two versions at once.

Local requests and answers use authenticated AES-256-GCM envelopes, with separate keys per direction, a random IV and a link to version, project/connection, path and a fresh request identity. The private secret of the endpoint is never sent to the port. A foreign process that reuses an obsolete port does not receive the prompt in clear and cannot provide valid context. This protects the channel; pending bodies on disk need the private permissions described above. It does not protect against another process that can already read the secret of the same user. There is no automatic compatibility with plain-text IPC.

An active lock is respected. The recovery of an obsolete lock is serialized with `queue.recovery.lock`. If the owner falls while it holds that guard, automatic recovery stops. Before any manual action, close clients and dispatchers, check their PIDs and make a private copy of the partition; remove only the guard whose lack of an owner you have checked. Do not delete `queue.json`, `queue.jsonl` or `sources/`, and do not remove a lock while a process is active. If in doubt, keep the state and ask for a diagnosis.

To deactivate it, preview another installation with `--capture off --context off --replace` and all the managed clients. Its own handlers are removed and its own adapter becomes inactive; foreign settings and receipts are kept. Contract tests, and a real hook process with PostgreSQL, do not replace the acceptance inside each client version.

Integration references: [Codex hooks](https://learn.chatgpt.com/docs/hooks), [Claude Code hooks](https://code.claude.com/docs/en/hooks), [OpenCode 1 plugins](https://opencode.ai/docs/plugins/) and [OpenCode 2 plugins](https://dev.opencode.ai/v2/docs/build/plugins/server/).

## Limits of the installer

Local code navigation is an option separate from capture: `--code-analysis on` adds local tools to the proxy and fixes its root. The default is `off`. Changing it needs `--replace` and all the managed clients. It neither explores nor publishes the whole repository. The current version states its lexical limits explicitly: [local analysis](code-analysis.md). To review the artifact, and to tell a local installation from public availability, see [CLI release](release-cli.md).

It does not create users, keys or projects; it does not start Docker or the clients, and it does not read transcripts. The basic installation prepares MCP; the hooks need the options above. The integration that decides when to call `remember` must respect authorization, privacy and stable identities. The package has not been published on npm yet.

Source: [package guide](../client/README.md), [manifest](../client/package.json) and [executable entry](../client/bin/kairos.mjs).
