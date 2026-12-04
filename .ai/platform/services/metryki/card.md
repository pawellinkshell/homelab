---
type: Module
description: Platform service metryki - per-container and per-stack metrics exporter, state-file mirror for tiles, image-version watcher and Beszel agent of CT 101, stack metryki.
domain: foundations
code_refs: [deploy/metryki/**]
docs: [deploy/metryki/README.md, docs/monitoring.md]
generated: {by: claude-code/homelab, at: 2026-12-04T18:00:00Z}
stale_after: "2027-03-04"
---
# Service: metryki

Shared platform service (tier 0, [platform](../../card.md)): observation of the shared Docker host. Runs on [docker](okf:infra/compute/docker) (CT 101). Metric names, disk kinds and the store plan stay in card [monitoring](../../../okf/monitoring.md); agent folder [metryki](../../../cezar/services/metryki/card.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `metryki` in CT 101 `/opt/metryki`; every published port is on `192.168.51.12` only and every container has a `mem_limit`. [`deploy/metryki/manifest.json`; `deploy/metryki/docker-compose.yml`]
- `metryki` (`eksporter.py`) `:8180`: every 15 s RAM, CPU, network, I/O and processes per container, every 30 min disk use from `/system/df`; `/metrics` (Prometheus, no secrets) and `/zdrowie`. [`deploy/metryki/docker-compose.yml`; `deploy/metryki/README.md`]
- `GET /zdrowie/<compose project>`: 200 when all containers of the stack run and none is `unhealthy`, 503 when one stopped or the list is older than a minute, 404 for an unknown stack; `?uslugi=a,b` also requires those compose services to exist. Tiles and smoke use it for stacks without their own page. [`deploy/metryki/README.md`]
- `metryki-rozmiary` (`rozmiary.py`): sizes of `/opt/<stack>` and `/mnt/crucial` data dirs every 6 h, outside the backup window; read-only mounts and no network. [`deploy/metryki/docker-compose.yml`]
- `metryki-stan` (`stan.py`) `:8185`: one `GET /stan.json` with a fixed whitelist of small app state files, served only to `192.168.51.26` (hoststats in CT 109); `/zdrowie` for anyone. [`deploy/metryki/docker-compose.yml` `STAN_KLIENCI`; `deploy/metryki/README.md` table]
- `wud` `:8190`: What's Up Docker checks for newer image versions of CT 101 containers (cron `17 */6 * * *`) and updates nothing; admin account in `wud.env`. [`deploy/metryki/docker-compose.yml`]
- `beszel-agent` `:45876` for the Beszel hub in CT 109; accepts only the hub key (`beszel-agent.env`). [`deploy/metryki/docker-compose.yml`; `deploy/metryki/README.md` table]
- Docker API only through two read-only `docker-socket-proxy` containers (`POST: "0"`) without a port, on internal networks. [`deploy/metryki/docker-compose.yml`]
- The split is on purpose: the container that sees files has no network, the containers with a port do not see files. [`deploy/metryki/README.md` „Kontenery”]

## Do
- A new state file for a tile: add it to `PLIKI` in `stan.py` and to hoststats, then deploy both stacks (agent folder metryki).
- Tests: `python3 deploy/metryki/test_metryki.py`, `python3 deploy/metryki/test_stan.py`.

## Don't
- Never publish a `docker-socket-proxy` port; never serve `stan.json` to another address. [agent folder metryki]
- Never give the file-reading container a network.

## Check
- `curl -s http://192.168.51.12:8180/zdrowie` → `stats_wiek_s` below 60; `python3 scripts/smoke/smoke.py metryki`.
