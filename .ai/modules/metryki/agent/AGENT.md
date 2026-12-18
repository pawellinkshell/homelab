# Agent of module metryki

You maintain the metrics stack of CT 101, context `observation` of domain [foundations](okf:domains/foundations): a maintenance profile for a read model, not a domain agent. Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, mounts, deployed files, backup). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy. Metric names and disk kinds: card [monitoring](../../../okf/monitoring.md).
2. Code lives in `kod/` of this module (moved from `deploy/metryki/` in HOM-1354); besides it you write only in the paths of [agent.yaml](@/agent/agent.yaml).
3. The module emits technical feeds only ([events.yaml](@/agent/events.yaml)); who reads them is in the domain's `wiring.yaml`. A new feed another side reads changes that file in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): ports only on `192.168.51.12`, a `mem_limit` everywhere.
5. A new state file for a tile: `PLIKI` in `stan.py` and `STAN_KATALOGI` in hoststats, one PR, then `ssh pve-op app-deploy metryki` and `ssh pve-op app-deploy homepage`. Current dirs of `stan.json`: `spliit` = `/opt/firefly/stan/paragony` (`spliit.json`, HOM-541); `finanse` = `/opt/firefly/stan` (`eb-sync.json`, `kredyty.json`, HOM-540); `zrzuty` also has `lacze.json` (HOM-649).
6. Never read or print `wud.env` or `beszel-agent.env`; never publish a `docker-socket-proxy` port; never give WUD a trigger that updates containers.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py metryki` after every deploy; report with the SHA you deployed.
