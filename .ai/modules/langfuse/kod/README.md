# Langfuse (CT 110)

Ślady pracy agentów LLM ([HOM-519](https://linear.app/pawel-linkshell-homelab/issue/HOM-519)). Jak korzystać: [rozdział „Langfuse: jak pracują agenci LLM”](#langfuse-agenci); skąd są dane: [rozdział „Langfuse: skąd są dane pracy agentów”](#langfuse-skąd-są-dane-pracy-agentów).

| Plik | Rola |
|---|---|
| `docker-compose.yml` | Langfuse v4 (web, worker), ClickHouse, Postgres, Redis, MinIO; wdraża `ssh pve-op app-deploy langfuse` |
| `utworz-ct.sh` | tworzy CT 110 na pve (root): Docker, konto `claude`, `unattended-upgrades`, `/opt/langfuse/langfuse.env` |
| `langfuse.env.example` | lista zmiennych `langfuse.env`, bez wartości |

Wystawiony jest tylko port `192.168.51.27:3000` (WWW i API). Agent Beszela tego CT jest w osobnym stosie [`gniazdo-110`](../../../infra/compute/gniazdo-110/kod/README.md). Bazy i MinIO są dostępne wyłącznie w sieci stosu. Telemetria Langfuse jest wyłączona, a rejestracja kont zablokowana (`AUTH_DISABLE_SIGNUP`).

## Instalacja

1. **Właściciel, rezerwacja w routerze:** `langfuse` → `BC:24:11:6C:10:27` → `192.168.51.27`.
2. **Agent przez `ssh pve-ask`, za zgodą właściciela** (pliki z `origin/main`, jak CT 109):
   ```bash
   cd ~/homelab && git fetch -q origin && git archive origin/main .ai/infra/compute/langfuse/kod .ai/infra/compute/krytyczne/kod .ai/infra/compute/docker/kod .ai/infra/updates/unattended-upgrades/kod | ssh pve-ask 'set -e; rm -rf /tmp/hom519; mkdir /tmp/hom519; tar -C /tmp/hom519 -xf -; sudo bash /tmp/hom519/.ai/infra/compute/langfuse/kod/utworz-ct.sh; rm -rf /tmp/hom519; sudo pct exec 110 -- grep -E "^LANGFUSE_INIT_PROJECT_(PUBLIC|SECRET)_KEY=" /opt/langfuse/langfuse.env | sed "s/^LANGFUSE_INIT_PROJECT_/LANGFUSE_/" | sudo pct exec 103 -- su claude -c "umask 077; mkdir -p ~/.config/homelab; cat > ~/.config/homelab/langfuse-ct103"; sudo pct exec 103 -- test -s /home/claude/.config/homelab/langfuse-ct103 && echo klucz-ct103-ok # HOM-519'
   ```
   Skrypt jest idempotentny. Na końcu wypisuje stan CT i klucz hosta (sekretów nie wypisuje). Ostatnia część wywołania przepisuje klucze projektu z `langfuse.env` do CT 103 bez pokazywania ich na ekranie.
3. **Agent:** `ssh pve-op self-update` (CT 110 w pve-op), potem `ssh pve-op app-deploy langfuse` i sprawdzenie `curl -s http://192.168.51.27:3000/api/public/health`.
4. **Klucz CT 103 bez agenta** (właściciel jako root na pve, gdy krok 2 robił sam): ta sama część co na końcu kroku 2, bez `sudo`:
   ```bash
   pct exec 110 -- grep -E '^LANGFUSE_INIT_PROJECT_(PUBLIC|SECRET)_KEY=' /opt/langfuse/langfuse.env \
     | sed 's/^LANGFUSE_INIT_PROJECT_/LANGFUSE_/' \
     | pct exec 103 -- su claude -c 'umask 077; mkdir -p ~/.config/homelab; cat > ~/.config/homelab/langfuse-ct103'
   ```
5. **Agent:** `ssh pve-op deploy claude` (timer `ct103-langfuse`), potem `.ai/platform/engine/langfuse/kod/langfuse-import` i sprawdzenie śladu w UI.
6. **Właściciel, logowanie:** e-mail `wlasciciel@homelab.local`, hasło odczytaj na pve: `pct exec 110 -- grep LANGFUSE_INIT_USER_PASSWORD /opt/langfuse/langfuse.env`. Zapisz je w Vaultwardenie. Zmiana hasła w UI wymaga kodu wysłanego mailem, a Langfuse nie ma skonfigurowanej poczty (adres `homelab.local` nie istnieje), więc zostaje wygenerowane hasło (24 znaki szesnastkowe z `openssl rand`, [HOM-552](https://linear.app/pawel-linkshell-homelab/issue/HOM-552)).

## Pamięć

`langfuse-web` ma limit 1 GiB i stertę Node.js 768 MB (`NODE_OPTIONS`). Przy limicie 768 MB sterta kończyła się już przy starcie i kontener restartował się w pętli.

## Obraz i kontrola zdrowia ClickHouse

Obraz ClickHouse od wersji 26.12 nie ma powłoki ani `wget`, tylko program `clickhouse` i dowiązania do niego ([HOM-2072](https://linear.app/pawel-linkshell-homelab/issue/HOM-2072)). Kontrola zdrowia uruchamia więc `clickhouse-client` z zapytaniem `SELECT 1`, a przez `docker exec langfuse-clickhouse` działają tylko programy ClickHouse, np. `clickhouse-client`, nie `bash`. Hasło klient bierze ze środowiska kontenera.

## Dysk i logi ClickHouse

Dysk CT 110 (32 GB) zapełniały logi samego ClickHouse, nie ślady ([HOM-1006](https://linear.app/pawel-linkshell-homelab/issue/HOM-1006), pomiar 2026-12-05: ok. 3,2 GB tabel `system.*_log` i 1,1 GB plików logu, a ślady to ok. 90 MB w ClickHouse i 233 MB w MinIO). `clickhouse/system-logs.xml`:

- wyłącza `trace_log`, `metric_log`, `asynchronous_metric_log`, `opentelemetry_span_log` i `processors_profile_log` (Langfuse ich nie czyta);
- trzyma 7 dni `query_log`, `part_log`, `error_log`, `text_log` (od poziomu `warning`), `query_views_log`, `query_metric_log`, `background_schedule_pool_log` oraz zapisywane tylko przy rzadkich zdarzeniach `backup_log`, `crash_log`, `delta_lake_metadata_log`, `iceberg_metadata_log`, `query_thread_log` i `s3queue_log` ([HOM-1070](https://linear.app/pawel-linkshell-homelab/issue/HOM-1070)); `query_log` nie krócej niż 5 dni, bo worker Langfuse czyta z niego 3 dni;
- ogranicza pliki logu serwera do poziomu `warning` i rotacji 100 MB × 3.

Po zmianie TTL ClickHouse nie czyści starej tabeli, tylko zmienia jej nazwę na `<tabela>_<n>` i zakłada nową. To samo dzieje się po zmianie wersji ClickHouse, także przy powrocie do starszej ([HOM-2072](https://linear.app/pawel-linkshell-homelab/issue/HOM-2072): 26.11 ↔ 26.12 zmienia nazwę 6 tabel). Wyłączone tabele zostają na dysku. Miejsce zwalnia dopiero `DROP TABLE` (w powłoce pve, root; kasuje tylko logi ClickHouse):

```bash
pct exec 110 -- bash -c '
set -e
q() { docker exec langfuse-clickhouse clickhouse-client -q "$1"; }
q "SYSTEM FLUSH LOGS"
tables=$(q "SELECT name FROM system.tables WHERE database = '\''system'\'' AND (match(name, '\''_log_[0-9]+$'\'') OR name IN ('\''trace_log'\'', '\''metric_log'\'', '\''asynchronous_metric_log'\'', '\''opentelemetry_span_log'\'', '\''processors_profile_log'\''))")
for t in $tables; do
  echo "DROP system.$t"; q "DROP TABLE system.\`$t\` SYNC"
done'
```

Śladów Langfuse (baza `default`) i plików w MinIO nic nie usuwa: retencja danych jest tylko w wersji Enterprise, a reguła wygasania prefiksu `events/` w MinIO nie jest ustawiona (233 MB). Alarm Gatus „CT 110 dysk” od 70 %.

## Kopia i odtworzenie

Wszystko (wolumeny Dockera i `langfuse.env`) jest na dysku CT 110, więc obejmuje go nocny `vzdump` (`all=1`). Odtworzenie to przywrócenie CT 110 z PBS. Utrata danych oznacza tylko utratę historii śladów, bo transkrypcje źródłowe zostają w CT 103.

<a id="langfuse-agenci"></a>

## Langfuse: jak pracują agenci LLM

Langfuse pokazuje pracę agentów krok po kroku: każda sesja Claude Code z CT 103 to jeden **ślad** (trace). W środku są odpowiedzi modelu (tokeny, koszt) i wywołania narzędzi (Bash, Edit, ssh) z wejściem, wynikiem i błędami. Tak samo trafiają sesje Claude Code z CT 104. Osobne ślady mają przebiegi Orca (CT 104) i wywołania `claude -p` w usługach CT 101. Zgłoszenia: [HOM-519](https://linear.app/pawel-linkshell-homelab/issue/HOM-519), [HOM-520](https://linear.app/pawel-linkshell-homelab/issue/HOM-520).

- Adres: [http://192.168.51.27:3000](http://192.168.51.27:3000) (tylko LAN), kafelek „Langfuse” na stronie Agenci.
- Host: CT 110 `langfuse` na Lenovo, stos Docker Compose `/opt/langfuse`.
- Skąd są dane (importery i klucze źródeł): [rozdział „Langfuse: skąd są dane pracy agentów”](#langfuse-skąd-są-dane-pracy-agentów).

### Jak szukać

| Chcę zobaczyć | Gdzie w Langfuse |
|---|---|
| Wszystko o zadaniu HOM-xx | Tracing → filtr **Tags** = `HOM-xx` |
| Rodzaj pracy (impl, review, deploy…) | Tags = domena z tytułu sesji `handoff` |
| Jedną sesję krok po kroku | kliknij ślad: oś czasu odpowiedzi i narzędzi |
| Przebiegi Orca | Tags = `orca`; przeglądy jednego PR to sesja `orca:pr-<numer>` |
| Sesje z laptopa | Tags = `laptop` (Windows) albo `wsl` (WSL Debian) |
| Koszt wg źródła (maszyny) | zakładka **Users**: użytkownik = źródło (lista źródeł w „Nazwy modeli i źródła”) |
| Wykres wg źródła | wymiar albo filtr **Environment**; po użytkowniku Langfuse 4 nie grupuje wykresów |
| Wywołania `claude -p` w usługach | Tags = `ct101` albo nazwa usługi (`paperless-terminy`, `poczta-odsiew`, `pytania`…) |
| Nieudane polecenia i awarie przebiegów | kroki z poziomem **ERROR** ([co znaczy ERROR](#co-znaczy-error-a-co-ocena-werdyktu)) |
| Werdykty przeglądów (PASS/FAIL) | ocena (**Score**) `verdict` śladu: w szczegółach śladu i na liście Scores |
| Koszt i tokeny w czasie | Dashboard; koszt to szacunek po cenniku API (jak w `task-cost`), nie wydatek |

Z API (klucz CT 103): `GET /api/public/v2/observations?fields=core&filter=` z filtrem `[{"type":"arrayOptions","column":"tags","operator":"any of","value":["HOM-xx"]}]`. Parametr `traceTags` jest w Langfuse 4 pomijany, a `/api/public/traces` i `/api/public/sessions` nie działają w trybie `events_only`.

Nazwa śladu to tytuł sesji `handoff` („HOM-xx · domena · #n”), a bez niego pierwszy wiersz polecenia. Ślad przebiegu nazywa się „workflow · tytuł przebiegu”, a ślad usługi nazwą usługi.

### Co znaczy ERROR, a co ocena werdyktu

Dotyczy przebiegów Orca ([HOM-1005](https://linear.app/pawel-linkshell-homelab/issue/HOM-1005)). Rejestr zapisuje jako „failed” zarówno awarię, jak i krok sprawdzający, który odpowiedział „nie”.

- **ERROR to awaria:** brak pliku przeglądu, przegląd innego commita, błąd checkoutu, przerwany krok agenta (np. limit), czerwone `run_checks.py`.
- **Zwykła odpowiedź nie jest błędem:** krok sprawdzający, którego ostatni wiersz wyniku to `VERDICT: fail` albo `docs-only: no (…)`, ma zwykły poziom, a wynik zostaje w kroku. Cały przebieg, który skończył się niepowodzeniem tylko przez takie odpowiedzi, w tym werdykt FAIL, też nie ma ERROR.
- Nadal jako ERROR widać: znaleziska K1–K3 (`kontrole`), oceny ewaluacji agentów (`grade`) i wyczerpane pętle poprawek.
- **Werdykt przeglądu** to ocena śladu `verdict` o wartości `PASS` albo `FAIL`, z komentarzem „runda N”. Runda pochodzi z tytułu przebiegu Orca („run N”), a bez niego to kolejne wykonanie kroku w przebiegu.
- Z API: `GET /api/public/v3/scores?name=verdict` albo metryki z widokiem `scores-categorical`.
- Ślady wysłane przed wdrożeniem HOM-1005 mają stare poziomy i nie mają ocen.

### Oceny zadań i dashboard „Agenci — homelab”

([HOM-1537](https://linear.app/pawel-linkshell-homelab/issue/HOM-1537))

**Oceny** liczy kod (`.ai/platform/engine/langfuse/kod/langfuse-oceny`, bez modelu językowego), tym samym zadaniem co import, co 10 minut. Jedno zadanie HOM to jeden ślad `HOM-xx` w środowisku `zadania`, bez tokenów i kosztu. Obejmują zadania, których pierwszy PR ma najwyżej 30 dni.

| Ocena | Co znaczy |
| --- | --- |
| `pr_scalony` | któryś PR zadania jest scalony |
| `rundy_recenzji` | liczba różnych commitów (head) z `VERDICT: fail` w przeglądach Orca (`pr-review`, `pr-review-b`), zsumowana po wszystkich PR zadania |
| `ci_pierwsze_zielone` | pierwsze zakończone „Sprawdzenia PR” pierwszego PR przeszły za pierwszą próbą |
| `koszt_zadania_usd` | `usd` zadania z `tasks-all.json` skryptu `task-cost`: pełna historia od 1 listopada 2026 (szacunek po cenniku API) |

- PR należy do jednego zadania: gdy ma kilka `Closes`, decyduje nazwa gałęzi (`hom-NNNN`), inaczej pierwszy `Closes`.
- Brak danych to brak oceny, nie zero: na przykład zadanie bez przeglądu w rejestrze Orca nie ma `rundy_recenzji`, a zadanie spoza `tasks-all.json` nie dostaje kosztu.
- Raz wysłany `koszt_zadania_usd` zostaje z ostatnią wartością, także gdy zadanie później wypadnie z `tasks-all.json` (np. HOM-1539 z oceną 0, stan 14.12.2026; [HOM-1565](https://linear.app/pawel-linkshell-homelab/issue/HOM-1565)). Klucze API z CT 103 nie mogą usuwać ocen (403), a wysłanie zera udawałoby znany koszt. Aktualny koszt sprawdzaj w `tasks-all.json`: brak wpisu to koszt nieznany.
- `rundy_recenzji` to nie to samo co `review_rounds` w `tasks.json`: tam liczone są wszystkie przebiegi `pr-review`, tu tylko commity z FAIL (tak jak rundy merge-guard).
- Ponowne wysłanie nadpisuje ocenę (stały identyfikator i data pierwszego PR). Stan: `~/.local/state/homelab/langfuse-oceny.json`.
- Podgląd bez wysyłania: `.ai/platform/engine/langfuse/kod/langfuse-oceny --proba` w CT 103. Z API: `GET /api/public/v3/scores?name=rundy_recenzji`.

**Dashboard „Agenci — homelab”** jest opisany w `.ai/platform/engine/langfuse/kod/langfuse-dashboard.json`: koszt w czasie, wg modelu i wg typu tokenów, narzędzia (liczba, w czasie, czas p95), werdykty przeglądów, oceny zadań i najdroższe ślady. Sumy kosztu pomijają środowisko `orca`, bo te same tokeny przychodzą też z `ct104`.

- Po zmianie definicji, w CT 103: `.ai/platform/engine/langfuse/kod/langfuse-dashboard`. Aktualizuje widgety po nazwie, nie usuwa kafli dodanych ręcznie.
- Kontrola, że żaden widget nie jest pusty przez ostatnie 30 dni: `.ai/platform/engine/langfuse/kod/langfuse-dashboard --sprawdz`.
- API dashboardów Langfuse ma status „unstable”: po aktualizacji Langfuse może wymagać poprawki skryptu.

**Widgety gotowych dashboardów Langfuse, których nie da się wypełnić:**

| Widget | Dlaczego jest pusty albo mylący |
| --- | --- |
| Total Tool Calls, Top 20 Called Tools, narzędzia w czasie | Liczą wywołania zapisane w wyjściu odpowiedzi modelu. My wysyłamy każde narzędzie jako osobną obserwację `tool`, więc miara `toolCalls` jest pusta. Zastępują je widgety „Narzędzia” z naszego dashboardu. |
| Time To First Token, Avg Output Tokens/s | Zapisy sesji Claude Code nie mają czasu pierwszego tokenu (`completionStartTime`), a początek i koniec odpowiedzi często są tą samą chwilą. |
| Max Latency by User Id | Mierzy długość całego śladu, czyli całej sesji, a nie czas odpowiedzi. |
| Evaluators | Ocena przez model (LLM-as-a-judge) wymaga płatnego klucza API. Poza zakresem. |

### Nazwy modeli i źródła

([HOM-1007](https://linear.app/pawel-linkshell-homelab/issue/HOM-1007))

- **Model ma jedną nazwę:** pełny identyfikator, jak w sesjach Claude Code. Krótkie nazwy z przebiegów Orca i usług (`opus`, `sonnet`, `haiku`, `anthropic/…`) są zamieniane przy imporcie, np. `opus` na `claude-opus-5-6`.
- **Źródło** (`ct103`, `laptop`, `wsl`, `orca`, `ct101`, `ct104`, `lenovo-pve-bramka`, `zadania`, `testy`) jest na każdej obserwacji jako użytkownik (**Users**) i jako środowisko (**Environment**). Oceny `verdict` tych pól nie mają.
- **Codex ma „koszt: nieznany”:** Codex nie zapisuje kosztu w pieniądzach. Sesje z laptopa mają `koszt: nieznany`, model i tokeny; kwotę przy odpowiedzi dolicza sam Langfuse po cenniku API, jeśli zna model. To szacunek, nie wydatek. Sesje Codex z CT 104 nie mają żadnej kwoty: ich liczniki tokenów mają przedrostek `codex_` (`codex_input`, `codex_output`…), którego cennik Langfuse nie zna. Krok przebiegu Orca albo wywołanie usługi bez znanego kosztu trafia do Langfuse bez kwoty, z metadanymi `koszt: nieznany` (tokeny są, gdy je zapisano). To nie znaczy, że był darmowy.
- **Dawne środowisko `default`:** importery przed HOM-1007 nie ustawiały środowiska, więc ślady z 8.11–5.12.2026 trafiały do `default`, z pustym użytkownikiem (na wykresach „Unknown”) i krótkimi nazwami modeli. To 104 860 obserwacji w 2109 śladach, 2630,98 USD. HOM-1535 wysłał je ponownie z tymi samymi id do prawdziwych źródeł (`ct103`, `laptop`, `wsl`, `orca`, `ct101`, `testy`), z pełnymi nazwami modeli i kosztem wg typu. 67 obserwacji bramki z `pve` przeszło do `lenovo-pve-bramka`. Stare kopie w `default` i `pve` usuwa właściciel w ClickHouse, bo środowisko jest częścią klucza i klucze API nie mogą usuwać (HOM-1550). Do tego czasu sumy kosztu w całym projekcie liczą te obserwacje dwa razy; filtr Environment bez `default` i `pve` daje poprawną sumę.
- **Co zostaje w `default`:** oceny, których usuwanie nie obejmuje: `jev_risk` (10 422), `verdict` (1064) i `proba-hom-1005` (1). Nie mają kosztu, więc nie zmieniają wykresów kosztu ani użytkowników; widać je tylko w widokach ocen jako środowisko `default`.

#### Źródła: maszyna i rodzaj danych

([HOM-1535](https://linear.app/pawel-linkshell-homelab/issue/HOM-1535)) Użytkownik (**Users**) i środowisko (**Environment**) mają tę samą wartość.

| Użytkownik / środowisko | Maszyna | Rodzaj danych |
|---|---|---|
| `ct103` | CT 103 (Lenovo) | sesje Claude Code agentów CT 103 |
| `ct104` | CT 104 (Lenovo) | sesje Claude Code w CT 104, w tym kroki agentów Orca, sesje Codex (z katalogu Codex tylko pliki sesji) i decyzje bramki Jev |
| `orca` | CT 104 (Lenovo) | przebiegi Orca: kroki, model, tokeny, koszt kroku; także dawne przebiegi sprzed Orca (do HOM-1325), przeniesione z osobnego środowiska w HOM-1664 (299 obserwacji, 61,20 USD) |
| `ct101` | CT 101 (Lenovo) | wywołania `claude -p` w usługach (Paperless, poczta, pytania) |
| `laptop` | laptop Windows | sesje Claude Code i Codex z laptopa |
| `wsl` | laptop, WSL Debian | sesje Claude Code z WSL |
| `lenovo-pve-bramka` | host Proxmox Lenovo (`pve`) | decyzje bramki `claude-gate`, bez poleceń i bez kosztu; do HOM-1535 środowisko `pve` |
| `zadania` | CT 103 (Lenovo) | ślady zadań HOM z `langfuse-oceny`: tylko oceny, bez tokenów i kosztu (HOM-1537) |
| `testy` | różne, próby ręczne | dawne ślady testowe usług `hom520-test` i `proba-hom-1005` (5 obserwacji, 0,53 USD), przeniesione z `default`; nowe tu nie trafiają |

ASUS niczego nie wysyła do Langfuse.

#### Koszt: dwa razy ten sam krok Orca

Krok agenta Orca to zwykła sesja Claude Code w CT 104. Jego koszt jest więc zarówno w środowisku `orca` (koszt kroku z rejestru Orca), jak i w `ct104` (ta sama sesja z transkrypcji). **Suma wszystkich środowisk liczy ten koszt dwa razy.** Całkowity koszt agentów to suma bez `orca`. Środowisko `orca` służy do oglądania kosztu przebiegów i workflow, nie do sumowania.

#### Koszt wg typu tokenów

Każda odpowiedź modelu ma koszt osobno dla `input`, `output`, `cache_read_input_tokens` i `cache_creation_input_tokens` (u doradcy z przedrostkiem `advisor_`) oraz `total`, liczony po cenniku `task-cost`. Kroki Orca zapisują tylko łączny koszt: wejście, wyjście i odczyt cache są liczone po cenniku, a reszta kwoty to zapis do cache. Widget „Koszt wg typu tokenów” na dashboardzie „Agenci — homelab” pokazuje też słupek `total` (API Langfuse nie pozwala go odfiltrować). Starsze obserwacje mają tylko `total`, więc słupki typów nie sumują się do niego.

Rozmiar kontekstu odpowiedzi czytaj z metadanych generacji `context_tokens` (ostatnia iteracja `message`), a nie z sumy `input + cache_read + cache_creation` z `usage_details`: w turze z doradcą ta suma jest około dwa razy za duża ([HOM-1536](https://linear.app/pawel-linkshell-homelab/issue/HOM-1536)). Pole mają tylko generacje z transkrypcji Claude wysłane po tej zmianie.

#### Tokeny wg typu: wejście, ciepły i zimny cache, wyjście

Tokeny wejściowe każdej odpowiedzi są w `usage_details` w trzech kluczach: `input` (zwykłe wejście, bez cache), `cache_read_input_tokens` (odczyt z cache, czyli ciepły cache, ok. 0,05× ceny wejścia na Opus i Sonnet 5.5) i `cache_creation_input_tokens` (zapis do cache, czyli zimny cache, 1,25× przy TTL 5 min albo 2× przy TTL 1 h). Wyjście (`output`) nie ma podziału na cache. Widgety „Tokeny wg typu” i „Tokeny wg typu w czasie” na dashboardzie „Agenci — homelab” pokazują te liczby (ze słupkiem `total`, jak przy koszcie). Udział ciepłego cache wg źródła widać na wykresach „Tokeny wg typu w czasie: laptop / ct104 / ct103”: API metryk nie pozwala filtrować po typie tokenów, więc zamiast ilorazu jest osobny wykres na źródło.

Od [HOM-1604](https://linear.app/pawel-linkshell-homelab/issue/HOM-1604) generacje z transkrypcji Claude mają też w metadanych `cache_write_5m` i `cache_write_1h`: ile tokenów zapisu poszło z TTL 5 min, a ile z 1 h. Linia bez tego podziału liczy się w całości jako 1 h, tak jak w cenniku `task-cost`. Ten podział jest w metadanych, a nie w `usage_details`, bo Langfuse dodaje każdy klucz `usage_details` do sumy tokenów. Kroki Orca nie mają podziału 5 min / 1 h, a źródła `uslugi` mają tylko sumę tokenów.

#### Utracony cache i amortyzacja zapisu

([HOM-1611](https://linear.app/pawel-linkshell-homelab/issue/HOM-1611))

Od drugiej odpowiedzi w sesji importer dopisuje do metadanych generacji:

- `cache_lost`: kontekst poprzedniej odpowiedzi (`context_tokens`) minus odczyt z cache w tej odpowiedzi, nie mniej niż 0;
- `cache_event`: przyczyna straty, pusta przy stracie do 10 tys. tokenów. Sprawdzane w tej kolejności: `cold_resume` (przerwa ponad 60 min), `model_switch` (inny model), `compaction` (kontekst o ponad połowę mniejszy), `prefix_change` (pozostałe).

Niepuste `cache_event` trafia też do pola `version` obserwacji, bo API metryk nie pozwala grupować po metadanych.

| Widget na „Agenci — homelab” | Co pokazuje |
|---|---|
| Amortyzacja zapisu cache | Sumy odczytu i zapisu cache wg źródła (`laptop`, `ct104`, `ct103`). Poniżej ok. 1,1 (odczyt / zapis) zapis z TTL 1 h się nie zwraca. API metryk nie liczy ilorazu, liczy go raport. |
| Koszt wg źródła i typu tokenów | USD po cenniku API, bez środowiska `orca`. |
| Utracony cache: generacje wg `cache_event` w czasie | Liczba zdarzeń każdego typu. |

**Raport**, w CT 103: `.ai/platform/engine/langfuse/kod/langfuse-cache-raport --dni 7`. Dla `laptop`, `ct104` i `ct103` wypisuje liczbę i dopłatę (USD) zdarzeń każdego typu, `cold_resume` wg kontekstu przed przerwą, amortyzację zapisu i medianę stałego prefiksu (`context_tokens` pierwszej odpowiedzi sesji). Dopłata to utracone tokeny (nie więcej niż zapisane w tej odpowiedzi) razy różnica ceny zapisu 1 h i odczytu.

Ograniczenia:

- Tylko generacje z transkrypcji Claude: bez kroków Orca, Codexa i `uslugi` (te mają tylko sumy).
- Starych śladów nie wysyłamy ponownie. Raport sam ocenia starsze generacje, które mają `context_tokens`, ale tylko w głównym wątku; pozostałe podaje jako „nie oceniane”.
- Każdy subagent to osobny wątek w obrębie sesji (metadane `agent_id`).
- Importer pamięta poprzednią odpowiedź przez 30 dni; raport czyta 2 dni przed okresem, więc sesja po dłuższej przerwie liczy się w nim jako nowa.
- Raport pomija źródło `wsl`.
- USD to cena API, przy subskrypcji nie jest wydatkiem.

### Prywatność

Ślady zawierają treść rozmów agentów, w tym fragmenty plików i wyników poleceń. Dlatego Langfuse działa tylko w LAN, bez telemetrii i z wyłączoną rejestracją kont. Dane leżą na dysku CT 110 i trafiają do nocnej kopii `vzdump`.

### Utrzymanie

- **Kopia:** cały CT 110 w nocnym `vzdump` (`all=1`).
- **Dysk** ([HOM-1006](https://linear.app/pawel-linkshell-homelab/issue/HOM-1006)): logi samego ClickHouse są ograniczone (`.ai/modules/langfuse/kod/clickhouse/system-logs.xml`: część wyłączona, reszta 7 dni). Śladów nic nie usuwa. Alarm Gatus od 70 %; jednorazowe zwalnianie miejsca opisuje [rozdział „Dysk i logi ClickHouse”](#dysk-i-logi-clickhouse).
- **Aktualizacje:** system CT przez `unattended-upgrades`; obrazy przez Renovate (`.ai/modules/langfuse/kod/docker-compose.yml`), wdrożenie `ssh pve-op app-deploy langfuse`.


## Langfuse: skąd są dane pracy agentów

Jak korzystać z Langfuse (adres, wyszukiwanie, oceny i dashboard, koszt, prywatność, utrzymanie): [README modułu langfuse](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/langfuse/kod/README.md#langfuse-agenci). Ta strona opisuje, skąd Langfuse dostaje dane: importery i klucze źródeł.

### Skąd są dane

- **Sesje CT 103:** `.ai/platform/engine/langfuse/kod/langfuse-import` co 10 min (timer `ct103-langfuse.timer`, zadanie `ct103-zadanie@langfuse`) czyta nowe linie transkrypcji `~/.claude/projects/**/*.jsonl` i wysyła je do Langfuse. Tagi: `HOM-xx` (z gałęzi, katalogu worktree albo logu `handoff`), domena, `ct103`. Teksty są skracane do 4000 znaków na pole.
- Przy pierwszym uruchomieniu importowane są pliki zmienione w ostatnich 7 dniach (`--dni`).
- Wysyłka idzie przez OTLP (`/api/public/otel/v1/traces`, JSON). Langfuse 4 działa w trybie `events_only`, w którym stare API `/api/public/ingestion` przyjmuje już tylko oceny. Wywołanie narzędzia trafia do Langfuse dopiero razem z wynikiem. Wywołania bez wyniku czekają w pliku stanu, a po 2 dniach idą bez wyniku z poziomem **WARNING**.
- Dlaczego import, a nie OpenTelemetry: Claude Code eksportuje przez OpenTelemetry metryki i zdarzenia (logi), ale nie ślady. Langfuse przyjmuje przez OTLP tylko ślady. Import transkrypcji sam buduje ślady i wysyła je przez OTLP. Transkrypcje mają wszystko (treść, narzędzia, wyniki, tokeny) i nie wymagają zmian w ustawieniach sesji.
- **Przebiegi Orca (CT 104)** ([HOM-976](https://linear.app/pawel-linkshell-homelab/issue/HOM-976)): `.ai/platform/engine/langfuse/kod/langfuse-zrodla` w tym samym zadaniu co 10 min czyta rejestr przebiegów Orca (`.ai/platform/engine/orca/kod/rejestr.py`) i wysyła zakończone przebiegi (zrobione, nieudane, anulowane). Ślad ma zadanie jako wejście, a w środku kroki: krok agenta z modelem, tokenami (także cache) i kosztem, krok sprawdzający z wynikiem. Tagi `orca`, `ct104`, nazwa workflow i `HOM-xx`; wszystkie przeglądy jednego PR to sesja `orca:pr-<numer>`.
- **Sesje Claude Code na laptopie i w WSL** (HOM-976): ten sam `langfuse-import` działa na laptopie ze zmienną `LANGFUSE_ZRODLO=laptop` (Windows) albo `LANGFUSE_ZRODLO=wsl` (WSL Debian). Ślady mają wtedy tag `laptop` albo `wsl` zamiast `ct103`. Harmonogram co 10 min zakłada `.ai/platform/engine/langfuse/kod/langfuse-laptop instaluj laptop|wsl`: w Windows zadanie Harmonogramu `homelab-langfuse` (bez okna), w WSL timer użytkownika `homelab-langfuse.timer`. Każde uruchomienie najpierw aktualizuje kopię repo w `~/.local/share/homelab/langfuse-ro` (`git pull`), a log zapisuje w `~/.local/state/homelab/langfuse-laptop.log`. Laptop wysyła wprost do Langfuse w LAN. Python z harmonogramu musi mieć PyYAML, bo cennik czyta `task-cost`: w Windows `python -m pip install --user pyyaml` (ten Python, którego `pythonw.exe` uruchamia zadanie), w WSL `sudo apt install python3-yaml`. Bez niego import kończy się błędem w logu i nic nie wysyła. Wycofanie: wystarczy cofnąć zmianę w repo. Pierwsze uruchomienie, po którego `git pull` nie ma już `langfuse-laptop`, samo usuwa swoje zadanie albo timer. Ręcznie: `.ai/platform/engine/langfuse/kod/langfuse-laptop usun laptop|wsl`.
- **Sklonowane sesje** ([HOM-1957](https://linear.app/pawel-linkshell-homelab/issue/HOM-1957)): `claude --resume --fork-session` kopiuje do nowej transkrypcji wszystko od ostatniej kompakcji, z tymi samymi identyfikatorami wiadomości. Importer pamięta, która sesja pierwsza wysłała dany identyfikator (klucz `_ids` w pliku stanu, 30 dni), i kopii nie wysyła. Ślad klona zawiera więc tylko jego własne wiadomości. Wcześniejsze kopie z laptopa (9–20.12.2026, ok. 113 USD) zawyżają sumy na wykresach; `task-cost` liczy każdy identyfikator raz.
- **Usługi `claude -p` w CT 101** (Paperless, poczta, pytania): ten sam skrypt czyta przez `ssh docker` dzienniki kosztów `claude-koszty.jsonl` usług. Każde wywołanie to jeden ślad z modelem, liczbą tokenów i kosztem. Dziennik nie zapisuje pytania ani odpowiedzi, więc ślad ich nie ma; dodanie treści wymagałoby zmiany trzech usług.
- **Sesje Claude Code z CT 104** ([HOM-1433](https://linear.app/pawel-linkshell-homelab/issue/HOM-1433)): `langfuse-zrodla ct104` co 10 min łączy się z CT 103 przez ssh do CT 104 osobnym kluczem tylko do odczytu. W CT 104 ten klucz może uruchomić wyłącznie kopię czytnika `/usr/local/lib/langfuse-czytnik/langfuse-czytnik` (właściciel root, agenci nie mogą jej zmienić), która oddaje nowe pełne linie transkrypcji `~/.claude/projects/**/*.jsonl`, dziennik decyzji bramki Jev i pliki sesji Codex `~/.codex/sessions/**/*.jsonl`, i nic więcej. Z katalogu Codex czytane są tylko pliki sesji: `auth.json` i reszta katalogu, dowiązania prowadzące poza `sessions/` oraz `sessions/` będące dowiązaniem dostają odmowę. Na raz najwyżej 32 MiB, więc import starszej historii rozkłada się na kolejne uruchomienia. Ślady wyglądają jak sesje CT 103, ze środowiskiem i tagiem `ct104`. Kroki agentów Orca też są sesjami Claude Code w CT 104, więc ich koszt widać dwa razy: w środowisku `orca` i w `ct104`. Nie sumuj kosztu tych dwóch środowisk. Kopię czytnika instaluje właściciel z commita na `main` (`install -o root -g root -m 0755` ze `.ai/platform/engine/langfuse/kod/langfuse-czytnik`) i instaluje ją ponownie po każdej zmianie tego pliku; dopóki tego nie zrobi, CT 104 odpowiada starą wersją.
- **Decyzje bramki Jev z CT 104** ([HOM-1492](https://linear.app/pawel-linkshell-homelab/issue/HOM-1492)): `langfuse-zrodla jev` tym samym czytnikiem pobiera dziennik decyzji bramki Jev. Każda decyzja to krok `bramka` w śladzie sesji CT 104, której dotyczy: narzędzie, decyzja, warstwa, powód i czas. Odmowa ma poziom WARNING. Ocena ryzyka Jev trafia jako ocena `jev_risk` (liczba) przy kroku. Samo polecenie (`input`) i katalog roboczy nie są wysyłane, bo mogą zawierać sekrety. Klucz ten sam co dla sesji CT 104.
- **Decyzje bramki `claude-gate` z `pve`** ([HOM-1434](https://linear.app/pawel-linkshell-homelab/issue/HOM-1434)): `langfuse-zrodla pve_gate` co 10 min woła z CT 103 `ssh pve-op gate-decisions --since <czas>`. Ta operacja tylko czyta `/var/lib/claude-gate/decisions.jsonl` (i `.1`) i oddaje wiersze bez polecenia: czas, host, pas, tryb, decyzja, warstwa, ryzyko, powód, zadanie, snapshot, czas oceny i skrót wiersza. Log nie ma sesji, więc decyzje dnia trafiają do jednego śladu `pve-gate:<data>` w środowisku `lenovo-pve-bramka` (do HOM-1535: `pve`). Każda decyzja to krok `bramka`, zatrzymanie ma poziom WARNING, ryzyko Jev to ocena `pve_gate_risk`. W oknie backupu (01:55–04:47) `pve-op` odmawia i przebieg czeka na następny. Klucz: własny klucz CT 103 (`langfuse-ct103`).
- CT 104 i CT 101 niczego nie wysyłają: wszystko zbiera CT 103, więc zapora CT 104 nie potrzebuje reguły do Langfuse. Zapora CT 103 przepuszcza ssh do CT 104 (`192.168.51.16:22`).
- **Sesje Codex na laptopie** ([HOM-1435](https://linear.app/pawel-linkshell-homelab/issue/HOM-1435)): `.ai/platform/engine/langfuse/kod/langfuse-import --codex` (parser `langfuse_codex.py`) działa w tym samym zadaniu `homelab-langfuse`, po imporcie sesji Claude. Czyta tylko pliki sesji `~/.codex/sessions` (nigdy plików logowania). Ślady mają usługę `laptop-codex`, środowisko `laptop` i tagi `laptop`, `codex`, `HOM-xx`, a w środku polecenia, odpowiedzi z modelem i tokenami oraz wywołania narzędzi. Importer nie wysyła kosztu, ślad ma `koszt: nieznany` (o kwocie w Langfuse: punkt wyżej). Rozmowy Claude zaimportowane do Codex Desktop są pomijane, bo są już w Langfuse. Sesje zarchiwizowane w Codex (`.jsonl.zst`) nie są czytane.
- **Sesje Codex z CT 104** ([HOM-1591](https://linear.app/pawel-linkshell-homelab/issue/HOM-1591), decyzja właściciela z 14.12.2026): `langfuse-zrodla codex` pobiera je tym samym czytnikiem i kluczem co transkrypcje, tym samym parserem co sesje z laptopa. Ślady mają usługę `ct104-codex`, środowisko `ct104`, tagi `ct104`, `codex`, `HOM-xx` i `koszt: nieznany`, bez żadnej kwoty. Stan (offsety) jest osobno od transkrypcji Claude. Dopóki kopia czytnika w CT 104 jest starsza, źródło jest pomijane. Czy działa: w CT 103 `journalctl -u 'ct103-zadanie@langfuse'`, linie `langfuse-zrodla codex` (liczba sesji zamiast `skipped`), potem usługa `ct104-codex` w Langfuse ([HOM-1598](https://linear.app/pawel-linkshell-homelab/issue/HOM-1598)). Kroki Codexa w przebiegach Orca są też w środowisku `orca`. Sesje z laptopa nadal nie czytają katalogu Codex w CT 104 (hook HOM-1125).
- **Czego nie ma w Langfuse:** sesji Codex z WSL. Źródło bez pliku klucza jest pomijane po cichu: przez to przebiegi CT 104 i usługi CT 101 nie trafiały do Langfuse od 24 listopada do 4 grudnia 2026.

### Klucze

Projekt „Agenci” i para kluczy dla CT 103 powstają przy pierwszym starcie z `langfuse.env`. Klucz CT 103 leży w `~/.config/homelab/langfuse-ct103` (600). Każde źródło ma własny klucz (Settings → API Keys): przebiegi Orca `~/.config/homelab/langfuse-orca`, usługi CT 101 `~/.config/homelab/langfuse-ct101`, sesje CT 104 `~/.config/homelab/langfuse-ct104` (wszystkie w CT 103, 600; do tego klucz ssh `~/.ssh/id_ed25519_langfuse_ct104`), laptop `%USERPROFILE%\.config\homelab\langfuse-laptop`, WSL `~/.config/homelab/langfuse-wsl`. Bez pliku klucza dane źródło jest pomijane.
