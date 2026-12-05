---
type: Decision
title: Cheaper models where quality holds
description: Use the cheapest model that keeps quality per task kind; Opus for code, host ops and class C reviews.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T11:09:00Z}
sources:
  - {id: HOM-95, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-95"}
  - {id: model-routing, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/model-routing.md"}
---
# Decision: Cheaper models where quality holds
Copy that applies (HOM-1025): [platform/decisions/model-routing](../../platform/decisions/model-routing.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-08 by the owner.

## Context
Limits were hit (5 h window 100%, week 72%); cache reads were ~61% of cost.

## Decision
Models are always explicit, chosen by skill `model-routing`: Haiku for probes and reads, Sonnet for docs-only work, diagnoses and reports, Opus for code, host-op plans and reviews of `deploy/`, `.ai/`, `scripts/agent|checks/`, CLAUDE.md. Check with agent-eval after a switch; revert a step that gets worse. Never skip reviews.

## Consequences
- Details: [token-economy](../token-economy.md).
