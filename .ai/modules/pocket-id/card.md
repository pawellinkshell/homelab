---
type: Module
description: Module pocket-id - the one passkey identity provider (OIDC) plus oauth2-proxy forward auth, context identity of foundations; stack pocket-id in CT 109, deployed by hand.
code_refs: [.ai/modules/pocket-id/kod/**]
docs: [.ai/modules/pocket-id/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-25T14:42:52Z}
stale_after: "2027-03-04"
---
# Module: pocket-id

Tier 2 module of domain [foundations](okf:domains/foundations) (context `identity`): the login of every app, behind the [sso](okf:platform/standards/sso) standard. Host: CT 109 [krytyczne](okf:infra/compute/krytyczne). Groups, OIDC clients and which apps sit behind forward auth stay in card [sso](../../okf/sso.md); the Caddy side is [lab](okf:platform/services/lab/agent). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `pocket-id` in CT 109 `/opt/pocket-id`: container `pocket-id` on `192.168.51.26:1411` and `oauth2-proxy` on `:4180` (compose profile `sso`, `COMPOSE_PROFILES=sso` in `.env`); ports only on the host IP (invariant `ports-on-host-ip`). [`.ai/modules/pocket-id/kod/manifest.json`; `.ai/modules/pocket-id/kod/README.md` table]
- People reach it only at `https://lab.home:1411` through Caddy (passkey RP ID `lab.home`); the LAN port is for Caddy and `/healthz` (204). [`.ai/modules/pocket-id/kod/README.md` table; card sso]
- Passkeys only, no passwords; apps join through OIDC or forward auth (Caddy snippet `import sso <groups>` asks oauth2-proxy). [`.ai/modules/pocket-id/kod/README.md`; standard sso]
- oauth2-proxy keeps no state: session = encrypted cookie `_lab_sso` for `lab.home`, valid on every port; `/ping` = `OK` feeds Gatus, the tile and smoke `/zdrowie/sso`. [`.ai/modules/pocket-id/kod/README.md` „Jedno logowanie”]
- `pocket-id` runs as `1000:1000`, `oauth2-proxy` as `65532:65532` with a read-only root filesystem; both with `cap_drop: ALL` and `no-new-privileges`; images pinned by digest. [`.ai/modules/pocket-id/kod/docker-compose.yml`]
- Secrets: `.env` (600) holds `POCKET_ID_ENCRYPTION_KEY` and `SSO_*`; `data/` (SQLite, uploads) is useless without that key; both are outside the manifest and in the CT 109 nightly vzdump together. [`.ai/modules/pocket-id/kod/manifest.json` description; `.ai/modules/pocket-id/kod/README.md` table]
- Updates: Renovate + WUD track both images, but the stack is not in renowacja `AUTO` (`RECZNE`, HOM-420): Pocket ID migrates SQLite on start and app-rollback restores only compose files; the owner merges the Renovate PR, the agent deploys at night. [`.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`; `.ai/platform/services/smoke/kod/README.md` „Faza 4”]
- Recovery without any passkey: a one-time login link from the container CLI, valid 1 hour; there are no printable recovery codes. [`.ai/modules/pocket-id/kod/README.md` „Nowe urządzenie, zgubione urządzenie, odzyskanie”]
- Failure of either container: every app behind `import sso` stops opening (502 or a login loop). [`.ai/modules/pocket-id/kod/README.md` „Awaria Pocket ID albo oauth2-proxy”]

## Glossary
- RP ID: WebAuthn relying party id, here `lab.home` (no port).
- forward auth: Caddy asks oauth2-proxy before proxying a request.

## Do
- Read the [sso](okf:platform/standards/sso) standard before adding an app to the login; the OIDC client is created by the owner.
- Any change of the stack: only as described in [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never use it at an IP or `http://` address; never rename `lab.home` (every passkey would have to be re-created).
- Never read `.env` or `data/`; never rotate `POCKET_ID_ENCRYPTION_KEY`. Standard: [secrets](okf:platform/standards/secrets).

## Check
- `curl -s -o /dev/null -w '%{http_code}' http://192.168.51.26:1411/healthz` → 204; `curl -s http://192.168.51.26:4180/ping` → `OK`.
