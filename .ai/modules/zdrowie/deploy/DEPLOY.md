---
type: Deploy
description: How the health data stack in CT 101 is deployed by hand, checked and rolled back.
---
# Deploy of module `zdrowie`

Card: [zdrowie](@/card.md); host: [CT 101](okf:infra/compute/docker); first install: `.ai/modules/zdrowie/kod/README.md` „Wdrożenie (agent)”.

## Deploy

- Before a merge: `python3 .ai/modules/zdrowie/kod/zbieracz/test_zbieracz.py` (no network, synthetic data). A change under `kod/` is class B: merge, then deploy and verify.
- Stack in pve-op `[apps]`. Preview `ssh pve-op app-diff zdrowie`; install with checks and rollback: `python3 .ai/platform/services/smoke/kod/wdroz.py zdrowie` (or `ssh pve-op app-deploy zdrowie`, then check as below). By day is fine; never in the backup window 01:55–05:00.
- `Dockerfile`, `Dockerfile.dockerignore`, `requirements.txt` and `zbieracz/*.py` rebuild the `zbieracz` image; Grafana provisioning files restart `grafana`; `ts-config/serve.json` restarts `tailscale`.
- Never touched by a deploy: `.env`, `sekrety/`, `garminconnect-tokens/`, `tanita-konfig/`, `tanita/`, `influxdb/`, `grafana-dane/`, `ts-state/`.
- Not automatic: renowacja leaves the stack alone (`RECZNE`), the agent deploys after the owner's merge. Exception (HOM-1625): a Renovate compose update while the running Grafana already has main's image is deployed by renowacja, pinned to a checked commit with that same image.
- Version limits (`renovate.json`): InfluxDB below 2 (the charts and `garmin-fetch-data` use the 1.x API; a move needs a data migration); Python of `zbieracz` only 3.13.x.

## Verify

- `python3 .ai/platform/services/smoke/kod/smoke.py zdrowie` (containers only); `curl -s http://192.168.51.12:8150/api/health`; `ssh docker 'cat /opt/pub/zdrowie/summary.json'`.
- After a collector change: `docker compose run --rm zbieracz stan` in `/opt/zdrowie` (no new error).

## Rollback

- Files: `ssh pve-op app-rollback zdrowie`; `wdroz.py` does it on a ❌ check.
- Grafana migrates its database on a version change and the rollback restores only files: back up `grafana-dane` first; the owner ask carries the backup and restore commands (HOM-1613), built by `grafana_backup()` in `.ai/platform/services/smoke/kod/renowacja.py`. Restore data and files together.

## Traps

- Fresh CT: `ssh pve-op mkdir-app 101 pub`, then `ssh docker 'mkdir -m 755 /opt/pub/zdrowie'` (uid 1000) before the first deploy, else `zbieracz` does not start.
- Restart loop (HOM-480): without DNS or internet the Garmin login fails, `garmin-fetch-data` exits and Docker restarts it about every 50 s; `pve` logs repeated veth messages on the bridge `zdrowie_default`. It heals when the network returns, and `wdroz.py` shows ⚠️ without a rollback when CT 103 cannot reach `connect.garmin.com` either. Count restarts with `docker logs --since <boot> zdrowie-garmin-fetch-data-1 | grep -c "Please consider"`: `RestartCount` resets when the CT reboots.
