# Deploy of module `jellyfin`

Deploy knowledge for the Jellyfin stack. Code lives in `.ai/modules/jellyfin/kod/` (moved from `deploy/jellyfin/` in T8, D12); this file only routes. Card: [jellyfin](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): `docker-compose.yml` and `ts-config/serve.json` (a change restarts `tailscale`). Preview `ssh pve-op app-diff jellyfin`; install with smoke and rollback: `python3 .ai/platform/services/smoke/kod/wdroz.py jellyfin`. With a new `jellyfin` image it dumps the database first and never rolls back (below). [`.ai/modules/jellyfin/kod/manifest.json`; `.ai/platform/services/pve-op/kod/policy.toml`; `.ai/okf/updates-deploy.md`]
- A `.ai/modules/jellyfin/kod/` change is class B (stack in `.ai/platform/engine/pr-flow/kod/klasy.json` `stosy`): merge, then deploy and verify. [`.ai/platform/engine/pr-flow/kod/klasy.json`]
- Automatic: Renovate merges non-major image bumps and renowacja deploys them (`AUTO`); majors are the owner's. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/platform/standards/updates/kod/README.md`]
- Not in the manifest, never touched by a deploy: `.env` (`TS_AUTHKEY`), `config/` (database, users, settings) and `ts-state/`. [`.ai/modules/jellyfin/kod/manifest.json` description]
- Host preconditions on a fresh CT: directory `/opt/jellyfin` (created by the owner, owned by `claude`) with `config` and `ts-state`, cache directory `/mnt/crucial/cache/jellyfin`, and the render device of CT 101 ([hw-transcoding](@/skills/hw-transcoding/SKILL.md)). [`.ai/modules/jellyfin/kod/README.md` „Wdrożenie”; compose `volumes`, `devices`]
- The deploy does not log the sidecar into the tailnet: on a fresh CT or a lost `ts-state` the owner does it once ([movies-node-login](@/skills/movies-node-login/SKILL.md)); the LAN address works without it. [`.ai/modules/jellyfin/kod/README.md` „Tailscale”; compose comment]
- The manual copy in README „Wdrożenie (CT 101, `ssh docker`)” is the first install; later changes go through pve-op. [`.ai/modules/jellyfin/kod/manifest.json` description (HOM-130)]
- Timing: `app-deploy` of one stack is allowed in CT 101 by day; never in the backup window 01:55–05:00. [`.ai/infra/compute/docker/card.md`; `.ai/platform/standards/updates/kod/README.md`]
- Check after deploy: `python3 .ai/platform/services/smoke/kod/smoke.py jellyfin` (`Healthy` through the gate); Gatus „Jellyfin”. [`.ai/platform/services/smoke/kod/smoke.py`; Gatus config of the start panel]

## Dump before a new image, and the restore (HOM-2156)

- Jellyfin migrates its SQLite database on start, so `wdroz.py` (also when renowacja calls it) first dumps it when the `app-diff` commit has another `jellyfin` image than the running one: service `jellyfin` stops for the copy, `/config/data/jellyfin.db` goes with its `-wal` to `~claude/pre-deploy-dumps/jellyfin/<id>/db-jellyfin.sqlite` in CT 101, the copy must pass `integrity_check`, and the service starts again also after a failure. `tailscale` keeps running. No good dump = exit 5, nothing deployed.
- A bare `ssh pve-op app-deploy jellyfin` skips the dump: only for a commit without a new `jellyfin` image, or in the restore below.
- After such a deploy a ❌ rolls nothing back: the stack stays, `wdroz.py` files the owner ask and renowacja holds the stack. Never `ssh pve-op app-rollback jellyfin` before the database is back: the old image would start on the migrated database.
- Not in the dump: the rest of `config/` (XML settings, plugins, metadata); they are in the nightly vzdump of CT 101.

Restore order, only with the owner's consent (it drops everything written after the dump). Never tried on the live stack yet (`restore_tested: null`). Take the dump named by `dump` in `~claude/pre-deploy-dumps/jellyfin/last-good.json`, not the newest one. Account `claude` owns the files.

```bash
D=~claude/pre-deploy-dumps/jellyfin/DUMP_ID; DB=/opt/jellyfin/config/data/jellyfin.db; OLD=.failed-$(date +%s)
# 1. stop the service
docker stop jellyfin-jellyfin-1
# 2. STOP if this differs from databases.jellyfin.sha256 in $D/meta.json
sha256sum "$D/db-jellyfin.sqlite"
# 3. move the migrated database aside with its side files; an old -wal next to the copy would damage it
for s in "" -wal -shm -journal; do if [ -e "$DB$s" ]; then mv "$DB$s" "$DB$s$OLD"; fi; done
# 4. the copy, with the owner and mode of the original
cp "$D/db-jellyfin.sqlite" "$DB" && chown --reference="$DB$OLD" "$DB" && chmod --reference="$DB$OLD" "$DB"
```

5. Old files and image: `ssh pve-op app-deploy jellyfin COMMIT` with `commit` from `last-good.json`; it also starts the service. `commit` is `null`: find the commit on `main` whose `docker-compose.yml` has the images of `meta.json`; without a certain commit do not start the service.
6. `python3 .ai/platform/services/smoke/kod/smoke.py jellyfin`, not `wdroz.py` (`main` still has the new version). Then a PR that takes the version back on `main`, and only then close the owner ask: closing it ends the hold.
7. The files `*.failed-*` go only after the owner's yes.
