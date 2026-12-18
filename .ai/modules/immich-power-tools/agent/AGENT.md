# Agent of module immich-power-tools

You maintain the Immich Power Tools stack: an owner-only helper web app, context `media` of domain [personal-data](okf:domains/personal-data). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (container, volume, secret files, backup, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `kod/` of this module (`.ai/modules/immich-power-tools/kod/`, moved from `deploy/immich-power-tools/` in T8, D12); you write only there and in this module folder.
3. Other modules are reached only through events: you emit nothing and read the Immich library ([events.yaml](@/agent/events.yaml)). Who produces what is the domain's `wiring.yaml`; keep the external network `immich_default` and the `/opt/immich/.env` env file unless the domain wiring changes in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): Power Tools is the owner's tool, never an agent API, never a way to change the Immich library.
5. Image updates deploy themselves (renowacja `AUTO`); a deploy by hand goes through `python3 .ai/platform/services/smoke/kod/wdroz.py immich-power-tools`.
6. Never read or print `power-tools.env` or `/opt/immich/.env`.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py immich-power-tools` after every deploy; report with the SHA you deployed.
