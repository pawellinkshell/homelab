---
type: Module
description: Household ledger fed by banks, plus partner settlements.
code_refs: [deploy/firefly/**, deploy/spliit/**, scripts/finanse/**, docs/finanse*.md]
docs: [docs/finanse.md, docs/finanse-zobowiazania.md, docs/finanse-dokumenty.md, deploy/firefly/README.md, deploy/spliit/README.md]
updated: 2026-11-13 (HOM-185, HOM-171, HOM-217)
stale_after: 2027-02-11T00:00:00Z
---
# Finance: Firefly III, Data Importer, Spliit

## Facts
- Firefly III in CT 101 `/opt/firefly`: LAN :8100, Tailscale `finanse` (:443 Firefly, :8443 Data Importer; importer has no LAN port). Containers: app, importer, db (Postgres 18), cron, bank-sync, dokumenty, tailscale. Currency PLN.
- Daily bank pull at 05:30 via Enable Banking (last 7 days, dedupe by bank id; pending transactions skipped). Connected: ING, Revolut, PayPal, VeloBank. Alior, PKO, Erste: CSV statements until connected (state 2026-11-12).
- PayPal foreign-currency entries get PLN at the NBP mid rate and tag `kurs-szacowany`.
- Tokens: `data-importer` (`/opt/firefly/.env`, `FIREFLY_IMPORTER_TOKEN`), `homepage` (`/opt/homepage/.env`, `HOMEPAGE_VAR_FIREFLY_TOKEN`).
- Scripts in `scripts/finanse/`: `kategorie.py` (categories/tags), `przeplywy.py` (monthly cash-flow), `paragony.py` (receipt reader via `claude -p`), importers per bank. Tests `test_*.py` there.
- Partner rules: tag `wspólne z partnerką` (set by owner), category „Rozliczenia z partnerką”; local rules file `~/.config/homelab/finanse.json` (not in repo).
- Spliit (`/opt/spliit`, :8120, Tailscale `rozliczenia`) computes who owes whom; Firefly never stores a fixed share.
- Mail documents (HOM-171): container `dokumenty` (`dokumenty.py`, every 30 min) reads odsiew's queue `/opt/poczta/stan/dokumenty/dokumenty.json` (ro), finds the Paperless doc by `original_filename__iexact` (account `dopasowanie`, view only, token `/opt/firefly/sekrety/paperless-dopasowanie`), and PUTs `external_url` = Paperless link on the single matching withdrawal (Firefly PAT `/opt/firefly/sekrety/dokumenty-dopasowanie`). Only empty `external_url`, never splits, one doc per transaction, `apply_rules`/`fire_webhooks` false. Rules: Bolt/Uber same amount −2..+5 days; Enea bill amount + name up to due+10 days; Enea settlement → first „Opłata za prąd” prepayment after mail. Enea bill instalment with no transfer of its amount (HOM-217) → last free „Opłata za prąd” prepayment 0–31 days before the due date, not before mail−2. Rest → manual list (`dokumenty.py raport`), state `/opt/firefly/stan/dokumenty.json` incl. `do_decyzji` (list with links, read ro by odsiew for the mail report). Rule change → bump `RULES_VERSION` (waiting entries rechecked once). Dry run with fresh state: `-e DOKUMENTY_STAN=/tmp/brak … proba`. Measured 11-13: 88/31 before HOM-217, 100/19 after.
- Backup: all in CT 101 vzdump; nothing on `/mnt/crucial`, so no separate copy.

## Do
1. Run `python3 scripts/finanse/test_finanse.py` (and the other `test_*.py`, `deploy/firefly/test_*.py`) after script changes.
2. Deploy: firefly and spliit have no `manifest.json`; use `ssh docker` (copy compose files, `docker compose up -d`).
3. New bank: connect via Enable Banking in the importer; owner renews consent.

## Don't
- Never put bank tokens, Enable Banking keys or `.env` in the repo.
- Never expose the importer on LAN.
- Do not import Curve (closed, no export).
- Never let `dokumenty.py` change amounts, categories or an existing `external_url`; mail is untrusted (forged From).

## Check
- Homepage finance tile (bank-sync state); `docker compose ps` in `/opt/firefly`.
