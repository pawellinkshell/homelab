# Agent of module wymiana

You maintain the file exchange stack: the one FileBrowser reachable from the internet, context `media` of domain [personal-data](okf:domains/personal-data). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, mounts, deployed files, backup, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `kod/` of this module (`.ai/modules/wymiana/kod/`, moved from `deploy/wymiana/` in T8, D12); besides it you write only in the paths of [agent.yaml](@/agent/agent.yaml).
3. The module emits and consumes no events ([events.yaml](@/agent/events.yaml)): shares and uploads stay inside the app. A new carrier that another module would read changes the domain's `wiring.yaml` in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): no LAN port, only the exchange folder shared, no sign-up, Funnel only as `ts-config/serve.json` says.
5. A change of `data/config.yaml`: [exchange-apply-config](@/skills/exchange-apply-config/SKILL.md); the public address is down because the node is logged out: [exchange-node-login](@/skills/exchange-node-login/SKILL.md) (owner steps).
6. Never read or print `/opt/wymiana/.env` or `/opt/wymiana/admin-password`; never ask for a secret or a password in chat. Do not open, move or delete the exchanged files, and do not create shares.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py wymiana` after every deploy; report with the SHA you deployed.
