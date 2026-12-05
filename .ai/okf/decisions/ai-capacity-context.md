---
type: Decision
title: Small context AI capacity
description: A small context Pojemność AI tracks subscription limit windows for the matrix, deadlines and voice takeovers.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T10:16:00Z}
sources:
  - {id: event-storming, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/event-storming.md"}
  - {id: HOM-443, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-443"}
---
# Decision: Small context AI capacity
Copy that applies (HOM-1021): [platform/decisions/ai-capacity-context](../../platform/decisions/ai-capacity-context.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-20 by the owner (event storming).

## Context
Agents, Paperless deadlines, receipts and voice takeovers all draw from one Claude subscription window, and nothing owned it (hotspot 5).

## Decision
Add a small context `ai-capacity` in `agent-factory`: limit-window events in the ledger, read by the executability matrix, deadlines and takeovers.

## Consequences
- Implementation: HOM-443. Until then the limit guard and weekly limit are the only signals ([token-economy](../token-economy.md)).
