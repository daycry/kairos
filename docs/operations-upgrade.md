**English** · [Español](operations-upgrade.es.md)

# Update Kairos and go back

This page covers the **advanced deployment** (the Compose file of the repository and `scripts/deploy-memory.py`). To update the quick package, follow its own steps: [from 0.14.0](server-install.md#update-from-0140), [from 0.13.0](server-install.md#update-from-0130), [from 0.12.1](server-install.md#update-from-0121), [from 0.12.0](server-install.md#update-from-0120), [from 0.11.0](server-install.md#update-from-0110), [from 0.10.0](server-install.md#update-from-0100), [from 0.9.0](server-install.md#update-from-090), [from 0.8.0](server-install.md#update-from-080), [from 0.7.0](server-install.md#update-from-070), [from 0.6.0](server-install.md#update-from-060) or [from 0.5.0](server-install.md#update-from-050).

| I want to… | Command |
|---|---|
| See what the deployment would do, without changing anything | `python scripts/deploy-memory.py` |
| Update | `python scripts/deploy-memory.py --apply` |
| Update with the API and the worker stopped during the migration | `python scripts/deploy-memory.py --apply --stop-services-before-migrate` |
| Go back to the previous version without touching the data | `python scripts/deploy-memory.py --apply --rollback` |

Run the commands from the root of the repository. On Linux the interpreter is usually called `python3`.

## Before you update

1. Read the new entries of the [CHANGELOG](../CHANGELOG.md).
2. **From 0.8.0 or earlier, look for `MEMORY_RETENTION_` in your `.env`.** It did nothing there. After the update, the next `prune-tables` deletes the rows older than that value, and it cannot be undone: see [before you prune](#from-080-the-variables-of-env-count).
3. Check that `MEMORY_SECRETS_DIR` points to your private directory, outside the repository and any synchronized folder. An unsafe path ends with `secrets_dir_unsafe`.
4. Check the [free space](#space-and-memory-to-migrate) and whether a pending migration [needs a window](#what-each-migration-blocks).
5. Look at when the scheduled copy (`memory-backup`) runs. A copy in progress can make the migration fail; see [if the migration fails](#if-the-migration-fails).
6. Prepare an API key that can read every project if you want the deployment to check `/mcp/` and the documents.
7. If the change is large, [rehearse it](#rehearse-a-deployment) first.

Migrations only add: they keep memories, documents, identities and hashes, and they do not make you send sources again. **Never use `down -v`, volume clean-ups or a restore over the database in use as part of an update.** The volumes hold all your data.

The Compose file keeps the name `knowledge-graphs` for the project and its volumes. Do not change it: Docker would create an empty database next to yours.

Update the server first and the clients afterwards. The local queues of the clients are kept, but they are tied to the server address and to the project: do not copy a queue to another connection.

### From 0.8.0: the variables of `.env` count

Many variables that the guides named did nothing in `.env`. Now they reach [the services](configuration.md#which-variables-reach-the-containers), with whatever you wrote and forgot there.

**The ones that begin with `MEMORY_RETENTION_` delete data.** The update itself deletes nothing, but the next `prune-tables` does, and so does the scheduled copy if you run it with `--prune-tables`: there, stop it or take the variable away before you update. The script names in the plan and in the report the ones you have. Take them out of `.env`, or see how much they would delete before you prune:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin prune-tables --dry-run
```

If a service refuses a value, the script stops in the `settings` phase, before the copy and the migration. Correct `.env` and run it again.

### From 0.8.0: with HTTPS, everybody signs in again

With `MEMORY_COOKIE_SECURE=1` the session cookie has a new name, so the open sessions of the portal stop working once. Each person signs in again with Google. Keys, tokens and agents do not notice. The first time that a person signs in or out, the old cookie is deleted and its session is closed. If you go back to 0.8.0, whoever did so signs in again. Without HTTPS nothing changes.

### From 0.6.0: `KAIROS_PUBLIC_URL`

kairos-mcp now needs the variable `KAIROS_PUBLIC_URL`. The Compose file of the repository and the one of the quick package already set it from `MEMORY_PUBLIC_URL`, so with them there is nothing to do, even if you have no public URL. **If you keep a Compose file of your own, or change only the image, add it to `memory-mcp` before you update**, with the value of `MEMORY_PUBLIC_URL` or empty. Without it the container does not start, its log names the variable and agents lose `/mcp/`.

**If a program of yours creates or rotates keys with `POST /v1/keys`, change it before you update**: it needs `ttl_days` and a level, and only works with a session of the portal. What to change is in the [CHANGELOG](../CHANGELOG.md#070---2026-12-24). The keys you already have still work until you [retire them](operations-access.md#retire-the-earlier-keys).

### From 0.5.0: sign-in with Google

From 0.4.x the steps are the same, and you go straight to this version. Update with `--stop-services-before-migrate`, because more [migrations](#what-each-migration-blocks) are pending.

From 0.6.0 people sign in only with Google. Data and keys are kept and agents keep working, but **nobody can enter the portal until you finish these steps**:

1. Create a Google client of type **Web application** with the redirect URI `<address of the portal>/oauth/google/callback`, for example `https://kairos.example.com/oauth/google/callback`. The details are in [Google setup](configuration.md#google-setup-in-memory-api).
2. In `.env`, set `MEMORY_PUBLIC_URL` to the address of the portal, for example `https://kairos.example.com`, and `MEMORY_OIDC_GOOGLE_CLIENT_ID` to the ID of the client. The same address must be in `MEMORY_ALLOWED_ORIGINS`.
3. With an editor, save the secret of the client, on one line, in the file `google_client_secret` of `MEMORY_SECRETS_DIR`. On Linux that directory needs the permissions `0700`.
4. [Update](#update) with `--apply`. If one of these settings is missing, the deployment ends with a warning that names it.
5. Link your Google account to the administrator and sign in within 72 hours. `--google-email` does not work here: it is only for a new installation.

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin link-identity --username admin --email admin@example.com
   ```

6. Link the other accounts in the same way, each with its `--username`. `list-identities` shows them all.

If you need to undo it, see [go back to a version with passwords](#go-back-to-a-version-with-passwords).

## Update

First get the code of the last published version. `main` can be ahead of it:

```sh
git fetch --tags origin
git checkout $(git describe --tags --abbrev=0 --match "v*" origin/main)
```

Then look at the plan. It changes nothing:

```sh
python scripts/deploy-memory.py
```

And apply it:

```sh
python scripts/deploy-memory.py --apply --stop-services-before-migrate --verify-key-file /private-path/read-key
```

This version asks for `--stop-services-before-migrate`: see [what each migration blocks](#what-each-migration-blocks).

Kairos has no passwords, so the script cannot open a session to check itself. With `--verify-key-file` it queries `/mcp/`, the tool catalogue, the documents and their hashes. Without that option it only checks that the services answer and writes `mcp_checked: false` in the report.

Wait for the final line. `Kairos deployment verified.` means that it ended well. `Kairos deployment verified; /mcp not checked: …` means that the services answer but `/mcp/` was not checked. Any other ending is a failure: the script never announces a partial success.

A `WARNING` after that line saying that `nobody can sign in to the portal` is not a failure, and the exit code is still 0: the update ended well, but the sign-in with Google is not set up. It names what is missing. If only agents use your server, you can ignore it.

Then run the [functional check](operations.md#check-an-installation).

If you import many memories at once, `context` with `max_tokens` can take a few seconds until PostgreSQL updates its statistics by itself; `docker compose exec memory-postgres psql -U memory -d agent_memory -c "ANALYZE memory.memory_items"` does it sooner.

### What each phase does

| Phase | What it does | Time limit |
|---|---|---|
| `engine` | Checks Docker and the original volumes. It refuses to start an empty database in place of yours | 120 s per command |
| `configuration` | Reads the configuration and the secrets. It never replaces an existing secret | 120 s |
| `build` | Tags the images of the last good version and builds the new ones | 1,800 s |
| `settings` | Checks with the new images that each service accepts your configuration. If one refuses it, it names the variable, never its value | 120 s per service |
| `database` | Starts PostgreSQL with the new image | 120 s |
| `inspect` | Reads the state and the content manifest | `--backup-timeout` (3,600 s) for the manifest |
| `backup` | Makes the copy `/backups/kairos-before-<date>.dump` and checks its hash | `--backup-timeout` |
| `verify_backup` | Only with `--verify-backup`: restores the copy into a temporary PostgreSQL and compares it | `--backup-timeout` |
| `migrate` | Applies the schema in a single transaction, and then a short cleaning | 3,600 s |
| `bootstrap` | Prepares the minimum; it does not repeat the set-up of an existing installation | 120 s |
| `backfill` | Stops `memory-worker` and queues the missing fragments | 1,800 s |
| `start` | Recreates the services and waits until they are healthy | 90 s waiting for health |
| `verify` | Checks health, manifest and, with a key, `/mcp/` | 120 s per command |

A failure stops the phases that follow. The result and the path of the copy (`backup.path`) stay in `.private/deployment-status.json`, which Git ignores.

The script does not import sources and does not change capture policies, models or ports. If the content changes while it compares it, it asks you to reconcile it instead of approving the deployment.

`memory-probe`, `memory-backup` and `memory-alerts` are optional. If they were running, the deployment recreates them with the new image (`probe_recreated`, `backup_recreated`, `alerts_recreated`). If it cannot tell which Compose files created them, it leaves them alone, records it (`probe_recreate_skipped`, `backup_recreate_skipped`, `alerts_recreate_skipped`) and prints the command that you must run.

### Options

| Option | Use |
|---|---|
| `--apply` | Applies the changes. Without it only the plan is printed |
| `--secret-dir <dir>` | Private directory of the secrets, if you do not use `MEMORY_SECRETS_DIR` |
| `--verify-key-file <file>` | Key that can read every project, to check `/mcp/` and the documents |
| `--verify-backup` | Restores the copy into an isolated PostgreSQL before migrating. If it differs, it does not migrate. Off by default in the installation; on in a rehearsal (`--no-verify-backup` turns it off) |
| `--stop-services-before-migrate` | Stops `memory-api` and `memory-worker` before migrating. `start` brings them back |
| `--backup-timeout <s>` | Time limit of the copy, its manifest and its check: from 1 to 86,400 s, 3,600 by default |
| `--rollback` | [Goes back to the previous images](#go-back-to-the-previous-version---rollback) |
| `--break-lock` | Only for a [lock of another machine](#one-deployment-at-a-time) |
| `--fresh`, `--google-email <address>` | Only for a [new installation](server-install.md#advanced-deployment-from-the-repository). Do not use `--fresh` to get around a problem with the volumes |
| `--project-name`, `--api-port`, `--web-port`, `--embed-stub`, `--roundtrip` | Only for an [isolated rehearsal](#rehearse-a-deployment) |

### Exit codes

| Code | Meaning | What to do |
|---|---|---|
| 0 | It ended well | Run the functional check |
| 1 | A phase failed | Read the phase and the message; look at `failed_phase` in the report |
| 3 | `deployment_locked`: another deployment is running | Wait until it ends |
| 4 | `no_previous_images`: there is no version to go back to | Read the reason in the message |
| 5 | `already_at_previous`: you already are at the previous version | Nothing |
| 130, 143, 129 | Interrupted by Ctrl-C, SIGTERM or SIGHUP | See [an interrupted deployment](#an-interrupted-deployment) |

### If you change the Google secret

The deployment creates an empty `google_client_secret` file when it is missing, because Compose needs it to exist. On Linux, when the file has content, the secrets directory must have the permissions `0700`. After you change the value, recreate the API so that it reads it:

```sh
docker compose --profile memory up -d --no-deps --force-recreate memory-api
```

The Google configuration is in [Google setup](configuration.md#google-setup-in-memory-api).

## What each migration blocks

`migrate` runs the whole schema in **a single transaction**. Either all of it is applied or nothing changes. After it, a short cleaning in another transaction deletes the usage counts and the review proposals of the texts that you erased with 0.10.0 or 0.11.0. If only that cleaning fails, the schema is already applied: repeat the same command. Each lock lasts until the end of the whole transaction, and the previous version keeps running during that phase: its requests wait or fail by their own time limits.

See which versions you have applied:

```sh
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT version, applied_at FROM memory.schema_versions ORDER BY version"
```

Only the missing versions affect you:

| Version | What it adds | What waits while it migrates |
|---|---|---|
| 8 | pgvector vectors and their index | Reads and writes of `embeddings`: no semantic search and no embedding jobs |
| 9 | Search in Spanish, English and by trigrams | Reads and writes of `documents` and `memory_items`: almost everything |
| 10 | Fragments of long texts | Writes to `projects`; tenths of a second |
| 11 and 12 | Indexes of the job queue | Writes to `jobs` |
| 13, 14 and 15 | Data of keys, sessions and login attempts | Use of keys, sessions and login attempts; small tables |
| 18 | Index of memories by session | Writes to `memory_items` |
| 19 | Index of the failed jobs that can be retried | Writes to `jobs` |
| 16 | Identities, invitations and four indexes | Writes to `memory_items` and `jobs`; at the end, also `api_keys` and `projects` |
| 17 | Ownership offers of a project | `projects`, for an instant |
| 20 | What the last edit of a team list was made with | Reads and writes of `team_work_lists`, for an instant |
| 21 | Marks of the [erased texts](operations-erase.md) | Reads and writes of `events`, `memory_items` and `documents`. From 0.9.0 or earlier, until version 22 ends building its index |
| 22 | How many times each memory is used, and an index of the validated ones | Writes to `memory_items` while the index is built, and then to `projects`, for an instant |
| 23 | The archive of memories and its review queue | Reads and writes of `memory_items`, and writes to `projects`, for an instant |
| 24 | An index of the trash, and two corrections of old rows that run again in every migration | Writes to `memory_items` while the index is created. From 0.10.0 or 0.11.0 the reads wait too, until the end of the migration, because version 23 already has the table |

The table follows the order in which they are applied: 18 and 19 go before 16, and 20 to 24 go last.

Times measured on an isolated database. Take them as an order of magnitude, because they depend on the disk and the CPU:

- Version 8, 768 dimensions: 54 s with 20,000 vectors and 114 s with 50,000.
- Version 9: 87 s with 20,000 documents and 20,000 notes.
- Version 16: 2 to 14 s per index with 1 to 2 million rows.
- Version 22: 1 to 4 s with 400,000 memories.
- A repeated migration with no pending versions: tenths of a second. With 100,000 memories and 500,000 rows of usage counts, half a second: each time, it looks for counts of erased memories.

An instant is what the change takes, but to begin it waits for the requests in progress, and the new ones wait behind it. If it does not get its turn in 5 seconds, the migration fails and nothing changes.

**To update to this version, always stop the services before migrating, whatever the size of the installation:**

```sh
python scripts/deploy-memory.py --apply --stop-services-before-migrate
```

The portal stays open, but it returns API errors until the `start` phase. **If the deployment stops before `start`, the services stay stopped**: the final message says how to start them.

This option is of the advanced deployment. The quick package stops them in its own steps; in Portainer [you stop them by hand](../packaging/standalone/README.md#update-from-060).

### Titles that an earlier erasure left

An `erase-text --version` of 0.11.0 or earlier did not erase the withdrawal put on top of the version, which may hold the title of the memory. The migration makes the memory count as erased and takes it out of the trash, but **that title is still stored**. This order lists those cases, with the version that was erased:

```sh
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT w.project_id, w.item_id, v.version FROM memory.item_versions v JOIN memory.item_versions w ON w.project_id = v.project_id AND w.item_id = v.item_id AND w.version = v.version + 1 WHERE v.body->'payload' ? 'erased' AND w.body->>'event_type' = 'delete' AND NOT w.body->'payload' ? 'erased'"
```

In the quick package, start it with `docker compose -p kairos -f kairos-compose.yaml exec`. For each row, [erase it again](operations-erase.md#erase-it), first as a rehearsal and then with `--confirm`, `--as` and `--reason`:

- **If you want to keep nothing of that memory**, with `--project <project_id> --memory <item_id>` and **no `--version`**. It is the safe one: an earlier version may have erased only a copy recovered from the trash, and the original text is still in another version.
- **If you want to keep its other versions**, add `--version <version>`, and look at `not_included` in the answer: it names the versions that keep their text.

An empty list does not prove that the text is gone, only that no title of these is left. If you went back to 0.11.0 and erased there with `--version` a memory recovered from the trash, the list does not show it: erase it again with `--memory` and no `--version`. What proves it is the search of step 2 of [Erase it](operations-erase.md#erase-it).

### Space and memory to migrate

- Version 9 leaves `documents` at about 2.5 times its size and `memory_items` at about 3 times. It rewrites `documents`, so it also needs room for a second copy of the table and for the transaction log.
- Each fragment takes about 8.5 KB, with indexes. A text of 20,000 characters gives about 15; one of 200,000, about 150.
- The vector index is built quickly while it fits in `maintenance_work_mem`: 256 MB by default, enough for about 65,000 rows of 768 dimensions (computed). If you have more, raise `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM`, for example to `1GB`. Measured with 100,000 rows: each index took between 7 and 15 minutes with `256MB`, and half of that with `1GB`.
- You do not need to raise `shm_size`: the indexes are built without parallel processes.

If you add a model or a dimension to `MEMORY_VECTOR_INDEXES`, the next migration builds another index and blocks the writes of vectors while it lasts. Searches go on.

### Migration 14: user names in the copy

Version 14 replaces the names stored in `login_attempts` with SHA-256 digests that cannot be reversed. The copy `kairos-before-*.dump` made just before it **keeps the names in the clear**. If you come from a version older than 14:

1. Update without login traffic: `python scripts/deploy-memory.py --apply --verify-backup --stop-services-before-migrate`.
2. Write down the exact file (`backup.path` in the report).
3. While you want to keep it, store that dump and its manifest in an encrypted place with restricted access outside `/backups`, because local retention will delete it as new copies are made.
4. When you no longer need it, delete the dump, its manifest and all their replicas.

### If the migration fails

**The migration waits at most 5 seconds for each lock.** If another session is using a table that it needs, it fails as a whole, changes nothing, and you only have to repeat it. If what fails is the final cleaning, the schema is already applied, and you repeat it just the same. The most common cause is a copy in progress: `pg_dump` keeps its read locks until it ends. A forgotten `psql` session with an open transaction does the same.

1. See what is connected:

   ```sh
   docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT pid, application_name, state, wait_event_type, xact_start, left(query, 80) FROM pg_stat_activity WHERE datname = 'agent_memory' ORDER BY xact_start"
   ```

2. Wait until the copy ends, or close your session.
3. Repeat `python scripts/deploy-memory.py --apply --stop-services-before-migrate`. It makes another copy before migrating.

**If `migrate` uses up its 3,600 s**, the script stops and removes its container, and PostgreSQL undoes the transaction. If Docker does not answer, the report records it in `unreaped_containers`. In that case, before you repeat, check with `docker ps` that the container is gone, and with the query above that no migration is left.

**If it fails to create an extension**, the role of the connection is not allowed to run `CREATE EXTENSION vector`. The role `memory` of the Kairos image is.

## Go back to the previous version (`--rollback`)

```sh
python scripts/deploy-memory.py --apply --rollback --verify-key-file /private-path/read-key
```

It goes through the phases `engine`, `configuration`, `rollback` and `verify`:

1. It reads from the report the images of the last good version (`images.previous`) and checks that Docker still has them.
2. It points the `:latest` tag at them again (`rollback.retagged`).
3. It recreates `memory-api`, `memory-worker`, `memory-mcp` and `memory-web` if they run another image (`rollback.recreated`).
4. It reads the `content-manifest` before and after. Both must be identical.

The rollback is complete when the containers AND `:latest` point to the previous version. If a deployment failed before `start`, the containers did not change: the rollback only corrects `:latest`, so that a later `docker compose up` does not start the failed version.

**The data does not change.** It does not migrate, does not restore, does not stop the database and does not delete volumes. The previous code works on the new schema because migrations only add, and what was written after the update is kept. To take the *data* back to an earlier moment you must [restore a copy](operations-backup.md#restore-from-the-external-copy).

`--rollback` does not accept `--fresh`, `--stop-services-before-migrate` or `--verify-backup`.

| Result | Meaning |
|---|---|
| `rolled_back` in the report | It ended well. The recovered version becomes the last good one |
| `no_previous_images`, exit code **4** | There is no recorded version to go back to, one of the four service images is missing, or a tag is no longer in Docker. Nothing changed. `No release is recorded as good (images.good)` means that no deployment has ended well yet |
| `already_at_previous`, exit code **5** | You already were at the previous version. Nothing changed |

To go forward again, correct the problem and run `--apply`: it will build again.

### Go back to 0.11.0

**The archived memories are seen again.** Version 0.11.0 does not know the archive: they return to the searches, the context, the lists, the map and the counts, and it extracts from them again. Nothing is lost: when you update again they are archived as before, and the review queue goes on where it was. Meanwhile, a program that sends `include_archived` gets a 422, and the routes of the archive a 404.

**The trash is gone, and what was recovered is still seen**: it is a normal version. If you have to erase a text there, [use `--memory`](operations-erase.md#with-an-earlier-version-of-kairos). If you erased there with `--version`, repeat it with `--memory` and no `--version` after you update.

### Go back to 0.10.0

Nothing is lost. The usage counts stay in the database: 0.10.0 neither shows them nor adds to them, and they are used again when you update again. Meanwhile, a program that asks for `context` with `max_tokens` gets [a 422](integration.md#context-with-a-token-budget) from `/v1`, and the whole answer, without the limit, from `/mcp/`. If you are going to erase a text with 0.10.0, see [what happens to its counts](operations-erase.md#with-an-earlier-version-of-kairos).

What [0.11.0](#go-back-to-0110) does with the archived memories and with the trash happens here too.

### Go back to 0.9.0

Version 0.9.0 has no [alerts by webhook](operations-monitoring.md#alerts-by-webhook). If `memory-alerts` was running, `--rollback` stops it, says so and records it in the report (`alerts_stopped`): **nobody is told of a failure** until you update again. The update does not start it; do it yourself:

```sh
docker compose --profile alerts up -d memory-alerts
```

With the private override, add its two `-f`. The copy and the probe of 0.9.0 do not write how they ended, so until the next one ends the portal and the alerts may say that they are late.

**If you erased a text for good**, read before you go back [what an earlier version does with it](operations-erase.md#with-an-earlier-version-of-kairos).

### Go back to 0.7.0

Version 0.7.0 does not know the archived work lists, so it shows them again with the others. Nothing is lost. When you update again, they go back to the archived ones, also those you edited in 0.7.0: look for them in **Trabajo** (Work), with the state **Archivadas** (Archived).

### Go back to 0.6.0

**Revoke the `mpo_` tokens before you go back**, both the ones of the connected applications and the CI tokens. Version 0.6.0 lets them in until they expire, as if they were API keys:

- It does not check that a token was issued for the address of this server.
- It does not have `/oauth/revoke`: an application cannot end its own token.
- It does not hide them in the logs or in the memories it stores.

As the general administrator, revoke them in **Proyecto → Claves** (Project → Keys), with **Ver los de todos los proyectos** (See those of all the projects). In 0.7.0 the page is **Configuración → Tokens y claves** (Settings → Tokens and keys). You can also revoke everything of a person from the console, **including their `mp_` keys**:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin revoke-keys --username lucia@example.com
```

If you have already gone back, do it anyway: 0.6.0 has the same command. Applications cannot connect with OAuth in 0.6.0, so give each agent an API key ([connect with a key](install.md#connect-with-a-key)).

### Go back to a version with passwords

Versions up to 0.5.0 used passwords to log in. If you go back to one of them:

- Each old account logs in with the password it had. The current version neither uses nor changes those hashes.
- Accounts created after the update have no password and cannot log in.
- The old `bootstrap_password` file is only useful for the rollback to check `/mcp/`. With `--verify-key-file` you do not need it.
- The old API again stores the names of the login attempts in the clear.

### Remove `memory-egress` after going back to 0.5.0

Versions up to 0.5.0 do not have the `memory-egress` container, and `--rollback` does not remove it. When the rollback has ended:

1. Go back to the code of that version too. With the Compose file of 0.6.0, any `docker compose up` creates the container again, and it restarts without end with `No module named memory_platform.egress_proxy`. The other services keep working.

   ```sh
   git checkout v0.5.0
   ```

2. Stop and remove the container. Use `docker`, not `docker compose`: the Compose file of 0.5.0 does not know the service and answers `no such service`.

   ```sh
   docker rm --force knowledge-graphs-memory-egress-1
   ```

It keeps no data. When you update again, the deployment creates it.

### Go back to a PostgreSQL image without pgvector

`--rollback` never changes the image of `memory-postgres`, and you hardly ever need to. **The change is not symmetric:** a copy made after migration 8 contains `CREATE EXTENSION vector` and cannot be restored into a PostgreSQL without pgvector (`extension "vector" is not available`).

If the problem is in the PostgreSQL image itself, use the copy made **before** that migration and restore it on a new server with a new volume. **You lose everything written after that copy.** Do not restore it over the volume in use.

## One deployment at a time

`--apply` and `--rollback` take a lock of the project on `deployment.lock`, in the `.private/` directory. If another one is running, the second ends with `deployment_locked` and exit code **3**, without running any phase. The message says which process, host and time hold the lock.

The lock belongs to the operating system (`flock` on Linux and macOS, `msvcrt.locking` on Windows). It is released by itself when the process ends, also after a power cut or a `kill -9`. That is why you **never have to delete the file** on this machine.

| Message | What it means | What to do |
|---|---|---|
| `deployment_locked` | Another deployment is still running, or the file cannot be opened (permissions, or a disk without locks) | Wait, or correct the permission. Do not stop a process that is not yours |
| `did not end` | The previous deployment on this machine died half way. The new one goes on and records it in `previous_run_interrupted` | Check the containers and the migration |
| `may still be running` | Another machine wrote the file. On a shared disk the lock may not reach this one | Make sure on that machine that it has ended |

- **`--break-lock`: only for a lock of another machine.** It only records that you take over a lock that is already free (`lock broken`, and `lock_broken` in the report). It does not remove an active lock and it never deletes or renames a file. If a network disk keeps the lock of a process that no longer exists, release it in the file system.
- The file must be a regular file with a single name. The script opens it without following links (`O_NOFOLLOW`; on Windows, `FILE_FLAG_OPEN_REPARSE_POINT`): if someone replaced it with a link, it ends with `deployment_locked` and does not touch the target.
- The PID, the host and the time in the message are printed with control characters escaped.

### An interrupted deployment

With Ctrl-C the exit code is **130**; with another signal, 128 plus its number. The report ends with `status: interrupted` in any phase except `engine`, which has changed nothing yet: there the previous report stays, unless it had already been saved as `in_progress`. After a `kill -9` or a power cut it stays `in_progress`.

The containers that the script starts are called `kairos-deploy-<command>-<id>`. When it is interrupted, it stops and removes them. If Docker does not answer, their names stay in `unreaped_containers` and they may still be running.

Before you repeat a deployment that was interrupted:

1. Read `status`, `failed_phase` and `unreaped_containers` in `.private/deployment-status.json`.
2. Look at `docker compose ps -a` and `docker ps`. If there is a `kairos-deploy-…` left, wait until it ends or remove it with `docker rm --force <name>`.
3. Repeat `--apply`. The migration is safe to repeat. If you want to go back, use `--rollback`: it only works if there is a recorded good version, and the message tells you.

## If the deployment stops in `start`

`start` waits until every service is healthy. The most common case is `ollama` in `unhealthy`: the proxy does not reach your Ollama server.

1. Look at the state: `docker compose ps` and `docker compose logs --tail 20 ollama`. `Connection refused` confirms that nothing listens at `OLLAMA_UPSTREAM`.
2. Start Ollama and check `http://127.0.0.1:11434/api/version` on its machine. On Linux, also read [connect to Ollama](operations-tuning.md#connect-to-ollama).
3. Check with `ollama list` that the model of `MEMORY_EMBEDDING_MODEL` is there. The one of `MEMORY_LLM_MODEL` is only needed if you turned on extraction or corpus answers.
4. Repeat `python scripts/deploy-memory.py --apply`.

If it is another service, read its logs with `docker compose logs --tail 50 <service>`. `python scripts/diagnose-deployment.py` gathers the state and the last lines of each one without changing anything. **Review its output before you share it.**

The deployment can also find that a network range is not free. The message names the variable `MEMORY_PORTAL_*`: choose another subnet that does not overlap your Docker networks ([network of the portal](server-install.md)).

## Image tags and the good version

Before it builds, `--apply` tags the images of the **last version that ended well** as `kairos-<image>:<version>-<mark>`. It does this for `api`, `worker`, `mcp`, `web` and `operator`; never for `postgres`. The mark is the UTC date and time. `--rollback` uses these images.

- A failed or interrupted deployment is never taken as the good version.
- The **two** most recent marks per image are kept and, always, the target of the rollback. Only the tag of the others is removed.
- A manual tag with another format is not touched.
- In the first deployment with this script, the images in use are recorded at the start, before the `configuration` phase. If the container of a service is missing, nothing is recorded (a warning says so), and `--rollback` will not work until a deployment ends well.
- An identifier in the report that is not exactly `sha256:` and 64 hexadecimal digits is ignored with a warning.

See them with `docker image ls kairos-api`. In the report, `images.good` is the last good version, `images.previous` is the target of the rollback and `images.current` is what was just built. Do not edit that file.

A built image is not necessarily in use. `docker inspect --format '{{.Image}}' <container>` tells you which one is.

## Rehearse a deployment

A rehearsal uses another Compose project, with its own volumes, networks, images, ports and secrets. Use only made-up data. This one goes through the whole chain without your Ollama:

```sh
python scripts/deploy-memory.py --apply --fresh --project-name kairos-rehearsal --api-port 18790 --web-port 15173 --secret-dir /private-path/rehearsal-secrets --embed-stub --roundtrip
```

| Option | What it does |
|---|---|
| `--project-name` | Name of the rehearsal. It cannot contain `knowledge-graphs` |
| `--api-port`, `--web-port` | Ports of the rehearsal. They cannot be 8790 or 5173 |
| `--embed-stub` | Replaces Ollama with a simulator, and fails if anything calls a language model |
| `--roundtrip` | Needs `--embed-stub`. Writes an observation with `remember` through kairos-mcp and finds it with `search` |

`--roundtrip` needs nothing installed: the script talks to kairos-mcp over HTTP. It uses a temporary key, which it never writes to disk, and revokes it at the end, also when it fails.

When it ends well you see `PASS no language model: chat calls 0; …` and `PASS roundtrip: …`.

- The configuration of the rehearsal is in `.private/rehearsal-<project>/`. The script does not read your `.env` and discards the variables `MEMORY_*`, `COMPOSE_*` and `KAIROS*` of your terminal.
- It uses the network `10.245.238.0/28`. If it is taken, put another free `/28` in `MEMORY_REHEARSAL_PORTAL_SUBNET`, inside the `memory-platform.env` of the rehearsal.
- To rehearse an *update*, first deploy the previous version in the same rehearsal project.
- To rehearse the rollback, make two deployments and then `--apply --rollback` with the same `--project-name`.

The script does not delete the rehearsal. To remove it, use **both** Compose files. Without the second one, the command would name networks of your installation:

```sh
docker compose -p kairos-rehearsal --env-file .private/rehearsal-kairos-rehearsal/memory-platform.env -f docker-compose.yml -f .private/rehearsal-kairos-rehearsal/compose.override.yml --profile memory --profile memory-admin config
```

Check in the output that every volume and network name starts with `kairos-rehearsal`. Only then repeat the command with `down -v` in place of `config`. **`down -v` deletes the volumes.** Then delete the images `rehearsal-kairos-rehearsal-*`, the directory `.private/rehearsal-kairos-rehearsal/` and the secrets of the rehearsal.

## PostgreSQL image and pgvector

Kairos builds its image, `kairos-postgres`, on the official PostgreSQL 17 one (Debian bookworm), pinned by its digest, and adds pgvector at a fixed version. A normal deployment reuses your volume without `pg_upgrade`.

If the build fails because the PostgreSQL repository withdrew that version of the package:

1. See the available ones with `apt-cache madison postgresql-17-pgvector` in a container of the base image, after `apt-get update`.
2. Change `PGVECTOR_VERSION` in [`server/memory_platform/Dockerfile`](../server/memory_platform/Dockerfile).
3. Rehearse the deployment before you apply it.

Do not move to another major version of PostgreSQL by changing only the image: the volume would not be compatible.

## Retire the internal MCP

`memory-mcp` (kairos-mcp) serves `/mcp/` at the web entry. The API also keeps an internal MCP at `http://127.0.0.1:8790/mcp/` and at `/memory-api/mcp/` of the web entry. It is deprecated. Version 1.0.0 will remove it. You can turn it off now:

1. Look for clients that still use it: `docker compose logs memory-api`, filtered by `mcp_legacy_used`.
2. Move them to the address of the web entry ([integration](integration.md)).
3. When none appears for a representative time, set `MEMORY_MOUNT_MCP=0` in `.env` and recreate the API with `docker compose --profile memory up -d memory-api`. Those addresses will then answer 404.

To turn it on again, set `MEMORY_MOUNT_MCP=1`. The quick package already has it off.
