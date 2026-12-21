---
name: version-upgrade
description: Deploys a new Immich version after the owner merged the Renovate PR - reads the release notes, dumps the database with pg_dumpall, deploys with wdroz.py immich and checks, with the restore path when the migration breaks; run when drift or the „Zgodność wdrożeń” tile lists immich, or after an Immich image PR is merged.
---

# Procedure: Immich version upgrade

Unit of work: the image tags of `immich-server` and `immich-machine-learning` (same tag) and the Postgres image in `.ai/modules/immich/kod/docker-compose.yml`. Module card: [card.md](@/card.md); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); host: [CT 101](okf:infra/compute/docker).

## When
- The owner merged a Renovate PR for an Immich image; renowacja does not deploy it (`RECZNE`), so drift lists the stack until you do. [`.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`; `.ai/modules/immich/kod/README.md`]

## Steps
1. Read the release notes in the PR body, especially „breaking changes”; stop and ask the owner on a required manual step. Note the image ids: `docker compose -f /opt/immich/docker-compose.yml images`. [`.ai/platform/services/smoke/kod/README.md` „Procedura wdrożenia (agent)” step 1]
2. Outside the backup window 01:55–05:00, dump the database (CT 101 has no snapshots): `docker exec immich_postgres sh -c 'pg_dumpall -U "$POSTGRES_USER"' | gzip > /opt/immich/pre-pr<pr>.sql.gz`, mode `600`. [same, step 2]
3. `ssh pve-op app-diff immich`, then `python3 .ai/platform/services/smoke/kod/wdroz.py immich` (deploy, smoke three times, `app-rollback` on ❌). [`.ai/modules/immich/kod/README.md`]
4. If the smoke fails after a schema migration, `app-rollback` alone is not enough: restore the database from the dump first, then start the old image; then a PR that reverts the tag and a comment in the issue. [`.ai/platform/services/smoke/kod/README.md` „Procedura wdrożenia (agent)” step 5]
5. Write the result as a comment on the Renovate PR; remove the dump and the old image after 7 days. [same, step 6]

## Check
- `curl -s http://192.168.51.12:2283/api/server/version` shows the new tag; `python3 .ai/platform/services/smoke/kod/smoke.py immich`; `docker compose ps` all `healthy`.
