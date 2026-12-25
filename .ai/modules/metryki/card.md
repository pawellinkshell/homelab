---
type: Module
description: Module metryki - per-container and per-stack metrics exporter, state-file mirror for tiles, image-version watcher and Beszel agent of CT 101, context observation of foundations; stack metryki, deployed automatically.
code_refs: [.ai/modules/metryki/kod/**]
docs: [.ai/modules/metryki/kod/README.md, .ai/infra/compute/docker/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-25T14:42:52Z}
stale_after: "2027-03-04"
---
# Module: metryki

Tier 2 module of domain [foundations](okf:domains/foundations) (context `observation`): observation of the shared Docker host, a read model without domain events. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Metric names, disk kinds and the store plan stay in card [monitoring](../../okf/monitoring.md). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `metryki` in CT 101 `/opt/metryki`; every published port is on `192.168.51.12` only and every container has a `mem_limit` (invariants `ports-on-host-ip`, `mem-limit-everywhere`). [`.ai/modules/metryki/kod/manifest.json`; `.ai/modules/metryki/kod/docker-compose.yml`]
- `metryki` (`eksporter.py`) `:8180`: every 15 s RAM, CPU, network, I/O and processes per container, every 30 min disk use from `/system/df`; `/metrics` (Prometheus, no secrets) and `/zdrowie`. [`.ai/modules/metryki/kod/docker-compose.yml`; `.ai/modules/metryki/kod/README.md`]
- `GET /zdrowie/<compose project>`: 200 when all containers of the stack run and none is `unhealthy`, 503 when one stopped or the list is older than a minute, 404 for an unknown stack; `?uslugi=a,b` also requires those compose services to exist. Tiles, Gatus and smoke use it for stacks without their own page. [`.ai/modules/metryki/kod/README.md`]
- `metryki-rozmiary` (`rozmiary.py`): sizes of `/opt/<stack>` and `/mnt/crucial` data dirs every 6 h, outside the backup window; read-only mounts and no network. [`.ai/modules/metryki/kod/docker-compose.yml`]
- `metryki-stan` (`stan.py`) `:8185`: one `GET /stan.json` with a fixed whitelist `PLIKI` of small state files that no module publishes yet (`zrzuty`, `zdrowie`), served only to `192.168.51.26` (the start panel's hoststats mirrors it every 60 s, `monitoring.state.mirrored` in the domain [wiring](../../domains/foundations/wiring.yaml)); `/zdrowie` for anyone. [`.ai/modules/metryki/kod/docker-compose.yml` `STAN_KLIENCI`; `.ai/modules/metryki/kod/README.md` table]
- Same `/stan.json`, key `modules` (HOM-1992): `stan.py` reads the files modules publish in `/opt/pub/<module>/` (read-only mount) and gives each expected one a status `ok`, `stale` (older than `max_age`, or no date), `missing` or `error` (older than 3 × `max_age`, `error` field, bad format), with age and rows. The expected list `PUBLISHED` is a block that `published.py --write` generates from `publish` and `tile` of every `module.yaml`; `test_stan.py` and, on every run, `check_isolation.py` fail when it differs. Rules: `.ai/okf-format.md` „Publishing”. [`.ai/modules/metryki/kod/stan.py`; `.ai/modules/metryki/kod/published.py`]
- `wud` `:8190` (read token): What's Up Docker checks CT 101 images for newer versions (cron `17 */6 * * *`) for the „Aplikacje” tile and updates nothing (Renovate does); CT 109 has its own WUD (stack `wud-krytyczne`). [`.ai/modules/metryki/kod/docker-compose.yml`]
- `beszel-agent` `:45876` for the Beszel hub in CT 109; accepts only the hub key (`beszel-agent.env`). [`.ai/modules/metryki/kod/docker-compose.yml`; `.ai/modules/metryki/kod/README.md` table]
- Docker API only through two read-only `docker-socket-proxy` containers (`POST: "0"`) without a port, on internal networks. The split is on purpose: the container that sees files has no network, the containers with a port do not see files. [`.ai/modules/metryki/kod/docker-compose.yml`; `.ai/modules/metryki/kod/README.md` „Kontenery”]
- Not in the manifest, never touched by a deploy: `wud.env`, `beszel-agent.env` (secrets), `rozmiary/`, `wud-store`, `beszel-agent-data`. [`.ai/modules/metryki/kod/manifest.json` description]

## Glossary
- stan: whitelisted CT 101 state JSON copied to CT 109 for tiles.
- stos: compose project label `com.docker.compose.project`.

## Do
- A new state file for a tile: add it to `PLIKI` in `stan.py` and `STAN_KATALOGI` in hoststats, PR, then deploy both stacks ([DEPLOY.md](@/deploy/DEPLOY.md)).
- A module that starts to publish: `publish` and `tile` in its `module.yaml`, `python3 .ai/modules/metryki/kod/published.py --write`, its folder in `/opt/pub`, then deploy this stack; Homepage needs no change.
- Tests: `python3 .ai/modules/metryki/kod/test_metryki.py`, `python3 .ai/modules/metryki/kod/test_stan.py`.

## Don't
- Never publish a `docker-socket-proxy` port; never serve `stan.json` to another address.
- Never give the file-reading container a network.

## Check
- `curl -s http://192.168.51.12:8180/zdrowie` → `stats_wiek_s` below 60; `python3 .ai/platform/services/smoke/kod/smoke.py metryki`.
