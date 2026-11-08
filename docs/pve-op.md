# pve-op: operacje root dla agentów

> **Stan:** wdrożone na `pve` 2026-11-08 w **trybie cienia** ([HOM-82](https://linear.app/pawel-linkshell-homelab/issue/HOM-82)). Odczyt działa, zmiany są tylko zapisywane. Ok. 2 tygodnie (do ok. 2026-11-22) porównania, potem decyzja o `enforce`.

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
| `apt-upgrade <ct>` | 1 | Nowa wersja pakietu może zmienić działanie usługi; restart usług przez skrypty pakietów (w CT 101 np. Docker = przerwa we wszystkich aplikacjach) | Częściowo: snapshot przed aktualizacją (zalecany krok planu) i rollback przez właściciela | Tylko CT z `apt_upgrade`; tylko `upgrade` (bez `dist-upgrade`, bez usuwania pakietów), zachowanie lokalnych plików konfiguracji; CT 101 i 102 tylko w nocy; limit dzienny |

Czego `pve-op` celowo **nie** robi (poziom 3, właściciel): `rollback`, `delsnapshot`, `destroy`, `stop`, zmiany sieci, firewalla, storage, użytkowników, tokenów i ACL PVE, `sudoers`, `authorized_keys`, plików `claude-gate` i `pve-op`, aktualizacja samego hosta `pve`.

## Tryb cienia

Plik `/etc/pve-op/mode`: `shadow` (domyślnie, także gdy pliku nie ma albo ma inną treść) albo `enforce`.

- Odczyt (`status`, `logs`) wykonuje się zawsze.
- Zmiana w trybie cienia: `pve-op` sprawdza wszystko (listy, okna czasowe, limit, warunki wstępne), wypisuje `shadow: would run: …` i zapisuje decyzję w logu, ale nic nie wykonuje. Właściciel robi tę czynność jak dziś (poziom 3).
- Po ok. 2 tygodniach porównanie w Linearze: co `pve-op` by zrobił, a co zrobił właściciel. Dopiero potem `enforce`.

## Log i kody wyjścia

Każde wywołanie zapisuje linię JSON w `/var/log/pve-op.jsonl`: czas, adres wywołującego, żądanie, tryb, decyzja (`executed`, `shadow`, `denied`), kod wyjścia, polecenia. Wyjście poleceń nie trafia do logu.

Kody wyjścia: `0` OK (także cień), `2` błędne żądanie, `3` odmowa, `4` niespełniony warunek wstępny, inne = kod polecenia (`124` = przekroczony czas).

## Kafelek na Homepage

Grupa **AI** → **pve-op**: tryb (cień / wykonuje / wyłączony), liczba zmian dziś wobec limitu i 3 ostatnie operacje (kto, co, decyzja). Źródło: `pve-op` po każdym wywołaniu zapisuje `/var/lib/pve-op/summary.json` (`0644`, bez wyjścia poleceń), a `claude-gate` udostępnia go jako `GET http://192.168.51.10:8765/api/pve-op`.

## Kopia i aktualizacje

- **Kopia:** kod i polityka są w repo; na `pve` jedyny stan to log `/var/log/pve-op.jsonl` i licznik. Host `pve` nie jest w `vzdump`, a utrata logu nie psuje działania, więc nie ma osobnej kopii.
- **Aktualizacje:** Python i system przychodzą z aktualizacjami hosta `pve` (okno serwisowe, [Aktualizacje](aktualizacje.md)). Nowa wersja `pve-op` albo polityki: po merge'u PR instalacja z `origin/main` (na razie poziom 3, przełącznik). Automatyczna instalacja przyjdzie z operacją `deploy` (PR 2 w HOM-82).

## Wyłącznik awaryjny

- `touch /etc/pve-op/disabled` na `pve`: każda operacja kończy się odmową (kod 3).
- Całkowicie: usunąć klucz z `/home/pve-agent/.ssh/authorized_keys` albo plik `/etc/sudoers.d/pve-agent`.

## Testy

`python3 deploy/pve-op/test_pve_op.py`: ok. 80 ataków (składnia powłoki, obfuskacja, wstrzykiwanie opcji, `..`, zakazane cele i usługi, pora dnia), 30 000 losowych żądań sprawdzanych w trzech porach dnia (każde przepuszczone polecenie musi mieścić się w polityce) oraz tryby, wyłącznik, limit dzienny, blokada i warunki wstępne. Wynik przy tym PR: 0 przepuszczonych ataków.
