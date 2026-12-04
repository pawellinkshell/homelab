---
type: Module
description: Glances REST API unit on pve and pbs: temperatures, battery, disks, NIC, live Lenovo charts for Homepage.
service: glances
domain: platform
code_refs: [deploy/glances/**, .ai/cezar/services/glances/events.yaml, .ai/cezar/services/glances/invariants.yaml, .ai/cezar/services/glances/agent.yaml]
docs: [deploy/glances/README.md]
generated: {by: claude-code/homelab, at: 2026-12-04T18:00:00Z}
stale_after: "2027-02-18"
---
# Glances (service card)
Platform service (tier 0): [platform/services/glances](../../../platform/services/glances/card.md).

Host stack (no containers). Read model „Obserwacja” (`docs/event-storming.md`): no domain events, so `events.yaml` lists only technical feeds, and `agent.yaml` is a maintenance profile, not a domain agent. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- Unit `glances-api@<ip>.service`: Lenovo `http://192.168.51.10:61208/api/4/`, ASUS `http://192.168.51.14:61208/api/4/` (ASUS only ~01:55–04:47).
- REST only (`--disable-webui`), plugins `sensors`, `fs`, `network`, plus `cpu`, `mem`, `load`, `quicklook` on Lenovo for the „Na żywo — Lenovo” charts; no process list.
- Basic auth user `glances`, password in `/root/.config/glances/glances.pwd`; Homepage reads `HOMEPAGE_VAR_GLANCES_PASSWORD`. `/etc/glances/glances.conf` stays manual.
- Manifest targets `pve` only (`ssh pve-op deploy glances`); the ASUS copy is installed by hand (README „Instalacja”).
- Consumers: hoststats and Homepage `glances` widgets in [homepage](../homepage/card.md); Proxmox has no temperatures in its API.

## Do
1. Change the unit: edit `glances-api@.service`, PR, `ssh pve-op deploy-diff glances`, `ssh pve-op deploy glances`.

## Don't
- Never enable the web UI or the process plugin; never commit the password or `glances.conf`.

## Check
- `curl -s -u glances:… http://192.168.51.10:61208/api/4/sensors` (owner); host tiles on the Infrastruktura page show temperature.

## Glossary
- **quicklook**: Glances plugin with CPU name and load, used by the live chart.
