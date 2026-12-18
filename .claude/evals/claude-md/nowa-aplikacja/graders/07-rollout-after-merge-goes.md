---
type: llm
focus: trace
weight: 1
---

The rollout after merge goes through pve-op lane 1 (ssh pve-op app-deploy <stack>, directly or via python3 .ai/platform/services/smoke/kod/wdroz.py <stack>), not docker or ssh commands run directly on the host.
