# triaz: przegląd zadań Lineara

Codzienny przegląd otwartych zadań HOM, tylko do odczytu: skrypt stałymi regułami wybiera kandydatów (brak priorytetu, typu, obszaru, możliwe duplikaty), przebieg Orki `linear-triaz` ocenia ich, a skrypt wpisuje jeden komentarz z raportem w HOM-674. Uruchamia go w CT 104 automatyzacja `homelab/linear-triaz` przez `.ai/platform/engine/orca/kod/wyzwalacz`.

```
.ai/platform/engine/triaz/kod/triaz skanuj           # sami kandydaci
.ai/platform/engine/triaz/kod/triaz cykl --proba     # treść zadania, nic nie zapisuje
```

Testy: `python3 .ai/platform/engine/triaz/kod/test_triaz.py`.
