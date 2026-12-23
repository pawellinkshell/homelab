# Agent of module spliit

You maintain the Spliit stack: shared-cost settlement with the partner, context `finance` of domain [papers-and-money](okf:domains/papers-and-money). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, ports, tiles, backup, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `kod/` of this module (`.ai/modules/spliit/kod/`, moved from `deploy/spliit/` in T8, D12); you write only there and in this module folder.
3. Other modules are reached only through events: you consume `finance.expense.shared` and emit `finance.settlement.computed` ([events.yaml](@/agent/events.yaml)). Who sends or reads them is the domain's `wiring.yaml`; a change to an event's carrier (tRPC call, photo folder, URL) changes that file too, in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): only `nakladka` publishes a port, default currency PLN, no S3 upload, no Funnel.
5. A group id is a secret: never in the repo, Linear, a PR or a log you paste. Never read or print `/opt/spliit/.env`.
6. Spliit migrates its database on start; every new image is deployed by `wdroz.py spliit` after the owner's yes (`deploy.mode: manual`, HOM-1990): it dumps first and never rolls back after a migration.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py spliit` after every deploy; report with the SHA you deployed.
