---
type: Decision
title: Knowledge tools - okf-agent-memory yes, compilers no
description: okf-agent-memory (pinned okf binary, MCP) is used; knowledge-compiler and openwiki are not deployed.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T11:09:00Z}
sources:
  - {id: HOM-449, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-449"}
  - {id: HOM-452, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-452"}
---
# Decision: Knowledge tools - okf-agent-memory yes, compilers no
Copy that applies (HOM-1025): [platform/decisions/knowledge-tools](../../platform/decisions/knowledge-tools.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-20 (HOM-449 plan, owner-approved).

## Context
Several OKF tools exist: knowledge-compiler (Obsidian/wiki-centric), openwiki (needs a pay-as-you-go LLM key), okf-agent-memory (Go binary, BM25 search, MCP).

## Decision
Use okf-agent-memory's `okf` binary in CT 103 for search and the MCP server. Do not deploy knowledge-compiler or openwiki; borrow ideas only (lint rules, graph view, distill-session as a card proposal in a PR).

## Consequences
- `okf` v0.9.0+ reads OKF v0.3; `okf validate .ai` must stay at 0 warnings ([agent-memory](../agent-memory.md)).
- Cards carry code evidence for changing facts: [claims-with-evidence](claims-with-evidence.md).
- AAG grammar and upstream token claims were audited separately: [aag-okf-audit](aag-okf-audit.md).
