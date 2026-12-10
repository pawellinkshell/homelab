---
type: Module
description: Langfuse in CT 110 (.ai/modules/langfuse/kod) as a service agent; facts live in card langfuse, this card holds the agent's rules.
service: langfuse
domain: agent-factory
code_refs: [.ai/modules/langfuse/kod/**, .ai/cezar/services/langfuse/events.yaml, .ai/cezar/services/langfuse/invariants.yaml, .ai/cezar/services/langfuse/agent.yaml]
docs: [.ai/modules/langfuse/kod/README.md, docs/langfuse.md]
generated: {by: claude-code/homelab, at: 2026-12-10T04:00:00Z}
stale_after: "2027-02-21"
---
# Langfuse (service card)
Module (tier 2, domain foundations): [modules/langfuse](../../../modules/langfuse/card.md).

Context „Wykonanie” (`execution`) of domain agent-factory: traces of agent work. Facts (stack, importer, disk, keys) stay in card [langfuse](../../../okf/langfuse.md); this card does not copy them. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- Owner decision 2026-12-05 (HOM-1049): the agent exists so that class B PRs in the stack code (then `.ai/modules/langfuse/kod/**`, since HOM-1382 `kod/` of the module) pass merge-guard check K3.
- CT 110 `/opt/langfuse`, only `192.168.51.27:3000` and the Beszel agent port published (invariant `lan-only-on-ct110`).

## Do
1. Change: PR, then `ssh pve-op snapshot 110 <name>`, `ssh pve-op app-diff langfuse`, `app-deploy langfuse`; check web, worker and ClickHouse health and the next `ct103-zadanie@langfuse` tick.

## Don't
- Never publish a port outside the LAN address, never print `langfuse.env` or a key file, never delete traces or volumes without an owner decision.

## Check
- `curl -s -o /dev/null -w '%{http_code}' http://192.168.51.27:3000/api/public/health` (200).
