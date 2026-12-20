---
type: Guide
description: Engine part triage - failure-signal digest zbierz and the triage harness behind Orca workflow triage; mechanics in card triage.
domain: agent-factory
code_refs: [.ai/platform/engine/triage/kod/**]
docs: [.ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T21:30:34Z}
stale_after: "2027-03-18"
---
# Engine part: triage (failure signals)

Part of [engine](../card.md). Detail stays in card [triage](../../../okf/triage.md); this card only routes. Sources in brackets.

## Facts
- `kod/zbierz` (stdlib, no model) digests failure signals; Orca workflow `triage` runs it first, then `kod/triage sprawdz` validates the report. [`.ai/orca/workflows/triage.yaml`]
- `kod/triage cykl` starts the workflow and files Linear issues only for a finished run whose gate the owner approved; `kod/triage zglos` prints a draft and writes only with `--tak`. [`kod/triage`]
- `kod/zbierz` refuses to run on the laptop (exit 69, mode `tylko-ct103`); it runs in CT 103 and CT 104. [`.ai/platform/engine/claude-code/kod/zdalne.json`; `.ai/platform/engine/claude-code/kod/zdalnie.py`]

## Do
- A path change of `kod/` updates `triage.yaml`, `zdalne.json` and the card triage in the same PR.

## Don't
- Never let `zbierz` call a model or write to Linear.

## Check
- `python3 .ai/platform/engine/triage/kod/test_triage.py` (oracle `stos:triage`).
