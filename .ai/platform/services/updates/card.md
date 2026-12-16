---
type: Module
description: Platform service updates - one service from three code folders - security-only unattended-upgrades in the containers, the hourly update report of the Proxmox hosts, and WUD watching the CT 109 images.
domain: foundations
code_refs: [.ai/infra/updates/unattended-upgrades/kod/**, .ai/infra/updates/update-report/kod/**, .ai/modules/wud-krytyczne/kod/**]
docs: [docs/aktualizacje.md, .ai/infra/updates/unattended-upgrades/kod/README.md, .ai/infra/updates/update-report/kod/README.md, .ai/modules/wud-krytyczne/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-16T17:15:00Z}
stale_after: "2027-03-04"
---
# Service: updates

Shared platform service (tier 0, [platform](../../card.md)) behind the rule that every layer is updated automatically or reported. One card for three code folders on purpose: they serve one process (the three agent folders share context „Aktualizacje”), each part alone is small, and they meet in one place, the update tiles. Who updates what (Renovate, host windows, appliances) stays in card [updates](../../../okf/updates.md); agent folders [unattended-upgrades](../unattended-upgrades/agent/card.md), [update-report](../update-report/agent/card.md), module [wud-krytyczne](okf:modules/wud-krytyczne) (domain foundations since HOM-1374). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- **unattended-upgrades** (containers): four apt files pushed to CTs 101–105 and 107–110; `install.sh` installs the package in a new CT. [`.ai/infra/updates/unattended-upgrades/kod/manifest.json`]
- Only Debian `${distro_codename}-security` (`#clear` drops the default origins); `Automatic-Reboot "false"`, every removal option off. [`.ai/infra/updates/unattended-upgrades/kod/52homelab-unattended-upgrades`]
- Timer drop-ins after the backup window: apt lists 05:15 (+10 min random), install 05:30 (+15 min random), `Persistent=false` so a started container never catches up into the window. [`.ai/infra/updates/unattended-upgrades/kod/apt-daily.timer.conf`; `.ai/infra/updates/unattended-upgrades/kod/apt-daily-upgrade.timer.conf`]
- **update-report** (Proxmox hosts): `/usr/local/sbin/update-report` on `pve`, `update-report.timer` 3 min after boot and then hourly; the ASUS copy is installed by hand (host awake only at night). [`.ai/infra/updates/update-report/kod/manifest.json`; `.ai/infra/updates/update-report/kod/update-report.timer`]
- It never installs anything: it reads pending packages, kernels, the containers' packages and last unattended run, and the appliance versions, then POSTs one JSON report per host to hoststats in CT 109 for the update tiles. [agent folder update-report; `.ai/infra/updates/update-report/kod/README.md`]
- **wud-krytyczne** (CT 109 images): stack in `/opt/wud-krytyczne`, What's Up Docker (192 MB, cron `47 */6 * * *`) with a read-only `docker-socket-proxy` (no POST, no port, internal network); API `192.168.51.26:8190` behind a read token, read by hoststats. CT 101 images are watched by `wud` in [metryki](okf:modules/metryki). [`.ai/modules/wud-krytyczne/kod/docker-compose.yml`; `.ai/modules/wud-krytyczne/kod/manifest.json`]
- WUD only reports, it has no trigger: Renovate updates the images. [agent folder wud-krytyczne; card updates]
- Not in a manifest: `wud.env` (secrets) and `wud-store` (rebuilds itself). [`.ai/modules/wud-krytyczne/kod/manifest.json`]

## Do
- A new container: add its id to the unattended-upgrades manifest `targets` in the same PR. [card updates]
- Anything apt and Renovate cannot see (npm, pip, binaries) gets its own timer or an entry in the update report. [card updates]

## Don't
- Never add non-security origins, reboot or removal to unattended-upgrades; never make update-report install or reboot; never give WUD an update trigger or a published proxy port. [agent folders]
- Never update in the backup window 01:55–05:00. [card updates]

## Check
- Tiles „Systemy” and „Aplikacje” on the Kopie i aktualizacje page; `python3 scripts/smoke/smoke.py <unattended-upgrades|update-report|wud-krytyczne>`.
