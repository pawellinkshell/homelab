---
name: city-break-fares
description: Runs or repairs the weekly city break fare pass loty.py (Travelpayouts prices_for_dates for every origin in dojazdy.json and city in kierunki.json, route medians, best candidates to stan/city-break.json, extra routes from airline promo mail subjects); renews its token through the owner and changes the destination list; run when no candidates appear in city-break.json, the pass stops on 401, or a destination is added or removed.
---

# Procedure: city break fares

Unit of work: `.ai/modules/poczta/kod/loty.py` with `.ai/modules/poczta/kod/kierunki.json` (run by the `odsiew` loop on the summary day before the summary; state key `loty`). Module card: [card.md](@/card.md); detail facts: [mail-travel](../../../../okf/mail-travel.md); host: [CT 101](okf:infra/compute/docker).

## When
- `stan/city-break.json` has no fresh candidates after the summary day, or the state shows a 401 or the third failed attempt (meta `loty_proby`). [`.ai/modules/poczta/kod/README.md` „City break”]
- The owner wants a destination added or removed.

## Steps
1. One run now, prints the summary and the candidates: `docker exec poczta-odsiew python3 /app/loty.py raz`. Answers are cached 3 days in `stan/travelpayouts.json`, so a repeat in the same week asks nothing new. [`loty.py` docstring; `.ai/modules/poczta/kod/README.md` „City break”]
2. No token or 401: owner step („Dla właściciela” in HOM-172): free partner account on travelpayouts.com, then in CT 101 `read -rs H && printf '%s' "$H" > /opt/poczta/sekrety/odsiew/travelpayouts; unset H`, `chmod 600`, `chown 1000:1000`. The token goes only in the header `X-Access-Token`, never in a URL or log. [`.ai/modules/poczta/kod/README.md` „City break”; `loty.py` docstring]
3. Destinations: edit `kierunki.json` (IATA city code + name). Requests per run = origins × cities × `MIESIACE` (3), budget `MAX_ZAPYTAN` 400, 1 s apart; more cities need a budget check in the same PR. [`loty.py:50-57`; `kierunki.json` `opis`]
4. Mail signals: promo senders `NADAWCY_PROMO` must stay in the rule tree (a test checks); only subjects are read, locally; extra routes have their own budget `MAX_ZAPYTAN_MAILE` 60. [`loty.py` docstring; mail-travel]
5. Only airport codes and months leave home; nothing is ever bought. Code or table change: PR, deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (restarts `odsiew`). Hotels for the candidates: [city-break-hotels](@/skills/city-break-hotels/SKILL.md).

## Check
- `python3 .ai/modules/poczta/kod/test_loty.py`, `python3 .ai/modules/poczta/kod/test_wyjazdy.py`.
- `loty.py raz` ends without a token error and `city-break.json` holds up to 6 candidates with `mediany`.
