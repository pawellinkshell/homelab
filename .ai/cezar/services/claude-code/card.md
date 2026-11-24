---
type: Module
description: CT 103 `claude` (192.168.51.15): Claude Code Remote Control sessions, handoff, supervisor, usage timer; managed settings in deploy/claude-code.
service: claude-code
domain: agent-factory
code_refs: [deploy/claude-code/**, .ai/cezar/services/claude-code/events.yaml, .ai/cezar/services/claude-code/invariants.yaml, .ai/cezar/services/claude-code/agent.yaml]
docs: [deploy/claude-code/README.md, docs/agent-handoff.md]
generated: {by: claude-code/homelab, at: 2026-11-24T14:00:00Z}
stale_after: "2027-02-22"
---
# CT 103 `claude` (agent host) (host agent card)

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- Unprivileged Debian 13, 4 cores, 8 GB RAM; static 192.168.51.15 with a matching router reservation; DNS AdGuard.
- `claude-rc.service`: tmux with `claude remote-control --spawn=same-dir` in `/home/claude/homelab`; handoff starts background sessions (`scripts/agent/handoff`).
- `/etc/claude-code/managed-settings.json` from `deploy/claude-code/managed-settings.json` (root 644, owner installs; class C); it wins over user and repo settings.
- `claude-usage.timer` every 5 min → `/var/lib/claude-usage/usage.json`, served on :8770 for Homepage (stack `deploy/claude-usage`, `ssh pve-op deploy claude-usage`).
- Account `claude` has no sudo; pve-op ops for CT 103: snapshot, apt-upgrade.

## Do
1. Changes to the agent's own rules are proposed in a PR; the owner merges and installs them.

## Don't
- Never edit `/etc/claude-code/` or `~/.claude/settings.json` rules to widen your own permissions.
- Never stop the owner's session or a `working` one.

## Check
- `claude ps`; `ssh pve-op diag 103 disk`; `curl -s 192.168.51.15:8770/usage.json | head -c 200`.

## Glossary
- sesja: one Claude Code session (interactive or background).
- handoff: start of the next session with a prompt (scripts/agent/handoff).
- managed settings: root-owned permission rules for CT 103.
