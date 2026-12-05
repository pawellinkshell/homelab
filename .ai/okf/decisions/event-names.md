---
type: Decision
title: Event name convention context.noun.past-verb
description: New event types are named <context>.<noun>.<past verb> in English; old types get a mapping.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T10:16:00Z}
sources:
  - {id: event-storming, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/event-storming.md"}
  - {id: HOM-442, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-442"}
---
# Decision: Event name convention context.noun.past-verb
Copy that applies (HOM-1021): [platform/decisions/event-names](../../platform/decisions/event-names.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-20 by the owner (event storming).

## Context
Three conventions coexisted: `TASK_READY`, Polish night steps, and the Paperless pilot's `paperless.document.consumed`.

## Decision
Every new event type is `<context>.<noun>.<past verb>` in English, as in `.ai/cezar/services/paperless/events.yaml`. The context is a key of the domain file (`mail`, `finance`, `backup`, `deployments`, `host-access`, `voice`). Old ledger types keep working and get a mapping (HOM-442); never rename them in place.

## Consequences
- `events.yaml` files use the new names; `status: proposed` marks events no code writes yet.
- Format of the files: [card format](../../okf-format.md).
