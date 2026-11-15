---
type: Module
description: Read-only local archive of private mailboxes with Jev triage and a daily report.
code_refs: [deploy/poczta/**, docs/poczta.md, docs/city-break.md]
docs: [docs/poczta.md, docs/city-break.md, deploy/poczta/README.md, docs/jev.md]
updated: 2026-11-15 (HOM-173, HOM-172, HOM-224, HOM-216, HOM-26, HOM-202, HOM-201, HOM-171, HOM-217)
stale_after: 2027-02-11T00:00:00Z
---
# Mail: private mailbox archive, webmail, triage

## Facts
- CT 101 `/opt/poczta`. `poczta` runs `mbsync` per account every 5 min (`POCZTA_CO_ILE`); errors back off 5 min → 6 h. Maildir in `/mnt/crucial/poczta/<account>/`.
- Accounts: WP, Gmail, Outlook, Hotmail, optional Gmail 2/3. Only private mailboxes; never work mail. Gmail: only "All Mail"; others: all folders.
- Read-only by design: every channel `Sync PullNew PullFlags`, `Remove None`, `Expunge None`.
- Source cleanup (HOM-173): `sprzatanie.py`, compose service `sprzatanie` (profile `reczne`, run by hand: `docker compose run --rm sprzatanie plan|przenies <konto> [--domena D] [--limit N] [--tak]|sprawdz <konto>`). Only IMAP MOVE to the provider Trash (fallback COPY + UID EXPUNGE of those UIDs), never permanent delete. Only exact domains in `ZATWIERDZONE_A` (tree still says szum) and `ZATWIERDZONE_B` (outside the tree, bulk, unread); account subjects, groups, own mail, Trash/Spam/Sent and mail after 2026-11-15 stay. Match: Maildir `,U=` → `.mbsyncstate` far UID, UIDVALIDITY equal, server Message-ID equal. Plan + log in `stan/sprzatanie/` (create as uid 1000 first). WP/Outlook/Hotmail sync Trash, so moved mail appears again under Kosz in the archive.
- Webmail: Roundcube over Dovecot, view/search only, :8110, Tailscale `poczta`; Dovecot indexes in `/mnt/crucial/poczta-indeks` (not backed up).
- `odsiew` (container `poczta-odsiew`) every 10 min labels new mail: do-zrobienia, wazne, informacja, szum, podejrzane, niepewne, alert, wlasna, bez-oceny, plus tree labels ludzie, rachunki, urzedy, podroze, paragon, praca, and okazja (Jev: money without effort ≥ 0.85 lifts szum/informacja, HOM-169). Order: owner lists `/opt/poczta/stan/reguly.json`, then rule tree `deploy/poczta/drzewo-regul.txt` (HOM-168), then Jev (OpenRouter).
- Rule tree: most specific sender (address, then longest domain, then file order), then exceptions on `temat` or `tresc` (first 1000 body chars; sender, then section; a sender's final label (szum/paragon/praca) never beats a section's →jev). szum/paragon/praca skip Jev (~62% of 2025-26 mail); groups still go to Jev (scam, action, ad). Safety exceptions in szum/paragon send bills, arrears, failed payments, policies, contract changes and security mail to Jev; a test enforces it. Broken file = empty tree + tile error.
- To Jev goes sender, subject, first 1500 chars after a secret filter; no attachments; limit 1000/day (`ODSIEW_LIMIT_DZIENNY`). Mail text is data only.
- Daily report after 07:00 (`ODSIEW_RAPORT_GODZINA`) via Home Assistant webhook. Secrets only in `sekrety/odsiew/` and `.env`. Footer: count of Firefly mail documents waiting for a decision, full page: the list (`/opt/firefly/stan` mounted ro, `dokumenty_ff()`, HOM-217).
- Full report (HOM-152): odsiew writes `stan/raport/pelny.json`; Roundcube plugin `raport_poczty` serves `?_task=raport` (login required) and opens a message by Message-ID. Webmail mounts only `stan/raport`, read-only. Webhook payload has `url` (LAN) and `url_tailscale`. `SKRZYNKI` must match `dovecot.conf` prefixes (test).
- LinkedIn (HOM-169): notifications szum; job alerts `praca` (pay parsed by `placa()`, listed in the weekly summary best paid first, `placa_roczna` only orders); InMail/messaging digest `wazne`; invitations `wazne` only with recruiter words in the body; security and "Chcę się połączyć" go to Jev.
- Weekly summary (HOM-170): on `ODSIEW_PROBKA_DZIEN` after the daily report, a second push `zestawienie()` over 7 days by arrival `ts`: job offers, okazje, read newsletters (bulk `masowa=1`, ≥20% read in 90 days by the Maildir `S` flag), receipts with `kwota` (parsed for paragon at labelling), new sender domains Jev labelled. Once per ISO week (meta `zestawienie_tydzien`), file `stan/zestawienie.txt`, CLI `zestawienie [--wyslij]`.
- City break (HOM-172, `docs/city-break.md`): `wyjazdy.py` + `dojazdy.json` (ground cost Wrocław → WRO/KTW/POZ/KRK/BER/PRG, refresh quarterly) score door-to-door cost for two (fare ×2 + cheapest ground trip + baggage + destination transfer) against the typical cost (route median from the best origin); proposal = weekend 2–4 nights, ≥25% and ≥150 zł cheaper, with a hotel. Weekly summary section „✈️ City break” reads `stan/city-break.json` (≤8 days old). Fares from Travelpayouts (HOM-282, token `sekrety/odsiew/travelpayouts`), hotels via `claude -p` web search (HOM-283), mail signals (HOM-284). Only airport codes/dates/city leave home; never buys.
- Subscriptions (HOM-202): table `subskrypcje` in `odsiew.db`; service by sender (`SUBSKRYPCJE`), event (platnosc/nieudana/cena/anulowana) by subject only (`ZDARZENIA`), PLN amount ≥ 2 zł, keyed by Message-ID. First loop pass scans 3 years once (meta `subskrypcje_skan`), then przebieg records new mail. Shown: daily report section (failed payments, price notices, amount changes; not for `WIELE` multi-product senders), weekly summary (running + failed), `pelny.json` key `subskrypcje`, CLI `subskrypcje [--skanuj [DNI]]`.
- Rule review (HOM-201): on the summary day, before it, one Claude Code call `claude -p` on the owner's subscription (HOM-224; never OpenRouter or an API key: owner 2026-11-13; token `sekrety/odsiew/claude` from `claude setup-token`; `ODSIEW_PRZEGLAD_MODEL`, default `sonnet`; no tools/settings/MCP, sample on stdin; Claude Code baked into the `poczta` image, Renovate bumps `ARG CLAUDE_CODE_VERSION`, rebuild `docker compose build --pull`) gets rule noise (≤60, ≤3 per domain) and new bulk sender domains (not private mailboxes, not in the tree, not alert-heavy) as domain + redacted subject inside `<data>`. Answer: ids and fixed labels only, validated. Comment with domains, labels and counts only to HOM-203 via `sekrety/odsiew/linear`; also `stan/przeglad-regul.json` and the 🌳 summary line. ≤3 failed attempts per ISO week (meta `przeglad_proby`); a missing Linear key marks the week done. CLI `przeglad [--wyslij]`. Never changes the tree.
- Documents for finance (HOM-171): by sender + subject (`DOKUMENTY`: Bolt, Uber, Enea; HOM-216: Przelewy24, Tpay, ZEC, Ikano, Curve) odsiew writes PDF attachments or the `.eml` (From header first) to `/mnt/crucial/dokumenty/consume/poczta/<paragon|rachunki>/` (rw mount `/dokumenty`, `.part` then rename), table `dokumenty` keyed by Message-ID, or by the payment for two-mail sources (`przelewy24:P24-…`, `tpay:TR-…`, `curve:<merchant>|<time>|<amount>`: „Updated” Curve receipt = same purchase); column `klucz` = match hint (ZEC customer number) passed in the queue, queue `stan/dokumenty/dokumenty.json` (file, source, date, amount, kind, due; no mail text) for the Firefly `dokumenty` container. 0 zł Bolt (pass) is skipped. Disabled when the folder is not mounted. First loop pass scans since 2025-01-01 once per `DOK_WERSJA` (meta `dokumenty_skan`; raise it when adding sources, known ids are skipped); CLI `dokumenty [--skanuj]`. No Paperless/Firefly token in this stack.
- Quality: Monday `probka-YYYY-MM-DD.csv` (meta `probka_tygodniowa`), grades in `stan/oceny.json`, `ocena --teraz` re-grades a sheet against current labels. Mail failed 5× (`porzucone`) is listed in the report.
- Backup: `/mnt/crucial/poczta` nightly to PBS `host/mail-auto` (daily 14, weekly 8, monthly 12; HOM-26).

## Do
1. Tests: `python3 deploy/poczta/test_odsiew.py` (also checks the shipped rule tree), `test_poczta.py`, `test_konfiguruj.py`, `test_wyjazdy.py`, `test_sprzatanie.py`.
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
