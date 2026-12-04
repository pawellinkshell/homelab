# Deploy of service `updates`

Deploy knowledge for the three update parts. Code stays in `deploy/unattended-upgrades/`, `deploy/update-report/` and `deploy/wud-krytyczne/` until T8 (HOM-867, D1); this file only routes. Card: [updates](../card.md).

- unattended-upgrades: host component in pve-op `[deploy]` with nine CT targets; `ssh pve-op deploy-diff unattended-upgrades`, then `ssh pve-op deploy unattended-upgrades`. The targets include CT 101, 102 and 109, which makes it a night-only deploy. A new CT gets the package from `install.sh` (run on `pve`) in its own setup script. [`deploy/unattended-upgrades/manifest.json`; `deploy/pve-op/policy.toml` `[deploy]`]
- update-report: host component in pve-op `[deploy]` (target `pve`): script, service, timer; `ssh pve-op deploy update-report`. The ASUS copy is installed by the owner while ASUS is awake. [`deploy/update-report/manifest.json`; agent folder [update-report](../../../../cezar/services/update-report/card.md)]
- Both components are in renowacja set `KOMPONENTY` (host components it deploys after a merge). [`deploy/smoke/renowacja.py` `KOMPONENTY`]
- wud-krytyczne: stack in pve-op `[apps]` (`"ct": "109"`, only `docker-compose.yml`); first time `ssh pve-op mkdir-app 109 wud-krytyczne` and `wud.env` on the host; then `python3 scripts/smoke/wdroz.py wud-krytyczne`. Renowacja deploys it after any merge (set `SCALENIA`); the owner merges its Renovate PRs. [`deploy/wud-krytyczne/manifest.json`; `deploy/wud-krytyczne/README.md` „Pierwsze wdrożenie”; `deploy/smoke/renowacja.py` `SCALENIA`]
- The WUD read token for hoststats is created through the WUD API (`POST /api/profile/tokens`, scope `read`) and kept in `/opt/homepage/.env` as `HOSTSTATS_WUD_KRYTYCZNE_TOKEN`, then `app-deploy homepage` restarts hoststats. [`deploy/wud-krytyczne/README.md` „Pierwsze wdrożenie”]
- Backup: no state of their own beyond `wud-store` (rebuilds itself); CT 109 is in the nightly vzdump. [`deploy/wud-krytyczne/README.md` table]
- Check after deploy: `python3 scripts/smoke/smoke.py <part>` (unit checks for the two components, container check for the stack). [`scripts/smoke/smoke.py` `STACKS`]
