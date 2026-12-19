---
name: oidc-client
description: Sets or rotates the Pocket ID OIDC client of FileBrowser in /opt/filebrowser/.env and checks the homelab CA file; run when the login button of Pocket ID on https://lab.home:8090 returns an error, when the client secret is rotated, or after rebuilding the stack without .env or homelab-ca.crt.
---

# Procedure: Pocket ID client

Unit of work: `/opt/filebrowser/.env` (`FILEBROWSER_OIDC_CLIENT_ID`, `FILEBROWSER_OIDC_CLIENT_SECRET`) and `/opt/filebrowser/homelab-ca.crt`, both outside the manifest. Module card: [card.md](@/card.md); standards: [sso](okf:platform/standards/sso), [secrets](okf:platform/standards/secrets).

## When
- OIDC login fails while the password login works. Under `http://192.168.51.12:8090` it always fails: the callback exists only under `lab.home`. [README „Logowanie przez Pocket ID (HOM-231)”]

## Steps
1. Look first: `ssh docker "docker logs filebrowser 2>&1 | grep -i 'auth methods\|oidc'"` (CT 103). [README]
2. CA file: it must be a file, not a directory; if missing, `ssh docker 'cd /opt/filebrowser && curl -s http://lab.home/homelab-ca.crt > homelab-ca.crt'`. [README; compose `volumes`]
3. Client or secret: owner step, park it as a „Dla właściciela” ask. In Pocket ID *OIDC Clients* the client `FileBrowser`, callback `https://lab.home:8090/api/auth/oidc/callback`, PKCE off; for a rotation a new client secret. [README; `.ai/platform/services/vaultwarden/kod/README.md`]
4. Owner, on `pve` as root: `pct enter 101`, then
   `cd /opt/filebrowser && read -rp "Client ID: " I && read -rs -p "Client secret: " S && echo && (umask 077 && printf 'FILEBROWSER_OIDC_CLIENT_ID=%s\nFILEBROWSER_OIDC_CLIENT_SECRET=%s\n' "$I" "$S" > .env) && unset I S && chown claude:claude .env && chmod 600 .env && docker compose up -d`
   `.env` holds only these two names, so overwriting it is safe. [`.ai/modules/filebrowser/kod/.env.example`; README]
5. Never read `.env` back, never turn off TLS verification (`disableVerifyTLS` stays `false`) and never drop the password method. [`.ai/modules/filebrowser/kod/data/config.yaml`; [invariants.yaml](@/agent/invariants.yaml)]

## Check
- The owner signs in with the Pocket ID button on `https://lab.home:8090`; members of group `filebrowser_admin` see the admin settings.
- `python3 .ai/platform/services/smoke/kod/smoke.py filebrowser`.
