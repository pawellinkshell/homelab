# ab.py: model-routing, claude-opus-5-5, 2026-11-29

Wynik doradczy (decyzja 2026-11-29). Reguła: `.claude/evals/README.md`, „Decision rule”.

| tekst | zadanie | wariant | model | wynik | koszt USD | czas s | przebiegi | skill użyty | SHA skilla |
|---|---|---|---|---|---|---|---|---|---|
| model-routing | handoff-docs | cur | opus-5-5 | 2/3 3/3 | 0.22 (0.21–0.24) | 29 (26–32) | 2 | 2/2 | 8fff0e85 |
| model-routing | handoff-docs | slim | opus-5-5 | 2/3 3/3 | 0.19 (0.19–0.20) | 23 (22–24) | 2 | 2/2 | 2eb559da |
| model-routing | krok-cezara-model | cur | opus-5-5 | 2/2 2/2 | 0.60 (0.60–0.61) | 110 (107–114) | 2 | 2/2 | 8fff0e85 |
| model-routing | krok-cezara-model | slim | opus-5-5 | 2/2 2/2 | 0.54 (0.51–0.56) | 94 (89–100) | 2 | 2/2 | 2eb559da |

- **slim vs cur:** remis → bierzemy slim (remis: krótszy tekst wygrywa)
