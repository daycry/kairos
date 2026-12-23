**English** · [Español](index.es.md)

# Kairos documentation index

Last updated: 2026-12-22.

[**Download the Compose file**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Kairos 0.5.0 · Linux x86-64 · 420 MB ZIP](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-0.5.0-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.5.0/kairos-0.5.0-linux-amd64.zip.sha256) · [Latest release](https://github.com/daycry/kairos/releases/latest)

**First installation?** Follow the [quick way for Docker or Portainer](server-install.md). If you already have a server, go straight to [connect your agent](install.md).

## Start from your goal

| You want to… | Document |
|---|---|
| Understand the tool and use the panel | [Full manual](manual.md) |
| Install and prepare a new server | [Server from scratch](server-install.md) |
| Install the server on a VPS with HestiaCP | [VPS with HestiaCP](server-install-hestia.md) |
| Look up variables, models, ports and policies | [Configuration](configuration.md) |
| Connect Claude Code, Codex or OpenCode | [Client installation](install.md) |
| Add or remove people and teams, rotate keys or recover access | [Identity and keys](identity.md) |
| Integrate custom-agents with a single MCP connection | [Integration contract](integration.md) |
| Manage observations and shared work | [Observations and teamwork](extended-workflows.md) |
| Generate cited answers about memories | [Corpus queries](corpus-generated-answers.md) |
| Explore local code explicitly | [Local analysis](code-analysis.md) |
| Validate a client against the schemas and the tools | [Contracts](contracts/README.md) · [OAuth for clients (draft)](contracts/kairos-oauth-clients.md) |
| Verify the client package and its publication | [CLI release](release-cli.md) |
| Deploy, check jobs or recover a copy | [Operations](operations.md) |
| Know the components, permissions and implemented limits | [Architecture](architecture.md) |
| Know why E5 Small is the local model | [Choice of the model](../packaging/standalone/EMBEDDINGS.md) |
| Find sources, for maintenance or for agents | [Knowledge index](RAG-INDEX.md) |
| See what changed in each version | [Changelog](../CHANGELOG.md) |

The manual explains the panel. The server guide covers the first deployment, and the configuration reference describes its parameters. Client installation explains how agents connect. Identity covers users, permissions and keys. Integration defines delivery and reconciliation. Operations gathers maintenance and recovery. Architecture explains how the components fit together.

The component READMEs go into the detail of each one: [client](../client/README.md), [MCP server](../mcp/README.md) and [quick install package](../packaging/standalone/README.md).

## Status of this documentation

It describes the implementation in this repository: 34 server MCP tools, central storage, asynchronous processing and the portal. The local code tools are a separate option of the client.

| Component | Version | How it is distributed |
|---|---|---|
| Server, portal and `kairos-mcp` | 0.5.0 | [Release](https://github.com/daycry/kairos/releases/latest): Compose file with the images on `ghcr.io/daycry/kairos`, and offline ZIP |
| `@daycry/kairos` client | 0.4.2 | Package that you build from a clone. It is not on npm |

The `main` branch and the development branches can be ahead of the published version; the [changelog](../CHANGELOG.md) says what belongs to each one. Check the real list of tools of your server: a prepared build does not change a container that is already running. A receipt, a unit test or a health check do not prove, each on its own, a full integration with a real client.

The [acceptance of the three clients](roadmap/2026-11-05-automatic-memory/testing/native-acceptance-closure.md) dates from 2026-11-06 and covers the versions it names. Check each client in your own environment.

There is no section of approved decisions, because this repository has no approved knowledge to index. The plans and their evidence are in the [roadmap](roadmap/README.md).

## Languages

English is the default (`X.md`), and the Spanish edition sits next to it (`X.es.md`). These pages are still in one language:

| Only in Spanish | Only in English |
|---|---|
| [Manual](manual.md) | [Local analysis](code-analysis.md) |
| [Configuration](configuration.md) | [CLI release](release-cli.md) |
| [Identity](identity.md) | [Parser research](cli-parser-research.md) |
| [Integration](integration.md) | |
| [Operations](operations.md) | |
| [Client](../client/README.md), [MCP server](../mcp/README.md) and [package](../packaging/standalone/README.md) READMEs | |

The roadmap keeps the language in which each plan was written.

## Retired

No document of this structure has been retired.
