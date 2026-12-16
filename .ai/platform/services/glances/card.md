---
type: Module
description: Platform service glances - REST-only Glances API on the Proxmox hosts (temperature, battery, disks, NIC, live CPU and memory) for Homepage, unit glances-api@<ip>.
domain: foundations
code_refs: [.ai/platform/services/glances/kod/**]
docs: [.ai/platform/services/glances/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-16T23:03:26Z}
stale_after: "2027-03-04"
---
# Service: glances

Shared platform service (tier 0, [platform](../../card.md)): host sensors that the Proxmox API does not give (it has no temperatures). Runs on the hypervisors themselves, [pve-control](okf:infra/compute/pve-control) on nodes [lenovo](okf:infra/nodes/lenovo) and [asus](okf:infra/nodes/asus). Agent folder [glances](agent/card.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Template unit `glances-api@<ip>.service`, instance = host IP, port `61208`: Lenovo `http://192.168.51.10:61208/api/4/`, ASUS `http://192.168.51.14:61208/api/4/` (ASUS is up only in the nightly backup window). [`.ai/platform/services/glances/kod/README.md` table; `.ai/platform/services/glances/kod/glances-api@.service`]
- REST only (`--disable-webui`), all plugins off except `sensors`, `fs`, `network`, `cpu`, `mem`, `load`, `quicklook`: no process list, no update check, no autodiscovery. [`.ai/platform/services/glances/kod/glances-api@.service` `ExecStart`]
- Basic auth: user `glances`, password in `/root/.config/glances/glances.pwd`, set once by hand; Homepage reads it from `HOMEPAGE_VAR_GLANCES_PASSWORD`. [`.ai/platform/services/glances/kod/glances-api@.service` comment; `.ai/platform/services/glances/kod/README.md`]
- Unit hardening: `NoNewPrivileges=yes`, `ProtectSystem=full`, `PrivateTmp=yes`, `Restart=on-failure`. [`.ai/platform/services/glances/kod/glances-api@.service`]
- Filters in `/etc/glances/glances.conf` (CPU package temperature, battery, chosen disks, the physical NIC only) stay manual; Homepage takes list positions (`sensors.0` temperature, `sensors.1` battery), so the filter order matters. [`.ai/platform/services/glances/kod/README.md` „Instalacja”]
- The manifest targets only `pve` and restarts `glances-api@192.168.51.10`; the ASUS copy is installed by hand. [`.ai/platform/services/glances/kod/manifest.json`; `.ai/platform/services/glances/kod/README.md` „Zmiana pliku usługi”]
- Consumers: Homepage `glances` widgets and hoststats (host tiles, live Lenovo charts). [agent folder glances]

## Do
- Change the unit only in `glances-api@.service` and deploy it (DEPLOY.md); a filter change is an owner step on the host.

## Don't
- Never enable the web UI or the process plugin; never commit the password or `glances.conf`. [agent folder glances]
- Never use `$` in the password: Docker Compose interprets it in Homepage's `.env`. [`.ai/platform/services/glances/kod/README.md`]

## Check
- Host tiles on the Infrastruktura page show temperature; the owner can run `curl -s -u glances http://192.168.51.10:61208/api/4/sensors`.
