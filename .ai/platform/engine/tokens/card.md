---
type: Guide
description: Engine part tokens - subscription usage and limits of agent work (limit guards, supervisor pace, budget per issue, cost per task); routed to the older cards and standard token-economy.
domain: agent-factory
code_refs: [.ai/platform/engine/tokens/kod/**, .ai/platform/engine/tokens/skills/**, .ai/platform/engine/tokens/module.yaml]
docs: [.ai/platform/standards/model-routing/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T02:07:06Z}
stale_after: "2027-03-04"
---
# Engine part: tokens (usage and limits)

Part of [engine](../card.md). Rules stay in standards [token-economy](../../standards/token-economy/card.md) and [model-routing](../../standards/model-routing/card.md); mechanics in cards [limit-guard](../../../okf/limit-guard.md), [ai-capacity](../../../okf/ai-capacity.md), [task-cost](../../../okf/task-cost.md). Access tokens (credentials) are standard [secrets](../../standards/secrets/card.md), not this card. Sources in brackets.

## Facts
- One usage source: `claude-usage.timer` in CT 103 writes `usage.json` every 5 min (5-hour and weekly windows). [host folder [claude-code](../claude-code/card.md)]
- Session hooks: the cache guard blocks the first prompt after > 55 min idle in a > 100k session; the limit guard forecasts the 5-hour and weekly limits from `usage.json`. [card limit-guard]
- Handoff stops on purpose at exit 7 (5-hour limit ≥ 85 %) and exit 9 (weekly forecast ≥ 100 %). [standard [handoff](../../standards/handoff/card.md)]
- Supervisor `nadzorca.timer` (CT 103, every 20 min) paces background sessions without a model when nothing changed; `.ai/platform/engine/pr-flow/kod/macierz` rule `budget` blocks an issue past its run, cost or session limits. [card ai-capacity]
- CT 103 resource brake: `.ai/platform/engine/tokens/kod/pojemnosc` caps the session pace from CPU and memory pressure and available memory. [card ai-capacity]
- merge-guard pauses Claude review and eval starts while the limit is hit and goes on with everything else. [card [merge-guard](../../../okf/merge-guard.md)]
- Cost per task and per handoff session: `task-cost` and `handoff-cost`, counting Orca runs. [cards task-cost, [orca](../../../okf/orca.md)]
- Token measurements run by hand: `kod/baseline.py` (baseline per workflow and model) and `kod/aag_bench/` (command grammar benchmark). [kod/README.md]
- pve-op component `tokens` (`kod/`): `claude-usage` (limits and tokens, :8770 for Homepage), `claude-usage-http`, `session-cost`, `task-cost` with `pricing.yaml` (the only price list, HOM-2009); `ssh pve-op deploy tokens` (HOM-1781, split from `deploy/claude-usage`); `pojemnosc` and `handoff-cost` run from a checkout, not from the manifest. [kod/README.md]
- Offer `claude-koszty` ([module.yaml](module.yaml)): `kod/claude_koszty.py`, the only writer of `claude-koszty.jsonl`; paperless, poczta and pytania get it as a wiring file, no copies (HOM-630, HOM-2185). How to change it: [cost-log](skills/cost-log/SKILL.md).

## Do
- Pin the model on every session and step; keep sessions short and hand off near ~150k tokens. [standards token-economy, model-routing]

## Don't
- Never hand off to retry a failing step; record the next step in Linear instead. [standard handoff]

## Check
- Panel tiles from `usage.json` (:8770) or `task-cost` for one issue. [host folder claude-code; card task-cost]
