---
type: Module
description: Household ledger fed by banks, plus partner settlements.
code_refs: [deploy/firefly/**, deploy/spliit/**, scripts/finanse/**, docs/finanse*.md]
docs: [docs/finanse.md, docs/finanse-zobowiazania.md, deploy/firefly/README.md, deploy/spliit/README.md]
updated: 2026-11-13 (HOM-185)
stale_after: 2027-02-11T00:00:00Z
---
# Finance: Firefly III, Data Importer, Spliit

## Facts
- Firefly III in CT 101 `/opt/firefly`: LAN :8100, Tailscale `finanse` (:443 Firefly, :8443 Data Importer; importer has no LAN port). Containers: app, importer, db (Postgres 18), cron, bank-sync, tailscale. Currency PLN.
- Daily bank pull at 05:30 via Enable Banking (last 7 days, dedupe by bank id; pending transactions skipped). Connected: ING, Revolut, PayPal, VeloBank. Alior, PKO, Erste: CSV statements until connected (state 2026-11-12).
- PayPal foreign-currency entries get PLN at the NBP mid rate and tag `kurs-szacowany`.
- Tokens: `data-importer` (`/opt/firefly/.env`, `FIREFLY_IMPORTER_TOKEN`), `homepage` (`/opt/homepage/.env`, `HOMEPAGE_VAR_FIREFLY_TOKEN`).
- Scripts in `scripts/finanse/`: `kategorie.py` (categories/tags), `przeplywy.py` (monthly cash-flow), `paragony.py` (receipt reader via `claude -p`), importers per bank. Tests `test_*.py` there.
- Partner rules: tag `wspólne z partnerką` (set by owner), category „Rozliczenia z partnerką”; local rules file `~/.config/homelab/finanse.json` (not in repo).
- Spliit (`/opt/spliit`, :8120, Tailscale `rozliczenia`) computes who owes whom; Firefly never stores a fixed share.
- Backup: all in CT 101 vzdump; nothing on `/mnt/crucial`, so no separate copy.

## Do
1. Run `python3 scripts/finanse/test_finanse.py` (and the other `test_*.py`) after script changes.
2. Deploy: firefly and spliit have no `manifest.json`; use `ssh docker` (copy compose files, `docker compose up -d`).
3. New bank: connect via Enable Banking in the importer; owner renews consent.

## Don't
- Never put bank tokens, Enable Banking keys or `.env` in the repo.
- Never expose the importer on LAN.
- Do not import Curve (closed, no export).

## Check
- Homepage finance tile (bank-sync state); `docker compose ps` in `/opt/firefly`.
