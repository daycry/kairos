---
content_origin: agent
proposed_by: planner
tipo: decision
category: ADR
title: Each repository owns the contracts it publishes; the other side vendors them with commit and hash
fecha: 2026-12-16
evidencia: The identity-oauth plan had to reconcile design DC-17 (golden events and the CLI contract described from the Kairos side) with kairos-mem's extraction plan §2.2 and §5.2 (cf50419), which differed on who generates the golden capture events and on the path and type of the CLI contract version. The plan fixed it as decisions D-P5 and D-P6 of improvement-plan.md.
fuentes:
  - docs/roadmap/2026-12-16-identity-oauth/design.md
  - docs/roadmap/2026-12-16-identity-oauth/improvement-plan.md
  - docs/roadmap/2026-12-16-identity-oauth/spec.md
tags:
  - area:contracts
  - component:kairos-mem
  - initiative:identity-oauth
---
# Each repository owns the contracts it publishes; the other side vendors them with commit and hash

Decision: the Kairos monorepo owns the server contracts (`docs/contracts/`, `scripts/kairos-it.py`, the release images by digest) and `kairos-mem` vendors them in `vendor/kairos/` with the source commit and a sha256 per file. `kairos-mem` owns its CLI contract (`contracts/cli/v1/`, `contract: "1"` as a string), which custom-agents vendors the same way. The golden capture events are the only reverse dependency: the first version comes from the monorepo, and from K8-b on the `kairos-mem` CI regenerates them and the monorepo vendors them by PR with commit and hash. Neither repository ever executes the other's code in its CI.

Discarded: generating the golden events only in Kairos (they describe what the client captures, so the client is the source once it exists); keeping `contract/cli.v1.json` with an integer version as DC-17 wrote (the owner repository and custom-agents had already agreed the other form); a shared package or submodule (it would create a CI cycle between the two repositories).
