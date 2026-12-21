---
name: image-rebuild
description: Deploys a merged change to Dockerfile, entrypoint.sh or requirements.txt of the local proxy image homelab/ezviz-proxy:local (Renovate group „Proxy wizjera EZVIZ”, a pyezvizapi bump, a Python base bump) with app-deploy, which rebuilds it; run after such a merge or when renowacja says „obraz budowany lokalnie”.
---

# Procedure: image rebuild

Unit of work: `.ai/modules/ezviz-proxy/kod/{Dockerfile,entrypoint.sh,requirements.txt}`, baked into `homelab/ezviz-proxy:local`. Module card: [card.md](@/card.md); deploy: [DEPLOY.md](@/deploy/DEPLOY.md).

## When
- A merged PR changed one of the three files. [`.ai/modules/ezviz-proxy/kod/manifest.json`]
- renowacja skipped the auto deploy with „zmienione pliki poza docker-compose.yml … obraz budowany lokalnie”. [`.ai/platform/services/smoke/kod/renowacja.py:836-839`]

## Steps
1. Renovate PRs with image files stay with the owner (not automerged); Python stays on 3.13.x. [`.ai/platform/services/smoke/kod/README.md` „Faza 4: Renovate i wdrażanie obrazów”; `renovate.json:154-158`]
2. Before `app-deploy`, keep the previous image: `ssh docker 'docker tag homelab/ezviz-proxy:local homelab/ezviz-proxy:pre-deploy'`. [`.ai/modules/ezviz-proxy/kod/README.md:115`]
3. Outside the backup window 01:55–05:00: `ssh pve-op app-diff ezviz-proxy`, then `ssh pve-op app-deploy ezviz-proxy`; it copies the files, runs `docker compose build --pull` and `up -d`, and checks state. [`.ai/platform/services/pve-op/kod/README.md`]

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py ezviz-proxy` (both containers running); the proxy logs show no „No /data/ezviz_token.json” (`entrypoint.sh:6-9`).
- The picture in HA or a one-off `ffprobe` per README „4. Agent: start i test” (wakes the doorbell ~15 s; once only).
- On failure: `ssh pve-op app-rollback ezviz-proxy` restores the files of the last deploy and rebuilds. The rebuild is a fresh `--pull` build and can fail („previous files restored, then failed: …”); then restore the kept image: `ssh docker 'docker tag homelab/ezviz-proxy:pre-deploy homelab/ezviz-proxy:local && cd /opt/ezviz-proxy && docker compose up -d --no-build ezviz-proxy'`, then `python3 .ai/platform/services/smoke/kod/smoke.py ezviz-proxy`. [`.ai/modules/ezviz-proxy/kod/README.md:114-115`]
