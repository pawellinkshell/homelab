---
name: webmail-password
description: Sets or changes the view-only webmail login and password through the owner script webmail-haslo (ARGON2ID hash from doveadm pw into webmail/sekrety/webmail.passwd) and approves the tailnet node poczta; run when the owner cannot log in to the webmail at :8110, wants a new password or login, or the tailnet address stops answering.
---

# Procedure: webmail password

Unit of work: `.ai/modules/poczta/kod/webmail-haslo` (in CT 101 as `/opt/poczta/webmail-haslo`, mode 755, outside the manifest: a deploy never installs or runs it). Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker).

## When
- The owner cannot log in at `http://192.168.51.12:8110` or wants another password or login.
- `https://poczta.tail5ef6d5.ts.net` does not answer after a new node or an expired key.

## Steps
1. The agent never asks for, prints or stores the password. Owner step (park as „Dla właściciela” in Linear): in CT 101 `/opt/poczta/webmail-haslo` (login `poczta`) or `/opt/poczta/webmail-haslo <login>`; it asks twice with `read -rs`, needs at least 12 characters and passes the password to `doveadm pw -s ARGON2ID` on stdin. [`webmail-haslo` header]
2. The file holds one line per login and is replaced, not appended; Dovecot reads it at every login, so no restart. Run as root it also gives `webmail/sekrety` and `/mnt/crucial/poczta-indeks` to uid 1000. [`webmail-haslo`]
3. A changed script reaches CT 101 only by a copy by hand (`.ai/modules/poczta/kod/README.md` „Wdrożenie”), never through `app-deploy`. [`.ai/modules/poczta/kod/manifest.json` description]
4. Tailnet: owner reads the login link with `docker logs poczta-tailscale 2>&1 | grep -o 'https://login.tailscale.com/[^ ]*' | tail -1`, approves node `poczta` and disables its key expiry. [`.ai/modules/poczta/kod/README.md` step 9]

## Check
- Login at `:8110` works; the smoke `python3 .ai/platform/services/smoke/kod/smoke.py poczta` passes (webmail, IMAP).
- Never copy `webmail.passwd`, the hash or the login link into Linear or a PR.
