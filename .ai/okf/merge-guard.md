---
type: Workflow
description: merge-guard, the new PR review dispatcher (shadow mode; K2 adds entry gates and the GitHub check + checklist comment behind a flag), its flow, states, Claude limit pause, merge-guard.service, the read-only panel on CT 103 :8090 and the one-time label cleanup.
domain: agent-factory
code_refs: [scripts/agent/merge_guard/**, scripts/agent/test_merge_guard.py, scripts/agent/test_merge_guard_shadow.py, scripts/agent/test_merge_guard_web.py, scripts/agent/test_merge_guard_cleanup.py, scripts/agent/test_merge_guard_github.py, deploy/merge-guard/**]
docs: [deploy/merge-guard/README.md]
generated: {by: claude-code/homelab, at: 2026-12-01T20:24:43Z}
stale_after: "2027-03-01"
---
# merge-guard (HOM-811, HOM-816, HOM-818)

Related: [pr-review](pr-review.md) (the live system, unchanged and still deciding about PRs), [ai-capacity](ai-capacity.md).

## Facts
- Shadow mode only (K0 skeleton HOM-811, K1 rules HOM-816, K2 gates and report HOM-818): it reads open PRs and logs decisions; no Linear, agent, eval, merge or deploy writes. No write mode exists (`SHADOW_MODE=0` is refused). The one external write is the K2 report (below), off unless `MERGE_GUARD_GITHUB_REPORT=1`.
- `engine.decide(facts, now, signal)` is stateless and pure: one next action per PR head; stages never call each other. `decide_queue` shares the limit pauses (`limit_holds`) across all PRs.
- Entry gates (K2, `engine.entry_gates`, action `HOLD_GATE` on `wejscie`, nothing later starts): draft, label `wip`, label `hold`, and `Depends-On: #N` (PR body, several lines or refs, `.../pull/N` links; HTML comments and the PR itself ignored; max 10) whose PR is not merged (open, closed unmerged or unreadable all hold: `czeka na scalenie #N`). Label `guard:override` lets `wip`/`hold`/`Depends-On` through, never a draft, a FAIL or the round limit; the decision log then carries `override: true`, `override_gates`, `override_reason` and `ts` once per change. A label with nothing to override leaves no trace. Renovate stays `SKIP`.
- Flow: `wejscie` (class A/B/C, model-prompt paths) → `ci` + `run_checks` in parallel → `recenzja_claude` (every class) + `recenzja_codex` (class B only, `reviews_of`; for A/C it is not a step, its results and old FAILs are ignored, the snapshot says `nie_dotyczy`) → `ewaluacja` (model-prompt only, never next to a review) → `scalenie` (A/B `MERGE` = automerge; C `ASK_OWNER_MERGE`) → `wdrozenie` (B: trigger `homelab-renowacja`, not automerge).
- Four result states: `PASS`, `FAIL`, `nieznane`, `LIMIT`; `state_from_exit`: 0, 1, 7, anything else = `nieznane`.
- New SHA: only results of the head count. Burned rounds = SHAs with a pre-merge FAIL; the 5th (`MAX_ROUNDS`) escalates and no review starts without `extra_rounds`.
- `FAIL` → one `RETURN_FOR_FIX` per SHA, at once (does not wait for the parallel stage); on `wdrozenie` → `ESCALATE`.
- `nieznane` → one `RETRY`; the second in a row for (PR, SHA, stage) → one `ESCALATE`; `LIMIT` in between keeps the streak.
- `LIMIT` pauses only what spends it. Claude pause (`CLAUDE_STAGES` = `recenzja_claude`, `ewaluacja`; sources: claude-usage reading and `LIMIT` results of those two): no new START/RETRY; the other reviewer of the step goes on, and `ci`, `run_checks`, `recenzja_codex`, `scalenie`, `wdrozenie`, escalations and returns decide as without it. `HOLD_LIMIT` only when a step has nothing else to do (names the paused stages).
- The current reading beats the old result: used up → pause until its reset; free and newer than the result → over at once, whatever reset the result named (account switch), for up to `FREE_RESUMES` (2) `LIMIT`s in a row, then reset time or 5 h. No fresh reading: reset time or 5 h.
- A `LIMIT` of any other stage (Codex „Cezar review B”) pauses only that stage across the queue, until its reset or 5 h; claude-usage says nothing about it.
- The log writes one `HOLD_LIMIT` line per (until, reason), again only when another PR joins.
- One-time actions carry `Decision.keys`; an executor puts them into `Facts.done`. Shadow mode has no executor, so `done` is empty.
- Sources (read only): `gh api --method GET` (pulls, files, `actions/runs?head_sha=` for `pr-checks.yml` because the agent token cannot read check runs, commit statuses `Cezar review` / `Cezar review B`, PR comments for older FAIL rounds), etap2 result files (never computed here), `/var/lib/claude-usage/usage.json`, class rules of the checkout (`pr-etykiety` `klasa()`, matrix `model-prompt`).
- K2 report (`github_reporter.py`, only when `MERGE_GUARD_GITHUB_REPORT=1`, default 0): one `merge-guard` status (check) per (PR, head SHA) and one checklist comment per PR (hidden marker `<!-- merge-guard:checklist -->`, found in the comments the source already reads, author OWNER, changed by `PATCH`, never duplicated). States: `in_progress` (tests, reviews, gate hold, Claude pause), `success` (all gates passed: `MERGE`/`DEPLOY`, Renovate = „nie dotyczy”), `failure` (FAIL, or the 5 rounds used up: `Decision.exhausted`), `action_required` (owner asks, `nieznane` twice). Never `neutral`: it satisfies a required check. Owner decision (HOM-818): no GitHub App. The default `MERGE_GUARD_CHECK_KIND=status` writes a commit status with the context `merge-guard` (`POST statuses/<sha>`; `pending` for in_progress and owner waits, so a required status never passes on them); Branch Protection treats it like a check run. `checkrun` and `auto` (check run first, status on a 401/403/404, remembered in `report.json`) exist only for a future GitHub App token: a PAT cannot write check runs. Idempotent: `report.json` (next to the log) keeps the content signature per PR head and the comment id, so no write on an unchanged state, also after a restart; nothing time-dependent is rendered; a target that failed 3 times with one content is left alone until it changes. A failed write is logged, never stops decisions. Draft and Renovate get a check but no comment. Allowed writes: `check_write` (POST statuses/<sha>, POST/PATCH check-runs for the opt-in kinds, POST issues/N/comments, PATCH issues/comments/id); the checklist shows the Claude plan (`account.py`, same source as the panel).
- Not read yet: eval, deploy worker, merged PRs; CI keeps one snapshot per SHA.
- Run: `python3 -m merge_guard [--once] [--interval S]` with `scripts/agent` on `PYTHONPATH`. Env: `SHADOW_MODE` (only `0` leaves shadow, and it is refused), `MERGE_GUARD_GITHUB_REPORT`, `MERGE_GUARD_CHECK_KIND` (status default, checkrun, auto), `MERGE_GUARD_UI_ENV_FILE`, `MERGE_GUARD_LOG`, `MERGE_GUARD_INTERVAL` (≥ 30, default 300), `MERGE_GUARD_GH`, `MERGE_GUARD_ETAP2_DIR`, `MERGE_GUARD_USAGE`.
- Exit codes: 0 done (also: code or class rules changed, systemd restarts), 2 bad usage, `SHADOW_MODE=0` or no gh, 3 a read failed (`--once`).
- Unit `deploy/merge-guard/merge-guard.service` (CT 103, user `claude`, code from `main-ro`, log `/var/lib/merge-guard/decisions.jsonl`, `EnvironmentFile=-/etc/default/merge-guard` like the panel, so both see the same account and flags); no manifest: the owner installs it (README). Branch Protection requires `merge-guard` only after the service runs and reports (README).
- Smoke: stack `merge-guard` in `scripts/smoke/smoke.py` (`usluga_lokalna`, local `systemctl is-active` in CT 103) has one row per unit, `merge-guard.service` and `merge-guard-ui.service` (HOM-813): no unit file = SKIP, installed and not active = FAIL. After the merge: `ssh pve-op deploy smoke`.
- Snapshot (HOM-813): every tick that read the PR list rewrites `state.json` next to the log (open PRs with title, class, stage statuses, `unknown` streaks, rounds and their budget `max_rounds`, action, `hold` = the Claude pause); a status change shows there even when no log line is due.

## Panel (HOM-813)
- `merge_guard/web.py` + `panel.html`, unit `merge-guard-ui.service` (CT 103, `http://192.168.51.15:8090`, no login, LAN only, owner installs; `ProtectSystem=strict`, no StateDirectory). Standard library only; also `python3 -m scripts.agent.merge_guard.web` from the repo root.
- `GET /` polls `GET /api/status` every 3 s: `claude`, `prs`, `decisions` (newest 50 of the last 256 KiB; missing, empty or cut log = fewer lines, never 500), `snapshot` (stale after 2 intervals + 60 s; `github_report` says whether the report is on); every PR row has `gates`, `override`, `draft`, `mode` (`LIVE` only if the snapshot or log, else `SHADOW_MODE`, says so). Other paths 404, other methods 501.
- Page: one track per PR (parallel stages as a passing loop, lit where passed), owner rows first, then fixes; Renovate and drafts collapsed. System fonts only; redraws a part only when its data changed; stacks under 1100 px.
- Account: `CLAUDE_CONFIG_DIR` re-read per request from `/etc/default/merge-guard`, else the process env, else claude-usage's default. Plan `Pro`/`Max`/`unknown` from `claudeAiOauth.subscriptionType`, else `.claude.json` `oauthAccount.organizationType`.
- Usage: `fetch_usage()` of `deploy/claude-usage/claude-usage` (module loaded, script not run), cached per login file (path, mtime, size) for `MERGE_GUARD_UI_USAGE_TTL` (60 s, min 10); errors are cached too and show as `nieznane`. `LIMIT` = a window fully used (`sources.used_up`); errors name only type or HTTP code, never file text.
- The dispatcher reads `usage.json` anew on every tick (nothing kept), only the default account `~claude/.claude`: after a new login there it follows once claude-usage rewrites the file (timer every 5 min) and the next tick runs, no restart. A `CLAUDE_CONFIG_DIR` account of the panel is not seen by the dispatcher.
- Panel wording: the queue line speaks about the Claude stages only; the rest of the queue goes on.
- Env: `MERGE_GUARD_UI_PORT` (8090), `MERGE_GUARD_UI_HOST`, `MERGE_GUARD_UI_ENV_FILE`; exit 2 on bad settings; exits 0 on a code change (systemd restarts).

## Label cleanup (HOM-816, one-time, owner)
- `scripts/agent/merge_guard/cleanup_labels.py [--dry-run | --apply]` lists (default) or deletes the GitHub labels `obszar:*` through `gh api`, then reads the list back. Exit 0 done, 1 a label is still there, 2 usage or no gh, 3 list not read. `pr-etykiety` no longer sets the group. Linear `Obszar/<x>` labels are live and not touched.

## Do
- Logs: `journalctl -u merge-guard.service` (panel: `-u merge-guard-ui.service`); tests: `python3 scripts/agent/test_merge_guard.py`, `…_shadow.py`, `…_web.py`, `…_cleanup.py`, `…_github.py`.

## Don't
- Reads pass `sources.check_read_only`, the K2 writes `github_reporter.check_write`; no other write call. Beyond those, the only writer in the folder is the owner-run `cleanup_labels.py`; nothing imports it (test).
- Don't turn the K2 report into agent, eval, merge or deploy starts; don't make `merge-guard` a required check before the cutover (eval and deploy are not read yet: a model-prompt PR stays `in_progress`).
- The panel stays read-only: no GitHub or Linear call, no process, no file write; no token in any reply or log.
- Don't change `pr-review`, `etap2` or `automerge` for merge-guard before the cutover.
