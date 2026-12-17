---
type: lxc
vmid: 101
node: okf:infra/nodes/lenovo
ip: 192.168.51.12
description: Compute unit CT 101 `docker` on node lenovo (192.168.51.12) - the shared Docker container that hosts most app stacks.
domain: platform
code_refs: [.ai/infra/compute/docker/kod/**]
docs: [docs/lenovo-pve.md, docs/service-addresses.md, docs/aktualizacje.md, docs/pve-op.md]
generated: {by: claude-code/homelab, at: 2026-12-17T12:00:00Z}
stale_after: "2027-03-04"
---
# Compute `docker`: CT 101

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). Stacks on it name their host with `"ct": "101"` in their manifest; `service_facts.py` writes their Runtime section from this card. The host agent folder is [docker](../../../platform/services/docker/agent/card.md). This card names no stack. Sources in brackets.

## Facts
- LXC 101 `docker` on `pve`: Docker with stacks in `/opt/<stack>`; system disk `local-lvm:vm-101-disk-0` 60 GB (grown from 40 GB on 2026-11-11, HOM-128). Cores and RAM are not recorded in the repo. [`docs/lenovo-pve.md` „Maszyny i aplikacje”]
- Address `192.168.51.12` from a router DHCP reservation (MAC `BC:24:11:D0:93:04`; `net0` has `ip=dhcp` in PVE, unlike the static guests). The router name differs from the hostname (see the map). [`docs/lenovo-pve.md`; `docs/service-addresses.md` „Mapa adresów”]
- Bind mount `mp0: /mnt/crucial` from the host, so PVE refuses snapshots („snapshot feature is not available”, 2026-11-07); a change is protected by copies of compose files, the previous image kept locally and the nightly backup. [`docs/aktualizacje.md` „Zasady wspólne”]
- Change window: pve-op changes CT 101 only 23:00–06:00, except snapshot, `app-deploy` of one stack and `mkdir-app`. [`docs/pve-op.md` targets]
- Agent access: `ssh docker` (key `claude@ct103-docker-ct101`, group `docker`) and the closed list `ssh docker-op` (`ct101-op`, forced command, no shell), both only from `192.168.51.15`. [`docs/lenovo-pve.md` CT 103 access table; `.ai/infra/compute/docker/kod/README.md`]
- Backup: CT disk in nightly vzdump (02:00, `all=1`); `/mnt/crucial` data goes to PBS by the separate post-vzdump script. Updates: unattended-upgrades security; images through Renovate and `app-deploy`. [`docs/lenovo-pve.md` „Kopie zapasowe”; `docs/aktualizacje.md` table]

## Do
1. Stack changes through `ssh pve-op app-deploy <stack>`; container changes: owner over lane 3, at night.

## Don't
- Never ask for a snapshot of CT 101 as a rollback plan; it has none.

## Check
- `ssh docker-op df`; `ssh pve-op diag 101 docker` (names, images, state).
