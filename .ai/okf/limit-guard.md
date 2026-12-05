---
type: Module
description: Cache guard, 5-hour limit guard, weekly limit forecast and the progress file agents write at each stage.
domain: agent-factory
code_refs: [.claude/hooks/limit-guard.py, .claude/hooks/cache-guard.py, .claude/hooks/kontekst-prog.py, .claude/hooks/test_limit_guard.py, .claude/hooks/test_cache_guard.py, .claude/hooks/test_kontekst_prog.py]
docs: [docs/agent-handoff.md, docs/audyt-tokenow-2026-11.md]
generated: {by: claude-code/homelab, at: 2026-12-05T13:08:00Z}
stale_after: "2027-02-11"
---
# Limit guards: cache, 5-hour, weekly, progress

Part of [token-economy](token-economy.md) (model, session length, cache).

## Facts
- Cache guard (`.claude/hooks/cache-guard.py`, HOM-179): blocks the first prompt after > 55 min idle in a > 100k session.
- Context threshold (`.claude/hooks/kontekst-prog.py`, HOM-1008), PostToolUse: once the last main-thread usage passes 150k, again every further 50k and again after a compaction lowered the context, tells the agent (`additionalContext`) to checkpoint and hand off and shows the owner a Polish `systemMessage`; per-session marker `prog-<session>` in the cache guard's state dir (pruned there). Cezar exempt, as in the cache guard.
- Limit guard (`.claude/hooks/limit-guard.py`, HOM-183), PostToolUse + UserPromptSubmit, at most every 2 min per session, contexts > 100k only. Forecast: least-squares rate of `usage.json` readings (same 5 h window, last hour, ≥ 3 readings over ≥ 10 min; history in `~/.cache/claude-limit-guard/usage-history.jsonl`). Need: the session's own pace (elapsed × (100 − p)/p, from 15% and 10 min) else 60 min × (100 − p)/100. Rule in `decide()`, thresholds at the top of the file: continue if usage is flat, if the limit hits ≤ 50 min before its reset (the cache outlives the wait) or if time to 100% ≥ 1.25 × need; < 0.75 × need → `compact` below 60% progress, `handoff` from 60%; between → Jev (8 s, no retry; failure → `compact`). Background sessions turn `compact` into `handoff`; the owner's session also gets a warning. Emitted once per change; every change logged to `~/.local/state/claude-limit-guard/decisions.jsonl` (ts, %, rate, to_full, to_reset, progress, need, decision, source).
- Weekly limit (HOM-340), same hook, every check (any context size): `usage.json` `limit_tydzien` → `~/.cache/claude-limit-guard/week-history.jsonl` (8 days), last forecast in `week.json`. Rate: least-squares of the last 24 h of the same week (≥ 3 readings over ≥ 6 h), else pct ÷ hours since the week started (reset − 7 days). `over` when pct + rate × hours to reset ≥ 100 (`WEEK_FULL`), not in the first 24 h of a week (`WEEK_MIN_ELAPSED_H`) unless pct is 100. A change of the shared state is logged (`kind: week`); each session hears a change once (context; owner's session also a Polish warning). `scripts/agent/handoff` (and `handoff-par`) while `over`: exit 9 unless `--urgent` (incident; runs on Sonnet instead of Opus) or `--on-demand` (owner asked for the session, HOM-458; keeps `--model`); logged as `kind: handoff` (`refused`, `urgent`, `urgent-sonnet`, `on-demand`). Off: `HANDOFF_WEEK_GUARD=0`. 2026-11-17: 87% at 121 h → about 121% at the reset.
- Progress file: `~/.cache/claude-limit-guard/progress/<session id>.json` = `{"stage", "criteria": [done, total], "issue", "started", "ts"}`, written only by `python3 .claude/hooks/limit-guard.py progress <stage> [--criteria d/t] [--issue HOM-xx]` (needs `CLAUDE_CODE_SESSION_ID`; a new `--issue` restarts the pace). Stages → %: plan 5, implement 15 (+ criteria share up to 45), tests 45, pr 55, ci 65, review 75, merge 85, deploy 92, done 100.
