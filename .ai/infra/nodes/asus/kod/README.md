# ASUS N550JK — Proxmox VE `pbs` i Proxmox Backup Server

> **Zakres:** host magazynu kopii zapasowych i maszyna do testów przywracania backupów z Lenovo.  
> **Adres hosta:** `192.168.51.14`  
> **Panel PVE:** `https://192.168.51.14:8006`  
> **Panel PBS:** `https://192.168.51.14:8007`  
> **Ważne:** `pbs` to nazwa węzła PVE. Usługa PBS działa **bezpośrednio na tym hoście** — pakiet `proxmox-backup-server` obok PVE, bez osobnej VM/CT (potwierdzone 2026-11-06, [HOM-23](https://linear.app/pawel-linkshell-homelab/issue/HOM-23)).

## Sprzęt i wersje

| Pole | Wartość zaobserwowana |
|---|---|
| Model | ASUS N550JK (kupiony w 2014) |
| CPU / GPU | Intel i7-4700HQ / GTX 850M |
| RAM / dysk systemowy | 16 GB / SSD Plextor 256 GB (system PVE i PBS) |
| Serwis | Wymieniona bateria BIOS i bateria główna, pasta PTM na CPU i GPU, wyczyszczony; stary dysk Hitachi odłączony po odzyskaniu danych |
| BIOS | `N550JK.210` |
| Proxmox VE | `9.2.25` |
| Proxmox Backup Server | `4.2.8-1` (pakiet na hoście, nie gość; 2026-11-06) |
| Jądro | `7.0.14-28-pve` |
| Router | ASUS RT-AX89X |
| Ethernet | Wbudowany port 1 Gb/s według właściciela |

Szybkie przejścia: [panel ASUS PVE](https://192.168.51.14:8006/#v1:0:=node%2Fpbs) · [panel ASUS PBS](https://192.168.51.14:8007) · [panel Lenovo PVE](https://pve.home:8006/#v1:0:=node%2Fpve).

Sprawdź wersje i topologię na żywo przed zmianą lub aktualizacją.

## Dysk i datastore

| Pole | Wartość zaobserwowana |
|---|---|
| Nośnik | WD USB 12 TB |
| System plików | ext4 |
| Datastore PBS | `wd12` |
| Ścieżka | `/mnt/datastore/wd12` |
| UUID | `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5` |

Na `wd12` trafiają backupy vzdump z Lenovo i osobny backup plików Immicha. UUID oraz ścieżkę potwierdź przed konserwacją; urządzenie USB może być ponownie wykryte pod inną nazwą. Nie odłączaj WD12 podczas zadań backupu, weryfikacji, prune ani garbage collection.

## WoL i wyłączanie

| Element | Konfiguracja |
|---|---|
| Interfejs | `nic0`, MAC `10:c3:7b:1b:fa:6a` |
| Wake-on-LAN | Obsługiwany i ustawiony na `g` |
| Jednostka startowa | `/etc/systemd/system/wol-nic0.service` |
| Nadajnik | Lenovo PVE `pve`, `192.168.51.10` |
| Adres broadcast | `192.168.51.255`, UDP `9` |

WoL został przetestowany i uruchomił laptop także przy zamkniętej klapie. ASUS i WD12 są podłączone do tej samej listwy. Gdy listwa jest wyłączona, WoL nie zadziała; przed WoL listwa musi być włączona (niżej). Czy WoL działa po przywróceniu prądu (bez włączania ASUS-a przyciskiem), sprawdza test z HOM-20 (niżej).

### Listwa i gniazdko Aqara (HOM-602)

Od 24.11.2026 zasilacz ASUS-a i dysk WD12 są na listwie przeciwprzepięciowej Brennenstuhl, a listwa jest wpięta w gniazdko Aqara Power Plug H2 **„ASUS Backup Power Plug RGB”** (przedpokój, encja `switch.aqara_power_plug_h2_eu_2`). Wyłączone gniazdko = brak prądu dla ASUS-a i WD12, więc WoL nic nie da.

Dlatego każde wybudzenie (nocne 01:00 i przycisk **Włącz**) idzie w tej kolejności:

1. `wake-pbs-for-backup` wywołuje webhook Home Assistanta, który umie tylko jedno: włączyć to gniazdko. Lenovo nie ma tokenu HA.
2. Czeka 20 s, aż zasilacz i karta sieciowa ASUS-a dostaną prąd.
3. Wysyła WoL; przy każdym ponowieniu WoL (co 30 s) znów włącza gniazdko. Nocne wybudzenie (start 01:00) powtarza to do 02:00, bo droga przez Matter do gniazdka bywa dłuższa niż 30 min ([HOM-1470](https://linear.app/pawel-linkshell-homelab/issue/HOM-1470)); przycisk **Włącz** próbuje 15 min.

Druga warstwa: ta sama automatyka w HA włącza gniazdko o 01:45 sama z siebie, nawet gdy Lenovo milczy. Brak pliku webhooka albo błąd HA nie blokuje kopii: skrypt zapisuje ostrzeżenie i wysyła WoL (gniazdko zwykle i tak jest włączone).

Identyfikator webhooka (`asus-listwa-wlacz-hom602-lenovo-wol`) jest wpisany w skrypt i w bramkę i nie jest sekretem: HA przyjmuje go tylko z sieci domowej, a jedyny skutek to włączenie listwy, czyli stan bezpieczny (HA i tak robi to o 01:45). Opcjonalny plik `/etc/asus-listwa/webhook` na Lenovo podmienia identyfikator. Automatykę zapisuje agent przez bramkę HA (operacja `bramka/listwa_asus`, `.ai/platform/engine/bramka/kod/ha_admin.py`); bramka sama buduje całość (stały identyfikator automatyki `hom602_asus_listwa`, tylko to gniazdko, tylko włączenie). Bez klikania w HA. Wynik w HA:

```yaml
alias: ASUS – włącz listwę przed wybudzeniem (HOM-602)
description: Zapisane przez bramkę agenta. Listwa z ASUS-em i WD12 w gniazdku Aqara.
mode: single
triggers:
  - trigger: webhook
    webhook_id: asus-listwa-wlacz-hom602-lenovo-wol
    allowed_methods: [POST]
    local_only: true
  - trigger: time
    at: "01:45:00"
conditions: []
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.aqara_power_plug_h2_eu_2
```

Nie wyłączaj gniazdka, gdy ASUS działa (WD12 na tej samej listwie, ryzyko uszkodzenia datastore).

### Gdy ASUS nie wstaje { #asus-nie-wstaje }

Objaw: `ssh pve-op logs pve wake-pbs-for-backup.service` kończy się błędem „PBS … nie odpowiedział w ciągu … minut”. Linia „HA przyjął włączenie gniazdka” **nie dowodzi**, że gniazdko jest włączone: Home Assistant odpowiada tak na każdy identyfikator webhooka.

Sprawdzenie na miejscu, poza 01:00–05:00. **Nigdy nie wyłączaj gniazdka ani listwy, gdy ASUS działa.**

1. [Historia gniazdka w Home Assistant](http://192.168.51.11/history?entity_id=switch.aqara_power_plug_h2_eu_2): włączone, wyłączone czy niedostępne i od kiedy.
2. Przy ASUS-ie: listwa i lampka zasilacza, kabel sieciowy i diody portu, zasilanie i kabel USB dysku WD12, to, co widać na ekranie.
3. Włącz ASUS-a przyciskiem zasilania i sprawdź [panel PBS](https://192.168.51.14:8007).
4. Wyłącz go przyciskiem **Wyłącz** na Homepage, poczekaj 5 minut i kliknij **Włącz**. To sprawdza WoL z prądem czuwania. WoL po odcięciu prądu sprawdza osobny test z HOM-20 (niżej).

Gdy nie ma czasu na diagnozę albo test się nie udaje: zostaw włączonego ASUS-a. Nocna kopia pójdzie i po sukcesie go wyłączy.

### Wyłączanie listwy po wyłączeniu ASUS-a ([HOM-20](https://linear.app/pawel-linkshell-homelab/issue/HOM-20))

Cel: zasilacz ASUS-a nie wisi pod prądem ok. 19 h na dobę (bateria stoi wtedy na 100%). Gniazdko wyłącza Lenovo, a nie HA:

1. Po poleceniu wyłączenia Lenovo uruchamia `listwa-asus-wylacz.service` (`.ai/platform/services/nightly-backup/kod/listwa-asus-wylacz`).
2. Skrypt czeka, aż ASUS milczy (brak pingu, brak portów 8007 i 22) przez 90 s, potem jeszcze 2 min, aż dysk WD12 się zatrzyma. Gdy ASUS znów odpowie, liczy od nowa; po 6 h się poddaje i listwa zostaje włączona.
3. Nigdy nie wyłącza w oknie 00:45–05:00 (czeka do 05:00) ani w trakcie budzenia (`wake-pbs-for-backup.service` lub przycisk **Włącz** w toku).
4. Tuż przed wyłączeniem sprawdza ciszę jeszcze raz i wywołuje drugi webhook HA, który umie tylko wyłączyć to gniazdko.

Automatykę wyłączającą zapisuje ta sama operacja bramki `bramka/listwa_asus` (identyfikator `hom020_asus_listwa_wylacz`, webhook `asus-listwa-wylacz-hom20-lenovo-po-wylaczeniu`, tylko z sieci domowej). HA sam odrzuca ją w oknie 01:40–05:00 (warunek czasu), więc nawet przypadkowe wywołanie nie przerwie nocnej kopii. Opcjonalny plik `/etc/asus-listwa/webhook-wylacz` na Lenovo podmienia identyfikator. Następnej nocy listwę włącza automatyka o 01:45 i skrypt budzenia (wyżej).

Kiedy działa:

- **Przycisk Wyłącz** na Homepage: od wdrożenia 30.11. Test tym przyciskiem 30.11 (listwa bez prądu ok. 1 min, potem **Włącz**) się udał: PBS odpowiadał po ok. 1 min.
- **Noc**: od 05.12 (`LISTWA_WYLACZ_PO_NOCY=1` w `pbs-poweroff`, decyzja właściciela bez wielogodzinnego testu odcięcia prądu). Gdyby ASUS po nocy bez prądu nie wstał, wycofanie: przełącznik na `0` i `ssh pve-op deploy nightly-backup` albo `ssh pve-op deploy-rollback nightly-backup`.

Ślad w dzienniku: `ssh pve-op logs pve listwa-asus-wylacz.service` (oraz `asus-zasilanie.service` dla przycisków; obie usługi są na liście odczytu pve-op od HOM-20).

Lenovo używa ograniczonego klucza SSH, który wykonuje wyłącznie `/usr/local/sbin/asus-poweroff-po-iphone`. Jest uruchamiany po udanym backupie Immicha i kontroli, że nie działa `vzdump`. **Nie łącz się tym kluczem do diagnostyki** — wymuszone polecenie wyłącza host. Skrypt wyłącza ASUS-a przez `systemctl poweroff --no-block` ([HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120)); gdy trwa `iphone-kopia-noc.service` albo ręczna kopia w CT 201 (`iphone-kopia`, `idevicebackup2`, [HOM-1980](https://linear.app/pawel-linkshell-homelab/issue/HOM-1980)), wyłączenie czeka na jej koniec, najwyżej 90 minut.

### Ręcznie: przyciski na Homepage

Kafelek **ASUS PVE** (strona Infrastruktura) ma przyciski **Włącz** i **Wyłącz** ([HOM-272](https://linear.app/pawel-linkshell-homelab/issue/HOM-272)). Oba wymagają hasła właściciela — tego samego co przełączniki Claude na stronie Agenci (hasło zostaje tylko w tej karcie przeglądarki).

- **Włącz** wysyła WoL z Lenovo tym samym skryptem co nocny backup (`wake-pbs-for-backup`) i czeka, aż PBS odpowie (zwykle 1–3 min, najwyżej 15). Gdy ASUS już działa, nic nie robi.
- **Wyłącz** pyta o potwierdzenie i wyłącza ASUS-a przez `pve-op asus-poweroff`, więc z tymi samymi blokadami: nie w oknie kopii 01:00–04:47, nie gdy trwa nocna kopia, `vzdump` albo zadanie PBS (np. weryfikacja). Odmowa pokazuje powód.
- Pod przyciskami widać wynik ostatniego polecenia: co, o której i czy się udało.
- ASUS włączony ręcznie w dzień nie wyłączy się sam — kliknij **Wyłącz**, albo wyłączy go nocna kopia po zakończeniu.

Droga polecenia: przeglądarka → `claude-gate` na Lenovo (`POST /api/asus`, hasło) → plik zlecenia → usługa `asus-zasilanie` (root na Lenovo, `.ai/platform/services/nightly-backup/kod`) → WoL albo `pve-op asus-poweroff`. Zlecenie starsze niż 2 minuty jest odrzucane. Każde wyłączenie liczy się do dziennego limitu pve-op (100). Dziennik: `journalctl -u asus-zasilanie`.

### Przepływ pracy ASUS-a

```mermaid
flowchart TD
    L[Lenovo włącza gniazdko listwy przez webhook HA] --> A
    A[Lenovo wysyła WoL] --> B[ASUS startuje, wol-nic0 ustawia Wake-on g]
    B --> C[WD12 montuje datastore wd12]
    C --> D[Lenovo łączy się z PBS na porcie 8007]
    D --> E[Przyjmuje vzdump i pxar Immicha]
    E --> F{Backup Immicha i prune zakończone poprawnie?}
    F -- tak --> G[Lenovo sprawdza brak aktywnego vzdump]
    G --> H[Ograniczony SSH zleca poweroff ASUS-a]
    F -- nie --> I[ASUS pozostaje dostępny, sprawdź logi i zadania]
```

ASUS jest odbiorcą WoL oraz hostem celu kopii. Wyłączenie powinno nastąpić dopiero po wykonaniu zadań przez Lenovo; sam rozruch ASUS-a nie uruchamia backupu. Backup Immicha jest wyzwalany hookiem Lenovo po zakończeniu `vzdump`, nie timerem 04:00. Potwierdzony przebieg 2026-11-06 zakończył się około 04:47, po czym ASUS wyłączył się automatycznie.

Skrypt Immicha nie weryfikuje wyniku wcześniejszego `vzdump`; przed uznaniem pełnej kopii za poprawną potwierdź `TASK OK` w historii zadań Lenovo PVE.

## Backupy i dostęp

| Dane | Źródło | Grupa / cel |
|---|---|---|
| VM 100, CT 101, CT 102 | Lenovo PVE `192.168.51.10` | Storage `pbs-wd12` → datastore `wd12`; codziennie 02:00, `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26); retencja w zadaniu PVE) |
| Biblioteka Immicha | `/mnt/crucial/immich` na Lenovo | Grupa `host/immich-library-auto`; po `job-end` `vzdump`, `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26)) |
| Dokumenty (Paperless-ngx) | `/mnt/crucial/dokumenty` na Lenovo | Grupa `host/documents-auto`; po backupie Immicha, przed mediami, ze świeżym eksportem Paperlessa; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105)) |
| Poczta (Maildir) | `/mnt/crucial/poczta` na Lenovo | Grupa `host/mail-auto`; po dokumentach, przed mediami; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123)) |
| Archiwum zdrowia (surowe pliki) | `/mnt/crucial/zdrowie/surowe` na Lenovo | Grupa `host/zdrowie-auto`; po poczcie, przed mediami; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278)) |
| Dysk sieciowy (CT 106 `nas`) | `/mnt/szybki` na Lenovo | Grupa `host/nas-auto`; po archiwum zdrowia, przed mediami; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281)) |
| Filmy i muzyka | `/mnt/crucial/media` na Lenovo | Grupa `host/media-library-auto`; po backupie Immicha, `keep-daily=7`, `keep-weekly=4` ([HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96)) |
| Kopia iPhone'a | CT 201 `iphone-kopia` na ASUS-ie, katalog `/mnt/datastore/wd12/iphone-kopia` | Grupa `host/iphone-auto`; po wieczornej kopii telefonu (start ~20:40, próby do 22:30, [HOM-1966](https://linear.app/pawel-linkshell-homelab/issue/HOM-1966)), `keep-daily=7`, `keep-weekly=4`, `keep-monthly=6` ([HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120), [`.ai/modules/iphone-kopia/kod`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/iphone-kopia/kod/README.md)) |

### Retencja kopii

Ustalona w [HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26). Wcześniej było `keep-last=7`: pomyłki zauważonej po 8 dniach, np. usuniętego zdjęcia, nie dało się już cofnąć.

| Dane | Ile wstecz | Ustawienie |
|---|---|---|
| VM i CT (`vzdump`), w tym bazy Immicha, Paperlessa, Firefly i Home Assistanta | rok | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` w zadaniu PVE |
| Zdjęcia (Immich), dokumenty, poczta | rok | to samo, `KEEP_LONG` w [`immich-pbs-backup`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/immich-pbs-backup) |
| Filmy i muzyka | miesiąc | `keep-daily=7`, `keep-weekly=4`, `KEEP_MEDIA`; da się je pobrać ponownie, a to największy zbiór |

Taki zestaw daje 14 kopii dziennych, potem 8 tygodniowych, potem 12 miesięcznych, razem do 34 kopii w grupie. PBS deduplikuje dane, więc każda kopia kosztuje tylko to, co zmieniło się od poprzedniej. Przykład: nocna kopia Immicha z 2026-11-06 dodała 195 MiB do 836 GiB. Przy około 0,9 TB zajętych z 11,3 TB dłuższa retencja mieści się z dużym zapasem. Miejsce po kopiach usuniętych przez `prune` zwalnia dopiero garbage collection datastore `wd12`.

Retencja grup plików (`host/*-auto`) jest w repozytorium, a wdraża ją `ssh pve-op deploy nightly-backup`. Retencja `vzdump` jest w zadaniu PVE (`/etc/pve/jobs.cfg`), poza repozytorium. Zmienia ją właściciel w GUI (Centrum danych → Kopia zapasowa → zadanie → Retencja) albo jako root na Lenovo:

```bash
pvesh get /cluster/backup --output-format yaml        # id zadania i obecne prune-backups
pvesh set /cluster/backup/<id> --prune-backups keep-daily=14,keep-weekly=8,keep-monthly=12
pvesh get /cluster/backup/<id> --output-format yaml   # sprawdzenie
```

Nowa retencja zaczyna działać przy najbliższym nocnym `prune`. Kopie usunięte wcześniej nie wrócą, więc pełny rok wstecz będzie dopiero po roku.

Do wysyłania biblioteki używana jest tożsamość `immich-backup@pbs` i token `immich-backup@pbs!lenovo-pve`; na `/datastore/wd12` pokazano rolę `DatastorePowerUser` z propagacją. Sekret tokenu przechowuj poza notatkami i repozytorium.

Ostatni raportowy pomiar po backupie wskazywał około `876,91 GB` użycia z `11,30 TB`; to historyczny odczyt, nie aktualny stan dysku. Gdy ASUS/PBS jest wyłączony między zadaniami, `pvestatd` Lenovo może okresowo zgłaszać timeout lub `No route to host` dla `pbs-wd12`. To oznacza niedostępność zdalnego celu kopii, nie stan ping/GUI Lenovo.

## Monitoring (Homepage)

Homepage w CT 109 `krytyczne` (od [HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)) czyta stan ASUS-a tylko do odczytu i tylko wtedy, gdy ASUS jest włączony:

| Źródło | Poświadczenie | Co daje |
|---|---|---|
| API PVE `pbs` (`:8006`) | `homepage@pve!homepage`, rola `PVEAuditor` | CPU i RAM hosta |
| API PBS (`:8007`) | `homepage@pbs!homepage`, rola `Audit` | Zajętość `wd12`, nieudane zadania, czas ostatniej kopii każdej grupy |
| Glances `glances-api@192.168.51.14` (`:61208`) | użytkownik `glances` + hasło | Temperatura CPU (`Package id 0`), zajętość `/` i `/mnt/datastore/wd12` |

Sekrety są tylko w `/opt/homepage/.env` w CT 109. Szczegóły: [`.ai/modules/homepage/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/homepage/kod) i [`.ai/platform/services/glances/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/glances/kod).

## Bateria

N550JK z BIOS-em `N550JK.210` nie udostępnił w sprawdzonych interfejsach `/sys` pliku limitu ładowania `charge_control_end_threshold`; `asusctl` nie był zainstalowany. Limit ładowania nie został potwierdzony jako aktywny.

**Plan:** sterować zasilaczem ASUS-a gniazdkiem Aqara, żeby bateria nie wisiała stale na 100% (Lenovo ma limit 60%). Projekt i automatyka HA: [ASUS: ograniczenie ładowania gniazdkiem Aqara](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/ha-asus-ladowanie/kod/README.md) ([HOM-20](https://linear.app/pawel-linkshell-homelab/issue/HOM-20)).

!!! warning "Konflikt z WoL"
    Sprawdzono, że ASUS **bez podłączonego zasilacza nie wybudza się z WoL**. Jeśli gniazdko Aqara odetnie zasilacz przed oknem kopii, nocny backup się nie uruchomi. Gniazdko musi włączać zasilacz przed timerem WoL (01:00) i wyłączać go dopiero po zakończeniu backupu i wyłączeniu hosta — albo w ogóle nie ingerować w zasilanie w nocy. Uwaga też na WD12 na tej samej listwie: odcięcie listwy w trakcie pracy PBS grozi uszkodzeniem datastore.

## Test odtworzenia (HOM-18)

2026-11-22 odtworzono na ASUS-ie najnowsze nocne kopie VM 100, CT 101 i CT 102 (z 22.11, 02:00) z datastore `wd12`. Każdy gość dostał nowy numer (9100–9102), działał bez sieci, a po sprawdzeniu został usunięty. Wszystkie trzy kopie dało się odtworzyć i uruchomić.

| Gość | Rozmiar kopii | Odtworzenie | Start | Co sprawdzono |
|---|---|---|---|---|
| CT 102 `adguard` | 1,35 GiB | 22 s | 6 s | systemd `running`, brak nieudanych usług, `AdGuardHome` aktywny, konfiguracja na miejscu |
| VM 100 `homeassistant` | dysk 32 GiB | 60 s | 14 s | agent QEMU odpowiada, Home Assistant OS 18.4, partycja danych zamontowana (6,2 GB) |
| CT 101 `docker` | 60,3 GiB | 13 min 30 s | 20 s | systemd `running`, Docker aktywny, 69 obrazów, 50 z 76 kontenerów działa |

W CT 101 bez sieci, bez `/mnt/crucial` i bez GPU nie wstały kontenery, które ich potrzebują (np. Jellyfin, Paperless webserver, Pocket ID, WUD). To spodziewane: dane z `/mnt/crucial` mają osobne kopie (tabela wyżej), a karta sieciowa była celowo usunięta. Czas odtworzenia wyznacza CT 101 (ok. 77 MiB/s z WD12 na USB); pełne odtworzenie trzech gości to ok. 15 minut.

Jak powtórzyć (ASUS włączony, wszystko jako root na ASUS-ie):

1. PVE na ASUS-ie nie ma storage PBS, więc dodaj tymczasowy: token tylko do odczytu (`proxmox-backup-manager user generate-token root@pam <nazwa>`, rola `DatastoreReader` na `/datastore/wd12`), potem `pvesm add pbs <storage> --server 127.0.0.1 --datastore wd12 ...` z odciskiem certyfikatu (`proxmox-backup-manager cert info`).
2. `qmrestore <storage>:backup/vm/100/<czas> 9100 --storage local-lvm --unique 1`, potem `qm set 9100 --net0 virtio,bridge=vmbr0,link_down=1 --onboot 0`.
3. `pct restore 910x <storage>:backup/ct/10x/<czas> --storage local-lvm --unique 1 --onboot 0`, potem `pct set 910x --delete net0` (dla CT 101 także `mp0,dev0` i mniej pamięci).
4. Uruchom, sprawdź, zatrzymaj i usuń (`qm|pct destroy <id> --purge 1`). Na koniec usuń storage, uprawnienie i token.
5. Zapisz wynik w dzienniku zdarzeń, po jednym zdarzeniu `backup.restore.tested` na gościa (HOM-479): `.ai/platform/engine/ledger/kod/zdarzenie dodaj backup.restore.tested --issue HOM-xx "gosc=CT 102 adguard" "kopia=ct/102/<czas>" odtworzenie_s=22 start_s=6 wynik=ok`. Test z 22.11 wpisuje się wstecz po scaleniu (HOM-479, flaga `--ts`).

!!! warning "Bez sieci"
    Odtworzony CT 101 ma te same kontenery Tailscale co oryginał. Z działającą siecią zalogowałyby się jako te same węzły tailnetu i zabrały adresy żywym usługom. Odtworzonego gościa uruchamiaj bez karty sieciowej, dopóki oryginał działa.

## Test odtworzenia Immicha (HOM-19)

2026-12-21 odtworzono na ASUS-ie całego Immicha z jednej nocy: CT 101 z `vzdump` (`ct/101/2026-12-21T01:00:42Z`, 02:00) i bibliotekę z `host/immich-library-auto/2026-12-21T01:15:47Z` (start 02:15, koniec 03:05). Immich 3.4.3 wstał z odtworzoną bazą (125 386 zasobów) i działał w odizolowanej sieci. Po sprawdzeniu wszystko usunięto.

| Krok | Rozmiar | Czas |
|---|---|---|
| CT 101 → CT 9101 (`pct restore`, `local-lvm`) | 60,25 GiB | 28 min 7 s (36,6 MiB/s; równolegle szła kopia próbki z tego samego dysku, w HOM-18 bez obciążenia było 13,5 min) |
| Start CT do działającego Dockera | | 27 s |
| Katalog kopii biblioteki (`proxmox-backup-client catalog dump`, 405 787 plików) | | 4 s |
| Próbka biblioteki z montażu FUSE: wszystkie miniatury, oryginały z lat 2007–2009, 2013, 2015 i z 12.2026 | 45 GiB | 36 min 21 s (ok. 21 MiB/s) |

Cała biblioteka to 697 GiB oryginałów, 109 GiB przekodowanych filmów i 32 GiB miniatur (838 GiB). Jej pełne odtworzenie (`proxmox-backup-client restore`) potrwa przy 36–77 MiB/s ok. 3–6,5 h, więc nie mieści się w jednym wieczorze przed nocnym łańcuchem. Przy prawdziwej awarii odtwarzaj bibliotekę od razu na docelowy dysk.

**Sprawdzenie:**
- W aplikacji (właściciel, przez tunel SSH): logowanie, oś czasu, miniatury, zdjęcia i filmy z próbki oraz folder zablokowany działają.
- Przez API w CT: oś czasu i wyszukiwanie odpowiadają. Suma SHA-1 40 losowych oryginałów z próbki zgadza się z `checksum` w bazie (40/40).

**Niezgodność baza ↔ pliki** (odtworzona baza kontra katalog kopii biblioteki z tej samej nocy):
- Zasoby w bazie bez pliku: 0. W koszu i w bibliotekach zewnętrznych też 0.
- Pliki oryginałów bez wpisu w bazie: 24 (0,1 GiB): resztki importów z 25.10–25.11, np. puste pliki w `upload/` i jeden `+1.mp4`. Żaden nie jest nowszy niż ostatni zasób w bazie.
- Pliki pochodne: wszystkie 278 562 miniatury i filmy wskazane w bazie są w kopii. 12 816 przekodowanych filmów (`encoded-video`) nie ma wpisu: to stare przekodowania, do odtworzenia przez Immich.
- `catalog dump` zapisuje twardą spację i rozłożone polskie znaki jako `\u{…}`, więc przy porównaniu trzeba je zamienić z powrotem na znaki. Inaczej wyjdą dwa fałszywe braki.

**Wniosek:** kolejności i okna backupu nie trzeba zmieniać. Baza jest zapisywana o 02:00, a biblioteka od ok. 02:15, czyli zawsze później. Plik dodany w tym czasie może więc najwyżej zostać bez wpisu w bazie i niczego nie psuje. Wpis bez pliku powstałby tylko wtedy, gdy plik zostanie trwale usunięty między 02:00 a końcem kopii biblioteki. Immich trzyma usunięte zasoby 30 dni w koszu, więc dotyczy to tylko ręcznego opróżnienia kosza w nocy. Dodatkowo `backups/` w bibliotece ma codzienny zrzut bazy Immicha (02:00), zgodny z tą samą kopią plików.

Jak powtórzyć (ASUS włączony; polecenia jako root na ASUS-ie, agent przez `ssh asus-ask 'sudo -n …'`):

1. Tymczasowy token i storage jak w [Test odtworzenia](#test-odtworzenia-hom-18), krok 1. Sekret zapisz tylko do pliku root 600 (`grep -o '"value": *"[^"]*"'` z `generate-token`). Dla `proxmox-backup-client` ustaw `PBS_REPOSITORY='root@pam!<token>@127.0.0.1:wd12'`, `PBS_PASSWORD_FILE` i `PBS_FINGERPRINT`.
2. `pct restore 9101 <storage>:backup/ct/101/<czas> --storage local-lvm --unique 1 --onboot 0`, potem `pct set 9101 --delete net0,mp0,dev0` (`mp0` wskazuje produkcyjne `/mnt/crucial`) i `--memory 6144`.
3. Biblioteka: `proxmox-backup-client mount host/immich-library-auto/<czas> immich-library.pxar <katalog>` montuje kopię tylko do odczytu, ale bez `allow_other`, więc CT nieuprzywilejowany jej nie przeczyta. Skopiuj z montażu (`cp -a --parents`) próbkę albo całość do katalogu na WD12 poza datastore (np. `/mnt/datastore/wd12/hom-19/biblioteka`). Musi zawierać znaczniki `.immich` każdego folderu. Podepnij go jako `mp0 …,mp=/mnt/crucial/immich`.
4. Pierwszy start bez karty sieciowej: wszystkim kontenerom spoza projektu compose `immich` daj `docker update --restart=no` i `docker stop` (w tym `tailnet`). Dopiero potem dodaj sieć na mostku bez portu fizycznego: `ip link add vmbr19 type bridge`, `ip addr add 10.19.0.1/24 dev vmbr19`, `pct set 9101 --net0 name=eth0,bridge=vmbr19,ip=10.19.0.2/24` (bez bramy). Przeglądarka: `ssh -N -L 2283:10.19.0.2:2283 root@192.168.51.14`, potem http://localhost:2283 (logowanie hasłem; Pocket ID działa tylko pod `lab.home`).
5. Niezgodność: `select "originalPath" from asset` i `select path from asset_file` z odtworzonej bazy porównaj z `proxmox-backup-client catalog dump` (wynik idzie na stderr).
6. Sprzątanie: `pct stop/destroy 9101 --purge 1`, `umount` montażu, `rm -r` katalogu roboczego, `ip link del vmbr19`, `pvesm remove`, ACL i token.
7. Dziennik: `.ai/platform/engine/ledger/kod/zdarzenie dodaj backup.restore.tested --issue HOM-19 "gosc=CT 101 docker + biblioteka Immicha" "kopia=ct/101/<czas>" odtworzenie_s=… start_s=… wynik=ok`.

## Przed wyłączeniem lub serwisem

1. Sprawdź aktywne zadania PBS i PVE.
2. Potwierdź, że `wd12` jest zamontowany pod `/mnt/datastore/wd12` i jest dostępny.
3. Sprawdź, czy Lenovo nie wykonuje backupu lub prune.
4. Nie odcinaj zasilania listwy, jeśli oczekujesz późniejszego wybudzenia WoL.
5. Testowo odtwórz kopię; sama obecność snapshotu nie potwierdza poprawnego odzyskiwania (procedura i wyniki: [Test odtworzenia](#test-odtworzenia-hom-18)).

Pełny indeks automatyzacji znajduje się w [spisie automatyzacji](../../../../platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu). Gotowe notatki GUI: [Centrum danych ASUS](README.md#notatka-do-wklejenia-centrum-danych-asus) i [węzeł ASUS `pbs`](README.md#notatka-do-wklejenia-węzeł-pbs).


## Notatka do wklejenia: węzeł pbs

> **Gdzie wkleić:** ASUS PVE `pbs` (`192.168.51.14`) → węzeł **pbs** → **Notatki**.  
> **Rola:** host kopii zapasowych, wybudzany przez WoL i wyłączany po backupie.

### Szybkie przejścia

| Zasób | Link |
|---|---|
| ASUS PVE — węzeł `pbs` | [Otwórz panel PVE](https://192.168.51.14:8006/#v1:0:=node%2Fpbs) |
| PBS | [Otwórz panel PBS](https://192.168.51.14:8007) |
| Lenovo PVE — węzeł `pve` | [Otwórz panel PVE](https://pve.home:8006/#v1:0:=node%2Fpve) |

### Host i sieć

| Pole | Wartość |
|---|---|
| Model / BIOS | ASUS N550JK / `N550JK.210` |
| CPU / RAM / dysk | i7-4700HQ / 16 GB / SSD Plextor 256 GB |
| Węzeł PVE | `pbs` |
| PVE / jądro | `9.2.25` / `7.0.14-28-pve` — ostatnie zaobserwowane wersje |
| Panel PVE / PBS | `https://192.168.51.14:8006` / `https://192.168.51.14:8007` |
| Ethernet | `nic0`, 1 Gb/s; MAC `10:c3:7b:1b:fa:6a` |
| Mostek / Wi-Fi | `vmbr0` aktywny; `wlp4s0` wyłączony |
| Router | ASUS RT-AX89X |

### WoL, datastore i przepływ kopii

| Element | Wartość |
|---|---|
| Dysk | WD USB 12 TB, ext4 |
| Datastore PBS | `wd12` |
| Ścieżka | `/mnt/datastore/wd12` |
| UUID | `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5` |
| Usługa WoL po starcie | `/etc/systemd/system/wol-nic0.service` ustawia `ethtool -s nic0 wol g` |
| Raport aktualizacji | `/usr/local/sbin/update-report` + `update-report.timer` (3 min po starcie, potem co godzinę) wysyła pakiety hosta do Homepage; niczego nie instaluje (HOM-42) |

```text
Lenovo PVE pve (192.168.51.10)
       │ WoL UDP 9, broadcast 192.168.51.255
       ▼
ASUS N550JK — PVE pbs (192.168.51.14)
       ├── PBS :8007 ─────────── datastore wd12
       ├── vzdump VM/CT 02:00 ──┤ /mnt/datastore/wd12
       └── Immich pxar po `job-end` `vzdump` ───┘
       ▲
       └── ograniczone SSH poweroff po backupie Immicha
```

Na `wd12` trafiają backupy VM 100 i CT 101–104 z Lenovo oraz archiwum plików Immicha po zakończeniu `vzdump`, a po nim archiwa dokumentów (`host/documents-auto`, HOM-105) oraz filmów i muzyki (`host/media-library-auto`, HOM-96). Może istnieć osobna ręczna grupa `host/immich-library` obok automatycznej `host/immich-library-auto`. Gdy ASUS/PBS jest wyłączony między oknami kopii, Lenovo PVE może zgłaszać brak dostępu do storage `pbs-wd12`; oczekiwane komunikaty nie oznaczają same w sobie, że Lenovo jest offline.

**Przed odłączeniem WD12:** sprawdź montowanie, UUID i aktywne zadania. Nie odłączaj podczas backupu, verify, prune ani garbage collection.

### Uprawnienia i bezpieczeństwo

- Tożsamość `immich-backup@pbs` oraz token `immich-backup@pbs!lenovo-pve` mają rolę `DatastorePowerUser` na `/datastore/wd12` z propagacją.
- Sekret tokenu nie może znaleźć się w notatkach ani dokumentacji.
- Klucz SSH z Lenovo jest ograniczony do `/usr/local/sbin/asus-poweroff-po-iphone` dla połączeń z `192.168.51.10`. Nie używać go do zwykłego logowania — wyłącza ASUS-a.
- WoL przetestowano również przy zamkniętej klapie. Nie zadziała, gdy listwa odetnie zasilanie czuwania.
- Nie potwierdzono progu ładowania baterii ASUS-a; nie znaleziono `charge_control_end_threshold`.
- Bez podłączonego zasilacza ASUS nie wybudza się z WoL — nie odcinaj zasilacza gniazdkiem przed nocnym backupem.

**Kontrola backupu:** Lenovo czeka na brak aktywnego `vzdump`, lecz nie sprawdza statusu zakończonego zadania. Potwierdź `TASK OK` w historii Lenovo PVE.

Szczegóły: [ASUS PVE/PBS](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md) · [spis automatyzacji](../../../../platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu).


## Notatka do wklejenia: Centrum danych ASUS

> **Gdzie wkleić:** ASUS PVE, węzeł `pbs` (`192.168.51.14`) → **Centrum danych** → **Notatki**.  
> **Rola:** host kopii zapasowych, wybudzany przez WoL i wyłączany po zakończeniu pracy.

### Panele administracyjne

| Panel | Adres |
|---|---|
| ASUS PVE — węzeł `pbs` | [https://192.168.51.14:8006](https://192.168.51.14:8006) |
| Proxmox Backup Server | [https://192.168.51.14:8007](https://192.168.51.14:8007) |
| Lenovo PVE — węzeł `pve` | [https://pve.home:8006](https://pve.home:8006) |

### Przepływ pracy

```text
Lenovo PVE pve — 192.168.51.10
       │
       ├── WoL UDP 9 ───────────────────────────────┐
       ├── vzdump VM/CT codziennie 02:00 ──────────┤
       └── backup Immicha po `job-end` `vzdump` ────┤
                                                   ▼
ASUS N550JK — PVE pbs — 192.168.51.14
       ├── PBS :8007
       └── datastore wd12: /mnt/datastore/wd12
                ▲
                └── WD USB 12 TB, ext4

Po backupie Immicha + prune + braku aktywnego vzdump:
Lenovo wysyła ograniczone SSH poweroff do ASUS-a.
```

### Dysk i datastore

| Element | Wartość |
|---|---|
| Nośnik | WD USB 12 TB, ext4 |
| Datastore PBS | `wd12` |
| Ścieżka | `/mnt/datastore/wd12` |
| UUID | `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5` |
| Zawartość | Backupy VM 100, CT 101–104 z Lenovo oraz osobny backup plikowy biblioteki Immicha |
| Stary cel `crucial-backup` | Job i wpisy magazynu usunięte 2026-11-05; Crucial nadal jest źródłem danych Immicha na Lenovo |

Przed odłączeniem WD12 sprawdź aktywne zadania, montowanie i UUID. Nie odłączaj dysku podczas backupu, weryfikacji, prune ani garbage collection.

### Sieć i WoL

| Pole | Wartość |
|---|---|
| Karta Ethernet | `nic0`, 1 Gb/s |
| MAC | `10:c3:7b:1b:fa:6a` |
| Mostek | `vmbr0` |
| Wi-Fi | `wlp4s0` wyłączone |
| Router | ASUS RT-AX89X |
| WoL | `nic0`, tryb `g`; Lenovo wysyła broadcast `192.168.51.255`, UDP 9 |

Jednostka `/etc/systemd/system/wol-nic0.service` ustawia przy starcie:

```text
/usr/sbin/ethtool -s nic0 wol g
```

WoL przetestowano również przy zamkniętej klapie. Wymaga zasilania czuwania; nie zadziała po odcięciu listwy.

### Uprawnienia i bezpieczeństwo

- Tożsamość `immich-backup@pbs` i token `immich-backup@pbs!lenovo-pve` mają rolę `DatastorePowerUser` na `/datastore/wd12` z propagacją.
- Sekret tokenu przechowuj tylko w pliku środowiskowym; nie wklejaj go do notatek.
- Klucz SSH z Lenovo wymusza wyłącznie `asus-poweroff-po-iphone` (wyłącza ASUS-a, po trwającej kopii iPhone'a). Nie używaj go do interaktywnego logowania.
- Nie potwierdzono limitu ładowania baterii ASUS-a; nie znaleziono `charge_control_end_threshold`.
- Bez podłączonego zasilacza ASUS nie wybudza się z WoL — planowane gniazdko Aqara nie może odcinać zasilacza przed oknem kopii.
- Lenovo oczekuje na brak aktywnego `vzdump`, ale nie sprawdza wyniku zakończonego zadania. Potwierdź `TASK OK` w historii Lenovo PVE.

Więcej: [ASUS PVE/PBS](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md) · [spis automatyzacji](../../../../platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu).
