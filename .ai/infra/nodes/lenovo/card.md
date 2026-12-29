---
type: Module
description: Physical node Lenovo ThinkPad L480 - Proxmox VE host `pve` (192.168.51.10) - hardware, disks, NICs, power and host access.
domain: platform
code_refs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/infra/README.md]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/services/pve-op/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-29T18:04:59Z}
stale_after: "2027-03-04"
---
# Node `lenovo`: Proxmox VE host `pve`

Tier 0 node of `.ai/infra/` (epic HOM-867; the root card `.ai/infra/card.md` comes with T2b, HOM-902, after HOM-904). Host agent folder: [pve](../../../platform/services/pve/agent/card.md). Deploy of host components: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Lenovo ThinkPad L480, Intel i7-8550U, 32 GB RAM, internal SSD 512 GB; runs Proxmox VE as node `pve`. [`.ai/infra/nodes/lenovo/kod/README.md` „Sprzęt i sieć”]
- Address `192.168.51.10`, router name `pve` (`pve.home`); GUI `https://pve.home:8006`, login `root@pam` with TOTP. [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”; `.ai/infra/nodes/lenovo/kod/README.md` „Dostęp i bezpieczeństwo hosta”]
- Power: always on its charger, battery charge limited to 60 %. [`.ai/infra/nodes/lenovo/kod/README.md` „Sprzęt i sieć”]
- Disks: Crucial X9 Pro 2 TB USB mounted at `/mnt/crucial` and bind-mounted into CT 101 (`mp0`); its data is outside vzdump and copied by separate pxar jobs. HDD 750 GB ext4 label `szybki` at `/mnt/szybki` (fstab by UUID, `nofail`), mounted into CT 106. [`.ai/infra/nodes/lenovo/kod/README.md` „Crucial X9 Pro”, „Dysk sieciowy (CT 106)”]
- NICs: USB 2.5 GbE adapter `enx6c1ff7d340ad` (RTL8156B, driver `r8152`) in the router's 10G port, onboard Intel `nic1` (1 Gb/s) as backup; both in `bond0` active-backup (primary USB, ARP monitor 1000 ms to `192.168.51.1`, `primary_reselect failure`) under bridge `vmbr0` since 2026-11-24. Only the owner edits `/etc/network/interfaces`. [`.ai/infra/nodes/lenovo/kod/README.md` „Łącze zapasowe: bond karty USB i `nic1`”]
- The USB NIC can hang silently (no carrier loss, traffic stops); the host guard `straznik-lacza` (timer every minute) watches the link, see node [network](../network/card.md). [`.ai/infra/nodes/lenovo/kod/README.md` „Sprzęt i sieć”]
- Host DNS is the router `192.168.51.1`, not AdGuard. [`.ai/infra/nodes/network/kod/README.md` „DNS i aliasy `*.home`”]
- System NVMe: the host lost it and panicked on 2026-12-28 (HOM-2082); component [nvme-lenovo](../../../platform/services/nvme-lenovo/agent/card.md) keeps APST and ASPM L1 off and mirrors the kernel log to `/mnt/crucial/.slad-kernela` (Crucial USB disk). [`.ai/platform/services/nvme-lenovo/kod/README.md`]
- Tailscale runs on the host as subnet router for `192.168.51.0/24` with `--ssh` and `--accept-dns=false`; route approval in the Tailscale admin console is owner-only. [`.ai/infra/nodes/lenovo/kod/README.md` „Dostęp i bezpieczeństwo hosta”]
- Nightly role: at 01:00 it wakes the ASUS by WoL (broadcast `192.168.51.255`, UDP 9) and at 02:00 runs the vzdump job (`all=1`) to PBS storage `pbs-wd12`; chain details in card [backup](../../../okf/backup.md). [`.ai/infra/nodes/lenovo/kod/README.md` „Kopie zapasowe”, „Automatyczne zasilanie hosta kopii”]
- Guests: VM 100 and CT 101–110 (list and roles in `.ai/infra/nodes/lenovo/kod/README.md` „Maszyny i aplikacje” and `.ai/infra/nodes/network/kod/README.md` „Mapa adresów”); one compute card each from T2b.

## Do
1. Read-only first: `ssh pve-op diag pve config|disk|storage|snapshots`, `ssh pve-op drift`. [`.ai/platform/services/pve-op/kod/README.md`]
2. Host network, fstab, storage or guest config changes: an owner step over lane 3 with a plan in Linear (card [host-access](../../../okf/host-access.md)).

## Don't
- Never reboot `pve` or change `vmbr0`/`bond0` from an agent session.
- Never unmount or clean `/mnt/crucial`. [`.ai/infra/nodes/lenovo/kod/README.md` „Crucial X9 Pro”]

## Check
- `ssh pve-op diag pve disk` (`/mnt/crucial`, `/mnt/szybki`); bond state in `/proc/net/bonding/bond0` (`ARP Polling Interval (ms): 1000`). [`.ai/infra/nodes/lenovo/kod/README.md` „Łącze zapasowe”]
