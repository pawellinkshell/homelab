---
type: Module
description: Cost per agent task and per handoff session: task-cost tasks.json, handoff-cost, where the numbers come from.
domain: agent-factory
code_refs: [deploy/claude-usage/task-cost, scripts/agent/handoff-cost, scripts/tokeny/baseline.py]
docs: [docs/agent-eval.md, docs/audyt-tokenow-2026-11.md, docs/baseline-tokenow.md]
generated: {by: claude-code/homelab, at: 2026-11-25T08:13:30Z}
stale_after: "2027-02-11"
---
# Cost per task

Part of [token-economy](token-economy.md) (model, session length, cache).

## Check
- Cost per closed task (HOM-574): one row per HOM-xx in `tasks.json` (`task-cost`): tokens input/output/cache read/write, `usd` (API-price estimate), `sessions`, `runs`, `review_rounds`, `retries`, `ci_reruns` (ledger `CI_FAILED`/`verification.ci.failed` per issue), `by_model`, `share_pct` (share of the window's total usage) and `limit_week_pct` (≈ share × weekly limit used, from `usage.json`; approximation), `why` (reasons: ≥3 review rounds, ≥2 red CI, ≥4 sessions, ≥3 Cezar retries, Fable). Sources: CT 103 transcripts (same data Langfuse shows under tags HOM-xx, [langfuse](langfuse.md)), `cezar-api`, the [event ledger](event-ledger.md); no manual entry. Weekly post (P-HOM-16, `zdarzenie metryki --tydzien --opublikuj`, Monday 07:10) adds „5 najdroższych zadań i dlaczego” from `summary.top`. No hard per-task limit yet (measure a few weeks first).
- Cost per HOM task (HOM-175): `http://192.168.51.15:8770/tasks.json` (CT 103 `task-cost.timer`, daily); weekly in HOM-75 („Koszt zadań agentów”). USD there is an API-price estimate, not spend; real spend = extra-usage credits only.
- Homepage tile Agenci → Claude — limity (`claude-usage`); per-session numbers: `~/.claude/projects/**/*.jsonl` usage; Cezar: `cezar-api GET "/runs?limit=100"` (`costUsd`); `claude -p` services in CT 101 (Paperless, mail, questions) append `claude-koszty.jsonl` to their state dir, summed on the tile (HOM-348); one writer `zapisz_uzycie` in `deploy/pytania/claude_koszty.py`, byte-identical copies in `deploy/poczta/` and `deploy/paperless/terminy/` checked by tests (HOM-630).
- Token baseline per workflow and model (HOM-694, for HOM-695/HOM-706 before/after): `scripts/tokeny/baseline.py` reads the Orca run registry, Orca step files `<git dir>/orca/<run>-<node>.result` (input, cache read/write, output, thinking, tool calls, turns), CT 103 transcripts (`--transcripts`) and a saved `cezar-api GET /runs` (`--cezar`); per-run CSV/JSON plus median/p90 (nearest rank) per workflow and model, numbers only, deterministic. Gaps: Codex steps report no usage; a repeated node overwrites its `.result` (detail = last execution); Cezar has run totals only. Method and first numbers: `docs/baseline-tokenow.md`. The HOM-74 gate refuses running it on host state from an agent session: the owner runs it.
