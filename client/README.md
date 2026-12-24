**English** · [Español](README.es.md)

# Kairos CLI

Node installer and local MCP bridge for **Claude Code, Codex CLI and OpenCode**. Each agent starts a small stdio process that talks to the authenticated MCP of Kairos with a key. The extraction, the indexes and the memory stay in the server.

> **This is the earlier client.** The recommended plugin for agents is [`kairos-mem`](https://github.com/daycry/kairos-mem), which keeps the memory on your computer. It also syncs with the server from 0.7.0. This client connects an agent with a key, for programs that cannot [sign in](../docs/install.md#connect-by-signing-in-without-a-key).

It requires **Node.js 20.12 or later**. It has no npm dependencies, needs no Python and runs no third-party install scripts.

## Distribution status

- Its name is `@daycry/kairos`, version `0.4.2`, and the executable is `kairos`. It works with the 0.8.0 server.
- **It is not published on npm.** A similar name in the registry is not this project. `npx @daycry/kairos install` will only work when it is published.
- **The repository does not contain the package**: `artifacts/` is in `.gitignore`, so you have to build it.

From this folder, build the package (it publishes nothing) and check its version without asking the registry. On Linux and macOS, use `mkdir -p artifacts` instead of `New-Item …`:

```powershell
New-Item -ItemType Directory -Force ./artifacts | Out-Null
npm pack --ignore-scripts --offline --pack-destination ./artifacts
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos --version
```

## Preparation

1. If you have just installed the server, complete the wizard and create the project.
2. In the portal, open **Proyecto → Claves** (Project → Keys) and create a token limited to the projects you need, with the permissions **Lectura y escritura** (Read and write) if the agent also saves memory. With a 0.7.0 server the page is **Configuración → Tokens y claves** (Settings → Tokens and keys). With 0.6.0 or earlier it is called **Claves para agentes** (Keys for agents) and creates a key.
3. Save only the value of the key in a private file **outside the project**, for example `C:\Private\kairos-agent.key`. Do not use the portal cookie.
4. Write down the base URL and the project ID. On the same computer the URL is `http://127.0.0.1:5173`; from another one, the HTTPS address of the server.
5. If you are going to capture memory, turn on the policy of the project in the server. The basic installation captures nothing, and the installer does not change an `off` policy.

## Install

In an interactive terminal, the command asks for what is missing and shows a preview before it applies anything:

```powershell
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos install
```

Without questions and for the three clients, first only the preview:

```powershell
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos install --client all --root C:/laragon/www/my-project --url http://127.0.0.1:5173 --project my-project --key-file C:/Private/kairos-agent.key --opencode-version 2 --dry-run
```

Review the result and change `--dry-run` to **`--yes`** to apply it. The `--yes` before `--package` belongs to npx; the one after `install` belongs to the Kairos installer.

| Option | Use |
|---|---|
| `--client claude\|codex\|opencode\|all` | Clients to configure. Claude means Claude **Code**, not Claude Desktop |
| `--root DIRECTORY` | Consumer project, which must already exist. By default, the current folder |
| `--url URL` | Base URL, without `/app/`, `/v1` or `/mcp/`. Outside your own computer it requires HTTPS |
| `--project ID` | ID of an existing, authorised project |
| `--key-file FILE` | Private file with the key, outside the project. Its content is not copied into the configuration |
| `--opencode-version 1\|2` | Format of OpenCode. Required if it is new; if there is a configuration, it is deduced from it |
| `--capture off\|summary\|full` | Automatic capture. See [Optional automation](#optional-automation) |
| `--context off\|auto` | Automatic context when work starts |
| `--state-dir DIRECTORY` | Another private folder for the capture queue |
| `--code-analysis off\|on` | Local tools to read code, off by default. See [local analysis](../docs/code-analysis.md) |
| `--dry-run` | Preview, without changes or network. It wins over `--yes` |
| `--yes` | Applies the plan without asking |
| `--replace` | Replaces a Kairos entry or runtime in conflict, with a copy first |

Without an interactive terminal and without `--yes`, there is only a preview. The installer does not connect to the server, does not create projects or keys, and does not start the agents.

## What it writes

| Client | File | Entry |
|---|---|---|
| Claude Code | `.mcp.json` | `mcpServers.kairos`, transport `stdio` |
| Codex | `.codex/config.toml` | Table `[mcp_servers.kairos]`, with `command` and `args` |
| OpenCode 1 | `opencode.json` | `mcp.kairos`, type `local`, `enabled: true` |
| OpenCode 2 | `opencode.json` | `mcp.servers.kairos`, type `local`, `disabled: false` |

- Each entry points to the Node you installed with and to a stable copy of this package in `.kairos/runtime/0.4.2/`. It does not depend on the npx cache or on environment variables.
- `.kairos/installation.json` keeps the URL, the project, the path of the key file and the hashes of the runtime. Never the key: the bridge reads it from its file on each request and sends it as `Authorization: Bearer`.
- Copies of the previous configuration stay in `.kairos/backups/`, and `.kairos/.gitignore` keeps them out of Git. They can contain other sensitive settings that you already had: protect the folder and do not synchronise it.
- Other MCP servers and settings are kept. A JSONC or a TOML that cannot be edited safely is refused before anything is touched.

The agent may ask you to approve the server or to trust the project. The installer does not turn off those checks.

<a id="comprobar"></a>

## Check

```powershell
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos doctor --root C:/laragon/www/my-project
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos doctor --root C:/laragon/www/my-project --online
```

The first one is local. `--online` calls `GET /v1/auth/me` with the key and, through MCP, `initialize`, `notifications/initialized`, `tools/list` and the `projects` tool. It requires the eleven basic Kairos tools; if one is missing, the status is `degraded` with `missing_tools`. It saves no note and does not turn on capture.

`ready` confirms the transport, the catalogue and the access to the project. It does not test the writes, the extraction, the worker or the connection inside each agent: open the agent and review its list of MCP tools.

### Warnings of `doctor`

Those of the expired key and the stuck queue leave the status in `degraded`, and the command exits with 1.

| Warning | What happens | What to do |
|---|---|---|
| `key_expires_soon` | The key has less than 14 days left | Rotate it in the portal or with `POST /v1/keys/{id}/rotate`, and replace the file. See [operations](../docs/operations-access.md#keys-of-the-agents) |
| `key_expired` | The key has expired | Create or rotate another one, and replace the file |
| `key_file_synced` | The key file is in a synchronised folder (OneDrive, Dropbox, Google Drive, iCloud Drive) | Move it to a folder that is not synchronised |
| `key_file_acl_open` | On Windows, the permissions of the file give access to a wide group (Everyone, Users, Guests, Network…), or there is no DACL, or it is empty or cannot be read | Leave access only to your user |
| `key_file_acl_unknown` | On Windows, the permissions or the owner could not be read | Check them by hand |
| `capture_queue_stale` | The oldest capture has gone more than 900 s without a delivery | Look at `kairos status`; retry with `queue-retry` or retire with `queue-retire` |

**Permission error on Linux and macOS.** If the key file gives any permission to the group or to others, `install`, `doctor` and the bridge stop with `key_file_too_open` before they send anything. Use `chmod 600 /path/to/the/key`.

**Expiry of the key.** When the server accepts the key, `doctor --online` saves a `credential.json` in the state folder with `key_id`, `prefix`, `expires_at` and `checked_at`, never the key. With that record, `doctor` warns you without a network too. If you change the key, the record is not used until the next check with `--online`. After a 401 it ends with `key_expired` if that record says that the key has expired, and with `key_invalid` in any other case: the server gives the same answer to an expired key and to a revoked one.

**Permissions on Windows.** They are read with `icacls /save` and, when needed, the owner is read with `Get-Acl` of PowerShell, which takes a few seconds. Groups are recognised by their SID, so the language of Windows does not matter. An owner that is one of those groups also counts as open access, unless the `OW` entry (owner rights) takes it away.

**Capture queue.** `doctor` reads it without writing or locking anything, and sends nothing to the server. If there are captures not delivered, it adds `capture_queue` with `pending`, `oldest_pending_seconds`, `threshold_seconds` and `stale`. `KAIROS_QUEUE_STALE_SECONDS` changes the threshold. A queue that cannot be read appears as `"capture_queue": {"status": "unreadable"}` and does not change the status.

## Recover an interrupted installation

The installer checks every destination before it writes, changes each file atomically and keeps a journal. The whole is not a transaction: if a write fails, some changes can be left half done, marked with `partial_installation_recovery_required`.

```powershell
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos recover --root C:/laragon/www/my-project --dry-run
npx --offline --yes --package ./artifacts/daycry-kairos-0.4.2.tgz kairos recover --root C:/laragon/www/my-project --yes
```

- The recovery checks hashes, copies and destinations before it touches anything. If someone changed a destination, it refuses, so as not to lose that change.
- Do not delete the journal or the copies by hand to force another installation.
- If a process died and left `install.lock`, add `--unlock` to the recovery. It only removes the lock if the recorded process no longer exists.

## MCP bridge

`mcp` is the process that the agents start:

```text
node .kairos/runtime/0.4.2/bin/kairos.mjs mcp --url BASE_URL --key-file PRIVATE_FILE
```

`BASE_URL` is the base URL and `PRIVATE_FILE` is the private file with the key.

- It speaks JSON-RPC 2.0, one message per line. `stdout` carries only the protocol; the diagnostics, without private data, go to `stderr`.
- It only connects to `/mcp/` under the configured URL and does not follow redirects. It limits size, concurrency and time.
- It does not turn an HTTP error into a success. Before you repeat an uncertain write, check it with the Kairos tools.

## Optional automation

Add `--capture summary --context auto` to `install --dry-run`. To change an installation, select all its clients and use `--replace`.

| Option | What it does |
|---|---|
| `--capture summary` | Saves technical metadata and explicit summaries. It does not read conversations to make up summaries |
| `--capture full` | Adds the inputs, the results and the messages available. It also needs the consent of the server |
| `--context auto` | Searches the memory of the project and gives it to the agent: up to five sources and 5,000 characters, without the automatic technical events |

Between the client and the server, the stricter policy wins. To turn it all off, install with `--capture off --context off --replace` for all the clients; the receipts and other settings are kept.

The automation uses hooks in `.claude/settings.json` and `.codex/hooks.json`, or an adapter in `.opencode/plugins/`. You must merge by hand the hooks written inside the configuration of Codex, and Codex in the cloud does not run them.

### The local queue

Captures go through a private queue outside the project: `%LOCALAPPDATA%/Kairos/memory/` on Windows and `~/.local/state/Kairos/memory/` on Linux and macOS. Do not synchronise or share it. A process of its own, the dispatcher, sends it in the background and closes after fifteen minutes without work.

| Command | Use |
|---|---|
| `kairos sync --root PROJECT` | Starts the dispatcher and asks it to send |
| `kairos status --root PROJECT` | State of the active dispatcher: totals per phase, the last 20 records (`recent`) and up to 20 failed ones (`attention`), without the content |
| `kairos queue-retry --event-id UUID --yes` | Checks and sends the same event again |
| `kairos queue-retire --event-id UUID --yes` | Drops it locally. It deletes nothing from the server, and does not confirm that it never arrived |

Phases: `pending` waits to be sent; `unknown`, for a check; `accepted`, for the jobs of the server; `complete` has finished; `retired` was dropped or replaced; `failed` needs you. If the dispatcher does not answer, you see `dispatcher_unavailable`.

- **No duplicates.** Each event keeps its UUID and its date, and it is looked up in the server before it is repeated. The local content is deleted when the server accepts it.
- **Limits on disk.** 200 captures with content, 10,000 records and 8 MiB; five attempts per event. A full queue refuses new captures, but does not discard the pending ones.
- **Limits in memory.** 64 captures and 8 MiB. Above them it answers `ipc_busy`, and the discard appears in `status` and `doctor` (`capture_discarded`).
- **Change of permission.** If you remove or reduce the consent, the next delivery retires the captures affected and deletes their content (`capture_not_authorized` or `capture_policy_downgraded`).
- **Text that the server refuses.** A 422 `invalid_capture_text` is counted and retired without a retry.
- **Another connection, another queue.** If you change the URL or the key, the uncertain deliveries do not move.
- **Local communication.** The hook and the dispatcher encrypt their messages with AES-256-GCM. The content on disk depends on the permissions of your folder.

### Deadlines

- The agent waits at most 1 s for a capture to be admitted. The dispatcher keeps it in memory, answers, and checks the permission afterwards.
- `SessionEnd` in Codex has 3 s for everything, the start of Node included. In ten cold starts the median was 1.9 s and the worst case 4.2 s: above 3 s, that capture is lost.
- An admitted batch can use the previous policy for up to 5 s after you change it.
- The automatic context makes one search request and waits 1.8 s. It also asks for the search by meaning, with `semantic_budget_ms: 1100`: if that does not arrive in time, the server answers only with the matches of words and says so in `degraded`. Any other failure leaves the agent without context; no old copy is used.

### Upgrade or go back

1. Upgrade the server first.
2. Close the agents and wait for the dispatcher to end. If `dispatcher_upgrade_requires_stop` appears, repeat the installation after it stops.
3. Install with `--replace` for all the clients. It works from 0.1.0. The previous runtime and the queue are kept.

**Go back to an old client.** The versions that do not know the phase `admission_pending` cannot read a queue that contains it, not even as a past entry. A zero in `kairos status` is not enough: keep the current client until the queue is processed and saved again. Do not delete or edit its files.

The whole procedure is in [installation](../docs/install.md).

## Development and local delivery

```powershell
npm test
npm run release:check
```

`release:check` runs the same tests as `npm test`, installs the package without a network with an empty cache, and compares its files with those of the repository. It publishes nothing; see [CLI release](../docs/release-cli.md). If your environment blocks the child processes of Node, `node tests/run.mjs` runs the tests in one single process.

The package contains only `bin/`, `lib/`, the two READMEs, the licence and `package.json`.
