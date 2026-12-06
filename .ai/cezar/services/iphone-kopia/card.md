---
type: Module
description: CT 201 on ASUS: nightly encrypted iPhone backup over Wi-Fi (idevicebackup2) in the backup window; HA alerts after 3 days without one.
service: iphone-kopia
domain: data-continuity
code_refs: [deploy/iphone-kopia/**, .ai/cezar/services/iphone-kopia/events.yaml, .ai/cezar/services/iphone-kopia/invariants.yaml, .ai/cezar/services/iphone-kopia/agent.yaml]
docs: [deploy/iphone-kopia/README.md]
generated: {by: claude-code/homelab, at: 2026-12-06T22:04:06Z}
stale_after: "2027-02-22"
---
# CT 201 `iphone-kopia` (iPhone backup on ASUS) (host agent card)
Moved: module [iphone-kopia](okf:modules/iphone-kopia) (HOM-867 T6.6) now holds the contract, events, agent, deploy and procedure; this folder stays until T7.
Infra compute card (tier 0): [infra/compute/iphone-kopia](../../../infra/compute/iphone-kopia/card.md).

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- State: live on ASUS, read 2026-12-06 (HOM-1099): CT 201 `running`, `onboot: 1`, 192.168.51.18, 2 cores/1 GiB/8 GiB rootfs, mp0 `/mnt/datastore/wd12/iphone-kopia` -> `/srv/iphone`, USB bind mount; `iphone-kopia-noc.timer` active (next 02:05), service not run since the current boot (the ASUS boots nightly, so an empty timestamp says nothing older; HOM-120 records a 02:05 run that tried twice and failed for lack of pairing); phone paired 2026-11-15 per HOM-120, not re-checked in the 2026-12-06 read; first full backup not recorded (HOM-120 steps 7-12 open); owner decided 2026-11-23 to move to an evening backup with a notification. Design: CT 201 on the ASUS `pbs` node, `onboot`; starts when Lenovo wakes the ASUS at 01:55.
- Known fault, read 2026-12-06 (HOM-1147, open): no `features: nesting=1`, AppArmor denies; 9 failed units in the CT (incl. `systemd-logind`, `systemd-networkd`, `nftables`); `netmuxd` active, `/srv/iphone` is on the WD12.
- `iphone-kopia-noc.timer` on the ASUS at 02:05: the CT finds the phone (cable, then Wi-Fi via netmuxd) and runs `idevicebackup2` (encrypted).
- Unofficial tools (libimobiledevice, netmuxd): a major iOS update can break Wi-Fi backup; HA notifies after 3 days without a backup.
- Files: `deploy/iphone-kopia/{asus,ct,ha}`; installed by the owner over lane 3 (no pve-op on ASUS).

## Do
1. Check last backup state via the HA sensor or the ASUS inside the window (lane 3).

## Don't
- Never read or copy backup contents; never handle the backup password.
- Never pair or unpair the phone (owner).

## Check
- `python3 deploy/iphone-kopia/test_iphone_kopia.py`.

## Glossary
- kopia iPhone: idevicebackup2 full encrypted backup.
- parowanie: trust between iPhone and the CT.
