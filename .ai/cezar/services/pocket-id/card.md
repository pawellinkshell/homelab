---
type: Module
description: Pocket ID (passkeys, OIDC) and oauth2-proxy forward auth in CT 109, behind lab.home:1411 and :4180.
service: pocket-id
domain: foundations
code_refs: [.ai/modules/pocket-id/kod/**, .ai/cezar/services/pocket-id/events.yaml, .ai/cezar/services/pocket-id/invariants.yaml, .ai/cezar/services/pocket-id/agent.yaml]
docs: [.ai/modules/pocket-id/kod/README.md, docs/logowanie.md]
generated: {by: claude-code/homelab, at: 2026-12-09T19:57:48Z}
stale_after: "2027-02-18"
---
# Pocket ID (service card)
Module (tier 2, domain foundations): [modules/pocket-id](../../../modules/pocket-id/card.md).

Context „Tożsamość i sekrety” (`identity`) of domain foundations. Groups, OIDC apps and open ports stay in card [sso](../../../okf/sso.md); the Caddy side is [lab](../lab/card.md). Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 109 `/opt/pocket-id` (`ssh pve-op app-deploy pocket-id`): `pocket-id` `192.168.51.26:1411` and `oauth2-proxy` `:4180` (compose profile `sso`, `COMPOSE_PROFILES=sso` in `.env`); ports only on `.26` (invariant `ports-on-host-ip`).
- Users reach it only at `https://lab.home:1411` (RP ID `lab.home`); the LAN port is for Caddy and `/healthz` (204).
- `.env` holds `POCKET_ID_ENCRYPTION_KEY` and `SSO_*`; `data/` (SQLite) is useless without it; both outside the manifest; CT 109 nightly vzdump.
- Updates: Renovate + WUD track both images, but the stack is not in renowacja `AUTO` (`RECZNE`, HOM-420): Pocket ID migrates SQLite on start and app-rollback restores only compose files. Owner merges the Renovate PR, agent deploys at night (`wdroz.py pocket-id`).
- oauth2-proxy is stateless (cookie `_lab_sso` on `lab.home`); `/ping` = `OK` for Gatus, tile and smoke `/zdrowie/sso`.

## Do
1. Change: PR, `ssh pve-op app-diff pocket-id`, `python3 scripts/smoke/wdroz.py pocket-id` outside 01:55–05:00.

## Don't
- Never use it at an IP or `http://` address; never read `.env` or `data/`.

## Check
- `curl -s -o /dev/null -w '%{http_code}' http://192.168.51.26:1411/healthz` → 204; `curl -s http://192.168.51.26:4180/ping` → `OK`.

## Glossary
- **RP ID**: WebAuthn relying party id, here `lab.home` (no port).
- **forward auth**: Caddy asks oauth2-proxy before proxying a request.
