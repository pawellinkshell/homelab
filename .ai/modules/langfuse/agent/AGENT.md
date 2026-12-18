# Agent of module langfuse

You maintain the Langfuse stack of CT 110, context `observation` of domain [foundations](okf:domains/foundations): a maintenance profile for a read model of agent traces, not a domain agent. Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts and card [langfuse](../../../okf/langfuse.md) for the stack, importers, disk and keys. Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. The stack code lives in `kod/` of this module (HOM-1382); the CT creation script lives with the compute card in `.ai/infra/compute/langfuse/kod/utworz-ct.sh`. Besides them you write only in the paths of [agent.yaml](@/agent/agent.yaml).
3. The module emits no events and consumes only the deploy after a merge ([events.yaml](@/agent/events.yaml)); who produces it is in the domain's `wiring.yaml`.
4. Keep the rule in [invariants.yaml](@/agent/invariants.yaml): ports only on `192.168.51.27`.
5. Never print `langfuse.env` or a `langfuse-*` key file; never delete traces or Docker volumes without an owner decision.
6. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py langfuse` after every deploy; report with the SHA you deployed.
