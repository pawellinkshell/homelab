---
type: Module
description: Langfuse in CT 110 for LLM agent traces; langfuse-import sends CT 103 sessions every 10 min, tags HOM-xx and domain.
domain: agent-factory
code_refs: [deploy/langfuse/**, scripts/agent/langfuse-import, scripts/agent/test_langfuse_import.py, deploy/claude-usage/ct103-langfuse.timer]
docs: [docs/langfuse.md, deploy/langfuse/README.md]
generated: {by: claude-code/homelab, at: 2026-11-23T22:18:24Z}
stale_after: "2027-02-21"
---
# Langfuse: LLM agent traces

Part of [event-ledger](event-ledger.md) (observability of agent work); costs also in [token-economy](token-economy.md).

## Facts
- CT 110 `langfuse` (HOM-519), `192.168.51.27`, MAC `BC:24:11:6C:10:27`, 4 GiB + 1 GiB swap, 32 GB. `langfuse-web` has `mem_limit: 1g` and `NODE_OPTIONS=--max-old-space-size=768`: with 768m it ran out of Node heap at start and restarted in a loop (2026-11-23). Created by `deploy/langfuse/utworz-ct.sh` (agent via one `ssh pve-ask` call with `git archive`, as CT 109, which also copies the project keys to CT 103; or root on pve; reuses `deploy/krytyczne/ct/setup.sh`). Stack `/opt/langfuse` via `ssh pve-op app-deploy langfuse` (pve-op `APP_CTS` has `110`).
- Stack: Langfuse v4 web + worker, ClickHouse, Postgres, Redis, MinIO; only `192.168.51.27:3000` published. `TELEMETRY_ENABLED=false`, `AUTH_DISABLE_SIGNUP=true`. Secrets only in `/opt/langfuse/langfuse.env` (600, random, made by the script; names in `langfuse.env.example`).
- Project „Agenci”, org „Homelab” come from `LANGFUSE_INIT_*`. CT 103 key: `~/.config/homelab/langfuse-ct103` (`LANGFUSE_PUBLIC_KEY=`, `LANGFUSE_SECRET_KEY=`, optional `LANGFUSE_HOST=`). One key per source.
- `scripts/agent/langfuse-import` (timer `ct103-langfuse.timer` every 10 min → `ct103-zadanie@langfuse`, from main-ro): reads new transcript lines from stored byte offsets (`~/.local/state/homelab/langfuse-import.json`), POSTs `/api/public/ingestion` in batches of 200. Trace id = sessionId; generation id = message.id (content blocks merged); span id = tool_use id (+ span-update with the result, ERROR when `is_error`). Offsets advance only after the request succeeded (events rejected one by one are logged, not resent); a file shorter than its offset is re-read from 0. Trace `timestamp` is sent only from the first line of a main transcript (never from `/subagents/` files, which carry the parent sessionId), so later runs do not move the trace start. `--proba` builds without sending; first run takes files changed in `--dni 7`.
- Tags: `HOM-xx` from branch, worktree path or handoff log; domain from the handoff log; `ct103`. Name: handoff session name, else first prompt line. USD = `line_usd` of `deploy/claude-usage/task-cost` (API price estimate).
- Backup: CT disk in nightly vzdump. Updates: unattended-upgrades (CT 110 in its manifest), Renovate on the compose file.
- Why transcript import, not OpenTelemetry: Claude Code OTel exports metrics and log events, no traces; Langfuse OTLP takes traces only.
- Not yet connected: Cezar runs (CT 104), `claude -p` services in CT 101 (HOM-520).

## Invariants
- LAN only; no Langfuse Cloud, no export outside the house.
- Never print `langfuse.env` or the CT 103 key file.
