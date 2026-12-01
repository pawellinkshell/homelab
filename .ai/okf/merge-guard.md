---
type: Workflow
description: merge-guard, the new PR review dispatcher (K0 shadow mode only), its flow, states, limits and merge-guard.service.
domain: agent-factory
code_refs: [scripts/agent/merge_guard/**, scripts/agent/test_merge_guard.py, scripts/agent/test_merge_guard_shadow.py, deploy/merge-guard/**]
docs: [deploy/merge-guard/README.md]
generated: {by: claude-code/homelab, at: 2026-12-01T16:00:00Z}
stale_after: "2027-03-01"
---
# merge-guard (HOM-811)

Related: [pr-review](pr-review.md) (the live system, unchanged and still deciding about PRs).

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
- Smoke: stack `merge-guard` in `scripts/smoke/smoke.py` (`usluga_lokalna`, local `systemctl is-active` in CT 103): no unit file = SKIP, installed and not active = FAIL.

## Do
- Logs: `journalctl -u merge-guard.service`; tests: `python3 scripts/agent/test_merge_guard.py` and `…_shadow.py`.

## Don't
- No write call in K0: every command passes `sources.check_read_only`.
- Don't change `pr-review`, `etap2` or `automerge` for merge-guard before the cutover.
