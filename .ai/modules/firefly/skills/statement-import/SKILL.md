---
name: statement-import
description: Imports bank history from statement files into Firefly with the CSV importers in .ai/modules/firefly/kod/finanse (ING, PayPal, Revolut, Alior/Erste/PKO and the PKO credit card), counts first and writes only with --apply; run when the owner uploads statements for a bank not linked through Enable Banking or for history before a bank's first pulled day.
---

# Procedure: statement import (scripts)

Unit of work: `.ai/modules/firefly/kod/finanse/ing_import.py`, `paypal_import.py`, `revolut_import.py`, `bank_csv_import.py` (shared API call `firefly_api.py`, retry on 5xx). Not deployed; run by hand in CT 103 from the repo. Module card: [card.md](@/card.md).

## When
- The owner put statements into the FileBrowser folder `finanse-import` (Alior until it is linked; history before a bank's `od`). [`.ai/modules/firefly/kod/README.md` „Import historii z wyciągów (skrypty)”]

## Steps
1. The Firefly account must exist first (matched by IBAN). Token: the owner's Firefly personal access token, `read -rs FIREFLY_TOKEN && export FIREFLY_TOKEN`; never echo it. [`.ai/modules/firefly/kod/README.md`]
2. Pick the script by source: `ing_import.py FILE ACCOUNT_ID [--skip-date D] [--opening AMOUNT]`; `paypal_import.py ACCOUNT_ID FILE...`; `revolut_import.py MAP FILE...` (all currencies and pockets together, else it refuses; `--allow-unpaired` only on purpose); `bank_csv_import.py CONFIG FILE...` (formats `alior`, `erste`, `pko`, `pkocc`; `match`/`existing`/`own`/`topup`/`inbound` map own accounts). Usage is in each script's docstring.
3. Run without `--apply` first: it only counts rows and the final balance. Compare the balance with the statement.
4. Run again with `--apply`. Rows already stored (same `external_id`) are skipped, so overlapping exports are safe; exit 1 = at least one write failed (`ERR` lines; a matched booking on the other account stays).
5. `revolut_import.py --purge` deletes all transactions of the mapped accounts (also Enable Banking ones and transfers from other banks) before importing: only with the owner's consent in Linear, then re-run the import of the bank the top-ups came from. [`.ai/modules/firefly/kod/README.md`]
6. After import, set the bank's Enable Banking start to the day after the statement ends, else duplicates (CSV rows carry no bank id); see [bank-consent](@/skills/bank-consent/SKILL.md). Delete the uploaded statements. [`.ai/modules/firefly/kod/README.md`; [finance](../../../../okf/finance.md)]

## Check
- The script's final balance equals the statement; Firefly III shows it on the account (Homepage shows no balances).
- `python3 .ai/modules/firefly/kod/finanse/test_finanse.py` after any change to an importer (test data is made up).
- Never commit statements, script output, account numbers or amounts.
