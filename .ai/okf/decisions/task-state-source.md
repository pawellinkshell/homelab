---
type: Decision
title: Event ledger is the source of truth for factory work
description: What the agent factory did lives in the event ledger; Linear is plan and conversation.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T11:09:00Z}
sources:
  - {id: event-storming, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/event-storming.md"}
  - {id: HOM-438, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-438"}
---
# Decision: Event ledger is the source of truth for factory work
Copy that applies (HOM-1025): [platform/decisions/task-state-source](../../platform/decisions/task-state-source.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-20 by the owner (event storming, all recommendations accepted).

## Context
Task state lived in two places: Linear statuses and labels, and the ledger (`scripts/agent/zdarzenie`). They drifted.

## Decision
The ledger is the source of truth for what the factory did (runs, checks, reviews, merges, deploys). Linear stays the plan and the conversation with the owner; a Linear status is a projection of the ledger.

## Consequences
- Target state: today `zdarzenie stan` is still not authoritative; new writers must emit ledger events, not only Linear comments.
- Owner answers are seen by the label change, not by a comment (one shared Linear account).
- Card [agent-workflow](../agent-workflow.md) holds the ledger mechanics.
