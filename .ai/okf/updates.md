---
type: Module
description: Who updates what, and the safe deploy path.
code_refs: [deploy/unattended-upgrades/**, deploy/update-report/**, renovate.json, docs/aktualizacje.md, scripts/smoke/**]
docs: [docs/aktualizacje.md, deploy/unattended-upgrades/README.md, deploy/update-report/README.md]
updated: 2026-11-13 (HOM-194)
stale_after: 2027-02-11T00:00:00Z
---
# Updates: every layer updated automatically or reported

## Facts
- LXC CT 101/102/103/104: `unattended-upgrades`, only `trixie-security`; apt lists 05:15, install 05:30; never auto-reboot; removal off.
- Docker images (CT 101): Renovate PRs from `deploy/*/docker-compose.yml` (and Dockerfile, requirements); Saturday 06:00–09:59; owner merges; WUD shows status on Homepage. Images pinned as tag + `@sha256`.
- Renovate groups: Immich (server+ML), Vaultwarden, EZVIZ proxy, Firefly III. Python only 3.13.x. Major versions need approval in the Dependency Dashboard. Immich postgres and valkey are disabled.
- PVE/PBS hosts: pending-package report only; manual window Saturday 10:00 (ASUS first, Lenovo reboot last, only on new kernel).
- HA OS (VM 100) and AdGuard (CT 102) use their own updaters; Claude Code and `cezar-npm-update` (05:45) update themselves.
- Things apt/Renovate cannot see (npm, pip, binaries) need their own timer or an entry in the update report.

## Do
1. Renovate PR merged → read release notes in the PR (Immich: breaking changes).
2. CT 101 has no snapshots: back up compose `cp docker-compose.yml docker-compose.yml.bak-pr<N>`; Immich also `pg_dumpall` to `/opt/immich/pre-pr<N>.sql.gz`.
3. Deploy: `app-diff`/`app-deploy <stack>` only for stacks in pve-op `[apps]` (homepage, navidrome, jellyfin, paperless, poczta, ezviz-proxy; see `docs/pve-op.md`). Immich, Power Tools, Vaultwarden, Firefly, Spliit, beets, FileBrowser: by hand per `docs/aktualizacje.md` „Procedura wdrożenia (agent)” (file from `main`, `docker compose pull`, `up -d`; locally built images need `build`). Then `docker compose ps` and `python3 scripts/smoke/smoke.py <stack>` (function tests, exit 1 on ❌; ⏭️ = missing read-only token `~/.config/homelab/smoke-*` or known object in `scripts/smoke/smoke.json`); Vaultwarden `/alive` by hand.
4. Comment the result on the Renovate PR. Clean `.bak-pr<N>` and old images after 7 days.
5. Renovate PRs have no Linear issue (CLAUDE.md exception).

## Don't
- Never update in the backup window 01:55–05:00.
- Never use `latest` or major-only tags.
- Never merge a Renovate PR as the agent unless `automerge` allows it.

## Check
- Homepage → Aktualizacje page; `ssh pve-op diag <target> docker` for container state (see `ssh pve-op help`).
- Rollback: restore `.bak-pr<N>`, `docker compose up -d` (old image stays local).
