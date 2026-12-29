**English** · [Español](index.es.md)

# Kairos documentation index

Last updated: 2026-12-29.

[**Download the Compose file**](https://github.com/daycry/kairos/releases/latest/download/kairos-compose.yaml) · [Kairos 0.14.1 · Linux x86-64 · 420 MB ZIP](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip) · [SHA-256](https://github.com/daycry/kairos/releases/download/v0.14.1/kairos-0.14.1-linux-amd64.zip.sha256) · [Latest release](https://github.com/daycry/kairos/releases/latest)

**First installation?** Follow the [quick way for Docker or Portainer](server-install.md). If you already have a server, go straight to [connect your agent](install.md).

## Start from your goal

| You want to… | Document |
|---|---|
| Understand the tool and use the panel | [Full manual](manual.md) |
| Install and prepare a new server | [Server from scratch](server-install.md) |
| Install the server on a VPS with HestiaCP | [VPS with HestiaCP](server-install-hestia.md) |
| Look up variables, models, ports and policies | [Configuration](configuration.md) |
| Connect Claude Code, Codex or OpenCode, or leave the earlier client | [Connect a client](install.md) |
| Add or remove people and teams, rotate keys or recover access | [Identity and keys](identity.md) |
| Integrate custom-agents with a single MCP connection | [Integration contract](integration.md) |
| Manage observations and shared work | [Observations and teamwork](extended-workflows.md) |
| Generate cited answers about memories | [Corpus queries](corpus-generated-answers.md) |
| Validate a client against the schemas and the tools | [Contracts](contracts/README.md) · [OAuth for clients](contracts/kairos-oauth-clients.md) |
| Find any task of whoever runs the server | [Operations](operations.md) |
| Update, or go back to the previous version | [Update Kairos and go back](operations-upgrade.md) |
| Make a copy, or put one back | [Backups](operations-backup.md) |
| Watch Kairos and get alerts | [Monitoring](operations-monitoring.md) |
| Adjust limits, performance and old data | [Tuning](operations-tuning.md) |
| Manage keys, sessions and the audit | [Keys and access](operations-access.md) |
| Erase a text for good | [Erase a text](operations-erase.md) |
| Solve a problem | [Troubleshooting](operations-troubleshooting.md) |
| Know the components, permissions and implemented limits | [Architecture](architecture.md) |
| Know why E5 Small is the local model | [Choice of the model](../packaging/standalone/EMBEDDINGS.md) |
| Find sources, for maintenance or for agents | [Knowledge index](RAG-INDEX.md) |
| See what changed in each version | [Changelog](../CHANGELOG.md) |

The manual explains the panel. The server guide covers the first deployment, and the configuration reference describes its parameters. Connect a client explains how agents connect. Identity covers users, permissions and keys. Integration defines delivery and reconciliation. Operations gathers maintenance and recovery. Architecture explains how the components fit together.

The component READMEs go into the detail of each one: [MCP server](../mcp/README.md) and [quick install package](../packaging/standalone/README.md).

## Status of this documentation

It describes the implementation in this repository: 34 server MCP tools, central storage, asynchronous processing and the portal.

| Component | Version | How it is distributed |
|---|---|---|
| Server, portal and `kairos-mcp` | 0.14.1 | [Release](https://github.com/daycry/kairos/releases/latest): Compose file with the images on `ghcr.io/daycry/kairos`, and offline ZIP |
| `kairos-mem` plugin | Its own | [Its own repository](https://github.com/daycry/kairos-mem) |

The `main` branch and the development branches can be ahead of the published version; the [changelog](../CHANGELOG.md) says what belongs to each one. Check the real list of tools of your server: a prepared build does not change a container that is already running. A receipt, a unit test or a health check do not prove, each on its own, a full integration with a real client.

`kairos-mem` is tested in its repository, also inside the real clients. Check each client in your own environment.

There is no section of approved decisions, because this repository has no approved knowledge to index. The plans and their evidence are in the [roadmap](roadmap/README.md).

## Languages

English is the default (`X.md`), and the Spanish edition sits next to it (`X.es.md`). Every page has both.

The roadmap keeps the language in which each plan was written.

## Retired

- **2026-12-24, with the earlier client `@daycry/kairos`:** its package guide, *Local code analysis*, *CLI release* and *Local parser decision*. Version 0.8.0 keeps them: [package guide](https://github.com/daycry/kairos/blob/v0.8.0/client/README.md), [local code analysis](https://github.com/daycry/kairos/blob/v0.8.0/docs/code-analysis.md), [CLI release](https://github.com/daycry/kairos/blob/v0.8.0/docs/release-cli.md) and [parser decision](https://github.com/daycry/kairos/blob/v0.8.0/docs/cli-parser-research.md). [Why, and what to use now](../client/README.md).
