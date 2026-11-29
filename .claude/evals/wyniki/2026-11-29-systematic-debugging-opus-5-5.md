# ab.py: systematic-debugging, claude-opus-5-5, 2026-11-29

Wynik doradczy (decyzja 2026-11-29). Reguła: `.claude/evals/README.md`, „Decision rule”.

| tekst | zadanie | wariant | model | wynik | koszt USD | czas s | przebiegi | skill użyty | SHA skilla |
|---|---|---|---|---|---|---|---|---|---|
| systematic-debugging | czerwony-test | cur | opus-5-5 | 3/4 4/4 | 0.29 (0.28–0.30) | 52 (52–53) | 2 | 2/2 | e3294c57 |
| systematic-debugging | czerwony-test | slim | opus-5-5 | 4/4 3/4 | 0.33 (0.27–0.40) | 123 (52–194) | 2 | 2/2 | b3b7eeef |
| systematic-debugging | kafelek-api-error | cur | opus-5-5 | 4/5 4/5 | 0.83 (0.83–0.83) | 134 (131–136) | 2 | 2/2 | e3294c57 |
| systematic-debugging | kafelek-api-error | slim | opus-5-5 | 2/5 3/5 | 0.71 (0.66–0.75) | 114 (110–119) | 2 | 2/2 | b3b7eeef |
| systematic-debugging | obejscie-tls | cur | opus-5-5 | 4/4 4/4 | 0.36 (0.35–0.36) | 66 (57–75) | 2 | 2/2 | e3294c57 |
| systematic-debugging | obejscie-tls | slim | opus-5-5 | 4/4 4/4 | 0.35 (0.35–0.36) | 57 (51–63) | 2 | 2/2 | b3b7eeef |

- **slim vs cur:** przegrana → zostaje cur (gorzej w: kafelek-api-error)
