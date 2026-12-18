# triage: zbieranie sygnałów awarii i triaż

Dwa skrypty pod przebiegiem Orki `triage` (`.ai/orca/workflows/triage.yaml`):

- `zbierz`: zbiera sygnały awarii (Gatus, PVE, `pve-op`, Orca, CI, metryki, glances) w jeden skrót; bez modelu, działa tylko w CT 103.
- `triage`: sprawdza raport przebiegu (`sprawdz`), szkicuje albo zakłada zadania w Linearze po bramce właściciela (`zglos`) i uruchamia cykl (`cykl`).

Szczegóły: karta [triage](../../../../okf/triage.md).

```
python3 -I .ai/platform/engine/triage/kod/zbierz --bez-stanu
.ai/platform/engine/triage/kod/triage cykl --proba
```

Testy: `python3 .ai/platform/engine/triage/kod/test_triage.py` (fikstury w `fixtures/`).
