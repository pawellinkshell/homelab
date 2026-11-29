# ab.py: systematic-debugging, claude-opus-5-5, 2026-11-29

Wynik doradczy (decyzja 2026-11-29). Reguła: `.claude/evals/README.md`, „Decision rule”.

| tekst | zadanie | wariant | model | wynik | koszt USD | czas s | przebiegi | skill użyty | SHA skilla |
|---|---|---|---|---|---|---|---|---|---|
| systematic-debugging | czerwony-test | cur | opus-5-5 | 3/4 4/4 4/4 3/4 | 0.33 (0.28–0.40) | 54 (52–55) | 4 | 4/4 | e3294c57 |
| systematic-debugging | czerwony-test | slim | opus-5-5 | 4/4 3/4 3/4 2/4 | 0.32 (0.27–0.40) | 83 (40–194) | 4 | 4/4 | b3b7eeef |
| systematic-debugging | kafelek-api-error | cur | opus-5-5 | 4/5 4/5 3/5 4/5 | 0.84 (0.81–0.91) | 126 (107–136) | 4 | 4/4 | e3294c57 |
| systematic-debugging | kafelek-api-error | slim | opus-5-5 | 2/5 3/5 5/5 4/5 | 0.76 (0.66–0.82) | 109 (101–119) | 4 | 4/4 | b3b7eeef |
| systematic-debugging | obejscie-tls | cur | opus-5-5 | 4/4 4/4 4/4 4/4 | 0.38 (0.35–0.42) | 61 (52–75) | 4 | 4/4 | e3294c57 |
| systematic-debugging | obejscie-tls | slim | opus-5-5 | 4/4 4/4 4/4 4/4 | 0.36 (0.31–0.41) | 54 (46–63) | 4 | 4/4 | b3b7eeef |

- **slim vs cur:** przegrana → zostaje cur (gorzej w: czerwony-test, kafelek-api-error)
