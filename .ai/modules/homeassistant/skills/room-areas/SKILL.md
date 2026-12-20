---
name: room-areas
description: Plans and applies HA areas and device names from the Aqara rooms with .ai/modules/homeassistant/kod/dom.py (plan, obszary --zapisz) through the gate; run after new devices, a new inventory export, or when a device sits in the wrong room or has no area.
---

# Procedure: room areas from Aqara rooms

Unit of work: `.ai/modules/homeassistant/kod/dom.py plan` and `obszary [--zapisz]`. Module card: [card.md](@/card.md); host: [VM 100](okf:infra/compute/homeassistant). Runs in CT 103 (the gate `ha-admin` answers only there; the Aqara export lives there).

## When
- New devices joined HA, or a fresh `smart-home-inwentarz eksport aqara` exists ([device-inventory](@/skills/device-inventory/SKILL.md)).
- A device shows in the wrong room on the dashboard „Dom”, or `plan` lists devices without a room.

## Steps
1. Rules (in the script): HA areas carry the Aqara room names (Living room, Kitchen, Dining room, Hall, Working room, Bedroom, Bathroom, Balcony, Outdoor); an Aqara device goes to its Aqara room by serial (HA serial = Aqara did without `lumi.`); Aqara room „Mobile” → room from the name suffix; other devices by name fragment (`FIXED_AREAS`: IKEA, Electrolux → kitchen; washer, dryer → hall), `OVERRIDE_AREAS` win over the integration's own area. [`.ai/modules/homeassistant/kod/dom.py:1-22,45-48`]
2. Dry run: `python3 .ai/modules/homeassistant/kod/dom.py plan` prints `device_id  old → new  name` per change and, on stderr, the count and the devices left without a room (phones, services, the Aqara scene „Włącz gniazdka” stay so on purpose). [`dom.py:286-294`; `.ai/okf/smart-home-lights.md`]
3. Read the plan; a change that moves a device the owner placed by hand, or a room you cannot confirm, goes to the owner first.
4. Apply: `python3 .ai/modules/homeassistant/kod/dom.py obszary --zapisz` creates a missing `Outdoor` area, then sets `area_id` and, only where the owner has not named the device, `name_by_user` = the Aqara app name. Every call goes through `ha-admin` and lands in the gate log. [`dom.py:295-307`]
5. Use `--aqara FILE` to pin a specific export; default is the newest `~/smart-home-inwentarz/*/aqara.json`.

## Check
- `python3 .ai/modules/homeassistant/kod/test_dom.py` (rules on a hand-made registry).
- `python3 .ai/modules/homeassistant/kod/dom.py plan` after the apply prints `zmian: 0`; `.ai/platform/engine/bramka/kod/ha-admin urzadzenia --obszar <area>` shows the devices.
- Then rebuild the dashboard if rooms changed: [dashboard-dom](@/skills/dashboard-dom/SKILL.md).
