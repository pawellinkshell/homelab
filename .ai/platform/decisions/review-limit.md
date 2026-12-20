---
type: Decision
title: At most 5 review runs per PR
description: manual pr-review runs stop at 5 per PR, merge-guard runs follow its round budget (6, 11 with owner extras, then one per fix head, HOM-1203); then the owner decides.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-20T23:09:50Z}
sources:
  - {id: HOM-186, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-186"}
  - {id: HOM-180, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-180"}
  - {id: pr-review, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/pr-flow/kod/README.md"}
---
# Decision: At most 5 review runs per PR

Decided 2026-11-13 by the owner.

## Context
PR #126 took 12 reviews (76 USD); a cut to 2 left real findings open.

## Decision
At most 5 manual `pr-review` runs per PR (merge-guard runs: Consequences). After the last FAIL: record open findings in Linear and ask the owner. Never re-review the same SHA or replace a FAIL without code changes.

## Consequences
- Enforced by `.ai/platform/engine/pr-flow/kod/pr-review` (exit 5 at the limit, exit 6 on a reviewed SHA).
- Since 2026-12-03 (owner D3, [pr-pipeline-rework](pr-pipeline-rework.md)) merge-guard starts every review with a budget of 6 fix rounds (11 at most with owner-granted extras, HOM-1252) before it asks the owner. The 5-run cap covers manual runs only; runs merge-guard starts follow `PR_REVIEW_LIMIT`, never below 5 (HOM-1250); since HOM-1203 with no fixed cap: past 11 rounds merge-guard gives one round per head with a fix commit (not empty, not only a merge of main), never a second review of the same SHA.
- Flow: [agent-workflow](../../okf/agent-workflow.md), [pr-loop](../policies/pr-loop.md).
