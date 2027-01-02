---
type: Module
title: SSO (Pocket ID + oauth2-proxy)
description: One login for LAN services - Pocket ID passkeys (OIDC) and oauth2-proxy forward auth behind Caddy in CT 107.
domain: foundations
code_refs: [.ai/modules/pocket-id/kod/**, .ai/modules/filebrowser/kod/docker-compose.yml]
docs: [.ai/modules/pocket-id/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T02:45:35Z}
stale_after: "2027-02-18"
---
# SSO: Pocket ID and forward auth
Platform standard (tier 0): [platform/standards/sso](../platform/standards/sso/card.md).

## Facts
- Pocket ID (HOM-231): stack `pocket-id` in CT 109 `krytyczne` `/opt/pocket-id` (moved from CT 101, HOM-370), only at `https://lab.home:1411` (passkey RP ID is `lab.home`, no port; IP or `http://` cannot use passkeys). LAN port `192.168.51.26:1411` is for Caddy and `/healthz` only. Owner account `pawel`; the household member's (`domownik` here, not the login name) account exists, without a passkey yet.
- Data `/opt/pocket-id/data` (SQLite, WAL) + `.env` (`POCKET_ID_ENCRYPTION_KEY`, `SSO_CLIENT_ID`, `SSO_CLIENT_SECRET`, `SSO_COOKIE_SECRET`); backup = nightly vzdump of CT 109 ([backup](backup.md)); `data/` is useless without its `.env`.
- Forward auth (HOM-232, live since HOM-317, 2026-11-19): oauth2-proxy in the same stack, compose profile `sso` (`COMPOSE_PROFILES=sso` in `.env`), `192.168.51.26:4180`; callback and test page `https://lab.home:4180`; `/ping` = `OK` (Gatus, tile, smoke `/zdrowie/sso` in bramka). Caddy side (snippet `(sso)`, groups, `X-Auth-Request-Redirect`): card [lab-https](../platform/services/lab/agent/card.md).
- Behind `import sso`: Spliit 8120, wizjer 1984, panel Dom 3001 (`admin,rodzina`), Wiedza 8175 (`admin`), Immich Power Tools 8001 (`admin`, then the Immich account). Admin Homepage :3000 stays HTTP without SSO (HOM-337).
- Updates (HOM-420): stack `pocket-id` is in pve-op `[apps]` but deliberately not in renowacja `AUTO` (`RECZNE`): SQLite migrates on start, app-rollback does not undo it, and Pocket ID down = no login behind `import sso`. Owner merges the Renovate PR; the agent deploys at night (CT 109) with `wdroz.py pocket-id`, then a passkey login; drift lists it until deployed.
- Groups in Pocket ID: `admin` (owner), `rodzina` (`domownik`). Logged in without a group = 403 „Brak dostępu”.
- Pocket ID always sends `email_verified=false` → oauth2-proxy needs `OAUTH2_PROXY_INSECURE_OIDC_ALLOW_UNVERIFIED_EMAIL` (PR #430); access is decided by group, not email.
- OIDC in apps: FileBrowser prepared in the repo, not deployed (deployment belongs to HOM-319; callback `https://lab.home:8090/api/auth/oidc/callback`), Immich (HOM-321); Paperless, Jellyfin, PVE/PBS later. Every app keeps a local emergency account (password in the vault).
- Direct ports of apps behind `import sso` are closed to the LAN (HOM-1940; class C, deployed at night by pve-op components `docker` and `krytyczne`, HOM-2248): CT 101 `porty-sso.service` (8120, 1984, 8175, 8001: from `.24`, `.25`, `.26`), CT 109 `panel-3001.service` (from `.24`, `.25`, `.12`) and `panel-3000.service`. The Tailscale sidecar `rozliczenia` stays on purpose (the partner has no passkey). A new `import sso` app needs a rule (`test_porty_sso.py`).

## Do
- New OIDC client: owner only (agent has no Pocket ID admin API key); ask with the callback URL; client id/secret go to the stack `.env` via `read -rs`.
- App needs the homelab CA to reach `lab.home:1411` (`SSL_CERT_DIR`, `NODE_EXTRA_CA_CERTS`); fetch `http://lab.home/homelab-ca.crt` and compare the fingerprint with HOM-230 ([lab-https](../platform/services/lab/agent/card.md)).
- Recovery without any passkey: `docker compose exec pocket-id /app/pocket-id one-time-access-token pawel` in `/opt/pocket-id` (link valid 1 h).

## Don't
- Never move Pocket ID to another name than `lab.home`: every passkey would have to be re-created.
- Never remove a port rule without the owner; never publish a new app behind `import sso` without one.
- No TinyAuth: it derives the cookie domain by dropping the first label (`home`).

## Check
- `curl -s http://192.168.51.26:1411/healthz` and `curl -s http://192.168.51.26:4180/ping`
- `ssh krytyczne 'cd /opt/pocket-id && docker compose ps'`
