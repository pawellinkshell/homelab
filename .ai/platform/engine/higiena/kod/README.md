# higiena: przegląd higieny repo i audyt po scaleniu

Dwa skrypty uruchamiane codziennie o 07:10 w CT 103 przez `ct103-zadanie higiena` (z main-ro):

- `higiena cykl`: raz w tygodniu (albo po 10 scalonych PR) szuka duplikatów, nieużywanych plików, nieaktualnych kart; przebieg Orki `higiena` potwierdza kandydatów, a skrypt zakłada jedno zadanie w Linearze.
- `po_scaleniu.py cykl`: szuka scalonych PR bez recenzji, niewdrożonych i ze sprzeczną etykietą.

Opis dla właściciela: [.ai/infra/compute/claude/kod/README.md](../../../../infra/compute/claude/kod/README.md) (części o przeglądzie higieny i audycie po scaleniu). Oba działają tylko w CT 103.

```
.ai/platform/engine/higiena/kod/higiena skanuj
.ai/platform/engine/higiena/kod/higiena cykl --proba
python3 .ai/platform/engine/higiena/kod/po_scaleniu.py cykl --proba
```

Testy: `python3 .ai/platform/engine/higiena/kod/test_higiena.py`, `test_po_scaleniu.py`.
