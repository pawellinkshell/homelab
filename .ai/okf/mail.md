---
type: Module
description: Read-only local archive of private mailboxes: mbsync, accounts, webmail, deploy; triage, city break and cleanup in narrower cards.
domain: papers-and-money
code_refs: [.ai/modules/poczta/kod/docker-compose.yml, .ai/modules/poczta/kod/Dockerfile, .ai/modules/poczta/kod/.env.example, .ai/modules/poczta/kod/manifest.json, .ai/modules/poczta/kod/README.md, .ai/modules/poczta/kod/poczta.py, .ai/modules/poczta/kod/mbsyncrc, .ai/modules/poczta/kod/konfiguruj.sh, .ai/modules/poczta/kod/webmail-haslo, .ai/modules/poczta/kod/dovecot.conf, .ai/modules/poczta/kod/roundcube.php, .ai/modules/poczta/kod/roundcube-plugin/wszystkie_foldery/**, .ai/modules/poczta/kod/nginx.conf, .ai/modules/poczta/kod/ts-config/**, .ai/modules/poczta/kod/test_poczta.py, .ai/modules/poczta/kod/test_konfiguruj.py]
docs: [.ai/modules/poczta/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T10:47:00Z}
stale_after: "2027-02-11"
---
# Mail: private mailbox archive, webmail, triage

Service folder (events, rules, agent profile): [poczta](../modules/poczta/card.md).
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
1. Tests: `python3 .ai/modules/poczta/kod/test_odsiew.py` (also checks the shipped rule tree), `test_poczta.py`, `test_konfiguruj.py`, `test_wyjazdy.py`, `test_loty.py`, `test_noclegi.py` (fake `claude` binary), `test_sprzatanie.py`.
2. New account in one PR: `mbsyncrc` block, `ACCOUNTS` in `poczta.py`, login in `.env.example`, `TITLES` in `poczta.py` (tile row), `namespace` in `dovecot.conf`, docs.
3. Deploy after merge: `ssh pve-op app-diff poczta`, `python3 .ai/platform/services/smoke/kod/wdroz.py poczta` (a bare `app-deploy` skips the webmail dump, HOM-2156; restarts `odsiew`; create `sekrety/odsiew`, `stan/raport`, `stan/dokumenty`, `/mnt/crucial/dokumenty/consume/poczta` and `jev.py` first, else Docker makes them root dirs; the same for the report section folders of paperless and firefly: deploy those two stacks before poczta when a section is new).
4. `jev.py` is a wiring file made from `.ai/platform/engine/jev/kod/jev.py` (need `jev` in `.ai/modules/poczta/module.yaml`): after a change of the source run `module_contracts.py --write`.

## Don't
- Never add a sender to szum/paragon/praca without the safety exceptions passing.
- Never relax read-only flags or add send/delete to webmail.
- Never add a domain to `ZATWIERDZONE_*` without a new owner approval in Linear; never give `sprzatanie.py` a delete or Trash-emptying path; never put message contents or people's addresses in Linear (counts per sender domain only).
- Never put passwords or OAuth tokens in the repo; owner runs `poczta-konfiguruj`.
- Do not add a work mailbox.

## Check
- Homepage tile „Stan modułów”, part „Poczta” (`/opt/pub/poczta/summary.json`, HOM-1995; error texts are not on the tile: `docker logs poczta` or `poczta status`, which prints the private `/stan/<account>.json`); `docker logs --tail 30 poczta-odsiew` in CT 101.
