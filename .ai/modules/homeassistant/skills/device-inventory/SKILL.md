---
name: device-inventory
description: Exports and reports every smart home hub and cloud with .ai/modules/homeassistant/kod/inwentarz.py (smart-home-inwentarz) and finds LAN devices by raw mDNS from CT 103; run to compare HA with the vendor apps, after new devices, or before areas are re-planned.
---

# Procedure: device inventory and LAN discovery

Unit of work: `.ai/modules/homeassistant/kod/inwentarz.py` (installed in CT 103 as `~/.local/bin/smart-home-inwentarz`) with its venv from `.ai/modules/homeassistant/kod/requirements.txt`. Module card: [card.md](@/card.md); detail: [smart-home-inventory](../../../../okf/smart-home-inventory.md). Runs in CT 103.

## When
- HA and a vendor app disagree on devices, a hub got new devices, or [room-areas](@/skills/room-areas/SKILL.md) needs a fresh Aqara export.

## Steps
1. State: `smart-home-inwentarz stan` lists configured systems (file names only) and a „zależności” row when the venv is missing. Pairing per system (`hue-paruj`, `dirigera-paruj`, `aqara-paruj`, `roomba-paruj`, `withings-paruj`, `garmin-paruj`) needs the owner at the hub or the login prompt; secrets go to `~/.config/homelab/smart-home` (700/600), never printed. [`.ai/modules/homeassistant/kod/inwentarz.py:1-35`; `.ai/modules/homeassistant/kod/README.md` „Co musisz zrobić”]
2. Venv (Roomba, Garmin): install or refresh from `origin/main` with the commands in `.ai/modules/homeassistant/kod/README.md` „Zależności”; the same commands refresh the installed script. `python3-venv` is an owner step.
3. Export: `smart-home-inwentarz eksport [system …]` → `~/smart-home-inwentarz/<date>/<system>.json` (700). Aqara rate-limits (429): backoff 2–40 s, stop after 5 refusals in a row; wait an hour before the next Aqara export. [doc „Eksport i raport”] From CT 103 name only the cloud systems: its egress firewall has blocked Hue, DIRIGERA and iRobot since 2026-12-05. Export and Hue/DIRIGERA pairing fail with `Connection refused`; `roomba-paruj` reports no answer on UDP 5678, and its „inna sieć Wi-Fi” hint is misleading there. Never work around the firewall. [`.ai/platform/engine/zapora-agentow/kod/README.md`]
4. Report: `smart-home-inwentarz raport --wyjscie ~/smart-home-inwentarz/raport.md`. Exports and report never go to the repo, Linear or a PR (full map of the home); post counts and findings only.
5. Counting: Aqara only from the Aqara cloud (the API count is inflated by channels and duplicates); DIRIGERA lists VALLHORN twice; 42 Tuya entries are Aqara ghosts. [`.ai/okf/smart-home-inventory.md`]
6. LAN discovery without tools: raw mDNS from CT 103 (stdlib socket to `224.0.0.251:5353`, PTR `_services._dns-sd._udp.local`, then `_matter._tcp`, `_hap._tcp`, `_meshcop._udp`); hostnames via `dig -x <ip> @192.168.51.1`. Matter fabric = the 16-hex prefix of a `_matter._tcp` instance (HA: `523FC0F81E11FC07`). Most Wi-Fi IoT is on another Wi-Fi: record it with `reczne-dodaj`. [`.ai/okf/smart-home-inventory.md` Do]
7. Health data: Withings and Garmin give device lists only; never request or save measurements.

## Check
- `python3 .ai/modules/homeassistant/kod/test_inwentarz.py`.
- `smart-home-inwentarz stan` shows the systems you exported as configured; the report's summary counts match the vendor apps.
