# higiena: przegląd higieny repo i audyt po scaleniu

Dwa skrypty uruchamiane codziennie o 07:10 w CT 103 przez `ct103-zadanie higiena` (z main-ro):

- `higiena cykl`: raz w tygodniu (albo po 10 scalonych PR) szuka duplikatów, nieużywanych plików, nieaktualnych kart; przebieg Orki `higiena` potwierdza kandydatów, a skrypt zakłada jedno zadanie w Linearze.
- `po_scaleniu.py cykl`: szuka scalonych PR bez recenzji, niewdrożonych i ze sprzeczną etykietą. PR-y, które czekają na wdrożenie tego samego stosu, dają jedno zadanie w Linearze; PR wymieniony w otwartym zadaniu wdrożenia tego stosu nie daje żadnego. Nie daje go też PR starszy niż najstarsza niewdrożona zmiana stosu według `pve-op drift`, chyba że ma plik, którego `drift` nie porównuje. Gdy wszystko jest już zgodne z `main`, zadanie mówi, że do sprawdzenia została sama etykieta, i wymienia te pliki.

Opis dla właściciela: [.ai/infra/compute/claude/kod/README.md](../../../../infra/compute/claude/kod/README.md) (części o przeglądzie higieny i audycie po scaleniu). Oba działają tylko w CT 103.

```
.ai/platform/engine/higiena/kod/higiena skanuj
.ai/platform/engine/higiena/kod/higiena cykl --proba
python3 .ai/platform/engine/higiena/kod/po_scaleniu.py cykl --proba
```

Testy: `python3 .ai/platform/engine/higiena/kod/test_higiena.py`, `test_po_scaleniu.py`.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu CT 103 bierze poprzednią wersję z worktree `main-ro`, który każdy timer `ct103-*` odświeża przed startem. Zadania założone już w Linearze zostają. Działanie po zmianie pokazuje test smoke `higiena`: ostatni raport higieny w dzienniku zdarzeń ma najwyżej 12 dni. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
