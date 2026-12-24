# checks: kontrole repo

`run_checks.py` uruchamia kontrole i testy, które macierz (`.ai/verifiability-matrix.json`) przypisuje zmienionym plikom. Używają go CI, recenzja, hooki i agent przed PR.

```
python3 .ai/platform/engine/checks/kod/run_checks.py            # zmiany względem origin/main
python3 .ai/platform/engine/checks/kod/run_checks.py --all      # wszystko
```

| Plik | Co robi |
|---|---|
| `run_checks.py`, `matrix.py` | wybór i uruchomienie kontroli z macierzy |
| `check_*.py` | pojedyncze kontrole; opis na początku każdego pliku |
| `check_forma.py`, `forma.json` | forma commitów i opisu PR |
| `check_isolation.py`, `isolation_known.json` | izolacja modułów i lista znanych naruszeń |
| `leaf_known.json` | pliki `AGENT.md` i `DEPLOY.md` modułów, które nie mają jeszcze nowej formy (sprawdza `check_okf.py`, [HOM-1989](https://linear.app/pawel-linkshell-homelab/issue/HOM-1989)); lista tylko się kurczy |
| `hooks/commit-msg` | ta sama kontrola formy przy każdym commicie |

Cały katalog poza `test_*.py` ma klasę C: scala właściciel.

## Izolacja modułów (HOM-1987)

`check_isolation.py` działa przy każdej zmianie i pilnuje, żeby moduł nie sięgał do innego modułu: importem, ścieżką, wolumenem, `env_file`, siecią, adresem ani tokenem. `.ai/infra/`, smoke, Homepage i metryki nie mogą też wymieniać modułów z nazwy. Wyjątek to generowany blok `PUBLISHED` w `stan.py` modułu `metryki`: może wymieniać moduły tylko wtedy, gdy zgadza się 1:1 z wynikiem `published.py`. Inny blok to błąd, którego lista nie wyłączy (HOM-1996); napraw go przez `python3 .ai/modules/metryki/kod/published.py --write`.

Dzisiejsze naruszenia są w `isolation_known.json` (`plik → reguła → cel`). Lista tylko się kurczy:

- nowe naruszenie: popraw kod, nie dopisuj go do listy (wpis wymaga PR klasy C, scala właściciel);
- wyjątek: kafelek, Gatus i smoke nowej aplikacji są obowiązkowe (`CLAUDE.md`), a wymieniają ją z nazwy, więc ich wpisy dochodzą do listy w PR-ze tej aplikacji i scala go właściciel;
- naprawione naruszenie: usuń jego wpis w tym samym PR, inaczej kontrola jest czerwona. Taki PR też ma klasę C.

Lista nie zwalnia z: zapisu w `/opt/pub` poza własnym podkatalogiem, `metryki-rozmiary` bez `network_mode: none`, z `extends`, `volumes_from` lub zapisem poza własnym katalogiem oraz dwóch modułów z tym samym `state.owns`.

## Hook commit-msg

Raz w każdym klonie:

```
git config core.hooksPath .ai/platform/engine/checks/kod/hooks
```

Włącza go właściciel; domyślnie hook nie działa. Git bez ostrzeżenia pomija hook, którego nie ma, a `core.hooksPath` jest wspólny dla wszystkich worktree klonu, więc najpierw każdy z nich musi mieć ten katalog.

## Stare ścieżki

Testy: `python3 .ai/platform/engine/checks/kod/test_run_checks.py` i pozostałe `test_*.py`.
