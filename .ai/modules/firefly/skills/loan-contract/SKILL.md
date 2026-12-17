---
name: loan-contract
description: Attaches a loan contract to its Firefly liability for the Homepage tab „Kredyty i pożyczki” and checks the loans state file kredyty.py writes; run when a loan tile shows „⚠️ brak umowy w Paperless”, a new liability is added, or kredyty.py changes.
---

# Procedure: loan contract link

Unit of work: `.ai/modules/firefly/kod/kredyty.py` (state `stan/kredyty.json`, `link_contracts`), run by `dokumenty` after every loop. Module card: [card.md](@/card.md); detail facts: [finance-loans](../../../../okf/finance-loans.md). Commands run in CT 101.

## When
- A loan tile shows an amber logo ring and „⚠️ brak umowy w Paperless”, or the tile „Zobowiązania w Firefly” counts contracts to attach. [`.ai/modules/firefly/kod/README.md` „Strona Kredyty i pożyczki”]
- A new liability appears in Firefly, or `kredyty.py` changes.

## Steps
1. Dry run, print only: `docker exec -w /app firefly-dokumenty-1 python kredyty.py`; add `--umowy` to list what `link_contracts` would attach. [`kredyty.py` `__main__`; finance-loans Check]
2. Automatic path: the liability name carries the contract number in brackets (`umowa 51753416`); every loop searches it in Paperless titles and text and sets the empty field `Firefly` of documents titled „umowa”, „harmonogram” or „aneks” to the opening-balance link. If the name lacks the number, ask the owner to add it in Firefly. [`.ai/modules/firefly/kod/README.md`; HOM-557]
3. Manual path (owner): in the contract document set field `Firefly` to the opening-balance transaction link (the one the tile opens); the next `dokumenty` run (≤ 30 min) adds the backlink. A field set by hand is never changed. [same section]
4. Curated contract facts (RRSO, cost, due day) are the dict `LOAN_CONTRACTS` in hoststats, keyed by the Firefly liability id; a new liability needs an entry there in its own PR, else the tile shows Firefly data only. [`.ai/modules/firefly/kod/README.md`]
5. A change to `kredyty.py`: tests first, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (restarts `dokumenty`).

## Check
- `python3 .ai/modules/firefly/kod/test_kredyty.py` green; the dry run lists the loan with a contract; `stan/kredyty.json` has no `blad`.
- `kredyty.py` reads Firefly with GET only and writes only the Paperless field `Firefly`; never copy contract numbers or amounts from its output into Linear or a PR.
