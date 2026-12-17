# Deploy of module `spliit`

Deploy knowledge for the Spliit stack. Code lives in `.ai/modules/spliit/kod/` (moved from `deploy/spliit/` in T8, D12); this file only routes. Card: [spliit](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): `docker-compose.yml`, `nakladka/nginx.conf` and `nakladka/proxy.inc` (restart `nakladka`), `ts-config/serve.json` (restart `tailscale`). Preview `ssh pve-op app-diff spliit`; install with smoke and rollback: `python3 scripts/smoke/wdroz.py spliit` (deploy, smoke, `app-rollback` on failure). [`.ai/modules/spliit/kod/manifest.json`; `.ai/okf/updates-deploy.md`]
- Automatic: Renovate merges minor and patch image updates; renowacja deploys them (`AUTO`) and after other merges. Majors: the owner merges, then `wdroz.py spliit`. Spliit migrates its database on start (`prisma migrate deploy`) and `app-rollback` restores only files, which the owner accepted for minor/patch. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/okf/updates-deploy.md`; `.ai/modules/spliit/kod/README.md` „Aktualizacje”]
- Not in the manifest, never touched by a deploy: `.env`, `pgdata/`, `paragony/`, `ts-state/`. [`.ai/modules/spliit/kod/manifest.json` description]
- From scratch: `ssh pve-op mkdir-app 101 spliit`; `pgdata`, `ts-state`, `paragony` (755); `.env` (600) per `.env.example` with `SPLIIT_DBPASS` from `openssl rand -hex 24`; start `db app nakladka` first, the sidecar after its login. [README „Wdrożenie od zera”]
- Tailscale login: the owner creates a one-time auth key and writes `TS_AUTHKEY` into `/opt/spliit/.env` with `read -rs`, then disables key expiry and shares node `rozliczenia` with the partner. Park this as a „Dla właściciela” ask; never ask for the key in chat. [README „Tailscale (Ty)”; stack `tailnet`]
- Do not rename the database user or name or the compose path: the nightly `pg_dump` (`zrzuty-baz`) depends on them. [`.ai/okf/finance.md` Facts]
- Check after deploy: `python3 scripts/smoke/smoke.py spliit` (health through the agent gate); Gatus „Rozliczenia (Spliit)”. [`.ai/platform/services/smoke/kod/smoke.py`; Gatus config of the start panel]
