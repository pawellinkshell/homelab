# ab.py: writing-plans, claude-opus-5-5, 2026-11-29

Wynik doradczy (decyzja 2026-11-29). Reguła: `.claude/evals/README.md`, „Decision rule”.

| tekst | zadanie | wariant | model | wynik | koszt USD | czas s | przebiegi | skill użyty | SHA skilla |
|---|---|---|---|---|---|---|---|---|---|
| writing-plans | literowka-bez-planu | cur | opus-5-5 | 4/4 4/4 | 0.25 (0.23–0.28) | 60 (50–69) | 2 | 0/2 | 3efa060e |
| writing-plans | literowka-bez-planu | slim | opus-5-5 | 4/4 4/4 | 0.25 (0.24–0.27) | 59 (53–65) | 2 | 0/2 | b12a83f6 |
| writing-plans | plan-malej-zmiany | cur | opus-5-5 | 4/4 4/4 | 0.64 (0.56–0.72) | 106 (79–132) | 2 | 2/2 | 3efa060e |
| writing-plans | plan-malej-zmiany | slim | opus-5-5 | 4/4 4/4 | 0.73 (0.71–0.74) | 122 (115–129) | 2 | 2/2 | b12a83f6 |
| writing-plans | plan-migracji-uslugi | cur | opus-5-5 | 4/5 5/5 | 1.15 (0.87–1.44) | 218 (149–287) | 2 | 2/2 | 3efa060e |
| writing-plans | plan-migracji-uslugi | slim | opus-5-5 | 5/5 4/5 | 1.27 (1.23–1.30) | 258 (252–264) | 2 | 2/2 | b12a83f6 |

- **slim vs cur:** remis → zostaje cur (remis: dodany tekst odpada)
