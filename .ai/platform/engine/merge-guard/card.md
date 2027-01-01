---
type: Guide
description: Engine part merge-guard - the PR dispatcher and its read-only panel in CT 103: package merge_guard, tests and systemd units; routed to the merge-guard cards.
domain: agent-factory
code_refs: [.ai/platform/engine/merge-guard/kod/**]
docs: [.ai/platform/engine/merge-guard/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T02:45:35Z}
stale_after: "2027-03-18"
---
# Engine part: merge-guard (the PR dispatcher)

Part of [engine](../card.md). Detail stays in cards [merge-guard](../../../okf/merge-guard.md), [merge-guard-executor](../../../okf/merge-guard-executor.md) and [merge-guard-panel](../../../okf/merge-guard-panel.md); the PR path in part [pr-flow](../pr-flow/card.md). Sources in brackets.

## Facts
- `kod/merge-guard.service` (dispatcher) and `kod/merge-guard-ui.service` (panel, port 8090) run in CT 103 as `claude`; their code is the package `kod/merge_guard`, read through `PYTHONPATH` from the `main-ro` worktree. [`kod/*.service`]
- The host runs copies in `/etc/systemd/system`, never the repo path; pve-op component `merge-guard` installs them, units and manifest are class C (HOM-2248). [`kod/manifest.json`; `kod/README.md`]

## Do
- After the owner merges a unit change, renowacja deploys it; by hand `ssh pve-op deploy merge-guard`. [`kod/README.md`]

## Don't
- Never switch the gate off to get a PR through: the one fuse `SHADOW_MODE=all` is the owner's. [card merge-guard]

## Check
- `python3 .ai/platform/engine/merge-guard/kod/test_merge_guard.py`; live state on the panel `http://192.168.51.15:8090`.
