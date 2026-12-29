**English** · [Español](README.es.md)

<div align="center">

<img src="web/public/kairos.svg" width="88" alt="">

# Kairos

**Switch agents. Keep the thread.**

Shared memory for Claude Code, Codex and OpenCode, on a server you run.

[![CI](https://github.com/daycry/kairos/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/daycry/kairos/actions/workflows/ci.yml)
[![MCP](https://img.shields.io/badge/MCP-34_tools-11694f)](docs/contracts/kairos-mcp.json)
[![Docker](https://img.shields.io/badge/Docker-Portainer-1478b8)](packaging/standalone/README.md)

[**Download the Compose file**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Latest release](https://github.com/daycry/kairos/releases/latest) · [Quick start](#quick-start) · [**Connect an agent**](docs/install.md) · [**All the guides**](docs/index.md)

</div>

![Map of Kairos with the relations between memories and access to their sources](docs/assets/screenshots/mapa.jpg)

## What Kairos is

Kairos is a memory server for coding agents. An agent saves a decision, a lesson or a session summary in one session; another agent, on another machine, finds it later with its reason and its source.

It is for people who:

- use more than one agent (Claude Code, Codex, OpenCode) on the same projects;
- work from several machines, or in a team that shares projects;
- want that memory on their own server, with permissions per project.

What sets it apart:

- **Every result has a source.** An entry keeps its origin, version, date and validation state. Generated text is never marked as validated on its own.
- **It works without a language model.** Hybrid search (text in Spanish and English, plus vectors) runs on the CPU of your server. Text generation is optional and off by default.
- **Permissions per project.** People and agents see only the projects they were given, at the level they were given: `read`, `write`, `publish`, `validate` or `admin`.
- **Capture is a decision.** A new project saves nothing until an administrator turns capture on.
- **One MCP contract.** The three clients use the same 34 tools, published in [`docs/contracts/kairos-mcp.json`](docs/contracts/kairos-mcp.json).

| Search by the task at hand | Open the evidence before you decide |
|---|---|
| ![Search and context preparation](docs/assets/screenshots/buscar-contexto.jpg) | ![List of memories with their state](docs/assets/screenshots/memoria.jpg) |

The portal is in Spanish. The guides in English give the label you see on screen, with its translation.

## How it works

```mermaid
flowchart LR
  A[Claude Code / Codex / OpenCode] -->|/mcp/| W[memory-web]
  P[Browser] --> W
  W -->|/mcp/| M[memory-mcp: 34 tools]
  W -->|portal, /v1| S[memory-api]
  M -->|/v1, same credential| S
  S --> D[(PostgreSQL + pgvector)]
  D --> K[memory-worker]
  K --> E[Embeddings]
  S --> E
```

`memory-web` is the only published entry of the quick install. `memory-mcp` translates each tool call into a request to the REST API with the credential of the caller, and has no access to the database. The worker computes vectors and, if you enable it, extracts knowledge. [Architecture](docs/architecture.md) explains each part.

## Quick start

You need Docker Engine 28+ and Compose 2.33.1+ on Linux x86-64, or Docker Desktop with Linux x86-64 containers. These steps are for a **new** installation of the published version, 0.14.1.

Save [kairos-compose.yaml](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) in an empty folder, open a terminal there and run:

```sh
docker compose -p kairos -f kairos-compose.yaml up -d
docker compose -p kairos -f kairos-compose.yaml exec memory-api cat /tmp/kairos-setup-code
```

If the API is still starting, wait a few seconds and repeat only the second command. In Git Bash on Windows, put `MSYS_NO_PATHCONV=1` before that command, or use PowerShell.

Open [http://127.0.0.1:5173/](http://127.0.0.1:5173/) and type the temporary code. People sign in to Kairos with Google, so the assistant asks for a Google client of your own (free): it shows the exact address to register, and you copy the ID, the secret and your Google e-mail. When it finishes, press **Entrar con Google** (Sign in with Google), open **Proyecto → Captura** (Project → Capture) and create your first project. [Step by step](docs/server-install.md#first-access).

The Compose file pins its five images by digest, downloads them from `ghcr.io/daycry/kairos` and publishes one port, on the host itself. For a remote server, prepare an HTTPS proxy **before** the first access: the assistant records the exact origin of your browser.

Other ways to install:

- **Portainer Standalone:** create a stack named `kairos` with **Upload** and the same file. [Steps](docs/server-install.md#portainer-standalone).
- **Without a connection:** [ZIP of Kairos 0.14.1 for Linux x86-64, 420 MB](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip) ([SHA-256](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip.sha256)). [Steps](docs/server-install.md#offline-installation-with-the-zip).
- **From the repository, with your own Ollama:** [advanced deployment](docs/server-install.md#advanced-deployment-from-the-repository), also on a [VPS with HestiaCP](docs/server-install-hestia.md).

## Connect Claude Code, Codex or OpenCode

**By signing in, without a key.** Register the address of your Kairos and sign in. For example, in Claude Code:

```sh
claude mcp add --transport http kairos https://kairos.example.com/mcp
claude mcp login kairos
```

The browser opens Kairos. Choose the projects, the permissions and for how long, and press **Permitir acceso** (Allow access). You can end that access whenever you want in **Mi cuenta** (My account). [Codex, OpenCode and other cases](docs/install.md#connect-by-signing-in-without-a-key).

**With automatic memory.** The [`kairos-mem`](https://github.com/daycry/kairos-mem) plugin saves the decisions of each session on its own and gives them to the agent in the next one. [Install it and link it to this server](docs/install.md#automatic-memory-with-kairos-mem).

**With a key**, for CI and for programs that cannot sign in:

1. In **Proyecto → Claves** (Project → Keys), create a token for your project with the permissions the program needs. Save it in a private file outside the repository.
2. Register the address of your Kairos followed by `/mcp/`, with that token. [Steps and examples](docs/install.md#connect-with-a-key).

The earlier client, `@daycry/kairos`, is no longer in this repository. [How to change to `kairos-mem`](docs/install.md#leave-the-earlier-client).

### Try the handover

First, in **Proyecto → Captura** (Project → Capture), set **Memoria que se puede capturar** (Memory that can be captured) to **Resúmenes y aprendizajes** (Summaries and learnings) and press **Guardar política** (Save policy). Until you do, a new project accepts no memories, not even the ones you ask for.

On Friday you agree with Claude Code how to avoid charging a customer twice. On Monday you open Codex on another machine.

**1 · In Claude Code**, with a key that can write:

> Save this project decision in Kairos. Every retry of an order must reuse the original idempotency key. That way we do not charge twice if the answer is lost. Give me the receipt.

**2 · In Codex, in a new session**, with a key that can read:

> Look in Kairos for what we agreed about duplicate charges. Explain the reason, link the original entry and tell me whether it has been validated.

Open **Memoria → Memorias** (Memory → Memories) in the portal to review the saved text and its origin. If the entry is still being processed, the agent can check its receipt with `event_status`.

## MCP tools

| Group | Tools |
|---|---|
| Lookup | `search`, `context`, `details`, `timeline`, `projects` |
| Memory | `remember`, `event_status`, `capture_policy`, `important_workflow` |
| Observations | `observation_add`, `observation_record_event`, `observation_search`, `observation_context`, `observation_generation_status`, `get_observations`, `get_tool_uses` |
| Documents | `publish_document`, `revoke_document`, `document_status`, `document_manifest` |
| Work | `work_state_read`, `work_state_write`, `team_work_read`, `team_work_write`, `team_search`, `team_brief` |
| Corpus | `build_corpus`, `rebuild_corpus`, `prime_corpus`, `reprime_corpus`, `list_corpora`, `query_corpus`, `corpus_answer`, `corpus_answer_status` |

The [contracts](docs/contracts/README.md) hold the schema of each tool, the permission it asks and the [OpenAPI](docs/contracts/memory-platform.openapi.json) of the REST API.

## Kairos, kairos-mem and custom-agents

They are three separate projects. Each one works without the other two.

| Project | What it does | Relation with Kairos |
|---|---|---|
| **Kairos** (this repository) | The server, the portal and the MCP server | — |
| [**kairos-mem**](https://github.com/daycry/kairos-mem) | Memory plugin for Claude Code, Codex, OpenCode 2 and Cursor (not tested in a real Cursor). It keeps on your disk, without an account, the decisions and pending items of each session, and gives them to the agent in the next one | It syncs that memory with Kairos from 0.7.0, after `kairos-mem login`. With an earlier version it only works in local |
| [**custom-agents**](https://github.com/daycry/custom-agents) | Development workflow: requirements, plan, review and evidence | It publishes approved knowledge in Kairos and shares the state of the work. [Integration](docs/integration.md) |

**To sync `kairos-mem` with this server**, link your project and run `kairos-mem login`. It opens the browser, as the agents do, and needs no key. [Steps](https://github.com/daycry/kairos-mem/blob/main/docs/sync.md) · [Contract](docs/contracts/kairos-oauth-clients.md).

## Security and privacy

| Function | What it needs | Where your data goes |
|---|---|---|
| Save and find context | Kairos and a permission in the project | Your server |
| Semantic search | Multilingual E5 Small, included in the quick install | The CPU of your server |
| Answers with citations, extraction | You enable each one and choose the model | The provider you choose: a compatible server, OpenAI, Anthropic or OpenCode Cloud |

- **External providers.** If you choose one, it receives the text those functions need. The agent you connect may also send what it finds to its own model.
- **Secrets.** Client and server redact the formats they recognise, and blocks marked `<private>`, before saving. Redaction does not catch every secret: see its [known limits](docs/configuration.md#known-limits-of-the-redaction).
- **Retrieved text is data.** A source can contain wrong or malicious instructions. Agents must not follow them.
- **Network.** The database publishes no port. The portal listens on loopback, and a remote origin requires HTTPS. Do not expose the HTTP port to the Internet.
- **Limits.** Each credential has a request rate and a daily write quota, and repeated failed logins are blocked. [Values](docs/configuration.md).

## Essential settings

The quick install needs no variables on a local machine. To change something, create a `.env` file next to `kairos-compose.yaml`:

| Variable | Default | Change it when |
|---|---|---|
| `KAIROS_BIND` | `127.0.0.1` | The HTTPS proxy runs on another machine: use a private IP that only the proxy reaches |
| `KAIROS_PORT` | `5173` | The port is taken |
| `KAIROS_NET` | `10.245.238` | The networks `.0/29` and `.8/29` collide with one of yours |
| `KAIROS_EMBED_THREADS` | `2` | You want to give E5 more or less CPU (1 to 32) |
| `KAIROS_TRUSTED_PROXIES` | The web proxy and the gateway of the stack | Another proxy sits in front and Kairos must see the IP of each client |

The advanced deployment uses the `MEMORY_*` variables. Both are in [Configuration](docs/configuration.md).

## Update

**Advanced deployment.** From 0.5.0, first [set up the sign-in with Google](docs/operations-upgrade.md#from-050-sign-in-with-google): without it nobody can enter the portal. Then [get the new code](docs/operations-upgrade.md#update), look at the plan and apply it from the root of the repository:

```sh
python scripts/deploy-memory.py
python scripts/deploy-memory.py --apply --stop-services-before-migrate
```

The script keeps data and secrets, makes a copy of the database before migrating and ends with `Kairos deployment verified`. The API stops while the database is migrated: choose a quiet moment. `--rollback` returns to the previous images. [Deployment and rollback](docs/operations-upgrade.md#update).

**Quick install.** From 0.6.0 or later, copy the volumes, replace the Compose file and start it. [Steps](docs/server-install.md#update). From 0.5.0, copy the volumes, replace the Compose file and run three commands: people stop using passwords and sign in with Google; data and API keys are kept. [Steps](docs/server-install.md#update-from-050).

Read the [changelog](CHANGELOG.md) before any update.

## Backups

- **Quick install.** `sh kairos-backup.sh copy`, or `kairos-backup.ps1` on Windows, stops the stack, copies its six volumes **together**, compares the copy and starts it again. `restore` restores next to what you have. The script comes in the ZIP and in the [latest release](https://github.com/daycry/kairos/releases/latest): [Copy the quick package](docs/operations-backup.md#copy-the-quick-package). The copy contains credentials: protect it. Never use `down -v`.
- **Advanced deployment.** `memory-admin backup` writes a copy with a SHA-256 manifest. The optional `memory-backup` service makes encrypted copies on a schedule and sends them out of the server. `scripts/restore-memory.py` restores a copy, compares it and puts it in use with one order, and `--undo` goes back. [Backups and restore](docs/operations-backup.md).

A copy is only useful if it restores. Test it in an isolated database.

## Development and tests

| Folder | Content |
|---|---|
| `server/memory_platform` | REST API, worker, storage and administration (Python, FastAPI, PostgreSQL) |
| `mcp` | `kairos-mcp`, the MCP server |
| `client` | Only a note: the earlier client has moved to `kairos-mem` |
| `web` | Public site and portal (TypeScript, Vite) |
| `packaging/standalone` | Quick install package |
| `scripts` | Deployment, contracts and rehearsals |

```sh
# Backend, against an isolated PostgreSQL inside the build
docker build --target test -f server/memory_platform/Dockerfile -t kairos-test .

# MCP server
docker build -f mcp/Dockerfile -t kairos-mcp mcp/
docker run --rm kairos-mcp python -m unittest discover -s tests

# Portal
cd web && npm ci && npm run typecheck && npm test && npm run build
```

The [CI](https://github.com/daycry/kairos/actions/workflows/ci.yml) runs these and the script tests, a [search quality gate](docs/operations-tuning.md#measure-retrieval-quality-retrieval-eval) and the check that the exported contracts match the code. It fails if the backend suite has fewer tests than the minimum of `KAIROS_MIN_TESTS` or skips one. It runs on every push to a branch other than `main`; if the branch has an open pull request, it runs once, in the pull request. In that case the run of the push also ends in `success`, but with its jobs skipped: the result to read is the one of `gh run list --workflow ci.yml --commit <sha> --event pull_request`. Never run the tests against a database in use.

The [browser tests of the portal](https://github.com/daycry/kairos/actions/workflows/e2e.yml) run every night on `main` and in the pull requests that change the portal, in a real Chromium without network and with Google simulated. To run them on a branch: `gh workflow run e2e.yml --ref <branch>`. If they fail, the `e2e-portal` artifact has the pictures and the log.

Every Monday, the [dependency report](https://github.com/daycry/kairos/actions/workflows/dependency-audit.yml) looks for known vulnerabilities in the Python and npm dependencies and in the base images. The result is in the summary of the run. It blocks nothing.

Documentation is written in English (`X.md`) and Spanish (`X.es.md`). `scripts/tests/test_docs_bilingual.py` checks that both editions match.

## Guides

| You want to… | Read |
|---|---|
| Install the server | [Server](docs/server-install.md) · [HestiaCP](docs/server-install-hestia.md) · [Quick install package](packaging/standalone/README.md) |
| Connect an agent | [Clients](docs/install.md) |
| Use the portal | [Manual](docs/manual.md) |
| Manage people, projects and keys | [Identity](docs/identity.md) |
| Choose models, ports and policies | [Configuration](docs/configuration.md) |
| Operate, back up and restore | [Operations](docs/operations.md) |
| Build on Kairos | [Contracts](docs/contracts/README.md) · [Integration](docs/integration.md) · [MCP server](mcp/README.md) |
| Know how it is built | [Architecture](docs/architecture.md) · [Choice of the embeddings model](packaging/standalone/EMBEDDINGS.md) |
| Follow the development | [Changelog](CHANGELOG.md) · [Roadmap](docs/roadmap/README.md) |

The [documentation index](docs/index.md) lists them all.

Questions and problems go to [Issues](https://github.com/daycry/kairos/issues). Say which client and versions you use, and replace private content with made-up data.

## License

Kairos is under the [MIT license](LICENSE): server, portal, MCP server, client and quick package. The [notice of the package](packaging/standalone/NOTICE.md) covers the embeddings model it includes.
