---
type: Deploy
description: How the Paperless-ngx stack in CT 101 is deployed by hand, checked and rolled back.
---
# Deploy of module `paperless`

Card: [paperless](@/card.md); host: [CT 101](okf:infra/compute/docker); long steps: `.ai/modules/paperless/kod/README.md` „Wdrożenie (CT 101)”.

## Deploy

- Stack in pve-op `[apps]`; files and the container each one restarts: `kod/manifest.json`. Preview `ssh pve-op app-diff paperless`; install with `python3 .ai/platform/services/smoke/kod/wdroz.py paperless`. With a new `webserver` image it first dumps the database and `media` (HOM-1990); a bare `ssh pve-op app-deploy paperless` skips the dump.
- A `terminy/Dockerfile` change makes `app-deploy` build `terminy` (HOM-417).
- Never touched by a deploy: `.env`, `sekrety/`, `stan/`, `pdf-haslo` (the owner runs it), `data`, `media`, `pgdata`, `redisdata`, `consume`, `export`, `ts-state`.
- A changed schema script runs by hand after the deploy: `docker compose exec -T webserver python3 manage.py shell < schemat.py`; the same for `terminy-schemat.py` (before the first `terminy` pass that needs new tags) and `konto-podgladu.py` (`KONTO=<profile>`).
- Not automatic (`deploy.mode: manual`, HOM-1985): after a Renovate merge renowacja files a `czeka-na-właściciela` issue; after another merge it comments on the PR and the agent runs `wdroz.py paperless`. Majors: the owner merges first. Postgres majors only by hand (dump and restore).
- Back to `mode: auto` only with `restore_tested` from a real trial restore (HOM-1990); `accepted_risk` is not enough.
- Tailscale login: the owner writes a one-time `TS_AUTHKEY` into `/opt/paperless/.env` with `read -rs` (a „Dla właściciela” ask).

## Verify

- `python3 .ai/platform/services/smoke/kod/smoke.py paperless` (API, search, MCP, MCP without a token); Gatus „Paperless-ngx” and „Paperless dla Claude (MCP)”.
- `docker compose logs webserver | grep zmniejsz:`; `ssh docker 'cat /opt/pub/paperless/summary.json'`.
- The nightly documents step: `ssh pve-op logs pve immich-library-backup.service --since 1d`.

## Rollback

- Files: `ssh pve-op app-rollback paperless`; it builds `terminy` from the previous file.
- After a pre-deploy dump `wdroz.py` never rolls back by itself: the new version may have migrated the database.
- `paperless_probe.py` is the conversion probe behind `ct101-op sonda paperless` (HOM-2005): before rolling it back run `ssh pve-op deploy-rollback docker`.

## Traps

- Fresh CT: create the mounted folders as uid 1000, mode 755, before the first `up`: the README list, `stan/paragony` (before Firefly `dokumenty` starts, else Docker creates it as root) and `/opt/pub/paperless` (`mkdir -m 755`; without it `terminy` does not start). With umask 077 Postgres fails. Start `webserver` without the sidecar until `.env` has `TS_AUTHKEY`.
- Do not rename `/opt/paperless` or the service `webserver`: the nightly backup runs `document_exporter` through them before it copies `/mnt/crucial/dokumenty`.
- Do not move or rename files in `/opt/paperless/stan` or `consume/poczta` without changing the readers (Firefly `dokumenty`, `paragony`; `bindings` in the domain `wiring.yaml`). `terminy` creates `stan/raport`; deploy readers after that, else it is root-owned.
