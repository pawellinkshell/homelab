# Deploy of module `pocket-id`

Deploy knowledge for the identity provider. Code lives in `kod/` of this module (`.ai/modules/pocket-id/kod/`, HOM-1358); this file only routes. Card: [pocket-id](@/card.md).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "109"`, only `docker-compose.yml`); `ssh pve-op app-diff pocket-id` shows the drift, `ssh pve-op app-deploy pocket-id` installs. [`.ai/modules/pocket-id/kod/manifest.json`; `.ai/platform/services/pve-op/kod/policy.toml` `[apps]`]
- Deployed by hand on purpose, never by renowacja: Pocket ID migrates its SQLite on start and `app-rollback` puts back only the compose files, so an automatic rollback would start an old image on a migrated database (stack in `RECZNE`). [`.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`; `docs/aktualizacje.md` „Faza 4”]
- Image updates: Renovate + WUD track both images; the owner merges the Renovate PR, then the agent deploys at night with `python3 .ai/platform/services/smoke/kod/wdroz.py pocket-id` (deploy, smoke, rollback on failure), outside 01:55–05:00. The drift report shows the stack until it is deployed. [`docs/aktualizacje.md` „Faza 4”; agent [AGENT.md](@/agent/AGENT.md)]
- Not in the manifest, so never touched by a deploy: `.env`, `data/`, `homelab-ca.crt` (the homelab CA that oauth2-proxy needs to call Pocket ID over HTTPS). [`.ai/modules/pocket-id/kod/manifest.json` description]
- Turning forward auth on: owner creates the OIDC client (callback `https://lab.home:4180/oauth2/callback`, PKCE, groups `admin` and `rodzina`) and writes `SSO_CLIENT_ID`/`SSO_CLIENT_SECRET` with `read -rs`; then `COMPOSE_PROFILES=sso`, `app-deploy`, check `/ping`. Caddy side: `ssh pve-op deploy lab`. [`.ai/modules/pocket-id/kod/README.md` „Włączenie”]
