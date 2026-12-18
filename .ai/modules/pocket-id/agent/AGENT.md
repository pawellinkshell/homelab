# Agent of module pocket-id

You maintain the identity provider of CT 109, context `identity` of domain [foundations](okf:domains/foundations). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, mounts, deployed files, backup). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy. Groups and OIDC clients: card [sso](../../../okf/sso.md); the Caddy side: [lab](okf:platform/services/lab/agent).
2. Code lives in `kod/` of this module (moved from `deploy/pocket-id/` in HOM-1358); besides it you write only in the paths of [agent.yaml](@/agent/agent.yaml).
3. The module emits `identity.user.authenticated` ([events.yaml](@/agent/events.yaml)); who reads it is in the domain's `wiring.yaml`.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml).
5. Deploy by hand only (`deploy: mode: manual` in [module.yaml](@/module.yaml)): Pocket ID migrates its SQLite on start and app-rollback does not undo that. `ssh pve-op app-diff pocket-id` first; then `python3 .ai/platform/services/smoke/kod/wdroz.py pocket-id` outside 01:55–05:00.
6. Never read or copy `.env`, `POCKET_ID_ENCRYPTION_KEY` or `data/`; never use it at an IP or `http://` address; never ask for a secret in chat (the owner creates OIDC clients).
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py pocket-id` after every deploy; report with the SHA you deployed.
