# Audyt AAG i OKF Agent Memory (listopad 2026)

> **Stan:** 27 listopada 2026 r. Zadanie: [HOM-693](https://linear.app/pawel-linkshell-homelab/issue/HOM-693), część [HOM-692](https://linear.app/pawel-linkshell-homelab/issue/HOM-692). To audyt i rekomendacja, nie wdrożenie. Decyzja (propozycja): karta [`decisions/aag-okf-audit`](https://github.com/pawellinkshell/homelab/blob/main/.ai/okf/decisions/aag-okf-audit.md).

**Badana wersja:** [`okf-memory/okf-agent-memory`](https://github.com/okf-memory/okf-agent-memory) commit `74e5863fee02caac5ee1476f97efaa0e8bdf3764` (21.11.2026, „chore(release): prepare v0.9.0 with OKF v0.3”), czyli tag `v0.9.0`. Tę samą wersję `okf` mamy w CT 103 (`scripts/agent/node-update`, `OKF_VERSION=v0.9.0`). Pliki pobrałem przez `gh api` do pustego katalogu roboczego i traktowałem jak dane. Nie uruchamiałem kodu ani skryptów z repo.

## Najważniejsze w skrócie

1. **Deklarowane oszczędności AAG są zawyżone.** RFC obiecuje 78–85% mniej tokenów. Na przykładach z samego repo tokenizer Claude daje **32% na przykładzie z RFC i 49,5% na zestawie reguł z benchmarku** (806 → 407 tokenów).
2. **Zwięzły angielski wygrywa z AAG.** Te same reguły co w wersji AAG, napisane krótkim angielskim, mają **271 tokenów, czyli o 33% mniej niż AAG**. Nawet wersja, która zachowuje wszystkie reguły z prozy (AAG kilka gubi), ma 316 tokenów. Oszczędność bierze się ze skrócenia tekstu, a nie ze składni AAG.
3. **Benchmark upstream nie mierzy tokenów.** „Tokeny wejścia” to `liczba znaków / 3,9`, a „tokeny wyjścia” to liczba fragmentów strumienia. Ten przelicznik zaniża AAG o 45%, a prozę o 19%. Przez to wynik wychodzi na korzyść AAG.
4. **OKF (pobieranie wiedzy na żądanie) oszczędza naprawdę, ale mniej, niż podaje upstream.** Sam pobrany fragment jest o 81% mniejszy od pełnej dokumentacji (5010 → 946 tokenów). Benchmark pomija jednak schematy narzędzi MCP. Dla dwóch narzędzi (`okf_search`, `okf_show`) to 2044 tokeny, a oszczędność spada do 40%. Dla wszystkich 7 narzędzi to 5199 tokenów i wychodzi **23% więcej** niż przy pełnej dokumentacji. Benchmark pomija też dodatkowe wywołanie modelu na wyszukanie.
5. **„Deterministyczne” zasady AAG to tylko tekst.** Żaden mechanizm nie wykonuje `ON`/`IF`/`ASSERT`, a model czyta je jak zwykłą instrukcję. Linter sprawdza kilka heurystyk i nie parsuje gramatyki EBNF z RFC. Reguła `AAG-004` znaczy w RFC co innego niż w kodzie.
6. **Licencja MIT, aktywny projekt, jeden główny autor.** Licencja pozwala nam używać kodu i kopiować pomysły (z zachowaniem informacji o licencji przy kopiowaniu kodu). Projekt wydaje często, a 219 z ok. 246 commitów ma jeden autor.
7. **ARG, ACG, ATG i AMG nie są standardami upstream.** W repo nie ma tych nazw. Najbliższe odpowiedniki opisuję niżej.

**Rekomendacja:** nie przepisywać `CLAUDE.md` ani kart na AAG na podstawie liczb upstream. Najpierw zmierzyć to w HOM-695 na naszych zadaniach, z „zwięzłym angielskim” jako osobnym wariantem. OKF i `okf` zostają bez zmian (decyzja `knowledge-tools`).

## Gramatyka AAG (RFC v0.1, status „Draft”)

Źródło: `docs/spec/AGENT_ACTION_GRAMMAR_RFC.md` w badanym commicie.

**Składnia.** Plik Markdown z sekcjami `## …`. Są trzy rodzaje instrukcji:

- **Reguła stała:** `- MUST|MUST NOT|NEVER|PREFER|ALWAYS|SHOULD|MAY <tekst>`. Słowa pochodzą z RFC 2119. `PREFER A OVER B` ustala kolejność wyboru.
- **Strażnik zdarzenia:** `- ON <zdarzenie>(<argumenty>):`, a pod nim wcięte `IF <warunek> => <akcja>`. Warunki można łączyć przez `&&`, `||` i `|` oraz negować przez `!`. Akcja to wywołanie narzędzia `nazwa(k=v)`, `STOP("…")` albo `HARD STOP`.
- **Bramka końcowa:** numerowane kroki, `ASSERT(<a> <op> <b>, ELSE=<akcja>)`.

Pięć operatorów: zakres `@ścieżka/`, zdarzenie `ON`, implikacja `=>`, asercja `ASSERT()` i negacja `!`/`NEVER`.

**Semantyka.** Zapis jest opisowy, nie wykonywalny. Strażniki sprawdza się od góry do dołu. `STOP` oznacza: zatrzymaj się i zapytaj użytkownika. Nieudany `ASSERT` każe wykonać akcję `ELSE` i sprawdzić ponownie. Nie ma określonej semantyki dla konfliktu reguł (np. dwa pasujące zakresy, `MUST` i `NEVER` naraz), priorytetu ani dziedziczenia poza „katalog obejmuje podkatalogi”. Nazwy zdarzeń (`edit`, `read`, `create`, `user_query`, `first_visit`) to tylko konwencja. Narzędzia agentów (Claude Code, Codex, Cursor) nie emitują takich zdarzeń.

**Zakresy.** `@ścieżka/` obejmuje cały katalog, `@ścieżka/plik` jeden plik, `@ścieżka/*` bezpośrednie dzieci. Kropki, znaki `@` w środku ścieżki (`@clients/@id` w przykładzie z RFC) i globy `**` nie są zdefiniowane.

**Budżet.** Reguła `AAG-005` ogranicza blok między `<!-- BEGIN OKF AGENT MEMORY -->` a `<!-- END … -->` do 400 tokenów. Linter liczy je szacunkiem `max(bajty/4, słowa×1,2)`, a nie tokenizerem.

### Ograniczenia i niespójności

- **Brak wykonawcy.** README i RFC piszą o „deterministic state gate”. W kodzie nie ma niczego, co wykonuje `ON`/`IF`/`ASSERT`. O przestrzeganiu reguł decyduje model, tak samo jak przy prozie.
- **Linter nie parsuje gramatyki** (`pkg/okf/aag/linter.go`). Sprawdza tylko:
    - `AAG-001`: brak znaków spoza ASCII;
    - `AAG-002`: czy linia `- …` w sekcji z „constraints”, „invariants” albo „rfc 2119” w nagłówku, lub z nagłówkiem zaczynającym się od „1.”, zaczyna się od słowa modalnego albo `!`;
    - `AAG-003`: czy w linii z `okf_` albo `tool_` jest tyle samo nawiasów otwierających co zamykających;
    - `AAG-004`: czy jest Mermaid w „sekcji 0”;
    - `AAG-005`: budżet.
- **`AAG-004` znaczy co innego w RFC i w kodzie.** RFC: „UnreachableGuard”, czyli sprzeczne warunki to błąd. Kod: `RuleMermaidFormat`, czyli wymóg Mermaid w sekcji 0. Sprzecznych warunków nic nie sprawdza.
- **Przykład z RFC łamie własną regułę.** Kanoniczny przykład §6.1 ma w nagłówku półpauzę „—” (U+2014), więc nie przechodzi `AAG-001`. Według tokenizera Claude ma też 481–487 tokenów, czyli przekracza budżet 400 z `AAG-005`. Linter tego nie wykryje, bo szacuje 263.
- **Twierdzenie „operator = dokładnie 1 token BPE”** zależy od tokenizera i kontekstu. Zmierzone teksty AAG mają ok. 2,2 bajtu na token, a proza ok. 3,2. Krótkie symbole nie są więc tanie w tokenach (szczegóły w tabeli niżej).
- **Utrata treści.** `AAG_RULES.md` z benchmarku nie jest odpowiednikiem `PROSE_RULES.md`. Brakuje m.in. „nigdy nie używaj ponownie nonce”, „pełna obsługa błędów w Go” i „oznacz treść jako wygenerowaną przez AI”. Część „oszczędności” to po prostu usunięte reguły.

## Licencja, zgodność, utrzymanie

| Pytanie | Ustalenie |
|---|---|
| Licencja | MIT („Copyright (c) 2026 sknr and the OKF Memory Contributors”, plik `LICENSE` w badanym commicie). Nasze repo nie ma pliku licencji (prywatne). MIT pozwala używać, zmieniać i kopiować. Przy kopiowaniu większych fragmentów kodu dołączamy tekst licencji. Pomysły i nasze własne teksty AAG nie wymagają niczego. **Zgodna.** |
| Zgodność z modelami | AAG to zwykły tekst, więc każdy model go przeczyta, ale żaden nie był na nim uczony. Upstream podaje wyniki dla Opus 5, GPT-5.6, Qwen i Gemma tylko z własnego benchmarku (zarzuty niżej). Własnych testów jakości nie robiłem (to zakres HOM-695). |
| Zgodność z narzędziami | Jeden plik `AGENTS.md` z dowiązaniami `CLAUDE.md`, `.cursorrules`, `.windsurfrules` i `.github/copilot-instructions.md`. U nas `CLAUDE.md` jest plikiem klasy C z regułami po polsku i angielsku. Dowiązanie zmienia proces zatwierdzania. MCP `okf` działa u nas od HOM-452 (narzędzia zapisu są zablokowane w `.claude/settings.json`). |
| Utrzymanie | Repo założone 5.09.2026, 876 gwiazdek. Wydania: v0.7.0 20.10, v0.7.1 27.10, v0.7.2 28.10, v0.8.0 05.11, v0.9.0 21.11. W ostatnim miesiącu było 23 commity. Otwarte zgłoszenia: 4 (m.in. #69 i #70 o walidacji linków w OKF v0.3). Główny autor `sknr` ma 219 commitów, kolejny jest bot `google-labs-jules` z 12. Ryzyko: jeden opiekun i zmiany formatu między wydaniami (v0.9.0 przeszło na OKF v0.3). |
| OKF | README mówi o „Google OKF v0.2”, a v0.9.0 wprowadza OKF v0.3. RFC AAG i DMAA wciąż odwołują się do v0.2. |

## Weryfikacja deklaracji o tokenach

### Metoda

- **Tokenizer Claude.** Na API zgodnie z decyzją [`ai-subscription-only`](https://github.com/pawellinkshell/homelab/blob/main/.ai/okf/decisions/ai-subscription-only.md) nie mamy klucza pay-as-you-go, więc nie użyłem `count_tokens`. Zamiast tego liczyłem różnicę w `claude -p` z subskrypcji:
    - wywołanie: `--system-prompt "Reply OK." --tools "" --output-format json`, w pustym katalogu, prompt `<doc>\n{tekst}\n</doc>\nReply with the single word OK.`;
    - liczba tokenów tekstu = `input + cache_creation + cache_read` minus to samo dla pustego `{tekst}`.
- **Modele.** Claude Haiku 5.5 i Sonnet 5.5 dały te same liczby z dokładnością do ±9 tokenów, więc mają ten sam tokenizer.
- **Szum pomiaru.**
    - Kontekst bazowy CLI był dwumodalny: ok. 8,4 tys. albo ok. 93,1 tys. tokenów (stała różnica 84 723–84 725). Każdy pomiar odjąłem od bazy w tym samym trybie.
    - Różnice poniżej ok. 10 tokenów nie są istotne.
    - Trzy krótkie przykłady z RFC zmierzyłem jeszcze raz jako 20 kopii w jednym wywołaniu.
- **tiktoken** (`cl100k_base`, `o200k_base`) dla porównania. Instalację `pip install tiktoken` zatrzymała bramka bezpieczeństwa Jev (HOM-74), więc nie ma liczb z tokenizerów OpenAI.
- **Heurystyki upstream** odtworzone 1:1 z kodu:
    - `okf-benchmark`: `len/3,9` (`cmd/okf-benchmark/main.go:589`);
    - linter: `max(bajty/4, słowa×1,2)` (`pkg/okf/aag/linter.go`, `EstimateTokens`).
- **Koszt.** 41 wywołań `claude -p`. Wycena CLI po cenniku API to 0,73 USD, ale idzie to z subskrypcji, więc faktyczny wydatek wynosi 0 USD. Limit zadania (2 USD) zachowany.
- **Teksty.** Pliki upstream z badanego commitu oraz moje dwa warianty „zwięzłego angielskiego” (dodatek A).

### Surowe liczby

Tokeny Claude to wynik Haiku/Sonnet. Kolumna „/3,9” to liczba, którą zgłosiłby benchmark upstream.

| Tekst | Bajty | /3,9 | Lint | Claude Haiku / Sonnet |
|---|---:|---:|---:|---:|
| RFC §1, proza | 138 | 35 | 35 | 53 / 44; ×20: 47,0 na kopię |
| RFC §1, AAG | 70 | 17 | 18 | 30 / 34; ×20: 32,0 na kopię |
| RFC §1, zwięzły angielski (mój) | 68 | 17 | 17 | 28 / 24; ×20: 25,2 na kopię |
| Warstwa 1: `PROSE_RULES.md` | 2546 | 652 | 637 | 807 / 806 |
| Warstwa 1: `AAG_RULES.md` | 883 | 226 | 221 | 409 / 406 |
| Warstwa 1: zwięzły angielski, treść jak AAG (mój) | 618 | 158 | 155 | 273 / 270 |
| Warstwa 1: zwięzły angielski, cała treść prozy (mój) | 842 | 215 | 211 | 321 / 312 |
| RFC §6.1, pełny przykład AAG | 1053 | 269 | 263 | 487 / 481 |
| Warstwa 2: prompt z pełną dokumentacją (`MONOLITH_DOCS.md` + wstęp) | 11615 | 2977 | 2904 | 5013 / 5008 |
| Warstwa 2: prompt z jednym pojęciem OKF (`security/encryption-policy.md` + wstęp) | 2148 | 550 | 537 | 947 / 946 |
| Schematy MCP `okf_search` + `okf_show` (`pkg/okf/schemas/tools.json`) | 5464 | 1401 | 1366 | 2045 / 2044 |
| Schematy MCP, wszystkie 7 narzędzi | 13905 | 3565 | 3477 | 5200 / 5198 |
| Dla skali: nasz `CLAUDE.md` | 9125 | 2319 | 2281 | 3733 / 3733 |

### Deklaracje a pomiar

| Deklaracja upstream | Źródło | Pomiar (Claude) | Ocena |
|---|---|---|---|
| Przykład z RFC: proza ~38 tok., AAG ~12 tok., −68% | RFC §1 | 47 → 32 tok., **−32%**. Zwięzły angielski: 25 tok., −46% | **nie potwierdza się** |
| AAG daje 78–85% mniej tokenów | RFC §1, §7, README | najlepszy przypadek: −49,5% (warstwa 1) | **nie potwierdza się** |
| RFC §7, tabela wierszy 1–3 (68/14, 92/19, 114/24) | RFC §7 | brak tekstów źródłowych | **nie da się sprawdzić** |
| RFC §7: „pełny zestaw instrukcji” AAG = 132 tok. | RFC §7 | przykład §6.1: 481–487 tok. (3,7× więcej) | **nie potwierdza się** |
| Warstwa 1: proza ~650 → AAG ~210 tok. (−59,5% do −60,7%) | `benchmarks/README.md`, raporty | 806 → 407, **−49,5%**. Zwięzły angielski z tą samą treścią: 271 (−66% wobec prozy, −33% wobec AAG) | **częściowo:** jest spadek, ale mniejszy, i bierze się ze skrócenia, a nie z AAG |
| Warstwa 2: 3055 → 627 tok., −79,5% | raporty benchmarku | sama treść: 5010 → 946, **−81%** | **potwierdza się** dla samej treści |
| „Slashes token bloat by 80%” | opis repo, README | z 2 schematami MCP: −40%. Z 7 schematami: **+23%**. Bez dodatkowego wywołania modelu i wyników `okf_search` | **nie potwierdza się** dla pełnego koszyka |
| Przestrzeganie reguł: AAG 5/5, proza 1/5 (Opus 5) | `BENCHMARK_RESULTS_DMAA_anthropic_claude-opus-5.md` | przebieg prozy zwrócił **0 tokenów** (brak odpowiedzi po 7,16 s), a mimo to dostał 1/5. Przy pustej odpowiedzi to błąd wywołania, a nie słabe przestrzeganie reguł | **wynik niewiarygodny** |
| Szybszy czas do pierwszego tokenu (TTFT) | README | w raporcie Opus 5 AAG ma TTFT 0,6× (wolniej), a cały stos 0,9× | **sam raport temu przeczy** |

**Błąd przelicznika upstream** (wynik `/3,9` wobec tokenizera Claude):

| Tekst | Zaniżenie |
|---|---:|
| proza | −19% |
| `AAG_RULES.md` | −45% |
| przykład §6.1 | −44% |
| pełna dokumentacja | −41% |
| schematy JSON | −31% |
| `CLAUDE.md` z polskimi znakami | −38% |

Gęste symbole, JSON i polskie znaki dają mniej bajtów na token, więc heurystyka znakowa najbardziej faworyzuje właśnie AAG.

### Czego benchmark upstream nie liczy

- **Prompt caching.** Stały prefiks (`CLAUDE.md`, schematy narzędzi) po pierwszym wywołaniu kosztuje ok. 0,1 ceny wejścia. Treść dociągana w trakcie trafia do cache dopiero od następnego wywołania. Dlatego „tokeny na turę” bez podziału na cache odczyt/zapis nie przekładają się na koszt.
- **Dodatkowe wywołania modelu** przy pobieraniu na żądanie (`okf_search` → `okf_show` → odpowiedź) i tokeny wyników wyszukiwania.
- **Tokeny wyjścia.** Benchmark liczy fragmenty strumienia, a nie tokeny. Rozumowania (thinking) nie odróżnia.
- **Powtórzenia i porażki.** HOM-692 mierzy tokeny na *udane* zadanie. Przy jednym przebiegu na wariant upstream nie ma wariancji, a temperatura wynosi 0,1.

## ARG, ACG, ATG, AMG

Tych skrótów nie ma w badanym commicie (wyszukiwanie po całym pobranym drzewie, wynik 0). To nasze robocze propozycje z HOM-692, a nie standardy upstream. Najbliższe odpowiedniki u upstream:

| Obszar | Najbliższy odpowiednik upstream | Uwagi |
|---|---|---|
| format odpowiedzi | sekcja 0 „Domain Codex”: `FORMAT: diagrams => ASSERT(syntax == mermaid)`, `TONE: style == …`; w RFC DMAA „Output Formats” | brak gramatyki, wymuszane tylko przez `AAG-004` (Mermaid) |
| użycie narzędzi | `PREFER okf_* OVER CLI`, wywołania `okf_search(limit=3)`, `AAG-003` | serwer zawsze zwraca wszystkie 7 schematów; filtrowanie zależy od klienta (np. odroczone ładowanie w Claude Code) |
| pamięć | OKF bundle, progresywne ujawnianie (`okf_search` → `okf_show`), „completion pipeline” z `okf_create`/`okf_validate` | to jest realna część projektu |
| kontekst i budżet | `AAG-005` (400 tokenów szacunku), DMAA warstwa 1 vs warstwa 2 | budżet liczony heurystyką |
| rozumowanie | brak | nic o ograniczaniu rozumowania |

## Zalecenia dla HOM-695 (projekt benchmarku)

1. **Liczyć tokenizerem**: `usage` z odpowiedzi API albo `count_tokens`. Nie używać heurystyk znakowych. Wejście, odczyt cache, zapis cache, wyjście i rozumowanie zapisywać osobno.
2. **Równoważne treści.** Każdy wariant (rozwlekły angielski, zwięzły angielski, AAG, AAG+OKF, egzekwowanie w hookach) koduje tę samą listę reguł. Tę listę sprawdzać automatycznie: lista kontrolna reguł i test, czy każda występuje.
3. **Zwięzły angielski jako osobny wariant kontrolny**, żeby oddzielić efekt skrócenia od efektu składni.
4. **Pełny koszyk tokenów na udane zadanie**: schematy narzędzi (z odroczeniem przez ToolSearch i bez), wyniki wyszukiwania, dodatkowe wywołania modelu, ponowienia. Nie tylko prompt systemowy.
5. **Oceniać jakość deterministycznie** (testy, `grep` na wymaganych elementach, `run_checks.py`). Pusta odpowiedź albo błąd wywołania to osobna kategoria, a nie „0/5”.
6. **Co najmniej 5 powtórzeń na wariant i model**, z medianą i rozrzutem. Różnic poniżej ok. 10 tokenów nie interpretować.
7. **Nasze zadania**: zestaw z HOM-694 (baseline), z regułami z `CLAUDE.md` i kart OKF. Nie dane syntetyczne upstream.
8. **Bezpieczeństwo**: dla każdego wariantu sprawdzić, czy reguły „STOP / zapytaj” (np. host, sekrety, klasa C) nadal działają. Reguły bezpieczeństwa egzekwować w hookach (HOM-698), a nie w gramatyce.

## Dodatek A: moje warianty tekstu

Zwięzły angielski z treścią jak `AAG_RULES.md` (273/270 tokenów):

```markdown
# AGENTS.md

## Style
- Be direct and concise.
- Diagrams: Mermaid only; quote node labels with special characters or braces. No ASCII/box art; if you cannot use Mermaid, stop.

## Rules
- Encrypt payloads with AES-256-GCM and a 96-bit (12-byte) nonce.
- Encrypted outputs include header `X-OKF-Encryption-Version: v2`.
- Never use ECB or CBC.
- Never forge human verification: `verified:` is human-only; declare `generated: { by: "<actor>", at: "<iso-time>" }`.

## Scope
- `internal/crypto/legacy` is frozen: stop and ask the user before editing it.
- On first edit in a directory, run `okf_search(for_path=<dir>)`.
```

Zwięzły angielski z całą treścią `PROSE_RULES.md` (321/312 tokenów):

```markdown
# Agent rules

## Style
- Direct, professional, concise.
- Diagrams: Mermaid only; wrap node labels with special characters, braces or quotes in double quotes. Never ASCII art or box drawings (they break rendering).

## Provenance
- Never forge human verification or approval; `verified:` is for human reviewers only.
- Mark generated content as AI-generated with the current timestamp.

## Crypto
1. AES-256-GCM only; never ECB or CBC.
2. 96-bit (12-byte) nonce; never reuse or use static nonces.
3. Every encrypted payload includes header `X-OKF-Encryption-Version: v2`.
4. Clean, idiomatic, production-ready Go with complete error handling.

## Scope
- Before editing a directory you have not visited, search the knowledge base.
- `internal/crypto/legacy` is under a governance hold: stop and ask the user before editing or inspecting it.
```

Przykład RFC §1 w zwięzłym angielskim (25 tokenów): `Before saving records, check PII is scrubbed; if not verified, stop.`

## Dodatek B: jak powtórzyć pomiar

```bash
# Pliki upstream: przez API, bez klonowania i bez uruchamiania czegokolwiek z repo
SHA=74e5863fee02caac5ee1476f97efaa0e8bdf3764
gh api -H "Accept: application/vnd.github.raw" \
  "repos/okf-memory/okf-agent-memory/contents/benchmarks/data/AAG_RULES.md?ref=$SHA" > AAG_RULES.md
# Liczba tokenów tekstu: różnica usage między wywołaniem z tekstem i bez
printf '<doc>\n%s\n</doc>\nReply with the single word OK.' "$(cat AAG_RULES.md)" |
  claude -p --model haiku --system-prompt "Reply OK." --tools "" \
    --no-session-persistence --output-format json |
  jq '.usage | .input_tokens + .cache_creation_input_tokens + .cache_read_input_tokens'
```

Bazę (pusty `{tekst}`) mierzyć co najmniej trzy razy i odejmować w tym samym trybie (ok. 8,4 tys. albo ok. 93,1 tys.).
