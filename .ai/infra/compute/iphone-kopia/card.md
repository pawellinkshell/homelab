---
type: lxc
vmid: 201
node: okf:infra/nodes/asus
ip: 192.168.51.18
description: Compute unit CT 201 `iphone-kopia` on node asus (192.168.51.18) - privileged container that runs only while the ASUS is on (evening backup, night window).
domain: data-continuity
code_refs: [.ai/infra/compute/iphone-kopia/kod/**]
docs: [.ai/infra/compute/iphone-kopia/kod/README.md, .ai/modules/iphone-kopia/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/services/nightly-backup/kod/README.md, .ai/modules/homepage/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-22T10:00:00Z}
stale_after: "2027-03-04"
---
# Compute `iphone-kopia`: CT 201

Tier 0 compute unit of [infra](okf:infra) on node [asus](okf:infra/nodes/asus). The backup job is in the host agent folder [iphone-kopia](../../../modules/iphone-kopia/card.md); this card holds only the container and its CT-side code in `kod/ct/` (`setup.sh`, the usbmuxd unit, the backup, pairing and restore-test scripts). Sources in brackets.

## Facts
- State: CT 201 exists and runs (`onboot: 1`), read on the ASUS 2026-12-06; `nesting=1` set by the owner 2026-12-21: no failed units, `is-system-running` = `running`; AppArmor `lxc-201` still denies `mount`/`userns_create` from systemd sandboxing at CT start only (none a minute later), harmless. [HOM-1099; HOM-1147]
- Shape: LXC 201 on `pbs`, Debian 13, **privileged** (`--unprivileged 0`, USB of the phone), `features: nesting=1` (without it systemd runs degraded, HOM-1147), `onboot=1`, 2 cores, 1024 MB RAM + 512 MB swap, 8 GB on `local-lvm`, USB bus bound in `/etc/pve/lxc/201.conf`; data `mp0` on the WD12 datastore with `backup=0`. Number 201 keeps its PBS group apart from Lenovo guests. [`.ai/infra/compute/iphone-kopia/kod/README.md` „Kontener”]
- Address `192.168.51.18` static in PVE, router reservation `iphone-kopia` still to add. [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Runs only while the ASUS is on (evening ~20:40 until its self power-off, HOM-1966; night ~01:00–04:47); no ports and no SSH, so hoststats pings it in the window 02:05–04:40. [`.ai/modules/homepage/kod/README.md` HOM-609]
- Updates, OS: `unattended-upgrade` called by the evening `iphone-kopia-noc`, because its own 05:15/05:30 timers fall outside the window; `update-report` lists the CT with the LXC of both hosts. [`.ai/modules/iphone-kopia/kod/README.md`]
- USB bridge (HOM-1980): Debian `usbmuxd` (security updates with the OS), run as root by our `/etc/systemd/system/usbmuxd.service` (`--foreground`, enabled at boot), which overrides Debian's udev-started unit: the CT has no udev, so `iphone-kopia` restarts it while the phone is not visible. Cable only; netmuxd and Wi-Fi removed (`setup.sh` deletes the old binary and unit). Pairing records stay in `/srv/iphone/lockdown` via the `/var/lib/lockdown` symlink. [`kod/ct/usbmuxd.service`; `kod/ct/setup.sh`]
- Updates, tools (HOM-120): the pip tool `iphone-backup-decrypt` in `kod/ct/requirements-narzedzia.txt`, which is in the `pip_requirements` file patterns, and `!.ai/infra/compute/iphone-kopia/kod/**` exempts it from the pip disable rule; the owner merges its Renovate PRs. Rerun `setup.sh` after a change in `kod/ct/`. [`renovate.json`]

## Do
1. Creation: owner on the ASUS as root per `kod/README.md` „Kontener”; install and pairing per `.ai/modules/iphone-kopia/kod/README.md`.

## Don't
- Never treat silence outside the night window as a failure.

## Check
- Gatus group „ASUS · CT 201 kopia iPhone'a” during the window.
