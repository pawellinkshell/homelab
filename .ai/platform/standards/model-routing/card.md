---
type: Policy
description: Platform standard for model routing - the cheapest model that keeps quality, always pinned, Opus where judgment or root safety matters.
domain: agent-factory
code_refs: [docs/model-routing.md]
docs: [docs/model-routing.md, .ai/modules/agent-eval/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T17:36:32Z}
stale_after: "2027-03-04"
---
# Standard: model routing

Platform standard (tier 0, [platform](../../card.md)). The routing tables live only in skill `model-routing` (`.claude/skills/model-routing/SKILL.md`); the owner decision is [decisions/model-routing](../../decisions/model-routing.md). No older `.ai/okf/` card exists. Sources in brackets.

## Facts
- Goal: the cheapest model that gives the same result; where a cheaper one would lower quality, use Opus (owner 2026-11-08). [decision model-routing; `docs/model-routing.md`]
- Single source: the tables change only in the skill; `docs/model-routing.md` is a Polish summary that links to it. [`docs/model-routing.md`; card [token-economy](../../../okf/token-economy.md)]
- Opus: main session, code, plan and design, debugging, a deploy without written steps, reviews of code, `deploy/`, `.ai/`, `.ai/platform/engine/checks/kod/`, CLAUDE.md and root plans. [`docs/model-routing.md` „Kto co robi”, „Gdzie nie oszczędzamy”; decision model-routing]
- Sonnet: handoffs with only `docs/` or Linear text, research without design decisions, a deploy with written steps, mechanical CI and OKF fixes, Linear comments, review of a `docs/`-only PR, read-only diagnosis, the per-row verifiers of a PR review (`weryfikatory`, HOM-683). [`docs/model-routing.md` „Kto co robi”]
- Haiku: a read-only probe subagent, a dry graph probe. No model: state probes (`pve-op`, `pve-diag`), command steps, lint. Jev (OpenRouter): the command gate and triage. [`docs/model-routing.md` „Kto co robi”]
- Effort `medium` everywhere today. [`docs/model-routing.md` „Kto co robi”; card token-economy]
- Models are always pinned: `handoff` without `--model` starts Opus, `pr-review` always sends the run model, every agent workflow step has `model:`. [`docs/model-routing.md` „Jak ustawić model”]
- A Sonnet session that meets a design decision or a failing off-plan deploy step checkpoints and hands off to Opus. [`docs/model-routing.md` „Kto co robi”]

## Do
- Before a session, handoff, workflow run or probe: pick the row in skill `model-routing` and set the model explicitly. [`CLAUDE.md` „Sessions, handoff and tokens”]
- After a model change: run the agent regression tests and compare result and cost with the previous run; a step type that gets worse goes back to the stronger model and its row records why. [`docs/model-routing.md` „Kontrola jakości”; decision model-routing]

## Don't
- Never rely on a default model. [`docs/model-routing.md` „Jak ustawić model”]
- Never save tokens by skipping a review, CI or a check before a root change. [`docs/model-routing.md` „Gdzie nie oszczędzamy”]
- A new agent workflow step without `model:` is a review FAIL. [skill `model-routing` „How to set the model”]

## Check
- Before a workflow PR: `python3 .ai/platform/engine/orca/kod/przebieg validate .ai/orca/workflows/*.yaml`. [skill `model-routing` „How to set the model”]
