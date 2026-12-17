---
name: category-rules
description: Changes the Firefly categories, tags and rules generated from the table in .ai/modules/firefly/kod/finanse/kategorie.py, reports coverage first and applies only with --apply; run when the owner wants a payee categorised differently, coverage drops, or the local partner and income rules change.
---

# Procedure: categories and rules

Unit of work: `.ai/modules/firefly/kod/finanse/kategorie.py` (rule groups „Kategorie i tagi” and „Reguły z pliku lokalnego”). Not deployed; run by hand in CT 103 from the repo. Module card: [card.md](@/card.md).

## When
- The owner asks for a payee to get another category, a new category or tag, or the coverage of the last 12 months falls below the 90% goal. [`.ai/modules/firefly/kod/README.md` „Kategorie i tagi”]

## Steps
1. Token: `read -rs FIREFLY_TOKEN && export FIREFLY_TOKEN` (owner's personal access token). [`kategorie.py` docstring]
2. Report only: `python3 .ai/modules/firefly/kod/finanse/kategorie.py [--top N]`: share of spending with a category, the largest payees without one, patterns that match two categories.
3. Edit the table in `kategorie.py` (PR). Pattern syntax: `text` contains, `^text` starts with, `=text` exact, `d:text` description; letters outside ASCII match case-sensitively, so add both spellings. The first matching row wins. [docstring]
4. Names of people or the employer never go into the table: they live in the local file `~/.config/homelab/finanse.json` (600, env `FINANSE_LOCAL`), keys `partnerka` and `przychody`; no amounts in rules. [docstring; `.ai/modules/firefly/kod/README.md` „Reguły z pliku lokalnego”]
5. After the PR is merged: `--apply` creates missing categories and tags, replaces the rules and fires them over the whole history (minutes). It overwrites a hand-set category wherever a pattern matches: tell the owner before running. `--apply --local-only` replaces only the local group. [`.ai/modules/firefly/kod/README.md`]

## Check
- The report after `--apply` shows the expected coverage and no double match for the changed payee.
- `python3 .ai/modules/firefly/kod/finanse/test_kategorie_lokalne.py` and `test_finanse.py` green after a change to the script.
- Never commit the local rules file or report lines with names.
