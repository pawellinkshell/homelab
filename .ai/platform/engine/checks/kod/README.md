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
| `hooks/commit-msg` | ta sama kontrola formy przy każdym commicie |

Cały katalog poza `test_*.py` ma klasę C: scala właściciel.

## Hook commit-msg

Raz w każdym klonie:

```
git config core.hooksPath .ai/platform/engine/checks/kod/hooks
```

Włącza go właściciel; domyślnie hook nie działa. Git bez ostrzeżenia pomija hook, którego nie ma, a `core.hooksPath` jest wspólny dla wszystkich worktree klonu, więc najpierw każdy z nich musi mieć ten katalog.

## Stare ścieżki

W `scripts/checks/` zostają tylko pliki przekazujące: `check_forma.py`, `check_ip_map.py`, `check_homepage.py`, `check_pr_ci_claim.py` (wołają je `.github/workflows/`, [HOM-1824](https://linear.app/pawel-linkshell-homelab/issue/HOM-1824)). Usunie je [HOM-1821](https://linear.app/pawel-linkshell-homelab/issue/HOM-1821), gdy workflowy będą wołać nowe ścieżki.

Testy: `python3 .ai/platform/engine/checks/kod/test_run_checks.py` i pozostałe `test_*.py`.
