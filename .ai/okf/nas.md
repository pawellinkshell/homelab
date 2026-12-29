---
type: Module
description: Network disk for the home: CT 106 nas (Samba) on the owner's 750 GB HDD at /mnt/szybki.
domain: data-continuity
code_refs: [.ai/infra/compute/nas/kod/**]
docs: [.ai/infra/compute/nas/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-29T20:59:13Z}
stale_after: "2027-02-13"
---
# NAS: CT 106 Samba on /mnt/szybki
Infra node card (tier 0): [infra/nodes/nas](../infra/nodes/nas/card.md).

## Facts
- Decision (owner 2026-11-15, HOM-281): own HDD 2.5" 750 GB 7200 rpm instead of buying the SSD from HOM-15 (variant B later). HDD ~100–130 MB/s = a 1 GbE client.
- L480 2.5" bay is 7 mm; most 750 GB 7200 rpm drives are 9.5 mm → USB 3 enclosure (needs a free port; network adapter + Crucial already use two; prefer powered/Y cable). smartctl over USB needs `-d sat` (scripts try plain, then sat).
- Host: ext4 label `szybki`, `/mnt/szybki`, fstab by UUID with `nofail,x-systemd.device-timeout=10s`, owner 100000 (CT root). Prepared by `.ai/infra/compute/nas/kod/nas-dysk` (`lista`, `sprawdz <serial>`, `formatuj <serial> --potwierdz <serial>`): disk chosen ONLY by serial; refuses system NVMe, Crucial (disks under `/` and `/mnt/crucial`), any mounted disk, any disk with active LVM/RAID/crypt children, size outside 500–1100 GB, bad SMART. Starts a long SMART test at the end.
- CT 106 `nas`: Debian 13 unprivileged, 2 cores, 1 GB, rootfs 4 GB, `192.168.51.23` with fixed MAC `BC:24:11:4E:A5:06`, `mp0 /mnt/szybki,mp=/srv/szybki,backup=0`, onboot. Created by `utworz-ct.sh` (also runs `ct/setup.sh` and `unattended-upgrades/install.sh 106`).
- Samba: SMB3 min, signing mandatory, `disable netbios`, `map to guest = never`, `hosts allow` LAN only, nftables only tcp/445 from 192.168.51.0/24 (Tailscale arrives SNATed via pve subnet router), `nmbd`/ssh off, `fruit` for Apple. Shares `wspolne` (@rodzina, setgid 2770), `prywatne-pawel`, `prywatne-domownik` (0700). Accounts uid 2001/2002, gid 2000, nologin.
- Passwords: owner only, vault first, then `read -rs` | `pct exec 106 -- smbpasswd -s -a <user>` (README „Hasła”). Never in chat/repo/Linear.
- Backup: CT system in vzdump; data `host/nas-auto` (card [backup](backup.md)). Health: `vzdump-check` `nas_check` (SMART + usage > 85 %).
- Panel until the CT runs (HOM-425): tile „Dysk sieciowy” says „w przygotowaniu” without `ping`/PVE status, row CT 106 in „Systemy” via `LXC_PLANNED` in `hoststats.py`, no shortcut on panel „Dom” (commented out in `.ai/modules/homepage/kod/dom/services.yaml`). After HOM-281: restore ping + `proxmoxVMID: 106`, drop `LXC_PLANNED["106"]`, uncomment the shortcut.
- No pve-op deploy component (reason, no smoke yet, rollback path: `.ai/infra/compute/nas/deploy-exception.yaml`); pve-op target 106 has only `read_units` and `apt_upgrade`. CT 106 is not in the uu manifest until it exists; the PR that creates it also adds smoke stack `nas` (`smbd.service`). Rollback: README „Wycofanie”.

## Do
1. Host steps (nas-dysk, utworz-ct.sh) run as root on pve via one lane-3 call from a `git archive origin/main .ai/infra/compute/nas/kod .ai/infra/updates/unattended-upgrades/kod` copy (README „Wdrożenie”), checks before/after in the same call.
2. Change Samba config: edit `ct/smb.conf`, `python3 .ai/infra/compute/nas/kod/test_nas.py`, after merge rerun only `ct/setup.sh` in CT 106 (README „Wycofanie” step 2, lane 3); never rerun `utworz-ct.sh` on an existing CT 106 (`agent.yaml` `never`).

## Don't
- Never pick the disk by `/dev/sdX`; never run `formatuj` without the owner's approval of that exact serial.
- Never touch the Crucial or `wd12`; no guest shares; no Funnel/port forward for 445.

## Check
- `ssh pve-op diag pve disk` (`/mnt/szybki`), `ssh pve-op logs pve vzdump-check.service --since 1d` (`dysk sieciowy OK`).
