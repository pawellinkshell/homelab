---
type: Module
description: CT 103 `claude` (192.168.51.15): Claude Code Remote Control sessions, handoff, managed settings, hooks, usage timer; engine part claude-code.
domain: agent-factory
code_refs: [.ai/platform/engine/claude-code/kod/**, .ai/platform/engine/claude-code/agent/events.yaml, .ai/platform/engine/claude-code/agent/invariants.yaml, .ai/platform/engine/claude-code/agent/agent.yaml]
docs: [.ai/platform/engine/claude-code/kod/README.md, .ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T01:31:03Z}
stale_after: "2027-03-04"
---
# CT 103 `claude` (agent host, engine part claude-code)
Part of [engine](../card.md). Infra compute card (tier 0): [infra/compute/claude](../../../infra/compute/claude/card.md). Rules: `agent/invariants.yaml`; events: `agent/events.yaml`; agent: `agent/agent.yaml`.

## Facts
- The agent also has write scope for every file of `.ai/platform/engine/handoff/kod/`, which has no agent of its own (owner consent 2027-01-02, replaces the one-file exception of HOM-2024). [HOM-2242]
- Unprivileged Debian 13, 4 cores, 8 GB RAM; static 192.168.51.15 with a matching router reservation; DNS AdGuard.
- `claude-rc.service`: tmux with `claude remote-control --spawn=same-dir` in `/home/claude/homelab`; `.ai/platform/engine/handoff/kod/handoff` starts background sessions there.
- Laptop gate (HOM-757): an `authorized_keys` line of user `claude` with `restrict`, `from="192.168.51.28"` and forced command `.ai/platform/engine/claude-code/kod/laptop-brama` (run from `/home/claude/homelab`, so a stale checkout runs old scripts) lets the laptop start only the commands in `zdalne.json`; owner installs and removes it.
- `/etc/claude-code/managed-settings.json` from `.ai/platform/engine/claude-code/kod/managed-settings.json` (root 644, owner installs; class C) wins over user and repo settings. `disableBypassPermissionsMode: disable` (HOM-716): bypass mode skips `ask` rules, so lane 3 would run without the owner's click; sessions use `--permission-mode auto`. It denies the claude.ai Linear connector tools `save_*`, `delete_*`, `create_*` (HOM-1914): reads stay, writes go through `.ai/platform/engine/pr-flow/kod/linear`. The owner's laptop WSL installs the same file (HOM-714).
- `/etc/claude-code/managed-settings.d/10-wspolne.json` from `kod/managed-settings.d/` (HOM-718, owner installs): settings shared with CT 104 and the laptop (effort, autocompact, output caps, skills and connectors off, `claudeMd` owner rules, HOM-735), see [token-economy](../../../okf/token-economy.md).
- `kod/stanowisko-check` (HOM-714, HOM-718; SessionStart hook with `--quiet`) compares CT 103, CT 104, the laptop WSL or the native-Windows laptop (HOM-1035: shared drop-in in `C:\Program Files\ClaudeCode` only) with the repo (CT 104 needs only `claude`, `git`, `node` and the settings files, HOM-723); exit 0 = match. Hooks, plugins, skills, OKF MCP: card [agent-hooks](../../../okf/agent-hooks.md).
- `claude-usage.timer` every 5 min → `/var/lib/claude-usage/usage.json`, served on :8770 for Homepage (component `tokens`, `ssh pve-op deploy tokens`); the limit guards and merge-guard read it ([merge-guard](../../../okf/merge-guard.md)).
- Account `claude` has no sudo; pve-op ops for CT 103: snapshot, apt-upgrade.
- Agent memory, decisions, policies: card [agent-memory](../../../okf/agent-memory.md). Session traces in Langfuse (CT 110): [langfuse](../../../okf/langfuse.md). Service pages as an agent: [agent-browser](../../../okf/agent-browser.md).
- Code sits in `kod/` since HOM-1796 (formerly `deploy/claude-code`). [`kod/README.md`]

## Do
- Session start and end follow the standards [handoff](../../standards/handoff/card.md) and [model-routing](../../standards/model-routing/card.md).
- Changes to the agent's own rules go in a PR; the owner merges and installs them.

## Don't
- Never edit `/etc/claude-code/` or `~/.claude/settings.json` to widen your own permissions.
- Never stop the owner's session or a `working` one.

## Check
- `kod/stanowisko-check` exit 0; `claude ps`; `ssh pve-op diag 103 disk`; `curl -s 192.168.51.15:8770/usage.json | head -c 200`.

## Glossary
- sesja: one Claude Code session (interactive or background).
- handoff: start of the next session with a prompt (`.ai/platform/engine/handoff/kod/handoff`).
- managed settings: root-owned permission rules for CT 103.
