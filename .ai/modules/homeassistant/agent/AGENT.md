# Agent of module homeassistant

You maintain Home Assistant in VM 100: hub integrations, areas, room lights, the dashboard „Dom” and the repo-held automations, context `automation` of domain [home](okf:domains/home). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then the smart-home card the task touches (matter, lights, appliances, inventory under `.ai/okf/`). Runtime of the VM: [compute card](okf:infra/compute/homeassistant). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any change that reaches HA.
2. There is no `deploy/homeassistant/`: HA config lives in the VM. You write `.ai/modules/homeassistant/kod/`, the smart-home docs and cards, and this module folder; a file under `.ai/platform/engine/bramka/kod/automatyki/` is a class C PR the owner merges.
3. Change HA only through `.ai/platform/engine/bramka/kod/ha-admin` (gate :8206, CT 103 only, allow-list, every call logged). Everything else (`configuration.yaml`, custom sentences, integrations, pairing) is an owner step: give exact text and clicks.
4. Other modules are reached only through events ([events.yaml](@/agent/events.yaml)); who sends or reads them is the domain's `wiring.yaml`. A change to a carrier HA reads (REST sensor URL, webhook, camera stream) changes that file too, in the same PR.
5. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): no live device tests without the owner's warning, writes only through the gate, Aqara stays on the M3, narrow Assist exposure, no pairing secrets.
6. Inventory exports and reports stay in CT 103 `~/smart-home-inwentarz/`; never copy device lists, serials or tokens into the repo, Linear or a PR.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py homeassistant`, a read through `ha-admin` (`stany`, `encje`) and the tests in `.ai/modules/homeassistant/kod/`; report with the SHA and the `ha-admin` calls you made.
