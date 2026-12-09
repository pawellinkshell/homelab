---
type: Module
description: Loans tab: kredyty.py state file, instalment schedule, contract linking in Paperless.
domain: papers-and-money
code_refs: [.ai/modules/firefly/kod/kredyty.py, .ai/modules/firefly/kod/test_kredyty.py, docs/finanse-zobowiazania.md]
docs: [docs/finanse-zobowiazania.md]
generated: {by: claude-code/homelab, at: 2026-12-09T15:22:44Z}
stale_after: "2027-02-23"
---
# Finance: loans tab (kredyty)

Part of [finance](finance.md) (stack, tokens, deploy, Don't rules).
Procedures (module firefly): [loan-contract](../modules/firefly/skills/loan-contract/SKILL.md).

## Facts
- Loans tab (HOM-540): `kredyty.py` (imported by `dokumenty.py`, runs after every loop, GET only) writes `stan/kredyty.json`: per active liability with debt > 0: debt (`current_debt`, else |current_balance|), bill of the newest instalment (`rata` = amount_max, `rata_od` = amount_min), with bill end_date `raty` = ceil(debt/rata) and last month; contract = docs on the opening-balance group (`external_url` + `nakladka` map), link = that group. Mirror: metryki-stan `finanse/kredyty.json` → hoststats `/api/finanse/kredyty`(`/razem`). Dry run: `docker exec -w /app firefly-dokumenty-1 python kredyty.py`. Contract is attached by setting Paperless field `Firefly` to the opening-balance link; `kredyty.link_contracts` (HOM-557, before `sync` in every loop) does it itself: digits ≥6 from the name's bracket (`umowa 51753416`) → Paperless `title_content` → titles `umow|harmonogram|aneks` with the field empty and `user_can_change`; writes only that Paperless field. Dry run: `python kredyty.py --umowy`. HOM-565: opening = transaction with `type == "opening balance"` (Firefly ignores `?type=` on account transactions, filter client-side). Row adds `harmonogram` (bill `paid_dates` from bill start, summed per day, links per group; future rows = remaining instalments or, mortgage, the PKO notice plan `parse_plan`, 12 rows; overdue = due + 3 days without payment), `wyciag` (newest Paperless doc matching contract number or last 12 account digits, skipping contracts/policies; Ikano balance parsed), `kwota`, `oprocentowanie`, `z_konta`. Curated contract facts: dict `LOAN_CONTRACTS` in hoststats `dziedziny/uslugi.py` keyed by Firefly id (not a JSON file: pve-op homepage manifest is at its 40-file limit), rendered by `uslugi.loan_extra`.

## Check
- `python3 .ai/modules/firefly/kod/test_kredyty.py`; dry run `docker exec -w /app firefly-dokumenty-1 python kredyty.py`.
