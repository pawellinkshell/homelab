# pr-flow: nadzorca, powiadomienia o PR i recenzja PR

Skrypty agentów w tym katalogu (HOM-1818, HOM-1819) działają prosto z kopii `main`, nic się ich nie instaluje:

| Skrypt | Co robi |
|---|---|
| `linear` | klient Lineara dla agentów: odczyt, komentarze, nowe zadania, archiwizacja, przywracanie z archiwum; treść nowego zadania odmówionego przez limit zachowuje w komentarzu HOM-2195; zasady archiwizacji i automat: [`linear`](../../linear/kod/README.md) |
| `macierz` | macierz wykonywalności: które zadania można teraz zacząć; `replay` powtarza dawne decyzje |
| `owner-inbox` | lista spraw dla właściciela i sesja „Właściciel · do zrobienia” |
| `affected-paths` | pliki, których dotknie zadanie, i ich klasa scalania |
| `automerge`, `klasy.json` | klasy A/B/C ze zmienionych ścieżek i jedyna droga scalenia PR przez agenta (klasa C) |
| `pr-utworz`, `podziel-pr` | otwiera albo poprawia PR; dzieli mieszany PR na część C i resztę |
| `pr-review`, `recenzja-b` | recenzja PR i druga recenzja klasy B |
| `etap2`, `ewaluacja_pr.py`, `kryteria-dowody` | kontrole bez modelu przed recenzją: testy głowy, ewaluacja promptów, dowody kryteriów |
| `pr-etykiety` | etykiety PR: klasa, obszar, recenzja, wdrożenie |

Testy: `python3 -m unittest discover -s .ai/platform/engine/pr-flow/kod`.

Jednostka z `deploy/claude-usage` (HOM-1781), działa w CT 103.

## Nadzorca sesji w tle (HOM-341)

`nadzorca` zastępuje stałą sesję `homelab-ea`. Timer `nadzorca.timer` co 20 min uruchamia `nadzorca tick` jako użytkownik `claude`:

1. `.ai/platform/engine/handoff/kod/sesje-stan --json` podaje sesje w tle. Pomija „Kontynuuj zadania”, „homelab-ea” i „Właściciel · do zrobienia”.
2. Bez modelu: `finished` → `claude stop`. `asking-owner`, gdy zadanie ma już etykietę `czeka-na-właściciela` i komentarz „Dla właściciela” → `claude stop`. `working`, `limit-or-error` → zostają.
3. Tempo ([HOM-383](https://linear.app/pawel-linkshell-homelab/issue/HOM-383)): liczba miejsc nie jest stała. `.ai/platform/engine/tokens/kod/pojemnosc` liczy ją z zapasu okna 5 h i tygodniowego oraz czasu do ich odnowienia (opis niżej), najwyżej `NADZORCA_PAR` (4). Bez świeżego odczytu albo przy błędzie: 4, jak dotąd.
   Gdy żyje mniej sesji niż miejsc i `handoff-par --check` zwraca 0: macierz wykonywalności (`.ai/platform/engine/pr-flow/kod/macierz`, [HOM-382](https://linear.app/pawel-linkshell-homelab/issue/HOM-382)). Kandydaci tylko z wierszy `executable: true`: najpierw kolejka (`nadzorca kolejka`), potem otwarte zadania z Lineara bez świeżego pominięcia. Błąd macierzy = w tym ticku żadnych startów.
   Sesji spoza CT 103 (np. Orca na laptopie) macierz nie widzi w `sesje-stan`, więc taka sesja zostawia ślad: komentarz w zgłoszeniu z wierszem `agent-key: <dowolny przedrostek>-start-<numer zgłoszenia>` (przyjmowane są też `-zajete-` i `-zajete2-`), a po pracy `agent-key: <przedrostek>-koniec-<numer>` ([HOM-2131](https://linear.app/pawel-linkshell-homelab/issue/HOM-2131)). Macierz czyta klucze ze wszystkich komentarzy z ostatnich 12 h, nie tylko z ostatniego, więc późniejszy wpis kogokolwiek śladu nie zasłania. Decyduje najnowszy ślad: start młodszy niż 12 h daje regułę `running` (`executable: false`), a ścieżki zadania liczą się do `collision-session` jak przy żywej sesji. `koniec` albo start starszy niż 12 h zwalnia zadanie. Dłuższa sesja odnawia ślad nowym komentarzem startu.
   Zadanie z własnym otwartym PR (`Closes HOM-x` w opisie albo `hom-x` w nazwie gałęzi) też nie startuje: reguła `own-pr` (stan `queue`, powód podaje numer PR i stan `merge-guard`, [HOM-2135](https://linear.app/pawel-linkshell-homelab/issue/HOM-2135)). Wyjątek: `merge-guard` odesłał PR do poprawki (status `failure` na głowie) przy zielonym CI i bez konfliktu z `main`, a żadne zgłoszenie tego PR nie ma żywej sesji ani śladu. Wtedy PR czeka na nową sesję, a po błędzie recenzji uruchamia ją tylko `nadzorca`. Czerwone CI i konflikt mają własne sesje z `pr-powiadomienia`, więc `failure` przy czerwonym CI (`failure-ci`, ocena jak w `pr-powiadomienia`: przebiegi anulowane pominięte, decyduje najnowszy zakończony), przy konflikcie (`failure-konflikt`, `mergeable` = `CONFLICTING`) albo przy trwającym przebiegu CI (`pending`) wstrzymuje start. Stan `merge-guard` macierz bierze z `statusCheckRollup` w `gh pr list`; brak stanu (np. stara historia w `replay`) wstrzymuje start.
4. Sesja `stalled` (HOM-396): skrypt ją zatrzymuje i startuje czystą przez `handoff-par --od dobry` (od ostatniego dobrego stanu z dziennika zdarzeń; gdy go nie ma, zwykły handoff), bez modelu. Najwyżej 2 takie wznowienia jednego zadania na dobę; potem sesję ocenia model. Wyjątek ([HOM-2232](https://linear.app/pawel-linkshell-homelab/issue/HOM-2232)): sesję `ci` albo `conflict` zadania, którego otwarty PR ma etykietę `hold`, skrypt tylko zatrzymuje, bo nad gałęzią pracuje kto inny. Gdy etykiet nie da się odczytać, sesja czeka na następny tick.
5. Model tylko wtedy, gdy jest coś do rozstrzygnięcia: `asking-owner` bez prośby w Linearze, `uncertain`, kandydaci na wolne miejsce. Jedno krótkie `claude -p` bez narzędzi, ustawień i MCP: **Sonnet**, a **Opus** tylko wtedy, gdy trzeba ocenić końcówkę logu sesji `uncertain`. Model odpowiada JSON-em, a skrypt wykonuje: zatrzymuje sesje, dodaje prośbę i etykietę w Linearze, startuje zadania przez `handoff-par` (z tym samym stałym zakończeniem polecenia co dotąd). Kolejność startów ustala skrypt: miejsce w kolejce, potem priorytet z Lineara; kolejność modelu liczy się tylko przy remisie. Zadanie, którego ścieżki przecinają się z zadaniem uruchomionym w tym samym ticku, czeka na następny.
6. Kod 7 z `handoff-par` (limit 5 h) → koniec startów w tym ticku. Kod 8 (zadanie ma żywą sesję) → zadanie pominięte.
7. Kwarantanna ([HOM-392](https://linear.app/pawel-linkshell-homelab/issue/HOM-392)): zadanie, które macierz blokuje regułą `budget` (ponad 8 przebiegów silnika, 5 USD ich znanego kosztu, 1 przebieg bez znanego kosztu albo 12 sesji od ostatniej odpowiedzi właściciela), a nie ma jeszcze etykiety `czeka-na-właściciela`, dostaje etykietę i komentarz „Dla właściciela” z raportem: ostatnie przebiegi, gdzie padały, diff ostatnich prób. W dzienniku zdarzeń `OWNER_ASKED` z `why: budget`. Usunięcie etykiety daje zadaniu nowy budżet. Komentarz i etykietę nadzorca zapisuje przez `.ai/platform/engine/pr-flow/kod/linear`, a argumenty buduje parserem tego skryptu, więc nowa opcja `linear comment` albo `linear update` go nie psuje ([HOM-808](https://linear.app/pawel-linkshell-homelab/issue/HOM-808)). Szczegóły: `.ai/platform/standards/handoff/README.md`, „Budżet zadania”.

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

1. **Samonaprawa konfliktu.** PR z `mergeable=CONFLICTING` (bez Renovate, bez etykiety `hold`, bez sesji pracującej na gałęzi w ostatnich 30 min) dostaje raz na stan `main` zwykły `git merge origin/main` w tymczasowym katalogu roboczym `~/.local/state/pr-powiadomienia/wt-<nr>`. Karty OKF (`.ai/okf/*.md`, `.ai/modules/*/card.md`, `.ai/platform/services/*/agent/card.md`) scala sterownik `okf` (`.gitattributes`, a dla starszych gałęzi bez tego pliku także globalny plik atrybutów timera): przy różnych liniach `generated:` (OKF v0.3) bierze tę z nowszą datą, a w starych kartach v0.2 nowszą datę `updated:`. Potem `.ai/platform/engine/checks/kod/run_checks.py` i zwykły push (nigdy force). Katalog roboczy jest zawsze usuwany.
2. **Sesja naprawy.** Gdy samonaprawa się nie uda, skan strażnika PR (`.claude/hooks/pr-watch.py`, ten sam kod co w sesjach) uruchamia `handoff --model sonnet --domain conflict` raz na stan `main` (przez `~/.local/bin/handoff-par`, jeśli jest). Odmowa (np. inna sesja ma to zadanie, exit 8) jest ponawiana po 15 min. Prompt sesji każe dawać commitom poza scaleniem temat w formacie Conventional Commits po angielsku i pushować tylko jako `python3 .ai/platform/engine/checks/kod/check_forma.py commits && git push`, po ostatnim commicie (HOM-1884: commit dorobiony po `run_checks.py` i od razu wypchnięty zablokował PR #1497). Zakazuje też zostawiać prośbę „Dla właściciela” o scalenie, jeśli „Orca review” nie ma PASS na bieżącym commicie PR-a.
   PR z etykietą `hold` nie dostaje ani samonaprawy, ani sesji ([HOM-2207](https://linear.app/pawel-linkshell-homelab/issue/HOM-2207)): sesje z laptopa nie zostawiają śladu w CT 103, więc automat wypychał im obce scalenia. Powiadomienie o konflikcie przychodzi nadal. Po zdjęciu etykiety automat działa od następnego przebiegu.
3. **Czerwone CI wraca do agenta (HOM-397).** PR, który nie jest szkicem ani PR-em Renovate, a ostatni zakończony przebieg CI jego commita jest czerwony:
   - sesja pracująca na gałęzi (ślad z ostatnich 30 min) dostaje notatkę z przyciętym logiem błędu (`gh run view --log-failed`, ostatnie 60 linii), raz na commit;
   - bez żywej sesji: `handoff --model sonnet --domain ci` z logiem i poleceniem naprawy, raz na commit, najwyżej jedna nowa sesja na przebieg timera; odmowa jest ponawiana po 15 min, a sesja, która po 3 h zostawiła ten sam czerwony commit, liczy się jako nieudana próba;
   - po 3 nieudanych próbach na tym samym PR (zielone CI zeruje licznik; albo gdy w tytule nie ma HOM-xx): etykieta `czeka-na-właściciela` i komentarz „Dla właściciela” w zadaniu, powiadomienie na telefon, bez kolejnych prób;
   - z etykietą `hold` i bez żywej sesji nie rusza sesja naprawy ani nie powstaje prośba o decyzję ([HOM-2228](https://linear.app/pawel-linkshell-homelab/issue/HOM-2228)). Wpis `CI_FAILED` i notatka dla żywej sesji zostają. Po zdjęciu etykiety automat działa od następnego przebiegu.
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

## Recenzja PR i auto-merge

Każdy PR agenta recenzuje agent w CT 104, w silniku Orca ([niżej](#silnik-recenzji-hom-728)). PR klasy A (nic na żywo) i klasy B (na żywo z potokiem, smoke i wycofaniem) agent merguje sam, gdy CI i recenzja przejdą; klasa B dostaje dwie niezależne recenzje, ale scalenie blokuje tylko pierwsza i kontrole K1–K3 drugiej (decyzja D2). PR tylko z dokumentacją nie potrzebuje recenzji modelu (decyzja D5, [niżej](#warunki-mergeu)). Resztę dalej mergujesz Ty ([HOM-86](https://linear.app/pawel-linkshell-homelab/issue/HOM-86), [HOM-132](https://linear.app/pawel-linkshell-homelab/issue/HOM-132)).

### Przepływ

1. Agent otwiera PR (nigdy jako szkic, HOM-564) i czeka na zielone CI (zasada HOM-84 w `CLAUDE.md`).
2. Agent uruchamia [`.ai/platform/engine/pr-flow/kod/pr-review`](pr-review) z numerem PR i treścią zadania z Lineara. Skrypt startuje w Orca workflow `pr-review` ([`.ai/orca/workflows/pr-review.yaml`](../../../../orca/workflows/pr-review.yaml)) dla commita na czubku PR (head SHA). Gdy ten commit prowadzi już merge-guard, skrypt niczego nie liczy drugi raz: kończy się kodem 6 i wskazuje status `merge-guard`, na który trzeba czekać. Gdy merge-guard nie działa, ma włączony bezpiecznik albo jego stan jest nieznany lub starszy niż 20 minut, skrypt liczy etap 2 sam (HOM-2278).
3. Recenzent (osobny agent Claude w CT 104, bez prawa zmian) przechodzi na ten commit i buduje macierz PASS/FAIL:
   - wiersze A: „Kryteria akceptacji” z zadania,
   - wiersze R: zasady z `CLAUDE.md` (język, dokumentacja, sekrety, adresy IP, `.github/workflows/`, zakres, commity),
   - wiersze V: wiersze recenzji z Macierzy Sprawdzalności dla typów zmian w tym PR (niżej),
   - wiersze K (HOM-681): karty decyzji z `.ai/platform/decisions/` na `main` (bez `index.md`, kart wycofanych i zastąpionych); recenzent ocenia osobno tylko decyzje, których dotyczy diff, a resztę zbiera w jednym wierszu `K0` z wynikiem `N/A`,
   - wiersze C: poprawność kodu, bezpieczeństwo, testy, czytelność i utrzymanie (C4).

   Komentarz to tabela `# | Result | Evidence` ([HOM-730](https://linear.app/pawel-linkshell-homelab/issue/HOM-730)), bez tekstu kryteriów. W wierszu PASS i N/A dowód to jedna kotwica `plik:linia`, nazwa testu albo najwyżej 4 słowa. W wierszu FAIL jedno zdanie, a pod tabelą sekcja „Fixes required” z jednym zdaniem na taki wiersz. Innego tekstu nie ma. Druga recenzja ma ten sam format.

   Kryterium, którego recenzent nie może sprawdzić lokalnie ([HOM-754](https://linear.app/pawel-linkshell-homelab/issue/HOM-754)), dostaje PASS tylko z dowodem w opisie PR (linia `A<n>: …` w „Weryfikacja” w formie, którą przyjmuje `kryteria-dowody`: polecenie z wynikiem, SHA commita albo test czerwony → zielony), a bez dowodu FAIL. N/A zostaje dla kryterium, które nie dotyczy zmiany, i dla skutku możliwego dopiero po scaleniu, gdy linia `A<n>: N/A: …` podaje powód oraz polecenie sprawdzające albo zadanie HOM-xx. Brak czegoś, co mogło powstać w repo (kod, dokument, lista, konfiguracja), to FAIL, także gdy opis przenosi to do innego zadania, a nadal zamyka bieżące. W drugiej recenzji ta reguła dotyczy tylko B5, który ocenia każde kryterium zamykanego zadania, także pominięte w opisie albo oznaczone N/A; B1–B4 recenzent ocenia z plików w repo, a samo uruchomienie stosu sprawdza po scaleniu smoke `app-deploy`/`deploy` z wycofaniem, więc brak dowodu startu nie jest FAIL.
   Przed recenzentem krok `weryfikatory` ([HOM-683](https://linear.app/pawel-linkshell-homelab/issue/HOM-683), skrypt [`.ai/platform/engine/orca/kod/weryfikatory`](../../orca/kod/weryfikatory) z gałęzi bazowej) ocenia wszystkie wiersze V w jednym wywołaniu Sonneta na głowę PR (HOM-1952; tylko odczyt: Read, Grep, Glob): każdy wiersz ma listę plików wszystkich typów, które go mają (HOM-2049), a diff tych plików jest wspólny. Wynik jest osobny dla każdego wiersza; wiersz bez oceny (błąd modelu, brak odpowiedzi, FAIL bez dowodu) dostaje N/A z dowodem `unverified:` i ocenia go recenzent, nigdy cichy PASS. Skrypt i wynik z kosztem w USD (`orca-weryfikatory.md`) leżą w katalogu przebiegu, gdzie recenzent nie może pisać; kopia w katalogu git worktree służy recenzentowi do odczytu, a on przepisuje ją do wierszy V. Brak wyniku w katalogu przebiegu oblewa recenzję. Recenzent ocenia też wiersz C4 (czytelność i utrzymanie: FAIL tylko za realny koszt utrzymania; uwagi o stylu idą do sekcji `## Notes`).
   Plik zadania ([HOM-1614](https://linear.app/pawel-linkshell-homelab/issue/HOM-1614)): krok `checkout` zapisuje cały prompt recenzenta (z treścią zadania, wierszami R, C, V, K, E i kryteriami) do `$(git rev-parse --git-dir)/orca-zadanie.md`. Po kompaktowaniu kontekstu recenzent czyta ten plik kawałkami po 12000 bajtów, a nie własny transkrypt sesji. Brak pliku nie zatrzymuje przebiegu.
4. Krok `verdict` (polecenie, nie agent) sprawdza, że recenzja dotyczy tego samego commita, że recenzent nic nie zmienił i że raport przechodzi skrypt [`werdykt`](../../orca/kod/werdykt) z gałęzi bazowej ([HOM-805](https://linear.app/pawel-linkshell-homelab/issue/HOM-805)): jest macierz z kolumną `Result`, każdy wynik to PASS, FAIL albo N/A, żaden wiersz nie jest FAIL, są wszystkie wymagane wiersze (co najmniej jeden wiersz A, R1–R8 i C1–C4, w drugiej recenzji K1–K3 i B1–B5), a ostatnia linia to `VERDICT: pass` (końcowe linie `Exit yes` / `Exit no` są pomijane, każdy inny tekst po werdykcie daje FAIL, HOM-1634). Tę samą funkcję stosują `automerge` i `pr-review` do raportu przebiegu, który przeszedł: raport bez wymaganych wierszy albo z wierszem FAIL daje FAIL z powodem w komentarzu. Gdy recenzja pomija FAIL weryfikatora, krok dopisuje go i zmienia ostatnią linię na `VERDICT: fail`.
5. `pr-review` wkleja wynik jako komentarz do PR. Agent wpisuje go też do zadania w Linearze.
6. FAIL: agent poprawia i wypycha, a `merge-guard` uruchamia recenzję od nowa. Po 6 rundach `merge-guard` pyta Ciebie (HOM-1252; dodatkowe rundy z pliku rund, razem najwyżej 11). Po 11 rundach każda nowa głowa z commitem, który zmienia pliki (nie pusty, nie samo scalenie main), dostaje jeszcze jedną rundę bez Ciebie (HOM-1203); ten sam SHA nigdy nie jest recenzowany drugi raz, także przy równoległym starcie z sesji i z `merge-guard`: tuż przed startem `pr-review` sprawdza rejestr jeszcze raz pod blokadą, a drugi start dostaje kod 6 z numerem przebiegu ([HOM-2068](https://linear.app/pawel-linkshell-homelab/issue/HOM-2068)). Przebiegi, które startuje `merge-guard`, mają limit równy jego budżetowi rund (HOM-1250); ręczne `pr-review` ma limit 5 przebiegów.
7. PASS: agent uruchamia [`.ai/platform/engine/pr-flow/kod/automerge`](automerge).
   - Klasa A albo B: skrypt merguje (squash) i agent pisze komentarz w Linearze. Po klasie B agent wdraża stos albo komponent i sprawdza wynik.
   - Klasa C, plik spoza klas albo odmowa klasy B: skrypt odmawia i podaje powód. Agent zgłasza Ci PR gotowy do merge'u.

   Podział na klasy: [niżej](#klasy-pr).

Recenzje, ewaluację, scalenie klas A i B oraz wdrożenie klasy B uruchamia `merge-guard` ([opis](../../merge-guard/kod/README.md#recenzja-i-scalenie-bez-właściciela)). Timer `pr-powiadomienia` od K7 ([HOM-855](https://linear.app/pawel-linkshell-homelab/issue/HOM-855)) nie uruchamia żadnej recenzji: szkic z zielonym CI oznacza jako gotowy (`merge-guard` zatrzymuje szkice) i zbiera wynik przebiegu, którego proces `pr-review --result` zginął. Prośba do właściciela o scalenie (klasa C) pojawia się dopiero po `VERDICT: pass` i zielonym CI i mówi o tym wprost (`.ai/platform/engine/pr-flow/kod/owner-inbox check` odrzuca prośbę bez tego, a także prośbę bez linku do PR tego repo i prośbę o PR bez wymaganej, zaliczonej ewaluacji głowicy).

Na laptopie właściciela (WSL) `pr-review` i `automerge` wykonują się w CT 103 i pokazują ten sam wynik ([HOM-757](https://linear.app/pawel-linkshell-homelab/issue/HOM-757), [opis](../../claude-code/kod/README.md)).

### Silnik recenzji (HOM-728)

`pr-review` (także `--drugi`) startuje przebiegi w Orca (rejestr przebiegów w CT 104, usługa `orca-rejestr`) i od [HOM-1326](https://linear.app/pawel-linkshell-homelab/issue/HOM-1326) to jedyny silnik. Komentarz recenzji ma nagłówek „Recenzja Orca” i znacznik `orca-pr-review`; stary znacznik sprzed Orca na dawnych PR czyta już tylko `task-cost` (dane historyczne kosztów, na stałe, [HOM-1636](https://linear.app/pawel-linkshell-homelab/issue/HOM-1636)), a checki nazywają się „Orca review”, „Orca review B” i „Orca review B (ręcznie)” ([HOM-1620](https://linear.app/pawel-linkshell-homelab/issue/HOM-1620)). Higiena też działa tylko w Orca ([HOM-1325](https://linear.app/pawel-linkshell-homelab/issue/HOM-1325)). Limit 5 przebiegów na PR, zasada „ten commit już zrecenzowany” i recenzja przyrostowa liczą wyłącznie przebiegi Orca. Gdy rejestr Orca nie odpowiada, start recenzji kończy się kodem 3. `--result` istniejącego przebiegu szuka go w rejestrze Orca. Gdy laptop nie jest połączony (brak serwera Orca), przebieg działa w tle w usłudze `orca-rejestr` (limit 512 MB pamięci). 

### Forma commitów i opisu PR (HOM-645)

Decyzja właściciela z 25.11: reguły formy są sztywne i sprawdzane deterministycznie. Błąd ma wyjść przy tworzeniu commita i PR, a nie dopiero w recenzji (25.11 odrzucono 57% recenzji, głównie za opis PR).

- **Reguły** są w jednym pliku: `.ai/platform/engine/checks/kod/forma.json`.
- **Brak dowodu** ([HOM-2222](https://linear.app/pawel-linkshell-homelab/issue/HOM-2222)): `pr-review` przed startem (nie `--drugi`) uruchamia `kryteria-dowody`; wiersz inny niż ostrzeżenie (np. brak komendy wdrożenia w opisie) kończy start kodem 8, bez przebiegu. Błąd samego skryptu tylko ostrzega. `pr-utworz` (tworzenie i `--edytuj`) zgłasza brak komendy wdrożenia dla każdej klasy.
- **Commit** od 26.11: Conventional Commits, czyli `typ(zakres): temat (HOM-xx)` po angielsku, np. `feat(pr-review): check form before the run (HOM-645)`. Typy: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `build`, `perf`, `revert`. Starsze commity sprawdza tylko dawna reguła (angielski i HOM-xx).
- **Opis PR**: `Closes HOM-xx`, sekcje „Zmiany” i „Weryfikacja” (dla każdego kryterium A-n linia z dowodem), „Delta karty” przy zmianie karty OKF, linia `Klasa: A|B|C` zgodna z plikami, bez stopki Claude Code.
- **Walidator**: `python3 .ai/platform/engine/checks/kod/check_forma.py` (`commit`, `commits`, `pr`). Działa jako hook `commit-msg` (włączenie: `git config core.hooksPath .ai/platform/engine/checks/kod/hooks`), w `run_checks.py` i w `pr-review` przed uruchomieniem recenzji.
- **Tworzenie PR**: `.ai/platform/engine/pr-flow/kod/pr-utworz` składa opis z szablonu, wylicza klasę, sprawdza całość i dopiero wtedy wywołuje `gh pr create` (albo `gh pr edit` z `--edytuj N`). Przy błędzie nic nie wysyła. Treść sekcji (`--zmiany`, `--uwagi`, `--wdrozenie`, `--eval` oraz tekst po `=` w `--dowod` i `--delta`) podaje się wyłącznie plikiem albo przez stdin (`-`, raz na wywołanie): `--wdrozenie wdrozenie.md`, `--dowod A1=a1.md`, `--delta pr-review=delta.md`. Powłoka wykonuje grawisy i `$(…)` w podwójnym cudzysłowie, także w zdalnym łańcuchu `ssh`, zanim skrypt wystartuje; dwa razy uruchomiło to prawdziwe `ssh pve-op` (HOM-1498). Skrypt nie odróżni wyniku podstawienia od zwykłego tekstu, więc tekst podany wprost nadal przyjmuje, ale ostrzega; pustej treści odmawia (kod 2). Argument będący ścieżką istniejącego pliku jest czytany, więc `pr-opis` zapisuje tekst agenta do własnych plików i podaje tylko je.
- **Recenzja**: gdy forma się nie zgadza, `pr-review` kończy się kodem 8 bez przebiegu i bez kosztu. Gdy się zgadza, recenzent bierze wiersz R8 z wyniku walidatora.

### Ewaluacja przed recenzją (HOM-788)

PR ze ścieżkami typu `model-prompt` potrzebuje przed scaleniem zaliczonej ewaluacji `agent-eval-rfc` swojej głowicy ([opis](../../agent-eval/kod/README.md#bramka-przed-scaleniem)). `pr-review` sprawdza ją przed płatnym przebiegiem:

| Stan ewaluacji głowicy | Co robi `pr-review` |
|---|---|
| nie jest wymagana | recenzja jak dotąd |
| brak | uruchamia ją (raz na commit) i kończy się kodem 11, bez recenzji |
| trwa | kod 11, bez recenzji |
| FAIL, głowica za `main` albo trzy przebiegi bez oceny | kod 8 z powodem, bez recenzji |
| nieczytelna macierz, rejestr albo GitHub; reguł z `main` nie da się pobrać ani przez git, ani jako archiwum z GitHuba (dotyczy każdego PR); głowica zmieniła się w trakcie sprawdzania | kod 3, bez recenzji |
| zaliczona | recenzja startuje, w nagłówku zadania jest wiersz `M9` z id przebiegu |
| przepuszczona wyjątkiem właściciela (`/etc/homelab/eval-override`) | recenzja startuje, wiersz `M9: pass for head … by the owner's eval override`; tak samo w recenzjach A i B uruchamianych przez `merge-guard` (HOM-1406) |

Po kodzie 11 uruchom to samo polecenie jeszcze raz, gdy ewaluacja się skończy; PR bez żadnej recenzji bierze wtedy `merge-guard`. Po FAIL skrypt niczego nie powtarza: jedną powtórkę uruchamia agent (`rejestr.py start-eval`), a po niej sam wywołuje `pr-review`. Przypadek, który pada też na `main`, nie blokuje, chyba że PR ma plik klasy C albo spoza klas. Druga recenzja (`--drugi`) nie sprawdza ewaluacji, `--owner-approved` jej nie pomija. Reguły pochodzą z `automerge` z `main` (`.ai/platform/engine/pr-flow/kod/ewaluacja_pr.py`), więc PR ich nie osłabi.

Plik wyjątku istnieje tylko w CT 103 (tam działa `merge-guard`). `pr-review` uruchomiony w CT 104 go nie widzi i przy odmowie lub czekaniu dopisuje to do komunikatu: recenzję głowicy z wyjątkiem uruchom w CT 103 albo zostaw ją `merge-guard`.

### Limit przebiegów i recenzja przyrostowa (HOM-180)

`pr-review` sam pilnuje limitu, zanim uruchomi przebieg:

- **Najwyżej 5 przebiegów na PR** (ręcznie; przebiegi `merge-guard` mają limit z jego budżetu rund, HOM-1250). Skrypt liczy przebiegi `pr-review` tego PR w rejestrze Orca (po linii `PR: #n`, którą skrypt pisze na początku zadania; pole `prNumber` z rejestru to tylko zapas, HOM-190; przerwane przebiegi się nie liczą). Szósty odmawia z kodem wyjścia 5 i komunikatem „Ask the owner”. Agent wpisuje wtedy otwarte uwagi do Lineara i pyta Ciebie. Gdy się zgodzisz, agent uruchamia skrypt z `--owner-approved`: jedna zgoda to jeden dodatkowy przebieg.
- **Bez drugiej recenzji tego samego commita.** Gdy head SHA PR miał już przebieg (także trwający), skrypt odmawia z kodem 6. Najpierw poprawki i nowy push. `--owner-approved` pozwala i na to, np. gdy przebieg padł z przyczyn technicznych.
- **Każdy kolejny przebieg jest przyrostowy.** Pierwszy przebieg czyta cały PR. Następne dostają w treści zadania:
  - w nagłówku (nad pierwszą pustą linią, pisze go tylko skrypt) linie `Previous-Run: <id przebiegu>` i `Previous-Head: <SHA>`,
  - blok „Incremental review” z wierszami FAIL i sekcją „Fixes required” poprzedniego przebiegu (gdy w `graphState` brak wyniku, skrypt bierze go z historii zdarzeń przebiegu).

  Recenzent przechodzi w tryb przyrostowy tylko po liniach `Previous-` w nagłówku (HOM-190). Najpierw sam sprawdza poprzedni przebieg: czy poprzedni SHA jest przodkiem nowego (`git merge-base --is-ancestor`) i czy na PR jest komentarz recenzji tego przebiegu z tymi samymi wierszami FAIL (`gh pr view --json comments`, tylko odczyt). Potem sam liczy `git diff <poprzedni SHA>..<nowy SHA>` tylko dla plików tego PR (także tych, które PR od poprzedniej recenzji usunął albo przywrócił do treści z `main`, [HOM-2051](https://linear.app/pawel-linkshell-homelab/issue/HOM-2051); zmiany wniesione mergem `main` odpadają), sprawdza poprawki i nowe zmiany, a wiersze R, K i C, których zmiany nie dotykają, przepisuje z komentarza („unchanged since …”). Wiersze A, V i E ocenia od nowa w każdym przebiegu, bo ich numer to tylko pozycja na liście ([HOM-730](https://linear.app/pawel-linkshell-homelab/issue/HOM-730)). Poprzedni FAIL rozpoznaje po zdaniu z opisem, nie po numerze, i bez poprawki w diffie zostaje FAIL. Gdy coś się nie zgadza (np. force-push, brak komentarza albo kilka pasujących, komentarz edytowany albo bez macierzy, werdykt FAIL bez zapisanych wierszy FAIL, inne wiersze lub werdykt), robi pełną recenzję i dopisuje o tym jedną linię pod tabelą.

  Dlaczego tak: tekst PR i zadania z Lineara pisze autor. Blok „Incremental review” wklejony w opis PR nie włącza trybu przyrostowego, a diffu z treści zadania recenzent nie używa. Podszycie najwyżej kosztuje pełną recenzję, nie omija sprawdzenia.

### Sprawdzenia przed recenzentem (HOM-731)

Recenzja zaczyna od `python3 .ai/platform/engine/checks/kod/run_checks.py` na head SHA PR. Czerwony wynik kończy recenzję bez oceny reszty macierzy:

- **Orca:** węzeł `checks` (między `checkout` a `scope`) uruchamia sprawdzenia przed jakimkolwiek modelem; czerwone kończą przebieg na `checks.fail`. `pr-review --result` sam wstawia komentarz z jednym wierszem `S2 | FAIL`, końcówką wyjścia (40 linii) i `VERDICT: fail`, ustawia check na „FAIL S2” i zapisuje `REVIEW_FAIL` (z `etap: S2`), więc timer PR nie uruchamia recenzji ponownie. Taki przebieg nic nie kosztuje i **nie liczy się do limitu 5** (ani w `pr-review`, ani w regule `retry-limit` macierzy, ani w `limit_recenzji` wyzwalacza Orca), ale jego commit jest już zrecenzowany (kod 6): najpierw poprawka i push.
- **Tryb przyrostowy** bierze za punkt odniesienia ostatni przebieg z pełną macierzą; przebieg z samym wierszem `S2` (albo `S1`, albo `S3`: nieprzeczytany kawałek diffu) pomija. Gdy innego nie ma, recenzja jest pełna.

Środowisko nie daje czerwonego wyniku: `.ai/modules/glos/kod/test_slownik.py` bez `python3-venv` albo sieci dla pip pisze `SKIP .ai/modules/glos/kod/test_slownik.py: …` i kończy się kodem 0 tylko wtedy, gdy `.ai/modules/glos/kod/` nie różni się od bazy; gdy się zmienił albo różnicy nie da się odczytać, brak venv jest błędem (zepsuty słownik nie przejdzie bez testu). Dlatego host recenzji potrzebuje pakietu `python3-venv`, żeby ocenić PR zmieniający `.ai/modules/glos/kod/`; w CT 104 jest zainstalowany od 29.11.2026 (`apt-get install -y python3-venv`). Testy `pr-powiadomienia` nie potrzebują katalogu `~/homelab`.

### Etap 2 w jednym miejscu (HOM-800)

Decyzja właściciela z 2026-12-01: sprawdzenia deterministyczne idą raz na commit, zanim ruszy jakikolwiek model. `.ai/platform/engine/pr-flow/kod/etap2 <PR>` liczy wynik dla głowy PR i zapisuje go w `~/.local/state/homelab/etap2/<sha>.json` (CT 103). Pola:

- `run_checks`: `run_checks.py --base origin/main` na głowie (osobny worktree, jak w CI i w węźle `checks`);
- `k1_k3`: tylko klasa B, `recenzja-b` wzięty z `origin/main` (K1 pliki właściciela, K2 sekrety, K3 zakres agentów). Liczy się przed `run_checks`: przy znaleziskach `run_checks` nie startuje (`exit: pominiete`), a wynik to FAIL (HOM-2222);
- `model_prompt`: ścieżki typu `model-prompt` z macierzy wymagają głowy zawierającej `origin/main` (sam eval sprawdza dalej `automerge`);
- `plan_wdrozenia`: PR klasy B, który zmienia stos albo komponent w `deploy/<x>/` albo w `<x>/kod/` jednego z korzeni kodu (także domeny), albo wygenerowane pliki spięcia stosu `.ai/domains/_spiecie/<stos>/` (tylko stos z listy `stosy` w `klasy.json`, bo te pliki wysyła wyłącznie `app-deploy`) ([HOM-2177](https://linear.app/pawel-linkshell-homelab/issue/HOM-2177)) (bez `*.md`, testów i danych pomiarowych Jev, czyli plików dokładnie `.ai/platform/engine/jev/kod/data/<nazwa>.jsonl`, które nie trafiają na żaden host ([HOM-2052](https://linear.app/pawel-linkshell-homelab/issue/HOM-2052)), i bez jednostek, których `deploy-exception.yaml` na `origin/main` kończy `policy.none` słowami „nothing is installed on a host” ([HOM-2276](https://linear.app/pawel-linkshell-homelab/issue/HOM-2276)); brak tego pliku, plik nieczytelny albo inne słowa nie zwalniają, a wersja z PR-a się nie liczy; linię `Wdrożenie:` dowolnej treści nadal wymaga wtedy `check_forma.py`), podaje w linii `Wdrożenie:` albo w sekcji `## Wdrożenie` trzy części z etykietami: `Wdrożenie: <komenda>; Sprawdzenie: <jak>; Wycofanie: <jak>` (HOM-1143). Część `Wdrożenie` to dokładnie tekst wygenerowany z `policy.toml`: po jednej komendzie `` `ssh pve-op app-deploy <x>` `` albo `` `ssh pve-op deploy <x>` `` na cel, alfabetycznie, rozdzielone `, `; każdy inny tekst to luka, a komunikat podaje oczekiwaną linię. `pr-utworz` wstawia tę część sam, więc w pliku dla `--wdrozenie` pisze się tylko `Sprawdzenie: …; Wycofanie: …`. `Sprawdzenie` i `Wycofanie` muszą być i nie mogą być puste (`brak`, `bez`, `nie dotyczy` to luka), a ich treść stoi w tej samej linii co etykieta; dalsze linie mogą dodać szczegóły, ale nie wypełnią pustej części. Etykieta napisana dwa razy to luka; słowo etykiety małą literą w środku zdania (np. „to najnowsze wdrożenie: …”) jest zwykłym tekstem, o ile plan ma tę etykietę gdzie indziej (HOM-2335). Gdy plan jest jedynym błędem etapu 2, wystarczy poprawić opis PR: merge-guard sam uruchamia `etap2` na tym samym commicie, najwyżej raz na parę (commit, opis). `etap2` czyta wtedy od nowa tylko plan, a zapisane wyniki `run_checks` i K1–K3 zostają, więc ich błędu zmiana opisu nie usuwa. Runda zużyta przez ten błąd nie wraca. Gdy przeliczenie się nie uruchomi albo nie zostawi wyniku, merge-guard nie ponawia go dla tego samego opisu: trzeba zmienić opis jeszcze raz albo uruchomić `etap2 <PR>` w CT 103. `pve-op` wolno w nich nazwać tylko jako całą komendę w jednej parze backticków, `` `ssh pve-op <operacja> …` ``: w `Sprawdzenie` operacja odczytu (`READ_OPS`), w `Wycofanie` operacja zmieniająca (`LANES` bez `READ_OPS`). Listy czytane są, bez uruchamiania, z `.ai/platform/services/pve-op/kod/pve-op` z `origin/main`. Kroki przed wdrożeniem idą pod osobną etykietę `Przed wdrożeniem:` (jedna linia), której bramka nie czyta; `pr-utworz` daje ją w osobnej linii nad linią `Wdrożenie:`. Skoro ta część nie jest czytana, komenda wdrożenia wpisana tam (np. `ssh pve-op deploy <stos>`) też przejdzie; ocenia to recenzent. Granica: tekstu bez `pve-op` oraz tego, czy operacja dotyczy właściwego celu i coś sprawdza (np. `help` i `recent` to operacje odczytu), bramka nie ocenia; robi to recenzent. Politykę i listy czyta tylko PR klasy B ze zmianą do wdrożenia, zawsze z `origin/main`, nigdy z checkoutu ani z głowy PR (PR, który zmienia te pliki, jest klasy C i planu nie potrzebuje). Gdy nie da się ich pobrać, odczytać albo sparsować, albo mają inną strukturę (`[apps]`/`[deploy]` nie jest tabelą, `stacks`/`components` nie jest listą napisów, `READ_OPS` i `LANES` nie są pojedynczymi literałami: zbiorem i słownikiem napisów), plan blokuje z komunikatem „nie udało się odczytać policy.toml albo pve-op; uruchom ponownie, to nie błąd opisu PR”: przy ponownym odczycie zapisanego wyniku nic się nie zapisuje (następne wywołanie próbuje znowu), a gdy `git show` albo parser zawiedzie po udanym pobraniu w przebiegu liczącym, zapisuje się plan z błędem bez `plan_key`.

`pr-review` po sprawdzeniu limitu (kody 5 i 6) bierze ten wynik, a gdy go nie ma, najpierw uruchamia etap 2:

- **porażka**: kod 8 jak przy formie, bez przebiegu i bez kosztu modelu, nie liczy się do limitu; check „FAIL etap 2” z pierwszym powodem. Poprawka i push; sam opis PR poprawia `pr-utworz --edytuj` (plan jest czytany z opisu na nowo, bez nowego commita).
- **sukces**: nagłówek zadania dostaje linię `S2: pass <sha> run_checks [K1-K3]`, a węzły Orca `checks` (`pr-review`) i `kontrole` (`pr-review-b`) nie uruchamiają sprawdzeń drugi raz (`.ai/platform/engine/orca/kod/glowa-pr etap2`).
- **brak wyniku** (błąd albo dłużej niż 30 min): tylko ostrzeżenie; workflow sprawdza sam, jak przed HOM-800.

Sprawdzenia liczą dwa procesy w tle: nadzorca i uruchomiony przez niego worker, więc przerwany `pr-review` (efektor `merge-guard` daje mu 420 s) ich nie zabija; kolejne wywołanie czeka na wynik. Kto co zapisuje (HOM-814):

- **worker** pisze tylko prywatny plik swojego przebiegu `<sha>.<pid wywołującego>-<uuid>.json` (plik tymczasowy, `fsync`, podmiana), jako ostatnią czynność;
- **nadzorca** publikuje ten wynik do wspólnego `<sha>.json` dopiero, gdy worker zakończył się kodem 0. Nieudany lub zabity worker albo nieudana publikacja nie publikują nic: prywatny plik znika, a powód trafia do `<sha>.err`;
- **wywołanie, które uruchomiło przebieg**, odpowiada tylko opublikowanym wynikiem tego przebiegu: z `<sha>.json`, dopóki wskazuje ten przebieg, a gdy zastąpił go późniejszy, ze swojego prywatnego pliku po kodzie 0 nadzorcy; inaczej nie ma wyniku. Wywołanie, które dołączyło do cudzego przebiegu, czyta wspólny plik;
- wywołanie usuwa tylko prywatne pliki swojego przebiegu. Pliki procesów, które już nie istnieją, sprząta następne wywołanie, gdy żaden przebieg dla tego SHA nie działa.

`etap2 <PR> --nowy` liczy od nowa (np. po awarii hosta): czeka, aż skończy się przebieg, który już trwa, usuwa zapisany wynik i odpowiada tylko własnym przebiegiem. Gdy ten przebieg niczego nie opublikuje, wyniku nie ma (kod 2 albo 4); starego nie dostaniesz. Publikacja, usunięcie i start przebiegu idą pod blokadą `<sha>.guard`; plan wdrożenia z nowego opisu PR trafia tylko do wyniku opublikowanego w tej chwili.

### Przebieg przerwany limitem użycia (HOM-153)

Gdy recenzent trafi na limit Claude („You've hit your 5-hour limit”), przebieg Orca kończy się jako nieudany i nikt go nie wznawia. Taki przebieg nie jest FAILem:

- `pr-review` kończy się kodem 7, nie wstawia komentarza na PR, a check „Orca review” zostaje żółty („Przerwane limitem”);
- przerwany przebieg nie liczy się do limitu 5, a kolejny przebieg przyrostowy bierze za punkt odniesienia ostatnią prawdziwą recenzję;
- ten sam commit można zrecenzować ponownie po resecie limitu (nowy przebieg, bez wznawiania).

Pusty przebieg (HOM-1268, HOM-1332): gdy krok modelu nie wystartował (kod kroku 126/127, np. brak `claude` w PATH po `ssh`) albo zakończył się błędem bez żadnej odpowiedzi (np. Codex z kodem 1 po wyczerpaniu limitu konta w recenzji B sprzed HOM-1334, gdy recenzję B robił Codex; kod 124, czyli przekroczony czas kroku, nadal liczy się jako przebieg), przy koszcie 0 i zerze tokenów, to awaria infrastruktury, nie recenzja. `pr-review` kończy się kodem 13 (`verdict=infra`), nie wstawia komentarza ani FAIL-a, status dostaje stan `error`, który merge-guard czyta jako „nieznane” (jedna ponowna próba, bez rundy), przebieg nie liczy się do limitu, a ten sam commit można zrecenzować ponownie.

Kody wyjścia: 0 PASS, 1 FAIL, 2 zły PR albo wywołanie, 3 błąd rejestru Orca, 4 przekroczony czas, 5 limit przebiegów, 6 commit już recenzowany albo właśnie prowadzi go merge-guard (HOM-2278: czekaj na status `merge-guard`), 7 przebieg przerwany limitem użycia (po resecie uruchom recenzję ponownie), 13 pusty przebieg bez modelu (awaria hosta, uruchom ponownie), 8 błędy formy PR albo odmowa ewaluacji, 11 ewaluacja przed recenzją ruszyła albo trwa, 12 głowica PR jest inna niż w `PR_REVIEW_GLOWICA` (ustawia ją timer; nic nie startuje).

### Check „Orca review” na PR (HOM-101)

Recenzję widać na liście checków PR jako **Orca review**:

- żółty (pending) „Recenzja trwa” od startu przebiegu,
- zielony (PASS) albo czerwony (FAIL) po werdykcie, z linkiem do komentarza z macierzą.

Nie merguj PR, dopóki ten check nie jest zielony. Gdy go nie ma, recenzja jeszcze nie ruszyła (agent czeka na CI). GitHub Free nie zablokuje merge'u w prywatnym repo, więc to tylko informacja.

Wymaga uprawnienia **Commit statuses: Read and write** w tokenie agenta. Bez niego recenzja działa jak dotąd, tylko bez checka.

### Klasy PR

Klasy wynikają z ryzyka, nie z katalogu ([HOM-584](https://linear.app/pawel-linkshell-homelab/issue/HOM-584)). `automerge` przypisuje każdy zmieniony plik do klasy. O PR decyduje najostrzejsza: jeden plik klasy C albo spoza klas i PR scalasz Ty.

| Klasa | Kiedy | Pliki | Kto scala |
|---|---|---|---|
| **A** | nic nie działa na żywo | pliki `README.md`, karty OKF `.ai/okf/*.md`, `.ai/okf-format.md`, `.ai/index.md`, pliki agentów usług w `.ai/platform/services/*/agent/` i `.ai/modules/<m>/` poza `kod/` (także `agent.yaml`, `invariants.yaml`), słowniki domen `.ai/domains/*/domena.yaml`, testy `.ai/platform/engine/checks/kod/test_*.py`, reszta `scripts/**` | agent |
| **B** | działa na żywo, ale ma potok wdrożenia, smoke i wycofanie (HOM-581, HOM-583) | stosy z `[apps]` w `pve-op` (`deploy/<stos>/**`, także compose, `Dockerfile`, `*.env.example`), kod domen `.ai/domains/<domena>/kod/**` i generowane pliki spięcia `.ai/domains/_spiecie/<stos>/**` ([HOM-2146](https://linear.app/pawel-linkshell-homelab/issue/HOM-2146)), komponenty hosta z `[deploy]` (`deploy/<komponent>/**`) poza klasą C, skrypty agentów w `.ai/platform/engine/{pr-flow,merge-guard,handoff,ledger}/kod/**`, reszta `.ai/platform/engine/jev/kod/**`, workflow Orca `.ai/orca/workflows/**` | agent, potem wdraża i sprawdza |
| **C** | pliki uprawnień agenta | lista niżej | Ty |
| poza klasami | działa na żywo bez wycofania albo nowe | reszta `deploy/` (nowy stos, `gh-runner`), reszta `.ai/` (np. `.ai/orca/eval/`), pliki w katalogu głównym repo | Ty |

Jedno źródło: [`.ai/platform/engine/pr-flow/kod/klasy.json`](klasy.json). Czyta go `automerge`, a [`.github/CODEOWNERS`](../../../../../.github/CODEOWNERS) jest z niego generowany (`.ai/platform/engine/pr-flow/kod/automerge --codeowners > .github/CODEOWNERS`); test nie przepuści różnicy. Listy stosów i komponentów test porównuje z `.ai/platform/services/pve-op/kod/policy.toml`: co agent może wdrożyć i wycofać, to może scalić. Pliki w `.ai/modules/<x>/kod/` (nowe miejsce kodu z `deploy/<x>/`, decyzja D12, HOM-1117) mają tę samą klasę co w `deploy/<x>/`, choć reszta `.ai/modules/` to klasa A. Samo przeniesienie pliku z `deploy/<x>/` do `.ai/modules/<x>/kod/` bez zmiany treści (GitHub: `changes` = 0) i trybu pliku (bit wykonywalności, czytany z drzew git bazy i głowy, [HOM-1290](https://linear.app/pawel-linkshell-homelab/issue/HOM-1290)) zachowuje klasę: `automerge`, `pr-etykiety` i kontrola formy liczą je jedną regułą `stack_move()`; przeniesienie pliku klasy C, spoza listy klas, konfiguracji Tailscale (`ts-config/`) albo ze zmianą treści lub trybu dalej scalasz Ty. Wyjątek: przeniesienie, w którym zmieniły się tylko cele względnych linków Markdown `](…)` (tylko w plikach `.md`; inny plik może być wdrażany, więc musi zostać bez zmian), zostaje klasy stosu; tę samą regułę `links_only()` z `recenzja-b` stosuje kontrola K3 recenzji B ([HOM-1319](https://linear.app/pawel-linkshell-homelab/issue/HOM-1319)) ([HOM-1271](https://linear.app/pawel-linkshell-homelab/issue/HOM-1271), [HOM-1278](https://linear.app/pawel-linkshell-homelab/issue/HOM-1278)). Plik albo dowiązanie w miejscu katalogu `.ai/modules/<x>` lub jego `kod` scalasz Ty, tak jak dla `deploy/<x>`. To samo dotyczy `<x>/kod/` w pozostałych korzeniach kodu: `.ai/platform/engine/`, `.ai/platform/services/`, `.ai/infra/updates/` i `.ai/infra/compute/` ([HOM-1670](https://linear.app/pawel-linkshell-homelab/issue/HOM-1670)) oraz w `.ai/domains/` ([HOM-2177](https://linear.app/pawel-linkshell-homelab/issue/HOM-2177)); przyszłe miejsca komponentów klasy C (`.ai/platform/services/pve-op/kod/`, `.ai/platform/engine/<c>/kod/` dla claude-gate, claude-code, codex, orca, bramka, zapora-agentow i merge-guard-rundy) są na liście C. Plik albo dowiązanie w miejscu folderu jednostki lub jego `kod` scalasz Ty, także w `.ai/domains/` ([HOM-2166](https://linear.app/pawel-linkshell-homelab/issue/HOM-2166)); pliki wewnątrz jednostki poza `kod/` (np. `module.yaml`) zostają klasy A. Zmiana klas to klasa C, bo `klasy.json` i `automerge` są na liście C. GitHub Free nie egzekwuje `CODEOWNERS` w prywatnym repo, więc plik jest opisem zasady i zacznie działać, gdy repo dostanie ochronę gałęzi.

#### Klasa B

W stosie agent scala także compose i `Dockerfile`. Złą zmianę łapie smoke po wdrożeniu, a `wdroz.py` ją wycofuje (`app-rollback`, `deploy-rollback`, do 24 h). Skrypt nie czyta składni Compose ani Dockera; strażnikiem treści jest recenzja PR (druga, niezależna recenzja klasy B: HOM-586).

Mimo klasy B Ty scalasz, gdy PR:

- zmienia cokolwiek w **`deploy/<stos>/ts-config/`** (Tailscale Serve i Funnel): wystawienie poza sieć domową nie cofa się wycofaniem;
- **dodaje plik `.env`** (sekrety nie trafiają do repo);
- **usuwa albo przenosi plik** (tak samo w klasie A).

Czego skrypt nie wykryje: szkodliwej zmiany w kodzie albo konfiguracji. Tu strażnikiem jest recenzja PR, a dla klasy B także druga, niezależna recenzja (niżej).

##### Druga recenzja klasy B (HOM-586)

PR klasy B scala się i wdraża bez człowieka, więc dostaje dwie recenzje tego samego SHA. `merge-guard` i `automerge` scalają klasę B tylko przy PASS obu recenzji tej samej głowy, w każdej rundzie; każdy FAIL drugiej recenzji blokuje, a tuż przed scaleniem oba czytają jeszcze raz statusy `Orca review` i `Orca review B` głowy ([HOM-1078](https://linear.app/pawel-linkshell-homelab/issue/HOM-1078), [HOM-1083](https://linear.app/pawel-linkshell-homelab/issue/HOM-1083), decyzja właściciela 2026-12-05, zastępuje D2 z [HOM-866](https://linear.app/pawel-linkshell-homelab/issue/HOM-866) i [HOM-883](https://linear.app/pawel-linkshell-homelab/issue/HOM-883)):

1. zwykłej recenzji `pr-review` (Opus, macierz kryteriów),
2. drugiej recenzji: `.ai/platform/engine/pr-flow/kod/pr-review <PR> --issue-file F --drugi` uruchamia w Orca workflow `pr-review-b` (`.ai/orca/workflows/pr-review-b.yaml`). Ma inny prompt (szuka tego, co zepsuje albo osłabi działający stos: uruchomienie, dane, ekspozycja, wycofanie, zgodność z opisem PR), inny model (Claude Sonnet, ustawiony w pliku workflow, nie przez skrypt; [HOM-1334](https://linear.app/pawel-linkshell-homelab/issue/HOM-1334)), nie czyta pierwszej recenzji. Kolejny przebieg jest przyrostowy, ale tylko względem własnego poprzedniego ([HOM-734](https://linear.app/pawel-linkshell-homelab/issue/HOM-734)): ocenia zmiany od tamtego commita (także pliki, które PR od tego czasu usunął albo przywrócił do treści z `main`), wiersz B5 (zgodność z opisem) ocenia zawsze od nowa, a poprzedni FAIL znika tylko z dowodem poprawki. Przed startem `pr-review` sprawdza komentarz poprzedniego przebiegu: musi być jeden, nieedytowany i zgodny z rejestrem Orca. Gdy coś się nie zgadza, recenzja obejmuje cały PR, a komentarz podaje powód w linii „Tryb: pełna (…)”. Komentarz w PR ma znacznik `orca-pr-review-b`, status commita „Orca review B” (tylko z przebiegu `merge-guard`; ręcznie uruchomiona druga recenzja publikuje status „Orca review B (ręcznie)”, którego `merge-guard` ani `automerge` nie liczą, HOM-1257; dlatego gdy działa `merge-guard`, ręczne `--drugi` niczego nie uruchamia i kończy się kodem 6, a wyjątek daje `--owner-approved`, [HOM-2068](https://linear.app/pawel-linkshell-homelab/issue/HOM-2068); przy PR klasy A lub C komunikat mówi, że druga recenzja dotyczy tylko klasy B, [HOM-2069](https://linear.app/pawel-linkshell-homelab/issue/HOM-2069)), osobny limit przebiegów (5 ręcznie, budżet rund przy `merge-guard`).

W drugiej recenzji są trzy kontrole deterministyczne bez modelu, skrypt `.ai/platform/engine/pr-flow/kod/recenzja-b`. Zasady bierze zawsze z bazy (`origin/main`), nigdy z PR, więc PR nie poluzuje reguł, które go oceniają:

- **K1 pliki właściciela**: żadna zmieniona ścieżka (ani źródło przeniesienia) nie ma właściciela w `.github/CODEOWNERS` (ostatni pasujący wzorzec wygrywa). Od HOM-584 `CODEOWNERS` powstaje z `klasy.json`, więc to druga kontrola tych samych klas, liczona z bazy;
- **K2 sekrety**: żadna dodana linia nie zawiera wartości o kształcie sekretu (`secret_values()` z `.ai/platform/engine/checks/kod/check_secrets.py`); gdy GitHub nie zwraca diffu pliku, który nie jest samym przeniesieniem, skrypt czyta przez `gh` cały plik z głowy PR i sprawdza go na sekrety ([HOM-1071](https://linear.app/pawel-linkshell-homelab/issue/HOM-1071)); plik binarny, większy niż 1 MiB, nie w UTF-8 albo nie do odczytania nadal odmawia;
- **K3 zakres**: każda zmieniona ścieżka w `deploy/` i w katalogach `kod/` (moduły, silnik, usługi, infrastruktura, domeny: lista `KOD_ROOTS` w skrypcie, sprawdzana testem z `KORZENIE` w `stosy.py`) mieści się w `write_paths` któregoś agenta. Wygenerowany plik spięcia `.ai/domains/_spiecie/<stos>/<plik>` przechodzi, gdy `write_paths` obejmują ten sam `<plik>` w katalogu `kod/` tego stosu, więc opiekun nie potrzebuje szerszych ścieżek ([HOM-2150](https://linear.app/pawel-linkshell-homelab/issue/HOM-2150)). Kod domeny obejmuje plik samej domeny `.ai/domains/<domena>/agent/agent.yaml`; ma go dziś tylko `papers-and-money`, a kod innej domeny jest odrzucany, dopóki jej plik nie trafi na `main`. Czyta go tylko K3: `kontekst` i hook `macierz-akcji` tam nie zaglądają, więc żadna sesja nie dostaje przez to nowych ścieżek ([HOM-2177](https://linear.app/pawel-linkshell-homelab/issue/HOM-2177)). Obowiązuje plik modułu `.ai/modules/<m>/agent/agent.yaml`, potem plik komponentu bez modułu `.ai/platform/services/<x>/agent/agent.yaml`. Ręcznie, w kroku `kontrole` i w `automerge` brani są wszyscy agenci z bazy ze wszystkich katalogów agentów (`AGENT_DIRS` w skrypcie); brak jednego katalogu nie przeszkadza, a trwały błąd odczytu listy albo brak wszystkich kończy się odmową `automerge` z kodem 4 ([HOM-1110](https://linear.app/pawel-linkshell-homelab/issue/HOM-1110)). Chwilowy błąd API GitHuba przy odczycie tej listy albo pojedynczego pliku z bazy PR (5xx, 429, limit zapytań, przekroczony czas) kończy `automerge` kodem 2, a `merge-guard` ponawia próbę ([HOM-2277](https://linear.app/pawel-linkshell-homelab/issue/HOM-2277), [HOM-2284](https://linear.app/pawel-linkshell-homelab/issue/HOM-2284)). Trwały błąd pobrania pliku agenta (inny niż 404) też odmawia scalenia. Czyste przeniesienie stosu (rename z `deploy/<x>/` do katalogu `kod/` tego stosu z tą samą treścią i tym samym trybem pliku; reguła ścieżek jak w `stack_move()` w `automerge`) K3 ocenia tylko po celu, nie po źródle. W `automerge` tryb i treść są czytane z drzew GitHuba (baza scalenia z `main` i head); gdy odczyt się nie uda, źródło jest oceniane jak dotąd ([HOM-1280](https://linear.app/pawel-linkshell-homelab/issue/HOM-1280)). Wyjątek: dane pomiarowe Jev, dokładnie `.ai/platform/engine/jev/kod/data/<nazwa>.jsonl`, nie potrzebują agenta; podkatalog, inne rozszerzenie i druga nazwa pliku przy zmianie nazwy są oceniane jak dotąd, a K1 i K2 działają na tych danych bez zmian ([HOM-2052](https://linear.app/pawel-linkshell-homelab/issue/HOM-2052)).

Kontrole działają dwa razy: jako krok `kontrole` przebiegu `pr-review-b` (znalezisko kończy przebieg porażką, cokolwiek napisał recenzent) i jeszcze raz w `automerge` na danych z API GitHuba. Ręcznie: `.ai/platform/engine/pr-flow/kod/recenzja-b --base origin/main --head HEAD` (kod 0 brak znalezisk, 1 znaleziska, 2 błąd).

Scalenie to nie wdrożenie. Po scaleniu klasy B skrypt wypisuje, co wdrożyć: stos przez `ssh pve-op app-deploy <stos>` ([opis](../../../services/pve-op/kod/README.md#stosy-dockera-w-ct-101-app-deploy)), komponent przez `ssh pve-op deploy <komponent>`; skrypty i workflow Orca działają z `main`, więc agent sprawdza następny przebieg (wycofanie = revert PR).

#### Klasa C

Zawsze Ty, nawet gdy plik pasuje też do klasy A albo B:

- zasady i ustawienia agenta: `CLAUDE.md` i `CLAUDE.local.md` w dowolnym katalogu, `.claude/**` w dowolnym katalogu, Twoje decyzje i reguły `.ai/platform/decisions/**`, `.ai/platform/policies/**`, `.ai/okf/decisions/**`, `.ai/okf/policies/**`, a także katalogi `decisions/` i `policies/` w `.ai/infra/`, `.ai/platform/`, `.ai/domains/` i `.ai/modules/` na każdym poziomie aż do katalogu jednostki, ale nie w `kod/` ([HOM-2154](https://linear.app/pawel-linkshell-homelab/issue/HOM-2154)); także plik albo dowiązanie o dokładnie takiej nazwie w miejscu katalogu, również w `.ai/okf/` ([HOM-2181](https://linear.app/pawel-linkshell-homelab/issue/HOM-2181)),
- CI: `.github/**`,
- bramka scalania i recenzji: `.ai/platform/engine/pr-flow/kod/automerge`, `.ai/platform/engine/pr-flow/kod/test_automerge.py`, `.ai/platform/engine/pr-flow/kod/klasy.json`, `.ai/verifiability-matrix.json`, konfiguracja Renovate (co Renovate scala sam), `.gitmodules`,
- uprawnienia agentów w CT 104: `.ai/platform/engine/orca/kod/silnik.py`, bo ustala flagi, z którymi startuje każdy `claude -p` (pominięcie pytań o uprawnienia, izolacja recenzenta; [HOM-745](https://linear.app/pawel-linkshell-homelab/issue/HOM-745)). Cała reszta `.ai/platform/engine/orca/kod/` też jest w klasie C (ostatni punkt tej listy),
- sprawdzenia: `.ai/platform/engine/checks/kod/**` poza testami `test_*.py`,
- dostęp agenta do hostów i aplikacji: `.ai/platform/services/pve-op/kod/**`, `.ai/platform/engine/claude-gate/kod/**`, `.ai/platform/engine/claude-code/kod/**`, `.ai/platform/engine/bramka/kod/**`, `.ai/platform/engine/zapora-agentow/kod/**`, sejf `.ai/platform/services/vaultwarden/kod/**`,
- skrypt, który działa jako root wewnątrz CT 108 `bramka`, choć leży w komponencie klasy B: `.ai/infra/compute/docker/kod/instaluj-docker-apt.sh` ([HOM-2114](https://linear.app/pawel-linkshell-homelab/issue/HOM-2114)).
- to, co `homelab-repo-sync` instaluje jako root prosto z `main`, bez potoku i wycofania: `.ai/platform/engine/orca/kod/**` (m.in. ustawienia zarządzane Claude Code), bramka Jev `.ai/platform/engine/jev/kod/jev.py` i `gate.py`, `.ai/orca/host-op/**`.

### Warunki merge'u

`automerge` merguje tylko wtedy, gdy wszystko jest spełnione. W każdym innym przypadku odmawia i wypisuje powody:

- wyłącznik nie jest włączony,
- PR jest otwarty, nie jest draftem i ma w opisie `Closes HOM-xx`,
- GitHub Actions dla head SHA jest zielony: każdy krok ocenia najnowszy przebieg, w którym ten krok się wykonał ([HOM-236](https://linear.app/pawel-linkshell-homelab/issue/HOM-236)). Nowszy zielony przebieg zastępuje więc starszy czerwony, np. po poprawie opisu PR. Przebieg po edycji opisu sprawdza tylko opis, więc nie zakryje czerwonego kroku kodu z wcześniejszego pełnego przebiegu. Każdy niezakończony przebieg tego SHA wstrzymuje merge,
- najnowszy przebieg `pr-review` dla tego PR i tego samego SHA skończył się (`status` `done`), a jego ścieżka w grafie (`graphState.taken`) kończy się wyjściem `pass` kroku `verdict`; sam stan kroku „done” nie wystarcza, bo w grafie krok `if` jest „done” na obu wyjściach (HOM-398). Przebieg bez ścieżki ocenia się po stanie kroku `verdict` (sprawdzane w rejestrze Orca, nie w komentarzach PR); dla przebiegu wznowionego po limicie ta sama reguła na tekście ostatniego kroku ([wyżej](#przebieg-przerwany-limitem-użycia-hom-153)),
- każdy plik jest klasy A albo B i nie trafia żadna odmowa klasy B,
- dla klasy B: najnowszy przebieg drugiej recenzji (`pr-review-b`) tego SHA przeszedł, a jej kontrole K1–K3 nic nie znalazły ([druga recenzja](#druga-recenzja-klasy-b-hom-586)); tuż przed `gh pr merge` najnowsze statusy `Orca review` i `Orca review B` głowy są `success` (HOM-1083).

Wyjątek (decyzja D5, [HOM-866](https://linear.app/pawel-linkshell-homelab/issue/HOM-866)): PR tylko z dokumentacją (`automerge.docs_only`: każdy plik, także źródło przeniesienia, jest klasy A i jest kartą `.ai/okf/**/*.md`, plikiem `README.md` w `.ai/` (Twoja decyzja z 2026-12-20, [HOM-1874](https://linear.app/pawel-linkshell-homelab/issue/HOM-1874)) albo plikiem `*.md` poza `.ai/`, bez ścieżek `model-prompt`) nie potrzebuje przebiegu `pr-review`; w dzienniku `review_run: docs-only`. Jeśli jednak przebieg `pr-review` tej głowy ruszył, najnowszy z nich decyduje ([HOM-1610](https://linear.app/pawel-linkshell-homelab/issue/HOM-1610)): trwający, zakończony werdyktem innym niż `pass` albo zatrzymany na czerwonych sprawdzeniach (`checks`) blokuje scalenie; przebieg przerwany wcześniej (checkout, recenzent, anulowanie) nie blokuje. CI, forma i klasy obowiązują dalej.

Odrzucenie recenzji B przez właściciela (kod TOTP, [HOM-1251](https://linear.app/pawel-linkshell-homelab/issue/HOM-1251); linia `<PR> B <sha40> HOM-xx` w pliku roota) dotyczy jednego `head`. Werdykt FAIL kończy przebieg `pr-review-b` jako `failed`, więc `automerge` przyjmuje odrzucenie tylko wtedy, gdy FAIL jest jedynym powodem: kroki przed werdyktem udane, raport pełny, dla tego PR-a i `head`, z wierszem `B<n>` FAIL i bez wiersza `S<n>` FAIL ([HOM-2024](https://linear.app/pawel-linkshell-homelab/issue/HOM-2024)). Każdy inny `failed` blokuje dalej.

Merge jest przypięty do sprawdzonego commita (`gh pr merge --squash --match-head-commit`). Gdy ktoś wypchnie coś po sprawdzeniu, GitHub odrzuci merge.

PR-y klas A i B scala sam `merge-guard`, a `main` ma ochronę gałęzi z wymaganym statusem `merge-guard`: [README merge-guard](../../merge-guard/kod/README.md#recenzja-i-scalenie-bez-właściciela).

### Etykiety PR (HOM-462)

Każdy PR ma etykiety, żeby w GitHubie było widać kolejkę właściciela, stan recenzji i to, co czeka na wdrożenie. Nadaje je `.ai/platform/engine/pr-flow/kod/pr-etykiety <PR>` (`--dry-run` tylko wypisuje). Uruchamiają go: hook po `gh pr create`, `pr-review` po wyniku, `automerge` po scaleniu. Workflow `.github/workflows/pr-etykiety.yml` (runner w CT 105, przy każdym pushu i scaleniu) dodaje właściciel po scaleniu HOM-462; dopóki go nie ma, sam nowy push nie zdejmuje etykiety `recenzja:*` — zrobi to dopiero kolejne uruchomienie skryptu.

| Grupa | Etykiety | Skąd |
|---|---|---|
| Klasa | `klasa:A`, `klasa:B`, `klasa:C` | pliki PR i reguły `automerge`; `klasa:C` = scala właściciel |
| Rodzaj | `rodzaj:feature`, `rodzaj:bug`, `rodzaj:improvement`, `rodzaj:docs` | etykiety zgłoszenia w Linear |
| Stan | `recenzja:pass`, `recenzja:fail` | komentarz recenzji dla bieżącego commita; przy następnym uruchomieniu skryptu po nowym pushu bez recenzji etykieta znika |
| Stan | `czeka-na-właściciela` | etykieta zgłoszenia w Linear |
| Wdrożenie | `do-wdrożenia` → `wdrożone` albo `wycofane` | scalony PR zmieniający w stosie z `manifest.json` cokolwiek poza plikami `*.md`, testami, skryptami tworzenia CT i plikami działającymi z kopii repo (`REPO_RUN` w `pr-etykiety`, HOM-2077; cała jednostka, gdy `policy.none` w jej `deploy-exception.yaml` mówi „nothing is installed on a host”, [HOM-2216](https://linear.app/pawel-linkshell-homelab/issue/HOM-2216)) (z innych scalonych PR-ów stara `do-wdrożenia` znika, chyba że PR zmienia plik kopiowany ręcznie w katalogu bez `manifest.json`, np. `.ai/platform/services/pve-op/kod/` albo `.ai/platform/engine/zapora-agentow/kod/`); `renowacja` (HOM-582) przełącza po wdrożeniu i kontroli dryfu (`wycofane` po teście ❌ i wycofaniu), wdrożenia ręczne widzi codzienne `--uzgodnij` ([HOM-1347](https://linear.app/pawel-linkshell-homelab/issue/HOM-1347)), agent może też ręcznie `--wdrozone`. Dryf potwierdza tylko `manifest.json` i pliki z manifestu bez `build`: PR z plikiem wejściowym obrazu (`build`), `Dockerfile` albo plikiem spoza manifestu (np. `config` kopiowany ręcznie) zostaje `do-wdrożenia` do `renowacja` albo `--wdrozone`. Obraz potwierdza też `drift json` ([HOM-1400](https://linear.app/pawel-linkshell-homelab/issue/HOM-1400)): `built` ma każdą usługę z `build` zmienionych plików, a zapisany commit zawiera merge tego PR; `Dockerfile` bez `build` w manifeście, brak zapisu albo błąd porównania commitów zostawia etykietę. Wyjątek ([HOM-1384](https://linear.app/pawel-linkshell-homelab/issue/HOM-1384)): pliki spoza manifestu, które porównuje `pve-op`, potwierdza host: `.ai/platform/services/pve-op/kod/pve-op` i `policy.toml` przez `ssh pve-op self-update-diff`, `claude-gate.py` i `claude-gate.service` przez wiersz `claude-gate` w `ssh pve-op drift json` (`claude-gate-check` stoi też na ASUS-ie, którego dryf nie sprawdza, więc czeka na `--wdrozone`); bez zgodności albo bez odpowiedzi (np. okno kopii 01:55–04:47) etykieta zostaje. Etykiety nie trzyma też plik spoza manifestu tylko przeniesiony z `deploy/<x>/` do `.ai/modules/<x>/kod/` pod tą samą ścieżką, bez zmiany treści ([HOM-1578](https://linear.app/pawel-linkshell-homelab/issue/HOM-1578)). Etykiety nie trzymają pliki nigdy nieinstalowane ([HOM-1379](https://linear.app/pawel-linkshell-homelab/issue/HOM-1379)): `*.md`, testy, przykłady `*.sample.json`, `*.example`, `utworz-ct.sh`, `instaluj-docker-apt.sh`, `ct/setup.sh` leżący w folderze z `utworz-ct.sh` ([HOM-2022](https://linear.app/pawel-linkshell-homelab/issue/HOM-2022)), `*-schemat.py`, `przejecia.py`, `zestaw.py`, pliki usunięte i pliki z katalogu stosu, którego już nie ma; plik z manifestu liczy się zawsze po manifeście. Tak samo nie trzymają jej skrypty `pr-flow/kod` uruchamiane z checkoutu repo, np. `automerge`, `pr-etykiety`, `pr-review`, `linear` (lista `REPO_RUN` w `pr-etykiety`; nowy skrypt spoza listy trzyma etykietę, [HOM-2021](https://linear.app/pawel-linkshell-homelab/issue/HOM-2021)). Lista obejmuje też skrypty innych jednostek działające z kopii repo ([HOM-2036](https://linear.app/pawel-linkshell-homelab/issue/HOM-2036)): `langfuse-import`, `langfuse-zrodla`, `check_skills.py`, `przebieg`, `silnik.py`, `baseline.py`, `handoff-cost`, `session-cost`, a także `node-update` jednostki `claude` (uruchamia go `ct103-zadanie@node-update` z kopii repo, więc nowe wersje narzędzi instalują się same o 05:25; [HOM-2117](https://linear.app/pawel-linkshell-homelab/issue/HOM-2117)) i `tokeny-claude` jednostki `vaultwarden` (uruchamia go `ct103-zadanie@tokeny-claude` z kopii repo; [HOM-2262](https://linear.app/pawel-linkshell-homelab/issue/HOM-2262)). Są na niej także pliki JSON czytane tylko w repo ([HOM-2048](https://linear.app/pawel-linkshell-homelab/issue/HOM-2048)): listy znanych naruszeń z `checks/kod` (`isolation_known.json`, `leaf_known.json`, `skills_znane.json`), `zdalne.json` z `claude-code/kod` i dane stron audytu (`audit.json`, `extra/change.json`, `extra/homepage.json`); zbudowane z nich strony `www/` są w manifeście i potwierdza je dryf. Pozostałe `setup.sh` nie są na tej liście ([HOM-1404](https://linear.app/pawel-linkshell-homelab/issue/HOM-1404)): po zmianie uruchamia się go ręcznie na hoście (np. #403, #469), a dryf tego nie widzi, więc etykieta czeka na `--wdrozone`. Ograniczenie: scalony PR, który w katalogu bez `manifest.json` zmienia tylko taki `setup.sh` (np. `.ai/infra/compute/iphone-kopia/kod/`), etykiety sam nie dostaje; o ponownym uruchomieniu mówi README tego katalogu. `--wdrozone` na scalonym PR-ze zmienia tylko etykietę wdrożenia, bez `klasa:` i `recenzja:` |

Gotowe filtry:

- kolejka do scalenia przez właściciela: [`is:open label:klasa:C label:recenzja:pass`](https://github.com/pawellinkshell/homelab/pulls?q=is%3Aopen+label%3Aklasa%3AC+label%3Arecenzja%3Apass),
- scalone, a niewdrożone: [`is:merged label:do-wdrożenia`](https://github.com/pawellinkshell/homelab/pulls?q=is%3Amerged+label%3Ado-wdro%C5%BCenia),
- utknęły na recenzji: [`is:open label:recenzja:fail`](https://github.com/pawellinkshell/homelab/pulls?q=is%3Aopen+label%3Arecenzja%3Afail).

Etykiet `obszar:*` skrypt nie nadaje od HOM-816 (nic ich nie czytało). Stare etykiety usuwa raz właściciel: `.ai/platform/engine/merge-guard/kod/merge_guard/cleanup_labels.py` ([instrukcja](../../merge-guard/kod/README.md)). Grupa „Obszar” w Linearze to co innego i zostaje.

### Wyłącznik i log (CT 103, konto `claude`)

| Co | Polecenie |
|---|---|
| Wyłączyć auto-merge | `touch ~/.config/homelab/automerge-disabled` |
| Włączyć z powrotem | `rm ~/.config/homelab/automerge-disabled` |
| Sprawdzić PR bez merge'u | `~/homelab/.ai/platform/engine/pr-flow/kod/automerge <PR> --check` |
| Log prób merge'u | `~/.local/state/claude-automerge/log.jsonl` |
| Przebiegi recenzji | `python3 .ai/platform/engine/orca/kod/rejestr.py runs` (workflow `pr-review`) |

Przy wyłączonym auto-merge recenzja działa dalej, a każdy PR merge'ujesz Ty.

### Koszt

Jeden przebieg `pr-review` to jeden agent Claude w CT 104, zwykle poniżej 1 USD. Recenzja dochodzi do kosztu zadania (zgoda na ok. +50% z HOM-70).

PR tylko z dokumentacją (ta sama funkcja `automerge.docs_only`, czytana z gałęzi bazowej) recenzuje Sonnet, gdy recenzja mimo wyjątku rusza: wybiera go węzeł `scope` workflow `.ai/orca/workflows/pr-review.yaml`, skrypt nie wysyła modelu. Pozostałe PR recenzuje Opus ([HOM-95](../../../standards/model-routing/README.md)).

### Testy

`python3 .ai/platform/engine/pr-flow/kod/test_pr_review.py` (udawane `gh`, silnik i rejestr Orca): komentarz i check na PR, limit 5 przebiegów i `--owner-approved`, odmowa tego samego commita, treść przebiegu przyrostowego (HOM-180), przebieg przerwany limitem (HOM-153).

`python3 .ai/platform/engine/pr-flow/kod/test_automerge.py` (udawane `gh` i rejestr Orca, nic nie merguje): każda klasa, każda odmowa klasy B, `CODEOWNERS` równy wygenerowanemu z `klasy.json`, listy stosów i komponentów zgodne z `pve-op`. `run_checks.py` uruchamia testy z `.ai/platform/engine/pr-flow/kod/` przy każdej zmianie w tym katalogu.

### Macierz Sprawdzalności (HOM-394)

Dla każdego typu zmiany z góry wiadomo, czym się go sprawdza. Agent nie ocenia sam swojej pracy, tylko przechodzi przez wyrocznie. Plik: [`.ai/verifiability-matrix.json`](../../../../verifiability-matrix.json) (klasa C, zmienia go tylko PR scalany przez Ciebie).

- **Typy zmian:** m.in. każda zmiana, dokumentacja, usunięty plik, karta OKF, sprawdzenia repo, skrypt agenta, inny skrypt, stos aplikacji (`deploy/`), workflow Orca, klasa C, plus typy dla folderów z własnymi testami (Paperless, poczta, Jev, pve-op, hooki…). Typ rozpoznaje się po ścieżkach zmienionych plików; jeden plik może pasować do kilku typów.
- **Trzy rodzaje wyroczni:** statyczna (składnia, schemat, lint: `check_syntax.py`, `check_okf.py`, `check_links.py`, `check_manifests.py`…), behawioralna (testy, smoke po wdrożeniu `wdroz.py`, załadowanie workflow w Orce) i krzyżowa (recenzja `pr-review`). Każdy typ ma co najmniej jedną statyczną i jedną behawioralną albo jawne „brak” z powodem; pilnuje tego `.ai/platform/engine/checks/kod/test_matrix.py`.
- **Linki i kotwice (`check_links.py`, HOM-753):** link względny musi wskazywać istniejący plik, a `#kotwica` istnieć w pliku docelowym. Kotwice liczone są jak na GitHubie (powtórzone nagłówki `-1`, `-2`, bez `{ #id }`). Pełny adres GitHub do pliku `.md` tego repo na `main` z `#kotwicą` też jest sprawdzany (HOM-1806): w każdym śledzonym pliku tekstowym (np. `services.yaml`), bez sieci. Żaden śledzony plik nie może wskazywać strony z usuniętego folderu `docs/` (HOM-1874). Adresów GitHub bez kotwicy i linków zewnętrznych skrypt nie sprawdza. Po zmianie nagłówka popraw linki, które wypisze.
- **`run_checks.py`** wybiera sprawdzenia z macierzy (nie z kodu) i uruchamia wyrocznie etapu `checks`; wyrocznie etapu doradczego `advisory` i późniejszych etapów (CI, recenzja, wdrożenie) tylko wypisuje, także z `--all`. Etap `advisory` ma powtórka macierzy wykonalności (`macierz-replay`, HOM-859): trwa około 10 min w CT 103, więc nie blokuje PR-a. Jej podsumowanie do opisu PR-a daje ręczne uruchomienie w CT 103: `python3 .ai/platform/engine/checks/kod/check_macierz_replay.py`. Zmiana w `.ai/platform/engine/checks/kod/` albo w samej macierzy uruchamia wszystkie wyrocznie statyczne i testy sprawdzeń (HOM-858).
- **`pr-review`** czyta macierz z `main` (PR nie osłabi własnych wyroczni) i dopisuje wiersze recenzji typów zmienionych plików do nagłówka zadania jako `V: <typ> | <wiersz>`; recenzent ocenia je jako wiersze V1..Vn.
- **Dziennik zdarzeń:** `run_checks.py` zapisuje wynik każdej wyroczni jako `CHECK_PASSED`/`CHECK_FAILED` z jej nazwą (`.ai/platform/engine/ledger/kod/zdarzenie stan HOM-xx` pokazuje „oracles: N pass, M fail”). Numer zadania bierze z nazwy gałęzi albo z opisów commitów; w CI GitHub i z `--no-events` nic nie zapisuje.
- Podgląd dla dowolnych ścieżek: `python3 .ai/platform/engine/checks/kod/matrix.py <ścieżka>…` (typy, wyrocznie, wiersze V), poprawność pliku: `python3 .ai/platform/engine/checks/kod/matrix.py --validate`.

## Wdrożenie i testy

`ssh pve-op deploy pr-flow` (komponent w `.ai/platform/services/pve-op/kod/policy.toml`, `manifest.json` obok). Kopia: brak danych do kopiowania, stan odtwarza się sam; CT 103 jest w nocnym `vzdump`. Aktualizacje: Python i system przez `unattended-upgrades`; skrypty z repo przez `pve-op deploy`.

Czas `macierz gather` (HOM-1880): pomiar `cProfile` na CT 103 pokazał, że prawie cały czas (ok 4,6 s na zadanie, razem ok 13 min dla 165 zadań) to `matches()` w `affected-paths`, liniowe przeszukanie wszystkich plików repo ok 6000 razy na zadanie. Lista plików jest teraz brana raz na przebieg (`affected-paths compute(files=…)`), a `matches()` pamięta wynik dla danej listy; cały krok `affected` trwa ok 9 s, wynik jest ten sam.

```bash
python3 .ai/platform/engine/pr-flow/kod/test_nadzorca.py
python3 .ai/platform/engine/pr-flow/kod/test_pr_powiadomienia.py
```
