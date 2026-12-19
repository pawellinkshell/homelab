---
type: Module
description: ASUS N550JK `pbs` (192.168.51.14): Proxmox VE + PBS, datastore wd12; on only ~01:00–04:47 for the nightly backup.
code_refs: [.ai/platform/services/pbs/agent/events.yaml, .ai/platform/services/pbs/agent/invariants.yaml, .ai/platform/services/pbs/agent/agent.yaml]
docs: [.ai/infra/nodes/asus/kod/README.md, .ai/platform/services/nightly-backup/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-18T20:44:23Z}
stale_after: "2027-02-22"
---
# ASUS `pbs` (Proxmox VE + Proxmox Backup Server) (host agent card)
Infra node card (tier 0): [infra/nodes/asus](../../../../infra/nodes/asus/card.md).

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- ASUS N550JK, i7-4700HQ, 16 GB RAM, SSD Plextor 256 GB (system); PBS is a package on the host, not a guest.
- Datastore `wd12` = WD 12 TB USB, ext4, `/mnt/datastore/wd12`; vzdump from Lenovo and the Immich file backup land there.
- Runs only ~01:00–04:47: Lenovo wakes it by WoL (`nic0`, mode `g`); `ssh pve-op asus-poweroff` turns it off only when no backup or PBS task runs. Silence outside the window is normal.
- Guest CT 201 `iphone-kopia` (own folder [iphone-kopia](../../../../modules/iphone-kopia/card.md)); offsite copy to Google Drive: `.ai/platform/services/nightly-backup/kod/README.md`.
- Agent lanes: lane 2 `ssh asus <cmd>` (owner toggle, claude-gate), lane 3 `ssh asus-ask <cmd>`; no pve-op on ASUS.

## Do
1. Check state through the backup chain first (card [backup](../../../../okf/backup.md), Homepage ASUS tile); reach the host only inside the window.

## Don't
- Never unplug, remount or format `wd12`, and never prune or delete PBS snapshots: owner only.
- Never keep the ASUS on outside the window without a reason in Linear.

## Check
- `ssh pve-op recent 20` (asus-poweroff entries); PBS tasks via the ASUS tile; inside the window `ssh asus-ask 'proxmox-backup-manager datastore list'`.

## Glossary
- pbs: ASUS Proxmox node name and the backup server on it.
- wd12: the PBS datastore on the 12 TB WD disk.
- okno: the nightly window ~01:00–04:47.
