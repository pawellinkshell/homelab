---
name: homekit-bridge
description: Refreshes the HA HomeKit Bridge „HA Aqara” entity list from the Jinja template in .ai/modules/homeassistant/kod/README.md as an owner step; run after new Aqara devices, when Siri misses an Aqara device, or when the template's skipped-manufacturer line shows an Aqara variant.
---

# Procedure: HomeKit Bridge „HA Aqara”

Unit of work: the template in `.ai/modules/homeassistant/kod/README.md` „Aqara w Apple Home przez Home Assistanta” and the `homekit:` block in HA `configuration.yaml` (owner-only, not in the repo). Module card: [card.md](@/card.md); detail: [smart-home-matter](../../../../okf/smart-home-matter.md).

## When
- New Aqara devices joined HA (the list is static), or one is missing in Apple Home.
- The second line of the template output counts skipped entities of an Aqara variant (add it to `producenci_aqara`), or a settings switch slipped into the list (add a name fragment to `pomijane`).

## Steps
1. Decision: variant B (HOM-289, owner 2026-11-16): only Aqara goes through the bridge; Hue and IKEA DIRIGERA stay native in Apple Home (never add them: duplicates). Never add `light.swiatlo_*`. Never suggest HomeKit Controller for a hub already paired with Apple Home.
2. Change the template in the doc (PR) if the filter must change: domains and device classes allowlist, `producenci_aqara`, `pomijane`.
3. Owner step („Dla właściciela”): paste the template in HA → Narzędzia deweloperskie → Szablon; first output line = entity count (limit 150 per bridge); if the output is an error, paste nothing (an empty filter would expose every entity); else replace the `homekit:` block at the end of `configuration.yaml` and restart HA.
4. The bridge: name „HA Aqara”, port 21063, `advertise_ip` 192.168.51.11. Rooms do not carry over; the owner assigns them in Apple Home. The pairing code (QR in an HA notification) is never written anywhere.

## Check
- Raw mDNS from CT 103 (see [device-inventory](@/skills/device-inventory/SKILL.md)): `_hap._tcp` instance on `192.168.51.11` port 21063 with `sf=0` (paired).
- The owner sees the new accessory in Apple Home; record the entity count in `.ai/okf/smart-home-matter.md`.
