---
type: Module
description: Smart home hubs on the LAN, how each reaches Home Assistant, and the rules for automations across them.
code_refs: [docs/smart-home-plan.md, docs/aqara-home-assistant.md, scripts/smart-home/inwentarz.py, deploy/glos/docker-compose.yml, deploy/glos/zdania/pl/homelab.yaml]
docs: [docs/smart-home-plan.md, docs/aqara-home-assistant.md, docs/asystent-glosowy.md, docs/smart-home-inwentarz.md, deploy/glos/README.md]
updated: 2026-11-16 (HOM-266, HOM-291, HOM-261, HOM-262, HOM-267, HOM-258, HOM-259)
stale_after: 2027-02-11T00:00:00Z
---
# Smart home (hubs → Home Assistant)

## Facts
- HA: VM 100 `192.168.51.11:80`, 2026.11.0 on 2026-11-14. Agents have no HA API yet (gate 8204 token on hold, HOM-247); HA state is unknown beyond mDNS.
- On 2026-11-14 HA was in no Matter fabric. Since 2026-11-15 (HOM-262 stage 1): Hue integration (45 devices) and Matter integration (Matter Server) added by the owner; Thread and SmartThings integrations also present; LG ThinQ moved to HOM-288. EZVIZ doorbell camera via go2rtc (HOM-114).
- Hubs (mDNS): Aqara M3 `.62` fw 4.5.90 (Zigbee, Thread BR, Matter controller + bridge on :5552, HomeKit paired with Apple Home); Hue Bridge Pro BSB003 `.127` (`_hue._tcp`, Matter, Zigbee channel 25); IKEA DIRIGERA `.251` sw 2.975.4 (`_ihsp._tcp` :8443, Matter, Thread BR); "SmartGateway" `.240` (= "Matter ZigBee Hub HALL" in the Smart Life/Tuya app; Zigbee channel 11, Matter + OpenThread BR "TMSthread"; not an Apple Home bridge; its Tuya devices are active: IR remote, 2 ceiling fans driven by the Aqara switch "Light Switch Point Living Room", Sharp purifier pushers; the hub stays); HomePod mini "Kitchen" `.254` (Apple Home hub, Thread BR). LG fridge in the DHCP pool; Samsung, Electrolux, LG, EZVIZ are cloud-only.
- Matter fabrics (resolved 2026-11-15 from vendor apps and iOS): A = Apple Home, the only external controller before the pilot (Hue, DIRIGERA via Matter; M3 via HomeKit); B = iOS system fabric made when pairing Matter accessories; C = vendor apps (Aqara Home for M3, Smart Life for SmartGateway); D = Aqara Home (M3 controls its 3 Thread devices). Aqara "connected ecosystems" = 0 before the pilot (1 after; HA is a fifth fabric E, `523FC0F81E11FC07`); Alexa, Google, SmartThings are not connected. Three Thread networks: MyHome1622209271 (DIRIGERA + HomePod), AqaraHome-7d25 (M3), TMSthread_9c6f (SmartGateway); four Zigbee networks. Radio plan (HOM-266, 2026-11-16): Wi-Fi `pajaczek` ch 1/20 MHz blocks 802.15.4 ch 11–14; Zigbee targets Aqara 15, SmartGateway 20 (was 11, owner changes it in Smart Life), Hue 25, DIRIGERA unknown (not shown, not changeable); Aqara Thread stays on ch 11 (no in-app change, support change risks re-pairing P2/lock); never merge M3 or SmartGateway into the Apple Thread net (M3 only takes credentials at setup; re-adding the hub breaks scenes); HA preferred Thread net = MyHome1622209271 (owner step); new Thread devices via Apple Home or HA. Never write Matter pairing codes or Thread datasets to docs.
- Aqara pilot (HOM-258, 2026-11-15): M3 is in HA via Matter, fabric `523FC0F81E11FC07` node 1; Aqara "connected ecosystems" = 1; HA Matter shows 84 entries = bridge + 82 devices + 1 Aqara scene ("Włącz gniazdka" as a switch); 83 of 92 own cloud devices. Every Zigbee child of the M3 is in HA; the 9 missing are Hub M2 (offline) + its 2 plugs, FP2 (Wi-Fi), Door Lock and 2 Motion P2 (Matter devices, the bridge does not re-export Matter; P2 can join HA via Matter multi-admin after HOM-266), 2 IR virtual fans. Aqara scenes still work. Never click "Łączyć" at Apple Home (M3 stays on HomeKit). Apple Home unresponsive before the pilot: HOM-289.
- Hard rule (HOM-11): never re-pair Aqara devices off the M3; ~300 Aqara scenes depend on them.
- Aqara app shows 89 accessories (API count 118 is inflated by channels and duplicates).
- Path per system: Hue = core Hue integration (local, done); Tuya devices under SmartGateway = Tuya integration (Matter in Smart Life excludes Zigbee and IR); Aqara, IKEA = Matter multi-admin; LG = core LG ThinQ (PAT); Samsung = core SmartThings, paid Samsung plan from 2026-12-15 (recommended instead: power-metering plug); Electrolux = HACS "Electrolux Care Integration V2 (Not Official)", read only.
- Inventory 2026-11-14 (`smart-home-inwentarz`, HOM-267; exports and report only in CT 103 `~/smart-home-inwentarz/`, never in the repo or Linear): ~155 physical devices. Hue 32 (24 offline), DIRIGERA 23, Aqara 118 = 92 own + 26 Hue copies via a dead Matter link, Tuya 53 = 11 + 42 orphan Aqara sub-devices, LG 1, Electrolux 2. Count Aqara only from the Aqara cloud. Findings: HOM-267 comment.
- Aqara Open API rate-limits (code 429): a full export (~1,100 detail calls) can exhaust the quota for a while; the script retries with backoff and stops after 5 refusals in a row.
- iRobot robots (Roomba s9+, Braava m6) and most Wi-Fi IoT are not reachable from CT 103 (separate Wi-Fi); `roomba-dodaj` records them by hand. Withings/Garmin: device lists only, never health values.
- Voice assistant (HOM-259, owner 2026-11-15: variant A, no Voice PE, iPhone HA app as mic, HomePod mini "Kitchen" as AirPlay speaker via the Apple TV integration): stack `glos` in CT 101 `/opt/glos`, Wyoming Piper `:10200` (Polish voices gosia, darkman, mc_speech, bass, mls_6892) and Speech-to-Phrase `:10300` pinned to 1.4.x (newer lines lack Polish; model `pl_PL-coqui`, Coqui STT, not Kaldi). Built-in Polish templates are tiny, so `deploy/glos/zdania/pl/homelab.yaml` adds sentences copied from home-assistant/intents `tests/pl` (validate with hassil before a PR). HA matches area names literally: areas need locative aliases ("salonie"). s2p needs an admin HA token (`homeassistant/expose_entity/list` is admin-only) in `/opt/glos/.env`, vault item `Home Assistant — speech-to-phrase`. Claude for free questions: HOM-315 (new secret; s2p cannot transcribe free speech).
- Split: in-system scenes stay in the vendor hub; HA owns cross-system automations, notifications and the dashboard; one automation owner per device.

## Do
1. LAN inventory without tools: raw mDNS query from CT 103 (Python stdlib socket to 224.0.0.251:5353, PTR `_services._dns-sd._udp.local`, then `_matter._tcp`, `_hap._tcp`, `_meshcop._udp`); hostnames via `dig -x <ip> @192.168.51.1`.
2. Matter fabric = the 16-hex prefix of a `_matter._tcp` instance name; HA (python-matter-server) uses small sequential node ids.
3. Inventory: `smart-home-inwentarz stan|eksport|raport` (Roomba and Garmin need the venv from `scripts/smart-home/requirements.txt`, see the doc's „Zależności”).
4. Owner steps and phases: `docs/smart-home-plan.md`; Aqara pilot: HOM-258.
5. Voice: `python3 scripts/smoke/smoke.py glos` (Wyoming `describe` → `info` with `pl`); new sentence → edit `zdania/pl/homelab.yaml`, `app-deploy glos` restarts s2p, which retrains (1–3 min).

## Don't
- Never suggest HomeKit Controller for a hub already paired with Apple Home (one HomeKit controller only).
- Never automate in HA a device that an Aqara scene already drives.
- Never document DHCP-pool devices in the address map (only `.62`, which sits outside the pool).

## Check
- `_matter._tcp` instances on `.62`/`.127`/`.251` gain one shared new fabric prefix after each hub is added to HA.
