# Deploy of module `homepage`

Deploy knowledge for the start panel. Code lives in `kod/` since HOM-1411; this file only routes. Card: [homepage](@/card.md).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "109"`, 23 files: compose, both panel configs, hoststats modules, Gatus config); `ssh pve-op app-diff homepage`, then `python3 .ai/platform/services/smoke/kod/wdroz.py homepage` (deploy, smoke, browser e2e, rollback on ❌). [`.ai/modules/homepage/kod/manifest.json`; [AGENT.md](@/agent/AGENT.md) step 9]
- Image updates: Renovate merges non-major updates itself (set `AUTO`) and renowacja deploys them after a merge. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`]
- Smoke warnings about CT 101 disk or memory are ⚠️ WARN (host state) and never roll back. [`.ai/platform/services/smoke/kod/smoke.py` HOM-551]
- Not in the manifest, never touched by a deploy: `.env` (secrets, 600), `beszel.env`, `hoststats-data`, `beszel-data`, `gatus-data`. [`.ai/modules/homepage/kod/manifest.json` description]
- `beszel-agent.env` with `KEY=` must exist before the deploy, or the agent crash-loops and the deploy fails. [`.ai/modules/homepage/kod/docker-compose.yml`]
- The audit pages behind the tiles of tab „Audyt” are another component: [audit](okf:platform/services/audit). [`.ai/platform/services/audit/kod/manifest.json`]
- Backup: CT 109 is in the nightly vzdump (app data dirs included). [standard [backup](okf:platform/standards/backup)]
- Check after deploy: `python3 .ai/platform/services/smoke/kod/smoke.py homepage`; hard-refresh the panel after a layout change. [card [homepage](@/card.md) „Check”]
