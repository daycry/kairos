# Changelog

All notable changes to Kairos are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Each section comes from a ledger in `docs/roadmap/`, which holds the full detail and evidence. The Spanish version is [CHANGELOG.es.md](CHANGELOG.es.md).

The server and kairos-mcp are at version 0.14.1. The earlier client, the `@daycry/kairos` CLI, is retired: 0.4.2 is its last version, it was never published on npm, and [`kairos-mem`](https://github.com/daycry/kairos-mem) replaces it. The deprecated internal MCP is still available in 0.14.1.

## [Unreleased]

### Changed — The guides, checked against 0.14.1

- **Update the quick install: one set of steps from any version**, and two tables that say what changes from yours and what happens if you go back. [Update](packaging/standalone/README.md#update).
- **HestiaCP.** Without Apache the nginx templates need another port, and the firewall of Hestia has to let Kairos reach Ollama: without that the installation did not finish. [Guide](docs/server-install-hestia.md).
- **For clients.** [How to say what was used](docs/integration.md#tell-kairos-what-was-used), which no page explained, and which options of `search` do not exist in MCP.

## [0.14.1] - 2026-12-29

**Restoring a copy stops Kairos for less, and the portal gives the command of `kairos-mem` 1.14.1.**

The database stays at version 24 of the schema. How to update [the quick install](packaging/standalone/README.md#update-from-0140) and [the advanced deployment](docs/operations-upgrade.md#update).

### Fixed — Erasing a memory for good no longer takes longer and longer

- With 40,000 memories, each `erase-text` took about 9 seconds and now takes less than 2. A restore repeats the erasures with the service stopped, so it is stopped for less.

### Changed — kairos-mem 1.14.1 is the recommended version

- **With OpenCode, only version 2.** If you still use OpenCode 1, stay in `kairos-mem` 1.13.1, which still works with this server. Nothing changes in the other clients.
- On a slow computer, OpenCode has the last session ready when the next one starts.

## [0.14.0] - 2026-12-29

**Kairos is ready to run always on a server: searches do not wait, the database does not grow without need, and a copy is put back with one order.**

The database stays at version 24 of the schema. How to update [the quick install](packaging/standalone/README.md#update-from-0130) and [the advanced deployment](docs/operations-upgrade.md#update).

### Changed — Whoever searches does not wait for the indexing (ready-for-vps, T-04 and T-05)

- **In the quick package**, a search no longer waits while a document is indexed. Measured with 2 processors: its vector went from 2.8 seconds to 0.1, and with eight searches at once, from 12 to 0.8. Nothing has to be indexed again.
- **An equal search does not compute its vector again** for five minutes, for example with “Ver más” (See more). It keeps no text, and the permissions are read every time. [How it works](docs/operations-tuning.md#several-searches-at-the-same-time).
- **`MEMORY_EMBED_QUERY_SLOTS`**, in the advanced deployment, says how many searches ask Ollama at a time.

### Added — The database does not keep what nobody uses (ready-for-vps, T-02 and T-03)

- **Once a day the worker deletes the vectors** of earlier versions and of what was withdrawn or replaced. **No text is lost**, and what comes back from the trash is indexed again by itself. [How it works](docs/operations-tuning.md#the-vectors-that-nobody-uses-any-more).
- **`MEMORY_PRUNE_VECTORS_DAYS`** changes the days (7), and `0` turns it off.

### Added — Restore a copy with one order, in the advanced deployment (ready-for-vps, T-08 and T-09)

- **`scripts/restore-memory.py`** restores a copy, compares it and puts it in use. The database before it is kept, and `--undo` goes back to it. On a new server, one order installs and restores. [How to use it](docs/operations-backup.md#restore-and-put-into-service-with-one-order).
- **What you withdrew after the copy does not come back:** texts erased for good, revoked keys, disabled users and removed permissions. With the manual procedure, they did.

### Fixed — PostgreSQL no longer restarts when the computer is very loaded

- When a health check ran out of time, PostgreSQL could take it for a failure of its own and restart, which cut every connection. It happened in all the versions before.

### Changed — Up to 50 failed jobs are retried with one request (ready-for-vps, T-06 and T-07)

- **Inicio** sent one request for each job, and spent the limit of whoever pressed the button.
- **For clients.** [`POST /v1/jobs/retry`](docs/integration.md#retry-several-jobs-with-one-request).

## [0.13.0] - 2026-12-28

**You find in the portal what you look for, and a new memory is found sooner.**

The database stays at version 24 of the schema. How to update [the quick install](packaging/standalone/README.md#update-from-0121) and [the advanced deployment](docs/operations-upgrade.md#update).

### Added — A better search in the portal (search-and-worker, T-02 to T-05)

- **Search between two dates.** Each result also says its date. The documents have none, so they do not come out with this filter, and the page says it.
- **You see where it matches.** Each result shows the part of the text with what you look for, marked, also when it is far from the start. [How to use it](docs/manual.md#buscar-search-1).
- **“Ver más” (See more)** adds results up to 100, and does not move the ones you already saw.
- **With more than 20 projects** and none chosen, **Buscar**, **Contexto** and the map no longer fail: they look in the 20 with the newest activity, and you can choose others.
- **For clients.** `POST /v1/search` takes `occurred_from`, `occurred_to` and [`highlight`](docs/integration.md#the-part-that-matched); without them the answer does not change. `features.search_dates` and `features.search_highlight` in `/v1/auth/me` say whether the server has them.

### Changed — A new memory is found sooner (search-and-worker, T-06 and T-07)

- **The worker does two things at a time:** one lane for the extractions and another for everything else. A new memory no longer waits for the extractions before it to be found by its meaning.
- **`MEMORY_WORKER_LANES=1`** goes back to one. [When it suits you](docs/operations-tuning.md#one-lane-or-two).

### Changed — kairos-mem 1.13.1 is the recommended version

- **The portal and the guides install `kairos-mem` 1.13.1.** It no longer loses a session with more than 32 KB of data. Before it connects, it checks that the address can be a Kairos: it refuses the link-local ones and those that clouds use to give the credentials of a machine. 1.12.0 still works with this server.

## [0.12.1] - 2026-12-28

**The portal gives the command of `kairos-mem` 1.12.0, the first version whose captured sessions reach Kairos.**

**Update `kairos-mem` to 1.12.0 on every machine.** The portal of 0.12.0 still gave the command of 1.11.1. The database stays at version 24 of the schema. How to update [the quick install](packaging/standalone/README.md#update-from-0120) and [the advanced deployment](docs/operations-upgrade.md#update).

### Added — The list of fields of a session journal is part of the contract (memory-learning, T-17)

- **For clients.** [`session-journal.v1.schema.json`](docs/integration.md#the-journal-of-a-finished-session) says which fields the server accepts in the summary that `kairos-mem` sends when a session ends, with examples. The server accepts the same as before: until now the list was only in the code.

### Changed — kairos-mem 1.12.0 is the recommended version

- **Update `kairos-mem` to 1.12.0.** With 1.11.1 and earlier, the server refuses the sessions that the plugin captures by itself; the memories saved by hand do arrive. 1.12.0 corrects it and sends again, on its own, the sessions that were refused. The server does not need to change.

## [0.12.0] - 2026-12-27

**You decide what is no longer useful, and you can recover what was withdrawn by mistake.**

**This version updates the database to version 24 of the schema.** It adds one column, two tables and four indexes and removes nothing. Stop the services before you migrate. How to update [the quick install](packaging/standalone/README.md#update-from-0110) and [the advanced deployment](docs/operations-upgrade.md#update). If you go back to 0.11.0, [the archived memories are seen again](docs/operations-upgrade.md#go-back-to-0110) until you update. **If you ever erased a text with `erase-text --version`**, look after the update for [the titles that it may have left](docs/operations-upgrade.md#titles-that-an-earlier-erasure-left).

### Added — Recover what was withdrawn by mistake (memory-learning, T-13)

- **What somebody withdrew can be seen and recovered.** It comes back as a new version, with its text, and with what Kairos had extracted from it. [How it works](docs/integration.md#trash-see-and-recover-what-was-withdrawn).
- **The portal has a trash, “Memoria › Papelera”**, for who can write and read. The card of a recovered memory says which version it comes from. To retire a memory now says that its text stays, and the withdrawal no longer carries the title of the memory. [How to use it](docs/manual.md#papelera-trash).
- **To withdraw deletes no text, and it is kept with no time limit.** To erase it for good you still need `erase-text`, which now also reaches the recovered copies and the title that the withdrawal may carry. What was erased that way does not show in the trash.
- **What could not be saved today does not come back**: if the secret filter would change something, or the project does not capture, it is refused.
- **Machines with kairos-mem.** Up to `kairos-mem` 1.11, a recovered memory stays hidden on the machines where it had already been seen as withdrawn; from 1.12.0 it comes back by itself. What somebody forgot there with `memory forget` does not come back to that machine in any version.
- **For clients.** `GET /v1/projects/{project_id}/trash` and `POST /v1/projects/{project_id}/trash/{item_id}/restore`; `restored_from` in the versions of a memory; `features.trash` in `/v1/auth/me`.

### Changed — Diagnóstico shows titles (memory-learning, T-14)

- **Operations, deliveries and events carry the title of the memory** and open its card, instead of an identifier. The identifiers are folded under “Datos técnicos”, with a button to copy each one.
- **A memory that was withdrawn or erased is said as such**, without title or link. Its text stays in the record of Eventos, folded under “Ver contenido”, which says that it is the one that arrived then, also for an earlier version.
- **For clients.** The rows of `GET /v1/jobs`, `/v1/history` and `/v1/activity-log` may carry [`subject`](docs/integration.md#what-a-job-a-delivery-or-an-event-is-about). It is a new field; the others do not change.

### Added — Archive what nobody uses (memory-learning, T-11)

- **A memory can be archived.** It stays out of the searches, the context, the lists, the map and the counts, and nothing of it is lost: you can take it out at any time.
- **Kairos proposes what to archive, and a person decides.** Once a day it looks for memories that nobody cited or opened in 180 days, only in the projects that send their use. It never archives by itself, and a validated memory is only proposed to be read again. [How it works](docs/integration.md#archive-what-nobody-uses).
- **`MEMORY_ARCHIVE_AFTER_DAYS`** changes the term (90 to 365 days) or turns the proposals off (0).
- **For clients.** `GET /v1/projects/{project_id}/review` and `POST /v1/projects/{project_id}/review/{id}`; `POST /v1/notes/{item_id}/archive` and `/unarchive`; `include_archived` in `/v1/search` and `/v1/context`. An archived memory arrives with `archived: true` and is still `live`. `features.review` in `/v1/auth/me` says whether the server has them. The queue also says the term of the server in `archive_after_days`.

### Added — The “Revisión” page of the portal (memory-learning, T-12)

- **Who can validate and read has “Revisión” (Review):** accept, snooze or reject what Kairos proposes to archive, see what is archived and take it out; the card of a memory gains “Archivar” and “Desarchivar”. [How to use it](docs/manual.md#revisión-review).

## [0.11.0] - 2026-12-26

**Kairos counts which memories are used, and the context can have a limit of tokens.**

**This version updates the database to version 22 of the schema.** It adds two tables and two indexes and removes nothing. Stop the services before you migrate. How to update [the quick install](packaging/standalone/README.md#update-from-0100) and [the advanced deployment](docs/operations-upgrade.md#update).

### Added — Know which memories are used (memory-learning, T-03 and T-06)

- **The card of each memory says how many times an agent received it, cited it and opened it.** “Proyecto › Captura” sums up the last 30 days of the project. [How to read it](docs/manual.md#memorias-memories).
- **Kairos counts what an agent opens, once a day at most for each credential and memory. The program of the agent sends what it received and cited**, and can add openings too. Until one sends it, the portal says “Aún sin medir” (not measured yet) and not 0 %. Citations are a minimum: an agent can use a memory without naming it.
- **Only identifiers, days and numbers are stored**, for 400 days: never a text, a question or who used it.
- **Erasing a memory with `erase-text` erases its counts too**, and the ones that arrive later do not count.
- **For clients.** `POST /v1/projects/{project_id}/usage` receives the counts. `GET /v1/notes/{item_id}/usage` and `GET /v1/projects/{project_id}/usage` return them. `features.usage` in `/v1/auth/me` says whether the server accepts them.

### Added — Context with a limit of tokens (memory-learning, T-04 to T-06)

- **“Contexto” lets you choose “Cuánto puede ocupar” (how much it may take).** Instead of whole texts you get a short list of what is recent, validated and relevant to the task, and the agent opens what it needs. The page shows how the space was shared and says when something did not fit.
- **For clients**, it is `max_tokens` (800 to 8000) in `POST /v1/context` and in the `context` tool. Without it, the answer is the same as before. [How it works](docs/integration.md#context-with-a-token-budget).
- **We suggest 1000.** In our test set of 72 questions, every useful memory still arrives, and the answer takes nine times less than without a limit, by the estimate of Kairos (2 characters per token). It does not count what the agent spends later opening memories.

### Fixed

- **Repeating an `erase-text` now refreshes all the statistics that were left pending.** If it ever answered `statistics: failed`, repeat the same command after you update.

## [0.10.0] - 2026-12-26

**A text can be erased for good, the quick package is copied and restored with one command, and a webhook tells you when something stops.** The portal asks for less and loads less.

**This version updates the database to version 21 of the schema.** It adds three columns and removes nothing. Do not erase texts while a worker or an API of 0.9.0 is running: they do not know that a text was erased and can store it again. [How to erase a text](docs/operations-erase.md) and [how to update](packaging/standalone/README.md#update-from-090).

### Added — Erase a text for good (production-ready, T-15)

- **`memory-admin erase-text`** erases the text of a memory, one of its versions, an event, a document or a whole project, with everything Kairos made from it. Without `--confirm` it only shows what it would erase. It also refreshes the statistics in which PostgreSQL keeps samples of the text.
- **What a person changed in an extracted memory is named and not erased**, except with `--whole-project`. A version that only validated it, with the same text, is erased too.
- **Earlier backups and the machines with kairos-mem keep the text.** [The guide](docs/operations-erase.md) says where to look and in what order.
- **For clients.** An erased event that is sent again gets its receipt with `erased: true` and nothing is stored. `get_observations` with `include_state` returns `erased: true` when the current version was erased. Both fields are optional. [What a client does with its own copy](docs/integration.md).

### Added — Copy and restore the quick package (production-ready, T-17)

- **One command copies it and another restores it.** `kairos-backup.ps1` (Windows) and `kairos-backup.sh` (Linux and macOS) need only Docker. They check first that Docker can write in the folder, stop Kairos, copy its six volumes, compare them and start it again, also after a failure or Ctrl+C.
- **`restore` never writes in a volume that exists.** It restores next to it, with another project name, and at the end it shows how to go back to the Kairos that was running.
- They come in the ZIP and in the release. [Copy the quick package](docs/operations-backup.md#copy-the-quick-package).

### Added — Alerts and metrics (production-ready, T-05 and T-16)

- **Alerts by webhook.** The optional service `memory-alerts` tells an address of yours when the database is down, the queue is stuck, a scheduled backup or the probe fails, is late or does not start, or their state cannot be read, and when it is over. Failures that are short but keep coming back are told too. It is off by default, it is for the advanced deployment, and it never sends the text of a memory. [Set it up](docs/operations-monitoring.md#alerts-by-webhook).
- **“Diagnóstico › Salud” shows how the last scheduled backup and the last probe ended.**
- **`/metrics` publishes the latency and the answers of the API** by route, method and class of status. A client that hangs up before it finishes sending counts as `aborted`, not as a failure.

### Changed — Portal (production-ready, T-06 to T-10)

- **A new memory needs only a title and a text.** The technical fields are folded under “Avanzado” with defaults, among them a session for each person and day. The memory it corrects is chosen with a search, so somebody who can only write can no longer name it by hand.
- **“Contexto” has a “Copiar” button**, and the category is chosen from the known ones.
- **“Desde tu última visita” starts at your previous visit**, kept in the browser for each account.
- **A read refused by a limit is tried again once by itself** when the wait ends, with a countdown.
- **It opens with a light list of projects**, loads the categories only when you ask to see them, and says when there are more than 100 projects.
- **It follows the activity from the moment it loads**, without going through the history of the project. A hidden tab lets its stream go after 10 seconds and goes on from where it was when you come back.

### Changed — Server (production-ready, T-01 to T-05 and T-15)

- **`GET /v1/activity` accepts `start=now`**: a new page follows a project from that moment, without receiving its whole history again.
- **`GET /v1/projects?view=summary`** lists the projects without counting their memories, and says when there are more than 100.
- **Searching over many projects no longer checks the permissions project by project**, in documents and vectors either.
- **With `match_mode=any`, a query of only signs, emoji or spaces no longer returns the whole memory.**
- **While a text is being erased, the writes of that project wait up to 2 seconds** and then get a 503 `store_timeout` to repeat.
- **Version 21 of the schema** adds three columns that can be null. `prune-tables` never deletes the identifiers of the erased events.

### Changed — Releases (production-ready, T-11 to T-14)

- **Images are tested before they are published.** The release workflow runs the integration test on the images of the ZIP and uploads them only if it passes; then it checks that the registry holds those same images.

### Changed — Filter of secrets (production-ready, T-18)

- **The filter of secrets also reads names with Markdown format** (bold, italics, a code span) and the Markdown lists, quotes and code blocks under a name, and the values under the YAML anchors and tags of a name. The rules and their limits are in [Configuration](docs/configuration.md#redaction-of-secrets).
- **The time that the filter of secrets takes on long texts changes.** Those with names that share what follows them take less, and some that went over the work limit are now accepted. Those full of names with format take more.

## [0.9.0] - 2026-12-25

**A map that can be read, clearer notices when a connection fails, and a fair share of the server for each user.** The earlier client leaves the repository. [How to update](packaging/standalone/README.md#update-from-080).

**With HTTPS, everybody signs in to the portal again, once.** Keys, tokens and agents do not notice it.

**If your `.env` has a variable that begins with `MEMORY_RETENTION_`, it will delete data.** This is only for the advanced deployment: the quick package does not read them. Up to 0.8.0 it did nothing. From this version on, the next `prune-tables`, or `backup-cycle --prune-tables`, deletes the rows older than your value, and **it cannot be undone**. Take it out of `.env`, or run this first, which only counts: `docker compose --profile memory-admin run --rm --no-deps memory-admin prune-tables --dry-run`. [What to look at before you update](docs/operations-upgrade.md#from-080-the-variables-of-env-count).

**Check the rest of your `.env` too.** Many variables that the guides named did nothing there. From this version on they count, so a value you wrote and forgot starts to apply, and one out of range stops the start. [Which ones, and who reads each](docs/configuration.md#which-variables-reach-the-containers).

### Changed — Deployment and operation (identity-oauth, T-96)

- **The variables of `.env` reach the services.** Sessions, time limits, database connections, retries of the worker, ages of `prune-tables` and probe. The settings of the scheduled copy still count only for it: a copy made by hand does not change. Without a value of yours, everything stays as it was. The quick package accepts the ones that make sense there: [the list](packaging/standalone/README.md#optional-variables).
- **`deploy-memory.py` checks your configuration before it migrates.** A value that a service refuses used to appear at the end, with the database migrated and the services stopped. Now it stops before the copy and names the variable. It also names the `MEMORY_RETENTION_*` you have, in the plan and in the report.
- **Six settings have a range**: how long a session lasts, four time limits and the largest body. A 0, a negative number or one far too large stops the start. [The ranges](docs/configuration.md#database-sessions-and-providers).
- **`deploy-memory.py` says that it does not use `docker-compose.override.yml`.** It still deploys only what the repository says, but it warns in the plan, at the start and at the end. [What to do with your changes](docs/operations-tuning.md#changes-that-are-not-a-variable).
- **Creating a project says what it did not apply.** `POST /v1/projects` accepted `capture_mode` and `temporal_projection` and ignored them in silence. A project is still created with the capture off, so no program starts to save what people write without somebody choosing it. The answer now names those fields in `ignored`: set them with `PUT /v1/projects/{project_id}/policy`.
- **The setup jobs of the quick package use a lock file of their own**, `change.lock`, in the settings volume. There is nothing to do, and you can go back to 0.8.0.
- **For custom-agents.** `ignored` is an optional field of the answer, and nothing else of the contract changes.

### Changed — Limits, session and versions (identity-oauth, T-101)

- **With HTTPS, everybody signs in to the portal again, once.** The session cookie is now called `__Host-memory_session`, a name that browsers only accept from the server itself. If you go back to 0.8.0, whoever signed in or out in the meantime signs in again. Keys, tokens and agents do not notice, and without HTTPS nothing changes. A script of yours that sends the cookie needs the new name.
- **Each user has a share of the server.** At most 3 reads at once, adding up all their sessions and keys (`MEMORY_READS_PER_USER`): another one waits its turn, and after 12 seconds it gets 429 `rate_limited`. A search never uses more than 3 connections with the database. At most 12 open activity streams (`MEMORY_STREAMS_PER_USER`): above it, 429 `too_many_streams`. A 0 turns each limit off. [The limits](docs/configuration.md#limits-of-requests-quota-and-streams).
- **Filtering the lists by text (`q`) costs less.** Notes, observations and rules use the index, and also find the text of the problem and the correction. Sessions, jobs, history and activity review up to 10,000 rows per page: if there are more, the answer has `scan_limited` and a cursor to go on.
- **Searching facts reads a bounded part.** It takes the 10,000 newest memories and, among them, the validated ones first, up to 2 million characters of facts. If there were more, the map and the search say so. [The caps](docs/operations-tuning.md#caps-on-what-the-portal-reads).
- **The API no longer serves `/openapi.json`.** The contract is still in [`docs/contracts`](docs/contracts/README.md).
- **Newer versions** of nginx (1.31.11), the MCP library (1.30.0) and Starlette in kairos-mcp (1.11.2).
- **The guide says that the identifier of a project is unique in the whole server**, so it must not contain anything confidential.

### Removed — The earlier client (identity-oauth, T-97)

- **`client/`, the `@daycry/kairos` client, is no longer in this repository.** [`kairos-mem`](https://github.com/daycry/kairos-mem) replaces it. An installation that you already have goes on working with its `mp_` key, but it gets no more fixes. [How to change, and what has no replacement](client/README.md).
- **Its guides go with it**: local code analysis, CLI release and parser decision. [Connect a client](docs/install.md) now covers signing in, `kairos-mem` and connecting with a key.
- **Nothing changes in the server.** The API, the 34 tools and the keys are the same.
- **The rehearsal `--roundtrip` of the deployment no longer needs the `kairos` command.** It talks to kairos-mcp over HTTP, and its temporary key is never written to disk.

### Changed — Portal

- **You choose what is saved when you create a project.** The portal explains the capture and lets you turn it on there. It still starts off, and full content asks for the same confirmation as in Captura (Capture).
- **Conectar agente (Connect an agent) tells you to mark all your projects when you sign in with kairos-mem.** Each sign-in replaces the one before, and a project left out stops syncing.
- **The map is easier to read.** It opens framed, and **Centrar mapa** (Centre the map) goes back to that frame. The lines are thicker and their colours are easier to tell apart. Pointing at an item highlights its relations, and the help to move it is in Spanish, as the rest of the portal.

### Fixed

- **Back and Forward close the open window.** The card of a memory used to stay on top of the next page. If you wrote or chose something and did not save it, you stay, the portal tells you, and the history of the browser is left as it was.
- **«Hay actividad nueva» (There is new activity) no longer appears for what you have just saved yourself.** What others do is still announced, also what arrives while it connects.
- **If the answer of something that was saved is lost, the portal takes it as received** when the live activity brings it, and refreshes the list.
- **If the connection fails while you create a project, the portal checks how it ended** and tells you, even if you are already on another page. The project is then in the menu, and if it could not be checked, the form keeps the same identifier so that you do not make two. It could say that the capture was still off when it was not.
- **The browser asks if you leave with something sent and not confirmed**, also from the forms of the page, such as **Crear proyecto** (Create a project) or **Guardar una tarea** (Save a task), and the link of an invitation, which is shown only once, no longer closes with Back.
- **The portal no longer mixes in English.** The kinds, the destinations, the errors, the warnings of the context and the fields of the work are read in Spanish. The API answers as before.
- **The map and the search over many projects load sooner.** The server no longer asks the database project by project.
- **In the card, «Sesión» (Session) is aligned with the other rows of Origen (Origin).**
- **The rehearsal `--roundtrip` works again.** It failed with a 403 when it created its temporary key. If the answer to that creation is lost, or you press Ctrl-C while the key is revoked, the key is revoked all the same. The check after a deployment does it too.
- **The restore guides say the steps that were missing.** The copy of the quick package is now compared with its volumes, and an update downloads the images before anything stops. After you put a copy into service, the scheduled copy and the probe have to be started again. A copy that is still in the volume can be used from there. The quick package can be restored next to its damaged volumes, and without a connection. [Backups and restore](docs/operations-backup.md).
- **The messages and comments that named an old section of the guides** now name the page and the section that hold the detail.

### Documentation

- [How Kairos is built](docs/architecture.md#who-is-who-identities) explains the identities and the authorization server.

### Tests

- A database written by 0.4.2 itself migrates to this version with every row intact. Its keys and its open sessions still enter, and the worker goes on with the jobs that were waiting.
- The proxies of the repository and of the quick package let out only the three public documents of `/.well-known/`, also behind `/mcp/` and `/memory-api/`.

## [0.8.0] - 2026-12-24

**A new portal, ordered by what you need to do**, and the text generation changes without installing again. [How to update](packaging/standalone/README.md#update-from-070).

### Added

- **Change the text generation after the setup.** An administrator asks for another provider or model in the portal, and `reconfigure` applies it on the server, asks for the key there and leaves the settings sealed again. The key never goes through the portal. In the advanced deployment the panel is read only. [How to change it](packaging/standalone/README.md#change-it-after-the-setup).
- **A refused MCP tool says why with a stable code.** The result carries it in `_meta`, under `kairos/code`: `forbidden`, `capture_disabled`, `not_found`… They are the codes of the HTTP API, except that wrong arguments are always `invalid_request`, and the texts do not change. [The list](docs/integration.md#codes-of-a-refused-tool).

### Changed — Portal (identity-oauth, milestone H4)

- **A menu of seven entries.** Inicio (Home), Buscar (Search), Memoria (Memory), Trabajo (Work), Sesiones (Sessions), Proyecto (Project) and Diagnóstico (Diagnostics). Each list lives in one place only. Your saved links still work: an old address opens its new home, with its project and its category.
- **Diagnóstico is only for the global administrator.** It has the operations, the deliveries, the events, the users with their invitations and the state of the queue. The filter by state now looks at every operation, not only at the loaded ones.
- **Inicio tells you what to do.** The portal opens there: the notices with their button, what waits for your answer, what each agent left in 24 hours or 7 days, and the tasks in progress. Each number opens the filtered list. If your project is empty, it tells you where to start.
- **One card for each memory.** It is the same from Memoria, Buscar, Sesiones, the map and Inicio. It shows its state, its origin and its versions. From it you can validate, correct or retire, as your permissions allow. Validating no longer makes you fill in the form: it only asks for evidence if there is none.
- **Review what is pending in a row.** «Revisar una a una» (Review one by one) opens the first memory that is not validated. When you validate, correct, retire or pass it, the next one opens, and it says how many are left.
- **If somebody changes the memory while you correct it, you do not lose what you wrote.** You see the new version and decide. What you had not touched takes the new values, and the portal names the fields that you both changed. Correcting also keeps the label of the source.
- **Memoria has a Documentos (Documents) tab**, and the memories and the rules are filtered by their validation. `GET /v1/projects/{id}/manifest` also gives the title and the category of each document in force.
- **Sources are no longer links.** The address a memory keeps is shown as text: copy it if you trust it.
- **What changes for the rest.** Whoever is not a global administrator no longer sees the operations or the history of events in the portal. If they can write, from Inicio they see why the jobs failed, retry them and reconcile the ones without a result. The API answers them as before.
- **Sesiones says what each one was about and what it did.** You recognise it by its title, its initiative and its date; `GET /v1/sessions` gives `title` and `initiatives`. Its memory, its tools, its tasks and its deliveries open when you ask for them.
- **The notice of failed jobs only counts the ones that trying again can fix.** The ones of versions already replaced are still in Diagnóstico. `GET /v1/jobs` accepts `retryable=true`. The schema moves to version 19, which only adds an index.
- **«Ver sesiones» (See sessions) looks for all the ones that agent worked in**, also the ones another agent opened, and not only among the loaded. `GET /v1/sessions` accepts `agent_id`.
- **Share a project from the portal.** Proyecto → Compartir (Project → Share) shows who may enter and what each person can do. You give access with an exact email or username, change the level or remove it, and it tells you what each person loses before you confirm. Anybody who is not the owner can leave.
- **Hand a project on.** You offer it to somebody with access, and nothing changes until they accept. They see the offer, and who makes it, in Inicio, also without access to the project yet. `owner_offer` has `by_username`, and `capabilities.projects.<id>` has `leave`.
- **Captura explains each choice**, asks you to confirm the consent only for full content, and warns you when the server does not extract facts. If something was left without extracting, a button does it now. Whoever only reads sees what is saved and their own access. With a project chosen in the menu, the page is always about that one.
- **Claves shows what enters the chosen project**, with the revoked ones folded away and a button to see those of all your projects.
- **Conectar agente (Connect an agent) gives you the commands to copy**, without a key and with your address: Claude Code, Codex, OpenCode and Cursor, with `kairos-mem` and with a code for computers without a browser. The ones for Cursor are not tested in a real Cursor, and the page says so. Recommended version of `kairos-mem`: 1.5.1.
- **Import the rules you already have in a Markdown**, such as `CLAUDE.md`. In Memoria → Reglas (Memory → Rules) choose the file or paste the text, look at the rules that come out, and save the ones you want. They stay not validated, and the ones that are already there are not repeated.
- **«Última edición» (Last edit) names a person and what they used**, not an identifier: the portal, an application, a token or a key. The team lists give `updated_by_username` and `updated_with`, with the name of the application, token or key only for its owner and for the administrators of the project. The migration adds one column (version 20 of the schema) and deletes nothing.
- **Archive the work lists you no longer need.** They leave Trabajo (Work) and the reads of the agents, and nothing is deleted: they are in «Archivadas» (Archived), with a button to bring them back. A new task brings the list back too. `POST …/work-state/archive` and `POST …/team-work/archive` do it by API.
- **The buttons follow the permissions of each project.** You only see «Nueva memoria» (New memory) or «Retirar» (Retire) where you can use them.
- **The user manual follows the new menu.** [It has one section for each page](docs/manual.md), with what it is for and the permission it needs. The guides name the new pages too.
- **If you go back to 0.7.0**, finish first any `reconfigure` that was cut halfway: 0.7.0 cannot finish it. [How to do it](packaging/standalone/README.md#go-back-to-070).

### Fixed

- **Validating a memory no longer deletes what Kairos extracted from it.** What was extracted stays, with its validation, if you only change the validation or the category, or add evidence or tags. If you change or remove anything else, or retire the memory, it is retired as before, and the portal tells you before saving. `GET /v1/notes/{id}/versions` says how many there are in `derived`.
- **You can use the portal in two tabs.** When you opened Kairos in another tab, or gave access to an agent from the browser, the first tab answered «Tu acceso no permite esta acción» (Your access does not allow this action) to everything, also to a search, until you reloaded it. If another account enters in the other tab, nothing of the first one is saved in its name.
- **The browser checks the identifier of a new project** before it is sent. The rule was there, but the browser did not understand it and ignored it.
- **If Kairos refuses a validation or a retirement, the keyboard stays on its button**, and what is no longer there, or no longer shared with you, is said as it is, without asking you to try again.
- **«Hay actividad nueva» (There is new activity) only appears when there is.** When you opened a project, the portal counted its whole history as new: Inicio offered to update a view it had just read, and the lists were read twice.
- **Trabajo (Work) tells you when the lists of a team do not all fit.** Before, some were missing without a word. The invitations name the levels as the rest of the portal: Lectura (Read), Escritura (Write), Lectura y escritura (Read and write).

### Security

- **Hardening of the operator scripts.** The ones that start other programs by name now look for them only in the PATH.
- **Taking the access away also withdraws the offer.** If a person loses the access to a project that was offered to them, the server withdraws the offer in the same step and writes it in the audit log.
- **The address of your own text generation server is checked.** The setup and `reconfigure` refuse `localhost`, the services of Kairos and the metadata address of a cloud.

## [0.7.0] - 2026-12-24

**Connect your agents without copying keys.** Claude Code, Codex, OpenCode and `kairos-mem` open Kairos in the browser, and you choose what they can reach and for how long. [How to connect](docs/install.md#connect-by-signing-in-without-a-key). To update: [quick install](docs/server-install.md#update-from-060) or [advanced deployment](docs/operations-upgrade.md#from-060-kairos_public_url).

**Breaking: `POST /v1/keys` no longer creates `mp_` keys.** It now creates a CI token (`mpo_`) that always expires. The keys you already have still work. If a program of yours calls this route or rotates keys, change it before you update:

- Send `ttl_days` (90, 180 or 365) and remove `expires_at`. Without `ttl_days`, or with `expires_at`, it answers 422 `invalid_key_expiry`.
- Send exactly the permissions of a level: `["read"]`, `["publish","validate","write"]` or `["publish","read","validate","write"]`. Any other set, such as `["read","write"]`, answers 422 `invalid_level`. `admin` can no longer be given.
- Use a portal session with `admin` on the projects. A key can no longer create or rotate others, nor itself: it gets 403. If an automation renewed its own key, renew it yourself from the portal before it expires.
- Rotating a key gives a CI token of 90 days, or of the ones `ttl_days` asks for: it no longer keeps the expiry of the old one. A key with `admin` cannot be rotated: create a new token and revoke it.

### Added — OAuth for clients (identity-oauth, milestone H3)

- **CI tokens.** For a process without a browser, create a token in **Configuración → Tokens y claves** (Settings → Tokens and keys): you choose the projects, whether it can read, write or both, and 90, 180 or 365 days. It is shown only once. [Identity](docs/identity.md).
- **Connected applications.** «Mi cuenta» (My account) shows the programs, tokens and keys that enter with your account, and lets you revoke them after a confirmation. How each one starts tells apart two machines with the same program. You only see your own; the global administrator sees those of everybody, with their user. `GET /v1/keys` also gives the type, the application and the owner of each one, and takes `project_id`.
- **Retire the earlier keys.** `memory-admin revoke-legacy-keys` revokes at once every `mp_` key of a person; `--dry-run` says first which they are and whose. It does not touch the tokens nor the key of the probe. Until you run it they still work, and the portal marks them as «Clave heredada» (Inherited key). [How to](docs/operations-access.md#retire-the-earlier-keys).
- **Contract of the OAuth clients, stable.** A test compares every example with the server. [Contract](docs/contracts/kairos-oauth-clients.md).
- **Cleaning of the tokens of applications.** `prune-tables` deletes the ones that expired or were revoked more than 90 days ago. It never deletes an `mp_` key, a CI token or the key of a service, nor a token whose row another key still needs.
- **OAuth metadata.** The server publishes the documents that let a client find out where to sign in (`/.well-known/oauth-protected-resource`, the same for `/mcp`, and `/.well-known/oauth-authorization-server`). Their addresses come from `MEMORY_PUBLIC_URL`; without it they answer 404. [Configuration](docs/configuration.md#oauth-metadata).
- **Every 401 says where to sign in.** The 401 of `/v1` and `/mcp/` carry `WWW-Authenticate` with the address of the metadata, and `error="invalid_token"` when a token came. The body does not change.
- **Tokens bound to the server.** The server accepts OAuth tokens (`mpo_`) only if they were issued for its own address, with the same limits, audit and revocation as a key. `mp_` keys work as before. `GET /v1/auth/me` says the `kind` of the key and its `client_name`.
- **Registration of applications.** An OAuth application can register itself at `POST /oauth/register`, up to 30 times per hour and IP. It can only send the browser back to the computer of the user or to the hosts of `MEMORY_OAUTH_REDIRECT_HOSTS`. `MEMORY_OAUTH_DCR=0` closes it, and `prune-tables` deletes after 30 days the ones that never got a token. There may be 100 of those for each IP and 10,000 in total; without room, a new one takes the place of the oldest of more than a day. Registering gives no access. The quick package takes these variables from its `.env` too. [Configuration](docs/configuration.md#oauth-applications).
- **Authorization and tokens.** An application sends the user to Kairos, and gets a token only after the user approves it with its session: which projects, read or write, and for 90, 180 or 365 days. Nobody gives more than it has, and a key can never approve. The code of the browser is good once and for 60 seconds; a second use stops the token. The application can also end its token at `POST /oauth/revoke`. The page of the portal to approve says who asks, warns when nobody checked its name, and starts with no project selected. [Contract](docs/contracts/kairos-oauth-clients.md).
- **Everything of a person at once.** `memory-admin revoke-keys` also revokes their tokens and the approvals that an application has not used yet.
- **Computers without a browser.** `kairos-mem login --device` shows a code of 8 letters (checked with `kairos-mem` 1.4.3). The user writes the code at `/app/device` from any other device, compares it and chooses the access, as with any application. The code is good for 10 minutes, the page sends nothing by itself, and only `kairos-mem` can use it. Five wrong codes in 15 minutes stop the user from writing more for a while. [Identity guide](docs/identity.md).
- **Applications with a document of their own (CIMD).** Off by default. With the hosts of `MEMORY_OAUTH_CIMD_HOSTS`, the server accepts as identifier the address of a document of the application, and downloads it through `memory-egress`: only from those hosts, without redirects or private addresses, up to 5 KB and 5 seconds, and at most 5 a minute for each IP. If the document cannot be downloaded, the last copy is good for a day; only a 404, a 410 or a document that is not valid take it away. The server warns when it starts if only one of the hosts of Claude Code and Codex is on the list, and an application of a host that is not allowed is told to ask whoever runs the server.

### Fixed

- **A key of whoever administers a project works.** `admin` on a project counts as every permission, for a key or a token as it already did for a session. Before, whoever accepted the ownership of a project had only `admin`, and its keys and tokens got 403 when they read or wrote. A key still has only the projects and the permissions it was given.
- **Redaction of `mpo_` tokens and of a private key glued to a token.** An OAuth token is hidden like a key. A private key block without its end, right after a token, is now refused as it is alone: before, the text of the key stayed in sight.
- **A refused tool says what is missing.** When an application or a key calls an MCP tool without the permission, the error now names the permission and says to connect again with that access. Before, it only said «Operation not permitted».
- **An ended access is also a 401 in the MCP when the call is wrong.** For example, with wrong arguments or a tool that does not exist. If the server does not confirm it within 3 seconds, the program gets the error of the call. Before, the program got the error of the arguments and did not find out that it had to sign in again.
- **`/mcp` without a final slash.** The MCP answers at `/mcp` as it does at `/mcp/`. It used to redirect to an `http://` address: behind HTTPS, the client lost its credential on the way and never connected. The API does not redirect for a final slash either: an address with one slash too many answers 404.

### Changed

- **kairos-mcp needs `KAIROS_PUBLIC_URL`.** The Compose files of Kairos set it from `MEMORY_PUBLIC_URL`. If you keep one of your own, add the variable before you update: without it kairos-mcp does not start. [Update](docs/operations-upgrade.md#from-060-kairos_public_url).
- **`MEMORY_PUBLIC_URL` loses the `:80` of an `http://` address**, as it already lost the `:443` of an `https://` one. If yours has it, register the return address in Google without the port before you update: `http://localhost/oauth/google/callback`.
- **Before you go back to 0.6.0, revoke the `mpo_` tokens.** That version lets them in until they expire, without checking which server they are for and without hiding them. [Go back to 0.6.0](docs/operations-upgrade.md#go-back-to-060).

## [0.6.0] - 2026-12-23

**Breaking: people sign in only with Google.** Read the update steps of your installation first: [quick install](docs/server-install.md#update-from-050) or [advanced deployment](docs/operations-upgrade.md#from-050-sign-in-with-google). You need a Google client of your own (free), and an HTTPS domain name or HTTP on `localhost` or `127.0.0.1`. API keys do not change, so agents keep working even before you configure Google.

**The `kairos-mem` plugin does not synchronize with this version yet.** It signs in with OAuth for clients, which comes in a later version. With 0.6.0 it keeps the memory on your computer; to connect an agent to the server, use an API key ([client guide](docs/install.md)).

### Added — Sign in with Google (identity-oauth, milestone H2)

- **Google sign-in in the portal.** The server checks the identity of the account with Google and never keeps Google's tokens. `MEMORY_OIDC_ALLOWED_DOMAINS` can limit the domains. Only the new `memory-egress` container reaches the Internet for it, and only the Google hosts it needs. [Configuration](docs/configuration.md).
- **Invitations.** The global administrator creates a single-use link, tied to an e-mail or open, that expires in 72 hours by default (`MEMORY_INVITE_TTL`). Nobody can sign up without one. [Identity guide](docs/identity.md).
- **My account** shows the linked Google accounts and the open sessions, and can close the others.
- **Accounts from the server console.** `memory-admin` gains `link-identity`, `unlink-identity`, `list-identities`, `set-admin` and `revoke-keys`, also to recover the administrator without a password. [Identity guide](docs/identity.md).
- **Quick install with Google.** The assistant shows the exact redirect address to register and asks for the Google client. `configure-google` gives a client to an existing installation, or changes it later. [Package guide](packaging/standalone/README.md).

### Added — Agents and portal

- **Short tool list for agents.** With the header `X-Kairos-Tool-Profile: agent`, `tools/list` returns only the eight tools an agent uses, about 78% fewer characters. Without it nothing changes, and every other tool can still be called by name. Servers announce the profiles in `capabilities.features.tool_profiles` of `GET /v1/auth/me`. It needs a client that sends the header, which today means registering the MCP by hand; updating the server does not turn it on. [Setup for Claude Code, Codex and OpenCode](docs/integration.md#short-list-of-tools-for-agents).
- **The Map shows how memories relate**: same session, initiative or artifact, cited document, replaced memory and mentioned entities, with a filter by kind of relation. It says when it leaves relations out.
- **New reads in the API**, which the portal will use in a later version: what needs attention (`/v1/overview`), what a session left, the versions of a memory, the health of the queue, and listings from newest to oldest filtered by date and status.
- **Documentation in English and Spanish.** Every page has both editions, checked against the code. The operations guide is now split by task. [Index](docs/index.md).
- **MIT license for the whole repository.** Until now only the client declared one. The offline ZIP includes it. [License](LICENSE).

### Changed

- **Database upgrade.** Schema v18 adds one index for the session summary. The migration waits at most 5 seconds for a lock; if it cannot get it, it changes nothing and you repeat it. [Update](docs/operations-upgrade.md#update).
- **Backups of the quick install** must include the new `identity` volume, which holds the secret of the Google client. [Backups](docs/operations-backup.md#copy-the-quick-package).
- **`GET /v1/graph`** returns more nodes and links, each with its `kind`.
- **A disabled capture** has its own error code, `capture_disabled`.
- **The advanced deployment warns you** at the end when nobody can sign in to the portal: it names the Google setting that is missing, or says that `MEMORY_PUBLIC_URL` is not an allowed origin. The exit code does not change.
- **The internal MCP** of `memory-api` stays deprecated and is removed in 1.0.0, not in 0.5.0 as the code announced.

### Removed

- **Passwords.** `POST /v1/auth/login` and `POST /v1/auth/password` answer 410 `password_auth_removed`, direct user creation answers 410 `use_invitation`, and `memory-admin set-password` exits with an error. The stored hashes are not deleted, so `--rollback` to 0.5.0 still lets the old accounts in. [Go back to a version with passwords](docs/operations-upgrade.md#go-back-to-a-version-with-passwords).

### Fixed

- **`/mcp` no longer stays at 502** after Docker gives `memory-mcp` another address, for example when the host restarts.
- **A NUL character** in a request is a 422 and not a server error.

## [0.5.0] - 2026-12-21

- **Install from the registry (PR #13, merged after the `v0.4.2` tag).** `kairos-compose.yaml` installs the stack on a Docker or Portainer host with the images on `ghcr.io/daycry/kairos`, which the `publish-images.yml` workflow publishes. The five `0.4.2-*` images are already published with it, but the v0.4.2 release does not include this code. [Server installation](docs/server-install.md).
- **Quick install package.** `KAIROS_TRUSTED_PROXIES` sets the proxies whose `X-Forwarded-For` the API trusts; the default stays the web proxy and the edge gateway. As soon as the setup ends, the `seal` job makes the volume with the AI provider key read-only for the services, and the API does not serve until then: the stack no longer needs another start.
- **Release integrity.** Starting with 0.5.0, `kairos-compose.yaml` pins every image by digest and ships with `kairos-compose.yaml.sha256`. The inference image only installs wheels with a known hash.
- **Identity guide.** The administrator recovery no longer asks for a world-readable password file, and works in the quick install package too.
- **Key families (closing security review).** A key with its own limits, or whose family has them, cannot create users. A key rotates only keys of its own family, and the successor takes, field by field, the stricter limit of the rotated key and of the issuing key; a side without its own limit follows the global value instead of freezing it. [Operations](docs/operations.md).
- **Sealed quick-install volumes.** The `seal` job checks both volumes before changing anything (regular files only, `generation.json` alone in the provider volume, at most 64 KiB each), rewrites every file into a new inode owned by root, so a descriptor opened earlier no longer reaches it, and leaves a `sealed` mark; the API starts only with a complete seal.
- **Key file permissions on Windows.** `kairos doctor` warns `key_file_acl_open` when the key file is readable by broad groups (Everyone, Authenticated Users, Users, Guests, Domain Users and others) or has a broad owner without an Owner Rights restriction, and `key_file_acl_unknown` when the permissions cannot be read.

### Added — Project ownership and MCP results (identity-oauth, milestone H1)

- **Personal project management.** Signed-in users can create and own up to 10 non-personal projects by default (`MEMORY_PROJECTS_PER_USER`). Project administrators can find users by exact email or username and share at three access levels. Permission changes take effect on the next request.
- **Search and extraction.** `search` and `context` report `confidence` when a semantic match is available. Abstention remains opt-in. The capture policy shows extraction status, and project administrators can retry jobs skipped while extraction was disabled.

### Changed — H1 behavior changes for operators and clients

- **Database upgrade.** Schedule a maintenance window and migrate with `--stop-services-before-migrate`. Schema v16 adds identity, invitation and OAuth tables, project ownership, credential types and indexes. Schema v17 adds transfer offers. Both migrations are additive.
- **Ownership transfers.** `PUT /v1/projects/{id}/owner` returns 202 with an offer. Ownership changes only when the recipient accepts it with a session and passes the quota check. A full quota returns 409 `project_quota_exceeded`. Removing the owner's admin permission through `replace_grants` returns 409 `project_owner`. [Transfer workflow](docs/integration.md).
- **Credential capabilities.** Read effective permissions, sharing levels and transfer offers from `capabilities.projects` in `GET /v1/auth/me`. Check `capabilities.features.observation_state` before requesting observation states. `account.password` remains advertised until H2.
- **MCP arguments and results.** Both servers accept `project_id`, `q` and `include_closed`. The deprecated aliases `project`/`projectId`, `query` and `includeClosed` still work. The 22 previously text-only tools now also return `structuredContent`. If duplicating JSON fields would exceed the response budget, `structured_omitted: true` signals that clients should read the text in `structuredContent.result`.
- **Observation states.** In REST and MCP `get_observations`, use `include_state: true` for one state per requested ID and `include_content: false` for states alone. Content is included by default. When the combined response exceeds the MCP budget, both servers drop the items first and flag `structured_omitted: true`. Read `structuredContent.states` directly. [Response limits](docs/integration.md).
- **Private text and secrets.** An unclosed `<private>` hides the remaining text. With `capture`, the server rejects the request before writing with 422 `invalid_private_block`. Secret redaction covers more formats but can miss secrets. Requests exceeding its work budget fail with 422 `redaction_budget_exceeded`. [Known redaction limits](docs/configuration.md#known-limits-of-the-redaction).

### Added — Integration with external repositories (identity-oauth, phase 7, K8-a)

- **Write contracts.** `docs/contracts/mcp-write-tools.json` lists the write tools. The server accepts structured session summaries, and ingestion tests use reference events from `kairos-mem` without running Node.
- **Integration tests.** On each release, `kairos-it.py` runs 11 checks with a temporary service credential. The `kairos-it-stack` artifact lets `kairos-mem` repeat them with the same stack.
- **Phase 7 review.** The phase closed with no open critical or major findings. Backend CI now requires at least 2528 tests, up from 2501.

## [0.4.2] - 2026-12-16

### Added — Quick install and operational visibility (PR #11 and #12)

- Kairos installs on a single Docker or Portainer host from an offline ZIP, with a setup assistant for the `admin` password and the optional AI provider. [Server installation](docs/server-install.md).
- **Portal.** My work searches task fields and preserves pending confirmations across filters. Operations supports status filters and accent-insensitive search.
- **Client.** `kairos status` adds `attention` with up to 20 outstanding failures, including those outside the recent activity window.

### Added — Portal access management (`access-control`, milestone C)

- My account supports password changes and closing other sessions. Agent keys shows expiry and last use, and offers rotation with a grace period.
- Users supports account status, session management and per-project grants. Delegated creation offers only the projects and permissions supplied by the server. [Identity guide](docs/identity.md).
- **Initiative 7 (custom-agents).** The administrative user list with `GET /v1/users/directory` adds `disabled` and `grants`. Edit permissions using the per-project grants. The union in `scopes` is only a summary. All 34 MCP tools retain their contract.

### Added — Credential capabilities (`access-control`, milestone C, phase 13)

- `GET /v1/auth/me` publishes `capabilities`: the actions the credential may run (`users.list`, `users.manage`, `projects.create`, `account.password`, `account.sessions`) and, per project, the permissions it may delegate to a new user (`delegate`) and to a new key (`delegate_keys`; an expiring key delegates keys but no users). The server computes them with the same checks its routes apply; a key never receives the user or account actions.
- **Note for Initiative 7 (custom-agents).** `capabilities` is a new optional field of `/v1/auth/me` (additive in the OpenAPI). Use it to decide what to show, not to authorize: the server still answers 403. The MCP contract does not change.

### Changed — Client and deployment configuration (`access-control`, milestone B)

- **Initiative 7 (custom-agents).** On POSIX, `key_file_too_open` indicates group or other permissions on the key file. Deployment rejects an unsuitable secrets directory with `secrets_dir_unsafe`. Set `MEMORY_SECRETS_DIR` outside the repository and synced folders. Compose no longer defaults to `./secrets`.
- The defaults are 160 requests per minute with a burst of 60, 9,000 daily writes per key and 4 streams per credential. See [messages and retry intervals](docs/integration.md#retry-after-a-429).

### Fixed — Client on Windows (`access-control`, milestone B, phase 12)

- On Windows, the client dispatcher no longer blocks for seconds while it checks the installation: hooks and `kairos status` stop failing with `dispatcher_unavailable`.

### Changed — Client and portal cooldowns (`access-control`, milestone B, phase 11)

- The Kairos client keeps queued captures and their attempt counts across a 429. A write quota pauses delivery while new captures are admitted to disk and reads continue. A rate limit pauses reads and writes. On shutdown the dispatcher keeps redacted captures awaiting remote status for a fresh policy check and records other rate-limited admission drops as `limit_shutdown`. The portal keeps reads available during a write-quota wait and reopens limited activity streams after `Retry-After`.
- **Note for Initiative 7 (custom-agents).** For `rate_limited`, `quota_exceeded` and `too_many_streams`, respect `Retry-After`. Through `kairos-mcp`, match the full fixed tool error text and read its `retry_after`. Keep the operation and its IDs queued until then. Both MCP contracts retain the same shape. [Integration guide](docs/integration.md#retry-after-a-429).

### Added — Limits per credential (`access-control`, milestone B, phase 10)

- **Rate limit per credential, on by default.** Each API key and each portal session has a bucket of 160 requests a minute with a burst of 60, shared by `/v1` and the internal `/mcp`; `GET /v1/auth/me` has its own bucket (12 a minute, burst 12), and health checks, `/metrics`, login and logout are exempt. Above it: 429 `rate_limited` with `Retry-After` and the fixed message `Rate limit exceeded [code=rate_limited retry_after=N]`. An invalid token gets 401 and leaves no state.
- **Daily write quota per key.** 9,000 writes per UTC day by default; when spent, writes get 429 `quota_exceeded` with `Retry-After` until 00:00 UTC and reads go on. A rotated key inherits its limits and shares the daily count with its predecessors. The count is saved in batches of 32. A crash loses at most one batch while saves succeed. If saving fails, the process keeps the pending count and retries it even when the key is idle. If the quota map is full and cannot free a slot, writes from new key families get 429 `rate_limited` with `Retry-After`.
- **Cap of activity streams.** 4 open streams per credential and 50 in total; above them, 429 `too_many_streams` with `Retry-After`. A stream that ends or whose client disconnects frees its slot. The internal `GET /mcp/` shares these slots and ends after 30 seconds even when both caps are disabled. `/metrics` counts every refusal as `kairos_limit_rejections_total{class, reason}` (no key or user label); the `limit_rejected` log line carries the key id, never the token.
- **`admin set-key-limits`.** The operator gives one key its own rate, burst, quota or stream cap (`0` switches a limit off for that key; `--clear` restores the global values). There is no `/v1` route or portal control for it.
- **New settings:** `MEMORY_RATE_LIMIT_PER_MINUTE`, `MEMORY_RATE_LIMIT_BURST`, `MEMORY_RATE_LIMIT_AUTH_ME_PER_MINUTE`, `MEMORY_RATE_LIMIT_AUTH_ME_BURST`, `MEMORY_WRITE_QUOTA_PER_DAY`, `MEMORY_WRITE_QUOTA_BATCH`, `MEMORY_STREAMS_PER_CREDENTIAL`, `MEMORY_STREAMS_MAX`, `MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES` and `MEMORY_LARGE_BODY_CONCURRENCY` (`0` switches each limit off). The OpenAPI documents the 429 of every operation that is not exempt; the MCP contract does not change.
- **Cost by size and large writes.** A write takes one more token for every 32 KiB of its body (`MEMORY_RATE_LIMIT_WRITE_BLOCK_BYTES`, `32768` by default). `memory-api` serves one write of 32 KiB or more at a time (`MEMORY_LARGE_BODY_CONCURRENCY`, `1` by default): another waits up to 1 s and then gets 429 `rate_limited` with `Retry-After: 2`. Only writes with a valid credential hold that slot, and only while they are served; reads, streams, health probes and requests without a credential never do. `/health/ready` runs one read at a time and shares its result for 1 s.
- **Quota refund.** A write the redaction refuses spends no quota: `sensitive_source_requires_review`, `capture_tree_too_large`, `invalid_private_block`, `invalid_private_key_block`, `invalid_secret_assignment`, `invalid_capture_text`, `redaction_budget_exceeded` and the `invalid_agent_input` of sensitive text. Any other refusal spends it, and none gives the token of the bucket back.
- **Note for Initiative 7 (custom-agents).** Treat a 429 as a wait, not a failure: read `Retry-After` (or the `retry_after=N` of the message, which is what reaches a tool result through `kairos-mcp`), keep the work queued and retry after that many seconds without spending an attempt. A publication run should stay under three in a row at the measured pace, or use a key with its own limits from `admin set-key-limits`.

### Changed — Capture and publication

- The client checks the serialized capture budget locally, retires privacy 422 responses and captures affected by withdrawn consent, and deletes their queued bodies. `status` and `doctor` report discards. Pending admissions are limited to 64 captures and 8 MiB.
- **Initiative 7.** Publication and work-state calls check permissions before privacy validation. An unauthorized caller receives 403 before a privacy 422. Corpus answers exclude legacy items that exceed the scan budget.

- Capture and logging recognize more provider tokens and credential formats, including Kairos keys, contextual high-entropy values, command-line flags, Basic credentials and YAML. Reapplying capture redaction preserves its output. Logs also mask recognizable tokens used as JSON property names. A list or object after a secret name (`token: ["..."]`, `{'password': {...}}`) is redacted up to its closing bracket, or to the end of the text if it never closes. Inside it, single quotes and backticks open a string after a character that is not a word character or after a string prefix (`b'…'`, `f'…'`, `r'…'`, `$'…'`, call arguments, tuples and `+` concatenation), so an apostrophe between or after word characters (`it's`, `o'brien`, `students'`) is text; escaped quotes in JSON written inside a string (`\"token\":[\"a\"]`) delimit strings, and a closer of the other type closes nothing. A YAML block sequence after a secret name (`token:` followed by `- value` lines indented at least as much as the name's column) is redacted whole, item by item with each item's continuation lines, block scalars, multiline quotes, map keys and the blank or comment lines between items; this includes CR-only line ends, tab indentation, an anchor or tag without a value (also with spaces after it), a quoted log field and `token: - value` on one line. In a quoted log field the block ends at the quote that closes the field: quoted items (`- "x"`, `- 'x'`, `- ["x"]`), CSV doubled quotes and a quote inside a word do not close it, and a quoted YAML key (`"token":`) is a name, not a field. The column of a name is the indentation of its line past leading list markers, so Markdown bullets after `Rotate the token:`, `## token:` or `**token:**` are redacted as values, while the outer items of a list around `- token:` are kept. An unclosed quote in the comments between the name and the first item hides those comments instead of rejecting the text. Logs replace any JSON-shaped line longer than 4,096 characters with the marker, with or without escapes.
- Java properties with a plain secret name (`-Dpassword=…`, `-Dtoken=…`) and curl argv lists with wrapper options, values or assignments (`["sudo","-E","curl","-u","user:…"]`, `['env','A=1','curl',…]`) are redacted like the dotted properties and the plain `curl -u user:…` command.
- **Note for Initiative 7 (custom-agents).** More documents, private work-state entries and team-work entries containing secrets are rejected. Clients continue to receive `sensitive_source_requires_review` for documents and `invalid_agent_input` for work entries. Project and credential metadata use the existing `invalid_request` code. In stored `work-state` and `team-work`, numbers and booleans in secret-named fields become `"[REDACTADO]"`. Non-token secrets in `structured` keys also cause 422 `sensitive_source_requires_review`. All text rules apply to keys inside JSON text, and every duplicate member is scanned, even when the last value is a literal marker. Duplicate members count toward both the node limit and the scan budget. A `<private>` block spanning separate strings in the same JSON text causes 422 `invalid_private_block`. JSON text with an integer longer than 4,300 digits causes 422 `invalid_capture_text`, and JSON text beyond the parser's nesting limit causes 422 `capture_tree_too_large`. These responses come from the shared privacy check, so they also reach documents, `work-state`, `team-work` and corpus inputs (route table in `docs/operations.md`); `remember` through MCP discards them as `invalid_capture_text` without retrying. When a duplicate member is the only change, the rescans of the reserialized text spend the 4x scan budget, as do the stabilizing passes of redacted text inside JSON: one JSON object inside a string can already cause 422 `invalid_capture_text` at about 300 bytes (322 B with two levels) when the text rules misread one of its members (such as `{\"token\":null}`), and three levels can without one. A `<private>` block spanning strings returns `sensitive_source_requires_review` in documents and ingest `source` and `invalid_request` in project and credential metadata. Invalid JSON that reaches the parser's recursion limit first (thousands of unclosed `[`) also causes 422 `capture_tree_too_large`. If the reserialized text cannot be kept as is or with escaped quotes, the whole value becomes the marker as a JSON string. The client formats some numbers differently from the server (`1e-6` becomes `0.000001` in the client and `1e-06` in the server) and may turn into the marker a capture that the server keeps.
- Creating a project, key or user with a secret in the name or title returns 422 `invalid_request`.
- Corpus creation (`POST /v1/projects/{project_id}/corpora`), query (`POST /v1/projects/{project_id}/corpora/{name:path}/query`) and generated answers (`POST /v1/projects/{project_id}/corpora/{name:path}/answers`) reject secret inputs with 422 `invalid_agent_input`. Generated answers and citations retain `corpus_answer_invalid` and `corpus_answer_citation_invalid`.
- Failed logins store a digest of the submitted username. Migration 14 converts existing attempts in place. JSON text in captures and logs masks token-shaped property names and preserves colliding entries.

### Changed — `access-control` initiative, milestone A (2026-11-20 to 2026-12-07)

Kairos adds ways to recover accounts, withdraw access and manage sessions and API keys. [Ledger](docs/roadmap/2026-11-19-access-control/tasks.md)

- **Passwords and login.** Passwords use a higher scrypt cost, and existing hashes upgrade on the first successful login. `POST /v1/auth/password` changes the password and closes the other sessions. Operators can reset a password and close every session with `admin set-password`. Bootstrap, reset, deployment, acceptance and rehearsal read password files as UTF-8 without a BOM and remove only one trailing newline, preserving spaces. Invalid encoding or a BOM returns `password_file_invalid`. Failed logins are limited by client IP (10 in 15 minutes by default, with a configurable IPv6 prefix), and failures to change a password can be limited by user or IP. A rate limit returns 429 with `Retry-After`. Password checks have bounded concurrency. Requests for the same account wait in arrival order, with up to `4 × MEMORY_LOGIN_CONCURRENCY` account waiters in total. Further requests needing to wait receive 503 `login_busy` with `Retry-After`.
- **Users, permissions and sessions.** `PATCH /v1/users/{id}` and `admin disable-user` / `enable-user` manage user access. Disabling a user takes effect on their sessions and keys immediately. Administrators can replace a user's project grants with `PUT /v1/users/{id}/grants`, with effect on the next request. Users can list and close their own sessions, and a global administrator can list and close another user's sessions. OpenAPI documents the access routes, and the operations guide covers the new controls. The `access.credential` audit event records the type and ID of the credential used to create a user or create or rotate a key.
- **API keys.** Keys support optional expiry. The key list shows expiry and last use, and `/v1/auth/me` shows `expires_at`. An expiring key cannot create a key that outlives it (422 `invalid_key_expiry`) or create a user (403). The owner or a global administrator can use `POST /v1/keys/{id}/rotate` to issue a replacement with a grace period for the old key (24 hours by default). Rotation never extends an expiry. Owners can list and revoke their own keys from a session after losing access to a project. `kairos doctor` warns when expiry is less than 14 days away and distinguishes expired keys from invalid keys.
- **Proxy and deployment.** The web proxy forwards `X-Forwarded-For` so the API can record the real client IP using `MEMORY_TRUSTED_PROXIES`. The `portal-api` and `portal-edge` networks are configurable via `MEMORY_PORTAL_*`. The upgrade from 0.4.1 adds columns and indexes in schema 13 and preserves users, sessions and keys. Before switching images, `--rollback` resets the admin password from the bootstrap file at the legacy cost and reports `incompatible_users`. If the services already use the target images and no newer operator image is available, rollback skips the reset with a warning and reports `incompatible_users: null`.

**Action for existing installations.** Review any explicit `MEMORY_TRUSTED_PROXIES` setting in `.env` and recreate `memory-api` and `memory-web`. After `--rollback`, accounts other than admin that use the new hash need `admin set-password`. [Recovery command](docs/operations-upgrade.md#go-back-to-the-previous-version---rollback)

## [0.4.1] - 2026-11-19

### Added — `reliable-operations` initiative, milestone B (2026-11-17 to 2026-11-19)

- **Optional abstention in search.** `POST /v1/search` and the `search` tool accept an optional `abstain` boolean. With it on, the answer is `items: []` and `abstained: true` when the best semantic similarity is below the threshold of the embeddings model (`MEMORY_ABSTAIN_THRESHOLDS`, `model=threshold,...`) and no lexical layer returned anything; a degraded or truncated semantic layer, a lexical hit, a lexical layer that failed or ran out of time, or a model without threshold never abstains (the last adds `abstention: "uncalibrated"`). `MEMORY_ABSTAIN_DEFAULT` (`off` by default) sets what a request without `abstain` does. Without `abstain` the answer is exactly the previous one. The contracts only gain optional fields (`abstain`, `abstained`, `abstention`, also in `result_schemas.search`); calibrating `nomic-embed-text` on the 96-question evaluation set found no threshold with at least 70 % correct abstention and at most 5 % false abstention (0.60 gives 50.0 % and 2.8 %), so it stays `uncalibrated` and no threshold ships by default; the `retrieval-eval` gate now measures both rates. **Note for Iniciativa 7 (custom-agents):** `result_schemas.search` has `additionalProperties: false`, so a strict client built on the previous schema would reject `abstained`; abstention stays off by default (decision P-04) until that client consumes it, and turning it on changes what `custom-agents` sees (a search may answer `items: []`), so it should be decided together with that client; without a threshold per model an `abstain` request only adds `abstention: "uncalibrated"`. With `MEMORY_ABSTAIN_DEFAULT=on`, `POST /v1/context` and the `context` tool (they have no `abstain` of their own) also carry `abstained`/`abstention` and can return `context: ''` with no items.
- **A stuck queue is visible.** `/metrics` publishes `kairos_jobs_oldest_pending_seconds` (how long the oldest job that could already run has waited; 0 with an empty queue). `admin probe` compares it with `MEMORY_QUEUE_STUCK_SECONDS` (900 s by default) and, above it, logs `queue_stuck` and exits non-zero. The client side has its own check: `kairos doctor` reads the on-disk capture queue (read-only) and, when the oldest undelivered capture is older than `KAIROS_QUEUE_STALE_SECONDS` (900 s by default), reports `capture_queue_stale`, status `degraded` and **exits 1** (it used to exit 0). **Note for Iniciativa 7 (custom-agents):** a caller that treats a non-zero exit of `kairos doctor` as a failure will now see one for a stuck capture queue.
- **Round-trip probe.** `admin probe-provision` creates the `kairos-probe` project and a service account whose key can touch nothing else; `admin probe` writes a note, waits for its `embed` job, finds it by the semantic path, retires it, purges its rows and writes `kairos_probe_success` and the duration of each stage to a metrics file. The optional `memory-probe` service (profile `probe`) runs it every `MEMORY_PROBE_INTERVAL` seconds (300 by default) with a healthcheck on its own heartbeat; its searches always send `abstain: false`, so `MEMORY_ABSTAIN_DEFAULT=on` cannot make it fail. `docs/examples/prometheus-rules.yml` has example alerts (`KairosProbeFailing`, `KairosProbeSilent`, `KairosQueueStuck`, `KairosQueueScrapeBroken`, `KairosJobsFailed`); Kairos reads none of them and sends no notification itself.
- **Safer deployment and rollback.** `scripts/deploy-memory.py` takes a lock per project (a second deployment exits 3 with `deployment_locked`), tags the images in use before building (`<version>-<mark>`, the two newest kept) and `--rollback` goes back to those images without migrating (exit 4 `no_previous_images` if there is nothing to go back to, exit 5 `already_at_previous` if it already is). `apply` and `--rollback` also recreate `memory-probe` and `memory-backup` when they were running (an interrupted copy is dropped and made again in the next cycle), with the Compose files their container was created with (so `memory-backup` keeps the `rclone` override and its `egress` network); one created with other files, with no reliable label or (in an isolated rehearsal) without the rehearsal override is left running and the report says `*_recreate_skipped`; the console prints a command to run by hand with every `-f` of its label in order (plus the rehearsal override for a rehearsal container created without it), or, with no reliable label, with a `-f '<files it was created with>'` marker to replace (nothing is made up).
- **Limits and healthchecks.** Compose gives every service a memory limit and a CPU limit (`MEMORY_<SERVICE>_MEM_LIMIT`, `MEMORY_<SERVICE>_CPUS`, defaults in `docs/configuration.md`) and the long-running ones a healthcheck, and the Ollama proxy declares `extra_hosts: host.docker.internal:host-gateway` so the default `OLLAMA_UPSTREAM` also works on Linux.

**Action for existing installations:** `memory-backup` no longer joins the `egress` network. If your destination is `rclone:`, start it with `docker compose -f docker-compose.yml -f docker-compose.backup-rclone.yml --profile backup up -d memory-backup`; otherwise the copies stop being uploaded at the next `up`. A `dir:` destination needs nothing.

### Changed — `reliable-operations` initiative, milestone A (2026-11-15 to 2026-11-16)

Kairos no longer loses data or stops when the database does: copies are verified, encrypted and sent out of the machine on a schedule, the worker rides out a database outage, and the tables that only grow have a retention. [Ledger](docs/roadmap/2026-11-15-reliable-operations/tasks.md)

**Backups you can trust**

- **Verified copies.** Every copy has a manifest `<copy>.json` (sha256, size, schema version, time and per-table row counts and fingerprints). `admin verify-backup` detects an altered byte, a truncated copy or a missing or tampered manifest without decrypting anything. Manifests are format 2; copies of the earlier format are refused with `backup_manifest_format_unsupported` and need a new copy.
- **Encrypted copies.** With `MEMORY_BACKUP_RECIPIENTS_FILE` (public `age` recipients) the copy is encrypted as `<name>.age` and the dump in the clear never touches the disk; `MEMORY_BACKUP_REQUIRE_ENCRYPTION=1` refuses to write a plain copy. The private key never lives on the server: losing it means losing the copies. A decrypted dump is checked against the manifest of the encrypted copy with `admin verify-backup --manifest` or `admin restore-check --from-manifest`.
- **Retention of copies.** `admin backup --prune --keep N` verifies the N newest copies, deletes the older ones of its own name and never touches another file.
- **Safer deployment.** `scripts/deploy-memory.py` gives the copy, the content manifest and their verification a deadline (`--backup-timeout`, 3,600 s by default, up to 24 h) and can restore the previous copy into an isolated, ephemeral PostgreSQL and compare its tables with the manifest before migrating (`--verify-backup`; for an encrypted copy it only checks integrity).
- **Scheduled external copy.** `admin backup-cycle` (and the optional `memory-backup` service, profile `backup`, every 24 h) makes an encrypted copy, verifies it, sends it to a directory (`dir:<path>`) or an `rclone` remote (`rclone:<remote>:<path>`), reads it back there, and applies the retention of both places. Only encrypted copies leave the machine, and it refuses to start without recipients. Any failure of the cycle (an invalid setting at start and a failed local retention included) sets `kairos_backup_offsite_success` to 0 in `kairos-offsite.prom`, logs `backup_offsite_failed` or `backup_cycle_failed`, keeps every local copy and retries on the next cycle. Its database and `pg_dump` connections time out when connecting and use TCP keepalives (a half-open connection fails the cycle instead of hanging the service), and `rclone` retries the upload. The destination must belong to one installation.
- **Restore runbook.** [Operations](docs/operations.md) has the step-by-step restore, with the private key outside the server, and `scripts/rehearse-restore.py` rehearses it end to end in an isolated project until the restored tables equal the manifest.
- **Closing of the milestone.** A refused start of `backup-cycle` also sets the metric to 0; a failure of only the local retention logs `backup_cycle_failed`; a copy changed after it was verified is never sent (it is checked and uploaded from the same open file, without following links; `rclone` receives it with `rcat`). `scripts/rehearse-reliable-operations.py` rehearses, in an isolated project, the restore, the measure of the fingerprints and a stop and start of the database with the worker running.

**A server that rides out a database outage**

- **The worker waits instead of dying.** When the database stops answering it waits with growing pauses (up to `MEMORY_WORKER_DB_BACKOFF_MAX`, 60 s by default), logs `store_unavailable` and takes the queue up again when the database is back. A result it cannot save is kept and written again (up to `MEMORY_WORKER_WRITE_RETRY_SECONDS`); an outage longer than the lease can cost the attempt. A database error is now told apart from a provider failure (`store_error`).
- **A job that cannot finish stops being retried for ever.** A job whose worker dies without stopping is no longer claimed once it uses `MEMORY_MAX_ATTEMPTS`: it ends `failed` with `attempts_exhausted` and `POST /v1/jobs/{id}/retry` revives it. An invalid `MEMORY_MAX_ATTEMPTS` or `MEMORY_LEASE_SECONDS` stops the startup.
- **Connection pool and deadlines.** API and worker reuse connections from a pool (`MEMORY_POOL_MIN`/`MAX`/`TIMEOUT`, 1/10/5 s) and use connection and statement deadlines and TCP keepalives (`MEMORY_CONNECT_TIMEOUT`, `MEMORY_STATEMENT_TIMEOUT_MS`, `MEMORY_TCP_*`). A query that hangs is cancelled by the server. `MEMORY_CONNECT_TIMEOUT` and `MEMORY_POOL_TIMEOUT` must differ by at least 1 s (the service refuses to start otherwise). A warm pool opens no new connection per search.
- **Clear errors.** A database that answers too slowly gives 503 `store_timeout`, a saturated pool 503 `store_busy` and an outage 503 `service_unavailable`, each with a fixed message and a `request_id`; search never answers 200 with a partial result for these. `/health/ready` stays 200 with a full pool and gives 503 only when the pool never delivered a connection.
- **Permissions per transaction.** Permissions are read once per transaction: a revoked key, user, session or grant stops working from the next request, also after waiting for a lock (ingest, publish, delete and retry answer 401/403). A hybrid search makes 14 fewer queries (63 to 49 with the pool).
- **Faster job claim.** Claiming a job no longer walks and sorts everything pending: with tens of thousands queued it goes from about 110 ms to under 1 ms. Two partial indexes (schema version 12) are added without touching rows or columns.

**Tables that no longer grow for ever**

- **`admin prune-tables [--dry-run]`.** Deletes old rows in batches from `login_attempts` (30 days), expired or revoked `web_sessions` (30), `audit_events` (365) and orphan failed jobs (90: no receipt, not cited by a kept event and not the current version of a document or note), by the `MEMORY_RETENTION_*_DAYS` windows. Nothing runs it on its own; `backup-cycle --prune-tables` can run it at the end of each cycle. `events` is **not** pruned unless you set `MEMORY_RETENTION_EVENTS_DAYS`; each real run leaves a `retention_prune` row in `audit_events`. Pruned orphan jobs answer 404 on `GET /v1/jobs/{id}` and retry; the MCP contract is unchanged.

Migrations are additive and `docs/contracts/kairos-mcp.json` is unchanged. Everything new is for the operator; clients only see the 503 codes, `attempts_exhausted`, `store_error` and the pruned jobs described above.

### Changed — `three-components` initiative (2026-11-12 to 2026-11-14)

Kairos is split into three components: the server, kairos-mcp and the CLI, plus the web portal. The server no longer needs a language model. [Ledger](docs/roadmap/2026-11-12-three-components/tasks.md) · [final review](docs/roadmap/2026-11-12-three-components/review.md)

- **Three components in one repository.** The server lives in `server/` (the Python package is still `memory_platform`, built with `server/memory_platform/Dockerfile`), kairos-mcp in `mcp/`, the CLI in `client/` (was `packages/kairos-cli/`) and the portal image in `web/` (`web/Dockerfile`, `web/nginx.conf`). Compose keeps the same services, names, volumes and networks; only the build paths changed. `npm pack` of the CLI lists the same files. Server, kairos-mcp and CLI moved together to 0.4.0 (this release is 0.4.1).
- **No extraction in the server by default.** `MEMORY_EXTRACT_ENABLED` is `0`: an event with `generate: true` (the CLI sends it with summaries) is accepted with 202 and creates no `extract` job. The receipt gains an additive `extraction: "disabled"` field. Jobs already queued are kept and marked `extraction_disabled`; `POST /v1/jobs/{id}/retry` queues them again once extraction is on.
- **`corpus_answer` is off by default.** `MEMORY_CORPUS_ANSWER=off` keeps the tool in the list of 34 and rejects a new request with `corpus_answer_disabled` without calling any provider (repeating a saved `request_id` returns the saved answer while `MEMORY_LLM_MODEL` is unchanged, or a conflict if the request or the model differs); `corpus_answer_status` still reads saved answers.
- **No default model.** `MEMORY_LLM_MODEL` has no value any more; turning on extraction or generated answers without it stops the startup with a message that names the variable. An installation that relied on the previous default must set it.
- **A closed Ollama proxy.** The internal proxy only forwards `/api/embed` and `/api/version`; everything else gets 403 from the proxy. `OLLAMA_ALLOW_CHAT=1` also allows `/api/chat`. The proxy no longer runs as root.
- **`/mcp` now goes to kairos-mcp.** The web proxy (`127.0.0.1:5173/mcp/`, the address `kairos mcp` uses) serves kairos-mcp instead of the server's own MCP, and `memory-web` joins the internal `mcp` network and waits for `memory-mcp`. The CLI bridge needs no change; the differences a client sees (Bearer credential only, `structuredContent` in 12 tools, a 401 without `X-Request-ID`) are in [integration](docs/integration.md#connect-with-kairos-mcp).
- **The internal MCP is deprecated and goes in 0.5.0.** It stays at `memory-api:8790/mcp/` through 0.4.x with `Deprecation: true` and `Sunset: 0.5.0` on every response and one `mcp_legacy_used` log event per call (method, status and request id, nothing else). `MEMORY_MOUNT_MCP=0` unmounts it and `/mcp` answers 404; the default is `1`. Migration notes: [integration](docs/integration.md#the-internal-mcp-deprecated-removed-in-100) and [operations](docs/integration.md#the-internal-mcp-deprecated-removed-in-100).
- **kairos-mcp, a container of its own.** The 34 MCP tools are served by `memory-mcp` (`mcp/`), which has no database access: it calls `/v1` with the caller's Bearer, wraps read results as untrusted data and publishes the same tools and contract as before (`docs/contracts/kairos-mcp.json` only gains `x-kairos-*` keys and `structured`).
- **A REST `/v1` endpoint for every MCP tool.** Each tool has a `/v1` counterpart with the same permissions, so any HTTP client can do what the MCP tools do.
- **Versioned observation and session-summary schemas.** `docs/contracts/observation.v1.schema.json` and `session-summary.v1.schema.json`, with valid and invalid examples checked by the tests.
- **Continuous integration.** Six GitHub Actions jobs (server, retrieval-eval, mcp, client, web, contracts) run on every push and pull request, read-only and with actions pinned by SHA.
- **Deployment check of `/mcp`.** `scripts/deploy-memory.py` checks `/mcp` with a temporary read key that it revokes at the end (the portal session no longer reaches kairos-mcp), says on the console when `/mcp` was not checked, and can run an isolated rehearsal with a simulated embedding provider (`--embed-stub`, `--roundtrip`). After updating, recreate the `ollama` service too: its template now uses `OLLAMA_ALLOW_CHAT`.

### Changed — `retrieval-quality` initiative (2026-11-09)

Search is now measurable and finds more of what you stored. [Ledger](docs/roadmap/2026-11-09-retrieval-quality/tasks.md) · [final review](docs/roadmap/2026-11-09-retrieval-quality/review.md)

**Search quality**

- **Retrieval evaluation.** A frozen synthetic dataset of 72 questions (Spanish, English, typos, long documents) and a `retrieval-eval` gate measure recall@k and MRR per layer and subset, offline. Combined search went from recall@5 0.50 and MRR 0.34 to 1.00 and 0.97. With the real `nomic-embed-text` model it reaches 1.00 and 0.99.
- **pgvector and HNSW.** Semantic search runs in PostgreSQL with pgvector instead of cosine similarity in Python. An HNSW index covers the indexed model, and exact SQL cosine covers the rest, with the same permissions and time limits. The PostgreSQL image is now a derived image with a pinned pgvector version.
- **Language-aware full-text search.** Notes, documents, facts, agent corpora and portal filters ignore accents and match word forms in Spanish and English (`canción`/`canciones`, `failed`/`fails`). When few results come back, `pg_trgm` adds near matches for typos and identifiers such as `ERR-4471`, marked as approximate.
- **Chunking for long texts.** Documents and notes are split into chunks of about 1,500 characters with 200 of overlap. Search now finds content past the old 8,000-character cut, and results carry an optional `matched_chunk` with the passage that matched. `admin backfill-chunks` prepares existing content and runs during deployment.
- **Hybrid search by default, with degradation.** If only the semantic layer fails, search and context still return the lexical results and say so in an optional `degraded` field (`timeout`, `provider_error`, `store_error`, `no_vectors`, `embeddings_disabled`). An optional `semantic_budget_ms` caps the time spent on the semantic layer.
- **Tunable fusion.** "Validated" is now a tunable bonus in the combined ranking (`MEMORY_FUSION_VALIDATED_BONUS`), no longer an absolute order. `MEMORY_FUSION_K` and `MEMORY_FUSION_WEIGHTS` are configurable too.

**Operations**

- **Structured logs.** The API and the worker write one-line JSON logs with level, event, duration and request id. Secrets are redacted, every previously silent failure leaves a trace with its exception type, and third-party libraries never log below INFO.
- **Prometheus metrics.** `GET /metrics` exposes search-layer latency, provider errors by code, job queue depth, failed jobs by code and embedding-slot saturation, all with closed label values. It answers only on the internal network, or with admin credentials, or not at all (`MEMORY_METRICS`), and nginx and Caddy never publish it.
- **Additive migrations up to schema v11.** These add the `vector` extension, `unaccent`, `pg_trgm`, per-language columns, the `memory.embedding_chunks` table and a partial index on failed jobs. A test now fails if any migration drops or rewrites existing data.
- **Deployment rehearsal.** `scripts/deploy-memory.py` can run an isolated rehearsal project. The full activation (migration, vector and chunk backfill, verification) was rehearsed end to end with identical content and an empty queue at the end. The real deployment moves to Initiative 5 of the [master plan](docs/roadmap/2026-11-10-platform-audit/plan.md).
- **Manuals.** The architecture, configuration, operations, integration and user manuals cover all of the above, and every new variable is listed and passed through Compose.

**Clients and contract**

- **MCP contract.** Additive changes only: the optional `matched_chunk`, `degraded` and `semantic_budget_ms`. All 34 tools keep their contract.
- **CLI 0.3.0 (unpublished).** Automatic context also uses semantic search, within a 1.1 s budget, and accepts the server's `degraded` notice.

**Known limits**

- With the real embedding model, one of 12 long-document questions ranks second instead of first (`ca18:long`). This is accepted as debt; the fusion will be tuned against the real model in Initiative 5.

### Added — earlier initiatives (2026-11-04 to 2026-11-06)

These ledgers predate the current format and `changelog-sync` cannot read them, so this summary follows their checklists.

- **Native product (`native-product`, 2026-11-04).** Kairos becomes a standalone repository with a native API and worker on PostgreSQL. It adds private work state per actor and project, 23 MCP tools, a "My work" view, a dependency-free Node installer, a deployment flow with backup and MCP verification, its own manuals and exported contracts. The MCP tools were accepted in real Claude Code, Codex and OpenCode clients. [Ledger](docs/roadmap/2026-11-04-native-product/tasks.md)
- **Automatic memory per client (`automatic-memory`, 2026-11-05).** Native client events are captured automatically, with privacy applied before anything is stored. A recoverable outbox, a local dispatcher over authenticated loopback IPC (hooks never call the remote server) and bounded, authorized context injection complete the flow. The installer merges hooks without removing other configuration. Accepted in Claude, Codex and OpenCode. [Ledger](docs/roadmap/2026-11-05-automatic-memory/tasks.md)
- **Functional workflows (`functional-parity`, 2026-11-06).** This adds local code search, outline and symbol expansion with explicit exclusions and limits. It also adds named observation writes and tool-use retrieval, and shared team work separate from private lists. Generated corpus answers come with token budgets and checked citations, and there are observation, rule, work and activity views. Registry publication of the package is still pending. [Ledger](docs/roadmap/2026-11-06-functional-parity/tasks.md)
