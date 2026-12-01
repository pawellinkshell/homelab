---
type: Workflow
description: merge-guard, the new PR review dispatcher (K0 shadow mode only), its flow, states, limits, merge-guard.service and the read-only panel on CT 103 :8090.
domain: agent-factory
code_refs: [scripts/agent/merge_guard/**, scripts/agent/test_merge_guard.py, scripts/agent/test_merge_guard_shadow.py, scripts/agent/test_merge_guard_web.py, deploy/merge-guard/**]
docs: [deploy/merge-guard/README.md]
generated: {by: claude-code/homelab, at: 2026-12-01T17:07:22Z}
stale_after: "2027-03-01"
---
# merge-guard (HOM-811)

Related: [pr-review](pr-review.md) (the live system, unchanged and still deciding about PRs), [ai-capacity](ai-capacity.md).

## Facts
- Step K0 only: shadow mode. It reads open PRs and logs decisions; no GitHub, Linear, agent or merge writes. Steps K1–K7 are not built.
- `engine.decide(facts, now, signal)` is stateless and pure: one next action per PR head; stages never call each other. `decide_queue` applies one limit hold to all PRs.
- Flow: `wejscie` (class A/B/C, model-prompt paths) → `ci` + `run_checks` in parallel → `recenzja_claude` + `recenzja_codex` (all classes) → `ewaluacja` (model-prompt only, never next to a review) → `scalenie` (A/B `MERGE` = automerge; C `ASK_OWNER_MERGE`) → `wdrozenie` (B: trigger `homelab-renowacja`, not automerge).
- Four result states: `PASS`, `FAIL`, `nieznane`, `LIMIT`; `state_from_exit`: 0, 1, 7, anything else = `nieznane`.
- New SHA: only results of the head count. Burned rounds = SHAs with a pre-merge FAIL; the 5th (`MAX_ROUNDS`) escalates and no review starts without `extra_rounds`.
- `FAIL` → one `RETURN_FOR_FIX` per SHA, at once (does not wait for the parallel stage); on `wdrozenie` → `ESCALATE`.
- `nieznane` → one `RETRY`; the second in a row for (PR, SHA, stage) → one `ESCALATE`; `LIMIT` in between keeps the streak.
- `LIMIT` → `HOLD_LIMIT` for the whole queue until the reset (unknown reset: newer free claude-usage reading, once in a row, else 5 h). No retry, no escalation.
- One-time actions carry `Decision.keys`; an executor puts them into `Facts.done`. K0 has no executor, so `done` is empty.
- Sources (read only): `gh api --method GET` (pulls, files, `actions/runs?head_sha=` for `pr-checks.yml` because the agent token cannot read check runs, commit statuses `Cezar review` / `Cezar review B`, PR comments for older FAIL rounds), etap2 result files (never computed here), `/var/lib/claude-usage/usage.json`, class rules of the checkout (`pr-etykiety` `klasa()`, matrix `model-prompt`).
- Not read in K0: eval, deploy worker, merged PRs; CI keeps one snapshot per SHA.
- Run: `python3 -m merge_guard [--once] [--interval S]` with `scripts/agent` on `PYTHONPATH`. Env: `SHADOW_MODE` (only `0` leaves shadow, and K0 refuses it), `MERGE_GUARD_LOG`, `MERGE_GUARD_INTERVAL` (≥ 30, default 300), `MERGE_GUARD_GH`, `MERGE_GUARD_ETAP2_DIR`, `MERGE_GUARD_USAGE`.
- Exit codes: 0 done (also: code or class rules changed, systemd restarts), 2 bad usage, `SHADOW_MODE=0` or no gh, 3 a read failed (`--once`).
- Unit `deploy/merge-guard/merge-guard.service` (CT 103, user `claude`, code from `main-ro`, log `/var/lib/merge-guard/decisions.jsonl`); no manifest: the owner installs it (README).
- Smoke: stack `merge-guard` in `scripts/smoke/smoke.py` (`usluga_lokalna`, local `systemctl is-active` in CT 103) has one row per unit, `merge-guard.service` and `merge-guard-ui.service` (HOM-813): no unit file = SKIP, installed and not active = FAIL. After the merge: `ssh pve-op deploy smoke`.
- Snapshot (HOM-813): every tick that read the PR list rewrites `state.json` next to the log (open PRs with title, class, stage statuses, `unknown` streaks, rounds and their budget `max_rounds`, action, queue hold); a status change shows there even when no log line is due.

## Panel (HOM-813)
- `merge_guard/web.py` + `panel.html`, unit `merge-guard-ui.service` (CT 103, `http://192.168.51.15:8090`, no login, LAN only, owner installs; `ProtectSystem=strict`, no StateDirectory). Standard library only; also `python3 -m scripts.agent.merge_guard.web` from the repo root.
- `GET /` polls `GET /api/status` every 3 s: `claude`, `prs`, `decisions` (newest 50 of the last 256 KiB; missing, empty or cut log = fewer lines, never 500), `snapshot` (stale after 2 intervals + 60 s), `mode` (`LIVE` only if the snapshot or log, else `SHADOW_MODE`, says so). Other paths 404, other methods 501.
- Page: one track per PR (parallel stages as a passing loop, lit where passed), owner rows first, then fixes; Renovate and drafts collapsed. System fonts only; redraws a part only when its data changed; stacks under 1100 px.
- Account: `CLAUDE_CONFIG_DIR` re-read per request from `/etc/default/merge-guard`, else the process env, else claude-usage's default. Plan `Pro`/`Max`/`unknown` from `claudeAiOauth.subscriptionType`, else `.claude.json` `oauthAccount.organizationType`.
- Usage: `fetch_usage()` of `deploy/claude-usage/claude-usage` (module loaded, script not run), cached per login file (path, mtime, size) for `MERGE_GUARD_UI_USAGE_TTL` (60 s, min 10); errors are cached too and show as `nieznane`. `LIMIT` = a window fully used (`sources.used_up`); errors name only type or HTTP code, never file text.
- The dispatcher still reads `usage.json` (default account): its hold can belong to another account than the panel shows.
- Env: `MERGE_GUARD_UI_PORT` (8090), `MERGE_GUARD_UI_HOST`, `MERGE_GUARD_UI_ENV_FILE`; exit 2 on bad settings; exits 0 on a code change (systemd restarts).

## Do
- Logs: `journalctl -u merge-guard.service` (panel: `-u merge-guard-ui.service`); tests: `python3 scripts/agent/test_merge_guard.py`, `…_shadow.py`, `…_web.py`.

## Don't
- No write call in K0: every command passes `sources.check_read_only`.
- The panel stays read-only: no GitHub or Linear call, no process, no file write; no token in any reply or log.
- Don't change `pr-review`, `etap2` or `automerge` for merge-guard before the cutover.
