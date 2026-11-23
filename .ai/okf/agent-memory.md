---
type: Module
description: Where agent knowledge lives: owner decisions and policies as cards, the okf CLI and MCP server, distill-session.
domain: agent-factory
code_refs: [.mcp.json, scripts/agent/node-update, scripts/agent/test_node_update.py]
docs: [docs/agent-handoff.md]
generated: {by: claude-code/homelab, at: 2026-11-23T14:00:00Z}
stale_after: 2027-02-21T00:00:00Z
---
# Agent memory: decisions, policies, okf

Part of [agent-workflow](agent-workflow.md) (the path of every change). Format: [okf-format](../okf-format.md); viewer: [wiedza](wiedza.md).

## Facts
- Owner decisions are cards in [decisions](decisions/index.md) (`type: Decision`, `sources` = docs or HOM issue): domain model of 2026-11-20 ([ledger as source of truth](decisions/task-state-source.md), [event names](decisions/event-names.md), [core domains](decisions/core-domains.md), [AI capacity](decisions/ai-capacity-context.md), [agent per domain](decisions/agent-per-domain.md); target, not yet implemented), [merge settings](decisions/merge-settings.md), [review limit](decisions/review-limit.md), [card classes](decisions/card-classes.md), [language split](decisions/language-split.md), [model routing](decisions/model-routing.md), [subscription only](decisions/ai-subscription-only.md), [LAN scope](decisions/lan-scope.md), [no GitHub Pages](decisions/no-github-pages.md). Durable agent rules (from owner feedback) are [policies](policies/index.md), [pr-loop](policies/pr-loop.md), [session-lifecycle](policies/session-lifecycle.md), [owner-asks](policies/owner-asks.md), [host-safety](policies/host-safety.md), [new-service](policies/new-service.md), [linear-tracking](policies/linear-tracking.md). Both folders are class C.
- Agent memory (HOM-452): `~/.local/bin/okf` (okf-agent-memory, version pinned in `scripts/agent/node-update`, Renovate bumps it) indexes `.ai/` (BM25 + `code_refs`). Before editing a file: `okf search --for-path <file> .ai` lists the cards that govern it (Module, Decision, Policy); `okf search "<words>" .ai`, `okf show okf/backup .ai`. Sessions in the repo get MCP server `okf` (`.mcp.json`, `okf mcp .ai`): `okf_search`, `okf_show`, `okf_validate` allowed, `okf_create/update/relate` denied in `.claude/settings.json` (cards change only in a PR). `check_okf.py` prints the `--scorecard` summary as WARN (the tool reads OKF v0.2: its ISO-date and `generated.md` complaints are noise). Distill-session: a rule or decision learned in a unit becomes a proposed card in that unit's PR (or a new class C PR), never a direct write; local Claude memory keeps current task state only and links the cards.
