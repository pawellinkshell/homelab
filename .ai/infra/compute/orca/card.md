---
type: lxc
vmid: 104
node: okf:infra/nodes/lenovo
ip: 192.168.51.16
description: Compute unit CT 104 `orca` on node lenovo (192.168.51.16) - container that is the security boundary for unattended CLI agents.
domain: agent-factory
code_refs: [.ai/platform/engine/orca/kod/README.md, .ai/platform/engine/zapora-agentow/kod/104.fw]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/engine/zapora-agentow/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-03-04"
---
# Compute `orca`: CT 104

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). Timers, registry and workflows are in the host agent folder [orca](../../../platform/services/orca/agent/card.md) and card [orca-ct104](../../../okf/orca-ct104.md); this card holds only the container. `.ai/platform/engine/orca/kod/**` and `.ai/platform/engine/zapora-agentow/kod/**` are class C (owner merges): this card only points at them. Sources in brackets.

## Facts
- LXC 104 `orca` (hostname renamed on 2026-12-14, HOM-1566) on `pve`: Debian 13, unprivileged, `nesting=1`, `onboot=1`, time zone `Europe/Warsaw` (without it timers run an hour late, HOM-67). [`.ai/infra/nodes/lenovo/kod/README.md` „Orca (CT 104)”]
- Resources: 4 cores, 6 GiB RAM + 2 GiB swap, `cpuunits 50`, 32 GB on `local-lvm`; the owner sets limits with `pct set` (3 GiB was too small, HOM-793). [`.ai/infra/nodes/lenovo/kod/README.md` „Orca (CT 104)”]
- Address `192.168.51.16/24` static in PVE, gateway `192.168.51.1`, DNS `.13` then `.1`; router reservation for MAC `BC:24:11:96:C5:98` (`orca.home`). [`.ai/infra/nodes/lenovo/kod/README.md`; `.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Separate from CT 103 because agents here have a full shell in their worktrees and are not asked before commands: the container is the security boundary. [`.ai/infra/nodes/lenovo/kod/README.md` „Orca (CT 104)”]
- Egress firewall rules `.ai/platform/engine/zapora-agentow/kod/104.fw` (owner installs; not applied yet per the gate's folder): LAN only DNS, gate 8200–8205 + 8207–8218, Paperless MCP 8130, `pve-op` 22, CT 103 `:8770`, CT 109 `:22` (`sejf-tunel`), ICMP. [`.ai/platform/engine/zapora-agentow/kod/104.fw`]
- Backup: whole CT in nightly vzdump (`all=1`, snapshot mode), no bind mounts. Updates: unattended-upgrades security, plus Tailscale and GitHub CLI origins. [`.ai/infra/nodes/lenovo/kod/README.md` „Orca (CT 104)”]

## Do
1. Resource or network changes: owner with `pct set` over lane 3, with a plan in Linear.

## Don't
- Never enable Funnel or expose a service port past Caddy; never add a bind mount from the host.

## Check
- `ssh pve-op status 104 homelab-repo-sync.timer`.
