---
type: Decision
title: AAG not adopted on upstream claims; OKF memory stays
description: Proposed - AAG token claims fail independent counts; no AAG rewrite of CLAUDE.md or cards until HOM-695 measures it on our tasks; okf stays.
domain: agent-factory
status: draft
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T10:16:00Z}
sources:
  - {id: HOM-693, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-693"}
  - {id: HOM-692, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-692"}
  - {id: audyt-aag-okf, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/audyt-aag-okf-2026-11.md"}
  - {id: upstream-74e5863, resource: "https://github.com/okf-memory/okf-agent-memory/tree/74e5863fee02caac5ee1476f97efaa0e8bdf3764"}
---
# Decision: AAG not adopted on upstream claims; OKF memory stays
Copy that applies (HOM-1021): [platform/decisions/aag-okf-audit](../../platform/decisions/aag-okf-audit.md); a decision change goes there and the same PR mirrors it here.

Proposed 2026-11-27 (HOM-693 audit); the owner decides by merging.

## Context
okf-agent-memory (MIT, pinned audit at `74e5863`, tag v0.9.0, the version in CT 103) ships Agent Action Grammar (AAG) RFC v0.1 and claims 78-85% fewer instruction tokens, and about 80% less context with OKF progressive disclosure. Evidence in the Polish audit doc (sources).
- Claude tokenizer (differential `claude -p` usage, Haiku/Sonnet 5.5 agree within 9 tokens): RFC example -32% (claimed -68%); benchmark rule set 806 -> 407 tokens, -49.5% (claimed about -60%). Concise English with the same rules: 271 tokens, 33% fewer than AAG.
- Upstream `okf-benchmark` counts input tokens as chars/3.9, which undercounts AAG by 45% and prose by 19%. Its Opus 5 report scores an empty prose response as 1/5 adherence.
- OKF retrieval: payload 5010 -> 946 tokens (-81%, holds). With the `okf_search`+`okf_show` MCP schemas -40%; with all 7 schemas +23%. The extra model call is not counted.
- AAG has no executor: `ON`/`IF`/`ASSERT` are text the model reads. The linter is heuristic, does not parse the EBNF, and `AAG-004` differs between RFC (unreachable guard) and code (Mermaid). RFC example 6.1 fails its own `AAG-001` and, by the Claude count, `AAG-005`.
- ARG/ACG/ATG/AMG do not exist upstream; they are HOM-692 working names.

## Decision
- Do not rewrite `CLAUDE.md`, OKF cards or prompts into AAG on upstream numbers.
- HOM-695 decides with our tasks, real token usage (input, cache read/write, output, reasoning), concise English as a control and equal rule content per variant.
- Security rules stay enforced by hooks and gates (HOM-698), never only by grammar text.
- okf-agent-memory stays as used today ([knowledge-tools](knowledge-tools.md)); MIT allows borrowing ideas and code with the license notice.

## Consequences
- Instruction size goes down first by plain shortening; AAG syntax needs its own HOM-695 win.
- Token counts in budgets and linters use a real tokenizer, not chars/N.
- Re-audit when upstream changes the RFC or benchmark (new tag) or HOM-695 reports.
