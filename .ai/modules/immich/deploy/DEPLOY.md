# Deploy of module `immich`

Deploy knowledge for the Immich stack. Code stays in `deploy/immich/` until T8 (HOM-867, D1); this file only routes. Card: [immich](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): only `docker-compose.yml` and `docker-compose.override.yml`. Preview `ssh pve-op app-diff immich`; install with smoke and rollback: `python3 scripts/smoke/wdroz.py immich` (deploy, smoke, `app-rollback` on failure). [`deploy/immich/manifest.json`; `deploy/pve-op/policy.toml`; `.ai/okf/updates-deploy.md`]
- Not automatic: Renovate opens image PRs, the owner merges them, renowacja never deploys immich (`RECZNE`); until someone deploys, drift lists the stack. A version change follows [version-upgrade](@/skills/version-upgrade/SKILL.md): release notes, `pg_dumpall`, then `wdroz.py immich`. [`deploy/smoke/renowacja.py` `RECZNE`; `deploy/immich/README.md`]
- `app-rollback` restores only the compose files, never the migrated database: after a failed upgrade restore the dump first, then the old image. [`docs/aktualizacje.md` „Procedura wdrożenia (agent)” step 5]
- Not in the manifest, never touched by a deploy: `.env` (root, 600), `postgres/` (database), `homelab-ca/` (CA certificate), the library on `/mnt/crucial/immich`. [`deploy/immich/manifest.json` description]
- One-time owner step before the first `app-deploy` (HOM-321): `chown 1000:1000` of `/opt/immich` and both compose files; `.env` and `postgres/` stay root. Park it as a „Dla właściciela” ask if a fresh CT needs it. [`deploy/immich/README.md` „Wdrożenie przez pve-op”]
- CA certificate for OIDC: `ssh docker 'mkdir -p /opt/immich/homelab-ca && curl -fsS http://lab.home/homelab-ca.crt > /opt/immich/homelab-ca/homelab-ca.crt'`; a missing file only logs a warning, but Pocket ID login fails. [`deploy/immich/README.md`; compose comment]
- Timing: `app-deploy` of one stack is allowed in CT 101 by day; never in the backup window 01:55–05:00. [`.ai/infra/compute/docker/card.md`; `docs/aktualizacje.md`]
- Check after deploy: `python3 scripts/smoke/smoke.py immich` (ping through the gate, known asset thumbnail and original through `:8201`); `curl -s http://192.168.51.12:2283/api/server/version`; Gatus „Immich”. [`deploy/smoke/smoke.py`; `deploy/homepage/gatus/config.yaml`]
