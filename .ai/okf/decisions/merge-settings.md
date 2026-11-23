---
type: Decision
title: Squash merges, fresh branches, no branch protection
description: The repo squash-merges only and deletes head branches; branches start from fresh main; no branch protection.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-11-20T18:30:00Z}
sources:
  - {id: HOM-28, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-28"}
  - {id: pr-review, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/pr-review.md"}
---
# Decision: Squash merges, fresh branches, no branch protection

Decided 2026-11-06 by the owner.

## Context
Stacked branches on unmerged PRs (PR #5, #13) conflicted after squash merges.

## Decision
Squash merges only, head branches deleted after merge. Every branch starts from a fresh `origin/main`, never from an unmerged PR branch. No branch protection; the merge gate is `scripts/agent/automerge` plus the owner for class C.

## Consequences
- After a dependency PR merges, merge `origin/main` into the waiting branch; do not stack.
- CI is still the agent's duty ([pr-loop](../policies/pr-loop.md)).
