---
type: Deploy
description: How a change reaches Home Assistant in VM 100, how to check it and undo it.
---
# Deploy of module `homeassistant`

There is no stack and no `manifest.json`: HA config lives in the VM and HA updates itself. Card: [homeassistant](@/card.md); host: [VM 100](okf:infra/compute/homeassistant).

## Deploy

- Live through the gate: `.ai/platform/engine/bramka/kod/ha-admin <command>` posts one allowed WebSocket command to `http://192.168.51.25:8206/ha` (CT 103 only); the change is in HA at once and in the gate log. [`.ai/platform/engine/bramka/kod/README.md` „Zmiany w Home Assistant”]
- Repo automations: edit or add `.ai/platform/engine/bramka/kod/automatyki/<nazwa>.json`; a new file also needs an entry in `.ai/platform/engine/bramka/kod/manifest.json`. Both are class C (owner merges); then `ssh pve-op deploy bramka` copies them to CT 108, and `ha-admin automatyka <nazwa>` saves the automation into HA.
- Areas and dashboard, in CT 103: `python3 .ai/modules/homeassistant/kod/dom.py plan`, then `obszary --zapisz` and `panel --zapisz`.
- Owner-only, in the VM: `configuration.yaml` blocks (HomeKit Bridge „HA Aqara”, REST sensors for `/api/terminy/ha`, the Gatus webhook), `/config/custom_sentences/pl/` except `homelab.yaml` (that one and `/config/intent_script.yaml` come from `ssh pve-op ha-zdania`, HOM-617), integrations and pairing, HACS. Park such a step as a „Dla właściciela” ask with the exact text.
- Updates: HA OS and Core through HA's own updater (manual, with a Homepage notice; HA backs itself up first); before a host change a snapshot: `ssh pve-op snapshot 100 <name>`.

## Verify

- `python3 .ai/platform/services/smoke/kod/smoke.py homeassistant`; Gatus „Home Assistant”.
- Entity exists: `ha-admin encje`. State of any entity: `GET http://192.168.51.25:8204/api/states/<entity_id>` with the agent token. `ha-admin stany` shows only lights and a few helpers; an empty list there does not mean a missing entity.

## Rollback

- An automation: restore the previous JSON and save it again.
- Areas, names, exposure: `ha-admin` with the old value; read it before the change (`obszary`, `encje`, `udostepnione`).
- Anything larger: restore the VM from vzdump.

## Traps

- An automation with the same title keeps its id; a renamed one gets a second `homelab_<nazwa>` and the old one is removed by hand.
- `panel --zapisz` overwrites manual dashboard edits.
