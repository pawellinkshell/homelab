# merge-guard: dyspozytor PR-ów (klasy A, B, C, scalenie A i B, wymagany check na `main`)

`merge-guard` w CT 103 co przebieg (60 s, HOM-861) czyta otwarte PR-y, wylicza dla każdego
jedną następną akcję, wykonuje ją i zapisuje w dzienniku oraz w migawce `state.json`. Prowadzi
wszystkie klasy PR-ów (A, B, C): testy etapu 2, recenzje, ewaluację, scalenie klas A i B i
śledzenie wdrożenia klasy B. Na każdym otwartym PR-ze zapisuje status `merge-guard` (wymagany
check gałęzi `main`) i jeden komentarz-checklistę.

Jedyny przełącznik to bezpiecznik `SHADOW_MODE=all` ([niżej](#bezpiecznik-shadow_modeall)).
Dawne flagi etapów migracji (`MERGE_GUARD_LIVE_CLASSES`, `MERGE_GUARD_AUTOMERGE`,
`MERGE_GUARD_K6`, `MERGE_GUARD_GITHUB_REPORT`) zostały usunięte w K7 (HOM-855): pełny tryb jest
domyślny.

Kod: [`merge_guard/`](merge_guard/), jednostki:
[`merge-guard.service`](merge-guard.service) i [`merge-guard-ui.service`](merge-guard-ui.service)
(CT 103, użytkownik `claude`). Podgląd w przeglądarce: [panel WWW](#panel-www).

## Przepływ

```
wejscie -> [ci | run_checks] -> ewaluacja* -> [recenzja_claude | recenzja_b**] -> scalenie -> wdrozenie**
```

\* tylko PR ze ścieżkami typu `model-prompt`; \*\* tylko klasa B.

* Etapy w nawiasach idą równolegle. Następny krok rusza po PASS wszystkich etapów poprzedniego.
* Klasa B scala się tylko przy PASS obu recenzji (A i B) tej samej głowy, w każdej
  rundzie (decyzja właściciela 2026-12-05, HOM-1078; zastępuje D2 z HOM-883). Każdy FAIL recenzji B
  oddaje PR do poprawki jak FAIL recenzji A. Tuż przed `automerge` merge-guard czyta jeszcze raz
  statusy `Orca review` i `Orca review B` głowy; jeśli któryś nie jest `success`, nie scala.
  Kontrole K1–K3 blokują dalej w `run_checks` (etap 2) i w `automerge`.
* Wyjątek (HOM-1251): właściciel może odrzucić FAIL recenzji B jednej głowy kodem TOTP (link
  „Odrzuć uwagi B” w panelu, [merge-guard-rundy](../../merge-guard-rundy/kod/README.md#odrzucenie-uwag-recenzji-b-hom-1251)).
  Wtedy recenzja B ma stan „odrzucona przez właściciela”, nie zużywa rundy, a merge-guard
  i `automerge` scalają po PASS reszty bramek. Nowy commit wymaga nowego odrzucenia.
* Recenzja Claude jest wymagana dla każdej klasy, recenzja B **tylko dla klasy B**. W klasie
  A i C etap `recenzja_b` nie istnieje, a panel pokazuje „niepotrzebna”.
* PR klasy A tylko z dokumentacją (`automerge.docs_only`: karty `.ai/okf/**/*.md`, pliki
  `README.md` w `.ai/`, `*.md` poza `.ai/`) nie ma kroku recenzji: po CI i `run_checks` idzie prosto do scalenia, a panel i
  checklista pokazują obie recenzje jako „nie dotyczy” (decyzja D5, HOM-882). Gdy reguły nie da się
  odczytać, PR jest recenzowany.
* Ewaluacja rusza po PASS CI i `run_checks`, przed recenzjami, które czytają jej wynik dla tej
  głowy (HOM-1206). Obok trwającej ewaluacji nie rusza żadna recenzja; recenzja, która dla tej
  głowy już trwa albo ma FAIL, idzie przed ewaluacją.
* Recenzja spoza rejestru `automerge` (HOM-2125): gdy najnowszy status `Orca review` głowy PR-a
  klasy A lub B to PASS, a rejestr przebiegów Orca, który czyta `automerge`, nie ma żadnego przebiegu
  `pr-review` tego PR-a i tej głowy (np. recenzja uruchomiona ręcznie w CT 104), merge-guard raz na
  głowę uruchamia własną recenzję, zamiast czekać na odmowę scalenia. FAIL i trwająca recenzja
  zostają, nieczytelny rejestr niczego nie zmienia (`automerge` odmawia, eskalacja), klasa C bez zmian.
  Eskalacja etapu `scalenie` podaje w powodzie odpowiedź `automerge`, a checklista klasy A i B
  pokazuje ją zamiast „wszystkie bramy zaliczone…” (ten tekst zostaje dla klasy C).
* Nowy SHA: wyniki poprzedniego SHA przestają się liczyć. Licznik spalonych rund zostaje.
* PR-y Renovate (HOM-1185) idą krótszą drogą: bramy wejściowe → CI → scalenie, bez recenzji
  modelu, bez ewaluacji i bez `Closes HOM-xx`. CI to „Sprawdzenia PR” razem ze statusami głowy:
  `renovate/stability-days` i `jev/informacje-o-wydaniu` (przy etykiecie `automerge` Jev musi
  już odpowiedzieć) muszą być zielone, czerwony status to `failure`, czekający to `pending`.
  Konflikt z `main` wstrzymuje PR (brama `konflikt`, Renovate odświeża gałąź). Klasa A i B scala
  merge-guard (`automerge` w trybie Renovate, K1–K3 dalej dla B), klasa C właściciel. PR z
  czerwonym `jev/informacje-o-wydaniu`, który właściciel oznaczył „Ready for review”, idzie jak
  klasa C (scala właściciel, status `success` po zielonych pozostałych bramach). Status
  `merge-guard` pokazuje prawdziwy stan: `pending` do przekazania do scalenia, potem `success`.
* Najwyżej jedno scalenie na przebieg (`executor.MERGES_PER_TICK`), więc PR-y Renovate wchodzą
  na `main` po kolei. Szkice i PR-y niegotowe wstrzymują [bramy wejściowe](#bramy-wejściowe).

| Klasa | Status `success`, gdy | Kto scala | Po scaleniu |
|---|---|---|---|
| A | CI, run_checks, recenzja Claude (+ ewaluacja przy `model-prompt`; bez recenzji, gdy PR to sama dokumentacja) | merge-guard (`automerge`) | nic |
| B | jak A + recenzja B w każdej rundzie (jej FAIL blokuje) | merge-guard (`automerge`) | wdrożenie, smoke i wycofanie robi `homelab-renowacja`; merge-guard je śledzi |
| C | jak A | właściciel, zwykły przycisk *Squash and merge* | — |
| Renovate | bramy wejściowe, CI i zielone statusy głowy (bez recenzji); klasa C: jak C | merge-guard (A, B), właściciel (C) | renowacja |

Co robi efektor (`executor.py`) na każdym etapie:

| Etap | Akcja |
|---|---|
| `run_checks` | `.ai/platform/engine/pr-flow/kod/etap2 <PR>` w tle (jeden wynik na SHA) |
| `ewaluacja` | `ewaluacja_pr.zapewnij`; stan czytany w każdym przebiegu |
| `recenzja_claude` | `pr-review <PR> --no-wait` bez ewaluacji, potem `pr-review --result` w tle |
| `recenzja_b` (klasa B) | w tym samym przebiegu: `pr-review <PR> --no-wait --drugi` (Orca `pr-review-b`), potem `--result` |
| `scalenie` A/B | najpierw status `success`, zaraz po jego zapisie, w tym samym przebiegu, `.ai/platform/engine/pr-flow/kod/automerge <PR>` z `MERGE_GUARD_EXECUTOR=1` (te same bramy, squash przypięty do SHA); gdy zapis statusu się nie uda, w następnym przebiegu |
| `scalenie` C | status `success` „czeka na scalenie przez właściciela” i w checkliście „Dla właściciela”; nigdy automerge |

* **Idempotencja:** każda akcja ma klucz `mg:<pr>:<sha>:…` zapisany w
  `/var/lib/merge-guard/executor.json`, **zanim** ruszy proces. Ani kolejny przebieg, ani restart
  nie uruchomią jej drugi raz. Jednostka ma `KillMode=process`, więc restart nie zabija procesów
  w tle.
* **Strażnik:** uruchomiony etap bez śladu przez 30 min dostaje `nieznane`: jedna powtórka, potem
  właściciel.
* **Gałąź za `main`** (tylko głowy z ewaluacją): merge-guard raz aktualizuje ją przez GitHuba
  (`update-branch`), bez spalania rundy. Przy konflikcie z `main` PR wraca do autora (status
  `failure`, „konflikt z `main`”), bo rozwiąże go tylko nowy commit; inny błąd to pytanie do
  właściciela.
* **Nieudane scalenie** (konflikt, gałąź za `main`, wyłącznik `automerge-disabled`, przekroczony
  czas) to `nieznane`, nigdy `FAIL`: runda się nie pali. Jedna powtórka, potem „Dla właściciela”.
  Chwilowy błąd API GitHuba (także status `merge-guard` jeszcze niewidoczny przy scaleniu) niczego
  nie zapisuje; scalenie rusza w następnym przebiegu. Takie błędy merge-guard ponawia przez około
  godzinę, potem `nieznane`.
* **Wdrożenie klasy B:** `homelab-renowacja` (co 30 min, :20/:50) wdraża każde scalenie, robi smoke
  i przy ❌ od razu wycofuje oraz zakłada zadanie „Dla właściciela”. merge-guard czyta jego
  komentarze pod PR-em i zapisuje klucze `…:deploy`, `…:smoke`, `…:rollback` w `executor.json`
  oraz wynik w checkliście. Brak wyniku po 8 h to `nieznane`.
* **`automerge` z sesji** odmawia (kod 4) PR-a klasy A lub B, który scala merge-guard. Na hostach
  bez `/etc/default/merge-guard` (CT 104) odmawia, gdy checklista PR-a ma ukrytą linię
  `<!-- merge-guard:k5 -->`.

## Recenzja i scalenie bez właściciela

**Recenzja bez udziału właściciela (HOM-564).** Każdy otwarty PR dostaje recenzję, także PR z gałęzi `worktree-*`. Recenzje (i ewaluację, scalenie klas A i B oraz wdrożenie klasy B) uruchamia `merge-guard` w CT 103, gdy CI i etap 2 commita przeszły.

PR-y klas A i B scala sam `merge-guard` ([HOM-824](https://linear.app/pawel-linkshell-homelab/issue/HOM-824), od K7 bez przełącznika: [HOM-855](https://linear.app/pawel-linkshell-homelab/issue/HOM-855)) przez ten sam `automerge`, a wdrożenie klasy B śledzi po przebiegu `homelab-renowacja`. `automerge` wywołany przez sesję odmawia tych klas (kod 4, powód w wyjściu), `--check` działa dalej. Wyjątek: bezpiecznik `SHADOW_MODE=all` w `/etc/default/merge-guard` (CT 103) oddaje scalanie A i B sesjom. Wycofanie: [niżej](#wyłączenie-i-wycofanie).

Od 3 grudnia 2026 (K6, [HOM-832](https://linear.app/pawel-linkshell-homelab/issue/HOM-832)) repo jest publiczne, a `main` ma ochronę gałęzi: wymagany status `merge-guard`, bez obejścia, także dla administratorów. Scalenie bez `success` od merge-guard odrzuca więc sam GitHub; `automerge` i zasady w `CLAUDE.md` sprawdzają dalej swoje warunki.

## Bramy wejściowe

Bramy wstrzymują PR na etapie `wejscie` (akcja `HOLD_GATE`): żaden dalszy etap nie rusza.

| Brama | Kiedy wstrzymuje | Powód w dzienniku |
|---|---|---|
| szkic | PR jest w stanie Draft | `szkic (Draft)` |
| `wip`, `hold` | PR ma etykietę `wip` albo `hold` | `etykieta hold: zdejmij ją…` |
| `Depends-On` | w treści PR jest `Depends-On: #123` (kilka linii, kilka numerów, link `…/pull/123`), a wskazany PR nie jest scalony | `czeka na scalenie #123` |
| `wspolny-commit` | inny otwarty PR ma tę samą głowę (SHA); status `merge-guard` należy do commita, więc żaden z nich nie jest scalany ani zgłaszany jako gotowy (HOM-865) | `wspólny commit z #123: status należy do commita, zamknij jeden z PR-ów` |

Szkic z zielonym CI zdejmuje timer `pr-powiadomienia` (`gh pr ready`). **Obejście:** etykieta
`guard:override` przepuszcza `wip`, `hold` i `Depends-On`, nigdy szkicu, `wspolny-commit`, `FAIL`,
limitu rund ani decyzji właściciela. Ślad: linia z `override: true` w `decisions.jsonl`.

**Zgłoszenie PR-a (HOM-1947):** recenzenci dostają tekst zadania z linii `Closes HOM-xx` w opisie;
numer z tytułu liczy się tylko, gdy opis jej nie ma. Gdy `pr-review` kończy się kodem 8, recenzja nie
rusza, a tytuł checka i komentarz merge-guard podają przyczynę. Po porażce etapu 2 runda się liczy
(inaczej zepsuta głowa mogłaby wracać bez końca). Zatrzymanie na samym formularzu PR-a
([HOM-2222](https://linear.app/pawel-linkshell-homelab/issue/HOM-2222)) rundy nie pali: komentarz
wymienia braki, a poprawka opisu (`pr-utworz --edytuj`) albo nowy commit uruchamia recenzję od
nowa, najwyżej raz na parę (commit, opis).

**Dodatkowe rundy (HOM-865):** tylko plik właściciela `/etc/homelab/merge-guard-rundy` w CT 103.
Jedna linia `<PR> <N> HOM-xx [powód]` daje PR-owi N rund ponad limit 2 (N od 1 do 9, liczy się
największa linia PR-a). Plik musi należeć do roota i nikt inny nie może go zapisywać, inaczej
merge-guard go pomija; agent nie może więc sam dodać sobie rund. Etykieta w GitHubie nie wystarcza,
bo token agenta działa tam jako właściciel.

Najprościej z panelu (HOM-1011): przy każdym PR-ze z wyczerpanym limitem klikasz w kolumnie
„Rundy” lampkę nowego limitu, a przycisk „Dodaj N rund” otwiera stronę usługi roota
[`merge-guard-rundy`](../../merge-guard-rundy/kod/README.md) (port 8091). Tam wpisujesz kod TOTP z
telefonu, a usługa dopisuje linię.
Ręcznie, z powłoki Proxmoksa:

```bash
pct exec 103 -- sh -c 'mkdir -p /etc/homelab && echo "854 1 HOM-865 jeszcze jedna runda" >> /etc/homelab/merge-guard-rundy && chmod 644 /etc/homelab/merge-guard-rundy'
```

## Cztery stany etapu

| Stan | Kod wyjścia | Co robi merge-guard |
|---|---|---|
| `PASS` | 0 | przechodzi dalej |
| `FAIL` | 1 | pali jedną rundę, oddaje PR do poprawki (`RETURN_FOR_FIX`); druga runda: pytanie do właściciela (decyzja D3, HOM-854) |
| `nieznane` | inny kod, timeout | jedna powtórka (`RETRY`); drugie z rzędu: pytanie do właściciela (`ESCALATE`) |
| `LIMIT` | 7 albo sygnał `claude-usage` | wstrzymuje tylko etapy, które ten limit zużywają ([pauza LIMIT](#pauza-limit)) |

`FAIL` etapu `wdrozenie` od razu idzie do właściciela.

## Status i checklista w GitHubie

* **Status `merge-guard`** (commit status na SHA głowy, decyzja HOM-818: bez GitHub App):
  `pending` (testy, recenzje, brama, pauza, czeka decyzja właściciela), `success` (wszystkie bramy
  klasy zaliczone), `failure` (`FAIL`, PR wraca do poprawki). Eskalacja i wyczerpane rundy
  („Limit rund wyczerpany (2/2): czeka na decyzję właściciela”) zostają `pending`, więc wymagany
  check nie przechodzi, a właściciel dopisuje linię do pliku rund albo zamyka PR.
* **Komentarz-checklista** (`<!-- merge-guard:checklist -->`): tabela etapów, klasa, SHA, rundy
  `X/2`, konto Claude, następna akcja, po scaleniu wdrożenie i smoke. Zmieniany (`PATCH`), nigdy
  dublowany. Szkice i Renovate dostają sam status.
* **Dane właściciela** ([HOM-2029](https://linear.app/pawel-linkshell-homelab/issue/HOM-2029)): tekst z kwotą, numerem rachunku albo umowy nie wychodzi; w jego
  miejscu jest „Treść wstrzymana (HOM-2029): rodzaj (wiersz N)”. Stan i znaczniki zostają, a
  powtórny przebieg niczego nie dopisuje.
* **Idempotencja:** `/var/lib/merge-guard/report.json` pamięta podpis treści, więc przy
  niezmienionym stanie nie ma zapisu. Nieudany zapis jest ponawiany (3 razy co przebieg, potem z
  rosnącą przerwą do 30 min), nigdy porzucany.
* **Ochrona `main`:** klasyczna reguła wymaga statusu `merge-guard` (dowolne źródło, `strict:
  false`, bez obejścia dla administratorów). Sprawdzenie bez uprawnień administratora:

  ```bash
  gh api repos/pawellinkshell/homelab/branches/main --jq '{protected, checks: .protection.required_status_checks}'
  ```

## Pauza LIMIT

* Po wyczerpaniu limitu Claude nie startują tylko `recenzja_claude`, `recenzja_b` (od HOM-1334
  działa na Claude Sonnet, HOM-1341) i `ewaluacja`. `ci`, `run_checks`, scalenie, wdrożenie
  i pytania do właściciela idą dalej.
* W każdym przebiegu usługa czyta `/var/lib/claude-usage/usage.json` od nowa: odczyt wolny i nowszy
  niż wynik `LIMIT` kończy pauzę od razu. Trzeci `LIMIT` z rzędu mimo wolnego odczytu czeka do
  resetu z wyniku albo 5 h.
* `LIMIT` recenzji B (status „Orca review B”) to ta sama pauza Claude co `LIMIT` recenzji A.
* Zmiana konta Claude (`Pro` → `Max`) nie wymaga restartu. Żeby nie czekać na nowy odczyt:
  `pct exec 103 -- systemctl start claude-usage.service`.

## Konfiguracja `/etc/default/merge-guard`

Plik czytają obie jednostki (`EnvironmentFile=-/etc/default/merge-guard`); dyspozytor czyta go też
**w każdym przebiegu**, bez restartu. Plik zostaje na hoście, także pusty: `automerge` rozpoznaje
po nim host dyspozytora. Docelowa treść:

```
# merge-guard (CT 103). Bezpiecznik: odkomentuj, żeby wszystko przeszło w cień.
#SHADOW_MODE=all
# opcjonalnie: konto Claude panelu i port panelu (zmiana portu = restart panelu)
#CLAUDE_CONFIG_DIR=/home/claude/inny-katalog-konta
#MERGE_GUARD_UI_PORT=8090
```

Inne zmienne środowiska (w jednostce, rzadko zmieniane): `MERGE_GUARD_INTERVAL` (s, co najmniej
30; jednostka i kod: 60), `MERGE_GUARD_CHECK_KIND` (`status` domyślnie; `checkrun`/`auto` tylko dla tokena
GitHub App), `MERGE_GUARD_LOG`, `MERGE_GUARD_GH`, `MERGE_GUARD_ETAP2_DIR`, `MERGE_GUARD_USAGE`.

## Bezpiecznik `SHADOW_MODE=all`

Linia `SHADOW_MODE=all` w pliku (albo w środowisku procesu) działa od następnego przebiegu
(najwyżej minuta), bez restartu:

* wszystkie klasy w trybie cienia: merge-guard tylko liczy decyzje, niczego nie uruchamia i nic
  nie scala;
* status `merge-guard` i checklista są nadal zapisywane (decyzje cienia), więc PR-y nie tracą
  statusu;
* `automerge` uruchamiany przez sesje znów scala klasy A i B (linia `<!-- merge-guard:k5 -->`
  znika z checklisty w następnym przebiegu);
* recenzji nikt nie uruchamia sam: sesje wołają `pr-review` i `automerge` jak w `CLAUDE.md`
  (timer PR-ów już nie startuje recenzji);
* otwarte wpisy wdrożeń są dalej czytane (to tylko odczyt).

Włączenie i wyłączenie (powłoka roota na `pve`):

```bash
pct exec 103 -- sh -c 'grep -q "^SHADOW_MODE=" /etc/default/merge-guard && sed -i "s/^SHADOW_MODE=.*/SHADOW_MODE=all/" /etc/default/merge-guard || echo SHADOW_MODE=all >> /etc/default/merge-guard'
pct exec 103 -- sed -i '/^SHADOW_MODE=/d' /etc/default/merge-guard     # wyłączenie
pct exec 103 -- cat /etc/default/merge-guard
```

Sprawdzenie: `/api/status` ma `"mode": "SHADOW_MODE=all"` (włączony) albo `"ACTIVE"`.
`SHADOW_MODE=1` (ustawiane przez jednostkę) albo brak wartości to tryb normalny. `SHADOW_MODE=0`
jest odrzucane: usługa kończy się kodem 2. Bezpiecznik nie pomaga, gdy usługa stoi: wtedy PR-y
nie dostają statusu i scalić może tylko właściciel po zdjęciu reguły ochrony w
https://github.com/pawellinkshell/homelab/settings/branches.

## Wdrożenie kodu w CT 103

Usługi uruchamiają kod z worktree `main-ro` (`/home/claude/homelab/.claude/worktrees/main-ro`) i
same się restartują, gdy zmieni się ich kod albo reguły klas. `main-ro` przestawia na
`origin/main` każdy timer `ct103-zadanie` (najczęstszy, `ct103-pojemnosc`, co 5 min). Po każdym
własnym scaleniu merge-guard przestawia `main-ro` sam, od razu i tylko przez fast-forward (blokada
`~/.cache/ct103-zadanie.lock`, ta sama co timer; HOM-861). Nowy kod PR-a klasy A albo B działa więc
po najbliższym przebiegu i restarcie (około 2 min). PR scalony przez właściciela czeka na timer. Natychmiast (powłoka roota na `pve`):

```bash
pct exec 103 -- su - claude -c 'git -C /home/claude/homelab/.claude/worktrees/main-ro fetch -q origin main && git -C /home/claude/homelab/.claude/worktrees/main-ro checkout -q --detach origin/main'
pct exec 103 -- journalctl -u merge-guard.service -n 5 --no-pager
```

Plik jednostki (`merge-guard.service`, `merge-guard-ui.service`) instaluje `pve-op` ([HOM-2248](https://linear.app/pawel-linkshell-homelab/issue/HOM-2248)). Obie jednostki
i `manifest.json` scala tylko właściciel (klasa C) i to jest zgoda na instalację. Potem robi to sama
`renowacja` albo agent (poza oknem kopii 01:55–04:47); zmieniona usługa startuje od nowa:

```bash
ssh pve-op deploy-diff merge-guard
ssh pve-op deploy merge-guard
```

`PYTHONPATH` w obu jednostkach wskazuje folder pakietu `merge_guard`:
`.ai/platform/engine/merge-guard/kod`. Sprawdzenie: obie usługi mają nową ścieżkę i działają:

```bash
pct exec 103 -- systemctl show -p Environment merge-guard.service merge-guard-ui.service
pct exec 103 -- systemctl is-active merge-guard.service merge-guard-ui.service
```

Wycofanie do 24 h: `ssh pve-op deploy-rollback merge-guard`; później revert na `main` i `deploy`. Jednostki sprzed HOM-1821 też działają: wymieniają
ten sam folder jako pierwszy, a dopisany po nim stary Python pomija.

## Diagnostyka

```bash
pct exec 103 -- journalctl -u merge-guard.service -n 50 --no-pager
pct exec 103 -- tail -n 20 /var/lib/merge-guard/decisions.jsonl
pct exec 103 -- sh -c 'grep "\"executed\": true" /var/lib/merge-guard/decisions.jsonl | tail -n 10'
pct exec 103 -- sh -c 'python3 -m json.tool /var/lib/merge-guard/executor.json | head -n 60'
curl -s http://192.168.51.15:8090/api/status | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["mode"], d.get("merging"))'
```

| Plik w `/var/lib/merge-guard/` | Co zawiera |
|---|---|
| `decisions.jsonl` | jedna linia na decyzję (PR, SHA, etap): `action`, `klasa`, `reason`, `keys`, `rounds`, `statuses`; wykonana akcja to osobna linia z `executed: true`, `key`, `outcome` |
| `state.json` | migawka ostatniego przebiegu (otwarte PR-y, etapy, rundy, pauza) dla panelu |
| `executor.json` | klucze akcji, zapisane wyniki, wpisy `wdrozenia` (scalenia i wdrożenia) |
| `report.json` | co zapisano w GitHubie (podpis statusu i id komentarza na PR) |
| `automerge.jsonl` | dziennik wywołań `automerge` przez merge-guard |

Poprawny przebieg kończy się linią `merge-guard: tick: N open PRs (M live), …, 0 not read`.
`NO_DECISION` w dzienniku oznacza, że czegoś nie dało się odczytać. Token `gh` w CT 103 potrzebuje
odczytu Pull requests i Actions oraz zapisu Commit statuses i Issues (komentarze).

## Panel WWW

Adres w sieci domowej: [http://192.168.51.15:8090](http://192.168.51.15:8090) (CT 103). Panel jest
**tylko do odczytu**: nie zapisuje plików, nie uruchamia procesów, nie woła GitHuba ani Lineara.
Nie ma logowania, więc każdy w sieci domowej widzi tytuły PR-ów, decyzje i zużycie limitu. Nie
wystawiaj portu poza dom.

| Ścieżka | Co zwraca |
|---|---|
| `GET /` | strona, odświeża dane co 3 s |
| `GET /api/status` | JSON: `mode` (`ACTIVE` albo `SHADOW_MODE=all`), `fuse`, `classes`, `merging` (`["A","B"]` albo pusta lista), `claude` (plan, zużycie, reset, pauza etapów Claude), `prs` (kolejka), `decisions` (50 ostatnich), `timeline`, `upcoming`, `next_tick`, `deploys` (ostatnie scalenia i wdrożenia), `snapshot` |

Na stronie: tryb dyspozytora, konto Claude, najbliższe akcje z odliczaniem do następnego
przebiegu, otwarte PR-y (każdy jako tor przez etapy; na górze czekające na właściciela, potem do
poprawki), scalenia i wdrożenia, oś zdarzeń i dziennik decyzji. PR-y Renovate i szkice są zwinięte.

| Część | Źródło | Jak świeża |
|---|---|---|
| Otwarte PR-y | `state.json` | co przebieg; po dwóch pominiętych przebiegach „NIEAKTUALNY” |
| Tryb | `/etc/default/merge-guard` | przy każdym żądaniu |
| Decyzje, oś zdarzeń | `decisions.jsonl` | linia przy każdej zmianie |
| Scalenia i wdrożenia | `executor.json` | co przebieg |
| Plan i zużycie Claude | plan: plik logowania konta; zużycie konta domyślnego: `usage.json` timera [`claude-usage`](../../tokens/kod/README.md) (`MERGE_GUARD_USAGE`, HOM-1000); innego `CLAUDE_CONFIG_DIR`: `fetch_usage` z `claude-usage` | plan przy każdym żądaniu; `usage.json` co zapis timera, najwyżej 15 min według `ts`; endpoint najwyżej raz na 60 s (`MERGE_GUARD_UI_USAGE_TTL`) |

Przy PR-ze z wyczerpanym limitem rund panel pokazuje lampki wyboru nowego limitu i przycisk
„Dodaj N rund” (HOM-1011) do strony usługi roota [`merge-guard-rundy`](../../merge-guard-rundy/kod/README.md) na porcie 8091. Kod TOTP
wpisujesz tam, nigdy w panelu. Sam panel dalej niczego nie zapisuje (`POST` na :8090 zwraca 501).

Panel pokazuje konto `~claude/.claude` albo `CLAUDE_CONFIG_DIR` z `/etc/default/merge-guard`.
Dyspozytor wstrzymuje etapy Claude według konta domyślnego. Logi panelu:
`pct exec 103 -- journalctl -u merge-guard-ui.service -n 50 --no-pager`.

## Test działania

Stos `merge-guard` w `.ai/platform/services/smoke/kod/smoke.py` (kafelek „Testy działania”) ma trzy wiersze:
`merge-guard.service`, `merge-guard-ui.service` i `merge-guard-rundy.service` (`systemctl is-active` w CT 103): ⏭️ bez pliku
jednostki, ✅ `active`, ❌ zainstalowana i nie działa.

```bash
pct exec 103 -- su - claude -c 'python3 -I /usr/local/lib/homelab-smoke/smoke.py merge-guard'
```

## Wyłączenie i wycofanie

Najpierw bezpiecznik `SHADOW_MODE=all` (wyżej). Całkowite zatrzymanie wymaga też zdjęcia reguły
ochrony `main` (bez działającej usługi PR-y nie dostaną statusu):

```bash
pct exec 103 -- systemctl disable --now merge-guard.service merge-guard-ui.service
pct exec 103 -- rm /etc/systemd/system/merge-guard.service /etc/systemd/system/merge-guard-ui.service
pct exec 103 -- systemctl daemon-reload
```

Wycofanie zmiany kodu: revert na `main` (PR). Ręczne cofnięcie `main-ro` na poprzedni commit
trzyma tylko do następnego uruchomienia timera `ct103-zadanie` (do 5 min) albo do następnego
scalenia przez merge-guard.

Kroki wycofania złej zmiany ([HOM-2018](https://linear.app/pawel-linkshell-homelab/issue/HOM-2018); przeczytane w jednostkach i kodzie, niewykonane na żywo):

1. Włącz bezpiecznik `SHADOW_MODE=all` ([wyżej](#bezpiecznik-shadow_modeall)): merge-guard niczego
   nie scala, a status dalej zapisuje.
   Wracasz do kodu sprzed [HOM-846](https://linear.app/pawel-linkshell-homelab/issue/HOM-846)?
   Najpierw [zwolnij klucze scaleń](#wycofanie-do-kodu-sprzed-hom-846).
2. Scal PR z revertem. Gdy usługa działa, przy włączonym bezpieczniku sama go nie scali: po zielonym
   statusie klasy A i B scala `automerge` z sesji, każdy inny PR właściciel. Gdy usługa nie działa,
   PR nie dostanie statusu `merge-guard`: właściciel zdejmuje na chwilę regułę ochrony w
   https://github.com/pawellinkshell/homelab/settings/branches, scala revert i przywraca regułę.
3. Timer `ct103-zadanie` przestawia `main-ro` (do 5 min), a usługi same startują z cofniętym kodem.
   Usługa zatrzymana (kod wyjścia 2) nie wstanie sama: `pct exec 103 -- systemctl restart merge-guard.service`.
4. Jeśli zmiana dotyczyła pliku jednostki, wdróż ją jeszcze raz: `ssh pve-op deploy merge-guard`
   ([wyżej](#wdrożenie-kodu-w-ct-103)); sam revert na `main` nie zmienia kopii w `/etc/systemd/system`.
5. Sprawdź „Test działania” i `/api/status`, potem wyłącz bezpiecznik.

### Wycofanie do kodu sprzed HOM-846

Starszy kod nie zna flagi `api` przy kluczu scalenia w `executor.json`: zapisałby z takiego klucza
drugie `nieznane` i zapytał właściciela ([HOM-2281](https://linear.app/pawel-linkshell-homelab/issue/HOM-2281)).
Przy włączonym bezpieczniku nowe takie klucze nie powstają, a obecny kod sam zwalnia stare po
odczycie PR-a. Poczekaj więc, aż to polecenie nic nie wypisze, i dopiero wtedy scal revert:

```bash
pct exec 103 -- jq -r '.keys | to_entries[] | select(.value.outcome == "starting" and .value.api) | .key' /var/lib/merge-guard/executor.json
```

Gdy usługa nie działa albo klucze nie znikają, usuń je ręcznie przy zatrzymanej usłudze. Bezpiecznik
zostaje włączony. Razem z kluczem `mg:<pr>:<sha>:automerge:retry` znikają klucze z tym samym początkiem
`mg:<pr>:<sha>:` i wynikiem `retry`, tak jak w `_release_merge`; bez tego PR zostałby w czekaniu na zawsze.
Wejdź do CT 103 (`pct enter 103`) i wykonaj:

```bash
systemctl stop merge-guard.service
cd /var/lib/merge-guard
cp -p executor.json executor.json.przed-wycofaniem
jq '[.keys | to_entries[] | select(.value.outcome == "starting" and .value.api) | .key] as $klucze
  | [$klucze[] | select(endswith(":automerge:retry")) | rtrimstr("automerge:retry")] as $pary
  | .keys |= with_entries(select(.key as $k | .value.outcome as $w
      | (any($klucze[]; . == $k) or ($w == "retry" and any($pary[]; . as $p | $k | startswith($p)))) | not))' \
  executor.json.przed-wycofaniem > executor.json || cp -p executor.json.przed-wycofaniem executor.json
systemctl start merge-guard.service
```

Zapis przez `>` zostawia właściciela pliku (`claude`). Gdy `jq` zgłosi błąd, wraca kopia i nic nie jest
usunięte. Polecenia `jq` są sprawdzone na próbce, całe wycofanie nie było wykonane na żywo.

## Sprzątanie etykiet obszar (raz, właściciel)

[`cleanup_labels.py`](merge_guard/cleanup_labels.py) usuwa stare etykiety
GitHuba `obszar:*` (HOM-816). Najpierw `--dry-run`, potem `--apply`; kod 0 = wszystkie usunięte.
Etykiet „Obszar” w Linearze nie dotyka.

```bash
pct exec 103 -- su - claude -c 'PATH="$HOME/.local/bin:$PATH" python3 /home/claude/homelab/.claude/worktrees/main-ro/.ai/platform/engine/merge-guard/kod/merge_guard/cleanup_labels.py --dry-run'
```

## Reguły nowej usługi

* Kafelek Homepage: „merge-guard” (strona Agenci, grupa „Claude Code”), czyta `/api/status`.
* Kopia: dziennik i stan w `/var/lib/merge-guard/` leżą na dysku CT 103 objętym nocnym `vzdump`.
* Aktualizacje: Python z systemu (`unattended-upgrades`), bez pakietów i obrazów; kod z `main`
  przez `main-ro`.

## Testy

```bash
python3 .ai/platform/engine/merge-guard/kod/test_merge_guard.py
python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_shadow.py
python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_web.py
python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_cleanup.py
python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_github.py
python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_executor.py
python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_automerge.py
```

## Historia

Migracja ze starego obiegu (`pr-review` z timera PR-ów, `automerge` z sesji) w krokach K0–K7:
epika [HOM-811](https://linear.app/pawel-linkshell-homelab/issue/HOM-811), ostatni krok
[HOM-855](https://linear.app/pawel-linkshell-homelab/issue/HOM-855).
