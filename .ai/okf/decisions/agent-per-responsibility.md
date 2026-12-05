---
type: Decision
title: One agent per responsibility
description: Every service, host and gate gets its own narrow agent with its own memory (single responsibility); a domain only groups agents.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T10:16:00Z}
sources:
  - {id: HOM-510, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-510"}
  - {id: HOM-511, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-511"}
---
# Decision: One agent per responsibility
Copy that applies (HOM-1021): [platform/decisions/agent-per-responsibility](../../platform/decisions/agent-per-responsibility.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-23 by the owner. Replaces [agent-per-domain](agent-per-domain.md) (2026-11-20).

## Context
Only 3 of 75 handoffs (11-20..11-23) used a narrow agent; the rest read the whole repo and the shared MEMORY.md. The owner wants agents that see only their own scope, built on well-known design rules.

## Decision
- One agent per responsibility: each running service, each host or guest (with its physical device) and each gate has its own agent folder (`agent.yaml`, `card.md`, `generated.md`, own memory).
- Single responsibility: an agent owns one thing; a card over the byte budget means the agent owns too much and is split.
- Separation of concepts: services, hosts and gates share one folder schema, told apart by a kind; a domain only groups agents and holds the shared glossary.
- An agent reads its own context and `write_paths`; other scopes are reached through their agent or card, not by reading their files.

## Consequences
- Work items: HOM-512 (kind), HOM-513 (automatic routing), HOM-514 (agent memory), HOM-515 (read guard), HOM-516 (host and hardware agents), HOM-517 (split large agents, byte budget), HOM-518 (Paperless pilot).
- Until those land, the label „Obszar” stays the way to pick an agent.
