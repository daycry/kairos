**English** · [Español](operations-erase.es.md)

# Erase a text for good

**Withdraw** hides a memory, but its text stays in the database. `erase-text` removes the text and everything Kairos made from it. Use it when a secret or somebody's personal data was stored by mistake.

**If it was a secret, change it now, before anything else.** Erasing it here does not take it back from whoever has already seen it.

`erase-text` is a console command: there is no button in the portal, no HTTP route and no MCP tool. In the advanced deployment:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text <options>
```

In the quick package (with the ZIP, leave out `-f kairos-compose.yaml`):

```sh
docker compose -p kairos -f kairos-compose.yaml exec memory-api python -m memory_platform.admin erase-text <options>
```

## Choose what to erase

| Options | What it erases |
|---|---|
| `--project P --memory ID` | Every version of a memory |
| `--project P --memory ID --version N` | Only that version. If it is the current one, the memory is also withdrawn |
| `--event ID` | The version of the memory that this event wrote |
| `--project P --document ID` | Every version of a document |
| `--project P --whole-project` | Every text of the project, its lists of work and its knowledge collections. The project and its members stay |

The identifier of a memory is the third part of the `ref` that `search` returns: `episodic:<project>:<identifier>:<version>`. That of a document is in the same place of `documental:…`.

The command does not look for the text in other memories. Search for it first, and erase each one that has it.

## Erase it

1. **Stop it from coming back.** If automatic capture sent it, correct its source or set the capture of the project to `off`.
2. **Rehearse.** Without `--confirm` it changes nothing:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text --project my-project --memory 6f1d0c52-0000-4000-8000-000000000001
   ```

3. **Read the answer.** It holds counts and identifiers, never the text:

   | Field | Meaning |
   |---|---|
   | `status` | `dry_run`, `erased` or `nothing_to_erase` |
   | `rows` | Rows of each table that will change |
   | `memories` | Versions that will be erased. `withdrawn`: the memory will no longer be available. `extracted`: Kairos made it from the text you are erasing |
   | `events`, `documents` | Their identifiers. Each list shows at most 200; `rows` always has the whole count |
   | `erased_whole` | Answers and queries of knowledge collections that mix several memories. The erased part cannot be taken out of them, so they go whole |
   | `not_included` | What stays and may hold the same text: other versions, memories that this one replaced or that replaced it, and the memory it was extracted from |
   | `vacuum` | The order of [the last step](#what-postgresql-still-keeps) |

4. **Confirm.** Say who you are and why. `--as` is the name of an active general administrator:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps memory-admin erase-text --project my-project --memory 6f1d0c52-0000-4000-8000-000000000001 --confirm --as ana --reason "Personal data stored by mistake"
   ```

   **It cannot be undone.** It does everything or nothing. Do not write in `--reason` what you are erasing: the audit keeps it.
5. **Search for the text again**, and do [the last step](#what-postgresql-still-keeps).

If it fails, it prints `erase_text_failed: <code>` and nothing has been erased:

| Code | What to do |
|---|---|
| `not_found` | Check the project, the identifier and the version |
| `operator_unknown` | `--as` must be an active general administrator |
| `invalid_reason` | Write from 3 to 300 characters, without anything that looks like a secret |
| `erase_busy` | Something is writing in the project. Repeat it in a while |

While it works, the writes of that project wait. In a large project, do it at a quiet time.

## What stays

- **The identifiers**: of the project, the memory, its versions, the event, the session and the agent, with their dates. In place of the text there is a notice: «Texto borrado / Text erased».
- **The identifier of the event**, so that a program that sends it again does not store it again. It gets a normal receipt with `erased: true`. `prune-tables` never deletes these events.
- **An erased memory or document is closed**: it accepts no new versions. To write about the same thing, create another one.
- **The audit**: a row `text.erased` with who, when, which identifiers, how many rows and the reason. It keeps neither the text nor a hash of it. [`prune-tables`](operations-tuning.md#delete-old-data-prune-tables) deletes it after 365 days.
- **Names that somebody chose**: those of sessions, agents and requests. With `--whole-project`, also the settings of the project.
- **The name, description and filters of a knowledge collection, and the lists of work**, unless you erase the whole project.

## Where the text still is

Kairos cannot erase these places. Check them one by one:

- **Earlier backups**, including `kairos-before-*`, the external copies and the copies of volumes. Delete them, or let them expire. **If you restore one, the text comes back**: repeat the erasure. Keep the answer of the command outside Kairos, because the restored audit will not have it.
- **The machines with `kairos-mem`.** It keeps its own copy and its queue of pending sends. Erase it there as well.
- **What an agent already read**: its conversation, its files and the logs of its provider.
- **Files made from Kairos**, such as the result of `content-manifest` or what somebody copied.
- **The log of PostgreSQL**, if a write failed and the error quoted the row.

## What PostgreSQL still keeps

After the command, no query returns the text. But PostgreSQL does not clean the disk at once: the old rows stay in the files of the tables until a `VACUUM`, and the changes stay in its log (WAL) until it reuses those files. Somebody with access to the disk could read them. Kairos does not start this cleaning by itself, because it blocks.

The field `vacuum` of the answer has the exact order. `VACUUM (FULL, ANALYZE)` rewrites the tables and their indexes: **it blocks each table while it works** and needs free space for a copy of it. Stop the services first:

```sh
docker compose --profile memory --profile backup --profile probe stop memory-web memory-mcp memory-api memory-worker memory-backup memory-probe
docker compose exec memory-postgres psql -U memory -d agent_memory -c "VACUUM (FULL, ANALYZE) memory.events, memory.item_versions, memory.memory_items"
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT pg_switch_wal()" -c "CHECKPOINT"
```

Then start again the services that were running. In the quick package, stop only `memory-web`, `memory-mcp`, `memory-api` and `memory-worker`, and add `-p kairos -f kairos-compose.yaml` to each order.

If you cannot stop the service, use `VACUUM (ANALYZE)` with the same tables. It does not block, and it lets PostgreSQL write over the old rows, but it does not guarantee that they disappear.

Neither of the two cleans the free space of the disk, its snapshots or the WAL files that PostgreSQL has not reused yet. If that matters in your case, encrypt the disk or move the database to a new volume.
