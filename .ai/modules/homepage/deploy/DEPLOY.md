---
type: Deploy
description: How the homepage stack in CT 109 is deployed, checked and rolled back.
---
# Deploy of module `homepage`

Card: [homepage](@/card.md); host: [CT 109](okf:infra/compute/krytyczne).

## Deploy

- Stack in pve-op `[apps]` with `manifest.json` (`"ct": "109"`, 23 files: compose, both panel configs, hoststats modules, Gatus config): `ssh pve-op app-diff homepage`, then `python3 .ai/platform/services/smoke/kod/wdroz.py homepage` (deploy, smoke, browser e2e, rollback on ❌). [`.ai/modules/homepage/kod/manifest.json`]
- Image updates: Renovate merges non-major updates itself (set `AUTO`) and renowacja deploys them after a merge. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`]
- Never touched by a deploy: `.env` (secrets, 600), `beszel.env`, `hoststats-data`, `beszel-data`, `gatus-data`. [`.ai/modules/homepage/kod/manifest.json` description]
- The audit pages behind the tiles of tab „Audyt” are another component: [audit](okf:platform/services/audit). [`.ai/platform/services/audit/kod/manifest.json`]

## Verify

- `python3 .ai/platform/services/smoke/kod/smoke.py homepage`; hard-refresh the panel after a layout change. [card [homepage](@/card.md) „Check”]
- Smoke warnings about CT 101 disk or memory are ⚠️ WARN (host state) and never roll back. [`.ai/platform/services/smoke/kod/smoke.py` HOM-551]

## Rollback

- Files: `wdroz.py` does it on ❌, by hand `ssh pve-op app-rollback homepage`. The SQLite data of hoststats, Beszel and Gatus is not rolled back.
- Data: CT 109 is in the nightly vzdump (app data dirs included); a restore is an owner step. [standard [backup](okf:platform/standards/backup)]

## Traps

- The external Docker network of the need `agent-beszela` must exist in CT 109 before the deploy, or compose fails: the stack that offers it is deployed first. [`.ai/domains/wiring.yaml`; `.ai/domains/_spiecie/homepage/docker-compose.override.yml`]
