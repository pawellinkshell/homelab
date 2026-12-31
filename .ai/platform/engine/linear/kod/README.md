# linear: porządek w Linearze

Darmowy plan Lineara ma limit aktywnych zadań. Liczą się też zadania zamknięte, dopóki nie trafią do archiwum. Dlatego automat w CT 103 sam archiwizuje zamknięte zadania co 6 godzin. Nikt nie pyta o to właściciela ([HOM-2192](https://linear.app/pawel-linkshell-homelab/issue/HOM-2192)).

- `porzadek`: jeden przebieg. Archiwizuje zamknięte zadania, a potem zakłada te, których Linear wcześniej nie przyjął przez limit.
- `porzadek stan`: jedna linia do dziennego raportu dla właściciela.
- `porzadek swiezosc`: błąd, gdy ostatni przebieg jest starszy niż 13 godzin.
- `archiwum.py`: reguły archiwizacji. Tych samych używa `linear archiwizuj-zakonczone`.

Dokładne reguły i powody zatrzymania zadania są w karcie [linear](../card.md).

## Co trafia do archiwum

Zadania w stanie Done, Canceled albo Duplicate, zamknięte i bez nowego komentarza od co najmniej 24 godzin. Zostają zadania:

- z etykietą `czeka-na-właściciela` albo z prośbą do właściciela dodaną po zamknięciu (zdjęcie etykiety kończy tę prośbę);
- nad którymi ktoś pracuje: jest otwarty PR albo gałąź ze zmianą z ostatnich 7 dni;
- z otwartym podzadaniem;
- jedno zadanie z tygodniowym podsumowaniem audytu.

Gdy po sprzątaniu zostaje co najmniej 235 aktywnych zadań, automat robi drugie przejście i czeka już tylko 12 godzin od zamknięcia. Jeden przebieg archiwizuje najwyżej 150 zadań. Otwartych zadań automat nie rusza i niczego nie usuwa.

## Alarm

Powiadomienie na iPhone przychodzi, gdy przebieg się nie uda, gdy przebiegów brakuje od ponad 13 godzin albo gdy po sprzątaniu zostaje co najmniej 255 aktywnych zadań (najwyżej raz na dobę). Każdy przebieg zapisuje w dzienniku zdarzeń wpis `planning.tracker.tidied`: co zarchiwizował, co zostało i dlaczego.

## Cofnięcie archiwizacji

Archiwum niczego nie kasuje. W CT 103:

```
cd ~/homelab/.claude/worktrees/main-ro
grep planning.tracker.tidied ~/.local/state/homelab/zdarzenia.jsonl | tail -1
.ai/platform/engine/pr-flow/kod/linear przywroc HOM-1 HOM-2
```

Przywrócone zadanie trzeba otworzyć albo dać mu etykietę `czeka-na-właściciela`. Inaczej następny przebieg znowu je zarchiwizuje, bo spełnia reguły.

## Zatrzymanie i wycofanie

Zatrzymanie automatu (root w CT 103): `systemctl disable --now ct103-linear.timer`. Dopóki timer stoi, zadanie `higiena` codziennie zgłasza brak przebiegu.

Wycofanie zmiany: `git revert` commita w nowym PR. Po scaleniu CT 103 bierze poprzednią wersję z worktree `main-ro`, który każdy timer `ct103-*` odświeża przed startem. Działanie po zmianie pokazuje test smoke `linear`: ostatni przebieg w dzienniku ma najwyżej 3 dni. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).

Testy: `python3 .ai/platform/engine/linear/kod/test_archiwum.py`, `test_porzadek.py`.
