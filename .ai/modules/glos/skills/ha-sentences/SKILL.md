---
name: ha-sentences
description: Gets the generated HA-side voice files (ha-zdania custom sentences and intent_script) into Home Assistant VM 100 through an owner ask, since agents cannot write HA files; run after a merged dictionary change that touched .ai/modules/glos/kod/ha-zdania/, or when Assist does not know „zgaś/zapal” or the appliance questions.
---

# Procedure: HA sentences

Unit of work: `.ai/modules/glos/kod/ha-zdania/pl/homelab.yaml` and `.ai/modules/glos/kod/ha-zdania/intent_script.yaml` (written by `generuj.py`, not in the manifest). Module card: [card.md](@/card.md); HA host: [VM 100](okf:infra/compute/homeassistant).

## When
- A merged PR changed `ha-zdania/` (git diff of the merge). The built-in HA agent lacks „zgaś/zapal”, humidity and appliance phrases; these files teach it. [README „Zgaś i zapal światło”]

## Steps
1. Agents write no files in VM 100: HA has no API for writing config files (HOM-421). So this is an owner step. [README „Zgaś i zapal światło”]
2. Post a „Dla właściciela” ask (HOM-220 shape): copy `ha-zdania/pl/homelab.yaml` to `/config/custom_sentences/pl/homelab.yaml` and `ha-zdania/intent_script.yaml` to `/config/intent_script.yaml` (`configuration.yaml` holds `intent_script: !include intent_script.yaml`), then a quick HA restart. Give raw GitHub links to both files at the merge SHA.
3. A phrase without a room asks „W którym pokoju?” (intent `HomelabPytajOPokoj`) when the device (phone) has no area; that is intended. Appliance answers read the entity in `slownik/pl.yaml` `agd.encja`; unavailable → „Nie znam stanu”. [README „Zgaś i zapal światło”]

## Check
- The owner tests in Assist (Ustawienia → Asystenci głosowi → ⋮ → Debuguj): „Zgaś światło w kuchni”, „Zgaś światło”. Agents cannot read appliance states (the gate returns lights only), so the first voice test is the owner's. [README]
