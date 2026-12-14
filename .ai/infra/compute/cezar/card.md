---
type: lxc
vmid: 104
node: okf:infra/nodes/lenovo
ip: 192.168.51.16
description: Compute unit CT 104 `orca` on node lenovo (192.168.51.16) - container that is the security boundary for unattended CLI agents.
domain: agent-factory
code_refs: [deploy/orca/README.md, deploy/zapora-agentow/104.fw]
docs: [docs/lenovo-pve.md, docs/service-addresses.md, deploy/zapora-agentow/README.md]
generated: {by: claude-code/homelab, at: 2026-12-14T16:45:00Z}
stale_after: "2027-03-04"
---
# Compute `cezar`: CT 104

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). The task panel, timers and workflows are in the host agent folder [cezar](../../../platform/services/orca/agent/card.md); this card holds only the container. `deploy/orca/**` and `deploy/zapora-agentow/**` are class C (owner merges): this card only points at them. Sources in brackets.

## Facts
- LXC 104 `orca` (hostname `cezar` until 2026-12-14, HOM-1566) on `pve`: Debian 13, unprivileged, `nesting=1`, `onboot=1`, time zone `Europe/Warsaw` (without it timers run an hour late, HOM-67). [`docs/lenovo-pve.md` „Cezar (CT 104)”]
- Resources: 4 cores, 6 GiB RAM + 2 GiB swap, `cpuunits 50`, 32 GB on `local-lvm`; the owner sets limits with `pct set` (3 GiB was too small, HOM-793). [`docs/lenovo-pve.md` „Cezar (CT 104)”]
- Address `192.168.51.16/24` static in PVE, gateway `192.168.51.1`, DNS `.13` then `.1`; router reservation for MAC `BC:24:11:96:C5:98` (`orca.home`). [`docs/lenovo-pve.md`; `docs/service-addresses.md` „Mapa adresów”]
- Separate from CT 103 because agents here have a full shell in their worktrees and are not asked before commands: the container is the security boundary. [`docs/lenovo-pve.md` „Cezar (CT 104)”]
- Egress firewall rules `deploy/zapora-agentow/104.fw` (owner installs; not applied yet per the gate's folder): LAN only DNS, gate 8200–8205 + 8207–8218, Paperless MCP 8130, `pve-op` 22, CT 103 `:8770`, CT 109 `:22` (`sejf-tunel`), ICMP. [`deploy/zapora-agentow/104.fw`]
- Backup: whole CT in nightly vzdump (`all=1`, snapshot mode), no bind mounts. Updates: unattended-upgrades security, plus Tailscale and GitHub CLI origins. [`docs/lenovo-pve.md` „Cezar (CT 104)”]

## Do
1. Resource or network changes: owner with `pct set` over lane 3, with a plan in Linear.

## Don't
- Never expose port `4321` or enable Funnel; never add a bind mount from the host.

## Check
- `ssh pve-op status 104 cezar.service`.
