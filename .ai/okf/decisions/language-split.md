---
type: Decision
title: Polish for the owner, English for agents
description: Owner-facing text is Polish; agent-facing text (prompts, cards, memory, commits) is English.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T11:09:00Z}
sources:
  - {id: HOM-76, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-76"}
  - {id: CLAUDE.md, resource: "https://github.com/pawellinkshell/homelab/blob/main/CLAUDE.md"}
---
# Decision: Polish for the owner, English for agents
Copy that applies (HOM-1025): [platform/decisions/language-split](../../platform/decisions/language-split.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-07 by the owner.

## Context
Polish costs about 39% more tokens for the same text (553 vs 399, HOM-76).

## Decision
Choose the language by the reader. Polish: `docs/`, `README.md`, PR titles and descriptions, Linear issues and comments, chat. English: CLAUDE.md, `.ai/` (cards, prompts), matrices, eval keys, memory, commit messages, Linear „Agent notes”.

## Consequences
- Quote Polish labels as they are (e.g. „Faza 4”).
- No translation layer.
