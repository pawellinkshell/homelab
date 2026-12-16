---
type: Module
description: Who updates what, and the safe deploy path.
domain: platform
code_refs: [.ai/infra/updates/unattended-upgrades/kod/**, .ai/infra/updates/update-report/kod/**, renovate.json, docs/aktualizacje.md]
docs: [docs/aktualizacje.md, .ai/infra/updates/unattended-upgrades/kod/README.md, .ai/infra/updates/update-report/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-16T17:15:00Z}
verified: [{by: claude-code/homelab, at: 2026-11-21T09:42:20Z}]
stale_after: "2027-02-11"
sources:
  - {id: c-schedule, resource: "https://github.com/pawellinkshell/homelab/blob/main/renovate.json#L10", x-homelab-sha: "109f5fb5d117"}
  - {id: c-automerge, resource: "https://github.com/pawellinkshell/homelab/blob/main/renovate.json#L43-L47", x-homelab-sha: "43098ec1b22f"}
  - {id: c-auto, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/immich/module.yaml#L9-L11", x-homelab-sha: "d48ee1f85b83"}
---
# Updates: every layer updated automatically or reported
Platform service (tier 0): [platform/services/updates](../platform/services/updates/card.md).

Related: [updates-deploy](updates-deploy.md) (wdroz.py, renowacja, Jev, deploy step), [updates-checks](updates-checks.md) (smoke, E2E, image cleanup, drift), [updates-tools](updates-tools.md) (restic/rclone, Node tools, CT 201, Mermaid, pip).

## Facts
- LXC CT 101–110: `unattended-upgrades` (service folder [unattended-upgrades](../platform/services/unattended-upgrades/agent/card.md)), only `trixie-security`; apt lists 05:15, install 05:30; never auto-reboot; removal off. Every existing CT is in the uu manifest, so `pve-op drift` sees a config gap (HOM-420, CT 110 langfuse HOM-519; `MAX_TARGETS` 10 in pve-op, CT 106 target in the policy without snapshot: bind mount). CT 106 is left out until it exists (deploy fails on a missing CT, HOM-560); the HOM-281 PR that creates it adds it back. The deploy is night-only (CT 101/102/109). New CTs get the package from their `utworz-ct.sh` (`unattended-upgrades/install.sh <ct>`): CT 106 nas (HOM-281), CT 107 lab (+ `53lab-caddy`, Caddy repo), CT 108 bramka (+ `53bramka-docker`), CT 109 krytyczne (+ `53krytyczne-docker`), CT 110 langfuse (same `53krytyczne-docker`); add a new CT to the manifest in the same PR.
- Docker images (CT 101; CT 108 gate: owner-merged Renovate PRs, then `ssh pve-op deploy bramka`, no WUD): Renovate PRs from `deploy/*/docker-compose.yml` (and Dockerfile, requirements); Saturday 06:00–13:59.[^c-schedule] Since HOM-1191 Renovate never merges (`automerge: false`, no `automergeSchedule`); merge-guard is the only merger, at any hour (the `automerge` label stays: renowacja's Jev keys on it). `minimumReleaseAge` 3 days is global (release ≥3 days old; digests have no release date, so `minimumReleaseAgeBehaviour: timestamp-optional` keeps them from pending forever, HOM-470).[^c-automerge] renowacja deploys patch/minor/digest/pin of `docker-compose.yml` in its `AUTO` stacks[^c-auto] (not immich, pocket-id, zdrowie, beets, tailnet, langfuse, vaultwarden: those wait for the agent's manual deploy); Dockerfile and requirements changes are not deployed, also in a batch with the agent's merge (HOM-1192): PR comment + agent issue (HOM-1256, HOM-1524); `wud-krytyczne` (CT 109) is in `AUTO` since HOM-1217 (its compose is in the Jev rule of renovate.json); the rest (majors, other stacks, Dockerfile, requirements) waited for the owner until HOM-1185 (owner 2026-12-07): now merge-guard merges every open Renovate PR whose gates pass (intake → CI + green head statuses incl. `renovate/stability-days` and `jev/informacje-o-wydaniu` → `automerge` Renovate mode, class A/B only, one merge per tick; card merge-guard); WUD (CT 101: `wud` in stack `metryki`; CT 109: own `wud-krytyczne` stack, API `192.168.51.26:8190` behind a read token, HOM-368; hoststats merges both) shows status on Homepage. Images pinned as tag + `@sha256`. npm tools baked into a local image (Claude Code in `.ai/modules/paperless/kod/terminy/Dockerfile`, HOM-215; also `.ai/modules/poczta/kod`, `.ai/modules/pytania/kod` HOM-315): `custom.regex` manager on `# renovate: datasource=npm depName=…` + `ARG`; after merge the agent runs app-deploy by hand, which rebuilds images whose manifest entry has `build` (renowacja does not deploy Dockerfile changes; it opens the agent issue).
- Renovate groups: Immich (server+ML), Vaultwarden, EZVIZ proxy, Firefly III, Zbieracz zdrowia (`.ai/modules/zdrowie/kod` Dockerfile + requirements). `garmin-fetch-data` is the one deliberate `latest@sha256` pin (card zdrowie). Python only 3.13.x. Major versions need approval in the Dependency Dashboard. Immich postgres and valkey are disabled.
- Orange row in tile „Aplikacje” = (a) container older than `main` (merged, not deployed: `ssh pve-op diag 101 docker`), (b) a waiting Renovate PR, or (c) a WUD false alarm (other tag variant, or a version `renovate.json` blocks). Fix (c) with `wud.tag.include` mirroring Renovate (HOM-248).
- Renovate pins: `influxdb` in `.ai/modules/zdrowie/kod` stays `<2` (garmin-grafana and charts use the 1.x API; 2.x/3.x only as a separate task, HOM-278). `rhasspy/wyoming-speech-to-phrase` in `.ai/modules/glos/kod` stays `<1.5` (WUD `^1\.4\.\d+$`): newer lines have no Polish (HOM-259).
- PVE/PBS hosts: pending-package report only; manual window Saturday 10:00 (ASUS first, Lenovo reboot last, only on new kernel).
- HA OS (VM 100) and AdGuard (CT 102) use their own updaters; Claude Code and `homelab-npm-update` (05:45) update themselves.
- Things apt/Renovate cannot see (npm, pip, binaries) need their own timer or an entry in the update report.

## Do
1. Renovate PR merged → `[apps]` stacks: `renowacja` deploys AUTO stacks when only `docker-compose.yml` changed (HOM-1192; immich, pocket-id, langfuse, zdrowie, beets only get an owner issue `czeka-na-właściciela`, DB migrated on start), read its PR comment (since HOM-582 also after every other merge touching a stack or `[deploy]` component; label `wdrożone`/`wycofane`). Others: read release notes (Immich: breaking changes), then 2–4. HOM-1613: the zdrowie ask carries the `grafana-dane` backup and restore; each pass drops `czeka-na-właściciela` (with a note) from a `renowacja-reczne:` ask whose stack drift shows `ok`; a `garmin-fetch-data` restart loop with no route to Garmin is a smoke WARN.
2. CT 101 has no snapshots: back up compose `cp docker-compose.yml docker-compose.yml.bak-pr<N>`; Immich also `pg_dumpall` to `/opt/immich/pre-pr<N>.sql.gz`.
3. Deploy: card [updates-deploy](updates-deploy.md) („Do”).
4. Comment the result on the Renovate PR. Clean `.bak-pr<N>` and old images after 7 days.
5. Renovate PRs have no Linear issue (CLAUDE.md exception).

## Don't
- Never update in the backup window 01:55–05:00.
- Never use `latest` or major-only tags.
- Never merge a Renovate PR as the agent except through `scripts/agent/automerge` / merge-guard (Renovate does not merge itself since HOM-1191).
- Never deploy a stack `renowacja` holds (`wstrzymane` in its state) before its Linear issue closes.

## Check
- Homepage → Kopie i aktualizacje page (tiles „Systemy”, „Aplikacje”); `ssh pve-op diag <target> docker` for container state (see `ssh pve-op help`). Rollback: `[apps]` stacks via `wdroz.py`/`app-rollback`; manual stacks: restore `.bak-pr<N>`, `docker compose up -d` (old image stays local).
- After changing `scripts/smoke/` (smoke, wdroz, renowacja, sonda_*): `cp` to `deploy/smoke/` (test), after merge `ssh pve-op deploy smoke`.
- `ssh pve-op logs 103 homelab-renowacja.service --since 1d`; Renovate config errors show in the Dependency Dashboard issue.
