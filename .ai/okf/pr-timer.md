---
type: Workflow
description: PR timer pr-powiadomienia in CT 103: conflict auto-merge, iPhone notices, red CI loop, draft → ready, collect of uncollected review verdicts, owner merges, okf merge driver. Starts no review (merge-guard K7).
domain: agent-factory
code_refs: [.ai/platform/engine/pr-flow/kod/pr-powiadomienia, .ai/platform/engine/pr-flow/kod/pr-powiadomienia.timer, .ai/platform/engine/pr-flow/kod/pr-powiadomienia.service, .ai/platform/engine/pr-flow/kod/test_pr_powiadomienia.py]
docs: [.ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T00:38:29Z}
stale_after: "2027-02-21"
---
# PR timer (pr-powiadomienia)

Part of [owner-loop](owner-loop.md) (what runs around the owner without a session). Reviews, evals, merges and deploys: [merge-guard](merge-guard.md); review runs: [pr-review](pr-review.md).

## Facts
- `.ai/platform/engine/pr-flow/kod/pr-powiadomienia`, `pr-powiadomienia.timer` every 5 min in CT 103 (HOM-351), no session needed. State/log `~/.local/state/pr-powiadomienia/` (`stan.json`, `log.jsonl`); `--proba` = dry run (`cifix:`, `ready:`, `collect:`, `ledger:` lines).
- Conflicts: a CONFLICTING non-Renovate PR without a live heartbeat gets one plain `git merge origin/main` per main SHA in a temp worktree with the `okf` merge driver (newer `generated:` wins, not one >5 min in the future, HOM-1609), `run_checks.py`, plain push; on failure the in-process pr-watch `scan` hands it off (handoff-par when present).
- Two exceptions (HOM-2207), as a laptop session has no heartbeat in CT 103: (1) label `hold` → no plain merge and no conflict session, on this or any later main; the conflict notice stays and says so; label removed → the next run acts. (2) The conflict session's prompt forbids a „Dla właściciela” merge ask and the label `czeka-na-właściciela` unless „Orca review” is PASS on the current head SHA. The red CI loop has its own `hold` rule (below).
- iPhone notices (HA webhook, `~/.config/homelab/ha-pr.webhook`; since HOM-1240 the URL is the gate `http://192.168.51.25:8206/api/webhook/<id>`, because the agent firewall blocks CT 103 → HA; `send()` then adds `Bearer` from `~/.config/homelab/bramka-token`, missing file → log `webhook: brak-tokenu-bramki`): merged (once per PR, Renovate skipped, merges older than 24 h are not news: HOM-1204), auto-fixed, conflict (once per main SHA), red CI given up (once per PR), green PR ready (MERGEABLE, CI green, REVIEW_PASS of the head ≥ 10 min old, once per SHA). The ready notice is dropped when `merge_guard_merges(n)`: merge-guard's `.ai/platform/engine/merge-guard/kod/merge_guard/tryb.py` loaded by path, only `owns_merge(klasa, env, MERGE_GUARD_ENV)` called (`PR_POW_MERGE_GUARD_ENV`, default `/etc/default/merge-guard`; class from `pr-etykiety klasa()`); true for A/B unless the fuse `SHADOW_MODE=all`; any error → notice kept.
- Red CI loop (HOM-397): non-draft non-Renovate red head → `CI_FAILED` once per SHA; live heartbeat → pr-watch note with trimmed `--log-failed` (`ci-notes.json`); else `handoff --model sonnet --domain ci`, max 1 per run (`AUTOFIX_STARTED`; refusal retried after 15 min, same red head after 3 h = failed attempt); after 3 attempts or no HOM-xx → `AUTOFIX_GAVE_UP`, label `czeka-na-właściciela` + „Dla właściciela” comment (`linear comment --key autofix:<pr>:<sha>`). Label `hold` without a live heartbeat (HOM-2228): no `--domain ci` session and no give-up ask; `CI_FAILED` and a live session's note stay; label removed → the next run acts.
- No review starts (K7, HOM-855): the old sweep, eval retries and K3–K6 switches are gone; `test_pr_powiadomienia.NoReviewStarts` checks the only `pr-review` call is the collect. Old `stan.json` keys `review`, `exit6` are dropped on the first run.
- Draft → ready: an open non-Renovate draft whose head CI is green for `DRAFT_AFTER_MIN` (20) gets `gh pr ready` once per head SHA (`stan.json` `ready`), failure retried after `RETRY_MIN` (30). merge-guard only holds drafts at its entry gate.
- `po-ci …` is a no-op, exit 0 (HOM-856): kept only for old pr-watch hook copies in other clones; nothing spawns it, a green draft waits for the draft sweep above. Each non-`--proba` run removes the waiter's leftovers `po-ci-*.lock` and `po-ci.log` from the state dir (log key `po_ci_removed`).
- Collect (HOM-758, merge-guard executor's safety net): an open non-Renovate PR whose review status („Orca review”/„Orca review B”) is still pending „Recenzja trwa (przebieg <run8>)” gets `PR_REVIEW_IF_DONE=1 pr-review --result <run8>` (log `collect-<run8>.log`); running or limit-stopped → exit 10, asked next run; once per run (`stan.json` `collect`, 7 days), skipped when the ledger has the run or `ps` shows a collector; max 4 per run, error retried after 30 min, run deadline `RUN_BUDGET_S` 1500 s (HOM-728).
- File list for the class (`pr_klasa`): `gh --jq` lines split on `\n` only, file names may hold raw U+2028/U+2029/U+0085 (HOM-1196).
- Owner merges (HOM-494): a merged PR with `Closes HOM-xx` and no `PR_MERGED` for pr+head SHA, merged 10 min–6 h ago → `PR_MERGED` (source `pr-powiadomienia`).
- OKF merge driver: `git config merge.okf.driver "/usr/local/bin/pr-powiadomienia okf-merge %O %A %B"`.
- Tests never read the host's `/etc/default/merge-guard` (HOM-823): the suite points `MERGE_GUARD_ENV` at an empty temp file.
