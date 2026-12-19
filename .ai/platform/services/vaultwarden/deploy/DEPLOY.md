# Deploy of service `vaultwarden` (manual)

Deploy knowledge for the password vault. Code lives in `.ai/platform/services/vaultwarden/kod/` (HOM-1715); this file only routes. Card: [vaultwarden](../card.md).

- No pipeline for the stack: it is not in pve-op `[apps]` and renowacja never deploys it (`manifest.json` covers only the copy script below); the owner deploys it by hand (owner decision kept in HOM-417). [`.ai/platform/services/pve-op/kod/policy.toml` comment above `stacks`; `.ai/platform/standards/updates/kod/README.md` „Faza 4”]
- Files in `/opt/vaultwarden` are root-owned, so a compose change is a root step on `pve` (`pct push` / `pct exec 109`): the owner runs it, or approves it in lane 3 (`ssh pve-ask`), with a backup copy `docker-compose.yml.bak-pr<n>` first and checks before and after in the same call. [`.ai/platform/standards/updates/kod/README.md` „Faza 4”; standard [host-access](../../../standards/host-access/card.md)]
- Rollback: put back `.bak-pr<n>` and `docker compose up -d`. [`.ai/platform/standards/updates/kod/README.md` „Wycofanie po nieudanym smoke”]
- Image updates (`vaultwarden/server` and `tailscale/tailscale`, one Renovate group): the owner merges the Renovate PR; no automatic merge or deploy. [`.ai/platform/standards/updates/kod/README.md` „Faza 4”]
- Order: stack `homepage` first (it creates the network `sejf-zdrowie`), never in 01:55–05:00. [`.ai/platform/services/vaultwarden/kod/docker-compose.yml`; agent folder [vaultwarden](../agent/card.md)]
- Nightly DB copy script: edit `.ai/platform/services/vaultwarden/kod/vaultwarden-db-backup`, run `python3 .ai/platform/services/vaultwarden/kod/test_vaultwarden_db_backup.py`, deploy with component `vaultwarden` (`ssh pve-op deploy vaultwarden`) outside 01:00–05:00. [agent folder vaultwarden; card [backup](../../../../okf/backup.md)]
- Agent tunnel from CT 104: `.ai/platform/services/vaultwarden/kod/tunel-ct104`, run on `pve` as root (owner), idempotent. [`.ai/platform/services/vaultwarden/kod/tunel-ct104` header]
- Check: `docker compose ps` healthy and `GET /alive` 200 (tile, Gatus). [`.ai/platform/standards/updates/kod/README.md` „Procedura wdrożenia (agent)” step 4]
