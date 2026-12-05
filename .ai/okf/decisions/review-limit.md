---
type: Decision
title: At most 5 review runs per PR
description: pr-review runs at most 5 times per PR; after the fifth FAIL the owner decides.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T11:09:00Z}
sources:
  - {id: HOM-186, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-186"}
  - {id: HOM-180, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-180"}
  - {id: pr-review, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/pr-review.md"}
---
# Decision: At most 5 review runs per PR
Copy that applies (HOM-1025): [platform/decisions/review-limit](../../platform/decisions/review-limit.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-13 by the owner.

## Context
PR #126 took 12 reviews (76 USD); a cut to 2 left real findings open.

## Decision
At most 5 `pr-review` runs per PR. After the fifth FAIL: record open findings in Linear and ask the owner. Never re-review the same SHA or replace a FAIL without code changes.

## Consequences
- Enforced by `scripts/agent/pr-review` (exit 5 at the limit, exit 6 on a reviewed SHA).
- Since 2026-12-03 (owner D3, [pr-pipeline-rework](pr-pipeline-rework.md)) merge-guard, which starts every review, allows only 2 fix rounds before it asks the owner; the 5-run cap stays the hard limit of the `pr-review` tool itself.
- Flow: [agent-workflow](../agent-workflow.md), [pr-loop](../policies/pr-loop.md).
