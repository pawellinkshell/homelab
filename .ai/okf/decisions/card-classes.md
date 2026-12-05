---
type: Decision
title: OKF and service cards are class A; memory cards class C
description: Agents merge OKF cards and service card.md/generated.md themselves; decisions/ and policies/ stay with the owner.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T10:16:00Z}
sources:
  - {id: HOM-285, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-285"}
  - {id: HOM-400, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-400"}
  - {id: HOM-452, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-452"}
---
# Decision: OKF and service cards are class A; memory cards class C
Copy that applies (HOM-1021): [platform/decisions/card-classes](../../platform/decisions/card-classes.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-13 (HOM-285) and 2026-11-19 (HOM-400) by the owner.

## Context
Cards must follow code changes in the same PR without waiting for the owner.

## Decision
Direct `.ai/okf/*.md` files and `.ai/cezar/services/*/{card,generated}.md` are class A. Everything else in `.ai/` is class C, including `.ai/okf/decisions/` and `.ai/okf/policies/`: owner decisions and agent rules change only through an owner merge.

## Consequences
- An agent proposes a decision or policy card in a PR; it never edits one to get unblocked.
- Lists: `scripts/agent/automerge`, `.github/CODEOWNERS`.
