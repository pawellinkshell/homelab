---
id: host-access
scope: [deploy/pve-op/**, deploy/claude-gate/**, deploy/claude-code/**]
docs: [docs/pve-op.md, deploy/claude-gate/README.md, deploy/claude-code/README.md]
updated: 2026-11-12 (HOM-179)
---
# Host access: pve-op first, toggle last
Purpose: how the agent changes hosts without root shells.

## Facts
- Hosts: Lenovo `pve` (192.168.51.10), ASUS `pbs` + PBS (192.168.51.14, on only ~01:55–04:47 for backup), CT 101 apps (Docker), CT 103 agent (192.168.51.15), CT 104 Cezar.
- `ssh pve-op <op>`: no toggle, mode `enforce`, logged, daily limits. `ssh pve-op help` lists ops; `can-i <op> <args>` dry-checks.
- Ops: status, logs, run listed oneshot units, restart listed services, snapshots, `apt-upgrade` in CTs, `deploy <component>` (files from `origin/main` per `deploy/<c>/manifest.json`), `diag <target> config|disk|storage|snapshots|docker|sums`, `app-diff`/`app-deploy <stack>` for CT 101, `mkdir-app 101 <name>`, `asus-poweroff`.
- `ssh pve` / `ssh asus` (sudo): only with the owner's Homepage toggle (AI → Claude, expires) and a Claude Code approval per call.

## Do
- Prefer pve-op; for tier-3 work ask the owner for the toggle, then one combined `ssh` call (state before, change, verify).
- Plain `ssh pve-op <op>`; options like `ssh -o …` are denied by managed settings.

## Don't
- No workarounds when access is off: no `docker run -v /:/host` in CT 101, no `curl -k` to the PVE API (pin the key).
- Never touch the router, Tailscale admin, or root-owned managed settings (`/etc/claude-code/managed-settings.json`): owner only.

## Check
- `ssh pve-op status <target>`, `ssh pve-op logs <unit>`.
