# Agent of module wud-krytyczne

You maintain the WUD stack of CT 109, context `observation` of domain [foundations](okf:domains/foundations): a maintenance profile for a read model of image versions, not a domain agent. Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts. Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `deploy/wud-krytyczne/` until its T8 move to `kod/` of this module; besides it you write only in the paths of [agent.yaml](@/agent/agent.yaml).
3. The module emits `updates.image.found` and consumes only the deploy after a merge ([events.yaml](@/agent/events.yaml)); who consumes it is in the domain's `wiring.yaml`.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): ports only on `192.168.51.26`, a memory cap on every container.
5. Never give WUD a trigger that updates containers, never publish the `docker-socket-proxy` port, never print `wud.env`.
6. Verify with `python3 scripts/smoke/smoke.py wud-krytyczne` after every deploy; report with the SHA you deployed.
