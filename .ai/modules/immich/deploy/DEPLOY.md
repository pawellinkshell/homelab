---
type: Deploy
description: How the immich stack in CT 101 is deployed, checked and rolled back.
---
# Deploy of module `immich`

Card: [immich](@/card.md); host: [CT 101](okf:infra/compute/docker).

## Deploy

- Stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): only `docker-compose.yml`. Preview `ssh pve-op app-diff immich`, then `python3 .ai/platform/services/smoke/kod/wdroz.py immich` (deploy, smoke, `app-rollback` on failure). [`.ai/modules/immich/kod/manifest.json`; `.ai/platform/services/pve-op/kod/policy.toml`]
- Not automatic, Power Tools included: Renovate opens image PRs, renowacja never deploys immich (`RECZNE`); until someone deploys, drift lists the stack. An Immich version change follows [version-upgrade](@/skills/version-upgrade/SKILL.md): release notes, `pg_dumpall`, then `wdroz.py immich`. [`.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`; `.ai/modules/immich/kod/README.md`]
- Never touched by a deploy: `.env` (root, 600), `power-tools.env` (600), `postgres/` (database), `homelab-ca/` (CA certificate), the library on `/mnt/crucial/immich`, the named volumes. [`.ai/modules/immich/kod/manifest.json` description]
- One-time owner step before the first `app-deploy` (HOM-321): `chown 1000:1000` of `/opt/immich` and the compose file; `.env` and `postgres/` stay root. [`.ai/modules/immich/kod/README.md` „Wdrożenie przez pve-op”]
- CA certificate for OIDC: `ssh docker 'mkdir -p /opt/immich/homelab-ca && curl -fsS http://lab.home/homelab-ca.crt > /opt/immich/homelab-ca/homelab-ca.crt'`; a missing file only logs a warning, but Pocket ID login fails. [`.ai/modules/immich/kod/README.md`; compose comment]
- Timing: `app-deploy` of one stack is allowed in CT 101 by day; never in the backup window 01:55–05:00. [`.ai/infra/compute/docker/card.md`; `.ai/platform/standards/updates/kod/README.md`]

## Verify

- `python3 .ai/platform/services/smoke/kod/smoke.py immich` (ping through the gate, known asset thumbnail and original through `:8201`, all containers up); `curl -s http://192.168.51.12:2283/api/server/version`; Gatus „Immich”. [`.ai/modules/immich/module.yaml`]
- Power Tools: Gatus „Immich Power Tools” or its start page through the gate `192.168.51.25:8217`; the browser e2e opens only the Immich page. [`.ai/platform/engine/bramka/kod/strony.caddy` `:8217`]

## Rollback

- `app-rollback` restores only the compose file, never the migrated database: after a failed upgrade restore the dump first, then the old image. [`.ai/platform/services/smoke/kod/README.md` „Procedura wdrożenia (agent)” step 5]

## Traps

- `power-tools.env` must exist in `/opt/immich` before the deploy: without it `docker compose` refuses the whole stack, Immich included. On a fresh host create it from `power-tools.env.example` (600) and keep `IMMICH_API_KEY` unset; do not restore an old key (HOM-2040). [compose `power-tools`; `.ai/platform/services/vaultwarden/kod/README.md`]
