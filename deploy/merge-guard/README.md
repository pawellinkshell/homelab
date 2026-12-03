# merge-guard: nowy dyspozytor recenzji PR (tryb cienia, klasy na żywo od K3/K4)

`merge-guard` czyta stan otwartych PR-ów, wylicza dla każdego jedną następną akcję i zapisuje ją
w dzienniku oraz w migawce `state.json` obok niego. W trybie cienia **niczego nie zmienia** poza
jednym wyjątkiem z kroku K2 (HOM-818, [raport w GitHubie](#raport-w-githubie-k2), domyślnie
wyłączony): bez zmian w Linearze, bez uruchamiania agentów, bez ewaluacji, bez scalania i wdrożeń.
Od kroku K3 (HOM-819) klasy wpisane w `MERGE_GUARD_LIVE_CLASSES` prowadzi na żywo:
[klasa C na żywo](#klasa-c-na-żywo-k3), od K4 (HOM-821) także A i B:
[klasy A i B na żywo](#klasy-a-i-b-na-żywo-k4). Klasy spoza listy nadal obsługuje stary
`scripts/agent/pr-review` (timer PR-ów). Scala dotychczasowy `automerge` (A, B) albo
właściciel (C); od K5 (HOM-824) przy `MERGE_GUARD_AUTOMERGE=1` klasy A i B scala sam `merge-guard`:
[scalenie i wdrożenie (K5)](#scalenie-i-wdrożenie-k5). Zadania: HOM-811 (szkielet), HOM-816 (reguły K1), HOM-818 (bramy wejściowe i
raport K2), HOM-819 (klasa C na żywo, K3), HOM-821 (klasy A i B na żywo, K4).

Kod: [`scripts/agent/merge_guard/`](../../scripts/agent/merge_guard/), jednostki:
[`merge-guard.service`](merge-guard.service) i [`merge-guard-ui.service`](merge-guard-ui.service)
(CT 103, użytkownik `claude`). Podgląd w przeglądarce: [panel WWW](#panel-www-hom-813).

## Przepływ

```
wejscie -> [ci | run_checks] -> [recenzja_claude | recenzja_codex**] -> ewaluacja* -> scalenie -> wdrozenie**
```

\* tylko PR ze ścieżkami typu `model-prompt`; \*\* tylko klasa B.

* Etapy w nawiasach idą równolegle. Następny krok rusza po PASS wszystkich etapów poprzedniego.
* Recenzja Claude jest wymagana dla każdej klasy, recenzja Codexa **tylko dla klasy B**. W klasie
  A i C etap `recenzja_codex` nie istnieje: nie rusza, jego wynik ani stary `FAIL` się nie liczą,
  a panel pokazuje „niepotrzebna”.
* Recenzenci nie ruszają, gdy biegnie ewaluacja; ewaluacja rusza dopiero po PASS wymaganych
  recenzji.
* Klasa A: `automerge`. Klasa B: `automerge`, potem wywołanie workera `homelab-renowacja`
  (wdrożenie, smoke, wycofanie). Klasa C: jedna prośba do właściciela o scalenie.
* Nowy SHA: wyniki poprzedniego SHA przestają się liczyć. Licznik spalonych rund zostaje.
* PR-y Renovate są pomijane. Szkice i inne PR-y niegotowe wstrzymują [bramy wejściowe](#bramy-wejściowe-k2).

## Bramy wejściowe (K2)

Bramy wstrzymują PR na etapie `wejscie` (akcja `HOLD_GATE`): żaden dalszy etap nie rusza.

| Brama | Kiedy wstrzymuje | Powód w dzienniku |
|---|---|---|
| szkic | PR jest w stanie Draft | `szkic (Draft)` |
| `wip`, `hold` | PR ma etykietę `wip` albo `hold` | `etykieta hold: zdejmij ją…` |
| `Depends-On` | w treści PR jest linia `Depends-On: #123` (kilka linii albo kilka numerów w jednej; link `…/pull/123` też działa), a któryś wskazany PR nie jest scalony | `czeka na scalenie #123` |

Wskazany PR zamknięty bez scalenia albo nieczytelny też wstrzymuje (powód to mówi). Linie w
komentarzach HTML (`<!-- … -->`) są ignorowane.

**Obejście:** etykieta `guard:override` przepuszcza `wip`, `hold` i `Depends-On`. Nie przepuszcza
szkicu, `FAIL`, limitu rund ani niczego, co wymaga właściciela. Ślad zostaje w
`decisions.jsonl`: linia z `override: true`, `override_gates`, `override_reason` i `ts`, raz na
zmianę. Etykieta bez czego obchodzić nie zostawia śladu. Stan bram widać w `/api/status`
(`gates`, `override` w wierszu PR) i w panelu (kolumna „Następna akcja”; szkice są zwinięte).

## Cztery stany etapu

| Stan | Kod wyjścia | Co robi merge-guard |
|---|---|---|
| `PASS` | 0 | przechodzi dalej |
| `FAIL` | 1 | pali jedną rundę, oddaje PR do poprawki (`RETURN_FOR_FIX`); piąta runda: pytanie do właściciela |
| `nieznane` | inny kod, timeout | jedna powtórka (`RETRY`); drugie z rzędu: pytanie do właściciela (`ESCALATE`) |
| `LIMIT` | 7 albo sygnał `claude-usage` | wstrzymuje tylko etapy, które ten limit zużywają ([pauza LIMIT](#pauza-limit)), bez spalania rund i bez Lineara |

Nieudanego wdrożenia po scaleniu nie da się oddać do poprawki w tym samym PR, więc `FAIL` etapu
`wdrozenie` od razu idzie do właściciela.

## Raport w GitHubie (K2)

Włączany jawnie przez `MERGE_GUARD_GITHUB_REPORT=1` (domyślnie `0`; tylko `1` włącza). Wtedy po
każdym przebiegu `merge-guard` zapisuje w GitHubie dwie rzeczy i nic poza tym:

* **Jeden status `merge-guard`** (check) na (PR, SHA głowy): `in_progress` (testy, recenzje, pauza limitu
  Claude, brama wejściowa), `success` (wszystkie wymagane bramy zaliczone: gotowy do scalenia),
  `failure` (`FAIL` albo wyczerpane 5 rund), `action_required` (czeka decyzja właściciela: eskalacja,
  drugie `nieznane` z rzędu). PR klasy C po zaliczeniu wszystkich bram dostaje `success` „czeka na
  scalenie przez właściciela” (K6, HOM-832). PR Renovate dostaje `success` „nie dotyczy”.
* **Jeden komentarz-checklista** na PR (ukryty znacznik `<!-- merge-guard:checklist -->`):
  tabela etapów (Wejście, CI, run_checks, Recenzja Claude, Recenzja Codex albo „nie dotyczy”,
  Ewaluacja), klasa, krótki SHA, rundy `X/5`, konto Claude (`Pro`/`Max`) i następna akcja. Jest
  zmieniany (`PATCH`), nigdy dublowany. Szkice i PR-y Renovate dostają sam check.

Idempotencja: `/var/lib/merge-guard/report.json` pamięta, co zapisano dla każdego PR (podpis
treści, id checku i komentarza), więc przy niezmienionym stanie nie ma żadnego wywołania, także
po restarcie. Nieudany zapis trafia do dziennika usługi i nie zatrzymuje decyzji; po trzech
próbach z tą samą treścią cel czeka na zmianę treści.

**Decyzja właściciela (HOM-818): commit status, bez GitHub App.** Domyślne
`MERGE_GUARD_CHECK_KIND=status` zapisuje status commita o kontekście `merge-guard`. W Branch
Protection wymagany status blokuje scalenie tak samo jak check-run, a nie potrzeba kluczy
prywatnych ani rotacji tokenów. Status `pending` odpowiada `in_progress` i `action_required`
(eskalacja), więc wymagany status nie przechodzi, dopóki PR nie dostanie `success`.
Wartości `checkrun` i `auto` (check-run, a po odmowie status) są tylko na wypadek tokena GitHub
App; token osobisty nie utworzy check-runa.

Włączenie (po instalacji usługi, powłoka roota na `pve`):

```bash
pct exec 103 -- sh -c "printf 'MERGE_GUARD_GITHUB_REPORT=1
' >> /etc/default/merge-guard"
pct exec 103 -- systemctl restart merge-guard.service
pct exec 103 -- journalctl -u merge-guard.service -n 20 --no-pager
```

W logu: `merge-guard: report: N GitHub writes`. Wyłączenie: usuń linię z pliku i zrestartuj usługę.
Token `gh` potrzebuje zapisu do Issues (komentarze) oraz do Commit statuses.

### Przełączenie K6: wymagany check `merge-guard` na `main` (HOM-832)

Od K6 status `merge-guard` jest gotowy do roli jedynego wymaganego checku `main`:

| Klasa | `success`, gdy | Kto scala |
|---|---|---|
| A | CI, run_checks, recenzja Claude (+ ewaluacja przy `model-prompt`) | merge-guard (K5) |
| B | jak A + recenzja Codex | merge-guard (K5), wdrożenie `homelab-renowacja` |
| C | jak A | właściciel, zwykły przycisk *Squash and merge* (bez obejścia admina) |
| Renovate | zawsze („nie dotyczy”), gdy choć jedna klasa jest na żywo | Renovate |

Eskalacja (drugie `nieznane`, nieudane scalenie A/B) daje `pending`, a `FAIL` i wyczerpane rundy
dają `failure`. Wymagany check wtedy nie przechodzi.

**Wygaszenie starego startu recenzji.** Linia `MERGE_GUARD_K6=1` w `/etc/default/merge-guard`
działa tylko wtedy, gdy `MERGE_GUARD_LIVE_CLASSES=A,B,C` i nie ma bezpiecznika. Timer
`pr-powiadomienia` nie uruchamia wtedy żadnego `pr-review` (ani w przeglądzie, ani po CI), tylko
zdejmuje szkic (`gh pr ready`). Zbieranie wyników, pętla czerwonego CI, samonaprawa konfliktów i
powiadomienia działają dalej. Pliki `pr-review` i `automerge` zostają do K7.

**Warunek wstępny (decyzja właściciela):** repo jest prywatne na planie GitHub Free, a ten plan
nie ma ochrony gałęzi dla repo prywatnych. API odpowiada 403 „Upgrade to GitHub Pro”. Potrzebny
jest GitHub Pro albo publiczne repo. Decyzja `merge-settings` („no branch protection”) wymaga wtedy
zmiany przez właściciela.

Kolejność (powłoka roota na `pve`, chyba że napisano inaczej):

1. `ssh pve-op deploy claude-usage` (agent, z CT 104): timer z K6. Potem `main-ro` na
   `origin/main` (merge-guard restartuje się sam).
2. Przełącznik:

   ```bash
   pct exec 103 -- sh -c 'grep -q "^MERGE_GUARD_K6=" /etc/default/merge-guard && sed -i "s/^MERGE_GUARD_K6=.*/MERGE_GUARD_K6=1/" /etc/default/merge-guard || echo MERGE_GUARD_K6=1 >> /etc/default/merge-guard'
   pct exec 103 -- grep -E "^(MERGE_GUARD_LIVE_CLASSES|MERGE_GUARD_AUTOMERGE|MERGE_GUARD_K6|SHADOW_MODE)=" /etc/default/merge-guard
   ```

   Oczekiwane: `MERGE_GUARD_LIVE_CLASSES=A,B,C`, `MERGE_GUARD_AUTOMERGE=1`, `MERGE_GUARD_K6=1`,
   bez `SHADOW_MODE=all`.
3. Po jednym przebiegu (≤ 5 min) każdy otwarty PR ma status `merge-guard`. Przy włączonym
   przełączniku w `log.jsonl` timera widać `"merge-guard K6"`.
4. Ochrona gałęzi. Uruchamia ją właściciel własnym, zalogowanym `gh` z prawem administratora
   repo (np. `gh auth login` w przeglądarce na swoim komputerze), a nie z powłoki `pve`. Token
   agenta i token laptopa nie mają *Administration: write*. Plik z treścią:

   ```bash
   cat > ochrona-main.json <<'EOF'
   {"required_status_checks": {"strict": false, "checks": [{"context": "merge-guard", "app_id": -1}]},
    "enforce_admins": true, "required_pull_request_reviews": null, "restrictions": null}
   EOF
   gh api --method PUT repos/pawellinkshell/homelab/branches/main/protection --input ochrona-main.json
   ```

   `app_id: -1` przyjmuje status z dowolnego źródła. Status `merge-guard` pisze token osobisty, a
   nie GitHub App, więc to jest właściwy wybór.

   **`enforce_admins` to decyzja właściciela.** Token agenta to token osobisty na koncie
   właściciela, który jest administratorem repo.
   * `true` (zalecane): check wiąże wszystkich, także `automerge` i sesje agentów. PR klasy C po
     `success` scala się zwykłym przyciskiem, bez obejścia. Awaryjnie zostaje `DELETE` (niżej).
     Nic w repo nie pushuje prosto na `main`.
   * `false`: administrator, czyli także scalenie przez API tokenem agenta, przechodzi mimo
     braku `success`. Wtedy check wiąże w praktyce tylko Renovate.

   To samo w przeglądarce: https://github.com/pawellinkshell/homelab/settings/branches → *Add
   classic branch protection rule* → *Branch name pattern* `main` → zaznacz *Require status checks
   to pass before merging*, wpisz `merge-guard` w polu wyszukiwania checków; *Require branches to
   be up to date* odznaczone (inaczej każdy otwarty PR musiałby scalać `main` po każdym scaleniu;
   `automerge` odrzuca gałąź za `main` tylko przy wymaganej ewaluacji, a merge-guard recenzuje
   każdą nową głowę); *Do not allow bypassing
   the above settings* zaznaczone (= `enforce_admins: true`) → *Create*.

Sprawdzenie (token właściciela):

```bash
gh api repos/pawellinkshell/homelab/branches/main/protection --jq '[.required_status_checks.checks[].context, .enforce_admins.enabled]'
```

Oczekiwane: `["merge-guard",true]`.

**Wycofanie** (natychmiast, bez wdrożenia; `main` nie miał wcześniej ochrony):

```bash
gh api --method DELETE repos/pawellinkshell/homelab/branches/main/protection
pct exec 103 -- sed -i "s/^MERGE_GUARD_K6=.*/MERGE_GUARD_K6=0/" /etc/default/merge-guard
```

Od następnego przebiegu timera (≤ 5 min) stary start recenzji wraca. Nie włączaj wymaganego
checku, gdy któraś klasa jest w cieniu albo `merge-guard.service` stoi: PR bez statusu nie da się
scalić.

## Klasa C na żywo (K3)

Przełącznik to jedna linia w `/etc/default/merge-guard` (CT 103): `MERGE_GUARD_LIVE_CLASSES=C`.
Usługa czyta ten plik **w każdym przebiegu**, więc włączenie i wycofanie nie wymagają restartu
ani zmiany kodu. Pusta wartość albo brak linii: wszystkie klasy w trybie cienia, jak przed K3.
Od K4 lista przyjmuje też `A` i `B` ([klasy A i B na żywo](#klasy-a-i-b-na-żywo-k4)); nieznane
wartości są pomijane, co widać w logu startowym. `SHADOW_MODE=all` w pliku działa jak bezpiecznik:
wszystko w cieniu, cokolwiek mówi lista.

Co robi `merge-guard` z PR-em klasy C (efektor `scripts/agent/merge_guard/executor.py`):

| Krok silnika | Akcja na żywo |
|---|---|
| `run_checks` | `scripts/agent/etap2 <PR>` w tle (jeden wynik na SHA) |
| `recenzja_claude` (po PASS `wejscie`, `ci`, `run_checks`) | `pr-review <PR> --no-wait` bez ewaluacji, potem `pr-review --result` w tle; Codex nie dotyczy |
| `nieznane` | jedna powtórka na (PR, SHA); drugie `nieznane` = status `action_required` i wpis „Dla właściciela” w komentarzu-checkliście |
| `FAIL` (`RETURN_FOR_FIX`) | status `failure` i checklista „do poprawki”; zużywa 1 z 5 rund; po 5 rundach pytanie do właściciela |
| `ewaluacja` (tylko ścieżki `model-prompt`) | start dopiero po PASS recenzji Claude, nigdy obok niej |
| scalenie | status `merge-guard` = `success` „czeka na scalenie przez właściciela” (od K6, HOM-832; wcześniej `action_required`) i „Dla właściciela: PR gotowy do scalenia”; scala właściciel zwykłym przyciskiem, **nigdy automerge** |

* **Idempotencja:** każda akcja ma klucz `mg:<pr>:<sha>:…` zapisany w
  `/var/lib/merge-guard/executor.json`, **zanim** ruszy proces. Kolejne przebiegi co 5 min ani
  restart usługi nie uruchomią drugi raz tej samej recenzji ani nie oddadzą PR-a dwa razy.
* **Strażnik:** uruchomiony etap, po którym przez 30 min nie ma śladu (ani „w toku”, ani wyniku),
  dostaje `nieznane`: jedna powtórka, potem właściciel.
* **Limit Claude:** pauza `HOLD_LIMIT` działa jak dotąd ([pauza LIMIT](#pauza-limit)). Po
  odnowieniu limitu albo zmianie konta (`Pro` → `Max`) recenzja rusza w kolejnym przebiegu, bez
  restartu.
* **Stary timer:** `pr-powiadomienia` czyta ten sam plik i dla PR-a klasy C nie startuje
  recenzji (w logu `merge-guard (klasa C)`; szkic nadal oznacza jako gotowy). Pyta o ten PR
  co 30 min, więc po wycofaniu przełącznika sam wraca do starej recenzji. Klasy spoza listy bez zmian.
  Sesja w CT 104, która sama wywoła `pr-review`, nie widzi przełącznika (plik jest tylko w CT 103);
  chroni ją jedynie kod 6 (głowa już zrecenzowana).
* **Raport:** PR klasy C zawsze dostaje status `merge-guard` i komentarz-checklistę, także przy
  `MERGE_GUARD_GITHUB_REPORT=0` (wtedy tylko PR-y klas na żywo).
* **Dziennik i panel:** linie PR-ów na żywo mają `mode: live`, a każda wykonana akcja osobną linię
  z `executed: true`, `key` i `outcome`. Panel i `/api/status` pokazują
  `Klasa C: LIVE · Klasy A, B: SHADOW` (pola `classes`, `classes_text`).

### Włączenie na CT 103 (właściciel, po scaleniu)

Kolejność: (1) agent po scaleniu wdraża timer PR-ów, `ssh pve-op deploy claude-usage` (bez tego
stary timer nie zna przełącznika i dalej sam startuje recenzje klasy C); (2) właściciel
instaluje jednostkę; (3) właściciel włącza przełącznik. Timer czyta `tryb.py` z
`/home/claude/homelab`, czyli z klonu śledzącego `main`.

Najpierw zainstaluj na nowo jednostkę: K3 dodaje `KillMode=process`, żeby restart usługi (po każdej
zmianie kodu) nie zabijał uruchomionych w tle `etap2` i `pr-review --result`. Powłoka roota na `pve`:

```bash
pct exec 103 -- su - claude -c 'git -C /home/claude/homelab/.claude/worktrees/main-ro fetch -q origin main && git -C /home/claude/homelab/.claude/worktrees/main-ro checkout -q --detach origin/main'
pct exec 103 -- cat /home/claude/homelab/.claude/worktrees/main-ro/deploy/merge-guard/merge-guard.service
pct exec 103 -- install -m 0644 -o root -g root /home/claude/homelab/.claude/worktrees/main-ro/deploy/merge-guard/merge-guard.service /etc/systemd/system/merge-guard.service
pct exec 103 -- systemctl daemon-reload
pct exec 103 -- systemctl restart merge-guard.service
```

Potem przełącznik (bez restartu; działa od następnego przebiegu):

```bash
pct exec 103 -- sh -c 'grep -q "^MERGE_GUARD_LIVE_CLASSES=" /etc/default/merge-guard 2>/dev/null && sed -i "s/^MERGE_GUARD_LIVE_CLASSES=.*/MERGE_GUARD_LIVE_CLASSES=C/" /etc/default/merge-guard || echo MERGE_GUARD_LIVE_CLASSES=C >> /etc/default/merge-guard'
pct exec 103 -- cat /etc/default/merge-guard
```

Sprawdzenie (po najwyżej 5 min):

```bash
pct exec 103 -- journalctl -u merge-guard.service -n 30 --no-pager | grep -E "Klasa C: LIVE|live"
curl -s http://192.168.51.15:8090/api/status | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["classes_text"])'
pct exec 103 -- tail -n 20 /var/lib/merge-guard/decisions.jsonl
```

Oczekiwane: `Klasa C: LIVE · Klasy A, B: SHADOW`, a przy otwartym PR-ze klasy C linie
`"mode": "live"` i `"executed": true`.

### Wycofanie K3

Usuń `C` z pliku (albo wpisz bezpiecznik `SHADOW_MODE=all`). Od następnego przebiegu wszystko jest
w cieniu, a timer PR-ów znów sam startuje recenzje klasy C. Restart nie jest potrzebny.

```bash
pct exec 103 -- sed -i '/^MERGE_GUARD_LIVE_CLASSES=/d' /etc/default/merge-guard
pct exec 103 -- cat /etc/default/merge-guard
```

Rozpoczęte recenzje kończą się same i trafiają do PR-a przez `pr-review --result` albo zbieranie
w timerze PR-ów. Klucze w `executor.json` zostają; przy ponownym włączeniu nic się nie powtórzy.

## Klasy A i B na żywo (K4)

Od kroku K4 (HOM-821) przełącznik przyjmuje wszystkie klasy: docelowo
`MERGE_GUARD_LIVE_CLASSES=A,B,C`. Można je włączać pojedynczo (np. najpierw `A,C`, potem `A,B,C`);
każda klasa spoza listy zostaje w cieniu i obsługuje ją stary system. Plik czytany jest w każdym
przebiegu, bezpiecznik `SHADOW_MODE=all` działa jak w K3.

Co robi `merge-guard` z PR-em klasy A albo B na żywo:

| Krok silnika | Akcja na żywo |
|---|---|
| `run_checks` | `scripts/agent/etap2 <PR>` w tle, jak w K3 |
| `recenzja_claude` | `pr-review <PR> --no-wait` bez ewaluacji, potem `pr-review --result` w tle |
| `recenzja_codex` (tylko klasa B) | w tym samym przebiegu co recenzja Claude: `pr-review <PR> --no-wait --drugi` (Orca `pr-review-b`, Codex), potem `pr-review --result` w tle |
| `FAIL` któregokolwiek recenzenta | od razu `RETURN_FOR_FIX` (status `failure`), bez czekania na drugiego recenzenta |
| `nieznane` | jedna powtórka (`PR_REVIEW_PONOWKA`), drugie `nieznane` albo 5 rund: „Dla właściciela” |
| `ewaluacja` (tylko ścieżki `model-prompt`) | dopiero po PASS **wszystkich** wymaganych recenzji, nigdy obok nich |
| scalenie | bez K5: status `merge-guard` = `success`, scala dotychczasowy `automerge` (sesja); w logu jedna linia `MERGE` z `outcome: automerge`. Z K5: [scala merge-guard](#scalenie-i-wdrożenie-k5) |

* **Limit Claude:** pauza dotyczy tylko `recenzja_claude` i `ewaluacja`. Recenzja Codexa ma
  własne konto: przy pauzie Claude rusza normalnie, a jej własny `LIMIT` wstrzymuje tylko ją.
* **Klucze:** `mg:<pr>:<sha>:recenzja_codex:start:0` i `…:retry:1` w
  `/var/lib/merge-guard/executor.json`, jak dla recenzji Claude; strażnik 30 min działa tak samo.
* **Wiersz M9 recenzji:** dla PR-a ze ścieżkami `model-prompt` recenzja startowana przez efektor
  dostaje w nagłówku `V: model-prompt | M9: N/A …` (ewaluacja jest następnym etapem
  merge-guard), więc recenzent nie daje FAIL za brak ewaluacji. Scalenie i tak czeka na jej PASS.
* **Ewaluacja w trybie cienia:** `merge-guard` czyta stan ewaluacji (przez
  `scripts/agent/ewaluacja_pr.py`, bez startu) każdego PR-a ze ścieżkami `model-prompt` po PASS
  recenzji, więc taki PR nie wisi już na `in_progress`.
* **Klasa C** bez zmian: `action_required` i „Dla właściciela: PR gotowy do scalenia”, nigdy
  automerge.
* **Stary timer:** `pr-powiadomienia` nie startuje recenzji ani ewaluacji PR-a żadnej klasy z
  listy (w logu `merge-guard (klasa A)` itd.). Po usunięciu klasy z pliku wraca do niej w ciągu
  30 min. Timer nie wywołuje `automerge` (robią to sesje), więc tu nic się nie zmienia do K5.

### Włączenie K4 na CT 103 (właściciel, po scaleniu)

Kolejność: (1) agent wdraża timer PR-ów, `ssh pve-op deploy claude-usage` (bez tego stary timer
dalej startuje recenzje klas A i B obok merge-guard); (2) właściciel przesuwa `main-ro` na
`origin/main`: `merge-guard` i panel same się restartują po zmianie plików. K4 nie zmienia
jednostki, ale restart nie może zabić uruchomionych w tle recenzji: jednostka musi mieć
`KillMode=process` z K3. Jeśli pierwsza komenda nie wypisze `KillMode=process`, najpierw zrób
instalację jednostki z [włączenia K3](#włączenie-na-ct-103-właściciel-po-scaleniu); (3) obie kopie
przełącznika (timer czyta `/home/claude/homelab`, merge-guard `main-ro`) muszą znać K4, czyli
dwa razy `ALLOWED = CLASSES`; dopiero wtedy (4) właściciel ustawia przełącznik. Powłoka roota na `pve`:

```bash
pct exec 103 -- systemctl show merge-guard.service -p KillMode
pct exec 103 -- su - claude -c 'git -C /home/claude/homelab/.claude/worktrees/main-ro fetch -q origin main && git -C /home/claude/homelab/.claude/worktrees/main-ro checkout -q --detach origin/main'
pct exec 103 -- journalctl -u merge-guard.service -n 5 --no-pager
pct exec 103 -- grep -H "^ALLOWED" /home/claude/homelab/scripts/agent/merge_guard/tryb.py /home/claude/homelab/.claude/worktrees/main-ro/scripts/agent/merge_guard/tryb.py
pct exec 103 -- sh -c 'grep -q "^MERGE_GUARD_LIVE_CLASSES=" /etc/default/merge-guard 2>/dev/null && sed -i "s/^MERGE_GUARD_LIVE_CLASSES=.*/MERGE_GUARD_LIVE_CLASSES=A,B,C/" /etc/default/merge-guard || echo MERGE_GUARD_LIVE_CLASSES=A,B,C >> /etc/default/merge-guard'
pct exec 103 -- cat /etc/default/merge-guard
```

Sprawdzenie (po najwyżej 5 min):

```bash
pct exec 103 -- journalctl -u merge-guard.service -n 30 --no-pager | grep -E "Klasy A, B, C: LIVE|live"
curl -s http://192.168.51.15:8090/api/status | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["classes_text"])'
pct exec 103 -- tail -n 20 /var/lib/merge-guard/decisions.jsonl
```

Oczekiwane: `Klasy A, B, C: LIVE`; przy otwartym PR-ze klasy B dwie linie startu
(`recenzja_claude`, `recenzja_codex`) z `"executed": true`.

### Wycofanie K4

Wróć do samej klasy C (stan K3) albo do pełnego cienia. Bez restartu, od następnego przebiegu;
timer PR-ów znów sam startuje recenzje klas spoza listy.

```bash
pct exec 103 -- sed -i "s/^MERGE_GUARD_LIVE_CLASSES=.*/MERGE_GUARD_LIVE_CLASSES=C/" /etc/default/merge-guard
pct exec 103 -- cat /etc/default/merge-guard
```

Całkowite wyłączenie: `SHADOW_MODE=all` w tym pliku albo usunięcie linii jak w
[wycofaniu K3](#wycofanie-k3). Rozpoczęte recenzje kończą się same (`pr-review --result` albo
zbieranie w timerze PR-ów); klucze w `executor.json` zostają.

## Scalenie i wdrożenie (K5)

Krok K5 (HOM-824) ma **osobny przełącznik** `MERGE_GUARD_AUTOMERGE` w `/etc/default/merge-guard`
(domyślnie wyłączony, włącza tylko `1`, czytany w każdym przebiegu, bez restartu). Działa tylko dla
klas A i B, które są też w `MERGE_GUARD_LIVE_CLASSES`. Wyłączenie K5 nie cofa K4, a bezpiecznik
`SHADOW_MODE=all` wyłącza oba.

| Klasa | Z `MERGE_GUARD_AUTOMERGE=1` |
|---|---|
| A | po komplecie zielonych bram status `success`, w następnym przebiegu `scripts/agent/automerge <PR>` (te same bramy, squash przypięty do SHA), wpis w checkliście |
| B | jak A, potem wdrożenie: robi je `homelab-renowacja` (`wdroz.py`, smoke, przy ❌ od razu `app-rollback`/`deploy-rollback` i zadanie „Dla właściciela” w Linearze); merge-guard zapisuje wynik w dzienniku i w checkliście |
| C | nigdy automatycznie: `action_required` i „Dla właściciela”, jak w K3 |
| Renovate | bez zmian (`success` „nie dotyczy”, scala Renovate) |

* **Kolejność:** najpierw status `success`, scalenie dopiero w następnym przebiegu (do 5 min).
  Klucz `mg:<pr>:<sha>:automerge` trafia do `/var/lib/merge-guard/executor.json` przed
  wywołaniem `automerge`. Scalenie liczy się dopiero, gdy GitHub pokazuje PR jako scalony.
* **Nieudane scalenie** (konflikt z `main`, gałąź za `main`, wyłącznik `automerge-disabled`,
  chwilowy błąd API, przekroczony czas) to `nieznane`, nigdy `FAIL`: runda recenzji się nie pali.
  Jedna powtórka w następnym przebiegu, potem „Dla właściciela” z powodem. Nowy commit na
  gałęzi (np. scalenie `main` przez timer PR-ów) zaczyna bramy od nowa.
* **Wdrożenie klasy B:** merge-guard nie uruchamia drugiego wdrożenia ani drugiego wycofania.
  `homelab-renowacja` (co 30 min, :20/:50, poza oknem backupu 01:30–05:00) wdraża każde
  scalenie. merge-guard czyta jego komentarze pod PR-em i zapisuje klucze
  `mg:<pr>:<merge_sha>:deploy`, `…:smoke` (PASS, FAIL, `niewdrozone`, `reczne`, `nieznane`) i po
  porażce `…:rollback` (`ok`, `failed`, `brak`). Brak wyniku po 8 h to `nieznane`. Zmiana bez
  katalogu wdrożenia (np. tylko `scripts/agent/`) dostaje „nie dotyczy”.
* **Limit Claude** nie wstrzymuje scalenia ani śledzenia wdrożenia (pauza dotyczy tylko
  `recenzja_claude` i `ewaluacja`).
* **Stary system:** `automerge` uruchomiony przez sesję w CT 103 odmawia PR-ów klas, które scala
  merge-guard (kod 4); `pr-powiadomienia` nie wysyła dla nich powiadomienia „PR gotowy”. W CT 104
  pliku `/etc/default/merge-guard` nie ma, dlatego checklista PR-a, który scala merge-guard, ma
  ukrytą linię `<!-- merge-guard:k5 -->`; `automerge` na każdym hoście odmawia, gdy ją widzi.
  Linia znika w następnym przebiegu po wyłączeniu K5. Gdy usługa stoi, linia zostaje: scala
  właściciel albo po wyłączeniu K5 i jednym przebiegu usługi sesja.
* **Panel:** `/api/status` ma `automerge` (`on`, `classes`) i `deploys` (ostatnie scalenia
  merge-guard ze stanem wdrożenia); strona pokazuje sekcję „Scalenia i wdrożenia (K5)”.

### Włączenie K5 na CT 103 (po scaleniu tego PR-a)

Kolejność: (1) agent wdraża timer PR-ów, `ssh pve-op deploy claude-usage` (bez tego stary timer
wysyła „PR gotowy” dla PR-ów, które scala merge-guard); (2) właściciel przesuwa `main-ro` na
`origin/main` (merge-guard i panel same się restartują po zmianie kodu); (3) właściciel ustawia
przełącznik. Powłoka roota na `pve`:

```bash
pct exec 103 -- su - claude -c 'git -C /home/claude/homelab/.claude/worktrees/main-ro fetch -q origin main && git -C /home/claude/homelab/.claude/worktrees/main-ro checkout -q --detach origin/main'
pct exec 103 -- grep -c MERGE_GUARD_AUTOMERGE /home/claude/homelab/scripts/agent/merge_guard/tryb.py /home/claude/homelab/.claude/worktrees/main-ro/scripts/agent/merge_guard/tryb.py
pct exec 103 -- sh -c 'grep -q "^MERGE_GUARD_AUTOMERGE=" /etc/default/merge-guard && sed -i "s/^MERGE_GUARD_AUTOMERGE=.*/MERGE_GUARD_AUTOMERGE=1/" /etc/default/merge-guard || echo MERGE_GUARD_AUTOMERGE=1 >> /etc/default/merge-guard'
pct exec 103 -- cat /etc/default/merge-guard
```

Sprawdzenie (po najwyżej 5 min): w logu linia `automerge K5: A, B`, w panelu
„MERGE_GUARD_AUTOMERGE=1”:

```bash
pct exec 103 -- journalctl -u merge-guard.service -n 30 --no-pager | grep "automerge K5"
curl -s http://192.168.51.15:8090/api/status | python3 -c 'import json,sys; print(json.load(sys.stdin)["automerge"])'
pct exec 103 -- sh -c 'grep "\"executed\": true" /var/lib/merge-guard/decisions.jsonl | grep -E "AUTOMERGE|DEPLOY|SMOKE|ROLLBACK" | tail -n 5'
```

### Natychmiastowe wycofanie K5

Ustaw `MERGE_GUARD_AUTOMERGE=0` (albo usuń linię). Następny przebieg (do 5 min) już nic nie
scala, a `automerge` sesji i powiadomienia timera wracają od razu. K4 zostaje. Otwarte wpisy
wdrożeń są dalej czytane i opisywane w checkliście (to tylko odczyt).

```bash
pct exec 103 -- sed -i "s/^MERGE_GUARD_AUTOMERGE=.*/MERGE_GUARD_AUTOMERGE=0/" /etc/default/merge-guard
pct exec 103 -- grep MERGE_GUARD_AUTOMERGE /etc/default/merge-guard
```

Pełny bezpiecznik (wszystko w cieniu): `SHADOW_MODE=all` w tym samym pliku.

## Pauza LIMIT

* **Co stoi:** po wyczerpaniu limitu Claude nie startują i nie są powtarzane tylko
  `recenzja_claude` i `ewaluacja`.
* **Co idzie dalej:** `ci`, `run_checks`, `recenzja_codex`, `scalenie`, zlecenie wdrożenia klasy B
  do `homelab-renowacja`, oddanie PR do poprawki i pytania do właściciela. W klasie B przy starcie
  obu recenzji rusza sam Codex. `HOLD_LIMIT` pojawia się dopiero, gdy w kroku nie zostaje nic do
  zrobienia.
* **Kiedy się kończy:** przy każdym przebiegu usługa czyta odczyt `claude-usage` od nowa i niczego
  nie zapamiętuje. Odczyt wyczerpany: pauza do jego resetu. Odczyt wolny i nowszy niż wynik
  `LIMIT`: pauza znika od razu, także gdy stary wynik wskazywał późniejszy reset.
* **Bezpiecznik:** gdy ten sam etap na tym samym SHA dostanie `LIMIT` trzeci raz z rzędu mimo
  wolnego odczytu, czeka do resetu z wyniku, a bez niego 5 h. Odczyt nie opisuje wtedy tego, na
  czym biegnie recenzja.
* **Limit Codexa:** `LIMIT` etapu spoza Claude (np. status „Cezar review B”) wstrzymuje tylko ten
  etap, we wszystkich PR-ach, do resetu albo 5 h. Odczyt `claude-usage` nic o nim nie mówi.

### Zmiana konta Claude (np. `Pro` → `Max`)

Restart nie jest potrzebny. Po przelogowaniu konta `claude` w CT 103 (`~claude/.claude`) kolejka
rusza w pierwszym przebiegu po tym, jak `claude-usage` zapisze nowy odczyt: zapis co 5 min,
przebieg co 5 min. Żeby nie czekać na zapis (powłoka roota na `pve`):

```bash
pct exec 103 -- systemctl start claude-usage.service
```

Usługa widzi tylko konto domyślne. Inne konto ustawione przez `CLAUDE_CONFIG_DIR` pokazuje
[panel](#panel-www-hom-813), ale pauzy ono nie zmienia.

## Sprzątanie etykiet obszar (raz)

Etykiety `obszar:*` w GitHubie nic nie czytało, więc `pr-etykiety` od HOM-816 ich nie nadaje.
Stare usuwa jeden raz właściciel skryptem
[`cleanup_labels.py`](../../scripts/agent/merge_guard/cleanup_labels.py). Najpierw sama lista
(`--dry-run`, domyślny), potem usunięcie. Usunięcie zdejmuje etykietę ze wszystkich PR-ów i nie da
się go cofnąć. Etykiet grupy „Obszar” w Linearze skrypt nie dotyka.

Powłoka roota na `pve`, po scaleniu:

```bash
pct exec 103 -- su - claude -c 'git -C /home/claude/homelab/.claude/worktrees/main-ro fetch -q origin main && git -C /home/claude/homelab/.claude/worktrees/main-ro checkout -q --detach origin/main'
pct exec 103 -- su - claude -c 'PATH="$HOME/.local/bin:$PATH" python3 /home/claude/homelab/.claude/worktrees/main-ro/scripts/agent/merge_guard/cleanup_labels.py --dry-run'
pct exec 103 -- su - claude -c 'PATH="$HOME/.local/bin:$PATH" python3 /home/claude/homelab/.claude/worktrees/main-ro/scripts/agent/merge_guard/cleanup_labels.py --apply'
```

Wynik `--apply` kończy się linią `found N, deleted N, already gone 0, failed 0, still there 0`
i kodem 0. Kod 1: któraś etykieta została, 3: nie dało się odczytać listy. Gdy etykiety wrócą
(sesja na starej gałęzi uruchomiła starą wersję `pr-etykiety`), uruchom `--apply` jeszcze raz.

## Czego tryb cienia jeszcze nie widzi

* **Wdrożenie:** brak odczytu jego stanu; linie dziennika mają dopisek `source not read yet`.
  Ewaluację czyta od K4 (HOM-821) po PASS wymaganych recenzji, także w cieniu.
* **PR-y scalone:** lista obejmuje tylko otwarte, więc decyzji `DEPLOY` w cieniu nie ma
  (pokrywają je testy).
* **Historia prób:** `CI` i `run_checks` dają jeden wynik na SHA, a `pr-review` nie ustawia
  statusu błędu dla recenzji, więc drugie `nieznane` z rzędu praktycznie nie pojawi się w cieniu
  (pokrywają je testy). Tryb z zapisem potrzebuje własnego dziennika faktów.
* **Rundy:** z poprzednich SHA liczone są tylko `FAIL` recenzji (komentarze właściciela repo),
  nie `FAIL` z `CI` ani `run_checks`.
* **CI:** każdy nieudany przebieg „Sprawdzeń PR” na SHA to `FAIL`, także gdy `automerge` uznałby
  go za nadpisany (ocena krok po kroku).
* **Wykonane akcje:** w cieniu nic nie jest wykonywane, więc decyzja trwa, dopóki fakty się nie
  zmienią. Dziennik dostaje linię tylko przy zmianie.
* **run_checks:** wynik pochodzi z plików etapu 2 (`~/.local/state/homelab/etap2/<sha>.json`),
  które powstają, gdy `pr-review` uruchomi `etap2`. Wcześniej cień pokazuje `START run_checks`.

## Włączenie w CT 103 (po scaleniu, właściciel)

Powłoka roota na `pve`. Najpierw odśwież kod i **przeczytaj** plik, który zainstalujesz jako root
(leży w katalogu zapisywalnym dla agenta):

```bash
pct exec 103 -- su - claude -c 'git -C /home/claude/homelab/.claude/worktrees/main-ro fetch -q origin main && git -C /home/claude/homelab/.claude/worktrees/main-ro checkout -q --detach origin/main'
pct exec 103 -- cat /home/claude/homelab/.claude/worktrees/main-ro/deploy/merge-guard/merge-guard.service
```

Potem instalacja i start:

```bash
pct exec 103 -- install -m 0644 -o root -g root /home/claude/homelab/.claude/worktrees/main-ro/deploy/merge-guard/merge-guard.service /etc/systemd/system/merge-guard.service
pct exec 103 -- systemctl daemon-reload
pct exec 103 -- systemctl enable --now merge-guard.service
```

## Logi

```bash
pct exec 103 -- journalctl -u merge-guard.service -n 50 --no-pager
pct exec 103 -- journalctl -u merge-guard.service -f
pct exec 103 -- tail -n 20 /var/lib/merge-guard/decisions.jsonl
```

Poprawny start: linia `merge-guard: reports only the PRs of live classes; log …` (z raportem:
`merge-guard: reports the check and the checklist comment of every PR to GitHub; …`), potem
`merge-guard: Klasy A, B, C: SHADOW` (albo `Klasa C: LIVE · Klasy A, B: SHADOW`; linia wraca przy
każdej zmianie przełącznika), a po każdym przebiegu (co 5 min)
`merge-guard: tick: N open PRs (M live), …, 0 not read`. Token `gh` w CT 103 musi mieć odczyt
Pull requests, Actions i Commit statuses (dzisiejszy token agenta je ma). Linia dziennika JSONL to jedna decyzja dla
(PR, SHA, etap): `ts`, `pr`, `sha`, `stage`, `action`, `klasa`, `reason`, `keys`,
`burns_round`, `rounds`, `statuses`. Pauza limitu to jedna linia `HOLD_LIMIT` z `until`, powodem
i listą wstrzymanych PR-ów; nowa linia pojawia się, gdy dochodzi kolejny PR. `NO_DECISION`
oznacza, że czegoś nie dało się odczytać.

## Panel WWW (HOM-813)

Adres w sieci domowej: [http://192.168.51.15:8090](http://192.168.51.15:8090) (CT 103). Panel jest
**tylko do odczytu**: nie zapisuje plików, nie uruchamia procesów, nie woła GitHuba ani Lineara
i nie scala. Nie ma logowania, więc każdy w sieci domowej widzi tytuły otwartych PR-ów, decyzje,
zużycie limitu i ścieżkę `CLAUDE_CONFIG_DIR`. Nie wystawiaj portu poza dom.

| Ścieżka | Co zwraca |
|---|---|
| `GET /` | strona (ciemny motyw, bez zewnętrznych bibliotek), odświeża dane co 3 s |
| `GET /api/status` | JSON: `claude` (plan, stan, zużycie, reset, `queue` = pauza etapów Claude), `prs`, `decisions` (50 ostatnich), `snapshot`, `mode`, `next_tick`, `upcoming`, `timeline` (HOM-852) |

Na stronie od góry: tryb, konto (plan, oba okna z odliczaniem do resetu, stan etapów Claude),
najbliższe akcje, otwarte PR-y, scalenia i wdrożenia, oś zdarzeń i dziennik z filtrem po stanie. Każdy PR to tor przez etapy w kolejności silnika; etapy
równoległe (`CI` i `run_checks`, oba recenzenci) to dwa tory obok siebie, a tor zielenieje tam,
gdzie etap przeszedł. Na górze są PR-y czekające na właściciela, potem te do poprawki. PR-y
Renovate i szkice są zwinięte pod tabelą. Strona działa też na telefonie.

Skąd są dane:

| Część | Źródło | Jak świeża |
|---|---|---|
| Otwarte PR-y | `/var/lib/merge-guard/state.json`, migawka z ostatniego przebiegu `merge-guard` | co 5 min; po dwóch pominiętych przebiegach panel pisze „NIEAKTUALNY” |
| Decyzje i baner trybu | `/var/lib/merge-guard/decisions.jsonl` | linia przy każdej zmianie decyzji |
| Plan (`Pro`, `Max`, `unknown`) | `claudeAiOauth.subscriptionType` z pliku logowania, a gdy go tam brak: `oauthAccount.organizationType` z `.claude.json` | przy każdym żądaniu |
| Zużycie i reset | funkcja `fetch_usage` z [`claude-usage`](../claude-usage/README.md) (`api.anthropic.com`) | najwyżej raz na 60 s dla jednego logowania; od razu po przelogowaniu albo zmianie konta |

Odstęp 60 s chroni źródło limitów przed odpytywaniem co 3 s (zmiana: `MERGE_GUARD_UI_USAGE_TTL`,
co najmniej 10 s). Panel nie odświeża tokenu: gdy token wygaśnie, stan to `nieznane`, aż Claude
Code sam go odnowi. Token trafia tylko do `api.anthropic.com`; nie ma go w odpowiedziach ani logach.
`LIMIT` oznacza w pełni zużyte okno (5 h albo tygodniowe).

### Najbliższe akcje i oś zdarzeń (HOM-852)

Licznik pokazuje, za ile merge-guard zrobi następny przebieg: czas zapisu migawki plus odstęp
(`MERGE_GUARD_INTERVAL`, zwykle 5 min). Minutę po tym czasie bez nowej migawki licznik robi się
czerwony („Przebieg spóźniony”): usługa stoi, przebieg trwa długo albo lista PR-ów się nie
odczytała. Wtedy zapowiedzi mogą być nieaktualne.

Lista „Najbliższe akcje” ma jeden wpis na PR klasy LIVE (PR-y w trybie cienia nic tu nie mają):
numer, krótki SHA, klasa, co się stanie i kiedy. Wiersz migawki mówi, co merge-guard zrobił w
ostatnim przebiegu, a klucze w `/var/lib/merge-guard/executor.json` mówią, co już się wykonało.

| Wpis | Kiedy |
|---|---|
| Scalenie (K5) | klasa A/B, `success` wysłany, K5 włączone: merge-guard scala w następnym przebiegu |
| Sprawdzenie scalenia | `automerge` wystartował, merge-guard odczyta PR w następnym przebiegu |
| Ponowienie | scalenie albo etap dał `nieznane`: jedno ponowienie w następnym przebiegu |
| Stary automerge | K5 wyłączone: scala dotychczasowy `automerge`, bez terminu |
| Scala właściciel | klasa C po wszystkich bramkach, bez terminu |
| Start etapu / W toku | etap (`run_checks`, recenzje, ewaluacja) ruszy w następnym przebiegu albo już ruszył i czeka na wynik |
| Do właściciela | eskalacja: drugi `nieznane` albo wyczerpane rundy |
| Poprawka | PR wrócił do poprawki, czeka na nowy commit |
| Pauza limitu | etapy Claude czekają; czas to najpóźniej pierwszy przebieg po resecie limitu |
| Brama | wstrzymany na wejściu (`wip`, `hold`, `Depends-On`) |

Po scaleniu wpis znika, a „Oś zdarzeń” pokazuje `Scalenie merged`. Oś to 30 ostatnich akcji
wykonanych przez merge-guard (`executed: true` w dzienniku: starty, scalenia, wdrożenia, smoke,
wycofania, `api_transient`), niezależnie od 50 ostatnich decyzji.

Gdy `merge-guard.service` nie działa, plan i limit nadal się pokazują, a tabela i dziennik są
puste albo nieaktualne.

### Które konto pokazuje panel

Domyślnie to, na które jest zalogowany `~claude/.claude`. Inny katalog konta ustawisz w
`/etc/default/merge-guard`; panel czyta ten plik przy każdym żądaniu, więc zmiana
`CLAUDE_CONFIG_DIR` i przelogowanie nie wymagają restartu. Zmiana portu wymaga restartu.

```
CLAUDE_CONFIG_DIR=/home/claude/inny-katalog-konta
MERGE_GUARD_UI_PORT=8090
```

Dyspozytor czyta ten sam plik (`EnvironmentFile=-/etc/default/merge-guard`), więc plan w komentarzu
checklisty (`Pro`/`Max`) jest tym samym kontem co w panelu. Dyspozytor wstrzymuje etapy Claude według `/var/lib/claude-usage/usage.json`, czyli konta
domyślnego. Gdy panel pokazuje inne konto, linia „Etapy Claude” może opisywać pauzę z konta
domyślnego.

### Włączenie panelu w CT 103 (po scaleniu, właściciel)

Powłoka roota na `pve`. Najpierw odśwież kod i **przeczytaj** jednostkę:

```bash
pct exec 103 -- su - claude -c 'git -C /home/claude/homelab/.claude/worktrees/main-ro fetch -q origin main && git -C /home/claude/homelab/.claude/worktrees/main-ro checkout -q --detach origin/main'
pct exec 103 -- cat /home/claude/homelab/.claude/worktrees/main-ro/deploy/merge-guard/merge-guard-ui.service
```

Instalacja i start (plik `/etc/default/merge-guard` jest opcjonalny):

```bash
pct exec 103 -- install -m 0644 -o root -g root /home/claude/homelab/.claude/worktrees/main-ro/deploy/merge-guard/merge-guard-ui.service /etc/systemd/system/merge-guard-ui.service
pct exec 103 -- systemctl daemon-reload
pct exec 103 -- systemctl enable --now merge-guard-ui.service
```

Tabela PR-ów wymaga działającego `merge-guard.service` (instalacja wyżej). Sprawdzenie:

```bash
pct exec 103 -- systemctl is-active merge-guard.service merge-guard-ui.service
curl -s http://192.168.51.15:8090/api/status | head -c 600; echo
```

Logi: `pct exec 103 -- journalctl -u merge-guard-ui.service -n 50 --no-pager` (udane żądania
nie są logowane). Wyłączenie:

```bash
pct exec 103 -- systemctl disable --now merge-guard-ui.service
pct exec 103 -- rm /etc/systemd/system/merge-guard-ui.service
pct exec 103 -- systemctl daemon-reload
```

Ręczne uruchomienie z katalogu repo: `python3 -m scripts.agent.merge_guard.web`.

## Test działania

Stos `merge-guard` w `scripts/smoke/smoke.py` (kafelek „Testy działania”; na hoście po
`ssh pve-op deploy smoke`) ma dwa wiersze: `merge-guard.service` i `merge-guard-ui.service`.
Każdy pyta w CT 103 `systemctl is-active` o swoją jednostkę:

* ⏭️ dopóki w `/etc/systemd/system/` nie ma pliku jednostki (przed instalacją),
* ✅ gdy usługa jest `active`,
* ❌ gdy jest zainstalowana i nie działa. Dlatego wycofanie usuwa też plik jednostki.

```bash
pct exec 103 -- su - claude -c 'python3 -I /usr/local/lib/homelab-smoke/smoke.py merge-guard'
```

## Wyłączenie i wycofanie

```bash
pct exec 103 -- systemctl disable --now merge-guard.service
pct exec 103 -- rm /etc/systemd/system/merge-guard.service
pct exec 103 -- systemctl daemon-reload
```

Panel ma osobne wyłączenie (sekcja wyżej).

Nic poza dziennikiem i migawką w `/var/lib/merge-guard/` nie zostaje; `pr-review` nie zależy od tej
usługi.

## Reguły nowej usługi

* Kafelek Homepage: „merge-guard” (strona Agenci, grupa „Claude Code”), czyta `/api/status`.
  Do instalacji panelu pokazuje błąd połączenia.
* Kopia: dziennik i migawka leżą na dysku CT 103, który obejmuje nocny `vzdump`; panel nie ma danych.
* Aktualizacje: sam Python z systemu (`unattended-upgrades`), bez pakietów i obrazów. Kod
  pochodzi z `main` (worktree `main-ro`), obie usługi restartują się po jego zmianie.

## Testy

```bash
python3 scripts/agent/test_merge_guard.py
python3 scripts/agent/test_merge_guard_shadow.py
python3 scripts/agent/test_merge_guard_web.py
python3 scripts/agent/test_merge_guard_cleanup.py
python3 scripts/agent/test_merge_guard_github.py
python3 scripts/agent/test_merge_guard_executor.py
```
