# Agent of module ha-asus-ladowanie

You keep the archived proposal of the ASUS charging automation: one Home Assistant package, context `automation` of domain [home](okf:domains/home). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts and [DEPLOY.md](@/deploy/DEPLOY.md) before anything that sounds like an install.
2. Code and its README live in `.ai/modules/ha-asus-ladowanie/kod/` (moved from `deploy/ha-asus-ladowanie/` and `docs/` in HOM-1703); you write only there and in this module folder. A change under `.ai/modules/ha-asus-ladowanie/kod/` goes to the owner for merge; module cards are class A.
3. The package is not to be deployed. A request to install or revive it is an owner decision: park it as a „Dla właściciela” ask.
4. The ASUS and its power strip are reached through the [ASUS node](okf:infra/nodes/asus) card; what switches the strip today is in card [backup](../../../okf/backup.md). Do not operate the plug from this module.
5. Other modules are reached only through events: you would emit `automation.charger.switched` ([events.yaml](@/agent/events.yaml)). Who reads it is the domain's `wiring.yaml`; a carrier change updates that file in the same PR.
6. Keep the rules in [invariants.yaml](@/agent/invariants.yaml).
7. Verify a change with `python3 .ai/platform/engine/checks/kod/check_syntax.py --all`; report with the SHA.
