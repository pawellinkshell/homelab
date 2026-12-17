---
type: Module
description: bank-sync extras after each pull: balance check, consents and history copies, own transfers, run lock.
domain: papers-and-money
code_refs: [.ai/modules/firefly/kod/eb_sync.py, .ai/modules/firefly/kod/test_eb_sync.py]
docs: [.ai/modules/firefly/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-17T15:34:30Z}
stale_after: "2027-02-23"
---
# Finance: bank-sync balances, consents, own transfers

Part of [finance](finance.md) (stack, tokens, deploy, Don't rules).
Procedures (module firefly): [bank-consent](../modules/firefly/skills/bank-consent/SKILL.md), [bank-balance-mismatch](../modules/firefly/skills/bank-balance-mismatch/SKILL.md).

## Facts
- Balance check (HOM-605): last step of a run, only banks downloaded OK now: `check_balances` compares Firefly `current_balance` (today) with EB `GET /accounts/{uid}/balances` (JWT RS256 signed in pure Python from `/run/secrets/eb-private.pem`, mode 440 group 33, + `ENABLE_BANKING_APP_ID`); equal to any reported type within 0.005 = OK, else difference Firefly − preferred booked type; credit cards (Firefly `ccAsset`): banks book the debt positive and `*AV` = limit − debt, so only booked types, either sign matches, difference vs −|debt|; several uids on one account summed. State `salda` {bank: zgodne/rozne/pominiete or blad} or `salda.blad` (setup error); tile row „Saldo”, mismatch = ⚠️ + „Do zrobienia” row. CLI `--salda [bank]` (print only). Every consent outcome is logged („zgoda <bank>: …”).
- Known balance gaps (HOM-627, 2026-11-25): Revolut pocket moves („To PLN Subskrybcje”, savings pocket) carry the same EB `entry_reference` on both accounts, so the importer (unique column `external-id`) keeps only the PLN leg as a withdrawal to „(unknown destination)”; the savings account gets nothing since `od` 11-11 and stays below the bank by their sum. Revolut PLN differences of a few items are timing (pending card payments skipped; a payment booked late is pulled the next day). A hand import of a new bank can leave a feed leg dated before `od` with no statement counterpart (Alior: one 09-02 „Przeksięgowanie … Odsetki karne”); `drop_copies` keeps it by design, the owner decides. VeloBank card: no opening balance before the first statement; the 11-23 5 zł fees came as deposits (owner decides).
- Consents + history copies (HOM-603): each run first `adopt_new` saves importer jobs whose EB sessions are in no definition (complete account map only): overlap with a definition's Firefly accounts = renewal (keeps `od`/nazwa/waluta, new config, `zgoda_do` = job + 89 d, `zgoda_od` timestamp so older jobs never revert it), else new bank (key = first word slug, `od` = day after last non-feed leg on the accounts, none → job − 90 d); jobs spanning 2 banks skipped. Then `drop_copies` (before reconcile) deletes feed legs (`internal_reference` = EB uid of that account) dated < `od`, 1 split, no url, that pair 1:1 in date order with non-feed legs on the same (account, side, cents, currency) within 3 days; feed leg without a statement match stays, count mismatch = log „NIEPEWNE”. Stateless, window `od` − 120 d. State keys `zgody`, `duplikaty`; CLI `--zgody`/`--duplikaty [--proba]`. `--adopt` stays for manual overrides.
- Own transfers (HOM-545): after every run `eb_sync.reconcile` turns withdrawal on A + deposit on B (both EB accounts, same amount/currency, ±3 days, both ≥ bank `od`, single split, hint = other bank's first name word across banks or 4+ digits of the other account name/IBAN in description/counterparty) into one transfer: withdrawal PUT to `type: transfer` (no rules), deposit deleted. Repeated same-amount top-ups pair in date order only when counts match, else log „NIEPEWNE”, nothing changed. Importer-made transfer + other bank's deposit → deposit deleted. Deleted legs come back on re-download (importer dedupe sees live journals only): their external_id is in `stan/eb-przelewy.json` (37 days) and every run deletes them again; tile subtracts legs created and removed in the same run; state key `przelewy` (counts, group ids, no amounts). CLI `--przelewy [--proba] [day]`. Measured 11-24: only 3 pairs (Revolut top-ups by PKO card *1692, 16–23.11).
- Run lock (HOM-549): loop run, `--once` and `--przelewy` share a non-blocking `fcntl.flock` on `stan/eb-sync.lock`; a second run exits 3 with a message and writes nothing (loop skips that run). Lock is per run, so a manual run works between daily runs.

## Check
- `python3 .ai/modules/firefly/kod/test_eb_sync.py`; tile „Enable Banking — panel” (`eb-sync.json` keys `salda`, `zgody`, `duplikaty`, `przelewy`).
