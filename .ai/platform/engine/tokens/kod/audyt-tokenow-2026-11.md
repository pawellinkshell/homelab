# Audyt zużycia tokenów Claude — listopad 2026

Zadanie: [HOM-339](https://linear.app/pawel-linkshell-homelab/issue/HOM-339). Stan na 17.11.2026. Zakres: sesje Claude Code w CT 103 (rozmowy z właścicielem przez Remote Control, sesje przekazane `scripts/agent/handoff`, nadzorca `homelab-ea`), przebiegi w CT 104, usługi wołające `claude -p`, Linear i GitHub od strony tokenów.

## Najważniejsze w skrócie

1. **Limit tygodniowy jest na 86%**, a odnowi się dopiero w czwartek 19.11 o 15:00. Przy obecnym tempie (ok. 17% na dobę) skończy się w środę. `limit-guard` patrzy tylko na limit 5-godzinny, więc tego nie widzi.
2. **Wcześniejsze poprawki zadziałały.** Mediana kontekstu spadła z 214 tys. tokenów (11.11) do ok. 90 tys. (14–16.11). Zapisy cache po bezczynności spadły z ok. 20 USD dziennie do ok. 0,5 USD dziennie (`cache-guard`, HOM-179). Model jest przypięty, więc Fable już nie wraca.
3. **Teraz koszt to przede wszystkim liczba sesji, a nie ich rozmiar.** Od 14.11 sesje przekazane to 57% kosztu w CT 103 (138 sesji w 3,5 doby). Ok. 24% ich kosztu idzie na pierwsze 10 wywołań, czyli na rozpoznanie: pamięć, Linear, karty.
4. **Nadzorca `homelab-ea` kosztuje ok. 22 USD dziennie** (20% kosztu w CT 103 od 14.11). Każdy tick czyta od nowa ok. 117 tys. tokenów kontekstu. To największa pojedyncza pozycja do odzyskania.
5. **Recenzje PR w CT 104 kosztują ok. 178 USD tygodniowo.** 18 z 80 negatywnych recenzji (FAIL) dotyczyło wyłącznie języka opisu commita (reguły R8/R1). Prosty skrypt w `run_checks.py` wyłapałby to przed recenzją.
6. **Pomniejsze wycieki:** ładowanie schematów Linear MCP przez ToolSearch (ok. 30 USD tygodniowo), nieistniejące polecenie `claude ps`, które za każdym razem uruchamia nową sesję (ok. 8 USD tygodniowo), oraz `MEMORY.md` o rozmiarze 18,7 tys. znaków, wczytywany w każdej sesji.

Kwoty w USD to **szacunek po cennikach API**, a nie wydatek. Subskrypcja pokrywa to zużycie. Kwoty służą tylko do porównywania, bo limity subskrypcji rosną mniej więcej proporcjonalnie do tej wyceny. Realnym wydatkiem są tylko kredyty ponad limit, a te są wyłączone.

## Metoda

- **Źródło dla CT 103:** transkrypcje `~/.claude/projects/**/*.jsonl`. Każde wywołanie API występuje w kilku liniach, więc liczę je raz, po parze (`message.id`, `requestId`). Na wywołanie zapisuję: model, effort, tokeny wejścia, odczytu cache, zapisu cache (5 min i 1 h) i wyjścia, rozmiar kontekstu oraz klasę sesji.
- **Cennik** (USD za mln tokenów: wejście / wyjście / zapis cache 5 min / zapis cache 1 h / odczyt cache), ten sam co w `.ai/platform/engine/tokens/kod/task-cost`:
  - Opus: 4 / 20 / 5 / 8 / 0,2
  - Fable: 8 / 40 / 10 / 16 / 0,2
  - Sonnet: 2 / 10 / 2,5 / 4 / 0,1
  - Haiku: 1 / 5 / 1,25 / 2 / 0,05
- **Klasy sesji:**
  - rozmowa z właścicielem (`turnOrigin` human lub klient aplikacji)
  - sesja przekazana (log `~/.local/state/claude-handoff/log.jsonl` albo pierwszy prompt „Session HOM-…”)
  - nadzorca (`homelab-ea` albo sesja z pętlą `/loop`)
  - subagent
  - `claude -p`
- **Przebiegi CT 104:** `GET /runs` (308 przebiegów) i treść 80 recenzji FAIL.
- **Limity:** `/var/lib/claude-usage/usage.json` (kafelek „Claude: limity”) i `~/.local/state/claude-limit-guard/decisions.jsonl` (190 decyzji).
- **Okna czasowe:**
  - główne: 10–17.11
  - porównawcze: 3–10.11
  - „stan obecny”: od 14.11, po wdrożeniu poprawek z HOM-178/179/180

Skrypty audytu działały poza repozytorium, tylko do odczytu. Nie zapisywały ani nie wypisywały tokenów logowania.

## Wyniki

### Całość

| Okres | Wywołania API | Wycena | Uwagi |
|---|---|---|---|
| 3–10.11 (CT 103) | 4 726 | 347 USD | |
| 10–17.11 (CT 103) | 17 749 | 1 103 USD | w tym Fable 277 USD (10–12.11, przed przypięciem modelu) |
| 14–17.11 (CT 103) | 8 970 | 384 USD | ok. 110 USD na dobę |
| CT 104, 7 dni | 298 przebiegów `pr-review` od 12.11 | 178 USD | prawie wyłącznie recenzje |
| Usługi `claude -p` (Paperless, poczta, pytania) | kilkadziesiąt dziennie | < 1 USD na dobę | np. Paperless 17.11: 0,26 USD za 18 dokumentów |

Kafelek pokazuje 59,4 mln tokenów w CT 103 i 30,2 mln w CT 104 w ciągu 7 dni.

### Na co idą pieniądze w jednym wywołaniu

Od 10 do 17.11 suma w CT 103 dzieliła się tak:

- **odczyt cache: ok. 39%** — cały kontekst jest czytany przy każdym wywołaniu
- **zapis cache: ok. 37%** — każdy nowy token kontekstu jest zapisywany raz, po 2× cenie wejścia przy TTL 1 h, a cały kontekst jest zapisywany ponownie po bezczynności lub zmianie modelu
- **wyjście: ok. 24%**, w tym myślenie (thinking): 27% tokenów wyjścia
- wejście bez cache: poniżej 1%

Dźwignią jest więc **rozmiar kontekstu × liczba wywołań**, a nie długość odpowiedzi.

### Klasy sesji

| Klasa | 10–17.11 | % | Od 14.11 | % | Mediana kontekstu od 14.11 |
|---|---|---|---|---|---|
| Rozmowa z właścicielem | 608 USD | 55% | 81 USD | 21% | 113 tys. |
| Sesje przekazane | 405 USD | 37% | 221 USD | 57% | 68 tys. |
| Nadzorca `homelab-ea` | 79 USD | 7% | 77 USD | 20% | 117 tys. |
| Subagenci i inne | 11 USD | 1% | 6 USD | 2% | 26–33 tys. |

Przesunięcie jest wyraźne. Do 13.11 najdroższe były długie rozmowy z właścicielem: mediana kontekstu 133 tys., p90 321 tys., a najdroższa sesja doszła do 860 tys. Od 14.11 najdroższa jest liczba sesji przekazanych (do 4 równolegle, `handoff-par`) i stały koszt nadzorcy.

### Rozmiar kontekstu

| Kontekst wywołania | Udział w koszcie 10–17.11 | Udział od 14.11 |
|---|---|---|
| < 100 tys. | 30% | 51% |
| 100–150 tys. | 29% | 38% |
| 150–200 tys. | 15% | 12% |
| > 200 tys. | 25% | 0% |

Od 14.11 nie było ani jednego wywołania powyżej 200 tys. Reguła „przekaż sesję przy ~150 tys.” i `autoCompactWindow: 200000` działają.

### Sesje przekazane (od 14.11)

- 138 sesji. Mediana: 0,69 USD i 30 wywołań. p90: 4,71 USD.
- Kontekst startowy to ok. 32 tys. tokenów. Rozmowa przez Remote Control startuje z ok. 60 tys.
- **Pierwsze 10 wywołań to 24% kosztu sesji przekazanych (52 USD).** To rozpoznanie: plik pamięci, komentarze w Linear, karty OKF, `git fetch`, a często także ToolSearch ze schematami Linear.

| Domena i model | Sesje | Wycena | Średnio na sesję |
|---|---|---|---|
| impl · Opus | 40 | 143 USD | 3,57 USD |
| research · Opus | 11 | 32 USD | 2,88 USD |
| deploy · Opus | 10 | 9 USD | 0,94 USD |
| impl · Sonnet | 17 | 7 USD | 0,42 USD |
| deploy · Sonnet | 18 | 5 USD | 0,29 USD |
| docs · Sonnet | 10 | 4 USD | 0,43 USD |
| research · Sonnet | 8 | 4 USD | 0,45 USD |
| pozostałe (ops, conflict, ci, review) | 24 | 16 USD | 0,67 USD |

Sesje na Sonnecie kosztują średnio 6–8 razy mniej. Część z tej różnicy wynika z łatwiejszych zadań, nie tylko z ceny modelu.

### Nadzorca `homelab-ea`

- 1 760 wywołań od 14.11, mediana kontekstu 117 tys., effort high
- **ok. 22 USD na dobę**
- Pomiar z HOM-305: mediana ticka to 331 tys. tokenów (3 wywołania po ok. 110 tys.)
- Większość ticków kończy się stwierdzeniem, że nic nie trzeba robić, a mimo to za każdym razem czyta cały kontekst długiej sesji

### Bezczynność i cache

Zapis całego kontekstu od nowa po przerwie dłuższej niż TTL (1 h), liczony jako zapis powyżej 20 tys. tokenów:

| Okres | Zdarzenia | Wycena |
|---|---|---|
| 10–12.11 | 38 | ok. 60 USD |
| 13–17.11 (po `cache-guard`) | 7 | ok. 3 USD |

W całym tygodniu, licząc też mniejsze zapisy, nadmiarowy zapis cache wyniósł ok. 114 USD. 85 USD z tego to rozmowy z właścicielem, w większości przed 13.11. **`cache-guard` działa, nie wymaga zmian.**

Kompaktowania w tygodniu:

- rozmowy z właścicielem: 72
- sesje przekazane: 27
- nadzorca: 21
- jedna sesja (wyszukiwanie umiejętności w marketplace, 11–13.11): 27 razy, 75 USD

### Effort

Rozmowy z właścicielem i nadzorca działają na **high**, mimo że w `~/.claude/settings.json` jest `effortLevel: medium`. Wybór effortu w aplikacji (iOS, przeglądarka) nadpisuje ustawienie z pliku. Sesje przekazane działają na medium.

Pomiar nie pokazuje jednak, żeby high był wyraźnie droższy w jednym wywołaniu. Średnie wyjście na wywołanie Opusa wynosi 606 tokenów na high i 645 na medium. Różnica w koszcie bierze się z większych kontekstów rozmów, nie z poziomu effort. Wymuszenie medium jest więc zgodne z decyzją właściciela z 12.11, ale **oszczędność trzeba najpierw zmierzyć**, a nie zakładać.

### Narzędzia i co niosą w kontekście

Każdy wynik narzędzia zostaje w kontekście i jest czytany przy każdym kolejnym wywołaniu. Szacunek kosztu „noszenia” wyników w tygodniu 10–17.11 to ok. 184 USD. Główne pozycje:

| Narzędzie | Wywołania | Średni wynik | Uwagi |
|---|---|---|---|
| ToolSearch | 413 | 13,1 tys. znaków | głównie schematy Linear MCP, ok. 30 USD noszenia |
| WebFetch | — | 20 tys. znaków | rzadko, ale dużo naraz |
| Read | — | 6,3 tys. znaków | |
| Bash `sed -n` | — | 3,8 tys. znaków | |
| Linear MCP `save_issue` / `list_issues` | — | 2,7 / 2,8 tys. znaków | `save_issue` zwraca całe zadanie |
| `scripts/agent/linear` | — | 1,5 tys. znaków | tańszy odpowiednik MCP |
| `gh` | — | 0,6 tys. znaków | GitHub jest tani |

Dodatkowe obserwacje:

- **`claude ps`:** takie polecenie nie istnieje. Claude traktuje „ps” jako prompt i uruchamia nową sesję (2 wywołania, ok. 21 tys. kontekstu). W tygodniu było ok. 69 takich sesji, ok. 8 USD. Polecenie pojawia się w 105 transkrypcjach. Agenci używają go jako „listy sesji”, a właściwe narzędzia to `claude agents` i `scripts/agent/sesje-stan`. W części sesji w tle `claude` nie jest nawet na `PATH`.
- **Linear:** sesje często ładują schematy Linear MCP przez ToolSearch tylko po to, żeby dodać jeden komentarz. `scripts/agent/linear comment ID -f plik` robi to samo bez ładowania schematów.
- **GitHub:** odpowiedzi `gh` są małe, więc GitHub nie jest problemem tokenowym. Problem z GitHubem to minuty Actions (wyczerpane 13.11, osobny temat).

### Kontekst startowy

| Sesja | Pierwsze wywołanie | Co w tym jest |
|---|---|---|
| Rozmowa przez Remote Control | ok. 60 tys. (42,8 tys. z cache) | harness, schematy narzędzi `claude-code-remote` (ok. 25 tys., nie są odroczone), lista narzędzi odroczonych 6,7 tys. znaków, instrukcje MCP 3 tys. znaków, CLAUDE.md + MEMORY.md ok. 27,6 tys. znaków |
| Sesja przekazana | ok. 32 tys. | harness, CLAUDE.md + MEMORY.md ok. 27,6 tys. znaków, lista umiejętności 1,7 tys. znaków |
| Subagent | ok. 4 tys. | |

Na schematy narzędzi `claude-code-remote` nie mamy wpływu. Wpływ mamy na **CLAUDE.md** (7,6 tys. znaków) i **MEMORY.md** (18,7 tys. znaków, 125 linii, rośnie z każdym zadaniem).

`MEMORY.md` zawiera:

- 22 wpisy oznaczone „DONE”, czyli zamknięte sprawy
- 4 wpisy o tym samym (konflikty PR: `pr-conflicts-watch` dwa razy, `pr-conflicts-now`, `feedback-pr-conflicts`)
- długie opisy stanu, które powinny być w Linear albo w pliku wpisu, a nie w indeksie

Przy ok. 460 sesjach tygodniowo ten wspólny początek kosztuje ok. 50 USD tygodniowo (zapis raz na sesję plus odczyt w każdym wywołaniu). Około dwóch trzecich z tego to `MEMORY.md`.

### CT 104: recenzje PR

- Od 12.11 było 298 przebiegów, 177 USD. Mediana przebiegu: 2,23 USD na Fable (12.11), potem ok. 0,50 USD na Opusie (p90 0,84 USD).
- Przebieg to jedno wywołanie agenta. Ok. 105 tys. tokenów, prawie wszystko z cache. Ok. 5,4 tys. tokenów wyjścia (mediana).
- Zakres recenzji jest już przyrostowy: kolejne rundy czytają tylko `git diff P..HEAD` (HOM-190).
- 202 PR. Mediana to 1 przebieg na PR, maksimum 4. Limit 5 rund działa.
- **80 przebiegów zakończyło się FAIL (58 USD).** 27 z nich zawiera R8 lub R1 (język commita lub tekstu). **18 to FAIL wyłącznie z tego powodu**: 8,4 USD samych recenzji i do tego poprawki w sesjach. Ponieważ force push jest zabroniony, poprawka opisu commita oznacza czasem nowy PR (np. #375 → #376).
- Docs-only PR są recenzowane na Sonnecie (`model-routing`). Reszta jest na Opusie i tak powinno zostać: recenzja na Opusie znalazła realną lukę w HOM-82.

Przebiegi w CT 104 korzystają z tej samej subskrypcji, więc ich ok. 178 USD tygodniowo to ok. 15–20% wspólnego limitu tygodniowego.

### Limity subskrypcji

- **Limit 5-godzinny** (z `limit-guard`): maksimum 92% (13.11), 91% (15.11), 80% (14.11). Od 16.11 najwyżej 50%. Na 190 decyzji `limit-guard` tylko dwie nie brzmiały „continue” (jeden `handoff`, jeden `compact`, oba 14.11).
- **Limit tygodniowy: 86% we wtorek 17.11 o 13:22**, odnowienie w czwartek 19.11 o 15:00. Tydzień liczony jest od czwartku 12.11 o 15:00. To średnio ok. 17,5% na dobę, więc przy tym tempie limit skończy się w środę rano. Kredyty są wyłączone, więc po przekroczeniu sesje i przebiegi CT 104 staną do czwartku.
- `limit-guard` i `handoff-par` (dzienny limit 100 sesji) nie biorą limitu tygodniowego pod uwagę. Kafelek go pokazuje, ale nikt na niego automatycznie nie reaguje.

### Usługi `claude -p`

Paperless (`terminy`, `ocr_ai`), poczta (`odsiew`, noclegi) i asystent głosowy (`pytania`) mają już dobre ustawienia:

- `--tools ""`
- własny `--system-prompt`
- `--setting-sources ""` i `--strict-mcp-config`
- tani model (Sonnet albo Haiku)
- dzienne limity wywołań

Razem to mniej niż 1% zużycia. Brakuje tylko wspólnego dziennika kosztów. Paperless liczy koszt w `/opt/paperless/stan/claude.json`, pozostałe usługi go nie zapisują.

### Poza zakresem

Jev działa na OpenRouterze, nie na subskrypcji Claude, więc nie wlicza się do tych limitów (decyzja właściciela z 13.11).

## Co już działa (nie ruszać)

- Przypięty model i effort medium w sesjach przekazanych i w CT 104 (HOM-178)
- `cache-guard` (HOM-179): zapis po bezczynności spadł ok. 40 razy
- Limit 5 rund recenzji i przyrostowa recenzja (HOM-180, HOM-186, HOM-190)
- Sprawdzanie stanu bez agenta: `ssh pve-op`, `sesje-stan` (HOM-305)
- `autoCompactWindow: 200000` i przekazywanie sesji przy ~150 tys.
- Usługi `claude -p` bez narzędzi i z limitami

## Rekomendacje

Kolejność według zysku i ryzyka. „Klasa” oznacza klasę zmiany w repozytorium (A: agent scala sam, C: tylko właściciel). Kwoty są szacunkiem po cenach API dla obecnego tempa (od 14.11).

| # | Zmiana | Zysk | Ryzyko | Klasa | Zadanie |
|---|---|---|---|---|---|
| 1 | Limit tygodniowy w `limit-guard` i `handoff-par`: wyhamowanie nowych sesji, Sonnet zamiast Opusa i pierwszeństwo dla zadań pilnych, gdy prognoza mówi „koniec przed odnowieniem” | chroni przed przestojem do czwartku | niskie | C | [HOM-340](https://linear.app/pawel-linkshell-homelab/issue/HOM-340) |
| 2 | Nadzorca bez stałej sesji: tick jako skrypt (`sesje-stan` z timera), Claude uruchamiany tylko wtedy, gdy jest decyzja do podjęcia, w krótkiej sesji na Sonnecie z małym kontekstem | ok. 15–20 USD na dobę (14–18% kosztu CT 103) | średnie: trzeba odtworzyć logikę kolejki | C | [HOM-341](https://linear.app/pawel-linkshell-homelab/issue/HOM-341) |
| 3 | Sprawdzenie języka commitów (angielski, `HOM-xx`) w `run_checks.py` i w CI, przed recenzją PR | ok. 18 recenzji FAIL mniej na 5 dni (stan od 12.11), mniej poprawek i zastępczych PR | niskie | C | [HOM-342](https://linear.app/pawel-linkshell-homelab/issue/HOM-342) |
| 4 | Tańszy start sesji przekazanej: prompt `handoff` zawiera już stan (ostatni komentarz Linear, plik pamięci, ścieżkę worktree), a sesja nie szuka go sama; Sonnet dla `research` bez decyzji projektowych i dla `deploy` z gotowym planem | ok. 5–10 USD na dobę | niskie–średnie: Sonnet musi przejść ocenę `agent-eval` | C | [HOM-343](https://linear.app/pawel-linkshell-homelab/issue/HOM-343) |
| 5 | Linear przez `scripts/agent/linear` zamiast MCP w sesjach (reguła w karcie i w `CLAUDE.md`), MCP tylko do rzeczy, których CLI nie umie | ok. 4 USD na dobę, krótszy kontekst | niskie | A (karta) / C (`CLAUDE.md`) | [HOM-344](https://linear.app/pawel-linkshell-homelab/issue/HOM-344) |
| 6 | Porządki w `MEMORY.md`: usunięcie wpisów „DONE” i duplikatów, jedna linia ≤ 120 znaków na wpis, stan spraw w Linear; cel ≤ 9 tys. znaków | ok. 2–3 USD na dobę, każda sesja | niskie | pamięć agenta (poza repo) | [HOM-345](https://linear.app/pawel-linkshell-homelab/issue/HOM-345) |
| 7 | Hook PreToolUse blokujący `claude ps` ze wskazaniem `sesje-stan` / `claude agents`; `claude` na `PATH` w sesjach w tle | ok. 1 USD na dobę, mniej zamieszania | niskie | C | [HOM-346](https://linear.app/pawel-linkshell-homelab/issue/HOM-346) |
| 8 | Effort: `CLAUDE_CODE_EFFORT_LEVEL=medium` także dla sesji z aplikacji (zmienna środowiskowa ma pierwszeństwo przed wyborem w aplikacji) i pomiar przez tydzień przed i po | do zmierzenia; pomiar nie potwierdza dużej różnicy | niskie | C | [HOM-347](https://linear.app/pawel-linkshell-homelab/issue/HOM-347) |
| 9 | Siatka bezpieczeństwa na duże wyniki: niższy `BASH_MAX_OUTPUT_LENGTH` (np. 15 000 zamiast 30 000) i limit `CLAUDE_CODE_FILE_READ_MAX_OUTPUT_TOKENS` | mały, ale chroni przed pojedynczymi wybuchami kontekstu | niskie: obcięty wynik czasem trzeba czytać drugi raz | C | w [HOM-347](https://linear.app/pawel-linkshell-homelab/issue/HOM-347) |
| 10 | Wspólny dziennik kosztów dla usług `claude -p` (jeden plik JSONL na usługę, czytany przez `claude-usage`) | widoczność, nie oszczędność | niskie | A/B | [HOM-348](https://linear.app/pawel-linkshell-homelab/issue/HOM-348) |

### Czego nie polecam

- **Sonnet do recenzji kodu w CT 104.** Recenzje na Opusie łapią realne błędy, a przebieg kosztuje tylko ok. 0,5 USD. Łatwiej zmniejszyć liczbę rund (punkt 3).
- **Krótszy TTL cache w rozmowach.** Przy 1 h pojedyncza przerwa nie zeruje cache, a `cache-guard` pilnuje przerw dłuższych.
- **Zmiana wzorca „kod zamiast wywołań MCP” (code execution with MCP).** Anthropic podaje spadek ze 150 tys. do 2 tys. tokenów, ale w zadaniu przenoszącym dużo danych między usługami. Tutaj taki odpowiednik już istnieje: CLI `scripts/agent/linear`, `gh`, `pve-op`. Wystarczy z niego korzystać (punkt 5).
- **Ręczne `/compact` w środku zadania „na zapas”.** Każde kompaktowanie to jedno drogie wywołanie na pełnym kontekście i nowy zapis cache. Lepiej skończyć zadanie i przekazać sesję.

## Dobre praktyki ze źródeł

- **Kontekst jako budżet.** Model ma ograniczoną uwagę: celem jest najmniejszy zestaw tokenów o dużej wartości. Dane należy ładować w chwili potrzeby, a długie zadania dzielić na sesje lub subagentów z czystym kontekstem i notatkami poza kontekstem. Odpowiada to przekazywaniu sesji i plikom pamięci. ([Anthropic: Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents))
- **Narzędzia zwracają mało i konkretnie:** filtrowanie, obcinanie, parametr liczby rekordów, jasne komunikaty błędów. Agent nie powinien mieć wielu nakładających się narzędzi. Dotyczy to `scripts/agent/linear` i innych skryptów agenta. ([Anthropic: Writing effective tools for agents](https://www.anthropic.com/engineering/writing-tools-for-agents))
- **Kod zamiast przepychania danych przez kontekst** daje duży zysk przy dużych danych. ([Anthropic: Code execution with MCP](https://www.anthropic.com/engineering/code-execution-with-mcp), niezależny pomiar 78,5%: [AIMultiple](https://aimultiple.com/de/code-execution-with-mcp))
- **Prompt caching:** stały początek promptu, unikanie zmian modelu i narzędzi w trakcie sesji, TTL 1 h przy przerwach. ([Anthropic: Prompt caching](https://platform.claude.com/en/docs/build-with-claude/prompt-caching), [Claude Code: Prompt caching](https://code.claude.com/docs/en/prompt-caching))
- **Claude Code:**
  - `CLAUDE.md` poniżej ok. 200 linii
  - `/context` i `/usage` do kontroli
  - instrukcje kompaktowania w `CLAUDE.md`
  - CLI zamiast serwerów MCP tam, gdzie się da
  - hook PreToolUse do filtrowania dużych wyników
  - zmienne `BASH_MAX_OUTPUT_LENGTH`, `CLAUDE_CODE_FILE_READ_MAX_OUTPUT_TOKENS`, `CLAUDE_CODE_EFFORT_LEVEL`, `maxEffortLevel`

  ([Claude Code: Costs](https://code.claude.com/docs/en/costs), [Settings](https://code.claude.com/docs/en/settings), [Environment variables](https://code.claude.com/docs/en/env-vars), [Model configuration](https://code.claude.com/docs/en/model-config))
- **Odroczone ładowanie narzędzi (Tool Search)** oszczędza dziesiątki tysięcy tokenów na starcie, ale każde załadowanie schematu kosztuje. Opłaca się tylko przy rzadko używanych narzędziach. ([dev.to: MCP vs CLI](https://dev.to/gentic_news/mcp-vs-cli-debate-resolved-by-anthropics-code-mode-987-token-drop-43ha), [getmaxim.ai](https://www.getmaxim.ai/articles/how-to-reduce-mcp-tool-call-token-costs-50-with-code-mode/))

## Jak powtórzyć pomiar

- **Koszt zadań:** `http://192.168.51.15:8770/tasks.json` (timer `task-cost`, codziennie) i cotygodniowy komentarz w HOM-75.
- **Limity:** kafelek „Claude: limity” (`/var/lib/claude-usage/usage.json`) oraz `~/.local/state/claude-limit-guard/decisions.jsonl`.
- **Nadzorca:** `scripts/agent/sesje-stan ticks <transkrypcje nadzorcy>.jsonl --since <data>`.
- **Przebiegi CT 104:** `GET "/runs?limit=100"` (`costUsd`, `workflow`, `status`).
- **Następny audyt:** tydzień po wdrożeniu punktów 1–4, w tych samych podziałach (klasa, kontekst, domena), żeby porównać z liczbami z tego raportu.
