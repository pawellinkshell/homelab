---
name: ha-sentences
description: Gets the generated HA-side voice files (ha-zdania custom sentences and intent_script) into Home Assistant VM 100 with `ssh pve-op ha-zdania`; run after a merged dictionary change that touched .ai/modules/glos/kod/ha-zdania/, or when Assist does not know „zgaś/zapal” or the appliance questions.
---

# Procedure: HA sentences

Unit of work: `.ai/modules/glos/kod/ha-zdania/pl/homelab.yaml` and `.ai/modules/glos/kod/ha-zdania/intent_script.yaml` (written by `generuj.py`, not in the manifest). Module card: [card.md](@/card.md); HA host: [VM 100](okf:infra/compute/homeassistant).

## When
- A merged PR changed `ha-zdania/` (git diff of the merge). The built-in HA agent lacks „zgaś/zapal”, humidity and appliance phrases; these files teach it. [README „Zgaś i zapal światło”]

## Steps
1. After the merge run `ssh pve-op ha-zdania` (HOM-617): it writes only these two files from `origin/main` to `/config/custom_sentences/pl/homelab.yaml` and `/config/intent_script.yaml` (`configuration.yaml` holds `intent_script: !include intent_script.yaml`) through the QEMU agent, checks sha256, then restarts HA. `unchanged` = nothing to do. No other file in VM 100 is writable (HA has no API for config files, HOM-421). [pve-op README „Pliki zdań HA”]
2. An error (agent down, missing file, sum mismatch) writes nothing or skips the restart: record it in the issue and ask the owner with a „Dla właściciela” ask (HOM-220 shape).
3. A phrase without a room asks „W którym pokoju?” (intent `HomelabPytajOPokoj`) when the device (phone) has no area; that is intended. Appliance answers read the entity in `slownik/pl.yaml` `agd.encja`; unavailable → „Nie znam stanu”. [README „Zgaś i zapal światło”]

## Check
- The owner tests in Assist (Ustawienia → Asystenci głosowi → ⋮ → Debuguj): „Zgaś światło w kuchni”, „Zgaś światło”. Agents cannot read appliance states (the gate returns lights only), so the first voice test is the owner's. [README]
