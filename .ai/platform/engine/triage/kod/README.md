# triage: zbieranie sygnałów awarii i triaż

Dwa skrypty pod przebiegiem Orki `triage` (`.ai/orca/workflows/triage.yaml`):

- `zbierz`: zbiera sygnały awarii (Gatus, PVE, `pve-op`, Orca, CI, metryki, glances) w jeden skrót; bez modelu. Działa w CT 103 i CT 104, na laptopie odmawia (kod 69).
- `triage`: sprawdza raport przebiegu (`sprawdz`), wypisuje szkic zadań, a zakłada je w Linearze tylko z `--tak` (`zglos`), i prowadzi cykl (`cykl`): start przebiegu, a po zgodzie właściciela w bramce założenie zadań.

Szczegóły: karta [triage](../../../../okf/triage.md).

```
python3 -I .ai/platform/engine/triage/kod/zbierz --bez-stanu
.ai/platform/engine/triage/kod/triage cykl --proba
```

Testy: `python3 .ai/platform/engine/triage/kod/test_triage.py` (fikstury w `fixtures/`).

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu następny przebieg `triage` bierze poprzednią wersję ze swojego worktree. Na hostach nie ma czego cofać. Zadania już założone w Linearze zostają. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
