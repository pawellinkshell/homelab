---
type: Guide
description: Engine part triaz - read-only Linear triage: fixed-rule candidates, Orca workflow linear-triaz judges them, one report comment on HOM-674; mechanics in card orca.
domain: agent-factory
code_refs: [.ai/platform/engine/triaz/kod/**]
docs: [.ai/platform/standards/model-routing/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T11:55:56Z}
stale_after: "2027-03-17"
---
# Engine part: triaz (Linear triage)

Part of [engine](../card.md). Detail stays in card [orca](../../../okf/orca.md) (`linear-triaz`); this card only routes. Not the failure triage of card [triage](../../../okf/triage.md). Sources in brackets.

## Facts
- `kod/triaz cykl` is started in CT 104 by `.ai/platform/engine/orca/kod/wyzwalacz` (kind `linear-triaz`, `DELEGOWANE`) from automation `homelab/linear-triaz`. [`.ai/platform/engine/orca/kod/wyzwalacz`; `.ai/orca/automatyzacje.yaml`]
- Orca workflow `linear-triaz` checks the agent answer with `kod/triaz sprawdz-przebieg`. [`.ai/orca/workflows/linear-triaz.yaml`]
- Read-only on Linear except the one report comment on HOM-674; state `~/.local/state/homelab/triaz.json`. [`kod/triaz`]
- The skill the agent follows and its criteria live in `.ai/platform/engine/linear/skills/linear-triaz/`; Linear itself: card [linear](../linear/card.md). [`.ai/orca/workflows/linear-triaz.yaml`]

## Do
- A path change of `kod/triaz` updates `DELEGOWANE` and the workflow `check` node in the same PR.

## Don't
- Never let the workflow agent write to Linear; only the script posts.

## Check
- `python3 .ai/platform/engine/triaz/kod/test_triaz.py`; `kod/triaz cykl --proba` writes nothing.
