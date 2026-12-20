---
name: room-light
description: Creates or updates a power-gated room light „Światło <pokój>” with its „Barwa” sensor and „Światło adaptacyjne” switch through ha-admin; run when a relay or Hue lamp is added, moved or replaced, or a room light misbehaves (stays dark, ignores brightness or colour).
---

# Procedure: room light

Unit of work: the gate helpers `ha-admin swiatlo-pomieszczenia`, `barwa-pomieszczenia`, `swiatlo-adaptacyjne` (`.ai/platform/engine/bramka/kod/ha-admin`, CT 103). Module card: [card.md](@/card.md); detail and map: [smart-home-lights](../../../../okf/smart-home-lights.md), table in `.ai/modules/homeassistant/kod/README.md` „Światła pomieszczeń z odcinaniem zasilania”.

## When
- A Hue lamp or an Aqara relay of a room changed, or a new room needs a light.
- „Światło <pokój>” does not light the lamps, drops brightness or colour, or the assistant reports a colour change it did not make.

## Steps
1. Rule: Hue bulbs are fed by Aqara relays; relays are off when the light is off (no standby), never "decoupled". The template light: on = relays → wait for Hue → Hue on; off = relays only. It has `level`/`set_level` and `temperature`/`set_temperature` (153–500 mireds = 2000–6535 K). [`.ai/okf/smart-home-lights.md`]
2. Map relay → room from the Aqara cloud names in the inventory export; relay → lamps only by toggling, and only with the owner's warning (household at home, owner 2026-11-24). Never touch the never-toggle relays: T1 `_4` Roomba, `_5` shoe dryer, `_9` vacuum, T2 dual relay (fan, mirror heater). Living-room H2 `_5`/`_6` also feed the ceiling fans.
3. Create or update: `ha-admin swiatlo-pomieszczenia "Światło <pokój>" --przekaznik light.<relay> [--przekaznik …] --lampa light.<hue> […]`; re-running with an existing name updates that entry (ids, area, aliases, exposure stay). List: `ha-admin swiatla-pomieszczen`; remove: `ha-admin usun-swiatlo-pomieszczenia ENTRY_ID` (only „Światło …” / „Barwa …”). [`.ai/platform/engine/bramka/kod/ha-admin:22-26`]
4. Colour for Assist: `ha-admin barwa-pomieszczenia "Barwa <pokój>" light.swiatlo_<pokój>` (sensor in K, exposed in the room's area; GetLiveContext shows brightness only).
5. Adaptive: `ha-admin swiatlo-adaptacyjne "Światło adaptacyjne <pokój>" light.swiatlo_<pokój> scene.<group>_swiatlo_naturalne` (balkon: „Światło naturalne 2”); Hue stops the smart scene on any manual change, so the switch turns off by itself. No HACS Adaptive Lighting.
6. Exposure: only the room light (and its Barwa sensor) to Assist; hide the relays and mapped lamps ([assist-exposure](@/skills/assist-exposure/SKILL.md)). Never add `light.swiatlo_*` to the HomeKit Bridge.

## Check
- With the owner's ok: `ha-admin swiatlo wlacz light.swiatlo_<pokój> --jasnosc 40 --kelwiny 2700`, then `ha-admin stany --domena light --wzor swiatlo_<pokój>` shows on, brightness and colour; `ha-admin swiatlo wylacz …` and the relays read off.
- Update the map in `.ai/okf/smart-home-lights.md` and `.ai/modules/homeassistant/kod/README.md` in the same PR.
