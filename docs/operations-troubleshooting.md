**English** · [Español](operations-troubleshooting.es.md)

# Troubleshooting

Find the symptom, see what it means and do what the last column says. The messages of the installer and the deployments are in [update](operations-upgrade.md#exit-codes), and those of the copies, in [backups](operations-backup.md#error-codes).

## Where to start

```sh
docker compose ps -a
docker compose logs --tail 100 memory-api memory-worker
python scripts/diagnose-deployment.py
```

The last command is only for the advanced deployment. It gathers the state and the last logs without changing anything. **Review its output before you share it.**

| Symptom | Usual cause | What to do |
|---|---|---|
| The portal does not open | `memory-web` or the HTTPS proxy | Try `http://127.0.0.1:5173/health/live` on the server. If it answers, the problem is in your proxy |
| Nobody can enter with Google | Google not configured, or no way out | Look at the message of the portal and at the [way out to Google](operations-access.md#way-out-to-google) |
| One person cannot enter | They have no user, are disabled or their account is not linked | `list-identities`, and then `link-identity` or an invitation ([identity](identity.md)) |
| What was saved does not appear in the search | The worker makes no progress | [Stuck queue](operations-monitoring.md#stuck-queue) |
| The search finds words but not meanings | Ollama does not answer or the model is missing | [Connect to Ollama](operations-tuning.md#connect-to-ollama) |
| An agent saves nothing | Capture is off in the project, or a queue on the machine | Policy of the project in **Proyecto → Captura** (Project → Capture), and `kairos-mem doctor --online` on the machine |
| `memory-worker` in `unhealthy` | It does not reach the database or the loop stopped | [Healthchecks](operations-monitoring.md#healthchecks-of-the-services) |
| Everybody gets a 429 | The API sees the address of the proxy | [Client address](operations-access.md#if-everybody-gets-a-429-at-once) |
| `migrate` fails after 5 s | Another session or a copy is using the tables | [If the migration fails](operations-upgrade.md#if-the-migration-fails) |
| The database looks empty | Another project or volume name | **Do not set anything up.** Stop the services and check which volumes they use |

## Access answers

| Answer | Code | What it means | What to do |
|---|---|---|---|
| 401 | `unauthorized` | The credential is missing, or the key or session is revoked, expired or belongs to a disabled account. It does not say which | Try another key or log in again |
| 403 | `forbidden` | The credential cannot do that, or the request comes from a web address that is not allowed | Check the permissions and `MEMORY_ALLOWED_ORIGINS` |
| 403 | `capture_disabled` | Capture is off in the project | Change the policy of the project if appropriate |
| 403 | `invitation_invalid` | The invitation is used, revoked, expired or no longer valid | Create another one |
| 404 | `not_found` | It does not exist, or the credential cannot see it | Check the project and the permissions |
| 409 | `conflict` | The change is not possible in that state: the last administrator, a key already rotated… | Read the message |
| 409 | `project_owner` | You are trying to take permissions away from the owner of a project | Transfer the project first |
| 410 | `password_auth_removed`, `use_invitation` | The client uses passwords or direct sign-ups, which no longer exist | Enter with Google; invite with a link |
| 409 | `reconnect_required` | The token of an application is not rotated | Connect the application again |
| 422 | `invalid_key_expiry` | `ttl_days` is missing when you create a token, it is not 90, 180 or 365, or the request has `expires_at` | Send `ttl_days` and remove `expires_at` |
| 422 | `invalid_level` | The permissions of a token are not exactly those of a level | Send those of [a level](identity.md) |
| 422 | `invalid_request`, `invalid_grants`, `invalid_user_update`, `invalid_email` | The data does not follow the contract | Correct the request |

## 429 answers

All of them have `Retry-After` with the seconds to wait. `kairos-mem` keeps the entries, and its background sync waits by itself. A `kairos-mem sync` run by hand does not wait; `kairos-mem doctor` shows how many are waiting.

| Code | What it means | What to do |
|---|---|---|
| `rate_limited` | Too many requests, too many logins, a large write while there is another one, or too many slow reads of one user at once (the last two, `Retry-After: 2`) | Slow down. A program that does not finish reading an answer keeps one of the turns of its user until it closes the connection. If the log has `quota_save_deferred`, look at PostgreSQL |
| `quota_exceeded` | The key used up its writes of the day. Reads go on | Wait until 00:00 UTC or give the key [its own limits](operations-access.md#give-a-key-its-own-limits) |
| `too_many_codes` | Five wrong codes of a computer without a browser in 15 minutes | Wait what the page says, up to 15 minutes. Nothing else stops |
| `too_many_streams` | Too many tabs or activity streams open | Close the ones you do not need. Each one frees its place within 30 s |

The log records each refusal as `limit_rejected`, with the `key_id` or the `user_id`, at most once a minute. The metric is `kairos_limit_rejections_total`.

**During a long wait** the queue of each machine keeps filling up, and it has a cap of 200 captures and 8 MiB. Those that do not fit are lost and counted as `capture_queue_full`. Do not wait a whole day: raise the quota of that key.

## 503 answers

| Code | What it means | What to do |
|---|---|---|
| `store_busy` | All the connections to the database are busy, or somebody else is changing the same thing at that moment | Repeat in a few seconds. If it persists, look for [slow queries](operations-tuning.md#database-connections-and-time-limits) before you raise the number of connections |
| `store_timeout` | A query went over its time limit, or a write waited 2 seconds for an [`erase-text`](operations-erase.md) in progress | If somebody is erasing, repeat the request. If not, see which query it is before you raise the limit |
| `service_unavailable` | The database does not answer, or another unexpected failure | `memory-postgres` and its disk space. If it is healthy, search for `unhandled_exception` by `request_id` |
| `not_ready` | `/health/ready` gives it when it cannot use the database | `memory-postgres` and the `migrate` phase |
| `google_unavailable`, `oidc_not_configured` | Google does not answer, or the server has no Google client | [Way out to Google](operations-access.md#way-out-to-google) or [identity](identity.md) |

A search in which only one layer fails answers 200 with `partial`. It is not an outage.

## Failed jobs

Each write leaves jobs that the server does later. The global administrator sees them in the portal, in **Diagnóstico → Operaciones** (Diagnostics → Operations). Whoever is not one, and has `write` on the project, sees the cause in **Inicio → Avisos** (Home → Notices), with **Ver la causa** (See the cause), and retries from there. The memories are stored even if their job fails: they are only not indexed yet.

| Code | What it means | What to do |
|---|---|---|
| `provider_unavailable`, `provider_transport`, `provider_timeout` | Ollama did not answer, or not in time | Check Ollama and [its time limits](operations-tuning.md#the-worker-and-its-retries) |
| `provider_rejected`, `provider_rate_limited` | Ollama refused the request | Check that the model is downloaded (`ollama list`) and, if it is a cloud model, its session |
| `provider_invalid_json`, `embedding_invalid`, `embedding_unverified`, `extraction_invalid` | The model answered something that is not usable | Check the configured model |
| `provider_error` | Unexpected error while processing it | Logs of `memory-worker` |
| `embedding_empty_input` | There is no text to index | Nothing |
| `extraction_disabled` | Extraction is off | Nothing, or [turn it on](operations-tuning.md#server-without-a-language-model) |
| `superseded` | There is a newer version | Nothing |
| `attempts_exhausted` | The worker was lost in every attempt | See whether `memory-worker` restarts or runs out of memory, and retry |
| `store_error` | The database gave an error when storing | Logs of `memory-worker` and `memory-postgres` |
| `destination_retired`, `unsupported_destination` | A job of an old version | Nothing |

Correct the cause first. Then press **Reintentar** (Retry) in the card of the operation or in the notice of Inicio, or `POST /v1/jobs/{id}/retry`. The notice of Inicio retries up to 50 at a time, with [only one request](integration.md#retry-several-jobs-with-one-request). For many documents at once use [`backfill-chunks --retry-failed`](operations-tuning.md#fill-in-the-missing-fragments).

**"Por conciliar" (To be reconciled) is not the same as "Fallido" (Failed).** The destination may have received the content. Press **Conciliar resultado** (Reconcile the result), which checks it before sending again.

## Sends with an uncertain result

If the connection breaks while sending, the server may have stored it. The client solves it by itself: it asks for the identifier of the event and sends it again if needed.

- Do not delete the queue of the machine or create the same content with another identifier: you would duplicate memories.
- Do not publish another copy of a document because it takes long to index. First ask for its state with `document_status`.
- If you write your own integration, follow the [integration contract](integration.md).

## Redaction on write routes

Before it stores the text, Kairos looks for secrets in it. In captures it hides them; in documents, work lists and corpora it refuses the request.

| Method | Route | Stored text fields | What happens with secrets |
| --- | --- | --- | --- |
| `POST` | `/v1/events` | `session_id`, `agent_id`; `payload.title`, `content`, `problem`, `correction`, `evidence`, `tags`, `facts`, `category`, `source`, `structured` | Redacts free content, tags and evidence, and removes sensitive facts (202, `redacted`). Refuses sensitive metadata or validated sources (422 `sensitive_source_requires_review`). JSON that cannot be scanned: 422 `invalid_capture_text` or `capture_tree_too_large`. |
| `POST` | `/v1/observations` | `session_id`, `agent_id`; `payload.title`, `content`, `problem`, `correction`, `evidence`, `tags`, `facts`, `category`, `source`, `structured` | Redacts free content, tags and evidence, and removes sensitive facts (202, `redacted`). Refuses sensitive metadata or validated sources (422 `sensitive_source_requires_review`). JSON that cannot be scanned: 422 `invalid_capture_text` or `capture_tree_too_large`. |
| `POST` | `/v1/observations/events` | `session_id`, `agent_id`; `payload.title`, `content`, `problem`, `correction`, `evidence`, `tags`, `facts`, `category`, `source`, `structured` | Redacts free content, tags and evidence, and removes sensitive facts (202, `redacted`). Refuses sensitive metadata or validated sources (422 `sensitive_source_requires_review`). JSON that cannot be scanned: 422 `invalid_capture_text` or `capture_tree_too_large`. |
| `POST` | `/v1/projects/{project_id}/documents` | `title`, `content`, `category`, `tags`, `source`, `validation.evidence`, `validation.validated_by` | Refuses (422 `sensitive_source_requires_review`). JSON that cannot be scanned: 422 `invalid_capture_text` or `capture_tree_too_large`. |
| `POST` | `/v1/projects/{project_id}/work-state` | `list`, `request_id`, names and values of `fields` | Redacts numeric and boolean values with a sensitive name. Refuses sensitive text (422 `invalid_agent_input`). JSON that cannot be scanned in `list`, `request_id` or a name or value of `fields`: 422 `invalid_capture_text` or `capture_tree_too_large`. |
| `POST` | `/v1/projects/{project_id}/team-work` | `list`, `request_id`, names and values of `fields` | Redacts numeric and boolean values with a sensitive name. Refuses sensitive text (422 `invalid_agent_input`). JSON that cannot be scanned in `list`, `request_id` or a name or value of `fields`: 422 `invalid_capture_text` or `capture_tree_too_large`. |
| `POST` | `/v1/projects/{project_id}/corpora` | `name`, `description`, filter `query`, `types`, `concepts`, `files`, `date_start`, `date_end` | Refuses (422 `invalid_agent_input`). JSON that cannot be scanned: 422 `invalid_capture_text`, or `capture_tree_too_large` in the filters `types`, `concepts` and `files` (up to 8,000 B). |
| `POST` | `/v1/projects/{project_id}/corpora/{name:path}/query` | `question` and the derived lexical result | Refuses (422 `invalid_agent_input`). JSON that cannot be scanned in `question` (up to 4,000 B): 422 `invalid_capture_text`, or `capture_tree_too_large` if the cut-off of the interpreter fits in that size. |
| `POST` | `/v1/projects/{project_id}/corpora/{name:path}/answers` | `question`, `request_id`, generated answer and citations | Refuses the input (422 `invalid_agent_input`; JSON that cannot be scanned in `question`, as in `query`), the answer (`corpus_answer_invalid`) or a citation (`corpus_answer_citation_invalid`). An answer or citation that cannot be scanned counts as sensitive. |
| `POST` | `/v1/projects` | `id`, `title` | Refuses (422 `invalid_request`), also if the JSON cannot be scanned. |
| `POST` | `/v1/keys` | `name` | Refuses (422 `invalid_request`), also if the JSON cannot be scanned. |
| `POST` | `/oauth/register` | `client_name`, `redirect_uris` | Refuses (400 `invalid_client_metadata`), also if the JSON cannot be scanned. |
| `POST` | `/v1/generation/requests` | `model`, `endpoint` | Refuses (422 `invalid_generation_model` or `invalid_generation_endpoint`), also a long string without separators in `model`. |

## Texts refused for privacy

| Code (always 422) | What it means | What to do |
|---|---|---|
| `sensitive_source_requires_review`, `invalid_agent_input` (with `requires privacy review`) | The text seems to contain a secret | Remove it and repeat. If it was a real key, change it at its origin too |
| `invalid_private_block` | There is a badly written `<private>` tag or a loose closing one | Correct the tag |
| `invalid_private_key_block`, `invalid_secret_assignment` | There is a private key or a secret in an incomplete format | Remove that part |
| `invalid_capture_text`, `capture_tree_too_large` | The text holds JSON that cannot be reviewed: too nested or with huge numbers | Simplify it or store it as summarized text |
| `redaction_budget_exceeded` | Reviewing the text costs too much | Split or shorten it |

A refusal stores nothing and uses no quota. An unclosed `<private>` hides everything that follows in that capture. In `structured`, the **names** of the fields and the numbers stay visible: do not put private data there. The list of recognized formats is in [configuration](configuration.md).
