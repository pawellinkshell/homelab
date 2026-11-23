# Langfuse: jak pracują agenci LLM

Langfuse pokazuje pracę agentów krok po kroku: każda sesja Claude Code z CT 103 to jeden **ślad** (trace). W środku są odpowiedzi modelu (tokeny, koszt) i wywołania narzędzi (Bash, Edit, ssh) z wejściem, wynikiem i błędami. Zgłoszenie: [HOM-519](https://linear.app/pawel-linkshell-homelab/issue/HOM-519).

- Adres: [http://192.168.51.27:3000](http://192.168.51.27:3000) (tylko LAN), kafelek „Langfuse” na stronie Agenci.
- Host: CT 110 `langfuse` na Lenovo, stos Docker Compose `/opt/langfuse` ([deploy/langfuse](https://github.com/pawellinkshell/homelab/tree/main/deploy/langfuse)).

## Jak szukać

| Chcę zobaczyć | Gdzie w Langfuse |
|---|---|
| Wszystko o zadaniu HOM-xx | Tracing → filtr **Tags** = `HOM-xx` |
| Rodzaj pracy (impl, review, deploy…) | Tags = domena z tytułu sesji `handoff` |
| Jedną sesję krok po kroku | kliknij ślad: oś czasu odpowiedzi i narzędzi |
| Nieudane polecenia | w śladzie kroki z poziomem **ERROR** |
| Koszt i tokeny w czasie | Dashboard; koszt to szacunek po cenniku API (jak w `task-cost`), nie wydatek |

Z API (klucz CT 103): `GET /api/public/v2/observations?fields=core&filter=` z filtrem `[{"type":"arrayOptions","column":"tags","operator":"any of","value":["HOM-xx"]}]`. Parametr `traceTags` jest w Langfuse 4 pomijany, a `/api/public/traces` i `/api/public/sessions` nie działają w trybie `events_only`.

Nazwa śladu to tytuł sesji `handoff` („HOM-xx · domena · #n”), a bez niego pierwszy wiersz polecenia.

## Skąd są dane

- **Sesje CT 103:** `scripts/agent/langfuse-import` co 10 min (timer `ct103-langfuse.timer`, zadanie `ct103-zadanie@langfuse`) czyta nowe linie transkrypcji `~/.claude/projects/**/*.jsonl` i wysyła je do Langfuse. Tagi: `HOM-xx` (z gałęzi, katalogu worktree albo logu `handoff`), domena, `ct103`. Teksty są skracane do 4000 znaków na pole.
- Przy pierwszym uruchomieniu importowane są pliki zmienione w ostatnich 7 dniach (`--dni`).
- Wysyłka idzie przez OTLP (`/api/public/otel/v1/traces`, JSON). Langfuse 4 działa w trybie `events_only`, w którym stare API `/api/public/ingestion` przyjmuje już tylko oceny. Wywołanie narzędzia trafia do Langfuse dopiero razem z wynikiem. Wywołania bez wyniku czekają w pliku stanu, a po 2 dniach idą bez wyniku z poziomem **WARNING**.
- Dlaczego import, a nie OpenTelemetry: Claude Code eksportuje przez OpenTelemetry metryki i zdarzenia (logi), ale nie ślady. Langfuse przyjmuje przez OTLP tylko ślady. Import transkrypcji sam buduje ślady i wysyła je przez OTLP. Transkrypcje mają wszystko (treść, narzędzia, wyniki, tokeny) i nie wymagają zmian w ustawieniach sesji.
- Następne źródła (przebiegi Cezara w CT 104, usługi `claude -p` w CT 101): [HOM-520](https://linear.app/pawel-linkshell-homelab/issue/HOM-520).

## Prywatność

Ślady zawierają treść rozmów agentów, w tym fragmenty plików i wyników poleceń. Dlatego Langfuse działa tylko w LAN, bez telemetrii i z wyłączoną rejestracją kont. Dane leżą na dysku CT 110 i trafiają do nocnej kopii `vzdump`.

## Utrzymanie

- **Kopia:** cały CT 110 w nocnym `vzdump` (`all=1`).
- **Aktualizacje:** system CT przez `unattended-upgrades`; obrazy przez Renovate (`deploy/langfuse/docker-compose.yml`), wdrożenie `ssh pve-op app-deploy langfuse`.
- **Klucze:** projekt „Agenci” i para kluczy dla CT 103 powstają przy pierwszym starcie z `langfuse.env`. Klucz CT 103 leży w `~/.config/homelab/langfuse-ct103` (600). Każde nowe źródło dostaje własny klucz (Settings → API Keys).
- Instalacja i odtworzenie: [deploy/langfuse/README.md](https://github.com/pawellinkshell/homelab/blob/main/deploy/langfuse/README.md).
