---
type: Policy
description: Platform standard for token economy - short sessions, pinned models, effort medium, small context and cache-aware breaks, to keep the owner's subscription limits.
domain: agent-factory
code_refs: [.ai/platform/engine/tokens/kod/audyt-tokenow-2026-11.md]
docs: [.ai/platform/standards/model-routing/README.md, .ai/platform/engine/tokens/kod/audyt-tokenow-2026-11.md, .ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-25T18:02:27Z}
stale_after: "2027-03-04"
---
# Standard: token economy

Platform standard (tier 0, [platform](../../card.md)). Measurements, settings per host and cost history stay in card [token-economy](../../../okf/token-economy.md); model choice is standard [model-routing](../model-routing/card.md). Sources in brackets.

## Facts
- Every request re-reads the whole context; cache read is cheap, cache write is not, output is dearest. Most cost came from long contexts (85 % of cost above 100k tokens) and from resuming after more than 1 h idle (the cache expired). [card token-economy; `.ai/platform/standards/model-routing/README.md` „Skąd idą tokeny”]
- So a short session saves most, a cheaper model comes second. [`.ai/platform/standards/model-routing/README.md` „Skąd idą tokeny”]
- Effort is `medium` everywhere (owner 2026-11-12); the shared managed settings file forces it, `autoCompactWindow: 200000`, output caps and an empty `attribution`. [card token-economy]
- Cache TTL is 1 hour (subscription default), except the isolated PR reviewers, which run with a 5-minute TTL. [card token-economy]
- An unpinned model drifts (the CLI default became a 2.5× dearer model on 2026-11-10): always pass a model. [card token-economy; `.ai/platform/standards/model-routing/README.md` „Jak ustawić model”]
- No Claude Code PR footer: `attribution.pr` is empty, `check_stopka.py` guards it. [card token-economy]
- Session start costs tens of thousands of tokens; only CLAUDE.md, memory, skills and connectors are ours to cut. [card token-economy]

## Do
- One unit per session; hand off when done or when context passes ~150k tokens (standard [handoff](../handoff/card.md)). [card token-economy; `CLAUDE.md` „Sessions, handoff and tokens”]
- Before a break longer than ~50 min or near the 5-hour limit: checkpoint and hand off. [card token-economy]
- Pick the model at start; do not switch mid-session (new cache). [card token-economy]
- Trim output, read file ranges, read OKF cards before docs. [card token-economy; `.ai/platform/standards/model-routing/README.md` „Zasady dla agentów”]
- Linear through `.ai/platform/engine/pr-flow/kod/linear`; MCP only for reads the CLI cannot do. [card token-economy]
- Probes without agents: `ssh pve-op`, `.ai/platform/engine/orca/kod/rejestr.py`, `pve-diag`. [card token-economy]
- Keep `MEMORY.md` ≤ 9000 chars, one line ≤ 120 chars per entry; drop entries of done issues. [card token-economy]

## Don't
- No long-lived chat sessions across days; one background session at a time. [card token-economy; `.ai/platform/standards/model-routing/README.md` „Zasady dla agentów”]
- No more than 5 review rounds per PR. [card token-economy; `CLAUDE.md` „Changes to the repo”]

## Check
- `.ai/platform/engine/tokens/kod/handoff-cost --since D --until D` (USD per session, first-10-call share). [card token-economy]
