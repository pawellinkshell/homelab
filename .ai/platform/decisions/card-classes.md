---
type: Decision
title: OKF and service cards are class A; memory cards class C
description: Agents merge OKF cards and service card.md/generated.md themselves; decisions/ and policies/ stay with the owner.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-20T19:49:50Z}
sources:
  - {id: HOM-285, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-285"}
  - {id: HOM-400, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-400"}
  - {id: HOM-452, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-452"}
---
# Decision: OKF and service cards are class A; memory cards class C

Decided 2026-11-13 (HOM-285) and 2026-11-19 (HOM-400) by the owner.

## Context
Cards must follow code changes in the same PR without waiting for the owner.

## Decision
Cards are class A: direct `.ai/okf/*.md` files, `.ai/domains/*/domena.yaml` and the knowledge roots `.ai/infra/`, `.ai/platform/`, `.ai/domains/`, `.ai/modules/` (HOM-869). Decisions and policies are class C, in `.ai/platform/{decisions,policies}/` and the older `.ai/okf/{decisions,policies}/`: owner decisions and agent rules change only through an owner merge. Other `.ai/` paths follow `.ai/platform/engine/pr-flow/kod/klasy.json`, the one source of the classes.

## Consequences
- An agent proposes a decision or policy card in a PR; it never edits one to get unblocked.
- Lists: `.ai/platform/engine/pr-flow/kod/automerge`, `.github/CODEOWNERS`.
