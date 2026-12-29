---
type: Deploy
description: How the Pocket ID stack in CT 109 is deployed by hand, checked and rolled back.
---
# Deploy of module `pocket-id`

Card: [pocket-id](@/card.md); long steps: `.ai/modules/pocket-id/kod/README.md`.

## Deploy

- Stack in pve-op `[apps]` with `manifest.json` (`"ct": "109"`, only `docker-compose.yml`): `ssh pve-op app-diff pocket-id` shows the drift, `ssh pve-op app-deploy pocket-id` installs. [`.ai/modules/pocket-id/kod/manifest.json`; `.ai/platform/services/pve-op/kod/policy.toml` `[apps]`]
- By hand on purpose, never by renowacja (stack in `RECZNE`): see Rollback. [`.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`; `.ai/platform/services/smoke/kod/README.md` „Faza 4”]
- Image updates: Renovate + WUD track both images; the owner merges the Renovate PR, then the agent deploys at night with `python3 .ai/platform/services/smoke/kod/wdroz.py pocket-id` (deploy, smoke, rollback on failure), outside 01:55–05:00. The drift report shows the stack until it is deployed. [`.ai/platform/services/smoke/kod/README.md` „Faza 4”; agent [agent.yaml](@/agent/agent.yaml)]
- Never touched by a deploy: `.env`, `data/`, `homelab-ca.crt` (the homelab CA that oauth2-proxy needs to call Pocket ID over HTTPS). [`.ai/modules/pocket-id/kod/manifest.json` description]
- Turning forward auth on: owner creates the OIDC client (callback `https://lab.home:4180/oauth2/callback`, PKCE, groups `admin` and `rodzina`) and writes `SSO_CLIENT_ID`/`SSO_CLIENT_SECRET` with `read -rs`; then `COMPOSE_PROFILES=sso`, `app-deploy`, check `/ping`. Caddy side: `ssh pve-op deploy lab`. [`.ai/modules/pocket-id/kod/README.md` „Włączenie”]

## Verify

- `python3 .ai/platform/services/smoke/kod/smoke.py pocket-id`.

## Rollback

- Pocket ID migrates its SQLite on start and `app-rollback` puts back only the compose files, so a rollback after an image change would start an old image on a migrated database. [`.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`]
