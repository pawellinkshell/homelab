# tokeny: limity Claude i koszt zadań

Podsumowanie zużycia Claude dla kafelka **Agenci → Claude — limity** na Homepage ([HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94)). Działa w CT 103.

| Pozycja na kafelku | Skąd |
|---|---|
| Limit 5 h, limit tygodniowy (procent, odnowienie) | To samo źródło co `/usage` w Claude Code, z tokenem logowania konta `claude` |
| Kredyty (realny koszt): dodatkowe kredyty, wykorzystane / limit miesięczny | jak wyżej (`extra_usage`) |
| Tokeny CT 103 (dziś, 7 dni) | Transkrypcje sesji `~/.claude/projects/**/*.jsonl` |
| CT 104, czyli przebiegi Orca (tokeny i koszt, dziś, 7 dni) | rejestr Orca przez `.ai/platform/engine/orca/kod/rejestr.py` (`tokensUsed`, kroki agentów, `costUsd`) |
| Usługi `claude -p` CT 101 (tokeny i koszt, dziś, 7 dni) | `claude-koszty.jsonl` w katalogu stanu usługi (`/opt/paperless/stan`, `/opt/poczta/stan`, `/opt/pytania/stan`), czytane przez `ssh docker-op czytaj` (nakładka `claude-usage-docker-op.conf`, HOM-1931; [HOM-348](https://linear.app/pawel-linkshell-homelab/issue/HOM-348)) |

Dziennik kosztów usług: każde wywołanie `claude -p` (Paperless `paperless-terminy` i `paperless-ocr`, poczta `poczta-odsiew` i `poczta-noclegi`, `pytania`) dopisuje jedną linię JSON: `ts`, `service`, `model`, `tokens` (wejście + zapis do cache + wyjście), `total_cost_usd` z `--output-format json`. Błąd zapisu nie psuje wywołania. Brak pliku (usługa jeszcze nie wdrożona albo nie wołana) jest pomijany. USD to wycena API, subskrypcja je pokrywa.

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

**USD to szacunek, nie wydatek.** Kwoty liczone są po cennikach API (USD za mln tokenów):

| Model | Wejście | Wyjście | Zapis cache 5 min | Zapis cache 1 h | Odczyt cache |
|---|---|---|---|---|---|
| Opus 5.5 | 4 | 20 | 5 | 8 | 0,2 |
| Fable 5.2 | 8 | 40 | 10 | 16 | 0,2 |
| Sonnet 5.5 | 2 | 10 | 2,5 | 4 | 0,1 |
| Haiku 5.5, prompt do 100 000 tokenów | 0,1 | 0,5 | 0,125 | 0,2 | 0,01 |
| Haiku 5.5, prompt powyżej 100 000 tokenów | 0,5 | 2,5 | 0,625 | 1 | 0,05 |

Ceny Opus, Fable i Sonnet zgadzają się z zapisanym `costUsd` dla tych samych tokenów (test `test_prices_match_recorded_turns`). Wszystkie wiersze sprawdzone 30 listopada 2026 z [cennikiem Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) ([HOM-751](https://linear.app/pawel-linkshell-homelab/issue/HOM-751)). W Haiku do progu liczy się cały prompt żądania razem z cache, a po jego przekroczeniu wyższa stawka obejmuje wszystkie tokeny żądania, także wyjście. Kopie tabeli są w `.ai/platform/engine/tokens/kod/baseline.py` i `session-cost`; zgodność sprawdza test `test_price_tables_agree`. Subskrypcja pokrywa całe to zużycie. Realny wydatek to tylko dodatkowe kredyty (extra usage) z kafelka.

**Wpływ na raporty ([HOM-751](https://linear.app/pawel-linkshell-homelab/issue/HOM-751)).** Do 30 listopada 2026 Haiku liczono po 1/5 USD, więc zawyżano jego koszt. Transkrypcje laptopa z 27–30 listopada (starszych tam nie ma): 43 żądania, w tym 2 powyżej progu, 1,25 USD po starych cenach i 0,23 USD po nowych (5,4 razy mniej). Raport CT 103 z 30 listopada (7 dni): Haiku w 4 zadaniach, razem 0,30 USD po starych cenach z 836,96 USD wszystkich zadań, czyli 0,04%, więc suma raportu prawie się nie zmienia. Nowej kwoty dla CT 103 nie da się policzyć z `tasks.json`, bo nie ma w nim podziału na żądania, od którego zależy próg.

## Pomiary ręczne (baseline, aag_bench)

Narzędzia do pomiaru zużycia tokenów przez pracę agentów, uruchamiane ręcznie (nic ich nie wywołuje z timera):

- `baseline.py`: punkt odniesienia tokenów i kosztu według przepływu i modelu, z rejestru przebiegów Orki i transkryptów (opis w [.ai/platform/engine/tokens/kod/baseline-tokenow.md](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/tokens/kod/baseline-tokenow.md)). Tabela cen jest kopią tej z `.ai/platform/engine/tokens/kod/task-cost`; zgodność sprawdza `test_price_tables_agree`.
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
