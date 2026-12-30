---
type: Deploy
description: How the mail archive stack in CT 101 is deployed, checked and rolled back.
---
# Deploy of module `poczta`

Card: [poczta](@/card.md); host: [CT 101](okf:infra/compute/docker); long steps: `.ai/modules/poczta/kod/README.md` „Wdrożenie”.

## Deploy

- Stack in pve-op `[apps]`; files and the container each one restarts: `kod/manifest.json`. Preview `ssh pve-op app-diff poczta`; install with smoke and rollback: `python3 .ai/platform/services/smoke/kod/wdroz.py poczta`. With a new `webmail` image it dumps the Roundcube database first and never rolls back (below).
- A `Dockerfile` change (base image, `CLAUDE_CODE_VERSION`) rebuilds the local image, shared by `poczta` and `odsiew` (HOM-1349). Before such a deploy tag the running image in CT 101: `docker tag "$(docker inspect -f {{.Image}} poczta)" homelab/poczta:pre-deploy`.
- Never touched by a deploy: `.env`, `sekrety/`, `stan/`, `webmail/`, `webmail-haslo` (copied by hand, mode 755). `konfiguruj.sh` goes root-owned to `/usr/local/sbin/poczta-konfiguruj` in CT 101 (owner or the `pve` toggle), never into `/opt/poczta`.
- Copies: `jev.py` from `.ai/platform/engine/jev/kod/`, `claude_koszty.py` from any path in `COPIES` of `.ai/platform/engine/checks/kod/check_manifests.py`; change one, then copy.
- Automatic: renowacja deploys a Renovate change of `docker-compose.yml` and every other merge. A Renovate `Dockerfile` change gets an agent issue (key `renowacja-partia:poczta:<sha>`, HOM-1524): tag `pre-deploy`, then `wdroz.py poczta`. WUD skips the local image.
- Owner steps (mailbox logins, OAuth, Jev key, HA webhook, webmail password, one-time `TS_AUTHKEY` with `read -rs`): park each as a „Dla właściciela” ask, never ask for a secret in chat. A new account: [mailbox-account](@/skills/mailbox-account/SKILL.md).

## Verify

- `python3 .ai/platform/services/smoke/kod/smoke.py poczta` (webmail, IMAP); Gatus „Poczta (webmail)”.
- `docker logs --tail 30 poczta-odsiew` in CT 101; `ssh docker 'cat /opt/pub/poczta/summary.json'`.

## Rollback

- Not after a deploy that dumped the Roundcube database (a new `webmail` image): then the restore below.
- Files: `ssh pve-op app-rollback poczta`. It rebuilds from the previous `Dockerfile` and needs the network; it does not restore the previous image.
- Image: retag `homelab/poczta:pre-deploy` to `homelab/poczta:local`, `docker compose up -d --no-build poczta odsiew`, then smoke.

## Dump before a new image, and the restore (HOM-2156)

- Roundcube migrates its SQLite database on start, so `wdroz.py` (also when renowacja calls it) first dumps it when the `app-diff` commit has another `webmail` image than the running one: service `webmail` stops for the copy, `/var/roundcube/db/sqlite.db` goes with its `-wal` to `~claude/pre-deploy-dumps/poczta/<id>/db-webmail.sqlite` in CT 101, the copy must pass `integrity_check`, and the service starts again also after a failure. All other services keep running, also `odsiew`: its own database has `dump: none`, because our code writes it and no upstream image migrates it. No good dump = exit 5, nothing deployed.
- A bare `ssh pve-op app-deploy poczta` skips the dump: only for a commit without a new `webmail` image, or in the restore below.
- After such a deploy a ❌ rolls nothing back: the stack stays, `wdroz.py` files the owner ask and renowacja holds the stack. Never `ssh pve-op app-rollback poczta` before the database is back: the old image would start on the migrated database.
- Not in the dump: the Roundcube files (`webmail/www`), the mail and `stan/`; they are in the nightly vzdump of CT 101.

Restore order, only with the owner's consent (it drops everything written after the dump). Never tried on the live stack yet (`restore_tested: null`). Take the dump named by `dump` in `~claude/pre-deploy-dumps/poczta/last-good.json`, not the newest one. Steps 2-4 need root in CT 101 (the files belong to root and uid 82): lane 3.

```bash
D=~claude/pre-deploy-dumps/poczta/DUMP_ID; DB=/opt/poczta/webmail/db/sqlite.db; OLD=.failed-$(date +%s)
# 1. stop the service
docker stop poczta-webmail
# 2. STOP if this differs from databases.webmail.sha256 in $D/meta.json
sha256sum "$D/db-webmail.sqlite"
# 3. move the migrated database aside with its side files; an old -wal next to the copy would damage it
for s in "" -wal -shm -journal; do if [ -e "$DB$s" ]; then mv "$DB$s" "$DB$s$OLD"; fi; done
# 4. the copy, with the owner and mode of the original
cp "$D/db-webmail.sqlite" "$DB" && chown --reference="$DB$OLD" "$DB" && chmod --reference="$DB$OLD" "$DB"
```

5. Old files and image: `ssh pve-op app-deploy poczta COMMIT` with `commit` from `last-good.json`; it also starts the service. `commit` is `null`: find the commit on `main` whose `docker-compose.yml` has the images of `meta.json`; without a certain commit do not start the service.
6. `python3 .ai/platform/services/smoke/kod/smoke.py poczta`, not `wdroz.py` (`main` still has the new version). Then a PR that takes the version back on `main`, and only then close the owner ask: closing it ends the hold.
7. The files `*.failed-*` go only after the owner's yes.

## Traps

- Fresh CT: create every mounted folder as uid 1000 before the first `up` or `app-deploy`, else Docker creates it as root: the README list plus `/opt/poczta/stan/sprzatanie`, and `/opt/pub/poczta` (`mkdir -m 755`; without it `poczta` does not start). `sekrety`, `sekrety/odsiew` and `webmail/sekrety` are 700; `jev.py` must exist.
- Do not move or rename files under `/opt/poczta/stan` without changing the readers: Firefly `dokumenty` mounts `stan/dokumenty` read-only; the mount carries the module's events.
- Do not move `/mnt/crucial/poczta`: the nightly backup copies it to PBS `host/mail-auto` and the offsite copy reads it.
- Roundcube updates its files and database on start.
