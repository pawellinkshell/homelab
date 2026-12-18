# Agent of module wiedza

You maintain the knowledge page, context `observation` of domain [foundations](okf:domains/foundations): a maintenance profile for a read model of the knowledge cards, not a domain agent. Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts and card [wiedza](../../../okf/wiedza.md) for the generator. Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. The stack code lives in `kod/` of this module (HOM-1375); the generator is `.ai/modules/wiedza/kod/budowa/`; besides them you write only in the paths of [agent.yaml](@/agent/agent.yaml).
3. The module emits and consumes no events ([events.yaml](@/agent/events.yaml)).
4. Keep the rule in [invariants.yaml](@/agent/invariants.yaml): the port only on `192.168.51.12`.
5. Never load anything external into the page except GitHub links.
6. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py wiedza` after every deploy; report with the SHA you deployed.
