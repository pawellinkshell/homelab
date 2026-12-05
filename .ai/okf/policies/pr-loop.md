---
type: Policy
title: Own the PR until it is green and reviewed
description: After every push: wait for CI, fix it yourself, review the head, keep the branch conflict-free, never force-push.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-04T23:25:00Z}
sources:
  - {id: HOM-84, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-84"}
  - {id: HOM-86, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-86"}
  - {id: HOM-733, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-733"}
  - {id: pr-review, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/pr-review.md"}
---
# Policy: Own the PR until it is green and reviewed
Copy that applies (HOM-1014): [platform/policies/pr-loop](../../platform/policies/pr-loop.md); a rule change goes there and the same PR mirrors it here.

## Rules
- Read CI with `gh run list --branch <b> --limit 1 --json status,conclusion,headSha`; `gh pr checks` fails with the agent PAT, never loop on it.
- Red CI → `gh run view <id> --log-failed`, fix, push, repeat. Report a PR only when green (or with what only the owner can fix, with evidence).
- Green → `scripts/agent/pr-review` on that head, every PR, also class C. Limit: [review-limit](../decisions/review-limit.md).
- PASS for the current head SHA → add no commit to that PR (HOM-733). Review remarks that are not a FAIL go to Linear (comment or new issue) or a separate PR.
- Only exceptions: a FAIL of the second review (class B, `--drugi`) and a conflict with `main`. That commit holds only the fix or the merge of `main`; review the new head again.
- Conflicts: check open PRs about every 20–30 min (`git merge-tree --write-tree --name-only origin/main origin/<b>`; `mergeable` can be stale). Fix with `git merge origin/main` in your worktree, `run_checks.py --base origin/main`, plain push.
- Never `--force`/amend pushed commits (auto mode denies it). Reword = new branch from main + `git merge --squash` + new PR.
- Commit subjects in English with HOM-xx (review row R8 checks every commit).

## Why
The owner found red PRs reported as done (#62, #69) and skipped reviews on class C PRs (#197–#199); conflicts piled up while PRs waited for the owner. 19 review runs came after a PASS: 10 forced by a second-review FAIL, and some of the other 9 (5.26 USD) fixed non-blocking remarks (HOM-733).

## Check
- `gh run list --branch <b> --limit 1` is `success` on the PR head and a REVIEW_PASS for that SHA exists.
