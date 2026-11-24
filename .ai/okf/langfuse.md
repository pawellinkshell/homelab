---
type: Module
description: Langfuse in CT 110 for LLM agent traces; langfuse-import sends CT 103 sessions every 10 min, tags HOM-xx and domain.
domain: agent-factory
code_refs: [deploy/langfuse/**, scripts/agent/langfuse-import, scripts/agent/test_langfuse_import.py, deploy/claude-usage/ct103-langfuse.timer]
docs: [docs/langfuse.md, deploy/langfuse/README.md]
generated: {by: claude-code/homelab, at: 2026-11-24T02:30:00Z}
stale_after: "2027-02-21"
---
# Langfuse: LLM agent traces

Part of [event-ledger](event-ledger.md) (observability of agent work); costs also in [token-economy](token-economy.md).

## Facts
- CT 110 `langfuse` (HOM-519), `192.168.51.27`, MAC `BC:24:11:6C:10:27`, 4 GiB + 1 GiB swap, 32 GB. `langfuse-web` has `mem_limit: 1g` and `NODE_OPTIONS=--max-old-space-size=768`: with 768m it ran out of Node heap at start and restarted in a loop (2026-11-23). Created by `deploy/langfuse/utworz-ct.sh` (agent via one `ssh pve-ask` call with `git archive`, as CT 109, which also copies the project keys to CT 103; or root on pve; reuses `deploy/krytyczne/ct/setup.sh`). Stack `/opt/langfuse` via `ssh pve-op app-deploy langfuse` (pve-op `APP_CTS` has `110`).
- Stack: Langfuse v4 web + worker, ClickHouse, Postgres, Redis, MinIO; only `192.168.51.27:3000` published. `TELEMETRY_ENABLED=false`, `AUTH_DISABLE_SIGNUP=true`. Secrets only in `/opt/langfuse/langfuse.env` (600, random, made by the script; names in `langfuse.env.example`).
- Project „Agenci”, org „Homelab” come from `LANGFUSE_INIT_*`. CT 103 key: `~/.config/homelab/langfuse-ct103` (`LANGFUSE_PUBLIC_KEY=`, `LANGFUSE_SECRET_KEY=`, optional `LANGFUSE_HOST=`). One key per source.
- `scripts/agent/langfuse-import` (timer `ct103-langfuse.timer` every 10 min → `ct103-zadanie@langfuse`, from main-ro): reads new transcript lines from stored byte offsets (`~/.local/state/homelab/langfuse-import.json`) and POSTs OTLP JSON to `/api/public/otel/v1/traces` in batches of 200 spans (Langfuse 4 runs `events_only`: `/api/public/ingestion` accepts only scores, "Event type not accepted"). Trace id = sessionId without dashes; span ids = sha256 of message.id (generation, content blocks merged), tool_use id (tool, parent = its generation) and prompt uuid (span "polecenie"). Trace name, tags, session and metadata go on every span (tags and name left out when the run has none for that session, e.g. a flushed tool call); trace name and input come from the first prompt only when the main transcript is read from offset 0 (never from `/subagents/` files, which carry the parent sessionId). A tool span is sent with its result; calls still waiting are kept in the state under `_pending` and sent without a result (level WARNING) after 2 days. Offsets advance only after the request succeeded (`partialSuccess.rejectedSpans` is logged, not resent); a file shorter than its offset is re-read from 0. `--proba` builds without sending; first run takes files changed in `--dni 7`.
- `ct103-langfuse.timer` has `RandomizedDelaySec=120` (HOM-544), so it does not start in the same second as the other 5-minute CT 103 timers.
- Tags: `HOM-xx` from branch, worktree path or handoff log; domain from the handoff log; `ct103`. Name: handoff session name, else first prompt line. USD = `line_usd` of `deploy/claude-usage/task-cost` (API price estimate).
- Backup: CT disk in nightly vzdump. Updates: unattended-upgrades (CT 110 in its manifest), Renovate on the compose file.
- Why transcript import, not OpenTelemetry: Claude Code OTel exports metrics and log events, no traces; Langfuse OTLP takes traces only, so the importer builds the spans itself.
- Not yet connected: Cezar runs (CT 104), `claude -p` services in CT 101 (HOM-520).

## Invariants
- LAN only; no Langfuse Cloud, no export outside the house.
- Never print `langfuse.env` or the CT 103 key file.
