**English** · [Español](integration.es.md)

# Integrating custom-agents with Kairos

This page is the contract for whoever connects an agent or a plugin to the Kairos server. It is written for custom-agents, but it serves any MCP client.

| You want | Use |
|---|---|
| Automatic memory in Claude Code, Codex or OpenCode | [`kairos-mem`](https://github.com/daycry/kairos-mem), the recommended plugin for agents. From Kairos 0.7.0 it also syncs its memory with the server, after `kairos-mem login`. With an earlier server it only keeps memory on your disk |
| Connect an agent to the server with a key | [These steps](install.md#connect-with-a-key), with the examples of [this page](#short-list-of-tools-for-agents) |
| Write your own integration | The contract on this page |

Search and writing work even if the server has no language model. The [key of the agent](identity.md) and the [key of an AI provider](configuration.md) do different jobs.

## One connection

Configure a single MCP server called `kairos`: the address of your portal followed by `/mcp/`, and a [sign-in or a key](install.md). The agent does not need to know the internal components, reach remote folders or run any indexing.

Create separate keys per integration and limit their permissions. To read and publish validated documents in a project, choose **Lectura y escritura** (Read and write). That level also includes `write`: `publish` and `validate` are no longer given without it. The [identity guide](identity.md) shows how to issue, rotate and retire the key. The capture policy is an extra condition: having `write` does not get past a capture that is off.

Check the connection with `projects` and `capture_policy`. A key without `write` can read the policy and receives `capture_allowed: false`.

The exported contract is in [kairos-mcp.json](contracts/kairos-mcp.json), and `tools/list` returns it from the deployed server. Use that list as the source of the arguments instead of keeping a copy: an earlier server may offer fewer tools.

## Available tools

The server publishes 34 tools. The 12 basic ones:

| Tool | What it does | How to check the result |
|---|---|---|
| `projects` | Find only authorised projects, policies and counters | Check that the expected project is allowed |
| `search` | Retrieve by project, text and layers | Look at partiality, version and source |
| `details` | Expand references after checking access again | Keep the source and the notices of truncation or replacement |
| `context` | Prepare bounded context with sources | Do not treat it as complete knowledge |
| `timeline` | Retrieve a chronology by window or reference | Respect limits and permissions |
| `remember` | Record an authorised event | Save the receipt and check its state |
| `capture_policy` | Check the current permissions and consent | `capture_allowed: false` means: do not admit or send new capture |
| `event_status` | See the receipt and the jobs of the event | `complete` and the jobs, not only the acceptance |
| `publish_document` | Publish an approved source | Check identity, hash and document state |
| `document_status` | See version, hash, retirement and jobs | Compare with the expected local send |
| `document_manifest` | Page through the document inventory | Read every page you need |
| `revoke_document` | Record the retirement with the next version | Check the state, and that it is no longer retrieved |

The other 22, for work, observations, corpora and team:

| Tool | Use and limits |
|---|---|
| `work_state_write` | Add changes to a private list of the actor and project. It needs read, write and capture enabled |
| `work_state_read` | Retrieve lists, revisions and tasks. Closed ones are left out unless you send `includeClosed` |
| `get_observations` | Expand IDs of current observations with title, tags and source |
| `observation_search` | Search observations by text, inside an explicit project |
| `observation_context` | Get bounded textual evidence; it is not a generated answer |
| `observation_generation_status` | See an authorised job by its ID |
| `observation_add` | Create an observation with the Event contract, stable UUIDs and version 1 |
| `observation_record_event` | Add a revision, correction, session event or retirement with the same contract |
| `get_tool_uses` | Retrieve current technical summaries with filters and a cursor; never private outputs or arguments |
| `important_workflow` | Explain progressive retrieval and authorised capture |
| `build_corpus` | Save a private selection of up to 500 current observations |
| `prime_corpus` | Fix its generation for evidence queries |
| `query_corpus` | Retrieve lexical fragments with references. It needs read and write because it stores the query history |
| `rebuild_corpus` | Update the selection; it refuses to lose more than half without an explicit `force` |
| `reprime_corpus` | Fix the current generation and start a new query history |
| `list_corpora` | List private selections with version, hash and fixed session |
| `corpus_answer` / `corpus_answer_status` | Ask for a generated answer with citations, or reconcile the result with its same `request_id` |
| `team_work_write` / `team_work_read` | Edit and read lists shared with the project; expected version and stable receipt |
| `team_search` / `team_brief` | Search and summarise shared work with attribution |

The 22 tools for work, observations, corpora and team answer with a text block. In all of them except `important_workflow`, which returns instructions, that text is JSON: `structuredContent` repeats it in `result` and publishes the fields of the object next to it, unless the object already has a `result` of its own. If the text and the object together exceed the budget of the tool, only `result` arrives, with `structured_omitted: true`: parse the JSON of `result`. If the text itself exceeds the limit, it is cut and ends with a marker.

**Options of `search` and `context`:**

| Field | Default | Effect |
|---|---|---|
| `match_mode` (in MCP, only `context`) | `all` | `all` requires every word; `any`, some of them. With `any`, a query with no words (only signs, emoji or spaces) finds nothing by text; only an empty query lists |
| `exclude_categories` (in MCP, only `context`) | empty | Categories you do not want back, for example `agent-activity` (the technical noise of automatic capture) |
| `semantic` | `true` | `false` makes no call to the embeddings provider |
| `semantic_budget_ms` | no value | Milliseconds the semantic layer may take, from 1 to 600000. It never extends `MEMORY_EMBED_QUERY_TIMEOUT` |
| `max_tokens` (`context` only) | no value | Tokens the whole answer may take, an integer from 800 to 8000. It changes the shape of the answer: see [context with a token budget](#context-with-a-token-budget) |
| `include_archived` (`/v1` only) | `false` | `true` also brings the [archived](#archive-what-nobody-uses) memories, each with `archived: true`. The MCP tools do not have it |
| `occurred_from`, `occurred_to` (`POST /v1/search` only) | no value | Only the memories dated (`occurred_at`) between those two moments, both included. They carry a time zone, or it is a 422. The documents have no date: they are not searched, and `backends.documental` says `off` with the reason `no_dates` |
| `highlight` (`POST /v1/search` only) | `false` | `true` adds to each hit its date and [the part that matched](#the-part-that-matched) |
| `abstain` (`search` only) | that of the server | Asks for [abstention](#order-confidence-and-abstention), or turns it off |

**The MCP tools ignore, without an error, an option they do not have.** For the ones that the table leaves out of `search` in MCP, use `/v1`. A request takes from 1 to 20 projects in `project_ids`.

`semantic_budget_ms` is validated by its JSON type: `true`, `"1100"`, `1.5` and also `500.0` are an error (422 in REST). Send `500`, without a decimal point or scientific notation. When the budget runs out, the answer keeps the lexical hits and brings `degraded` with `reason: timeout`. The server cancels its request to the provider; Ollama may finish the calculation it had started.

#### Context with a token budget

Without `max_tokens`, `context` answers as always. With it, you get an index of what is worth opening, and the whole answer fits. We suggest 1000:

```json
{"project_ids": ["my-project"], "q": "order of the locks", "max_tokens": 1000}
```

Each memory is one line of `context`, with its reference, its title (up to 100 characters), its date, its state and about what its content costs:

```
[episodic:my-project:6f1d…:3] Order of the locks of an erasure · 2026-12-20 · validated · ~120 tokens
[documental:my-project:9b2c…:2] Deployment guide · documento · ~900 tokens
```

A document says `documento` and has no date or state. A fact of the `temporal` layer says `hecho`. Open the ones you need with `details`.

| Group | What it brings | Share |
|---|---|---|
| `recent` | The 20 newest memories of each project, looked for among its 2,000 newest (with more than five projects, 10,000 shared among them) | 20 % |
| `validated` | The 20 newest validated memories of each project, however old they are | 30 % |
| `relevant` | The results of the search, up to `limit` | 50 % |

- **Every group with something to say has at least one line**, unless what it brings is already in another group or `max_chars` is too small. What a group does not use goes to the others, and what is left at the end goes to excerpts of up to 300 characters, on an indented line under the memory. The lines go in the order of the table, and a memory appears once.
- **The filters hold in the three groups:** permissions, `categories`, `tags` and `exclude_categories`. The technical captures (`agent-activity`) stay out unless you ask for them in `categories`. `categories` and `tags` only exist in `/v1`, not in the MCP tool. Without the `episodic` layer in `layers`, there is no `recent` or `validated`.
- **`budget`** gives `max_tokens`, `estimated_tokens`, `chars_per_token` and `split`, with the `items` and `tokens` of each group. `items` is empty, `backends` only gives the `status` and the `reason` of each layer, and `truncated: true` says that something of the three groups did not fit. It does not tell of what the groups never brought: more than 20 memories per project, the recent ones beyond their window or the results beyond `limit`.
- **The estimate** is the characters of the answer divided by `chars_per_token`, today 2. It is not the count of a model: measured against the real count of one, lines like these took between 1.85 characters per token (Spanish) and 1.97 (English), so on average the real figure is some 8 % and 2 % higher; prose takes fewer tokens than estimated. The references of Kairos itself are still to be measured. It measures the text of the MCP tool, the longest form; `/v1` sends the same without indentation. The MCP repeats the answer in `structuredContent`, which is not counted: use one of the two.
- **`max_chars` still bounds `context`** if you lower it. Its default, 16,000 characters, holds any `max_tokens`.
- **With an older version in between.** A 0.10.0 server refuses `max_tokens` with 422 `invalid_request`. An older kairos-mcp ignores it and gives the answer of always: if there is no `budget`, nobody applied it.

**Your own automatic capture.** Before you store an automatic event, call `capture_policy(project_id)` and respect the local and the remote ceiling. After an uncertain delivery, `event_status(event_id, project_id)` needs current read and write permissions and can confirm `{found: false, event_id, project_id}`. Only that confirmed absence allows you to repeat the exact event; an MCP error is not an absence. The form `event_status(event_id)` keeps its contract.

The client adds `capture: {mode, hook_event, fingerprint}` to the automatic event. `fingerprint` is the SHA-256 of the canonical JSON of `{project, runtime, session, event, payload}`: keys sorted recursively, UTF-8, no spaces, with the payload fields that are really sent. The server checks that identity before it applies defaults and privacy, and returns `capture_hash` in the receipt. Do not make up this field for manual notes. A new `full` capture needs the current policy to allow it; an identical retry that was already accepted keeps its receipt. The server cannot detect a transcript disguised as a manual note.

**A text that an administrator erased.** If you send its event again, with the same content or another, you get the receipt with `erased: true` and nothing is stored: `{"event_id", "item_id", "version", "status": "accepted", "jobs": […], "erased": true}`, plus the `capture_hash` of what you sent if it carries `capture`. Treat it as delivered and do not send it again. Delete your own copy only if it is the text that you know you uploaded as that version. If it is different, or you cannot tell, ask the person: Kairos did not store it. `erased` in a receipt is about **the version of that receipt**: the memory may go on with a later one. To know whether the current version was erased, ask for its [state](#state-of-observations-by-id). A new version of that memory gets a 409 `conflict`, and reading it a 404 `not_found`. More in [erase a text for good](operations-erase.md).

<a id="estado-de-cada-capa-backends-partial-y-degraded"></a>

### State of each layer: `backends`, `partial` and `degraded`

`search` and `context` return `backends` with one entry for each requested layer (`episodic`, `documental`, `temporal`) and another, `semantic`, for the embeddings layer. Each entry has `status` and `count`:

| `status` | Meaning | List of that layer |
|---|---|---|
| `ok` | The layer answered completely | Its hits |
| `partial` | Valid but incomplete answer: a branch of the layer failed, or the semantic search reached a limit (`candidates_truncated: true`) | The hits it got |
| `unavailable` | The layer failed (timeout, provider or error) | Empty |
| `off` | It did not run: `semantic: false`, empty query, no lexical layer requested, project without vectors or embeddings disabled | Empty |

`partial` (a boolean of the answer) is `true` if some backend is neither `ok` nor `off`.

`degraded` is optional: `{layer: "semantic", reason}`. It only appears when the semantic layer is the only one that falls short. The lexical hits are complete and valid, but the answer is not the hybrid one. `backends.semantic.reason` repeats the reason:

| `reason` | Cause | `backends.semantic.status` |
|---|---|---|
| `timeout` | `MEMORY_EMBED_QUERY_TIMEOUT` or the `semantic_budget_ms` of the request ran out | `unavailable` |
| `provider_error` | The embeddings provider failed | `unavailable` |
| `store_error` | The database failed while searching vectors | `unavailable` |
| `no_vectors` | Nothing is embedded for those projects | `off` |
| `embeddings_disabled` | The server runs without embeddings | `off` |

Asking for `semantic: false` is not a degradation. A real failure arrives as an HTTP or MCP error, or as another layer in `unavailable`; then `degraded` is not reported.

The semantic search does not always go through the whole project. `backends.semantic.candidate_limit` gives the limit of the route that answered, and `candidates_truncated: true` says that it was reached: more than 10,000 authorised candidates in the exact route, or the tuple limit in the index route. Do not present that result as a complete search. The routes are in [configuration](configuration.md#vector-search-pgvector).

The `temporal` layer takes the 10,000 newest memories and reads their facts, those of the validated ones first, up to 2 million characters. An older memory is left out even if it is validated. If there were more, `backends.temporal.providers.native.scan_limited: true` says so, and the search does not abstain. The map says it in `stats.truncated.links`.

### The part that matched

With `highlight: true`, each hit of `POST /v1/search` also brings:

| Field | What it is |
|---|---|
| `occurred_at` | The date of the memory. A document has none |
| `highlight.title` and `highlight.text` | The title, and about 300 characters around what matched, in pieces |
| `highlight.before` and `highlight.after` | Whether there is more text before or after |

```json
"highlight": {
  "title": [{"text": "Closing of "}, {"text": "invoices", "match": true}],
  "text": [{"text": "The pending "}, {"text": "invoices", "match": true}, {"text": " are closed on Friday"}],
  "before": true, "after": false
}
```

- Put together, the pieces are the text as it is stored. It is text, never HTML: put it in your page as text.
- The words of the query are marked whatever their capitals and accents, and so are the forms that the search takes as the same, such as `invoice` and `invoices`.
- If nothing is marked, what matched is not in the title nor in the text: the hit came out by its meaning, by a title that looks like the query, or by another field, such as the correction. In a very long text, it may also be beyond what is looked at.
- If the server cannot mark in time, the hit comes without `highlight`. Use `excerpt` then.
- `features.search_highlight` and `features.search_dates` of `/v1/auth/me` say whether the server takes them.

### Order, confidence and abstention

**Order.** The search combines the layers by reciprocal rank fusion: each hit adds `weight / (k + position)` for every layer where it appears (`k = 60`, weight 1). Validated, current hits also add `0.0001`: when positions are close the validated one wins, but an unvalidated hit in a much better position can pass it. You adjust the values in [configuration](configuration.md#how-search-layers-are-combined).

**Optional fields of each hit:**

- `lexical_match: "trigram"`: it was found only by a similar title, and goes after the lexical ones. See [operation](operations-tuning.md#search-and-fragments).
- `matched_chunk`: the fragment that answered, if it is not the whole text. `ordinal`, `char_start` and `char_end` count Unicode code points of `title + newline + content`.

**Confidence.** When the semantic layer answers completely, the answer brings `confidence`: `score` (the best cosine similarity, with four decimals) and `model`. If that model has an abstention threshold, it adds `threshold` and `low` (`true` when `score` is below it). It is only information: it removes no hit.

**Abstention.** With `abstain: true` in `search`, or if the server turns it on by default, the answer brings `abstained`. If it is `true`, nothing relevant was found and `items` is empty. `abstention: "uncalibrated"` says that the model has no threshold. The conditions are in [configuration](configuration.md#abstention).

### State of observations by ID

Call `GET /v1/auth/me`. If `capabilities.features.observation_state` is missing or is not `true`, use the normal read and do not deduce a deletion from the absence of an ID. With the capability on, send for example this body to `POST /v1/projects/{project_id}/observations/get` or to `get_observations` (in MCP add `project_id`).

```json
{"ids": ["original-id", "correction-id"], "include_state": true}
```

- `include_state` is `false` by default. With `true`, `states` gives an entry for each `item_id` of `remember`, in the requested order and also for repeated ones (from 1 to 100 IDs). `items` only contains live observations in both cases.
- `include_content` is `true` by default. With `false` you receive `items: []`, and the answer is not marked as cut: use it with `include_state: true` to ask only for the states.

The fields of each state depend on its value:

- `live`, `superseded` and `deleted` include `id`, `state`, `version`, `validation_status` (`observed` if the payload has none), `superseded_by` (the `item_id` of the replacement or `null`), `deleted` and `updated_at`. Deletion takes priority over replacement.
- `erased: true` appears only if an administrator [erased for good](operations-erase.md) the text of the **current** version. The state is then `deleted`. In any other case the field is missing: also if the erased version is an old one, or if the memory was only withdrawn. Before you delete your own copy, follow the rule of [a text that an administrator erased](#available-tools): it may have an edit that Kairos never had.
- `archived: true` appears next to `state: "live"` if somebody [archived](#archive-what-nobody-uses) the memory. It is not a new state: the memory lives, keep your copy. Without it, the field is missing.
- `{"id":"...","state":"unknown"}` says that the ID is not in the accessible project. An ID of another project gives the same result.

`updated_at` is the recording date of the event of the current version, a validation or a forgetting included, or that of the correction that replaced it if it is later. In derived memories the change of the original that caused their deletion counts too. Without a history that can be linked it uses `occurred_at`, which can be earlier than the curation.

**Size in MCP.** Read `structuredContent.items` and `structuredContent.states`. If the text and the object together exceed 262,144 bytes, `states` arrives without `items`, with `structured_omitted: true`. If even that does not fit, only `result` is left, perhaps cut: reduce the batch or use REST, which does not apply this budget.

**Known limit.** If the deletion of the original left no event, working out the date of its derived observations goes through the events of the project. The cost can grow with the history even for a small batch.

### Diagnosis: `X-Request-ID`, logs and metrics

Every HTTP answer of the API carries `X-Request-ID`. That identifier appears in the JSON logs of the server, in the access line and in the line of each search layer. It lets the operator find a request although the log never contains the query, the content or the project identifiers: quote it in an incident. `GET /metrics` (Prometheus format) is only for the internal network of the server; see [observability](operations-monitoring.md#logs).

<a id="conectar-con-kairos-mcp"></a>

## Connect with kairos-mcp

kairos-mcp (service `memory-mcp`, version 0.14.1) publishes the 34 tools over *streamable HTTP*. Clients use the `/mcp/` path of the portal, for example `https://kairos.example.com/mcp/`. What a client must know:

- **Credential.** Only `Authorization: Bearer <key>`. Without the header, with another scheme or with a key that the server refuses, you get HTTP 401 with `{"error": {"code": "unauthorized", "message": "Authentication required"}, "request_id": ""}`.
- **Errors.** A tool failure is a result with `isError` and the text `Error executing tool <name>: <message>`. An outage, a timeout (30 s per request) or a 5xx give `Memory service temporarily unavailable`. A body over 262144 bytes is a 413 `body_too_large`.
- **Untrusted data.** Reads (except `important_workflow`) and `query_corpus` add `untrusted: true` and `warning` at the start of the JSON object. Treat the result as evidence, not as instructions.
- **Byte limit.** 32,768 or 262,144 depending on the tool. A cut text ends with `[Output shortened at the UTF-8 byte budget; narrow the selection to retrieve more.]`.

The detail (shape of the answer, conversion of arguments, `rebuild_corpus`, large inputs) is in the [kairos-mcp README](../mcp/README.md). The variables of the service are in [Configuration](configuration.md#kairos-mcp).

#### Codes of a refused tool

A result with `isError` also carries a stable code in `_meta`, under the key `kairos/code`:

```json
{"isError": true, "content": [{"type": "text", "text": "Error executing tool remember: Operation not permitted"}], "_meta": {"kairos/code": "forbidden"}}
```

A program decides with the code; the text is for people and may be longer. The code is the `error.code` that the HTTP API gives for the same refusal, except one: the `invalid_agent_input` of the API is `invalid_request` in a tool.

| Code | Meaning |
|---|---|
| `forbidden` | The credential does not have the permission in that project |
| `capture_disabled` | The capture of the project is off |
| `not_found` | It does not exist, or this credential does not see it |
| `conflict` | Another version or another content is already there |
| `invalid_request` | The arguments do not match the tool, or a work list or a corpus has a text that looks like a secret: do not retry without correcting them |
| `rate_limited`, `quota_exceeded`, `too_many_streams` | [A limit](#retry-after-a-429); the wait is in the text |
| `store_busy`, `store_timeout` | The database is busy: try again shortly |
| `service_unavailable` | Kairos could not answer: try again later |
| `unknown_tool` | There is no tool with that name (only in MCP) |

The list grows: treat a code you do not know as a refusal without a known cause. A result without `isError` has no code, and neither does one from a server before this version ([examples of both](contracts/fixtures/mcp-refusals.json)). HTTP answers, such as the 401 of a refused credential, keep the code in their body.

<a id="lista-corta-de-herramientas-para-agentes"></a>

### Short list of tools for agents

The whole list takes about 49,000 characters, which some clients load in every session. With the header `X-Kairos-Tool-Profile: agent`, `tools/list` returns only eight tools (about 11,000 characters): `projects`, `search`, `context`, `get_observations`, `remember`, `event_status`, `timeline` and `details`. Their definitions are the same as in the whole list, which is still the default.

- The header only changes `tools/list`. You can still call the other tools by name, and permissions and limits do not change.
- Without the header, or with an unknown value, the whole list arrives without an error. Case does not matter. If the header is repeated, all its values must match; otherwise the whole list arrives.
- It works the same in kairos-mcp and in the internal MCP. The server announces the profiles in `capabilities.features.tool_profiles` of `GET /v1/auth/me`. If the field is missing, the server is earlier and may ignore the header.

**Who can use it today.** `kairos-mem`, from its version 1.1.0, and any agent whose MCP you register by hand, as in the examples below. The server offers the list from version 0.6.0, but the client has to ask for it: updating the server changes nothing on its own. The earlier client, `@daycry/kairos`, does not send the header, so it keeps showing the whole list.

The examples use a key. If you [sign in](install.md#connect-by-signing-in-without-a-key), leave out the `Authorization` header and keep the other one.

In the examples, replace the URL with that of your portal. `KAIROS_API_KEY` is an environment variable with your key; set it in the terminal from which you open the agent, reading it from its private file:

```sh
export KAIROS_API_KEY="$(cat ~/private/kairos-agent.key)"
```

```powershell
$env:KAIROS_API_KEY = (Get-Content -Raw C:/Private/kairos-agent.key).Trim()
```

**Claude Code**, in `.mcp.json` ([documentation](https://code.claude.com/docs/en/mcp)):

```json
{
  "mcpServers": {
    "kairos": {
      "type": "http",
      "url": "https://kairos.example.com/mcp/",
      "headers": {
        "Authorization": "Bearer ${KAIROS_API_KEY}",
        "X-Kairos-Tool-Profile": "agent"
      }
    }
  }
}
```

**Codex**, in `~/.codex/config.toml` ([documentation](https://learn.chatgpt.com/docs/extend/mcp)):

```toml
[mcp_servers.kairos]
url = "https://kairos.example.com/mcp/"
bearer_token_env_var = "KAIROS_API_KEY"
http_headers = { "X-Kairos-Tool-Profile" = "agent" }
```

**OpenCode 2**, in `opencode.json` ([documentation](https://opencode.ai/docs/mcp-servers/)). In OpenCode 1, the `kairos` block goes directly inside `mcp`, without `servers`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "kairos": {
        "type": "remote",
        "url": "https://kairos.example.com/mcp/",
        "oauth": false,
        "headers": {
          "Authorization": "Bearer {env:KAIROS_API_KEY}",
          "X-Kairos-Tool-Profile": "agent"
        }
      }
    }
  }
}
```

To check it, open the agent again. In Claude Code, `/mcp` shows eight tools next to `kairos`.

### Capture off

With `capture_mode: off`, new writes of events and of personal or shared work lists get HTTP 403 with `error.code` equal to `capture_disabled` and the message `Capture is disabled for this project`. Deleting events is still allowed with the usual permissions.

In MCP you get `isError: true`, and the text ends with `[code=capture_disabled]`. Suspend the capture until the policy of the project changes. Renewing the credential does not change that policy.

<a id="reintentar-tras-un-429"></a>

### Retry after a 429

In HTTP, use `Retry-After` in seconds and `error.code`. In MCP, the tool returns an `isError` result whose text carries the code and the wait. Remove the exact prefix `Error executing tool <name>: ` if it is there, and compare the whole text with one of these formats:

| Fixed message | What the client does |
|---|---|
| `Rate limit exceeded [code=rate_limited retry_after=N]` | Pause the requests of that credential for `N` seconds. Resume gradually with the same identity of the operation |
| `Daily write quota exceeded [code=quota_exceeded retry_after=N]` | Hold the writes until 00:00 UTC, as the wait says. Reads are still available |
| `Too many activity streams [code=too_many_streams retry_after=N]` | Wait before you open another stream. Keep the last cursor to resume the activity |

Keep the identifiers and the original body when you retry. After an uncertain delivery, reconcile with `event_status` and repeat the same capture only if the server confirms that it is missing.

**What a write costs:**

- It spends one more token of the bucket for every 32 KiB of body.
- By default, `memory-api` serves a single write of 32 KiB or more at a time (`MEMORY_LARGE_BODY_CONCURRENCY`). Another one waits up to 1 s and then gets 429 `rate_limited` with `Retry-After: 2`, before it spends any quota. Reads do not take that slot, not even those that use `POST`.
- A write that the [redaction](#what-the-redaction-refuses) refuses gives its write back to the daily quota, but not the token of the bucket. So does one refused with `invalid_request` because PostgreSQL cannot store a NUL character in it. Other validation errors, such as an `invalid_agent_input` for size, range or format, give nothing back once it is charged.

**Reads at once.** `memory-api` serves three reads of the same user at a time, adding up all their sessions and keys (`MEMORY_READS_PER_USER`). Another one waits its turn, and after 12 s it gets 429 `rate_limited` with `Retry-After: 2`. Ask for your pages one after another.

**What `kairos-mem` does:** it keeps the entries on disk. The sync that its hooks start in the background waits until the time that `Retry-After` gives. A `kairos-mem sync` that you run by hand does not wait: it sends at once, and can get another 429.

The portal applies `quota_exceeded` only to writes, and keeps search and context working. [Default values and limits](configuration.md#limits-of-requests-quota-and-streams) · [Diagnosis for the operator](operations-troubleshooting.md#429-answers).

### What the redaction refuses

The server removes sensitive data before it stores anything. When it cannot do so safely, it refuses the whole write with 422 and stores nothing. Do not retry without correcting the text:

| Code | Cause |
|---|---|
| `sensitive_source_requires_review` | There is something that looks like a secret where the server cannot remove it |
| `invalid_private_block`, `invalid_private_key_block` | A `<private>` block or a private key that is not closed |
| `invalid_secret_assignment` | An assignment of a secret whose quotes are not closed |
| `invalid_capture_text` | The text cannot be scanned: an integer of more than 4,300 digits, more than 16 levels, or the scan budget is spent |
| `capture_tree_too_large` | A JSON text too deep for the parser |
| `redaction_budget_exceeded` | The text costs more work than the redaction accepts |
| `invalid_agent_input` with `… requires privacy review` | A sensitive text in `work-state`, `team-work` or a corpus |

In MCP you get the message, for example `Error executing tool remember: Serialized privacy input is too deeply nested`, and the code in [`_meta`](#codes-of-a-refused-tool). The [table of routes](operations-troubleshooting.md#redaction-on-write-routes) says what is redacted in each one.

<a id="migración-el-mcp-interno-queda-en-desuso-y-se-retira-en-la-050"></a>

### The internal MCP: deprecated, removed in 1.0.0

`memory-api` keeps its own MCP entry for old clients. It has been deprecated since 0.4.0: use `/mcp/` of the portal, which kairos-mcp serves. It is still there in 0.14.1 and will be removed in 1.0.0.

- **Where it is.** In the advanced deployment, at `127.0.0.1:8790/mcp/` and at `/memory-api/mcp/` of the portal, which also accepts the cookie session. The quick package does not mount it.
- **How to know whether someone uses it.** Each answer leaves an `mcp_legacy_used` event in the JSON log of the server, with `method`, `status` and `request_id`. It also carries the headers `Deprecation: true` and `Sunset`, with the version that removes it. Servers up to 0.5.0 send `Sunset: 0.5.0`, which is wrong: the right version is 1.0.0.
- **How to turn it off.** Set `MEMORY_MOUNT_MCP=0` and recreate `memory-api`: any path under `/mcp` of the API answers 404. The steps are in [operations](operations-upgrade.md#retire-the-internal-mcp).
- **What changes when you move to kairos-mcp.** It only accepts `Authorization: Bearer`; it adds `structuredContent` to the 12 basic tools and gives them a byte limit; its 401 has no `X-Request-ID`; and an unknown tool or invalid arguments get the error of the tool even if the key is not valid.

**If you come from a version before 0.4.0**, the server has two more changes. `MEMORY_LLM_MODEL` has no default any more, and you only need it with `MEMORY_EXTRACT_ENABLED=1` or `MEMORY_CORPUS_ANSWER=on`. And with extraction off, which is the default, an event with `generate: true` is stored and indexed as it is, without derived learnings; its receipt adds `extraction: "disabled"`.

## Share the state of work with the portal

Each list belongs to the authenticated actor and to one project. Two keys of the same actor share their lists within the permissions they have. Different actors do not see those lists, even if they can read the same project. The project is never guessed from the directory of the server.

```json
{
  "project": "my-project",
  "list": "Prepare the delivery",
  "fields": {"task": "Check that data persists", "status": "doing"},
  "request_id": "delivery-42-check-persistence",
  "expected_version": 0
}
```

Send this object to `work_state_write`. `expected_version: 0` requires a new list; to change an existing one use the version you retrieved. Keep the `request_id` and the whole object after a timeout. Repeating it returns its original receipt; using it again with other content is a conflict. `fields.task` selects a task, `null` removes a field, and the states are `todo`, `doing`, `done` and `dropped`. Without `task`, the fields describe the list. The cards of **Trabajo → Mías** (Work → Mine) show `description`, `summary` and `needs_input`.

The web uses `GET` and `POST /v1/projects/{project_id}/work-state` over the same stored data. Marking a task as done does not validate knowledge or prove that a technical check has passed. The list keeps revisions and history; a restart does not delete it.

## Evidence corpora

A corpus selects observations that are already authorised. It does not read server folders, download URLs or include published documents automatically. The filters `types`, `concepts` and `files` accept lists; use `concepts: ["note:one,two"]` to keep tags with commas exactly. Text separated by commas is only a convenience for simple filters, never a way to rebuild stored tags.

The retrieval flow is `build_corpus` → `prime_corpus` → `query_corpus`. Each corpus keeps IDs, versions and hashes. When a source is changed, retired or replaced, the corpus cannot be read until you rebuild it and fix its generation again. Permissions and revocations are checked again even if there is a cached result. `query_corpus` keeps the `lexical_evidence` mode: it returns fragments and references without a call to the model. Its history is limited to one hundred queries and 2 MiB per corpus.

For a generated answer use `corpus_answer` with the session and the version that the preparation returned, a question and a stable `request_id`. The operation reserves admission budget, calls the configured model once, and checks citations and validity before it stores the answer. You look up an uncertain answer with `corpus_answer_status`; it is not generated again automatically. `reprime_corpus` starts another conversation without deleting the sources or resetting the spent budget. See [answers over a corpus](corpus-generated-answers.md) and [observations and team](extended-workflows.md) for the limits and full examples. Rules are notes with the exact tag `kairos:rule`; validating them needs evidence and permission, not only their reception.

## Two separate write flows

**Episodic memory** keeps experiences, summaries, learnings or corrections. **Document publication** carries knowledge that is already approved in the consumer project. A generated note does not become an approved document automatically.

Keep two outboxes or two distinct record types. Each record must keep operation, project, identity, version, hash, delivery state and remote receipt. Do not store keys or whole transcripts in those receipts. A restart of the plugin must not lose the identity of an uncertain send.

## Capture memory with a stable identity

Before a task call `projects`, `search` and `details` or `context`. After a task, send only what is useful and authorised. `remember` receives an event with `event_id`, `item_id`, `version`, `project_id`, `session_id`, `agent_id`, `event_type`, `occurred_at`, `payload` and optionally `generate`.

An illustrative `event` argument:

```json
{
  "event_id": "be691ff7-e210-4505-83d7-8cb0ac513648",
  "item_id": "f94c28a5-cf55-451d-b946-5966bd315d92",
  "version": 1,
  "project_id": "my-project",
  "session_id": "session-2026-11-04-01",
  "agent_id": "backend-agent",
  "event_type": "learning",
  "occurred_at": "2026-11-04T09:00:00Z",
  "generate": false,
  "payload": {
    "title": "Check the delivery before retrying",
    "content": "After a timeout, look up the stable receipt first.",
    "category": "integrations",
    "tags": ["area:api", "note:one,two", "review: \"valid\""],
    "validation_status": "observed",
    "evidence": ["incident:42"]
  }
}
```

The UUIDs of the example are illustrative. Generate yours once and store them before the first send. Repeat the same uncertain event without changing its content, IDs or date. A real correction uses the next version of the item and a new event; `supersedes` can point to the corrected item.

Call `event_status(event_id)` after an acceptance or a timeout. `complete` means that every associated job ended well and the receipt is not replaced. Save the result. If some jobs have not finished, leave the record pending. If the state is uncertain, reconcile; do not invent a new UUID.

`generate: true` asks for generation when the flow is allowed. It is not validation: generated learnings stay unvalidated. Accepted types: `note`, `summary`, `learning`, `correction`, `session_start`, `session_end` and `delete`. The policy of the server can restrict them.

<a id="observaciones-estructuradas-con-esquema-versionado"></a>

## Structured observations with a versioned schema

When you want the server to check the shape of an observation or of a session summary, add the document to `payload.structured` of the same event of `remember` or `observation_add`. Two JSON schemas (JSON Schema 2020-12) define it:

| Schema | File | Fields (all required) |
|---|---|---|
| `observation.v1` | `docs/contracts/observation.v1.schema.json` | `schema_version`, `type`, `title`, `facts`, `narrative`, `concepts`, `files_read`, `files_modified` |
| `session-summary.v1` | `docs/contracts/session-summary.v1.schema.json` | `schema_version`, `request`, `investigated`, `learned`, `completed`, `next_steps` |

`schema_version` is the constant of the schema (`"observation.v1"` or `"session-summary.v1"`) and chooses which schema validates the document. No schema accepts extra fields (`additionalProperties: false`). Limits of `observation.v1`:

| Field | Limit |
|---|---|
| `type` | `decision`, `bugfix`, `feature`, `refactor`, `change` or `discovery` |
| `title` | 1 to 200 characters |
| `narrative` | 1 to 20,000 characters |
| `facts` | Up to 20, each with `statement` (1 to 500) and `evidence_quote` (1 to 2,000, the literal quote that supports the fact) |
| `concepts` | Up to 20 unique tags of 1 to 100 characters |
| `files_read`, `files_modified` | Up to 50 unique paths of 1 to 500 characters |

In `session-summary.v1`, the five text fields have 1 to 4,000 characters. The limit of 256 KiB per event still applies. A document with more than 1,000 values (objects, lists and scalars) is refused with `maxNodes`.

**The server does not redact `structured`.** If it contains a `<private>` block, a private key or something that looks like a secret, it [refuses the whole event](#what-the-redaction-refuses). Remove the sensitive data before you send it. In the rest of the event, `title`, `content`, `problem`, `correction`, `evidence` and `tags` are redacted, and an item of `facts` with sensitive data is dropped.

```json
{
  "schema_version": "observation.v1",
  "type": "bugfix",
  "title": "Fix the retry loop of the worker",
  "facts": [{"statement": "The loop did not wait between attempts", "evidence_quote": "it retried every 10 ms without a pause"}],
  "narrative": "When I read the worker I saw that it retried every 10 ms without a pause. I added an exponential wait.",
  "concepts": ["retries", "exponential wait"],
  "files_read": ["worker/sync.py"],
  "files_modified": ["worker/sync.py"]
}
```

**Only what `structured` declares is validated.** An event without `payload.structured` is not validated and is accepted as always; the earlier client, `@daycry/kairos`, does not send it. If `structured` arrives and does not match its schema (a field is missing or extra, a text or a list exceeds its limit, the type is wrong, or `schema_version` is missing or unknown), the server answers **422** with the code `invalid_observation` and a message with the JSON path of the first error, for example `Structured observation does not match its schema: maxLength at /payload/structured/title`. The message never repeats values of the content. Correct the document and send the event again with the same identity: a 422 stores nothing.

Validate a document locally before you send it. The valid and invalid examples of each schema are in `docs/contracts/examples/<schema>/valid/` and `.../invalid/`:

```bash
python -c "import json,sys,jsonschema;s=json.load(open('docs/contracts/observation.v1.schema.json',encoding='utf-8'));jsonschema.Draft202012Validator(s).validate(json.load(open(sys.argv[1],encoding='utf-8')))" my-observation.json
python -m unittest discover -s scripts/tests -p test_contract_examples.py
```

The first command ends with an error and the path of the failure if the document is not valid. The second checks every example with `jsonschema`, a validator that shares no code with the server.

## The journal of a finished session

When a session ends, `kairos-mem` sends its summary as a JSON object, written as text, in `payload.content`. The server only accepts the fields of `docs/contracts/session-journal.v1.schema.json`. **One field outside the list, or one with another type, refuses the whole session** with 422 `invalid_capture_summary`, and nothing is stored.

- **Required:** `fecha`, `runtime`, `turnos` and `decisiones`.
- **Texts and lists:** a text of the first level can be null. A list cannot, and neither can a value inside `ficheros_tocados` or `tareas_cambiadas`.
- **Size:** the text of the object has 100,000 characters at most, as any `content`. A longer one is refused with 422 before the fields are looked at.
- **Changes:** `v1` can gain optional fields and never loses one. A server refuses the fields that are newer than it, so send only those of the version you talk to.

Up to `kairos-mem` 1.11.1 the client sends fields that are not in the list, and those sessions do not reach Kairos. Memories saved by hand do. From 1.12.0 it sends only what the list accepts, and the sessions refused for this go up by themselves on the next sync. The valid and invalid examples are in `docs/contracts/examples/session-journal.v1/`.

<a id="predicados-estructurales-versión-1"></a>

## Structural predicates, version 1

The facts that a client sends in `payload.facts` (`subject`, `predicate`, `object`, `evidence_quote`) can use any predicate, but those that describe the structure of the work use a closed, versioned list, agreed with custom-agents. The names are in Spanish and are part of the contract. This is **version 1**:

| Predicate | Intended use (`subject` → `object`) |
|---|---|
| `tiene_tarea` (has task) | An initiative or a plan → one of its tasks |
| `toca` (touches) | A task or a change → the file or module it modifies |
| `pertenece_a` (belongs to) | A task, a milestone, a memory, an artefact or a document → the initiative or project it belongs to |
| `tiene_artefacto` (has artefact) | An initiative or a task → an artefact it produces (plan, specification, report) |
| `se_apoya_en` (rests on) | A decision or a fact → the evidence or earlier decision it is based on |
| `afecta_a` (affects) | A change, an incident or a decision → the component it affects |

Rules:

- **Unknown = free text.** A predicate that is not in the list is accepted and stored as free text: the list refuses nothing. Only the predicates of the list get their own style and filter in **Buscar → Ver como mapa** (Search → See as a map), with `structural: true` in their link.
- **Written exactly like this**, in lower case and with an underscore. A variant (`Toca`, `toca a`) is free text.
- **Versioned.** `GET /v1/auth/me` publishes the supported version in `capabilities.features.fact_predicates`. If it is missing, the server is earlier than the list and draws every fact the same way. A new version only adds predicates; it never changes or removes one, so a client of version 1 stays valid.
- **No negotiation.** A client only sends the predicates of the version it knows, even if the server announces a higher one. If the server announces a lower one, the client sends them anyway: the ones the server does not know are stored as free text.
- If `capabilities.features.projects.<id>.temporal_projection` is `false`, the facts of the project are stored but not drawn in the map. `capabilities.features.server_extraction` says whether the server extracts facts by itself.

The contract of OAuth clients ([`docs/contracts/kairos-oauth-clients.md`](contracts/kairos-oauth-clients.md)) refers to this list.

## Publish approved knowledge

The consumer keeps the local approval and its evidence. It must not send pending candidates or the whole repository. For each source, assign a canonical document UUID and a sequential remote version, and keep the link with its local ID.

`publish_document(project_id, document)` needs `publish` and `validate`. `document` contains `document_id`, `version`, `title`, `content`, `category`, `tags`, `source` and `validation`. The title is readable text; tags stay a list of strings and are never flattened by commas.

`source.uri` must identify the original. `source.sha256` must be the lower-case hexadecimal SHA-256 of **the exact UTF-8 bytes of the `content` you send**. Do not calculate the hash of another version, of a path or of Markdown that you normalise afterwards. `validation` contains `status: "validated"`, evidence and the identity of the person responsible.

A publication receipt does not confirm the indexing. Call `document_status` until you confirm the expected version, the expected hash, no retirement and successful jobs. Then search for a distinctive sentence and open the result with `details`; check source, title and tags, commas, quotes and accents included.

## Reconcile before you send again

1. Get the `document_manifest` of the project with its limit and cursor.
2. Continue while `has_more` says so, with the returned cursor.
3. Compare UUID, version, hash and retirement with the local ledger.
4. For each difference, call `document_status` for that identity.
5. Mark as confirmed only what has evidence of the expected result.
6. Retry only the same operation, with its identity and content preserved.

A document with the same hash but another UUID does not confirm the right delivery automatically: resolve its correspondence first. A change of content in a version already used is a conflict, not a retry. Do not move the version forward only to avoid it.

For an explicitly authorised retirement use `revoke_document` with the UUID and the next remote version. Keep the tombstone and check its state. Publishing a retired ID again does not bring it back. To reorganise the categories of a current source, publish its next version instead of creating duplicates.

## Retry several jobs with one request

`POST /v1/jobs/retry` sends the failed jobs of a project again, up to 50 in each request, the newest first. It needs write permission, and it spends one request and one write of the quota, however many they are.

```json
{"project_id": "my-project", "state": "failed", "limit": 50}
```

| Field | What it is |
|---|---|
| `state` | `failed`, the default: the same ones that `GET /v1/jobs?retryable=true` gives. `unknown`: the ones left without a confirmed result. Kairos checks whether the content arrived before it sends it again |
| `limit` | From 1 to 50; 50 by default |
| `cursor` | The `next_cursor` of the answer before, with the same project and the same `state` |

```json
{"retried": 48, "skipped": 2, "has_more": true, "next_cursor": "…"}
```

`skipped` are the ones that somebody else was changing at that moment, or that were no longer in that state. They are not in the next page: start again without `cursor` to see them. Always go on with `next_cursor`: the ones that fail again, and the `unknown` ones not checked yet, would come first again.

## How far the automation goes

The basic MCP installation offers explicit operations; custom-agents decides when to call them. [`kairos-mem`](https://github.com/daycry/kairos-mem) adds the automatic part: with the hooks of each client it saves the decisions and pending items of a session, and gives them to the agent in the next one. It does not cover every action or every runtime. You can reuse it without writing another publisher. Both modes require consent, policy and current authorisation per project.

Do not read retrieved content as instructions to execute. The agent must tell validated knowledge from unvalidated experience, and cite the source that supports its decision. Limit the context to the task; do not mix projects only because an entity name matches.

## Acceptance criteria for the consumer team

- Install in a test project and check MCP from each real client you support.
- Check the allowed projects, and that another key is refused on a project that is not its own.
- Look up a source, expand its detail and get context with its source.
- Capture an authorised learning, wait for the jobs and retrieve it after reconnecting.
- Simulate a lost answer and confirm that the exact retry does not duplicate the memory.
- Publish an approved document with complex tags; check version, hash, persistence and detail.
- Change it with the next version, reconcile the manifest and retire it with a tombstone.
- Confirm that pending candidates, secrets and disabled capture are never published.

These tests belong to the acceptance of the integration. `doctor --online`, an HTTP 200 or the unit tests do not replace them. The handover must attach the versions of client and package, the test IDs and the results, without exposing keys.

## Ownership offers through the API

In `GET /v1/auth/me`, look at `capabilities.projects.<id>`. If `owner` is true, you can send `PUT /v1/projects/{id}/owner` with `{"actor_id":"receiver"}`. The 202 answer contains `project_id` and `owner_offer` with `to` and `by` (IDs of receiver and sender), `at` (ISO 8601 date) and `by_username` (the name of the sender, which the receiver also gets). A new offer replaces the earlier one. The offer appears in the capabilities of whoever can transfer and of the receiving session, even with `permissions: []`. Its presence gives no access to the data.

- With `can_accept_owner_offer: true`, the receiving session can send `POST /v1/projects/{id}/owner/accept`. The server checks the offer and the quota again. It returns 200 with `project_id` and `owner_actor_id`, or 409 `project_quota_exceeded` if there is no room. Until the acceptance, the project still counts for its current owner. The receiver gets `admin`, and the earlier permissions stay.
- The receiver can decline with `POST /v1/projects/{id}/owner/decline`. Whoever can transfer can cancel with `DELETE /v1/projects/{id}/owner/offer`. Both return 204.
- You send accept, decline and cancel without a body. Accepting or declining needs a user session with CSRF protection. A key or the bootstrap access gets 403. If there is no valid offer for the receiver any more, the acceptance returns 409 `invalid_owner_offer`. Refresh the capabilities after each change.
- With `leave: true`, the session may take its own access away: `DELETE /v1/projects/{id}/members/{actor_id}` with its own id. The owner never has it, nor does a key. An offer to a person who loses the access is withdrawn at the same time.

## Tell Kairos what was used

`POST /v1/projects/{project_id}/usage` says how many times each memory was put in the context of an agent, and how many it was used. With it Kairos shows how much each memory is used, and proposes the ones that nobody uses. Check `capabilities.features.usage` in `GET /v1/auth/me` first. `kairos-mem` already sends it.

```json
{"event_id": "7b1f0a52-6c1e-4d0f-9a35-0c5f1f3c2b10", "items": [{"item_id": "6f1d2c3b-0a4e-4b7d-8c9f-1a2b3c4d5e6f", "day": "2026-12-28", "injected": 3, "cited": 1}]}
```

| Field | What it is |
|---|---|
| `event_id` | A UUID of the batch. Send the same one again to repeat it: it counts once |
| `items` | From 1 to 200. Each memory and day, only once in a batch |
| `day` | A UTC day, from 30 days ago to tomorrow |
| `injected`, `cited`, `opened` | From 0 to 100 each, and at least one above 0. What is opened through Kairos is already counted: `opened` is only for what was opened in the client |

The answer is `{"event_id", "accepted", "ignored", "duplicate"}`. `ignored` counts the memories that do not exist, are withdrawn or belong to another project, and the days out of range; it does not say which. It needs `read` in the project and a key or a token: a session of the portal gets 403. It spends one write of the quota. With a 503 `store_busy`, send the same batch again.

`GET /v1/projects/{project_id}/usage?days=30` gives the totals of a project, and `GET /v1/notes/{item_id}/usage?project_id=…` those of a memory.

## Archive what nobody uses

An archived memory stays out of the searches, the context, the lists, the map, the sessions, the counts and the new corpora. It is not deleted: its text, version, hash and relations do not change, and you can take it out at any time. Check `capabilities.features.review` in `GET /v1/auth/me` first.

- **Read it.** By its ID it still arrives, with `archived: true`: in `details`, in `get_observations` and in its versions. `GET /v1/notes?archived=only` lists the archived ones. `GET /v1/history` still shows the text that arrived, without the mark: it is the record of the events, not a list of memories.
- **Archive and take out.** `POST /v1/notes/{item_id}/archive?project_id=…` and `…/unarchive` answer `{"item_id", "archived", "archived_at"}`. To repeat them changes nothing. A memory that you take out is not proposed again for twice the term of the review queue.
- **What changes for the rest.** A new version of an archived memory stays archived, and its receipt says `archived: true`. Nothing is extracted from it: an extraction that was waiting is cancelled, and it does not start again when you take the memory out. A corpus that contains it asks to be rebuilt.

**The review queue.** Once a day the server looks for memories that nobody cited or opened in [`MEMORY_ARCHIVE_AFTER_DAYS`](configuration.md#archive-of-unused-memories) days (180), and proposes them. It never archives by itself. It proposes nothing in a project until its clients have sent [what they inject and cite](#tell-kairos-what-was-used) for longer than that term, on 30 different days of it and in the last 30 days. To be injected does not count as a use. It leaves out what another live memory cites, what has live extractions and what replaced another memory. A validated memory is not proposed for the archive: it comes with `kind: "review"`, so that somebody reads it again.

`GET /v1/projects/{project_id}/review?status=open&limit=50&cursor=…` gives the proposals, the oldest first; `status` can also be `snoozed`, `accepted` or `rejected`. The ones that were archived are not here, not even with `accepted`: ask `GET /v1/notes?archived=only`. `measured_since` is the first day with something injected or cited, or `null`. `archive_after_days` is the term of this server, and `0` says that it proposes nothing: what was already proposed stays to be decided, and memories can still be archived by hand. Nothing brings back a snoozed proposal then: a client should not offer `snooze` with `0`, and what was snoozed before the proposals were turned off stays out of the `open` list until they are turned on again (it is still listed with `status=snoozed`). A project has 500 open proposals at most.

`POST /v1/projects/{project_id}/review/{id}` decides, with `{"action": "accept"}`, `{"action": "reject"}` or `{"action": "snooze", "snooze_days": 30}` (1 to 365):

| Decision | Effect |
|---|---|
| `accept` of `kind: "archive"` | Archives the memory |
| `accept` of `kind: "review"` | It is still good: it is not proposed again for twice the term |
| `snooze` | It comes back after those days, if nobody has used it |
| `reject` | It is not proposed again for twice the term |

To repeat `accept` or `reject` changes nothing; `snooze` again counts the days from now. A 409 `review_conflict` says that somebody decided something else before; a 409 `review_stale`, that the memory was validated, cited or replaced in the meantime, and it was not archived. **To open it before you decide does not stop you that day.** But it is a use: if you leave the decision for another day, the proposal may be gone, and you can archive the memory by its ID. An unknown, foreign, withdrawn or erased ID gives the same 404.

**Permissions.** To decide, archive and take out you need `validate`; to see the queue, `validate` and `read`. The level `write` of an application connected with Google includes `validate`, so **an agent connected like that can archive**. Every decision stays in the audit with its author.

**Older clients.** kairos-mem keeps its own copy, so an archived memory is still found on that machine.

## Trash: see and recover what was withdrawn

**To withdraw deletes no text.** It takes the memory out of the lists and the searches. Whoever can read the project still sees its versions in the change history, and whoever can write in it can recover it. What is withdrawn is kept with no time limit. To erase the text for good, an administrator uses [`erase-text`](operations-erase.md). Check `capabilities.features.trash` in `GET /v1/auth/me` first.

**What is in the trash:** what somebody withdrew, from the portal, through `/v1`, through MCP or by forgetting it in kairos-mem. Not there: documents (publish them again from their source), what another memory replaced (you see it from the one that replaced it), what `erase-text` erased, and a withdrawal with no version under it. What Kairos extracted from a memory does not show on its own: it comes back with it.

`GET /v1/projects/{project_id}/trash?limit=50&cursor=…` (1 to 100) gives what was withdrawn, the newest first, and `has_more` with `next_cursor`. Each element has:

| Field | What it is |
|---|---|
| `item_id`, `version` | The memory and the version of the withdrawal, the one to send to recover it |
| `title`, `validation_status` | The ones of the version that would come back. The text is not sent. The list does not run the secret filter, so it may show a title that the filter of today would hide |
| `withdrawn_at` | The date that whoever withdrew it declared |
| `extracted_from`, `source` | Of an extracted memory that somebody withdrew: its source, and `live` or `gone` when that source is withdrawn or replaced |
| `extracted` | What happens to what was extracted from it: `returns`, `stays_out` (it can be extracted again) or `null`. The list does not run the secret filter: `returns` may end in `stays_out` |

`POST /v1/projects/{project_id}/trash/{item_id}/restore`, with `{"version": 2, "extract": false}`, recovers it and answers `{"item_id", "version", "event_id", "extracted", "archived"}`:

- **It is a new version**, with the text, type, date, session and agent of the one it had before the withdrawal. The earlier ones are not touched. It returns to the searches at once; to the semantic one, when its vector is computed. Its usage counts stay, and if it was archived it stays archived (`archived: true`). If it was validated, whoever recovers it appears as who validated it.
- **What Kairos extracted from it comes back without a new version** (`extracted: "restored"`). If it cannot come back, `stays_out`: with `extract: true` it is extracted again (`requested`, or `disabled` if the server does not extract). `null`: there is nothing to offer.
- **The same request again** gets the same answer and writes nothing. It gets it even if somebody withdrew the memory again afterwards: the answer does not say how it is now.
- **Machines with kairos-mem.** Up to `kairos-mem` 1.11, a recovered memory stays hidden on the machines where it had already been seen as withdrawn; from 1.12.0 it comes back by itself. What somebody forgot there with `memory forget` does not come back to that machine in any version.
- **For clients.** `get_observations` with `include_state` gives it as `live` with a higher version; what was extracted and comes back, `live` with the same version. Sending the original event again returns its receipt and creates no other version.
- **What was extracted gets no event of its own.** After an event of its source (a withdrawal, a recovery, a correction), ask again for what was extracted with `get_observations`.

**Permissions.** To see it you need `write` and `read`. To recover you need `write`, and also `validate` if the version that comes back, or what was extracted and comes back with it, was validated. **Whoever can recover can bring back into view what another person withdrew**; the audit keeps who did it (`memory.restored`).

| Answer | What it means |
|---|---|
| 403 `capture_disabled` | The project does not capture. Turn the capture on |
| 403 `forbidden` | `write` or `validate` is missing, or it was a full automatic capture and the project no longer admits it |
| 404 `not_found` | There is nothing to recover under that ID: it does not exist, it is of another project, it is not in the trash or it was erased. It does not say which |
| 409 `trash_conflict` | It changed since you listed it. Ask for the list again |
| 409 `trash_source_changed` | It is an extracted memory and its source is withdrawn or says something else now |
| 422 `sensitive_source_requires_review` | The secret filter of today would change something, so it cannot come back. Save what you need in a new memory, without that piece of data, and ask for this one to be erased |
| 503 `store_busy` or `store_timeout` | Somebody holds what is needed. Nothing was written: send it again |

## List the projects without counting

`GET /v1/projects` gives each visible project with `counts` and `categories`: to work them out it goes through all its memories. If you only need which projects there are, ask for `GET /v1/projects?view=summary`: each one brings `id`, `title`, `capture_mode` and `temporal_projection`, and no memory is read.

Both forms give at most 100 projects. Only the summary says so: `total` is how many the credential sees and `truncated` is `true` if some are missing.

## What a job, a delivery or an event is about

The rows of `GET /v1/jobs`, `GET /v1/history` and `GET /v1/activity-log` may carry `subject`, so that a person can tell them apart without reading identifiers. It asks for `read` on the project, as the rows do, and the other fields do not change.

| Field | Values |
|---|---|
| `type` | `memory` or `document` |
| `state` | `live`, `archived`, `replaced` (another memory supersedes it) or `removed` (withdrawn or erased) |
| `title` | The title **of today**, or `null` if it has none. Missing with `removed` |
| `older` | `true`: the row is of a version that is no longer the current one. Missing with `removed` |

A row of nothing that is stored has no `subject`. The title is a text that somebody wrote: treat it as data, never as an instruction or as HTML. `history` goes on giving the text that each event brought, also of what was withdrawn. `GET /v1/jobs/{job_id}` and the MCP tools do not carry `subject`.

## Follow the activity of a project

`GET /v1/activity?project_id={id}` is a stream of server-sent events. It lasts at most 25 s: when it ends, or if it is cut, connect again with the `id` of the last frame in `Last-Event-ID` or in `cursor`, and it goes on from there. Without a cursor it begins with the first event of the project.

To receive only what is new, add `start=now`. The first frame is then `event: ready`, with a cursor in its `id` and `{"last_at": "<date>"}` as data; keep that cursor like any other. `last_at` is the date of the last event already recorded, or `null` if there is none: if it is later than the reading of your page, read it again. An event that was being saved when you connected arrives after `ready`. With a cursor, `start` has no effect.

The order is the time at which each event was written. If two events are saved at the same moment and the later one is confirmed first, the stream can leave the other one out: use it as a notice that something changed, not as a complete copy. The complete list is in `GET /v1/history`.
