# pr-flow: nadzorca i powiadomienia o PR

Skrypty agentów w tym katalogu (HOM-1818, HOM-1819) działają prosto z kopii `main`, nic się ich nie instaluje:

| Skrypt | Co robi |
|---|---|
| `linear` | klient Lineara dla agentów: odczyt, komentarze, nowe zadania, archiwizacja |
| `macierz` | macierz wykonywalności: które zadania można teraz zacząć; `replay` powtarza dawne decyzje |
| `owner-inbox` | lista spraw dla właściciela i sesja „Właściciel · do zrobienia” |
| `affected-paths` | pliki, których dotknie zadanie, i ich klasa scalania |
| `automerge`, `klasy.json` | klasy A/B/C ze zmienionych ścieżek i jedyna droga scalenia PR przez agenta (klasa C) |
| `pr-utworz`, `podziel-pr` | otwiera albo poprawia PR; dzieli mieszany PR na część C i resztę |
| `pr-review`, `recenzja-b` | recenzja PR i druga recenzja klasy B |
| `etap2`, `ewaluacja_pr.py`, `kryteria-dowody` | kontrole bez modelu przed recenzją: testy głowy, ewaluacja promptów, dowody kryteriów |
| `pr-etykiety` | etykiety PR: klasa, obszar, recenzja, wdrożenie |

`scripts/agent/pr-etykiety` tylko przekazuje wywołanie tutaj, bo stary adres ma jeszcze `.github/workflows/pr-etykiety.yml` ([HOM-1824](https://linear.app/pawel-linkshell-homelab/issue/HOM-1824)); usunie go [HOM-1821](https://linear.app/pawel-linkshell-homelab/issue/HOM-1821).

Testy: `python3 -m unittest discover -s .ai/platform/engine/pr-flow/kod`.

Jednostka z `deploy/claude-usage` (HOM-1781), działa w CT 103.

## Nadzorca sesji w tle (HOM-341)

`nadzorca` zastępuje stałą sesję `homelab-ea`. Timer `nadzorca.timer` co 20 min uruchamia `nadzorca tick` jako użytkownik `claude`:

1. `.ai/platform/engine/handoff/kod/sesje-stan --json` podaje sesje w tle. Pomija „Kontynuuj zadania”, „homelab-ea” i „Właściciel · do zrobienia”.
2. Bez modelu: `finished` → `claude stop`. `asking-owner`, gdy zadanie ma już etykietę `czeka-na-właściciela` i komentarz „Dla właściciela” → `claude stop`. `working`, `limit-or-error` → zostają.
3. Tempo ([HOM-383](https://linear.app/pawel-linkshell-homelab/issue/HOM-383)): liczba miejsc nie jest stała. `.ai/platform/engine/tokens/kod/pojemnosc` liczy ją z zapasu okna 5 h i tygodniowego oraz czasu do ich odnowienia (opis niżej), najwyżej `NADZORCA_PAR` (4). Bez świeżego odczytu albo przy błędzie: 4, jak dotąd.
   Gdy żyje mniej sesji niż miejsc i `handoff-par --check` zwraca 0: macierz wykonywalności (`.ai/platform/engine/pr-flow/kod/macierz`, [HOM-382](https://linear.app/pawel-linkshell-homelab/issue/HOM-382)). Kandydaci tylko z wierszy `executable: true`: najpierw kolejka (`nadzorca kolejka`), potem otwarte zadania z Lineara bez świeżego pominięcia. Błąd macierzy = w tym ticku żadnych startów.
4. Sesja `stalled` (HOM-396): skrypt ją zatrzymuje i startuje czystą przez `handoff-par --od dobry` (od ostatniego dobrego stanu z dziennika zdarzeń; gdy go nie ma, zwykły handoff), bez modelu. Najwyżej 2 takie wznowienia jednego zadania na dobę; potem sesję ocenia model.
5. Model tylko wtedy, gdy jest coś do rozstrzygnięcia: `asking-owner` bez prośby w Linearze, `uncertain`, kandydaci na wolne miejsce. Jedno krótkie `claude -p` bez narzędzi, ustawień i MCP: **Sonnet**, a **Opus** tylko wtedy, gdy trzeba ocenić końcówkę logu sesji `uncertain`. Model odpowiada JSON-em, a skrypt wykonuje: zatrzymuje sesje, dodaje prośbę i etykietę w Linearze, startuje zadania przez `handoff-par` (z tym samym stałym zakończeniem polecenia co dotąd). Kolejność startów ustala skrypt: miejsce w kolejce, potem priorytet z Lineara; kolejność modelu liczy się tylko przy remisie. Zadanie, którego ścieżki przecinają się z zadaniem uruchomionym w tym samym ticku, czeka na następny.
6. Kod 7 z `handoff-par` (limit 5 h) → koniec startów w tym ticku. Kod 8 (zadanie ma żywą sesję) → zadanie pominięte.
7. Kwarantanna ([HOM-392](https://linear.app/pawel-linkshell-homelab/issue/HOM-392)): zadanie, które macierz blokuje regułą `budget` (ponad 8 przebiegów silnika, 5 USD ich kosztu albo 12 sesji od ostatniej odpowiedzi właściciela), a nie ma jeszcze etykiety `czeka-na-właściciela`, dostaje etykietę i komentarz „Dla właściciela” z raportem: ostatnie przebiegi, gdzie padały, diff ostatnich prób. W dzienniku zdarzeń `OWNER_ASKED` z `why: budget`. Usunięcie etykiety daje zadaniu nowy budżet. Komentarz i etykietę nadzorca zapisuje przez `.ai/platform/engine/pr-flow/kod/linear`, a argumenty buduje parserem tego skryptu, więc nowa opcja `linear comment` albo `linear update` go nie psuje ([HOM-808](https://linear.app/pawel-linkshell-homelab/issue/HOM-808)). Szczegóły: `docs/agent-handoff.md`, „Budżet zadania”.

### Tempo: liczba sesji z zapasu okna limitu (HOM-383)

Niewykorzystane okno limitu to stracona praca, a przekroczone zatrzymuje wszystko. Dla każdego okna:

```
miejsca = floor((cel − zużycie %) / (stawka × godziny do odnowienia))
```

| Okno | Cel | Stawka: % okna na sesję na godzinę | Zmienne |
|---|---|---|---|
| 5 h | 90% (hamulec 85% w `handoff`, kod 7, zostaje; trwające sesje dobijają ostatnie 5%) | 3,0 | `POJEMNOSC_CEL_5H`, `POJEMNOSC_STAWKA_5H` |
| tydzień | 98% | 0,3 | `POJEMNOSC_CEL_TYDZIEN`, `POJEMNOSC_STAWKA_TYDZIEN` |

Stawki zmierzone 23.11 w nocy przy 4 sesjach Opus. Godziny liczą się co najmniej jako 0,25. Okno 5 h, które jeszcze się nie zaczęło (`0%` bez godziny odnowienia), liczy się jako pełne 5 h. Decyduje ciaśniejsze okno, a górna granica to `NADZORCA_PAR`. Dużo zapasu tuż przed odnowieniem daje więcej miejsc, mało zapasu daje mniej. Gdy miejsc jest najwyżej połowa maksimum, model dostaje wskazówkę „tanio”: Sonnet i wąskie zadania. Hamulce `handoff` (kod 7 przy 85% okna 5 h, kod 9 przy prognozie tygodnia ponad 100%) działają dalej.

**Hamulec zasobów CT 103 ([HOM-544](https://linear.app/pawel-linkshell-homelab/issue/HOM-544)).** Trzecie ograniczenie obok obu okien: wszystkie sesje dzielą 4 rdzenie i 8 GiB CT 103 (24.11 przy 2 rdzeniach procesor był zajęty w 98%, obciążenie 38). `pojemnosc` czyta w kontenerze `/proc/pressure/cpu` i `/proc/pressure/memory` (PSI: odsetek czasu, w którym procesy czekały na procesor albo pamięć, średnia z 5 min) oraz `MemAvailable` z `/proc/meminfo`:

| Stan | PSI CPU | PSI pamięci | Dostępna pamięć | Miejsca |
|---|---|---|---|---|
| w normie | < 40% | < 10% | ≥ 2048 MiB | bez zmian |
| zajęty | ≥ 40% | ≥ 10% | < 2048 MiB | połowa maksimum (2) |
| przeciążony | ≥ 60% | ≥ 25% | < 1024 MiB | 1 |

Wystarczy jeden wskaźnik. Swap tylko pokazujemy i alarmujemy (Gatus), bez hamowania: wypełniają go bezczynne strony, a dostępnej pamięci jest dość. Hamulec nie włącza „tanio” (tańszy model nie oszczędza procesora). Hamuje też `handoff-par`: przy zajętym albo przeciążonym CT odmawia startu ponad limit (jak przy zajętych miejscach) i pisze powód. Progi: zmienne `HAMULEC_*` (opis w `.ai/platform/engine/tokens/kod/pojemnosc`), wyłączenie dla `handoff-par`: `HANDOFF_PAR_BEZ_HAMULCA=1`. Ręcznie: `.ai/platform/engine/tokens/kod/pojemnosc zasoby [--json]`.

Zmiana decyzji trafia do dziennika zdarzeń jako `ai-capacity.pace.decided` (miejsca, maksimum, okno, tanio, powód, zużycie obu okien; okno `zasoby`, gdy decyduje hamulec). Każdy tick zapisuje tempo w `dziennik.jsonl`, a `nadzorca stan` pokazuje je jako `tempo: 2/4 tanie`. Ręcznie: `.ai/platform/engine/tokens/kod/pojemnosc tempo [--max N] [--json]`.

Pominięte zadanie wraca po 12 h albo od razu, gdy zmieni się w Linearze. Sesja `uncertain` zostawiona przez model wraca do oceny po 60 min. Tick bez zmian nie woła modelu.

Stan i dziennik: `~/.local/state/nadzorca/` (`state.json`, `dziennik.jsonl`). Decyzje trafiają też do dziennika zdarzeń fabryki (HOM-379, `~/homelab/.ai/platform/engine/ledger/kod/zdarzenie`): zatrzymana sesja, prośba do właściciela, pominięte zadanie, zmiana decyzji macierzy (`TASK_READY`, `TASK_BLOCKED`), odpowiedź właściciela (`factory.owner_ask.answered`: zniknęła etykieta `czeka-na-właściciela` albo zadanie zamknięte, HOM-441); nie przy `--dry-run`. Tuż przed każdym `handoff-par` nadzorca uruchamia `.ai/platform/engine/pr-flow/kod/affected-paths HOM-xx --json --log` (HOM-393): klasa scalania trafia do kandydata i do wpisu ticku (`classes`), a dziennik dostaje `planning.task.paths_computed`; błąd to tylko notatka, start idzie dalej. Włącznik: plik `~/.local/state/nadzorca/wlaczony`. Bez niego timer nic nie robi, a usunięcie pliku zatrzymuje nadzorcę. Usługa działa w katalogu `/home/claude/homelab` (`WorkingDirectory`), bo `gh pr list` w macierzy potrzebuje repozytorium. Bez tego macierz zwraca błąd, a nadzorca nie uruchamia żadnej sesji (HOM-555). Po zmianie unitu: `ssh pve-op deploy pr-flow`, potem w `nadzorca stan` licznik `matrix` i brak notatki `macierz:`.

```bash
nadzorca stan                    # ostatnie ticki, po jednej linii, na końcu czekanie na właściciela
nadzorca czekanie --days 30      # mediana i najdłuższe czekanie, ile próśb czeka teraz (HOM-441)
nadzorca koszt --days 7          # ticki, wywołania modelu i USD na dzień
nadzorca kolejka add HOM-xx "co zrobić najpierw"   # zadanie do startu przed resztą
nadzorca kolejka rm HOM-xx
nadzorca odblokuj HOM-xx         # zapomnij pominięcie
nadzorca tick --dry-run --force  # próba: decyzja (z modelem), bez działań
```

Pomiar: przed zmianą `homelab-ea` kosztował ok. 22 USD na dobę (HOM-339). Próba 17.11 z dwoma wolnymi miejscami: jedno wywołanie Sonneta za 0,04 USD. Cel: najwyżej 5 USD na dobę (`nadzorca koszt`).

## Powiadomienia o PR (HOM-351)

`pr-powiadomienia.timer` co 5 min (:02, :07, …) uruchamia `/usr/local/bin/pr-powiadomienia` jako użytkownik `claude`. Działa bez żywej sesji Claude:

1. **Samonaprawa konfliktu.** PR z `mergeable=CONFLICTING` (bez Renovate, bez sesji pracującej na gałęzi w ostatnich 30 min) dostaje raz na stan `main` zwykły `git merge origin/main` w tymczasowym katalogu roboczym `~/.local/state/pr-powiadomienia/wt-<nr>`. Karty OKF (`.ai/okf/*.md`, `.ai/modules/*/card.md`, `.ai/platform/services/*/agent/card.md`) scala sterownik `okf` (`.gitattributes`, a dla starszych gałęzi bez tego pliku także globalny plik atrybutów timera): przy różnych liniach `generated:` (OKF v0.3) bierze tę z nowszą datą, a w starych kartach v0.2 nowszą datę `updated:`. Potem `.ai/platform/engine/checks/kod/run_checks.py` i zwykły push (nigdy force). Katalog roboczy jest zawsze usuwany.
2. **Sesja naprawy.** Gdy samonaprawa się nie uda, skan strażnika PR (`.claude/hooks/pr-watch.py`, ten sam kod co w sesjach) uruchamia `handoff --model sonnet --domain conflict` raz na stan `main` (przez `~/.local/bin/handoff-par`, jeśli jest). Odmowa (np. inna sesja ma to zadanie, exit 8) jest ponawiana po 15 min.
3. **Czerwone CI wraca do agenta (HOM-397).** PR, który nie jest szkicem ani PR-em Renovate, a ostatni zakończony przebieg CI jego commita jest czerwony:
   - sesja pracująca na gałęzi (ślad z ostatnich 30 min) dostaje notatkę z przyciętym logiem błędu (`gh run view --log-failed`, ostatnie 60 linii), raz na commit;
   - bez żywej sesji: `handoff --model sonnet --domain ci` z logiem i poleceniem naprawy, raz na commit, najwyżej jedna nowa sesja na przebieg timera; odmowa jest ponawiana po 15 min, a sesja, która po 3 h zostawiła ten sam czerwony commit, liczy się jako nieudana próba;
   - po 3 nieudanych próbach na tym samym PR (zielone CI zeruje licznik; albo gdy w tytule nie ma HOM-xx): etykieta `czeka-na-właściciela` i komentarz „Dla właściciela” w zadaniu, powiadomienie na telefon, bez kolejnych prób.
   W dzienniku zdarzeń (`zdarzenie lista`): `CI_FAILED` (raz na commit), `AUTOFIX_STARTED`, `AUTOFIX_GAVE_UP`.
   Scalenie PR z `Closes HOM-xx`, którego nie zapisał `automerge` (scalenie właściciela w GitHubie, HOM-494): `PR_MERGED` (pr, sha commita PR, kto scalił), raz na PR (klucz `pr`+`sha`), dla scaleń sprzed 10 min–6 h; `--proba` pokazuje je jako `ledger:<nr>`.
4. **Szkice i niezebrane wyniki recenzji.** Recenzje, ewaluacje, scalenia i wdrożenia uruchamia wyłącznie `merge-guard` ([HOM-855](https://linear.app/pawel-linkshell-homelab/issue/HOM-855), K7); timer nie uruchamia żadnej recenzji.
   - **Szkic → gotowy.** `merge-guard` zatrzymuje szkic na bramie wejściowej i sam go nie zmienia. Szkic (bez Renovate), którego commit ma zielone CI od 20 min, dostaje `gh pr ready`, raz na commit; błąd jest ponawiany po 30 min. Hook `pr-watch.py` po pushu niczego już nie uruchamia (HOM-856); `pr-powiadomienia po-ci` zostało tylko dla starszych kopii hooka w innych klonach i kończy się od razu z kodem 0.
   - **Zbieranie wyniku (HOM-758).** Gdy status recenzji commita („Orca review” albo „Orca review B”) dalej mówi „Recenzja trwa (przebieg …)”, bo proces `pr-review --result` uruchomiony przez `merge-guard` zginął, timer woła `PR_REVIEW_IF_DONE=1 pr-review --result <przebieg>`: zakończony przebieg dostaje komentarz, status i wpis w dzienniku zdarzeń. Najwyżej 4 na przebieg timera.
   Testy (`test_pr_powiadomienia.py`) nie czytają pliku `/etc/default/merge-guard` hosta (HOM-823).
5. **Powiadomienie na iPhone'a** przez webhook Home Assistanta: ✅ scalony PR (raz na PR, bez Renovate), 🛠️ PR naprawiony automatycznie, 🔧 konflikt z `main` (raz na stan `main`), 🛑 agent poddał się na czerwonym CI (raz na PR), 🟢 PR gotowy do scalenia (CI zielone, bez konfliktu, recenzja PASS tego commita w dzienniku zdarzeń od co najmniej 10 min, czyli automerge go nie wziął; raz na commit; bez PR-ów klas A i B, które `merge-guard` scala sam, chyba że działa bezpiecznik `SHADOW_MODE=all`). Samo czerwone CI nie wysyła powiadomienia. Więcej niż 3 naraz idą jednym podsumowaniem. Nieudana wysyłka jest ponawiana przy następnym przebiegu.

Adres webhooka: tylko w pliku `/home/claude/.config/homelab/ha-pr.webhook` (prawa `600`). Od [HOM-1240](https://linear.app/pawel-linkshell-homelab/issue/HOM-1240) adres prowadzi przez bramkę: `http://192.168.51.25:8206/api/webhook/<id>` (zapora agentów nie wpuszcza CT 103 do HA `192.168.51.11`); bramka przepuszcza tylko identyfikator zapisany w CT 108 (`HA_WEBHOOK_PR`), a skrypt dokłada token z `~/.config/homelab/bramka-token` (bez niego w dzienniku `webhook: brak-tokenu-bramki`). Bez pliku powiadomienia czekają (w dzienniku `webhook: brak-webhooka`), a samonaprawa i sesje naprawy działają dalej. Scalenie starsze niż 24 h nie jest już wiadomością (HOM-1204): zaległość z czasu bez pliku nie zalewa telefonu po jego dodaniu. Treść żądania: JSON `{"title", "message", "url"}`; automatyzacja HA jak w raporcie poczty, z osobnym `webhook_id`.

Stan: `~/.local/state/pr-powiadomienia/stan.json`, dziennik: `log.jsonl` obok (bez adresu webhooka).

```bash
pr-powiadomienia --proba                 # co zostałoby wysłane i co z czerwonym CI, bez zmian
tail -5 ~/.local/state/pr-powiadomienia/log.jsonl
systemctl list-timers pr-powiadomienia.timer
```

Sterownik merge'a dla kart OKF w zwykłym klonie (sesje):

```bash
git config merge.okf.driver "/usr/local/bin/pr-powiadomienia okf-merge %O %A %B"
```

Wyłączenie: `ssh pve-op` nie ma operacji `stop`; do czasu jej dodania właściciel: `pct exec 103 -- systemctl disable --now pr-powiadomienia.timer`.

Kopia: stan jest w nocnym `vzdump` CT 103 i odtwarza się sam (pierwszy przebieg bez stanu nie wysyła starych scaleń). Aktualizacje: tylko biblioteka standardowa Pythona i `gh` (aktualizacja jak dotąd), nowe wersje przez `ssh pve-op deploy pr-flow`.

## Wdrożenie i testy

`ssh pve-op deploy pr-flow` (komponent w `.ai/platform/services/pve-op/kod/policy.toml`, `manifest.json` obok). Kopia: brak danych do kopiowania, stan odtwarza się sam; CT 103 jest w nocnym `vzdump`. Aktualizacje: Python i system przez `unattended-upgrades`; skrypty z repo przez `pve-op deploy`.

Czas `macierz gather` (HOM-1880): pomiar `cProfile` na CT 103 pokazał, że prawie cały czas (ok 4,6 s na zadanie, razem ok 13 min dla 165 zadań) to `matches()` w `affected-paths`, liniowe przeszukanie wszystkich plików repo ok 6000 razy na zadanie. Lista plików jest teraz brana raz na przebieg (`affected-paths compute(files=…)`), a `matches()` pamięta wynik dla danej listy; cały krok `affected` trwa ok 9 s, wynik jest ten sam.

```bash
python3 .ai/platform/engine/pr-flow/kod/test_nadzorca.py
python3 .ai/platform/engine/pr-flow/kod/test_pr_powiadomienia.py
```
