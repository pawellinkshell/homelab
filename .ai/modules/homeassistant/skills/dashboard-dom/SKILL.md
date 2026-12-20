---
name: dashboard-dom
description: Builds and saves the HA dashboard „Dom” (dashboard-dom) from the live registry with .ai/modules/homeassistant/kod/dom.py panel; run after area or entity changes, a new device type, or when the owner wants the layout changed.
---

# Procedure: dashboard „Dom”

Unit of work: `.ai/modules/homeassistant/kod/dom.py panel [--plik F] [--zapisz]`. Module card: [card.md](@/card.md). Runs in CT 103 (gate `ha-admin`).

## When
- Areas or entity names changed ([room-areas](@/skills/room-areas/SKILL.md), [room-light](@/skills/room-light/SKILL.md)), or a new appliance should get a tile.
- The owner asks for another layout: change the builder in `dom.py`, never the dashboard by hand.

## Steps
1. Layout (built-in cards only): view Dom = a section per room (heading with temperature badges → room subview; tiles for the room light, covers, climate), subviews Światła, Rolety i urządzenia, Gniazdka, Czujniki, and view AGD (`AGD` list: washer, dryer, dishwasher, oven entities). Relays and Hue room groups never get tiles. [`.ai/okf/smart-home-lights.md` „Stage 4”; `.ai/modules/homeassistant/kod/dom.py:50-61`]
2. Preview: `python3 .ai/modules/homeassistant/kod/dom.py panel --plik /tmp/panel.json` (stderr: views, cards, bytes); compare with the live one: `.ai/platform/engine/bramka/kod/ha-admin panel-dom`.
3. Save: `python3 .ai/modules/homeassistant/kod/dom.py panel --zapisz` creates `dashboard-dom` („Dom”, sidebar, no admin needed) if missing, then saves the config. It overwrites manual edits in HA: ask the owner before saving if they edited the dashboard. [`dom.py:320-325`]
4. A builder change in `dom.py` goes in a PR with a test in `test_dom.py`; save the dashboard after the merge, from `origin/main`.

## Check
- `python3 .ai/modules/homeassistant/kod/test_dom.py`.
- `http://192.168.51.11/dashboard-dom` loads (owner, or a read with `ha-admin panel-dom`); no Homepage tile (same address as HA).
