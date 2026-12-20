---
type: Module
description: CT 103 `claude` (192.168.51.15): Claude Code Remote Control sessions, handoff, supervisor, usage timer; managed settings in .ai/platform/engine/claude-code/kod.
code_refs: [.ai/platform/engine/claude-code/kod/**, .ai/platform/services/claude-code/agent/events.yaml, .ai/platform/services/claude-code/agent/invariants.yaml, .ai/platform/services/claude-code/agent/agent.yaml]
docs: [.ai/platform/engine/claude-code/kod/README.md, .ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T21:30:34Z}
stale_after: "2027-02-22"
---
# CT 103 `claude` (agent host) (host agent card)
Infra compute card (tier 0): [infra/compute/claude](../../../../infra/compute/claude/card.md).

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- Unprivileged Debian 13, 4 cores, 8 GB RAM; static 192.168.51.15 with a matching router reservation; DNS AdGuard.
- `claude-rc.service`: tmux with `claude remote-control --spawn=same-dir` in `/home/claude/homelab`; handoff starts background sessions (`.ai/platform/engine/handoff/kod/handoff`).
- Laptop gate (HOM-757): an `authorized_keys` line of user `claude` with `restrict`, `from="192.168.51.28"` and forced command `.ai/platform/engine/claude-code/kod/laptop-brama` (run from `/home/claude/homelab`, so a stale checkout runs old scripts) lets the laptop start only the commands in `zdalne.json`; owner installs and removes it.
- `/etc/claude-code/managed-settings.json` from `.ai/platform/engine/claude-code/kod/managed-settings.json` (root 644, owner installs; class C); it wins over user and repo settings. `disableBypassPermissionsMode: disable` (HOM-716): bypass mode skips `ask` rules, so lane 3 would run without the owner's click; sessions use `--permission-mode auto`. The owner's laptop WSL installs the same file (HOM-714).
- `/etc/claude-code/managed-settings.d/10-wspolne.json` from `.ai/platform/engine/claude-code/kod/managed-settings.d/` (HOM-718, owner installs): settings shared with CT 104 and the laptop (effort, autocompact, output caps, skills and connectors off, `claudeMd` owner rules, HOM-735), see [token-economy](../../../../okf/token-economy.md).
- `.ai/platform/engine/claude-code/kod/stanowisko-check` (HOM-714, HOM-718; SessionStart hook with `--quiet`) compares CT 103, CT 104, the laptop WSL or the native-Windows laptop (HOM-1035: shared drop-in in `C:\Program Files\ClaudeCode\` only) with the repo (CT 104 needs only `claude`, `git`, `node` and the settings files, HOM-723); exit 0 = match, card [agent-hooks](../../../../okf/agent-hooks.md).
- `claude-usage.timer` every 5 min → `/var/lib/claude-usage/usage.json`, served on :8770 for Homepage (component `tokens`, `ssh pve-op deploy tokens`).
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
- handoff: start of the next session with a prompt (.ai/platform/engine/handoff/kod/handoff).
- managed settings: root-owned permission rules for CT 103.
