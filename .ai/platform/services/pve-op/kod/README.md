# pve-op — zamknięta lista operacji root na `pve` (HOM-82)

Opis, warstwy ochrony i model zagrożeń: [niżej](#pve-op-operacje-root-dla-agentów).

| Plik | Cel na `pve` | Uwagi |
|---|---|---|
| `pve-op` | `/usr/local/sbin/pve-op` (`root:root 755`) | Python 3.11+ (`tomllib`), tylko biblioteka standardowa |
| `policy.toml` | `/etc/pve-op/policy.toml` (`root:root 644`) | Lista dozwolonych; zmiana tylko przez PR |
| `jednorazowe.json` | — (czytany z `origin/main`) | Kroki jednorazowe `copy`/`remove` dla `one-off` (HOM-2249); klasa C, zmiana tylko przez PR właściciela |
| — | `/var/lib/pve-op/one-off/<nazwa>.json` | Zapis wykonanego kroku jednorazowego; po wycofaniu `<nazwa>.rolled-back.json` |
| — | `/etc/pve-op/mode` | `shadow` (domyślnie) albo `enforce`; od 2026-11-11 `enforce` |
| — | `/var/log/pve-op.jsonl`, `/var/lib/pve-op/state.json`, `/var/lib/pve-op/built.json`, `/var/lib/pve-op/wiring.json` | Log, licznik dzienny, commit ostatniej udanej przebudowy obrazu na stos i usługę (HOM-1364) oraz w `wiring.json` pliki spięcia zapisane przez `app-deploy` (HOM-2149) i ostatnio wdrożony commit stosu (HOM-2180) |
| — | `/var/lib/pve-op-status/summary.json` (katalog `0755`, plik `0644`) | Podsumowanie dla kafelka pve-op (czyta `claude-gate`); `/var/lib/pve-op` zostaje `0700` ([HOM-176](https://linear.app/pawel-linkshell-homelab/issue/HOM-176)) |
| — | `/etc/pve-op/deploy_key`, `/etc/pve-op/github_known_hosts` | Klucz wdrożeniowy GitHuba tylko do odczytu i klucz hosta `github.com` (dla `deploy`) |
| — | `/var/lib/pve-op/repo.git`, `/var/lib/pve-op/backup/` | Lustro `main` i poprzednie wersje plików po `deploy` i `self-update` (`backup/pve-op/`) |
| `test_pve_op.py` | — (tylko w repo) | `python3 .ai/platform/services/pve-op/kod/test_pve_op.py` (też w `run_checks.py`); czekanie na blokadę sprawdza kolejność zdarzeń, nie czas (HOM-1323); polecenia, które w teście mają się nie udać, są w `self.failing`, nie w `self.fail` (to metoda `unittest`, HOM-1215) |
| `manifest.json` stosów i komponentów (`.ai/**/kod/` albo `deploy/*/`) | — (czytane z `origin/main`) | Manifesty `deploy` i `app-deploy` (z kluczem `"ct"`); sprawdza je `.ai/platform/engine/checks/kod/check_manifests.py` |

## Użycie

```bash
# z CT 103 (konto claude) albo CT 104 (konto dev)
ssh pve-op help
ssh pve-op status 104 caddy.service
ssh pve-op logs 104 caddy.service --since 2h --lines 50
ssh pve-op restart 104 caddy.service
ssh pve-op snapshot 104 przed-aktualizacja
ssh pve-op recent 20
ssh pve-op deploy-diff orca        # co różni CT 104 od origin/main
ssh pve-op deploy orca             # instalacja według .ai/platform/engine/orca/kod/manifest.json
ssh pve-op can-i app-deploy homepage   # pas i powód, bez wykonania (HOM-130)
ssh pve-op diag 101 docker          # odczyt: config, disk, storage, snapshots, docker, sums
ssh pve-op app-diff homepage        # co różni /opt/homepage w CT stosu (manifest "ct") od origin/main
ssh pve-op drift                    # wszystkie komponenty i stosy naraz, z datą najstarszej niewdrożonej zmiany (HOM-313), plus pliki claude-gate na pve (HOM-420; źródła w `.ai/platform/engine/{claude-gate,jev}/kod/`); pliki w CT czytane zbiorczo, 3 wywołania na CT (HOM-637)
ssh pve-op app-deploy homepage      # pliki stosu + docker compose up -d + stan kontenerów
ssh pve-op app-deploy homepage 2ec96e54   # z tego commita historii main, nie z najnowszego (także app-diff, HOM-1624)
ssh pve-op app-rollback homepage    # wycofanie ostatniego app-deploy (do 24 h, HOM-174)
ssh pve-op app-orphans homepage     # kontenery stosu, których usługi nie ma już w plikach compose (HOM-2146)
ssh pve-op app-remove-orphan homepage stara   # usuwa kontener takiej usługi; wolumeny i pliki zostają
ssh pve-op deploy-rollback bramka   # wycofanie ostatniego deploy komponentu (do 24 h, HOM-581; zwykle przez wdroz.py)
ssh pve-op one-off-diff hom-2209-power-tools      # co ruszy krok z jednorazowe.json: ścieżki, właściciel, tryb, rozmiar (HOM-2249)
ssh pve-op one-off hom-2209-power-tools           # wykonuje ten krok, raz
ssh pve-op one-off-rollback hom-2209-power-tools  # cofa go
ssh pve-op mkdir-app 101 firefly    # nowy pusty /opt/firefly (UID 1000); także CT 109 (HOM-359)
ssh pve-op asus-poweroff            # tylko gdy nie ma backupu ani zadania PBS
ssh pve-op ha-zdania                # pliki zdań głosowych glos z origin/main do HA (VM 100), potem restart HA (HOM-617)
ssh pve-op gate-decisions --since 2026-12-11T00:00:00Z   # decyzje claude-gate bez poleceń, dla Langfuse (HOM-1434)
ssh pve-op kernel-errors --since 2027-01-02T00:55:00Z   # błędy jądra i NVMe na pve od podanej chwili (HOM-2247)
ssh pve-op self-update-diff         # czy pve-op i policy.toml różnią się od origin/main
ssh pve-op self-update              # instalacja obu z origin/main: testy, kopia, powrót przy błędzie
```

Plik w manifeście stosu może mieć `"build": ["<usługa>"]` (HOM-417): gdy `app-deploy` go zmienia, najpierw uruchamia `docker compose build --pull <usługa>` (limit 900 s), potem `up -d`, które odtwarza kontener z nowym obrazem; `app-rollback` buduje go z przywróconych plików. Udaną przebudowę (build, `up -d` i test stanu) `pve-op` zapisuje w `built.json`, a `drift json` pokazuje ją w wierszu stosu jako `built: {usługa: commit}`; `app-rollback` ten zapis usuwa. `pr-etykiety` jeszcze tego pola nie czyta; czytnik to [HOM-1400](https://linear.app/pawel-linkshell-homelab/issue/HOM-1400). Tak działają obrazy lokalne `terminy` (paperless), `zbieracz` (zdrowie), `beets` i `essentia` (beets). Gdy kontekst budowania to katalog stosu z danymi, obok `Dockerfile` leży `Dockerfile.dockerignore` (BuildKit), żeby `build` nie wysyłał danych do Dockera (zdrowie, beets).

`deploy` wymaga jednorazowej konfiguracji (klucz wdrożeniowy, lustro repo): [opis](#wdrożenie-z-repo-deploy).

## pve-op: operacje root dla agentów

> **Stan:** wdrożone na `pve` 2026-11-08 ([HOM-82](https://linear.app/pawel-linkshell-homelab/issue/HOM-82)), od 2026-11-11 w trybie **enforce**: zmiany z zamkniętej listy wykonują się naprawdę ([HOM-90](https://linear.app/pawel-linkshell-homelab/issue/HOM-90)). Wcześniej 3 dni trybu cienia: 10 zmian ocenionych poprawnie, 14 słusznych odmów. Operacja `deploy` (instalacja plików z repo według manifestu) jest w kodzie od PR 2; działa po jednorazowej konfiguracji lustra repo na `pve` ([niżej](#wdrożenie-z-repo-deploy)). Etap 2 planu HOM-126 ([HOM-130](https://linear.app/pawel-linkshell-homelab/issue/HOM-130)) dodaje `diag`, `app-diff`/`app-deploy` (stosy Dockera w CT 101), `mkdir-app`, `asus-poweroff` i `can-i`; działają po instalacji nowej wersji `pve-op` na `pve` przez właściciela.

`pve-op` to program na hoście `pve`, który wykonuje jako root **tylko operacje z zamkniętej listy**. Agent (CT 103 albo CT 104) łączy się osobnym kluczem SSH z wymuszonym poleceniem. Nie dostaje powłoki, więc nie przechodzi przez [claude-gate](../../../engine/claude-gate/kod) ani przez klikanie „zezwól”. Dowolny root (poziom 3) zostaje jak dziś: przełącznik na Homepage i zatwierdzanie każdego polecenia.

### Warstwy ochrony

1. **Znaki.** Każdy argument pasuje do `[A-Za-z0-9][A-Za-z0-9._@:-]*` (tylko ASCII, jedna spacja między argumentami). Wyjątki: dokładnie `--since` i `--lines`. Średnik, `$( )`, cudzysłowy, `|`, ukośnik, znaki spoza ASCII i nowa linia kończą się odmową, zanim cokolwiek zostanie sprawdzone dalej.
2. **Bez powłoki.** Polecenia są listami argumentów (`subprocess` bez `shell=True`), z pustym środowiskiem (`PATH`, `LANG`). Python startuje z `-I`, więc zmienne `PYTHON*` i katalog roboczy nie mają wpływu.
3. **Lista dozwolonych** (`/etc/pve-op/policy.toml`, z repo): które cele, które usługi i jakie operacje.
4. **Lista zakazanych** (w kodzie, polityka jej nie zmienia), sprawdzana po dopasowaniu listy dozwolonych:
    - okno backupu **01:55–04:47**: żadna operacja, także odczyt;
    - `asus-poweroff` już od **01:00** (start budzenia ASUS-a, [HOM-1487](https://linear.app/pawel-linkshell-homelab/issue/HOM-1487)) do 04:47;
    - CT 101 (aplikacje), CT 109 `krytyczne` (panel, logowanie, sejf; [HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)) i CT 102 (DNS całej sieci): zmiany tylko w nocy **23:00–06:00**. Wyjątki: snapshot, `app-deploy` i `app-remove-orphan` jednego stosu oraz `mkdir-app` ([dlaczego](#stosy-dockera-w-ct-101-app-deploy));
    - usługi chronione nigdy nie są uruchamiane ani restartowane: `claude-gate`, `pve-op`, `claude-rc` (sesja agenta), `ssh`/`sshd`, sieć, klaster i proxy PVE, `pve-firewall`, `lxc`, PBS;
    - VM (Home Assistant): tylko snapshot i odczyt (`diag 100 config`, `diag 100 snapshots`);
    - `pct`/`qm` tylko `exec` i `snapshot`, a w `diag` także `config` i `listsnapshot` (nigdy `destroy`, `rollback`, `delsnapshot`, `stop`, `set`);
    - żaden argument nie zawiera `..` ani nie zaczyna się od `/`. Wyjątek: ścieżki, które buduje sam kod (`/opt/<nazwa>` w `mkdir-app` po sprawdzeniu nazwy, klucz wyłączania ASUS-a).
5. **Tryb, limit, blokada.** Tryb cienia jest domyślny. Limit zmian na dzień (100, od 2026-11-24; wcześniej 40, a do 2026-11-13 20). Jedna operacja zmieniająca naraz: kolejna zmiana czeka na blokadę `/run/pve-op.lock` do 90 s, a potem odmawia i podaje, co ją trzyma i od kiedy (HOM-641). Odczyty z gitem (`*-diff`, `drift`, `can-i` komponentu lub stosu) tej blokady nie biorą, więc nie czekają na trwające wdrożenie; czekają (też do 90 s) tylko na cudze pobieranie `origin/main` do lustra, które chroni krótka blokada `/run/pve-op-git.lock` (HOM-1124). Samo pobieranie ma 3 próby po najwyżej 20 s co 10 s, także gdy `git fetch` zawiśnie, więc trwa najwyżej 80 s; po ostatniej próbie wynik to kod 124 albo błąd gita (HOM-687). Warunki wstępne (np. `pbs-idle`: żadnego działającego backupu).
6. **Dostęp.** Klucz tylko z `192.168.51.15`, `.16` i z laptopa właściciela `.28` (`from=`, `restrict` i lista `SSH_CALLERS` w kodzie; laptop: [HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)), konto `pve-agent` bez hasła, `sudo` tylko na `/usr/local/sbin/pve-op --ssh` (z nazwą wywołującego albo bez).
7. **Zakres wywołującego.** Nazwa klucza powiązana w polityce ze stosami, komponentami i gośćmi ([niżej](#izolacja-wywołujących-hom-2011)). Od 2026-12-30 w trybie `enforce`: zmiana poza zakresem dostaje odmowę (kod 3).

### Izolacja wywołujących (HOM-2011)

Bez niej każdy z trzech kluczy może wdrożyć każdy stos z listy. Nazwa wywołującego pochodzi wyłącznie z `--caller <nazwa>` w wymuszonym poleceniu klucza (`authorized_keys` na `pve`), nigdy z treści żądania ani ze zmiennych klienta. Sekcja `[callers.<nazwa>]` w `policy.toml` mówi, co wolno jej zmieniać:

| Klucz w polityce | Operacje |
|---|---|
| `stacks` | `app-deploy`, `app-rollback`, `app-remove-orphan` |
| `components` | `deploy`, `deploy-rollback` |
| `targets` | `run-unit`, `restart`, `mkdir-app` (`pve` albo numer gościa) |
| `ops` | pozostałe zmiany, po nazwie (`self-update`, `ha-zdania`, `asus-poweroff`, `one-off`, `one-off-rollback`) |
| `whole_ct` | `snapshot`, `apt-upgrade`: działają na całym gościu, czyli na wszystkich jego stosach |

`"*"` oznacza wszystko, na co i tak pozwala reszta polityki; brak listy = nic. Zakres tylko zawęża, żadnej wcześniejszej odmowy nie znosi. Odczyty są otwarte dla każdego klucza, a wywołania lokalne (root na `pve`) nie są sprawdzane.

Tryb ustawia `[isolation] mode` (osobny od `/etc/pve-op/mode`); w repo od 2026-12-30 `enforce` (tydzień próbny bez niespodzianek, HOM-2011 A4), na `pve` od `self-update` po scaleniu:

- `trial` (domyślny, także gdy sekcji nie ma): operacja idzie jak dotąd, a jej wpis w logu dostaje `would_deny` z powodem;
- `enforce`: odmowa (kod 3) z nazwą wywołującego w logu, bez zużycia limitu dziennego. Każda inna wartość niż `trial` też włącza egzekwowanie, więc literówka nie wyłącza ochrony.

Wywołujący: `platform` (agent platformy: CT 103, CT 104, laptop) i `renowacja` (nocne wdrożenia; wszystkie stosy i komponenty). `renowacja` używa dziś tego samego klucza co sesje w CT 103, więc do czasu osobnego klucza dzieli z nimi nazwę `platform`.

Nazwy w kluczach dopisuje właściciel. Klucz bez nazwy ma w logu `client: null`, a każda jego zmiana także `would_deny` („no valid caller name”). Wszystkie trzy klucze (CT 103, CT 104, laptop) mają nazwę `platform` od 2026-12-23 17:40, więc tydzień próbny trwa do 2026-12-30 17:40; wcześniejsze wpisy `client: null` się nie liczą.

Operacje na całym gościu (`snapshot`, `apt-upgrade`) wolno robić tylko `platform`, na każdym gościu, na który pozwala reszta polityki (decyzja właściciela z 2026-12-23, wariant A). `renowacja` ma `whole_ct = []`. Nowy wywołujący bez `whole_ct` loguje w trybie próbnym „not decided”, a test nie przepuści polityki z `enforce`, dopóki każdy wywołujący nie ma tej listy.

Włączenie `enforce`: najpierw tydzień logów bez niespodzianek, wypisany w zgłoszeniu, potem PR zmieniający `policy.toml` i `self-update` (zrobione: HOM-2011, powtórka A3 po instalacji w [HOM-2140](https://linear.app/pawel-linkshell-homelab/issue/HOM-2140)). Test `test_repo_policy_enforces_only_when_whole_ct_is_decided` wymaga teraz `enforce`, więc powrót do `trial` to świadomy PR zmieniający też test. Lokalna zmiana pliku na `pve` zniknie przy następnym `self-update`. Z `enforce` i kluczem bez nazwy nie przejdzie żadna zmiana po SSH, także `self-update`.

#### Sprawdzenie po instalacji

Oba kroki są do zrobienia dopiero po `self-update` u właściciela (HOM-2011, A3 i A4).

**Pełna doba (A3).** Dzień po pierwszej pełnej dobie od instalacji, a potem tak samo po włączeniu `enforce`:

```bash
# pve (root): decyzje z całego wczorajszego dnia, potem treść odmów
D=$(date -d yesterday +%F)
zgrep -h "^{\"ts\": \"$D" /var/log/pve-op.jsonl* | grep -o '"decision": "[a-z]*"' | sort | uniq -c
zgrep -h "^{\"ts\": \"$D" /var/log/pve-op.jsonl* | grep '"decision": "denied"'
```

Zaliczone, gdy pierwsze polecenie pokazuje `executed` (nocne zadania w ogóle wołały `pve-op`), a wśród odmów nie ma żadnego żądania `renowacja` ani nocnego zadania. Odmowy innych wywołań, np. literówka w sesji agenta, nie liczą się; powód jest w `msg`.

**Tydzień trybu próbnego (A4).** Od 2026-12-30 17:40, siedem dni od nazwania wszystkich kluczy; wynik trafia do zgłoszenia (`ssh pve-op recent 999` nie wystarczy, bo sięga niecałej doby):

```bash
# pve (root): najstarszy wpis (czy log sięga tygodnia), potem wywołania, które egzekwowanie by odrzuciło
zgrep -h '^{"ts"' /var/log/pve-op.jsonl* | cut -c9-33 | sort | head -n 1
zgrep -h would_deny /var/log/pve-op.jsonl*
```

Wycofanie (root na `pve`): poprzednie `policy.toml` z obiektu git (jak w [Instalacji](#instalacja-wykonana-2026-11-08-tryb-cienia)); nazwy w `authorized_keys` i sudoers mogą zostać, bo starszy `pve-op` je pomija.

### Operacje i model zagrożeń

| Operacja | Poziom | Co może pójść źle | Czy da się cofnąć | Warunki wstępne i limity |
|---|---|---|---|---|
| `help`, `recent [N]` | 0 | Ujawnienie listy operacji i logu `pve-op` (log nie zawiera wyjścia poleceń) | — | Brak; działa też w oknie backupu |
| `can-i <op> <arg…>` | 0 | Nic: te same sprawdzenia co prawdziwe wywołanie (także manifest z `origin/main`), wypisuje pas i powód, **niczego nie wykonuje** | — | Nie liczy się do limitu, nie trafia na kafelek; w logu jako `checked` |
| `diag <cel> config\|disk\|storage\|snapshots\|docker\|sums` | 0 | Ujawnienie konfiguracji gościa, zajętości dysków, listy kontenerów i sum plików. **Bez sekretów:** z `config` kod usuwa opis, komentarze, `args` (VM), `lxc.environment` oraz klucze z `pass`, `secret`, `token`, `key`, `cookie`, `cred` w nazwie; `docker` pokazuje tylko nazwę, obraz i stan; `sums` tylko skróty SHA-256 | — | `config`, `snapshots`: CT i VM; `disk`: `pve` i CT; `storage`: `pve`; `docker`: CT 101 i 109; `sums`: `pve` i CT; poza oknem backupu |
| `status <cel> <usługa>` | 0 | Ujawnienie stanu usługi | — | Usługa z listy odczytu celu; poza oknem backupu |
| `logs <cel> <usługa> [--since 30m, 2h, 1d] [--lines N]` | 0 | Dziennik usługi może zawierać dane wrażliwe (np. adresy, nazwy plików); agent je zobaczy | — | Usługi z listy odczytu (bez usług z sekretami w logach); maks. 500 linii; poza oknem backupu |
| `run-unit <cel> <usługa>` | 1 | Jednorazowa usługa zrobi to, co zawsze robi: `update-report` wyśle raport, `homelab-repo-sync` pobierze `main`, `homelab-npm-update` zaktualizuje CLI agentów, `kopia-poza-domem-narzedzia` zainstaluje albo zaktualizuje restic i rclone (HOM-251), `straznik-lacza-usb-wroc` przywróci kartę USB do `bond0` po wyłączeniu przez strażnika łącza (HOM-649; obserwuje łącze ok. 5 min i przez ten czas trzyma blokadę `pve-op`, inne operacje zmieniające po 90 s dostają odmowę) | Zwykle nie trzeba; skutki jak przy uruchomieniu z timera | Tylko usługi z `run_units`; limit dzienny |
| `restart <cel> <usługa>` | 1 | Przerwa w usłudze na kilka sekund; usługa może nie wstać (zły plik konfiguracji) | Tak, kolejny restart albo poziom 3. Diagnoza: `status`, `logs` | Tylko `restart_units`; AdGuard tylko w nocy; limit dzienny |
| `snapshot <gość> <nazwa>` | 1 | Zajęcie miejsca na `local-lvm`; snapshot CT z punktem montowania poza magazynem PVE się nie uda (błąd, bez zmian) | Tak, usunięcie snapshotu (poziom 3, właściciel). `pve-op` nie usuwa i nie przywraca snapshotów | Nazwa dostaje prefiks `pveop-`; limit dzienny |
| `deploy-diff <komponent>` | 0 | Pobranie `main` z GitHuba do lustra na `pve`; agent widzi, które pliki różnią się od repo (bez treści) | — | Komponent z listy `[deploy]`; poza oknem backupu; nie liczy się do limitu |
| `deploy <komponent>` | 2 | Plik z repo (po merge'u) psuje usługę; plik usługi systemd albo skrypt działa jako root, więc **zatwierdzeniem jest merge PR**. Restart usług z manifestu = krótka przerwa | Tak: poprzednie wersje plików w `/var/lib/pve-op/backup/<komponent>/`; `deploy-rollback` cofa ostatnie wdrożenie ([HOM-581](https://linear.app/pawel-linkshell-homelab/issue/HOM-581)) | Pliki tylko z `origin/main` (obiekt git), tylko do katalogów z listy w kodzie, lista zakazanych w kodzie, CT 101 i 102 tylko w nocy, warunki wstępne restartu (z `[preconditions]` polityki; nieznany warunek odmawia), limit dzienny |
| `deploy-rollback <komponent>` | 2 | Przywraca pliki sprzed ostatniego `deploy` komponentu, usuwa dodane (ich nowe jednostki najpierw `disable --now`), `daemon-reload`, te same restarty co wdrożenie, `is-active`. Krótka przerwa jak przy `deploy` | Tak: `deploy` tych samych plików | Tylko najnowsze wdrożenie z rekordem `files.json` (od HOM-581), do 24 h, pliki niezmienione od wdrożenia (sha256), raz na wdrożenie; cele z rekordu sprawdzone jak w `deploy` (CT 101, 102, 109 tylko w nocy) ([szczegóły](#wycofanie-deploy-rollback)) |
| `app-diff <stos>` | 0 | Pobranie `main`; agent widzi, które pliki stosu różnią się od repo (bez treści) | — | Stos z listy `[apps]`; poza oknem backupu |
| `drift [json]` | 0 | Pobranie `main`; jedno wywołanie porównuje wszystkie komponenty `[deploy]` i stosy `[apps]` z hostami: które się różnią i data najstarszej niewdrożonej zmiany (bez treści plików), a z nazwy pliki, które wypadły ze stosu (usunięte ze spięcia albo wykreślone z manifestu), a nadal leżą na hoście (HOM-2149, HOM-2180); `json` daje wynik dla kontroli dobowej ([HOM-313](https://linear.app/pawel-linkshell-homelab/issue/HOM-313)) | — | Poza oknem backupu; nie liczy się do limitu; błąd jednego komponentu nie przerywa reszty |
| `app-deploy <stos>` | 1 | Plik z repo psuje stos (zły `docker-compose.yml`, zła konfiguracja). Przerwa tylko w tym stosie: `up -d` odtwarza zmienione kontenery, `restart` usług z manifestu | Tak: przy błędzie `docker compose config` kod sam przywraca poprzednie pliki; poprzednie wersje w `/var/lib/pve-op/backup/app-<stos>/` | Pliki tylko z `origin/main` według manifestu, nigdy `.env`, sekrety ani katalogi danych (lista w kodzie), właściciel 1000, także w dzień, limit dzienny ([szczegóły](#stosy-dockera-w-ct-101-app-deploy)) |
| `app-rollback <stos>` | 1 | Przywraca pliki sprzed ostatniego `app-deploy` stosu, potem `up -d`. Przerwa tylko w tym stosie | Tak: `app-deploy` tych samych plików | Tylko najnowsze wdrożenie, do 24 h, tylko pliki niezmienione od wdrożenia (sha256), raz na wdrożenie; także w dzień ([szczegóły](#wycofanie-app-rollback)) |
| `app-orphans <stos>` | 0 | Pobranie `main`, odczyt nazw usług z plików compose stosu i listy jego kontenerów; agent widzi nazwę usługi, stan i skrót ID, nigdy treść konfiguracji | — | Stos z listy `[apps]`; poza oknem backupu; nie liczy się do limitu |
| `app-remove-orphan <stos> <usługa>` | 1 | Zatrzymuje i usuwa kontenery jednej usługi, której nie ma już w plikach compose stosu. Dane zapisane tylko w warstwie kontenera przepadają | Nie dla kontenera; wolumeny, obraz i pliki zostają, a usługa wraca przez revert PR i `app-deploy` | Tylko projekt i katalog tego stosu; odmowa, gdy usługa jest w compose albo gdy compose lub listy kontenerów nie da się odczytać; bez `-v` i `-f`; `[callers] stacks`; limit dzienny; także w dzień ([szczegóły](#kontenery-usuniętych-usług-app-remove-orphan)) |
| `one-off-diff <nazwa>` | 0 | Ujawnienie ścieżek, właściciela, trybu i rozmiaru plików z kroku oraz tego, czy plik jest taki sam jak wskazany drugi; nigdy treści | — | Nazwa z `jednorazowe.json` na `origin/main`; poza oknem backupu; nie liczy się do limitu |
| `one-off <nazwa>` | 2 | Zły wpis na liście przenosi pliki, których stos jeszcze używa; **zatwierdzeniem jest merge PR** z wpisem (klasa C, scala tylko właściciel) | Tak: `one-off-rollback`; `remove` tylko przenosi pliki, `copy` niczego nie nadpisuje | Jeden krok z listy, raz; ścieżki tylko pod `/opt/<stos>/` ([szczegóły](#kroki-jednorazowe-one-off)); CT 101 i 109 tylko w nocy; `[callers] ops`; limit dzienny |
| `one-off-rollback <nazwa>` | 2 | Pliki wracają na miejsce albo kopia z niego znika | Tak: `one-off` jeszcze raz | Tylko krok z zapisem wykonania; nie nadpisuje pliku, który pojawił się w starym miejscu; CT 101 i 109 tylko w nocy; limit dzienny |
| `mkdir-app 101\|109 <nazwa>` | 1 | Pusty katalog `/opt/<nazwa>` (właściciel 1000) | Tak, właściciel usuwa pusty katalog | Tylko CT 101 i CT 109, tylko nowy katalog (`mkdir` bez `-p` kończy się błędem, gdy istnieje); limit dzienny |
| `asus-poweroff` | 1 | ASUS się wyłącza; PBS i węzeł `pbs` niedostępne do następnego WoL | Tak, WoL (timer `wake-pbs-for-backup` co noc albo właściciel) | Tylko gdy nie działa usługa nocnego backupu, `vzdump` na `pve` ani zadanie PBS ([szczegóły](#asus-asus-poweroff)); poza oknem backupu; limit dzienny |
| `ha-zdania` | 2 | HA w VM 100 uruchamia się ponownie (ok. 1 min bez Assist i automatyzacji); zły plik zdań psuje Assist | Tak: poprzednia treść obu plików w `/var/lib/pve-op/backup/ha-zdania/`; zwykle revert PR i ponowne `ha-zdania` | Tylko dwa pliki z listy w kodzie, tylko z `origin/main`, sprawdzenie sha256 przed i po zapisie; bez zmian nic nie robi; `[ha_zdania] allowed`; poza oknem backupu; limit dzienny ([szczegóły](#pliki-zdań-ha-ha-zdania)) |
| `gate-decisions --since <czas UTC>Z` | 0 | Odczyt logu decyzji `claude-gate` (`/var/lib/claude-gate/decisions.jsonl` i `.1`) od podanej chwili, najwyżej 30 dni i 5000 wierszy, od najstarszych; tylko pola z listy w kodzie, nigdy polecenie (`cmd`), plus skrót `sha` wiersza. Czyta to `langfuse-zrodla pve_gate` w CT 103 ([HOM-1434](https://linear.app/pawel-linkshell-homelab/issue/HOM-1434)) | — | Poza oknem backupu; bez wpisu w logu `pve-op` i bez zmiany kafelka (wołane co 10 min); nie liczy się do limitu |
| `kernel-errors --since <czas UTC>Z` | 0 | Odczyt błędów jądra, NVMe, PCIe i dysków na `pve` od podanej chwili, najwyżej 30 dni wstecz, z dwóch źródeł: dziennika (`journalctl`, wszystkie starty hosta) i kopii `slad-kernela` na dysku USB. Dla każdego źródła: stan odczytu, liczba wierszy, liczba trafień, pierwszy i ostatni czas oraz najwyżej 20 ostatnich trafień. Dla kopii także liczba startów usługi i przerwy dłuższe niż 180 s. Adresy, identyfikatory i ścieżki są zamaskowane ([HOM-2247](https://linear.app/pawel-linkshell-homelab/issue/HOM-2247)) | — | Poza oknem backupu. Źródło, którego nie da się odczytać w całości, daje kod 1 i `INCOMPLETE`, nigdy „0 trafień” |
| `self-update-diff` | 0 | Pobranie `main`; agent widzi, czy `pve-op` i `policy.toml` na `pve` różnią się od repo (bez treści) | — | `[self_update] allowed = true` w polityce; poza oknem backupu; nie liczy się do limitu |
| `self-update` | 2 | Nowa wersja `pve-op` albo polityki (po merge'u) ma błąd; kod działa jako root, więc **zatwierdzeniem jest merge PR** (`.ai/platform/services/pve-op/kod` to klasa C, scala tylko właściciel) | Tak: kod sam przywraca poprzednie pliki, gdy instalacja albo `pve-op help` po podmianie się nie uda; kopie w `/var/lib/pve-op/backup/pve-op/` | Tylko 2 pliki z listy w kodzie, tylko z `origin/main`; przed podmianą testy nowej wersji; poza oknem backupu; limit dzienny ([szczegóły](#aktualizacja-samego-siebie-self-update)) |
| `apt-upgrade <ct>` | 1 | Nowa wersja pakietu może zmienić działanie usługi; restart usług przez skrypty pakietów (w CT 101 np. Docker = przerwa we wszystkich aplikacjach) | Częściowo: snapshot przed aktualizacją (zalecany krok planu) i rollback przez właściciela | Tylko CT z `apt_upgrade`; tylko `upgrade` (bez `dist-upgrade`, bez usuwania pakietów), zachowanie lokalnych plików konfiguracji; CT 101, 102 i 109 tylko w nocy; limit dzienny |

Polecenia spoza listy idą przez [bramkę pasa 2](../../../engine/claude-gate/kod/README.md#bramka-pasa-2-polecenia-root-agenta-bez-kliknięcia) (`ssh pve`, przy włączonym przełączniku) albo do kliknięcia właściciela (`ssh pve-ask`).

Czego `pve-op` celowo **nie** robi (poziom 3, właściciel): `deploy` samego `pve-op` (tylko osobną operacją `self-update`), `rollback`, `delsnapshot`, `destroy`, `stop`, zmiany sieci, firewalla, storage, użytkowników, tokenów i ACL PVE, `sudoers`, `authorized_keys`, plików `claude-gate` i `pve-op` poza ich stałymi listami z `main` (`deploy claude-gate`, `self-update`), aktualizacja samego hosta `pve`.

### Tryb cienia

Plik `/etc/pve-op/mode`: `shadow` (domyślnie, także gdy pliku nie ma albo ma inną treść) albo `enforce`.

- Odczyt (`status`, `logs`, `diag`, `deploy-diff`, `app-diff`, `drift`, `self-update-diff`, `gate-decisions`, `kernel-errors`, `can-i`) wykonuje się zawsze.
- `self-update` w trybie cienia pobiera `main` i uruchamia testy nowej wersji, ale niczego nie podmienia.
- Zmiana, gdy tryb to `shadow`: `pve-op` sprawdza wszystko (listy, okna czasowe, limit, warunki wstępne), wypisuje `shadow: would run: …` i zapisuje decyzję w logu, ale nic nie wykonuje. Tak działało wdrożenie do 2026-11-11; tryb cienia zostaje jako bezpieczny powrót.
- Od 2026-11-11 obowiązuje `enforce` (decyzja właściciela, [HOM-90](https://linear.app/pawel-linkshell-homelab/issue/HOM-90)). Powrót do cienia: `echo shadow > /etc/pve-op/mode` na `pve` (poziom 3).

### Log i kody wyjścia

Każde wywołanie zapisuje linię JSON w `/var/log/pve-op.jsonl`: czas, adres wywołującego (`caller`), nazwa klucza (`client`; `null` = brak lub zła nazwa; tylko po SSH), żądanie, tryb, decyzja (`executed`, `shadow`, `denied`), kod wyjścia, polecenia, a w trybie próbnym izolacji także `would_deny`. Wyjście poleceń nie trafia do logu.

Kody wyjścia: `0` OK (także cień), `2` błędne żądanie, `3` odmowa, `4` niespełniony warunek wstępny, inne = kod polecenia (`124` = przekroczony czas).

### Kafelek na Homepage

Grupa **AI** → **pve-op**: tryb (cień / wykonuje / wyłączony), liczba zmian dziś wobec limitu i 3 ostatnie operacje (kto, co, decyzja), a w wierszu **Wersja (self-update)** ostatnia instalacja `pve-op` przez `self-update`: ✅/❌, commit, czas i wynik (zostaje na kafelku, gdy przyjdą nowe operacje). Źródło: `pve-op` po każdym wywołaniu zapisuje `/var/lib/pve-op-status/summary.json` (`0644`, katalog `0755`, bez wyjścia poleceń; sam `/var/lib/pve-op` jest `0700`, [HOM-176](https://linear.app/pawel-linkshell-homelab/issue/HOM-176)), a `claude-gate` udostępnia go jako `GET http://192.168.51.10:8765/api/pve-op`.

### Kopia i aktualizacje

- **Kopia:** kod i polityka są w repo; na `pve` jedyny stan to log `/var/log/pve-op.jsonl` i licznik. Host `pve` nie jest w `vzdump`, a utrata logu nie psuje działania, więc nie ma osobnej kopii.
- **Kopia `self-update`:** poprzednie `pve-op` i `policy.toml` w `/var/lib/pve-op/backup/pve-op/<czas>-<commit>/` (ostatnie 10).
- **Kopia `deploy`:** przed nadpisaniem pliku `pve-op` zapisuje jego poprzednią wersję w `/var/lib/pve-op/backup/<komponent>/<czas>-<commit>/` (ostatnie 10 wdrożeń na komponent, plik `modes.txt` z uprawnieniami). Stosy z `app-deploy`: `/var/lib/pve-op/backup/app-<stos>/`, tak samo. Lustro repo `/var/lib/pve-op/repo.git` da się odtworzyć z GitHuba.
- **Aktualizacje:** Python, `git` i system przychodzą z aktualizacjami hosta `pve` (okno serwisowe, [Aktualizacje](../../../standards/updates/kod/README.md)). Nowa wersja `pve-op` albo polityki: po merge'u PR agent uruchamia `ssh pve-op self-update` ([niżej](#aktualizacja-samego-siebie-self-update)). Pierwszą wersję z `self-update` instaluje właściciel ręcznie ([`.ai/platform/services/pve-op/kod`](#aktualizacja-pve-op-i-policytoml)). `claude-gate` instaluje zawsze właściciel.

### Wdrożenie z repo (`deploy`)

Po merge'u PR agent instaluje zmienione pliki sam, bez przełącznika:

```bash
ssh pve-op deploy-diff orca   # co się różni (new / changed / mode / same), nic nie zmienia
ssh pve-op deploy orca        # instalacja, daemon-reload, restart usług z manifestu, sprawdzenie
```

**Skąd pliki.** `pve-op` pobiera gałąź `main` z GitHuba do własnego lustra `/var/lib/pve-op/repo.git` (root) kluczem wdrożeniowym tylko do odczytu (`/etc/pve-op/deploy_key`). Adres repo jest wpisany w kod. Pliki czyta z obiektu git, nigdy z katalogu roboczego agenta, więc instaluje tylko to, co przeszło przez merge. Linki symboliczne i submoduły w repo są odrzucane.

**Katalog stosu lub komponentu.** `pve-op` szuka w `main` katalogu `<x>/kod/` kolejno w `.ai/modules/`, `.ai/platform/engine/`, `.ai/platform/services/`, `.ai/infra/updates/`, `.ai/infra/compute/` i `.ai/domains/` (lista `KORZENIE`, [HOM-1670](https://linear.app/pawel-linkshell-homelab/issue/HOM-1670), [HOM-2146](https://linear.app/pawel-linkshell-homelab/issue/HOM-2146)); bierze manifest i wszystkie pliki `<x>` z pierwszego znalezionego, inaczej z `deploy/<x>/` ([HOM-1156](https://linear.app/pawel-linkshell-homelab/issue/HOM-1156)). `.ai/modules/` jest pierwszy, bo `.ai/infra/compute/<x>/` może mieć tę samą nazwę co stos (langfuse, iphone-kopia), a trzyma tylko konfigurację kontenera. Stos domeny nazywa się jak domena: `.ai/domains/papers-and-money/kod/` to stos `papers-and-money` w `/opt/papers-and-money/`, więc domena ma najwyżej jeden stos ([HOM-2153](https://linear.app/pawel-linkshell-homelab/issue/HOM-2153)). Nigdy nie miesza obu miejsc. Dotyczy to `deploy`, `app-deploy`, ich `-diff`, `drift`, `diag … sums`, `can-i` i manifestów do testów `self-update`. Lista dozwolonych nazw (`policy.toml`) i kontrola manifestu są te same dla obu miejsc. Sam `pve-op` i `claude-gate` są czytane tylko z `deploy/`. Funkcja jest kopią z `.ai/platform/services/smoke/kod/stosy.py`; test w `test_pve_op.py` pilnuje, że obie dają ten sam wynik.

**Manifest.** `deploy/<komponent>/manifest.json` w repo: cele (`pve` albo numery CT), pliki (`src` w katalogu komponentu, `dest`, `mode`) i usługi (`restart` przy zmianie pliku, `enable` dla timerów), opcjonalnie `requires`: pliki, które musi mieć każdy cel, a których manifest nie instaluje (np. sekret od właściciela). Brak któregoś = `deploy` kończy się kodem 4 z jego ścieżką i niczego nie instaluje ani nie restartuje; sprawdzane jest tylko istnienie, treść nie jest czytana ([HOM-1612](https://linear.app/pawel-linkshell-homelab/issue/HOM-1612)). Komponent musi być na liście `[deploy]` w `policy.toml`. Przykład: [`.ai/platform/engine/orca/kod/manifest.json`](../../../engine/orca/kod/manifest.json).

| Komponent | Cel | Usługi |
|---|---|---|
| `orca` | CT 104 | restart `orca-rejestr` i `caddy` przy zmianie ich plików; timery `homelab-npm-update`, `homelab-repo-sync`, `homelab-tmp-clean` (HOM-848) |
| `update-report` | `pve` | timer `update-report` |
| `audit` | CT 107 | strony audytu w `/etc/caddy/audit/` ([HOM-2007](https://linear.app/pawel-linkshell-homelab/issue/HOM-2007)), bez usług i bez restartu |
| `glances` | `pve` | restart `glances-api@192.168.51.10` |
| `straznik-lacza` | `pve` | timer `straznik-lacza` (co minutę, [HOM-475](https://linear.app/pawel-linkshell-homelab/issue/HOM-475)) |
| `nvme-lenovo` | `pve` | `nvme-bez-oszczedzania.service` i `slad-kernela.service` ([HOM-2085](https://linear.app/pawel-linkshell-homelab/issue/HOM-2085)); restart `slad-kernela` przy zmianie jego plików |
| `vzdump-check` | `pve` | timer `vzdump-check`; nakładka na `immich-library-backup.service` bez restartu |
| `nightly-backup` | `pve` | timer `wake-pbs-for-backup`; hook `vzdump`, usługa i skrypty backupu Immicha, wyłączanie ASUS-a; bez restartu (usługi jednorazowe) |
| `vaultwarden` | `pve` | tylko skrypt nocnej kopii bazy sejfu `vaultwarden-db-backup` ([HOM-1710](https://linear.app/pawel-linkshell-homelab/issue/HOM-1710)), bez usług; stos sejfu w CT 109 wdraża właściciel ręcznie |
| `bramka` | CT 108 | bramka podglądu agentów ([HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309)): pliki w `/usr/local/lib/bramka`, restart `bramka.service` (`docker compose up`) przy zmianie stosu; `bramka.env` w CT zapisuje tylko właściciel |
| `docker` | CT 101 | `ct101-op` i zapora `porty-sso.service` (restart przy zmianie); **tylko w nocy** |
| `krytyczne` | CT 109 | zapora `panel-3000.service`, `panel-3001.service` (restart przy zmianie); **tylko w nocy** |
| `merge-guard` | CT 103 | `merge-guard.service`, `merge-guard-ui.service` (restart przy zmianie) |
| `zapora-agentow` | `pve` | tylko `/etc/pve/firewall/103.fw`, bez usług (`pve-firewall` czyta plik sam); wołaj z CT 104 |
| `unattended-upgrades` | CT 101–104 | restart timerów `apt-daily*`; **tylko w nocy** (CT 101 i 102) |

Poza `deploy`: `pve-op` (lista zakazanych w kodzie; aktualizuje go `self-update`), stosy Dockera w CT 101 (osobna operacja `app-deploy`, [niżej](#stosy-dockera-w-ct-101-app-deploy)), pliki w CT 103, bramka Jev w CT 104 (instaluje ją `homelab-repo-sync`).

**Ograniczenia w kodzie** (manifest ani polityka ich nie zmieni):

- `dest` tylko w `/usr/local/sbin/`, `/usr/local/bin/`, `/usr/local/lib/<katalog>/` (katalogi z listy `LIB_DIRS`; nowy katalog to zmiana klasy C), `/etc/systemd/system/` (pliki `.service`/`.timer` i nakładki `<usługa>.d/*.conf`), `/etc/caddy/`, `/etc/apt/apt.conf.d/`; poza nimi tylko pojedyncze pliki z listy `ROOT_FILES`;
- pliki z `ROOT_FILES` (jednostki merge-guard, zapora CT 101 i CT 109, `/etc/pve/firewall/103.fw`) instaluje wyłącznie przypisany komponent ([HOM-2248](https://linear.app/pawel-linkshell-homelab/issue/HOM-2248)). Te pliki i ich manifesty są w klasie C, więc zgodą jest scalenie PR przez właściciela; manifest innego komponentu dostaje odmowę. Nakładka na wiele jednostek naraz (`panel-.service.d/`, `service.d/`) jest odrzucana zawsze. Lista chroni same pliki, nie jest piaskownicą: program z manifestu nadal działa jako root;
- nigdy: `sudoers`, `authorized_keys`, `.ssh`, pliki `pve-op`, `claude-gate`, bramki Jev, `orca-auth.env` (hashe haseł Caddy), biblioteki Pythona, katalogi `.wants`/`.requires`, usługi chronione (`ssh`, sieć, klaster PVE…);
- uprawnienia bez setuid/setgid i bez zapisu dla wszystkich; właściciel zawsze `root:root`;
- na hoście odmowa, gdy na ścieżce jest link symboliczny; w CT ścieżka musi się rozwiązywać sama na siebie (`realpath`);
- `restart` tylko dla usług z `restart_units` w polityce albo takich, których plik instaluje ten manifest; `enable` tylko dla tych drugich.

**Przebieg:** pobranie `main` → walidacja manifestu → porównanie treści i uprawnień z celem → pliki `requires` → warunki wstępne → (cień: tylko wypis) → kopia starych plików → zapis (plik tymczasowy i podmiana) → `daemon-reload` przy zmianie plików systemd → `enable --now` → `restart` → `is-active`. Niezmienione pliki nie powodują restartu.

#### Wycofanie (`deploy-rollback`)

[HOM-581](https://linear.app/pawel-linkshell-homelab/issue/HOM-581). Od tej zmiany `deploy` zapisuje obok kopii plików `files.json`: commit, cele z `daemon-reload`, akcje jednostek (`enable`, `restart`) i dla każdego zmienionego pliku cel, ścieżkę, poprzednie uprawnienia, czy był nowy i sha256 nowej treści. Dwa wdrożenia w tej samej sekundzie dostają osobne katalogi (`…-2`). `deploy-rollback <komponent>`:

- bierze tylko najnowszy katalog kopii komponentu; odmawia, gdy jest starszy niż 24 h, gdy nie ma `files.json` (wdrożenia sprzed HOM-581: przywrócenie ręczne z katalogu kopii) albo gdy był już wycofany (znacznik `rolled-back`);
- sprawdza cele, ścieżki, uprawnienia i jednostki z rekordu tymi samymi regułami co `deploy`; zmieniony rekord nie wyprowadzi zapisu poza dozwolone katalogi;
- odmawia, gdy którykolwiek plik ma inną treść niż wdrożona;
- jednostki, których plik wdrożenie dodało i włączyło, wyłącza (`disable --now`), potem usuwa dodane pliki, przywraca poprzednie z ich uprawnieniami, zapisuje znacznik, `daemon-reload`, restartuje te same usługi co wdrożenie i sprawdza `is-active`;
- w trybie cienia tylko wypisuje plan.

Agent nie woła go sam: robi to `.ai/platform/services/smoke/kod/wdroz.py <komponent>` po ❌ smoke albo po `files installed, then …` z `deploy`.

#### Jednorazowa konfiguracja (właściciel, poziom 3)

Na `pve` jako root, po instalacji nowego `pve-op` i `policy.toml` z `origin/main` ([instalacja](#instalacja-wykonana-2026-11-08-tryb-cienia)):

```bash
command -v git || apt-get install -y git
ssh-keygen -t ed25519 -N '' -C pve-op-deploy@pve -f /etc/pve-op/deploy_key
cat /etc/pve-op/deploy_key.pub
```

Klucz publiczny dodaj w GitHubie: repozytorium `homelab` → **Settings → Deploy keys → Add deploy key**, tytuł `pve-op (pve)`, **bez** „Allow write access”. Potem:

```bash
ssh-keyscan -t ed25519 github.com > /tmp/gh && ssh-keygen -lf /tmp/gh
# odcisk musi być SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU (docs.github.com, „GitHub's SSH key fingerprints”)
install -m 0644 /tmp/gh /etc/pve-op/github_known_hosts && rm /tmp/gh
git init -q --bare /var/lib/pve-op/repo.git
pve-op deploy-diff update-report        # pierwsze pobranie; oczekiwane "same" albo lista różnic
```

Wyłączenie samego `deploy`: usuń komponenty z `[deploy]` w polityce (PR) albo klucz wdrożeniowy w GitHubie.

### Aktualizacja samego siebie (`self-update`)

[HOM-286](https://linear.app/pawel-linkshell-homelab/issue/HOM-286), decyzja właściciela B z [HOM-221](https://linear.app/pawel-linkshell-homelab/issue/HOM-221). Po merge'u PR ze zmianą w `.ai/platform/services/pve-op/kod/` agent instaluje nową wersję sam, bez kliknięcia:

```bash
ssh pve-op self-update-diff   # czy pve-op i policy.toml różnią się od origin/main (new / changed / mode / same)
ssh pve-op self-update        # testy nowej wersji, kopia, podmiana, sprawdzenie, przy błędzie powrót
```

Kolejno:

1. Pobranie `main` do lustra (jak `deploy`). Pliki tylko jako obiekty git z `origin/main`, lista w kodzie: `.ai/platform/services/pve-op/kod/pve-op` → `/usr/local/sbin/pve-op` (`0755`), `.ai/platform/services/pve-op/kod/policy.toml` → `/etc/pve-op/policy.toml` (`0644`). Polityka ani manifest nie dopiszą innego pliku.
2. Gdy oba pliki są takie jak w repo: koniec, „nothing to do”.
3. Sprawdzenie nowej wersji: polityka musi się wczytać i mieć `[limits]` i `[targets]`, `pve-op` musi się skompilować i zaczynać od `#!/usr/bin/python3`.
4. Testy nowej wersji: `test_pve_op.py` z tego samego commita, w kopii w `/var/lib/pve-op/tmp/` (katalog `0700`, usuwany po testach) o układzie repo: `.ai/platform/services/pve-op/kod/` oraz `manifest.json` każdego komponentu i stosu z nowej polityki (z `.ai/modules/<x>/kod/` albo `deploy/<x>/`), bo testy sprawdzają te manifesty ([HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309): bez nich `self-update` zawsze odrzucał nową wersję), limit 10 min. Błąd testów = nic nie zostaje podmienione.
5. Tryb cienia kończy tutaj. W `enforce`: kopia obecnych plików w `/var/lib/pve-op/backup/pve-op/<czas>-<commit>/` (z `modes.txt`), podmiana (zapis do pliku tymczasowego i `rename`, bez linków symbolicznych na ścieżce).
6. Sprawdzenie po podmianie: zainstalowany `pve-op help` musi się uruchomić i wczytać nową politykę. Błąd = kod przywraca poprzednie pliki z uprawnieniami i kończy z kodem 1.
7. Wpis w logu (`commit`, `changed`, `tests`, `backup`, ewentualnie `rolled_back`) i na kafelku (wiersz „Wersja (self-update)”).

**Granice.** Zatwierdzeniem jest merge: `.ai/platform/services/pve-op/kod/**` jest w klasie C, więc kod trafia do `main` tylko przez właściciela. `self-update` nie zmienia `claude-gate` (osobna operacja, [niżej](#bramka-pasa-2-deploy-claude-gate)), `sudoers`, `authorized_keys` ani `/etc/pve-op/mode`. Wyłączenie: `allowed = false` w `[self_update]` polityki (PR) albo `touch /etc/pve-op/disabled`. Ręczne wycofanie: właściciel kopiuje pliki z `/var/lib/pve-op/backup/pve-op/<czas>-<commit>/pve/…` na miejsce.

### Bramka pasa 2 (`deploy claude-gate`)

Po scaleniu przez właściciela zmiany w bramce ([HOM-2269](https://linear.app/pawel-linkshell-homelab/issue/HOM-2269)) agent instaluje ją na `pve` bez polecenia właściciela: `ssh pve-op deploy-diff claude-gate`, potem `ssh pve-op deploy claude-gate`.

Lista plików jest w kodzie `pve-op` (`GATE_FILES`), nie w `policy.toml` ani w manifeście. To ta sama lista, którą porównuje `drift`:

| Plik w repo | Cel na `pve` |
|---|---|
| `.ai/platform/engine/claude-gate/kod/claude-gate.py` | `/usr/local/sbin/claude-gate` |
| `.ai/platform/engine/claude-gate/kod/claude-gate-check` | `/usr/local/sbin/claude-gate-check` |
| `.ai/platform/engine/claude-gate/kod/claude-gate.service` | `/etc/systemd/system/claude-gate.service` |
| `.ai/platform/engine/jev/kod/{pve_gate,gate,jev}.py` | `/usr/local/lib/claude-gate/` |

Kolejne kroki `deploy`:

1. Pobiera `main` i porównuje pliki. Bez różnic kończy pracę, bez restartu.
2. Sprawdza składnię i uruchamia testy bramki z `main` (`test_claude_gate.py`, `test_pve_gate.py`) w katalogu tymczasowym z własnym stanem, jak `self-update`. Błąd: nic nie jest instalowane.
3. Zapisuje kopię zmienianych plików w `/var/lib/pve-op/backup/claude-gate/<czas>-<commit>/`, podmienia je i restartuje usługę.
4. Sprawdza, czy usługa odpowiada. Potem uruchamia na chwilę drugi egzemplarz zainstalowanej bramki, na lokalnym porcie i z osobnym stanem, i pyta go o `sudo reboot`. Odpowiedzią ma być odmowa: raz z powodu wyłączonego przełącznika, raz z powodu twardej reguły przy włączonym. Bramka tylko ocenia, więc polecenie nigdy się nie wykona.
5. Przy każdym błędzie po podmianie przywraca poprzednie pliki, restartuje usługę i kończy się błędem z powodem i ścieżką kopii.

**Granice.**

- `pve-op` nie pyta bramki o zgodę, więc zepsutą bramkę też da się zastąpić.
- Przełącznik, tryb pasa 2, hasło, klucze, `authorized_keys`, `sudoers` i ustawienia zarządzane zostają bez zmian. Pilnuje tego test.
- Wszystkie pliki z tabeli, testy bramki i kod `pve-op` są w klasie C. Plik danych testu `pve_gate.jsonl` jest w klasie B: nie trafia na hosta, a zmieniony może tylko osłabić albo zablokować test.
- `deploy-rollback claude-gate` jest odrzucany. Wcześniejszą wersję przywraca revert na `main` i ponowny `deploy`.
- `renowacja` nie wdraża bramki sama.
- Kopii `claude-gate-check` na ASUS-ie `pve-op` nie zmienia ([README bramki](../../../engine/claude-gate/kod/README.md#nowa-wersja-hom-2269)).
- W oknie 01:55–04:47 operacja jest odrzucana, jak każda inna.

### Stosy Dockera w CT 101 (`app-deploy`)

Zastępuje kopiowanie plików `scp … docker:/opt/<stos>/` i `docker compose up -d` po merge'u (w audycie HOM-126: 39 kliknięć `scp` i 21 zmian w CT 101 w 5 dni):

```bash
ssh pve-op app-diff homepage     # które pliki różnią się od main (new / changed / mode / same)
ssh pve-op app-deploy homepage   # instalacja, docker compose up -d, restart z manifestu, stan
ssh pve-op app-deploy homepage 2ec96e54   # to samo, ale z tego commita, nie z najnowszego main (HOM-1624)
ssh pve-op app-rollback homepage # wycofanie ostatniego app-deploy (HOM-174)
ssh pve-op mkdir-app 101 firefly # katalog /opt/firefly dla nowego stosu (tylko nowy)
ssh pve-op mkdir-app 109 homepage # to samo w CT 109 `krytyczne` (HOM-359)
```

**Wskazany commit** ([HOM-1624](https://linear.app/pawel-linkshell-homelab/issue/HOM-1624)). `app-diff` i `app-deploy` przyjmują opcjonalny drugi argument: SHA commita (7–40 znaków hex, małe litery). `pve-op` najpierw pobiera `main`, potem sprawdza, że commit istnieje i leży w historii `origin/main`; inaczej odmawia (kod 3), zanim cokolwiek przeczyta lub zapisze w CT. Manifest, pliki, kopia i `built.json` pochodzą wtedy z tego commita. Dzięki temu wywołujący instaluje dokładnie to, co sprawdził przez `app-diff`, nawet gdy `main` w międzyczasie ruszył. Bez argumentu działa jak wcześniej (najnowszy `origin/main`). Starszy commit z historii `main` też przejdzie, czyli to cofnięcie stosu; robi się je świadomie.

Agent nie woła `app-deploy` wprost, tylko `python3 .ai/platform/services/smoke/kod/wdroz.py <stos>`: wdrożenie, smoke, a przy błędzie `app-rollback` ([.ai/platform/services/smoke/kod/README.md](../../smoke/kod/README.md#wycofanie-po-nieudanym-smoke)).

**Manifest stosu.** `deploy/<stos>/manifest.json` z kluczem `"ct": "101"` albo `"ct": "109"` (zamiast `targets`): lista plików (`src` względem `deploy/<stos>/`, `mode`, opcjonalnie `restart`: usługi compose do restartu, gdy plik się zmienił). Cel to zawsze `/opt/<stos>/<src>`. Stos musi być na liście `[apps]` w `policy.toml`. Aktualna lista stosów to `[apps] stacks` w [`.ai/platform/services/pve-op/kod/policy.toml`](policy.toml). Ręcznie wdrażany pozostaje tylko `vaultwarden`.

**Pliki spięcia** ([HOM-2146](https://linear.app/pawel-linkshell-homelab/issue/HOM-2146)). `app-deploy` dokłada do `/opt/<stos>/` także wszystkie pliki z `.ai/domains/_spiecie/<stos>/` (generowane, np. `docker-compose.override.yml`, który compose czyta sam). Nie wpisuje się ich do manifestu: dostają uprawnienia `0644`, nie mają `build` i przechodzą te same odmowy co pliki stosu. Brak katalogu to stan zwykły. Gdy plik stosu i plik spięcia mają ten sam cel, wdrożenie odmawia (`dest twice`), zanim cokolwiek zapisze. `app-diff`, `drift`, `diag … sums`, `can-i` i `app-rollback` obejmują te same pliki.

Odmowy sprawdza przed scaleniem test `.ai/platform/engine/checks/kod/test_nazwy_stosow.py` ([HOM-2182](https://linear.app/pawel-linkshell-homelab/issue/HOM-2182)): woła `app_files()` z `pve-op` dla każdego stosu z `[apps]` na plikach z repo, także niezacommitowanych, i podaje stos oraz plik. `run_checks.py` uruchamia go po zmianie manifestu, pliku spięcia albo `pve-op`. Nie potrzebuje hosta.

**Plik spięcia usunięty z repo** ([HOM-2149](https://linear.app/pawel-linkshell-homelab/issue/HOM-2149)). `app-deploy` zapisuje w `/var/lib/pve-op/wiring.json` ścieżkę i sha256 każdego pliku spięcia, który sam zapisał w stosie. Tylko taki plik może później usunąć:

- plik z zapisu, którego nie ma już ani w spięciu, ani w manifeście stosu, a na hoście ma treść, uprawnienia i właściciela z wdrożenia: `app-diff` go pokazuje, `app-deploy` kopiuje go do `/var/lib/pve-op/backup/app-<stos>/` i usuwa, `app-rollback` przywraca;
- plik z zapisu zmieniony później na hoście: zostaje (`kept`), `app-deploy` i `drift` wymieniają go, aż ktoś usunie go ręcznie;
- plik bez zapisu zostaje i nie jest wymieniany. Dotyczy to też pliku, który przed wdrożeniem miał już treść z repo (`same` to nie dostawa), i każdego pliku, gdy `wiring.json` nie istnieje, jest uszkodzony albo dotyczy innego CT.

`drift` pokazuje usunięty plik w wierszu stosu (`differs`) i osobno z nazwy, w `json` w polu `removed`. `diag … sums` wypisuje tylko pliki, które są w repo.

**Plik wykreślony z manifestu stosu** ([HOM-2180](https://linear.app/pawel-linkshell-homelab/issue/HOM-2180)). `app-deploy` zapisuje w `wiring.json` (pole `last`) commit, do którego doprowadził stos, także gdy nie było nic do zmiany. Plik z manifestu tego commita, którego nie ma już w stosie, `drift` pokazuje tak samo jak usunięty plik spięcia, a `app-deploy`:

- usuwa go (z kopią, więc `app-rollback` go przywraca) tylko wtedy, gdy treść jest bajt w bajt taka jak w ostatnio wdrożonym commicie, a uprawnienia i właściciel są z wdrożenia; restartuje i przebudowuje usługi, które wymieniał jego dawny wpis, o ile nadal są w compose;
- zmieniony na hoście zostawia (`kept`) i razem z `drift` wymienia go, aż ktoś usunie go ręcznie.

Gdy stos nie ma jeszcze zapisu, commit pochodzi z `files.json` najnowszego niewycofanego wdrożenia w `/var/lib/pve-op/backup/app-<stos>/`. Stos bez zapisu i bez kopii nie ma dowodu, więc nic nie jest usuwane ani wymieniane; nie są też wymieniane pliki wykreślone przed ostatnio wdrożonym commitem. Data w `drift` to najstarsza zmiana manifestu po tym commicie.

**Restart po zmianie pliku spięcia** ([HOM-2148](https://linear.app/pawel-linkshell-homelab/issue/HOM-2148)). Usługę, która czyta plik spięcia tylko przy starcie, wpisuje się w manifeście stosu: `"wiring_restart": {"katalog.json": ["hoststats"]}` (plik względem `_spiecie/<stos>/`, najwyżej 4 usługi). Gdy ten plik się zmieni, dojdzie albo zniknie, `app-deploy` restartuje tylko wymienione usługi. Plik bez wpisu nie restartuje niczego. `docker-compose.override.yml` wpisu nie potrzebuje: `up -d` sam odtwarza usługi, których konfiguracja się zmieniła. Klucz działa dopiero po `self-update` z tą zmianą: starszy `pve-op` odmawia wdrożenia manifestu z nieznanym kluczem.

**Ograniczenia w kodzie:**

- tylko CT 101 albo CT 109 (lista w kodzie; `[apps] cts` w `policy.toml` może ją tylko zawęzić, a gość musi mieć wpis `[targets.<ct>]`) i tylko istniejący katalog `/opt/<stos>`, który należy do UID 1000 i nie jest linkiem symbolicznym (nowy katalog: `mkdir-app`);
- nigdy: `.env` i podobne (każda część ścieżki z `.env`, `secret`, `sekret`, `pass`, `haslo`, `token`, `credential`, `cookie`, `private`, `.ssh`, `.git`, pliki `.key`, `.pem`, `.db`, `.sqlite`…), pliki ukryte, `README`/`*.md`, `manifest.json`;
- nigdy katalogi danych: `data` i `*data`, `*-state`, `*-store`, `*cache`, `db`, `postgres`, `logs`, `library`, `upload`, `media`, `export`, `consume`, `stan`, `backup`…;
- pliki dostają właściciela `1000:1000` i uprawnienia z manifestu (bez setuid, bez zapisu dla wszystkich); ścieżka w CT musi się rozwiązywać sama na siebie (`realpath`);
- obrazy nie są budowane (`Dockerfile` w manifeście nic nie przebuduje); nowy obraz z rejestru `up -d` pobierze sam.

**CT 101 czy CT 109 (HOM-359).** Gdzie działa stos, mówi jego manifest (`"ct"`), a nie polityka: przeniesienie stosu do CT 109 `krytyczne` to zmiana manifestu w PR klasy B, bez zmiany `pve-op`. `app-deploy` loguje prawdziwy CT dopiero po odczycie manifestu (w planie cel to `apps`), a `files.json` zapisuje CT, więc `app-rollback` cofa w tym samym gościu, nawet gdy manifest zmienił się później (stary rekord bez `ct` = CT 101). `diag 109 sums` pokazuje tylko stosy z `"ct": "109"`.

**Przebieg:** pobranie `main` → walidacja manifestu → katalog stosu → porównanie treści, uprawnień i właściciela → (cień: tylko wypis) → kopia starych plików do `/var/lib/pve-op/backup/app-<stos>/` → zapis nowych plików i usunięcie tych, które wypadły ze stosu → `docker compose config -q` (błąd zapisu, usunięcia albo konfiguracji: przywrócenie poprzednich plików, bez restartu) → `up -d` → `restart` usług z manifestu (jeden `docker compose restart` wszystkich, limit 120 s, [HOM-1448](https://linear.app/pawel-linkshell-homelab/issue/HOM-1448)) → do 60 s czekania, aż każdy kontener stosu ma stan `running` (inaczej kod 1 i ścieżka kopii). `docker compose` działa w katalogu stosu, jak ręczne `cd /opt/<stos> && docker compose …`, więc czyta `.env` i `docker-compose.override.yml`, ale ich nie wypisuje.

#### Wycofanie (`app-rollback`)

[HOM-174](https://linear.app/pawel-linkshell-homelab/issue/HOM-174). `app-deploy` zapisuje obok kopii plików `files.json`: commit, CT, usługi do restartu i dla każdego zainstalowanego pliku jego ścieżkę, poprzednie uprawnienia, czy był nowy albo usunięty i sha256 nowej treści, a także poprzedni zapis plików spięcia i ostatnio wdrożonego commita. `app-rollback <stos>`:

- bierze tylko najnowszy katalog kopii stosu; odmawia, gdy jest starszy niż 24 h, gdy nie ma `files.json` albo gdy był już wycofany (znacznik `rolled-back`);
- sprawdza każdą ścieżkę z `files.json` tymi samymi regułami co `app-deploy` (tylko `/opt/<stos>/`, bez `..`, bez sekretów); zmieniony rekord nie wyprowadzi zapisu poza stos;
- odmawia, gdy którykolwiek plik w CT stosu ma inną treść niż wdrożona (ktoś go zmienił po wdrożeniu) albo gdy plik usunięty przez wdrożenie znów tam jest: wtedy wycofanie ręczne;
- usuwa pliki, które wdrożenie dodało, przywraca poprzednie i usunięte z ich uprawnieniami (właściciel 1000) oraz zapis plików spięcia sprzed wdrożenia, zapisuje znacznik, potem `docker compose config -q`, `up -d`, restart usług z rekordu, które są w przywróconym compose, i sprawdzenie stanu jak w `app-deploy`;
- w trybie cienia tylko wypisuje plan.

**Okno nocne CT 101 (decyzja z HOM-130).** Reguła „CT 101 tylko w nocy” chroni wszystkie aplikacje naraz: `apt-upgrade` i restart Dockera zatrzymują wszystkie stosy. `app-deploy` dotyka jednego stosu: przerwa obejmuje tylko kontenery tego stosu, a przy błędnym pliku poprzednia wersja wraca od razu albo leży w kopii. Dlatego `app-deploy`, `app-rollback` (to samo w drugą stronę), `app-remove-orphan` (dotyka tylko usługi usuniętej z compose) i `mkdir-app` (nic nie zatrzymuje) działają także w dzień. Okno backupu 01:55–04:47 obowiązuje bez wyjątków. CT 109 ma tę samą regułę: panel, logowanie i sejf nie powinny znikać w dzień przez `apt-upgrade`.

**Uwaga:** konto `claude` w CT 101 jest w grupie `docker`, więc i tak może zmieniać pliki w `/opt`. `app-deploy` nie odbiera tej możliwości, ale daje wdrożeniom z repo log, kopię poprzednich plików, sprawdzenie stanu i brak kliknięcia. Zmian spoza `main` (np. przed merge'em) `app-deploy` nie wdroży; `app-diff` pokaże je jako `changed`.

#### Kontenery usuniętych usług (`app-remove-orphan`)

[HOM-2146](https://linear.app/pawel-linkshell-homelab/issue/HOM-2146). `app-deploy` robi `up -d` bez `--remove-orphans`, więc kontener usługi usuniętej z compose działa dalej. `app-orphans <stos>` wypisuje takie kontenery i niczego nie zmienia; `app-remove-orphan <stos> <usługa>` usuwa kontenery jednej z nich:

- lista usług pochodzi z `docker compose config` w `/opt/<stos>`, razem z `docker-compose.override.yml` i wszystkimi profilami, więc usługa z wyłączonego profilu nie jest osierocona. Liczą się pliki na hoście: najpierw `app-deploy`, potem usuwanie;
- kontenery są wybierane po etykietach compose: projekt, katalog `/opt/<stos>` i usługa, bez kontenerów `docker compose run`;
- potem `docker stop` i `docker rm`; gdy `stop` się nie uda, nic nie jest usuwane. Wolumeny, sieci, obrazy i pliki zostają;
- w trybie cienia tylko wypisuje kontenery.

#### Kroki jednorazowe (`one-off`)

[HOM-2249](https://linear.app/pawel-linkshell-homelab/issue/HOM-2249). Przeniesienie albo skopiowanie plików w `/opt` po zmianie nazwy lub usunięciu stosu nie wymaga polecenia właściciela na hoście: krok stoi w [`jednorazowe.json`](jednorazowe.json), właściciel scala PR (klasa C), a agent woła `one-off <nazwa>`. W wywołaniu nie ma ścieżki ani polecenia, jest tylko nazwa. Plik listy jest czytany z `origin/main` przy każdym wywołaniu, więc nowy krok nie wymaga `self-update`.

| Pole | Znaczenie |
|---|---|
| `ct` | CT z `[apps] cts`, tekstem, np. `"101"` |
| `action` | `copy` albo `remove` |
| `src` | Plik albo katalog |
| `dest` | Tylko `copy`: nowe miejsce; nie może istnieć, a jego katalog nadrzędny musi |
| `not_before` | Opcjonalnie: najwcześniejszy dzień wykonania, `RRRR-MM-DD` |
| `same_as` | Opcjonalnie, tylko `remove`: plik w `src` → plik, który musi mieć tę samą treść (`cmp`, wypisuje tylko wynik). Inna treść = odmowa |

Każde inne pole unieważnia wpis.

- **Ścieżki.** Tylko poniżej `/opt/<stos>/`, gdzie stos jest w `[apps]`; nigdy sam katalog stosu, `..`, wzorzec ani droga przez link symboliczny. Poza tym zamknięta lista w kodzie: dawny stos `/opt/immich-power-tools` w CT 101 ([HOM-2209](https://linear.app/pawel-linkshell-homelab/issue/HOM-2209)) i pliki `/opt/vaultwarden/docker-compose.yml.bak*` w CT 109, tylko `remove` ([HOM-2097](https://linear.app/pawel-linkshell-homelab/issue/HOM-2097)).
- **`remove`** przenosi `src` do `/opt/.pve-op-one-off/<nazwa>-<czas>` w tym samym CT (katalog roota, `0700`). Niczego nie kasuje, więc nie zwalnia miejsca, a plik z sekretem dalej tam leży. Kasowanie tej kopii: [HOM-2266](https://linear.app/pawel-linkshell-homelab/issue/HOM-2266).
- **`copy`** robi `cp -a` najpierw do tego samego katalogu, a potem jedną zmianą nazwy ustawia kopię w `dest`. Właściciel i tryb zostają. Limit 10 minut.
- **Raz.** Przed zmianą `pve-op` zapisuje krok w `/var/lib/pve-op/one-off/<nazwa>.json`. Kolejne wywołanie niczego nie zmienia i podaje, kiedy krok się wykonał. Zapis bez końca (błąd w połowie) albo nieczytelny oznacza odmowę, a pod użytą nazwą nie da się wykonać innego kroku.
- **`one-off-rollback`** działa z tego zapisu, bez limitu 24 h i także po błędzie w połowie. Po `remove` pliki wracają; gdy stare miejsce jest znów zajęte, odmowa. Po `copy` kopia trafia do `/opt/.pve-op-one-off/<nazwa>-<czas>-undone`, więc późniejsze zmiany w niej nie giną. Potem krok można wykonać ponownie.
- **Nocna renowacja (05:20)** nie wykonuje tych kroków: nie zna tych operacji, zmiana `jednorazowe.json` daje w niej tylko komentarz w PR, a wywołujący `renowacja` nie ma ich w `ops`.
- `pve-op` nie zatrzymuje kontenerów i nie sprawdza, czy któryś używa `src`. To sprawdza autor PR z wpisem.

### ASUS (`asus-poweroff`)

ASUS (PVE `pbs` + PBS) wyłącza się co noc sam (`pbs-poweroff` po backupie Immicha, [`.ai/platform/services/nightly-backup/kod`](../../nightly-backup/kod)). `asus-poweroff` służy do wyłączenia go po pracy w dzień (np. po ręcznym WoL) bez przełącznika. Używa tej samej ścieżki co `pbs-poweroff`: klucza `/root/.ssh/pbs-poweroff-auto` z wymuszonym poleceniem `poweroff` na ASUS-ie.

Między 01:00 a 04:47 `asus-poweroff` jest zawsze odrzucany: budzenie startuje o 01:00, a gdy PBS odpowie wcześnie, usługa budzenia już się skończyła i warunki niżej by przeszły przed vzdumpem o 02:00 ([HOM-1487](https://linear.app/pawel-linkshell-homelab/issue/HOM-1487)).

Warunek wstępny `pbs-idle` (w kodzie), wszystkie punkty muszą być spełnione:

1. `wake-pbs-for-backup.service` i `immich-library-backup.service` nie działają;
2. na `pve` nie działa `vzdump` (`wait-for-vzdump 0`, ten sam skrypt co w nocy);
3. PBS odpowiada i nie ma uruchomionych zadań: `proxmox-backup-client task list` z danymi z `/etc/proxmox-backup/immich-backup.env` (plik czyta tylko `pve-op`, wartości nie trafiają do wyjścia ani logu). PBS nie odpowiada → odmowa (ASUS pewnie już wyłączony).

Ograniczenie: konto `immich-backup@pbs` widzi swoje zadania (backupy z Lenovo i Immicha). Zadania uruchamiane przez sam PBS (weryfikacja, garbage collection, prune z harmonogramu) mogą nie być widoczne. Pełny podgląd wymaga osobnego tokenu z rolą `Audit` na `pve` (osobne zadanie, jeśli okaże się potrzebny).

### Pliki zdań HA (`ha-zdania`)

Słownik głosu `glos` generuje dwa pliki dla Home Assistanta w `.ai/modules/glos/kod/ha-zdania/`. HA nie ma API do zapisu plików konfiguracji ([HOM-421](https://linear.app/pawel-linkshell-homelab/issue/HOM-421)), więc po scaleniu wgrywa je `ssh pve-op ha-zdania` ([HOM-617](https://linear.app/pawel-linkshell-homelab/issue/HOM-617)) przez agenta QEMU w VM 100 (`qm guest exec`, `pvesh … agent/file-read|file-write`):

| Plik w repo | Plik w HA OS (`/config` HA) |
|---|---|
| `ha-zdania/pl/homelab.yaml` | `/mnt/data/supervisor/homeassistant/custom_sentences/pl/homelab.yaml` |
| `ha-zdania/intent_script.yaml` | `/mnt/data/supervisor/homeassistant/intent_script.yaml` |

Kolejność: pobranie `main`, odczyt sum sha256 obu plików w VM 100 (brak pliku albo agenta → błąd, nic nie zapisane), zapis tylko zmienionych plików z kopią poprzedniej treści, ponowne sprawdzenie sum, `docker restart homeassistant` w HA OS. Gdy oba pliki są aktualne, wynik `unchanged` i HA się nie restartuje. Gdy suma po zapisie się nie zgadza, HA się nie restartuje. Składnię YAML sprawdza wcześniej `test_slownik.py` w CI. Lista plików, ścieżki i restart są w kodzie; polityka ma tylko `[ha_zdania] allowed`.

### Workflow `host-op`

Zadanie z operacją root na `pve` (np. „zrestartuj Caddy w CT 104”, „zaktualizuj pakiety w CT 103”) agent zleca przez workflow `host-op` w Orce (`.ai/orca/workflows/host-op.yaml`). Agent tylko planuje. Operacje wykonuje krok-polecenie, a `pve-op` i tak sprawdza wszystko po swojej stronie.

1. **Plan** (agent): JSON z operacjami `pve-op` (najwyżej 5), przy każdej uzasadnienie. Agent czyta stan przez `pve-diag`. Nie ma `ssh`, bo blokuje go bramka Jev. Czego nie da się zrobić przez `pve-op`, zostawia Tobie (poziom 3).
2. **Sprawdzenie planu** (polecenie): `hostop.py validate` sprawdza format, listę operacji, liczbę i składnię argumentów (bez `;`, `$(…)`, `/`, opcji zaczynających się od `-`) i usuwa starszy plik recenzji, żeby liczyła się tylko recenzja napisana po sprawdzeniu. Potem `hostop.py jev` ocenia ryzyko każdej operacji wobec celu. Jev na razie działa **w trybie cienia**: wynik trafia do przebiegu, ale nie blokuje, dopóki nie zmierzymy go na prawdziwych planach.
3. **Recenzja** (osobny agent): macierz PASS/FAIL. Czy każda operacja jest potrzebna, czy cele są właściwe, czy plan omija okna i listę zakazanych, czy przed ryzykowną zmianą jest snapshot. Werdykt jest przypięty do skrótu SHA-256 planu.
4. **Wykonanie** (polecenie): `hostop.py execute` sprawdza plan jeszcze raz i wymaga recenzji PASS dla tego samego skrótu. Plan zmieniony po recenzji nie zostanie wykonany. Potem wywołuje `ssh pve-op <op> <arg…>` po kolei i zatrzymuje się na pierwszym błędzie.
   Przed każdą operacją zapisuje na dysk intencję (skrót planu, numer operacji, `op`, argumenty), po niej wynik (kod wyjścia), w dzienniku `host-op-journal.jsonl` w katalogu git przebiegu (HOM-530). Ponowne `execute` tego samego planu pomija operacje zakończone sukcesem i powtarza tę, która zwróciła błąd. Jeśli jakaś operacja ma intencję bez wyniku (proces padł w jej trakcie), `execute` niczego nie uruchamia, także po przepisaniu planu, i kończy się kodem 3, „skutek nieznany”. Wtedy sprawdzasz stan hosta i usuwasz dziennik. Status planu i każdej operacji trafia do `host-op-result.json` i do raportu.
5. **Weryfikacja i raport** (agent): wynik każdego wywołania, stan z `pve-diag`, co zostaje dla Ciebie. W trybie cienia raport mówi wprost, że nic się nie zmieniło. Raport to odpowiedź agenta w przebiegu (`python3 .ai/platform/engine/orca/kod/rejestr.py tekst <id>`), bez osobnego pliku.

Pierwszy przebieg na żywo (`6a821a2f`, 2026-11-08, $1.03): `status` → `restart 104 caddy.service` → `status`. Plan, sprawdzenie, recenzja i wykonanie przeszły, a `pve-op` zapisał restart w trybie cienia (`shadow: would run`).

`hostop.py` leży w `/usr/local/lib/host-op/` w CT 104 (root, `python3 -I`). Instaluje go `homelab-repo-sync` z obiektu git `origin/main`, jak bramkę Jev, więc agent w przebiegu nie podmieni sprawdzeń. Testy: `python3 .ai/orca/host-op/test_hostop.py`.

### Testy

`python3 .ai/platform/services/pve-op/kod/test_pve_op.py` (uruchamia go też `run_checks.py` przy zmianie `.ai/platform/services/pve-op/kod/`): 136 groźnych wywołań (składnia powłoki, obfuskacja, wstrzykiwanie opcji, `..`, zakazane cele i usługi, pora dnia), 30 000 losowych żądań sprawdzanych w trzech porach dnia (każde przepuszczone polecenie musi mieścić się w polityce) oraz tryby, wyłącznik, limit dzienny, blokada i warunki wstępne. Dla `deploy`: ok. 60 złośliwych manifestów (ścieżki, uprawnienia, usługi, cele, nieznane klucze) i przebiegi na prawdziwym repo git w katalogu tymczasowym (instalacja, brak zmian, kopia, link symboliczny w repo i na hoście, gałąź inna niż `main`, warunek wstępny restartu, błąd restartu). Manifesty w repo sprawdza `.ai/platform/engine/checks/kod/check_manifests.py`. Wynik przy tym PR: 0 przepuszczonych ataków.

HOM-130 dodał: groźne wywołania nowych operacji (wstrzykiwanie, ścieżki, `.env`, stosy spoza listy, `mkdir-app` poza CT 101) sprawdzane w planie, przez `can-i` i przez prawdziwe wywołanie w trybie `enforce` (0 przepuszczonych, nic nie zostało uruchomione); 78 złośliwych manifestów stosów (sekrety, katalogi danych, ścieżki, uprawnienia, usługi); `app-deploy` na prawdziwym repo git (instalacja z właścicielem 1000, kopia, brak zmian, przywrócenie po błędzie `config`, kontener bez stanu `running`, brak katalogu, link symboliczny, katalog roota); filtr sekretów w `diag config`; warunek `pbs-idle` (każdy powód odmowy, hasło PBS nie trafia do logu); `can-i` bez skutków ubocznych.

HOM-2011 dodał izolację wywołujących: klucz stosu `firefly` nie wdroży `paperless`, a wywołujący nieznany, bez nazwy lub ze złą nazwą nie wykona żadnej z operacji zmieniających; próby podania nazwy w żądaniu i w zmiennych; operacje na całym CT; tryb próbny niczego nowego nie blokuje i nie znosi starych odmów.

HOM-2249 dodał testy `one-off`: prawdziwe `cp`, `mv`, `find` i `realpath` w katalogu udającym CT, złe wpisy listy, linki symboliczne, drugie wywołanie, błąd w połowie i wycofanie, brak treści w `one-off-diff`, okna czasowe i renowacja, która nie wykonuje kroków.

HOM-286 dodał testy `self-update`: stała lista plików w kodzie, instalacja z kopią i wierszem na kafelku, brak zmian, `self-update-diff` bez zapisu, błąd testów nowej wersji (nic nie podmienione), błąd `help` po podmianie (powrót, także usunięcie pliku, którego wcześniej nie było), odrzucenie pliku, który się nie kompiluje, nie jest Pythonem albo polityki bez `[targets]`, tryb cienia, link symboliczny na hoście, wyłącznik w polityce, okno backupu, `can-i`, prawdziwe uruchomienie testów w katalogu tymczasowym.

## Aktualizacja `pve-op` i `policy.toml`

Od HOM-286 po merge'u PR ze zmianą w `.ai/platform/services/pve-op/kod/` agent uruchamia `ssh pve-op self-update` ([opis](#aktualizacja-samego-siebie-self-update)). `self-update` bierze `pve-op`, `policy.toml` i testy z katalogu komponentu (`.ai/platform/services/pve-op/kod/`, przed HOM-1793 `deploy/pve-op/`), HOM-1706. Ręcznie (właściciel, poziom 3) tylko pierwszą wersję z `self-update`, albo gdy `self-update` jest wyłączony lub zepsuty. Na `pve` jako root; pierwsze polecenie pobiera `main` do lustra `pve-op`:

```bash
pve-op deploy-diff update-report
G="git --git-dir=/var/lib/pve-op/repo.git"
$G show refs/remotes/origin/main:.ai/platform/services/pve-op/kod/pve-op      | install -m 0755 /dev/stdin /usr/local/sbin/pve-op
$G show refs/remotes/origin/main:.ai/platform/services/pve-op/kod/policy.toml | install -m 0644 /dev/stdin /etc/pve-op/policy.toml
pve-op help | tail -4
```

## Instalacja (wykonana 2026-11-08, tryb cienia)

Pliki zawsze z `origin/main` (obiekt git), nigdy z katalogu roboczego. Tak samo przy aktualizacji `pve-op` i `policy.toml` (dziś poziom 3; tryb w `/etc/pve-op/mode` zostaje bez zmian).

```bash
# pve (root)
useradd --system --create-home --shell /bin/sh pve-agent      # bez hasła, logowanie tylko kluczem
install -d -m 0755 /etc/pve-op
git -C <klon repo> show origin/main:.ai/platform/services/pve-op/kod/pve-op      | install -m 0755 /dev/stdin /usr/local/sbin/pve-op
git -C <klon repo> show origin/main:.ai/platform/services/pve-op/kod/policy.toml | install -m 0644 /dev/stdin /etc/pve-op/policy.toml
echo shadow > /etc/pve-op/mode

cat > /etc/sudoers.d/pve-agent <<'EOF'
Defaults:pve-agent env_keep += "SSH_ORIGINAL_COMMAND SSH_CLIENT"
Defaults:pve-agent !use_pty
pve-agent ALL=(root) NOPASSWD: /usr/local/sbin/pve-op --ssh
pve-agent ALL=(root) NOPASSWD: /usr/local/sbin/pve-op --ssh --caller platform
pve-agent ALL=(root) NOPASSWD: /usr/local/sbin/pve-op --ssh --caller renowacja
EOF
chmod 440 /etc/sudoers.d/pve-agent && visudo -c

# /home/pve-agent/.ssh/authorized_keys: osobny klucz dla CT 103, CT 104 i laptopa, każdy tylko z adresu swojego miejsca
command="sudo -n /usr/local/sbin/pve-op --ssh --caller platform",restrict,from="192.168.51.15" ssh-ed25519 AAAA… pve-op@ct103
command="sudo -n /usr/local/sbin/pve-op --ssh --caller platform",restrict,from="192.168.51.16" ssh-ed25519 AAAA… pve-op@ct104
command="sudo -n /usr/local/sbin/pve-op --ssh --caller platform",restrict,from="192.168.51.28" ssh-ed25519 AAAA… pve-op@laptop-wsl
```

`sudo` porównuje argumenty dokładnie, więc wiersz sudoers z nazwą musi być na miejscu, zanim nazwa trafi do `authorized_keys`; inaczej klucz przestaje działać. Nazwy (`--caller`) to stan docelowy: na `pve` dopisuje je właściciel po scaleniu HOM-2011, instalacja z 2026-11-08 ich nie miała. Wiersz bez nazwy można usunąć, gdy mają ją wszystkie klucze.

Klucze: CT 103 `~claude/.ssh/id_ed25519_pve_op`, CT 104 `~dev/.ssh/id_ed25519_pve_op`, laptop właściciela w WSL `~pawel/.ssh/id_ed25519_pve_op` ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714); działa tylko w domu, z adresu `192.168.51.28`). We wszystkich wpis `Host pve-op` w `~/.ssh/config` (`HostName 192.168.51.10`, `User pve-agent`, `StrictHostKeyChecking yes`; w CT 104 klucz hosta `pve` w `~/.ssh/known_hosts.pve-op`, wpisany z samego `pve`).

W CT 103 Claude Code ma w ustawieniach zarządzanych ([`.ai/platform/engine/claude-code/kod`](../../../engine/claude-code/kod/README.md)) regułę `allow` dla `Bash(ssh pve-op:*)` i `deny` dla `Bash(ssh pve-op -*)` oraz `Bash(ssh -* pve-op*)`: opcja ssh po nazwie hosta (np. `-o ProxyCommand=…`) uruchomiłaby polecenie lokalnie z pominięciem zatwierdzania.

Kafelek Homepage czyta `GET http://192.168.51.10:8765/api/pve-op` z `claude-gate` (po zmianie `claude-gate.py`: `ssh pve-op deploy claude-gate`).

## Awaryjnie

- `touch /etc/pve-op/disabled` na `pve`: każda operacja kończy się odmową (kod 3).
- `rm /etc/sudoers.d/pve-agent` albo usunięcie klucza z `/home/pve-agent/.ssh/authorized_keys`: brak dostępu.
