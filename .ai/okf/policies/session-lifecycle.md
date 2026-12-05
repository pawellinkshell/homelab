---
type: Policy
title: Session lifecycle
description: One unit per session; claim, checkpoint, hand off, archive yourself; never touch another live session's work.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-04T23:25:00Z}
sources:
  - {id: HOM-218, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-218"}
  - {id: agent-handoff, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/agent-handoff.md"}
---
# Policy: Session lifecycle
Copy that applies (HOM-1014): [platform/policies/session-lifecycle](../../platform/policies/session-lifecycle.md); a rule change goes there and the same PR mirrors it here.

## Rules
- Before starting an issue: post a claim, then check `git worktree list`, `git ls-remote origin '*hom-xx*'` and `ListAgents`; if another session has it, yield (handoff exit 8).
- The main checkout `/home/claude/homelab` is shared: no git writes there; work in `.claude/worktrees/<name>`; read merged code with `git show origin/main:<file>`.
- Remote Control sessions share one cursor (`~/.local/state/claude-kursor/<pid>.json`): before resuming its issue, check `ListAgents` and file mtimes.
- Unit done → checkpoint (Linear comment, memory, push) → `handoff` (or `handoff-par` for parallel starts) → final short Polish message → archive yourself (`claude stop <own id>`; interactive: `archive_session`). Waiting only on the owner = done.
- Never idle on the owner: park the ask, take the next unblocked issue or hand off.
- Before `git worktree remove`: `claude agents --json`; skip worktrees that are a live session's `cwd`. `claude rm` only for a clean, pushed worktree.
- Never stop a `working` session or the owner's interactive one.

## Why
Two sessions clobbered the same files (HOM-237, HOM-166); idle sessions clutter claude.ai; the owner does not want to type „Kontynuuj”.

## Check
- `claude agents --json` shows no finished session of yours as live.
