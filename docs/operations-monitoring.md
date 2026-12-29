**English** · [Español](operations-monitoring.es.md)

# Monitoring and alerts

Kairos publishes state, logs and metrics. By default it **sends no alert to anybody**: turn on the [alerts by webhook](#alerts-by-webhook), or connect those signals to your own system. This page is for the advanced deployment; the quick package only has the Docker healthchecks and logs.

## What to watch

| Signal | When to alert | What usually happens |
|---|---|---|
| State of the services (`docker compose ps`) | Any of them `unhealthy` | See the [healthchecks](#healthchecks-of-the-services) |
| `kairos_probe_success` | 0 for 10 minutes | The path write, index, search and retire fails |
| `kairos_probe_last_run_timestamp_seconds` | It does not move in three intervals | `memory-probe` is stopped |
| `kairos_jobs_oldest_pending_seconds` | More than 900 s | `memory-worker` is stopped, or does not reach the database or the embeddings |
| `kairos_jobs_failed` | It grows | Look up its `code` label in [troubleshooting](operations-troubleshooting.md#failed-jobs) |
| `kairos_http_requests_total{status="5xx"}` | It grows for several minutes. A client that hangs up counts in `aborted`, not here | The API or its database fail; see [503](operations-troubleshooting.md#503-answers) |
| `kairos_http_request_seconds` | Its 95th percentile goes above what is usual for you | Slow API: see [connections](operations-tuning.md#database-connections-and-time-limits) |
| `kairos_jobs_queue_scrape_success` | 0 for 10 minutes | `/metrics` cannot read the database |
| `kairos_backup_offsite_success` | 0 | The [external copy](operations-backup.md#what-happens-when-it-fails) failed |
| `kairos_backup_offsite_last_run_timestamp_seconds` | It does not move in two backup intervals | `memory-backup` is stopped |
| `kairos_login_user_failures_total` | It rises suddenly | Many refused logins; see [access](operations-access.md#login-limits-and-the-client-address) |
| Free disk space | According to your margin | The database, the copies and the migrations need it |

An answer from `/health/ready` does not prove that Kairos remembers: a stopped worker does not change it. That is what the [probe](#round-trip-probe-and-queue) is for.

## Healthchecks of the services

`docker compose ps` shows the state of each service:

| Service | What it checks | `interval` | `timeout` | `retries` | `unhealthy` after |
|---|---|---|---|---|---|
| `ollama` | `GET /api/version` of the target Ollama, through the proxy | 10 s | 6 s | 12 | 120 s |
| `memory-postgres` | `pg_isready` | 5 s | 3 s | 12 | 60 s |
| `memory-api` | `GET /health/ready` (database included) | 15 s | 5 s | 6 | 90 s |
| `memory-mcp` | `GET /health/live` | 15 s | 5 s | 6 | 90 s |
| `memory-web` | `GET /health/live` of nginx itself; it does not call the API | 15 s | 5 s | 6 | 90 s |
| `memory-probe` | The heartbeat of the loop is recent; start margin of 120 s | 60 s | 5 s | 3 | 180 s |
| `memory-alerts` | Its loop looked less than 240 s ago; start margin of 60 s | 60 s | 5 s | 3 | 180 s |
| `memory-worker` | The deadline written in `/tmp/kairos-worker-heartbeat` has not passed; start margin of 60 s | 30 s | 5 s | 3 | 90 s after the deadline of the last heartbeat |

"`unhealthy` after" is `interval × retries`, plus the time each check takes. **Docker does not restart an `unhealthy` container**: it is a signal for you.

To see why one fails:

```sh
docker inspect --format '{{json .State.Health.Log}}' <container>
```

- **`memory-worker`** writes the deadline of its next heartbeat only if it has reached the database in the last 120 s. With the default values, a stopped loop or an unreachable database shows in about 210 s. During a long job it renews the heartbeat, so a slow job does not trigger it. With two lanes, one that stops is enough. The lines of the jobs say theirs in `lane`: `extract` or `index`.
- **`memory-api`** stays healthy when all its connections are busy: it logs `readiness_pool_saturated`. If the database does not answer, it returns 503 `not_ready`. All requests share the result for 1 s.
- **`memory-web`** in `unhealthy`, with `memory-api` and `memory-mcp` healthy, points to nginx itself.

The rehearsal `python scripts/rehearse-reliable-operations.py --project-name kairos-ops-health --embed-stub --stage rollback` stops the loop of the worker in an isolated project, checks that it becomes `unhealthy` in time and gives the durations (`failed_probe_seconds`).

## Logs

Read those of a service with `docker compose logs --tail 100 memory-api`. `memory-api`, `memory-worker` and `memory-mcp` write one JSON line per event. Docker keeps three files of 10 MB per container and deletes the oldest: if you need more history, collect them somewhere else.

Each line has `ts`, `level` and `event`. Depending on the event it adds other fixed fields: `request_id`, `layer`, `duration_ms`, `status`, `method`, `route`, `destination`, `code`, `kind`, `reason`, `count`, `exc_type`, `stage`, `lane`, `key_id` or `user_id`.

- **To follow a request**, search for its `request_id`. It is the one in the `X-Request-ID` header of the answer, and it joins the access with each search layer and with the failures.
- A failure logs the **type** of the error, never its message. Queries, content, keys and project names do not appear.
- Health checks are only logged when they fail.
- `MEMORY_LOG_LEVEL=DEBUG` includes all of them. Use it for a short time. External libraries never go below `INFO`, so that they do not dump tool arguments.

Even so, review any log before you share it.

### Events that matter

| Event | Service | What it means |
|---|---|---|
| `readiness_failed` | API | The database check fails |
| `readiness_pool_saturated` | API | All connections are busy; see [connections](operations-tuning.md#database-connections-and-time-limits) |
| `store_busy`, `store_timeout` | API | A request got a 503; see [503](operations-troubleshooting.md#503-answers) |
| `layer_failed` | API | A search layer failed and the answer was partial |
| `unhandled_exception` | API | Unexpected error. Keep the `request_id` for an incident |
| `oauth_cimd_host_missing` | API, when it starts | `MEMORY_OAUTH_CIMD_HOSTS` has one of `claude.ai` and `chatgpt.com` but not the other, which is in `code`: [its programs do not get in](configuration.md#oauth-applications) |
| `limit_rejected` | API | A limit refused a request: `code`, `kind` and the `key_id` or `user_id` |
| `quota_save_deferred` | API | The quota count could not be saved |
| `google_login_refused` | API | Google answered, but Kairos did not let the person in. `stage` says where (`state`, `token` or `account`) and `code`, why |
| `google_exchange_failed`, `google_download_failed`, `google_callback_failed` | API | It could not talk to Google or process its answer; check the [way out to the Internet](operations-access.md#way-out-to-google) |
| `mcp_legacy_used` | API | A client uses the [internal MCP](operations-upgrade.md#retire-the-internal-mcp) |
| `metrics_queue_unavailable`, `metrics_failed_unavailable` | API | `/metrics` gives the last good values of the queue |
| `metrics_review_unavailable` | API | `/metrics` gives the last good values of the `kairos_review_*` metrics |
| `review_proposed` | Worker | The daily search for unused memories proposed some. `count` says how many |
| `review_failed` | Worker | That search failed in a project, or could not start. It is tried again the next day. With `code` `57014` it needed more than its 60 seconds: it can happen every day in a project with several hundred thousand memories, and then nothing is proposed there. You can still archive by hand |
| `vectors_pruned` | Worker | The daily clean-up deleted vectors that nobody uses any more. `count` says how many |
| `vectors_prune_failed` | Worker | That clean-up failed. It is tried again the next day; meanwhile they only take room |
| `job_completed`, `job_failed` | Worker | End of a job, with `destination` and `code` |
| `worker_lane_failed`, `worker_stop_timeout` | Worker | A [lane](operations-tuning.md#one-lane-or-two) failed and the whole worker stops, or it did not end its job in time when stopping |
| `store_unavailable`, `store_retry` | Worker | The database does not answer or gave a passing error. `count` is the number of failures in a row |
| `lease_lost`, `job_cancelled`, `job_write_abandoned` | Worker | It lost the job or could not store the result. The job will be repeated |
| `heartbeat_failed`, `heartbeat_file_failed` | Worker | It could not renew its turn or write the heartbeat |
| `worker_loop_error` | Worker | Unexpected error. It waits and goes on |
| `operation_status_failed` | Backup, probe | It could not write how it ended: the portal and the alerts do not hear about it |
| `erase_statistics_failed`, `erase_watch_failed` | `memory-admin erase-text` | After [erasing a text](operations-erase.md), the table of `reason` may keep samples of it; or a client that waited could not be told to try again |
| `alert_sent`, `alert_failed` | Alerts | A notice, with its type in `kind`; `alert_sent` says in `outcome` how it ended. A failure adds `code`, `status` and how many tries (`count`) |
| `alerts_disabled` | Alerts | There is no address: it alerts nobody |
| `alert_setting_ignored` | Alerts | A setting it can do without is not valid (`code`); it goes on without it |
| `alert_check_unreadable` | Alerts | It cannot read the queue, the copy or the probe (`reason`). If it lasts, it alerts |
| `alert_kind_failed` | Alerts | What it knew of one type (`kind`) made it fail. It starts that type again and the others go on |
| `alert_state_unreadable` | Alerts | `alerts.json` is damaged. What was already told may be told again |
| `alerts_standby` | Alerts | Another process already alerts; this one waits |
| `alert_state_failed` | Alerts | It cannot write in `memory-status`. It goes on alerting, but a restart may repeat a notice |
| `alerts_turn_failed` | Alerts | Unexpected error. It waits and goes on |
| `backup_cycle_failed`, `backup_offsite_failed` | Backup | See [backups](operations-backup.md#error-codes) |

## Alerts by webhook

The optional service `memory-alerts` sends a notice to an address of yours when something fails, and another one when it is over. It is a process of its own: it goes on when the API, the worker or the database fall, and a slow webhook does not hold them back.

| `type` | When it alerts |
|---|---|
| `database_down` | PostgreSQL has not answered for 2 minutes |
| `queue_stuck` | A job has waited longer than `MEMORY_QUEUE_STUCK_SECONDS`, no job has ended well for 10 minutes, and it goes on like that for another 10. If jobs do end but the queue never catches up, it alerts after 6 hours |
| `backup_failed` | The last cycle of `memory-backup` failed, or the service refuses to start because of a setting |
| `backup_late` | More than two intervals and an hour have gone by without a copy ending. It waits 15 more minutes |
| `probe_failed` | `memory-probe` has failed for 10 minutes |
| `probe_late` | The probe has not ended in three intervals. It waits 15 more minutes |
| `unreadable` | For 15 minutes the service has not been able to read the queue or the result of the copy or the probe, or that result has a date in the future or has disappeared. Its log says which (`alert_check_unreadable`) |

The database and the probe also alert when they fail for less time but several times:

- Three failures within an hour, or five within 24 hours, however short they are.
- Two short failures less than 5 minutes apart, if more than 2 minutes go by from the first one for the database, or 10 for the probe: a moment without failing does not start the count again.

**Before a long maintenance, stop `memory-alerts`** with `docker compose --profile alerts stop memory-alerts`, and start it when you finish.

**Use the probe too.** The copy and the probe count only if their services are used. Without `memory-probe`, nobody watches the API, the search or the embeddings: this service only looks at the database and the queue. Jobs that fail do not count as a stuck queue either; the probe is what notices.

### Turn them on

1. Write in `.env` the address and its host:

   ```dotenv
   MEMORY_ALERT_WEBHOOK_URL=https://hooks.example.com/services/your-path
   MEMORY_ALERT_WEBHOOK_HOST=hooks.example.com
   MEMORY_ALERT_NAME=Office 1
   ```

2. Create the file `alert_webhook_secret` in `MEMORY_SECRETS_DIR`, next to the others and with the same permissions. Leave it empty if you do not want a signature.
3. Send a test, and start the service when it arrives:

   ```sh
   docker compose up -d memory-egress
   docker compose --profile alerts run --rm --no-deps memory-alerts test
   docker compose --profile alerts up -d memory-alerts
   ```

The test prints `"status": "sent"`, and `signed` says whether it carries a signature. If it fails, it exits with `alert_test_failed` and a code: `egress_refused` (the host is not in `MEMORY_ALERT_WEBHOOK_HOST`, `memory-egress` was not recreated, or the address is private), `timeout`, `unreachable` or `http_status` with the status the webhook gave.

**Webhook in a private network.** By default only `https` to a public address is accepted. For one of yours, inside your network, add the override; it also accepts `http` and any port, and does not go through `memory-egress`:

```sh
docker compose -f docker-compose.yml -f docker-compose.alert-private.yml --profile alerts run --rm --no-deps memory-alerts test
docker compose -f docker-compose.yml -f docker-compose.alert-private.yml --profile alerts up -d memory-alerts
```

Leave `MEMORY_ALERT_WEBHOOK_HOST` empty in this case.

**Who can see the address.** It is in `.env` and in the environment of the container, so whoever can use Docker on the server sees it with `docker inspect`. That person can also read your secrets; nobody reaches it from the portal or the API.

**The way out is shared.** `memory-egress` lets out the host of the webhook for every service that uses it, so `memory-api` could reach it too. It only opens that exact name, on port 443.

### What it sends

A `POST` with a small JSON and nothing else: no text of memories, titles, projects, users, internal addresses or error messages.

```json
{"type": "database_down", "state": "firing", "since": "2026-12-26T10:00:00Z", "version": "0.10.0", "text": "Kairos (Office 1): the database does not answer, since 2026-12-26T10:00:00Z.", "installation": "Office 1"}
```

`state` is `firing`, `reminder`, `resolved` or `test`. `since` is when the failure began, in UTC. `installation` is only there if you gave a name. Any answer of the 2xx class counts as received; redirects are not followed.

- **One notice per incident.** A reminder comes every 24 hours (`MEMORY_ALERT_REMINDER_HOURS`). It is over after 5 minutes without failing. If it fails again within the hour, it alerts at once, and then it has to go an hour without failing to be over: that way something that comes and goes does not flood you. After five failures in 24 hours it has to go 6 hours without failing.
- **If the webhook does not answer**, it tries again after 30 s, 1 min, 2 min... up to once an hour. If the failure ends meanwhile, you only get the notice that it is over, with the time it began. A webhook that never answers only shows in the log (`alert_failed`).
- **A restart repeats nothing**: what was sent is in the volume `memory-status`. With two processes, only one sends. If the service dies just between sending and writing it down, that notice may arrive twice.
- **With the database down** you only hear about the database: the queue and the probe wait.

**Slack** takes the notice as it is, in an incoming webhook: it shows `text`. **Microsoft Teams** asks for an adaptive card, so it needs a flow that receives the JSON and writes `text` in the channel. For anything else, read the fields.

**Signature.** With a secret, each notice carries `X-Kairos-Timestamp` and `X-Kairos-Signature`. The second one is `sha256=` and the HMAC-SHA256, in hexadecimal, of the timestamp, a dot and the body as received. Compare it in constant time and refuse old timestamps.

### If you stop using the copy or the probe

Stopping `memory-backup` or `memory-probe` for good looks like a delay, and deleting its file in `memory-status` looks like a loss. Tell Kairos, with `backup` or `probe`:

```sh
docker compose --profile alerts run --rm --no-deps memory-alerts forget backup
```

### What it cannot see

`docker compose ps` has to show `memory-alerts` as `healthy`. If an essential setting is wrong (the address, its host), it keeps restarting and alerts nobody. A mistake in the name, the reminder or the secret does not stop it. It logs `alert_setting_ignored` and goes on; `test` does refuse it:

- An invalid name or reminder: it goes without a name, or reminds every 24 hours.
- A secret with fewer than 16 characters: it signs with it all the same. Change it for a longer one.
- A secret that cannot be read: the notices go out unsigned, and the container shows as `unhealthy` until you fix it and recreate it.

A copy that ends well alerts nobody, even if the pruning of old rows that goes with it (`--prune-tables`) failed. That only shows in the output of `memory-backup`.

A copy or a probe that has never got to start, because Docker cannot create its container, does not appear either: there is nothing to compare it with. Check both services when you turn them on.

If the whole machine, Docker or its Internet access falls, nobody alerts. Watch the public address from outside too. The free space of the disk and the certificates are not watched either.

### In the portal

**Diagnostics › Health** shows a general administrator when the last scheduled copy and the last probe ended, whether they went well and whether they are late. An installation without those services says so, and it is not a failure. Copies made by hand do not appear.

## Metrics

`GET /metrics` of `memory-api` uses the Prometheus format. It does not go out through nginx or the HTTPS proxy: there it is always 404. Kairos does not include a Prometheus server.

| `MEMORY_METRICS` | Who can read them |
|---|---|
| `internal` (default) | Whoever reaches the API directly without proxy headers: the host itself at `127.0.0.1:8790` and the containers on its networks |
| `admin` | Only a global administrator credential |
| `off` | Nobody: the route does not exist |

On a shared server, or with containers of others on those networks, use `admin` or `off`. The `internal` mode does not check the source address.

```sh
curl -s http://127.0.0.1:8790/metrics
```

| Metric | What it measures |
|---|---|
| `kairos_jobs_queue_depth{state,destination}` | Jobs waiting, running, to be reconciled and failed |
| `kairos_jobs_oldest_pending_seconds` | Seconds that the oldest job that could already run has waited; 0 with an empty queue |
| `kairos_jobs_failed{destination,code}` | Failed jobs still in the table. It goes down when you [prune it](operations-tuning.md#delete-old-data-prune-tables) |
| `kairos_jobs_queue_scrape_success` | 1 if the last read of the queue worked |
| `kairos_http_request_seconds{route,method}` | Seconds until the API begins to answer. Of the activity stream and the internal MCP it only measures the start |
| `kairos_http_requests_total{route,method,status}` | Answers of the API; `status` is the class (`2xx`, `4xx`, `5xx`), or `aborted` if the client went away before it had sent the whole request |
| `kairos_retrieval_layer_seconds{layer}` | Duration of each search layer |
| `kairos_provider_errors_total{provider,code}` | Embedding errors in the searches of the API. Those of the worker are in `kairos_jobs_failed` |
| `kairos_embedding_wait_seconds`, `kairos_embedding_slots_in_use` | Wait and use of the embedding slots of the API |
| `kairos_query_vectors_total` | Vectors that the searches asked for, by `outcome`: `hit`, it had it already; `shared`, it was being computed for an equal one; `miss`, it had to be computed |
| `kairos_limit_rejections_total{class,reason}` | Requests refused by a limit |
| `kairos_login_user_failures_total` | Google logins refused by Kairos |
| `kairos_redaction_budget_exceeded_total`, `kairos_redaction_unexpected_errors_total` | Texts that the secret redaction could not review |
| `kairos_usage_dropped_total` | Openings of memories that were not counted: a limit was reached, or they could not be saved before the end of the next day |
| `kairos_usage_flush_failures_total` | Times that saving the openings of memories, or cleaning the old counts, failed. It tries again after 30 seconds |
| `kairos_usage_flush_age_seconds` | Seconds since the openings of memories were last saved. Above 120 something is wrong; reading and searching go on |
| `kairos_review_last_run_seconds` | How long the last daily search for unused memories took, in the project where it took longest |
| `kairos_review_last_run_proposed` | Memories proposed by the last search of each project, added up |
| `kairos_review_last_run_failed` | Projects whose last search failed or was interrupted. It is tried again the next day; look in the logs of `memory-worker` for `review_failed`. The three are 0 with `MEMORY_ARCHIVE_AFTER_DAYS=0` |
| `kairos_log_format_failures_total` | Log lines that could not be written |

In the two `kairos_http_*`, `route` is the path as the API declares it (`/v1/jobs/{job_id}`), `mcp` for the internal MCP or `unmatched` if no route serves the request, also when the path exists but not with that method (405). The real address, with its identifiers, never appears. To see which routes are slow:

```promql
histogram_quantile(0.95, sum by (le, route) (rate(kairos_http_request_seconds_bucket[5m])))
```

The queue data is read from the database with a cache of 10 s. The counters live in the memory of the API and go back to 0 when it restarts. `memory-worker` serves no metrics over HTTP: look at the queue and at its logs.

The metrics of the probe and of the copies are in **files** of the volume `memory-backups`: `probe/kairos-probe.prom` and `kairos-offsite.prom`. Read them with the textfile collector of node_exporter.

## Round-trip probe and queue

`admin probe` goes through the whole path of a memory with a key that is only good for that: it writes a note, waits until it is indexed, finds it and retires it. It uses the project `kairos-probe`, apart from yours.

### Start it

Prepare the project and the key once. An administrator must already exist:

```sh
docker compose --profile memory-admin run --rm --no-deps memory-admin probe-provision
docker compose --profile memory-admin run --rm --no-deps memory-admin probe
```

The second command makes one run: it exits with **0** and prints `probe_ok`, or it exits with **1** and prints `probe_failed` with the stage and the code. To repeat it by itself, start the service:

```sh
docker compose --profile probe up -d memory-probe
```

The service runs `admin probe --loop`: one run and a wait of `MEMORY_PROBE_INTERVAL` seconds, 300 by default, from 10 to 86400. So the real period is the duration of the run plus the interval.

`probe-provision` creates the project `kairos-probe` (title `Kairos round-trip probe`, capture `summary`), a service account `kairos-probe` that cannot enter the portal, and a key with the permissions `read` and `write` on that project only. It stores it in `/backups/probe/kairos-probe.key` and does not print it. You can repeat the command: it reuses the key if it is still valid, and otherwise it creates another one and revokes the old one. Use `--as <user>` to choose which administrator signs the audit (`project.created`, `user.created`, `grant.created`, `probe.key_issued`).

| Error of `probe-provision` | What to do |
|---|---|
| `project_foreign`, `actor_foreign` | A project or a user `kairos-probe` that does not belong to the probe already exists. Rename or remove it |
| `actor_disabled` | The service account is disabled: enable it with `enable-user` |
| `operator_unknown`, `no_admin` | There is no active administrator with that name, or none at all |
| `key_file_unsafe` | The key file is a link or a directory: remove it |
| `busy` | Another preparation is running: wait |

### Stages and codes

| Stage | What it checks |
|---|---|
| `setup` | The configuration, before the first request |
| `write` | The API accepts the note |
| `index` | The worker indexes it |
| `search` | The search by meaning finds it. The query shares no word with the note, and a purely lexical search must not find it |
| `retire` | The note is retired and no longer appears |

| Code | What it means | What to do |
|---|---|---|
| `unreachable` | There is no connection with `MEMORY_PROBE_URL` | Look at `memory-api` and the network |
| `unauthorized` | The key is not valid | Repeat `probe-provision` |
| `rejected` | The API refused the request; `http_status` says how | Look at the policy and the limits of that key |
| `blocked_by_proxy` | A Cloudflare proxy blocked it. It is not the key | Correct the rule ([remote server](server-install.md#cloudflare-in-front-of-the-server)) |
| `server_error`, `bad_answer` | The API failed or answered something unexpected | Logs of `memory-api` |
| `timeout` | `MEMORY_PROBE_TIMEOUT` ran out. In `index` it is nearly always a stopped worker | `docker compose ps memory-worker` and its logs |
| `job_failed`, `no_embed_job`, `not_found` | The embedding job failed, was not created or cannot be found | Logs of `memory-worker`, and Ollama |
| `semantic_unavailable`, `no_result` | The semantic search is not available or did not find the note | Ollama and `MEMORY_EMBEDDING_MODEL` |
| `still_active` | The note still appears after it was retired | Keep the report for an incident |
| `key_unreadable`, `url_invalid`, `timeout_invalid` | The key is missing or a setting is not valid | Correct the setting or repeat `probe-provision` |
| `busy` | Another probe is running (`<MEMORY_PROBE_KEY_FILE>.lock`) | Wait |
| `interrupted` | It was stopped with Ctrl-C or SIGTERM | Nothing |
| `internal_error` | Unexpected error of the probe | Keep the report for an incident |

In the report, `retired` says whether the note was retired: `false` if it could not be and `null` if it had not been written. `swept` counts the notes left by an earlier run and `purged` the rows deleted.

### Settings

| Variable | Option | Default |
|---|---|---|
| `MEMORY_PROBE_URL` | `--url` | `http://memory-api:8790` |
| `MEMORY_PROBE_TIMEOUT` | | 120 s, from 1 to 3600 |
| `MEMORY_PROBE_INTERVAL` | | 300 s. An invalid value ends with `interval_invalid` |
| `MEMORY_QUEUE_STUCK_SECONDS` | | 900 s. An invalid value is ignored with the warning `probe_setting_ignored` |
| `MEMORY_PROBE_KEY_FILE` | `--key-file` | `/backups/probe/kairos-probe.key` |
| `MEMORY_PROBE_METRICS_FILE` | `--metrics-file` | `/backups/probe/kairos-probe.prom` |
| `MEMORY_PROBE_HEARTBEAT_FILE` | `--heartbeat-file` | `kairos-probe.heartbeat`, next to the metrics |
| `MEMORY_PROBE_MEM_LIMIT`, `MEMORY_PROBE_CPUS` | | `256m` and `0` (no limit) |

The service `memory-probe` takes the first four and the limits from `.env`. `memory-admin` takes the first four too, so a run by hand checks the same as the service. For another value in one run, use the option or `-e`.

### How long it can take

- The whole path fits in `MEMORY_PROBE_TIMEOUT`.
- Retiring has its own budget of **20 s**, with a short limit per request (10 s). A run lasts at most `MEMORY_PROBE_TIMEOUT` + 20 s.
- Then it deletes the rows of its notes: 10 s to connect and **15 s for the whole purge**, with its own total cap of **25 s**. If that is not enough, it deletes nothing and logs `probe_purge_failed` with `purge_timeout`.
- When you stop the service, retiring has **8 s**. The Compose file declares `stop_grace_period: 15s`; set the same if you run the probe in another service.

The healthcheck (`python -m memory_platform.probe health`) looks at the heartbeat of the loop, `kairos-probe.heartbeat`. It allows `MEMORY_PROBE_INTERVAL` + `MEMORY_PROBE_TIMEOUT` + 20 s to retire + 10 s to connect + 15 s to purge + 2 s to read the queue, plus 60 s. A probe that fails does not mark the container as `unhealthy`; a loop that stops does. Watch both.

A stop ends with `probe_interrupted` (exit 1) at **any point of the cycle**. If the path had already ended well, it keeps the result already written.

### What it writes and what it deletes

- At the start it retires the notes that an earlier run left, at most 20 per run. If it cannot, it logs `probe_sweep_failed` and goes on.
- At the end it deletes its retired notes from the database: the one of this run and those retired more than 10 minutes ago. Only in `kairos-probe`, and only if that project belongs to the probe (`project_foreign` if it does not).
- The audit rows of the service account stay, about 580 a day with the default interval. [`prune-tables`](operations-tuning.md#delete-old-data-prune-tables) deletes them.
- If it cannot create the lock file, it goes on without it and warns with `probe_lock_unavailable` (`lock_unavailable`).

The service only sees the `probe` subdirectory of the volume `memory-backups` (`volume.subpath`), not your copies. It also needs the secret of the database for the purge and the queue. **About `memory_dsn`:** it is the same access that the API uses, because the installation has no role with fewer permissions.

A deployment recreates `memory-probe` if it was running (`probe_recreated`). By hand: `docker compose --profile probe up -d --force-recreate memory-probe`. If there are `kairos-probe.*` files in the root of the volume, they belong to an old version: run `probe-provision` and delete them.

### Metrics of the probe

| Metric | What it says |
|---|---|
| `kairos_probe_success` | 1 if the last run ended well |
| `kairos_probe_stage_seconds{stage}` | Duration of each stage |
| `kairos_probe_last_run_timestamp_seconds` | When the last run ended |
| `kairos_probe_last_success_timestamp_seconds` | When the last good run ended; 0 if there is none |

If it cannot write the file, the report says `metrics_written: false`, it logs `probe_metrics_failed` with `metrics_unwritable` and it exits with 1 even if the path went well. An old file would look healthy.

### Stuck queue

`kairos_jobs_oldest_pending_seconds` grows when the worker makes no progress, even if the API is healthy. It does not count the jobs that wait for a retry or those that are running within their turn.

The probe reads the same at the end. If it goes above `MEMORY_QUEUE_STUCK_SECONDS`, it logs `queue_stuck` and exits with a code other than 0, even if the path went well. In that case:

1. `docker compose ps memory-worker` and `docker compose logs --tail 100 memory-worker`.
2. `store_unavailable` points to the database; `job_failed` with `provider_*`, to Ollama.
3. If you have just imported many documents, it may only be pending work: see whether `kairos_jobs_queue_depth` goes down.

### Example rules for Prometheus

[`docs/examples/prometheus-rules.yml`](examples/prometheus-rules.yml) brings `KairosProbeFailing`, `KairosProbeSilent`, `KairosQueueStuck`, `KairosQueueScrapeBroken` and `KairosJobsFailed`. Load it with `rule_files:` and adjust the thresholds. Keep the one of `KairosQueueStuck` equal to `MEMORY_QUEUE_STUCK_SECONDS`.

### The queue of each client

Each machine with `kairos-mem` keeps its entries on disk until the server accepts them. **The server does not see that queue.** Check it on the machine, inside the repository:

- `kairos-mem doctor --online` says how many entries are waiting, and whether the project accepts them.
- `kairos-mem sync` sends them, and says how many Kairos refused and why.

The causes and solutions are in its [troubleshooting page](https://github.com/daycry/kairos-mem/blob/main/docs/troubleshooting.md). A machine that still has the earlier client uses `kairos doctor`: see [its guide in version 0.8.0](https://github.com/daycry/kairos/blob/v0.8.0/client/README.md).
