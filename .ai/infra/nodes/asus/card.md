---
type: Module
description: Physical node ASUS N550JK - Proxmox VE `pbs` + Proxmox Backup Server (192.168.51.14) - backup disk, WoL, power strip and the nightly window.
domain: data-continuity
code_refs: [.ai/infra/nodes/asus/kod/README.md, docs/architecture.md]
docs: [.ai/infra/nodes/asus/kod/README.md, .ai/modules/ha-asus-ladowanie/kod/README.md, .ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-03-04"
---
# Node `asus`: Proxmox VE `pbs` + Proxmox Backup Server

Tier 0 node of `.ai/infra/` (epic HOM-867; the root card `.ai/infra/card.md` comes with T2b, HOM-902, after HOM-904). Host agent folder: [pbs](../../../platform/services/pbs/agent/card.md). No deploy pipeline: pve-op has no ASUS target. Sources in brackets.

## Facts
- ASUS N550JK (2014), Intel i7-4700HQ, 16 GB RAM, system SSD Plextor 256 GB with Proxmox VE and PBS; node name `pbs`. PBS is a package on the host, not a guest. [`.ai/infra/nodes/asus/kod/README.md` header, „Sprzęt i wersje”]
- Address `192.168.51.14`, MAC `10:C3:7B:1B:FA:6A`, router name `pbs`; PVE GUI `https://192.168.51.14:8006`, PBS GUI `https://192.168.51.14:8007`; `pbs.home` resolves on AdGuard (via the router) and the router. [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”, „Usługi homelabu”, „DNS i aliasy `*.home`”]
- Network: onboard 1 Gb/s Ethernet to the router. [`docs/architecture.md` „Sieć domowa i dostęp zdalny”]
- Backup disk: WD USB 12 TB, ext4, PBS datastore `wd12` at `/mnt/datastore/wd12`, UUID `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5`; confirm UUID and path before maintenance (USB may re-enumerate). [`.ai/infra/nodes/asus/kod/README.md` „Dysk i datastore”]
- On only for the nightly backup, roughly 01:00–04:47; silence outside it is normal. Lenovo wakes it by WoL on `nic0` (mode `g`, set by `/etc/systemd/system/wol-nic0.service`), broadcast `192.168.51.255` UDP 9, and powers it off over a restricted SSH key after the jobs. [`.ai/infra/nodes/asus/kod/README.md` „WoL i wyłączanie”; `CLAUDE.md` „Easy to forget”]
- Power: since 2026-11-24 the ASUS charger and the WD 12 TB disk sit on one power strip behind a smart plug; plug off = no power = WoL cannot work, so every wake first switches the plug on by webhook. Without its charger the ASUS does not wake by WoL. Never cut the strip while the ASUS runs (datastore damage risk). [`.ai/infra/nodes/asus/kod/README.md` „Listwa i gniazdko Aqara (HOM-602)”, „Bateria”]
- Battery charge limit is not confirmed active (no `charge_control_end_threshold` in `/sys`). [`.ai/infra/nodes/asus/kod/README.md` „Bateria”]
- Current wake state and open incidents of the chain: card [backup](../../../okf/backup.md) (do not copy them here).
- Guest: CT 201 (`192.168.51.18`), runs only inside the window. [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Read-only monitoring when on: PVE API token with role `PVEAuditor`, PBS API token with role `Audit`, Glances on port 61208. [`.ai/infra/nodes/asus/kod/README.md` „Monitoring (Homepage)”]

## Do
1. Check the night through the backup chain first (card [backup](../../../okf/backup.md)); reach the host only inside the window, over lane 2/3 (card [host-access](../../../okf/host-access.md)).
2. Power on/off by day only through the owner's buttons or `ssh pve-op asus-poweroff` (refused while a backup, vzdump or PBS task runs). [`.ai/infra/nodes/asus/kod/README.md` „Ręcznie: przyciski na Homepage”]

## Don't
- Never connect with the poweroff key for diagnosis: its forced command powers the host off. [`.ai/infra/nodes/asus/kod/README.md` „Wyłączanie listwy po wyłączeniu ASUS-a”]
- Never unplug WD12 during backup, verify, prune or garbage collection. [`.ai/infra/nodes/asus/kod/README.md` „Dysk i datastore”]

## Check
- `ssh pve-op recent 20` (asus-poweroff entries); `ssh pve-op logs pve wake-pbs-for-backup.service` for the last wake. [`.ai/infra/nodes/asus/kod/README.md` „Gdy ASUS nie wstaje”]
