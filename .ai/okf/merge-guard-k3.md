---
type: Workflow
description: merge-guard K3, class C run live - the MERGE_GUARD_LIVE_CLASSES switch, the executor's actions and exit-code facts, idempotency keys in executor.json, watchdog, log and panel modes, rollback.
domain: agent-factory
code_refs: [scripts/agent/merge_guard/executor.py, scripts/agent/merge_guard/tryb.py, scripts/agent/merge_guard/_eval.py, scripts/agent/test_merge_guard_executor.py]
docs: [deploy/merge-guard/README.md]
generated: {by: claude-code/homelab, at: 2026-12-01T22:04:27Z}
stale_after: "2027-03-01"
---
# merge-guard K3: class C live (HOM-819)

Part of [merge-guard](merge-guard.md) (flow, states, limit pause, report). The old path for classes A and B: [pr-review](pr-review.md), [pr-timer](pr-timer.md).

## Facts
- Switch `merge_guard/tryb.py` (stdlib, no relative imports; the PR timer loads it by path): `MERGE_GUARD_LIVE_CLASSES` (comma list) read on every tick from `/etc/default/merge-guard` (`MERGE_GUARD_UI_ENV_FILE`); once the file exists it wins as a whole (a key missing there is empty, so removing `C` ends live mode next tick, no restart), else the process env. Only `C` counts (`ALLOWED`); A/B/unknown are ignored and named in the start line. `SHADOW_MODE=all` in the file or the env = fuse, all shadow.
- A PR is live when its intake passed with a live class (`__main__.is_live`); drafts, Renovate and unread PRs never are. Per tick: `executor.forget` (closed PRs), `executor.augment` (keys into `done`, stored results, eval reading, watchdog), `decide_queue`, `executor.execute` per live decision, log, snapshot, report. A live PR is always reported (check + checklist), also with `MERGE_GUARD_GITHUB_REPORT=0` (then only live PRs).
- Executor actions: START/RETRY `run_checks` → detached `scripts/agent/etap2 <PR>`; START/RETRY `recenzja_claude` → `linear get HOM-xx` (title or body) into `issue-HOM-xx.md`, `pr-review <PR> --issue-file F --no-wait` with `PR_REVIEW_GLOWICA=<sha>`, `PR_REVIEW_EWALUACJA=none` (eval after the review), RETRY adds `PR_REVIEW_PONOWKA=<sha>` (pr-review accepts it only for a head whose one run ended without a verdict, else exit 6 → `exists`, watchdog); then detached `pr-review --result <run>`; START/RETRY `ewaluacja` → `ewaluacja_pr.zapewnij` (`_eval.py`), read every tick by `ewaluacja_pr.stan` once the review passed (przeszla/niepotrzebna PASS, odmowa FAIL, trwa running); `ci`/`wejscie` → `noop` key; RETURN_FOR_FIX, ESCALATE, ASK_OWNER_MERGE → `reported` key (the reporter writes `failure` / `action_required` and the checklist line „Dla właściciela”); MERGE/DEPLOY → refused, never run.
- pr-review start exits → facts (`review_outcome`): 0 + `started run` → started; 6 → `exists`; 12 → no key (next tick); 7 → LIMIT; 8 → FAIL (form or stage 2); 5, 3, 4, timeout, other → `nieznane` (the second one escalates). A raised start error → stored `nieznane`.
- Idempotency: `executor.json` next to the log keeps `keys` (`mg:<pr>:<sha>:<stage>:<action>:<n>`, `mg:<pr>:<sha>:return`, `mg:<pr>:rounds:<n>`; written with fsync before the process starts, outcome `starting` → `started`/`exists`/`noop`/`result`/`reported`) and `results` (stored PASS/FAIL/`nieznane`/LIMIT). Watchdog: a started key with no running marker and no result newer than the key (also after exit 6) after `WATCHDOG` 30 min → stored `nieznane` (RETRY, then ESCALATE).
- `check_exec` allows only `python3 linear get HOM-n`, `etap2 <n>`, `pr-review <n> --issue-file F --no-wait`, `pr-review --result <run>`. Detached children survive restarts: unit `KillMode=process`.
- Log: live decisions `mode: live`; every executed action one more line `executed: true`, `key`, `outcome`. Snapshot: `mode` (`live` if any class is), `classes` {A,B,C: LIVE|SHADOW}, `live_classes`, `classes_text`; rows `mode`. Panel `/api/status`: `classes`, `classes_text`, `classes_notes` from the env file per request.
- Rollback: remove `C` from `/etc/default/merge-guard` (or `SHADOW_MODE=all`): next tick all shadow, the PR timer (asks class C heads again every 30 min, not handled) starts their reviews again. Order of the cutover: `ssh pve-op deploy claude-usage` (installed timer), unit reinstall (`KillMode=process`), then the switch. CT 104 sessions that run `pr-review` themselves are not stopped by the switch (only exit 6 on a head merge-guard reviewed).
