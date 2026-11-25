# Recenzja PR przez Cezara i auto-merge

Każdy PR agenta recenzuje Cezar (CT 104). PR klasy A (niskie ryzyko) i klasy B (stosy aplikacji w CT 101) agent merguje sam, gdy CI i recenzja przejdą; klasa B potrzebuje dwóch niezależnych recenzji. Resztę dalej mergujesz Ty ([HOM-86](https://linear.app/pawel-linkshell-homelab/issue/HOM-86), [HOM-132](https://linear.app/pawel-linkshell-homelab/issue/HOM-132)).

## Przepływ

1. Agent otwiera PR (nigdy jako szkic, HOM-564) i czeka na zielone CI (zasada HOM-84 w `CLAUDE.md`).
2. Agent uruchamia [`scripts/agent/pr-review`](https://github.com/pawellinkshell/homelab/blob/main/scripts/agent/pr-review) z numerem PR i treścią zadania z Lineara. Skrypt startuje w Cezarze workflow `pr-review` ([`.ai/cezar/workflows/pr-review.yaml`](https://github.com/pawellinkshell/homelab/blob/main/.ai/cezar/workflows/pr-review.yaml)) dla commita na czubku PR (head SHA).
3. Recenzent (osobny agent Claude w CT 104, bez prawa zmian) przechodzi na ten commit i buduje macierz PASS/FAIL:
   - wiersze A: „Kryteria akceptacji” z zadania,
   - wiersze R: zasady z `CLAUDE.md` (język, dokumentacja, sekrety, adresy IP, `.github/workflows/`, zakres, commity),
   - wiersze V: wiersze recenzji z Macierzy Sprawdzalności dla typów zmian w tym PR (niżej),
   - wiersze C: poprawność kodu, bezpieczeństwo, testy.
4. Krok `verdict` (polecenie, nie agent) sprawdza, że recenzja dotyczy tego samego commita, że recenzent nic nie zmienił i że ostatnia linia to `VERDICT: pass`.
5. `pr-review` wkleja wynik jako komentarz do PR. Agent wpisuje go też do zadania w Linearze.
6. FAIL: agent poprawia, wypycha i uruchamia recenzję od nowa. Najwyżej 5 rund, potem pyta Ciebie.
7. PASS: agent uruchamia [`scripts/agent/automerge`](https://github.com/pawellinkshell/homelab/blob/main/scripts/agent/automerge).
   - Klasa A albo B: skrypt merguje (squash) i agent pisze komentarz w Linearze. Po klasie B agent wdraża stos.
   - Klasa C, plik spoza klas albo odmowa klasy B: skrypt odmawia i podaje powód. Agent zgłasza Ci PR gotowy do merge'u.

   Podział na klasy: [niżej](#klasy-pr).

**Recenzja bez udziału właściciela (HOM-564).** Każdy otwarty PR dostaje recenzję, także szkic i PR z gałęzi `worktree-*`. Jeśli PR nie ma żadnego wyniku recenzji (`REVIEW_PASS`/`REVIEW_FAIL` w dzienniku zdarzeń) 20 minut po tym, jak CI na jego czubku zrobiło się zielone, timer `pr-powiadomienia` w CT 103 sam oznacza szkic jako gotowy, pobiera treść zadania z Lineara i uruchamia `pr-review`. Robi to raz na commit, najwyżej dwa PR-y na przebieg; nieudany start ponawia po 30 minutach. Prośba do właściciela o scalenie (klasa C) pojawia się dopiero po `VERDICT: pass` i zielonym CI i mówi o tym wprost (`scripts/agent/owner-inbox check` odrzuca prośbę bez tego).

## Limit przebiegów i recenzja przyrostowa (HOM-180)

`pr-review` sam pilnuje limitu, zanim uruchomi przebieg:

- **Najwyżej 5 przebiegów na PR.** Skrypt liczy przebiegi `pr-review` tego PR w API Cezara (po linii `PR: #n`, którą skrypt pisze na początku zadania; pole `prNumber` z API to tylko zapas, bo Cezar wyprowadza je z dowolnego PR wymienionego w treści, HOM-190; przerwane przebiegi się nie liczą). Szósty odmawia z kodem wyjścia 5 i komunikatem „Ask the owner”. Agent wpisuje wtedy otwarte uwagi do Lineara i pyta Ciebie. Gdy się zgodzisz, agent uruchamia skrypt z `--owner-approved`: jedna zgoda to jeden dodatkowy przebieg.
- **Bez drugiej recenzji tego samego commita.** Gdy head SHA PR miał już przebieg (także trwający), skrypt odmawia z kodem 6. Najpierw poprawki i nowy push. `--owner-approved` pozwala i na to, np. gdy przebieg padł z przyczyn technicznych.
- **Każdy kolejny przebieg jest przyrostowy.** Pierwszy przebieg czyta cały PR. Następne dostają w treści zadania:
  - w nagłówku (nad pierwszą pustą linią, pisze go tylko skrypt) linie `Previous-Run: <id przebiegu>` i `Previous-Head: <SHA>`,
  - blok „Incremental review” z wierszami FAIL i sekcją „Fixes required” poprzedniego przebiegu (gdy w `graphState` brak wyniku, skrypt bierze go z historii zdarzeń przebiegu).

  Recenzent przechodzi w tryb przyrostowy tylko po liniach `Previous-` w nagłówku (HOM-190). Najpierw sam sprawdza poprzedni przebieg: czy poprzedni SHA jest przodkiem nowego (`git merge-base --is-ancestor`) i czy na PR jest komentarz `cezar-pr-review` tego przebiegu z tymi samymi wierszami FAIL (`gh pr view --json comments`, tylko odczyt). Potem sam liczy `git diff <poprzedni SHA>..<nowy SHA>` tylko dla plików tego PR (zmiany wniesione mergem `main` odpadają), sprawdza poprawki i nowe zmiany, a wiersze macierzy, których zmiany nie dotykają, przepisuje z komentarza („unchanged since …”). Gdy coś się nie zgadza (np. force-push, brak komentarza albo kilka pasujących, komentarz edytowany albo bez macierzy, werdykt FAIL bez zapisanych wierszy FAIL, inne wiersze lub werdykt), robi pełną recenzję i pisze o tym w uwagach.

  Dlaczego tak: tekst PR i zadania z Lineara pisze autor. Blok „Incremental review” wklejony w opis PR nie włącza trybu przyrostowego, a diffu z treści zadania recenzent nie używa. Podszycie najwyżej kosztuje pełną recenzję, nie omija sprawdzenia.

## Przebieg przerwany limitem użycia (HOM-153)

Gdy recenzent trafi na limit Claude („You've hit your 5-hour limit”), Cezar kończy przebieg jako nieudany i sam go wznawia po resecie limitu, krokiem `continue-1` („kontynuuj”). Taki przebieg nie jest FAILem:

- `pr-review` kończy się kodem 7, nie wstawia komentarza na PR, a check „Cezar review” zostaje żółty („Przerwane limitem”);
- przerwany przebieg nie liczy się do limitu 5, a kolejny przebieg przyrostowy bierze za punkt odniesienia ostatnią prawdziwą recenzję;
- start nowej recenzji tego samego commita też kończy się kodem 7 z poleceniem, na co czekać.

Po wznowieniu agent uruchamia `scripts/agent/pr-review --result <przebieg>`. Krok `verdict` we wznowionym przebiegu się nie wykonuje, więc skrypt stosuje tę samą regułę do tekstu recenzji z ostatniego kroku: tekst musi zawierać `Head: <SHA>` tego commita, a ostatnia linia (bez znaczników `CEZ:`) to `VERDICT: pass`. Tak samo sprawdza to `automerge`.

Kody wyjścia: 0 PASS, 1 FAIL, 2 zły PR albo wywołanie, 3 błąd API Cezara, 4 przekroczony czas, 5 limit przebiegów, 6 commit już recenzowany, 7 przebieg przerwany limitem użycia (czekaj na wznowienie).

## Check „Cezar review” na PR (HOM-101)

Recenzję widać na liście checków PR jako **Cezar review**:

- żółty (pending) „Recenzja trwa” od startu przebiegu,
- zielony (PASS) albo czerwony (FAIL) po werdykcie, z linkiem do komentarza z macierzą.

Nie merguj PR, dopóki ten check nie jest zielony. Gdy go nie ma, recenzja jeszcze nie ruszyła (agent czeka na CI). GitHub Free nie zablokuje merge'u w prywatnym repo, więc to tylko informacja.

Wymaga uprawnienia **Commit statuses: Read and write** w tokenie agenta. Bez niego recenzja działa jak dotąd, tylko bez checka.

## Klasy PR

`automerge` przypisuje każdy zmieniony plik do klasy. O PR decyduje najostrzejsza: jeden plik klasy C albo spoza klas i PR merge'ujesz Ty ([HOM-132](https://linear.app/pawel-linkshell-homelab/issue/HOM-132)).

| Klasa | Pliki | Kto merguje |
|---|---|---|
| **A** — niskie ryzyko | `docs/**`, pliki `README.md`, `mkdocs.yml`, karty OKF `.ai/okf/*.md`, karty usług Cezara `.ai/cezar/services/*/card.md` i `generated.md` (HOM-400), testy `scripts/agent/test_*.py` i `scripts/checks/test_*.py` poza `test_automerge.py`, `.ai/okf-format.md`, słowniki domen `.ai/cezar/domains/*.yaml` i zdarzenia usług `.ai/cezar/services/*/events.yaml` (HOM-460), `scripts/**` poza klasą C | agent |
| **B** — stosy aplikacji w CT 101 | `deploy/<stos>/**` dla stosów z listy niżej, razem z plikami klasy A | agent, gdy nie trafi żadna odmowa |
| **C** — zabezpieczenia | lista niżej | Ty |
| poza klasami | reszta `deploy/` (nowy stos, `vaultwarden`), pliki w katalogu głównym repo | Ty |

### Klasa B

Stosy Docker Compose w CT 101: `beets`, `ezviz-proxy`, `filebrowser`, `firefly`, `homepage` (także konfiguracja panelu i `hoststats`), `immich`, `immich-power-tools`, `jellyfin`, `navidrome`, `paperless`, `poczta`, `tailnet` (węzły Tailscale Serve, HOM-296), `wymiana`. `vaultwarden` (sejf z hasłami) zostaje u Ciebie. Nowy stos trafia na listę dopiero w PR, który merge'ujesz Ty.

Pliki, które decydują, co działa i do czego ma dostęp, zawsze merge'ujesz Ty. Skrypt nie czyta więc składni Compose, Dockera ani powłoki. Twoja decyzja z 2026-11-12: siedem rund recenzji HOM-132 znajdowało kolejne zapisy, których czytnik linia po linii nie widział (np. `${A:-..}` w ścieżce montowania).

Klasa B odmawia, gdy PR:

- **zmienia albo dodaje plik compose** (`compose*.yml`, `docker-compose*.yml`), **`Dockerfile`/`Containerfile`** (każda nazwa, która je zawiera), **`*.env.example`** albo cokolwiek w **`deploy/<stos>/ts-config/`** (Tailscale Serve i Funnel);
- **zmienia plik YAML/JSON stosu, który mógłby być plikiem compose**: ma klucz `services` (w dowolnym zapisie), sekwencję `\x…`/`\u…`, znak sterujący albo BOM. Compose umie wczytać plik o dowolnej nazwie, więc skrypt sprawdza treść z bazy i z czubka PR (API GitHuba); gdy pliku nie da się pobrać, odmawia;
- **dodaje plik `.env`**;
- **usuwa albo przenosi plik** (usuwać i przenosić wolno tylko w `docs/`, tak jak w klasie A).

Sam agent merguje resztę stosu: konfigurację Homepage, `hoststats`, kod i skrypty aplikacji, ich pliki konfiguracyjne i `manifest.json` (co instaluje `pve-op app-deploy`, sprawdza sam `pve-op`).

Czego skrypt nie wykryje: szkodliwej zmiany w kodzie albo konfiguracji aplikacji. Tu strażnikiem jest recenzja Cezara, a dla klasy B także druga, niezależna recenzja (niżej).

#### Druga recenzja klasy B (HOM-586)

PR klasy B scala się i wdraża bez człowieka, więc jedna recenzja to za mało. `automerge` wymaga dla klasy B dwóch PASS na tym samym SHA:

1. zwykłej recenzji `pr-review` (Opus, macierz kryteriów),
2. drugiej recenzji: `scripts/agent/pr-review <PR> --issue-file F --drugi` uruchamia w Cezarze workflow `pr-review-b` (`.ai/cezar/workflows/pr-review-b.yaml`). Ma inny prompt (szuka tego, co zepsuje albo osłabi działający stos: uruchomienie, dane, ekspozycja, wycofanie, zgodność z opisem PR), inny model (Sonnet), nie czyta pierwszej recenzji i zawsze recenzuje cały PR. Komentarz w PR ma znacznik `cezar-pr-review-b`, status commita „Cezar review B”, osobny limit 5 przebiegów.

W drugiej recenzji są trzy kontrole deterministyczne bez modelu, skrypt `scripts/agent/recenzja-b`. Zasady bierze zawsze z bazy (`origin/main`), nigdy z PR, więc PR nie poluzuje reguł, które go oceniają:

- **K1 pliki właściciela**: żadna zmieniona ścieżka (ani źródło przeniesienia) nie ma właściciela w `.github/CODEOWNERS` (ostatni pasujący wzorzec wygrywa). To niezależne od `automerge` wyliczenie różnicy klas;
- **K2 sekrety**: żadna dodana linia nie zawiera wartości o kształcie sekretu (`secret_values()` z `scripts/checks/check_secrets.py`); plik bez diffu (binarny, za duży) też odmawia;
- **K3 zakres**: każda zmieniona ścieżka w `deploy/` mieści się w `write_paths` któregoś agenta usługi (`.ai/cezar/services/*/agent.yaml`).

Kontrole działają dwa razy: jako krok `kontrole` przebiegu `pr-review-b` (znalezisko kończy przebieg porażką, cokolwiek napisał recenzent) i jeszcze raz w `automerge` na danych z API GitHuba. Ręcznie: `scripts/agent/recenzja-b --base origin/main --head HEAD` (kod 0 brak znalezisk, 1 znaleziska, 2 błąd).

Merge to nie wdrożenie. Po merge'u klasy B skrypt wypisuje zmienione stosy, a agent wdraża te z manifestem (`ssh pve-op app-deploy <stos>`, [opis](pve-op.md#stosy-dockera-w-ct-101-app-deploy)) i sprawdza wynik. Stosy bez manifestu (`immich`, `immich-power-tools`, `beets`, `filebrowser`, `firefly`) wdrażasz jak dotąd.

### Klasa C

Zawsze Ty, nawet gdy plik pasuje do klasy A albo B:

- `CLAUDE.md` i `CLAUDE.local.md` w dowolnym katalogu, `.claude/**` w dowolnym katalogu, `.ai/**` poza kartami OKF i kartami usług Cezara (`.ai/okf/*.md`, `.ai/cezar/services/*/card.md`, `generated.md`; karty OKF są w klasie A od [HOM-285](https://linear.app/pawel-linkshell-homelab/issue/HOM-285), karty usług od HOM-400) oraz poza `.ai/okf-format.md`, `.ai/cezar/domains/*.yaml` i `.ai/cezar/services/*/events.yaml` (klasa A od HOM-460), `.github/**`,
- `scripts/agent/**`, `scripts/checks/**` poza testami `test_*.py` w tych katalogach (oprócz `scripts/agent/test_automerge.py`; klasa A od HOM-460), `scripts/jev/**`,
- `deploy/pve-op/**`, `deploy/claude-gate/**`, `deploy/claude-code/**`, `deploy/cezar/**`,
- komponenty, które `pve-op deploy` instaluje jako root: `deploy/nightly-backup/**`, `deploy/glances/**`, `deploy/update-report/**`, `deploy/vzdump-check/**`, `deploy/unattended-upgrades/**`, `deploy/claude-usage/**`, `deploy/smoke/**`, `deploy/bramka/**` (bramka podglądu w CT 108, [HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309)),
- konfiguracja Renovate, `.gitmodules`.

Tę samą listę ma [`.github/CODEOWNERS`](https://github.com/pawellinkshell/homelab/blob/main/.github/CODEOWNERS); test pilnuje, żeby obie się zgadzały. GitHub Free nie egzekwuje `CODEOWNERS` w prywatnym repo, więc plik jest opisem zasady i zacznie działać, gdy repo dostanie ochronę gałęzi.

Listy są w kodzie `automerge`, który leży w `scripts/agent/` (klasa C). Agent nie poszerzy więc żadnej klasy sam.

## Warunki merge'u

`automerge` merguje tylko wtedy, gdy wszystko jest spełnione. W każdym innym przypadku odmawia i wypisuje powody:

- wyłącznik nie jest włączony,
- PR jest otwarty, nie jest draftem i ma w opisie `Closes HOM-xx`,
- GitHub Actions dla head SHA jest zielony: każdy krok ocenia najnowszy przebieg, w którym ten krok się wykonał ([HOM-236](https://linear.app/pawel-linkshell-homelab/issue/HOM-236)). Nowszy zielony przebieg zastępuje więc starszy czerwony, np. po poprawie opisu PR. Przebieg po edycji opisu sprawdza tylko opis, więc nie zakryje czerwonego kroku kodu z wcześniejszego pełnego przebiegu. Każdy niezakończony przebieg tego SHA wstrzymuje merge,
- najnowszy przebieg Cezara `pr-review` dla tego PR i tego samego SHA skończył się (`status` `done`), a jego ścieżka w grafie (`graphState.taken`) kończy się wyjściem `pass` kroku `verdict`; sam stan kroku „done” nie wystarcza, bo w grafie krok `if` jest „done” na obu wyjściach (HOM-398). Przebieg bez ścieżki ocenia się po stanie kroku `verdict` (sprawdzane w API Cezara, nie w komentarzach PR); dla przebiegu wznowionego po limicie ta sama reguła na tekście ostatniego kroku ([wyżej](#przebieg-przerwany-limitem-użycia-hom-153)),
- każdy plik jest klasy A albo B i nie trafia żadna odmowa klasy B,
- dla klasy B: najnowszy przebieg `pr-review-b` dla tego SHA przeszedł (ta sama reguła co wyżej) i kontrole K1–K3 nic nie znalazły ([druga recenzja](#druga-recenzja-klasy-b-hom-586)).

Merge jest przypięty do sprawdzonego commita (`gh pr merge --squash --match-head-commit`). Gdy ktoś wypchnie coś po sprawdzeniu, GitHub odrzuci merge.

Repo jest prywatne, a GitHub Free nie ma dla niego ochrony gałęzi. Strażnikiem jest więc skrypt i zasada w `CLAUDE.md`, nie GitHub.

## Etykiety PR (HOM-462)

Każdy PR ma etykiety, żeby w GitHubie było widać kolejkę właściciela, stan recenzji i to, co czeka na wdrożenie. Nadaje je `scripts/agent/pr-etykiety <PR>` (`--dry-run` tylko wypisuje). Uruchamiają go: hook po `gh pr create`, `pr-review` po wyniku, `automerge` po scaleniu. Workflow `.github/workflows/pr-etykiety.yml` (runner w CT 105, przy każdym pushu i scaleniu) dodaje właściciel po scaleniu HOM-462; dopóki go nie ma, sam nowy push nie zdejmuje etykiety `recenzja:*` — zrobi to dopiero kolejne uruchomienie skryptu.

| Grupa | Etykiety | Skąd |
|---|---|---|
| Klasa | `klasa:A`, `klasa:B`, `klasa:C` | pliki PR i reguły `automerge`; `klasa:C` = scala właściciel |
| Obszar | `obszar:<karta>` | karta OKF, której `code_refs` albo `docs` obejmują plik |
| Rodzaj | `rodzaj:feature`, `rodzaj:bug`, `rodzaj:improvement`, `rodzaj:docs` | etykiety zgłoszenia w Linear |
| Stan | `recenzja:pass`, `recenzja:fail` | komentarz Cezara dla bieżącego commita; przy następnym uruchomieniu skryptu po nowym pushu bez recenzji etykieta znika |
| Stan | `czeka-na-właściciela` | etykieta zgłoszenia w Linear |
| Wdrożenie | `do-wdrożenia` → `wdrożone` | scalony PR ze zmianą w `deploy/<x>/`; agent przełącza `--wdrozone` po wdrożeniu i sprawdzeniu |

Gotowe filtry:

- kolejka do scalenia przez właściciela: [`is:open label:klasa:C label:recenzja:pass`](https://github.com/pawellinkshell/homelab/pulls?q=is%3Aopen+label%3Aklasa%3AC+label%3Arecenzja%3Apass),
- scalone, a niewdrożone: [`is:merged label:do-wdrożenia`](https://github.com/pawellinkshell/homelab/pulls?q=is%3Amerged+label%3Ado-wdro%C5%BCenia),
- utknęły na recenzji: [`is:open label:recenzja:fail`](https://github.com/pawellinkshell/homelab/pulls?q=is%3Aopen+label%3Arecenzja%3Afail),
- jeden temat: np. [`label:obszar:okf`](https://github.com/pawellinkshell/homelab/pulls?q=label%3Aobszar%3Aokf).

## Wyłącznik i log (CT 103, konto `claude`)

| Co | Polecenie |
|---|---|
| Wyłączyć auto-merge | `touch ~/.config/homelab/automerge-disabled` |
| Włączyć z powrotem | `rm ~/.config/homelab/automerge-disabled` |
| Sprawdzić PR bez merge'u | `~/homelab/scripts/agent/automerge <PR> --check` |
| Log prób merge'u | `~/.local/state/claude-automerge/log.jsonl` |
| Przebiegi recenzji | `cezar-api runs` (workflow `pr-review`) |

Przy wyłączonym auto-merge recenzja Cezara działa dalej, a każdy PR merge'ujesz Ty.

## Koszt

Jeden przebieg `pr-review` to jeden agent Claude w CT 104, zwykle poniżej 1 USD. Recenzja dochodzi do kosztu zadania (zgoda na ok. +50% z HOM-70).

PR, który zmienia tylko pliki w `docs/`, recenzuje Sonnet: skrypt dodaje `"model": "sonnet"` do przebiegu. Pozostałe PR recenzuje Opus ([HOM-95](model-routing.md)).

## Testy

`python3 scripts/agent/test_pr_review.py` (udawane `gh` i `cezar-api`): komentarz i check na PR, wybór modelu, limit 5 przebiegów i `--owner-approved`, odmowa tego samego commita, treść przebiegu przyrostowego (HOM-180), przebieg przerwany limitem i wznowiony (HOM-153).

`python3 scripts/agent/test_automerge.py` (udawane `gh` i `cezar-api`, nic nie merguje): każda klasa, każda odmowa klasy B, zgodność listy klasy C z `CODEOWNERS` i z manifestami w `deploy/`. `run_checks.py` uruchamia testy z `scripts/agent/` przy każdej zmianie w tym katalogu.

## Macierz Sprawdzalności (HOM-394)

Dla każdego typu zmiany z góry wiadomo, czym się go sprawdza. Agent nie ocenia sam swojej pracy, tylko przechodzi przez wyrocznie. Plik: [`.ai/verifiability-matrix.json`](https://github.com/pawellinkshell/homelab/blob/main/.ai/verifiability-matrix.json) (klasa C, zmienia go tylko PR scalany przez Ciebie).

- **Typy zmian:** m.in. każda zmiana, dokumentacja, usunięty plik, karta OKF, sprawdzenia repo, skrypt agenta, inny skrypt, stos aplikacji (`deploy/`), workflow Cezara, klasa C, plus typy dla folderów z własnymi testami (Paperless, poczta, Jev, pve-op, hooki…). Typ rozpoznaje się po ścieżkach zmienionych plików; jeden plik może pasować do kilku typów.
- **Trzy rodzaje wyroczni:** statyczna (składnia, schemat, lint: `check_syntax.py`, `check_okf.py`, `check_links.py`, `check_manifests.py`…), behawioralna (testy, smoke po wdrożeniu `wdroz.py`, build `mkdocs` w CI, załadowanie workflow w Cezarze) i krzyżowa (recenzja `pr-review`). Każdy typ ma co najmniej jedną statyczną i jedną behawioralną albo jawne „brak” z powodem; pilnuje tego `scripts/checks/test_matrix.py`.
- **`run_checks.py`** wybiera sprawdzenia z macierzy (nie z kodu) i uruchamia wyrocznie etapu `checks`; wyrocznie późniejszych etapów (CI, recenzja, wdrożenie) tylko wypisuje. Zmiana w `scripts/checks/` albo w samej macierzy uruchamia wszystko.
- **`pr-review`** czyta macierz z `main` (PR nie osłabi własnych wyroczni) i dopisuje wiersze recenzji typów zmienionych plików do nagłówka zadania jako `V: <typ> | <wiersz>`; recenzent ocenia je jako wiersze V1..Vn.
- **Dziennik zdarzeń:** `run_checks.py` zapisuje wynik każdej wyroczni jako `CHECK_PASSED`/`CHECK_FAILED` z jej nazwą (`scripts/agent/zdarzenie stan HOM-xx` pokazuje „oracles: N pass, M fail”). Numer zadania bierze z nazwy gałęzi albo z opisów commitów; w CI GitHub i z `--no-events` nic nie zapisuje.
- Podgląd dla dowolnych ścieżek: `python3 scripts/checks/matrix.py <ścieżka>…` (typy, wyrocznie, wiersze V), poprawność pliku: `python3 scripts/checks/matrix.py --validate`.
