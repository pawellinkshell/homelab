# Pytania i polecenia do Claude'a z asystenta głosowego (HOM-315, HOM-376)

Gdy Home Assistant nie zna polecenia, ogólne pytanie („ile trwa lot do Lizbony”, „co to jest kumkwat”) trafia do Claude'a z Twojej subskrypcji. Polecenia ze słownika („włącz światła w salonie”) dalej obsługuje HA lokalnie, bez Claude'a. Od HOM-376 Claude przejmuje też polecenia, których HA nie zna („przygaś trochę w pracowni”): wybiera narzędzie HA i argumenty, a **wykonuje je Home Assistant**. Claude nadal nie ma tokenu HA ani dostępu do urządzeń.

Zadanie: [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315). Asystent głosowy (Piper, Speech-to-Phrase) to osobny stos [`glos`](../../../../.ai/modules/glos/kod/README.md), ten stos go nie zmienia.

## Jak to działa

| Usługa | Adres | Co robi |
| --- | --- | --- |
| `claude` (kontener `pytania`) | `192.168.51.12:11434` | Udaje API Ollamy z jednym modelem `claude:latest`, więc HA używa wbudowanej integracji **Ollama** jako agenta rozmowy. Każde pytanie → `claude -p` bez narzędzi, model `haiku`, odpowiedź po polsku w 1–3 zdaniach, bez markdown (do czytania na głos). Gdy HA dołączy swoje narzędzia („Kontroluj Home Assistant”), Claude odpowiada JSON-em: wywołanie narzędzia (`message.tool_calls`) albo zwykły tekst |
| `whisper` | `192.168.51.12:10301` | Mowa na tekst: NVIDIA Parakeet TDT 0.6B v3 int8 (sherpa-onnx) w obrazie `rhasspy/wyoming-whisper`, polski. Rozpoznaje dowolną mowę w ok. 0,5–1 s ([HOM-505](https://linear.app/pawel-linkshell-homelab/issue/HOM-505): Whisper `medium-int8` potrzebował ok. 8 s). Gdy wynik nie jest alfabetem łacińskim, powtarza go Canary (niżej). Speech-to-Phrase z pilota rozumie tylko zdania z szablonów, więc swobodnego pytania nie zapisze |

- **Polecenia (HOM-376):** HA wysyła do Ollamy opis domu i listę narzędzi; Claude zwraca `tool_calls`, HA je wykonuje i odsyła wynik (rola `tool`), a Claude potwierdza jednym zdaniem. Dwa wywołania Claude'a, ale **jedna pozycja w liczniku** (potwierdzenie nie liczy się drugi raz, ale tylko gdy serwer sam wydał to wywołanie w ciągu ostatnich 5 minut; sfałszowane żądanie liczy się jak nowe polecenie). Claude nie wywołuje narzędzi spoza listy od HA. **Wieloetapowe polecenia (HOM-501):** po wyniku narzędzia Claude może wywołać następne, łącznie do 4 rund na polecenie. Tak działa np. „jeśli na balkonie jest zimno, zapal tam światło”: najpierw odczyt stanu, potem akcja. W ostatniej rundzie musi już odpowiedzieć. Całe polecenie liczy się w limicie raz, a do dziennika przejęć trafia jeden wiersz ze wszystkimi wywołaniami. Gdy narzędzie nie znajdzie urządzenia, Claude odczytuje prawdziwe nazwy i próbuje jeszcze raz. Wynik narzędzia trafia do Claude'a w całości, do 60 000 znaków (HOM-500). Wcześniej limit wynosił 2000 znaków, więc przy pytaniu „jakie urządzenia są wyłączone” Claude widział tylko kilka pierwszych urządzeń. Serwer usuwa z wyniku aliasy obszarów i zostawia tylko pierwszą nazwę. **Barwa światła (HOM-1262):** czujnik „Barwa <pokój>” odświeża się nawet kilka sekund po zmianie (08.12: do 7 s). Dlatego odczyt wydany w jednej paczce ze zmianą barwy serwer przesuwa do następnej rundy, a przed odczytem po zmianie barwy czeka 5 s; gdy czujnik nadal pokazuje starą wartość, Claude czyta go jeszcze raz. **Włączenie światła ([HOM-1589](https://linear.app/pawel-linkshell-homelab/issue/HOM-1589)):** lampy Hue za przekaźnikiem dołączają ok. 5–6 s po włączeniu, więc po włączeniu lampy serwer tak samo przesuwa odczyt z tej samej paczki do następnej rundy i przed pierwszym odczytem czeka 5 s. Lampę rozpoznaje po domenie `light` w poleceniu albo po encji `light.` w wyniku od HA, bo Claude włącza też po samej nazwie (tak nie przeszła próba głosowa 14.12). **Odczyt lampy ([HOM-1464](https://linear.app/pawel-linkshell-homelab/issue/HOM-1464)):** po zmianie barwy serwer poszerza odczyt samej lampy na cały obszar, żeby objął czujnik „Barwa <pokój>”.
- **Dziennik przejęć:** po wyniku narzędzia serwer dopisuje wiersz do `stan/przejecia.jsonl`: czas, tekst polecenia, narzędzia z argumentami i skrócony wynik. Zwykłe pytania (bez wywołania narzędzia) nie trafiają do dziennika. Z dziennika co tydzień korzysta uzupełnianie słownika ([HOM-378](https://linear.app/pawel-linkshell-homelab/issue/HOM-378), `.ai/modules/glos/kod/przejecia.py`, opis w [README głosu](../../../../.ai/modules/glos/kod/README.md)).
- Do Claude'a idzie tylko ostatnie pytanie i do 6 wcześniejszych wypowiedzi z tej samej rozmowy. Własny opis HA (prompt systemowy) jest pomijany.
- **Limit:** domyślnie 30 pytań **lub poleceń** do Claude'a na dobę (`PYTANIA_LIMIT` w `.env`). 31. pytanie dostaje odpowiedź „Dzienny limit pytań wyczerpany. Spróbuj jutro.” bez wywołania Claude'a. Licznik jest w `stan/licznik.json`, zeruje się o północy (czas polski). Każde pytanie i polecenie zostawia w logu wiersz `pytanie n/30`.
- Gdy Claude nie odpowie w 40 s albo zwróci błąd (limit subskrypcji, zły token), asystent mówi krótko, że nie może teraz odpowiedzieć.
- Bez tokenu kontener działa, a każde pytanie dostaje odpowiedź o błędzie.

## Pliki w CT 101 (`/opt/pytania`)

| Ścieżka | Skąd | Uwagi |
| --- | --- | --- |
| `docker-compose.yml`, `Dockerfile`, `serwer.py` | repozytorium, `ssh pve-op app-deploy pytania` | zmiana `serwer.py` restartuje kontener `pytania` |
| `claude_koszty.py` | repozytorium, `ssh pve-op app-deploy pytania` | jedyna definicja `zapisz_uzycie` (dziennik kosztów, HOM-630); inne stosy mają jej bajtowe kopie; ich listę trzyma i zgodności pilnuje `COPIES` w `.ai/platform/engine/checks/kod/check_manifests.py` (po zmianie skopiuj plik na pozostałe ścieżki z tej listy, HOM-2121) |
| `stt.py` | repozytorium, `ssh pve-op app-deploy pytania` | start usługi `whisper`: Parakeet, a przy cyrylicy Canary (HOM-1962) |
| `sekrety/claude` | token z `claude setup-token` (`sk-ant-oat01-…`), sejf `Agenci`, wpis „Token Claude — pytania” | `0600`, uid 1000; z sejfu przenosi go zadanie `tokeny-claude` w CT 103, do 30 min (HOM-1964) |
| `stan/licznik.json` | serwer | licznik dzienny |
| `stan/przejecia.jsonl` | serwer | dziennik przejęć poleceń (HOM-376): polecenie, narzędzia, argumenty, wynik |
| `stan/claude-koszty.jsonl` | serwer | linia na wywołanie: czas, model, tokeny (suma i `tokens_by_model`: surowe, na model i rodzaj), `total_cost_usd` (`null`, gdy Claude Code nie podał kosztu, HOM-2010; kafelek „Claude: limity”, HOM-348) |
| `/opt/pub/pytania/summary.json` (poza `/opt/pytania`) | serwer, co minutę | publikowane podsumowanie ([HOM-1996](https://linear.app/pawel-linkshell-homelab/issue/HOM-1996)) dla kafelka „Stan modułów”: wynik i czas ostatniego wywołania Claude'a, licznik dnia; **nigdy treść pytań, poleceń, odpowiedzi ani błędów**. Katalog zakłada się raz: [DEPLOY.md](../deploy/DEPLOY.md) |
| `whisper-data/` | Whisper | modele Parakeet i Canary (ok. 1,7 GB) pobierają się same przy pierwszym starcie |
| `.env` (opcjonalnie) | ręcznie | `PYTANIA_LIMIT`, `PYTANIA_MODEL`, `WHISPER_MODEL` (domyślnie `sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8`; tylko modele sherpa), `WHISPER_WATKI` (4) |

Pierwsze uruchomienie (agent w CT 103, przez `ssh docker`): `mkdir -p /opt/pytania/sekrety /opt/pytania/stan /opt/pytania/whisper-data`, `chmod 700 /opt/pytania/sekrety`, `mkdir -m 755 /opt/pub/pytania` (bez niego kontener `pytania` nie wystartuje), potem `ssh pve-op app-deploy pytania` (kopiuje pliki, buduje obraz `claude` i uruchamia stos).

## Ustawienia w Home Assistancie

1. *Ustawienia → Urządzenia i usługi → Dodaj integrację → Wyoming Protocol*: host `192.168.51.12`, port `10301` (w HA nazywa się „faster-whisper”, choć działa na nim Parakeet).
2. *Dodaj integrację → Ollama*: adres `http://192.168.51.12:11434`, model `claude:latest`. W opcjach agenta: „Kontroluj Home Assistant” = **Assist** (HOM-376: Claude steruje przez narzędzia HA).
3. *Ustawienia → Asystenci głosowi → Dodaj asystenta* „Polski (Claude)”: język polski, agent rozmowy = Ollama `claude`, włączone „Preferuj obsługę poleceń lokalnie”, zamiana mowy na tekst = **faster-whisper** (rozpozna dowolne zdanie; Speech-to-Phrase nie zapisze nieznanego), zamiana tekstu na mowę = Piper (polski głos). Potok „Polski (lokalnie)” z pilota zostaje bez zmian.
4. W aplikacji HA na iPhonie wybierz w Assist asystenta „Polski (Claude)”.

## Kafelek

Stan jest na wspólnym kafelku „Stan modułów” ([HOM-1996](https://linear.app/pawel-linkshell-homelab/issue/HOM-1996)); kafelek „Pytania do Claude'a” zostaje samym linkiem z monitorem strony. Kontener `pytania` co minutę zapisuje `/opt/pub/pytania/summary.json`, a `metryki-stan` go ocenia:

| Znak | Znaczenie |
| --- | --- |
| ✅ | serwer działa i ma token |
| ⚠️ | plik ma ponad 10 minut |
| ❌ | brak tokenu Claude, brak pliku albo plik starszy niż 30 minut, np. gdy kontener nie działa |

Wiersz „Ostatnie wywołanie” mówi, czy i kiedy Claude odpowiedział („OK”, „⚠️ przekroczony czas”, „⚠️ błąd”; po restarcie „bez pytań od startu serwera”), a „Limit na dziś” podaje licznik. Nieudane wywołanie ani wyczerpany limit nie zmieniają znaku modułu. Przyczyna błędu jest tylko w logu kontenera.

## Sprawdzenie

- Agent w CT 103: `python3 .ai/platform/services/smoke/kod/smoke.py pytania` (lista modeli przez bramkę `/zdrowie/pytania` i opis Whispera; nie zadaje pytania, więc nie zużywa limitu). Port `11434` jest dla agentów zamknięty zaporą, a port Whispera `10301` otwiera tylko [zapora CT 103](../../../../.ai/platform/engine/zapora-agentow/kod/103.fw): z CT 104 test Whispera daje ❌ `Connection refused`, co nie świadczy o awarii.
- Testy rozpoznawania mowy: `python3 test_stt.py`.
- Testy: `python3 -m unittest test_serwer` w tym katalogu działają też na Windows (atrapa `claude` dostaje launcher `.cmd`, HOM-1778).
- Pytanie „co to jest kumkwat” w Assist → odpowiedź po polsku czytana przez Piper; „włącz światła w salonie” → wykonuje HA, licznik się nie zmienia.
- Log (z CT 103): `ssh docker 'docker logs pytania 2>&1 | grep pytanie'` (numer pytania, długość, błąd albo limit; bez treści pytań). `ssh pve-op logs` czyta tylko jednostki systemd, nie logi kontenerów.

## Kopia i aktualizacje

- **Kopia:** CT 101 jest w nocnym `vzdump` (`all=1`), razem z `/opt/pytania`. Token jest też w sejfie; model mowy na tekst i licznik odtwarzają się same.
- **Obraz `homelab/pytania:local`:** obraz bazowy Pythona (tylko 3.13.x) i wersję Claude Code (`ARG CLAUDE_CODE_VERSION`) podbija Renovate. Po merge'u PR-a Renovate `renowacja` tylko to komentuje, bez wdrożenia: agent uruchamia `ssh pve-op app-deploy pytania`, a ten sam buduje obraz (klucz `build` w `manifest.json`). Claude Code w kontenerze sam się nie aktualizuje (`DISABLE_AUTOUPDATER`). Wersję 2.1.337 podbito w [HOM-1091](https://linear.app/pawel-linkshell-homelab/issue/HOM-1091); poprzedni działający obraz to 2.1.325 z 18.11 ([HOM-1093](https://linear.app/pawel-linkshell-homelab/issue/HOM-1093)). Który obraz działa (z CT 103, patrz „Z którego hosta”): `ssh docker 'docker inspect -f {{.Image}} pytania; docker exec pytania claude --version'` (ID obrazu działającego kontenera; tag `:local` po przebudowie bez `up -d` może już wskazywać inny obraz).
- **Wycofanie obrazu `claude`:** do 24 h po wdrożeniu `ssh pve-op app-rollback pytania` przywraca poprzednie pliki i przebudowuje obraz z poprzedniego `Dockerfile` (odmawia, gdy wdrożone pliki potem się zmieniły). Później: PR z `git revert` zmiany w `Dockerfile` (klucz `build` w [`manifest.json`](manifest.json) zostaje), potem `ssh pve-op app-deploy pytania`. Przed pierwszym budowaniem `Dockerfile` w CT 101 odpowiadał działającemu obrazowi (HOM-1093), więc wycofanie tego budowania (HOM-1091) zbuduje znów 2.1.325. Samo włączenie klucza `build` niczego nie buduje. Budowanie przy wycofaniu to nowy build (potrzebuje sieci), nie poprzedni obraz, i może się nie udać („previous files restored, then failed: …”; drugi raz `app-rollback` odmawia). Dlatego przed `app-deploy`, który przebudowuje, zachowaj obraz: `ssh docker 'docker tag "$(docker inspect -f {{.Image}} pytania)" homelab/pytania:pre-deploy'` (taguje obraz działającego kontenera). Powrót do niego: `ssh docker 'docker tag homelab/pytania:pre-deploy homelab/pytania:local && cd /opt/pytania && docker compose up -d --no-build claude'`, potem `python3 .ai/platform/services/smoke/kod/smoke.py pytania`. Obraz 2.1.325 sprzed HOM-1079 ma w CT 101 także tag `homelab/pytania:pre-hom-1079`.
- **Z którego hosta:** polecenia `ssh docker '…'` (ID obrazu, wersja Claude Code, tag `pre-deploy`, powrót do niego) i `smoke.py pytania` uruchamiaj w sesji w CT 103. CT 104 nie ma aliasu `docker`, a jego [zapora](../../../../.ai/platform/engine/zapora-agentow/kod/104.fw) nie wpuszcza na SSH do CT 101; ma tylko `ssh pve-op`: `diag 101 docker` (czy kontener działa i jest `healthy`, bez ID obrazu), `app-deploy pytania` i `app-rollback pytania`, bez operacji tagowania. Sesja w CT 104 przed przebudową przekazuje więc tag do CT 103. [HOM-1066](https://linear.app/pawel-linkshell-homelab/issue/HOM-1066) planuje odciąć `ssh docker` z CT 103: przedtem te polecenia potrzebują zamiennika.
- **Cyrylica zamiast polskiego ([HOM-1962](https://linear.app/pawel-linkshell-homelab/issue/HOM-1962)):** Parakeet sam zgaduje język, a obraz przyjmuje `--language pl`, ale nie przekazuje go modelowi. Krótkie polecenie wychodziło więc czasem cyrylicą („Влоч гнястко экспрес”). `stt.py` sprawdza wynik i przy literach spoza alfabetu łacińskiego rozpoznaje to samo nagranie drugi raz modelem Canary 1B v2, któremu język podaje się wprost. Pomiar z 25.12: z 216 nagrań (w tym głosy rosyjskie i ukraiński czytające po polsku) cyrylicą wychodziło 38, po zmianie 0. Powtórka trwa razem ok. 1 s. Alfabet jest wtedy polski, ale przy bardzo niewyraźnej mowie słowa mogą być nadal złe.
- **Ucięte pierwsze słowo (HOM-1962):** od obrazu 3.12.0 (sherpa-onnx 2) Parakeet gubi początek słowa, od którego zaczyna się nagranie („Jaka” → „Ja”, „Włącz” → „Łącz”). `stt.py` dodaje więc 0,2 s ciszy na początku. Błędne słowa w zestawie HOM-506: krótkie 11,5 → 9,6%, długie 5,5 → 3,1%; lepiej wypadły też trzy inne polskie głosy. 0,5 s ciszy było gorsze niż 0,2 s.
- **Dlaczego Canary nie zastępuje Parakeeta:** ciszę zapisuje jako „Tak.”, co mogłoby potwierdzić pytanie Claude'a, i jest ok. 1,5 raza wolniejszy. Sprawdzone i odrzucone: blokada liter spoza alfabetu łacińskiego w Parakeecie (puste albo przypadkowe wyniki) oraz Fluid Speech Pro (dalej cyrylica).
- **Po nowej wersji obrazu:** `stt.py` korzysta z klas wewnętrznych obrazu `wyoming-whisper`. Gdy znikną, usługa nie wstanie i smoke będzie czerwony. Gdy zmieni się tylko miejsce, z którego obraz bierze klasę Parakeeta, usługa ruszy bez powtórki, a smoke tego nie pokaże: w logu startu musi być `Fallback model loaded`. Sprawdź wtedy też, czy 0,2 s ciszy nadal pomaga.
- **Whisper:** obraz w `docker-compose.yml` podbija Renovate (poprawki i wersje pomocnicze łączy sam, renowacja wdraża i sprawdza smoke), WUD pokazuje nowe wersje.
- **System CT 101:** `unattended-upgrades`.

## Bezpieczeństwo

- Claude działa bez własnych narzędzi, bez ustawień i serwerów MCP, bez zapisu sesji (`--tools ""`, `--setting-sources ""`, `--strict-mcp-config`, `--no-session-persistence`). Proces `claude` dostaje tylko token subskrypcji; pytanie idzie przez stdin.
- Kontener: tylko do odczytu, bez uprawnień (`cap_drop: ALL`), uid 1000, bez tokenu HA.
- Porty tylko w LAN, bez hasła (HA nie umie podać hasła do Ollamy). Serwer sam niczego nie steruje (tylko zwraca `tool_calls`), a narzędzia wykonuje wyłącznie HA, więc osoba w sieci domowej może najwyżej zużyć dzienny limit 30 pytań i poleceń.

## Zestaw testowy złożonych pytań (HOM-501)

`zestaw.json` zawiera symulowany dom i 20 złożonych pytań: warunki, kilka kroków, pytania nawiązujące do wcześniejszej rozmowy. `zestaw.py` odtwarza je przez prawdziwego Claude'a z lokalnego logowania, np. w CT 103. Nie łączy się z HA i nie zużywa dziennego limitu w CT 101, ale każde pytanie to 1–5 wywołań Claude'a z subskrypcji.

```bash
python3 .ai/modules/pytania/kod/zestaw.py                # wszystkie przypadki, model haiku
python3 .ai/modules/pytania/kod/zestaw.py --tylko 5,6 --model sonnet
```

Własne przykłady dopisuj do listy `przypadki`. Każdy przypadek ma pole `pytanie` oraz oczekiwany `stan` encji i/lub słowa, które odpowiedź musi zawierać (`zawiera`; alternatywy rozdzielaj `|`).
