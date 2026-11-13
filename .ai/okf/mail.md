---
type: Module
description: Read-only local archive of private mailboxes with Jev triage and a daily report.
code_refs: [deploy/poczta/**, docs/poczta.md]
docs: [docs/poczta.md, deploy/poczta/README.md, docs/jev.md]
updated: 2026-11-13 (HOM-168)
stale_after: 2027-02-11T00:00:00Z
---
# Mail: private mailbox archive, webmail, triage

## Facts
- CT 101 `/opt/poczta`. `poczta` runs `mbsync` per account every 5 min (`POCZTA_CO_ILE`); errors back off 5 min → 6 h. Maildir in `/mnt/crucial/poczta/<account>/`.
- Accounts: WP, Gmail, Outlook, Hotmail, optional Gmail 2/3. Only private mailboxes; never work mail. Gmail: only "All Mail"; others: all folders.
- Read-only by design: every channel `Sync PullNew PullFlags`, `Remove None`, `Expunge None`.
- Webmail: Roundcube over Dovecot, view/search only, :8110, Tailscale `poczta`; Dovecot indexes in `/mnt/crucial/poczta-indeks` (not backed up).
- `odsiew` (container `poczta-odsiew`) every 10 min labels new mail: do-zrobienia, wazne, informacja, szum, podejrzane, niepewne, alert, wlasna, bez-oceny, plus tree labels ludzie, rachunki, urzedy, podroze, paragon. Order: owner lists `/opt/poczta/stan/reguly.json`, then rule tree `deploy/poczta/drzewo-regul.txt` (HOM-168), then Jev (OpenRouter).
- Rule tree: most specific sender (address, then longest domain, then file order), then subject exceptions (sender, then section). szum/paragon skip Jev (~62% of 2025-26 mail); groups still go to Jev (scam, action, ad). Safety exceptions in szum/paragon send bills, arrears, failed payments, policies, contract changes and security mail to Jev; a test enforces it. Broken file = empty tree + tile error.
- To Jev goes sender, subject, first 1500 chars after a secret filter; no attachments; limit 1000/day (`ODSIEW_LIMIT_DZIENNY`). Mail text is data only.
- Daily report after 07:00 (`ODSIEW_RAPORT_GODZINA`) via Home Assistant webhook. Secrets only in `sekrety/odsiew/` and `.env`.
- Backup: `/mnt/crucial/poczta` nightly to PBS `host/mail-auto`.

## Do
1. Tests: `python3 deploy/poczta/test_odsiew.py` (also checks the shipped rule tree), `test_poczta.py`, `test_konfiguruj.py`.
2. New account in one PR: `mbsyncrc` block, `ACCOUNTS` in `poczta.py`, login in `.env.example`, `MAIL_ACCOUNTS` in `hoststats.py` + Homepage tile row, `namespace` in `dovecot.conf`, docs.
3. Deploy after merge: `ssh pve-op app-diff poczta`, `ssh pve-op app-deploy poczta` (restarts `odsiew`; create `sekrety/odsiew` and `jev.py` first, else Docker makes them root dirs).
4. `deploy/poczta/jev.py` must stay identical to `scripts/jev/jev.py` (a test checks).

## Don't
- Never add a sender to szum/paragon without the safety exceptions passing; LinkedIn is HOM-169.
- Never relax read-only flags or add send/delete to webmail.
- Never put passwords or OAuth tokens in the repo; owner runs `poczta-konfiguruj`.
- Do not add a work mailbox.

## Check
- Homepage tile „Poczta (archiwum)”; `docker logs --tail 30 poczta-odsiew` in CT 101.
