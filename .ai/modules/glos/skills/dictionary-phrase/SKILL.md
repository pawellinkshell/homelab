---
name: dictionary-phrase
description: Adds or changes a Polish voice phrase - edits the single-source dictionary slownik/pl.yaml, regenerates the sentence files with generuj.py, proves every example with test_slownik.py, then PR and deploy; run when a voice command is not understood, a room or device name changes in HA, or the owner asks for a new command.
---

# Procedure: dictionary phrase

Unit of work: `.ai/modules/glos/kod/slownik/pl.yaml` and the files `.ai/modules/glos/kod/generuj.py` writes from it. Module card: [card.md](@/card.md); deploy: [DEPLOY.md](@/deploy/DEPLOY.md).

## When
- A command should work by voice and does not, or HA renamed an area or a device the dictionary lists (`pokoje`, `urzadzenia`, `agd`). [`.ai/modules/glos/kod/slownik/pl.yaml:16-40`]
- Repeated takeovers that `przejecia.py` could not add itself (listed in the weekly comment), see [weekly-takeovers](@/skills/weekly-takeovers/SKILL.md).

## Steps
1. Edit only `slownik/pl.yaml`: add a template and an example in the right category (hassil syntax: `(a|b)` choice, `[x]` optional, `{area}` list, `<wlacz>` verb synonyms). A custom HA intent goes under `ha:` only when no built-in intent exists. [README „Słownik: jedno źródło”]
2. A room needs its locative as an HA area alias, a device its exact HA name or alias; the alias itself is set in HA (owner or `ha-admin` alias operation). [`slownik/pl.yaml:16-29`]
3. `python3 .ai/modules/glos/kod/generuj.py` (writes `zdania/pl/homelab.yaml`, `ha-zdania/pl/homelab.yaml`, `ha-zdania/intent_script.yaml`); never edit those by hand (`generuj.py --check` fails). [`.ai/modules/glos/kod/generuj.py:1-12`]
4. `python3 .ai/modules/glos/kod/test_slownik.py`: every example must hit its intent in HA (built-in + `ha-zdania`) and in the s2p templates. In CT 104 the venv may be missing (`python3-venv`): a `SKIP` is accepted only when `.ai/modules/glos/kod/` is unchanged, so with a dictionary change run it where the venv builds (CI). [`.ai/modules/glos/kod/test_slownik.py:1-28`]
5. PR `Closes HOM-n` (class B), merge, deploy per [DEPLOY.md](@/deploy/DEPLOY.md); s2p retrains on restart.
6. If `ha-zdania/` changed, follow [ha-sentences](@/skills/ha-sentences/SKILL.md).

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py glos` after the deploy; the owner speaks or types the example in Assist (Ustawienia → Asystenci głosowi → Debuguj).
