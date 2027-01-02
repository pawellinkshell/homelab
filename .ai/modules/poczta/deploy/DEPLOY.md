---
type: Deploy
description: How the mail archive stack in CT 101 is deployed, checked and rolled back.
---
# Deploy of module `poczta`

Card: [poczta](@/card.md); host: [CT 101](okf:infra/compute/docker); long steps: `.ai/modules/poczta/kod/README.md` „Wdrożenie”.

## Deploy

- Stack in pve-op `[apps]`; files and the container each one restarts: `kod/manifest.json`. Preview `ssh pve-op app-diff poczta`; install: `python3 .ai/platform/services/smoke/kod/wdroz.py poczta`. A bare `app-deploy` skips the dump (Rollback).
- A `Dockerfile` change (base image, `CLAUDE_CODE_VERSION`) rebuilds the local image, shared by `poczta` and `odsiew` (HOM-1349). Before such a deploy tag the running image in CT 101: `docker tag "$(docker inspect -f {{.Image}} poczta)" homelab/poczta:pre-deploy`.
- Never touched by a deploy: `.env`, `sekrety/`, `stan/`, `webmail/`, `webmail-haslo` (copied by hand, mode 755). `konfiguruj.sh` goes root-owned to `/usr/local/sbin/poczta-konfiguruj` in CT 101 (owner or the `pve` toggle), never into `/opt/poczta`.
- Code of other units: `jev.py` is a wiring file (need `jev` in [module.yaml](@/module.yaml), `kod/render.py`); after a change of its source run `module_contracts.py --write`. Copy: `claude_koszty.py` from any path in `COPIES` of `.ai/platform/engine/checks/kod/check_manifests.py`; change one, then copy.
- Automatic: renowacja deploys a Renovate change of `docker-compose.yml` and every other merge. A Renovate `Dockerfile` change gets an agent issue (key `renowacja-partia:poczta:<sha>`, HOM-1524): tag `pre-deploy`, then `wdroz.py poczta`. WUD skips the local image.
- Owner steps (mailbox logins, OAuth, Jev key, HA webhook, webmail password, one-time `TS_AUTHKEY` with `read -rs`): park each as a „Dla właściciela” ask, never ask for a secret in chat. A new account: [mailbox-account](@/skills/mailbox-account/SKILL.md).

## Verify

- `python3 .ai/platform/services/smoke/kod/smoke.py poczta` (webmail, IMAP); Gatus „Poczta (webmail)”.
- `docker logs --tail 30 poczta-odsiew` in CT 101; `ssh docker 'cat /opt/pub/poczta/summary.json'`.

## Rollback

- New `webmail` image: `wdroz.py` dumps the Roundcube database first (HOM-2156); then no `app-rollback`, the owner decides. Restore (consent, untried): stop `webmail`, database aside, copy in, `app-deploy` the old commit, smoke; see nightly-backup README „Kolejność dla SQLite”.
- Files: `ssh pve-op app-rollback poczta`. It rebuilds from the previous `Dockerfile` and needs the network; the old image does not return.
- Image: retag `homelab/poczta:pre-deploy` to `homelab/poczta:local`, `docker compose up -d --no-build poczta odsiew`, then smoke.

## Traps

- Fresh CT: create every mounted folder as uid 1000 before the first `up` or `app-deploy`, else Docker creates it as root: the README list plus `/opt/poczta/stan/sprzatanie`, and `/opt/pub/poczta` (`mkdir -m 755`, or `poczta` does not start). `sekrety`, `sekrety/odsiew` and `webmail/sekrety` are 700; `jev.py` must exist.
- Do not move or rename files under `/opt/poczta/stan` without changing the readers: Firefly `dokumenty` mounts `stan/dokumenty` read-only; the mount carries the module's events.
- Do not move `/mnt/crucial/poczta`: the nightly backup copies it to PBS `host/mail-auto` and the offsite copy reads it.
- Roundcube updates its files on start.
