# Recenzja PR przez Cezara i auto-merge

Każdy PR agenta recenzuje Cezar (CT 104). PR klasy A (niskie ryzyko) i klasy B (stosy aplikacji w CT 101) agent merguje sam, gdy CI i recenzja przejdą. Resztę dalej mergujesz Ty ([HOM-86](https://linear.app/pawel-linkshell-homelab/issue/HOM-86), [HOM-132](https://linear.app/pawel-linkshell-homelab/issue/HOM-132)).

## Przepływ

1. Agent otwiera PR i czeka na zielone CI (zasada HOM-84 w `CLAUDE.md`).
2. Agent uruchamia [`scripts/agent/pr-review`](https://github.com/pawellinkshell/homelab/blob/main/scripts/agent/pr-review) z numerem PR i treścią zadania z Lineara. Skrypt startuje w Cezarze workflow `pr-review` ([`.ai/cezar/workflows/pr-review.yaml`](https://github.com/pawellinkshell/homelab/blob/main/.ai/cezar/workflows/pr-review.yaml)) dla commita na czubku PR (head SHA).
3. Recenzent (osobny agent Claude w CT 104, bez prawa zmian) przechodzi na ten commit i buduje macierz PASS/FAIL:
   - wiersze A: „Kryteria akceptacji” z zadania,
   - wiersze R: zasady z `CLAUDE.md` (język, dokumentacja, sekrety, adresy IP, `.github/workflows/`, zakres, commity),
   - wiersze C: poprawność kodu, bezpieczeństwo, testy.
4. Krok `verdict` (polecenie, nie agent) sprawdza, że recenzja dotyczy tego samego commita, że recenzent nic nie zmienił i że ostatnia linia to `VERDICT: pass`.
5. `pr-review` wkleja wynik jako komentarz do PR. Agent wpisuje go też do zadania w Linearze.
6. FAIL: agent poprawia, wypycha i uruchamia recenzję od nowa. Najwyżej 2 rundy, potem pyta Ciebie.
7. PASS: agent uruchamia [`scripts/agent/automerge`](https://github.com/pawellinkshell/homelab/blob/main/scripts/agent/automerge).
   - Klasa A albo B: skrypt merguje (squash) i agent pisze komentarz w Linearze. Po klasie B agent wdraża stos.
   - Klasa C, plik spoza klas albo odmowa klasy B: skrypt odmawia i podaje powód. Agent zgłasza Ci PR gotowy do merge'u.

   Podział na klasy: [niżej](#klasy-pr).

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
| **A** — niskie ryzyko | `docs/**`, pliki `README.md`, `mkdocs.yml`, `scripts/**` poza klasą C | agent |
| **B** — stosy aplikacji w CT 101 | `deploy/<stos>/**` dla stosów z listy niżej, razem z plikami klasy A | agent, gdy nie trafi żadna odmowa |
| **C** — zabezpieczenia | lista niżej | Ty |
| poza klasami | reszta `deploy/` (nowy stos, `vaultwarden`), pliki w katalogu głównym repo | Ty |

### Klasa B

Stosy Docker Compose w CT 101: `beets`, `ezviz-proxy`, `filebrowser`, `firefly`, `homepage` (także konfiguracja panelu i `hoststats`), `immich`, `immich-power-tools`, `jellyfin`, `navidrome`, `paperless`, `poczta`. `vaultwarden` (sejf z hasłami) zostaje u Ciebie. Nowy stos trafia na listę dopiero w PR, który merge'ujesz Ty.

Klasa B odmawia, gdy PR:

- **usuwa albo przenosi plik** (usuwać i przenosić wolno tylko w `docs/`, tak jak w klasie A);
- **dodaje zmienną do `*.env.example`** (nowy sekret albo ustawienie, którego wartość wpisujesz do `.env`) albo dodaje sam plik `.env`. Zmiana komentarza, kolejności i przykładowej wartości przechodzi. Zmienna w komentarzu (`# NAZWA=`) to opis; liczy się jako nowa dopiero po odkomentowaniu;
- **wystawia port poza LAN**:
    - każda zmiana w `deploy/<stos>/ts-config/` (Tailscale Serve i Funnel),
    - nowy wpis `ports:` inny niż `192.168.51.x:port:port` albo `127.0.0.1:port:port` (np. `"8443:443"` słucha na wszystkich interfejsach),
    - nowa linia `network_mode`, zmienna `TS_*` albo `funnel` w pliku compose;
- **dodaje obraz bez przypiętej wersji** w `image:` (compose) albo w `Dockerfile` (`FROM`, `COPY --from=`, `RUN --mount=…,from=`): potrzebny tag z numerem wersji albo skrót `@sha256:…`. `latest`, tag bez cyfr, brak tagu i zmienna zamiast tagu nie przechodzą. Obraz `homelab/<nazwa>:local` (budowany z `Dockerfile` stosu) przechodzi;
- **dodaje linię compose, której skrypt nie umie ocenić**. Skrypt czyta plik linia po linii, więc nowa linia musi być prostym YAML-em: `klucz:`, `klucz: wartość` albo `- element`. Odmowa:
    - każdy inny kształt linii (np. sama wartość w następnej linii po `source:`), bloki tekstu `|` i `>`,
    - zapis w nawiasach klamrowych (`web: {image: x}`) i lista w nawiasach kwadratowych poza `command`, `entrypoint`, `test` i kilkoma podobnymi kluczami,
    - klucz w cudzysłowie albo po `?`, znak `\` obok cudzysłowu `"`, podwojony apostrof `''`, tekst po zamykającym cudzysłowie, niezamknięty cudzysłów, lista w liście, kotwice i aliasy (`&`, `*`, `<<`), znaczniki `!`, nietypowe białe znaki,
    - `..` w ścieżce, `name:` (nazwa projektu albo zasobu), `include`, `extends`, `dockerfile`, budowanie obrazu z adresu sieciowego;
- **dodaje `Dockerfile` z heredokiem (`<<`), dyrektywą `# escape=` albo `ONBUILD`**: zmieniają sposób czytania reszty pliku;
- **ma w pliku compose, `Dockerfile` albo `.env.example` znak sterujący lub BOM** (np. `\f`, `\v`, samotne `\r`): Python dzieli przy nich linie inaczej niż Docker, więc plik jest odrzucany w całości; końce linii CRLF są w porządku;
- **daje kontenerowi większy dostęp do hosta** (dodane po recenzji, poza kryteriami HOM-132):
    - `privileged`, `cap_add`, `devices`, `device_cgroup_rules`, `gpus`, `group_add`, `pid`, `ipc`, `uts`, `userns_mode`, `cgroup*`, `runtime`, `sysctls`, `volumes_from`,
    - gniazdo Dockera (`docker.sock`), profil `unconfined`, `no-new-privileges:false`,
    - `driver`, `driver_opts`, `device`, `external` przy wolumenie albo sieci, `use_api_socket`, `entitlements`, `provider`,
    - ścieżka hosta spoza `/mnt/crucial/<katalog>/…` (cały dysk `/mnt/crucial` też odmawia), `/opt/<ten sam stos>/…` i `/etc/localtime` jako montowanie, `secrets`/`configs`, `env_file` albo katalog budowania. Ścieżka ze zmienną (`${X}`) liczy się jako „spoza”.

Skrypt porównuje plik compose, `Dockerfile` i `*.env.example` z bazy PR i z czubka PR (API GitHuba). Plik compose to `compose*.yml` albo dowolny plik YAML/JSON stosu z kluczem `services:`. Skrypt ocenia tylko to, co PR dodaje, i liczy linie osobno dla każdej usługi: stary wpis, którego PR nie rusza, nie blokuje, ale kopia starej linii albo jej przeniesienie do innej usługi liczy się jako nowa linia. Gdy pliku nie da się pobrać, odmawia.

Czego skrypt nie wykryje: tunelu uruchomionego z przypiętego obrazu (np. `cloudflared` z `command: tunnel …`) ani szkodliwej zmiany w skrypcie albo konfiguracji aplikacji. Tu strażnikiem jest recenzja Cezara. Parser liniowy jest celowo ostrożny: gdy czegoś nie rozumie, odmawia i PR trafia do Ciebie.

Merge to nie wdrożenie. Po merge'u klasy B skrypt wypisuje zmienione stosy, a agent wdraża te z manifestem (`ssh pve-op app-deploy <stos>`, [opis](pve-op.md#stosy-dockera-w-ct-101-app-deploy)) i sprawdza wynik. Stosy bez manifestu (`immich`, `immich-power-tools`, `beets`, `filebrowser`, `firefly`) wdrażasz jak dotąd.

### Klasa C

Zawsze Ty, nawet gdy plik pasuje do klasy A albo B:

- `CLAUDE.md` i `CLAUDE.local.md` w dowolnym katalogu, `.claude/**` w dowolnym katalogu, `.ai/**`, `.github/**`,
- `scripts/agent/**`, `scripts/checks/**`, `scripts/jev/**`,
- `deploy/pve-op/**`, `deploy/claude-gate/**`, `deploy/claude-code/**`, `deploy/cezar/**`,
- komponenty, które `pve-op deploy` instaluje jako root: `deploy/nightly-backup/**`, `deploy/glances/**`, `deploy/update-report/**`, `deploy/vzdump-check/**`, `deploy/unattended-upgrades/**`, `deploy/claude-usage/**`,
- konfiguracja Renovate, `.gitmodules`.

Tę samą listę ma [`.github/CODEOWNERS`](https://github.com/pawellinkshell/homelab/blob/main/.github/CODEOWNERS); test pilnuje, żeby obie się zgadzały. GitHub Free nie egzekwuje `CODEOWNERS` w prywatnym repo, więc plik jest opisem zasady i zacznie działać, gdy repo dostanie ochronę gałęzi.

Listy są w kodzie `automerge`, który leży w `scripts/agent/` (klasa C). Agent nie poszerzy więc żadnej klasy sam.

## Warunki merge'u

`automerge` merguje tylko wtedy, gdy wszystko jest spełnione. W każdym innym przypadku odmawia i wypisuje powody:

- wyłącznik nie jest włączony,
- PR jest otwarty, nie jest draftem i ma w opisie `Closes HOM-xx`,
- wszystkie przebiegi GitHub Actions dla head SHA skończyły się na zielono,
- najnowszy przebieg Cezara `pr-review` dla tego PR i tego samego SHA skończył się, a krok `verdict` przeszedł (sprawdzane w API Cezara, nie w komentarzach PR),
- każdy plik jest klasy A albo B i nie trafia żadna odmowa klasy B.

Merge jest przypięty do sprawdzonego commita (`gh pr merge --squash --match-head-commit`). Gdy ktoś wypchnie coś po sprawdzeniu, GitHub odrzuci merge.

Repo jest prywatne, a GitHub Free nie ma dla niego ochrony gałęzi. Strażnikiem jest więc skrypt i zasada w `CLAUDE.md`, nie GitHub.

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

`python3 scripts/agent/test_automerge.py` (udawane `gh` i `cezar-api`, nic nie merguje): każda klasa, każda odmowa klasy B, zgodność listy klasy C z `CODEOWNERS` i z manifestami w `deploy/`. `run_checks.py` uruchamia testy z `scripts/agent/` przy każdej zmianie w tym katalogu.
