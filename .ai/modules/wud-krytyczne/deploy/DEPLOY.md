# Deploy of module `wud-krytyczne`

Deploy knowledge for the CT 109 WUD stack. Code stays in `deploy/wud-krytyczne/` until its T8 move (HOM-1116); this file only routes. Card: [wud-krytyczne](@/card.md).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "109"`). Order: `ssh pve-op app-diff wud-krytyczne`, then `python3 scripts/smoke/wdroz.py wud-krytyczne` (deploy, smoke, rollback on ❌); renowacja does the same after every merge (mode `after-owner-merge`). [`deploy/wud-krytyczne/manifest.json`; `module.yaml`]
- Check: `python3 scripts/smoke/smoke.py wud-krytyczne` (both containers Up, none unhealthy) and the „Aplikacje” tile lists the CT 109 stacks. Rollback: `ssh pve-op app-rollback wud-krytyczne`.
- `wud.env` must exist in `/opt/wud-krytyczne` before the first deploy (`wud.env.example`). Image updates: Renovate (see the card); OS: unattended-upgrades. Backup: CT 109 disk in nightly vzdump.
