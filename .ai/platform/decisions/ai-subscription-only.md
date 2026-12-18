---
type: Decision
title: AI only from the Claude subscription
description: AI work runs on the Claude subscription (claude -p); no pay-as-you-go keys, except Jev on OpenRouter.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-18T13:52:06Z}
sources:
  - {id: HOM-166, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-166"}
  - {id: audyt-tokenow, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/tokens/kod/audyt-tokenow-2026-11.md"}
---
# Decision: AI only from the Claude subscription

Decided 2026-11-13 by the owner.

## Context
Some features used OpenRouter credits (per-token spend through a middleman).

## Decision
New AI features use the Claude subscription (Claude Code CLI / `claude -p`, OAuth token from `claude setup-token`). No OpenRouter or API keys for new work. Exception: Jev stays on OpenRouter as the independent judge (claude-gate, Orca gate, own key, 2 USD/month).

## Consequences
- Tools that need a pay-as-you-go LLM key are not deployed; borrow their ideas only ([knowledge-tools](knowledge-tools.md)).
- Orca pr-review is fine (Claude Code in CT 104 = subscription).
