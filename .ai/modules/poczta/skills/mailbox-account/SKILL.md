---
name: mailbox-account
description: Sets up, repairs or adds a private mailbox of the mail archive - owner runs poczta-konfiguruj (konfiguruj.sh) for logins and passwords, the Microsoft device-code login (poczta.py login), and a new account in mbsyncrc, poczta.py, dovecot.conf and the tile; run when a tile account row shows ⚪ or ❌ (wrong password, invalid_grant), or the owner wants another private mailbox.
---

# Procedure: mailbox accounts

Unit of work: `.ai/modules/poczta/kod/konfiguruj.sh` (in CT 101 as root-owned `/usr/local/sbin/poczta-konfiguruj`, outside the manifest) and `.ai/modules/poczta/kod/poczta.py` (`ACCOUNTS`, commands `login`, `status`) with `.ai/modules/poczta/kod/mbsyncrc`. Module card: [card.md](@/card.md); detail facts: [mail](../../../../okf/mail.md); host: [CT 101](okf:infra/compute/docker).

## When
- A tile account row shows ⚪ (no password or token), ❌ (mbsync or Microsoft error, e.g. `invalid_grant` after a password change) or ⚠️ (no sync for 2 h). [`.ai/modules/poczta/kod/README.md` „Kafelek”]
- The owner wants another private mailbox. Never a work mailbox (HOM-122).

## Steps
1. State without secrets: `docker compose -f /opt/poczta/docker-compose.yml run --rm poczta status` or `docker logs poczta`. [`poczta.py` docstring]
2. Passwords and logins are owner steps only (park as „Dla właściciela” in Linear): Proxmox shell, `pct enter 101`, `/usr/local/sbin/poczta-konfiguruj`; it reads every value with `read -rs`, Enter keeps the old one, and offers the Microsoft login at the end. The agent never asks for, reads or prints a password, `.env` or `sekrety/`. [`konfiguruj.sh` header; `.ai/modules/poczta/kod/README.md` „Kroki właściciela”]
3. Outlook or Hotmail token (`invalid_grant`): owner runs `cd /opt/poczta && docker compose run --rm poczta login <outlook|hotmail>` and confirms the device code on the right account (private window for the second one). [`.ai/modules/poczta/kod/README.md` step 4]
4. After a fix: `docker restart poczta` skips the error back-off (up to 6 h). [`.ai/modules/poczta/kod/README.md` step 5]
5. New account in one PR: `IMAPAccount`/`IMAPStore`/`MaildirStore`/`Channel` block in `mbsyncrc` with the same read-only flags (`Sync PullNew PullFlags`, `Remove None`, `Expunge None`); `ACCOUNTS` in `poczta.py` (`haslo` or `oauth`); login in `.env.example`; `namespace` block in `dovecot.conf`; `MAIL_ACCOUNTS` in hoststats and the tile row; docs. The Homepage part is outside this module's write paths: name it in the PR, owner or its own task. [`.ai/modules/poczta/kod/README.md` „Jak dodać konto”; [agent.yaml](@/agent/agent.yaml)]
6. A change to `konfiguruj.sh` reaches the host only by the owner's copy as root (`pct push … /usr/local/sbin/poczta-konfiguruj`); `app-deploy` never installs it. [`.ai/modules/poczta/kod/README.md` „Wdrożenie”; `konfiguruj.sh` header]

## Check
- `python3 .ai/modules/poczta/kod/test_poczta.py`, `python3 .ai/modules/poczta/kod/test_konfiguruj.py` (fake `docker`).
- Within 5 min the tile shows 🔄 (first sync) or ✅ with a message count for the account.
