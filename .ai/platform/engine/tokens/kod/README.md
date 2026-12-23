# tokeny: limity Claude i koszt zadań

Podsumowanie zużycia Claude dla kafelka **Agenci → Claude — limity** na Homepage ([HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94)). Działa w CT 103.

| Pozycja na kafelku | Skąd |
|---|---|
| Limit 5 h, limit tygodniowy (procent, odnowienie) | To samo źródło co `/usage` w Claude Code, z tokenem logowania konta `claude` |
| Kredyty (realny koszt): dodatkowe kredyty, wykorzystane / limit miesięczny | jak wyżej (`extra_usage`) |
| Tokeny CT 103 (dziś, 7 dni) | Transkrypcje sesji `~/.claude/projects/**/*.jsonl` |
| CT 104, czyli przebiegi Orca (tokeny i koszt, dziś, 7 dni) | rejestr Orca przez `.ai/platform/engine/orca/kod/rejestr.py` (`tokensUsed`, kroki agentów, `costUsd`) |
| Usługi `claude -p` CT 101 (tokeny i koszt, dziś, 7 dni) | `claude-koszty.jsonl` w katalogu stanu usługi (`/opt/paperless/stan`, `/opt/poczta/stan`, `/opt/pytania/stan`), czytane przez `ssh docker-op czytaj` (nakładka `claude-usage-docker-op.conf`, HOM-1931; [HOM-348](https://linear.app/pawel-linkshell-homelab/issue/HOM-348)) |

Dziennik kosztów usług: każde wywołanie `claude -p` (Paperless `paperless-terminy` i `paperless-ocr`, poczta `poczta-odsiew` i `poczta-noclegi`, `pytania`) dopisuje jedną linię JSON: `ts`, `service`, `model`, `tokens` (wejście + zapis do cache + wyjście), `tokens_by_model` (surowe tokeny na model: wejście, zapis do cache, odczyt z cache, wyjście), `total_cost_usd` z `--output-format json` albo `null`, gdy go brak (nieznany, nie 0; HOM-2010). Błąd zapisu nie psuje wywołania. Brak pliku (usługa jeszcze nie wdrożona albo nie wołana) jest pomijany. USD to wycena API, subskrypcja je pokrywa.

Tylko „Kredyty (realny koszt)” to pieniądze ponad subskrypcję. USD przy CT 104 („wycena API”) to `costUsd` przebiegów Orca: wycena tokenów po cenniku API, którą subskrypcja pokrywa ([HOM-175](https://linear.app/pawel-linkshell-homelab/issue/HOM-175)).

Tokeny CT 103 to wejście + zapis do cache + wyjście, razem z pozycjami doradcy (`advisor_message` w `usage.iterations`), których pole zbiorcze `usage` nie obejmuje ([HOM-1095](https://linear.app/pawel-linkshell-homelab/issue/HOM-1095)). Odczyty z cache są pominięte: to ten sam kontekst czytany przy każdej odpowiedzi i zawyżałby liczby kilkadziesiąt razy. Pozycja „CT 104” sumuje przebiegi Orca (wejście bez odczytów z cache + wyjście; starsze przebiegi bez tego podziału liczą się z odczytami). Gdy rejestr Orca nie odpowiada, pokazuje „brak danych” ([HOM-727](https://linear.app/pawel-linkshell-homelab/issue/HOM-727)).

W tym katalogu są też `pojemnosc` (hamulec zasobów i tempo sesji) i `handoff-cost` (koszt sesji z przekazania). Nie trzeba ich wdrażać, działają z kopii `main` w CT 103.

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

Kolejne wersje: `ssh pve-op deploy tokens` (komponent w `.ai/platform/services/pve-op/kod/policy.toml`, `manifest.json` obok).

## Koszt zadań (HOM-175)

`task-cost` liczy, ile kosztowało każde zadanie HOM zamknięte w ostatnich 7 dniach. Zamknięte znaczy: PR z `Closes HOM-xx` scalony, z komentarzem PASS recenzji `pr-review`.

- `task-cost.timer` uruchamia `task-cost.service` codziennie o 06:40 (`Persistent=true`, oneshot, użytkownik `claude`). Pliki w `/var/lib/claude-usage/`:
  - [tasks.json](http://192.168.51.15:8770/tasks.json): zadania zamknięte w oknie (pełny koszt zadania), sumy okna (`window`) i zużycie bez zadania (`unattributed`);
  - [tasks-all.json](http://192.168.51.15:8770/tasks-all.json): pełna historia, każde zadanie HOM z sumą od 1 listopada 2026, także starsze niż 7 dni ([HOM-1538](https://linear.app/pawel-linkshell-homelab/issue/HOM-1538)).
- Źródła:
  - koszt i tokeny: Langfuse w CT 110, wszystkie generacje od 1 listopada (CT 103, laptop, WSL, CT 104, Orca, CT 101). Klucz: `~/.config/homelab/langfuse-ct103` użytkownika `claude`. USD to wartość policzona w Langfuse;
  - przebiegi, rundy recenzji i ponowienia: rejestr Orca w CT 104 (`.ai/platform/engine/orca/kod/rejestr.py` z worktree `main-ro`, [HOM-727](https://linear.app/pawel-linkshell-homelab/issue/HOM-727));
  - scalone PR z GitHuba (`gh pr list`) tokenem tylko do odczytu `~/.config/homelab/github-odczyt.env`; jednostka nie widzi `~/.config/gh` z tokenem zapisu, a bez pliku tokenu nie startuje (HOM-626, [podział tokenu](../../../standards/secrets/README.md#podział-tokenu-github-w-ct-103)). Osobne zapytanie na każdy dzień i do 4 prób. Jedno zapytanie o cały tydzień (~175 PR z plikami i komentarzami) GitHub odrzucał błędem 502/504.
- Deduplikacja: krok agenta przebiegu Orca jest w Langfuse dwa razy, z rejestru (`orca`) i z transkrypcji CT 104 (`ct104`). Gdy przebieg ma wycenione ślady `orca`, ślady `ct104` z katalogu jego worktree są pomijane. Ich kwotę za okno pokazuje `window.duplicates_usd`.
- Jedno wywołanie modelu liczy się w jednym zadaniu, według pierwszej znanej wskazówki: pole `issue` lub gałąź przebiegu Orca, gałąź lub katalog worktree, najwyższy tag `HOM-xx`, PR przebiegu Orca. Dlatego sesja z kilkoma tagami może w `tasks.json` kosztować mniej niż w filtrze Langfuse po jednym tagu.
- Gdy rejestr Orca albo Langfuse nie odpowiada, `task-cost` kończy się błędem i zostają poprzednie pliki.
- Pola CT 104 (`usd_ct104`, `ct104_runs`, `ct104_usd`) obejmują przebiegi Orca i transkrypcje CT 104.
- Na zadanie: tokeny (wejście, wyjście, odczyt i zapis cache), USD razem, według źródła (`by_source`) i za okno (`usd_window`), model, liczba sesji, przebiegów, rund recenzji i ponowień. Typ zadania wynika z plików zmienionych w PR: agenci, usługi, skrypty, dokumentacja, inne.
- Raport tygodniowy `agent-eval` w CT 104 (Orca, poniedziałek 10:00) pobiera `tasks.json` i raz w tygodniu (najwyżej co 6 dni) publikuje sekcję „Koszt zadań agentów” w [HOM-1177](https://linear.app/pawel-linkshell-homelab/issue/HOM-1177). Szczegóły: [.ai/modules/agent-eval/kod/README.md](../../../../modules/agent-eval/kod/README.md).

**USD to szacunek, nie wydatek.** Subskrypcja pokrywa całe to zużycie. Realny wydatek to tylko dodatkowe kredyty (extra usage) z kafelka.

### Cennik: jeden plik ([HOM-2009](https://linear.app/pawel-linkshell-homelab/issue/HOM-2009))

Stawki API (USD za mln tokenów) są tylko w [`pricing.yaml`](pricing.yaml). Czyta go `task-cost`, a przez niego `baseline.py`, `session-cost`, `handoff-cost`, `langfuse-import`, `langfuse-zrodla`, hook `cache-guard.py` i `silnik.py` (kroki Codex). Nikt nie ma własnej kopii (test `test_one_price_list`).

- **Nowy model albo nowa cena:** wpis w `models` z `effective_date` w cudzysłowie; stary wpis zostaje. Zużycie bierze stawkę z dnia zużycia, a starsze od pierwszego wpisu bierze pierwszy. Alias (`opus`, `sonnet`…) zmienia się w `aliases`.
- **Nieznany model albo brak ceny:** `unknown` („nieznany”), nigdy 0 i nigdy cena innego modelu. Dotyczy to też Haiku 4.5, które wcześniej miało cenę tylko w `session-cost`.
- **Haiku 5.5:** gdy prompt żądania razem z cache ma ponad 100 000 tokenów, wyższa stawka obejmuje całe żądanie, także wyjście. Równo 100 000 to jeszcze stawka zwykła.
- **`checked` starszy niż 90 dni:** `task-cost` wypisuje ostrzeżenie na stderr i działa dalej. Data jest jedna na plik i dotyczy modeli Claude; `gpt-6.2-sol` ma źródło i dzień sprawdzenia tylko w komentarzu, więc przy każdej zmianie `checked` sprawdź też jego cenę.
- Ceny Opus, Fable i Sonnet zgadzają się z zapisanym `costUsd` dla tych samych tokenów (test `test_prices_match_recorded_turns`).
- Czytniki wymagają PyYAML (`python3-yaml`). Bez niego `cache-guard.py` tylko pomija kwotę w komunikacie, `silnik.py` zapisuje koszt kroku Codex jako nieznany (`null`, powód na stderr), a pozostałe kończą się błędem `ModuleNotFoundError`. Żaden nie podaje wtedy 0.

### Plan uzupełnienia kosztu 5.6 w Langfuse (ręczny, nic go nie uruchamia)

Odpowiedzi modeli 5.6 zaimportowane przed wdrożeniem HOM-2009 mają w Langfuse tokeny, ale nie mają kosztu. `task-cost` wycenia je przy odczycie, więc `tasks.json` i `tasks-all.json` są poprawne bez ponownej wysyłki. Bez kosztu zostają tylko wykresy w samym Langfuse. Przy odczycie nie da się wycenić Haiku (próg liczy się na żądanie), tur z doradcą i wpisów CT 101 z samą sumą tokenów.

**Dlaczego nie automatycznie:** wysyłka z tym samym id dodaje w Langfuse drugi wiersz. Do czasu scalenia części w ClickHouse wykresy liczą taki wpis podwójnie. Agent nie ma dostępu do ClickHouse, więc scala właściciel.

Kroki, gdy zdecydujesz, że wykresy mają pokazywać te kwoty (osobne zgłoszenie):

1. Policz zakres samym odczytem: obserwacje modeli `claude-opus-5-6` i `claude-sonnet-5-6` z tokenami i bez `totalCost`, z podziałem na źródło i dzień. Gdy wyjdzie zero, koniec.
2. Zapisz listę id oraz wartości przed zmianą (tokeny, model, czas startu, środowisko).
3. Zatrzymaj importery na czas wysyłki, żeby nie dopisywały do tych samych śladów.
4. Wyślij próbę: jeden ślad z tymi samymi id, czasem startu i polami, z dodanym `cost_details` według stawki z dnia zużycia. Porównaj pole po polu.
5. Wyślij resztę partiami, po jednym źródle.
6. Właściciel od razu po wysyłce uruchamia w ClickHouse `OPTIMIZE TABLE … PARTITION ID '202612' FINAL` dla `events_full` i `events_core`. Najpierw sprawdza wolne miejsce na dysku CT 110.
7. Sprawdź, że każde id ma jeden wiersz, a suma tokenów jest taka jak w kroku 2. Włącz importery.

**Etykiety Orca:** alias `opus` i `sonnet` oznacza teraz 5.6. Ponowna wysyłka przebiegu Orca sprzed 22 grudnia 2026 podpisałaby go jako 5.6, choć działał na 5.5. Ceny obu wersji są równe, ale nazwa byłaby błędna, więc przebiegi sprzed tej daty trzeba pominąć.

**Wpływ na raporty ([HOM-751](https://linear.app/pawel-linkshell-homelab/issue/HOM-751)).** Do 30 listopada 2026 Haiku liczono po 1/5 USD, więc zawyżano jego koszt. Transkrypcje laptopa z 27–30 listopada (starszych tam nie ma): 43 żądania, w tym 2 powyżej progu, 1,25 USD po starych cenach i 0,23 USD po nowych (5,4 razy mniej). Raport CT 103 z 30 listopada (7 dni): Haiku w 4 zadaniach, razem 0,30 USD po starych cenach z 836,96 USD wszystkich zadań, czyli 0,04%, więc suma raportu prawie się nie zmienia. Nowej kwoty dla CT 103 nie da się policzyć z `tasks.json`, bo nie ma w nim podziału na żądania, od którego zależy próg.

## Pomiary ręczne (baseline, aag_bench)

Narzędzia do pomiaru zużycia tokenów przez pracę agentów, uruchamiane ręcznie (nic ich nie wywołuje z timera):

- `baseline.py`: punkt odniesienia tokenów i kosztu według przepływu i modelu, z rejestru przebiegów Orki i transkryptów (opis w [.ai/platform/engine/tokens/kod/baseline-tokenow.md](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/tokens/kod/baseline-tokenow.md)). Ceny bierze z `pricing.yaml` przez `task-cost`.
- `aag_bench/`: benchmark gramatyki poleceń agentów (opis w [.ai/platform/engine/tokens/kod/benchmark-aag-2026-11.md](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/tokens/kod/benchmark-aag-2026-11.md)).

```
python3 .ai/platform/engine/tokens/kod/baseline.py --help
python3 .ai/platform/engine/tokens/kod/aag_bench/bench.py summary --md
```

Testy: `python3 .ai/platform/engine/tokens/kod/test_baseline.py` i `python3 .ai/platform/engine/tokens/kod/aag_bench/test_bench.py`.

## Wdrożenie i testy

`ssh pve-op deploy tokens` (komponent w `.ai/platform/services/pve-op/kod/policy.toml`, `manifest.json` obok). Kopia: brak danych do kopiowania, stan odtwarza się sam; CT 103 jest w nocnym `vzdump`. Aktualizacje: Python i system przez `unattended-upgrades`; skrypty z repo przez `pve-op deploy`.

```bash
python3 .ai/platform/engine/tokens/kod/test_claude_usage.py
python3 .ai/platform/engine/tokens/kod/test_claude_usage_http.py
python3 .ai/platform/engine/tokens/kod/test_session_cost.py
python3 .ai/platform/engine/tokens/kod/test_task_cost.py
```
