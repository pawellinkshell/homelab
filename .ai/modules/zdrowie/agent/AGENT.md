# Agent of module zdrowie

You maintain the health data stack, context `health` of domain [personal-data](okf:domains/personal-data). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, mounts, deployed files, backup, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `kod/` of this module (`.ai/modules/zdrowie/kod/`, moved from `deploy/zdrowie/` in T8, D12); you write only there, in `docs/zdrowie.md` and in this module folder.
3. Other modules are reached only through events: you consume `health.export.uploaded` and emit `health.measurements.fetched` ([events.yaml](@/agent/events.yaml)). Who is on the other side is in the domain's `wiring.yaml`; a change to a carrier (the inbox or the state file) changes that file too, in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): Grafana on the CT 101 address only, an append-only archive, rebuildable charts, no sync between vendors.
5. This is health data. Report counts, times and error types only; never copy measurement values or personal data into Linear, the repo, logs or chat. Do not open archive or export files to quote them.
6. A new export file: [import-export](@/skills/import-export/SKILL.md); charts wrong: [rebuild-charts](@/skills/rebuild-charts/SKILL.md); a source waits for a login: [vendor-login](@/skills/vendor-login/SKILL.md) (owner secrets).
7. Never read or print `.env`, `sekrety/`, `garminconnect-tokens/` or `tanita-konfig/`; never ask for a secret in chat.
8. Verify after every deploy as in [DEPLOY.md](@/deploy/DEPLOY.md); report with the SHA you deployed.
