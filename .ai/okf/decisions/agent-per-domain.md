---
type: Decision
title: One agent per domain first
description: Start with one agent per domain; a context gets its own agent only when its card outgrows the budget or tasks collide.
domain: agent-factory
status: deprecated
superseded_by: agent-per-responsibility.md
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T10:16:00Z}
sources:
  - {id: event-storming, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/event-storming.md"}
---
# Decision: One agent per domain first
Copy that applies (HOM-1021): [platform/decisions/agent-per-domain](../../platform/decisions/agent-per-domain.md); a decision change goes there and the same PR mirrors it here.

Superseded 2026-11-23 by [agent-per-responsibility](agent-per-responsibility.md).

Decided 2026-11-20 by the owner (event storming).

## Context
Domain agents (DDD) read a narrow context; too many agents cost tokens and coordination.

## Decision
One agent per domain. A context gets its own agent only when its card no longer fits the card budget (60 lines) or its tasks collide with the rest of the domain.

## Consequences
- `agent.yaml` lives in the service folder; the domain file lists the services.
