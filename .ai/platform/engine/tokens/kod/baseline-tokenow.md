# Bazowy pomiar tokenów przepływów agentów

Zadanie: [HOM-694](https://linear.app/pawel-linkshell-homelab/issue/HOM-694) (rodzic HOM-692). Ten pomiar jest punktem odniesienia dla HOM-695 i HOM-706: po każdej zmianie architektury agentów uruchamiamy ten sam skrypt na tych samych źródłach i porównujemy mediany i p90.

Kwoty w USD to **szacunek po cennikach API**, a nie wydatek (jak w [audycie tokenów](audyt-tokenow-2026-11.md)).

## Co mierzymy

Jeden wiersz na przebieg (CT 104) albo na sesję (transkrypcja Claude Code). Pola:

| Pole | Znaczenie |
|---|---|
| `input` | tokeny wejścia bez cache |
| `cache_read` | odczyt cache |
| `cache_write` | zapis cache (5 min + 1 h) |
| `output` | tokeny wyjścia (z myśleniem) |
| `thinking` | tokeny myślenia, część `output` (tylko gdy CLI je podaje) |
| `turns`, `requests` | tury agenta (`num_turns`) i unikalne wywołania API |
| `tool_calls` | unikalne wywołania narzędzi (`tool_use`) |
| `retries` | powtórzone kroki agenta w przebiegu (ta sama gałąź pętli) |
| `cost_usd` | koszt podany przez CLI lub silnik przebiegów; dla transkrypcji wycena z tabeli cen |
| `success` | 1 = przebieg `done`; 0 = `failed`/`cancelled`; puste = nieznane |
| `model`, `models` | modele przebiegu (`opus+sonnet` = kilka, pierwszy najdroższy) i koszt na model |

Do pliku nie trafia żadna treść promptów ani odpowiedzi: tylko identyfikatory, nazwy przepływów, modele, statusy i liczby.

## Źródła

| Źródło | Gdzie | Co daje |
|---|---|---|
| Rejestr przebiegów Orca | CT 104, `~/.local/state/homelab/orca-runs/*.json` | przepływ, status, `end`, koszt, powtórzenia kroków |
| Pliki kroków Orca | `<git dir>/orca/<run>-<node>.result` (stream-json `claude -p`) | wejście, cache, wyjście, myślenie, narzędzia, tury, model na krok |
| Transkrypcje Claude Code | CT 103, katalog projektów Claude Code (`*/*.jsonl`) | to samo na sesję: przekazania, nadzorca, właściciel, sesje Orca |

## Jak uruchomić

Skrypt: [`.ai/platform/engine/tokens/kod/baseline.py`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/tokens/kod/baseline.py) (tylko biblioteka standardowa, tylko odczyt, niczego nie uruchamia i nie woła API).

CT 104 (Orca), z katalogu repo:

```bash
python3 .ai/platform/engine/tokens/kod/baseline.py \
  --runs /home/dev/.local/state/homelab/orca-runs \
  --results /home/dev/orca/homelab/.git --results /home/dev/orca-dev \
  --results /home/dev/orca-dev-hom-659 --results /home/dev/orca-dev-hom-673 \
  --csv .ai/platform/engine/tokens/kod/baseline-2026-11-27.csv --json .ai/platform/engine/tokens/kod/baseline-2026-11-27.json
```

CT 103 (sesje):

```bash
python3 .ai/platform/engine/tokens/kod/baseline.py --transcripts "$HOME/.claude/projects" \
  --csv baseline-ct103.csv --json baseline-ct103.json
```

Na wyjściu: tabela podsumowania (Markdown) na stdout, wiersze w CSV, wiersze i podsumowanie w JSON. Ten sam wejściowy stan daje bajt w bajt ten sam wynik (sortowanie, bez zegara). Przebiegi `proba*` i przebiegi bez pracy agenta (anulowane przed krokiem, tylko Codex) nie wchodzą do podsumowania; `--with-probes` je dołącza.

## Zasady liczenia

- **Mediana i p90** w grupie (źródło, przepływ, model). p90 to ranga najbliższa (nearest rank): najmniejsza wartość, od której co najmniej 90% wartości jest mniejszych lub równych. Przy n < 10 p90 = maksimum.
- **Powtórzony krok nadpisuje swój plik `.result`.** Szczegół tokenów (cache, myślenie, narzędzia) jest więc tylko z ostatniego wykonania kroku, a `cost_usd` z rejestru obejmuje wszystkie. Pole `steps_with_usage` mówi, ile kroków ma szczegół.
- **Pliki kroków bez wpisu w rejestrze** (przebiegi testowe w klonach `orca-dev*`) dają wiersz `orca-file`; przepływ z nazwy worktree, sukces = żaden krok nie zwrócił błędu.
- **Transkrypcje:** wywołanie API liczone raz po parze (`message.id`, `requestId`), bez linii subagentów (`isSidechain`); klasa sesji z pierwszego promptu (jak w `.ai/platform/engine/tokens/kod/session-cost`), dodatkowo `orca-worker`.
- **Tury z doradcą (HOM-1081):** `task-cost`, `session-cost` i `baseline.py` liczą każdą pozycję `usage.iterations` jako osobne żądanie (`message` po cenie modelu głównego, `advisor_message` po cenie swojego modelu), z własnym podziałem zapisu cache 5 min / 1 h i własnym progiem długiego promptu.
- **Pozostałe czytniki (HOM-1095):** tokeny `advisor_message` dodają też `claude-usage` (tokeny dziś i 7 dni), `sesje-stan` (`tick_stats`), `handoff-cost` (kolumna tokenów) i `langfuse-import` (klucze `advisor_*` w `usage_details`). `.ai/platform/engine/jev/kod/router_replay.py` bierze kontekst z ostatniej pozycji `message` (jak HOM-1080), a tokeny doradcy wycenia po modelu doradcy, tak samo w przebiegu faktycznym i po routingu. Model doradcy bez ceny nie dodaje USD, a jego tokeny trafiają do `advisor_unpriced_tokens` w raporcie (obie sumy są wtedy niepełne).

## Czego nie widać (luki)

- **Codex:** krok Codex zapisuje w rejestrze tokeny (HOM-1123) i koszt z `pricing.yaml` (HOM-747, HOM-2009), ale `baseline.py` nie czyta jego pliku `.result`, więc nie ma szczegółu tokenów kroku. Starsze przebiegi mają koszt 0, nowsze bez ceny modelu `null` (nieznany). `pr-review-b` działa na Claude Sonnet od HOM-1334.
- **Myślenie** jest tylko w `.result` (`output_tokens_details.thinking_tokens`); w transkrypcjach zwykle brak.
- **Ponowienia wewnątrz sesji** (błędy API, ponowione narzędzia) nie są liczone; `retries` to tylko powtórzone kroki przebiegu.
- **Sukces** dla `pr-review` = przebieg `done`; werdykt FAIL kończy przebieg `failed`, choć sam przepływ zadziałał. Rozróżnia to pole `end`.

## Wyniki wstępne (rejestr Orca, CT 104, 26.11.2026)

Sumy z rejestru przebiegów (pole `tokensUsed.input` = wejście + odczyt + zapis cache). Pełny podział na cache, myślenie i narzędzia dopisze uruchomienie skryptu (krok właściciela w PR; bramka HOM-74 nie pozwala agentowi uruchomić nowego skryptu na stanie hosta).

| Przepływ | Model | n | Wynik | USD | Wejście razem | Wyjście |
|---|---|---|---|---|---|---|
| `homelab-pr` (HOM → agent → kontrole → recenzja → PR → CI → raport Linear) | opus+sonnet | 1 | ok | 0,62 | 421k | 5,1k |
| `pr-review` | opus | 2 | 1 ok, 1 FAIL | 0,68 / 1,00 | 457k / 815k | 10,5k / 15,8k |
| `pr-review-b` | Codex | 2 | 2 failed | brak danych | – | – |
| `higiena` | – | 1 | ok | 0,56 | 596k | 14,1k |
| `linear-triaz` | – | 4 | 2 ok, 2 failed | 0,30 / 0,38 / 0,43 / 0 | 110–177k | 11,8–18,9k |
| `agent-eval` | – | 1 | ok | 0,51 | 466k | 6,1k |
| `agent-eval-rfc` | – | 1 | failed | 0,85 | 1,25M | 17,8k |
| `host-op` | – | 1 | ok | 0,74 | 591k | 5,8k |
| `pve-diagnoza` | – | 1 | ok | 0,84 | 1,27M | 24,6k |

Jeden krok `pr-review` (Opus, plik `.result`): 11 tur, odczyt cache 442k, zapis cache 52k, wejście 18, wyjście 9,3k (w tym myślenie 3,1k), 0,69 USD. Prawie cały koszt przebiegu to odczyt i zapis cache, nie tokeny wejścia.

Próbka jest mała (n = 1–4 na przepływ, jeden dzień): to punkt startowy, nie statystyka. Dla porównania z CT 103 (karta `token-economy`): przekazania 0,041 USD na wywołanie, mediana 50 wywołań na sesję (17–25.11); handoff-cost 10–17.11: 1,65 USD na sesję.

## Wydatek na pomiar

0 USD: pomiar czyta tylko istniejące logi, żaden nowy przebieg nie był potrzebny.
