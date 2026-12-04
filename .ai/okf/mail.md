---
type: Module
description: Read-only local archive of private mailboxes: mbsync, accounts, webmail, deploy; triage, city break and cleanup in narrower cards.
domain: papers-and-money
code_refs: [deploy/poczta/docker-compose.yml, deploy/poczta/Dockerfile, deploy/poczta/.env.example, deploy/poczta/manifest.json, deploy/poczta/README.md, deploy/poczta/poczta.py, deploy/poczta/mbsyncrc, deploy/poczta/konfiguruj.sh, deploy/poczta/webmail-haslo, deploy/poczta/dovecot.conf, deploy/poczta/roundcube.php, deploy/poczta/roundcube-plugin/wszystkie_foldery/**, deploy/poczta/nginx.conf, deploy/poczta/ts-config/**, deploy/poczta/test_poczta.py, deploy/poczta/test_konfiguruj.py, docs/poczta.md]
docs: [docs/poczta.md, deploy/poczta/README.md]
generated: {by: claude-code/homelab, at: 2026-12-04T19:30:00Z}
stale_after: "2027-02-11"
---
# Mail: private mailbox archive, webmail, triage

Service folder (events, rules, agent profile): [poczta](../cezar/services/poczta/card.md).
Moved: module [poczta](okf:modules/poczta) (HOM-867 T6.3a) holds the stack facts, events, agent and deploy; this card stays for the details until T7.
Procedures (module poczta): [mailbox-account](../modules/poczta/skills/mailbox-account/SKILL.md), [webmail-password](../modules/poczta/skills/webmail-password/SKILL.md).

Narrower cards: [mail-odsiew](mail-odsiew.md) (triage, reports, summaries, subscriptions, rule review, documents and PDFs), [mail-travel](mail-travel.md) (city break), [mail-cleanup](mail-cleanup.md) (source cleanup, HOM-173).

## Facts
- CT 101 `/opt/poczta`. `poczta` runs `mbsync` per account every 5 min (`POCZTA_CO_ILE`); errors back off 5 min → 6 h. Maildir in `/mnt/crucial/poczta/<account>/`.
- Accounts: WP, Gmail, Outlook, Hotmail, optional Gmail 2/3. Only private mailboxes; never work mail. Gmail: only "All Mail"; others: all folders.
- Read-only by design: every channel `Sync PullNew PullFlags`, `Remove None`, `Expunge None`.
- Webmail: Roundcube over Dovecot, view/search only, :8110, Tailscale `poczta`; Dovecot indexes in `/mnt/crucial/poczta-indeks` (not backed up).
- Backup: `/mnt/crucial/poczta` nightly to PBS `host/mail-auto` (daily 14, weekly 8, monthly 12; HOM-26).

## Do
1. Tests: `python3 deploy/poczta/test_odsiew.py` (also checks the shipped rule tree), `test_poczta.py`, `test_konfiguruj.py`, `test_wyjazdy.py`, `test_loty.py`, `test_noclegi.py` (fake `claude` binary), `test_sprzatanie.py`.
2. New account in one PR: `mbsyncrc` block, `ACCOUNTS` in `poczta.py`, login in `.env.example`, `MAIL_ACCOUNTS` in `hoststats.py` + Homepage tile row, `namespace` in `dovecot.conf`, docs.
3. Deploy after merge: `ssh pve-op app-diff poczta`, `ssh pve-op app-deploy poczta` (restarts `odsiew`; create `sekrety/odsiew`, `stan/raport`, `stan/dokumenty`, `/mnt/crucial/dokumenty/consume/poczta` and `jev.py` first, else Docker makes them root dirs).
4. `deploy/poczta/jev.py` must stay identical to `scripts/jev/jev.py` (a test checks).

## Don't
- Never add a sender to szum/paragon/praca without the safety exceptions passing.
- Never relax read-only flags or add send/delete to webmail.
- Never add a domain to `ZATWIERDZONE_*` without a new owner approval in Linear; never give `sprzatanie.py` a delete or Trash-emptying path; never put message contents or people's addresses in Linear (counts per sender domain only).
- Never put passwords or OAuth tokens in the repo; owner runs `poczta-konfiguruj`.
- Do not add a work mailbox.

## Check
- Homepage tile „Poczta (archiwum)”; `docker logs --tail 30 poczta-odsiew` in CT 101.
