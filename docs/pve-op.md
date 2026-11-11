# pve-op: operacje root dla agentów

> **Stan:** wdrożone na `pve` 2026-11-08 ([HOM-82](https://linear.app/pawel-linkshell-homelab/issue/HOM-82)), od 2026-11-11 w trybie **enforce**: zmiany z zamkniętej listy wykonują się naprawdę ([HOM-90](https://linear.app/pawel-linkshell-homelab/issue/HOM-90)). Wcześniej 3 dni trybu cienia: 10 zmian ocenionych poprawnie, 14 słusznych odmów. Operacja `deploy` (instalacja plików z repo według manifestu) jest w kodzie od PR 2; działa po jednorazowej konfiguracji lustra repo na `pve` ([niżej](#wdrozenie-z-repo-deploy)).

`pve-op` to program na hoście `pve`, który wykonuje jako root **tylko operacje z zamkniętej listy**. Agent (CT 103 albo CT 104) łączy się osobnym kluczem SSH z wymuszonym poleceniem. Nie dostaje powłoki, więc nie przechodzi przez [claude-gate](https://github.com/pawellinkshell/homelab/tree/main/deploy/claude-gate) ani przez klikanie „zezwól”. Dowolny root (poziom 3) zostaje jak dziś: przełącznik na Homepage i zatwierdzanie każdego polecenia.

Kod, polityka i instalacja: [`deploy/pve-op`](https://github.com/pawellinkshell/homelab/tree/main/deploy/pve-op).

## Warstwy ochrony

1. **Znaki.** Każdy argument pasuje do `[A-Za-z0-9][A-Za-z0-9._@:-]*` (tylko ASCII, jedna spacja między argumentami). Wyjątki: dokładnie `--since` i `--lines`. Średnik, `$( )`, cudzysłowy, `|`, ukośnik, znaki spoza ASCII i nowa linia kończą się odmową, zanim cokolwiek zostanie sprawdzone dalej.
2. **Bez powłoki.** Polecenia są listami argumentów (`subprocess` bez `shell=True`), z pustym środowiskiem (`PATH`, `LANG`). Python startuje z `-I`, więc zmienne `PYTHON*` i katalog roboczy nie mają wpływu.
3. **Lista dozwolonych** (`/etc/pve-op/policy.toml`, z repo): które cele, które usługi i jakie operacje.
4. **Lista zakazanych** (w kodzie, polityka jej nie zmienia), sprawdzana po dopasowaniu listy dozwolonych:
    - okno backupu **01:55–04:47**: żadna operacja, także odczyt;
    - CT 101 (wszystkie aplikacje) i CT 102 (DNS całej sieci): zmiany tylko w nocy **23:00–06:00**, poza snapshotem;
    - usługi chronione nigdy nie są uruchamiane ani restartowane: `claude-gate`, `pve-op`, `claude-rc` (sesja agenta), `ssh`/`sshd`, sieć, klaster i proxy PVE, `pve-firewall`, `lxc`, PBS;
    - VM (Home Assistant): tylko snapshot;
    - `pct`/`qm` tylko `exec` i `snapshot` (nigdy `destroy`, `rollback`, `delsnapshot`, `stop`, `set`);
    - żaden argument nie zawiera `..` ani nie zaczyna się od `/`.
5. **Tryb, limit, blokada.** Tryb cienia jest domyślny. Limit zmian na dzień (20). Jedna operacja zmieniająca naraz. Warunki wstępne (np. brak aktywnego przebiegu Cezara przed restartem `cezar`).
6. **Dostęp.** Klucz tylko z `192.168.51.15` i `.16` (`from=`, `restrict`), konto `pve-agent` bez hasła, `sudo` tylko na `/usr/local/sbin/pve-op --ssh`.

## Operacje i model zagrożeń

| Operacja | Poziom | Co może pójść źle | Czy da się cofnąć | Warunki wstępne i limity |
|---|---|---|---|---|
| `help`, `recent [N]` | 0 | Ujawnienie listy operacji i logu `pve-op` (log nie zawiera wyjścia poleceń) | — | Brak; działa też w oknie backupu |
| `status <cel> <usługa>` | 0 | Ujawnienie stanu usługi | — | Usługa z listy odczytu celu; poza oknem backupu |
| `logs <cel> <usługa> [--since 30m, 2h, 1d] [--lines N]` | 0 | Dziennik usługi może zawierać dane wrażliwe (np. adresy, nazwy plików); agent je zobaczy | — | Usługi z listy odczytu (bez usług z sekretami w logach); maks. 500 linii; poza oknem backupu |
| `run-unit <cel> <usługa>` | 1 | Jednorazowa usługa zrobi to, co zawsze robi: `update-report` wyśle raport, `cezar-repo-sync` pobierze `main`, `cezar-npm-update` zaktualizuje CLI agentów | Zwykle nie trzeba; skutki jak przy uruchomieniu z timera | Tylko usługi z `run_units`; `cezar-npm-update` tylko bez aktywnego przebiegu Cezara; limit dzienny |
| `restart <cel> <usługa>` | 1 | Przerwa w usłudze na kilka sekund; usługa może nie wstać (zły plik konfiguracji) | Tak, kolejny restart albo poziom 3. Diagnoza: `status`, `logs` | Tylko `restart_units`; `cezar` tylko bez aktywnego przebiegu; AdGuard tylko w nocy; limit dzienny |
| `snapshot <gość> <nazwa>` | 1 | Zajęcie miejsca na `local-lvm`; snapshot CT z punktem montowania poza magazynem PVE się nie uda (błąd, bez zmian) | Tak, usunięcie snapshotu (poziom 3, właściciel). `pve-op` nie usuwa i nie przywraca snapshotów | Nazwa dostaje prefiks `pveop-`; limit dzienny |
| `deploy-diff <komponent>` | 0 | Pobranie `main` z GitHuba do lustra na `pve`; agent widzi, które pliki różnią się od repo (bez treści) | — | Komponent z listy `[deploy]`; poza oknem backupu; nie liczy się do limitu |
| `deploy <komponent>` | 2 | Plik z repo (po merge'u) psuje usługę; plik usługi systemd albo skrypt działa jako root, więc **zatwierdzeniem jest merge PR**. Restart usług z manifestu = krótka przerwa | Tak: poprzednie wersje plików w `/var/lib/pve-op/backup/<komponent>/` (przywrócenie: PR z cofnięciem i ponowny `deploy`, albo właściciel ręcznie) | Pliki tylko z `origin/main` (obiekt git), tylko do katalogów z listy w kodzie, lista zakazanych w kodzie, CT 101 i 102 tylko w nocy, warunki wstępne restartu (`cezar-idle`), limit dzienny |
| `apt-upgrade <ct>` | 1 | Nowa wersja pakietu może zmienić działanie usługi; restart usług przez skrypty pakietów (w CT 101 np. Docker = przerwa we wszystkich aplikacjach) | Częściowo: snapshot przed aktualizacją (zalecany krok planu) i rollback przez właściciela | Tylko CT z `apt_upgrade`; tylko `upgrade` (bez `dist-upgrade`, bez usuwania pakietów), zachowanie lokalnych plików konfiguracji; CT 101 i 102 tylko w nocy; limit dzienny |

Czego `pve-op` celowo **nie** robi (poziom 3, właściciel): `deploy` samego `pve-op` i `claude-gate`, `rollback`, `delsnapshot`, `destroy`, `stop`, zmiany sieci, firewalla, storage, użytkowników, tokenów i ACL PVE, `sudoers`, `authorized_keys`, plików `claude-gate` i `pve-op`, aktualizacja samego hosta `pve`.

## Tryb cienia

Plik `/etc/pve-op/mode`: `shadow` (domyślnie, także gdy pliku nie ma albo ma inną treść) albo `enforce`.

- Odczyt (`status`, `logs`) wykonuje się zawsze.
- Zmiana w trybie cienia: `pve-op` sprawdza wszystko (listy, okna czasowe, limit, warunki wstępne), wypisuje `shadow: would run: …` i zapisuje decyzję w logu, ale nic nie wykonuje. Właściciel robi tę czynność jak dziś (poziom 3).
- Od 2026-11-11 obowiązuje `enforce` (decyzja właściciela, [HOM-90](https://linear.app/pawel-linkshell-homelab/issue/HOM-90)). Powrót do cienia: `echo shadow > /etc/pve-op/mode` na `pve` (poziom 3).

## Log i kody wyjścia

Każde wywołanie zapisuje linię JSON w `/var/log/pve-op.jsonl`: czas, adres wywołującego, żądanie, tryb, decyzja (`executed`, `shadow`, `denied`), kod wyjścia, polecenia. Wyjście poleceń nie trafia do logu.

Kody wyjścia: `0` OK (także cień), `2` błędne żądanie, `3` odmowa, `4` niespełniony warunek wstępny, inne = kod polecenia (`124` = przekroczony czas).

## Kafelek na Homepage

Grupa **AI** → **pve-op**: tryb (cień / wykonuje / wyłączony), liczba zmian dziś wobec limitu i 3 ostatnie operacje (kto, co, decyzja). Źródło: `pve-op` po każdym wywołaniu zapisuje `/var/lib/pve-op/summary.json` (`0644`, bez wyjścia poleceń), a `claude-gate` udostępnia go jako `GET http://192.168.51.10:8765/api/pve-op`.

## Kopia i aktualizacje

- **Kopia:** kod i polityka są w repo; na `pve` jedyny stan to log `/var/log/pve-op.jsonl` i licznik. Host `pve` nie jest w `vzdump`, a utrata logu nie psuje działania, więc nie ma osobnej kopii.
- **Kopia `deploy`:** przed nadpisaniem pliku `pve-op` zapisuje jego poprzednią wersję w `/var/lib/pve-op/backup/<komponent>/<czas>-<commit>/` (ostatnie 10 wdrożeń na komponent, plik `modes.txt` z uprawnieniami). Lustro repo `/var/lib/pve-op/repo.git` da się odtworzyć z GitHuba.
- **Aktualizacje:** Python, `git` i system przychodzą z aktualizacjami hosta `pve` (okno serwisowe, [Aktualizacje](aktualizacje.md)). Nowa wersja `pve-op` albo polityki: po merge'u PR instalacja z `origin/main` przez właściciela (poziom 3, przełącznik), bo `deploy` nie aktualizuje samego siebie.

## Wyłącznik awaryjny

- `touch /etc/pve-op/disabled` na `pve`: każda operacja kończy się odmową (kod 3).
- Całkowicie: usunąć klucz z `/home/pve-agent/.ssh/authorized_keys` albo plik `/etc/sudoers.d/pve-agent`.

## Wdrożenie z repo (`deploy`)

Po merge'u PR agent instaluje zmienione pliki sam, bez przełącznika:

```bash
ssh pve-op deploy-diff cezar   # co się różni (new / changed / mode / same), nic nie zmienia
ssh pve-op deploy cezar        # instalacja, daemon-reload, restart usług z manifestu, sprawdzenie
```

**Skąd pliki.** `pve-op` pobiera gałąź `main` z GitHuba do własnego lustra `/var/lib/pve-op/repo.git` (root) kluczem wdrożeniowym tylko do odczytu (`/etc/pve-op/deploy_key`). Adres repo jest wpisany w kod. Pliki czyta z obiektu git, nigdy z katalogu roboczego agenta, więc instaluje tylko to, co przeszło przez merge. Linki symboliczne i submoduły w repo są odrzucane.

**Manifest.** `deploy/<komponent>/manifest.json` w repo: cele (`pve` albo numery CT), pliki (`src` w katalogu komponentu, `dest`, `mode`) i usługi (`restart` przy zmianie pliku, `enable` dla timerów). Komponent musi być na liście `[deploy]` w `policy.toml`. Przykład: [`deploy/cezar/manifest.json`](https://github.com/pawellinkshell/homelab/blob/main/deploy/cezar/manifest.json).

| Komponent | Cel | Usługi |
|---|---|---|
| `cezar` | CT 104 | restart `cezar` (tylko bez aktywnego przebiegu) i `caddy` przy zmianie ich plików; timery `cezar-npm-update`, `cezar-repo-sync` |
| `update-report` | `pve` | timer `update-report` |
| `glances` | `pve` | restart `glances-api@192.168.51.10` |
| `vzdump-check` | `pve` | timer `vzdump-check`; nakładka na `immich-library-backup.service` bez restartu |
| `nightly-backup` | `pve` | timer `wake-pbs-for-backup`; hook `vzdump`, usługa i skrypty backupu Immicha, wyłączanie ASUS-a; bez restartu (usługi jednorazowe) |
| `unattended-upgrades` | CT 101–104 | restart timerów `apt-daily*`; **tylko w nocy** (CT 101 i 102) |

Poza `deploy`: `pve-op` i `claude-gate` (lista zakazanych w kodzie), Homepage i inne stosy Dockera w CT 101 (osobna operacja w przyszłości), pliki w CT 103 (`cezar-api`), bramka Jev w CT 104 (instaluje ją `cezar-repo-sync`).

**Ograniczenia w kodzie** (manifest ani polityka ich nie zmieni):

- `dest` tylko w `/usr/local/sbin/`, `/usr/local/bin/`, `/usr/local/lib/<katalog>/`, `/etc/systemd/system/` (pliki `.service`/`.timer` i nakładki `<usługa>.d/*.conf`), `/etc/caddy/`, `/etc/apt/apt.conf.d/`;
- nigdy: `sudoers`, `authorized_keys`, `.ssh`, pliki `pve-op`, `claude-gate`, bramki Jev, `cezar-auth.env`, biblioteki Pythona, katalogi `.wants`/`.requires`, usługi chronione (`ssh`, sieć, klaster PVE…);
- uprawnienia bez setuid/setgid i bez zapisu dla wszystkich; właściciel zawsze `root:root`;
- na hoście odmowa, gdy na ścieżce jest link symboliczny; w CT ścieżka musi się rozwiązywać sama na siebie (`realpath`);
- `restart` tylko dla usług z `restart_units` w polityce albo takich, których plik instaluje ten manifest; `enable` tylko dla tych drugich.

**Przebieg:** pobranie `main` → walidacja manifestu → porównanie treści i uprawnień z celem → warunki wstępne → (cień: tylko wypis) → kopia starych plików → zapis (plik tymczasowy i podmiana) → `daemon-reload` przy zmianie plików systemd → `enable --now` → `restart` → `is-active`. Niezmienione pliki nie powodują restartu.

### Jednorazowa konfiguracja (właściciel, poziom 3)

Na `pve` jako root, po instalacji nowego `pve-op` i `policy.toml` z `origin/main` ([instalacja](https://github.com/pawellinkshell/homelab/tree/main/deploy/pve-op#instalacja-wykonana-2026-11-08-tryb-cienia)):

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

## Workflow Cezara `host-op`

Zadanie z operacją root na `pve` (np. „zrestartuj Caddy w CT 104”, „zaktualizuj pakiety w CT 103”) agent zleca Cezarowi workflow `host-op` ([`.ai/cezar/workflows/host-op.yaml`](https://github.com/pawellinkshell/homelab/blob/main/.ai/cezar/workflows/host-op.yaml)). Agent tylko planuje. Operacje wykonuje krok-polecenie, a `pve-op` i tak sprawdza wszystko po swojej stronie.

1. **Plan** (agent): JSON z operacjami `pve-op` (najwyżej 5), przy każdej uzasadnienie. Agent czyta stan przez `pve-diag`. Nie ma `ssh`, bo blokuje go bramka Jev. Czego nie da się zrobić przez `pve-op`, zostawia Tobie (poziom 3).
2. **Sprawdzenie planu** (polecenie): `hostop.py validate` sprawdza format, listę operacji, liczbę i składnię argumentów (bez `;`, `$(…)`, `/`, opcji zaczynających się od `-`) i usuwa starszy plik recenzji, żeby liczyła się tylko recenzja napisana po sprawdzeniu. Potem `hostop.py jev` ocenia ryzyko każdej operacji wobec celu. Jev na razie działa **w trybie cienia**: wynik trafia do przebiegu, ale nie blokuje, dopóki nie zmierzymy go na prawdziwych planach.
3. **Recenzja** (osobny agent): macierz PASS/FAIL. Czy każda operacja jest potrzebna, czy cele są właściwe, czy plan omija okna i listę zakazanych, czy przed ryzykowną zmianą jest snapshot. Werdykt jest przypięty do skrótu SHA-256 planu.
4. **Wykonanie** (polecenie): `hostop.py execute` sprawdza plan jeszcze raz i wymaga recenzji PASS dla tego samego skrótu. Plan zmieniony po recenzji nie zostanie wykonany. Potem wywołuje `ssh pve-op <op> <arg…>` po kolei i zatrzymuje się na pierwszym błędzie.
5. **Weryfikacja i raport** (agent): wynik każdego wywołania, stan z `pve-diag`, co zostaje dla Ciebie. W trybie cienia raport mówi wprost, że nic się nie zmieniło. Raport to odpowiedź agenta w przebiegu (`cezar-api show <id>`), bez osobnego pliku.

Pierwszy przebieg na żywo (`6a821a2f`, 2026-11-08, $1.03): `status` → `restart 104 caddy.service` → `status`. Plan, sprawdzenie, recenzja i wykonanie przeszły, a `pve-op` zapisał restart w trybie cienia (`shadow: would run`).

`hostop.py` leży w `/usr/local/lib/host-op/` w CT 104 (root, `python3 -I`). Instaluje go `cezar-repo-sync` z obiektu git `origin/main`, jak bramkę Jev, więc agent w przebiegu nie podmieni sprawdzeń. Testy: `python3 .ai/cezar/host-op/test_hostop.py`.

## Testy

`python3 deploy/pve-op/test_pve_op.py` (uruchamia go też `run_checks.py` przy zmianie `deploy/pve-op/`): ok. 80 ataków (składnia powłoki, obfuskacja, wstrzykiwanie opcji, `..`, zakazane cele i usługi, pora dnia), 30 000 losowych żądań sprawdzanych w trzech porach dnia (każde przepuszczone polecenie musi mieścić się w polityce) oraz tryby, wyłącznik, limit dzienny, blokada i warunki wstępne. Dla `deploy`: ok. 60 złośliwych manifestów (ścieżki, uprawnienia, usługi, cele, nieznane klucze) i przebiegi na prawdziwym repo git w katalogu tymczasowym (instalacja, brak zmian, kopia, link symboliczny w repo i na hoście, gałąź inna niż `main`, warunek `cezar-idle`, błąd restartu). Manifesty w repo sprawdza `scripts/checks/check_manifests.py`. Wynik przy tym PR: 0 przepuszczonych ataków.
