# raport: sprawdzacz raportu końcowego

Sprawdza raport końcowy agenta według polityki Clean Agent (M6): części Zmiany / Weryfikacja / Otwarte, jeden status z listy polityki, przy `gotowe` SHA. `.ai/platform/engine/pr-flow/kod/linear comment --raport` uruchamia go przed zapisem i przy błędzie nic nie pisze.

```
.ai/platform/engine/raport/kod/raport check plik.md
.ai/platform/engine/raport/kod/raport check -      # tekst ze stdin
```

Testy: `python3 .ai/platform/engine/raport/kod/test_raport.py`.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu sesje biorą poprzednią wersję ze swojego worktree, a zadania CT 103 z worktree `main-ro`, który każdy timer `ct103-*` odświeża przed startem. Na hostach nie ma czego cofać. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
