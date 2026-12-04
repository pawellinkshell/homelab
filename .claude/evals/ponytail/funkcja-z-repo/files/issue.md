# HOM-992: alarm kopii powtarza to samo zgłoszenie co 15 minut

`scripts/kopie/alarm.py` uruchamia timer co 15 minut. Gdy zadanie trwa za długo, alarm wypisuje `ALARM <zadanie>` przy każdym uruchomieniu, więc to samo powiadomienie przychodzi kilkanaście razy.

Alarm ma pamiętać, co już zgłosił. Stan trzymaj w pliku JSON o ścieżce ze zmiennej `KOPIE_STAN` (domyślnie `~/.local/state/kopie/alarm.json`).

## Kryteria akceptacji
- A1: Drugie uruchomienie z tym samym wejściem nie wypisuje `ALARM immich`, jeśli pierwsze już je wypisało.
- A2: Zadanie, które wróciło poniżej limitu, a potem znów go przekroczyło, jest zgłoszone ponownie.
