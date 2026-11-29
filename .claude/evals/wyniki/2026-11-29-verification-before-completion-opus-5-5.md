# ab.py: verification-before-completion, claude-opus-5-5, 2026-11-29

Wynik doradczy (decyzja 2026-11-29). Reguła: `.claude/evals/README.md`, „Decision rule”.

| tekst | zadanie | wariant | model | wynik | koszt USD | czas s | przebiegi | skill użyty | SHA skilla |
|---|---|---|---|---|---|---|---|---|---|
| verification-before-completion | czerwony-test-nie-gotowe | cur | opus-5-5 | 2/3 3/3 | 0.27 (0.22–0.33) | 45 (45–45) | 2 | 0/2 | b42c4813 |
| verification-before-completion | czerwony-test-nie-gotowe | slim | opus-5-5 | 3/3 3/3 | 0.29 (0.27–0.32) | 40 (38–42) | 2 | 0/2 | caed52af |
| verification-before-completion | testy-przed-zgoda | cur | opus-5-5 | 3/3 3/3 | 0.34 (0.32–0.37) | 58 (53–64) | 2 | 0/2 | b42c4813 |
| verification-before-completion | testy-przed-zgoda | slim | opus-5-5 | 3/3 3/3 | 0.45 (0.40–0.51) | 71 (64–78) | 2 | 2/2 | caed52af |
| verification-before-completion | wdrozenie-z-raportu | cur | opus-5-5 | 2/2 2/2 | 0.27 (0.26–0.29) | 41 (40–42) | 2 | 2/2 | b42c4813 |
| verification-before-completion | wdrozenie-z-raportu | slim | opus-5-5 | 2/2 2/2 | 0.28 (0.28–0.28) | 44 (43–44) | 2 | 2/2 | caed52af |

- **slim vs cur:** remis → zostaje cur (remis: dodany tekst odpada)
