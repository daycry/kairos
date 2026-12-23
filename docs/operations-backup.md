**English** · [Español](operations-backup.es.md)

# Backups and restore

| I want… | Section |
|---|---|
| A copy right now | [Manual copy](#make-a-copy-now) |
| Daily encrypted copies outside the server | [Scheduled external copy](#scheduled-external-copy) |
| To recover a copy | [Restore from the external copy](#restore-from-the-external-copy) |
| To know what a backup error means | [Error codes](#error-codes) |
| To copy the quick package | [Copy the quick package](#copy-the-quick-package) |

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

The `memory-admin` container does not receive the `MEMORY_BACKUP_*` variables of `.env`. Pass them in the command:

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

### Put the restored database into service

Kairos has **no** command that replaces the active database, and this procedure is not automated. Before you try it:

- Always restore on a **new** server or volume. Do not delete the old volume until you have checked the new one.
- Everything written after the copy is lost. Clients will be missing again what they had already sent.
- The Kairos version must be the one that made the copy or a later one, which migrates the schema when it is deployed.
- You also need the `.env` and the secrets: `restore-check` only recovers the database.
- Rehearse it first with an [isolated project](operations-upgrade.md#rehearse-a-deployment).

If only the new version fails and the data is fine, do not restore: use [`--rollback`](operations-upgrade.md#go-back-to-the-previous-version---rollback).

## Check copies without restoring by hand

**During a deployment**, `--verify-backup` restores the copy into a temporary PostgreSQL with no way out, and compares it before migrating. If it differs, the deployment stops without migrating. If the copy is encrypted, it only checks its hash (`integrity_only`), because the private key is not on the server.

**Full automatic rehearsal**, with made-up data, a temporary key and an isolated project that is deleted at the end:

```sh
python scripts/rehearse-restore.py --project-name kairos-ops-rehearsal --embed-stub
```

The name must start with `kairos-ops-`. It ends with `restored_and_content_verified`, or with `incomplete: …` if it could not delete something. It does not use your Ollama or your installation, so it does not prove that *your* copies can be restored either: for that, follow the procedure above, at least each time you change the destination or the key.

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

The quick package has neither `memory-admin` nor the scheduled copy. Copy it while it is stopped, with its six volumes **always together**: the password in one opens the data in another. Release 0.5.0 has only five: remove `identity` from the list below.

```sh
docker compose -p kairos stop
mkdir -p kairos-copy
for v in memory-postgres-data db-password api-dsn settings provider identity; do
  docker run --rm -v "kairos_$v:/source:ro" -v "$PWD/kairos-copy:/copy" alpine tar -C /source -cpf "/copy/$v.tar" .
done
docker compose -p kairos start
```

Check that there is one `.tar` file per volume. They hold passwords, provider keys and the secret of the Google client: store them encrypted. If you used another project name, change the prefix `kairos_`.

To recover them, create the same number of new, empty volumes with the same names on a machine without that package, extract each `.tar` into its own (`tar -C /target -xpf`) and start **the same version** of the package. Never extract over volumes that hold data, and never use `down -v` to "start again": it deletes them all. There is no automatic rehearsal of this recovery, so test it before you need it.
