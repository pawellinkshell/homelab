---
type: lxc
vmid: 102
node: okf:infra/nodes/lenovo
ip: 192.168.51.13
description: Compute unit CT 102 `adguard` on node lenovo (192.168.51.13) - the container of the home network's primary DNS.
domain: platform
code_refs: [.ai/infra/nodes/lenovo/kod/README.md]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/standards/updates/kod/README.md, .ai/platform/services/pve-op/kod/README.md, .ai/infra/nodes/asus/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T04:35:08Z}
stale_after: "2027-03-04"
---
# Compute `adguard`: CT 102

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). DNS behaviour and rules are in the host agent folder [adguard](../../../platform/services/adguard/agent/card.md) and node [network](okf:infra/nodes/network); this card holds only the container. Sources in brackets.

## Facts
- LXC 102 `adguard` on `pve`. Cores, RAM and disk are not recorded in the repo. [`.ai/infra/nodes/lenovo/kod/README.md` „Maszyny i aplikacje”]
- Disk: rootfs 4 GB on `local-lvm` (grown from 2 GB in HOM-49 after it filled up, `/opt/AdGuardHome` then 1.1 GB); 49 % on 2026-12-07, 82 % on 2026-12-30 (~50 MB/day). Gatus „CT 102 dysk” alarms at ≥ 85 % (hoststats `dysk_ct102`, HOM-1183). On 2026-12-30 `/opt/AdGuardHome/data` held 2.2 GB with the query log kept 90 days (file enabled) and statistics 1 day, so the query log is the likely cause (inferred from settings, no per-file sizes); rotation only renames `querylog.json` to `.json.1`, so a shorter retention frees space at the following rotation, not at once. [`ssh pve-op diag 102 disk`, `diag 102 config`; owner reading in HOM-1183; `.ai/modules/homepage/kod/gatus/config.yaml`]
- Address `192.168.51.13`, MAC `BC:24:11:1B:B0:CE`, router reservation `adguard` (`adguard.home`); the only DNS handed out by DHCP, router `.1` is the fallback. Its address is fixed by rule: HOM-30 (a CT took it) broke DNS. [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”, „DNS i aliasy”; `CLAUDE.md` „IP addresses”]
- Change window: pve-op changes CT 102 only 23:00–06:00 (DNS of the whole network); restart of its service only at night. [`.ai/platform/services/pve-op/kod/README.md` targets and `restart`]
- Updates: Debian security via unattended-upgrades; the DNS app by its own updater, manually with a dashboard notice; before a host change a `pct snapshot` on `local-lvm`, kept 7 days. [`.ai/platform/standards/updates/kod/README.md` table and „Zasady wspólne”]
- Backup: CT disk in nightly vzdump (02:00, `all=1`). Restore test on the ASUS 2026-11-22: 1.35 GiB, restore 22 s, start 6 s, service active. [`.ai/infra/nodes/lenovo/kod/README.md` „Kopie zapasowe”; `.ai/infra/nodes/asus/kod/README.md` „Test odtworzenia”]

## Do
1. Container changes: owner over lane 3, at night, after a snapshot.

## Don't
- Never give another guest `192.168.51.13`; never change CT 102 in the daytime.

## Check
- `ssh pve-op diag 102 config`, `diag 102 disk`; `dig @192.168.51.13 pve.home`.
