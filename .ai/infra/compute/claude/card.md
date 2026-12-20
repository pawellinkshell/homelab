---
type: lxc
vmid: 103
node: okf:infra/nodes/lenovo
ip: 192.168.51.15
description: Compute unit CT 103 `claude` on node lenovo (192.168.51.15) - container of the resident Claude Code agent and its timers.
domain: agent-factory
code_refs: [.ai/platform/engine/claude-code/kod/README.md, .ai/infra/compute/claude/kod/**]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/standards/updates/kod/README.md, .ai/infra/README.md, .ai/platform/engine/claude-code/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T19:50:00Z}
stale_after: "2027-03-04"
---
# Compute `claude`: CT 103

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). Sessions, timers and settings are in the host agent folder [claude-code](../../../platform/services/claude-code/agent/card.md); this card holds only the container. `.ai/platform/engine/claude-code/kod/**` is class C (owner merges): this card only points at it. Sources in brackets.

## Facts
- LXC 103 `claude` on `pve`: Debian 13, unprivileged, `nesting=1`, `onboot=1`; 4 cores, 8 GB RAM, 2 GB swap, 16 GB on `local-lvm` (state 2026-11-24, HOM-544). [`.ai/infra/nodes/lenovo/kod/README.md` „Agent Claude Code (CT 103)”]
- Address `192.168.51.15/24` static in PVE, gateway `.1`, router reservation for MAC `BC:24:11:57:72:A8` (`claude.home`); DNS `.13` in PVE with `options single-request-reopen`. [`.ai/infra/nodes/lenovo/kod/README.md`; `.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Inbound in the LAN, read only: state files `:8770` and the merge-guard panel `:8090`. [`.ai/infra/README.md` „Usługi na Lenovo”]
- Agent user `claude` without sudo; permission rules in root-owned `/etc/claude-code/managed-settings.json`. Keys to other guests and hosts accept logins only from `192.168.51.15`. [`.ai/infra/nodes/lenovo/kod/README.md` CT 103 tables]
- Load: `zasoby.json` every 5 min (load, PSI, swap) feeds a dashboard tile, a Gatus alert and the cap on parallel agent sessions. [`.ai/infra/nodes/lenovo/kod/README.md` „Zużycie Claude”]
- Updates: unattended-upgrades security; before a host change a `pct snapshot`, kept 7 days. Backup: CT disk in nightly vzdump (`all=1`). [`.ai/platform/standards/updates/kod/README.md`; `.ai/infra/nodes/lenovo/kod/README.md` „Kopie zapasowe”]
- Scheduled jobs of user `claude` (`ct103-zadanie@<job>`, its `ct103-*.timer` files, the failure alarm) and `wiedza-budowa` are pve-op component `claude`, code in `kod/` (HOM-1781; `wiedza-budowa` lives here because `modules/wiedza/kod/manifest.json` is the CT 101 stack manifest). `node-update` (Node, `okf`, `gh`; pins in its head) runs from a checkout through `ct103-node-update.timer`; it is not in the manifest. [kod/README.md]

## Do
1. Resource changes: owner with `pct set` over lane 3, with a plan in Linear.

## Don't
- Never widen a key's `from=` beyond `192.168.51.15`.

## Check
- `ssh pve-op diag 103 config`; the „CT 103 — obciążenie” tile.
