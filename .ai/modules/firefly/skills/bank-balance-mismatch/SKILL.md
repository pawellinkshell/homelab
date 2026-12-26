---
name: bank-balance-mismatch
description: Finds why a Firefly account balance differs from the bank (row „Salda” ⚠️ in „Stan modułów”) or why a bank pull failed, using the read-only modes of bank-sync, and merges missed own transfers; returns the cause and the action taken or to wait for; run when the row „Banki” shows ⚠️ or ❌ or a balance difference.
---

# Procedure: balance mismatch or failed bank pull

Unit of work: the daily pull and its checks in `bank-sync` (`.ai/modules/firefly/kod/eb_sync.py`: run, `check_balances`, `reconcile`). Module card: [card.md](@/card.md); detail facts: [finance-bank-sync](../../../../okf/finance-bank-sync.md). Commands run in CT 101 in `/opt/firefly`.

## When
- Tile „Stan modułów”, part „Finanse”: row „Banki” shows ⚠️ or ❌ (limit, expired consent, no daily pull, error) or „Salda” shows ⚠️ with the bank names, no amount; it also lands in „Do zrobienia dla mnie”. [`.ai/modules/firefly/kod/README.md` „Gdzie widać stan”]

## Steps
1. Read the last runs: `docker compose logs bank-sync`. No new transactions and `[a115]` (already known) are a correct result. [`.ai/modules/firefly/kod/README.md` „Dzienne pobieranie z banków”]
2. A consent problem goes to [bank-consent](@/skills/bank-consent/SKILL.md).
3. `429 Too Many Requests`: the bank allows about 4 pulls a day per account; do not repeat `--once`, the next daily run covers the last 7 days. [README]
4. Compare balances now, print only: `docker compose exec bank-sync python /app/eb_sync.py --salda [bank ...]`. Credit cards compare only booked types and either sign. [README „Saldo”; `eb_sync.py` docstring]
5. Known gaps before you dig: Revolut pocket moves keep only one leg, pending card payments are skipped (timing), a hand import can leave a feed leg before `od`. [finance-bank-sync Facts]
6. Own transfer seen as withdrawal + deposit: `--przelewy --proba` lists the pairs; after a `pg_dump` of the Firefly database `--przelewy <first day>` merges them. „NIEPEWNE” pairs stay; the owner decides. [README „Przelewy między własnymi kontami”]
7. Statement copies before `od`: `--duplikaty --proba`, then as in [bank-consent](@/skills/bank-consent/SKILL.md) step 4.
8. Pull one bank again only when the log shows a failed run: `docker compose exec bank-sync python /app/eb_sync.py --once <bank>` (exit 1 when a bank fails). Not after a run that failed with `429 Too Many Requests`: do not run `--once` for that bank, follow step 3. [README; `eb_sync.py` main]

## Check
- `--salda <bank>` prints `zgodne` for the account, or the owner accepted the listed difference in Linear.
- `python3 .ai/modules/firefly/kod/test_eb_sync.py` after any change to `eb_sync.py` (then deploy per [DEPLOY.md](@/deploy/DEPLOY.md)).
- Exit code 3 = another run holds `stan/eb-sync.lock`; nothing was written. Never write amounts or account numbers into Linear or a PR: name the bank and the last 4 digits only.
