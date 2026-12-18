# Deploy of service `vzdump-check`

Deploy knowledge for the nightly backup check. Code is in `.ai/platform/services/vzdump-check/kod/`; this file only routes. Card: [vzdump-check](../card.md).

- Pipeline: host component in pve-op `[deploy]` (target `pve`): script, service, timer and the drop-in from `manifest.json`; `ssh pve-op deploy-diff vzdump-check`, then `ssh pve-op deploy vzdump-check`. [`.ai/platform/services/vzdump-check/kod/manifest.json`; `.ai/platform/services/pve-op/kod/policy.toml` `[deploy]`; `.ai/platform/services/vzdump-check/kod/README.md` „Instalacja”]
- After a merge renowacja deploys it itself (set `KOMPONENTY`); renowacja skips 01:30–05:00 and pve-op refuses during the backup window. [`.ai/platform/services/smoke/kod/renowacja.py` `KOMPONENTY`, `WINDOW`; `.ai/platform/services/smoke/kod/homelab-drift.timer` comment]
- Order: `nightly-backup` first, because the unit calls its `kopia-zdarzenie`. [card [backup](../../../../okf/backup.md)]
- No backup needed (no state, journal only); script and `pvesh` update with the `pve` host. [`.ai/platform/services/vzdump-check/kod/README.md` „Kopia i aktualizacje”]
- Check after deploy: `ssh pve-op status pve vzdump-check.service`; `ssh pve-op logs pve vzdump-check.service --since 1d`. [`.ai/platform/services/vzdump-check/kod/README.md` „Sprawdzenie”]
