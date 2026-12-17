---
name: city-break-hotels
description: Runs or repairs the city break scoring and hotel step of wyjazdy.py (claude -p with web search for the top candidates, door-to-door scoring, weekly summary section) and updates the ground cost table dojazdy.json after the quarterly check; run when the summary has no ✈️ City break section although candidates exist, the quarterly check comment on HOM-172 proposes new prices, or scoring thresholds change.
---

# Procedure: city break hotels and ground costs

Unit of work: `.ai/modules/poczta/kod/wyjazdy.py` (scoring, `noclegi()`, `przeglad_dojazdow()`, section of the summary) with `.ai/modules/poczta/kod/dojazdy.json`. Module card: [card.md](@/card.md); detail facts: [mail-travel](../../../../okf/mail-travel.md); host: [CT 101](okf:infra/compute/docker). Commands run as `docker exec poczta-odsiew python3 /app/odsiew.py …`.

## When
- Candidates in `stan/city-break.json` have no `hotel` after the summary day, or the section is empty. [`.ai/modules/poczta/kod/README.md` „Noclegi”]
- The quarterly check comments on HOM-172 (also `stan/dojazdy-przeglad.json`) with proposed ground cost changes.
- The owner wants other thresholds (`PROG` 25%, `MIN_OSZCZEDNOSC` 150 zł, `NOCE` 2–4, `MAX_PROPOZYCJI` 3). [`wyjazdy.py:30-38`]

## Steps
1. Hotels now: `noclegi` asks Claude (web search and fetch tools only, model `ODSIEW_NOCLEGI_MODEL`, default `sonnet`) for the top 3 candidates without a hotel; it counts toward the week's 3 calls (meta `noclegi_proby`). Only city, dates, nights and adults leave home. `{"none": true}` stores `hotel: null` and is not asked again. [`wyjazdy.py` docstring; mail-travel]
2. Claude errors use the same token as the rule review (`sekrety/odsiew/claude`); renewal is the owner step in [rule-review](@/skills/rule-review/SKILL.md). Never OpenRouter or an API key.
3. Ground cost table: print the check without writing: `noclegi --dojazdy`; current table: `python3 .ai/modules/poczta/kod/wyjazdy.py dojazdy [--noce N]`. The table never changes by itself: apply accepted numbers by PR with a new `sprawdzono` date (the check skips a quarter whose `sprawdzono` is current). [`.ai/modules/poczta/kod/README.md` „City break” „Przegląd tabeli dojazdów”; `wyjazdy.py:437-497`]
4. Scoring or section change: edit `wyjazdy.py`, tests, PR, deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (restarts `odsiew`). Fares come from [city-break-fares](@/skills/city-break-fares/SKILL.md). Nothing is ever bought.

## Check
- `python3 .ai/modules/poczta/kod/test_wyjazdy.py`, `python3 .ai/modules/poczta/kod/test_noclegi.py` (fake `claude` binary).
- `zestawienie` (preview) shows the ✈️ section with up to 3 proposals, each with a hotel line.
