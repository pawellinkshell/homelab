# Deploy of module `metryki`

Deploy knowledge for the CT 101 metrics stack. Code stays in `deploy/metryki/` until its T8 move (HOM-1116); this file only routes. Card: [metryki](@/card.md).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`: `docker-compose.yml` plus the three scripts, each restarting only its container). First time `ssh pve-op mkdir-app 101 metryki`; then `python3 scripts/smoke/wdroz.py metryki` (deploy, smoke, rollback on failure). [`deploy/metryki/manifest.json`; `deploy/metryki/README.md` „Wdrożenie”]
- Image updates: Renovate merges non-major updates itself (set `AUTO`) and renowacja deploys them; WUD only reports. [`deploy/smoke/renowacja.py` `AUTO`; `deploy/metryki/README.md` „Kopia i aktualizacje”]
- Not in the manifest, never touched by a deploy: `wud.env` and `beszel-agent.env` (secrets), `rozmiary/`, `wud-store`, `beszel-agent-data`. [`deploy/metryki/manifest.json` description]
- Backup: `wud-store` and `beszel-agent-data` in the nightly vzdump of CT 101; `rozmiary/rozmiary.json` rebuilds after start. [`deploy/metryki/README.md` „Kopia i aktualizacje”]
- Check after deploy: `curl -s http://192.168.51.12:8180/zdrowie`; `python3 scripts/smoke/smoke.py metryki`. [`deploy/metryki/README.md` „Wdrożenie”]
