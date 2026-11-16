---
type: Module
description: Household ledger fed by banks, plus partner settlements.
code_refs: [deploy/firefly/**, deploy/spliit/**, scripts/finanse/**, docs/finanse*.md]
docs: [docs/finanse.md, docs/finanse-zobowiazania.md, docs/finanse-dokumenty.md, deploy/firefly/README.md, deploy/spliit/README.md]
updated: 2026-11-16 (HOM-331, HOM-309, HOM-147, HOM-247, HOM-237, HOM-216, HOM-185, HOM-171, HOM-217, HOM-225)
stale_after: 2027-02-11T00:00:00Z
---
# Finance: Firefly III, Data Importer, Spliit

## Facts
- Firefly III in CT 101 `/opt/firefly`: LAN :8100, Tailscale `finanse` (:443 Firefly, :8443 Data Importer; importer has no LAN port). Containers: app, importer, db (Postgres 18), cron, bank-sync, dokumenty, nakladka, tailscale. LAN :8100 and Tailscale :443 go through `nakladka` (nginx → app:8080). Currency PLN.
- Daily bank pull at 05:30 via Enable Banking (last 7 days, dedupe by bank id; pending transactions skipped). Connected: ING, Revolut, PayPal, VeloBank. Alior, PKO, Erste: CSV statements until connected (state 2026-11-12).
- PayPal foreign-currency entries get PLN at the NBP mid rate and tag `kurs-szacowany`.
- Tokens: `data-importer` (`/opt/firefly/.env`, `FIREFLY_IMPORTER_TOKEN`), `homepage` (`/opt/homepage/.env`, `HOMEPAGE_VAR_FIREFLY_TOKEN`).
- Scripts in `scripts/finanse/`: `kategorie.py` (categories/tags), `przeplywy.py` (monthly cash-flow), `paragony.py` (manual receipt reader via `claude -p`, core shared with the automatic step `deploy/paperless/terminy/paragon_odczyt.py`; Paperless via the agent gate `192.168.51.25:8202` with `bramka-token`, PAPERLESS_TOKEN switches to direct, HOM-247), importers per bank. Tests `test_*.py` there.
- Partner rules: tag `wspólne z partnerką` (set by owner), category „Rozliczenia z partnerką”; local rules file `~/.config/homelab/finanse.json` (not in repo).
- Bills (HOM-147): `date` = first payment of the standing order (day 5 for Alior „previous working day” bills 12/13, since Firefly has no holiday shift), notes line 1 „Od … do …”/„Od …, bezterminowo”, end_date only on instalments (Firefly keeps listing pay dates past it; set bill inactive after last instalment). Own transfers Erste→Alior 6000 and Alior→PKO 3850 are recurrences 1–2, `active=false` on purpose (bank import brings them; active would duplicate). Bill rules 1–15, 89–92 checked vs full history 2026-11-15.
- Spliit (`/opt/spliit`, :8120, Tailscale `rozliczenia`) computes who owes whom; Firefly never stores a fixed share.
- Mail documents (HOM-171): container `dokumenty` (`dokumenty.py`, every 30 min) reads odsiew's queue `/opt/poczta/stan/dokumenty/dokumenty.json` (ro), finds the Paperless doc by `original_filename__iexact` (account `dopasowanie`, view + change for the HOM-225 backlink, token `/opt/firefly/sekrety/paperless-dopasowanie`), and PUTs `external_url` = Paperless link on the single matching withdrawal (Firefly PAT `/opt/firefly/sekrety/dokumenty-dopasowanie`). Only empty `external_url`, never splits, one doc per transaction, `apply_rules`/`fire_webhooks` false. Rules: Bolt/Uber same amount −2..+5 days; Enea bill amount + name up to due+10 days; Enea settlement → first „Opłata za prąd” prepayment after mail. Enea bill instalment with no transfer of its amount (HOM-217) → last free „Opłata za prąd” prepayment 0–31 days before the due date, not before mail−2. HOM-216: Przelewy24/Tpay/Curve as receipts; Ikano kind `rata` (amount + „ikano”, −40..0 days: the statement follows the payment); ZEC bill → standing order titled with the customer number (`klucz` from the mail, digits only, else source name), prepayment up to 10 days before the mail (`przed_mailem`). `inny_ok` sources: candidate already linked → status `inny-dokument` (same purchase has another document); Curve `brak_ok`: no transaction → `bez-transakcji` (card not in Firefly); neither is on the manual list. Rest → manual list (`dokumenty.py raport`), state `/opt/firefly/stan/dokumenty.json` incl. `do_decyzji` (list with links, read ro by odsiew for the mail report). Rule change → bump `RULES_VERSION` (waiting entries rechecked once). Dry run with fresh state: `-e DOKUMENTY_STAN=/tmp/brak … proba`. Measured 11-13: 88/31 before HOM-217, 100/19 after; HOM-216 sources: 300 linked, 19 manual (Curve 181/272, P24 59/71, Tpay 22/25, ZEC 23/23, Ikano 15/15).
- Receipt scans (HOM-331): `dokumenty.py` also reads `/kolejka-paragony/kolejka.json` (= `/opt/paperless/stan/paragony`, ro), source `skan`: entry carries `dokument` (no filename lookup), shop word (ASCII, matched against `fold()`ed transaction text; empty → never matches), `gotowka` → `brak_ok`, always `inny_ok`. Paperless side of scans is written by the receipt step in `terminy` (card `documents`).
- Document visibility (HOM-225): every `dokumenty.py` run ends with `sync` (own try): all `has_any_external_url:true` transactions with a Paperless URL get Firefly tag `paperless` (not splits; filter `tag_is:paperless`), the Paperless doc gets custom field `Firefly` (URL, only if empty; oldest transaction wins) and tag `firefly` via `bulk_edit`; map `stan/nakladka/dokumenty.json` {group id: [{id, data, tytul, rodzaj}]}. HOM-237: the Paperless field `Firefly` is the group key (many docs per transaction; `tx_id_from_url` accepts LAN and Tailscale links); a group whose transaction lacks `external_url` gets the oldest doc (not splits); docs of a group get each other in documentlink field `Ta sama transakcja` (add only; Paperless reflects); manual-list entries with such a doc → `polaczono` (`mark_linked`). Docs the account cannot change (`user_can_change` false, owner-uploaded) are never written → `sync.bez_prawa_zmiany`. Missing transaction → `brak_transakcji`. `nakladka` (nginx, `nakladka/nginx.conf`) injects `nakladka/dokumenty.js` with the CSP nonce (`sub_filter`, `map` on upstream CSP); the JS adds column „Dokument” on list tables (`tr[data-id]`; count when >1) and a box on `/transactions/show/<id>` (button, list of docs, or how-to hint). JSON behind `auth_request` → `/profile`. Removing a link does not remove tag/field.
- Backup: all in CT 101 vzdump. Nightly `pg_dump -Fc` of Firefly (+ `upload` volume tar) and Spliit to `pve:/mnt/crucial/zrzuty/{firefly,spliit}` for the offsite copy (HOM-250, card `backup`); restore steps `docs/kopia-poza-domem.md` („Odtworzenie baz”). Renaming db user/name or compose path breaks `zrzuty-baz` (`STACKS`).

## Do
1. Run `python3 scripts/finanse/test_finanse.py` (and the other `test_*.py`, `deploy/firefly/test_*.py`) after script changes.
2. Deploy: firefly and spliit have no `manifest.json`; use `ssh docker` (copy compose files, `docker compose up -d`).
3. New bank: connect via Enable Banking in the importer; owner renews consent.

## Don't
- Never put bank tokens, Enable Banking keys or `.env` in the repo.
- Never expose the importer on LAN.
- Do not import Curve (closed, no export).
- Never let `dokumenty.py` change amounts, categories, descriptions or an existing `external_url`; mail is untrusted (forged From). Allowed writes: empty `external_url`, tag `paperless`; in Paperless only empty field `Firefly` and tag `firefly`.
- Never modify the Firefly image for UI changes; use the `nakladka` overlay.

## Check
- Homepage finance tile (bank-sync state); `docker compose ps` in `/opt/firefly`.
