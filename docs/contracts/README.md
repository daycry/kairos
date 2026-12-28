**English** · [Español](README.es.md)

# Contracts

The standalone Docker stack exposes the same MCP and REST contracts through the portal. The first-run wizard handles installation only. Its temporary setup endpoint is not a client integration API.

| File | What it is |
|---|---|
| `memory-platform.openapi.json` | OpenAPI of the REST API, exported by `scripts/export-contracts.py` |
| `kairos-mcp.json` | The 34 MCP tools with their input schemas and `x-kairos-*` extensions, exported by the same script |
| `mcp-tool-permissions.json` | The project permission each of the 34 tools asks (`read`, `write`, `publish`, `validate`; `none` for a tool without project), read from the server code and exported by the same script; a permission that depends on the arguments is a `conditional` entry with its `when`. `kairos-mem` compares it with `key.scopes` and `capabilities` of `/v1/auth/me` |
| `mcp-write-tools.json` | Sorted names classified as writes by `memory_platform.limits.MCP_TOOL_CLASSES` for rate and quota handling |
| `fixtures/kairos-mem/index.json` and the listed files | Reference events owned by `daycry/kairos-mem`, pinned by commit and SHA-256 |
| `fixtures/extracted-memory.json` | Which changes of a memory keep what Kairos extracted from it and which withdraw it: cases shared by the server and the portal |
| `fixtures/mcp-refusals.json` | The answer of a tool refused with `forbidden` and with `capture_disabled`, with the code in `_meta` and without it, as 0.7.0 gives it. A test compares them with both MCP servers |
| `redaction-cases.json` | Shared privacy inputs and expected sanitized output |
| `privacy-budget-cases.json` | Texts nested in JSON layers, and whether the redaction accepts them or refuses them because reading them costs too much |
| `observation.v1.schema.json` | JSON Schema 2020-12 of a structured observation |
| `session-summary.v1.schema.json` | JSON Schema 2020-12 of a structured session summary |
| `session-journal.v1.schema.json` | JSON Schema 2020-12 of the journal that `kairos-mem` sends in `payload.content` when a session ends: the closed list of fields that the server accepts |
| `examples/<schema>/valid/`, `examples/<schema>/invalid/` | Examples that must be accepted / rejected by the matching schema |
| `kairos-oauth-clients.md`, `kairos-oauth-clients.examples.json` | How `kairos-mem`, the only first-party client, gets and uses an OAuth token, with examples checked against the server |

The first four are generated: do not edit them by hand. The schemas and examples are
hand-written and versioned: a change that is not backwards compatible gets a new name
(`observation.v2`), never an edit of `v1`.

## Vendoring from Kairos

Pin a Kairos commit and copy the four generated JSON contracts together with
`redaction-cases.json`. Include the versioned schemas and examples when validating
structured events. Record the commit and SHA-256 of each file in the consuming repo.
Use the write list for limits and the permission map for authorization.
Run `python scripts/export-contracts.py --check` in the Kairos checkout to detect drift.

### Release integration stack

Download the **kairos-it-stack** Actions artifact from the successful
`publish-images.yml` run for the selected release. Verify its head SHA against
the intended workflow commit. All the jobs check out that revision. The workflow
tests the images of the release ZIP before publishing them, and then renders the
same stack with the digests from the publish job. The artifact exists only if the
test passed and the published images are the tested ones. This stack does not
include the `inference` image: the workflow starts it on its own and asks it for
one embedding.
The archive contains `kairos-it.json` (embedding stub, registry images
pinned by digest), `digests.txt`, `scripts/kairos-it.py`, `docs/contracts/kairos-mcp.json`
and `SHA256SUMS`. Preserve these paths and bytes together in the external repository.

From the extracted root run `sha256sum --check SHA256SUMS`. Record the run ID,
commit and `sha256sum SHA256SUMS` in the consuming repo and compare against that
trusted value on subsequent checks. A checksum inside the archive alone cannot
authenticate its origin. Use a fresh Compose project and complete first run as
in the workflow. On the API container provision a dedicated test project with
`python -m memory_platform.admin kairos-it-provision --project kairos-ci --credential-file /tmp/kairos-it.key`.
The API mounts `/tmp` as tmpfs. On the test host, read the key through
`exec` and redirect it directly into a new private file. Keep the redirection
in place to avoid printing the key.

```bash
(
  set -eu
  umask 077
  key=$(mktemp)
  trap 'rm -f "$key"' EXIT
  docker compose exec -T memory-api cat /tmp/kairos-it.key > "$key"
  docker compose exec -T memory-api rm -f /tmp/kairos-it.key
  python scripts/kairos-it.py --base-url http://127.0.0.1:15173 --project kairos-ci --credential-file "$key"
)
```

Use HTTPS outside loopback. The probe checks tool order as well as definitions.

On a retained stack, stop the probe and run
`python -m memory_platform.admin kairos-it-retire --project kairos-ci` in the API
container. This removes the provisioned service key, grants, actor, synthetic
observations, versions, jobs, embeddings and project in one transaction. Audit
records remain. A normal project or unrelated events cause refusal. Remove the
key files on both machines even after the two-hour expiry. CI destroys its
isolated volumes instead. Never vendor credentials.

### Reference events and server coverage

The five events are synthetic and come from fixed inputs. Their identifiers are deterministic.

| File | What it is |
|---|---|
| `session-summary.remember.json` | A finished session: `event_type: summary`, `category: agent-session`, `structured` with `session-summary.v1` |
| `session-full.remember.json` | A session with every field that the server accepts in its journal |
| `session-changed.remember.json` | The same session after a local change: the same `item_id`, `version: 2` and a new `event_id` |
| `milestone.remember.json` | A custom-agents milestone saved with `memory save`: `category`, a tag for the initiative and a `fact` that quotes the `content` literally |
| `forget.remember.json` | The removal of the session already sent: `event_type: delete`, the same `item_id`, the next version and no text |

`daycry/kairos-mem` owns `contracts/events/v1/`. The server vendors its two READMEs and
five original `{tool, arguments: {event}}` files under `fixtures/kairos-mem/`.
The adjacent index records the source commit and SHA-256 of each raw file, so
they are kept as they came.
When updating, extract the blobs from that commit without newline conversion.
From `docs/contracts/` verify the copies with the following code.

```python
import hashlib, json
from pathlib import Path

folder = Path("fixtures/kairos-mem")
for name, expected in json.loads((folder / "index.json").read_bytes())["sha256"].items():
    if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
        raise SystemExit(f"Capture mismatch in {name}")
```

From `server/` with the MCP package available, run
`python -m unittest memory_platform.tests.test_capture_fixtures`.
Tests check unchanged MCP forwarding and ingestion validation. With an isolated
`MEMORY_TEST_DSN` they remap project and UUIDs, recompute the session fingerprint
and replay the summary, update, milestone and deletion through PostgreSQL.
For structured `agent-session` summaries on `SessionEnd`, the v1 client hashes
`{projectId, runtime, session, payload}` and sends a journal with a closed set of
fields. Other hooks retain the original fingerprint and flat summary rules.

Server-owned synthetic inputs cover rate and quota retries, the seven S01
redaction cases, full capture and lost acknowledgements. The lifecycle probe
checks that the raw private block is rejected, strips it before fingerprinting,
then sends the same event twice and checks for one stored version.
`kairos-mem` covers the persistent client queue, what is saved on disk, restart,
native hooks and `doctor`. Its background sync does not retry before the
deadline; a `kairos-mem sync` run by hand does not wait for it. The optional deployment `--roundtrip` writes and finds an
observation through kairos-mcp.

## Structured observations

A client that wants the server to check an observation puts the document in
`payload.structured` of the event it sends to `POST /v1/observations` (or to the
`observation_add` tool). The document carries its own `schema_version`, which selects the
schema. A mismatch is a 422 `invalid_observation` with the JSON path of the first error
and no content. An event without `payload.structured` is not validated. The limits are
in the schema files (`maxLength`, `maxItems`); [integration](../integration.md#structured-observations-with-a-versioned-schema) lists them.

## Validate a document locally

```bash
python -c "import json,sys,jsonschema;s=json.load(open('docs/contracts/observation.v1.schema.json',encoding='utf-8'));jsonschema.Draft202012Validator(s).validate(json.load(open(sys.argv[1],encoding='utf-8')))" my-observation.json
python -m unittest discover -s scripts/tests -p test_contract_examples.py
```

The second command checks every example with `jsonschema`, a validator that shares no
code with the server; the server's own test runs the same examples through its module.
