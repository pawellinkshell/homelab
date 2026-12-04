# Deploy of module `immich-power-tools`

Deploy knowledge for the Immich Power Tools stack. Code stays in `deploy/immich-power-tools/` until T8 (HOM-867, D1); this file only routes. Card: [immich-power-tools](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): only `docker-compose.yml`. Preview `ssh pve-op app-diff immich-power-tools`; install with smoke and rollback: `python3 scripts/smoke/wdroz.py immich-power-tools` (deploy, smoke, `app-rollback` on failure). [`deploy/immich-power-tools/manifest.json`; `deploy/pve-op/policy.toml` `[apps]`; `.ai/okf/updates-deploy.md`]
- Automatic: Renovate merges non-major image updates; renowacja deploys them (`AUTO`) and after any other merge touching the stack. Majors: the owner merges, then renowacja or `wdroz.py immich-power-tools`. [`scripts/smoke/renowacja.py` `AUTO`; `docs/aktualizacje.md`]
- Not in the manifest, never touched by a deploy: `power-tools.env` (secret, kept by hand) and `/opt/immich/.env` (the Immich stack's file); the volume `data`. [`deploy/immich-power-tools/manifest.json` description; compose]
- Needs the Immich stack first: the external network `immich_default` must exist, or `docker compose up` fails. After an Immich change that renames its compose project, check that Power Tools still joins the network. [compose `networks`; `docs/lenovo-pve.md`]
- Timing: `app-deploy` of one stack is allowed in CT 101 by day; pve-op runs nothing in the backup window 01:55–04:47. [`.ai/infra/compute/docker/card.md`; `docs/pve-op.md`]
- Check after deploy: `python3 scripts/smoke/smoke.py immich-power-tools` (containers Up, none unhealthy); `wdroz.py` also runs the browser e2e on the gate start page `192.168.51.25:8217`; Gatus „Immich Power Tools”. [`scripts/smoke/smoke.py`; `scripts/smoke/e2e.py` `STRONY`, `STOSY`; `deploy/homepage/gatus/config.yaml`]
