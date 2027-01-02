---
type: Guide
description: Engine part higiena - repo hygiene scan and the post-merge audit, run daily by ct103-zadanie higiena from main-ro; mechanics in card hygiene-review.
domain: agent-factory
code_refs: [.ai/platform/engine/higiena/kod/**]
docs: [.ai/platform/standards/clean-workflow/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T09:21:44Z}
stale_after: "2027-03-17"
---
# Engine part: higiena (repo hygiene)

Part of [engine](../card.md). Detail stays in card [hygiene-review](../../../okf/hygiene-review.md); this card only routes. Sources in brackets.

## Facts
- `ct103-zadanie higiena` (timer `ct103-higiena` 07:10, CT 103, main-ro) runs `kod/higiena cykl`, then `.ai/platform/engine/pr-flow/kod/pr-etykiety --uzgodnij`, `kod/po_scaleniu.py cykl`, `.ai/platform/engine/orca/kod/promocja-uwag cykl` and `.ai/platform/engine/linear/kod/porzadek swiezosc` (alarm when the archiving job stopped, HOM-2192). [`.ai/infra/compute/claude/kod/ct103-zadanie`]
- `kod/higiena cykl` starts Orca workflow `higiena` and files one Linear issue per confirmed scan. [`kod/higiena`; `.ai/orca/workflows/higiena.yaml`]
- `kod/po_scaleniu.py cykl` files one Linear issue per finding, for undeployed PRs one per waiting stack (HOM-2272), without PRs older than the stack's oldest undeployed change (HOM-2308). [`kod/po_scaleniu.py`]
- Both scripts work only in CT 103 (`tylko-ct103` in `.ai/platform/engine/claude-code/kod/zdalne.json`). [`kod/higiena`; `kod/po_scaleniu.py`]

## Do
- A path change of `kod/` updates `kod/cykl` (the steps of the job), `zdalne.json` and the matrix in the same PR; it is live after the merge, because the job runs from main-ro.

## Don't
- Never make the scan write to the repo.

## Check
- `python3 .ai/platform/engine/higiena/kod/test_higiena.py` and `test_po_scaleniu.py` (oracle `higiena-tests`).
