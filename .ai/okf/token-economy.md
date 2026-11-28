---
type: Policy
description: Keep the owner's Pro plan 5-hour limit alive. Measured 2026-11-06..12 in HOM-178.
domain: agent-factory
code_refs: [.claude/settings.json, deploy/claude-code/managed-settings.d/**, .claude/skills/model-routing/**, deploy/cezar/cezar.service, scripts/agent/handoff]
docs: [deploy/claude-code/README.md, docs/model-routing.md, docs/audyt-tokenow-2026-11.md, .claude/skills/model-routing/SKILL.md, docs/agent-eval.md]
generated: {by: claude-code/homelab, at: 2026-11-28T09:56:45Z}
stale_after: "2027-02-11"
---
# Models, effort, context and cache

Related: [limit-guard](limit-guard.md) (5-hour and weekly limit guards, cache guard, progress file), [ai-capacity](ai-capacity.md) (nadzorca, pace, budget, parallel sessions, resource brake), [task-cost](task-cost.md) (cost per task, where to measure), [agent-hooks](agent-hooks.md) (session hooks, plugins, OKF MCP).

## Facts
- Default now (owner 2026-11-12): Opus 5.5, effort medium, everywhere. CT 103 `~/.claude/settings.json`: `model: opus`, `effortLevel: medium`. Cezar: `CLAUDE_CODE_EFFORT_LEVEL=medium` in `cezar.service`, model pinned per run/step (HOM-178).
- Shared global settings (HOM-718, owner 2026-11-28): `deploy/claude-code/managed-settings.d/10-wspolne.json`, installed on CT 103, CT 104 and the laptop as `/etc/claude-code/managed-settings.d/10-wspolne.json`, beats user and project settings: effort `medium` (`/effort` and `--effort` do nothing on any instance; more needs a file change), `autoCompactWindow: 200000`, `BASH_MAX_OUTPUT_LENGTH=15000`, `CLAUDE_CODE_FILE_READ_MAX_OUTPUT_TOKENS=12000` (new on CT 104), empty `attribution`, claude.ai skill sync and six built-in skills off, connectors Gmail, Drive and Claude Docs denied (Linear stays). No `model` key. Install, rollback, drift check: `deploy/claude-code/README.md`. In force on an instance once installed there; installed on all three 2026-11-28 (CT 103 `/context` 24.2k before and after, skills 1.9k → 1.7k; CT 104 15.9k after, no before value). Laptop proof of the drop-in (2.1.332, `claude -p`, Sonnet 5.5, user settings excluded, 2026-11-28): first request 43,030 → 38,870 input tokens, window 1M → 200k, env visible in Bash, three connectors blocked, Linear and project `okf` stay; `init`, `keybindings-help` and synced skills were absent without the file too, so not shown. A managed `model` does not beat `--model` (it is only the default without the flag).
- Step-type routing (HOM-575, 2026-11-25): skill `model-routing` table „step type → model → effort”; mechanical steps (CI lint fixes, deploy with written steps, Linear, OKF fixes, document fields) on Sonnet, plan/debug/implement/review on Opus. Effort stays medium (no per-step effort in Cezar 0.18). Before/after per step type on HOM-574 data in HOM-616; a step type that gets worse goes back up and the row records why.
- Per-session tokens, cost and tool steps of CT 103 sessions: Langfuse traces (card [langfuse](langfuse.md), HOM-519).
- An unpinned model drifts: on 2026-11-10 the default became Fable 5.2 (2.5× Opus price). Always pass a model.
- Each request re-reads the whole context. Cache read is cheap (0.1×), cache write is not (1.25–2×). Cache TTL is 1 hour, per model.
- Cost drivers found: contexts of 150–860k tokens (85% of cost above 100k); resuming after > 1 h idle rewrites the whole context (63×, 142 USD in a week); 12 reviews on one PR (76 USD).
- Audit 2026-11-17 (HOM-339, `docs/audyt-tokenow-2026-11.md`): since 11-14 CT 103 ≈ 110 USD/day API-price, no request > 200k; cost = handoffs 57% (first 10 requests = 24% of a handoff), supervisor `homelab-ea` 20% (≈ 22 USD/day), owner chat 21%; Cezar ≈ 178 USD/week, 18 of 80 FAILs only commit language (R8/R1). Weekly limit was 86% on Tue 11-17 (reset Thu 15:00); now also the weekly window (HOM-340). Follow-ups HOM-340..348.
- App/RC sessions ran effort high (the app picker overrides `effortLevel`). Since 2026-11-17 (owner, HOM-349) CT 103 `~/.claude/settings.json` `env` forces `CLAUDE_CODE_EFFORT_LEVEL=medium`; it beats `/effort` and `--effort`, so `/effort high` does nothing in CT 103 sessions (owner removes it for a hard task).
- HOM-347 (2026-11-17): CT 103 `~/.claude/settings.json` `env` caps `BASH_MAX_OUTPUT_LENGTH=15000`, `CLAUDE_CODE_FILE_READ_MAX_OUTPUT_TOKENS=12000` (new sessions only). Baseline 10–17.11 (before): owner sessions 0.073 USD/request, 68 requests/session, 8.9 requests per owner prompt; handoffs 0.040 USD/request, 30 requests/session median. After 17.11 23:00–25.11 (HOM-349, `python3 -I deploy/claude-usage/session-cost 2026-11-17T23:00`, UTC): owner sessions 0.047 USD/request (−36%), 459 output tokens/request, 72 requests/session mean (44 median), 8.9 per prompt; handoffs 0.041 USD/request (unchanged, already medium), 50 requests/session median. The drop is in owner sessions only, so it most likely comes from forced medium (the output caps apply to both).
- `claude ps` does not exist: it starts a new session with the prompt „ps” (~69/week). List sessions with `scripts/agent/sesje-stan` or `claude agents`.
- Handoff model (HOM-343, skill `model-routing`): `research` without design decisions and `deploy` with a written plan → `--model sonnet` (agent-eval Sonnet cases PASS 11-08, 11-15); design choices or a deploy off-plan → opus. Sonnet session that hits one → checkpoint + handoff `--model opus`. Measure: `scripts/agent/handoff-cost --since D --until D` (first-10-call share, USD/session by model, domain, state block; baseline 11-10..17: 154 sessions, 1.65 USD/session, first 10 = 23%). Tokens to the first Edit/Write per session (HOM-381): `handoff-cost --sessions --issues HOM-a,HOM-b` (column `bounded` = prompt had the Bounded Context); Paperless baseline without it: HOM-361 0.84M, HOM-358 7.85M, HOM-108 1.16M.
- Session start: chat ≈ 50–77k tokens (harness, tools, claude.ai connectors, skill list, CLAUDE.md, MEMORY.md); handoff ≈ 34k. Only CLAUDE.md, MEMORY.md, skills and connectors are ours to cut.
- No PR footer (HOM-613, owner 2026-11-24): `attribution.pr = ""` in `.claude/settings.json` and CT 103 `~/.claude/settings.json` drops the „🤖 Generated with [Claude Code]” line and its system-prompt instruction; scripts never append it. Measured on CT 103 transcripts (744 files, 39.5k requests): 5,675 copies in context, re-read ≈ 9.5M cache-read tokens, plus ≈ 1M for the instruction ≈ 6.5 USD API-price, ≈ 0.1% of spend. Guards: `scripts/checks/check_stopka.py` (oracle `stopka`, every change) fails when `attribution.pr` is not empty or a tracked file holds the footer with its link; `scripts/agent/kryteria-dowody` gives an `E:` row (pr-review FAIL) for a PR body or report with the footer; CI has no check (the agent token cannot edit workflows).

## Do
- One unit per session; hand off when done or when context passes ~150k.
- Record progress at each stage (`limit-guard.py progress …`); act on a limit-guard decision at once, after the current step.
- Weekly forecast `over` (exit 9): checkpoint, park the next step in Linear, archive; `--urgent` only for a broken deploy, red `main` or a rollback; `--on-demand` when the owner asks for sessions anyway.
- Before a break longer than ~50 min, or when the 5-hour limit is near: checkpoint and hand off, or `/compact`. Resume a stale session only if its context is small.
- Do not switch model mid-session (new cache). Pick it at start.
- Trim output (`tail`, `head`, `rg -n`), read file ranges; search with ripgrep, not grep ([ripgrep decision](decisions/ripgrep.md)). Read OKF cards before docs.
- **Linear via `scripts/agent/linear`, MCP only for what the CLI cannot do** (HOM-344): a Linear MCP schema load ≈ 13k chars (413/week ≈ 30 USD), `save_issue` returns the whole issue; the CLI ≈ 1.5k. No ToolSearch for Linear tools: check `linear --help`, a missing operation → `linear gql`. MCP only for documents, projects, uploads, or when the CLI fails.
- Probes without agents: `ssh pve-op`, `cezar-api runs/show`, `pve-diag`.
- Narrow agent sessions (HOM-514) skip `MEMORY.md`: handoff passes `--settings {"autoMemoryEnabled": false}` and the Bounded Context carries `memory/agents/base.md` + `<agent>.md` (≤ 1500 B each) instead of ~16 KB; see [handoff](handoff.md).
- Read guard (HOM-515): a role session reading a repo file outside its context gets a warning naming the owning agent (hook `straznik-odczytu.py`), so it hands the question over instead of loading foreign files; see [verifiability](verifiability.md).
- Memory index `MEMORY.md` is loaded by every other session: keep it ≤ 9000 chars, one line ≤ 120 chars per entry. When an issue is Done in Linear (`scripts/agent/linear get`), delete its entry and file in the same checkpoint; merge duplicates; no state logs there (Linear holds them).

## Don't
- No long-lived chat sessions across days. No Cezar `quick-task` for a status check.
- No review rounds beyond 5 per PR (see [pr-review](pr-review.md)).
