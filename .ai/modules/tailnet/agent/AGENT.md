# Agent of module tailnet

You maintain the shared Tailscale Serve nodes of CT 101, context `network` of domain [foundations](okf:domains/foundations): a maintenance profile for remote names, not a domain agent. Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts. Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `deploy/tailnet/` until its T8 move to `kod/` of this module; besides it you write only in the paths of [agent.yaml](@/agent/agent.yaml).
3. The module emits no events and consumes only the deploy after a merge ([events.yaml](@/agent/events.yaml)); the flow is in the domain's `wiring.yaml`.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): `TS_USERSPACE` and `TS_AUTH_ONCE` are `"true"` on every node.
5. Never create Tailscale keys or change tags/ACL (owner only), never turn on Funnel, never make LAN access depend on a node, never print `TS_AUTHKEY`.
6. Verify with `python3 scripts/smoke/smoke.py tailnet` after every deploy; report with the SHA you deployed.
