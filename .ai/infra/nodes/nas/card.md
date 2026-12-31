---
type: Module
description: Physical node nas - the 750 GB HDD on Lenovo and the Samba container CT 106 (192.168.51.23) that shares it, with its firewall.
domain: data-continuity
code_refs: [.ai/infra/compute/nas/kod/README.md, .ai/infra/compute/nas/kod/ct/nftables.conf, .ai/infra/compute/nas/kod/ct/smb.conf]
docs: [.ai/infra/compute/nas/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-29T02:28:17Z}
stale_after: "2027-03-04"
---
# Node `nas`: network disk (HDD + CT 106 Samba)

Tier 0 node of `.ai/infra/` (epic HOM-867; the root card `.ai/infra/card.md` comes with T2b, HOM-902, after HOM-904). Full disk rules and procedures: card [nas](../../../okf/nas.md); host agent folder [nas](../../../platform/services/nas/agent/card.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Disk: owner's 2.5" HDD 750 GB 7200 rpm (owner decision instead of buying an SSD), ext4 label `szybki`, mounted on `pve` at `/mnt/szybki` from fstab by UUID with `nofail`. [`.ai/infra/compute/nas/kod/README.md`; `.ai/infra/nodes/lenovo/kod/README.md` „Dysk sieciowy (CT 106)”]
- Container CT 106 `nas` on `pve`: Debian 13, unprivileged, `onboot=1`, 2 cores, 1 GB RAM, 4 GB rootfs, `192.168.51.23` (`nas.home`), fixed MAC `BC:24:11:4E:A5:06`; the disk enters as `mp0` → `/srv/szybki` with `backup=0`. [`.ai/infra/nodes/lenovo/kod/README.md` „Dysk sieciowy (CT 106)”]
- Kept apart from the shared Docker CT 101 so the service and its data do not depend on the app stacks and their updates. [`.ai/infra/compute/nas/kod/README.md` „Protokół i architektura”]
- Samba: SMB3 only, signing mandatory, no guest, no NetBIOS, Apple `fruit` extensions; three shares (one common for group `rodzina`, two private); accounts are Samba-only, passwords only in the vault. [`.ai/infra/compute/nas/kod/README.md`; `.ai/infra/compute/nas/kod/ct/smb.conf`]
- Firewall (nftables in the CT): input policy drop; accepts loopback, established/related, ICMP, and TCP 445 only from `192.168.51.0/24`; Tailscale clients arrive SNATed through the subnet router on `pve`; forward drop. [`.ai/infra/compute/nas/kod/ct/nftables.conf`]
- Throughput: an HDD gives about 100–130 MB/s, matching a 1 GbE client. [card [nas](../../../okf/nas.md)]
- Backup: the CT system in nightly vzdump; the data `/mnt/szybki` as PBS group `host/nas-auto` (14 daily, 8 weekly, 12 monthly). `vzdump-check` flags an unmounted disk, bad SMART or usage over 85 %. [`.ai/infra/compute/nas/kod/README.md` table; card [backup](../../../okf/backup.md)]
- Panel state in the repo: the Homepage tile still says „W przygotowaniu (HOM-281, czeka na dysk)” without ping or PVE status (HOM-425); live state of CT 106 is not confirmed here. [`.ai/modules/homepage/kod/config/services.yaml` lines 91–93]
- Not a pve-op deploy component; pve-op target 106 has only `read_units` and `apt_upgrade`, and the CT does not run yet (also absent from `.ai/infra/updates/unattended-upgrades/kod/manifest.json` targets). [card [nas](../../../okf/nas.md)]

## Do
1. Host steps (`nas-dysk`, `utworz-ct.sh`) only as described in [DEPLOY.md](deploy/DEPLOY.md).

## Don't
- Never pick the disk by `/dev/sdX`; never format without the owner's approval of that exact serial. [card [nas](../../../okf/nas.md)]
- Never open 445 beyond the LAN (no Funnel, no port forward). [card [nas](../../../okf/nas.md)]

## Check
- `python3 .ai/infra/compute/nas/kod/test_nas.py`; `ssh pve-op diag pve disk` (`/mnt/szybki`).
