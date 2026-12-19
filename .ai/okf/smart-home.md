---
type: Module
description: Smart home hubs on the LAN, how each reaches Home Assistant, and the rules for automations across them.
domain: home
code_refs: [.ai/modules/homeassistant/kod/README.md]
docs: [.ai/modules/homeassistant/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-02-22"
---
# Smart home (hubs → Home Assistant)
Domain (tier 1, HOM-867): [home](okf:domains/home). Home Assistant itself is module [homeassistant](okf:modules/homeassistant) (contract, events, agent, deploy, procedures; HOM-949); this card and the narrow ones keep the detail facts.

Service folder (events, rules, agent profile): [glos](../modules/glos/card.md).

Narrow cards: [smart-home-matter](smart-home-matter.md) (Matter fabrics, radio plan, Aqara/DIRIGERA/Tuya in HA, HomeKit Bridge), [smart-home-lights](smart-home-lights.md) (room lights, areas, dashboard, Assist exposure), [smart-home-appliances](smart-home-appliances.md) (washer, dryer, dishwasher, oven), [smart-home-inventory](smart-home-inventory.md) (inventory, mDNS), [smart-home-voice](smart-home-voice.md) (stack glos), [smart-home-questions](smart-home-questions.md) (stack pytania, takeovers).

## Facts
- Service folders (HOM-385): [pytania](../modules/pytania/card.md), [ezviz-proxy](../modules/ezviz-proxy/card.md), [glos](../modules/glos/card.md), [ha-asus-ladowanie](../modules/ha-asus-ladowanie/card.md) (proposal): rules, events and agent profile per stack.
- HA: VM 100 `192.168.51.11:80`, 2026.11.0 on 2026-11-14. Agents read and change HA only through the gate `ha-admin` :8206 allow-list (HOM-354, card [agent-gate](../platform/engine/bramka/card.md)); gate 8204 reads with a non-admin `bramka` token since 2026-12-05 (HOM-247).
- On 2026-11-14 HA was in no Matter fabric. Since 2026-11-15 (HOM-262 stage 1): Hue integration (45 devices) and Matter integration (Matter Server) added by the owner; Thread and SmartThings integrations also present; LG ThinQ moved to HOM-288. The EZVIZ doorbell picture is not in HA (HOM-1422: go2rtc RTSP is closed to it; HOM-114 added the camera).
- Hubs (mDNS): Aqara M3 `.62` fw 4.5.90 (Zigbee, Thread BR, Matter controller + bridge on :5552, HomeKit unpaired since 2026-11-23, its old "Hall Hub M3" bridge removed from Dom); Hue Bridge Pro BSB003 `.127` (`_hue._tcp`, Matter, Zigbee channel 25); IKEA DIRIGERA `.251` sw 2.975.4 (`_ihsp._tcp` :8443, Matter, Thread BR); "SmartGateway" `.240` (= "Matter ZigBee Hub HALL" in the Smart Life/Tuya app; Zigbee channel 11, Matter + OpenThread BR "TMSthread"; not an Apple Home bridge; its Tuya devices are active: IR remote, 2 ceiling fans (left/right) powered by the Aqara switch "Light Switch Point Living Room" (H2 `_5`/`_6`, same lines as Tento L/R; they start only by remote/Tuya IR, not on power), Sharp purifier pushers; the hub stays); HomePod mini "Kitchen" `.254` (Apple Home hub, Thread BR). LG fridge in the DHCP pool; Electrolux, LG, EZVIZ are cloud-only. Samsung washer `.21` / dryer `.22` are local (LocalThings).
- HA backup and updates: no separate HA backup, only nightly `vzdump` of VM 100 (restore = restore the VM); HA OS and Core update through HA's own updater (HA makes its own backup first), manual, with a Homepage notice (`.ai/platform/standards/updates/kod/README.md`). HomeKit Bridge config (`configuration.yaml` block) lives only in HA, not in the repo.
- `.ai/modules/ha-asus-ladowanie/kod/asus_ladowanie.yaml` (HOM-20, `.ai/modules/ha-asus-ladowanie/kod/README.md`): HA package that charges the ASUS battery through an Aqara plug; archived proposal, NOT to be deployed (HOM-20/HOM-421: Lenovo drives the strip). Repo-held HA automations (washer, dryer, dishwasher, oven, dimmers) live in `.ai/platform/engine/bramka/kod/automatyki/*.json` and are saved by `ha-admin automatyka <nazwa>` (HOM-421).
- Hard rule (HOM-11): never re-pair Aqara devices off the M3; ~300 Aqara scenes depend on them.
- Aqara app shows 89 accessories (API count 118 is inflated by channels and duplicates).
- Path per system: Hue = core Hue integration (local, done); Tuya devices under SmartGateway = Tuya integration (Matter in Smart Life excludes Zigbee and IR); Aqara, IKEA = Matter multi-admin (both done); LG = core LG ThinQ (PAT); Samsung = HACS LocalThings (local OCF/CoAP-DTLS by IP, no cloud, no paid SmartThings plan; owner 2026-11-16; washer and dryer share one Aqara plug, so power metering cannot tell them apart); Electrolux = HACS "Electrolux Status" (albaintor, cloud, app account login, country `pl`), read only; dishwasher and oven.
- Split: in-system scenes stay in the vendor hub; HA owns cross-system automations, notifications and the dashboard; one automation owner per device.

## Do
1. Owner steps and phases: `.ai/modules/homeassistant/kod/README.md`; Aqara pilot: HOM-258.

## Don't
- Never suggest HomeKit Controller for a hub already paired with Apple Home (one HomeKit controller only).
- Never automate in HA a device that an Aqara scene already drives.
- Never document DHCP-pool devices in the address map (only `.62`, which sits outside the pool).
