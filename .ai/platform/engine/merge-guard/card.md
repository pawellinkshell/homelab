---
type: Guide
description: Engine part merge-guard - systemd units of the PR dispatcher and its read-only panel in CT 103; the code stays in scripts/agent/merge_guard; routed to the merge-guard cards.
domain: agent-factory
code_refs: [.ai/platform/engine/merge-guard/kod/**]
docs: [.ai/platform/engine/merge-guard/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-18T15:02:57Z}
stale_after: "2027-03-18"
---
# Engine part: merge-guard (units of the PR dispatcher)

Part of [engine](../card.md). Detail stays in cards [merge-guard](../../../okf/merge-guard.md), [merge-guard-executor](../../../okf/merge-guard-executor.md) and [merge-guard-panel](../../../okf/merge-guard-panel.md); the PR path in part [pr-flow](../pr-flow/card.md). Sources in brackets.

## Facts
- `kod/merge-guard.service` (dispatcher) and `kod/merge-guard-ui.service` (panel, port 8090) run in CT 103 as `claude`; their code is the package `scripts/agent/merge_guard`, read from the `main-ro` worktree. [`kod/*.service`]
- The host runs copies in `/etc/systemd/system`, never the repo path; the owner installs them. [`kod/README.md`]

## Do
- After a content change of a unit, ask the owner to install it again; a path change alone needs none. [`kod/README.md`]

## Don't
- Never switch the gate off to get a PR through: the one fuse `SHADOW_MODE=all` is the owner's. [card merge-guard]

## Check
- `python3 scripts/agent/test_merge_guard.py`; live state on the panel `http://192.168.51.15:8090`.
