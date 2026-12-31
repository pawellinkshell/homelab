# Deploy of module `metryki`

Deploy knowledge for the CT 101 metrics stack. Code lives in `kod/` of this module (`.ai/modules/metryki/kod/`, HOM-1354); this file only routes. Card: [metryki](@/card.md).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`: `docker-compose.yml` plus the three scripts, each restarting only its container). First time `ssh pve-op mkdir-app 101 metryki`; then `python3 .ai/platform/services/smoke/kod/wdroz.py metryki` (deploy, smoke, rollback on failure). [`.ai/modules/metryki/kod/manifest.json`; `.ai/modules/metryki/kod/README.md` „Wdrożenie”]
- `/opt/pub` (files modules publish, HOM-1992) must exist before a deploy, or `metryki-stan` does not start: once `ssh pve-op mkdir-app 101 pub`; each publishing module creates its own subfolder (its `deploy/DEPLOY.md`). [`.ai/modules/metryki/kod/docker-compose.yml`]
- Order on an empty CT: the platform socket stack first, it creates the two external networks of the generated override. [`.ai/domains/wiring.yaml`]
- Image updates: Renovate merges non-major updates itself (set `AUTO`) and renowacja deploys them; WUD only reports. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/modules/metryki/kod/README.md` „Kopia i aktualizacje”]
- Not in the manifest, never touched by a deploy: `wud.env` (secret), `rozmiary/`, `wud-store`. [`.ai/modules/metryki/kod/manifest.json` description]
- Backup: `wud-store` in the nightly vzdump of CT 101; `rozmiary/rozmiary.json` rebuilds after start. [`.ai/modules/metryki/kod/README.md` „Kopia i aktualizacje”]
- Check after deploy: `curl -s http://192.168.51.12:8180/zdrowie`; `python3 .ai/platform/services/smoke/kod/smoke.py metryki`. [`.ai/modules/metryki/kod/README.md` „Wdrożenie”]
