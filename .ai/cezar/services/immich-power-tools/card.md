---
type: Module
description: Immich Power Tools in CT 101 (.ai/modules/immich-power-tools/kod): owner-only helper web app on :8001, no agent use.
service: immich-power-tools
domain: personal-data
code_refs: [.ai/modules/immich-power-tools/kod/**, .ai/cezar/services/immich-power-tools/events.yaml, .ai/cezar/services/immich-power-tools/invariants.yaml, .ai/cezar/services/immich-power-tools/agent.yaml]
docs: [docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-12-09T12:10:00Z}
stale_after: "2027-02-18"
---
# Immich Power Tools (service card)

Moved: module [immich-power-tools](okf:modules/immich-power-tools) (HOM-867 T6.5) now holds the contract, events, agent and deploy; this folder stays until T7.

Context „Media” (`media`) of domain personal-data, a helper of [immich](../immich/card.md). Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/immich-power-tools`, `http://192.168.51.12:8001`; one container `power-tools` (port 8001 → 3000 on all CT addresses, joins network `immich_default`); settings from `/opt/immich/.env` plus `power-tools.env` (names in `power-tools.env.example`); state in the named volume `data`.
- In pve-op `[apps]` with `manifest.json` (HOM-417): `ssh pve-op app-deploy immich-power-tools` installs `docker-compose.yml`; `power-tools.env` stays by hand. `/opt/immich-power-tools` was made by root, so the first app-deploy waits for the owner's `chown` to uid 1000 (pve-op refuses a root-owned stack directory). `/opt/immich-power-tools` is in vzdump CT 101.
- It logs in with the user's own Immich account; its proxy returns 500 without a browser session, so agents cannot use it as an API.
- It emits nothing we read; all changes it makes land in the Immich library.

## Do
1. Image bump: Renovate PR (class B), then `ssh pve-op app-diff immich-power-tools` and `ssh pve-op app-deploy immich-power-tools`.

## Don't
- Never use Power Tools as an agent API or change the Immich library through it.

## Check
- `curl -s -o /dev/null -w '%{http_code}' http://192.168.51.12:8001/` (200 = page served).

## Glossary
- **Power Tools**: third-party web UI for bulk Immich work (people, albums, missing locations) in the owner's browser.
