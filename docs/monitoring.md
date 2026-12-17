# Monitoring kontenerów, dostępności i dysku CT 101

> Zadanie: [HOM-249](https://linear.app/pawel-linkshell-homelab/issue/HOM-249). Ocena i wybór narzędzi: [monitoring-ocena.md](monitoring-ocena.md) (HOM-246).

## Co działa

| Narzędzie | Adres | Co pokazuje | Kafelek Homepage |
|---|---|---|---|
| Beszel | [http://192.168.51.26:8160](http://192.168.51.26:8160) | CPU, RAM i sieć **każdego kontenera Dockera** w CT 101, 108, 109 i 110, z historią | „Kontenery CT 101” (Infrastruktura → Monitoring) |
| Gatus | [http://192.168.51.26:8170](http://192.168.51.26:8170) | historia dostępności aplikacji, hostów, routera i DNS (sonda co 2 min) | „Dostępność usług” (Infrastruktura → Monitoring) |

Oba działają w stosie Homepage w CT 109 „krytyczne” (`.ai/modules/homepage/kod/docker-compose.yml`, od [HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)), więc widać je także wtedy, gdy CT 101 stoi. Wdraża je `pve-op app-deploy homepage`, a obrazy aktualizuje Renovate (automatyczne scalanie jak reszta stosu). Część, która musi widzieć Dockera CT 101 (agent Beszela dla CT 101, WUD, `docker-socket-proxy`), jest w stosie `metryki` w CT 101; agenci dla CT 108, 109 i 110 są w stosach `bramka`, `homepage` i `langfuse`.

### Beszel

- Hub (`beszel`, port 8160) w CT 109. Agenty ([HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562), wcześniej tylko CT 101): każdy CT z Dockerem ma własny `beszel-agent` i czyta Dockera **tylko przez `docker-socket-proxy`** (bez gniazda Dockera, bez zapisu, kontener agenta tylko do odczytu).

  | System w Beszelu | Gdzie działa agent | Adres, do którego łączy się hub |
  |---|---|---|
  | CT 101 | stos `metryki` (`/opt/metryki`) | `192.168.51.12:45876` |
  | CT 108 | stos `bramka` (`/usr/local/lib/bramka`) | `192.168.51.25:45876` |
  | CT 109 | stos `homepage` (`/opt/homepage`), obok huba | `beszel-agent:45876` przez sieć Dockera, port **nie** jest opublikowany w LAN |
  | CT 110 | stos `langfuse` (`/opt/langfuse`) | `192.168.51.27:45876` |

  CT 103, 104, 105 i 107 nie mają Dockera (Caddy w CT 107 i usługi CT 103/104 działają bez kontenerów), więc agentów tam nie ma. Powstanie nowy CT z Dockerem: agent w jego stosie, wpis w tej tabeli.
- Agent przyjmuje tylko klucz huba (ten sam we wszystkich agentach). Hub łączy się po SSH; klucz huba leży w CT 109 w `/opt/homepage/beszel-data/id_ed25519`, a jego część publiczna (pierwsze dwa pola `id_ed25519.pub`) w pliku `beszel-agent.env` (`KEY=`, 600, poza repo, w nocnym `vzdump` CT) w katalogu stosu każdego agenta. Wzór: `beszel-agent.env.example` w `.ai/modules/metryki/kod`, `deploy/bramka`, `.ai/modules/homepage/kod`, `.ai/modules/langfuse/kod`. Plik musi istnieć **przed** wdrożeniem stosu z agentem: bez `KEY` agent kończy się błędem i restartuje w pętli, a `pve-op app-deploy` (wymaga stanu `running` wszystkich usług) i `bramka.service` (`up --wait`) się nie udają.
- **Dodanie systemu w hubie** (jednorazowo na CT 108, 109, 110): Beszel → „Add System” → nazwa (np. „CT 109”), host z tabeli, port `45876`, klucz huba jest podany w oknie. Potem w panelu administratora PocketBase (`http://192.168.51.26:8160/_/`, konto huba) → kolekcja `systems` → wiersz systemu → pole `users` → dopisać konto `agent-e2e` (rola `readonly`), tak jak przy CT 101. Obrazy agenta aktualizuje Renovate (CT 101 i 109 także WUD; WUD nie widzi Dockera w CT 108 i 110).
- Konto: `admin@homelab.home`. Hasło jest tylko w `/opt/homepage/beszel.env` (600) w CT 109. Odczyt w CT 109: `grep -m1 '^USER_PASSWORD=' /opt/homepage/beszel.env | cut -d= -f2-`. Beszel ma **dwa osobne konta** o tym samym adresie: zwykłe konto Beszela (strona `/`, kolekcja `users`) i administratora PocketBase (`/_/`). Hasło administratora PocketBase ustawia się na pve (dwa kroki, bo wklejone `read` łapie pusty Enter i pyta ponownie): `P=; while [ -z "$P" ]; do read -rsp 'Hasło: ' P; echo; done`, potem `pct exec 109 -- docker exec beszel /beszel superuser upsert admin@homelab.home "$P"; unset P`. Hasło zwykłego konta: `/_/` → kolekcja `users` → wiersz konta → Password i Password confirm → Save. Plik `beszel.env` działa tylko przy pierwszym starcie.
- Agentów na hostach PVE nie ma (poza zakresem; hosty pokazuje `hoststats`).

### Gatus

- Konfiguracja wyłącznie z repo: `.ai/modules/homepage/kod/gatus/config.yaml` (sondy jak `siteMonitor` na kafelkach + hosty, router, DNS AdGuard). Każda usługa z kafelkiem ma sondę ([HOM-426](https://linear.app/pawel-linkshell-homelab/issue/HOM-426)); usługi bez HTTP w LAN (asystent głosowy na Wyoming, Vaultwarden tylko w tailnecie) Gatus i kafelek sprawdzają przez `http://192.168.51.12:8180/zdrowie/<stos>?uslugi=…` (metryki CT 101: każdy kontener stosu działa). Zmiana = PR, potem `app-deploy homepage` (restart `gatus`).
- Każda sonda HTTP ma warunek `[CONNECTED] == true`. Bez niego brak połączenia (status 0) spełniał `[STATUS] < 500` i sonda była zielona mimo błędu ([HOM-308](https://linear.app/pawel-linkshell-homelab/issue/HOM-308)).
- Grupy ([HOM-608](https://linear.app/pawel-linkshell-homelab/issue/HOM-608)): sondy są pogrupowane według hosta i gościa, w którym działa usługa: „Lenovo · host pve”, „Lenovo · VM 100 Home Assistant”, „Lenovo · CT 101 docker”, „Lenovo · CT 102 AdGuard”, „Lenovo · CT 103 agent Claude”, „Lenovo · CT 104 Orca”, „Lenovo · CT 107 lab (HTTPS)”, „Lenovo · CT 108 bramka”, „Lenovo · CT 105 runner CI”, „Lenovo · CT 106 NAS”, „Lenovo · CT 109 krytyczne”, „Lenovo · CT 110 Langfuse”, „ASUS”, „ASUS · CT 201 kopia iPhone'a” oraz „Sieć i internet” (router, DNS do internetu). Nowa sonda idzie do grupy gościa z jej adresu ([mapa adresów](service-addresses.md)). Zmiana grupy daje sondzie nowy klucz, więc jej historia zaczyna się od nowa.
- ASUS (PVE `:8006`, PBS `:8007`) działa tylko nocą, więc Gatus go nie odpytuje. Wyniki wpycha hoststats co 2 min: port odpowiada → zielony (o każdej porze); nie odpowiada w oknie 02:05–04:40 → czerwony; uśpiony poza oknem → brak wyniku (brak nowych pasków, Gatus pokazuje czas ostatniego wyniku z nocy). Brak wyników przez 25 h → czerwony (ASUS nie wstał albo hoststats nie wpycha). Wcześniej sonda dawała w dzień zielone „uśpiony” po 2 s czekania, co wyglądało jak działający host. Token `GATUS_ASUS_TOKEN` w `/opt/homepage/.env`; pusty = wpychanie wyłączone.
- Goście bez stron WWW ([HOM-609](https://linear.app/pawel-linkshell-homelab/issue/HOM-609)): CT 105 runner CI nie ma portów przychodzących, a jego zapora przepuszcza z sieci domowej tylko ping, więc Gatus sprawdza go pingiem (`icmp://192.168.51.17`, bez zmian w zaporze). CT 106 NAS nie odpowiada na ping: sonda łączy się z Sambą (`tcp://192.168.51.23:445`, bez logowania). CT 110 Langfuse: `http://192.168.51.27:3000/api/public/health` i port agenta Beszela `:45876`. CT 201 kopia iPhone'a działa na ASUS-ie tylko nocą i nie ma portów ani SSH, więc jak ASUS: hoststats pinguje `192.168.51.18` i wpycha wynik (odpowiada → zielony; brak odpowiedzi w oknie 02:05–04:40 → czerwony; poza oknem brak wyniku). Gatus i hoststats pingują bez roota, dlatego oba kontenery mają w `docker-compose.yml` `sysctls: net.ipv4.ping_group_range: "1000 1000"` (domyślne „65534 65534” w CT 109 blokuje ping, szerszego zakresu LXC nie przyjmuje).
- Home Assistant: sonda na `http://192.168.51.11` (port 80; 8123 jest zamknięty).
- Powiadomienia: awarie widać na kafelku i na stronie Gatusa. Alerty idą przez webhook Home Assistanta, tytuł to opis alertu: „CT 103 obciążenie” czerwone przez ok. 15 min (3 sprawdzenia co 5 min `zasoby.json` z CT 103: ciśnienie CPU, PSI, ≥ 50% albo swap ≥ 90%) → „CT 103 przeciążony” ([HOM-544](https://linear.app/pawel-linkshell-homelab/issue/HOM-544); opis i hamulec sesji: [`deploy/claude-usage`](https://github.com/pawellinkshell/homelab/tree/main/deploy/claude-usage)), „CT 103 pomiar” czerwone przez ok. 10 min (2 sprawdzenia co 5 min: `zasoby.json` starszy niż 15 min, czyli pomiar stanął) → „CT 103 bez pomiaru” ([HOM-547](https://linear.app/pawel-linkshell-homelab/issue/HOM-547)), „CT 110 dysk” czerwone przez ok. 30 min (2 sprawdzenia co 15 min pola `dysk_ct110` w `/api/summary` hoststats: dysk Langfuse zajęty ≥ 70 % albo brak odczytu z PVE) → „Dysk CT 110 (Langfuse) zajęty ≥ 70 %” ([HOM-1006](https://linear.app/pawel-linkshell-homelab/issue/HOM-1006): Langfuse bez licencji nie usuwa starych śladów), oraz „Router” czerwony przez ok. 10 min (5 sprawdzeń) → „Lenovo bez łącza do routera” przez webhook Home Assistanta (`GATUS_HA_WEBHOOK` w `/opt/homepage/.env`), także po powrocie łącza ([HOM-475](https://linear.app/pawel-linkshell-homelab/issue/HOM-475)). W trakcie awarii push na telefon nie wyjdzie (HA na tym samym hoście nie ma internetu); zostaje wpis w dzwonku HA. Konfiguracja webhooka: [`.ai/platform/services/straznik-lacza/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/straznik-lacza/kod#alert-dla-właściciela).

### Kopie

Dane obu narzędzi leżą na dysku CT 109 (`/opt/homepage/beszel-data`, `gatus-data`), a dane agentów na dyskach ich CT (`beszel-agent-data` w stosach CT 101, 108, 109, 110); wszystkie te CT obejmuje nocny `vzdump`. Strata = tylko historia wykresów; konfiguracja Gatusa jest w repo.

## Metryki każdego stosu i kontenera

> Zadanie: [HOM-360](https://linear.app/pawel-linkshell-homelab/issue/HOM-360). Stos: [.ai/modules/metryki/kod](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/metryki/kod/README.md).

Proxmox pokazuje tylko sumę dla całego CT 101, a w nim działa ok. 70 kontenerów w 19 stosach. Beszel pokazuje CPU, RAM i sieć kontenerów, ale bez I/O dysku, bez zajętości dysku i bez sumy per stos. Dlatego w CT 101 działa stos `metryki`, który co 15 s mierzy każdy kontener, a wynik wystawia pod `http://192.168.51.12:8180/metrics`. Stos to grupa kontenerów z jednego pliku compose (etykieta `com.docker.compose.project`), np. `paperless` = 9 kontenerów.

| Co | Skąd | Co ile |
|---|---|---|
| Pamięć teraz (jak `docker stats`: bez pamięci podręcznej plików) i RSS, limit `mem_limit` | API Dockera | 15 s |
| CPU (sekundy pracy; obciążenie = przyrost na sekundę) | API Dockera | 15 s |
| Sieć: odebrane i wysłane bajty | API Dockera | 15 s |
| Dysk: odczyt i zapis (bajty; przepustowość = przyrost na sekundę) | API Dockera | 15 s |
| Zajętość: wolumeny Dockera, obrazy, warstwy zapisu kontenerów | `/system/df` | 30 min |
| Zajętość: `/opt/<stos>` i katalogi danych w `/mnt/crucial` | pomiar jak `du` | 6 h (bez 01:00–05:30) |

**Szczyt pamięci** policzy magazyn (największa próbka w wybranym okresie), nie zbieracz.

**Zajętość per stos** ma rodzaje: `opt` (katalog `/opt/<stos>`), `dane` (katalogi danych spoza `/opt`, których używa tylko ten stos, np. `/mnt/crucial/immich` dla Immicha: 911 GB), `dane_wspolne` (katalogi kilku stosów, np. `/mnt/crucial/media/muzyka` dla beets i Navidrome, liczone w każdym z nich), `wolumeny`, `obrazy` (obraz używany przez dwa stosy liczy się w obu) i `warstwy`. Katalog nadrzędny nad danymi innych stosów (Immich montuje cały `/mnt/crucial`, FileBrowser `/mnt/crucial/media`) nie wlicza się do żadnego stosu, żeby nie liczyć tego samego dwa razy; widać go w tabeli katalogów.

Kontenery, które używają sieci innego kontenera (aplikacja za sidecarem Tailscale), nie mają własnego ruchu: cały ruch widać na sidecarze tego samego stosu.

**Magazyn i pulpit.** Historia (≥ 1 rok) i pulpit Grafany (tabela stosów: RAM teraz i szczyt, CPU, sieć, I/O, dysk; rozwinięcie na kontenery; wykresy 24 h, 7 i 30 dni) będą w CT 109 „krytyczne” ([HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)), czyli poza CT 101: gdy CT 101 przestanie odpowiadać, pulpit pokaże ostatnie dane i informację, że zbieracz nie odpowiada. Do tego czasu liczby są dostępne tylko pod adresem `/metrics`, bez historii.

**Bezpieczeństwo.** Zbieracz czyta Dockera tylko przez własny `docker-socket-proxy` do odczytu, bez portu na zewnątrz (szczegóły kontenera z hasłami w zmiennych środowiskowych nie wychodzą poza stos). Rozmiary katalogów liczy osobny kontener bez sieci. Pod `/metrics` są tylko liczby i nazwy kontenerów, stosów i katalogów.

## Pamięć CT 101: limity kontenerów

> Zadanie: [HOM-358](https://linear.app/pawel-linkshell-homelab/issue/HOM-358).

**Co się stało 18.11.2026.** CT 101 ma 10 GiB RAM i 512 MiB swapu. Przed 12:22 kontenery zajmowały razem ok. 8,7 GB (Beszel). O 12:22:25 Paperless zaczął przyjmować wgrany przez stronę „Zeskanowany dokument.pdf”: 1 strona, 1,6 MB, ale obraz 2118 × 3153 px zapisany jako 72 dpi, czyli strona 74 × 111 cm. Odczyt kodów kreskowych (ASN, `TAG:`) renderuje każdą stronę w 300 dpi, więc z tej strony powstał obraz 8825 × 13 138 px (116 Mpx). Sam ten krok zajmuje ok. 1,6 GB (pomiar w kontenerze testowym z limitem 3 GB: 1,61 GB, 18 s). Razem z resztą przekroczyło to 10 GiB, swap zapełnił się w 100 % i CT 101 przestał odpowiadać; Beszel nie zapisał już żadnej próbki po 12:22. Krok paragonu w `terminy` nie zdążył się uruchomić. OCR tego samego pliku (OCRmyPDF z czyszczeniem, prostowaniem i obracaniem) bierze tylko 0,33 GB. Tak zapisuje strony iPhone (Pliki → Skanuj dokumenty).

**Poprawka w Paperlessie.** Kody kreskowe szuka teraz w 150 dpi (`PAPERLESS_CONSUMER_BARCODE_DPI`): ta sama strona ma 29 Mpx, a naklejka ASN z dokumentu 589 nadal się czyta. OCR odrzuca strony powyżej 150 Mpx (`PAPERLESS_OCR_MAX_IMAGE_PIXELS`) zamiast zajmować pamięć.

**Limity (`mem_limit` w plikach compose).** Wartość = szczyt z Beszela (15–18.11) albo z pomiaru + zapas. Gdy kontener dojdzie do limitu, jądro zabija proces w **tym** kontenerze, a reszta CT 101 działa dalej. Suma limitów trzech ciężkich stosów: 9,75 GiB (< 10 GiB).

| Kontener | Szczyt | Limit |
|---|---|---|
| `paperless-webserver` | ~1 GB bez pracy, +1,6 GB przy dużym skanie | 3 GiB |
| `paperless-terminy` | 88 MB (+ `claude -p`, `pdftoppm`) | 768 MiB |
| `paperless-gotenberg` | 344 MB | 768 MiB |
| `paperless-tika` | 290 MB | 768 MiB |
| `immich_server` | 1,26 GB | 2 GiB |
| `immich_machine_learning` | 329 MB (modele CLIP i twarzy ok. 1 GB) | 1,25 GiB |
| `jellyfin` | 295 MB (transkodowanie na iGPU) | 1,25 GiB |
| `pytania-whisper` (HOM-355; od HOM-506 Parakeet), `pytania` | 1,3 GB, 0,1 GB | 2 GiB, 512 MiB |
| `essentia` (beets) | 1,23 GB | 3 GiB (już był), od HOM-542 2 GiB |

Od [HOM-542](https://linear.app/pawel-linkshell-homelab/issue/HOM-542) (24.11) `paperless-webserver` ma 2 GiB: po zmianach z HOM-358 i HOM-361 ten sam duży skan zajmuje najwyżej ok. 0,9 GiB. Kontenery testowe uruchamiamy zawsze z `--memory`.

### Każdy kontener z limitem i rezerwacje (HOM-542)

**Co się działo.** Tydzień 17–23.11 (historia z Proxmoxa co 30 min, a 23.11 co minutę): procesy w CT 101 czekały na pamięć przez 82–88 % czasu w środę 18.11 01:00–02:00 i 12:30–13:00 oraz w poniedziałek 23.11 13:54–13:59. Za każdym razem pamięć CT była zajęta w ok. 9,2 z 10 GiB. Bez swapu jądro wyrzucało z pamięci pliki programów i wczytywało je od nowa, więc cały CT stał, a load hosta rósł do ok. 590. 23.11 skończyło się po 5 minutach, gdy zwolniło się 1,7 GB.

**Co jest teraz.**

* **Limit (`mem_limit`) ma każdy kontener w CT 101.** Wartość to kilkukrotność zużycia z 24.11 (`ct101_kontener_pamiec_bajty`), co najmniej 64 MiB; Tailscale 128 MiB, bazy 256–512 MiB, Postgres Immicha 2 GiB, `poczta-odsiew` 1 GiB (uruchamia `claude -p`). Limit nie jest rezerwacją: suma limitów jest większa niż pamięć CT i tak ma być. Limit ogranicza szkodę: gdy jeden kontener zacznie rosnąć, jądro zabija proces w nim, zanim zabraknie pamięci reszcie.
* **Rezerwacje (`mem_reservation`) mają usługi używane na co dzień**, łącznie ok. 3,1 GiB: `immich_server` 768 MiB, `immich_postgres` 640 MiB, `paperless-webserver` 512 MiB, `glos-piper` i `glos-speech-to-phrase` po 256 MiB, `zdrowie-influxdb` 256 MiB, `jellyfin` 192 MiB, `immich_redis` 128 MiB, bazy Paperlessa i Firefly po 64 MiB. W cgroup v2 to `memory.low`: gdy w CT brakuje pamięci, jądro najpierw zabiera ją kontenerom bez rezerwacji (zadania wsadowe), a te usługi zachowują swój zestaw roboczy.
* **Reguła rozmiaru CT:** zwykłe zużycie wszystkich kontenerów (ok. 6,4 GiB 24.11) + największy pojedynczy skok (Parakeet lub essentia, do 2 GiB) + 1 GiB zapasu musi się mieścić w pamięci CT. Przy 10 GiB nie ma zapasu, stąd prośba do właściciela o więcej pamięci dla CT 101 (krok 1 HOM-542).
* **Historia i alarm pamięci CT (HOM-542).** Hoststats w CT 109 zapisuje co 10 min zajętość pamięci każdego działającego CT (tabela `disks`, 8 dni); wykres „Pamięć CT” jest pod `/wykres/pamiec`, obok „Hosty” i „CT i VM”. Gatus ma sondę „CT 101 pamięć”: alarm, gdy CT 101 używa ≥ 85 % limitu przez ok. 30 min. Ciśnienia pamięci (PSI) kontenera nie ma w API Proxmoxa, więc alarm opiera się na zajętości; PSI mierzy tylko CT 103.

**Zadania wsadowe poza oknem kopii (01:30–05:00) i nie razem.**

| Zadanie | Kiedy | Uwagi |
|---|---|---|
| Immich: zadania nocne (miniatury, rozpoznawanie, czyszczenie) | 00:00 | ustawienie w Immichu (Administracja → Ustawienia → Zadania nocne), bez zmian |
| Paperless: indeks wyszukiwania | 23:30 | wcześniej 00:00, razem z Immichem |
| Paperless: uczenie klasyfikatora | co godzinę o :05, bez 01:05–04:05 | `PAPERLESS_TRAIN_TASK_CRON` |
| Paperless: kontrola spójności | niedziela 05:30 | wcześniej 00:30 |
| Paperless: opróżnianie kosza | 05:45 | wcześniej 01:00 |
| beets: import i analiza essentia | co godzinę, bez 01:30–05:00 | `inbox-loop.sh`, cisza nocna |
| metryki: rozmiary katalogów | co 6 h, bez 01:00–05:30 | bez zmian |
| Firefly: cron | 03:00 | jedno zapytanie HTTP, bez znaczenia dla pamięci |

Historia pamięci każdego kontenera i alarm przy dławieniu się pamięcią: krok 4 HOM-542 (magazyn metryk w CT 109).

**Jak sprawdzić, czy kontener zabił limit:** `docker inspect -f '{{.State.OOMKilled}}' <kontener>`; zużycie teraz: `docker stats --no-stream`; historia: Beszel (strona kontenera, wykres pamięci).

**Alarm.** Gdy pamięć CT 101 (wartość z PVE, bez pamięci podręcznej, czyli to samo co w panelu Proxmoxa) przekroczy **85 %**, linia „hosty” na kafelku „Stan homelabu” żółknie (≥ 95 % czerwona), a „Testy działania” pokazują ostrzeżenie ⚠️ `homepage: pamięć CT 101` (nie ❌: to stan całego CT 101, więc nie cofa wdrożenia `homepage`, HOM-551). Źródło: `hoststats` (`/api/summary` → `pamiec_ct101`, odczyt z PVE co minutę) + smoke co 30 min.

## Dysk CT 101: polityka miejsca

Stan 15.11.2026: dysk systemowy CT 101 ma 59 GB i był zajęty w 90 %. Prawie całość to obrazy Dockera (40,7 GB) i pamięć podręczna budowania (6 GB).

| Co | Jak | Gdzie |
|---|---|---|
| Jednorazowe sprzątanie 15.11 | usunięte nieużywane obrazy i cała pamięć budowania: **90 % → 76 %** (wolne 6 → 14 GB) | `sprzatanie.py --teraz` |
| Sprzątanie co godzinę | o `:10` (poza oknem backupu; do [HOM-1584](https://linear.app/pawel-linkshell-homelab/issue/HOM-1584) raz w niedzielę 07:10, za rzadko: 13–14.12 dysk urósł o ok. 8 GB w dobę): usuwa obrazy, których żaden kontener nie używa **od 7 dni**, i pamięć budowania starszą niż 7 dni. Gdy `df /` pokaże **≥ 85 %** (ok. 81 % w panelu, czyli przed alarmem), ten przebieg nie czeka 7 dni: usuwa wszystkie nieużywane obrazy i całą pamięć budowania; obraz do wycofania zostaje jak niżej | `homelab-sprzatanie.timer` w CT 103 (`.ai/platform/services/smoke/kod`), przez `ssh docker` |
| Obraz do wycofania | dla każdego obrazu, którego używa kontener, zostaje **jedna poprzednia wersja** (najnowsza starsza od używanej), żeby `app-rollback` i `renowacja` miały do czego wrócić. Od [HOM-599](https://linear.app/pawel-linkshell-homelab/issue/HOM-599) tylko przez **7 dni** od zastąpienia: automatyczne wycofanie działa do 24 h po wdrożeniu, a starszą wersję można pobrać z rejestru. Wcześniej trzymane bezterminowo zajmowały 24.11 około 16 GB | ta sama reguła w `sprzatanie.py` |
| Logi kontenerów | Docker pisze logi do `journald` (`/etc/docker/daemon.json`); journald sam ogranicza dziennik (domyślnie 10 % dysku, maks. 4 GB). 15.11: 0,9 GB. Osobna rotacja `json-file` niepotrzebna | CT 101 |
| Alarm | zajętość **≥ 85 %**: linia „hosty” na kafelku „Stan homelabu” żółknie (≥ 95 % czerwona), a „Testy działania” pokazują ostrzeżenie ⚠️ `homepage: dysk CT 101` (bez wycofania wdrożenia, HOM-551) | `hoststats` (`/api/summary` → `dysk_ct101`) + smoke |
| Zapas | powiększenie dysku z 59 do 100 GB (`local-lvm` ma 261 GB wolnego), bez restartu | właściciel, prośba w HOM-249 |

Ręczne sprawdzenie planu bez usuwania (z CT 103):

```bash
python3 /usr/local/lib/homelab-smoke/sprzatanie.py --sucho
```

Dlaczego nie samo `docker image prune -a --filter until=168h`: filtr `until` liczy wiek **obrazu** (datę zbudowania), a nie czas od ostatniego użycia, więc usunąłby poprzednią wersję potrzebną do wycofania. Skrypt zapamiętuje, od kiedy obraz jest nieużywany (`/var/lib/homelab-sprzatanie/stan.json`).

Skutek uboczny: obrazy bazowe używane tylko do budowania lokalnych obrazów (np. `python:3-alpine`) znikną po 7 dniach i przy następnym budowaniu pobiorą się ponownie. To kilkadziesiąt MB, więc zostaje tak.
