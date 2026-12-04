# Deploy of service `vaultwarden` (manual)

Deploy knowledge for the password vault. Code stays in `deploy/vaultwarden/` until T8 (HOM-867, D1); this file only routes. Card: [vaultwarden](../card.md).

- No pipeline: `deploy/vaultwarden` has no `manifest.json`, is not in pve-op `[apps]` and renowacja never deploys it; the owner deploys it by hand (owner decision kept in HOM-417). [`deploy/pve-op/policy.toml` comment above `stacks`; `docs/aktualizacje.md` „Faza 4”]
- Files in `/opt/vaultwarden` are root-owned, so a compose change is a root step on `pve` (`pct push` / `pct exec 109`): the owner runs it, or approves it in lane 3 (`ssh pve-ask`), with a backup copy `docker-compose.yml.bak-pr<n>` first and checks before and after in the same call. [`docs/aktualizacje.md` „Faza 4”; standard [host-access](../../../standards/host-access/card.md)]
- Rollback: put back `.bak-pr<n>` and `docker compose up -d`. [`docs/aktualizacje.md` „Wycofanie po nieudanym smoke”]
- Image updates (`vaultwarden/server` and `tailscale/tailscale`, one Renovate group): the owner merges the Renovate PR; no automatic merge or deploy. [`docs/aktualizacje.md` „Faza 4”]
- Order: stack `homepage` first (it creates the network `sejf-zdrowie`), never in 01:55–05:00. [`deploy/vaultwarden/docker-compose.yml`; agent folder [vaultwarden](../../../../cezar/services/vaultwarden/card.md)]
- Nightly DB copy script: edit `deploy/nightly-backup/vaultwarden-db-backup`, run `python3 deploy/nightly-backup/test_nightly_backup.py`, deploy with component `nightly-backup` (`ssh pve-op deploy nightly-backup`). [agent folder vaultwarden; card [backup](../../../../okf/backup.md)]
- Agent tunnel from CT 104: `deploy/vaultwarden/tunel-ct104`, run on `pve` as root (owner), idempotent. [`deploy/vaultwarden/tunel-ct104` header]
- Check: `docker compose ps` healthy and `GET /alive` 200 (tile, Gatus). [`docs/aktualizacje.md` „Procedura wdrożenia (agent)” step 4]
