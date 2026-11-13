---
type: Policy
description: Keep the owner's Pro plan 5-hour limit alive. Measured 2026-11-06..12 in HOM-178.
code_refs: [.claude/settings.json, .claude/hooks/**, .claude/skills/model-routing/**, deploy/cezar/cezar.service, scripts/agent/handoff, deploy/claude-usage/task-cost]
docs: [docs/model-routing.md, .claude/skills/model-routing/SKILL.md, docs/agent-eval.md]
updated: 2026-11-13 (HOM-185, HOM-175)
stale_after: 2027-02-11T00:00:00Z
---
# Models, effort, context and cache

## Facts
- Default now (owner 2026-11-12): Opus 5.5, effort medium, everywhere. CT 103 `~/.claude/settings.json`: `model: opus`, `effortLevel: medium`, `autoCompactWindow: 200000`. Cezar: `CLAUDE_CODE_EFFORT_LEVEL=medium` in `cezar.service`, model pinned per run/step (HOM-178).
- An unpinned model drifts: on 2026-11-10 the default became Fable 5.2 (2.5× Opus price). Always pass a model.
- Each request re-reads the whole context. Cache read is cheap (0.1×), cache write is not (1.25–2×). Cache TTL is 1 hour, per model.
- Cost drivers found: contexts of 150–860k tokens (85% of cost above 100k); resuming after > 1 h idle rewrites the whole context (63×, 142 USD in a week); 12 reviews on one PR (76 USD).
- Session start: chat ≈ 50–77k tokens (harness, tools, claude.ai connectors, skill list, CLAUDE.md, MEMORY.md); handoff ≈ 34k. Only CLAUDE.md, MEMORY.md, skills and connectors are ours to cut.

## Do
- One unit per session; hand off when done or when context passes ~150k.
- Before a break longer than ~50 min, or when the 5-hour limit is near: checkpoint and hand off, or `/compact`. Resume a stale session only if its context is small.
- Do not switch model mid-session (new cache). Pick it at start.
- Trim output (`tail`, `head`, `grep -n`), read file ranges, Linear with `fields`. Read OKF cards before docs.
- Probes without agents: `ssh pve-op`, `cezar-api runs/show`, `pve-diag`.

## Don't
- No long-lived chat sessions across days. No Cezar `quick-task` for a status check.
- No review rounds beyond 5 per PR (see agent-workflow).

## Check
- Cost per HOM task (HOM-175): `http://192.168.51.15:8770/tasks.json` (CT 103 `task-cost.timer`, daily); weekly in HOM-75 („Koszt zadań agentów”). USD there is an API-price estimate, not spend; real spend = extra-usage credits only.
- Homepage tile AI → Claude: limity (`claude-usage`); per-session numbers: `~/.claude/projects/**/*.jsonl` usage; Cezar: `cezar-api GET "/runs?limit=100"` (`costUsd`).
