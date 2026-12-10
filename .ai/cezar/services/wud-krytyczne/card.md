---
type: Module
description: What's Up Docker for CT 109: read-only image check for the Aplikacje tile, API :8190 behind a read token.
service: wud-krytyczne
domain: platform
code_refs: [.ai/modules/wud-krytyczne/kod/**, .ai/cezar/services/wud-krytyczne/events.yaml, .ai/cezar/services/wud-krytyczne/invariants.yaml, .ai/cezar/services/wud-krytyczne/agent.yaml]
docs: [.ai/modules/wud-krytyczne/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-10T08:45:00Z}
stale_after: "2027-02-18"
---
# WUD in CT 109 (service card)
Module (tier 2, domain foundations): [modules/wud-krytyczne](../../../modules/wud-krytyczne/card.md).
Platform service (tier 0): [platform/services/updates](../../../platform/services/updates/card.md).

Context „Aktualizacje” (`updates`) of domain platform. Shared update facts stay in card [updates](../../../okf/updates.md); this card does not copy them. Read model „Obserwacja” (`docs/event-storming.md`): no domain events, so `events.yaml` lists only technical feeds, and `agent.yaml` is a maintenance profile, not a domain agent. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 109 `/opt/wud-krytyczne` (`ssh pve-op app-deploy wud-krytyczne`): `wud-krytyczne` (192 MB) + read-only `docker-socket-proxy` (`CONTAINERS`, `IMAGES`, `INFO`, no POST, no port, 64 MB).
- API `http://192.168.51.26:8190/api/containers`, token scope `read`; port open in the LAN (unprivileged CT has no iptables), firewall is HOM-49 work.
- Consumer: hoststats `WUD_KRYTYCZNE_URL` + `HOSTSTATS_WUD_KRYTYCZNE_TOKEN` in `/opt/homepage/.env` ([homepage](../homepage/card.md)); rows of CT 109 stacks in „Aplikacje”.
- No triggers: Renovate updates the images; CT 101 images are watched by `wud` in [metryki](../metryki/card.md).
- `wud.env` (secrets, 600) and `wud-store` (self-rebuilding) are not in the manifest; CT 109 in nightly vzdump.

## Do
1. Change: PR, `ssh pve-op app-diff wud-krytyczne`, `python3 scripts/smoke/wdroz.py wud-krytyczne`.

## Don't
- Never add an update trigger; never publish the proxy.

## Check
- Tile „Aplikacje” lists the CT 109 stacks; `python3 scripts/smoke/smoke.py wud-krytyczne`.

## Glossary
- **WUD**: What's Up Docker, compares running image tags with the registry.
