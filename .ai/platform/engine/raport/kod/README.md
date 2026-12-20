# raport: sprawdzacz raportu końcowego

Sprawdza raport końcowy agenta według polityki Clean Agent (M6): części Zmiany / Weryfikacja / Otwarte, jeden status z listy polityki, przy `gotowe` SHA. `.ai/platform/engine/pr-flow/kod/linear comment --raport` uruchamia go przed zapisem i przy błędzie nic nie pisze.

```
.ai/platform/engine/raport/kod/raport check plik.md
.ai/platform/engine/raport/kod/raport check -      # tekst ze stdin
```

Testy: `python3 .ai/platform/engine/raport/kod/test_raport.py`.
