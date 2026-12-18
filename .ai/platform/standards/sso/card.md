---
type: Policy
description: Platform standard for login - one passkey identity provider (Pocket ID, OIDC), forward auth behind Caddy, access by group, a local emergency account per app.
domain: foundations
code_refs: [.ai/modules/pocket-id/kod/README.md]
docs: [.ai/modules/pocket-id/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-18T14:07:25Z}
stale_after: "2027-03-04"
---
# Standard: SSO

Platform standard (tier 0, [platform](../../card.md)). Hosts, ports, the list of protected apps and recovery commands stay in card [sso](../../../okf/sso.md); this card holds the rules. Sources in brackets.

## Facts
- One identity provider: Pocket ID, passkeys only (no passwords to leak), OIDC for apps; Caddy is the reverse proxy. [`.ai/modules/pocket-id/kod/README.md` „Rekomendacja”]
- Pocket ID is reached only at `https://lab.home:1411`: the passkey RP ID is `lab.home`, so an IP or `http://` cannot use passkeys. [card sso]
- Three ways an app joins: native OIDC, forward auth (oauth2-proxy behind the Caddy snippet `import sso`), or a header from the proxy. [`.ai/modules/pocket-id/kod/README.md` „Rekomendacja”; card sso]
- Access is decided by group, not email: groups `admin` (owner) and `rodzina`; logged in without a group = 403 „Brak dostępu”. Pocket ID always sends `email_verified=false`, so oauth2-proxy allows unverified email. [card sso]
- Every app keeps a local emergency account; its password is in the vault. [card sso; `.ai/modules/pocket-id/kod/README.md` „Ryzyka i zasady”]
- One gate is one target: the provider only in LAN and the tailnet, no open ports; updates via Renovate + WUD; its DB copy in the nightly vzdump. [`.ai/modules/pocket-id/kod/README.md` „Ryzyka i zasady”]
- Proxy headers are safe only when the app cannot be reached past the proxy: close its LAN port in the same PR. [`.ai/modules/pocket-id/kod/README.md` „Ryzyka i zasady”]
- Provider data is useless without its `.env` (encryption key); never rotate that key. [card sso; card [secrets](../secrets/card.md)]
- The provider stack is updated by hand, not by automatic rollout: its SQLite migrates on start and an app rollback does not undo that. [card sso]

## Do
- New OIDC client: owner only (the agent has no Pocket ID admin API key); ask with the callback URL; client id and secret go to the stack `.env` via `read -rs`. [card sso]
- An app that calls the provider needs the homelab CA (`SSL_CERT_DIR`, `NODE_EXTRA_CA_CERTS`). [card sso]

## Don't
- Never move Pocket ID to a name other than `lab.home`: every passkey would have to be re-created. [card sso]
- Never close a LAN port of a protected app before a week of working SSO. [card sso]
- No TinyAuth: it derives the cookie domain by dropping the first label (`home`). [card sso]

## Check
- `curl -s http://192.168.51.26:1411/healthz` and `curl -s http://192.168.51.26:4180/ping` (`OK`). [card sso]
