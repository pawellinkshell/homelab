---
type: Guide
description: Engine part claude-code - CT 103, the resident Claude Code agent host - sessions, handoff, managed settings, hooks and usage, routed to the host folder and the older cards.
domain: agent-factory
code_refs: []
docs: [.ai/platform/engine/claude-code/kod/README.md, .ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T21:30:34Z}
stale_after: "2027-03-04"
---
# Engine part: claude-code

Part of [engine](../card.md). Host: [claude](okf:infra/compute/claude) (CT 103). Detail stays in the host folder [claude-code](../../services/claude-code/agent/card.md) and the cards linked below. Sources in brackets.

## Facts
- `claude-rc.service` keeps `claude remote-control` in `/home/claude/homelab`; `.ai/platform/engine/handoff/kod/handoff` starts background sessions there. [host folder claude-code]
- `/etc/claude-code/managed-settings.json` (owner installs, class C) wins over user and repo settings; sessions run with `--permission-mode auto`, bypass mode is off. Shared settings for CT 103, CT 104 and the laptop come from `managed-settings.d/`. [host folder claude-code]
- `claude-usage.timer` writes `usage.json` every 5 min, served on :8770; the limit guards and merge-guard read it. [host folder claude-code; card [merge-guard](../../../okf/merge-guard.md)]
- Session hooks, plugins, skills and the OKF MCP: card [agent-hooks](../../../okf/agent-hooks.md); `.ai/platform/engine/claude-code/kod/stanowisko-check` compares a host with the repo at session start. [host folder claude-code]
- Agent memory, decisions and policies as cards: card [agent-memory](../../../okf/agent-memory.md). Session traces in Langfuse (CT 110): card [langfuse](../../../okf/langfuse.md). Looking at a service page as an agent: card [agent-browser](../../../okf/agent-browser.md).
- Code sits in `kod/` since HOM-1796 (formerly `deploy/claude-code`). [`kod/README.md`]
- The laptop starts only the commands in `zdalne.json` through a forced-command key (`.ai/platform/engine/claude-code/kod/laptop-brama`). [host folder claude-code]

## Do
- Session start and end follow the standards [handoff](../../standards/handoff/card.md) and [model-routing](../../standards/model-routing/card.md).
- Changes to the agent's own rules go in a PR; the owner merges and installs them. [host folder claude-code]

## Don't
- Never edit `/etc/claude-code/` or `~/.claude/settings.json` to widen your own permissions. [host folder claude-code]
- Never stop the owner's session or a `working` one. [host folder claude-code]

## Check
- `.ai/platform/engine/claude-code/kod/stanowisko-check` exit 0. [host folder claude-code]
