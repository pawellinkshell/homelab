# Deploy of module `navidrome`

Deploy knowledge for the Navidrome stack. Code lives in `kod/` of this module (`.ai/modules/navidrome/kod/`, HOM-1116); this file only routes. Card: [navidrome](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): `docker-compose.yml`, `navidrome.toml` (a change restarts `navidrome`) and `ts-config/serve.json` (a change restarts `tailscale`). Preview `ssh pve-op app-diff navidrome`; install with smoke and rollback: `python3 .ai/platform/services/smoke/kod/wdroz.py navidrome`. With a new `navidrome` image it dumps the database first and never rolls back (below). [`.ai/modules/navidrome/kod/manifest.json`; `.ai/platform/services/pve-op/kod/policy.toml`; `.ai/okf/updates-deploy.md`]
- A `.ai/modules/navidrome/kod/` change is class B (stack in `.ai/platform/engine/pr-flow/kod/klasy.json` `stosy`): merge, then deploy and verify. [`.ai/platform/engine/pr-flow/kod/klasy.json`]
- Automatic: Renovate merges non-major image bumps and renowacja deploys them (`AUTO`); majors are the owner's. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/platform/standards/updates/kod/README.md`]
- After a change of `navidrome.toml` the deploy is not enough: run a full scan ([library-rescan](@/skills/library-rescan/SKILL.md)). [`.ai/modules/navidrome/kod/README.md`]
- Not in the manifest, never touched by a deploy: `.env`, `admin-password`, `data/` and `ts-state/`. A change of `.env` therefore needs `docker compose up -d` in CT 101 ([lastfm-key](@/skills/lastfm-key/SKILL.md)). [`.ai/modules/navidrome/kod/manifest.json`; README „Last.fm (HOM-119)”]
- Host preconditions on a fresh CT: directory `/opt/navidrome` (created by the owner, owned by `claude`) with `data` and `ts-state`. The first install is the manual copy in README „Wdrożenie (CT 101, `ssh docker`)”. The README says the admin account was created through the API right after the start, because otherwise the first person on the LAN to open the page would become administrator: do the same on an empty `data`. [README „Wdrożenie”, „Pierwsze logowanie”]
- The deploy does not log the sidecar into the tailnet: on a fresh CT or a lost `ts-state` the owner does it once ([music-node-login](@/skills/music-node-login/SKILL.md)); the LAN address works without it. [README „Tailscale”; compose comment]
- Timing: `app-deploy` of one stack is allowed in CT 101 by day; never in the backup window 01:55–05:00. [`.ai/infra/compute/docker/card.md`; `.ai/platform/standards/updates/kod/README.md`]
- Check after deploy: `python3 .ai/platform/services/smoke/kod/smoke.py navidrome`; Gatus „Navidrome”. [`.ai/platform/services/smoke/kod/smoke.py`; Gatus config of the start panel]

## Dump before a new image, and the restore (HOM-2156)

- Navidrome migrates its SQLite database on start, so `wdroz.py` (also when renowacja calls it) first dumps it when the `app-diff` commit has another `navidrome` image than the running one: service `navidrome` stops for the copy, `/data/navidrome.db` goes with its `-wal` to `~claude/pre-deploy-dumps/navidrome/<id>/db-navidrome.sqlite` in CT 101, the copy must pass `integrity_check`, and the service starts again also after a failure. `tailscale` keeps running. No good dump = exit 5, nothing deployed.
- A bare `ssh pve-op app-deploy navidrome` skips the dump: only for a commit without a new `navidrome` image, or in the restore below.
- After such a deploy a ❌ rolls nothing back: the stack stays, `wdroz.py` files the owner ask and renowacja holds the stack. Never `ssh pve-op app-rollback navidrome` before the database is back: the old image would start on the migrated database.
- Not in the dump: the rest of `data/` (covers, cache); they are in the nightly vzdump of CT 101.

Restore order, only with the owner's consent (it drops everything written after the dump). Never tried on the live stack yet (`restore_tested: null`). Take the dump named by `dump` in `~claude/pre-deploy-dumps/navidrome/last-good.json`, not the newest one. Account `claude` owns the files.

```bash
D=~claude/pre-deploy-dumps/navidrome/DUMP_ID; DB=/opt/navidrome/data/navidrome.db; OLD=.failed-$(date +%s)
# 1. stop the service
docker stop navidrome-navidrome-1
# 2. STOP if this differs from databases.navidrome.sha256 in $D/meta.json
sha256sum "$D/db-navidrome.sqlite"
# 3. move the migrated database aside with its side files; an old -wal next to the copy would damage it
for s in "" -wal -shm -journal; do if [ -e "$DB$s" ]; then mv "$DB$s" "$DB$s$OLD"; fi; done
# 4. the copy, with the owner and mode of the original
cp "$D/db-navidrome.sqlite" "$DB" && chown --reference="$DB$OLD" "$DB" && chmod --reference="$DB$OLD" "$DB"
```

5. Old files and image: `ssh pve-op app-deploy navidrome COMMIT` with `commit` from `last-good.json`; it also starts the service. `commit` is `null`: find the commit on `main` whose `docker-compose.yml` has the images of `meta.json`; without a certain commit do not start the service.
6. `python3 .ai/platform/services/smoke/kod/smoke.py navidrome`, not `wdroz.py` (`main` still has the new version). Then a PR that takes the version back on `main`, and only then close the owner ask: closing it ends the hold.
7. The files `*.failed-*` go only after the owner's yes.
