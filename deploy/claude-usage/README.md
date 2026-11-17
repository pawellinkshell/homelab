# claude-usage

Podsumowanie zużycia Claude dla kafelka **Agenci → Claude — limity** na Homepage ([HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94)). Działa w CT 103.

| Pozycja na kafelku | Skąd |
|---|---|
| Limit 5 h, limit tygodniowy (procent, odnowienie) | To samo źródło co `/usage` w Claude Code, z tokenem logowania konta `claude` |
| Kredyty (realny koszt): dodatkowe kredyty, wykorzystane / limit miesięczny | jak wyżej (`extra_usage`) |
| Tokeny CT 103 (dziś, 7 dni) | Transkrypcje sesji `~/.claude/projects/**/*.jsonl` |
| Cezar CT 104 (tokeny i koszt, dziś, 7 dni) | `cezar-api GET /runs` (`tokensUsed`, `costUsd`) |
| Usługi `claude -p` CT 101 (tokeny i koszt, dziś, 7 dni) | `claude-koszty.jsonl` w katalogu stanu usługi (`/opt/paperless/stan`, `/opt/poczta/stan`, `/opt/pytania/stan`), czytane przez `ssh docker` ([HOM-348](https://linear.app/pawel-linkshell-homelab/issue/HOM-348)) |

Dziennik kosztów usług: każde wywołanie `claude -p` (Paperless `paperless-terminy` i `paperless-ocr`, poczta `poczta-odsiew` i `poczta-noclegi`, `pytania`) dopisuje jedną linię JSON: `ts`, `service`, `model`, `tokens` (wejście + zapis do cache + wyjście), `total_cost_usd` z `--output-format json`. Błąd zapisu nie psuje wywołania. Brak pliku (usługa jeszcze nie wdrożona albo nie wołana) jest pomijany. USD to wycena API, subskrypcja je pokrywa.

Tylko „Kredyty (realny koszt)” to pieniądze ponad subskrypcję. USD przy Cezarze („wycena API”) to jego `costUsd`: wycena tokenów po cenniku API, którą subskrypcja pokrywa ([HOM-175](https://linear.app/pawel-linkshell-homelab/issue/HOM-175)).

Tokeny CT 103 to wejście + zapis do cache + wyjście. Odczyty z cache są pominięte: to ten sam kontekst czytany przy każdej odpowiedzi i zawyżałby liczby kilkadziesiąt razy. Pozycja Cezara to `tokensUsed` z jego przebiegów.

## Jak działa

- `claude-usage.timer` co 5 min uruchamia `claude-usage.service` (oneshot, użytkownik `claude`). Skrypt zapisuje `/var/lib/claude-usage/usage.json`: same napisy, bez tokenów i bez treści rozmów.
- `claude-usage-http.service` wystawia tylko katalog `/var/lib/claude-usage` na [http://192.168.51.15:8770/usage.json](http://192.168.51.15:8770/usage.json) (LAN, użytkownik dynamiczny bez uprawnień).
- Homepage czyta plik widgetem `customapi` co minutę.

## Token logowania

- Skrypt czyta token z `~/.claude/.credentials.json` i wysyła go tylko do `api.anthropic.com`. Nie wypisuje go, nie loguje i nie zapisuje.
- Skrypt nigdy nie odświeża tokenu (to zmieniłoby go pod działającym Claude Code). Gdy token wygaśnie, kafelek pokazuje „brak danych”, aż Claude Code sam go odnowi.
- Źródło limitów nie jest oficjalnie opisanym API. Gdy się zmieni, limity i kredyty pokażą „brak danych”, a tokeny dalej będą liczone.

## Wdrożenie (CT 103, root)

Konto `claude` w CT 103 nie ma `sudo`. Pierwsza instalacja: właściciel albo agent z przełącznikiem `claude-gate` na `pve` (`pct push` + `pct exec 103`):

```bash
install -m 0755 claude-usage /usr/local/bin/claude-usage
install -m 0644 claude-usage.service claude-usage.timer claude-usage-http.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now claude-usage.timer claude-usage-http.service
systemctl start claude-usage.service
curl -s http://192.168.51.15:8770/usage.json
```

Kolejne wersje: `ssh pve-op deploy claude-usage` (komponent w `deploy/pve-op/policy.toml`, `manifest.json` obok).

## Koszt zadań (HOM-175)

`task-cost` liczy, ile kosztowało każde zadanie HOM zamknięte w ostatnich 7 dniach. Zamknięte znaczy: PR z `Closes HOM-xx` scalony, z komentarzem PASS recenzji Cezara.

- `task-cost.timer` uruchamia `task-cost.service` codziennie o 06:40 (`Persistent=true`, oneshot, użytkownik `claude`). Wynik: `/var/lib/claude-usage/tasks.json`, czyli [http://192.168.51.15:8770/tasks.json](http://192.168.51.15:8770/tasks.json).
- Źródła:
  - transkrypcje CT 103: zadanie z gałęzi `…/hom-NNN-…` albo katalogu `.claude/worktrees/hom-NNN`;
  - przebiegi Cezara (`cezar-api GET /runs` i zdarzenia `turn.completed` przebiegu): zadanie z gałęzi albo z linii `PR: #n` zadania;
  - scalone PR z GitHuba (`gh pr list`), osobne zapytanie na każdy dzień i do 4 prób. Jedno zapytanie o cały tydzień (~175 PR z plikami i komentarzami) GitHub odrzucał błędem 502/504.
- Na zadanie: tokeny (wejście, wyjście, odczyt i zapis cache), USD z CT 103 i z Cezara, model, liczba sesji CT 103, przebiegów, rund recenzji i ponowień. Typ zadania wynika z plików zmienionych w PR: agenci, usługi, skrypty, dokumentacja, inne.
- Zużycie zakończonych przebiegów Cezara trafia do `cezar-run-usage.json` obok, więc kolejne uruchomienia pobierają tylko nowe przebiegi. Pierwsze uruchomienie trwa kilka minut.
- Raport tygodniowy `agent-eval` w CT 104 (niedziela) pobiera `tasks.json` i raz w tygodniu (najwyżej co 6 dni) publikuje sekcję „Koszt zadań agentów” w [HOM-75](https://linear.app/pawel-linkshell-homelab/issue/HOM-75). Szczegóły: [docs/agent-eval.md](../../docs/agent-eval.md).

**USD to szacunek, nie wydatek.** Kwoty liczone są po cennikach API (USD za mln tokenów):

| Model | Wejście | Wyjście | Zapis cache 5 min | Zapis cache 1 h | Odczyt cache |
|---|---|---|---|---|---|
| Opus 5.5 | 4 | 20 | 5 | 8 | 0,2 |
| Fable 5.2 | 8 | 40 | 10 | 16 | 0,2 |
| Sonnet 5.5 | 2 | 10 | 2,5 | 4 | 0,1 |
| Haiku 5.5 | 1 | 5 | 1,25 | 2 | 0,05 |

Ceny Opus, Fable i Sonnet zgadzają się z `costUsd` Cezara dla tych samych tokenów (test `test_prices_match_cezar_turns`). Haiku przyjęty proporcjonalnie, bez próbki. Subskrypcja pokrywa całe to zużycie. Realny wydatek to tylko dodatkowe kredyty (extra usage) z kafelka.

## Kopia i aktualizacje

- Kopia: brak danych do kopiowania; `usage.json` powstaje co 5 min od nowa, `tasks.json` codziennie (pamięć podręczna przebiegów odtwarza się sama). Skrypt i unity są w repo, CT 103 jest w nocnym `vzdump`.
- Aktualizacje: Python i system przez `unattended-upgrades` w CT 103; skrypt z repo przez `pve-op deploy claude-usage`. Brak obrazów Docker i pakietów spoza apt.

## Testy

```bash
python3 deploy/claude-usage/test_claude_usage.py
python3 deploy/claude-usage/test_task_cost.py
```

Uruchamia je też `scripts/checks/run_checks.py`, gdy zmienia się `deploy/claude-usage/`.
