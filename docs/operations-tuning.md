**English** · [Español](operations-tuning.es.md)

# Limits, performance and tuning

The default values suit a small installation. Change one only if you have seen a symptom, one at a time, and measure before and after with the same data. Raising time limits or concurrency blindly usually hides the problem. This page is for the advanced deployment.

The full list of variables is in [configuration](configuration.md). The request limits per key are in [keys and access](operations-access.md#request-limits-and-quota).

## How to change a value

1. Set the variable in `.env`. The [table by service](configuration.md#which-variables-reach-the-containers) says who reads it.
2. Recreate the services that read it, which are in [this table](configuration.md#which-variables-reach-the-containers). For example:

   ```sh
   docker compose --profile memory up -d memory-api memory-worker
   ```

3. Check what it receives:

   ```sh
   docker compose exec memory-api env
   ```

A value out of range prevents the start, and the log names the variable. `memory-admin` reads `.env` in each command, so there is nothing to recreate.

### Changes that are not a variable

For another port, network or label you can write a `docker-compose.override.yml`. Compose reads it by itself, but **`deploy-memory.py` never uses it**. It deploys what the repository says, so a forgotten file cannot open a port or change a volume in the middle of an update.

It does not ignore the file in silence. If there is one, it warns in the plan, at the start and at the end, and the report keeps the warning in `warnings`. After each deployment or `--rollback`, apply your file again. Without service names, so that `ollama` is not left out:

```sh
docker compose --profile memory up -d
```

The same goes for `docker-compose.override.yaml`, `compose.override.yml` and `compose.override.yaml`.

## Database connections and time limits

The API and the worker each share their connections in one pool per process. The `memory-admin` commands connect on their own and have no time limit.

| Variable | Default | What it limits |
|---|---|---|
| `MEMORY_POOL_MIN`, `MEMORY_POOL_MAX` | `1`, `10` | Connections per process, up to 100 |
| `MEMORY_POOL_TIMEOUT` | `5` s | Wait for a free connection. When it runs out: 503 `store_busy` |
| `MEMORY_CONNECT_TIMEOUT` | `3` s | Wait to open a connection |
| `MEMORY_STATEMENT_TIMEOUT_MS` | `15000` in the API, `30000` in the worker | Duration of a query. When it runs out: 503 `store_timeout` |
| `MEMORY_TCP_KEEPALIVES_IDLE`, `MEMORY_TCP_KEEPALIVES_INTERVAL`, `MEMORY_TCP_KEEPALIVES_COUNT`, `MEMORY_TCP_USER_TIMEOUT_MS` | `30`, `10`, `3`, `30000` | How long it takes to drop a connection that stopped answering |

- **How many you need.** A full search uses up to three connections at once: ten cover about three searches at the same time. The rest waits.
- **Before you raise `MEMORY_POOL_MAX`**, see whether slow queries are holding connections. PostgreSQL accepts 100 in total: if the sum of the services comes close, raise `max_connections` too and leave room for `memory-admin`.
- **`MEMORY_POOL_TIMEOUT` and `MEMORY_CONNECT_TIMEOUT` must differ by at least 1 s.** Otherwise the process does not start.
- **Keep `MEMORY_STATEMENT_TIMEOUT_MS` below `MEMORY_REQUEST_TIMEOUT`** (30 s). The semantic search has its own time limits.

To see which queries are running:

```sh
docker compose exec memory-postgres psql -U memory -d agent_memory -c "SELECT pid, state, wait_event_type, now() - query_start AS duration, left(query, 80) FROM pg_stat_activity WHERE datname = 'agent_memory' AND state <> 'idle' ORDER BY query_start"
```

After the database has been down, the API and the worker recover by themselves. You do not need to restart them.

## The worker and its retries

| Variable | Default | What it controls |
|---|---|---|
| `MEMORY_MAX_ATTEMPTS` | `3` | Attempts of a job before it is marked as failed |
| `MEMORY_LEASE_SECONDS` | `240` s | Turn of a job. The worker renews it every third |
| `MEMORY_WORKER_WRITE_RETRY_SECONDS` | Same as the turn | How long it insists on storing a result already computed |
| `MEMORY_WORKER_DB_BACKOFF_MAX` | `60` s | Longest wait between attempts while the database is down |
| `MEMORY_WORKER_LANES` | `2` | Jobs at once: [one lane or two](#one-lane-or-two) |
| `MEMORY_EMBED_WORKER_TIMEOUT` | `120` s | Time limit of a text that fits in one fragment |
| `MEMORY_EMBED_BATCH_TIMEOUT` | `60` s | Time limit of each batch of fragments |
| `MEMORY_EMBED_JOB_MAX_TIMEOUT` | `900` s | Cap of all the batches of a job |

- **Database down.** The worker stays alive, waits 1, 2, 4… seconds up to the maximum and logs `store_unavailable`. It keeps in memory the result that it could not store.
- **An outage longer than the turn** can cost an attempt. If you expect long outages, raise `MEMORY_LEASE_SECONDS`.
- **Failure of the provider.** A passing error is retried up to `MEMORY_MAX_ATTEMPTS`; a final one leaves the job failed. The codes are in [failed jobs](operations-troubleshooting.md#failed-jobs).
- **One job at a time in each lane.** What a person or an agent writes goes before the backfill, but it does not interrupt the job in progress.
- **When it stops, with two lanes.** Each lane ends the job in hand if it can within 35 s. If not, it lets it go: the job returns to the queue when its turn ends, and the attempt is spent.
- **If a lane fails with an unexpected error**, the whole worker stops with `worker_lane_failed` and Docker starts it again.

### One lane or two

The worker does two jobs at once: the extractions in one lane, and everything else in the other. A new memory is found by meaning without waiting for the extractions ahead of it.

- **Leave `2`** in the quick package, where the embeddings have a service of their own, and whenever the extraction uses another machine or a cloud service.
- **Set `MEMORY_WORKER_LANES=1`** if the same Ollama or the same graphics card does both things and cannot keep the two models loaded. It would load one and then the other for every job, and each would take longer. An embedding can even use up its attempts and end as failed: [try it again](operations-troubleshooting.md#failed-jobs) after you set `1`. You can tell because `provider_timeout` appears, or because `duration_ms` in `job_completed` goes up in both lanes.

With `1`, the worker does one job at a time, of any kind, as up to 0.12.1. Without extraction, the two values index the same.

### Long documents

A very long document can keep its lane busy for about 1,030 s with the default values. On a machine without a GPU, 200 fragments took between 5 and 7 minutes. If you see `provider_timeout` on long documents, raise `MEMORY_EMBED_BATCH_TIMEOUT` or lower `MEMORY_EMBED_BATCH` before you touch the overall cap.

## Search and fragments

Each search combines word matches and search by meaning.

- **Words:** it ignores accents and knows word forms in Spanish and English. If it finds fewer results than requested, it adds similar titles to tolerate typing errors, after the exact ones and with `lexical_match: "trigram"`.
- **Meaning:** it splits long texts into fragments and compares their vector. `matched_chunk` says which part matched.

| Variable | Default | What it controls |
|---|---|---|
| `MEMORY_CHUNK_CHARS` | `1500` | Size of a fragment, from 200 to 6,000 characters |
| `MEMORY_CHUNK_OVERLAP` | `200` | Overlap. It must be less than half the size |
| `MEMORY_CHUNK_MAX` | `200` | Fragments per text, up to 500. What is left over is not searched by meaning, and the receipt of the job says so with `chunks_truncated` |
| `MEMORY_EMBED_BATCH` | `8` | Fragments per request to Ollama, up to 64 |
| `MEMORY_VECTOR_INDEXES` | `nomic-embed-text:768` | Models and dimensions with an index. A change is applied when you [migrate](operations-upgrade.md#what-each-migration-blocks) |
| `MEMORY_VECTOR_EXACT_FALLBACK_MS` | `1500` ms | Time for the exact search when the index gives few results |

**`partial` in an answer is not a failure.** It means that a layer did not answer in time or that a cap was reached (`candidates_truncated`). If it happens often with rare filters, a higher `MEMORY_VECTOR_EXACT_FALLBACK_MS` gives more results and more wait. Fewer projects, layers or categories help more.

Changing the size of the fragments does not redo the existing ones.

### Several searches at the same time

To search by meaning, each search needs the vector of what was written. Kairos keeps them from getting in each other's way:

- **It does not repeat computations.** For 5 minutes, an equal search of the same person, with the same application, uses the vector it already has, for example with **Ver más** (See more). It keeps only the vector, in memory, and never the text. The permissions and the results are read every time.
- **In the quick package, whoever searches does not wait for the indexing.** Measured with 2 processors and a long document being indexed: the vector of one search went from 2.8 seconds to 0.1, and with eight at once, from 12 to 0.8. A search of more than some 1,500 characters does wait for the batch in hand, so as not to use more memory.
- **In the advanced deployment it depends on Ollama.** `MEMORY_EMBED_QUERY_SLOTS` says how many searches ask it for their vector at a time. Raise it only if Ollama serves several requests, with [`OLLAMA_NUM_PARALLEL`](https://docs.ollama.com/faq), and if `kairos_embedding_wait_seconds` shows waits. It does not exist in the quick package: there it would be of no use.

Behind it there is another cap, which cannot be changed: the database serves two searches by meaning at a time.

### Fill in the missing fragments

The deployment does it by itself in the `backfill` phase. By hand:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin backfill-chunks
```

It queues one job for each current document or note without fragments. It is safe to repeat. `--max-jobs N` does it in portions, `--project ID` limits it and `--retry-failed` includes the ones that failed.

`remaining: 0` means that everything is *queued*; `pending` says how many are still to finish. Search keeps working meanwhile. Expect about 2 s to queue 1,000 resources; Ollama sets the real time.

### No answer when nothing fits

Abstention makes a search say that nothing is relevant, instead of returning the least bad result. It is off (`MEMORY_ABSTAIN_DEFAULT=off`) and needs a threshold per model in `MEMORY_ABSTAIN_THRESHOLDS`. Without a threshold, a request that asks for it is answered normally, with `abstention: "uncalibrated"`. `nomic-embed-text` has no recommended threshold today; see [configuration](configuration.md).

## Delete old data (`prune-tables`)

Some tables only grow. **Kairos prunes only a few things by itself:** the leftovers of the OAuth sign-ins, as new ones arrive; the [vectors that nobody uses any more](#the-vectors-that-nobody-uses-any-more), every day, and the counts of [how much each memory is used](operations-erase.md#what-stays), which it deletes after 400 days, with the receipts of the batches that bring them after 90. This command does not touch the counts. The rest is for you to delete. First see how much it would delete:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin prune-tables --dry-run
```

Then run it without `--dry-run`. **The deletion is final**: make a [copy](operations-backup.md#make-a-copy-now) first.

| Table | What it deletes | Default age | Variable |
|---|---|---|---|
| `login_attempts` | Login attempts | 30 days | `MEMORY_RETENTION_LOGIN_ATTEMPTS_DAYS` |
| `web_sessions` | Expired or revoked sessions; never a live one | 30 days | `MEMORY_RETENTION_WEB_SESSIONS_DAYS` |
| `audit_events` | Audit | 365 days | `MEMORY_RETENTION_AUDIT_EVENTS_DAYS` |
| `oidc_states` | Google logins already used or expired | On every run | — |
| `oauth_clients` | OAuth applications that registered and never got a token. The registrations clean this table too: [limits](configuration.md#oauth-applications) | 30 days, fixed | — |
| `oauth_grants` | Sign-ins of OAuth applications that are over: never finished, or 24 hours after they gave a token. Those of a computer without a browser, 10 minutes later | On every run | — |
| `api_keys` | Only tokens of OAuth applications that expired or were revoked, and that no other key still needs for its daily quota. Never an `mp_` key, a CI token or the key of a service | 90 days, fixed | — |
| `events` | Received captures | **Not deleted** unless you ask | `MEMORY_RETENTION_EVENTS_DAYS` |
| `jobs` | Failed jobs that no client can query any more | 90 days | `MEMORY_RETENTION_JOBS_FAILED_DAYS` |
| `embeddings` | [Vectors that nobody uses any more](#the-vectors-that-nobody-uses-any-more), with their fragments | 7 days since they were computed | `MEMORY_PRUNE_VECTORS_DAYS` |
| `invitations`, `pending_links` | Nothing: **they keep the e-mail** of the person, also once used, revoked or expired | **Never deleted**, not even by this command | — |

Each `MEMORY_RETENTION_*` accepts from 1 to 36500 days; `MEMORY_PRUNE_VECTORS_DAYS` also accepts `0`, which deletes none. Set them in `.env`, or in one command with `-e`. **Up to 0.8.0 the ones in `.env` did nothing. Now they delete**, also when `backup-cycle --prune-tables` runs, so after an update look at `--dry-run` first.

```sh
docker compose --profile memory-admin run --rm --no-deps -e MEMORY_RETENTION_AUDIT_EVENTS_DAYS=730 memory-admin prune-tables
```

- Memories, documents and versions are never touched. Of the vectors, only those that nobody uses any more. To remove a text, use [`erase-text`](operations-erase.md); the identifiers of the events it erased are never pruned.
- **Think before you turn on `MEMORY_RETENTION_EVENTS_DAYS`.** A deleted event no longer appears in the activity, and if a client sends it again it is treated as new. The age must be well above any resend.
- `--table` limits the command to one table and can be repeated. `--batch` changes the rows per transaction: 1,000 by default, up to 5,000.
- If it is interrupted, repeat it: what was deleted stays deleted and there are no half batches. Each run leaves a `retention_prune` row in the audit.
- The database file does not shrink. PostgreSQL reuses the space. After the first large prune, `VACUUM (ANALYZE) memory.<table>` is a good idea. `VACUUM FULL` does shrink it, but it locks the whole table.
- It has not been measured on tables with millions of rows: do it at a quiet time.

To schedule it, use cron or the scheduler of your host. The service `memory-backup` does not prune tables, unless you add `--prune-tables` to its command; it then keeps the daily cap of vectors too.

### The vectors that nobody uses any more

A vector is what lets a text be found by its meaning. When you correct a memory, withdraw it or publish another version of a document, the vector before it is of no use any more. **The worker deletes those vectors once a day**, with their fragments, when they were computed more than 7 days ago. In a test with three versions of each memory, two of every three were not needed, and searching by meaning took 20% less without them.

- **No text is lost.** A vector is computed again from it.
- **What you recover from the trash** is found by its words at once, and by its meaning as soon as the worker indexes it again.
- **What is archived keeps its own**, because it can be searched.
- Each day it deletes 10,000 at most, so that PostgreSQL does not spend hours compacting the index. Measured with 40,000 memories: about 9 minutes for each table, and the searches took the same meanwhile. `prune-tables --table embeddings` deletes them all at once. There each vector counts as one, with all its fragments.
- `MEMORY_PRUNE_VECTORS_DAYS` changes the days, from 0 to 36500. `0` deletes none, neither every day nor with the command.
- Each run leaves a `vectors_prune` row in the audit, with how many it deleted. If it fails, the logs of `memory-worker` have [`vectors_prune_failed`](operations-monitoring.md), and it is tried again the next day.

## Caps on what the portal reads

The portal reads a bounded part of the data. When a cap cuts something, the answer says so:

| Read | At most | How it says it |
|---|---|---|
| Summary (`GET /v1/overview`) | 100 projects. Per project, 500 jobs of each state, 5,000 memories (20,000 in total) and 2,000 events (10,000 in total) | `jobs.capped`, `truncated` and `attention_more` |
| Projects (`GET /v1/projects`) | The first 100 by `id` | `truncated` and `total`, only with `?view=summary` |
| Recent lists | 100 per page | `has_more` and `next_cursor` |
| Lists filtered by validation | 10,000 memories reviewed per page; a page can be empty and still have a next one | `has_more` and `next_cursor` |
| Sessions, jobs, history and activity filtered by text (`q`, only in the API) | 10,000 rows reviewed per page, the same way | `scan_limited`, `has_more` and `next_cursor` |
| Facts searched by text | Those of the 10,000 newest memories, up to 2 million characters: among them, the validated ones first. An older one is left out even if it is validated | `stats.truncated` in the map, `scan_limited` in the search |
| Summary of a session | 2,000 memories read, 50 shown | `truncated` |
| Map | 100 starting nodes, 400 relations and 100 facts | `stats.truncated` |

On a test database with 598,000 memories, the summary of 100 projects took a median of 1.1 s and the recent lists, less than 35 ms. The Map of a project with 400,000 memories takes several seconds. If it is slow, filter by project or category.

## Connect to Ollama

The `ollama` service of the Compose file is **not** Ollama: it is a proxy to your server, the one in `OLLAMA_UPSTREAM` (`host.docker.internal:11434` by default). It only lets `POST /api/embed` and `GET /api/version` through. Everything else, including `/api/pull` and `/api/delete`, gets a 403.

`/api/chat` only goes through with `OLLAMA_ALLOW_CHAT=1`, and it is only needed when extraction or corpus answers are on. After you change it:

```sh
docker compose --profile memory up -d --force-recreate ollama
```

On Windows and macOS, Docker Desktop resolves `host.docker.internal` and there is nothing else to do.

### Ollama on a Linux host

The Compose file adds `extra_hosts: ["host.docker.internal:host-gateway"]`, which points to the gateway of `docker0`, normally `172.17.0.1`. Ollama must listen there, and that is **not safe by itself**: any container can reach an address of the host without going through the proxy, and use `/api/pull` or `/api/delete`. `DOCKER-USER` does not prevent it, because it only filters `FORWARD`; this traffic enters through `INPUT`.

1. **Make Ollama listen only on that gateway**: `OLLAMA_HOST=172.17.0.1:11434`. Check it with `docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'`. Do not listen on every interface: you would also open the port over IPv6, which these rules do not cover. Start Ollama after Docker.
2. **Read the subnet of `egress`**, which the proxy uses to go out. `<project>` is `knowledge-graphs` unless you use another one:

   ```sh
   SUBNET=$(docker network inspect <project>_egress --format '{{(index .IPAM.Config 0).Subnet}}')
   ```

3. **Accept only the host itself and that subnet.** With `iptables`:

   ```sh
   sudo iptables -I INPUT 1 -p tcp --dport 11434 -j DROP
   sudo iptables -I INPUT 1 -p tcp --dport 11434 -s "$SUBNET" -j ACCEPT
   sudo iptables -I INPUT 1 -p tcp --dport 11434 -i lo -j ACCEPT
   sudo netfilter-persistent save
   ```

   Or with `ufw`, in this order:

   ```sh
   sudo ufw allow from "$SUBNET" to any port 11434 proto tcp
   sudo ufw deny 11434/tcp
   ```

4. **Check both things.** This must time out:

   ```sh
   docker run --rm --network knowledge-graphs_webui alpine wget -qO- -T 3 http://172.17.0.1:11434/api/version
   ```

   And `ollama` must stay `healthy` in `docker compose ps`.

- **The rules depend on the subnet.** If `docker compose down` deletes the network and it comes back with another subnet, remove the old rule and add the new one. Otherwise the proxy gets a `502` and the old subnet stays accepted.
- The rule admits **every** container of `egress`. With `docker-compose.backup-rclone.yml`, `memory-backup` is there too. If you do not accept that, use a `dir:` destination.
- Nobody else will reach that Ollama. If another machine must use it, add its address before the drop.

## Server without a language model

Kairos does not need a language model: only the embeddings one. Extraction (`MEMORY_EXTRACT_ENABLED`) and corpus answers (`MEMORY_CORPUS_ANSWER`) are off by default. If you turn them on, choose `MEMORY_LLM_MODEL` and set `OLLAMA_ALLOW_CHAT=1`.

When you turn extraction off, the `extract` jobs in the queue end as failed with `extraction_disabled`. If you turn it on again, an administrator of the project recovers them with `POST /v1/projects/{id}/extraction/reprocess`.

## Measure retrieval quality (`retrieval-eval`)

This section is for those who change the search code, the fragments or the embeddings model. The gate measures whether 72 made-up questions find their document, in a temporary database:

```sh
docker build --target test -f server/memory_platform/Dockerfile -t kairos-test:local .
docker run --rm --network none -e MEMORY_RETRIEVAL_EVAL=1 kairos-test:local python -m memory_platform.tests.run_postgres
```

It exits with 1 if it does not reach the thresholds of [`thresholds.json`](../server/memory_platform/tests/retrieval_eval/thresholds.json): recall@5 of 0.80 and MRR of 0.60, among others. It uses simulated embeddings: it checks the code, not the quality of a model.

**With a real model**, use a disposable Ollama, never the one of your installation: a container of its own on a network of its own, with the model already downloaded. Add `-e MEMORY_RETRIEVAL_EVAL_PROVIDER=ollama -e MEMORY_RETRIEVAL_EVAL_OLLAMA_URL=http://<container>:11434` and the network. Without a GPU it takes tens of minutes. With `nomic-embed-text` the measured values were recall@5 1.00 and MRR 0.99. The gate does not pass because of one check: on long texts, the combined search ranks a little worse than the semantic one alone. This is a known debt.

**Abstention** is measured at the same time: the **correct abstention** is the part of 24 questions without an answer in which it abstains, and the **false** one, the part of the 72 with an answer in which it also does. Too many false ones make the gate fail with `abstention_false`. To look for the threshold of a real model, from `server/`:

```sh
python -m memory_platform.tests.retrieval_eval.measure_abstention --ollama-container kairos-calib-ollama --port 21434 --eval-image kairos-test:local
```

It creates its own temporary Ollama, never the one of the host, and deletes it at the end. It takes about 45 minutes on a CPU. The result is a threshold, or `uncalibrated` with the reason.

The other tests and the continuous integration are in the [README](../README.md).
