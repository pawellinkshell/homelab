---
type: Guide
description: Engine part triage - failure-signal digest zbierz and the triage harness behind Orca workflow triage; mechanics in card triage.
domain: agent-factory
code_refs: [.ai/platform/engine/triage/kod/**]
docs: [docs/agent-handoff.md]
generated: {by: claude-code/homelab, at: 2026-12-18T09:09:51Z}
stale_after: "2027-03-18"
---
# Engine part: triage (failure signals)

Part of [engine](../card.md). Detail stays in card [triage](../../../okf/triage.md); this card only routes. Sources in brackets.

## Facts
- `kod/zbierz` (stdlib, no model) digests failure signals; Orca workflow `triage` runs it first, then `kod/triage sprawdz` validates the report. [`.ai/orca/workflows/triage.yaml`]
- `kod/triage cykl` starts the workflow; `kod/triage zglos` files Linear issues only after the owner's gate. [`kod/triage`]
- `kod/zbierz` works only in CT 103 (`tylko-ct103` in `deploy/claude-code/zdalne.json`). [`deploy/claude-code/zdalne.json`]

## Do
- A path change of `kod/` updates `triage.yaml`, `zdalne.json` and the card triage in the same PR.

## Don't
- Never let `zbierz` call a model or write to Linear.

## Check
- `python3 .ai/platform/engine/triage/kod/test_triage.py` (oracle `stos:triage`).
