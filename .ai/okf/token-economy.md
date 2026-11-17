---
type: Policy
description: Keep the owner's Pro plan 5-hour limit alive. Measured 2026-11-06..12 in HOM-178.
code_refs: [.claude/settings.json, deploy/claude-usage/nadzorca, .claude/hooks/**, .claude/skills/model-routing/**, deploy/cezar/cezar.service, scripts/agent/handoff, scripts/agent/sesje-stan, deploy/claude-usage/task-cost]
docs: [docs/model-routing.md, docs/audyt-tokenow-2026-11.md, .claude/skills/model-routing/SKILL.md, docs/agent-eval.md]
updated: 2026-11-17 (HOM-341, HOM-344, HOM-345, HOM-339, HOM-305, HOM-219, HOM-218, HOM-183, HOM-185, HOM-175, HOM-197)
stale_after: 2027-02-11T00:00:00Z
---
# Models, effort, context and cache

## Facts
- Default now (owner 2026-11-12): Opus 5.5, effort medium, everywhere. CT 103 `~/.claude/settings.json`: `model: opus`, `effortLevel: medium`, `autoCompactWindow: 200000`. Cezar: `CLAUDE_CODE_EFFORT_LEVEL=medium` in `cezar.service`, model pinned per run/step (HOM-178).
- An unpinned model drifts: on 2026-11-10 the default became Fable 5.2 (2.5× Opus price). Always pass a model.
- Each request re-reads the whole context. Cache read is cheap (0.1×), cache write is not (1.25–2×). Cache TTL is 1 hour, per model.
- Cost drivers found: contexts of 150–860k tokens (85% of cost above 100k); resuming after > 1 h idle rewrites the whole context (63×, 142 USD in a week); 12 reviews on one PR (76 USD).
- Audit 2026-11-17 (HOM-339, `docs/audyt-tokenow-2026-11.md`): since 11-14 CT 103 ≈ 110 USD/day API-price, no request > 200k; cost = handoffs 57% (first 10 requests = 24% of a handoff), supervisor `homelab-ea` 20% (≈ 22 USD/day), owner chat 21%; Cezar ≈ 178 USD/week, 18 of 80 FAILs only commit language (R8/R1). Weekly limit was 86% on Tue 11-17 (reset Thu 15:00); limit-guard watches only the 5 h window (HOM-340). Follow-ups HOM-340..348.
- App/RC sessions run effort high (the app picker overrides `effortLevel`); per-request output is the same as medium (606 vs 645 tokens), so measure before forcing (HOM-347).
- HOM-347 (2026-11-17): CT 103 `~/.claude/settings.json` `env` caps `BASH_MAX_OUTPUT_LENGTH=15000`, `CLAUDE_CODE_FILE_READ_MAX_OUTPUT_TOKENS=12000` (new sessions only). Forcing `CLAUDE_CODE_EFFORT_LEVEL=medium` for app sessions awaits the owner. Baseline 10–17.11 (before): owner sessions 0.073 USD/request, 68 requests/session, 8.9 requests per owner prompt; handoffs 0.040 USD/request, 30 requests/session median. After-measure 2026-11-24, owner decision and measure tracked in HOM-349 (same method, window from 11-17 15:00): `python3 -I deploy/claude-usage/session-cost 2026-11-17T15:00` (UTC).
- `claude ps` does not exist: it starts a new session with the prompt „ps” (~69/week). List sessions with `scripts/agent/sesje-stan` or `claude agents`.
- HOM-346 hooks: PreToolUse Bash `.claude/hooks/claude-ps-guard.py` denies `claude ps` / `claude -p ps` (also path-prefixed, after `;`/`&&`/`|`/`$(`) with a pointer to `sesje-stan` / `claude agents`; SessionStart `claude-path.py` appends `~/.local/bin` to PATH via `$CLAUDE_ENV_FILE` when `claude` is not on PATH (background sessions from `handoff`). Tests: `test_claude_ps_guard.py`.
- Session start: chat ≈ 50–77k tokens (harness, tools, claude.ai connectors, skill list, CLAUDE.md, MEMORY.md); handoff ≈ 34k. Only CLAUDE.md, MEMORY.md, skills and connectors are ours to cut.
- Cache guard (`.claude/hooks/cache-guard.py`, HOM-179): blocks the first prompt after > 55 min idle in a > 100k session.
- Limit guard (`.claude/hooks/limit-guard.py`, HOM-183), PostToolUse + UserPromptSubmit, at most every 2 min per session, contexts > 100k only. Forecast: least-squares rate of `usage.json` readings (same 5 h window, last hour, ≥ 3 readings over ≥ 10 min; history in `~/.cache/claude-limit-guard/usage-history.jsonl`). Need: the session's own pace (elapsed × (100 − p)/p, from 15% and 10 min) else 60 min × (100 − p)/100. Rule in `decide()`, thresholds at the top of the file: continue if usage is flat, if the limit hits ≤ 50 min before its reset (the cache outlives the wait) or if time to 100% ≥ 1.25 × need; < 0.75 × need → `compact` below 60% progress, `handoff` from 60%; between → Jev (8 s, no retry; failure → `compact`). Background sessions turn `compact` into `handoff`; the owner's session also gets a warning. Emitted once per change; every change logged to `~/.local/state/claude-limit-guard/decisions.jsonl` (ts, %, rate, to_full, to_reset, progress, need, decision, source).
- Work cursor (`.claude/hooks/kursor.py`, HOM-219), PostToolUse + UserPromptSubmit: keyed by the Claude Code process (pid + start; survives `/clear`), state `~/.local/state/claude-kursor/`. A bare „kontynuuj”/„dalej”/„continue” (≤ 80 chars, optional HOM-xx) gets this window's issue, branch, dir and last agent sentence, plus other live windows; no cursor → list them and ask, never guess. Issue only from a Bash command (first match) or a Linear call's id fields, never from edited/read file text; else the branch issue, only on a branch change.
- PR watch hook (`.claude/hooks/pr-watch.py`, HOM-197, details in agent-workflow): the hook itself has no network and costs a few ms; the scan runs detached at most every 90 s. Its context note is one short line unless the PR conflicts.
- Supervisor tick (HOM-303/305): `homelab-ea` tick median 331k tokens (3 calls, deduped per API call); reading session logs = 0.53 calls/tick, 12% of tokens. `scripts/agent/sesje-stan` replaces `claude agents --json` + log reads: one line per background session (finished / asking-owner / working / limit-or-error / stalled / uncertain) from state.json, timeline, transcript age; read the log only for stalled/uncertain. Score on the HOM-303 set: 90% where it decides (82%), never stops a fresh `working` session. `sesje-stan ticks` measures tick cost.
- Supervisor as a script (HOM-341): `nadzorca.timer` (CT 103, every 20 min, `deploy/claude-usage/nadzorca`) replaces the `homelab-ea` session. No model when nothing changed; finished and parked asking-owner sessions are stopped by the script. One `claude -p` without tools/settings/MCP only for a decision (asking-owner without a parked ask, stalled/uncertain, free slot + candidates): Sonnet, Opus only to judge a stalled/uncertain log tail; the model answers JSON, the script acts (`handoff-par`, `linear`). Skips expire after 12 h or on issue update; `nadzorca kolejka` = start-first queue. Off unless `~/.local/state/nadzorca/wlaczony` exists. Trial decision call 11-17: Sonnet 0.04 USD (old tick ≈ 0.3 USD). Target ≤ 5 USD/day: `nadzorca koszt`.
- Progress file: `~/.cache/claude-limit-guard/progress/<session id>.json` = `{"stage", "criteria": [done, total], "issue", "started", "ts"}`, written only by `python3 .claude/hooks/limit-guard.py progress <stage> [--criteria d/t] [--issue HOM-xx]` (needs `CLAUDE_CODE_SESSION_ID`; a new `--issue` restarts the pace). Stages → %: plan 5, implement 15 (+ criteria share up to 45), tests 45, pr 55, ci 65, review 75, merge 85, deploy 92, done 100.

## Do
- One unit per session; hand off when done or when context passes ~150k.
- Record progress at each stage (`limit-guard.py progress …`); act on a limit-guard decision at once, after the current step.
- Before a break longer than ~50 min, or when the 5-hour limit is near: checkpoint and hand off, or `/compact`. Resume a stale session only if its context is small.
- Do not switch model mid-session (new cache). Pick it at start.
- Trim output (`tail`, `head`, `grep -n`), read file ranges. Read OKF cards before docs.
- **Linear via `scripts/agent/linear`, MCP only for what the CLI cannot do** (HOM-344): a Linear MCP schema load ≈ 13k chars (413/week ≈ 30 USD), `save_issue` returns the whole issue; the CLI ≈ 1.5k. No ToolSearch for Linear tools: check `linear --help`, a missing operation → `linear gql`. MCP only for documents, projects, uploads, or when the CLI fails.
- Probes without agents: `ssh pve-op`, `cezar-api runs/show`, `pve-diag`.
- Memory index `MEMORY.md` is loaded by every session: keep it ≤ 9000 chars, one line ≤ 120 chars per entry. When an issue is Done in Linear (`scripts/agent/linear get`), delete its entry and file in the same checkpoint; merge duplicates; no state logs there (Linear holds them).

## Don't
- No long-lived chat sessions across days. No Cezar `quick-task` for a status check.
- No review rounds beyond 5 per PR (see agent-workflow).

## Check
- Cost per HOM task (HOM-175): `http://192.168.51.15:8770/tasks.json` (CT 103 `task-cost.timer`, daily); weekly in HOM-75 („Koszt zadań agentów”). USD there is an API-price estimate, not spend; real spend = extra-usage credits only.
- Homepage tile Agenci → Claude — limity (`claude-usage`); per-session numbers: `~/.claude/projects/**/*.jsonl` usage; Cezar: `cezar-api GET "/runs?limit=100"` (`costUsd`); `claude -p` services in CT 101 (Paperless, mail, questions) append `claude-koszty.jsonl` to their state dir, summed on the tile (HOM-348).
