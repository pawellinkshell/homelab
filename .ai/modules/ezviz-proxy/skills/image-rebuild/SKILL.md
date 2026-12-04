---
name: image-rebuild
description: Rebuilds the local proxy image homelab/ezviz-proxy:local after a merged change to Dockerfile, entrypoint.sh or requirements.txt (Renovate group „Proxy wizjera EZVIZ”, a pyezvizapi bump, a Python base bump), since app-deploy copies only compose and go2rtc.yaml and builds nothing; run after such a merge or when renowacja says „obraz budowany lokalnie”.
---

# Procedure: image rebuild

Unit of work: `deploy/ezviz-proxy/{Dockerfile,entrypoint.sh,requirements.txt}`, baked into `homelab/ezviz-proxy:local`. Module card: [card.md](@/card.md); deploy: [DEPLOY.md](@/deploy/DEPLOY.md).

## When
- A merged PR changed one of the three files; `manifest.json` lists only `docker-compose.yml` and `go2rtc.yaml` and has no `build` key, so `app-deploy` does not rebuild. [`deploy/ezviz-proxy/manifest.json`]
- renowacja skipped the auto deploy with „zmienione pliki poza docker-compose.yml … obraz budowany lokalnie”. [`deploy/smoke/renowacja.py:645-649`]

## Steps
1. Renovate PRs with image files stay with the owner (not automerged); Python stays on 3.13.x. [`docs/aktualizacje.md:130`; `renovate.json:154-158`]
2. Outside the backup window 01:55–05:00, copy the changed files from `main` to `/opt/ezviz-proxy/` (owner-enabled `pve` lane: `pct push 101 …`), keeping a `.bak-pr<pr>` copy of each. [`docs/aktualizacje.md:165-171`]
3. In CT 101: `cd /opt/ezviz-proxy && docker compose build --pull && docker compose up -d`. [README „Kopia i aktualizacje”; `requirements.txt:1`]
4. Run `ssh pve-op app-deploy ezviz-proxy` too when the same merge touched compose or `go2rtc.yaml`.

## Check
- `python3 scripts/smoke/smoke.py ezviz-proxy` (both containers running); the proxy logs show no „No /data/ezviz_token.json” (`entrypoint.sh:6-9`).
- The picture in HA or a one-off `ffprobe` per README „4. Agent: start i test” (wakes the doorbell ~15 s; once only).
- On failure: restore the `.bak-pr<pr>` files and rebuild; the previous image stays local. [`docs/aktualizacje.md:173`]
