---
type: Module
description: Module immich - the photo and video library (Immich server, machine learning, Valkey, Postgres) in CT 101, context media of personal-data; storage, access, OIDC, duplicates.
code_refs: [.ai/modules/immich/kod/**]
docs: [.ai/modules/immich/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T01:30:43Z}
stale_after: "2027-03-04"
---
# Module: immich

Tier 2 module of domain [personal-data](okf:domains/personal-data) (context `media`, aggregate Zdjęcie): the owner's photo and video library; agents only read and measure. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); procedures: [duplicates-report](@/skills/duplicates-report/SKILL.md), [version-upgrade](@/skills/version-upgrade/SKILL.md), [oidc-login](@/skills/oidc-login/SKILL.md). Sources in brackets.

## Facts
- Stack `immich` in `/opt/immich`: `immich-server` (`immich_server`), `immich-machine-learning` (model cache in volume `model-cache`), `redis` (Valkey 9), `database` (`immich_postgres`, Postgres 14 with vectorchord). Server and ML images are pinned to the same tag (see `image:` in the compose file); `IMMICH_VERSION` in `.env` is no longer used. [`.ai/modules/immich/kod/docker-compose.yml`]
- Memory limits: server 2g (peak 1.26 GB, HOM-358), ML 1280m (models ~1 GB loaded), Valkey 256m, Postgres 2g (HOM-542). [compose `mem_limit` comments]
- Storage: `UPLOAD_LOCATION` in `.env` → container `/data` (the library on `/mnt/crucial/immich`, originals in `library/admin/<year>/<MM>/<DD>/`); database in `DB_DATA_LOCATION` (`postgres/`); the override mounts all of `/mnt/crucial` read-only as `/external`. `generated.md` cannot see these paths (they come from `.env`). `ssh docker` can read the library (du/find only). [compose `volumes`; `.ai/modules/immich/kod/docker-compose.override.yml`; `.ai/modules/immich/kod/README.md` „Poza repo”; `.ai/infra/nodes/network/kod/README.md`]
- Access: `http://192.168.51.12:2283` (published on all addresses of CT 101, `0.0.0.0:2283`; alias `immich.home` from the router reservation, used by the iPhone app); `https://lab.home:2283` through Caddy in CT 107; tailnet `https://immich.tail5ef6d5.ts.net` from node `immich` of the `tailnet` stack (Serve `:443` → `http://192.168.51.12:2283`), no sidecar in this stack. [compose `ports`; `.ai/infra/compute/lab/kod/Caddyfile`; `docker-compose.yml` and `ts-config/immich/serve.json` of the `tailnet` stack; `.ai/infra/nodes/network/kod/README.md`]
- Login: password everywhere; Pocket ID (OIDC, [sso](okf:platform/standards/sso)) works only under `https://lab.home:2283`. OAuth settings and the client secret live in the Immich database (admin UI), never in `.env`. `immich_server` trusts the homelab CA through `NODE_EXTRA_CA_CERTS=/homelab-ca/homelab-ca.crt` (`./homelab-ca`, read-only). First OIDC login links an account by `sub`, then by email; „Auto register” stays off. [compose `immich-server`; `.ai/modules/immich/kod/README.md` „Logowanie przez Pocket ID”]
- Duplicates: Immich refuses identical files on upload, so no exact copies exist; `+1`/`+2` in a filename is a name clash on one day, almost always a different photo. Real duplicates are near-identical images from the „Duplicate Detection” job (`GET /api/duplicates`). Owner decision 2026-11-14: the owner resolves groups in Immich; agents only measure. Cleanup waits for the imports HOM-6, HOM-7, HOM-113. [`.ai/modules/immich/kod/README.md` „Duplikaty”]
- Agent reads: the read-only gate in CT 108 serves Immich on `192.168.51.25:8201` (CT 103 and CT 104 with the agent token, writes answered 403); the duplicate report reads its own read-only key file `~/.config/homelab/immich-duplikaty`. [`.ai/platform/services/smoke/kod/smoke.py` `BRAMKA`; `.ai/infra/nodes/network/kod/README.md` „Bramka podglądu”; `.ai/modules/immich/kod/duplikaty.py`]
- Events: emits `media.duplicates.measured` (the report) and the proposed `media.photo.uploaded`; who reads them: `wiring.yaml` of [the domain](okf:domains/personal-data). [`.ai/domains/personal-data/wiring.yaml`]
- Secrets: `/opt/immich/.env` (root, 600) with `DB_PASSWORD` and the DB and path settings; names in `.env.example`. Standard: [secrets](okf:platform/standards/secrets). [`.ai/modules/immich/kod/manifest.json` description; `generated.md`]
- Backup: the library `/mnt/crucial/immich` goes to PBS group `host/immich-library-auto` after the nightly vzdump (keep daily 14, weekly 8, monthly 12); the rest of `/opt/immich` is in vzdump of CT 101; offsite restic copy of `/mnt/crucial/immich` without `thumbs` and `encoded-video`. Standard: [backup](okf:platform/standards/backup). [`.ai/platform/services/nightly-backup/kod/README.md`; `.ai/okf/backup.md`]
- Monitoring: Gatus „Immich” on `http://192.168.51.12:2283`; Homepage tile „Immich” in group „Zdjęcia, filmy i muzyka” (missing from `generated.md`, HOM-955); smoke `immich` = ping through the gate health path plus a known asset (thumbnail and original) through `:8201`. [Gatus config of the start panel; the start panel's services.yaml; `.ai/platform/services/smoke/kod/smoke.py`]
- Updates: Renovate opens image PRs, but immich is in renowacja `RECZNE`, not `AUTO`: Immich migrates Postgres on start and `app-rollback` restores only compose files. Procedure: [version-upgrade](@/skills/version-upgrade/SKILL.md). [`.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`; `.ai/okf/updates-deploy.md`]
- iPhone backup off home (HOM-121, verified 2026-11-15): Tailscale On Demand plus the `pve` subnet route reach the LAN URL; in the app's „Opcje kopii zapasowej” photos go over cellular, videos do not (owner choice). Uploads stuck off home: check the cellular toggle first. [`.ai/modules/immich/card.md` Facts]

## Glossary
- grupa duplikatów: near-identical assets found by „Duplicate Detection”; only the owner resolves them.
- plik `+1`: same filename on the same day; a different photo, not a duplicate.
- Power Tools: a separate stack on `:8001` that acts with the user's own browser session; agents do not use it.

## Do
- Change the stack in `.ai/modules/immich/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (database dump first on a version change).
- Measure duplicates with [duplicates-report](@/skills/duplicates-report/SKILL.md) and update the table „Wynik pomiaru” in `.ai/modules/immich/kod/README.md`.

## Don't
- Never delete, trash or resolve duplicates as an agent; never ask for a key with `*.delete` or `*.update` scopes (domain invariant `duplicates-owner-only`).
- Never read the Immich database directly (`docker exec … psql`) to get around a missing API key.
- Never turn on OIDC „Auto register”; never add Immich to renowacja `AUTO` without an owner decision.

## Check
- `curl -s http://192.168.51.12:2283/api/server/version` (no auth); `python3 .ai/platform/services/smoke/kod/smoke.py immich`.
