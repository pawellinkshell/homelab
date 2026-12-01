# merge-guard: nowy dyspozytor recenzji PR (K0, tryb cienia)

`merge-guard` czyta stan otwartych PR-ów, wylicza dla każdego jedną następną akcję i zapisuje ją
w dzienniku. W kroku K0 **niczego nie zmienia**: bez komentarzy i etykiet w GitHubie, bez zmian
w Linearze, bez uruchamiania agentów, bez scalania. Obecny `scripts/agent/pr-review` działa bez
zmian i to on dalej decyduje o PR-ach. Zadanie: HOM-811.

Kod: [`scripts/agent/merge_guard/`](../../scripts/agent/merge_guard/), jednostka:
[`merge-guard.service`](merge-guard.service) (CT 103, użytkownik `claude`).

## Przepływ

```
wejscie -> [ci | run_checks] -> [recenzja_claude | recenzja_codex] -> ewaluacja* -> scalenie -> wdrozenie**
```

\* tylko PR ze ścieżkami typu `model-prompt`; \*\* tylko klasa B.

* Etapy w nawiasach idą równolegle. Następny krok rusza po PASS wszystkich etapów poprzedniego.
* Recenzenci nie ruszają, gdy biegnie ewaluacja; ewaluacja rusza dopiero po PASS obu recenzji.
* Klasa A: `automerge`. Klasa B: `automerge`, potem wywołanie workera `homelab-renowacja`
  (wdrożenie, smoke, wycofanie). Klasa C: jedna prośba do właściciela o scalenie.
* Nowy SHA: wyniki poprzedniego SHA przestają się liczyć. Licznik spalonych rund zostaje.
* PR-y Renovate i szkice są pomijane.

## Cztery stany etapu

| Stan | Kod wyjścia | Co robi merge-guard |
|---|---|---|
| `PASS` | 0 | przechodzi dalej |
| `FAIL` | 1 | pali jedną rundę, oddaje PR do poprawki (`RETURN_FOR_FIX`); piąta runda: pytanie do właściciela |
| `nieznane` | inny kod, timeout | jedna powtórka (`RETRY`); drugie z rzędu: pytanie do właściciela (`ESCALATE`) |
| `LIMIT` | 7 albo sygnał `claude-usage` | wstrzymuje całą kolejkę do resetu (`HOLD_LIMIT`), bez powtórek i bez Lineara |

Nieudanego wdrożenia po scaleniu nie da się oddać do poprawki w tym samym PR, więc `FAIL` etapu
`wdrozenie` od razu idzie do właściciela.

## Czego K0 jeszcze nie widzi

* **Druga recenzja:** `merge-guard` wymaga recenzji Claude i Codex dla każdej klasy, a obecny
  system uruchamia drugą („Cezar review B”) tylko dla klasy B. W cieniu PR klasy A i C po PASS
  Claude'a stoi więc na `START recenzja_codex`. To zgodne ze specyfikacją, nie błąd.
* **Ewaluacja i wdrożenie:** brak odczytu ich stanu. Linie dziennika mają dopisek
  `source not read in K0`, a PR z ewaluacją będzie w cieniu stał na `START ewaluacja`.
* **PR-y scalone:** lista obejmuje tylko otwarte, więc decyzji `DEPLOY` w cieniu nie ma
  (pokrywają je testy).
* **Historia prób:** `CI` i `run_checks` dają jeden wynik na SHA, a `pr-review` nie ustawia
  statusu błędu dla recenzji, więc drugie `nieznane` z rzędu praktycznie nie pojawi się w cieniu
  (pokrywają je testy). K1 potrzebuje własnego dziennika faktów.
* **Rundy:** z poprzednich SHA liczone są tylko `FAIL` recenzji (komentarze właściciela repo),
  nie `FAIL` z `CI` ani `run_checks`.
* **CI:** każdy nieudany przebieg „Sprawdzeń PR” na SHA to `FAIL`, także gdy `automerge` uznałby
  go za nadpisany (ocena krok po kroku).
* **Wykonane akcje:** w cieniu nic nie jest wykonywane, więc decyzja trwa, dopóki fakty się nie
  zmienią. Dziennik dostaje linię tylko przy zmianie.
* **run_checks:** wynik pochodzi z plików etapu 2 (`~/.local/state/homelab/etap2/<sha>.json`),
  które powstają, gdy `pr-review` uruchomi `etap2`. Wcześniej cień pokazuje `START run_checks`.

## Włączenie w CT 103 (po scaleniu, właściciel)

Powłoka roota na `pve`. Najpierw odśwież kod i **przeczytaj** plik, który zainstalujesz jako root
(leży w katalogu zapisywalnym dla agenta):

```bash
pct exec 103 -- su - claude -c 'git -C /home/claude/homelab/.claude/worktrees/main-ro fetch -q origin main && git -C /home/claude/homelab/.claude/worktrees/main-ro checkout -q --detach origin/main'
pct exec 103 -- cat /home/claude/homelab/.claude/worktrees/main-ro/deploy/merge-guard/merge-guard.service
```

Potem instalacja i start:

```bash
pct exec 103 -- install -m 0644 -o root -g root /home/claude/homelab/.claude/worktrees/main-ro/deploy/merge-guard/merge-guard.service /etc/systemd/system/merge-guard.service
pct exec 103 -- systemctl daemon-reload
pct exec 103 -- systemctl enable --now merge-guard.service
```

## Logi

```bash
pct exec 103 -- journalctl -u merge-guard.service -n 50 --no-pager
pct exec 103 -- journalctl -u merge-guard.service -f
pct exec 103 -- tail -n 20 /var/lib/merge-guard/decisions.jsonl
```

Poprawny start: linia `merge-guard: shadow mode, read only`, a po każdym przebiegu (co 5 min)
`merge-guard: tick: N open PRs, …, 0 not read`. Token `gh` w CT 103 musi mieć odczyt
Pull requests, Actions i Commit statuses (dzisiejszy token agenta je ma). Linia dziennika JSONL to jedna decyzja dla
(PR, SHA, etap): `ts`, `pr`, `sha`, `stage`, `action`, `klasa`, `reason`, `keys`,
`burns_round`, `rounds`, `statuses`. Pauza limitu to jedna linia `HOLD_LIMIT` z `until` i listą
PR-ów. `NO_DECISION` oznacza, że czegoś nie dało się odczytać.

## Test działania

Wiersz `merge-guard` w `scripts/smoke/smoke.py` (kafelek „Testy działania”; na hoście po
`ssh pve-op deploy smoke`) pyta w CT 103 `systemctl is-active merge-guard.service`:

* ⏭️ dopóki w `/etc/systemd/system/` nie ma pliku jednostki (przed instalacją),
* ✅ gdy usługa jest `active`,
* ❌ gdy jest zainstalowana i nie działa. Dlatego wycofanie usuwa też plik jednostki.

```bash
pct exec 103 -- su - claude -c 'python3 -I /usr/local/lib/homelab-smoke/smoke.py merge-guard'
```

## Wyłączenie i wycofanie

```bash
pct exec 103 -- systemctl disable --now merge-guard.service
pct exec 103 -- rm /etc/systemd/system/merge-guard.service
pct exec 103 -- systemctl daemon-reload
```

Nic poza dziennikiem w `/var/lib/merge-guard/` nie zostaje; `pr-review` nie zależy od tej usługi.

## Reguły nowej usługi

* Kafelek Homepage: osobne zadanie HOM-812, przy włączaniu usługi (w K0 nie ma strony ani portu).
* Kopia: dziennik leży na dysku CT 103, który obejmuje nocny `vzdump`.
* Aktualizacje: sam Python z systemu (`unattended-upgrades`), bez pakietów i obrazów. Kod
  pochodzi z `main` (worktree `main-ro`), usługa restartuje się po jego zmianie.

## Testy

```bash
python3 scripts/agent/test_merge_guard.py
python3 scripts/agent/test_merge_guard_shadow.py
```
