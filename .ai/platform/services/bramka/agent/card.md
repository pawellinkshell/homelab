---
type: Module
description: Pointer to the agent gate card in platform/engine/bramka (HOM-1780); the service agent files stay here.
code_refs: [.ai/platform/services/bramka/agent/events.yaml, .ai/platform/services/bramka/agent/invariants.yaml, .ai/platform/services/bramka/agent/agent.yaml]
docs: [docs/bramka-podgladu.md]
generated: {by: claude-code/homelab, at: 2026-12-18T14:54:10Z}
stale_after: "2027-03-18"
---
# Agent gate (pointer)
The knowledge card of the gate and of its agent is [platform/engine/bramka](../../../engine/bramka/card.md) (decision code-next-to-card: one card beside the code). This folder keeps `agent.yaml`, `events.yaml`, `invariants.yaml` and `generated.md`, which the agent tools read here.
