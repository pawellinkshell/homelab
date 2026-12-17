---
name: cash-flow-report
description: Produces the monthly cash-flow view (Markdown on stdout, optional Sankey HTML) from Firefly with .ai/modules/firefly/kod/finanse/przeplywy.py, read-only; run when the owner asks where a month's money came from and went, or after a change to przeplywy.py.
---

# Procedure: monthly cash-flow report

Unit of work: `.ai/modules/firefly/kod/finanse/przeplywy.py` (GET requests only, nothing fetched from the internet). Not deployed; run by hand in CT 103 from the repo. Module card: [card.md](@/card.md).

## When
- The owner asks for a month's income, spending, instalments and savings, or the counting rules change.

## Steps
1. Token: `read -rs FIREFLY_TOKEN && export FIREFLY_TOKEN` (owner's personal access token, read-only use). [`.ai/modules/firefly/kod/README.md` „Miesięczny widok przepływów”]
2. `python3 .ai/modules/firefly/kod/finanse/przeplywy.py [YYYY-MM] [--html FILE]`; no month = the previous one. Write `--html` outside the repo (e.g. `~/przeplywy-YYYY-MM.html`, mode 600). [`przeplywy.py` docstring]
3. Counting rules to keep in mind when reading or changing it: own transfers are netted, never income or spending; category „Kredyty i raty” joins instalments; „Rozliczenia z partnerką” is shown apart; tag `wspólne z partnerką` is only summed per category; opening balances and reconciliations are skipped; each account is balanced with „Zostaje na kontach” or „Z salda kont”. [docstring]
4. Give the owner the file path; never paste amounts or names into Linear or a PR.

## Check
- Both sides of the report have the same total; foreign-currency transfers without a PLN amount are counted in the report's skip line.
- `python3 .ai/modules/firefly/kod/finanse/test_przeplywy.py` green after a change.
