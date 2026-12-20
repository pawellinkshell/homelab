# Recenzja PR i auto-merge

Każdy PR agenta recenzuje agent w CT 104, w silniku Orca ([niżej](#silnik-recenzji-hom-728)). PR klasy A (nic na żywo) i klasy B (na żywo z potokiem, smoke i wycofaniem) agent merguje sam, gdy CI i recenzja przejdą; klasa B dostaje dwie niezależne recenzje, ale scalenie blokuje tylko pierwsza i kontrole K1–K3 drugiej (decyzja D2). PR tylko z dokumentacją nie potrzebuje recenzji modelu (decyzja D5, [niżej](#warunki-mergeu)). Resztę dalej mergujesz Ty ([HOM-86](https://linear.app/pawel-linkshell-homelab/issue/HOM-86), [HOM-132](https://linear.app/pawel-linkshell-homelab/issue/HOM-132)).

## Przepływ

1. Agent otwiera PR (nigdy jako szkic, HOM-564) i czeka na zielone CI (zasada HOM-84 w `CLAUDE.md`).
2. Agent uruchamia [`.ai/platform/engine/pr-flow/kod/pr-review`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/pr-flow/kod/pr-review) z numerem PR i treścią zadania z Lineara. Skrypt startuje w Orca workflow `pr-review` ([`.ai/orca/workflows/pr-review.yaml`](https://github.com/pawellinkshell/homelab/blob/main/.ai/orca/workflows/pr-review.yaml)) dla commita na czubku PR (head SHA).
3. Recenzent (osobny agent Claude w CT 104, bez prawa zmian) przechodzi na ten commit i buduje macierz PASS/FAIL:
   - wiersze A: „Kryteria akceptacji” z zadania,
   - wiersze R: zasady z `CLAUDE.md` (język, dokumentacja, sekrety, adresy IP, `.github/workflows/`, zakres, commity),
   - wiersze V: wiersze recenzji z Macierzy Sprawdzalności dla typów zmian w tym PR (niżej),
   - wiersze K (HOM-681): karty decyzji z `.ai/platform/decisions/` na `main` (bez `index.md`, kart wycofanych i zastąpionych); recenzent ocenia osobno tylko decyzje, których dotyczy diff, a resztę zbiera w jednym wierszu `K0` z wynikiem `N/A`,
   - wiersze C: poprawność kodu, bezpieczeństwo, testy, czytelność i utrzymanie (C4).

   Komentarz to tabela `# | Result | Evidence` ([HOM-730](https://linear.app/pawel-linkshell-homelab/issue/HOM-730)), bez tekstu kryteriów. W wierszu PASS i N/A dowód to jedna kotwica `plik:linia`, nazwa testu albo najwyżej 4 słowa. W wierszu FAIL jedno zdanie, a pod tabelą sekcja „Fixes required” z jednym zdaniem na taki wiersz. Innego tekstu nie ma. Druga recenzja ma ten sam format.

   Kryterium, którego recenzent nie może sprawdzić lokalnie ([HOM-754](https://linear.app/pawel-linkshell-homelab/issue/HOM-754)), dostaje PASS tylko z dowodem w opisie PR (linia `A<n>: …` w „Weryfikacja” w formie, którą przyjmuje `kryteria-dowody`: polecenie z wynikiem, SHA commita albo test czerwony → zielony), a bez dowodu FAIL. N/A zostaje dla kryterium, które nie dotyczy zmiany, i dla skutku możliwego dopiero po scaleniu, gdy linia `A<n>: N/A: …` podaje powód oraz polecenie sprawdzające albo zadanie HOM-xx. Brak czegoś, co mogło powstać w repo (kod, dokument, lista, konfiguracja), to FAIL, także gdy opis przenosi to do innego zadania, a nadal zamyka bieżące. W drugiej recenzji ta reguła dotyczy tylko B5, który ocenia każde kryterium zamykanego zadania, także pominięte w opisie albo oznaczone N/A; B1–B4 recenzent ocenia z plików w repo, a samo uruchomienie stosu sprawdza po scaleniu smoke `app-deploy`/`deploy` z wycofaniem, więc brak dowodu startu nie jest FAIL.
   Przed recenzentem krok `weryfikatory` ([HOM-683](https://linear.app/pawel-linkshell-homelab/issue/HOM-683), skrypt [`.ai/platform/engine/orca/kod/weryfikatory`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/orca/kod/weryfikatory) z gałęzi bazowej) daje każdemu wierszowi V osobne wywołanie Sonneta (tylko odczyt: Read, Grep, Glob) z diffem plików tego typu. Najwyżej 8 wywołań na recenzję; wiersz bez oceny (limit, błąd modelu, FAIL bez dowodu) dostaje N/A z dowodem `unverified:` i ocenia go recenzent, nigdy cichy PASS. Skrypt i wynik z kosztem w USD (`orca-weryfikatory.md`) leżą w katalogu przebiegu, gdzie recenzent nie może pisać; kopia w katalogu git worktree służy recenzentowi do odczytu, a on przepisuje ją do wierszy V. Brak wyniku w katalogu przebiegu oblewa recenzję. Recenzent ocenia też wiersz C4 (czytelność i utrzymanie: FAIL tylko za realny koszt utrzymania; uwagi o stylu idą do sekcji `## Notes`).
4. Krok `verdict` (polecenie, nie agent) sprawdza, że recenzja dotyczy tego samego commita, że recenzent nic nie zmienił i że ostatnia linia to `VERDICT: pass` (końcowe linie `Exit yes` / `Exit no` ze wspólnej reguły statusu sesji są pomijane, każdy inny tekst po werdykcie daje FAIL, HOM-1634). Gdy recenzja pomija FAIL weryfikatora, krok dopisuje go i zmienia ostatnią linię na `VERDICT: fail`.
5. `pr-review` wkleja wynik jako komentarz do PR. Agent wpisuje go też do zadania w Linearze.
6. FAIL: agent poprawia i wypycha, a `merge-guard` uruchamia recenzję od nowa. Po 6 rundach `merge-guard` pyta Ciebie (HOM-1252; dodatkowe rundy z pliku rund, razem najwyżej 11). Po 11 rundach każda nowa głowa z commitem, który zmienia pliki (nie pusty, nie samo scalenie main), dostaje jeszcze jedną rundę bez Ciebie (HOM-1203); ten sam SHA nigdy nie jest recenzowany drugi raz. Przebiegi, które startuje `merge-guard`, mają limit równy jego budżetowi rund (HOM-1250); ręczne `pr-review` ma limit 5 przebiegów.
7. PASS: agent uruchamia [`.ai/platform/engine/pr-flow/kod/automerge`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/pr-flow/kod/automerge).
   - Klasa A albo B: skrypt merguje (squash) i agent pisze komentarz w Linearze. Po klasie B agent wdraża stos albo komponent i sprawdza wynik.
   - Klasa C, plik spoza klas albo odmowa klasy B: skrypt odmawia i podaje powód. Agent zgłasza Ci PR gotowy do merge'u.

   Podział na klasy: [niżej](#klasy-pr).

**Recenzja bez udziału właściciela (HOM-564).** Każdy otwarty PR dostaje recenzję, także PR z gałęzi `worktree-*`. Recenzje (i ewaluację, scalenie klas A i B oraz wdrożenie klasy B) uruchamia `merge-guard` w CT 103, gdy CI i etap 2 commita przeszły. Timer `pr-powiadomienia` od K7 ([HOM-855](https://linear.app/pawel-linkshell-homelab/issue/HOM-855)) nie uruchamia żadnej recenzji: szkic z zielonym CI oznacza jako gotowy (`merge-guard` zatrzymuje szkice) i zbiera wynik przebiegu, którego proces `pr-review --result` zginął. Prośba do właściciela o scalenie (klasa C) pojawia się dopiero po `VERDICT: pass` i zielonym CI i mówi o tym wprost (`.ai/platform/engine/pr-flow/kod/owner-inbox check` odrzuca prośbę bez tego, a także prośbę bez linku do PR tego repo i prośbę o PR bez wymaganej, zaliczonej ewaluacji głowicy).

Na laptopie właściciela (WSL) `pr-review` i `automerge` wykonują się w CT 103 i pokazują ten sam wynik ([HOM-757](https://linear.app/pawel-linkshell-homelab/issue/HOM-757), [opis](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/claude-code/kod/README.md)).

## Silnik recenzji (HOM-728)

`pr-review` (także `--drugi`) startuje przebiegi w Orca (rejestr przebiegów w CT 104, usługa `orca-rejestr`) i od [HOM-1326](https://linear.app/pawel-linkshell-homelab/issue/HOM-1326) to jedyny silnik. Komentarz recenzji ma nagłówek „Recenzja Orca” i znacznik `orca-pr-review`; stary znacznik sprzed Orca na dawnych PR czyta już tylko `task-cost` (dane historyczne kosztów, na stałe, [HOM-1636](https://linear.app/pawel-linkshell-homelab/issue/HOM-1636)), a checki nazywają się „Orca review”, „Orca review B” i „Orca review B (ręcznie)” ([HOM-1620](https://linear.app/pawel-linkshell-homelab/issue/HOM-1620)). Higiena też działa tylko w Orca ([HOM-1325](https://linear.app/pawel-linkshell-homelab/issue/HOM-1325)). Limit 5 przebiegów na PR, zasada „ten commit już zrecenzowany” i recenzja przyrostowa liczą wyłącznie przebiegi Orca. Gdy rejestr Orca nie odpowiada, start recenzji kończy się kodem 3. `--result` istniejącego przebiegu szuka go w rejestrze Orca. Gdy laptop nie jest połączony (brak serwera Orca), przebieg działa w tle w usłudze `orca-rejestr` (limit 512 MB pamięci). 

## Forma commitów i opisu PR (HOM-645)

Decyzja właściciela z 25.11: reguły formy są sztywne i sprawdzane deterministycznie. Błąd ma wyjść przy tworzeniu commita i PR, a nie dopiero w recenzji (25.11 odrzucono 57% recenzji, głównie za opis PR).

- **Reguły** są w jednym pliku: `.ai/platform/engine/checks/kod/forma.json`.
- **Commit** od 26.11: Conventional Commits, czyli `typ(zakres): temat (HOM-xx)` po angielsku, np. `feat(pr-review): check form before the run (HOM-645)`. Typy: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `build`, `perf`, `revert`. Starsze commity sprawdza tylko dawna reguła (angielski i HOM-xx).
- **Opis PR**: `Closes HOM-xx`, sekcje „Zmiany” i „Weryfikacja” (dla każdego kryterium A-n linia z dowodem), „Delta karty” przy zmianie karty OKF, linia `Klasa: A|B|C` zgodna z plikami, bez stopki Claude Code.
- **Walidator**: `python3 .ai/platform/engine/checks/kod/check_forma.py` (`commit`, `commits`, `pr`). Działa jako hook `commit-msg` (włączenie: `git config core.hooksPath .ai/platform/engine/checks/kod/hooks`), w `run_checks.py` i w `pr-review` przed uruchomieniem recenzji.
- **Tworzenie PR**: `.ai/platform/engine/pr-flow/kod/pr-utworz` składa opis z szablonu, wylicza klasę, sprawdza całość i dopiero wtedy wywołuje `gh pr create` (albo `gh pr edit` z `--edytuj N`). Przy błędzie nic nie wysyła. Treść sekcji (`--zmiany`, `--uwagi`, `--wdrozenie`, `--eval` oraz tekst po `=` w `--dowod` i `--delta`) podaje się wyłącznie plikiem albo przez stdin (`-`, raz na wywołanie): `--wdrozenie wdrozenie.md`, `--dowod A1=a1.md`, `--delta pr-review=delta.md`. Powłoka wykonuje grawisy i `$(…)` w podwójnym cudzysłowie, także w zdalnym łańcuchu `ssh`, zanim skrypt wystartuje; dwa razy uruchomiło to prawdziwe `ssh pve-op` (HOM-1498). Skrypt nie odróżni wyniku podstawienia od zwykłego tekstu, więc tekst podany wprost nadal przyjmuje, ale ostrzega; pustej treści odmawia (kod 2). Argument będący ścieżką istniejącego pliku jest czytany, więc `pr-opis` zapisuje tekst agenta do własnych plików i podaje tylko je.
- **Recenzja**: gdy forma się nie zgadza, `pr-review` kończy się kodem 8 bez przebiegu i bez kosztu. Gdy się zgadza, recenzent bierze wiersz R8 z wyniku walidatora.

## Ewaluacja przed recenzją (HOM-788)

PR ze ścieżkami typu `model-prompt` potrzebuje przed scaleniem zaliczonej ewaluacji `agent-eval-rfc` swojej głowicy ([opis](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/agent-eval/kod/README.md#bramka-przed-scaleniem)). `pr-review` sprawdza ją przed płatnym przebiegiem:

| Stan ewaluacji głowicy | Co robi `pr-review` |
|---|---|
| nie jest wymagana | recenzja jak dotąd |
| brak | uruchamia ją (raz na commit) i kończy się kodem 11, bez recenzji |
| trwa | kod 11, bez recenzji |
| FAIL, głowica za `main` albo trzy przebiegi bez oceny | kod 8 z powodem, bez recenzji |
| nieczytelna macierz, rejestr albo GitHub; reguł z `main` nie da się pobrać ani przez git, ani jako archiwum z GitHuba (dotyczy każdego PR); głowica zmieniła się w trakcie sprawdzania | kod 3, bez recenzji |
| zaliczona | recenzja startuje, w nagłówku zadania jest wiersz `M9` z id przebiegu |
| przepuszczona wyjątkiem właściciela (`/etc/homelab/eval-override`) | recenzja startuje, wiersz `M9: pass for head … by the owner's eval override`; tak samo w recenzjach A i B uruchamianych przez `merge-guard` (HOM-1406) |

Po kodzie 11 uruchom to samo polecenie jeszcze raz, gdy ewaluacja się skończy; PR bez żadnej recenzji bierze wtedy `merge-guard`. Po FAIL skrypt niczego nie powtarza: jedną powtórkę uruchamia agent (`rejestr.py start-eval`), a po niej sam wywołuje `pr-review`. Przypadek, który pada też na `main`, nie blokuje, chyba że PR ma plik klasy C albo spoza klas. Druga recenzja (`--drugi`) nie sprawdza ewaluacji, `--owner-approved` jej nie pomija. Reguły pochodzą z `automerge` z `main` (`.ai/platform/engine/pr-flow/kod/ewaluacja_pr.py`), więc PR ich nie osłabi.

Plik wyjątku istnieje tylko w CT 103 (tam działa `merge-guard`). `pr-review` uruchomiony w CT 104 go nie widzi i przy odmowie lub czekaniu dopisuje to do komunikatu: recenzję głowicy z wyjątkiem uruchom w CT 103 albo zostaw ją `merge-guard`.

## Limit przebiegów i recenzja przyrostowa (HOM-180)

`pr-review` sam pilnuje limitu, zanim uruchomi przebieg:

- **Najwyżej 5 przebiegów na PR** (ręcznie; przebiegi `merge-guard` mają limit z jego budżetu rund, HOM-1250). Skrypt liczy przebiegi `pr-review` tego PR w rejestrze Orca (po linii `PR: #n`, którą skrypt pisze na początku zadania; pole `prNumber` z rejestru to tylko zapas, HOM-190; przerwane przebiegi się nie liczą). Szósty odmawia z kodem wyjścia 5 i komunikatem „Ask the owner”. Agent wpisuje wtedy otwarte uwagi do Lineara i pyta Ciebie. Gdy się zgodzisz, agent uruchamia skrypt z `--owner-approved`: jedna zgoda to jeden dodatkowy przebieg.
- **Bez drugiej recenzji tego samego commita.** Gdy head SHA PR miał już przebieg (także trwający), skrypt odmawia z kodem 6. Najpierw poprawki i nowy push. `--owner-approved` pozwala i na to, np. gdy przebieg padł z przyczyn technicznych.
- **Każdy kolejny przebieg jest przyrostowy.** Pierwszy przebieg czyta cały PR. Następne dostają w treści zadania:
  - w nagłówku (nad pierwszą pustą linią, pisze go tylko skrypt) linie `Previous-Run: <id przebiegu>` i `Previous-Head: <SHA>`,
  - blok „Incremental review” z wierszami FAIL i sekcją „Fixes required” poprzedniego przebiegu (gdy w `graphState` brak wyniku, skrypt bierze go z historii zdarzeń przebiegu).

  Recenzent przechodzi w tryb przyrostowy tylko po liniach `Previous-` w nagłówku (HOM-190). Najpierw sam sprawdza poprzedni przebieg: czy poprzedni SHA jest przodkiem nowego (`git merge-base --is-ancestor`) i czy na PR jest komentarz recenzji tego przebiegu z tymi samymi wierszami FAIL (`gh pr view --json comments`, tylko odczyt). Potem sam liczy `git diff <poprzedni SHA>..<nowy SHA>` tylko dla plików tego PR (zmiany wniesione mergem `main` odpadają), sprawdza poprawki i nowe zmiany, a wiersze R, K i C, których zmiany nie dotykają, przepisuje z komentarza („unchanged since …”). Wiersze A, V i E ocenia od nowa w każdym przebiegu, bo ich numer to tylko pozycja na liście ([HOM-730](https://linear.app/pawel-linkshell-homelab/issue/HOM-730)). Poprzedni FAIL rozpoznaje po zdaniu z opisem, nie po numerze, i bez poprawki w diffie zostaje FAIL. Gdy coś się nie zgadza (np. force-push, brak komentarza albo kilka pasujących, komentarz edytowany albo bez macierzy, werdykt FAIL bez zapisanych wierszy FAIL, inne wiersze lub werdykt), robi pełną recenzję i dopisuje o tym jedną linię pod tabelą.

  Dlaczego tak: tekst PR i zadania z Lineara pisze autor. Blok „Incremental review” wklejony w opis PR nie włącza trybu przyrostowego, a diffu z treści zadania recenzent nie używa. Podszycie najwyżej kosztuje pełną recenzję, nie omija sprawdzenia.

## Sprawdzenia przed recenzentem (HOM-731)

Recenzja zaczyna od `python3 .ai/platform/engine/checks/kod/run_checks.py` na head SHA PR. Czerwony wynik kończy recenzję bez oceny reszty macierzy:

- **Orca:** węzeł `checks` (między `checkout` a `scope`) uruchamia sprawdzenia przed jakimkolwiek modelem; czerwone kończą przebieg na `checks.fail`. `pr-review --result` sam wstawia komentarz z jednym wierszem `S2 | FAIL`, końcówką wyjścia (40 linii) i `VERDICT: fail`, ustawia check na „FAIL S2” i zapisuje `REVIEW_FAIL` (z `etap: S2`), więc timer PR nie uruchamia recenzji ponownie. Taki przebieg nic nie kosztuje i **nie liczy się do limitu 5** (ani w `pr-review`, ani w regule `retry-limit` macierzy, ani w `limit_recenzji` wyzwalacza Orca), ale jego commit jest już zrecenzowany (kod 6): najpierw poprawka i push.
- **Tryb przyrostowy** bierze za punkt odniesienia ostatni przebieg z pełną macierzą; przebieg z samym wierszem `S2` (albo `S1`, albo `S3`: nieprzeczytany kawałek diffu) pomija. Gdy innego nie ma, recenzja jest pełna.

Środowisko nie daje czerwonego wyniku: `.ai/modules/glos/kod/test_slownik.py` bez `python3-venv` albo sieci dla pip pisze `SKIP .ai/modules/glos/kod/test_slownik.py: …` i kończy się kodem 0 tylko wtedy, gdy `.ai/modules/glos/kod/` nie różni się od bazy; gdy się zmienił albo różnicy nie da się odczytać, brak venv jest błędem (zepsuty słownik nie przejdzie bez testu). Dlatego host recenzji potrzebuje pakietu `python3-venv`, żeby ocenić PR zmieniający `.ai/modules/glos/kod/`; w CT 104 jest zainstalowany od 29.11.2026 (`apt-get install -y python3-venv`). Testy `pr-powiadomienia` nie potrzebują katalogu `~/homelab`.

## Etap 2 w jednym miejscu (HOM-800)

Decyzja właściciela z 2026-12-01: sprawdzenia deterministyczne idą raz na commit, zanim ruszy jakikolwiek model. `.ai/platform/engine/pr-flow/kod/etap2 <PR>` liczy wynik dla głowy PR i zapisuje go w `~/.local/state/homelab/etap2/<sha>.json` (CT 103). Pola:

- `run_checks`: `run_checks.py --base origin/main` na głowie (osobny worktree, jak w CI i w węźle `checks`);
- `k1_k3`: tylko klasa B, `recenzja-b` wzięty z `origin/main` (K1 pliki właściciela, K2 sekrety, K3 zakres agentów);
- `model_prompt`: ścieżki typu `model-prompt` z macierzy wymagają głowy zawierającej `origin/main` (sam eval sprawdza dalej `automerge`);
- `plan_wdrozenia`: PR klasy B, który zmienia stos albo komponent w `deploy/<x>/` albo w `<x>/kod/` jednego z korzeni kodu (bez `*.md` i testów), podaje w linii `Wdrożenie:` albo w sekcji `## Wdrożenie` trzy części z etykietami: `Wdrożenie: <komenda>; Sprawdzenie: <jak>; Wycofanie: <jak>` (HOM-1143). Część `Wdrożenie` to dokładnie tekst wygenerowany z `policy.toml`: po jednej komendzie `` `ssh pve-op app-deploy <x>` `` albo `` `ssh pve-op deploy <x>` `` na cel, alfabetycznie, rozdzielone `, `; każdy inny tekst to luka, a komunikat podaje oczekiwaną linię. `pr-utworz` wstawia tę część sam, więc w pliku dla `--wdrozenie` pisze się tylko `Sprawdzenie: …; Wycofanie: …`. `Sprawdzenie` i `Wycofanie` muszą być i nie mogą być puste (`brak`, `bez`, `nie dotyczy` to luka), a ich treść stoi w tej samej linii co etykieta; dalsze linie mogą dodać szczegóły, ale nie wypełnią pustej części. `pve-op` wolno w nich nazwać tylko jako całą komendę w jednej parze backticków, `` `ssh pve-op <operacja> …` ``: w `Sprawdzenie` operacja odczytu (`READ_OPS`), w `Wycofanie` operacja zmieniająca (`LANES` bez `READ_OPS`). Listy czytane są, bez uruchamiania, z `.ai/platform/services/pve-op/kod/pve-op` z `origin/main`. Kroki przed wdrożeniem idą pod osobną etykietę `Przed wdrożeniem:` (jedna linia), której bramka nie czyta; `pr-utworz` daje ją w osobnej linii nad linią `Wdrożenie:`. Skoro ta część nie jest czytana, komenda wdrożenia wpisana tam (np. `ssh pve-op deploy <stos>`) też przejdzie; ocenia to recenzent. Granica: tekstu bez `pve-op` oraz tego, czy operacja dotyczy właściwego celu i coś sprawdza (np. `help` i `recent` to operacje odczytu), bramka nie ocenia; robi to recenzent. Politykę i listy czyta tylko PR klasy B ze zmianą do wdrożenia, zawsze z `origin/main`, nigdy z checkoutu ani z głowy PR (PR, który zmienia te pliki, jest klasy C i planu nie potrzebuje). Gdy nie da się ich pobrać, odczytać albo sparsować, albo mają inną strukturę (`[apps]`/`[deploy]` nie jest tabelą, `stacks`/`components` nie jest listą napisów, `READ_OPS` i `LANES` nie są pojedynczymi literałami: zbiorem i słownikiem napisów), plan blokuje z komunikatem „nie udało się odczytać policy.toml albo pve-op; uruchom ponownie, to nie błąd opisu PR”: przy ponownym odczycie zapisanego wyniku nic się nie zapisuje (następne wywołanie próbuje znowu), a gdy `git show` albo parser zawiedzie po udanym pobraniu w przebiegu liczącym, zapisuje się plan z błędem bez `plan_key`.

`pr-review` po sprawdzeniu limitu (kody 5 i 6) bierze ten wynik, a gdy go nie ma, najpierw uruchamia etap 2:

- **porażka**: kod 8 jak przy formie, bez przebiegu i bez kosztu modelu, nie liczy się do limitu; check „FAIL etap 2” z pierwszym powodem. Poprawka i push; sam opis PR poprawia `pr-utworz --edytuj` (plan jest czytany z opisu na nowo, bez nowego commita).
- **sukces**: nagłówek zadania dostaje linię `S2: pass <sha> run_checks [K1-K3]`, a węzły Orca `checks` (`pr-review`) i `kontrole` (`pr-review-b`) nie uruchamiają sprawdzeń drugi raz (`.ai/platform/engine/orca/kod/glowa-pr etap2`).
- **brak wyniku** (błąd albo dłużej niż 30 min): tylko ostrzeżenie; workflow sprawdza sam, jak przed HOM-800.

Sprawdzenia liczą dwa procesy w tle: nadzorca i uruchomiony przez niego worker, więc przerwany `pr-review` (efektor `merge-guard` daje mu 420 s) ich nie zabija; kolejne wywołanie czeka na wynik. Kto co zapisuje (HOM-814):

- **worker** pisze tylko prywatny plik swojego przebiegu `<sha>.<pid wywołującego>-<uuid>.json` (plik tymczasowy, `fsync`, podmiana), jako ostatnią czynność;
- **nadzorca** publikuje ten wynik do wspólnego `<sha>.json` dopiero, gdy worker zakończył się kodem 0. Nieudany lub zabity worker albo nieudana publikacja nie publikują nic: prywatny plik znika, a powód trafia do `<sha>.err`;
- **wywołanie, które uruchomiło przebieg**, odpowiada tylko opublikowanym wynikiem tego przebiegu: z `<sha>.json`, dopóki wskazuje ten przebieg, a gdy zastąpił go późniejszy, ze swojego prywatnego pliku po kodzie 0 nadzorcy; inaczej nie ma wyniku. Wywołanie, które dołączyło do cudzego przebiegu, czyta wspólny plik;
- wywołanie usuwa tylko prywatne pliki swojego przebiegu. Pliki procesów, które już nie istnieją, sprząta następne wywołanie, gdy żaden przebieg dla tego SHA nie działa.

`etap2 <PR> --nowy` liczy od nowa (np. po awarii hosta): czeka, aż skończy się przebieg, który już trwa, usuwa zapisany wynik i odpowiada tylko własnym przebiegiem. Gdy ten przebieg niczego nie opublikuje, wyniku nie ma (kod 2 albo 4); starego nie dostaniesz. Publikacja, usunięcie i start przebiegu idą pod blokadą `<sha>.guard`; plan wdrożenia z nowego opisu PR trafia tylko do wyniku opublikowanego w tej chwili.

## Przebieg przerwany limitem użycia (HOM-153)

Gdy recenzent trafi na limit Claude („You've hit your 5-hour limit”), przebieg Orca kończy się jako nieudany i nikt go nie wznawia. Taki przebieg nie jest FAILem:

- `pr-review` kończy się kodem 7, nie wstawia komentarza na PR, a check „Orca review” zostaje żółty („Przerwane limitem”);
- przerwany przebieg nie liczy się do limitu 5, a kolejny przebieg przyrostowy bierze za punkt odniesienia ostatnią prawdziwą recenzję;
- ten sam commit można zrecenzować ponownie po resecie limitu (nowy przebieg, bez wznawiania).

Pusty przebieg (HOM-1268, HOM-1332): gdy krok modelu nie wystartował (kod kroku 126/127, np. brak `claude` w PATH po `ssh`) albo zakończył się błędem bez żadnej odpowiedzi (np. Codex z kodem 1 po wyczerpaniu limitu konta w recenzji B sprzed HOM-1334, gdy recenzję B robił Codex; kod 124, czyli przekroczony czas kroku, nadal liczy się jako przebieg), przy koszcie 0 i zerze tokenów, to awaria infrastruktury, nie recenzja. `pr-review` kończy się kodem 13 (`verdict=infra`), nie wstawia komentarza ani FAIL-a, status dostaje stan `error`, który merge-guard czyta jako „nieznane” (jedna ponowna próba, bez rundy), przebieg nie liczy się do limitu, a ten sam commit można zrecenzować ponownie.

Kody wyjścia: 0 PASS, 1 FAIL, 2 zły PR albo wywołanie, 3 błąd rejestru Orca, 4 przekroczony czas, 5 limit przebiegów, 6 commit już recenzowany, 7 przebieg przerwany limitem użycia (po resecie uruchom recenzję ponownie), 13 pusty przebieg bez modelu (awaria hosta, uruchom ponownie), 8 błędy formy PR albo odmowa ewaluacji, 11 ewaluacja przed recenzją ruszyła albo trwa, 12 głowica PR jest inna niż w `PR_REVIEW_GLOWICA` (ustawia ją timer; nic nie startuje).

## Check „Orca review” na PR (HOM-101)

Recenzję widać na liście checków PR jako **Orca review**:

- żółty (pending) „Recenzja trwa” od startu przebiegu,
- zielony (PASS) albo czerwony (FAIL) po werdykcie, z linkiem do komentarza z macierzą.

Nie merguj PR, dopóki ten check nie jest zielony. Gdy go nie ma, recenzja jeszcze nie ruszyła (agent czeka na CI). GitHub Free nie zablokuje merge'u w prywatnym repo, więc to tylko informacja.

Wymaga uprawnienia **Commit statuses: Read and write** w tokenie agenta. Bez niego recenzja działa jak dotąd, tylko bez checka.

## Klasy PR

Klasy wynikają z ryzyka, nie z katalogu ([HOM-584](https://linear.app/pawel-linkshell-homelab/issue/HOM-584)). `automerge` przypisuje każdy zmieniony plik do klasy. O PR decyduje najostrzejsza: jeden plik klasy C albo spoza klas i PR scalasz Ty.

| Klasa | Kiedy | Pliki | Kto scala |
|---|---|---|---|
| **A** | nic nie działa na żywo | `docs/**`, pliki `README.md`, `mkdocs.yml`, karty OKF `.ai/okf/*.md`, `.ai/okf-format.md`, `.ai/index.md`, pliki agentów usług w `.ai/platform/services/*/agent/` i `.ai/modules/<m>/` poza `kod/` (także `agent.yaml`, `invariants.yaml`), słowniki domen `.ai/domains/*/domena.yaml`, testy `.ai/platform/engine/checks/kod/test_*.py`, reszta `scripts/**` | agent |
| **B** | działa na żywo, ale ma potok wdrożenia, smoke i wycofanie (HOM-581, HOM-583) | stosy z `[apps]` w `pve-op` (`deploy/<stos>/**`, także compose, `Dockerfile`, `*.env.example`), komponenty hosta z `[deploy]` (`deploy/<komponent>/**`) poza klasą C, skrypty agentów w `.ai/platform/engine/{pr-flow,merge-guard,handoff,ledger}/kod/**`, reszta `.ai/platform/engine/jev/kod/**`, workflow Orca `.ai/orca/workflows/**` | agent, potem wdraża i sprawdza |
| **C** | pliki uprawnień agenta | lista niżej | Ty |
| poza klasami | działa na żywo bez wycofania albo nowe | reszta `deploy/` (nowy stos, `gh-runner`), reszta `.ai/` (np. `.ai/orca/eval/`), pliki w katalogu głównym repo | Ty |

Jedno źródło: [`.ai/platform/engine/pr-flow/kod/klasy.json`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/pr-flow/kod/klasy.json). Czyta go `automerge`, a [`.github/CODEOWNERS`](https://github.com/pawellinkshell/homelab/blob/main/.github/CODEOWNERS) jest z niego generowany (`.ai/platform/engine/pr-flow/kod/automerge --codeowners > .github/CODEOWNERS`); test nie przepuści różnicy. Listy stosów i komponentów test porównuje z `.ai/platform/services/pve-op/kod/policy.toml`: co agent może wdrożyć i wycofać, to może scalić. Pliki w `.ai/modules/<x>/kod/` (nowe miejsce kodu z `deploy/<x>/`, decyzja D12, HOM-1117) mają tę samą klasę co w `deploy/<x>/`, choć reszta `.ai/modules/` to klasa A. Samo przeniesienie pliku z `deploy/<x>/` do `.ai/modules/<x>/kod/` bez zmiany treści (GitHub: `changes` = 0) i trybu pliku (bit wykonywalności, czytany z drzew git bazy i głowy, [HOM-1290](https://linear.app/pawel-linkshell-homelab/issue/HOM-1290)) zachowuje klasę: `automerge`, `pr-etykiety` i kontrola formy liczą je jedną regułą `stack_move()`; przeniesienie pliku klasy C, spoza listy klas, konfiguracji Tailscale (`ts-config/`) albo ze zmianą treści lub trybu dalej scalasz Ty. Wyjątek: przeniesienie, w którym zmieniły się tylko cele względnych linków Markdown `](…)` (tylko w plikach `.md`; inny plik może być wdrażany, więc musi zostać bez zmian), zostaje klasy stosu; tę samą regułę `links_only()` z `recenzja-b` stosuje kontrola K3 recenzji B ([HOM-1319](https://linear.app/pawel-linkshell-homelab/issue/HOM-1319)) ([HOM-1271](https://linear.app/pawel-linkshell-homelab/issue/HOM-1271), [HOM-1278](https://linear.app/pawel-linkshell-homelab/issue/HOM-1278)). Plik albo dowiązanie w miejscu katalogu `.ai/modules/<x>` lub jego `kod` scalasz Ty, tak jak dla `deploy/<x>`. To samo dotyczy `<x>/kod/` w pozostałych korzeniach kodu: `.ai/platform/engine/`, `.ai/platform/services/`, `.ai/infra/updates/` i `.ai/infra/compute/` ([HOM-1670](https://linear.app/pawel-linkshell-homelab/issue/HOM-1670)); przyszłe miejsca komponentów klasy C (`.ai/platform/services/pve-op/kod/`, `.ai/platform/engine/<c>/kod/` dla claude-gate, claude-code, codex, orca, bramka, zapora-agentow i merge-guard-rundy) są na liście C. Plik albo dowiązanie w miejscu folderu jednostki lub jego `kod` scalasz Ty; pliki wewnątrz jednostki poza `kod/` (np. `module.yaml`) zostają klasy A. Zmiana klas to klasa C, bo `klasy.json` i `automerge` są na liście C. GitHub Free nie egzekwuje `CODEOWNERS` w prywatnym repo, więc plik jest opisem zasady i zacznie działać, gdy repo dostanie ochronę gałęzi.

### Klasa B

W stosie agent scala także compose i `Dockerfile`. Złą zmianę łapie smoke po wdrożeniu, a `wdroz.py` ją wycofuje (`app-rollback`, `deploy-rollback`, do 24 h). Skrypt nie czyta składni Compose ani Dockera; strażnikiem treści jest recenzja PR (druga, niezależna recenzja klasy B: HOM-586).

Mimo klasy B Ty scalasz, gdy PR:

- zmienia cokolwiek w **`deploy/<stos>/ts-config/`** (Tailscale Serve i Funnel): wystawienie poza sieć domową nie cofa się wycofaniem;
- **dodaje plik `.env`** (sekrety nie trafiają do repo);
- **usuwa albo przenosi plik** (usuwać i przenosić wolno tylko w `docs/`, tak jak w klasie A).

Czego skrypt nie wykryje: szkodliwej zmiany w kodzie albo konfiguracji. Tu strażnikiem jest recenzja PR, a dla klasy B także druga, niezależna recenzja (niżej).

#### Druga recenzja klasy B (HOM-586)

PR klasy B scala się i wdraża bez człowieka, więc dostaje dwie recenzje tego samego SHA. `merge-guard` i `automerge` scalają klasę B tylko przy PASS obu recenzji tej samej głowy, w każdej rundzie; każdy FAIL drugiej recenzji blokuje, a tuż przed scaleniem oba czytają jeszcze raz statusy `Orca review` i `Orca review B` głowy ([HOM-1078](https://linear.app/pawel-linkshell-homelab/issue/HOM-1078), [HOM-1083](https://linear.app/pawel-linkshell-homelab/issue/HOM-1083), decyzja właściciela 2026-12-05, zastępuje D2 z [HOM-866](https://linear.app/pawel-linkshell-homelab/issue/HOM-866) i [HOM-883](https://linear.app/pawel-linkshell-homelab/issue/HOM-883)):

1. zwykłej recenzji `pr-review` (Opus, macierz kryteriów),
2. drugiej recenzji: `.ai/platform/engine/pr-flow/kod/pr-review <PR> --issue-file F --drugi` uruchamia w Orca workflow `pr-review-b` (`.ai/orca/workflows/pr-review-b.yaml`). Ma inny prompt (szuka tego, co zepsuje albo osłabi działający stos: uruchomienie, dane, ekspozycja, wycofanie, zgodność z opisem PR), inny model (Claude Sonnet, ustawiony w pliku workflow, nie przez skrypt; [HOM-1334](https://linear.app/pawel-linkshell-homelab/issue/HOM-1334)), nie czyta pierwszej recenzji i zawsze recenzuje cały PR. Komentarz w PR ma znacznik `orca-pr-review-b`, status commita „Orca review B” (tylko z przebiegu `merge-guard`; ręcznie uruchomiona druga recenzja publikuje status „Orca review B (ręcznie)”, którego `merge-guard` ani `automerge` nie liczą, HOM-1257), osobny limit przebiegów (5 ręcznie, budżet rund przy `merge-guard`).

W drugiej recenzji są trzy kontrole deterministyczne bez modelu, skrypt `.ai/platform/engine/pr-flow/kod/recenzja-b`. Zasady bierze zawsze z bazy (`origin/main`), nigdy z PR, więc PR nie poluzuje reguł, które go oceniają:

- **K1 pliki właściciela**: żadna zmieniona ścieżka (ani źródło przeniesienia) nie ma właściciela w `.github/CODEOWNERS` (ostatni pasujący wzorzec wygrywa). Od HOM-584 `CODEOWNERS` powstaje z `klasy.json`, więc to druga kontrola tych samych klas, liczona z bazy;
- **K2 sekrety**: żadna dodana linia nie zawiera wartości o kształcie sekretu (`secret_values()` z `.ai/platform/engine/checks/kod/check_secrets.py`); gdy GitHub nie zwraca diffu pliku, który nie jest samym przeniesieniem, skrypt czyta przez `gh` cały plik z głowy PR i sprawdza go na sekrety ([HOM-1071](https://linear.app/pawel-linkshell-homelab/issue/HOM-1071)); plik binarny, większy niż 1 MiB, nie w UTF-8 albo nie do odczytania nadal odmawia;
- **K3 zakres**: każda zmieniona ścieżka w `deploy/` i w kodzie modułu `.ai/modules/<m>/kod/` mieści się w `write_paths` któregoś agenta. Obowiązuje plik modułu `.ai/modules/<m>/agent/agent.yaml`, potem plik komponentu bez modułu `.ai/platform/services/<x>/agent/agent.yaml`. Ręcznie, w kroku `kontrole` i w `automerge` brani są wszyscy agenci z bazy z obu katalogów; brak jednego katalogu nie przeszkadza, a inny błąd odczytu listy albo brak obu kończy się odmową `automerge` ([HOM-1110](https://linear.app/pawel-linkshell-homelab/issue/HOM-1110)). Nieudane pobranie pliku agenta (błąd inny niż 404) też odmawia scalenia. Czyste przeniesienie stosu (rename z `deploy/<x>/` do `.ai/modules/<x>/kod/` z tą samą treścią i tym samym trybem pliku, ta sama reguła ścieżek co `stack_move()` w `automerge`) K3 ocenia tylko po celu, nie po źródle. W `automerge` tryb i treść są czytane z drzew GitHuba (baza scalenia z `main` i head); gdy odczyt się nie uda, źródło jest oceniane jak dotąd ([HOM-1280](https://linear.app/pawel-linkshell-homelab/issue/HOM-1280)).

Kontrole działają dwa razy: jako krok `kontrole` przebiegu `pr-review-b` (znalezisko kończy przebieg porażką, cokolwiek napisał recenzent) i jeszcze raz w `automerge` na danych z API GitHuba. Ręcznie: `.ai/platform/engine/pr-flow/kod/recenzja-b --base origin/main --head HEAD` (kod 0 brak znalezisk, 1 znaleziska, 2 błąd).

Scalenie to nie wdrożenie. Po scaleniu klasy B skrypt wypisuje, co wdrożyć: stos przez `ssh pve-op app-deploy <stos>` ([opis](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/pve-op/kod/README.md#stosy-dockera-w-ct-101-app-deploy)), komponent przez `ssh pve-op deploy <komponent>`; skrypty i workflow Orca działają z `main`, więc agent sprawdza następny przebieg (wycofanie = revert PR).

### Klasa C

Zawsze Ty, nawet gdy plik pasuje też do klasy A albo B:

- zasady i ustawienia agenta: `CLAUDE.md` i `CLAUDE.local.md` w dowolnym katalogu, `.claude/**` w dowolnym katalogu, Twoje decyzje i reguły `.ai/platform/decisions/**`, `.ai/platform/policies/**`, `.ai/okf/decisions/**`, `.ai/okf/policies/**`,
- CI: `.github/**`,
- bramka scalania i recenzji: `.ai/platform/engine/pr-flow/kod/automerge`, `.ai/platform/engine/pr-flow/kod/test_automerge.py`, `.ai/platform/engine/pr-flow/kod/klasy.json`, `.ai/verifiability-matrix.json`, konfiguracja Renovate (co Renovate scala sam), `.gitmodules`,
- uprawnienia agentów w CT 104: `.ai/platform/engine/orca/kod/silnik.py`, bo ustala flagi, z którymi startuje każdy `claude -p` (pominięcie pytań o uprawnienia, izolacja recenzenta; [HOM-745](https://linear.app/pawel-linkshell-homelab/issue/HOM-745)). Cała reszta `.ai/platform/engine/orca/kod/` też jest w klasie C (ostatni punkt tej listy),
- sprawdzenia: `.ai/platform/engine/checks/kod/**` poza testami `test_*.py`,
- dostęp agenta do hostów i aplikacji: `.ai/platform/services/pve-op/kod/**`, `.ai/platform/engine/claude-gate/kod/**`, `.ai/platform/engine/claude-code/kod/**`, `.ai/platform/engine/bramka/kod/**`, `.ai/platform/engine/zapora-agentow/kod/**`, sejf `.ai/platform/services/vaultwarden/kod/**`,
- to, co `homelab-repo-sync` instaluje jako root prosto z `main`, bez potoku i wycofania: `.ai/platform/engine/orca/kod/**` (m.in. ustawienia zarządzane Claude Code), bramka Jev `.ai/platform/engine/jev/kod/jev.py` i `gate.py`, `.ai/orca/host-op/**`.

## Warunki merge'u

`automerge` merguje tylko wtedy, gdy wszystko jest spełnione. W każdym innym przypadku odmawia i wypisuje powody:

- wyłącznik nie jest włączony,
- PR jest otwarty, nie jest draftem i ma w opisie `Closes HOM-xx`,
- GitHub Actions dla head SHA jest zielony: każdy krok ocenia najnowszy przebieg, w którym ten krok się wykonał ([HOM-236](https://linear.app/pawel-linkshell-homelab/issue/HOM-236)). Nowszy zielony przebieg zastępuje więc starszy czerwony, np. po poprawie opisu PR. Przebieg po edycji opisu sprawdza tylko opis, więc nie zakryje czerwonego kroku kodu z wcześniejszego pełnego przebiegu. Każdy niezakończony przebieg tego SHA wstrzymuje merge,
- najnowszy przebieg `pr-review` dla tego PR i tego samego SHA skończył się (`status` `done`), a jego ścieżka w grafie (`graphState.taken`) kończy się wyjściem `pass` kroku `verdict`; sam stan kroku „done” nie wystarcza, bo w grafie krok `if` jest „done” na obu wyjściach (HOM-398). Przebieg bez ścieżki ocenia się po stanie kroku `verdict` (sprawdzane w rejestrze Orca, nie w komentarzach PR); dla przebiegu wznowionego po limicie ta sama reguła na tekście ostatniego kroku ([wyżej](#przebieg-przerwany-limitem-użycia-hom-153)),
- każdy plik jest klasy A albo B i nie trafia żadna odmowa klasy B,
- dla klasy B: najnowszy przebieg drugiej recenzji (`pr-review-b`) tego SHA przeszedł, a jej kontrole K1–K3 nic nie znalazły ([druga recenzja](#druga-recenzja-klasy-b-hom-586)); tuż przed `gh pr merge` najnowsze statusy `Orca review` i `Orca review B` głowy są `success` (HOM-1083).

Wyjątek (decyzja D5, [HOM-866](https://linear.app/pawel-linkshell-homelab/issue/HOM-866)): PR tylko z dokumentacją (`automerge.docs_only`: każdy plik, także źródło przeniesienia, jest klasy A i leży w `docs/`, jest kartą `.ai/okf/**/*.md` albo plikiem `*.md` poza `.ai/`, bez ścieżek `model-prompt`) nie potrzebuje przebiegu `pr-review`; w dzienniku `review_run: docs-only`. CI, forma i klasy obowiązują dalej.

Merge jest przypięty do sprawdzonego commita (`gh pr merge --squash --match-head-commit`). Gdy ktoś wypchnie coś po sprawdzeniu, GitHub odrzuci merge.

PR-y klas A i B scala sam `merge-guard` ([HOM-824](https://linear.app/pawel-linkshell-homelab/issue/HOM-824), od K7 bez przełącznika: [HOM-855](https://linear.app/pawel-linkshell-homelab/issue/HOM-855)) przez ten sam `automerge`, a wdrożenie klasy B śledzi po przebiegu `homelab-renowacja`. `automerge` wywołany przez sesję odmawia tych klas (kod 4, powód w wyjściu), `--check` działa dalej. Wyjątek: bezpiecznik `SHADOW_MODE=all` w `/etc/default/merge-guard` (CT 103) oddaje scalanie A i B sesjom. Opis i wycofanie: [README merge-guard](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/merge-guard/kod/README.md).

Od 3 grudnia 2026 (K6, [HOM-832](https://linear.app/pawel-linkshell-homelab/issue/HOM-832)) repo jest publiczne, a `main` ma ochronę gałęzi: wymagany status `merge-guard`, bez obejścia, także dla administratorów. Scalenie bez `success` od merge-guard odrzuca więc sam GitHub; `automerge` i zasady w `CLAUDE.md` sprawdzają dalej swoje warunki.

## Etykiety PR (HOM-462)

Każdy PR ma etykiety, żeby w GitHubie było widać kolejkę właściciela, stan recenzji i to, co czeka na wdrożenie. Nadaje je `.ai/platform/engine/pr-flow/kod/pr-etykiety <PR>` (`--dry-run` tylko wypisuje). Uruchamiają go: hook po `gh pr create`, `pr-review` po wyniku, `automerge` po scaleniu. Workflow `.github/workflows/pr-etykiety.yml` (runner w CT 105, przy każdym pushu i scaleniu) dodaje właściciel po scaleniu HOM-462; dopóki go nie ma, sam nowy push nie zdejmuje etykiety `recenzja:*` — zrobi to dopiero kolejne uruchomienie skryptu.

| Grupa | Etykiety | Skąd |
|---|---|---|
| Klasa | `klasa:A`, `klasa:B`, `klasa:C` | pliki PR i reguły `automerge`; `klasa:C` = scala właściciel |
| Rodzaj | `rodzaj:feature`, `rodzaj:bug`, `rodzaj:improvement`, `rodzaj:docs` | etykiety zgłoszenia w Linear |
| Stan | `recenzja:pass`, `recenzja:fail` | komentarz recenzji dla bieżącego commita; przy następnym uruchomieniu skryptu po nowym pushu bez recenzji etykieta znika |
| Stan | `czeka-na-właściciela` | etykieta zgłoszenia w Linear |
| Wdrożenie | `do-wdrożenia` → `wdrożone` albo `wycofane` | scalony PR zmieniający w stosie z `manifest.json` cokolwiek poza plikami `*.md` i testami (z innych scalonych PR-ów stara `do-wdrożenia` znika, chyba że PR zmienia plik kopiowany ręcznie w katalogu bez `manifest.json`, np. `.ai/platform/services/pve-op/kod/` albo `.ai/platform/engine/zapora-agentow/kod/`); `renowacja` (HOM-582) przełącza po wdrożeniu i kontroli dryfu (`wycofane` po teście ❌ i wycofaniu), wdrożenia ręczne widzi codzienne `--uzgodnij` ([HOM-1347](https://linear.app/pawel-linkshell-homelab/issue/HOM-1347)), agent może też ręcznie `--wdrozone`. Dryf potwierdza tylko `manifest.json` i pliki z manifestu bez `build`: PR z plikiem wejściowym obrazu (`build`), `Dockerfile` albo plikiem spoza manifestu (np. `config` kopiowany ręcznie) zostaje `do-wdrożenia` do `renowacja` albo `--wdrozone`. Obraz potwierdza też `drift json` ([HOM-1400](https://linear.app/pawel-linkshell-homelab/issue/HOM-1400)): `built` ma każdą usługę z `build` zmienionych plików, a zapisany commit zawiera merge tego PR; `Dockerfile` bez `build` w manifeście, brak zapisu albo błąd porównania commitów zostawia etykietę. Wyjątek ([HOM-1384](https://linear.app/pawel-linkshell-homelab/issue/HOM-1384)): pliki spoza manifestu, które porównuje `pve-op`, potwierdza host: `.ai/platform/services/pve-op/kod/pve-op` i `policy.toml` przez `ssh pve-op self-update-diff`, `claude-gate.py` i `claude-gate.service` przez wiersz `claude-gate` w `ssh pve-op drift json` (`claude-gate-check` stoi też na ASUS-ie, którego dryf nie sprawdza, więc czeka na `--wdrozone`); bez zgodności albo bez odpowiedzi (np. okno kopii 01:55–04:47) etykieta zostaje. Etykiety nie trzyma też plik spoza manifestu tylko przeniesiony z `deploy/<x>/` do `.ai/modules/<x>/kod/` pod tą samą ścieżką, bez zmiany treści ([HOM-1578](https://linear.app/pawel-linkshell-homelab/issue/HOM-1578)). Etykiety nie trzymają pliki nigdy nieinstalowane ([HOM-1379](https://linear.app/pawel-linkshell-homelab/issue/HOM-1379)): `*.md`, testy, `*.example`, `utworz-ct.sh`, `*-schemat.py`, `przejecia.py`, `zestaw.py`, pliki usunięte i pliki z katalogu stosu, którego już nie ma; plik z manifestu liczy się zawsze po manifeście. `setup.sh` nie jest na tej liście ([HOM-1404](https://linear.app/pawel-linkshell-homelab/issue/HOM-1404)): po zmianie uruchamia się go ręcznie na hoście (np. #403, #469), a dryf tego nie widzi, więc etykieta czeka na `--wdrozone`. Ograniczenie: scalony PR, który w katalogu bez `manifest.json` zmienia tylko `setup.sh` (np. `.ai/infra/compute/iphone-kopia/kod/`), etykiety sam nie dostaje; o ponownym uruchomieniu mówi README tego katalogu. `--wdrozone` na scalonym PR-ze zmienia tylko etykietę wdrożenia, bez `klasa:` i `recenzja:` |

Gotowe filtry:

- kolejka do scalenia przez właściciela: [`is:open label:klasa:C label:recenzja:pass`](https://github.com/pawellinkshell/homelab/pulls?q=is%3Aopen+label%3Aklasa%3AC+label%3Arecenzja%3Apass),
- scalone, a niewdrożone: [`is:merged label:do-wdrożenia`](https://github.com/pawellinkshell/homelab/pulls?q=is%3Amerged+label%3Ado-wdro%C5%BCenia),
- utknęły na recenzji: [`is:open label:recenzja:fail`](https://github.com/pawellinkshell/homelab/pulls?q=is%3Aopen+label%3Arecenzja%3Afail).

Etykiet `obszar:*` skrypt nie nadaje od HOM-816 (nic ich nie czytało). Stare etykiety usuwa raz właściciel: `.ai/platform/engine/merge-guard/kod/merge_guard/cleanup_labels.py` ([instrukcja](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/merge-guard/kod/README.md)). Grupa „Obszar” w Linearze to co innego i zostaje.

## Wyłącznik i log (CT 103, konto `claude`)

| Co | Polecenie |
|---|---|
| Wyłączyć auto-merge | `touch ~/.config/homelab/automerge-disabled` |
| Włączyć z powrotem | `rm ~/.config/homelab/automerge-disabled` |
| Sprawdzić PR bez merge'u | `~/homelab/.ai/platform/engine/pr-flow/kod/automerge <PR> --check` |
| Log prób merge'u | `~/.local/state/claude-automerge/log.jsonl` |
| Przebiegi recenzji | `python3 .ai/platform/engine/orca/kod/rejestr.py runs` (workflow `pr-review`) |

Przy wyłączonym auto-merge recenzja działa dalej, a każdy PR merge'ujesz Ty.

## Koszt

Jeden przebieg `pr-review` to jeden agent Claude w CT 104, zwykle poniżej 1 USD. Recenzja dochodzi do kosztu zadania (zgoda na ok. +50% z HOM-70).

PR, który zmienia tylko pliki w `docs/`, recenzuje Sonnet: wybiera go węzeł `scope` workflow `.ai/orca/workflows/pr-review.yaml`, skrypt nie wysyła modelu. Pozostałe PR recenzuje Opus ([HOM-95](model-routing.md)).

## Testy

`python3 .ai/platform/engine/pr-flow/kod/test_pr_review.py` (udawane `gh`, silnik i rejestr Orca): komentarz i check na PR, limit 5 przebiegów i `--owner-approved`, odmowa tego samego commita, treść przebiegu przyrostowego (HOM-180), przebieg przerwany limitem (HOM-153).

`python3 .ai/platform/engine/pr-flow/kod/test_automerge.py` (udawane `gh` i rejestr Orca, nic nie merguje): każda klasa, każda odmowa klasy B, `CODEOWNERS` równy wygenerowanemu z `klasy.json`, listy stosów i komponentów zgodne z `pve-op`. `run_checks.py` uruchamia testy z `.ai/platform/engine/pr-flow/kod/` przy każdej zmianie w tym katalogu.

## Macierz Sprawdzalności (HOM-394)

Dla każdego typu zmiany z góry wiadomo, czym się go sprawdza. Agent nie ocenia sam swojej pracy, tylko przechodzi przez wyrocznie. Plik: [`.ai/verifiability-matrix.json`](https://github.com/pawellinkshell/homelab/blob/main/.ai/verifiability-matrix.json) (klasa C, zmienia go tylko PR scalany przez Ciebie).

- **Typy zmian:** m.in. każda zmiana, dokumentacja, usunięty plik, karta OKF, sprawdzenia repo, skrypt agenta, inny skrypt, stos aplikacji (`deploy/`), workflow Orca, klasa C, plus typy dla folderów z własnymi testami (Paperless, poczta, Jev, pve-op, hooki…). Typ rozpoznaje się po ścieżkach zmienionych plików; jeden plik może pasować do kilku typów.
- **Trzy rodzaje wyroczni:** statyczna (składnia, schemat, lint: `check_syntax.py`, `check_okf.py`, `check_links.py`, `check_manifests.py`…), behawioralna (testy, smoke po wdrożeniu `wdroz.py`, build `mkdocs` w CI, załadowanie workflow w Orce) i krzyżowa (recenzja `pr-review`). Każdy typ ma co najmniej jedną statyczną i jedną behawioralną albo jawne „brak” z powodem; pilnuje tego `.ai/platform/engine/checks/kod/test_matrix.py`.
- **Linki i kotwice (`check_links.py`, HOM-753):** link względny musi wskazywać istniejący plik, a `#kotwica` istnieć w pliku docelowym. W `docs/` kotwice liczone są jak w MkDocs (polskie litery zostają, jawne `{ #id }`, powtórzone nagłówki `_1`, `_2`), w pozostałych plikach jak na GitHubie (powtórzone `-1`, `-2`, bez `{ #id }`). Pełny adres GitHub do pliku `.md` tego repo na `main` z `#kotwicą` też jest sprawdzany (HOM-1806): w każdym śledzonym pliku tekstowym (np. `services.yaml`), bez sieci, według zasad GitHuba, także dla stron z `docs/`. Adresów GitHub bez kotwicy i linków zewnętrznych skrypt nie sprawdza. Po zmianie nagłówka popraw linki, które wypisze.
- **`run_checks.py`** wybiera sprawdzenia z macierzy (nie z kodu) i uruchamia wyrocznie etapu `checks`; wyrocznie etapu doradczego `advisory` i późniejszych etapów (CI, recenzja, wdrożenie) tylko wypisuje, także z `--all`. Etap `advisory` ma powtórka macierzy wykonalności (`macierz-replay`, HOM-859): trwa około 10 min w CT 103, więc nie blokuje PR-a. Jej podsumowanie do opisu PR-a daje ręczne uruchomienie w CT 103: `python3 .ai/platform/engine/checks/kod/check_macierz_replay.py`. Zmiana w `.ai/platform/engine/checks/kod/` albo w samej macierzy uruchamia wszystkie wyrocznie statyczne i testy sprawdzeń (HOM-858).
- **`pr-review`** czyta macierz z `main` (PR nie osłabi własnych wyroczni) i dopisuje wiersze recenzji typów zmienionych plików do nagłówka zadania jako `V: <typ> | <wiersz>`; recenzent ocenia je jako wiersze V1..Vn.
- **Dziennik zdarzeń:** `run_checks.py` zapisuje wynik każdej wyroczni jako `CHECK_PASSED`/`CHECK_FAILED` z jej nazwą (`.ai/platform/engine/ledger/kod/zdarzenie stan HOM-xx` pokazuje „oracles: N pass, M fail”). Numer zadania bierze z nazwy gałęzi albo z opisów commitów; w CI GitHub i z `--no-events` nic nie zapisuje.
- Podgląd dla dowolnych ścieżek: `python3 .ai/platform/engine/checks/kod/matrix.py <ścieżka>…` (typy, wyrocznie, wiersze V), poprawność pliku: `python3 .ai/platform/engine/checks/kod/matrix.py --validate`.
