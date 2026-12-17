---
type: lxc
vmid: 201
node: okf:infra/nodes/asus
ip: 192.168.51.18
description: Compute unit CT 201 `iphone-kopia` on node asus (192.168.51.18) - privileged container that runs only in the nightly backup window.
domain: data-continuity
code_refs: [.ai/infra/compute/iphone-kopia/kod/**]
docs: [.ai/infra/compute/iphone-kopia/kod/README.md, .ai/modules/iphone-kopia/kod/README.md, docs/service-addresses.md, docs/automation-inventory.md, docs/monitoring.md]
generated: {by: claude-code/homelab, at: 2026-12-17T12:00:00Z}
stale_after: "2027-03-04"
---
# Compute `iphone-kopia`: CT 201

Tier 0 compute unit of [infra](okf:infra) on node [asus](okf:infra/nodes/asus). The backup job is in the host agent folder [iphone-kopia](../../../modules/iphone-kopia/card.md); this card holds only the container and its CT-side code in `kod/ct/` (`setup.sh`, netmuxd, the backup, pairing and restore-test scripts). Sources in brackets.

## Facts
- State: CT 201 exists and runs (`onboot: 1`), read on the ASUS 2026-12-06; open fault: no `nesting=1`, 9 failed units (HOM-1147). [HOM-1099; HOM-1147; `docs/automation-inventory.md`]
- Shape: LXC 201 on `pbs`, Debian 13, **privileged** (`--unprivileged 0`, USB of the phone), `onboot=1`, 2 cores, 1024 MB RAM + 512 MB swap, 8 GB on `local-lvm`, USB bus bound in `/etc/pve/lxc/201.conf`; data `mp0` on the WD12 datastore with `backup=0`. Number 201 keeps its PBS group apart from Lenovo guests. [`.ai/infra/compute/iphone-kopia/kod/README.md` „Kontener”]
- Address `192.168.51.18` static in PVE, router reservation `iphone-kopia` still to add. [`docs/service-addresses.md` „Mapa adresów”]
- Runs only while the ASUS is on (~01:00–04:47); no ports and no SSH, so hoststats pings it in the window 02:05–04:40. [`docs/monitoring.md` HOM-609]
- Updates: `unattended-upgrade` called by the nightly job, because its own 05:15/05:30 timers fall outside the window. [`.ai/modules/iphone-kopia/kod/README.md`]

## Do
1. Creation: owner on the ASUS as root per `kod/README.md` „Kontener”; install and pairing per `.ai/modules/iphone-kopia/kod/README.md`.

## Don't
- Never treat silence outside the night window as a failure.

## Check
- Gatus group „ASUS · CT 201 kopia iPhone'a” during the window.
