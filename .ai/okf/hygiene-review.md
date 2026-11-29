---
type: Workflow
description: Hygiene review: scripts/higiena scan (duplicates, orphan files, stale cards, glossary), Cezar workflow higiena, one Linear issue, ct103-higiena timer.
domain: agent-factory
code_refs: [scripts/higiena/higiena, scripts/higiena/test_higiena.py, deploy/claude-usage/ct103-higiena.timer]
docs: [docs/agent-handoff.md]
generated: {by: claude-code/homelab, at: 2026-11-29T21:00:00Z}
stale_after: "2027-02-21"
---
# Hygiene review

Part of [owner-loop](owner-loop.md) (what runs around the owner without a session).

## Facts
- Hygiene review (HOM-405): `scripts/higiena/higiena cykl` (timer `ct103-higiena` daily 07:10; due after 7 days or 10 merged PRs) scans with fixed rules (duplicate code in scripts/+deploy/ except byte-identical mirrors, files no other file names, OKF cards past `stale_after`, glossary name conflicts), sends candidates to Cezar workflow `higiena` (Sonnet), creates ONE Linear issue (project Dark factory) from the confirmed list, none when empty, and writes `factory.hygiene.reported` (the issue's HYGIENE_REPORT; key `skan`; data skan, sha, kandydaci, potwierdzone, rodzaje, run). Read-only: fixes are separate issues. State `~/.local/state/homelab/higiena.json`; `skanuj` / `cykl --proba` start nothing. The run's text = last `HYGIENE:` message, read by `rejestr.cezar_last_marked` / `rejestr.last_marked` in `scripts/orca/rejestr.py` (HOM-631, HOM-659, as [pr-review](pr-review.md)).
- Engine (HOM-659, default Orca since HOM-728): `silnik()` = `HIGIENA_SILNIK`, else `HOMELAB_SILNIK`, else `orca`; `cezar` in either goes back to the Cezar workflow. Orca starts the workflow `higiena` via `scripts/orca/rejestr.py`; the state file records `silnik`, so a started run is finished on its own engine. Orca run text = `rejestr.last_marked(run, "HYGIENE:")`.
