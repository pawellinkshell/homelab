# Deploy of module `langfuse`

Deploy knowledge for the CT 110 Langfuse stack. Code lives in `kod/` of this module (`.ai/modules/langfuse/kod/`, HOM-1382); the CT creation script is `.ai/infra/compute/langfuse/kod/utworz-ct.sh`. This file only routes. Card: [langfuse](@/card.md).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "110"`: `docker-compose.yml` and `clickhouse/system-logs.xml`, which restarts only `clickhouse`). Order: `ssh pve-op snapshot 110 <name>`, `ssh pve-op app-diff langfuse`, `ssh pve-op app-deploy langfuse`. [`.ai/modules/langfuse/kod/manifest.json`; card [langfuse](../../../okf/langfuse.md)]
- Before a deploy, compare image versions: it carries every image update merged since the last one, not only your change, and `app-diff` names the differing files without their content. Compare each `image:` in `kod/docker-compose.yml` on `main` with the running containers in `ssh pve-op diag 110 docker`; it prints tags without digests, so for a digest-only update (MinIO is `latest`) read the git log of the compose file since the last deploy (HOM-2072).
- Check: ClickHouse, Postgres, Redis and MinIO healthy, web and worker running (they have no healthcheck), `/api/public/health` 200, and the next `ct103-zadanie@langfuse` tick sends traces. Rollback: `ssh pve-op app-rollback langfuse`.
- The CT itself is made once by `.ai/infra/compute/langfuse/kod/utworz-ct.sh` (compute card [langfuse](okf:infra/compute/langfuse)).
- Image updates: Renovate on the compose file; OS: unattended-upgrades. Backup: CT disk in nightly vzdump.
