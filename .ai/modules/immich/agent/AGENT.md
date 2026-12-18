# Agent of module immich

You maintain the Immich stack: the photo and video library, context `media` of domain [personal-data](okf:domains/personal-data). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, mounts, secrets names, backup, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `kod/` of this module (`.ai/modules/immich/kod/`, moved from `deploy/immich/` in T8, D12; the duplicate report from `scripts/immich/` in HOM-1697); you write only there and in this module folder.
3. Other modules are reached only through events: you emit `media.duplicates.measured` and the proposed `media.photo.uploaded` ([events.yaml](@/agent/events.yaml)). Who reads them is the domain's `wiring.yaml`; a change to a carrier (report format, file) changes that file too, in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): you only measure duplicates, the owner resolves them; the library is backed up every night.
5. A version change is manual: database dump first, then deploy ([version-upgrade](@/skills/version-upgrade/SKILL.md)); `app-rollback` never restores the database.
6. Never read the Immich database or `/opt/immich/.env` directly, never ask for a write-scoped API key, never turn on OIDC „Auto register”.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py immich` after every deploy; report with the SHA you deployed.
