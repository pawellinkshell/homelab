# Przekazanie pracy do nowej sesji agenta

Agent Claude Code w CT 103 sam czyści kontekst. Po skończonym etapie zapisuje checkpoint i uruchamia nową sesję, która kontynuuje pracę. Nie trzeba już wpisywać `/clear` ani „Kontynuuj” ([HOM-85](https://linear.app/pawel-linkshell-homelab/issue/HOM-85)).

## Jak to działa

1. Agent kończy etap: PR z zielonym CI albo wdrożenie sprawdzone na hoście.
2. Zapisuje checkpoint: komentarz w zadaniu Linear (co zrobione, co zostało, gałąź), pamięć agenta, wypchnięta gałąź.
3. Uruchamia [`.ai/platform/engine/handoff/kod/handoff`](../../engine/handoff/kod/handoff) `--issue HOM-xx --domain <rodzaj>`. Skrypt startuje w tle nową sesję (`claude --bg --remote-control --name "HOM-xx · rodzaj · #n" --permission-mode auto`) z krótkim poleceniem.
4. Nowa sesja jest widoczna w aplikacji Claude i na claude.ai/code pod nazwą `HOM-xx · rodzaj · #n`. Zaczyna z czystym kontekstem: CLAUDE.md, pamięć, Linear, git.
5. Stara sesja wysyła jedną wiadomość z linkiem do nowej, a potem sama się archiwizuje (patrz „Sprzątanie sesji”).

Opcja `--model sonnet` startuje sesję na Sonnecie, np. dla zadania tylko z dokumentacją. Bez niej sesja dostaje Opus (model jest zawsze przypięty). Zasady wyboru: [Modele agentów](../model-routing/README.md).

Z laptopa (WSL) to samo polecenie wykonuje się w CT 103 i tam startuje nowa sesja. Przedtem zrób commit i push ([jak to działa](../../engine/claude-code/kod/README.md), [HOM-757](https://linear.app/pawel-linkshell-homelab/issue/HOM-757)).

## Nazwy sesji i rodowód ([HOM-218](https://linear.app/pawel-linkshell-homelab/issue/HOM-218))

Nazwa sesji ma trzy części, np. `HOM-171 · ci · #3`:

| Część | Znaczenie |
|---|---|
| `HOM-171` | zadanie w Linearze (`--issue`, obowiązkowe) |
| `ci` | rodzaj pracy (`--domain`): `research` (rozpoznanie), `impl` (implementacja, domyślny), `ci` (naprawa CI), `review` (przegląd PR), `conflict` (konflikt z `main`), `deploy` (wdrożenie na hoście), `docs` (dokumentacja), `ops` (utrzymanie, sprzątanie) |
| `#3` | numer kolejnej sesji dla tego zadania |

Każde przekazanie zapisuje w logu, z której sesji wyszło (`parent`) i jaki identyfikator dostała nowa sesja (`session`). Pierwsze zdanie polecenia nowej sesji mówi, kim jest, nad czym pracuje i kto ją uruchomił, np. „Session HOM-171 · ci · #3: ci work on HOM-171, started by .ai/platform/engine/handoff/kod/handoff from session HOM-171 · impl · #2 (80b691a5)”.

Drzewo sesji (kto kogo uruchomił, stan, model):

```
$ .ai/platform/engine/handoff/kod/handoff --tree HOM-171
HOM-171
   from session f6f210ad
   └─ HOM-171 · impl · #1  80b691a5  closed  2026-11-14 09:12  opus
      └─ HOM-171 · ci · #2  1c2d3e4f  working  2026-11-14 10:40  sonnet
```

Bez numeru zadania `--tree` pokazuje wszystkie zadania z ostatnich 7 dni. `closed` oznacza sesję zatrzymaną (zarchiwizowaną).

Nazwa nie wpływa na pracę agenta: agent wznawia pracę z komentarza w Linearze, pamięci i gałęzi git (sesja bez gałęzi i checkpointu zaczyna od zadania, zob. „Polecenie dla nowej sesji”). Nazwa i drzewo służą Tobie, żeby widzieć, co działa i skąd się wzięło.

**Bez duplikatów.** Skrypt odmawia (kod 8), gdy inna żywa sesja z przekazania ma już to samo zadanie. Agent nigdy nie startuje wtedy drugiej sesji. Komunikat podaje nazwę tamtej sesji i jej stan, a dalszy krok zależy od stanu:

| Stan tamtej sesji | Co robi agent |
|---|---|
| `working` (pracuje) | Wysyła jej swój następny krok wiadomością (SendMessage, adresem jest nazwa `HOM-xx · rodzaj · #n`) i odnotowuje to w Linearze. Praca toczy się dalej w jednej sesji. |
| `idle`, praca skończona (ostatnia wiadomość to raport albo przekazanie) | Sprawdza `claude logs <id>`, zatrzymuje ją (`claude stop <id>`, czyli archiwum) i raz ponawia przekazanie. To sesja, która zapomniała się zamknąć. |
| `idle` z pytaniem do Ciebie albo `blocked` (czeka na zgodę) | To sprawa dla Ciebie: komentarz w Linearze i etykieta `czeka-na-właściciela`. |

W każdym przypadku agent potem bierze następne odblokowane zadanie albo archiwizuje swoją sesję, czyli nie stoi w miejscu. Automatyczne przekazanie konfliktu z `pr-watch` nie wysyła wiadomości: ponawia próbę przy następnym przebiegu (co 15 min), gdy tamta sesja skończy.

Zgody na polecenia (`ask`, np. `ssh pve`) nowa sesja pokazuje w aplikacji tak samo jak dotąd.

## Polecenie dla nowej sesji ([HOM-222](https://linear.app/pawel-linkshell-homelab/issue/HOM-222))

Polecenie nowej sesji ma dwie części. Pierwszą dokleja skrypt, drugą pisze sesja, która przekazuje pracę.

**1. Wstęp od skryptu** (zawsze ten sam, różni się tylko danymi):

- kim jest sesja i kto ją uruchomił (nazwa, rodzic);
- zakres: tylko to zadanie; w innych zadaniach wolno najwyżej dopisać komentarz i tylko wtedy, gdy polecenie o to prosi (bez zmiany statusu, etykiet i kodu; nowe zadanie na dalszą pracę wolno założyć);
- jak zacząć, zależnie od stanu zadania:

| Stan | Co mówi wstęp |
|---|---|
| sesja `#1`, brak gałęzi zadania na GitHubie | „First session…”: zacznij od opisu zadania i nowego worktree z `origin/main` w `.claude/worktrees/hom-xx` |
| jest gałąź zadania (np. `pawellinkshell/hom-82-…`) | wznów pracę z ostatniego komentarza-checkpointu w Linearze, pamięci i tej gałęzi (podaje jej nazwę) |
| sesja `#2` lub dalsza, gałęzi brak | wznów z checkpointu i pamięci, worktree utwórz od nowa |
| `git ls-remote` nie działa | podaje oba warianty: jest gałąź → wznów, nie ma → zacznij od nowa |

- teksty dla Ciebie po polsku, każda prośba do Ciebie jako komentarz „Dla właściciela”;
- kolejne przekazanie zawsze z modelem: `--model <opus|sonnet> --issue HOM-xx --domain <rodzaj>`;
- etapy dla strażnika limitu: `plan`, `implement`, `tests`, `pr`, `ci`, `review`, `merge`, `deploy`, `done` (test pilnuje, żeby lista zgadzała się z `limit-guard.py`).

**Stan zadania od skryptu** ([HOM-343](https://linear.app/pawel-linkshell-homelab/issue/HOM-343)). Według audytu z HOM-339 pierwsze 10 wywołań sesji przekazanej to ok. 24% jej kosztu. Sesja szukała wtedy sama pamięci, komentarzy w Linearze i worktree. Teraz skrypt zbiera to raz, przed startem, i dokleja za wstępem:

- tytuł i status zadania w Linearze (przez `.ai/platform/engine/pr-flow/kod/linear`);
- opis zadania, tylko dla sesji `#1` (przycięty do 2500 znaków);
- ostatni komentarz, który nie jest prośbą „Dla właściciela” (przycięty do 1500 znaków), i informację, że po nim przyszła prośba do Ciebie;
- plik pamięci zadania (najpierw po nazwie `hom-xx-…`, inaczej po treści);
- gałąź zadania i jej lokalny worktree.

Sesja nie pobiera tego ponownie; resztę (starsze komentarze, dokumenty) czyta tylko wtedy, gdy jej potrzebuje. Gdy Linear nie odpowiada, blok o tym mówi, a sesja czyta zadanie sama. Przekazanie nie jest wtedy blokowane.

**Kontekst usługi (Bounded Context)** ([HOM-381](https://linear.app/pawel-linkshell-homelab/issue/HOM-381)). Zadanie wskazuje usługę albo domenę etykietą z grupy „Obszar” (np. `Obszar/paperless`) albo osobną linią w opisie `Obszar: paperless`. Mapowanie etykieta → folder jest w jednym pliku: [`.ai/orca/obszary.yaml`](../../../orca/obszary.yaml). Wtedy `.ai/platform/engine/handoff/kod/kontekst` dokleja za stanem zadania:

- pliki z listy `context` w `agent.yaml` usługi (dla modułu profil agenta, `card.md` i `deploy/DEPLOY.md`; profil to własny `AGENT.md` albo wspólny [`CARETAKER.md`](../agent-factory/CARETAKER.md), [HOM-2003](https://linear.app/pawel-linkshell-homelab/issue/HOM-2003); bez karty domeny i `wiring.yaml`, [HOM-1988](https://linear.app/pawel-linkshell-homelab/issue/HOM-1988)), ścieżki z listy `reference` (np. `generated.md`, `kod/README.md`: agent czyta je dopiero, gdy ich potrzebuje; cały blok modułu ma limit 16 KiB i 8000 szacowanych tokenów, pilnuje go `check_okf.py`, [HOM-1989](https://linear.app/pawel-linkshell-homelab/issue/HOM-1989)), niezmienniki z uzasadnieniem, dozwolone ścieżki zapisu, zakazy i narzędzia; dla modułu `agent.yaml` i niezmienniki pochodzą z `.ai/modules/<moduł>/agent/` (HOM-928), dla usługi platformy z `.ai/platform/services/<usługa>/agent/`;
- dla domeny: karta domeny (`card.md`), plik domeny ze słownikiem i ścieżki kart jej usług.
- dla usługi także **pamięć agenta** ([HOM-514](https://linear.app/pawel-linkshell-homelab/issue/HOM-514)): `memory/agents/base.md` (wspólne fakty: dostęp, narzędzia) i `memory/agents/<usługa>.md`, każdy do 1500 bajtów w formacie `klucz: wartość`. Taka sesja startuje z `--settings {"autoMemoryEnabled": false}`, więc nie ładuje całego `MEMORY.md`; przy punkcie kontrolnym agent aktualizuje swój plik.

Bez etykiety i bez linii `Obszar:` ([HOM-513](https://linear.app/pawel-linkshell-homelab/issue/HOM-513)) agenta wybierają ścieżki repo w tytule lub opisie (`deploy/…`, `scripts/…`, `docs/…`, `.ai/…`), które pokrywa `write_paths` dokładnie jednego agenta, a bez ścieżek nazwa usługi jako całe słowo (np. „Paperless”; potoczne słowa jak „krytyczne” czy „poczta” się nie liczą). Gdy pasuje kilku agentów, sesja dostaje ich listę i prośbę o etykietę, a log handoffu zapisuje `candidates:<agent>`.

Agent czyta ten blok zamiast indeksu OKF. Blok ma do 45 tys. znaków (blok modułu Paperless to ok. 34 tys.); pliki ponad limit są tylko wymienione. Serwery MCP spoza listy `mcp:` w `agent.yaml` (poza `okf` i Linearem) dostają `--disallowedTools mcp__<nazwa>`, np. sesja Paperless nie widzi przeglądarki. Polecenia powłoki (`ssh pve`, `ssh asus`) nie są zawężane: reguły prefiksów Claude Code nie odróżniają pewnie `ssh pve` od `ssh pve-op`, a ścieżki hosta i tak pilnuje claude-gate. Konektory claude.ai poza Linearem (np. Gmail) nie są widoczne w lokalnej konfiguracji, więc też nie są blokowane. To zapisane luki. Zadanie bez etykiety z mapowania działa jak dotąd.

Pomiar: `.ai/platform/engine/tokens/kod/handoff-cost --since <dzień> --sessions --issues HOM-a,HOM-b` pokazuje dla każdej sesji tokeny do pierwszej zmiany (Edit/Write) i kolumnę `bounded`. Punkt odniesienia bez kontekstu (sesje `impl` zadań Paperless): HOM-361 0,84 mln, HOM-358 7,85 mln, HOM-108 1,16 mln tokenów. Gdy jakiś model (także doradcy) nie ma ceny, `handoff-cost` liczy pozostałe żądania i dopisuje `INCOMPLETE: …` (w JSON `unpriced_requests`): kwota jest wtedy dolną granicą (HOM-1081).

**2. Treść od sesji przekazującej.** Agent pisze ją po angielsku i trzyma się zasad:

1. **Jedna jednostka pracy.** Jedna sesja to jeden PR albo jeden krok (rozpoznanie, wdrożenie). Większą pracę dzieli na kolejne sesje i od razu pisze, co jest w tej, a co w następnej.
2. **Odsyła, nie przepisuje.** Opis zadania, „Agent notes” i kryteria akceptacji są w Linearze; treść mówi, co z nich jest teraz do zrobienia.
3. **Wyjątki od zakresu wprost.** Jeśli sesja ma dopisać komentarz w innym zadaniu, treść wymienia, w których i co (np. „comment the „Dla właściciela” ask on HOM-6 and HOM-121”).
4. **Klasa C z góry.** Gdy pliki do zmiany są w klasie C (`CLAUDE.md`, `.claude/**`, `.ai/**` poza kartami OKF i kartami wiedzy, `.github/**`, `.ai/platform/engine/checks/kod/**`, `.ai/platform/engine/pr-flow/kod/automerge` i `klasy.json`, bramka Jev `.ai/platform/engine/jev/kod/{jev,gate}.py`, `.ai/platform/services/pve-op/kod/**`, `.ai/platform/engine/bramka|claude-code|claude-gate|orca|zapora-agentow/kod/**`; jedynym źródłem jest `.ai/platform/engine/pr-flow/kod/klasy.json`), treść mówi, że cały PR scalasz Ty, i każe wydzielić do osobnego PR to, co może wejść bez Ciebie (np. `README.md` klasy A).
5. **Decyzje podjęte.** Wybór mechanizmu (timer systemd, cron użytkownika, sesja z narzędziem Monitor, krok workflow Orca) treść podaje albo wskazuje wartość domyślną. Sesja nie powinna zgadywać.
6. **Tylko wykonalne mechanizmy.** Narzędzia sesji (SendMessage, powiadomienie na telefon, Monitor) działają tylko wewnątrz sesji Claude, nie w skrypcie ani w timerze. Treść mówi, kto je wywołuje.
7. **Linki.** Do zadań w Linearze pełne linki; bez odsyłania Ciebie do `docs/`.
8. **Poza zakresem.** Treść wymienia zadania-następniki, których ta sesja nie zaczyna.

## Agent nie czeka na Ciebie (HOM-91)

Gdy etap czeka na Ciebie (merge PR, przełącznik dostępu, zmiana na routerze, sekret, decyzja, zmiana w `.github/workflows/`), agent zapisuje prośbę w zadaniu w Linearze i od razu bierze następne odblokowane zadanie: sam albo przez przekazanie do nowej sesji. Turę kończy dopiero, gdy nie ma nic do zrobienia. Wtedy raz wypisuje, co czeka na Ciebie.

Agent nie przekazuje pracy, gdy:

- chciałby tylko ponowić ten sam nieudany krok,
- CI na jego PR jest czerwone (najpierw naprawia),
- działa wyłącznik albo wyczerpał się limit dzienny (domyślnie 10 przekazań na dobę; sesje `--on-demand`, o które prosi właściciel, mają stały bezpiecznik 30 na dobę albo limit dzienny, jeśli jest wyższy, jak 100 w `handoff-par`; HOM-774, HOM-783),
- poprzednia sesja z przekazania jeszcze pracuje albo stoi na prośbie o zgodę (`working`, `blocked`): naraz działa najwyżej jedna sesja w tle, sesja przekazująca się nie liczy ([HOM-143](https://linear.app/pawel-linkshell-homelab/issue/HOM-143)). To limit samego `handoff`; `handoff-par` (wołają go nadzorca i `pr-powiadomienia`) dopuszcza do 4 sesji naraz, a przy obciążonym CT 103 mniej (decyzja właściciela 14.12, [HOM-1554](https://linear.app/pawel-linkshell-homelab/issue/HOM-1554)). Sesja `blocked`, której zadanie ma status Done, też się nie liczy: skrypt wypisuje ją z prośbą o sprawdzenie i usunięcie, sam jej nie zatrzymuje ([HOM-1541](https://linear.app/pawel-linkshell-homelab/issue/HOM-1541)). Sesja `working`, która nic nie robi, nie ma zadań w tle i od ponad 6 h nie zmieniła stanu, pewnie utknęła: nadal się liczy, ale komunikat (kody 6 i 8) ją nazywa i podaje, od ilu godzin stoi ([HOM-2319](https://linear.app/pawel-linkshell-homelab/issue/HOM-2319)),
- 5-godzinny limit Claude jest zużyty w co najmniej 85% (plik kafelka „Claude” `/var/lib/claude-usage/usage.json`, [HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94)). Brak pliku albo plik starszy niż 2 h nie blokuje.

Dlaczego: 11.11 w nocy pięć sesji z przekazań wystartowało w półtorej godziny, pracowało równolegle i wszystkie stanęły na limicie 5 h. Limit dzienny się wyczerpał, a w dzień zablokował zwykłe przekazanie.

## Skrzynka właściciela ([HOM-220](https://linear.app/pawel-linkshell-homelab/issue/HOM-220))

Wszystko, co czeka na Ciebie, jest w jednej sesji: **„Właściciel · do zrobienia”** w aplikacji Claude i na claude.ai/code. Sesja pokazuje listę pogrupowaną po zadaniach HOM i nic więcej.

**Kształt prośby.** Agent, który czeka na Ciebie, pisze w zadaniu komentarz w stałym kształcie i dodaje etykietę `czeka-na-właściciela`:

```text
**Dla właściciela**
**Co:** co masz zrobić, jedną linią.
**Po co:** jedno zdanie.
**Kroki:**
1. Co otworzyć (pełny adres), co kliknąć, co wkleić (pełne polecenie w bloku kodu).
**Jak sprawdzić:** co zobaczysz, gdy się udało.
**Co agent zrobi potem:** następny krok agenta.
```

Prośba nie odsyła do dokumentacji: wszystko, czego potrzebujesz, jest w niej. Sekret wpisujesz tylko poleceniem `read -rs`, nigdy w czacie.

**Jak działa skrzynka:**

| Co | Jak |
|---|---|
| Nowa prośba | Agent wysyła sesji wiadomość „nowa prośba HOM-xx”. Niezależnie od tego sesja co 5 min sprawdza Linear. Dostajesz powiadomienie na telefon z numerem i tytułem zadania. Wyjątek: prośba o scalenie PR klasy C bez priorytetu Urgent ([HOM-2088](https://linear.app/pawel-linkshell-homelab/issue/HOM-2088)). |
| Scalenie klasy C | O 08:00 i 18:00 dostajesz jedno powiadomienie z listą czekających PR i linkami (timer `ct103-owner-digest`, `owner-inbox digest`). Na liście w skrzynce prośba jest od razu. |
| Załatwione | Piszesz w skrzynce „zrobione HOM-xx” (przy decyzji od razu z odpowiedzią, np. „zrobione HOM-172: tak, tak, WRO i KTW”). Sesja sprawdza efekt według „Jak sprawdzić”, zdejmuje etykietę, dopisuje w zadaniu komentarz „Właściciel: zrobione” i budzi agenta, który czekał (wiadomość do jego sesji albo nowa sesja przez `handoff`). |
| Nie teraz | „pomiń HOM-xx”: pozycja zostaje na liście. |
| Pusta lista | Sesja pisze „Nic do zrobienia.” i sama się archiwizuje. |
| Start | Timer `ct103-owner-inbox` w CT 103 (komponent `claude`, HOM-418) co 10 min uruchamia `owner-inbox ensure`: gdy są prośby, a skrzynki nie ma, startuje ją (model Sonnet). Nowa prośba jest więc w skrzynce najpóźniej po ok. 10 min. |
| Długa sesja | Po 12 wyświetleniach (lista albo pojedyncza prośba) skrzynka startuje swoją następczynię i sama się zatrzymuje, żeby kontekst był mały. |

Polecenia (CT 103, konto `claude`, katalog `~/homelab`):

| Co | Polecenie |
|---|---|
| Lista, jak w skrzynce | `.ai/platform/engine/pr-flow/kod/owner-inbox list` |
| Czy prośby mają dobry kształt | `.ai/platform/engine/pr-flow/kod/owner-inbox lint` |
| Harmonogram | timer `ct103-owner-inbox`, wdrażany przez `ssh pve-op deploy claude` |
| Uruchomić skrzynkę teraz | `.ai/platform/engine/pr-flow/kod/owner-inbox start` |
| Stan i log | `~/.local/state/owner-inbox/state.json`, `~/.local/state/owner-inbox/ensure.log` |

## Sprzątanie sesji

Sesja w tle zatrzymuje się na prośbie o zgodę, której nikt nie widzi. Tak utknęła sesja HOM-86 2026-11-08: `git worktree add` poza `.claude/worktrees/` wymaga zatwierdzenia. Dlatego:

- agent zakłada worktree tylko w `.claude/worktrees/`,
- po przekazaniu pracy i za każdym razem, gdy `claude agents --json` pokazuje sesję w tle, której praca jest skończona albo nieaktualna (`blocked`, `idle`, zakończona), agent sam ją zatrzymuje (`claude stop <id>`, rozmowa zostaje),
- `claude rm <id>` (usuwa też worktree) tylko dla sesji z własnym, czystym i wypchniętym worktree w `.claude/worktrees/`,
- nigdy nie zatrzymuje sesji, w której z nim rozmawiasz, ani sesji, która pracuje (`working`).

**Skończona sesja się archiwizuje** ([HOM-218](https://linear.app/pawel-linkshell-homelab/issue/HOM-218)). Gdy praca w sesji jest skończona (przekazana dalej, albo zostało już tylko czekanie na Ciebie zapisane w Linearze z etykietą `czeka-na-właściciela`), agent po ostatniej wiadomości archiwizuje własną sesję: sesja w tle przez `claude stop <własne id>`, sesja rozpoczęta przez Ciebie przez narzędzie `archive_session` z własnym identyfikatorem. Na claude.ai widzisz wtedy tylko sesje, które naprawdę pracują. Rozmowa zostaje w archiwum.

## Stan sesji w tle dla nadzorcy ([HOM-305](https://linear.app/pawel-linkshell-homelab/issue/HOM-305))

Nadzorca `homelab-ea` przy każdym ticku sprawdza, które sesje w tle skończyły pracę, i je zatrzymuje. Do tej pory czytał w tym celu logi sesji (`claude logs <id> | tail -40`). Każdy taki odczyt to kolejne wywołanie modelu z całym kontekstem nadzorcy. Skrypt `.ai/platform/engine/handoff/kod/sesje-stan` podaje stan każdej sesji w jednej linii, bez modelu i bez Jev:

```
5c31b441  working            0m  HOM-305 · impl · #1  | running tests
bbbb2222  asking-owner     2h00  HOM-2 · ops · #1  | done: PR #9 czeka na Twój merge
cccc3333  stalled          1h00  HOM-3 · impl · #1  | working, transcript quiet 1h00: Running ssh pve-op help
```

Kolumny: id, stan, wiek ostatniego wpisu w transkrypcie, nazwa, powód.

| Stan | Znaczenie | Co robi nadzorca |
| -- | -- | -- |
| `finished` | sesja skończyła (raport, przekazanie) | `claude stop <id>` |
| `asking-owner` | skończyła i czeka na Ciebie (merge, decyzja, sekret) | sprawdza prośbę w Linearze, `claude stop <id>` |
| `working` | pracuje, transkrypt zmienił się niedawno | zostawia |
| `limit-or-error` | limit 5 h, limit miesięczny albo błąd API | zostawia, sesja wróci po resecie |
| `stalled` | harness mówi „pracuje”, ale transkrypt stoi dłużej niż 20 min (zwykle prośba o zgodę) | zatrzymuje i wznawia od ostatniego dobrego stanu (HOM-396) |
| `uncertain` | reguły nie rozstrzygają | czyta log |

Skąd skrypt bierze dane:

- `claude agents --json`: żywe sesje w tle (sesje interaktywne pomija),
- `~/.claude/jobs/<id>/state.json`: stan harnessu (`working`, `blocked`, `done`, `stopped`), opis (`detail`), `needsAsk`, wynik, zadania w toku,
- `~/.claude/jobs/<id>/timeline.jsonl`: ostatni wpis inny niż `working`, czyli raport końcowy,
- transkrypt sesji (`linkScanPath`): ostatnie 40 linii i czas ostatniego wpisu.

Reguły po kolei: komunikat limitu w opisie → `limit-or-error`. `needsAsk` → `asking-owner`. Sesja skończona albo `blocked`: tekst o właścicielu („Dla właściciela”, „czeka na Twój merge”, „class C” itd.) → `asking-owner`, inaczej `finished`. Sesja `working`: świeża → `working`, a cicha dłużej niż `--stall` minut → `stalled`, chyba że końcówka logu zawiera raport końcowy (stan `working` bywa nieaktualny po raporcie). Świeżo pracującej sesji skrypt nigdy nie uznaje za skończoną. Brak `state.json` nigdy nie daje `finished`, a sesja `working` z nieczytelnym transkryptem dostaje `uncertain`.

```
.ai/platform/engine/handoff/kod/sesje-stan                    # żywe sesje w tle
.ai/platform/engine/handoff/kod/sesje-stan --json             # to samo dla skryptów
.ai/platform/engine/handoff/kod/sesje-stan --all --hours 12   # także zakończone z ostatnich 12 h
.ai/platform/engine/handoff/kod/sesje-stan score PLIK.jsonl   # trafność na zbiorze z HOM-303
.ai/platform/engine/handoff/kod/sesje-stan ticks TRANSKRYPT.jsonl [--since 2026-11-16T00:00]   # koszt ticków nadzorcy
```

### Trafność na zbiorze z HOM-303

Zbiór: 153 końcówki logów ze 125 sesji (`.ai/platform/engine/jev/kod/data/sesje_stan.jsonl` z [HOM-303](https://linear.app/pawel-linkshell-homelab/issue/HOM-303)). Dla każdej sesji skrypt odtwarza widok harnessu z `~/.claude/jobs/<id>/`: ostatni wpis osi czasu przed zatrzymaniem i cichy transkrypt (tak sesję widzi kolejny tick). Punkty ze środka sesji mają stan `working` i świeży wpis.

| Wariant | Rozstrzyga | Trafnie | Stop albo zostaw | Zatrzymałby niezakończoną sesję |
| -- | -- | -- | -- | -- |
| **Skrypt (harness + log + czas)** | 126/153 (82%) | **113/126 (90%)** | 126/126 | **0** |
| Same reguły na końcówce logu | 92/153 (60%) | 78/92 (85%) | 89/92 | 3 |

„Rozstrzyga” liczy wszystko poza `stalled` i `uncertain`, bo wtedy nadzorca i tak czyta log. Pomyłki skryptu to głównie `finished` zamiast `asking-owner` i odwrotnie. Obie decyzje kończą się zatrzymaniem sesji, więc nie zmieniają tego, co robi nadzorca. Same reguły na logu zatrzymałyby 3 pracujące sesje, dlatego skrypt nie używa ich dla świeżo pracującej sesji. Wzorce wyjściowe pochodzą z HOM-303 i były dostrajane na tym samym zbiorze, więc wynik jest zawyżony.

### Koszt ticka nadzorcy

`sesje-stan ticks` na transkrypcie nadzorcy, te same 81 ticków co w HOM-303 (14.11 14:10 – 15.11 16:50). Jedno wywołanie modelu liczone raz (HOM-303 liczył osobno każdy blok odpowiedzi, stąd tam ok. 512 tys.):

| | Przed (log czyta Opus) | Po (prognoza) |
| -- | -- | -- |
| Mediana tokenów na tick | 331 tys. | ok. 295 tys. |
| Odczyty logów | 0,53 na tick | ok. 0,1 na tick (tylko `stalled` i `uncertain`, 18% sesji) |
| Udział odczytów logów w tokenach | 12% | ok. 2% |

Skrypt zastępuje `claude agents --json`, więc nie dodaje wywołania. Działa ok. 0,5 s i zwraca ok. 100 znaków na sesję. Pomiar „po” robi agent HOM-305 po zmianie promptu nadzorcy: `sesje-stan ticks <transkrypt homelab-ea> --since <czas zmiany>`.

### Nadzorca jako skrypt ([HOM-341](https://linear.app/pawel-linkshell-homelab/issue/HOM-341))

Stałą sesję `homelab-ea` (ok. 22 USD na dobę, HOM-339) zastępuje timer `nadzorca.timer` w CT 103. Tick robi skrypt `nadzorca` (`.ai/platform/engine/pr-flow/kod/`): zatrzymuje zakończone sesje i te, które mają już prośbę w Linearze. Sesję `stalled` zatrzymuje bez modelu i startuje czystą od ostatniego dobrego stanu z dziennika (`handoff-par --od dobry`, HOM-396; niżej). Model woła tylko przy decyzji: sesja pyta właściciela bez prośby w Linearze, sesja `uncertain`, wolne miejsce i kandydaci. Wtedy jedno krótkie `claude -p` (Sonnet, Opus tylko do oceny logu), a skrypt wykonuje odpowiedź przez `handoff-par` i `.ai/platform/engine/pr-flow/kod/linear`. Kandydatów do startu wybiera kod, nie model: tylko zadania wykonywalne według macierzy (niżej). Reguły bez zmian: 4 sesje naraz, lista pomijanych sesji, `czeka-na-właściciela`, kody 7 i 8 z `handoff-par`. Szczegóły, włącznik i polecenia: [.ai/platform/engine/pr-flow/kod/README.md](../../engine/pr-flow/kod/README.md) („Nadzorca sesji w tle”).

### Dziennik zdarzeń fabryki ([HOM-379](https://linear.app/pawel-linkshell-homelab/issue/HOM-379))

Jeden wspólny dziennik zdarzeń zamiast zgadywania stanu z kilkunastu logów. Plik `~/.local/state/homelab/zdarzenia.jsonl` w CT 103 (konto `claude`), jedna linia JSON na zdarzenie: czas, typ, zadanie HOM, sesja, źródło, dane. Skrypt `.ai/platform/engine/ledger/kod/zdarzenie` tylko dopisuje, pod blokadą pliku, nigdy nie nadpisuje. Typy są w jednym miejscu (`zdarzenie typy`), nieznany typ to błąd.

Kto pisze: `handoff` (`RUN_STARTED` przy starcie sesji), `nadzorca` (`SESSION_STOPPED`, `OWNER_ASKED`, `TASK_SKIPPED`, `TASK_READY`, `TASK_BLOCKED`, `factory.owner_ask.answered`), `pr-review` (`REVIEW_PASS`, `REVIEW_FAIL`), `automerge` (`PR_MERGED`, `MERGE_REFUSED`), `pr-powiadomienia` (`PR_MERGED` scalenia właściciela w GitHubie, HOM-494; też `CI_FAILED`, `AUTOFIX_STARTED`, `AUTOFIX_GAVE_UP`), `.ai/platform/engine/okf/kod/claims.py verify` (`factory.okf_card.verified`: wszystkie twierdzenia karty OKF zgodne z kodem, HOM-455). Błąd zapisu do dziennika to tylko ostrzeżenie: skrypt, który pisze, działa dalej.

```bash
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie stan HOM-379          # bieżący stan zadania z jego zdarzeń
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie stan HOM-379 --json
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie lista -n 30           # ostatnie zdarzenia
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie czekanie --days 30   # mediana i najdłuższe czekanie na właściciela
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie typy
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie klucz "PR_MERGED:pr=512:sha=<sha>"   # czy ten skutek już był
```

Identyfikatory i przyczyny ([HOM-404](https://linear.app/pawel-linkshell-homelab/issue/HOM-404)): każde nowe zdarzenie ma `id` (UUID) i `przyczyna`, czyli `id` zdarzenia, które je wywołało (puste, gdy nie wiadomo). Zadanie HOM łączy zdarzenia jednej sprawy. Przyczyny ustawiają: `handoff` (start sesji ← start sesji-rodzica albo czerwone CI), `pr-review` (recenzja ← start sesji, która o nią prosiła), `automerge` (scalenie lub odmowa ← recenzja tego commita), `pr-powiadomienia` (próba naprawy i jej sesja ← czerwone CI, rezygnacja ← ostatnia próba). Zdarzenia ze skutkiem na zewnątrz (start sesji, recenzja z komentarzem w PR, scalenie, próba naprawy, prośba do właściciela, wdrożenie) mają `klucz`; drugi zapis z tym samym kluczem nic nie dopisuje. Dzięki temu późniejsze odtwarzanie (HOM-384, HOM-396) może sprawdzić, czy skutek już wystąpił. Stare wpisy bez `id` czyta się jak dotąd.

### Wznowienie od ostatniego dobrego stanu

Sesji, która utknęła albo poszła złą drogą, nie naprawiamy ([HOM-396](https://linear.app/pawel-linkshell-homelab/issue/HOM-396)). Zamykamy ją i startujemy czystą od stanu z dziennika.

- **Ostatni dobry stan** to najnowsze zdarzenie zadania z commitem (SHA), które coś potwierdziło: `CHECK_PASSED` (bez `CHECK_FAILED` tego samego SHA), `REVIEW_PASS`, `PR_MERGED` albo `DEPLOYED`. `run_checks.py` zapisuje SHA tylko przy czystym drzewie.
- **Punkty powtórki:** `limit-guard.py progress <etap> --issue HOM-xx` zapisuje `execution.stage.reached` (etap, SHA, gałąź). Można więc wrócić np. do planu.
- `handoff` dopisuje ostatni dobry stan do bloku stanu zadania i każe zacząć od tego SHA.
- `handoff --od <punkt> "poprawiona instrukcja"` powtarza zadanie od wybranego zdarzenia. Nowa sesja przywraca pliki gałęzi do SHA punktu jednym nowym commitem (`git restore --source=<sha>`), bez `reset` i bez force-push, więc PR zostaje otwarty. `RUN_STARTED` ma wtedy przyczynę = ten punkt i `data.od`.
- Nadzorca przy sesji `stalled` robi to sam: zatrzymuje ją i woła `handoff-par --od dobry` (ta sama domena, model według domeny). Gdy dobrego stanu jeszcze nie ma, robi zwykły handoff. Najwyżej 2 wznowienia jednego zadania na dobę, potem sesję ocenia model. Sesji `ci` i `conflict` zadania, którego otwarty PR ma etykietę `hold`, nie wznawia, tylko ją zatrzymuje ([HOM-2232](https://linear.app/pawel-linkshell-homelab/issue/HOM-2232)).

```bash
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie punkt HOM-396                     # ostatni dobry stan
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie punkt HOM-396 "execution.stage.reached stage=plan"
.ai/platform/engine/handoff/kod/handoff --model opus --issue HOM-396 --domain impl --od "execution.stage.reached stage=plan" "Zrób plan od nowa bez ..."
```

Odpowiedź właściciela ([HOM-441](https://linear.app/pawel-linkshell-homelab/issue/HOM-441)): nadzorca co tick zapamiętuje otwarte zadania z etykietą `czeka-na-właściciela`. Gdy etykieta zniknie albo zadanie zostanie zamknięte, zapisuje `factory.owner_ask.answered` z czasem czekania od ostatniego komentarza „Dla właściciela”. Sam komentarz właściciela nie wystarcza: agenci i właściciel piszą w Linearze z tego samego konta. To pierwszy typ w nowej konwencji nazw `<kontekst>.<rzecz>.<czasownik w przeszłym>`; stare typy działają dalej.

Dziennik nie zastępuje Lineara ani gita. Czytają go później macierz startów (HOM-382) i odtwarzanie (HOM-384).

Metryki fabryki ([HOM-406](https://linear.app/pawel-linkshell-homelab/issue/HOM-406)): `zdarzenie metryki` liczy z dziennika, czy fabryka działa coraz lepiej, bez czytania logów:

- **First-Pass Yield:** odsetek PR, które dostały PASS i zielone CI za pierwszym razem (bez żadnego `REVIEW_FAIL` ani `CI_FAILED`), spośród PR z pierwszą recenzją w okresie.
- **Poprawki na zmergowany PR:** średnia liczba `REVIEW_FAIL` + `CI_FAILED` przed scaleniem.
- **Zadania z prośbą do właściciela:** odsetek zadań z sesją (`RUN_STARTED`) w okresie, przy których była prośba, z podziałem na powód: merge klasy C (także usunięcia i przeniesienia plików), merge plików runtime (compose, Dockerfile, `.env`), czerwone CI (`AUTOFIX_GAVE_UP`), prośba nadzorcy (`OWNER_ASKED`), prośba w Linear (`factory.owner_ask.answered`). Odmowa scalenia z powodu niezakończonego CI albo braku recenzji to nie prośba.
- **Koszt na zmergowany PR:** koszt recenzji z dziennika, a gdy zadanie jest w `tasks.json` z `task-cost`, także koszt całego zadania (szacunek po cenach API).

Zmergowane PR to te ze zdarzeniem `PR_MERGED`: scalone przez `automerge` oraz scalone przez właściciela w GitHubie (klasa C), które `pr-powiadomienia` dopisuje do dziennika ([HOM-494](https://linear.app/pawel-linkshell-homelab/issue/HOM-494)). Timer `ct103-metryki` (poniedziałek 07:10) publikuje ostatni pełny tydzień z trendem do poprzedniego jako aktualizację projektu P-HOM-16 w Linearze, raz na tydzień (klucz `factory.metrics.published:tydzien=…`).

```bash
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie metryki                     # cały dziennik
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie metryki --tydzien           # ostatni pełny tydzień i trend
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie metryki --tydzien 2026-W47 --json
```

#### Wdrożenia i nocna kopia w dzienniku ([HOM-386](https://linear.app/pawel-linkshell-homelab/issue/HOM-386))

Dziennik obejmuje też to, co sami wdrażamy i uruchamiamy. Zbiera to `.ai/platform/engine/ledger/kod/zdarzenia-hostow` co 15 minut przez timer `ct103-zdarzenia-hostow` w CT 103 (komponent `claude`, HOM-418). Nie potrzebuje nowego dostępu do hostów, czyta trzy źródła:

- **Wdrożenia:** `ssh pve-op recent 999`, czyli własny log pve-op (odczyt, bez licznika). Każde wykonane `deploy`, `app-deploy`, `self-update` daje `DEPLOY_STARTED` i `DEPLOYED` albo `DEPLOY_FAILED`; `app-rollback` i przywrócenie plików przez pve-op dają `ROLLED_BACK`. W danych: stos lub komponent, SHA, wersja (krótki SHA), dla stosów aplikacji także obrazy z `docker-compose.yml` tego commita. „Nothing to do”, tryb shadow i odmowy to nie wdrożenia. Liczą się więc wdrożenia agentów, Renovate (`homelab-renowacja`) i właściciela.
- **Nocna kopia:** na `pve` mały skrypt `kopia-zdarzenie` (z `.ai/platform/services/nightly-backup/kod`) dopisuje krok do `/mnt/crucial/zrzuty-stan/kopia-zdarzenia.jsonl`: wybudzenie ASUS-a, vzdump, kopia do PBS, sprawdzenie (`vzdump-check` o 06:00), kopia poza domem (start). Zbieracz czyta plik przez `ssh docker` i dopisuje `BACKUP_STEP_STARTED`, `BACKUP_STEP_DONE`, `BACKUP_STEP_FAILED`.
- **Przebiegi Orca** ([HOM-809](https://linear.app/pawel-linkshell-homelab/issue/HOM-809)): rejestr przebiegów Orca (`.ai/platform/engine/orca/kod/rejestr.py`; w CT 104 katalog lokalny, z CT 103 serwer `orca-rejestr`). Zdarzenia `execution.orca_run.*` i `execution.orca_pr.linked`, z polem `silnik: orca`. Zadanie HOM bierzemy z pola `issue` przebiegu, a gdy go brak, z tytułu. Przebieg czekający na bramkę (`waiting`) nie jest końcem. Gdy jedno źródło nie odpowiada, `cykl` kończy się kodem 3, ale pozostałe importy i tak się wykonują. 

Każde zdarzenie ma `id`, więc powtórny import niczego nie dubluje. Każdy przebieg ocenia wczorajszą noc, a po 07:30 także dzisiejszą (przerwa w działaniu CT 103 nie gubi nocy): brak kroku to `INVARIANT_VIOLATED` z regułą `noc-kompletna`, krok z błędem to `noc-bez-bledow`, każda raz na noc. Wtedy powstaje zadanie dla agentów (etykiety Bug, Obszar/backup); dopóki jest otwarte, kolejne złe noce trafiają do niego jako komentarze. Noce sprzed pierwszego zdarzenia kopii nie są oceniane. O złej nocy i o gniazdku ASUS-a bez łączności przychodzi też [alarm na telefon](../../engine/ledger/kod/README.md#alarmy-na-telefon-hom-2267).

```bash
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie historia poczta       # historia wdrożeń stosu (wersje, SHA, wyniki)
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie historia              # wszystkie stosy i komponenty
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie noc 2026-11-20        # kroki jednej nocy i czego brakuje
~/homelab/.ai/platform/engine/ledger/kod/zdarzenia-hostow cykl           # import teraz (log: ~/.local/state/homelab/zdarzenia-hostow.log)
~/homelab/.ai/platform/engine/ledger/kod/zdarzenia-hostow noc 2026-11-20 --dry-run
~/homelab/.ai/platform/engine/ledger/kod/zdarzenia-hostow orca --dry-run    # co doszłoby z przebiegów Orca
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie lista --issue HOM-389     # zdarzenia zadania
```

## Wyłącznik i log (CT 103, konto `claude`)

| Co | Polecenie |
|---|---|
| Wyłączyć przekazywanie | `touch ~/.config/homelab/handoff-disabled` |
| Włączyć z powrotem | `rm ~/.config/homelab/handoff-disabled` |
| Stan i licznik dzienny | `~/homelab/.ai/platform/engine/handoff/kod/handoff --check` |
| Log przekazań | `~/.local/state/claude-handoff/log.jsonl` |
| Drzewo sesji | `~/homelab/.ai/platform/engine/handoff/kod/handoff --tree [HOM-xx]` |
| Lista sesji | `~/.local/bin/claude agents --json` |
| Stan sesji w tle (jedna linia na sesję) | `~/homelab/.ai/platform/engine/handoff/kod/sesje-stan` |
| Dziennik zdarzeń fabryki (HOM-379) | `~/.local/state/homelab/zdarzenia.jsonl`, `~/homelab/.ai/platform/engine/ledger/kod/zdarzenie stan HOM-xx` |
| Zatrzymać sesję w tle | `~/.local/bin/claude stop <id>` |

Limit dzienny zmienia zmienna `HANDOFF_DAILY_LIMIT`, próg limitu 5 h: `HANDOFF_MAX_5H`. Kody wyjścia: 2 błędne wywołanie (np. brak `--issue`), 3 wyłącznik, 4 limit dzienny, 5 błąd startu, 6 inna sesja z przekazania pracuje, 7 limit 5 h, 8 inna żywa sesja ma to samo zadanie, 9 limit tygodniowy (HOM-340).

**Limit tygodniowy (HOM-340).** `handoff` pyta strażnika limitu (`.claude/hooks/limit-guard.py`) o prognozę limitu tygodniowego z `usage.json` (`limit_tydzien`): tempo z ostatnich 24 h (co najmniej 6 h odczytów), a bez nich średnie tempo od początku tygodnia. Gdy prognoza mówi „100% przed odnowieniem”, nowe sesje startują tylko z `--urgent` (zepsute wdrożenie, czerwony `main`, wycofanie zmian; zawsze na Sonnecie zamiast Opusa) albo z `--on-demand` (właściciel sam poprosił o sesję, HOM-458; model z `--model` zostaje); pozostałe kończą się kodem 9, a następny krok czeka w Linear. Każda decyzja trafia do `~/.local/state/claude-limit-guard/decisions.jsonl`. W sesji właściciela strażnik pokazuje ostrzeżenie raz na zmianę stanu. Wyłączenie: `HANDOFF_WEEK_GUARD=0`.

## Linear, gdy claude.ai nie działa (HOM-210)

Agent korzysta z Linear przez konektor claude.ai. Przy awarii po stronie Anthropic konektor zwraca błędy, choć sam Linear działa (13.11: „upstream connect error … connection timeout”). Wtedy agent przechodzi na skrypt `.ai/platform/engine/pr-flow/kod/linear`, który łączy się z `api.linear.app` bezpośrednio, własnym kluczem:

| Co | Polecenie |
|---|---|
| Zadanie | `.ai/platform/engine/pr-flow/kod/linear get HOM-174` |
| Lista | `.ai/platform/engine/pr-flow/kod/linear list --state started --label czeka-na-właściciela --updated=-P1D` |
| Komentarze / nowy komentarz | `.ai/platform/engine/pr-flow/kod/linear comments HOM-174`, `.ai/platform/engine/pr-flow/kod/linear comment HOM-174 -f plik.md` |
| Nowe zadanie | `.ai/platform/engine/pr-flow/kod/linear create --title "…" -f opis.md --label Feature --project Autonomiczny --state "In Progress" --assignee me` |
| Status, etykiety | `.ai/platform/engine/pr-flow/kod/linear update HOM-174 --state Done --remove-label czeka-na-właściciela` |
| Cokolwiek innego | `.ai/platform/engine/pr-flow/kod/linear gql '{ viewer { name } }'` |

Klucz `claude-ct103` (Linear → Settings → API → API keys; uprawnienia Read + Write, tylko zespół HOM) leży w `~/.config/homelab/linear-token` (600). Skrypt go nie wypisuje. Nowy klucz zapisujesz tak (`pct enter 103`, potem `su - claude`):

```bash
read -rs T && printf %s "$T" > ~/.config/homelab/linear-token && chmod 600 ~/.config/homelab/linear-token; unset T
```

Gdy powstanie aplikacja Linear „Agenci homelab”, w tym samym pliku będzie jej token, a odnowi go zadanie `linear-token` ([„Linear: decyzja (T3)”](../secrets/README.md#linear-decyzja-t3), HOM-623).

Kody wyjścia: 2 zła składnia albo nieznana nazwa (status, etykieta, projekt), 3 błąd API lub sieci, 4 brak pliku z kluczem.

## Koszt kontekstu: karty OKF i strażnik cache (HOM-179)

- **Karty OKF** (`.ai/okf/`, po angielsku, dla agentów): jedna krótka karta na moduł (do 60 linii). Agent zaczyna od strony `quickstart` (mapa „zadanie → karta”), potem czyta tylko potrzebne karty zamiast całej dokumentacji. Karty są w formacie OKF v0.3 (format: `.ai/okf-format.md`, indeks: `.ai/okf/index.md` w sekcjach według 7 domen z event stormingu). Zmiana w module aktualizuje kartę w tym samym PR. Pilnuje tego `.ai/platform/engine/checks/kod/check_okf.py` w `run_checks.py`: zmiana pliku z `code_refs` karty bez zmiany samej karty to błąd (wyjątek: linia `OKF-unchanged: <karta>` w opisie commita), a karta po terminie `stale_after` wymaga sprawdzenia. Skill: `.claude/skills/okf`.
- **Strażnik cache** (`.claude/hooks/cache-guard.py`, [HOM-1606](https://linear.app/pawel-linkshell-homelab/issue/HOM-1606)): cache kontekstu żyje godzinę. Po przerwie ponad 60 min w sesji z kontekstem ponad 70 tys. tokenów (progi z pomiaru w HOM-1606) pierwsza wiadomość jest zatrzymana. Wcześniej Haiku 5.5 (`claude -p --model claude-haiku-5-5`, ok. 0,01–0,02 USD, kilka sekund) pisze z transkryptu polecenie dla nowej sesji w formacie `.ai/platform/engine/handoff/kod/handoff` i zapisuje je w `~/.cache/claude-cache-guard/handoff-<id ostatniej odpowiedzi>.md`. Komunikat podaje przerwę, rozmiar kontekstu, koszt wznowienia (zapis cache wg `.ai/platform/engine/tokens/kod/pricing.yaml`) i ścieżkę pliku. Taniej: nowa sesja z treścią pliku jako poleceniem. Wysłanie wiadomości jeszcze raz przechodzi do starej sesji. Dla tej samej ostatniej odpowiedzi modelu podsumowanie powstaje raz. Bez polecenia `claude`, przy błędzie API (np. limit 5 h) albo po 60 s wiadomość przechodzi od razu, z komunikatem dlaczego. Poniżej progów hook nic nie woła (< 200 ms). Wyłączenie: zmienna środowiskowa `CACHE_GUARD=0` przed startem sesji.
- **Próg kontekstu** (`.claude/hooks/kontekst-prog.py`, [HOM-1008](https://linear.app/pawel-linkshell-homelab/issue/HOM-1008)): po narzędziu, gdy kontekst sesji przekroczy 150 tys. tokenów, a potem co kolejne 50 tys. (i ponownie po kompakcji, która obniżyła kontekst), agent dostaje polecenie checkpointu i przekazania pracy, a Ty komunikat „Kontekst sesji: … tys. tokenów”.
- **Strażnik limitu** (`.claude/hooks/limit-guard.py`, HOM-183): po każdym narzędziu (najwyżej co 2 min) w sesji z kontekstem ponad 100 tys. tokenów prognozuje, za ile minut limit 5 h dojdzie do 100% (odczyty `claude-usage` z ostatniej godziny), i porównuje to z czasem potrzebnym na dokończenie zadania (z pliku postępu sesji). Gdy limit skończy się wcześniej, a cache nie przetrwa czekania na odnowienie, dokłada decyzję: przed PR `/compact`, od PR wzwyż przekazanie (handoff). Sesja w tle wykonuje ją sama (zamiast `/compact` robi handoff), w Twojej sesji pojawia się ostrzeżenie. Przypadki graniczne rozstrzyga Jev (8 s, inaczej `compact`). Każda zmiana decyzji trafia do `~/.local/state/claude-limit-guard/decisions.jsonl`; progi są w jednym miejscu na początku skryptu.
- **Kursor pracy** (`.claude/hooks/kursor.py`, [HOM-219](https://linear.app/pawel-linkshell-homelab/issue/HOM-219)): po `/clear` sesja ma nowy identyfikator, ale okno (proces Claude Code) zostaje. Po każdym narzędziu hook zapisuje dla okna zadanie HOM, nad którym agent pracuje: z polecenia Bash (pierwsze wystąpienie: temat commita, `--issue`, nazwa gałęzi lub worktree) albo z identyfikatora zadania w wywołaniu Linear. Treść edytowanych i czytanych plików się nie liczy. Gdy żadne nie pada, zadanie z gałęzi, na którą agent właśnie przeszedł. Do tego gałąź, katalog i transkrypt (`~/.local/state/claude-kursor/<pid>.json`). Krótkie „kontynuuj”, „dalej” albo „continue” dostaje w kontekście kursor tego okna: zadanie, gałąź, katalog i ostatnie zdanie agenta przed `/clear`, oraz listę innych żywych okien z ich zadaniami. „kontynuuj HOM-xx” wznawia wskazane zadanie i ostrzega, gdy pracuje nad nim inne okno (wtedy SendMessage zamiast drugiej pracy). Bez kursora agent wypisuje otwarte kursory i pyta jednym zdaniem, które wznowić; nie zgaduje.
- **Strażnik konfliktów PR** (`.claude/hooks/pr-watch.py`, HOM-197): gdy jakikolwiek PR trafi do `main`, każda sesja, której gałąź ma otwarty PR, dostaje przy najbliższym narzędziu krótką informację: co zostało scalone i czy jej PR dalej się scala, czy ma konflikt (wtedy od razu `git merge origin/main`, sprawdzenia, push). Skan działa w tle najwyżej co 90 s, bez sieci w samym hooku. PR z konfliktem, którego żadna sesja nie pilnuje od 30 min, trafia przez `handoff` (Sonnet) do nowej sesji, raz na stan `main`; PR Renovate są pomijane. Po każdym scaleniu skan przewija też główny katalog `/home/claude/homelab` do `main` (tylko gdy jest czysty i stoi na `main`), żeby nowe sesje miały aktualne hooki i karty. Działa to także wtedy, gdy skan uruchomi sesja z innego worktree, np. `main-ro` (HOM-647). Gdy ref `main` przesunięto bez plików, skan najpierw przywraca zgodność plików (HOM-720). Lokalnego `main` nie rusza się ręcznie (`git update-ref`): do porównań służy `origin/main`.
- **Powiadomienia i samonaprawa PR bez żywej sesji** (`pr-powiadomienia.timer` w CT 103, HOM-351): co 5 min ten sam skan działa też wtedy, gdy żadna sesja nie pracuje. Recenzje uruchamia `merge-guard`, nie ten timer (K7, [HOM-855](https://linear.app/pawel-linkshell-homelab/issue/HOM-855)). Szkic z zielonym CI od 20 min przegląd co 5 min oznacza jako gotowy (HOM-564); push w sesji niczego w tle już nie uruchamia ([HOM-856](https://linear.app/pawel-linkshell-homelab/issue/HOM-856)). Timer zbiera też wynik recenzji, której proces `pr-review --result` zginął. PR w konflikcie (bez Renovate, bez etykiety `hold`, bez żywej sesji na gałęzi) najpierw dostaje raz na stan `main` zwykły `git merge origin/main` w tymczasowym katalogu, bez Claude; konflikt samej daty `updated:` w kartach OKF rozstrzyga sterownik `okf` (nowsza data). Gdy merge i `run_checks.py` przejdą, idzie zwykły push (bez force); gdy nie, PR dostaje sesję naprawy (`handoff --model sonnet --domain conflict`). Każdy jej commit poza scaleniem ma temat w formacie Conventional Commits po angielsku, a push idzie tylko jako `check_forma.py commits && git push`, po ostatnim commicie (HOM-1884). Bez PASS „Orca review” na bieżącym commicie nie zostawia prośby o scalenie (HOM-2207). Na iPhone'a przez webhook Home Assistanta przychodzi: scalony PR (raz na PR, bez Renovate), PR naprawiony automatycznie, konflikt (raz na stan `main`), poddanie się na czerwonym CI i PR gotowy do scalenia (CI zielone, recenzja PASS). Czerwone CI wraca do agenta (HOM-397): sesja na gałęzi dostaje notatkę z logiem błędu, a bez sesji (i bez etykiety `hold`, HOM-2228) rusza `handoff --model sonnet --domain ci` z logiem, raz na commit; po 3 nieudanych próbach na tym samym PR zadanie dostaje etykietę `czeka-na-właściciela` i prośbę „Dla właściciela”. Opis i wdrożenie: [.ai/platform/engine/pr-flow/kod/README.md](../../engine/pr-flow/kod/README.md#powiadomienia-o-pr-hom-351).
- **Ustawienia CT 103** (`~/.claude/settings.json`, poza repo): Opus z poziomem `medium`, automatyczne kompaktowanie przy ok. 200 tys. tokenów, ukryte zbędne skille. Konektory Gmail, Drive i Claude Docs są wyłączone dla projektu homelab (włączysz je przez `/mcp`).
- **Review**: `merge-guard` daje 6 rund poprawek (razem z dodatkowymi najwyżej 11, potem jedna runda na każdą głowę z commitem poprawki, HOM-1203); ręcznie najwyżej 5 przebiegów `pr-review` na PR; potem decyzja właściciela.

## Ścieżki zadania przed startem ([HOM-391](https://linear.app/pawel-linkshell-homelab/issue/HOM-391))

`.ai/platform/engine/pr-flow/kod/affected-paths HOM-xx` podaje, które pliki repo zmieni zadanie, zanim ruszy sesja. Bez modelu, zawsze ten sam wynik dla tego samego tekstu:

- ścieżki wpisane w opis i „Agent notes” (istniejące albo nowy plik w istniejącym katalogu, sama nazwa pliku, gdy jest jedna w repo);
- mapa usług: nazwa stosu albo karty OKF jako słowo (zwykłe słowa, np. `nas`, `media`, `lab`, tylko w `kodzie`). Katalog stosu podaje `.ai/platform/services/smoke/kod/stosy.py`: `.ai/modules/<stos>/kod/` przed `deploy/<stos>/` ([HOM-1155](https://linear.app/pawel-linkshell-homelab/issue/HOM-1155));
- karta OKF, do której należy znaleziona ścieżka.

Każda ścieżka dostaje klasę scalania z `automerge` (lista z `.github/CODEOWNERS`): A, B, C albo „owner” (też plik compose, `Dockerfile` i `.env.example` stosu z klasy B); całe zadanie dostaje najostrzejszą. Lista celowo bywa za szeroka: nadmiar tylko zaostrza klasę. `--json` dla skryptów, `--log` zapisuje zdarzenie `planning.task.paths_computed` (dane `class`, `paths`) w dzienniku fabryki ([HOM-379](https://linear.app/pawel-linkshell-homelab/issue/HOM-379)); bez dziennika tylko ostrzega. Nadzorca uruchamia `affected-paths HOM-xx --json --log` tuż przed każdym `handoff-par` i zapisuje klasę przy kandydacie ([HOM-393](https://linear.app/pawel-linkshell-homelab/issue/HOM-393)). Nazwa agenta platformy (`.ai/platform/services/<usługa>/agent/`) dodaje jego kartę i jej `code_refs`.

## Macierz wykonywalności ([HOM-382](https://linear.app/pawel-linkshell-homelab/issue/HOM-382))

`.ai/platform/engine/pr-flow/kod/macierz` mówi dla każdego otwartego zadania, czy może ruszyć (`executable`), i dlaczego nie. Decyduje kod, bez modelu; te same wejścia dają ten sam wynik. Wejścia: Linear (zadania, etykiety, relacje „blocked by”), otwarte PR-y z plikami (`gh pr list`), żywe sesje (`sesje-stan --json`) i dziennik zdarzeń.

| Status | Kiedy |
|---|---|
| `blocked` | etykieta `czeka-na-właściciela`; zadanie „blocked by” nie jest Done ani Canceled i w dzienniku nie ma jego zmergowanego PR; niezmergowany PR zadania miał już 5 recenzji; zadanie zużyło budżet (niżej) |
| `running` | zadanie ma żywą sesję |
| `queue` | ścieżki zadania przecinają się z plikami otwartego PR innego zadania albo ze ścieżkami zadania żywej sesji |
| `ready` | nic z powyższych |

Ścieżki dają `affected-paths`: najpierw te wpisane w tekst i stosy z `deploy/`; dopiero gdy ich nie ma, `code_refs` wymienionej karty OKF lub folderu usługi. Katalogi najwyższego poziomu (`scripts/`, `deploy/**`) się nie liczą. Zadanie bez ścieżek nie koliduje (uwaga `no-paths`).

```bash
~/homelab/.ai/platform/engine/pr-flow/kod/macierz                 # wszystkie otwarte zadania
~/homelab/.ai/platform/engine/pr-flow/kod/macierz HOM-382 --json  # jeden wiersz
~/homelab/.ai/platform/engine/pr-flow/kod/macierz --save-inputs /tmp/wej.json   # zapisz wejścia
~/homelab/.ai/platform/engine/pr-flow/kod/macierz --inputs /tmp/wej.json        # odtwórz decyzję
```

Nadzorca bierze kandydatów tylko z `executable: true` i zapisuje w dzienniku zmienione decyzje (`TASK_READY`, `TASK_BLOCKED`).

### Odtwarzanie decyzji ([HOM-384](https://linear.app/pawel-linkshell-homelab/issue/HOM-384))

Zanim nowa wersja macierzy zacznie decydować, `macierz replay` sprawdza ją na historii. Działa bez sieci, bez modelu i bez hostów. Czyta dziennik zdarzeń i historię stanu zadań `~/.local/state/homelab/macierz-stan.jsonl`. Historię dopisuje co 30 min timer `ct103-macierz-stan.timer` (`macierz zapisz-stan`: zadania, etykiety, relacje, otwarte PR-y, sesje, ścieżki). Wpis równy poprzedniemu nie jest zapisywany.

Punkty odtwarzania to starty sesji (`RUN_STARTED`) i zapisane decyzje (`TASK_READY`, `TASK_BLOCKED`). W każdym punkcie skrypt odtwarza wejścia z tamtej chwili: zdarzenia sprzed niej i ostatni wpis historii. Gdy wpisu nie ma, zadanie dostaje pusty wiersz (liczony jako „bez stanu”), a sesje pochodzą z `RUN_STARTED` z ostatnich 4 h. Nowa wersja decyduje, a wynik pokazuje różnice:

| Rodzaj | Znaczenie |
|---|---|
| `start` | sesja ruszyła, a nowa wersja mówi „nie gotowe” |
| `decyzja` | zapisana wtedy decyzja różni się od decyzji nowej wersji |
| `wersje` | z `--bazowa REF`: wersja z gita i nowa wersja decydują inaczej (każdy punkt i każdy wpis historii) |

```bash
~/homelab/.ai/platform/engine/pr-flow/kod/macierz replay --od 2026-11-16                       # tekst
~/homelab/.ai/platform/engine/pr-flow/kod/macierz replay --od 2026-11-16 --bazowa origin/main --json
~/homelab/.ai/platform/engine/pr-flow/kod/macierz replay --od 2026-11-16 --wersja /tmp/macierz-nowa
```

Gdy zmienia się `.ai/platform/engine/pr-flow/kod/macierz` albo `pojemnosc`, `run_checks.py` uruchamia `.ai/platform/engine/checks/kod/check_macierz_replay.py`: odtwarzanie z ostatnich 14 dni z porównaniem do wersji z bazy PR. Różnice nie są błędem; opis PR je wyjaśnia. Błąd daje tylko awaria odtwarzania. Bez dziennika (CI GitHub, CT 104) sprawdzenie jest pomijane. Odtwarzanie wdrożeń i backupów jest poza zakresem.

### Budżet zadania ([HOM-392](https://linear.app/pawel-linkshell-homelab/issue/HOM-392))

Workflow Orca ogranicza próby tylko w jednym przebiegu (`onFail.max`, `loop.max`). Limit na całe zadanie liczy więc macierz z dziennika zdarzeń:

| Licznik | Skąd | Limit |
|---|---|---|
| przebiegi w CT 104 | zdarzenia `execution.orca_run.*` z rejestru przebiegów Orca (HOM-809: zadanie z pola `issue` przebiegu) oraz przebiegi na PR-ach zadania (`pr-review`, także `REVIEW_PASS`/`REVIEW_FAIL`); jeden przebieg liczy się raz | więcej niż 8 |
| koszt przebiegów | `costUsd` tych przebiegów (wycena API), znana część | więcej niż 5 USD |
| przebiegi bez kosztu | przebiegi, w których choć jeden krok nie ma znanego kosztu ([HOM-2009](https://linear.app/pawel-linkshell-homelab/issue/HOM-2009)); brak kosztu to nie 0 | więcej niż 1 |
| sesje w tle | `RUN_STARTED` zadania (handoff) | więcej niż 12 |

Limity są tuż ponad maksimum z danych HOM-75 (`task-cost`, 141 scalonych zadań z 16–22.11): przebiegi p99 4, max 6; koszt przebiegów p99 2,45 USD, max 2,89 USD; sesje p99 10, max 10. Zwykłe zadanie ich nie dotyka, tylko pętla.

Zadanie ponad limitem dostaje regułę `budget` (`blocked`) i trafia do kwarantanny: nadzorca w tym samym ticku dodaje etykietę `czeka-na-właściciela` i komentarz „Dla właściciela” z raportem: ostatnie przebiegi (workflow, wynik, krok, który padł, PR, commit, koszt), gdzie padało najczęściej, link do diffu dwóch ostatnich recenzowanych commitów. W dzienniku: `TASK_BLOCKED` z powodem i `OWNER_ASKED` z `why: budget`. Właściciel usuwa etykietę (nowy budżet) albo zamyka zadanie. Odpowiedź właściciela (`factory.owner_ask.answered`) zeruje liczniki: liczy się tylko to, co po niej.

```bash
~/homelab/.ai/platform/engine/pr-flow/kod/macierz --budzet            # liczniki wszystkich zadań z dziennika
~/homelab/.ai/platform/engine/pr-flow/kod/macierz --budzet HOM-392 --json
```

Przebiegi workflow trafiają do dziennika z rejestru Orca (`zdarzenia-hostow orca`, HOM-809).

## Macierz akcji: agent edytuje tylko swój Bounded Context ([HOM-395](https://linear.app/pawel-linkshell-homelab/issue/HOM-395))

Druga warstwa macierzy: nie „czy zadanie może ruszyć”, tylko „czy ta sesja może wykonać tę akcję na tym pliku”. Pilnuje tego hook `PreToolUse` [`.claude/hooks/macierz-akcji.py`](../../../../.claude/hooks/macierz-akcji.py): w CT 103 z `.claude/settings.json`, w CT 104 z ustawień zarządzanych (`/usr/local/lib/jev-gate/macierz-akcji.py`, instaluje `homelab-repo-sync` z `origin/main`).

**Rola sesji.** Sesja bez roli działa jak dotąd (hook niczego nie blokuje). Rolę daje pierwsze z:

1. zmienna `HOMELAB_ROLA` (i opcjonalnie `HOMELAB_ZADANIE`), np. w CT 104,
2. plik `rola` w katalogu zadania `~/.claude/jobs/<id>/` (pisze go `handoff --rola <rola>` zaraz po starcie),
3. plik `.claude/rola` w worktree (ignorowany przez git).

Plik zawiera nazwę roli albo JSON `{"rola": "poczta", "zadanie": "HOM-12"}`. Rola to usługa platformy (`.ai/platform/services/<usługa>/agent/agent.yaml`, ścieżki z `write_paths`, a bez nich `code_refs` karty usługi), domena (`.ai/domains/<domena>/domena.yaml`: ścieżki jej usług oraz każda karta z `domain: <domena>` i jej `code_refs`) albo wbudowana rola `zaleznosci`. Rolą jest też moduł (HOM-928): gdy istnieje `.ai/modules/<moduł>/agent/agent.yaml`, hook bierze ścieżki z niego (wygrywa plik modułu). Rola domeny obejmuje także moduły z listy `modules:` w `.ai/domains/<domena>/wiring.yaml` (HOM-2008) i usługi platformy, których `agent.yaml` ma `domain: <domena>`.

| Reguła | Co blokuje (tylko sesje z rolą) |
|---|---|
| `role-unknown` | rola bez definicji: każdą edycję w repo |
| `role-file` | Edit/Write własnego pliku roli `~/.claude/jobs/<id>/rola` |
| `bounded-context` | Edit/Write/MultiEdit/NotebookEdit pliku repo spoza ścieżek roli (pliki poza repo, np. pamięć, nie są sprawdzane) |
| `dependencies` | zmianę manifestu zależności (`requirements*.txt`, `pyproject.toml`, `package.json`, `Pipfile`, pliki blokad), `Dockerfile` instalujący nową paczkę i `npm/pip/yarn/pnpm/uv install|add <paczka>`; wolno tylko roli `zaleznosci` albo właścicielowi. `npm ci` i `pip install -r` z istniejącego pliku przechodzą |
| `pr-after-check` | `gh pr create`, gdy ostatnie sprawdzenie zadania w dzienniku to nie `CHECK_PASSED` (czyli przed zielonym `run_checks.py`); bez pliku dziennika (CT 104) reguła się nie stosuje |

Odmowa wraca do sesji z nazwą reguły i jest zdarzeniem `execution.action.denied` w dzienniku (dane: `rule`, `role`, `tool`, `target`). Bez dziennika (CT 104) ta sama linia trafia do `~/.local/state/homelab/macierz-akcji-odmowy.jsonl`.

**Strażnik odczytu (HOM-515).** Drugi hook `PreToolUse`, [`.claude/hooks/straznik-odczytu.py`](../../../../.claude/hooks/straznik-odczytu.py), pilnuje odczytu w sesji z tą samą rolą. Zakres odczytu roli to jej ścieżki zapisu, listy `context:` i `reference:` z `agent.yaml` (dla modułu z jego `agent/agent.yaml`), własne foldery `.ai/modules/<rola>/` i `.ai/platform/services/<rola>/` oraz zawsze `CLAUDE.md` i karty OKF fabryki (`.ai/okf/**`, `.ai/okf-format.md`). Read, Grep i Glob pliku repo spoza zakresu nie są blokowane. Sesja dostaje ostrzeżenie z nazwą agenta, do którego ta ścieżka należy („przekaż mu pytanie”). Katalog jest w zakresie, gdy zawiera dozwoloną ścieżkę, więc wyszukiwanie od korzenia repo przechodzi. Ze zmienną `HOMELAB_STRAZNIK=blokuj` odczyt jest odrzucany. Odczyty przez Bash (`cat`, `grep`) nie są sprawdzane. Działa w CT 103 (`.claude/settings.json`); w CT 104 jeszcze nie jest podpięty.

**Sekrety w treści wychodzącej (HOM-524).** Hook `PreToolUse` [`.claude/hooks/sekrety-wychodzace.py`](../../../../.claude/hooks/sekrety-wychodzace.py) zatrzymuje wywołanie, które publikuje tekst z wartością sekretu: `gh pr|issue create|edit|comment|review`, `gh api`, `.ai/platform/engine/pr-flow/kod/linear comment|create|update` oraz zapis komentarza lub zadania przez MCP Linear. Sprawdza treść polecenia, pliki podane w `--body-file`, `-F`, `-f` oraz pliki czytane w chwili uruchomienia: `--body "$(cat plik)"`, `$(<plik)`, `cat plik | gh pr comment 1 -F -`, `< plik`, `head`/`tail` (HOM-546), a także `sed`, `jq`, `awk`, `envsubst`, `xargs` i ścieżki względne po `cd katalog &&` (HOM-601). Ścieżka ze zmiennej (`$PLIK`) nie jest sprawdzana. Zapis MCP Linear jest sprawdzany dla każdego serwera Linear MCP. Reguły wartości (tokeny GitHub, Linear, Anthropic, klucze prywatne, JWT, tokeny PVE, hasła w URL, `NAZWA_TOKEN=wartość`) są w [`.ai/platform/engine/checks/kod/check_secrets.py`](../../engine/checks/kod/check_secrets.py). Nazwa zmiennej, ścieżka pliku i odwołanie (`$X`, `{{HOMEPAGE_VAR_X}}`) przechodzą. Powód odmowy pokazuje tylko 4 pierwsze znaki wartości. Polecenia `gh` są sprawdzane także pod kątem kwot, numerów rachunków i numerów umów ([HOM-2029](https://linear.app/pawel-linkshell-homelab/issue/HOM-2029), [`public_text.py`](../../engine/checks/kod/public_text.py)); powód podaje wtedy tylko rodzaj i numer wiersza, a plik zapisywany przez `cat > plik <<'EOF'` nie liczy się jako wysyłka. Działa w CT 103 (`.claude/settings.json`).

```bash
~/homelab/.ai/platform/engine/handoff/kod/handoff --issue HOM-12 --rola poczta --model sonnet "..."   # sesja z rolą
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie lista -n 20 | grep action.denied                  # odmowy
```

Hook to barierka dla współpracującego agenta, nie piaskownica: zapisów przez powłokę (`sed -i`, `>`) nie rozbiera; w CT 104 polecenia powłoki ocenia bramka Jev. Rolę `zaleznosci` nadaje tylko właściciel.

## Testy

`python3 .ai/platform/engine/handoff/kod/test_handoff.py` (udawany `claude`, nie startuje sesji), `python3 .ai/platform/engine/pr-flow/kod/test_linear.py` (udawane API Linear, bez sieci), `python3 .ai/platform/engine/pr-flow/kod/test_owner_inbox.py` (skrzynka, udawane API i `claude`), `python3 .ai/platform/engine/handoff/kod/test_sesje_stan.py` (stan sesji, udawane katalogi zadań i `claude`), `python3 .ai/platform/engine/pr-flow/kod/test_affected_paths.py` (ścieżki zadania, udawane repo), `python3 .ai/platform/engine/pr-flow/kod/test_macierz.py` (macierz wykonywalności, bez sieci), `python3 .claude/hooks/test_macierz_akcji.py` (macierz akcji, udawane repo i dziennik).
