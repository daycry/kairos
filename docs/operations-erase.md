**English** · [Español](operations-erase.es.md)

# Erase a text for good

**Withdraw** hides a memory, but its text stays in the database, with no time limit: whoever reads the project sees its versions in the history, and whoever writes in it can [recover it from the trash](integration.md#trash-see-and-recover-what-was-withdrawn). `erase-text` removes the text and everything Kairos made from it. Use it when a secret or somebody's personal data was stored by mistake.

**If it was a secret, change it now, before anything else.** Erasing it here does not take it back from whoever has already seen it.

`erase-text` is a console command: there is no button in the portal, no HTTP route and no MCP tool. In the advanced deployment:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text <options>
```

In the quick package (with the ZIP, leave out `-f kairos-compose.yaml`):

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin erase-text <options>
```

If your project is not called `kairos`, as after a [restore](operations-backup.md#restore-the-quick-package), write its name after `-p` (`docker compose ls` shows it). With another name you would erase in another installation.

## Choose what to erase

| Options | What it erases |
|---|---|
| `--project P --memory ID` | Every version of a memory |
| `--project P --memory ID --version N` | That version and its copies: the ones recovered from the trash out of it (or the ones it was recovered from), the withdrawal put on top of any of them, which may hold the title, and, if Kairos extracted it, those with the same text. If it reaches the current one, the memory is also withdrawn and leaves the trash |
| `--event ID` | The version of the memory that this event wrote, with its copies recovered from the trash and the withdrawals on top of them |
| `--project P --document ID` | Every version of a document |
| `--project P --whole-project` | Every text of the project, its lists of work and its knowledge collections. The project and its members stay |

The identifier of a memory is the third part of the `ref` that `search` returns: `episodic:<project>:<identifier>:<version>`. That of a document is in the same place of `documental:…`.

What was extracted from a memory goes with it. With `--version N`, so does what was extracted from an **earlier** version: that extraction may have read a later one, and Kairos cannot tell.

**What a person wrote is only erased if you name it.** If somebody edited an extracted memory, their version keeps its text and the answer names it in `not_included`. If they only validated it, without changing the text, it is not theirs: it goes too. `--whole-project` does erase everything.

**The version that somebody edited is withdrawn with its source and cannot be recovered with the same identifier.** If you want to keep it, save it as a new memory before you confirm.

**To erase something in the trash, use `--memory` without `--version`.** The `version` that the trash gives is the one of the withdrawal, which is only the notice: erasing it leaves the text in the version before, in sight in the history. The rehearsal and the result then say so with `warning`, and `text_left` gives the version that keeps the text.

## Erase it

1. **Stop it from coming back.** If automatic capture sent it, correct its source or set the capture of the project to `off`. Check that the API and the worker run this version: [one from before 0.10.0](#with-an-earlier-version-of-kairos) can bring it back.
2. **Look for every copy.** The command does not look for the text in other memories. This order gives every memory and document that has it, with their old, withdrawn and replaced versions, which `search` does not show. Write only a piece of the text, because the order stays in the history of your console. **The piece must have only letters and numbers**: with quotes, line breaks, `\` or `$` the order can give no rows although the text is there, and then no rows proves nothing.

   ```sh
   docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT 'memory' AS kind, item_id AS id, version FROM memory.item_versions WHERE project_id = 'my-project' AND body::text ILIKE '%piece%' UNION ALL SELECT 'document', document_id, version FROM memory.document_versions WHERE project_id = 'my-project' AND body::text ILIKE '%piece%'"
   ```

   In the quick package, start it with `docker compose -p kairos -f kairos-compose.yaml exec`. Without access to the database, `GET /v1/history?project_id=my-project&q=…` also sees those versions, but it only looks in the **titles** of the memories.
3. **Rehearse.** Without `--confirm` it changes nothing:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text --project my-project --memory 6f1d0c52-0000-4000-8000-000000000001
   ```

4. **Read the answer.** It holds counts and identifiers, never the text:

   | Field | Meaning |
   |---|---|
   | `status` | `dry_run`, `erased` or `nothing_to_erase` |
   | `rows` | Rows of each table that will change |
   | `memories` | Versions that will be erased. `withdrawn`: the memory will no longer be available. `extracted`: Kairos made it from the text you are erasing |
   | `events`, `documents` | Their identifiers. Each list shows at most 200; `rows` always has the whole count |
   | `erased_whole` | Answers and queries of knowledge collections that mix several memories. The erased part cannot be taken out of them, so they go whole |
   | `not_included` | What stays and may hold the same text, of every memory in `memories`: `versions` (`extracted: false`: a person wrote it), memories that they replaced (`replaced`) or that replaced them (`replaced_by`), and the memory it was extracted from |
   | `statistics` | Only when erasing. `refreshed`, or `failed` if PostgreSQL may still keep [samples of the text](#what-postgresql-still-keeps) |
   | `vacuum` | The order of [the last step](#what-postgresql-still-keeps) |

5. **Look at `not_included`.** Rehearse and erase one by one the ones that hold the text.
6. **Confirm.** Say who you are and why. `--as` is the name of an active general administrator:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text --project my-project --memory 6f1d0c52-0000-4000-8000-000000000001 --confirm --as ana --reason "Personal data stored by mistake"
   ```

   **It cannot be undone.** It does everything or nothing. Do not write in `--reason` what you are erasing: the audit keeps it.
7. **Repeat the search of step 2**, which must give no rows, and do [the last step](#what-postgresql-still-keeps).

If it fails, it prints `erase_text_failed: <code>` and nothing has been erased:

| Code | What to do |
|---|---|
| `not_found` | Check the project, the identifier and the version |
| `operator_unknown` | `--as` must be an active general administrator |
| `invalid_reason` | Write from 3 to 300 characters, without anything that looks like a secret. If it repeats an uncommon word of the text, say it in another way |
| `erase_busy` | Something is writing in the project. Repeat it in a while |
| `erase_incomplete` | A table still had the text, so everything was undone. Stop the API and the worker and repeat it |

While it works, the writes of that project wait up to 2 seconds. After that they get a 503 `store_timeout`, which the client has to repeat, so that the other projects go on. `prune-tables` or another erasure can be cancelled in the same way: repeat it. Do not start an update or a `VACUUM FULL` meanwhile: they wait for the erasure to end, and what comes after waits for them. **For `--whole-project`, stop `memory-api` and `memory-worker` first**: in a large project it can take minutes. If `memory-alerts` runs, stop it too, or it will report a failure. In the quick package, with the API stopped, write `run --rm --no-deps --entrypoint python memory-api` in place of `exec memory-api python`.

### With an earlier version of Kairos

A worker or an API from before 0.10.0 does not know that a text was erased, and can store it again. Do not erase while one is running, for example in the middle of an update. If you go back to 0.9.0 after erasing, do not send again the events of what you erased nor extract again its sources, and repeat the search of step 2 when you return.

Version 0.10.0 erases the text, but it does not know the [usage counts](#what-stays), and neither 0.10.0 nor 0.11.0 know the review queue. They go when you update again.

Version 0.11.0 and earlier do not know the trash. If you go back to one of them, **erase with `--memory`**: their `--version` and `--event` follow neither the recovered copies nor the withdrawal, although they name them in `not_included`. If you already erased there with `--version`, repeat the erasure with `--memory` and no `--version` after you update.

## What stays

- **The identifiers**: of the project, the memory, its versions, the event, the session and the agent, with their dates. In place of the text there is a notice: «Texto borrado / Text erased».
- **The identifier of the event**, so that a program that sends it again does not store it again. It gets a normal receipt with `erased: true`. `prune-tables` never deletes these events.
- **An erased memory or document is closed**: it accepts no new versions. To write about the same thing, create another one.
- **The audit**: a row `text.erased` with who, when, which identifiers, how many rows and the reason. It keeps neither the text nor a hash of it. [`prune-tables`](operations-tuning.md#delete-old-data-prune-tables) deletes it after 365 days.
- **Not the usage counts**: how many times each memory was injected, cited and opened is deleted with it, and what arrives later is not counted. They stay if you erase only an old version of a memory that goes on. `--whole-project` also deletes the receipts of the batches; one that arrives later holds only an identifier and a date, and goes after 90 days.
- **Not its entry in the [review queue](integration.md#archive-what-nobody-uses)**: it goes with the memory.
- **Names that somebody chose**: those of sessions, agents and requests. With `--whole-project`, also the settings of the project.
- **The name, description and filters of a knowledge collection, and the lists of work**, unless you erase the whole project.

## Where the text still is

Kairos cannot erase these places. Check them one by one:

- **Earlier backups**, including `kairos-before-*`, the external copies and the copies of volumes. Delete them, or let them expire. A copy that was being made during the erasure also has it. **If you restore one by hand, or one of the quick package, the text comes back**: repeat the erasure. The [restore with one order](operations-backup.md#restore-and-put-into-service-with-one-order) repeats by itself the ones that the database in use knows. Keep the answer of the command outside Kairos, because the restored audit will not have it.
- **What a restore left behind**: the volumes of the earlier project of the quick package, and in the advanced deployment the databases `agent_memory_before`, `agent_memory_before_*`, `agent_memory_undone_*` and `memory_restore_*`. Discard them when you no longer need them: [those of the package](operations-backup.md#discard-a-restore), and [those of the advanced deployment](operations-backup.md#restore-and-put-into-service-with-one-order), with the order that the restore shows at the end.
- **The machines with `kairos-mem`.** It keeps its own copy and its queue of pending sends. Erase it there as well. From `kairos-mem` 1.11.0, the machines of the other people in the project may also keep a short copy of what the team validated. Each machine replaces that copy the next time it syncs the project completely. A machine that never syncs again keeps it until that person signs out of `kairos-mem`.
- **What an agent already read**: its conversation, its files and the logs of its provider.
- **Files made from Kairos**, such as the result of `content-manifest` or what somebody copied.
- **The log of PostgreSQL**, if a write failed and the error quoted the row.

## What PostgreSQL still keeps

After the command, no table holds the text. PostgreSQL also keeps samples of the columns to plan its queries (`pg_stats`): the command refreshes them when it ends, and `statistics` says whether it could. If it is `failed`, the text is erased from the tables but may still be in those samples:

- Repeat the same command. It is enough if the table was busy.
- If it fails again, the user of the database is not a superuser and a table was left empty: PostgreSQL only refreshes the samples of tables with rows. The user of the Docker packages is a superuser. With another one, ask whoever manages PostgreSQL to delete the rows of that table in `pg_statistic`.

But PostgreSQL does not clean the disk at once: the old rows stay in the files of the tables until a `VACUUM`, and the changes stay in its log (WAL) until it reuses those files. Somebody with access to the disk could read them. Kairos does not start this cleaning by itself, because it blocks.

The field `vacuum` of the answer has the exact order. `VACUUM (FULL, ANALYZE)` rewrites the tables and their indexes: **it blocks each table while it works** and needs free space for a copy of it. Stop the services first:

```sh
docker compose --profile memory --profile backup --profile probe --profile alerts stop memory-web memory-mcp memory-api memory-worker memory-backup memory-probe memory-alerts
docker compose exec memory-postgres psql -U memory -d agent_memory -c "VACUUM (FULL, ANALYZE) memory.events, memory.item_versions, memory.memory_items, pg_catalog.pg_statistic"
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT pg_switch_wal()" -c "CHECKPOINT"
```

Then start again the services that were running. In the quick package, stop only `memory-web`, `memory-mcp`, `memory-api` and `memory-worker`, and add `-p kairos -f kairos-compose.yaml` to each order.

If you cannot stop the service, use `VACUUM (ANALYZE)` with the same tables. It does not block, and it lets PostgreSQL write over the old rows, but it does not guarantee that they disappear.

Neither of the two cleans the free space of the disk, its snapshots or the WAL files that PostgreSQL has not reused yet. If that matters in your case, encrypt the disk or move the database to a new volume.
