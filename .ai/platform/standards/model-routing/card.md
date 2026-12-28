---
type: Policy
description: Platform standard for model routing - the cheapest model that keeps quality, always pinned, Opus where judgment or root safety matters.
domain: agent-factory
code_refs: [.ai/platform/standards/model-routing/README.md]
docs: [.ai/platform/standards/model-routing/README.md, .ai/platform/engine/agent-eval/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-27T00:41:25Z}
stale_after: "2027-03-04"
---
# Standard: model routing

Platform standard (tier 0, [platform](../../card.md)). The routing tables live only in skill `model-routing` (`.claude/skills/model-routing/SKILL.md`); the owner decision is [decisions/model-routing](../../decisions/model-routing.md). No older `.ai/okf/` card exists. Sources in brackets.

## Facts
- Goal: the cheapest model that gives the same result; where a cheaper one would lower quality, use Opus (owner 2026-11-08). [decision model-routing; `.ai/platform/standards/model-routing/README.md`]
- Single source: the tables change only in the skill; `.ai/platform/standards/model-routing/README.md` is a Polish summary that links to it. [`.ai/platform/standards/model-routing/README.md`; card [token-economy](../../../okf/token-economy.md)]
- Opus: main session, code, plan and design, debugging, a deploy without written steps, reviews of code, `deploy/`, `.ai/`, `.ai/platform/engine/checks/kod/`, CLAUDE.md and root plans. [`.ai/platform/standards/model-routing/README.md` „Kto co robi”, „Gdzie nie oszczędzamy”; decision model-routing]
- Sonnet: handoffs with only `README.md` or Linear text, research without design decisions, a deploy with written steps, mechanical CI and OKF fixes, Linear comments, review of a documentation-only PR (`automerge.docs_only`), read-only diagnosis, the per-row verifiers of a PR review (`weryfikatory`, HOM-683). [`.ai/platform/standards/model-routing/README.md` „Kto co robi”]
- Haiku: a read-only probe subagent, a dry graph probe. No model: state probes (`pve-op`, `pve-diag`), command steps, lint. Jev (OpenRouter): the command gate and triage. [`.ai/platform/standards/model-routing/README.md` „Kto co robi”]
- Effort `medium` everywhere today. [`.ai/platform/standards/model-routing/README.md` „Kto co robi”; card token-economy]
- Models are always pinned: `handoff` without `--model` starts Opus, `pr-review` always sends the run model, every agent workflow step has `model:`. [`.ai/platform/standards/model-routing/README.md` „Jak ustawić model”]
- A Sonnet session that meets a design decision or a failing off-plan deploy step checkpoints and hands off to Opus. [`.ai/platform/standards/model-routing/README.md` „Kto co robi”]
- A step that failed a check may be repeated on a stronger model once; wording and limits in skill `model-routing` „Fallback” and [clean-agent](../../policies/clean-agent.md) M7. [HOM-1909]

## Do
- Before a session, handoff, workflow run or probe: pick the row in skill `model-routing` and set the model explicitly. [`CLAUDE.md` „Sessions, handoff and tokens”]
- After a model change: run the agent regression tests and compare result and cost with the previous run; a step type that gets worse goes back to the stronger model and its row records why. This is the only evidence for a fallback: there is no before/after measurement per step type and no escalation metric (both cancelled 2026-12-21, HOM-1910). [`.ai/platform/standards/model-routing/README.md` „Kontrola jakości”, „Kto co robi”; decision model-routing]

## Don't
- Never rely on a default model. [`.ai/platform/standards/model-routing/README.md` „Jak ustawić model”]
- Never save tokens by skipping a review, CI or a check before a root change. [`.ai/platform/standards/model-routing/README.md` „Gdzie nie oszczędzamy”]
- A new agent workflow step without `model:` is a review FAIL. [skill `model-routing` „How to set the model”]

## Check
- Before a workflow PR: `python3 .ai/platform/engine/orca/kod/przebieg validate .ai/orca/workflows/*.yaml`. [skill `model-routing` „How to set the model”]
