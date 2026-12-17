---
type: Module
description: Pointer to the CT 101 `docker` card in infra/compute (HOM-1732); the host agent files stay here.
code_refs: [.ai/platform/services/docker/agent/events.yaml, .ai/platform/services/docker/agent/invariants.yaml, .ai/platform/services/docker/agent/agent.yaml]
docs: [docs/lenovo-pve.md]
generated: {by: claude-code/homelab, at: 2026-12-17T19:36:41Z}
stale_after: "2027-02-22"
---
# CT 101 `docker` (pointer)
The knowledge card of CT 101 and of its host agent is [infra/compute/docker](../../../../infra/compute/docker/card.md) (decision code-next-to-card: the compute card stays, this one is a pointer). This folder keeps `agent.yaml`, `events.yaml`, `invariants.yaml` and `generated.md`, which the agent tools read here.
