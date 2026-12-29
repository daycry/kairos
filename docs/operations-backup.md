**English** · [Español](operations-backup.es.md)

# Backups and restore

| I want… | Section |
|---|---|
| A copy right now | [Manual copy](#make-a-copy-now) |
| Daily encrypted copies outside the server | [Scheduled external copy](#scheduled-external-copy) |
| To recover a copy | [Restore from the external copy](#restore-from-the-external-copy) |
| To know what a backup error means | [Error codes](#error-codes) |
| To copy or restore the quick package, with one command | [Copy the quick package](#copy-the-quick-package) |

Except for that last section, everything here is for the advanced deployment.

## What you must keep

| What | Where it is | Included in the database copy |
|---|---|---|
| Memories, documents, users, keys (only their hashes), policies and audit | Volume `knowledge-graphs_memory-postgres-data` | Yes |
| `.env` and the files of `MEMORY_SECRETS_DIR` | Your host | **No**: keep them apart, protected |
| The `age` private key | Outside the server | **No**: keep two copies in different places |
| `backup-config/` (public keys and `rclone.conf`) | Your host | **No** |

An unencrypted copy holds all the data. Treat it like the database itself. And a volume on the same server is not a backup: if you lose the server, you lose both.

## Make a copy now

Every deployment already makes a copy before it migrates. To make another one, choose a new name with the pattern `kairos-<kind>-<UTC date>.dump`:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin backup --output /backups/kairos-manual-20270115T090000Z.dump
docker compose --profile memory-admin run --rm --no-deps memory-admin verify-backup --backup /backups/kairos-manual-20270115T090000Z.dump
```

The first command ends with `"status": "backed_up"` and writes two files in the volume `memory-backups`: the copy and its manifest, `<copy>.json`. The second one checks the hash again. The command never overwrites a copy. Retention only deletes names with that pattern.

The database can keep receiving writes: the copy and the manifest come from the same snapshot.

To take the copy out of the volume into a folder of yours:

```sh
docker run --rm -v knowledge-graphs_memory-backups:/backups:ro -v "$PWD/copies:/out" --user 0 --entrypoint sh kairos-operator:latest -c 'cp /backups/kairos-manual-20270115T090000Z.dump* /out/'
```

### What the manifest checks

The manifest holds the SHA-256 and the size of the file, those of the unencrypted dump, the schema version, the time and a fingerprint per table. A copy without a manifest is incomplete.

> The manifest detects corruption, not tampering. Someone who can write in the directory can change the copy and its manifest together. Protect the directory, and keep the hashes somewhere else if this worries you.

### Encrypt a manual copy

`memory-admin` does not see the folder `backup-config/`. Mount the public keys in the command and say where they are:

```sh
docker compose --profile memory-admin run --rm --no-deps -e MEMORY_BACKUP_RECIPIENTS_FILE=/run/keys/recipients.txt -v "$PWD/backup-config/recipients.txt:/run/keys/recipients.txt:ro" memory-admin backup --output /backups/kairos-manual-20270115T100000Z.dump
```

The copy is called `<name>.dump.age`. The clear dump is never written to disk. With `-e MEMORY_BACKUP_REQUIRE_ENCRYPTION=1` the copy fails when there are no public keys, instead of being stored in the clear.

### Delete old copies

Add `--prune` to a new copy. It keeps the 7 most recent ones, or as many as you say with `--keep N`:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin backup --output /backups/kairos-manual-20270116T090000Z.dump --prune --keep 14
```

It only deletes complete copies with the Kairos name, and it always leaves at least `N` verified ones. It does not touch other files, links, copies without a manifest or copies dated in the future: it lists them in `skipped`. It is not an audit of the old copies, which are deleted without reading them again.

### How long it takes

Besides the dump, Kairos reads every row to compute its fingerprint. On a development machine this took about 2 ms per 768-dimension vector: 30,000 rows, one minute. The deployment gives 3,600 s to each backup command. With a database of several GB, measure first and raise `--backup-timeout`.

## Scheduled external copy

The optional service `memory-backup` runs one cycle every 24 hours: encrypted copy, check, upload to the destination, read-back of the hash and retention in both places.

### Set it up

1. **Create the keys outside the server.** On another machine with `age` installed:

   ```sh
   age-keygen -o identity.txt
   ```

   `identity.txt` is the **private** key. Copy only the public line (`age1…`) to the server.

   > **If you lose the private key, you lose the copies.** There is no way to recover them. Keep it outside the server, with a second copy in another place. Never mount it in a container of the services.

2. **Put the public key** in `backup-config/recipients.txt`, one per line. `#` starts a comment.
3. **Choose the destination** in `.env`:

   | Destination | Value | Preparation |
   |---|---|---|
   | A mounted folder | `MEMORY_BACKUP_DESTINATION=dir:/offsite/kairos` | `MEMORY_BACKUP_OFFSITE_DIR` is the folder of the host mounted at `/offsite`. Create the directory `kairos` in it before you start |
   | An rclone remote | `MEMORY_BACKUP_DESTINATION=rclone:<remote>:<path>` | Put your `rclone.conf` in `backup-config/`. Never commit it |

   On Linux the container uses the user 10001: it must be able to write in the destination folder and to read `backup-config/`.

4. **Start the service.** For a folder:

   ```sh
   docker compose --profile backup up -d memory-backup
   ```

   For rclone, add the file that gives it a way out to the Internet:

   ```sh
   docker compose -f docker-compose.yml -f docker-compose.backup-rclone.yml --profile backup up -d memory-backup
   ```

5. **Check the first cycle** with `docker compose logs memory-backup`, and that the copy and its `.json` are in the destination.
6. **Rehearse the restore** with that copy. Until then you do not know whether it is any good.

Give each installation its own destination. Remote retention deletes according to the manifests it finds, so two installations in the same place would delete copies.

### Settings

| Variable | Default | Use |
|---|---|---|
| `MEMORY_BACKUP_DESTINATION` | empty | Destination. Without a value the service does not start |
| `MEMORY_BACKUP_INTERVAL` | `24h` | Time between cycles (`s`, `m`, `h`, `d`), from 1 second to 30 days |
| `MEMORY_BACKUP_KEEP` | `7` | Copies in the local volume |
| `MEMORY_BACKUP_REMOTE_KEEP` | `30` | Copies in the destination |
| `MEMORY_BACKUP_CONFIG_DIR` | `./backup-config` | Folder with `recipients.txt` and `rclone.conf` |
| `MEMORY_BACKUP_OFFSITE_DIR` | `./offsite` | Folder of the host for a `dir:` destination |

After you change a value, repeat the `up` command of step 4.

### What happens when it fails

- No local copy is deleted. The next cycle sends again the recent copies that the destination does not have.
- An unencrypted copy never leaves the server. The ones each deployment leaves (`kairos-before-*`) appear in `offsite.skipped_plain` and as the warning `backup_offsite_plain_skipped`. This is not a failure.
- `kairos_backup_offsite_success` becomes 0 in the file `kairos-offsite.prom` of the backup volume. Also alert when `kairos_backup_offsite_last_run_timestamp_seconds` stops moving ([monitoring](operations-monitoring.md#what-to-watch)).
- The logs show `backup_offsite_failed` (a problem with the destination) or `backup_cycle_failed` (any other stage), with a code and without paths or credentials.

Remote retention checks the copy it has just sent, not the old ones. Verify an old one from time to time.

### Change the key

Add the new public line to `recipients.txt` and recreate the service. Keep the previous private key while there is any copy made only with it.

## Restore from the external copy

This procedure restores a copy into a new PostgreSQL and checks that the content is identical to the original. To practise it with synthetic data use [`scripts/rehearse-restore.py`](../scripts/rehearse-restore.py). **It does not touch the database in use.** Do it on another machine with Docker, because it needs the `age` private key and leaves the data in the clear while you work.

You need the images `kairos-operator:latest` and `kairos-postgres:latest`. Build them from the repository, at the version that made the copy: `docker compose --profile memory --profile memory-admin build memory-postgres memory-admin`.

In the commands, replace `<copy>` with the real name, for example `kairos-cycle-20270115T030000000000Z.dump.age`, and `<mark>` with lower-case letters and digits. They are for a Linux or macOS terminal; on Windows use WSL.

1. **Prepare a private folder.** The containers use the user 10001, so the subfolders must be readable and writable by it; the folder that holds them, only by you:

   ```sh
   mkdir -m 700 kairos-restore && cd kairos-restore
   mkdir -m 777 restore keys
   ```

2. **Download the copy and its manifest** into `restore/`:

   ```sh
   cp /mnt/offsite/kairos/<copy> /mnt/offsite/kairos/<copy>.json restore/
   # or, with rclone:
   rclone copyto <remote>:<path>/<copy> restore/<copy>
   rclone copyto <remote>:<path>/<copy>.json restore/<copy>.json
   chmod 644 restore/*
   ```

3. **Check the download.** It does not need the key. It must say `"status": "verified"` and `"encrypted": true`:

   ```sh
   docker run --rm --network none -v "$PWD/restore:/work:ro" --entrypoint python kairos-operator:latest -m memory_platform.admin verify-backup --backup /work/<copy>
   ```

4. **Decrypt with the private key.** Copy `identity.txt` into `keys/` and make it readable with `chmod 644 keys/identity.txt`:

   ```sh
   docker run --rm --network none -v "$PWD/keys:/keys:ro" -v "$PWD/restore:/restore" --entrypoint age kairos-operator:latest --decrypt -i /keys/identity.txt -o /restore/plain.dump /restore/<copy>
   ```

5. **Check the decrypted content.** It must say `"verified": "content"`:

   ```sh
   docker run --rm --network none -v "$PWD/restore:/restore:ro" --entrypoint python kairos-operator:latest -m memory_platform.admin verify-backup --backup /restore/plain.dump --manifest /restore/<copy>.json
   ```

6. **Start a new PostgreSQL**, without ports and on a network with no way out. It has no password because nobody else is on that network:

   ```sh
   docker network create --internal kairos-restore-net
   docker run -d --name kairos-restore-pg --network kairos-restore-net -e POSTGRES_DB=agent_memory -e POSTGRES_USER=memory -e POSTGRES_HOST_AUTH_METHOD=trust kairos-postgres:latest
   docker exec kairos-restore-pg pg_isready -h 127.0.0.1 -U memory -d agent_memory
   ```

   Repeat the last command until it says `accepting connections`. Then create the empty database. Its name must start with `memory_restore_`:

   ```sh
   docker exec kairos-restore-pg psql -U memory -d agent_memory -v ON_ERROR_STOP=1 -c "CREATE DATABASE memory_restore_<mark>"
   echo "postgresql://memory@kairos-restore-pg:5432/memory_restore_<mark>" > restore/target.dsn
   chmod 644 restore/target.dsn
   ```

7. **Restore and compare.** `MEMORY_DSN` is required, but `--from-manifest` does not use it: that is why it points to a name that does not exist:

   ```sh
   docker run --rm --network kairos-restore-net -e MEMORY_DSN=postgresql://memory@source.invalid:5432/agent_memory -v "$PWD/restore:/restore:ro" --entrypoint python kairos-operator:latest -m memory_platform.admin restore-check --backup /restore/plain.dump --target-dsn-file /restore/target.dsn --from-manifest /restore/<copy>.json
   ```

   The right result is `"status": "restored_and_content_verified"`: every table matches the manifest. Otherwise `backup_restore_mismatch` names the ones that differ.

8. **Delete what is in the clear** when you finish: `restore/plain.dump`, the working copy of the key and the temporary server.

   ```sh
   docker rm --force --volumes kairos-restore-pg
   docker network rm kairos-restore-net
   rm -f restore/plain.dump keys/identity.txt
   ```

If you have `age` installed, step 4 also works without a container: `age --decrypt -i keys/identity.txt -o restore/plain.dump restore/<copy>`.

With an **unencrypted** copy, skip step 4 and use the `.dump` file directly: in step 7, `--from-manifest` without a value reads `<copy>.json`.

### Restore and put into service with one order

This is the way back when the data in use is damaged or the server is lost. It is for the advanced deployment, from 0.14.0 on; the quick package has [its own](#restore-the-quick-package). Run it on the server, from the root of the repository, at the version that made the copy or a later one:

```sh
python scripts/restore-memory.py --copy /private-path/<copy>.dump.age --identity /private-path/identity.txt
```

This only says what it would do. Add `--apply` to do it. It needs the file of the copy and its manifest, `<copy>.json`, in the same folder. A copy that is not encrypted needs no `--identity`. One that is still in the volume `memory-backups`, such as the `kairos-before-*` of each deployment, is given like this: `--copy volume:<copy>.dump`.

**What it does.** With Kairos running, it builds the images, restores the copy into a new database and compares it with its manifest, table by table. If anything fails up to there, nothing has changed. Then it stops the services, withdraws again what was withdrawn after the copy, exchanges the two databases and starts. **The previous database is never deleted.**

**What does not come back with the copy.** The order looks at it in the database in use:

- The texts that you erased with [`erase-text`](operations-erase.md) are erased again.
- Revoked keys, disabled users, removed permissions, used invitations and unlinked Google accounts stay closed. Every portal session is closed.
- The users created after the copy will not be there: it tells you how many they are, so that you invite them again. The capture of each project and the limits of each key go back to those of the copy.

Everything written after the copy is no longer seen. It stays in the previous database, and the order shows you how to go back to it:

```sh
python scripts/restore-memory.py --undo --apply
```

`--undo` puts the previous database into service, repeats in it only what was erased or closed since the restore, and keeps the restored one. If the previous one has users, keys or permissions that are not in the one you use, it tells you how many they are: look at them when it ends.

**The private key** is read in a container without a network. The order does not copy it or change its permissions, and does not need it once it ends: take it away from the server. If you do not want to bring it there, decrypt the copy on another machine with the steps above, and give the decrypted file with the manifest of the copy: `--copy plain.dump --manifest <copy>.json`. While it works, the copy is in the clear in `restore-<project>/work`, inside the directory of your secrets; it deletes it when it ends, also if it fails.

| If it says | What to do |
|---|---|
| `The database in use cannot be read or is empty`, `another one was in use when this copy was made` or `could not be compared with the copy` | Nobody can know all that was withdrawn. With `--accept-unknown` it goes on: it closes the sessions, **revokes every key** (`--keep-keys` leaves them as in the copy) and withdraws what the database in use does know. Then look at the users, their permissions and their Google accounts, and repeat every `erase-text` that you have noted down |
| `Nobody can tell whether these projects were erased whole after the copy` | The copy is older than the audit, or the project had already been erased before the copy and was used after that. If you erased the whole project, add `--project-erased <id>`; if it was only some memories or documents, `--project-kept <id>` |
| `This copy is older than your last restore` | What was erased or closed after that copy is only in the database that your last restore put aside. Go back to it with `--undo --apply`, and restore the copy then |
| `nobody can tell whether the same number is the same text` | Only with `--undo` and a [retention of the events](operations-tuning.md) set. You erased those versions after the restore, and it can no longer be known whether they are the same text in the previous database. Go on with `--accept-unknown`, look at them, and erase with `erase-text` the ones that should go |
| `The copy is of a later version of Kairos` | Update the repository to the version that made the copy, or to a later one |
| `restore_no_admin` | No administrator that can sign in would be left. Go on with `--accept-no-admin` and, when it ends, give one a Google account with [`link-identity`](identity.md) |
| `Command unavailable or timed out` while it restores or compares | A large database needs more than the hour that each command has. Nothing has changed: repeat the order with `--backup-timeout 14400`, which are four hours |
| `There may be no room` | Make room: it takes as much as another database. It is a cautious estimate |
| `the databases ARE exchanged and the start did not end` | Repeat the same order, which goes on where it stopped, or use `--undo` |

**How long it takes.** In the rehearsal, with a very small database and a very loaded computer, the whole order took between 6 and 7 minutes, and Kairos was stopped for about three of them. With more data, restoring and comparing take longer, but Kairos keeps running meanwhile. Measured with 2 processors, also on a very loaded computer:

| Memories | Restore and compare | With `MEMORY_MIGRATION_MAINTENANCE_WORK_MEM=1GB` in your `.env` |
|---|---|---|
| 40,000 | 12 minutes | It is not needed |
| 100,000 | 43 minutes | 31 minutes |

The order gives those two steps one hour. With a larger database, add `--backup-timeout 14400`, which are four hours. What you erased for good after the copy is repeated with Kairos stopped: with 40,000 memories, less than 2 seconds for each erasure.

**If it is cut** because the machine goes off or you close the terminal, repeat the same order. If the databases had not been exchanged, it starts again what there was, cleans the attempt and begins anew. If they had, it ends.

**On a new server** add `--fresh --accept-unknown`. You need the repository, the copy and three things that **are not in it**: your `.env`, the directory of `MEMORY_SECRETS_DIR` and the private key. Keep them apart from today on. At the end, [set up the scheduled copy](#set-it-up) and [the probe](operations-monitoring.md#start-it) again.

> **A later `erase-text` does not reach the databases that are kept**, `agent_memory_before_*` and `agent_memory_undone_*`: they hold their texts. When you are sure, delete them with the order that is shown at the end, and with them the file `open-….json` that it names, which holds the identifiers of the Google accounts. It cannot be undone.

### Put the restored database into service

This is the way back when the server or its data volume is lost, or when the data in use is damaged. It is the manual procedure, in case [the order](#restore-and-put-into-service-with-one-order) does not suit you: the copy goes into a second database next to the active one, it is compared with its manifest, and only then the two swap names. The previous database is kept until you delete it.

If only the new version fails and the data is fine, do not restore: use [`--rollback`](operations-upgrade.md#go-back-to-the-previous-version---rollback).

**A text that you erased after this copy comes back with it**, and the restored audit does not say that it was erased. Repeat [`erase-text`](operations-erase.md) before anybody uses the restored database. **The access that you withdrew comes back too**: revoked keys, disabled users and permissions. By hand you have to close it yourself; the order above does it.

You need:

- The decrypted copy `plain.dump` and its manifest `<copy>.json`, checked with steps 1 to 5 above, in a private folder of the server. **If the copy is unencrypted and still in the volume `memory-backups`**, such as the ones each deployment leaves (`kairos-before-*`), you do not need to take it out: step 4 says how.
- Your `.env` and the directory of `MEMORY_SECRETS_DIR` with `dsn`, `postgres_password` and `google_client_secret`. They are not in the copy.
- The repository at the version that made the copy, or a later one.

Everything written after the copy is lost. Run the commands from the root of the repository, in the same terminal. To rehearse them first with an [isolated project](operations-upgrade.md#rehearse-a-deployment), give **every** `docker compose` the `-p`, the `--env-file` and the two `-f` of that section, and every `deploy-memory.py` its options: without them, the commands act on your real installation.

1. **Only on a new server, or if the data volume no longer exists,** create an empty installation with your `.env` and your secrets. It never replaces a secret that exists:

   ```sh
   python scripts/deploy-memory.py --apply --fresh
   ```

   Ignore the warning about the account without a Google identity: the accounts come in the copy. If the server still has its database, skip this step.
2. **Stop everything that uses the database.** PostgreSQL keeps running:

   ```sh
   docker compose --profile memory --profile backup --profile probe --profile alerts stop memory-web memory-mcp memory-api memory-worker memory-backup memory-probe memory-alerts
   ```

3. **Create the second database** and the file with its address. The first two lines are your folders; `<mark>` is lower-case letters and digits. The third line makes the folder if you skipped steps 1 to 5 of the external copy:

   ```sh
   RESTORE=/private-path/kairos-restore/restore
   SECRETS=/private-path/kairos-secrets
   [ -d "$RESTORE" ] || (umask 077 && mkdir -p "$RESTORE" && chmod 755 "$RESTORE")
   docker compose --profile memory exec -T memory-postgres psql -U memory -v ON_ERROR_STOP=1 -d agent_memory -c "CREATE DATABASE memory_restore_<mark>"
   sed 's#/agent_memory#/memory_restore_<mark>#' "$SECRETS/dsn" > "$RESTORE/target.dsn"
   chmod 644 "$RESTORE"/*
   ```

4. **Restore and compare.** It must say `"status": "restored_and_content_verified"`. With anything else, stop here: the active database has not changed.

   ```sh
   docker compose --profile memory --profile memory-admin run --rm --no-deps -v "$RESTORE:/restore:ro" memory-admin restore-check --backup /restore/plain.dump --target-dsn-file /restore/target.dsn --from-manifest /restore/<copy>.json
   ```

   With an unencrypted copy that is in the volume `memory-backups`, use `--backup /backups/<copy>` and `--from-manifest` without a value. This lists the copies, the most recent last:

   ```sh
   docker compose --profile memory-admin run --rm --no-deps --entrypoint ls memory-admin -1tr /backups
   ```

   To try another copy, repeat steps 3 and 4 with another `<mark>`.
5. **Swap the names:**

   ```sh
   docker compose --profile memory exec -T memory-postgres psql -U memory -v ON_ERROR_STOP=1 -d postgres -c "ALTER DATABASE agent_memory RENAME TO agent_memory_before"
   docker compose --profile memory exec -T memory-postgres psql -U memory -v ON_ERROR_STOP=1 -d postgres -c "ALTER DATABASE memory_restore_<mark> RENAME TO agent_memory"
   ```

   If it answers `is being accessed by other users`, a service is still running: go back to step 2. To undo the swap, rename them the other way round.
6. **Deploy as usual.** It makes its own copy, migrates the schema if the version is later, and starts the services:

   ```sh
   python scripts/deploy-memory.py --apply
   ```

   **It does not start the scheduled copy, the probe or the alerts**, because step 2 stopped them. If you use them, start them again, the copy with the same command as in [Set it up](#set-it-up):

   ```sh
   docker compose --profile backup up -d memory-backup
   docker compose --profile probe up -d memory-probe
   docker compose --profile alerts up -d memory-alerts
   ```

   On a new server, put `backup-config/` back first, and [prepare the probe](operations-monitoring.md#start-it) again: its key was in the lost volume.
7. **Check it.** An agent works with the key it had, and you enter with **Entrar con Google** (Sign in with Google). Open sessions of the portal come back as they were in the copy: close the ones you do not recognise in **Mi cuenta** (My account).
8. **Clean up** when you are sure. The first line deletes the data in the clear; the second one, the previous database, for ever:

   ```sh
   rm -f "$RESTORE/plain.dump" "$RESTORE/target.dsn"
   docker compose --profile memory exec -T memory-postgres psql -U memory -v ON_ERROR_STOP=1 -d postgres -c "DROP DATABASE agent_memory_before"
   ```

   If you tried other copies, delete their databases in the same way: `memory_restore_<mark>`.

## Check copies without restoring by hand

**During a deployment**, `--verify-backup` restores the copy into a temporary PostgreSQL with no way out, and compares it before migrating. If it differs, the deployment stops without migrating. If the copy is encrypted, it only checks its hash (`integrity_only`), because the private key is not on the server.

**Full automatic rehearsal**, with made-up data, a temporary key and an isolated project that is deleted at the end:

```sh
python scripts/rehearse-restore.py --project-name kairos-ops-rehearsal --embed-stub
```

The name must start with `kairos-ops-`. It restores an encrypted copy, puts it into service with [the order](#restore-and-put-into-service-with-one-order), goes back, and restores it on an empty server. With `--cuts` it also cuts the order in each step; it takes much longer. It ends with `restored_and_content_verified`, or with `incomplete: …` if it could not delete something. It does not use your Ollama or your installation, so it does not prove that *your* copies can be restored either: for that, follow the procedure above, at least each time you change the destination or the key.

## Error codes

| Code | What it means | What to do |
|---|---|---|
| `backup_not_found` | The file does not exist, or is not a regular file | Check the path *inside the container* |
| `backup_manifest_missing` | `<copy>.json` is missing: an interrupted copy or a partial download | Download both files or use another copy |
| `backup_manifest_invalid` | The manifest is damaged or belongs to another copy | Use another copy |
| `backup_manifest_format_unsupported` | A manifest in an old format | Make a new copy |
| `backup_checksum_mismatch` | The file is not the one that was stored | Do not use it. Download it again or use another copy |
| `backup_encryption_required` | Encryption is required and there are no public keys | Check `recipients.txt` |
| `backup_recipients_invalid` | `recipients.txt` is empty, cannot be read or contains a private key | Leave only public keys `age1…` |
| `backup_recipients_mismatch` | The copy is encrypted for other keys | Use the key that belongs to it |
| `backup_encryption_unavailable`, `backup_encryption_failed` | `age` is missing or failed | Check that the image is `kairos-operator`, and the free space |
| `backup_dump_unavailable` | `pg_dump` could not be run | Check that the image is `kairos-operator` |
| `backup_destination_invalid` | The destination is missing, is not `dir:` or `rclone:`, or is the local directory itself | Correct `MEMORY_BACKUP_DESTINATION` |
| `backup_offsite_failed` | The destination does not answer, cannot be written or is full | Check permissions, credentials, space and, with rclone, the second Compose file |
| `backup_keep_invalid`, `backup_config_invalid` | A configuration value is not valid | The message names the variable |
| `backup_prune_failed` | The copy is good, but an old one could not be deleted | Check the permissions of the directory |
| `backup_created_in_the_future` | It appears in `skipped`: the manifest date is more than one day in the future | Correct the clock of the host |
| `backup_encrypted` | You are trying to restore without decrypting | Decrypt it first |
| `backup_restore_mismatch` | A restored table differs | Do not use that copy. Try another one |

## Copy the quick package

The quick package has neither `memory-admin` nor the scheduled copy. It is copied while it is stopped, with its six volumes **always together**: the password in one opens the data in another. The script `kairos-backup` does it with one command, and restores with another. It needs only Docker, and works with installations of 0.6.0 or later.

**Where it is.** The ZIP has it next to `compose.yaml`, from 0.10.0. If you installed with `kairos-compose.yaml`, download it into the same folder: [kairos-backup.ps1](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.ps1) for Windows, or [kairos-backup.sh](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.sh) for Linux and macOS. To check it, download also [kairos-backup.sha256](https://github.com/daycry/kairos/releases/latest/download/kairos-backup.sha256), which has the hashes of both. On Windows this must answer `True`:

```powershell
Select-String -Quiet (Get-FileHash kairos-backup.ps1).Hash kairos-backup.sha256
```

On Linux it must answer `OK`. On macOS, write `shasum -a 256 -c` in place of `sha256sum -c`:

```sh
grep 'kairos-backup.sh$' kairos-backup.sha256 | sha256sum -c
```

On Windows, in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 copy C:\kairos-copies\2027-01-15
```

On Linux or macOS:

```sh
sh kairos-backup.sh copy ~/kairos-copy-2027-01-15
```

The folder must be new: the command never writes over a copy. The folder that holds it must exist on Linux and macOS. Without a folder, it makes `kairos-copy-<date>` where you are. If your project is not called `kairos`, add `-Project name` on Windows or `--project name` on Linux and macOS. `docker compose ls` shows its name: after a restore it is usually `kairos2`. Without a name, the command refuses to copy a stopped `kairos` while another Kairos runs, because its data would be old.

**What it does:**

1. It checks that the six volumes exist, that no other container uses them, that Docker can write in the folder, that there is space, and that the Compose file is the one of the installed version. If something is wrong, it ends without stopping anything.
2. It stops Kairos. Agents and the portal do not work until it ends.
3. It copies each volume into a `.tar` file, and compares the SHA-256 of the file with the one of the volume, read again. It also keeps the Compose file, your `.env`, the version and the list of hashes, `SHA256SUMS`.
4. It starts again what was running, also if something fails or you press Ctrl+C. What was already stopped stays stopped.

The copy is good if you see `The copy is valid` and the folder does not hold `INVALID.txt`, even if the code is not 0. Otherwise, delete it and repeat. With a good copy, a code other than 0 says that Kairos did not start again: keep the copy, and start Kairos with `docker compose -p kairos start`. Do the same if you close the window or the machine turns off halfway: that copy is not good.

> The copy holds passwords, provider keys and the secret of the Google client. The script leaves the folder open only to your user, but does not encrypt it. If the disk has no permissions, as many USB drives, it says so with `WARNING`. Store it encrypted and on another machine, and do not make it in a folder that syncs with the cloud, such as OneDrive or Dropbox.

**Before you update Kairos**, stop it first with `docker compose -p kairos stop`, or the name of your project: the copy leaves it stopped, and nothing is written between the copy and the update. If you have already put the new `kairos-compose.yaml` in place of the earlier one, give the earlier one with `-Compose` or `--compose`, for example `--compose kairos-compose-previous.yaml`.

**With Portainer**, run the command in a terminal of the host, because Portainer cannot stop a stack and copy its volumes in one step. Put in one folder the Compose file that you uploaded and a `.env` with the variables that you changed in the stack. Then give the name of the stack and that file:

```sh
sh kairos-backup.sh copy --project kairos --compose kairos-compose.yaml
```

### Restore the quick package

> **Restore only copies that you made and that nobody else could change.** `SHA256SUMS` finds damage, not tampering: whoever changes a copy can also change its hashes. The Compose file of a copy decides what runs on your machine.

Everything written after the copy is lost, and **a text that you erased after it comes back**: repeat [`erase-text`](operations-erase.md) when the restored one is running. The command restores **next to** what you have, with another project name, and starts nothing:

```powershell
powershell -ExecutionPolicy Bypass -File kairos-backup.ps1 restore C:\kairos-copies\2027-01-15
```

```sh
sh kairos-backup.sh restore ~/kairos-copy-2027-01-15
```

It checks the copy with its `SHA256SUMS`, creates the six volumes of `kairos2`, fills them and compares them with the copy. It never writes in a volume that exists. In the folder where you are, it makes `kairos2` with the Compose file and the `.env` of the copy. To use another name, add `-Project name` or `--project name`. On a new machine it can be `kairos`, the same as before.

If it says that the copy `was not checked`, the copy can be good: Docker could not download the image, start it, or read the files. Do not delete it. Solve that and repeat.

At the end it shows the commands that are left, with your paths:

1. **Remove the containers of the Kairos that runs**, if there is one on this machine, whatever its name: two cannot use the same port or network. Without `-v`, its volumes stay. Never use `down -v`: it deletes all of them.
2. **Start the restored one.** Compose warns that the volumes were not created by Docker Compose. It is expected: change nothing.
3. **To go back** to the one that was running, remove the containers of the restored one and start the other. It shows the way back also for one that was already stopped, and says so, because its data can be older. Keep these commands: when you remove the containers, Docker forgets where its files were.

From then on the project is called `kairos2`: write that name in place of `kairos` in **every** command of the guides that has `-p kairos`, and give it to the script with `--project` or `-Project`. With the earlier name, the commands act on the earlier installation, with old data.

- **With the ZIP**, load the images of the version that made the copy first: `docker image load -i images.tar`, in its folder. With `kairos-compose.yaml`, Docker downloads them.
- **With Portainer**, run the command in a terminal of the host. Then stop the earlier stack, and create one called `kairos2` with the `compose.yaml` and the variables of the new folder, in place of the command that starts it. Do not delete the volumes of the earlier stack.

**Check it:** an agent works with the key it had, and you enter with **Entrar con Google** (Sign in with Google). If the address that opens Kairos has changed, [change it](../packaging/standalone/README.md#change-the-client-the-e-mail-or-the-address) first. Practise this once before you need it, with `--project kairos-test`, and [discard it](#discard-a-restore) afterwards.

### Discard a restore

For a restore that was a test, or that did not end. **It cannot be undone:** the data of the six volumes that you delete are lost for ever. Before you start, have a [good copy](#copy-the-quick-package) of the Kairos that you use, on another disk. If the restored one is now the Kairos that you use, do not follow this section.

Docker refuses to delete the volumes of an installation that has containers, and that protects yours. So it goes first, and you never remove its containers here. The example deletes `kairos-test`, restored with `--project kairos-test`. If you gave another name, write it in place of `kairos-test`.

1. **Go back to the Kairos that you use**, with the commands that `restore` showed under `To go back`: they remove the containers of the test and start yours. If you never started the test, yours is still running: go on.
2. **Look at what is running:**

   ```sh
   docker compose ls
   ```

   The Kairos that you use must be in the list, and the one that you are going to delete must not. If yours is missing, or the other one appears, **stop here**: you are about to delete the wrong one, or step 1 is not finished.
3. **Delete the six volumes** of the test, by their full names and without `-f`:

   ```sh
   docker volume rm kairos-test_memory-postgres-data kairos-test_db-password kairos-test_api-dsn kairos-test_settings kairos-test_provider kairos-test_identity
   ```

   If Docker answers `volume is in use`, it has not deleted that volume: the name is the one of an installation with containers. Do not remove them to insist: go back to step 2. If the restore did not end, it can answer `no such volume` for some.
4. **Delete the folder** `kairos-test`, which holds passwords in its `.env`.

Never use `docker volume prune` or `down -v`: they do not ask which volumes.

### By hand, without the script

For an installation of 0.5.0, which has only five volumes (remove `identity` from the lists), or a machine that does not let you run scripts. First look at the name of your project with `docker compose ls`. If it is not `kairos`, change it in `-p kairos` and in `kairos_${v}`: with the wrong name you copy old data, or empty volumes. To copy, on Linux or macOS:

```sh
docker compose -p kairos stop
mkdir -m 700 kairos-copy &&
for v in memory-postgres-data db-password api-dsn settings provider identity; do
  docker run --rm -e V="$v" -v "kairos_${v}:/source:ro" -v "$PWD/kairos-copy:/copy" alpine sh -c 'tar -C /source -cpf /copy/$V.tar . && tar -C /source -cpf - . | cmp - /copy/$V.tar' || { echo "NOT COPIED: kairos_${v}"; break; }
done
docker compose -p kairos start
```

On Windows, in PowerShell:

```powershell
docker compose -p kairos stop
if (New-Item -ItemType Directory kairos-copy) {
  foreach ($v in 'memory-postgres-data', 'db-password', 'api-dsn', 'settings', 'provider', 'identity') {
    docker run --rm -e "V=$v" -v "kairos_${v}:/source:ro" -v "${PWD}/kairos-copy:/copy" alpine sh -c 'tar -C /source -cpf /copy/$V.tar . && tar -C /source -cpf - . | cmp - /copy/$V.tar'
    if ($LASTEXITCODE) { Write-Host "NOT COPIED: kairos_${v}"; break }
  }
}
docker compose -p kairos start
```

If `kairos-copy` already exists, nothing is copied, so that an earlier copy is not lost: change the name in both places. If you see `NOT COPIED`, that copy is no good. Keep `kairos-compose.yaml` and your `.env` with the copy. If you copy to update, leave out the last line.

To restore, remove the containers of the Kairos that runs, without `-v`. Write the name that `docker compose ls` shows in place of `NAME`:

```sh
docker compose -p NAME down
```

Then fill new volumes, with the prefix `kairos2_`. If your Kairos is already called `kairos2`, use another name here and in the last command. On Linux or macOS:

```sh
for v in memory-postgres-data db-password api-dsn settings provider identity; do
  docker run --rm -e V="$v" -v "kairos2_${v}:/target" -v "$PWD/kairos-copy:/copy:ro" alpine sh -c 'test $(ls -A /target | wc -l) = 0 && tar -C /target -xpf /copy/$V.tar' || { echo "NOT RESTORED: kairos2_${v}"; break; }
done
```

On Windows, in PowerShell:

```powershell
foreach ($v in 'memory-postgres-data', 'db-password', 'api-dsn', 'settings', 'provider', 'identity') {
  docker run --rm -e "V=$v" -v "kairos2_${v}:/target" -v "${PWD}/kairos-copy:/copy:ro" alpine sh -c 'test $(ls -A /target | wc -l) = 0 && tar -C /target -xpf /copy/$V.tar'
  if ($LASTEXITCODE) { Write-Host "NOT RESTORED: kairos2_${v}"; break }
}
```

If you see `NOT RESTORED`, go no further: that volume was not empty, or its `.tar` is missing or damaged. Otherwise start it with `docker compose -p kairos2 -f kairos-compose.yaml up -d`, with the Compose file of the version that made the copy.

These commands use the public image `alpine`. **Without a connection**, use the one of the API that came in the ZIP: write `--user 0 --entrypoint sh kairos-local/api:<version> -c` in place of `alpine sh -c`.
