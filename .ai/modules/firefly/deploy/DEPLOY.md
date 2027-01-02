---
type: Deploy
description: How the Firefly III stack in CT 101 is deployed by hand, checked and rolled back.
---
# Deploy of module `firefly`

Card: [firefly](@/card.md); host: [CT 101](okf:infra/compute/docker); long steps: `.ai/modules/firefly/kod/README.md` „Wdrożenie od zera”, „Aktualizacje”.

## Deploy

- Stack in pve-op `[apps]`; files and the container each one restarts: `kod/manifest.json`. Preview `ssh pve-op app-diff firefly`; install with `python3 .ai/platform/services/smoke/kod/wdroz.py firefly`. With a new `app` image it dumps the database and attachments first (HOM-1990); a bare `ssh pve-op app-deploy firefly` skips the dump.
- Never touched by a deploy: `.env`, `eb-private.pem`, `sekrety/`, `importer/`, `stan/`, `pgdata/`, `ts-state/`.
- `kod/finanse/` is not deployed: its scripts run by hand; after a change run `.ai/modules/firefly/kod/finanse/test_*.py`.
- Not automatic (`deploy.mode: manual`, HOM-1985): after a Renovate merge renowacja files a `czeka-na-właściciela` issue; after another merge it comments on the PR and the agent runs `wdroz.py firefly`. Majors: the owner merges first.
- Back to `mode: auto` (HOM-1991) only when `restore_tested` in `module.yaml` holds a trial restore that really ran (HOM-1990, the owner's consent each time); `accepted_risk` is not enough here. `module_contracts.py` rejects anything else.
- Loans page (HOM-1993): `/homelab/loans/` opens only for the login in `FIREFLY_OWNER_EMAIL` of `/opt/firefly/.env`; empty or missing = closed to everyone. Set it before the deploy; after a change run `docker compose up -d paragony`.
- Tailscale login: the owner writes a one-time `TS_AUTHKEY` into `/opt/firefly/.env` with `read -rs`; park it as a „Dla właściciela” ask, never ask for the key in chat. The owner also connects banks and consents in the importer.

## Verify

- `python3 .ai/platform/services/smoke/kod/smoke.py firefly` (login, API); Gatus „Firefly III” and „Paragony → Spliit”.
- `/homelab/loans/` and `/homelab/loans/page/data.json`: anonymous -> 302 to `/login`, `agent-e2e` -> 403, the owner -> 200 (owner checks).

## Rollback

- Files, only when no new `app` image started: `ssh pve-op app-rollback firefly`. Firefly III migrates its database on start and the rollback does not undo that.
- After a pre-deploy dump `wdroz.py` never rolls back by itself; going back means the owner's comment „odtwórz” in the issue it filed, then the dump, and only then the old files.

## Traps

- Fresh CT, as user 1000 before the first `up`, else Docker creates them as root and `bank-sync` fails: `pgdata importer/eb/run ts-state stan/nakladka stan/paragony stan/loans/page` and `/opt/pub/firefly` (755), `importer/eb/base` (700); then `chmod 700 stan/loans` (it holds `terms.json`; `nakladka` mounts only `stan/loans/page`, `notes.txt` 644).
- `eb-private.pem`: owner 33 (www-data), mode 440, so `bank-sync` (group 33) reads it; never in the repo.
- Do not rename the database user or name (`firefly`), `/opt/firefly` or the `upload` volume path: the nightly `pg_dump` and tar depend on them.
- Do not move or rename files under `stan/` without changing the readers (Paperless `terminy`; for the `raport/` folders the readers bound in the domain `wiring.yaml`): these mounts carry the module's events. The containers create `stan/raport` and `stan/paragony/raport`; deploy a reader only after both exist, else Docker makes them root-owned.
