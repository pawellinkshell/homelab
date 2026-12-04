---
type: lxc
vmid: 201
node: okf:infra/nodes/asus
ip: 192.168.51.18
description: Compute unit CT 201 `iphone-kopia` on node asus (192.168.51.18) - privileged container that runs only in the nightly backup window.
domain: data-continuity
code_refs: [deploy/iphone-kopia/README.md]
docs: [deploy/iphone-kopia/README.md, docs/service-addresses.md, docs/automation-inventory.md, docs/monitoring.md]
generated: {by: claude-code/homelab, at: 2026-12-04T18:00:00Z}
stale_after: "2027-03-04"
---
# Compute `iphone-kopia`: CT 201

Tier 0 compute unit of [infra](okf:infra) on node [asus](okf:infra/nodes/asus). The backup job is in the host agent folder [iphone-kopia](../../../cezar/services/iphone-kopia/card.md); this card holds only the container. Sources in brackets.

## Facts
- State: the repo does not confirm that CT 201 exists; the automation inventory lists it as planned, waiting for creation and pairing, and the map has no MAC yet. [`docs/automation-inventory.md`; `docs/service-addresses.md` „Mapa adresów”]
- Planned shape: LXC 201 on `pbs`, Debian 13, **privileged** (`--unprivileged 0`, USB of the phone), `onboot=1`, 2 cores, 1024 MB RAM + 512 MB swap, 8 GB on `local-lvm`, USB bus bound in `/etc/pve/lxc/201.conf`; data `mp0` on the WD12 datastore with `backup=0`. Number 201 keeps its PBS group apart from Lenovo guests. [`deploy/iphone-kopia/README.md` „Kontener”]
- Address `192.168.51.18` static in PVE, router reservation `iphone-kopia` still to add. [`docs/service-addresses.md` „Mapa adresów”]
- Runs only while the ASUS is on (~01:55–04:47); no ports and no SSH, so hoststats pings it in the window 02:05–04:40. [`docs/monitoring.md` HOM-609]
- Updates: `unattended-upgrade` called by the nightly job, because its own 05:15/05:30 timers fall outside the window. [`deploy/iphone-kopia/README.md`]

## Do
1. Creation and pairing: owner on the ASUS as root per `deploy/iphone-kopia/README.md`.

## Don't
- Never treat silence outside the night window as a failure.

## Check
- Gatus group „ASUS · CT 201 kopia iPhone'a” during the window.
