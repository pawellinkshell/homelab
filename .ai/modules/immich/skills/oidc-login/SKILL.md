---
name: oidc-login
description: Checks or restores the Pocket ID (OIDC) login of Immich under https://lab.home:2283 - CA certificate in the container, callback URLs, OAuth settings in the Immich admin UI, account linking by email; run when „Zaloguj przez Pocket ID” fails, shows an issuer certificate error, or creates an empty account.
---

# Procedure: Pocket ID login

Unit of work: the OAuth settings in the Immich database (admin UI, owner) and the CA mount of `immich-server` in `.ai/modules/immich/kod/docker-compose.yml`. Module card: [card.md](@/card.md); standard: [sso](okf:platform/standards/sso).

## When
- The Pocket ID button fails, the server log shows `UNABLE_TO_GET_ISSUER_CERT_LOCALLY`, or a login landed in a new, empty account. [`.ai/modules/immich/kod/README.md` „Logowanie przez Pocket ID”]

## Steps
1. Use the right address: OIDC works only under `https://lab.home:2283` (callbacks `/auth/login`, `/user-settings` are registered for it); on `http://192.168.51.12:2283` the button shows but fails, so log in with the password there. [README]
2. Certificate: `/opt/immich/homelab-ca/homelab-ca.crt` must exist (fetch: [DEPLOY.md](@/deploy/DEPLOY.md)); `NODE_EXTRA_CA_CERTS` points at it. Without it Immich cannot read the issuer `https://lab.home:1411`. [compose `immich-server`; README]
3. Settings (owner, Administration → Settings → Authentication → OAuth): issuer `https://lab.home:1411`, scope `openid email profile`, signing `RS256`, „Auto register” off, „Auto launch” off. The client secret lives only in the Immich database; never in the repo or `.env`. [README table]
4. Linking: the first login matches by `sub`, then by email, so the Pocket ID email of user `pawel` must equal the Immich admin email exactly. A mismatch with „Auto register” off fails cleanly. [README]
5. Changes to the Pocket ID client or the Immich settings are owner clicks: park them as a „Dla właściciela” ask.

## Check
- Log in at `https://lab.home:2283` with „Zaloguj przez Pocket ID” (owner); password login keeps working on both addresses. To disable OIDC: turn OAuth off in the admin UI.
