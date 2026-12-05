---
type: Module
description: VM 100 Home Assistant OS (192.168.51.11, port 80; tailnet `ha`): the home's automation host; agent for HA as a whole.
service: homeassistant
domain: home
code_refs: [.ai/cezar/services/homeassistant/events.yaml, .ai/cezar/services/homeassistant/invariants.yaml, .ai/cezar/services/homeassistant/agent.yaml]
docs: [docs/smart-home-plan.md, docs/lenovo-pve.md]
generated: {by: claude-code/homelab, at: 2026-12-05T18:49:45Z}
stale_after: "2027-02-22"
---
# VM 100 `homeassistant` (Home Assistant OS) (host agent card)
Infra compute card (tier 0): [infra/compute/homeassistant](../../../infra/compute/homeassistant/card.md).
Moved: module [homeassistant](okf:modules/homeassistant) (HOM-867 T6.1) now holds the contract, events, agent and deploy; this folder stays until T7.

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- VM 100 on pve, Home Assistant OS; HTTP on 80 (8123 closed), `ha.home`, tailnet `https://ha.tail5ef6d5.ts.net` via the `tailnet` stack (trusted proxy 192.168.51.12).
- Integrations: Hue, Matter (multi-admin: Aqara M3 and IKEA DIRIGERA), Tuya, Samsung, Electrolux; voice via [glos](../glos/card.md) and [pytania](../pytania/card.md) in CT 101.
- Aqara Home (hub M3) and Apple Home keep their own scenes; never migrate at the cost of Aqara scenes.
- Agents read HA through [bramka](../bramka/card.md) (:8204, non-admin user, writes 403); writes only through gate `ha-admin` (:8206, CT 103 only, fixed list incl. `light.turn_on/off`); other HA admin actions go through the owner.
- Backup: whole VM in nightly vzdump.

## Do
1. Read entities and history through bramka; a config change = a package or YAML in a service folder (glos, pytania, ha-asus-ladowanie) and an owner step.

## Don't
- Never toggle real devices (lights, relays, sockets) to test; ask the owner for a voice or UI test.
- Never use an HA admin token from a session.

## Check
- Bramka HA read endpoints; `smoke glos`, `smoke pytania` from CT 103.

## Glossary
- HA: Home Assistant.
- Assist: HA voice pipeline (Polish).
- przejęcia: voice phrases HA could not handle, read weekly.
