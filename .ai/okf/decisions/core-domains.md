---
type: Decision
title: Two core domains
description: Agent factory and Papers-and-money are the core domains; they get invariants and events first.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T10:16:00Z}
sources:
  - {id: event-storming, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/event-storming.md"}
  - {id: HOM-439, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-439"}
---
# Decision: Two core domains
Copy that applies (HOM-1021): [platform/decisions/core-domains](../../platform/decisions/core-domains.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-20 by the owner (event storming).

## Context
Seven domains came out of the event storming; effort has to go where the owner's value is.

## Decision
The core domains are Fabryka agentów (`agent-factory`) and Papiery i pieniądze (`papers-and-money`). They get the first `invariants.yaml` and `events.yaml`; the other domains are supporting or generic.

## Consequences
- Domain files: `.ai/cezar/domains/<domain>.yaml` (type core/supporting/generic).
- Process invariants of core domains are documented in their domain file.
