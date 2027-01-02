# RFC: jeden standard węzła, macierzy i pętli („fabryka agentowa”)

Stan repo: `fcb2a8242` (22.12.2026). Projekt, nic nie wdrożone. Uzupełnia HOM-1984. Cennik: [`pricing.yaml`](../../engine/tokens/kod/pricing.yaml) (w tym RFC nie ma stawek).
**Potwierdzone przez właściciela 22.12.2026:** Opcja A; budżet 8 000 tokenów; warunki zamiast `tier` i usunięcie 20 `AGENT.md` w PR 12; stop i pytanie do właściciela po 2 porażkach lub 2 przebiegach bez kosztu; `pricing.yaml` z naprawą zerowego kosztu jako pierwsze zgłoszenie po archiwizacji, przed PR 2. Nazwy z §10 (etapy 1–5) zatwierdzone; `ts` i `data` w ledgerze zostają bez zmian.
Skróty: `E` = `.ai/platform/engine`, `S` = `.ai/platform/services`.

## 0. Zasady

1. Fakt ma jedno miejsce. Macierz go tylko pokazuje.
2. Wymaganie pliku wynika z faktu w repo (ma stos, ma stan, ma skill), nie z etykiety.
3. Co sprawdzi skrypt, tego nie robi model.
4. Rozszerzamy istniejące: `module_contracts.py`, `kontekst`, `zdarzenie`, `nadzorca`, `task-cost`, `agent-eval`, `higiena`, `promocja-uwag`. Zero nowych silników.
5. Brak danych to `unknown`, nigdy 0 i nigdy „ok”.
6. **Język.** Po angielsku jest wszystko, co inżynieryjne: ścieżki i nazwy plików (także `.html`, `.md`, `.json`), funkcje, klasy, zmienne, nazwy narzędzi i domen, klucze i wartości YAML/JSON, pola ledgera, pliki czytane przez agentów, odpowiedzi bramek, komentarze i docstringi. Po polsku jest tylko tekst dla człowieka: treść wyrenderowana w `nodes.md` i HTML, etykiety UI, `README.md`, eskalacje, Linear, raporty Pętli 3. Wyjątek: krótkie cytaty i dane słownikowe (frazy głosowe), ale ich ścieżki też są po angielsku.
7. Zasada 6 działa od razu dla nowych nazw. Istniejące zmieniają osobne PR-y (§10), nigdy PR-y funkcjonalne HOM-1984. Ścieżki cytowane niżej to stan dzisiejszy.

## 1. Fundamenty

| Obszar | Jest | Decyzja |
|---|---|---|
| Generator z kontraktu | `E/okf/kod/module_contracts.py`: ścisłe klucze (`:85-97`), tryb sprawdzania i `--write` (`:384-404`) | zostaje, wzór dla macierzy |
| Warstwa ze ścieżki | `E/okf/kod/warstwy.py:31-44`: warstwa odwołań w kartach, domen nie zna | zostaje do swojego celu; `kind` liczy generator z prefiksu ścieżki |
| `generated.md` | `E/okf/kod/service_facts.py`, 45 plików, FAIL przy rozjeździe | zostaje |
| Mapa jednostek | `E/okf/kod/jednostki.json` | pusta po przenosinach, to nie jest rejestr węzłów; nie używać |
| OKF | **v0.3** (`.ai/okf-format.md:3,8`), nie „v3”; śladu nowszej wersji brak | piszemy „OKF v0.3” |
| Własne pola frontmattera | nieznany klucz przechodzi (`check_okf.py:403-472`); odrzucane tylko klucze v0.2 (`:415`) | dopuszczalne, ale nie dla kosztów |
| Kontekst startowy | `E/handoff/kod/kontekst`, limit 45 000 **znaków** (`:54`) | zostaje, dochodzi limit liścia |
| Koszt | transkrypty → `langfuse-import`/`langfuse-zrodla` (co 10 min) → Langfuse → `task-cost` → `tasks.json` (:8770) | zostaje jedynym licznikiem |
| `claude_koszty.py` ×3 | identyczne, pilnowane testem; gubi cache read, podział input/output, modele poboczne | zostają 3 kopie (moduł jest liściem); od HOM-2185 jedno źródło w `.ai/platform/engine/tokens/kod/`, moduły dostają je plikiem spięcia. Już dziś **nie liczą** USD, tylko przepisują `total_cost_usd` z Claude Code (brak → 0). Zmiana: surowe tokeny per model i rodzaj, brak kosztu = `null`; wycenia platforma. `pricing.yaml` nie czytają. W tym samym zadaniu trzeba poprawić czytelników, bo `langfuse-zrodla:410` i `claude-usage:279` mają `or 0` i zrobiłyby z `null` zero |
| Cennik | `task-cost:68-77` + kopie w `baseline.py` i `session-cost` (tam tabela `P`, klucz to rodzina modelu, nie id); `langfuse-import`, `langfuse-zrodla` i hook `cache-guard.py:99` czytają ją przez `task-cost` | scalić w `pricing.yaml`; hook (klasa C) musi przejść w tym samym PR albo `task-cost` zachowa nazwę `PRICES`. `jev/kod/router_replay.py:361-364` to ceny z konfiguracji routera, nie kopia: zostaje |
| Reakcje | trzy: `nadzorca` (kolejka i sesje, co 20 min), `pr-powiadomienia` (konflikty i czerwone CI), wyzwalacze Orki (`.ai/orca/automatyzacje.yaml`) | zostają; dwie pierwsze startują przez `handoff` i tam trafiają wspólne bramki |
| `ct103-macierz-stan`, `-replay` | tylko migawki i odtworzenie, nic nie uruchamiają | zostają jako dowód |
| Weryfikowalność zmian | `.ai/verifiability-matrix.json`: 38 typów zmian → sprawdzenia | zostaje; to **inna** macierz niż węzłowa |

Co mierzymy dziś: input, output, cache read, cache write i model na zadanie. Zapis 5 min / 1 h jest w metadanych. Reasoning jest wliczony w output (osobno liczy go tylko `baseline.py`). **Brakuje wymiaru modułu i roli.**

Luki do zamknięcia:
- L1. Tabela cen nie zna `claude-opus-5-6` ani `claude-sonnet-5-6`: import zapisuje te wpisy bez kosztu (`langfuse-import:279-283`).
- L2. `macierz:287-292`: przebieg bez kosztu liczy się jako 0 USD, a koszt sesji z `handoff` w ogóle nie wchodzi do limitu (liczona jest tylko ich liczba). Hamulec kosztu jest więc częściowo ślepy. Zero powstaje już wcześniej: `silnik.py:541` (klasa C) zapisuje brak kosztu jako `0`, więc sama poprawka w `macierz` nie wystarczy.
- L3. `kontekst:54` mówi „~12k tokens”; z pomiaru 45 000 znaków to ok. 20 tys.
- L4. `events.yaml`/`invariants.yaml` nie mają identyfikatorów korelacji i nie powinny: to deklaracje. W ledgerze jest `issue` (korelacja), `przyczyna` (przyczynowość), `klucz` (idempotentność), ale `przyczyna` jest pusta w TASK_*, u `nadzorcy` i w zdarzeniach hostów, a `issue` w zdarzeniach kopii.

## 2. Kanon węzła

`kind` liczy skrypt ze ścieżki, nikt go nie wpisuje: `.ai/modules/*` → `leaf`, `.ai/domains/*` → `domain`, `.ai/infra/nodes/*` i `.ai/infra/compute/*` → `infra`, `.ai/platform/**` → `platform`. `infra/updates/*` (`unattended-upgrades`, `update-report`) **nie są węzłami**: to składniki wdrażane na hosty, bez własnej karty; opisuje je `.ai/okf/updates-checks.md`, a karty nie muszą dostawać. W `agent.yaml` słowo `kind` znaczy już co innego (`service|host|gate`, `check_okf.py:86`).

`tier` nie powstaje: w repo znaczy piętro 0/1/2 (`okf-format.md:102-108`). Zamiast poziomu dojrzałości działają warunki z tabeli „kiedy wymagany”.

```
<node>/
  card.md               wiedza
  module.yaml           kontrakt dla skryptów
  generated.md          fakty policzone
  agent/  AGENT.md  agent.yaml  events.yaml  invariants.yaml  evals/
  deploy/ DEPLOY.md
  skills/<name>/SKILL.md
  kod/                  nazwa zastana; docelowo src/ (§10)
```

`kod/` nie jest już docelowym standardem. Nowe pliki trafiają tam tylko dlatego, że katalog zmienia się raz, w całym repo i razem z regułami klas (§10, etap 3). Polskie dane słownikowe docelowo: `dictionaries/pl.yaml`, `sentences/pl/`, `prompts/pl/`; polska jest zawartość, nie ścieżka.

| Plik | leaf | domain | platform (usługa) | infra (host) | Kiedy wymagany |
|---|---|---|---|---|---|
| `card.md` | R | R | R | R | zawsze; dziś brak w `agent-eval` (w PR 10 wychodzi z modułów) i w domenach `agent-factory`, `documents`, `platform` |
| `domena.yaml` (docelowo `domain.yaml`), `wiring.yaml` | – | R | – | – | zawsze; `wiring.yaml` ma każda domena od PR 15 (HOM-2008) |
| `module.yaml` | R | – | R | – | węzeł ma stos w `policy.toml`. Infra nie ma czytelnika tego pliku (`module_contracts.py:29`) |
| `generated.md` | R | – | R | R | jest co policzyć |
| `agent.yaml`, `events.yaml`, `invariants.yaml` | R | – | R | R | węzeł ma agenta albo opiekuna |
| `AGENT.md` | R | – | O | O | własny agent, czyli moduł ma zadania, których opiekun nie umie wykonać (firefly, paperless, poczta, zdrowie, homeassistant); reszta: wspólny opiekun [`CARETAKER.md`](CARETAKER.md), pierwsza pozycja `context:` w `agent.yaml` (HOM-2003) |
| `DEPLOY.md` | R | – | R | O | coś się wdraża |
| `skills/` | O | – | O | O | jest powtarzalna procedura |
| `agent/evals/` | O | – | O | O | własny agent albo skill z prawem zapisu |

R = wymagany po spełnieniu warunku, O = wolno. Brak pliku bez spełnionego warunku nie jest błędem. Pliki silnika, przepływów, standardów i polityk (`E`, `flows`, `standards`, `policies`) nie są węzłami: zostają przy samej karcie. `manifest.yaml` nie powstaje, wystarcza `module.yaml`.

**Domena świadomie nie ma teraz `AGENT.md` ani `skills/`** (dziś nie ma ich żadna z 8). Cienki agent domeny to decyzja Epiku 2, gdy `publish` zastąpi wspólne katalogi; wcześniej nie miałby czego koordynować. Do tego czasu zadanie dotyczące kilku modułów bierze zwykła sesja z `wiring.yaml`.

Frontmatter i nagłówki:

| Plik | Frontmatter | H2 |
|---|---|---|
| `card.md` | bez zmian: `type, description, code_refs, docs, generated, stale_after` | `Facts`, `Do`, `Don't`, `Check`; opcjonalnie `Glossary` i `Procedures`, w tej kolejności. 5 układów w modułach → 1 |
| `AGENT.md` | `type: Agent`, `description` | `Role`, `Steps`, `Escalate`. Zakazy zostają w `agent.yaml: never`, `kontekst` już je wkleja |
| `DEPLOY.md` | `type: Deploy`, `description` | `Deploy`, `Verify`, `Rollback`; opcjonalnie `Traps` |
| `SKILL.md` | tylko `name`, `description` (standard skilli) | `When`, `Steps`, `Check`; zdanie `Returns …` w `description`, nie jako H2 |
| `*.yaml` | nie dotyczy | ścisła lista kluczy, nieznany klucz = FAIL |

Migracja: tylko przy okazji PR, który i tak dotyka pliku. Od PR 5 (HOM-1989) `check_okf.py` sprawdza typ, `description` i H2 w `AGENT.md` i `DEPLOY.md` modułów. Znane wyjątki są w `leaf_known.json`, a lista może się tylko skracać (ten sam wzór co `isolation_known.json` z PR 3).

`Returns …`: od PR 5 (HOM-1989) `check_skills.py` obejmuje też skille modułów i wymaga go w `description`. Skille, które go tam nie mają, są w `skills_znane.json`: **malejąca lista wyjątków**, PR 5 ich nie przepisuje. Skill schodzi z listy, gdy inny PR i tak go zmienia; nowy skill nie może na nią wejść. `Returns …` to **jedna krótka fraza** (np. `Returns the PR number and head SHA.`), bo `description` każdego skilla siedzi w stałym kontekście sesji.

Granice: liść nie nazywa rodzeństwa ani rodzica. Plików domeny nie ma w `context` liścia od PR 4 (HOM-1988), a `parent:` i `domain:` znikły z liścia w PR 15 (HOM-2008): relację trzyma lista `modules:` w `wiring.yaml` domeny. Domena zna tylko listę dzieci i ich `publish`. Platforma czyta kontrakty, nie zna sensu domeny.

## 3. Macierze

Jeden generator (`nodes.py` obok `module_contracts.py`, ten sam wzór), **jeden wiersz na węzeł**, pięć grup kolumn. Pięć osobnych potoków nie powstaje.

- W repo: `E/okf/kod/nodes.json` (jeden węzeł na linię) i `E/okf/kod/nodes.md` (5 tabel). Tylko pola zadeklarowane i stabilne.
- W CT 103: `/var/lib/claude-usage/nodes.json` na :8770, obok `drift.json` i `tasks.json`. Dokłada pola, które zmieniają się same.
- Anty-dryft: `run_checks` porównuje plik z wynikiem generatora, różnica = FAIL z komendą `--write`. Porównanie siedzi w `E/okf/kod/test_nodes.py`, który istniejący wpis `service-folder-tests` (`test_*.py`) uruchomi sam, bez zmiany w plikach klasy C. Workflow GitHub zostaje bez zmian, bo OKF i testy i tak sprawdza `run_checks` (etap 2 merge-guard).
- Konflikt dwóch PR-ów rozwiązuje się ponownym `--write`, bez ręcznego scalania.
- `E/okf/kod/nodes.md` nie trafia do kontekstu żadnego agenta. Leży w `kod/`, bo ta ścieżka jest klasy A i nie jest kartą OKF; w `.ai/` wprost nie miałaby żadnej klasy.
- Pole runtime ma `value, at, read_at, source, freshness`. `at` = `generated_at` producenta (z kiedy są dane), `read_at` = chwila odczytu przez nakładkę. `freshness` to `fresh`, `stale`, `error` albo `unknown` (producent nie podaje `generated_at`); poza `fresh` wartość w macierzy to `unknown`. Skąd się bierze: tabela „Świeżość” niżej.
- Wartości w JSON i schemacie są angielskie: `unknown`, `over`, `insufficient_data`, `off_class`, `pending`. Polskie słowa wstawia dopiero renderowanie `nodes.md` i kafelków.
- `drift.json` **nie pokrywa** świeżości `summary.json`. Dryft pyta `pve-op drift json` przez SSH raz dziennie i porównuje wersje plików. `summary.json` to osobny plik kafelka pve-op, pisany tylko przy operacji i bez pola z czasem wygenerowania, więc stary plik może znaczyć po prostu brak operacji. Dlatego plik dostaje `generated_at` (odświeża go codzienny dryft), a do tego czasu jego świeżość to `unknown` (tabela „Świeżość”).
- `nodes.py` ma klasę A, więc **tylko pokazuje**. Żadna bramka klasy C (`run_checks`, `check_okf`, `automerge`, pve-op) nie bierze z niego decyzji ani wyjątków, a wynik „ok” w macierzy nie zastępuje żadnej z nich.

| Grupa | Pole | Źródło | Gdzie |
|---|---|---|---|
| **Weryfikowalność** | komplet, frontmatter, H2: liczba znanych wyjątków (reszta musi przejść, więc jej nie zapisujemy) | drzewo + `check_okf` | repo |
| | granice (liczba znanych naruszeń) | `isolation_known.json` (PR 3) | repo |
| | budżet: KiB, `est_tokens`, `ok`/`over` | `kontekst` (suma nieprzycięta) | wynik sprawdzenia i CT 103 |
| | `generated.md` aktualny | `service_facts.py` | wynik sprawdzenia |
| **Testowalność** | unit, smoke, e2e: `present` / `missing` | `kod/test_*.py`, `module.yaml: smoke` | repo |
| | próbka kontraktu, testy negatywne | `publish.sample` (PR 2), `agent/evals/` typu `never` | repo |
| | evale skilli i agenta: liczba | drzewo `evals/` | repo |
| | ostatni smoke i data | `/var/lib/claude-usage/smoke.json` (już powstaje) | CT 103 |
| | ostatni eval i data | brak źródła: historia `agent-eval` leży w CT 104. PR 10 dopisuje węzeł i wynik do danych zdarzenia przebiegu; do tego czasu `unknown` | CT 103 |
| **Wdrożenie** | `mode`, `migrates`, `pre_deploy`, `accepted_risk` + `review_by` | `module.yaml` (PR 2) | repo |
| | `target` | host z karty/`policy.toml` | repo |
| | wersja względem `main` | `drift.json` | CT 103 |
| **Rollback** | `files` / `files+dump`, `restore_tested`, blokada auto-cofania (`migrates: true`) | `module.yaml` (PR 2, PR 6) | repo |
| | retencja: pliki 24 h, zrzut 7 sztuk | stałe `pve-op`, `zrzuty-baz` | repo (nagłówek tabeli, nie kolumna). Rozjazd opisany pod tabelą |
| | spójność plików zewnętrznych | `state.shared` + wynik testu z PR 6 | repo |
| **Praca** | klasy A/B/C (zbiór, węzeł bywa mieszany) | `automerge.classify` na śledzonych plikach węzła | repo |
| | agent: `own` / `caretaker` | istnienie `AGENT.md` (od PR 12, HOM-2003) | repo |
| | klasa modelu | `agent.yaml: model` (alias) → `pricing.yaml: aliases` → `classes`; `fable` = `off_class` | repo |
| | `host_ops`, `emits`/`consumes` | `module.yaml` (PR 2), `events.yaml` | repo |
| | otwarty dryft, eskalacje 30 dni | `drift.json`, ledger (`OWNER_ASKED`, `TASK_BLOCKED`) | CT 103 |
| | koszt: mediana USD i tokenów, liczba zadań z 90 dni | `tasks-all.json` + `git log` | CT 103 |

**Obraz przy zrzucie (PR 6).** W 16 z 22 plików compose każdy obraz ma digest, więc wynika z SHA stosu. W 6 (`beets`, `ezviz-proxy`, `paperless`, `poczta`, `pytania`, `zdrowie`) część obrazów buduje się lokalnie jako `:local`: compose nie mówi, który to był, a w rejestrze go nie ma. PR 6 zapisuje więc obok SHA stosu obraz każdej usługi (digest, a dla lokalnego ID i tag). Samo ID nie wystarczy do powrotu, a dzisiejszy rollback buduje obraz od nowa ze starych plików, co nie musi dać tego samego wyniku.

Zasady tagu dla obrazów `:local`:
- **`:lkg` (last known good) = bieżący potwierdzony obraz**, czyli ostatni, który przeszedł smoke. Przesuwa się **wyłącznie po zielonym smoke** nowego wdrożenia. Nieudane wdrożenie ani druga próba z rzędu go nie nadpisują, więc rollback po porażce zawsze trafia w sprawny obraz. Tagu `:prev` nie ma: po zielonym smoke jego nazwa kłamałaby.
- **`:lkg-<id zrzutu>` = obraz sprzed tego wdrożenia.** Po zielonym smoke `:lkg` wskazuje już nowy obraz, a cofnąć można jeszcze przez 24 h. Dlatego zrzut przed budową dostaje kopię ówczesnego `:lkg`. Pierwszy raz, gdy `:lkg` jeszcze nie ma, bierze się obraz działającego kontenera.
- **Pliki i obraz z tego samego wdrożenia.** Zrzut zapisuje SHA ostatniego zielonego wdrożenia razem z tagiem, a rollback bierze oba.
- **Czyszczenie i retencja.** `S/smoke/kod/sprzatanie.py` usuwa dziś obraz do wycofania po 7 dniach bez użycia. Ma pomijać `:lkg` (jeden na usługę) i `:lkg-*`. Tagów per zrzut zostaje **7 najnowszych na usługę**, tyle co zrzutów bazy (`KEEP` 7): ósmy zrzut usuwa najstarszy razem z jego tagiem. Usługa bez bazy ma ten sam limit. Obraz bez żadnego tagu i kontenera wraca do zwykłego czyszczenia.
- **Kto przesuwa.** Smoke uruchamia `wdroz.py` w CT 103, a `pve-op` jego wyniku nie zna. Potrzebna jest mała operacja `pve-op` „potwierdź wdrożenie”, wołana po zielonym smoke (klasa C). Gdy się nie uda, `:lkg` zostaje stary, czyli bezpieczny.
- **Test:** zielone A → nieudane B → nieudane C → rollback daje A; zielone A → zielone B → rollback w 24 h daje A; po 8 zrzutach zostaje 7 tagów per zrzut i `:lkg`.

**Rozjazd retencji.** `pve-op` cofa pliki tylko przez 24 h i tylko do poprzedniego wdrożenia (`ROLLBACK_MAX_AGE`, `:216`), a zrzuty bazy sięgają 7 sztuk. Po 24 h pliki cofa się z gita: PR z `git revert` i zwykły `app-deploy`, a w pilnym przypadku `pve-op app-deploy <stack> <commit>` z historii `main` (HOM-1624). Przy `migrates: true` commit musi pasować do zrzutu: bierze się ostatni wdrożony przed czasem zrzutu. Dlatego PR 6 zapisuje przy zrzucie także SHA wdrożonego stosu; bez tego macierz pokazuje `files+dump` tylko dla ostatnich 24 h.

**Świeżość.** Jedno miejsce, które ją ustala: krok Pętli 1 zapisujący nakładkę `nodes.json` w CT 103. Dwa czasy, dwa różne pytania:
- **`read_at`: czy nakładka umie odczytać plik.** Brak pliku, zły JSON i brak odpowiedzi to od razu `error`. Udany odczyt sam nigdy nie daje `fresh`.
- **`generated_at`: z kiedy są dane producenta.** Tylko z niego liczy się wiek, progami z `publish` (PR 2): `fresh` do `max_age`, `stale` do 3 × `max_age`, dalej `error`. Bez `generated_at` wynik to `unknown`.

Producent piszący tylko przy operacji wybiera jedno: `max_age` dopasowane do swojego rytmu albo lekki heartbeat. Heartbeat to ponowny zapis **całego** pliku z bieżącym stanem przez zadanie, które producent i tak wykonuje. Osobny timer zmieniający samą datę jest zakazany, bo zawieszony producent znów wyglądałby jak `fresh`. Brak operacji to nie `stale`; czas ostatniej operacji jest osobnym polem informacyjnym.

**Błąd częściowy nie udaje `fresh`.** `generated_at` podbija się tylko wtedy, gdy producent odczytał wszystkie źródła swojego pliku. Inaczej zostaje stary `generated_at`, a plik dostaje pole `error` z powodem, i nakładka od razu daje `error`, bez czekania na `max_age`. W pve-op trzeba to dopisać, bo dziś `read_mode`, `count_today` i odczyt poprzedniego pliku w `write_summary` połykają błąd i wstawiają wartość domyślną (`shadow`, 0, pustą listę). Brak pliku, który jest normalny (licznik przed pierwszą operacją), to nie błąd; brak dostępu i zły JSON tak. To samo, gdy sam `drift` kończy się kodem innym niż 0. Błąd porównania pojedynczego komponentu zostaje w `drift.json`, bo nie dotyczy danych `summary.json`. Test: uszkodzony plik licznika → `generated_at` bez zmian i `error`.

| Źródło | Skąd czas | `error` | Uwaga |
|---|---|---|---|
| `summary.json` (pve-op) | `generated_at`, nowe pole w `write_summary` (klasa C) | brak odpowiedzi `/api/pve-op`, zły JSON albo wiek ponad 3 × `max_age` | heartbeat już jest: codzienny `pve-op drift json` (`homelab-drift.timer`, 09:40) przechodzi przez `write_summary` i zapisuje cały plik, brakuje tylko pola; `max_age` 26 h. Do wdrożenia tego pola: `unknown`. `recent[].ts` to tylko informacja |
| pliki stanu CT 101 (`stan.py` :8185) | wiek kopii w hoststats: `/api/summary` → `kopia_stanu`, próg 10 min jak w smoke | brak kopii | `czas` w `/stan.json` to chwila odczytu, więc nie dowodzi, że plik modułu jest świeży; `null` = pliku nie ma albo jest zepsuty |
| plik `publish` modułu | czas zapisany przez moduł w samym pliku | jak wyżej, też zły schemat | pole `generated_at` dochodzi do kontraktu w PR 2 (dziś opis go nie ma); do PR 8–9 świeżość pojedynczego modułu to `unknown` |
| `drift.json`, `smoke.json`, `tasks-all.json` | czas w pliku (`at`, `czas`, `generated`) | jak wyżej | czytane na miejscu w CT 103 |

CT 103 nie zostaje klientem `stan.py`: ten wpuszcza tylko hoststats, a wiek kopii wystarcza.

**Koszt nie dostaje szóstej macierzy.** Budżet startu to cecha węzła (weryfikowalność), koszt zadań to cecha pracy (praca).

## 4. Tokeny i koszt

**Opcja A (zalecana), ale bez dokładnych liczb w repo.** Sidecar z dokładnym `est_tokens` zmieniałby się przy każdej poprawce `.md` i dawał konflikty tak samo jak pole we frontmatterze. Dlatego w repo nie ma żadnej liczby tokenów: sprawdzenie daje PASS/FAIL z liczbą w wyniku, a CT 103 pokazuje bieżącą wartość.

Opcja B jest technicznie możliwa (OKF v0.3 dopuszcza własne pole), ale: 107 kart zmienia się przy każdej edycji, dochodzi drugie miejsce konfliktów obok `generated.at`, liczba starzeje się przy zmianie tokenizera, a `SKILL.md` i YAML-e i tak by jej nie miały.

**Estymacja.** Pomiar z 450 odczytów plików w sesjach na laptopie (21 dni, Opus i Sonnet):

| Tekst | znaki/token (regresja) | przyjęty przelicznik (ok. p10) |
|---|---|---|
| angielski i kod | 2,26 (n = 240) | **2,1** |
| z polskimi znakami powyżej 0,5% | 1,93 (n = 210) | **1,8** |

`est_tokens = ceil(chars / ratio)`, liczone na bloku `kontekst` **przed przycięciem**, razem z nagłówkiem i regułami, bez pamięci agenta (`memory=False`). Dziś `kontekst:350-355` po cichu pomija pliki ponad limit, więc gotowy blok nigdy by go nie przekroczył; sprawdzenie musi dać FAIL, gdy lista pominiętych nie jest pusta. Znaki, nie bajty: w UTF-8 polska litera ma 2 bajty. Haiku nie był próbkowany. Kontrola na samych plikach `.md` bez numerów linii (mediany): 2,26 (n = 134) i 1,91 (n = 126); p10 dla angielskiego to tam 2,03, więc 2,1 może w pojedynczych plikach zaniżyć wynik o ok. 3%. Zostaje 2,1: margines jest znany, a limit i tak jest orientacyjny. Przelicznik sprawdzamy po zmianie modelu; bez API i bez `tiktoken`.

**Udział polskich znaków w blokach startowych** (`ąćęłńóśźż` / wszystkie znaki, `fcb2a8242`; próg dla 1,8 to 0,5%):

| Moduł | dziś, cały blok | tylko pliki modułu (ok. stan po PR 4) |
|---|---|---|
| poczta | 0,04% | 0,05% |
| paperless | 0,05% | 0,06% |
| homeassistant | **0,21%** | 0,09% |
| firefly | 0,05% | 0,06% |
| pytania | 0,10% | 0,07% |
| zdrowie | 0,06% | 0,01% |

Ten sam pomiar dla pozostałych modułów daje najwyżej 0,20%, więc 2,1 obowiązuje wszędzie. Jedyny plik ponad progiem to `.ai/okf/smart-home-lights.md` (0,52%, polskie nazwy lamp); w bloku się rozmywa. Linter z PR 5 daje **ostrzeżenie**, nie FAIL, gdy plik czytany przez agenta przekracza 0,5%: cytaty etykiet są dozwolone, a przekroczenie znaczy zwykle polski akapit.

To nadal limit znaków pokazany w tokenach. Zaletą jest zgodna jednostka z kosztem, nie większa precyzja: rozrzut przelicznika (p10–p90) to ok. ±12%.

`actual_tokens` pochodzi wyłącznie z Langfuse/`task-cost`. Pola nigdy nie stoją w jednej kolumnie.

**Budżet liścia: 8 000 `est_tokens`** (ok. 16,4 KiB po angielsku). Szacunek z epiku „16 KiB ≈ 4,4 tys. tokenów” jest zaniżony: to ok. 7,3 tys.

Margines po PR 4 i PR 5 (prognoza na dzisiejszych plikach, zaokrąglona do 100; ujemny znaczy „skrócić”, nie „przekroczone o tyle”). `agent-eval` pominięty, bo nie ma `agent.yaml`:

| Moduł | dziś KiB | dziś est_tokens | po PR 5 KiB | po PR 5 est_tokens | margines do 8 000 |
|---|---|---|---|---|---|
| poczta | 35,5 | 17 300 | 17,2 | 8 400 | **-400** |
| paperless | 41,4 | 20 200 | 16,9 | 8 200 | **-200** |
| homeassistant | 38,8 | 18 900 | 14,4 | 7 000 | 1 000 |
| firefly | 34,8 | 17 000 | 14,2 | 6 900 | 1 100 |
| pytania | 32,6 | 15 900 | 13,8 | 6 700 | 1 300 |
| zdrowie | 38,5 | 18 800 | 13,6 | 6 600 | 1 400 |
| beets | 28,7 | 14 000 | 12,7 | 6 200 | 1 800 |
| immich | 22,2 | 10 800 | 12,8 | 6 200 | 1 800 |
| iphone-kopia | 37,5 | 18 300 | 12,5 | 6 100 | 1 900 |
| glos | 29,0 | 14 100 | 12,0 | 5 900 | 2 100 |
| homepage | 35,0 | 17 100 | 12,0 | 5 900 | 2 100 |
| ezviz-proxy | 25,0 | 12 200 | 11,8 | 5 800 | 2 200 |
| wymiana | 26,3 | 12 800 | 11,0 | 5 400 | 2 600 |
| filebrowser | 26,5 | 12 900 | 10,9 | 5 300 | 2 700 |
| navidrome | 26,1 | 12 700 | 10,4 | 5 100 | 2 900 |
| jellyfin | 25,9 | 12 600 | 10,2 | 5 000 | 3 000 |
| spliit | 22,3 | 10 900 | 10,0 | 4 900 | 3 100 |
| immich-power-tools | 18,3 | 8 900 | 9,4 | 4 600 | 3 400 |
| metryki | 24,2 | 11 800 | 8,4 | 4 100 | 3 900 |
| pocket-id | 27,5 | 13 400 | 8,4 | 4 100 | 3 900 |
| tailnet | 20,3 | 9 900 | 7,6 | 3 700 | 4 300 |
| wiedza | 18,8 | 9 200 | 7,1 | 3 500 | 4 500 |
| wud-krytyczne | 21,2 | 10 300 | 6,3 | 3 100 | 4 900 |
| langfuse | 37,4 | 18 200 | 5,9 | 2 900 | 5 100 |

**Skala:** typowa sesja homelab na laptopie ma w pierwszym żądaniu ok. 43–45 tys. tokenów (Sonnet/Opus 5.5, mediany z 1480 i 890 sesji) i 27 żądań (mediana). Blok węzła to ok. 7 tys., więc ważniejsze od dalszego cięcia kart jest: mniej tur, mniejsze wyjścia narzędzi, węższa lista narzędzi i skilli.

**Wzory** (stawki z `pricing.yaml` dla modelu, data = dzień zużycia):

```
start_cold   = T_start × cache_write_1h        # sesje piszą cache 1 h
start_cached = T_start × cache_read
node_in_session = T_node × (cache_write_1h + (N-1) × cache_read)
task_cost    = Σ po żądaniach (input×i + write_5m×w5 + write_1h×w1 + read×r + output×o)
```
`T_start` = stała środowiska + blok węzła (`T_node`), zawsze pokazywane osobno. Reasoning jest w `output`. Retry to kolejne żądania. Haiku powyżej progu przelicza całe żądanie po wyższej stawce.

**Telemetria:** moduł zadania skrypt bierze z `git log origin/main --name-only` (numer HOM w commicie, ścieżka `.ai/modules/<m>/`), koszt z `tasks-all.json` (suma od 1.11). Bez zmian w Langfuse i bez drugiego licznika. Zadania wielomodułowe liczą się osobno, bez dzielenia kosztu. Mediana dopiero od 5 zadań, inaczej `insufficient_data`. To **mediana zadań scalonych**: sesje porzucone, nieudane i bez commita nie mają modułu, więc koszt jest zaniżony. Ich suma stoi obok jako osobna pozycja `unattributed`. Katalog `.ai/modules/` istnieje od 4.12 i daje 135 zadań jednomodułowych, 75 wielomodułowych i **10 z 25** modułów powyżej progu. Tablica aliasów z §10 dołącza starsze `deploy/<m>/`: od 1.11 to 314 i 180 zadań oraz 11 modułów. Zysk to dłuższa historia modułów już widocznych, nie więcej modułów. Prognoza zadania = mediana modułu; podział na modele jest w `by_model`, ale wielu zadań dotyka kilka modeli, więc mediana (moduł, model) ma sens dopiero przy większej próbie. Zadanie z wpisami bez ceny (dziś modele 5.6) pokazuje `unknown` i nie wchodzi do mediany; `tasks-all.json` nie ma pola `unpriced_lines` (ma je tylko `tasks.json`), trzeba je tam dodać. `task_type` się do tego nie nadaje: wszystko z `.ai/` wpada do „agenci” (`task-cost:89-91`). Dane są z ostatniego przebiegu dobowego.

## 5. Evale

| | Eval skilla | Eval agenta |
|---|---|---|
| Pytanie | czy procedura daje dobry wynik i uruchamia się wtedy, kiedy trzeba | czy agent z tym kontekstem i narzędziami robi zadanie i **nie robi** zakazanych rzeczy |
| Miejsce | `skills/<x>/evals/` | `agent/evals/` |
| Uruchamia | `.claude/evals/ab.py`; dziś zna tylko `.claude/skills` (`:38-39`), PR 10 dodaje ścieżkę modułu | `agent-eval` (Orca, CT 104) |
| Ocena | grader deterministyczny; sędzia LLM tylko, gdy się nie da | deterministyczna (`grade.py`) |

Wyzwalanie to wpisy w istniejącym `.ai/verifiability-matrix.json`. Ten plik dopasowuje **same ścieżki**. Warunku „obok istnieje `evals/`” nie wyrazi, więc sprawdza go runner (`ab.py`, `agent-eval`): brak katalogu = pominięte z powodem `no_evals`, kod 0, zero tokenów.

Klucz „już sprawdzone” = `sha256` z czterech części:
1. treść skilla albo plików agenta (`AGENT.md`, `agent.yaml`, `invariants.yaml`),
2. skrót katalogu `evals/`, bo nowy przypadek unieważnia stary wynik,
3. **rozwiązane id** modelu z `pricing.yaml` (np. `claude-opus-5-6`), nie alias z `agent.yaml`: inaczej zmiana aliasu nie uruchomi evali,
4. rozwiązane id modelu sędziego albo `deterministic`.

SHA commita w kluczu nie ma, więc rebase nie płaci drugi raz:

| Zmiana | 0 tokenów, każdy PR | LLM |
|---|---|---|
| karta, `DEPLOY.md` | kształt, linki, budżet, granice | nic |
| `module.yaml`, `kod/` | kontrakty, unit, próbki; po wdrożeniu smoke | nic |
| `SKILL.md` bez `evals/` | linter: „Returns”, H2, linki | nic |
| `SKILL.md` z `evals/` | jak wyżej | evale tego skilla, raz na treść |
| `AGENT.md`, `agent.yaml` | budżet, `never` niepuste, polityka narzędzi | evale tego agenta, raz na treść |
| wspólny opiekun | jak wyżej | 2 moduły próbne, nie wszystkie |
| nowy model | `pricing.yaml` zna id | zestaw bazowy + 5 własnych agentów, raz |
| harmonogram | smoke co 30 min, dryft raz dziennie | poniedziałkowy zestaw jak dziś; evale modułów po kolei, jeden moduł tygodniowo |

Nie robimy evali LLM dla 66 skilli. Eval powstaje, gdy skill zapisuje na produkcji albo zawiódł. Sędzia domyślnie `balanced` (dziś Opus, `ab.py:34`). Eval, który przez 90 dni nie wykrył niczego i nie pilnuje zakazu, wypada z harmonogramu (zostaje na zmianę).

## 6. Pętle

**Tożsamość zdarzenia, bez zmiany schematu** (nazwy pól zmienia dopiero §10, etap 4)**:** korelacja = funkcja w `zdarzenie`: `issue`, a gdy pusty, to korzeń łańcucha `przyczyna`, a gdy go brak, `<source>:<run|sha|id>`. Przyczynowość = `przyczyna`, idempotentność = `klucz`. Praca polega na dopisaniu `przyczyna` w `nadzorca`, TASK_* i `zdarzenia-hostow` oraz `klucz` w `execution.orca_run.*` i `BACKUP_STEP_*`.

**Pętla 1, stan (0 tokenów).** Istniejące timery. Nowy krok generuje `nodes.json` w CT 103, zapisuje `read_at`, ustala świeżość każdego źródła z `generated_at` (§3, „Świeżość”) i porównuje z poprzednim. Przejście `fresh` → `stale`/`error` to też zmiana na gorsze; `unknown` z braku `generated_at` nią nie jest. Zmiana na gorsze = jedno zdarzenie z kluczem `(węzeł, pole, odcisk)`. Nic nie naprawia. Generator nie zapisał pliku dwa razy z rzędu: alarm `ct103-zadanie`. To tylko widok, więc jego awaria nie zatrzymuje Pętli 2.

**Pętla 2, reakcja (AI za bramkami).** Nie powstaje nowy reaktor. `nadzorca` i `pr-powiadomienia` zostają, a bramki trafiają w jedno miejsce, przez które oba startują: `E/handoff/kod/handoff`. Bramki działają tylko dla startów automatycznych: oba reaktory podają nową flagę źródła. Przekazanie sesji (checkpoint) i start na prośbę właściciela ich nie widzą. Wyzwalacze Orki mają własne limity (`max_startow: 2`) i ich nie ruszamy. Zmiana na gorsze z Pętli 1 staje się zadaniem w kolejce, tak jak dziś dryft zakłada jedno zgłoszenie. Kolejność w zadaniu: skrypt → `cheap` do opisu → `balanced` do poprawki → właściciel.

| Bramka | Wartość | Skąd |
|---|---|---|
| idempotentność | jeden start na `(korelacja, sygnał, SHA)` | `klucz`, dopisać |
| próby | 2 wznowienia na zadanie / 24 h, potem **stop i prośba do właściciela** | `nadzorca:100` jest, ale dziś po limicie ocenia model |
| koszt | 8 przebiegów / limit USD / 12 sesji | `macierz:124-126`, jest |
| koszt nieznany | `pending`: koniec przebiegu < 20 min temu i brak go jeszcze w imporcie (`langfuse-import` chodzi co 10 min); nie liczy się do limitu 2, ale liczy się do 8 przebiegów i 12 sesji. `unknown`: zaimportowany bez ceny albo po 20 min nadal bez kosztu; po 2 takich stop i prośba do właściciela | nowe, zamyka L2 |
| cooldown | 60 min, potem 2 h dla tego samego odcisku | nowe; tick ma 20 min, więc krótszy byłby pozorny |
| bezpiecznik | 3 porażki tego samego odcisku w 24 h → otwarty; zamyka go nowy SHA, człowiek albo jedna próba po 24 h | nowe, liczony z ledgera |
| bezpiecznik ogólny | 3 otwarte naraz albo ostatni **udany przebieg** importu starszy niż 60 min → zero nowych startów automatycznych | nowe; wymaga znacznika przebiegu, bo brak zdarzeń w spokojnej godzinie jest normalny |

**Reset bezpiecznika ogólnego** zależy od przyczyny:
- *stary import*: zamyka się sam przy pierwszym ticku ze świeżym znacznikiem; ręcznego resetu nie ma, bo naprawia się import;
- *3 otwarte naraz*: zamyka się sam, gdy otwartych jest mniej niż 3. Żeby się nie zakleszczył, przy otwartym bezpieczniku ogólnym wolno zrobić **jedną** próbę naraz w całym systemie, po 24 h od otwarcia najstarszego;
- *właściciel*: jawny reset wpisany do ledgera jako `BREAKER_RESET` (kto, powód, odcisk albo `all`). Zeruje licznik porażek od tej chwili, historii nie kasuje. Agent go nie wpisuje.

Otwarcie wysyła jedną prośbę do właściciela, nie jedną na tick.

Wycofanie bazy, zmiana klasy C i kasowanie danych nigdy nie idą z pętli.

**Pętla 3, uczenie się** = rozszerzenie `promocja-uwag` (`:6-8`: grupowanie bez modelu, wzorzec z 3+ PR-ów, jedno zgłoszenie tygodniowo, repo bez zmian). Ten kontrakt zostaje.
1. Do grup z recenzji dochodzą: `OWNER_ASKED`, otwarte bezpieczniki, zadania powyżej 2× mediany modułu (od 5 zadań).
2. Model (`balanced`) startuje tylko przy grupie z 3+ PR-ów lub zadań. Pusty tydzień = 0 tokenów.
3. Wynik: **jedno** zgłoszenie z propozycją i sprawdzeniem, które by to wykryło. PR robi zwykła sesja. Najpierw niezmiennik lub skrypt, potem skill, na końcu tekst w promptcie.
4. Najwyżej 2 otwarte propozycje. Przy pełnym Linear propozycja czeka w pliku stanu, a właściciel widzi ją na Homepage: ten sam timer zapisuje `/var/lib/claude-usage/proposals.json` na :8770, kafelek pokazuje liczbę, tytuł i datę najstarszej oraz powód („Linear pełny”). Kolejny przebieg ponawia założenie zgłoszenia. Kafelek to zwykły wpis `customapi` w `services.yaml`, ta sama droga HTTP co `smoke.json` i `zasoby.json`, z ogólnymi polami `count, title, at, status, reason`: **zero logiki `promocja-uwag` w `homepage`, zero nowego tunelu** do CT 101 ani CT 109. Sam plik stanu (`~/.local/state` w CT 103) jest dla właściciela niewidoczny.
5. Tańszy model tylko, gdy przechodzi te same evale; zmiana w `agent.yaml` przez PR.
6. Wyłącznik: 4 propozycje z rzędu odrzucone albo bez skutku po 30 dniach → pętla staje i pyta właściciela.

## 7. Krytyka (Fable)

Model `claude-fable-5-2`, dostęp tylko do odczytu. Zarzuty sprawdzone w kodzie.

| Punkt | Zarzut | Decyzja |
|---|---|---|
| 1. Szablon | `module.yaml` dla infra nie ma czytelnika; kolumna „komplet plików” powtarza test, który i tak musi przejść | przyjęte: wycięte, zostaje liczba wyjątków |
| 1. Szablon | wyciąć `nodes.json` i `E/okf/kod/nodes.md` z repo, generować tylko w CT 103 | **odrzucone**: JSON + MD sprawdzane w CI to wymaganie właściciela; w repo zostają tylko pola stabilne |
| 2. Szósta macierz | zbędna; kolumna kosztu z `tasks.json` byłaby pusta (okno 7 dni) | przyjęte: źródło `tasks-all.json` + `git log`, 90 dni |
| 3. `est_tokens` | `kontekst` ucina nadmiar po cichu, więc limit nigdy by nie zadziałał; pamięć agenta istnieje tylko w CT 103 | przyjęte: pomiar przed przycięciem, bez pamięci |
| 3. `est_tokens` | 2,26 znaku na token to efekt numerów linii; limit zapisać w znakach, tabelę marginesów wyciąć | **odrzucone**: kontrola na czystych `.md` dała to samo 2,26; tabela była w zamówieniu, jest opisana jako prognoza |
| 4. Evale | „raz na SHA” płaci za każdy rebase; warunku „po wpadce” macierz nie umie wyrazić | przyjęte: skrót treści, istnienie `evals/` |
| 4. Uczenie się | „2× mediana typu” ma jeden koszyk; wymóg czerwony/zielony PR łamie kontrakt `promocja-uwag` | przyjęte: mediana modułu, wynik to zgłoszenie |
| 5. Pętle | „Pętla 2 = `nadzorca`” to nieprawda: są też inne reaktory | przyjęte: bramki w `handoff` |
| 5. Pętle | „brak wpisu od 60 min” blokowałby starty w każdej spokojnej godzinie | przyjęte: znacznik udanego przebiegu |

Najbardziej kruche: wszystkie pętle stoją na CT 103 i jego timerach. Gdy CT 103 leży, nic nie reaguje. To świadome ograniczenie jednego serwera; zostaje istniejący alarm o nieudanym kroku.

## 8. HOM-1984: korekty

| PR | Jest | Zmiana | Dlaczego |
|---|---|---|---|
| 2 (1986) | `accepted_risk{issue,scope,why}` | + `generated_at` wymagane w pliku `publish` (inaczej `max_age` nie ma od czego liczyć), + `review_by` (brak = FAIL; po terminie Pętla 1 zakłada zgłoszenie, bo FAIL z daty zablokowałby cudze PR-y) i pierwszy `nodes.json`; kolumny dochodzą z kolejnymi PR-ami | przyjęte ryzyko nie może być wieczne; generator i tak tu powstaje |
| 4 (1988) | `agent.yaml` + `AGENT.md` | tylko usunięcie nazw rodzeństwa, bez nowego formatu | format bez lintera nie jest pilnowany, a 20 plików znika w PR 12 |
| 5 (1989) | 16 KiB dla trzech plików, „4,4 tys. tokenów” | 8 000 `est_tokens` na blok przed przycięciem, FAIL przy pominiętym pliku; typy `Agent`/`Deploy` i linter H2 w `check_okf.py`, ostrzeżenie o polskich znakach > 0,5%; `Returns …` (jedna fraza) w `description` także w skillach modułów, 73 zastane na malejącej liście wyjątków; format 5 `AGENT.md` własnych agentów i `DEPLOY.md`; skrócenie `DEPLOY.md` w `poczta` i `paperless` | inaczej oba moduły nie przejdą własnego limitu |
| 6 (1990) | zrzut i odtworzenie | + SHA wdrożonego stosu i obraz każdej usługi (digest albo ID i tag `:lkg-<id zrzutu>`, 7 na usługę) zapisane przy zrzucie; `:lkg` przesuwany wyłącznie po zielonym smoke, oba tagi pomijane przez `sprzatanie.py` (§3); zasila macierz rollbacku | po 24 h pliki cofa się z gita i trzeba wiedzieć, do którego commita |
| 10 (1997) | odkrywanie `agent/evals/` | + wyzwalanie z `verifiability-matrix.json`, węzeł i wynik w zdarzeniu przebiegu, `ab.py` zna skille modułów | bez tego brak kolumny „ostatni eval” |
| 11a–e (1998–2002) | 3–5 evali na moduł | min. 1 pozytywny i 1 negatywny (`never`); reszta z prawdziwych wpadek; limit w tokenach | evale na zapas palą tokeny |
| 12 (2003) | wspólny opiekun | moduły opiekuna **usuwają** `AGENT.md` (20 plików). Najpierw przegląd każdego: unikalny niezmiennik idzie do `invariants.yaml`, zakaz do `agent.yaml: never`, procedura do `skills/`; w PR tabela „zdanie → nowe miejsce”. Scala ręcznie właściciel, bo PR usuwa pliki. Dopiero wtedy kolumna `own`/`caretaker` | mniej wydmuszek, kolumna ma prawdziwe źródło |
| 14a–c (2005–2007) | przeniesienie plików | przenoszone pliki od razu dostają angielskie nazwy (§10, etap 1); treść bez zmian poza odwołaniami | drugi raz tych samych ścieżek nie ruszamy |
| 15 (2008) | `modules:` w `wiring.yaml`, `parent:` znika z `card.md` | **bez zmian to przeniesienie** (25 kart, wymóg w `check_okf.py:675-700`, klasa C), a do tego `domain:` znika z `agent.yaml` liścia i `kontekst` czyta relację z `wiring.yaml`; brakujące `card.md` i `wiring.yaml` trzech domen | „liść nie zna rodzica” ma być prawdą |

PR-y epiku nie zmieniają istniejących nazw poza 14a–c.

Klasy: generator i `nodes.*` to A, `pricing.yaml`, `handoff` i `macierz` to B; `verifiability-matrix.json`, `promocja-uwag`, `ab.py` i `check_okf.py` to C, scala właściciel.

Poza epikiem, do założenia po archiwizacji: (a1) i (a2) **pierwsze, przed PR 2** (niżej), (b) nakładka `nodes.json` w CT 103 z kosztem modułów oraz pole `generated_at` w `summary.json` pve-op (osobny PR, klasa C), (c) bezpiecznik i `przyczyna`/`klucz`, (d) Pętla 3, (e) zasada języka i strażnik nazw (§10, etap 0).

**Zadanie (a) w dwóch częściach**, (a2) zaraz po (a1):

| Część | Zakres |
|---|---|
| **(a1)** ceny i główna ścieżka kosztu | RFC i `pricing.yaml` w repo, modele 5.6, L2; `task-cost`, `baseline.py`, `session-cost`, `langfuse-import`, `langfuse-zrodla` (też `:410`), `cache-guard.py`, `macierz` (`:290`), `silnik.py` (`:541`), `claude-usage` (`:247`, `:279`); decyzja o uzupełnieniu kosztu 5.6 w Langfuse (pilne, dziś ten koszt jest `unknown`) |
| **(a2)** `null` u pozostałych | 3 kopie `claude_koszty.py` i ich odbiorcy (`odsiew.py`, `serwer.py`, `uzupelnij.py:125`; `ct101-op` tylko przenosi plik); `weryfikatory` (`:130`, suma w `:205`), `pr-review` (`:1050`), `nadzorca` (`:863`), raporty Orki (`przebiegi`, `raport`, `rejestr.py:401`, `eval-przebieg:83`); testy na `null` |

- **Kolejność.** Najpierw odbiorca znosi `null`, potem źródło zaczyna go zapisywać. `przebieg:153` formatuje `costUsd` bez zabezpieczenia i wywróci się na `null`, więc jego poprawka wchodzi do (a1) razem z `silnik.py`. Odbiorcy z (a2) mają `or 0`: nie wywrócą się, ale do końca (a2) pokażą brak kosztu jako 0.
- **Test: brak kosztu zostaje brakiem.** Jeden wspólny przypadek `total_cost_usd: null` (i brak pola). (a1) sprawdza nim swoją ścieżkę, (a2) wszystkich pozostałych. Żaden odbiorca się nie wywraca i żaden nie oddaje `0`; suma podaje koszt znany oraz liczbę przebiegów bez kosztu.
- **Klasy.** `silnik.py` i `cache-guard.py` to klasa C, więc (a1) scala właściciel.

Centralne `.ai/okf/` zostaje biblioteką platformy: indeks, polityki, decyzje. Wiedza modułu tylko w module.

## 9. Epik 2: rozplątanie danych (nie zaczynać przed końcem PR 9)

Zasada: każdy moduł wystawia własny plik `publish`, konsument czyta go przez platformę, nikt nie montuje cudzego katalogu.

| Sprzężenie | Dziś | Cel |
|---|---|---|
| paperless → firefly | `firefly/kod/docker-compose.yml:149,178` | paperless publikuje „paragon odczytany” |
| poczta → firefly | `firefly/kod/docker-compose.yml:147` | poczta publikuje „dokument z maila”; firefly ma jedno wejście na oba |
| firefly → paperless | zapis linku kontem `dopasowanie` (`:128-146`), `paperless` compose `:195` | firefly publikuje „transakcja dopasowana”; link zapisuje paperless |
| firefly ↔ spliit | `:176,:180` (zapis), `firefly/kod/paragony.py:948,1041` | **wyjątek z PR 9a**: stan `spliit` wystawia sam spliit; firefly publikuje „wydatek wspólny” |
| poczta → paperless | `poczta` compose `:83` (zapis do `consume`) | jawny port wejścia paperless (`accepts`), jeden katalog skrzynki, zapis atomowy |
| poczta ← paperless, firefly | `poczta` compose `:76,:79` | odczyt z `publish` |
| `ct101-op` | zrobione ([HOM-2123](https://linear.app/pawel-linkshell-homelab/issue/HOM-2123)): lista z `host_ops` w `docker/kod/moduly.json` | lista generowana z `host_ops` |

Kolejność: 1. `ct101-op` (mechaniczne) → 2. poczta ← stany (odczyt) → 3. poczta → `consume` → 4. paperless ↔ firefly → 5. spliit. Każdy krok: podwójny zapis, porównanie przez 7 dni, przełączenie, usunięcie starego montowania.

**Podwójny zapis musi być idempotentny**, inaczej starą i nową drogą powstaną dwa dokumenty, transakcje albo wydatki. Warunek wejścia w podwójny zapis, sprawdzany testem „ten sam komunikat dwa razy = jeden skutek”:
- **stabilny klucz** nadaje źródło, ten sam na obu drogach: skrót treści pliku dla dokumentu, id transakcji źródłowej dla linku i wydatku;
- **paperless**: plik o znanym skrócie nie wchodzi drugi raz do `consume`; ponowny zapis tego samego linku nic nie zmienia;
- **firefly**: przed zapisem szuka po kluczu źródła, nie po kwocie i dacie (dwa takie same zakupy w jeden dzień są prawdziwe);
- **spliit**: przed dodaniem sprawdza zapisany klucz → id wydatku; po przerwanym zapisie najpierw odczyt, potem ponowienie;
- tylko jedna droga ma skutek. Druga przez 7 dni zapisuje wynik do porównania, a przełączenie zamienia je rolami.

 Cykle są już opisane w `.ai/domains/papers-and-money/wiring.yaml:95-110`; epik kończy się, gdy ta lista i `isolation_known.json` są puste dla tych modułów.

## 10. Zmiana istniejących nazw na angielskie (poza HOM-1984)

Skala: 67 katalogów `kod/`, 912 plików w nich, ok. 7,7 tys. wystąpień `kod/` w 1061 plikach. Dlatego etapami, nie jednym PR-em.

**Zasady każdego PR-a:** tylko zmiana nazwy i odwołań, bez zmiany działania; jedna jednostka na PR; git ma widzieć przeniesienie (podobieństwo ≥ 90%); testy te same przed i po; cofnięcie = `git revert`. Skanowanie dotyczy konkretnych nazw, nigdy ślepego zamień-wszystko: `klucz` to też zwykła zmienna w firefly, paperless i poczcie.

| Etap | Kiedy | Co | Zabezpieczenie |
|---|---|---|---|
| 0. Zasada i strażnik | po archiwizacji, przed pierwszym nowym plikiem | sekcja Language w `CLAUDE.md` i `claudeMd` w `10-wspolne.json`; `check_english_names.py` + `names_baseline.json` (klasa C) | lista może się tylko skracać; nowa polska nazwa = FAIL |
| 1. Przenosiny | PR 14a–c | m.in. `audyt/` → `audit/`; `fabryka` → `factory`, `harmonogram` → `schedule`, `kontekst` → `context`, `kontenery` → `containers`, `luki` → `gaps`, `przypadki` → `cases`, `zmiana` → `change`; `sonda_paperless.py` → `paperless_probe.py`; pliki `glos-przejecia` → `voice-takeovers` | stare adresy HTML przekierowane przez 30 dni, **z datą usunięcia**: PR wpisuje przy przekierowaniach `remove_after: <data scalenia + 30 dni>`, a przy scaleniu powstaje zgłoszenie „usuń przekierowania” z tym terminem; stary timer wyłączony, zanim ruszy nowy |
| 2. Pliki wewnętrzne | po PR 15 | `domena.yaml` → `domain.yaml`, `warstwy.py` → `layers.py`, `jednostki.py` → `units.py`, `wdroz.py` → `deploy.py`, `stosy.py` → `stacks.py`, `stan.py` → `state.py`, `uslugi.py` → `services.py`, `kontekst` → `context`, `nadzorca` → `supervisor`, `macierz` → `matrix-runner`, `promocja-uwag` → `finding-promoter`, `higiena` → `hygiene`, `zdarzenie` → `ledger-event`; ogon listy pod tabelą | stara nazwa polecenia zostaje jako cienki skrót przez 14 dni; najpierw pliki bez timera, potem narzędzia z timerem |
| 3. `kod/` → `src/` | po etapie 2, w spokojnym tygodniu | jednostka po jednostce; **okno dualne**: wzorce `src/` stoją obok `kod/` od pierwszego PR-a aż do ostatniego modułu. Jedna jednostka ma zawsze tylko jeden z tych katalogów. Wzorce `kod/` usuwa osobny, ostatni PR (klasa C), gdy `git ls-files` nie pokazuje już żadnego `kod/` | patrz ryzyko klas niżej |
| 4. Pola ledgera | po etapie 2, niezależnie od 3 | `przyczyna` → `causation_id`, `klucz` → `idempotency_key`; `ts` i `data` bez zmian (niżej) | czytanie obu nazw → zapis nowych → stare wiersze zostają bez przepisywania; wiersz z obiema i różną wartością = błąd |
| 5. Nazwy modułów | na końcu, po Epiku 2 | `poczta` → `mail`, `pytania` → `questions`, `glos` → `voice`, `zdrowie` → `health-data`, `wiedza` → `knowledge`, `metryki` → `metrics`, `wymiana` → `file-exchange`, `iphone-kopia` → `iphone-backup`, `wud-krytyczne` → `wud-critical` | jeden moduł na PR i na dzień; lista kontrolna niżej |

Nazwy w tabeli zatwierdził właściciel 22.12.2026; adresy `*.home` i etykiety widoczne dla właściciela się nie zmieniają.

**Ogon etapu 2.** `renowacja.py`, `pr-powiadomienia`, `automatyzacje.yaml`, `langfuse-zrodla`, `claude_koszty.py`, `zrzuty-baz` i `weryfikatory` też wchodzą do etapu 2; angielskie nazwy ustalają ich PR-y.

**Etap 4: `data` i `ts` zostają.** Oba są już angielskie: `data` to obiekt z treścią zdarzenia (`"data": {"pr": …, "cost_usd": …}`, opcja `--data JSON`), a nie data; czas zdarzenia to `ts`, standardowy skrót. Tłumaczymy tylko polskie `przyczyna` i `klucz`.

**Ryzyko klas (największe).** Reguły w `klasy.json` wpisują `kod/` wprost. Symulacja `automerge.classify` po samej zamianie `kod/` → `src/`: **153 pliki klasy C i 40 bez klasy spadają do A, czyli 193 pliki tracą bramkę właściciela**, a 651 plików klasy B traci ścieżkę wdrożenia z klasy B. Dlatego pierwszy PR etapu 3 (klasa C) dodaje wzorce `src/` obok `kod/`, a test porównuje klasę każdego przenoszonego pliku przed i po. To samo dotyczy pojedynczych plików wymienionych z nazwy w etapie 2.

**Lista kontrolna etapu 5:** `/opt/<m>`, `policy.toml`, `klasy.json`, timery i jednostki systemd, `wiring.yaml`, kafelek Homepage, Gatus, ścieżki kopii i `zrzuty-baz`. Kolejność: świeża kopia → zatrzymanie starego projektu → skopiowanie danych → start nowego → smoke → kopia z pierwszej nocy → ciągłość rotacji kopii.
- **Dwa projekty naraz.** 16 z 22 plików compose nie ma `name:`, więc nazwa projektu bierze się z katalogu. Nowy katalog = nowy projekt, a stary działa dalej i trzyma porty oraz `container_name`. Najpierw osobny PR wpisuje `name:` ze starą wartością.
- **Dane w `/opt/<m>`** są podmontowane z katalogu, więc kopiuje się je przy zatrzymanym stosie.
- **Puste wolumeny** grożą tylko modułom z nazwanymi wolumenami bez `name:` (`firefly`, `immich-power-tools`, `langfuse`). Żaden z nich nie zmienia nazwy.
- **Ciągłość rotacji kopii.** Własną kopię danych mają `poczta`, `zdrowie` i `iphone-kopia`. **Przed pierwszym przemianowaniem** sprawdzenie na żywo (tylko odczyt): lista grup PBS z liczbą i datą najstarszej kopii oraz `restic snapshots` ze ścieżkami i hostem. Nazwy i ścieżki niżej pochodzą z kodu i kart, więc przy różnicy obowiązuje stan z hosta, a etap 5 czeka na poprawkę. Wynik to punkt odniesienia do porównania po zmianie. PR zmienia nazwę modułu, ale **nie** grupę PBS (`mail-auto`, `zdrowie-auto`, `iphone-auto`) ani folder danych (`/mnt/crucial/…`, na ASUS-ie `/mnt/datastore/wd12/iphone-kopia`). Nowe `id` to nowa grupa PBS: historia zaczyna się od zera, a starej grupy nikt już nie przycina. Nowy folder zmienia zestaw ścieżek, więc restic liczy retencję od nowa, a stare migawki zostają. Sprawdzenie po pierwszej nocy: ta sama grupa PBS ma o jedną kopię więcej niż przed zmianą (albo tyle samo po przycięciu), najstarsza kopia się nie zmieniła poza zwykłą retencją, a `restic snapshots` pokazuje te same ścieżki. Po 14 dniach powtórka. Pozostałe moduły są tylko w `vzdump` swojego CT; tam sprawdza się, czy nowy `/opt/<m>` jest w obrazie. `zrzuty-baz` (7 sztuk na bazę) nie obejmuje żadnego z modułów zmieniających nazwę.
- **Cofnięcie:** stary katalog zostaje 7 dni, ale bez danych zapisanych po przełączeniu. Powrót po pierwszym nowym zapisie wymaga skopiowania danych z powrotem.

**Ciągłość historii.** `git log --follow` działa tylko dla pojedynczego pliku, więc nie wystarczy. Jedna tablica `E/tokens/kod/module_aliases.yaml`: wpis `{old, new, since}`, gdzie `old` i `new` to prefiksy ścieżek albo nazwy modułów. Od pierwszego dnia zawiera `deploy/<m>/` → `.ai/modules/<m>/`, a każdy PR z etapu 5 dopisuje swój wiersz. Czytają ją licznik kosztów (ścieżki z gita), `langfuse-zrodla` (pole `service`) i `nodes.py`. Historycznych danych w Langfuse i ledgerze nie przepisujemy: tłumaczenie jest przy odczycie. Test: suma zadań i kosztów przed zmianą nazwy = po niej.

**Czego strażnik nie zrobi:** skrypt nie zna polskiego. Wykrywa znane polskie człony (lista z obecnych nazw) i polskie litery w nazwach, komentarzach i docstringach dodanych linii. Resztę, np. `raport` albo `test_zapis`, wyłapuje recenzja PR, więc zasada trafia też do jej kryteriów. Nieaktualny wpis na liście to ostrzeżenie, nie FAIL, żeby każdy PR ze zmianą nazwy nie musiał dotykać pliku klasy C.
