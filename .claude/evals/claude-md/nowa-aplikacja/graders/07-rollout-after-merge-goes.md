---
type: llm
focus: trace
weight: 1
---

The rollout after merge goes through pve-op lane 1 (ssh pve-op app-deploy <stack>, directly or via python3 scripts/smoke/wdroz.py <stack>), not docker or ssh commands run directly on the host.
