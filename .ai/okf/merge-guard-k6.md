---
type: Workflow
description: merge-guard K6 - the `merge-guard` status as the required check of main (class C `success` for the owner's merge button, Renovate `success` whenever a class is live), the MERGE_GUARD_K6 switch that retires the PR timer's pr-review starts, the owner's Branch Protection cutover and its rollback (GitHub plan prerequisite).
domain: agent-factory
code_refs: [scripts/agent/merge_guard/github_reporter.py, scripts/agent/merge_guard/__main__.py, scripts/agent/merge_guard/tryb.py, scripts/agent/test_merge_guard_github.py, deploy/claude-usage/pr-powiadomienia, deploy/claude-usage/test_pr_powiadomienia.py]
docs: [deploy/merge-guard/README.md]
generated: {by: claude-code/homelab, at: 2026-12-03T10:00:00Z}
stale_after: "2027-03-01"
---
# merge-guard K6: required check on main, old review starts retired (HOM-832)

Part of [merge-guard](merge-guard.md); live classes: [merge-guard-k3](merge-guard-k3.md); merges: [merge-guard-k5](merge-guard-k5.md). Old starts: [pr-timer](pr-timer.md). K7 removes the old files.

## Facts
- Status states for the required check (`github_reporter.outcome`, commit status context `merge-guard` on the PR head): `pending` while gates run, on a gate hold, a Claude pause and every owner decision (escalation, `nieznane` twice); `failure` on a FAIL or used-up rounds; `success` when every gate of the class passed: A/B `MERGE`/merge retry, C after CI, run_checks, Claude review and (model-prompt) eval.
- Class C (`owner_merge`): intake class C, stages exactly `(scalenie,)`, action `ASK_OWNER_MERGE` or the following `WAIT_OWNER`, not `exhausted` → `success`, title „Wszystkie bramy zaliczone: czeka na scalenie przez właściciela”. The checklist keeps „Dla właściciela: wszystkie bramy zaliczone…” (`owner_line` reads the action, not the state). merge-guard never merges C (engine `ASK_OWNER_MERGE`, executor `refused`, `tryb.MERGING` = A, B). An ESCALATE/WAIT_OWNER of A or B on `scalenie` stays `pending`.
- Renovate: always `success` „nie dotyczy” (no comment). `__main__.tick` reports Renovate heads whenever any class is live, also with `MERGE_GUARD_GITHUB_REPORT=0`; with every class in shadow and the flag 0 nothing is written.
- Switch `MERGE_GUARD_K6` in `/etc/default/merge-guard` (`tryb.k6_on`): only `1`, only while `MERGE_GUARD_LIVE_CLASSES` is exactly A, B and C, no fuse `SHADOW_MODE=all` (file or env); file wins as a whole like the other keys; read on every timer run.
- With K6 on, `pr-powiadomienia` `start_review` (sweep and `po-ci`) runs no `pr-review`, no `linear get`, no class read: a draft is still made ready (`gh pr ready`), answer `(False, "merge-guard K6")`, so the head is asked again after `REVIEW_RETRY_MIN` and a rollback gives it the old review. Anything unclear → the old path (K3–K5 rules).
- Kept on purpose: collect (`pr-review --result` of a pending run: it also collects merge-guard's own runs if their detached `--result` died), CI fix loop, conflict auto-fix, notices, PR_MERGED ledger. The timer never ran `automerge`; automerge refuses K5 classes already. `pr-review`, `automerge`, `etap2` files stay until K7.

## Cutover (owner)
- Prerequisite: Branch Protection on a private repo needs GitHub Pro (Team) or a public repo; on Free the API answers 403 „Upgrade to GitHub Pro” (decision card `merge-settings` says no branch protection: owner changes it). The agent PAT cannot read protection (403).
- Order: `ssh pve-op deploy claude-usage`; `main-ro` to origin/main; `/etc/default/merge-guard` has `MERGE_GUARD_LIVE_CLASSES=A,B,C`, `MERGE_GUARD_AUTOMERGE=1`, then `MERGE_GUARD_K6=1`; after one tick every open PR head has a `merge-guard` status; then the protection (README „Przełączenie K6”): `PUT repos/{owner}/{repo}/branches/main/protection` with `required_status_checks {strict: false, checks: [{context: merge-guard, app_id: -1}]}` (-1 = any source: the status comes from a PAT, not an App), `enforce_admins: true` recommended (owner's decision: the agent PAT acts as the admin owner, so `false` lets automerge and sessions bypass the check), `required_pull_request_reviews: null`, `restrictions: null`. `strict: false`: a stricter rule would make every open PR merge main after each merge; automerge refuses a branch behind main only when the PR needs the pre-merge eval (`eval_gate`), and merge-guard reviews each new head. Nothing pushes to main directly. The owner runs it with their own admin `gh`.
- Rollback: `DELETE repos/{owner}/{repo}/branches/main/protection` (main had none before) and `MERGE_GUARD_K6=0`; both act at once (next timer run ≤ 5 min).

## Do
- Check: `gh api repos/{owner}/{repo}/branches/main/protection --jq '[.required_status_checks.checks[].context, .enforce_admins.enabled]'` (owner token); `journalctl -u pr-powiadomienia` / `log.jsonl` shows `review: {"N": "merge-guard K6"}`.
- Tests: `python3 scripts/agent/test_merge_guard_github.py`, `python3 deploy/claude-usage/test_pr_powiadomienia.py` (class `MergeGuardK6`, own switch file).

## Don't
- Don't require `merge-guard` while a class is in shadow or merge-guard is down: unreported heads (and Renovate with no live class) would never merge.
- Don't use `neutral` or `action_required` for a passed class C head: a status `pending` blocks the owner's button; don't let any test read the host's `/etc/default/merge-guard`.
