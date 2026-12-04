# Deploy of service `vzdump-check`

Deploy knowledge for the nightly backup check. Code stays in `deploy/vzdump-check/` until T8 (HOM-867, D1); this file only routes. Card: [vzdump-check](../card.md).

- Pipeline: host component in pve-op `[deploy]` (target `pve`): script, service, timer and the drop-in from `manifest.json`; `ssh pve-op deploy-diff vzdump-check`, then `ssh pve-op deploy vzdump-check`. [`deploy/vzdump-check/manifest.json`; `deploy/pve-op/policy.toml` `[deploy]`; `deploy/vzdump-check/README.md` „Instalacja”]
- After a merge renowacja deploys it itself (set `KOMPONENTY`); renowacja skips 01:30–05:00 and pve-op refuses during the backup window. [`deploy/smoke/renowacja.py` `KOMPONENTY`, `WINDOW`; `deploy/smoke/homelab-drift.timer` comment]
- Order: `nightly-backup` first, because the unit calls its `kopia-zdarzenie`. [card [backup](../../../../okf/backup.md)]
- No backup needed (no state, journal only); script and `pvesh` update with the `pve` host. [`deploy/vzdump-check/README.md` „Kopia i aktualizacje”]
- Check after deploy: `ssh pve-op status pve vzdump-check.service`; `ssh pve-op logs pve vzdump-check.service --since 1d`. [`deploy/vzdump-check/README.md` „Sprawdzenie”]
