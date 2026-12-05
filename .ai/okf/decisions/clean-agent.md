---
type: Decision
title: Clean Agent standard (RFC 0.1)
description: Agents are judged by outcome properties (mandate, resolvable effects, evidence bound to a version, honest status), not by their internal architecture.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T10:16:00Z}
sources:
  - {id: HOM-521, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-521"}
  - {id: HOM-522, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-522"}
---
# Decision: Clean Agent standard (RFC 0.1)
Copy that applies (HOM-1021): [platform/decisions/clean-agent](../../platform/decisions/clean-agent.md); a decision change goes there and the same PR mirrors it here.

Proposed 2026-11-23 with the owner (RFC 0.1 conversation); merged by the owner 2026-11-23 (#561, #562).

## Context
The factory already enforces much of it (automerge classes, claude-gate, action matrix, ledger, Langfuse, review per SHA), but as separate rules. The RFC asked which properties every agent system must have and how to check them.

## Decision
A Clean Agent: every claim about the world names the object, its version and the evidence; every external effect fits a mandate enforced outside the prompt; an interruption at any point causes neither a repeated effect nor a false status. Internal architecture (number of agents, prompts, memory) is judged only by whether it measurably improves these properties and at what cost.

MUST rules M1–M9 and their homelab mechanisms: [clean-agent policy](../policies/clean-agent.md).

## Consequences
- A separate agent needs a reason (other permissions or secrets, independence from the author's context, a narrow typed result that would flood the context, parallelism) and a before/after measurement; [agent-per-responsibility](agent-per-responsibility.md) has one (Paperless pilot, tokens per session).
- Human approval sits at the mandate boundary (class C, owner asks), not on every write.
- Gaps to enforce outside the text: HOM-523 (M4 Linear comment), HOM-524 (M3 outgoing text), HOM-525 (M7 repeated error), HOM-526 (M5 CI claim without SHA), HOM-527 (M9/M2 eval scenarios, wired: workflow `agent-eval-rfc`).
- Least certain rule: M2 (instructions bind by author role, not by where the text sits); revisit when Linear metadata gives a verified author.
