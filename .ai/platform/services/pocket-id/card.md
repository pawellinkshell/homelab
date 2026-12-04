---
type: Module
description: Platform service Pocket ID - the one passkey identity provider (OIDC) plus oauth2-proxy forward auth, stack pocket-id in CT 109.
domain: foundations
code_refs: [deploy/pocket-id/**]
docs: [deploy/pocket-id/README.md, docs/logowanie.md]
generated: {by: claude-code/homelab, at: 2026-12-04T19:00:00Z}
stale_after: "2027-03-04"
---
# Service: Pocket ID

Shared platform service (tier 0, [platform](../../card.md)) behind the [sso](../../standards/sso/card.md) standard. Runs on [krytyczne](okf:infra/compute/krytyczne) (CT 109). Groups, OIDC clients and which apps sit behind forward auth stay in card [sso](../../../okf/sso.md); agent folder [pocket-id](../../../cezar/services/pocket-id/card.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `pocket-id` in CT 109 `/opt/pocket-id`: container `pocket-id` on `192.168.51.26:1411` and `oauth2-proxy` on `:4180` (compose profile `sso`, `COMPOSE_PROFILES=sso` in `.env`); ports only on the host IP. [`deploy/pocket-id/manifest.json`; `deploy/pocket-id/README.md` table]
- People reach it only at `https://lab.home:1411` through Caddy (passkey RP ID `lab.home`); the LAN port is for Caddy and `/healthz`. [`deploy/pocket-id/README.md` table; card sso]
- Passkeys only, no passwords; apps join through OIDC or forward auth (Caddy snippet `import sso <groups>` asks oauth2-proxy). [`deploy/pocket-id/README.md`; standard sso]
- oauth2-proxy keeps no state: session = encrypted cookie `_lab_sso` for `lab.home`, valid on every port; `/ping` = `OK` feeds Gatus, the tile and smoke `/zdrowie/sso`. [`deploy/pocket-id/README.md` „Jedno logowanie”; agent folder pocket-id]
- `pocket-id` runs as `1000:1000`, `oauth2-proxy` as `65532:65532` with a read-only root filesystem; both with `cap_drop: ALL` and `no-new-privileges`; images pinned by digest. [`deploy/pocket-id/docker-compose.yml`]
- Secrets: `.env` (600) holds `POCKET_ID_ENCRYPTION_KEY` and `SSO_*`; `data/` (SQLite, uploads) is useless without that key; both are outside the manifest and in the CT 109 nightly vzdump together. [`deploy/pocket-id/manifest.json` description; `deploy/pocket-id/README.md` table]
- Recovery without any passkey: a one-time login link from the container CLI, valid 1 hour; there are no printable recovery codes. [`deploy/pocket-id/README.md` „Nowe urządzenie, zgubione urządzenie, odzyskanie”]
- Failure of either container: every app behind `import sso` stops opening (502 or a login loop). [`deploy/pocket-id/README.md` „Awaria Pocket ID albo oauth2-proxy”]

## Do
- Read the [sso](../../standards/sso/card.md) standard before adding an app to the login; the OIDC client is created by the owner.
- Any change of the stack: only as described in [DEPLOY.md](deploy/DEPLOY.md).

## Don't
- Never use it at an IP or `http://` address; never rename `lab.home` (every passkey would have to be re-created). [card sso]
- Never read `.env` or `data/`; never rotate `POCKET_ID_ENCRYPTION_KEY`. [standard secrets]

## Check
- `curl -s -o /dev/null -w '%{http_code}' http://192.168.51.26:1411/healthz` → 204; `curl -s http://192.168.51.26:4180/ping` → `OK`.
