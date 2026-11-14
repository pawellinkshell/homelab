---
type: Module
description: Smart home hubs on the LAN, how each reaches Home Assistant, and the rules for automations across them.
code_refs: [docs/smart-home-plan.md, docs/aqara-home-assistant.md]
docs: [docs/smart-home-plan.md, docs/aqara-home-assistant.md, docs/asystent-glosowy.md]
updated: 2026-11-14 (HOM-261)
stale_after: 2027-02-11T00:00:00Z
---
# Smart home (hubs → Home Assistant)

## Facts
- HA: VM 100 `192.168.51.11:80`, 2026.11.0 on 2026-11-14. Agents have no HA API yet (gate 8204 token on hold, HOM-247); HA state is unknown beyond mDNS.
- On 2026-11-14 HA was in no Matter fabric: no device advertised an HA operational instance. Only home device in HA: EZVIZ doorbell camera via go2rtc (HOM-114).
- Hubs (mDNS): Aqara M3 `.62` fw 4.5.90 (Zigbee, Thread BR, Matter controller + bridge on :5552, HomeKit paired with Apple Home); Hue Bridge Pro BSB003 `.127` (`_hue._tcp`, Matter); IKEA DIRIGERA `.251` sw 2.975.4 (`_ihsp._tcp` :8443, Matter, Thread BR); "SmartGateway" `.240` (Matter + OpenThread BR "TMSthread", likely Tuya, not in Apple Home); HomePod mini "Kitchen" `.254` (Apple Home hub, Thread BR). LG fridge in the DHCP pool; Samsung, Electrolux, LG, EZVIZ are cloud-only.
- Matter fabrics seen: Apple (Hue, DIRIGERA, HomePod); unknown B (Hue, DIRIGERA); unknown C (M3, SmartGateway); unknown D (M3 bridge + 2 Aqara Thread nodes). Four separate Thread networks and four Zigbee networks.
- Hard rule (HOM-11): never re-pair Aqara devices off the M3; ~300 Aqara scenes depend on them.
- Path per system: Hue = core Hue integration (local); Aqara, IKEA, SmartGateway = Matter multi-admin; LG = core LG ThinQ (PAT); Samsung = core SmartThings, paid Samsung plan from 2026-12-15 (recommended instead: power-metering plug); Electrolux = HACS "Electrolux Care Integration V2 (Not Official)", read only.
- Split: in-system scenes stay in the vendor hub; HA owns cross-system automations, notifications and the dashboard; one automation owner per device.

## Do
1. LAN inventory without tools: raw mDNS query from CT 103 (Python stdlib socket to 224.0.0.251:5353, PTR `_services._dns-sd._udp.local`, then `_matter._tcp`, `_hap._tcp`, `_meshcop._udp`); hostnames via `dig -x <ip> @192.168.51.1`.
2. Matter fabric = the 16-hex prefix of a `_matter._tcp` instance name; HA (python-matter-server) uses small sequential node ids.
3. Owner steps and phases: `docs/smart-home-plan.md`; Aqara pilot: HOM-258.

## Don't
- Never suggest HomeKit Controller for a hub already paired with Apple Home (one HomeKit controller only).
- Never automate in HA a device that an Aqara scene already drives.
- Never document DHCP-pool devices in the address map (only `.62`, which sits outside the pool).

## Check
- `_matter._tcp` instances on `.62`/`.127`/`.251`/`.240` gain one shared new fabric prefix after each hub is added to HA.
