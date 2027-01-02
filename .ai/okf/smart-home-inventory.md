---
type: Module
description: Smart home device inventory (smart-home-inwentarz), Aqara API limits, raw mDNS discovery from CT 103.
domain: home
code_refs: [.ai/modules/homeassistant/kod/inwentarz.py]
docs: [.ai/modules/homeassistant/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T09:55:32Z}
stale_after: "2027-02-22"
---
# Smart home: inventory and LAN discovery

Part of [smart-home](smart-home.md) (hubs, HA, automation split).
Procedures (module homeassistant): [device-inventory](../modules/homeassistant/skills/device-inventory/SKILL.md) (export, report, venv, mDNS discovery).

## Facts
- Inventory 2026-11-14 (`smart-home-inwentarz`, HOM-267; exports and report only in CT 103 `~/smart-home-inwentarz/`, never in the repo or Linear): ~155 physical devices. Hue 32 (24 offline), DIRIGERA 23, Aqara 118 = 92 own + 26 Hue copies via a dead Matter link, Tuya 53 = 11 + 42 orphan Aqara sub-devices, LG 1, Electrolux 2. Count Aqara only from the Aqara cloud. Findings: HOM-267 comment. DIRIGERA export counts VALLHORN twice (motion + light sensor, one serial): 23 entries = hub + 21 devices. HA vs inventory (HOM-483, 2026-11-25): IKEA and Tuya match; table in `.ai/modules/homeassistant/kod/README.md` „Porównanie HA z inwentarzem”.
- Aqara Open API rate-limits (code 429): a full export (~1,100 detail calls) can exhaust the quota for a while; the script retries with backoff and stops after 5 refusals in a row.
- Local systems (Hue, DIRIGERA, iRobot) cannot be paired or exported from CT 103 since 2026-12-05: its egress firewall rejects every LAN address outside the allow-list, on purpose (HOM-247, card [zapora-agentow](../platform/engine/zapora-agentow/card.md)). Sign: `Connection refused` at once on every TCP port; `roomba-paruj` instead reports no answer on UDP 5678 and wrongly hints at another Wi-Fi. `No route to host` is different: the device itself is off the network. The robots (Roomba s9+, Braava m6) belong to the LAN and were last read 2026-11-15; on 2027-01-02 the s9+ was off the network (HOM-2326). Cloud systems still export.
- Most other Wi-Fi IoT is on a separate Wi-Fi; `reczne-dodaj` records it by hand. Withings/Garmin: device lists only, never health values.

## Do
1. LAN inventory without tools: raw mDNS query from CT 103 (Python stdlib socket to 224.0.0.251:5353, PTR `_services._dns-sd._udp.local`, then `_matter._tcp`, `_hap._tcp`, `_meshcop._udp`); hostnames via `dig -x <ip> @192.168.51.1`.
2. Matter fabric = the 16-hex prefix of a `_matter._tcp` instance name; HA (python-matter-server) uses small sequential node ids.
3. Inventory: `smart-home-inwentarz stan|eksport|raport` (Roomba and Garmin need the venv from `.ai/modules/homeassistant/kod/requirements.txt`, see the doc's „Zależności”).
