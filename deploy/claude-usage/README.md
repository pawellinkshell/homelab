# claude-usage

Podsumowanie zużycia Claude dla kafelka **Agenci → Claude — limity** na Homepage ([HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94)). Działa w CT 103.

| Pozycja na kafelku | Skąd |
|---|---|
| Limit 5 h, limit tygodniowy (procent, odnowienie) | To samo źródło co `/usage` w Claude Code, z tokenem logowania konta `claude` |
| Kredyty (realny koszt): dodatkowe kredyty, wykorzystane / limit miesięczny | jak wyżej (`extra_usage`) |
| Tokeny CT 103 (dziś, 7 dni) | Transkrypcje sesji `~/.claude/projects/**/*.jsonl` |
| CT 104, czyli przebiegi Orca (tokeny i koszt, dziś, 7 dni) | rejestr Orca przez `scripts/orca/rejestr.py` (`tokensUsed`, kroki agentów, `costUsd`) |
| Usługi `claude -p` CT 101 (tokeny i koszt, dziś, 7 dni) | `claude-koszty.jsonl` w katalogu stanu usługi (`/opt/paperless/stan`, `/opt/poczta/stan`, `/opt/pytania/stan`), czytane przez `ssh docker` ([HOM-348](https://linear.app/pawel-linkshell-homelab/issue/HOM-348)) |

Dziennik kosztów usług: każde wywołanie `claude -p` (Paperless `paperless-terminy` i `paperless-ocr`, poczta `poczta-odsiew` i `poczta-noclegi`, `pytania`) dopisuje jedną linię JSON: `ts`, `service`, `model`, `tokens` (wejście + zapis do cache + wyjście), `total_cost_usd` z `--output-format json`. Błąd zapisu nie psuje wywołania. Brak pliku (usługa jeszcze nie wdrożona albo nie wołana) jest pomijany. USD to wycena API, subskrypcja je pokrywa.

Tylko „Kredyty (realny koszt)” to pieniądze ponad subskrypcję. USD przy CT 104 („wycena API”) to `costUsd` przebiegów Orca: wycena tokenów po cenniku API, którą subskrypcja pokrywa ([HOM-175](https://linear.app/pawel-linkshell-homelab/issue/HOM-175)).

Tokeny CT 103 to wejście + zapis do cache + wyjście, razem z pozycjami doradcy (`advisor_message` w `usage.iterations`), których pole zbiorcze `usage` nie obejmuje ([HOM-1095](https://linear.app/pawel-linkshell-homelab/issue/HOM-1095)). Odczyty z cache są pominięte: to ten sam kontekst czytany przy każdej odpowiedzi i zawyżałby liczby kilkadziesiąt razy. Pozycja „CT 104” sumuje przebiegi Orca (wejście bez odczytów z cache + wyjście; starsze przebiegi bez tego podziału liczą się z odczytami). Gdy rejestr Orca nie odpowiada, pokazuje „brak danych” ([HOM-727](https://linear.app/pawel-linkshell-homelab/issue/HOM-727)).

## Jak działa

- `claude-usage.timer` co 5 min uruchamia `claude-usage.service` (oneshot, użytkownik `claude`). Skrypt zapisuje `/var/lib/claude-usage/usage.json`: napisy dla kafelka i jedną liczbę `ts`, bez tokenów i bez treści rozmów.
- Odczyt limitu ([HOM-1000](https://linear.app/pawel-linkshell-homelab/issue/HOM-1000)): timer jest jedynym, kto pyta endpoint limitów dla tego konta. Panel merge-guard bierze limity z `usage.json`. Od 1.12 panel pytał co 60 s, a timer dostawał przez to `HTTP 429` przy prawie każdym przebiegu. `ts` to czas ostatniego dobrego odczytu limitu (0 = żadnego). Gdy zapytanie się nie uda, plik przez 15 min zachowuje poprzednie limity z ich `ts`, potem pokazuje „brak danych”. Silnik merge-guard liczy wiek odczytu z `ts`, więc odczyt sprzed wyniku LIMIT nie zdejmie pauzy.
- Sonda Gatusa „Claude limit odczyt” co 5 min czyta [/wiek/usage.json](http://192.168.51.15:8770/wiek/usage.json) i wymaga `wiek_s` poniżej 3600 s. Po 2 błędach z rzędu przychodzi alert „Brak odczytu limitu Claude od ponad godziny”: bez odczytu merge-guard trzyma pauzę limitu do starej godziny resetu.
- `claude-usage-http.service` wystawia tylko katalog `/var/lib/claude-usage` na [http://192.168.51.15:8770/usage.json](http://192.168.51.15:8770/usage.json) (LAN, użytkownik dynamiczny bez uprawnień). Serwer to skrypt `claude-usage-http` (jak `python3 -m http.server`, tylko GET i HEAD) z jedną dodatkową ścieżką: `/wiek/<plik>.json` zwraca wiek pliku w sekundach (`wiek_s`) z jego pola `ts`, a bez niego z daty modyfikacji ([HOM-547](https://linear.app/pawel-linkshell-homelab/issue/HOM-547)).
- Homepage czyta plik widgetem `customapi` co minutę.
- Ten sam serwer wystawia `zasoby.json` (HOM-544): obciążenie, PSI procesora i pamięci, pamięć, swap, szczyt z 24 h i stan hamulca sesji. Kafelek „CT 103 — obciążenie” (grupa Claude Code) i sonda Gatusa „CT 103 obciążenie” (alert po ok. 15 min z PSI CPU ≥ 50% albo swapem ≥ 90%) czytają ten plik.
- Gdy timer `ct103-pojemnosc` stanie, `zasoby.json` się nie zmienia, a sonda obciążenia dalej jest zielona ze starymi liczbami. Dlatego osobna sonda Gatusa „CT 103 pomiar” co 5 min czyta [/wiek/zasoby.json](http://192.168.51.15:8770/wiek/zasoby.json) i wymaga `wiek_s` poniżej 900 s. Po 2 błędach z rzędu (ok. 20 min od ostatniego pomiaru) przychodzi osobny alert „CT 103 bez pomiaru”, inny niż „CT 103 przeciążony” ([HOM-547](https://linear.app/pawel-linkshell-homelab/issue/HOM-547)).
- Pomiar 24.11 ([HOM-544](https://linear.app/pawel-linkshell-homelab/issue/HOM-544)): `claude-usage` zajmował ok. 7 s procesora co 5 min, z czego 2/3 to 4 mln wywołań `fnmatch` przy liczeniu kliknięć „zezwól”; teraz wzorce są jednym wyrażeniem regularnym, czas spadł mniej więcej o połowę (wynik ten sam). Timery `pr-powiadomienia` i `ct103-langfuse` mają losowe opóźnienie (60 s i 120 s), żeby nie startowały w tej samej sekundzie co `claude-usage` i `pojemnosc`.

## Token logowania

- Skrypt czyta token z `~/.claude/.credentials.json` i wysyła go tylko do `api.anthropic.com`. Nie wypisuje go, nie loguje i nie zapisuje.
- Skrypt nigdy nie odświeża tokenu (to zmieniłoby go pod działającym Claude Code). Gdy token wygaśnie, kafelek pokazuje „brak danych”, aż Claude Code sam go odnowi.
- Źródło limitów nie jest oficjalnie opisanym API. Gdy się zmieni, limity i kredyty pokażą „brak danych”, a tokeny dalej będą liczone.

## Wdrożenie (CT 103, root)

Konto `claude` w CT 103 nie ma `sudo`. Pierwsza instalacja: właściciel albo agent z przełącznikiem `claude-gate` na `pve` (`pct push` + `pct exec 103`):

```bash
install -m 0755 claude-usage /usr/local/bin/claude-usage
install -m 0755 claude-usage-http /usr/local/bin/claude-usage-http
install -m 0644 claude-usage.service claude-usage.timer claude-usage-http.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now claude-usage.timer claude-usage-http.service
systemctl start claude-usage.service
curl -s http://192.168.51.15:8770/usage.json
```

Kolejne wersje: `ssh pve-op deploy claude-usage` (komponent w `deploy/pve-op/policy.toml`, `manifest.json` obok).

## Koszt zadań (HOM-175)

`task-cost` liczy, ile kosztowało każde zadanie HOM zamknięte w ostatnich 7 dniach. Zamknięte znaczy: PR z `Closes HOM-xx` scalony, z komentarzem PASS recenzji `pr-review`.

- `task-cost.timer` uruchamia `task-cost.service` codziennie o 06:40 (`Persistent=true`, oneshot, użytkownik `claude`). Pliki w `/var/lib/claude-usage/`:
  - [tasks.json](http://192.168.51.15:8770/tasks.json): zadania zamknięte w oknie (pełny koszt zadania), sumy okna (`window`) i zużycie bez zadania (`unattributed`);
  - [tasks-all.json](http://192.168.51.15:8770/tasks-all.json): pełna historia, każde zadanie HOM z sumą od 1 listopada 2026, także starsze niż 7 dni ([HOM-1538](https://linear.app/pawel-linkshell-homelab/issue/HOM-1538)).
- Źródła:
  - koszt i tokeny: Langfuse w CT 110, wszystkie generacje od 1 listopada (CT 103, laptop, WSL, CT 104, Orca, CT 101). Klucz: `~/.config/homelab/langfuse-ct103` użytkownika `claude`. USD to wartość policzona w Langfuse;
  - przebiegi, rundy recenzji i ponowienia: rejestr Orca w CT 104 (`scripts/orca/rejestr.py` z worktree `main-ro`, [HOM-727](https://linear.app/pawel-linkshell-homelab/issue/HOM-727));
  - scalone PR z GitHuba (`gh pr list`), osobne zapytanie na każdy dzień i do 4 prób. Jedno zapytanie o cały tydzień (~175 PR z plikami i komentarzami) GitHub odrzucał błędem 502/504.
- Deduplikacja: krok agenta przebiegu Orca jest w Langfuse dwa razy, z rejestru (`orca`) i z transkrypcji CT 104 (`ct104`). Gdy przebieg ma wycenione ślady `orca`, ślady `ct104` z katalogu jego worktree są pomijane. Ich kwotę za okno pokazuje `window.duplicates_usd`.
- Jedno wywołanie modelu liczy się w jednym zadaniu, według pierwszej znanej wskazówki: pole `issue` lub gałąź przebiegu Orca, gałąź lub katalog worktree, najwyższy tag `HOM-xx`, PR przebiegu Orca. Dlatego sesja z kilkoma tagami może w `tasks.json` kosztować mniej niż w filtrze Langfuse po jednym tagu.
- Gdy rejestr Orca albo Langfuse nie odpowiada, `task-cost` kończy się błędem i zostają poprzednie pliki.
- Pola CT 104 (`usd_ct104`, `ct104_runs`, `ct104_usd`) obejmują przebiegi Orca i transkrypcje CT 104. Do [HOM-1619](https://linear.app/pawel-linkshell-homelab/issue/HOM-1619) plik ma też te same wartości pod dawnymi nazwami: w repo nic ich już nie czyta, zostają na jeden etap dla czytelników spoza repo (zapisane kopie `tasks.json`, ręczne zapytania); [HOM-1620](https://linear.app/pawel-linkshell-homelab/issue/HOM-1620) je usuwa.
- Na zadanie: tokeny (wejście, wyjście, odczyt i zapis cache), USD razem, według źródła (`by_source`) i za okno (`usd_window`), model, liczba sesji, przebiegów, rund recenzji i ponowień. Typ zadania wynika z plików zmienionych w PR: agenci, usługi, skrypty, dokumentacja, inne.
- Raport tygodniowy `agent-eval` w CT 104 (Orca, poniedziałek 10:00) pobiera `tasks.json` i raz w tygodniu (najwyżej co 6 dni) publikuje sekcję „Koszt zadań agentów” w [HOM-1177](https://linear.app/pawel-linkshell-homelab/issue/HOM-1177). Szczegóły: [docs/agent-eval.md](../../docs/agent-eval.md).

**USD to szacunek, nie wydatek.** Kwoty liczone są po cennikach API (USD za mln tokenów):

| Model | Wejście | Wyjście | Zapis cache 5 min | Zapis cache 1 h | Odczyt cache |
|---|---|---|---|---|---|
| Opus 5.5 | 4 | 20 | 5 | 8 | 0,2 |
| Fable 5.2 | 8 | 40 | 10 | 16 | 0,2 |
| Sonnet 5.5 | 2 | 10 | 2,5 | 4 | 0,1 |
| Haiku 5.5, prompt do 100 000 tokenów | 0,1 | 0,5 | 0,125 | 0,2 | 0,01 |
| Haiku 5.5, prompt powyżej 100 000 tokenów | 0,5 | 2,5 | 0,625 | 1 | 0,05 |

Ceny Opus, Fable i Sonnet zgadzają się z zapisanym `costUsd` dla tych samych tokenów (test `test_prices_match_recorded_turns`). Wszystkie wiersze sprawdzone 30 listopada 2026 z [cennikiem Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) ([HOM-751](https://linear.app/pawel-linkshell-homelab/issue/HOM-751)). W Haiku do progu liczy się cały prompt żądania razem z cache, a po jego przekroczeniu wyższa stawka obejmuje wszystkie tokeny żądania, także wyjście. Kopie tabeli są w `scripts/tokeny/baseline.py` i `session-cost`; zgodność sprawdza test `test_price_tables_agree`. Subskrypcja pokrywa całe to zużycie. Realny wydatek to tylko dodatkowe kredyty (extra usage) z kafelka.

**Wpływ na raporty ([HOM-751](https://linear.app/pawel-linkshell-homelab/issue/HOM-751)).** Do 30 listopada 2026 Haiku liczono po 1/5 USD, więc zawyżano jego koszt. Transkrypcje laptopa z 27–30 listopada (starszych tam nie ma): 43 żądania, w tym 2 powyżej progu, 1,25 USD po starych cenach i 0,23 USD po nowych (5,4 razy mniej). Raport CT 103 z 30 listopada (7 dni): Haiku w 4 zadaniach, razem 0,30 USD po starych cenach z 836,96 USD wszystkich zadań, czyli 0,04%, więc suma raportu prawie się nie zmienia. Nowej kwoty dla CT 103 nie da się policzyć z `tasks.json`, bo nie ma w nim podziału na żądania, od którego zależy próg.

## Nadzorca sesji w tle (HOM-341)

`nadzorca` zastępuje stałą sesję `homelab-ea`. Timer `nadzorca.timer` co 20 min uruchamia `nadzorca tick` jako użytkownik `claude`:

1. `scripts/agent/sesje-stan --json` podaje sesje w tle. Pomija „Kontynuuj zadania”, „homelab-ea” i „Właściciel · do zrobienia”.
2. Bez modelu: `finished` → `claude stop`. `asking-owner`, gdy zadanie ma już etykietę `czeka-na-właściciela` i komentarz „Dla właściciela” → `claude stop`. `working`, `limit-or-error` → zostają.
3. Tempo ([HOM-383](https://linear.app/pawel-linkshell-homelab/issue/HOM-383)): liczba miejsc nie jest stała. `scripts/agent/pojemnosc` liczy ją z zapasu okna 5 h i tygodniowego oraz czasu do ich odnowienia (opis niżej), najwyżej `NADZORCA_PAR` (4). Bez świeżego odczytu albo przy błędzie: 4, jak dotąd.
   Gdy żyje mniej sesji niż miejsc i `handoff-par --check` zwraca 0: macierz wykonywalności (`scripts/agent/macierz`, [HOM-382](https://linear.app/pawel-linkshell-homelab/issue/HOM-382)). Kandydaci tylko z wierszy `executable: true`: najpierw kolejka (`nadzorca kolejka`), potem otwarte zadania z Lineara bez świeżego pominięcia. Błąd macierzy = w tym ticku żadnych startów.
4. Sesja `stalled` (HOM-396): skrypt ją zatrzymuje i startuje czystą przez `handoff-par --od dobry` (od ostatniego dobrego stanu z dziennika zdarzeń; gdy go nie ma, zwykły handoff), bez modelu. Najwyżej 2 takie wznowienia jednego zadania na dobę; potem sesję ocenia model.
5. Model tylko wtedy, gdy jest coś do rozstrzygnięcia: `asking-owner` bez prośby w Linearze, `uncertain`, kandydaci na wolne miejsce. Jedno krótkie `claude -p` bez narzędzi, ustawień i MCP: **Sonnet**, a **Opus** tylko wtedy, gdy trzeba ocenić końcówkę logu sesji `uncertain`. Model odpowiada JSON-em, a skrypt wykonuje: zatrzymuje sesje, dodaje prośbę i etykietę w Linearze, startuje zadania przez `handoff-par` (z tym samym stałym zakończeniem polecenia co dotąd). Kolejność startów ustala skrypt: miejsce w kolejce, potem priorytet z Lineara; kolejność modelu liczy się tylko przy remisie. Zadanie, którego ścieżki przecinają się z zadaniem uruchomionym w tym samym ticku, czeka na następny.
6. Kod 7 z `handoff-par` (limit 5 h) → koniec startów w tym ticku. Kod 8 (zadanie ma żywą sesję) → zadanie pominięte.
7. Kwarantanna ([HOM-392](https://linear.app/pawel-linkshell-homelab/issue/HOM-392)): zadanie, które macierz blokuje regułą `budget` (ponad 8 przebiegów silnika, 5 USD ich kosztu albo 12 sesji od ostatniej odpowiedzi właściciela), a nie ma jeszcze etykiety `czeka-na-właściciela`, dostaje etykietę i komentarz „Dla właściciela” z raportem: ostatnie przebiegi, gdzie padały, diff ostatnich prób. W dzienniku zdarzeń `OWNER_ASKED` z `why: budget`. Usunięcie etykiety daje zadaniu nowy budżet. Komentarz i etykietę nadzorca zapisuje przez `scripts/agent/linear`, a argumenty buduje parserem tego skryptu, więc nowa opcja `linear comment` albo `linear update` go nie psuje ([HOM-808](https://linear.app/pawel-linkshell-homelab/issue/HOM-808)). Szczegóły: `docs/agent-handoff.md`, „Budżet zadania”.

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

Wystarczy jeden wskaźnik. Swap tylko pokazujemy i alarmujemy (Gatus), bez hamowania: wypełniają go bezczynne strony, a dostępnej pamięci jest dość. Hamulec nie włącza „tanio” (tańszy model nie oszczędza procesora). Hamuje też `handoff-par`: przy zajętym albo przeciążonym CT odmawia startu ponad limit (jak przy zajętych miejscach) i pisze powód. Progi: zmienne `HAMULEC_*` (opis w `scripts/agent/pojemnosc`), wyłączenie dla `handoff-par`: `HANDOFF_PAR_BEZ_HAMULCA=1`. Ręcznie: `scripts/agent/pojemnosc zasoby [--json]`.

Zmiana decyzji trafia do dziennika zdarzeń jako `ai-capacity.pace.decided` (miejsca, maksimum, okno, tanio, powód, zużycie obu okien; okno `zasoby`, gdy decyduje hamulec). Każdy tick zapisuje tempo w `dziennik.jsonl`, a `nadzorca stan` pokazuje je jako `tempo: 2/4 tanie`. Ręcznie: `scripts/agent/pojemnosc tempo [--max N] [--json]`.

Pominięte zadanie wraca po 12 h albo od razu, gdy zmieni się w Linearze. Sesja `uncertain` zostawiona przez model wraca do oceny po 60 min. Tick bez zmian nie woła modelu.

Stan i dziennik: `~/.local/state/nadzorca/` (`state.json`, `dziennik.jsonl`). Decyzje trafiają też do dziennika zdarzeń fabryki (HOM-379, `~/homelab/scripts/agent/zdarzenie`): zatrzymana sesja, prośba do właściciela, pominięte zadanie, zmiana decyzji macierzy (`TASK_READY`, `TASK_BLOCKED`), odpowiedź właściciela (`factory.owner_ask.answered`: zniknęła etykieta `czeka-na-właściciela` albo zadanie zamknięte, HOM-441); nie przy `--dry-run`. Tuż przed każdym `handoff-par` nadzorca uruchamia `scripts/agent/affected-paths HOM-xx --json --log` (HOM-393): klasa scalania trafia do kandydata i do wpisu ticku (`classes`), a dziennik dostaje `planning.task.paths_computed`; błąd to tylko notatka, start idzie dalej. Włącznik: plik `~/.local/state/nadzorca/wlaczony`. Bez niego timer nic nie robi, a usunięcie pliku zatrzymuje nadzorcę. Usługa działa w katalogu `/home/claude/homelab` (`WorkingDirectory`), bo `gh pr list` w macierzy potrzebuje repozytorium. Bez tego macierz zwraca błąd, a nadzorca nie uruchamia żadnej sesji (HOM-555). Po zmianie unitu: `ssh pve-op deploy claude-usage`, potem w `nadzorca stan` licznik `matrix` i brak notatki `macierz:`.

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

## Kopia i aktualizacje

- Kopia: brak danych do kopiowania (stan nadzorcy odtwarza się sam); `usage.json` powstaje co 5 min od nowa, `tasks.json` codziennie (pamięć podręczna przebiegów odtwarza się sama). Skrypt i unity są w repo, CT 103 jest w nocnym `vzdump`.
- Aktualizacje: Python i system przez `unattended-upgrades` w CT 103; skrypt z repo przez `pve-op deploy claude-usage`. Brak obrazów Docker i pakietów spoza apt.

## Testy

```bash
python3 deploy/claude-usage/test_claude_usage.py
python3 deploy/claude-usage/test_task_cost.py
python3 deploy/claude-usage/test_nadzorca.py
python3 deploy/claude-usage/test_ct103_zadanie_alarm.py
```

Uruchamia je też `scripts/checks/run_checks.py`, gdy zmienia się `deploy/claude-usage/`.

## Powiadomienia o PR (HOM-351)

`pr-powiadomienia.timer` co 5 min (:02, :07, …) uruchamia `/usr/local/bin/pr-powiadomienia` jako użytkownik `claude`. Działa bez żywej sesji Claude:

1. **Samonaprawa konfliktu.** PR z `mergeable=CONFLICTING` (bez Renovate, bez sesji pracującej na gałęzi w ostatnich 30 min) dostaje raz na stan `main` zwykły `git merge origin/main` w tymczasowym katalogu roboczym `~/.local/state/pr-powiadomienia/wt-<nr>`. Karty OKF (`.ai/okf/*.md`, `.ai/modules/*/card.md`, `.ai/platform/services/*/agent/card.md`) scala sterownik `okf` (`.gitattributes`, a dla starszych gałęzi bez tego pliku także globalny plik atrybutów timera): przy różnych liniach `generated:` (OKF v0.3) bierze tę z nowszą datą, a w starych kartach v0.2 nowszą datę `updated:`. Potem `scripts/checks/run_checks.py` i zwykły push (nigdy force). Katalog roboczy jest zawsze usuwany.
2. **Sesja naprawy.** Gdy samonaprawa się nie uda, skan strażnika PR (`.claude/hooks/pr-watch.py`, ten sam kod co w sesjach) uruchamia `handoff --model sonnet --domain conflict` raz na stan `main` (przez `~/.local/bin/handoff-par`, jeśli jest). Odmowa (np. inna sesja ma to zadanie, exit 8) jest ponawiana po 15 min.
3. **Czerwone CI wraca do agenta (HOM-397).** PR, który nie jest szkicem ani PR-em Renovate, a ostatni zakończony przebieg CI jego commita jest czerwony:
   - sesja pracująca na gałęzi (ślad z ostatnich 30 min) dostaje notatkę z przyciętym logiem błędu (`gh run view --log-failed`, ostatnie 60 linii), raz na commit;
   - bez żywej sesji: `handoff --model sonnet --domain ci` z logiem i poleceniem naprawy, raz na commit, najwyżej jedna nowa sesja na przebieg timera; odmowa jest ponawiana po 15 min, a sesja, która po 3 h zostawiła ten sam czerwony commit, liczy się jako nieudana próba;
   - po 3 nieudanych próbach na tym samym PR (zielone CI zeruje licznik; albo gdy w tytule nie ma HOM-xx): etykieta `czeka-na-właściciela` i komentarz „Dla właściciela” w zadaniu, powiadomienie na telefon, bez kolejnych prób.
   W dzienniku zdarzeń (`zdarzenie lista`): `CI_FAILED` (raz na commit), `AUTOFIX_STARTED`, `AUTOFIX_GAVE_UP`.
   Scalenie PR z `Closes HOM-xx`, którego nie zapisał `automerge` (scalenie właściciela w GitHubie, HOM-494): `PR_MERGED` (pr, sha commita PR, kto scalił), raz na PR (klucz `pr`+`sha`), dla scaleń sprzed 10 min–6 h; `--proba` pokazuje je jako `ledger:<nr>`.
4. **Szkice i niezebrane wyniki recenzji.** Recenzje, ewaluacje, scalenia i wdrożenia uruchamia wyłącznie `merge-guard` ([HOM-855](https://linear.app/pawel-linkshell-homelab/issue/HOM-855), K7); timer nie uruchamia żadnej recenzji.
   - **Szkic → gotowy.** `merge-guard` zatrzymuje szkic na bramie wejściowej i sam go nie zmienia. Szkic (bez Renovate), którego commit ma zielone CI od 20 min, dostaje `gh pr ready`, raz na commit; błąd jest ponawiany po 30 min. Hook `pr-watch.py` po pushu niczego już nie uruchamia (HOM-856); `pr-powiadomienia po-ci` zostało tylko dla starszych kopii hooka w innych klonach i kończy się od razu z kodem 0.
   - **Zbieranie wyniku (HOM-758).** Gdy status recenzji commita („Orca review”, „Orca review B” albo dawne nazwy, które `pr-review` pisze do [HOM-1620](https://linear.app/pawel-linkshell-homelab/issue/HOM-1620)) dalej mówi „Recenzja trwa (przebieg …)”, bo proces `pr-review --result` uruchomiony przez `merge-guard` zginął, timer woła `PR_REVIEW_IF_DONE=1 pr-review --result <przebieg>`: zakończony przebieg dostaje komentarz, status i wpis w dzienniku zdarzeń. Najwyżej 4 na przebieg timera.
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

Kopia: stan jest w nocnym `vzdump` CT 103 i odtwarza się sam (pierwszy przebieg bez stanu nie wysyła starych scaleń). Aktualizacje: tylko biblioteka standardowa Pythona i `gh` (aktualizacja jak dotąd), nowe wersje przez `ssh pve-op deploy claude-usage`.

## Harmonogramy CT 103 (HOM-418)

Zadania konta `claude` w CT 103 nie są już w crontabie. Każde ma swój timer w tym katalogu, wdrażany przez `ssh pve-op deploy claude-usage`, więc `ssh pve-op drift` pokazuje różnicę między repo a hostem.

| Timer | Kiedy | Polecenie (z worktree `main-ro` na `origin/main`) |
| --- | --- | --- |
| `ct103-node-update.timer` | codziennie 05:25 | `scripts/agent/node-update` (HOM-374) |
| `ct103-glos-przejecia.timer` | poniedziałek 06:40 | `.ai/modules/glos/kod/przejecia.py --cron` (HOM-378) |
| `ct103-zdarzenia-hostow.timer` | co 15 min | `scripts/agent/zdarzenia-hostow cykl` (HOM-386); kod 1 = złamana noc już zapisana, drop-in `ct103-zadanie-zdarzenia-hostow.conf` nie oznacza wtedy usługi jako `failed` (HOM-472) |
| `ct103-pojemnosc.timer` | co 5 min (:01, :06, …) | `scripts/agent/pojemnosc zasoby --zapisz` (HOM-544: `/var/lib/claude-usage/zasoby.json` dla kafelka „CT 103 — obciążenie” i alertu Gatusa, historia 8 dni w `~/.local/state/homelab/zasoby.jsonl` dla tygodniowych metryk), potem `scripts/agent/pojemnosc zapisz` (HOM-443) |
| `ct103-owner-inbox.timer` | co 10 min | `scripts/agent/owner-inbox ensure` (HOM-220) |
| `ct103-metryki.timer` | poniedziałek 07:10 | `scripts/agent/zdarzenie metryki --tydzien --opublikuj` (HOM-406): metryki fabryki za ostatni pełny tydzień z trendem, raz na tydzień jako aktualizacja projektu P-HOM-16 w Linear |
| `ct103-macierz-stan.timer` | co 30 min (:07, :37) | `scripts/agent/macierz zapisz-stan`: historia stanu zadań do odtwarzania macierzy (HOM-384, `docs/agent-handoff.md`) |
| `ct103-macierz-replay.timer` | codziennie 05:05 | `scripts/agent/macierz replay --od <14 dni temu> --zapisz` (HOM-873): powtórka decyzji macierzy z 14 dni wersją z `origin/main`. Pełny wynik idzie do dziennika (`journalctl -u ct103-zadanie@macierz-replay`). Podsumowanie trafia do `/var/lib/claude-usage/macierz-replay.json` dla kafelka „Powtórka macierzy”: starty i decyzje zgodne, różnice z pierwszymi zadaniami, czas. Recenzja zmiany `macierz` czyta je zamiast ręcznego uruchomienia |
| `ct103-langfuse.timer` | co 10 min | `scripts/agent/langfuse-import`, `scripts/agent/langfuse-zrodla wszystko`, potem `scripts/agent/langfuse-oceny` (oceny zadań, [HOM-1537](https://linear.app/pawel-linkshell-homelab/issue/HOM-1537)); kod wyjścia to najgorszy z trzech. Opis: [docs/langfuse.md](../../docs/langfuse.md) |
| `ct103-higiena.timer` | codziennie 07:10 (przegląd co 7 dni albo po 10 scalonych PR) | `scripts/higiena/higiena cykl` (HOM-405), potem `scripts/agent/pr-etykiety --uzgodnij` (HOM-1347), `po_scaleniu.py cykl` i `scripts/orca/promocja-uwag cykl` (HOM-684, opisy niżej) |
| `ct103-sprzatanie.timer` | codziennie 04:40 | `scripts/agent/sprzataj zdalne --wykonaj`, potem `sprzataj wszystko --wykonaj` (HOM-648, opis niżej) |

Każdy timer uruchamia `ct103-zadanie@<zadanie>.service` (oneshot, użytkownik `claude`). Skrypt `/usr/local/bin/ct103-zadanie` najpierw przestawia worktree `~/homelab/.claude/worktrees/main-ro` na `origin/main` (pod blokadą; gdy się nie uda, pracuje na poprzednim stanie i to zapisuje), potem uruchamia zadanie. `KillMode=process`, bo `owner-inbox ensure` startuje sesję w tle, która ma przeżyć usługę.

```bash
systemctl list-timers 'ct103-*'
journalctl -u ct103-zadanie@zdarzenia-hostow -n 30
ct103-zadanie lista
```

### Alarm przy nieudanym zadaniu (HOM-1532)

Nieudany przebieg `ct103-zadanie@<zadanie>` (kod różny od 0 albo przekroczony `TimeoutStartSec`) uruchamia `OnFailure=ct103-zadanie-alarm@<zadanie>.service`. Skrypt `/usr/local/bin/ct103-zadanie-alarm` wysyła jedno powiadomienie na iPhone'a tym samym webhookiem HA co powiadomienia o PR (plik `ha-pr.webhook` przez bramkę, funkcje z `pr-powiadomienia`): nazwa zadania, wynik i kod, ostatnie 10 wierszy dziennika tego przebiegu. Udany przebieg nic nie wysyła; kod 1 w `zdarzenia-hostow` to wynik, nie błąd (drop-in wyżej), więc bez alarmu. Bez ograniczania częstotliwości: zadanie co 10 min, które stale pada, daje powiadomienie co 10 min. Nieudana wysyłka (brak pliku webhooka, bramka odmówiła) oznacza `ct103-zadanie-alarm@<zadanie>` jako `failed`:

```bash
journalctl -u 'ct103-zadanie-alarm@*' -n 20
systemctl show ct103-zadanie@langfuse -p OnFailure
```

Nowe zadanie: dopisać je do `ct103-zadanie`, dodać `ct103-<zadanie>.timer` i wpis w `manifest.json`. Dawne polecenia `install-cron` usunięto (HOM-467). Harmonogram `vzdump` sprawdza `python3 scripts/audyt/vzdump.py` (HOM-468).

`handoff-par` (nadpisanie właściciela: do 4 sesji naraz, limit dzienny 100) jest w `scripts/agent/handoff-par` (HOM-467). `~/.local/bin/handoff-par` to dowiązanie do pliku w worktree `main-ro`, które zakłada się raz:

```bash
ln -sf ~/homelab/.claude/worktrees/main-ro/scripts/agent/handoff-par ~/.local/bin/handoff-par
```

## Sprzątanie worktree i gałęzi (HOM-648)

Reguła właściciela (25.11): po pełnym wdrożeniu worktree zadania i jego gałąź, lokalna i zdalna, znikają. Robi to `scripts/agent/sprzataj`:

- `zadanie HOM-xx`: `handoff` wywołuje to przed startem następnej sesji; usuwa worktree i gałęzie zadania, których ostatni PR jest scalony (gałąź PR zamkniętego bez scalenia zostaje, bo zadanie trwa);
- `zdalne`: gałęzie zdalne PR-ów zamkniętych bez scalenia (GitHub kasuje gałąź sam tylko przy scaleniu);
- `wszystko`: całe repo w CT 103, codziennie 04:40; zostają gałęzie otwartych PR-ów i zadań w toku (stan w Linear inny niż zakończone/anulowane), chyba że ich PR jest już scalony.

Usuwa tylko pracę czystą i wypchniętą: końcówka gałęzi = głowa PR (albo starsza), a gałąź bez PR tylko wtedy, gdy zawiera ją `origin/main`. Gałąź wypchnięta pod inną nazwą (np. `worktree-hom-12` jako `hom-12-opis`) jest rozpoznawana po SHA głowy PR. Zostają i są wypisane: worktree brudne, zablokowane, w użyciu (proces ma w nim katalog roboczy albo HEAD ruszył się w ostatnich 2 h), główna kopia, `main-ro`, worktree wywołującego, gałęzie z commitami po PR. Bez `--wykonaj` tylko plan. Zamknięty PR da się odtworzyć z `refs/pull/<n>/head` na GitHubie.

```bash
scripts/agent/sprzataj wszystko | tail -3     # plan: co zostaje i dlaczego, liczby przed → po
journalctl -u ct103-zadanie@sprzatanie -n 30
```

Worktree, w którym siedzi inny worktree, zostaje. Po nieudanym `git fetch` gałęzie zdalne zostają, a usuwanie zdalnej gałęzi idzie z `--force-with-lease` na sha z planu (gałąź, do której ktoś w międzyczasie wypchnął, zostaje).

Gałęzie `worktree-*` (domyślna nazwa EnterWorktree) są poza konwencją `hom-xx-<opis>`: `handoff` każe tworzyć worktree przez `git worktree add … -b hom-xx-<opis>`, a `pr-utworz` odmawia PR z takiej gałęzi.

## Przegląd higieny repo (HOM-405)

Raz w tygodniu (albo gdy od ostatniego przeglądu scalono 10 PR) `scripts/higiena/higiena cykl` szuka w repo kandydatów do sprzątania, tylko do odczytu:

- zduplikowana logika w `scripts/` i `deploy/` (6+ takich samych linii kodu w dwóch plikach; identyczne kopie, np. `deploy/smoke` ← `scripts/smoke`, są pomijane),
- pliki w `scripts/` i `deploy/`, których nazwy nie wymienia żaden inny plik,
- karty OKF po `stale_after`,
- sprzeczne nazwy w słownikach folderów usług i domen (ten sam termin z różnym znaczeniem albo dwie nazwy jednego pojęcia).

Reguły są stałe (bez modelu); kandydatów sprawdza w kodzie przebieg Orca `higiena` (Sonnet, `.ai/orca/workflows/higiena.yaml`). Potwierdzeni trafiają do jednego zadania HOM w projekcie „Dark factory”; poprawki to osobne zadania. Brak znalezisk = brak zadania. Każdy przegląd zapisuje w dzienniku zdarzenie `factory.hygiene.reported` (to „HYGIENE_REPORT” z HOM-405, nazwa według konwencji HOM-442), z kluczem `skan`, więc powtórka nie zakłada drugiego zadania.

```bash
scripts/higiena/higiena skanuj            # sami kandydaci, nic nie uruchamia
scripts/higiena/higiena cykl --proba      # treść zadania dla Orca, nic nie uruchamia
journalctl -u ct103-zadanie@higiena -n 30
scripts/agent/zdarzenie lista -n 50 | grep hygiene
```

Stan: `~/.local/state/homelab/higiena.json` (ostatni przegląd, trwający przebieg). Przebieg nieudany albo bez poprawnej listy: kod 1, stan wyczyszczony, następny cykl skanuje od nowa.

## Audyt po scaleniu (HOM-799)

Codziennie po `higiena cykl` to samo zadanie `ct103-zadanie@higiena` (timer `ct103-higiena`, 07:10) uruchamia `scripts/agent/pr-etykiety --uzgodnij`, a potem `scripts/higiena/po_scaleniu.py cykl`. `--uzgodnij` sprawdza przez `pve-op drift json` każdy scalony PR z etykietą `do-wdrożenia`, także po wdrożeniu ręcznym ([HOM-1347](https://linear.app/pawel-linkshell-homelab/issue/HOM-1347)). Audyt nie ma własnego timera, więc wycofanie zmiany niczego po sobie nie zostawia. Kod wyjścia zadania to najgorszy z czterech kroków.

Audyt działa bez modelu i tylko czyta GitHuba (`gh pr list`), rejestr Orki oraz dziennik zdarzeń (`REVIEW_PASS`/`REVIEW_FAIL`). Szuka trzech rzeczy:

- scalony SHA bez PASS recenzji sprzed scalenia (liczą się tylko znaczniki od właściciela repo, rejestr Orki i dziennik zdarzeń; zwolnione są tylko PR-y aplikacji Renovate),
- PR scalony ponad 24 h temu, który nadal ma etykietę `do-wdrożenia`,
- etykieta `recenzja:*` sprzeczna z najnowszym werdyktem.

Każde nowe znalezisko daje jedno zadanie w Linearze (projekt „Dark factory”, klucz idempotencji). Raz w tygodniu pojawia się komentarz-podsumowanie w zadaniu „Audyt po scaleniu: tygodniowe podsumowania” (skrypt znajduje je po kluczu `audyt-po-scaleniu:podsumowania`, a gdy go nie ma, tworzy; `archiwizuj-zakonczone` nigdy go nie archiwizuje). PR-y scalone przed 2026-12-01 trafiają tylko na listę zaległości w podsumowaniu. Naprawa znaleziska to osobne zadanie.

```bash
python3 scripts/higiena/po_scaleniu.py skanuj          # znaleziska, nic nie zapisuje
python3 scripts/higiena/po_scaleniu.py cykl --proba    # co by zapisał w Linearze
```

Stan: `~/.local/state/homelab/audyt-po-scaleniu.json` (znane klucze, tygodnie z podsumowaniem).

## Przegląd uwag z recenzji (HOM-684)

Ostatni krok `ct103-zadanie@higiena`: `scripts/orca/promocja-uwag cykl`. Raz na tydzień ISO bierze komentarze recenzji (`orca-pr-review` i dawny znacznik sprzed Orca, warianty `-b`) właściciela repo z poprzedniego pełnego tygodnia i grupuje wiersze FAIL bez modelu. Gdy żadna grupa nie występuje w co najmniej 3 PR, nic nie uruchamia. W przeciwnym razie workflow Orca `promocja-uwag` (Sonnet, `.ai/orca/workflows/promocja-uwag.yaml`) proponuje dla takich grup sprawdzenie, wiersz macierzy `review` albo test, a skrypt zakłada jedno zadanie w projekcie „Dark factory” z kluczem tygodnia. Repozytorium się nie zmienia; wdrożenie propozycji to osobne zadania. Nieudany przebieg: kod 1 (alarm), bez ponowienia w tym tygodniu.

```bash
scripts/orca/promocja-uwag podsumowanie --od 2026-11-13 --do 2026-12-13   # samo grupowanie, nic nie zapisuje
scripts/orca/promocja-uwag cykl --proba                                   # treść zadania dla Orca, nic nie uruchamia
```

Stan: `~/.local/state/homelab/promocja-uwag.json` (ostatni tydzień, trwający przebieg).
