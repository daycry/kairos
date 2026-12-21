# Contracts

The standalone Docker stack exposes the same MCP and REST contracts through the portal. The first-run wizard handles installation only. Its temporary setup endpoint is not a client integration API.

| File | What it is |
|---|---|
| `memory-platform.openapi.json` | OpenAPI of the REST API, exported by `scripts/export-contracts.py` |
| `kairos-mcp.json` | The 34 MCP tools with their input schemas and `x-kairos-*` extensions, exported by the same script |
| `mcp-tool-permissions.json` | The project permission each of the 34 tools asks (`read`, `write`, `publish`, `validate`; `none` for a tool without project), read from the server code and exported by the same script; a permission that depends on the arguments is a `conditional` entry with its `when`. `kairos-mem` compares it with `key.scopes` and `capabilities` of `/v1/auth/me` |
| `mcp-write-tools.json` | Sorted names classified as writes by `memory_platform.limits.MCP_TOOL_CLASSES` for rate and quota handling |
| `fixtures/index.json` and the listed JSON files | Synthetic client captures with the source commit and SHA-256 of each file |
| `redaction-cases.json` | Shared privacy inputs and expected sanitized output |
| `observation.v1.schema.json` | JSON Schema 2020-12 of a structured observation |
| `session-summary.v1.schema.json` | JSON Schema 2020-12 of a structured session summary |
| `examples/<schema>/valid/`, `examples/<schema>/invalid/` | Examples that must be accepted / rejected by the matching schema |
| `kairos-oauth-clients.md`, `kairos-oauth-clients.examples.json` | How `kairos-mem`, the only first-party client, gets and uses an OAuth token, with checkable examples (draft until H3) |

The first four are generated: do not edit them by hand. The schemas and examples are
hand-written and versioned: a change that is not backwards compatible gets a new name
(`observation.v2`), never an edit of `v1`.

## Vendoring from Kairos

Pin a Kairos commit. Copy the four generated JSON contracts together, plus
`redaction-cases.json` and the whole `fixtures/` directory. Include the versioned schemas
and examples if validating structured events. Record the Kairos commit and the SHA-256
of every copied file, including the index, in the consuming repository. Preserve raw bytes.
The write list classifies requests for limits. Use the permission map for authorization.

In the Kairos checkout with server dependencies installed, run
`python scripts/export-contracts.py --check`. It reports missing or stale generated files
without writing. To regenerate, omit `--check`. From `server/` run
`python -m unittest memory_platform.tests.test_capture_fixtures` to verify the index,
source hashes and fingerprints. A consumer can check the corpus with Python from the
directory containing `fixtures/`.

```python
import hashlib, json
from pathlib import Path

folder = Path("fixtures")
for name, entry in json.loads((folder / "index.json").read_bytes()).items():
    if hashlib.sha256((folder / name).read_bytes()).hexdigest() != entry["sha256"]:
        raise SystemExit(f"Capture mismatch in {name}")
```

Each row pairs a case `id` with the `event` sent to `remember`. The index commit
identifies the producer, initially `client/lib/capture.mjs` in this repository.
The first corpus uses `normalizeHook` with project `golden-capture`, the Codex
`PostToolUse` inputs from `chain-limits-fixture.mjs` (summary) and `lifecycle-live.mjs`
(full), and seven Claude `Stop` inputs from `redaction-capture-fixture.mjs`.
The client outbox adds `occurred_at` with its clock fixed at
`2026-12-10T10:00:00.000Z`. Only sanitized outputs are stored. The source URI and UUIDs depend on the local root.
When comparing another checkout, account for that key and recompute the fingerprint.
Server tests verify the original fingerprint before assigning project-specific IDs and
recomputing it. They exercise throttling, receipt recovery and redaction without Node.
Native hooks, outbox restart, stdio and `doctor` belong to the external client suite.
The optional deployment `--roundtrip` uses an installed `kairos` on `PATH`.

## Structured observations

A client that wants the server to check an observation puts the document in
`payload.structured` of the event it sends to `POST /v1/observations` (or to the
`observation_add` tool). The document carries its own `schema_version`, which selects the
schema. A mismatch is a 422 `invalid_observation` with the JSON path of the first error
and no content. An event without `payload.structured` is not validated. The limits are
in the schema files (`maxLength`, `maxItems`); `docs/integration.md` lists them.

## Validate a document locally

```bash
python -c "import json,sys,jsonschema;s=json.load(open('docs/contracts/observation.v1.schema.json',encoding='utf-8'));jsonschema.Draft202012Validator(s).validate(json.load(open(sys.argv[1],encoding='utf-8')))" my-observation.json
python -m unittest discover -s scripts/tests -p test_contract_examples.py
```

The second command checks every example with `jsonschema`, a validator that shares no
code with the server; the server's own test runs the same examples through its module.
