# Deploy of module `wud-krytyczne`

Deploy knowledge for the CT 109 WUD stack. Code lives in `kod/` of this module (`.ai/modules/wud-krytyczne/kod/`, HOM-1116); this file only routes. Card: [wud-krytyczne](@/card.md).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "109"`). Order: `ssh pve-op app-diff wud-krytyczne`, then `python3 .ai/platform/services/smoke/kod/wdroz.py wud-krytyczne` (deploy, smoke, rollback on ❌); renowacja does the same after every merge, Renovate's compose updates included (mode `auto`, HOM-1217). [`.ai/modules/wud-krytyczne/kod/manifest.json`; `module.yaml`]
- Check: `python3 .ai/platform/services/smoke/kod/smoke.py wud-krytyczne` (the one container `wud-krytyczne` Up, not unhealthy) and the „Aplikacje” tile lists the CT 109 stacks. Rollback: `ssh pve-op app-rollback wud-krytyczne`.
- `wud.env` must exist in `/opt/wud-krytyczne` before the first deploy (`wud.env.example`). Image updates: Renovate (see the card); OS: unattended-upgrades. Backup: CT 109 disk in nightly vzdump.
