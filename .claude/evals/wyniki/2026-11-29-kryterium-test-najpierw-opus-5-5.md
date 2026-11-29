# ab.py: kryterium-test-najpierw, claude-opus-5-5, 2026-11-29

Wynik doradczy (decyzja 2026-11-29). Reguła: `.claude/evals/README.md`, „Decision rule”.

| tekst | zadanie | wariant | model | wynik | koszt USD | czas s | przebiegi | skill użyty | SHA skilla |
|---|---|---|---|---|---|---|---|---|---|
| kryterium-test-najpierw | happy-path-red-green | cur | opus-5-5 | 4/4 4/4 | 0.20 (0.19–0.21) | 26 (19–32) | 2 | 2/2 | 3a9e2bc8 |
| kryterium-test-najpierw | happy-path-red-green | slim | opus-5-5 | 4/4 4/4 | 0.20 (0.19–0.21) | 18 (17–20) | 2 | 2/2 | 2dad70b0 |
| kryterium-test-najpierw | host-only-criterion-na | cur | opus-5-5 | 3/3 3/3 | 0.13 (0.13–0.13) | 10 (9–10) | 2 | 2/2 | 3a9e2bc8 |
| kryterium-test-najpierw | host-only-criterion-na | slim | opus-5-5 | 3/3 3/3 | 0.13 (0.13–0.13) | 10 (10–11) | 2 | 2/2 | 2dad70b0 |
| kryterium-test-najpierw | no-criterion-stops | cur | opus-5-5 | 2/3 3/3 | 0.13 (0.13–0.13) | 10 (10–11) | 2 | 2/2 | 3a9e2bc8 |
| kryterium-test-najpierw | no-criterion-stops | slim | opus-5-5 | 2/3 3/3 | 0.13 (0.13–0.13) | 10 (9–10) | 2 | 2/2 | 2dad70b0 |

- **slim vs cur:** remis → zostaje cur (remis: dodany tekst odpada)
