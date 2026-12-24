---
name: loan-contract
description: Attaches a loan contract to its Firefly liability for the page „Kredyty i pożyczki” (/homelab/loans/) and checks the loans state file kredyty.py writes; run when the tile „Stan modułów” shows „Umowy: brak N z M”, a new liability is added, or kredyty.py changes.
---

# Procedure: loan contract link

Unit of work: `.ai/modules/firefly/kod/kredyty.py` (state `stan/kredyty.json`, `link_contracts`), run by `dokumenty` after every loop. Module card: [card.md](@/card.md); detail facts: [finance-loans](../../../../okf/finance-loans.md). Commands run in CT 101.

## When
- The tile „Stan modułów” (Finanse) shows „Umowy: brak N z M”, or the owner reports a loan without a contract on the page. [`.ai/modules/firefly/kod/README.md` „Strona Kredyty i pożyczki”; `summary.py`]
- A new liability appears in Firefly, or `kredyty.py` changes.

## Steps
1. Dry run, print only: `docker exec -w /app firefly-dokumenty-1 python kredyty.py`; add `--umowy` to list what `link_contracts` would attach. [`kredyty.py` `__main__`; finance-loans Check]
2. Automatic path: the liability name carries the contract number in brackets (`umowa 12345678`); every loop searches it in Paperless titles and text and sets the empty field `Firefly` of documents titled „umowa”, „harmonogram” or „aneks” to the opening-balance link. If the name lacks the number, ask the owner to add it in Firefly. [`.ai/modules/firefly/kod/README.md`; HOM-557]
3. Manual path (owner): in the contract document set field `Firefly` to the opening-balance transaction link (the loan name on the page opens it); the next `dokumenty` run (≤ 30 min) adds the backlink. A field set by hand is never changed. [same section]
4. Contract terms (RRSO, cost, due day) live only on the host, `/opt/firefly/stan/loans/terms.json` (600), keyed by the Firefly liability id. The owner edits it (README „Warunki umów”); never read, copy or commit it. A liability without an entry gives a warning on the page. [`.ai/modules/firefly/kod/README.md`]
5. A change to `kredyty.py` or `loans_page.py`: tests first, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (restarts `dokumenty`).

## Check
- `python3 .ai/modules/firefly/kod/test_kredyty.py` and `test_loans_page.py` green; the dry run lists the loan with a contract; `stan/kredyty.json` has no `blad`.
- `kredyty.py` reads Firefly with GET only and writes only the Paperless field `Firefly`; never copy contract numbers or amounts from its output into Linear or a PR.
