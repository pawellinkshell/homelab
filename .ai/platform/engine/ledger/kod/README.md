# ledger: dziennik zdarzeń fabryki

Skrypty wspólnego dziennika zdarzeń agentów w CT 103. Opis dla właściciela jest w [.ai/platform/standards/handoff/README.md](../../../standards/handoff/README.md), a fakty dla agentów w [karcie ledger](../card.md).

| Skrypt | Co robi |
|---|---|
| `zdarzenie` | dopisuje zdarzenie i czyta dziennik (stan zadania, lista, historia, noc, metryki) |
| `zdarzenia-hostow` | co 15 minut importuje wdrożenia, kroki nocnej kopii i przebiegi Orca, a w razie kłopotu z kopią wysyła alarm na telefon |
| `emisja.py` | biblioteka: jedno zdarzenie zapisane z innego skryptu |

Skryptów nie trzeba wdrażać: działają z kopii `main` w CT 103. Przykład odczytu:

```
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie lista -n 20
```

Testy: `python3 -m unittest discover -s .ai/platform/engine/ledger/kod`.

## Alarmy na telefon (HOM-2267)

`zdarzenia-hostow cykl` wysyła powiadomienia tym samym webhookiem Home Assistanta co `pr-powiadomienia`. Każdy alarm przychodzi raz. Gdy wysyłka się nie uda, zostaje ostrzeżenie w dzienniku zadania, a następny przebieg ją ponawia; wynik zadania się nie zmienia.

| Alarm | Kiedy | Co zrobić |
|---|---|---|
| Gniazdko ASUS-a bez łączności | od 18:00 do północy, gdy gniazdko listwy jest `unavailable` co najmniej 45 minut albo Home Assistant go nie zna; raz na dzień | poprawić gniazdko, nacisnąć na nim przycisk, sprawdzić, czy listwa ma prąd |
| Nocna kopia: problem | po 07:30, gdy w nocy brakuje kroku albo krok ma błąd; raz na noc, także przy otwartym zgłoszeniu w Linear | `zdarzenie noc RRRR-MM-DD` pokazuje kroki; dalej zgłoszenie w Linear |

- Próg 45 minut: droga przez Matter bywa dłuższa niż 30 minut, a 60 minut przegapiłoby awarię z 31.12 (zanik o 19:33, ostatnie sprawdzenie przed budzeniem o 20:30).
- Zanik po około 19:45 daje alarm dopiero po budzeniu o 20:40, ale przed nocnym o 01:00. Restart Home Assistanta liczy te 45 minut od nowa.
- Gniazdko w stanie `off` to zwykły stan poza oknem kopii, więc nie wysyła niczego. Po powrocie łączności gniazdko może zostać wyłączone; tego alarm nie wykrywa.
- Nie ma oznaczenia „tej nocy celowo bez kopii”: taka noc też da alarm.
- Gdy w danym przebiegu nie uda się odczyt kroków kopii, alarm o nocy czeka na następny przebieg.

Wysłane alarmy zapisuje `~/.local/state/homelab/zdarzenia-hostow-alarmy.json`. Podgląd bez wysyłania: `zdarzenia-hostow cykl --dry-run`.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu CT 103 bierze poprzednią wersję z worktree `main-ro`, który każdy timer `ct103-*` odświeża przed startem. Dziennik jest tylko dopisywany, więc wpisy zostają. Działanie po zmianie pokazuje test smoke `ledger`: ostatnie zdarzenie dopisane przez `zdarzenia-hostow` ma najwyżej 4 dni. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
