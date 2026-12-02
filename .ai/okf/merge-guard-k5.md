---
type: Workflow
description: merge-guard K5 - the MERGE_GUARD_AUTOMERGE switch, merge-guard merging classes A and B through automerge (success first, keys, failed merge = nieznane), the class B deploy delegated to homelab-renowacja and read back (deploy, smoke, rollback keys), the old automerge and PR timer stepping back, panel and rollback.
domain: agent-factory
code_refs: [scripts/agent/merge_guard/wdrozenie.py, scripts/agent/merge_guard/executor.py, scripts/agent/merge_guard/tryb.py, scripts/agent/test_merge_guard_automerge.py, scripts/agent/automerge, deploy/claude-usage/pr-powiadomienia]
docs: [deploy/merge-guard/README.md]
generated: {by: claude-code/homelab, at: 2026-12-02T00:40:00Z}
stale_after: "2027-03-01"
---
# merge-guard K5: merge and deploy of classes A and B (HOM-824)

Part of [merge-guard](merge-guard.md); live classes and keys: [merge-guard-k3](merge-guard-k3.md). Deploy worker: [updates-deploy](updates-deploy.md) (renowacja). Old merge path: [pr-review](pr-review.md) (automerge), [pr-timer](pr-timer.md).

## Facts
- Switch `MERGE_GUARD_AUTOMERGE` in `/etc/default/merge-guard`, read every tick like the live list (`tryb.automerge_on`, file wins as a whole, only `1` turns it on, default off, fuse `SHADOW_MODE=all` wins). `tryb.merging_classes` = live classes ∩ {A, B}; `tryb.owns_merge(klasa, env, path)` is the one test used by the executor, `automerge` and `pr-powiadomienia`. Class C is never in it. K4 (`MERGE_GUARD_LIVE_CLASSES`) stays as it is when K5 is turned off.
- Order: the engine's MERGE marks `mg:<pr>:<sha>:scalenie:merge:<n>` (outcome `automerge`) and the reporter writes `success`; on the next tick (WAIT on `scalenie`) the executor runs `scripts/agent/automerge <pr>` with `MERGE_GUARD_EXECUTOR=1`, `AUTOMERGE_GH`, `AUTOMERGE_LOG=/var/lib/merge-guard/automerge.jsonl`, under key `mg:<pr>:<sha>:automerge` written (outcome `starting`) before the call. Heads handed over in K4 get merged by K5 the same way once the switch is on.
- automerge keeps its contract: every gate checked again, squash pinned with `--match-head-commit`, PR_MERGED in the ledger. The merge counts only when `GET pulls/<n>` says `merged`; exit 0 with the PR unread stays `starting` and `follow` settles it by reading the PR (also after a crash). Never a blind retry (WF-07).
- A failed merge (exit 3 kill switch, 4 refused / branch behind main, 5 conflict or new commit, timeout, API error) is a stored `nieznane` of `scalenie`, never FAIL: no fix round burns. Engine RETRY → `mg:<pr>:<sha>:automerge:retry`; the second `nieznane` → ESCALATE (`action_required`, „Dla właściciela” with the reason). The reporter keeps `success` on a RETRY of `scalenie`. A new head (branch updated by the PR timer's conflict merge or a session) starts the flow again.
- After the merge: one entry per merged PR in `executor.json` `wdrozenia` (`wdrozenie.py`, kept: open ones + 20 newest closed). Class A: `mg:<pr>:<merge_sha>:deploy` = `nie_dotyczy`. Class B: dirs = PR files `deploy/<dir>/…` ∩ renowacja's `SCALENIA | KOMPONENTY | RECZNE` (loaded from `scripts/smoke/renowacja.py`, no copy); none → `nie_dotyczy` (scripts act from main), else `deploy` = `renowacja`.
- Delegation, not a second deployer: renowacja deploys every merge (HOM-582, :20/:50), smokes and on ❌ rolls back at once (`app-rollback`/`deploy-rollback`) and opens the owner's Linear issue. merge-guard never runs `wdroz.py` or a rollback: a second app-rollback would undo the previous good deploy or be refused.
- `follow` (every tick, before the PR list, also with no live class, `MERGE_GUARD_AUTOMERGE=0` or a Claude pause) reads OWNER comments of the merged PR newer than the merge −60 s and parses renowacja's first line `<emoji> `renowacja`: `<dir>` …` (`wdrozenie.verdict`): `wdrożony` (✅ or ⚠️ drift) PASS, `po wdrożeniu nie przeszedł` FAIL + rollback `ok` (`, wycofany`), `failed` (`wycofanie się nie udało`) or `brak`, `niewdrożony` / `wstrzymany` not deployed, `bez automatycznego wdrożenia` manual; `Zadanie: <url>` = renowacja's issue. Every dir answered, or 8 h (`TIMEOUT`) → `mg:<pr>:<merge_sha>:smoke` (PASS, FAIL, `niewdrozone`, `reczne`, `nieznane`) and after a FAIL `…:rollback` (ok, failed, brak). No new Linear issue: the checklist links renowacja's.
- Checklist after the merge: the PR's `<!-- merge-guard:checklist -->` comment (id taken at merge time from the facts or `report.json`) is rewritten by `Reporter.note` (PATCH, POST if gone) when its text changes: merge SHA, deploy per dir, smoke, rollback, „Dla właściciela” on anything but PASS; 3 failed writes of one text stop it.
- Log: `executed: true` lines with action `AUTOMERGE` (`merged`/`nieudane`), `DEPLOY`, `SMOKE`, `ROLLBACK`, each with its key; deploy lines carry `sha` = merge SHA and `head`. Snapshot: `automerge`, `merging`; rows `k5`. Panel `/api/status`: `automerge` {on, classes} (env file per request) and `deploys` (newest 10 from `executor.json`, no comment ids); page section „Scalenia i wdrożenia (K5)”.
- Old paths: `automerge` without `MERGE_GUARD_EXECUTOR=1` refuses (exit 4, log `merge-guard`) a class merge-guard merges, after its checks; `--check` answers. `pr-powiadomienia` (never merges) drops the „PR gotowy” notice for those PRs. Any unreadable switch or class keeps the old behaviour.

## Do
- Turn on: `ssh pve-op deploy claude-usage` (timer), `main-ro` to origin/main, then `MERGE_GUARD_AUTOMERGE=1` in `/etc/default/merge-guard` (README „Włączenie K5”). Off at once: set it to `0` or delete the line; the next tick (≤ 5 min) merges nothing, open deploy entries are still followed.
- State: `jq .wdrozenia /var/lib/merge-guard/executor.json`; tests `python3 scripts/agent/test_merge_guard_automerge.py`.

## Don't
- Don't run a deploy, smoke or rollback from merge-guard; don't merge class C; don't change `renowacja.py` comment wording without `test_merge_guard_automerge.py` (it feeds renowacja's real output to the parser).
- CT 104 has no `/etc/default/merge-guard`: an `automerge` run there does not see K5. Sessions don't merge A/B themselves while K5 is on; a double call only fails the second merge (pinned SHA).
