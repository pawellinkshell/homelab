---
type: Decision
title: Squash merges, fresh branches, main protected by the merge-guard check
description: The repo squash-merges only and deletes head branches; branches start from fresh main; main is protected and requires the merge-guard status, admins included.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-20T23:09:50Z}
sources:
  - {id: HOM-28, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-28"}
  - {id: pr-review, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/pr-flow/kod/README.md"}
  - {id: HOM-832, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-832"}
  - {id: HOM-845, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-845"}
---
# Decision: Squash merges, fresh branches, main protected by the merge-guard check

Decided 2026-11-06 by the owner; branch protection added by the owner 2026-12-03 (merge-guard K6, HOM-832).

## Context
Stacked branches on unmerged PRs (PR #5, #13) conflicted after squash merges.

## Decision
Squash merges only, head branches deleted after merge. Every branch starts from a fresh `origin/main`, never from an unmerged PR branch.

Since 2026-12-03 the repo is public and `main` has a classic branch protection rule: required status check `merge-guard` (any source: a commit status written by merge-guard with a personal token), branches need not be up to date (a stricter rule would make every open PR merge main after each merge; automerge refuses a branch behind main only when the PR needs the pre-merge eval (`eval_gate`), and merge-guard reviews each new head), no pull request review rule, and "Do not allow bypassing" on (`enforcement_level: everyone`: admins and the agent token, which acts as the admin owner, are bound too). Before that, on the private repo with GitHub Free, there was no branch protection and the merge gate was `.ai/platform/engine/pr-flow/kod/automerge` alone.

The merge gate is now the `merge-guard` status plus `automerge`'s own checks: merge-guard merges classes A and B (K5); class C gets `success` „czeka na scalenie przez właściciela” and the owner merges it with the normal button; Renovate PRs (HOM-1185, owner 2026-12-07) take the short path intake → CI (with the head statuses `renovate/stability-days`, `jev/informacje-o-wydaniu`) → merge, no model review: merge-guard merges A/B, the owner C; the status shows their real state.

## Consequences
- After a dependency PR merges, merge `origin/main` into the waiting branch; do not stack.
- CI is still the agent's duty ([pr-loop](../policies/pr-loop.md)).
- A head without a `merge-guard` status cannot merge: merge-guard must run every class live and report (card [merge-guard](../../okf/merge-guard.md)). Rollback: delete the rule in the repo's branch settings; `SHADOW_MODE=all` in `/etc/default/merge-guard` stops merge-guard (K7, HOM-855).
- `.github/CODEOWNERS` still only documents class C: code owner review is not required by the rule.
