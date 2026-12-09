---
type: Module
description: Stack metryki in CT 101: per-container/per-stack exporter :8180, state mirror :8185 for CT 109, WUD :8190, beszel-agent.
service: metryki
domain: platform
code_refs: [.ai/modules/metryki/kod/**, .ai/cezar/services/metryki/events.yaml, .ai/cezar/services/metryki/invariants.yaml, .ai/cezar/services/metryki/agent.yaml]
docs: [.ai/modules/metryki/kod/README.md, docs/monitoring.md]
generated: {by: claude-code/homelab, at: 2026-12-09T19:31:50Z}
stale_after: "2027-02-18"
---
# Metryki (service card)
Module (tier 2, domain foundations): [modules/metryki](../../../modules/metryki/card.md).

Monitoring facts (metric names, disk kinds, store plan) stay in card [monitoring](../../../okf/monitoring.md); this card does not copy them. Read model „Obserwacja” (`docs/event-storming.md`): no domain events, so `events.yaml` lists only technical feeds, and `agent.yaml` is a maintenance profile, not a domain agent. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/metryki`, every port on `192.168.51.12` only (invariant `ports-on-host-ip`), every container with `mem_limit` (invariant `mem-limit-everywhere`).
- `metryki` (`eksporter.py`) `:8180`: `/metrics`, `/zdrowie`, `/zdrowie/<stack>?uslugi=` (Gatus and tiles probe non-HTTP or tailnet-only stacks through it).
- `metryki-stan` (`stan.py`) `:8185`: `GET /stan.json` only for `192.168.51.26`, files from the whitelist `PLIKI`; hoststats in [homepage](../homepage/card.md) mirrors it every 60 s. Dir `spliit` = `/opt/firefly/stan/paragony` (only `spliit.json`, Spliit tile, HOM-541). Dir `finanse` = `/opt/firefly/stan`: `eb-sync.json` (bank tiles) and `kredyty.json` (tab „Kredyty i pożyczki”, HOM-540). Dir `zrzuty` also has `lacze.json` (Lenovo NIC metrics from `straznik-lacza`, HOM-649).
- `wud` `:8190` (read token) watches CT 101 images for the „Aplikacje” tile; it never updates (Renovate does). CT 109 has its own [wud-krytyczne](../wud-krytyczne/card.md).
- `beszel-agent` `:45876` for the Beszel hub in CT 109 (CT 108/109/110 agents live in their own stacks, HOM-562); Docker only through `docker-socket-proxy` (no port).
- Not in the manifest: `wud.env`, `beszel-agent.env` (secrets), `rozmiary/`, `wud-store`, `beszel-agent-data`.

## Do
1. New state file for a tile: add it to `PLIKI` in `stan.py` and `STAN_KATALOGI` in hoststats, PR, `ssh pve-op app-deploy metryki`, then `app-deploy homepage`.
2. Tests: `python3 .ai/modules/metryki/kod/test_metryki.py`, `python3 .ai/modules/metryki/kod/test_stan.py`.

## Don't
- Never publish a `docker-socket-proxy` port; never serve `stan.json` to another address.

## Check
- `curl -s http://192.168.51.12:8180/zdrowie`; `python3 scripts/smoke/smoke.py metryki`.

## Glossary
- **stan**: whitelisted CT 101 state JSON copied to CT 109 for tiles.
- **stos**: compose project label `com.docker.compose.project`.
