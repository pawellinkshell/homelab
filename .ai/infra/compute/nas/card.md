---
type: lxc
vmid: 106
node: okf:infra/nodes/lenovo
ip: 192.168.51.23
description: Compute unit CT 106 `nas` on node lenovo (192.168.51.23) - thin contract card; the container is described by node nas.
domain: data-continuity
code_refs: [.ai/infra/compute/nas/kod/utworz-ct.sh]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/infra/compute/nas/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-03-04"
---
# Compute `nas`: CT 106

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). It carries the compute contract (`type`, `vmid`, `node`, `ip`) for CT 106; disk, container, Samba, firewall and backup facts stay on node [nas](okf:infra/nodes/nas), not repeated here. Sources in brackets.

## Facts
- LXC 106 `nas` on `pve`, created by `.ai/infra/compute/nas/kod/utworz-ct.sh` (unprivileged, 2 cores, 1 GB RAM, 4 GB rootfs, HDD as `mp0` with `backup=0`). [`.ai/infra/compute/nas/kod/utworz-ct.sh` `pct create`]
- Address `192.168.51.23`, MAC `BC:24:11:4E:A5:06`, static in PVE; router reservation still to add (`nas.home`). [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Not in `.ai/infra/updates/unattended-upgrades/kod/manifest.json` targets yet (added by the PR that creates the CT). [`.ai/infra/updates/unattended-upgrades/kod/manifest.json`]

## Don't
- Never add CT 106 facts here that node [nas](okf:infra/nodes/nas) already holds.

## Check
- Gatus `tcp://192.168.51.23:445` (no ping answer).
