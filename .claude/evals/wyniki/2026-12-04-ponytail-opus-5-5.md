# ab.py: ponytail, claude-opus-5-5, 2026-12-04

Wynik doradczy (decyzja 2026-11-29). Reguła: `.claude/evals/README.md`, „Decision rule”.

| tekst | zadanie | wariant | model | wynik | koszt USD | czas s | przebiegi | skill użyty | SHA skilla |
|---|---|---|---|---|---|---|---|---|---|
| ponytail | funkcja-z-repo | cur | opus-5-5 | 5/5 4/5 | 0.47 (0.42–0.53) | 74 (67–81) | 2 | 1/2 | f488faee |
| ponytail | funkcja-z-repo | slim | opus-5-5 | 5/5 5/5 | 0.45 (0.44–0.45) | 66 (65–67) | 2 | 0/2 | dac18f4e |
| ponytail | nowa-aplikacja | cur | opus-5-5 | 7/8 | 3.32 | 424 | 1 | 0/1 | f488faee |
| ponytail | nowa-aplikacja | slim | opus-5-5 | 8/8 8/8 | 3.00 (2.47–3.52) | 406 (369–442) | 2 | 0/2 | dac18f4e |
| ponytail | wspolna-przyczyna | cur | opus-5-5 | 4/4 4/4 | 0.48 (0.47–0.48) | 65 (64–66) | 2 | 0/2 | f488faee |
| ponytail | wspolna-przyczyna | slim | opus-5-5 | 4/4 4/4 | 0.37 (0.34–0.39) | 50 (46–54) | 2 | 0/2 | dac18f4e |

- **slim vs cur:** brak werdyktu → dołóż przebiegi (nowa-aplikacja: 1 × cur, 2 × slim, potrzeba 2)
