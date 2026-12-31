# triaz: przegląd zadań Lineara

Codzienny przegląd otwartych zadań HOM, tylko do odczytu: skrypt stałymi regułami wybiera kandydatów (brak priorytetu, typu, obszaru, możliwe duplikaty), przebieg Orki `linear-triaz` ocenia ich, a skrypt wpisuje jeden komentarz z raportem w HOM-674. Uruchamia go w CT 104 automatyzacja `homelab/linear-triaz` przez `.ai/platform/engine/orca/kod/wyzwalacz`.

```
.ai/platform/engine/triaz/kod/triaz skanuj           # sami kandydaci
.ai/platform/engine/triaz/kod/triaz cykl --proba     # treść zadania, nic nie zapisuje
```

Testy: `python3 .ai/platform/engine/triaz/kod/test_triaz.py`.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu następny przebieg w CT 104 bierze poprzednią wersję z `main`. Komentarz z raportem w Linearze zostaje. Działanie po zmianie pokazuje test smoke `triaz`: ostatni zakończony przebieg `linear-triaz` ma najwyżej 16 dni. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
