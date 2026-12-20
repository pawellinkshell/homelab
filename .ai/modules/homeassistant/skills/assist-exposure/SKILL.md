---
name: assist-exposure
description: Checks and changes which HA entities Assist sees, their Polish names and aliases, with ha-admin udostepnione, udostepnij, nazwa-encji and alias commands; run when voice commands hit the wrong device, GetLiveContext grows, new devices appear, or an area needs a spoken alias.
---

# Procedure: Assist exposure, names and aliases

Unit of work: `.ai/platform/engine/bramka/kod/ha-admin udostepnione | udostepnij [--nie] | nazwa-encji | alias-encji | alias-obszaru` (CT 103). Module card: [card.md](@/card.md); rules: [smart-home-lights](../../../../okf/smart-home-lights.md) „Don't”; `.ai/modules/homeassistant/kod/README.md` „Sceny Hue i nastroje w Assist”, „Gniazdka w Assist”.

## When
- New devices joined HA (new entities are often exposed by default), Assist acts on a raw relay or a Hue scene, or the context sent to Claude got long.
- A room or device needs a Polish name or a spoken (locative) alias.

## Steps
1. Read: `ha-admin udostepnione` (exposed entities); counts to compare: 118 exposed, 37 switches after HOM-503 (2026-11-24).
2. Must stay hidden (invariant `assist-exposure-narrow`, [invariants.yaml](@/agent/invariants.yaml)): every Hue scene and the Tuya scene „włącz światło Pro”, all Aqara relays (the LED strip stays), mapped Hue/IKEA lamps and Hue room groups, the 36 Tuya socket copies `switch.aqara_wall_outlet_h2_eu_socket*`, the fridge `switch.aqara_wall_outlet_h2_eu_8`, Lenovo `switch.aqara_power_plug_h2_eu`, ASUS `switch.aqara_power_plug_h2_eu_2`. Hide with `ha-admin udostepnij <entity>… --nie`.
3. Expose a new useful entity: `ha-admin udostepnij <entity>`; give it a Polish name (`ha-admin nazwa-encji <entity> "Gniazdko …"`, `-` = back to the integration's name) and, if needed, aliases (`ha-admin alias-encji <entity> @nazwa "<alias>"`, full list each time).
4. Areas: HA matches area names literally, so rooms need locative aliases (`ha-admin alias-obszaru <area_id> salon salonie …`, full list each time; `''` clears).
5. Moods by voice go through the owner-pasted `script.nastroj`, never by re-exposing Hue scenes.

## Check
- `ha-admin udostepnione` again: none of step 2 listed; the count change matches what you did.
- Voice test only by the owner (agents have no `conversation/process` on the gate).
