---
type: Module
description: Module wud-krytyczne - What's Up Docker for CT 109, read-only image check for the Aplikacje tile, context observation of foundations; stack wud-krytyczne, deployed after every merge.
code_refs: [.ai/modules/wud-krytyczne/kod/**]
docs: [.ai/modules/wud-krytyczne/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T10:30:00Z}
stale_after: "2027-03-10"
---
# Module: wud-krytyczne

Tier 2 module of domain [foundations](okf:domains/foundations) (context `observation`, coordinator's choice 2026-12-09, HOM-1116): a read model of the CT 109 images, no domain events and a maintenance agent, not a domain agent. Image updates: card [updates](../../okf/updates.md); the rule: standard [updates](okf:platform/standards/updates). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); runner contract: [module.yaml](@/module.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- CT 109 `/opt/wud-krytyczne`: one container `wud-krytyczne` (192 MB, cron `47 */6 * * *`). It reads Docker through `docker-socket-proxy:2375` in the network of the need `odczyt-obrazow` (read-only: `CONTAINERS`, `IMAGES`, `INFO`, HOM-2144); the wiring adds that external network, which must exist before a deploy. [`.ai/modules/wud-krytyczne/kod/docker-compose.yml`; `module.yaml`; `.ai/domains/_spiecie/wud-krytyczne/docker-compose.override.yml`]
- API `http://192.168.51.26:8190/api/containers`, token scope `read`; port open in the LAN (unprivileged CT has no iptables), firewall is HOM-49 work. Reader: hoststats (`WUD_KRYTYCZNE_URL` + `HOSTSTATS_WUD_KRYTYCZNE_TOKEN` in `/opt/homepage/.env`), rows of the CT 109 stacks in „Aplikacje”; who consumes `updates.image.found` is in the domain's `wiring.yaml`. [`.ai/modules/wud-krytyczne/kod/README.md`]
- No triggers: Renovate updates the images; CT 101 images are watched by another WUD. [`.ai/modules/wud-krytyczne/kod/docker-compose.yml`]
- Runner contract `module.yaml` (HOM-1374, the T5 migration wud-krytyczne missed): smoke `kontenery` = `wud_krytyczne_kontenery` in `.ai/platform/services/smoke/kod/smoke.py` (containers of the stack over `ssh krytyczne`, because kind `containers` reaches CT 101 only), no browser page (API behind a token), deploy mode `auto`, hoststats row name „WUD (CT 109)”. [`module.yaml`; `.ai/platform/services/smoke/kod/moduly.json`; hoststats `wspolne.py` of the start panel]
- Renovate (HOM-1217): its compose is in the automerge/Jev rule of `renovate.json`, so Jev reads the release notes, merge-guard merges and renowacja deploys a compose-only update with smoke and rollback (`AUTO`); WUD keeps no database to migrate (`wud-store` rebuilds itself), so `app-rollback` undoes a bad version. [`renovate.json`; `.ai/platform/services/smoke/kod/renowacja.py` `tryb`]
- `wud.env` (secrets, 600) and `wud-store` (self-rebuilding) are not in the manifest; CT 109 in nightly vzdump. [`.ai/modules/wud-krytyczne/kod/manifest.json`]

## Do
- A change: PR, then the steps in [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never add an update trigger; never mount the Docker socket here.

## Check
- Tile „Aplikacje” lists the CT 109 stacks; `python3 .ai/platform/services/smoke/kod/smoke.py wud-krytyczne`.

## Glossary
- **WUD**: What's Up Docker, compares running image tags with the registry.
