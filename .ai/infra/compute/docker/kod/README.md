# ct101-op — zamknięta lista operacji w CT 101 dla timerów CT 103

Komponent pve-op `docker` (do HOM-1676 `ct101-op`); zainstalowane polecenie i klucz zachowują nazwę `ct101-op`.

Zadanie: [HOM-625](https://linear.app/pawel-linkshell-homelab/issue/HOM-625) (krok 2 planu z [klucze SSH agenta](../../claude/kod/README.md#klucze-ssh-agenta-ct-103-osobny-klucz-na-drogę)).

Timery CT 103 (renowacja, testy działania, sprzątanie, odczyty dzienników) łączą się z CT 101 kluczem `claude@ct103-ct101-op` (alias `ssh docker-op`). Klucz ma w `/home/claude/.ssh/authorized_keys` CT 101 wymuszone polecenie, więc nie daje powłoki:

```
command="/usr/local/sbin/ct101-op --ssh",from="192.168.51.15",restrict ssh-ed25519 AAAA… claude@ct103-ct101-op
```

Operacje (`ssh docker-op help`): `czytaj <plik z listy>`, `ps <stos>`, `inspect <kontener>` (bez zmiennych środowiska i montowań), `logs <kontener> [<minuty>]`, `sonda <stos>` (uruchamia w kontenerze `<stos>-webserver-1` plik `/opt/<stos>/<stos>_probe.py`, który stos instaluje sobie sam przez `app-deploy`; dziś ma go paperless; stos z `host_ops.probe` o rodzaju `dovecot` zamiast pliku sprawdza, czy Dovecot widzi INBOX), `df`, `obrazy` (identyfikator, tagi, skróty, data utworzenia i rozmiar każdego obrazu oraz obrazy w użyciu), `usun-obraz <id|repo:tag>…` (nigdy `-f`), `cache-prune [wszystko]`, `zrzut <stos>` i `potwierdz <stos> <commit>` (niżej). Każde wywołanie trafia do `journalctl -t ct101-op`.

Lista modułów ([HOM-2123](https://linear.app/pawel-linkshell-homelab/issue/HOM-2123)): pliki dla `czytaj` i sondy bez pliku pochodzą z pól `host_ops.files` i `host_ops.probe` w `module.yaml` modułów. `module_contracts.py --write` generuje z nich `kod/moduly.json`, a `pve-op deploy docker` instaluje go jako `/usr/local/lib/ct101-op/moduly.json` (właściciel root). `ct101-op` nie czyta w CT 101 żadnego kontraktu. Plik w repo pilnuje `run_checks` (inny niż kontrakty = czerwony) i leży w katalogu tego komponentu, którego agent modułu nie może zapisać. Kod przyjmuje tylko dokładne ścieżki pod `/opt/<moduł>/`; zły plik oznacza listę pustą, nie szerszą.

Zrzut przed wdrożeniem ([HOM-2156](https://linear.app/pawel-linkshell-homelab/issue/HOM-2156)): `zrzut` i `potwierdz` uruchamiają zainstalowany `/usr/local/lib/ct101-op/pre_deploy_dump.py` (właściciel root). Wywołuje je tylko `wdroz.py`, opis zrzutu: [kopia nocna](../../../../platform/services/nightly-backup/kod/README.md#zrzut-przed-wdrozeniem). Nazwa stosu musi być na liście `kod/dumps.json` (instalowana obok skryptu, właściciel root); bazy i ścieżki też są z niej, nie od wywołującego. Zły plik oznacza brak zrzutu, czyli brak wdrożenia. Listę wpisuje się ręcznie, a `test_docker.py` porównuje ją z kontraktami modułów (`state.databases` z `dump: pre_deploy`). Wynik to identyfikatory, nazwy i liczby, bez treści. Na czas kopii skrypt zatrzymuje usługi stosu i uruchamia je z powrotem także po błędzie. Limitu czasu tu nie ma, bo przerwany skrypt zostawiłby je zatrzymane. Plik jest kopią `.ai/platform/services/smoke/kod/pre_deploy_dump.py` (pilnuje `test_docker.py`): zmień tamten, potem `cp`. Po zmianie listy baz najpierw `ssh pve-op deploy docker`, potem `ssh pve-op deploy smoke`; do tego czasu `wdroz.py` nie wdraża nowego obrazu stosu, którego lista jest inna.

- Klucz: plik `id_ed25519_ct101_op` w CT 103 (odcisk `…YKg`), wpis wyżej w CT 101, alias `docker-op` w CT 103.
- Działa jako `claude` (grupa `docker`, jak `ssh docker`), bez `sudo`. Plik należy do roota, więc agent nie może sam poszerzyć listy; dlatego nie ma pliku `sudoers`, którego `pve-op deploy` i tak nie instaluje.
- Instalacja: `ssh pve-op deploy docker` (CT 101 zmienia się tylko w nocy, 23:00–06:00). Kod sondy należy do modułu stosu ([HOM-2005](https://linear.app/pawel-linkshell-homelab/issue/HOM-2005)), nie do tego komponentu. Plik w `/opt` należy do `claude` (uid 1000), a nie do roota; nie poszerza to klucza timerów, bo lista nie ma operacji zapisu do `/opt`, a sonda działa tylko w kontenerze swojego stosu.
- Przełączenie timera: każdy timer ma własną zmienną hosta; wartość kończąca się na `-op` przełącza go na słowa `ct101-op`, domyślne `docker` nic nie zmienia. Zmienne z wartością `docker-op` (`WDROZ_SSH_HOST`, `SMOKE_SSH_HOST`, `SPRZATANIE_SSH_HOST`, `ZDARZENIA_SSH_HOST`, `PRZEJECIA_SSH_HOST`, `CU_SSH_HOST`, `LANGFUSE_SSH_HOST`). Wartość ustawia nakładka `docker-op.conf` jednej jednostki CT 103 (nigdy szablon `ct103-zadanie@`); wycofanie: `ssh pve-op deploy-rollback <komponent>` usuwa nakładkę. Przełączone ([HOM-636](https://linear.app/pawel-linkshell-homelab/issue/HOM-636)): `ZDARZENIA_SSH_HOST`, `LANGFUSE_SSH_HOST` (komponent `claude`), `CU_SSH_HOST` (komponent `tokens`), `SPRZATANIE_SSH_HOST` (komponent `smoke`, HOM-1929), `WDROZ_SSH_HOST` (komponent `smoke`, HOM-1927). Wyjątek: `PRZEJECIA_SSH_HOST` nie ma nakładki, ustawia ją [`ct103-weekly`](../../../../modules/glos/kod/ct103-weekly) modułu `glos` (zadanie `modules-weekly`, HOM-2006); wycofanie: wartość `docker` w tym pliku przez PR, działa od następnego przebiegu, bo zadanie rusza z `origin/main`.
- Testy: `python3 .ai/infra/compute/docker/kod/test_docker.py`.
- `instaluj-docker-apt.sh` ([HOM-1899](https://linear.app/pawel-linkshell-homelab/issue/HOM-1899)): wspólna instalacja Docker Engine z oficjalnego repozytorium apt (klucz `docker.asc`, `docker.sources`, pakiety). Wywołuje ją `ct/setup.sh` w CT 108 (`bramka`) i CT 109 (`krytyczne`); oba `utworz-ct.sh` wgrywają ją do CT razem z `setup.sh`. Nie jest częścią komponentu `docker` ani niczego w CT 101.

## Porty za jednym logowaniem (HOM-1940)

[`ct/porty-sso.service`](ct/porty-sso.service) zamyka w CT 101 bezpośredni dostęp z sieci do aplikacji, które pod `lab.home` stoją za jednym logowaniem ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)). Porty `8120` (Spliit), `1984` (wizjer), `8175` (Wiedza agentów) i `8001` (Immich Power Tools, [HOM-2040](https://linear.app/pawel-linkshell-homelab/issue/HOM-2040)) odpowiadają tylko Caddy (`.24`), bramce (`.25`) i CT 109 (`.26`: Gatus i kafelki). Kontenery samej CT 101 (paragony → Spliit) i węzeł Tailscale `rozliczenia` nie są filtrowane. Panel „Dom” zamyka osobna reguła w [CT 109](../../krytyczne/kod/README.md).

Instalacja i kontrola (właściciel, root na `pve`, po scaleniu i po wdrożeniu kafelków Homepage):

```bash
curl -fsSL https://raw.githubusercontent.com/pawellinkshell/homelab/main/.ai/infra/compute/docker/kod/ct/porty-sso.service | pct exec 101 -- tee /etc/systemd/system/porty-sso.service >/dev/null
pct exec 101 -- systemctl daemon-reload
pct exec 101 -- systemctl enable porty-sso.service
pct exec 101 -- systemctl restart porty-sso.service
pct exec 101 -- iptables -S PORTY-SSO
```

`ssh pve-op deploy docker` nie instaluje tej reguły (wgrywa tylko `ct101-op` i pliki obok niego: `moduly.json`, `dumps.json`, `pre_deploy_dump.py`), więc po każdej zmianie pliku właściciel powtarza te komendy.

Działa, gdy z komputera w domu `curl -m 5 http://192.168.51.12:8120` dostaje odmowę, a `https://lab.home:8120` otwiera logowanie. Wycofanie: `pct exec 101 -- systemctl disable --now porty-sso`. Testy: `python3 .ai/infra/compute/docker/kod/test_porty_sso.py` (każda aplikacja z `import sso` w Caddyfile ma regułę, a restart Dockera nie zdejmuje żadnej reguły zapory).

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
| `pytania-whisper` (HOM-355; od HOM-506 Parakeet, od HOM-1962 także Canary), `pytania` | 2,8 GB, 0,1 GB | 4 GiB, 512 MiB |
| `essentia` (beets) | 1,23 GB | 3 GiB (już był), od HOM-542 2 GiB |

Od [HOM-542](https://linear.app/pawel-linkshell-homelab/issue/HOM-542) (24.11) `paperless-webserver` ma 2 GiB: po zmianach z HOM-358 i HOM-361 ten sam duży skan zajmuje najwyżej ok. 0,9 GiB. Kontenery testowe uruchamiamy zawsze z `--memory`.

### Każdy kontener z limitem i rezerwacje (HOM-542)

**Co się działo.** Tydzień 17–23.11 (historia z Proxmoxa co 30 min, a 23.11 co minutę): procesy w CT 101 czekały na pamięć przez 82–88 % czasu w środę 18.11 01:00–02:00 i 12:30–13:00 oraz w poniedziałek 23.11 13:54–13:59. Za każdym razem pamięć CT była zajęta w ok. 9,2 z 10 GiB. Bez swapu jądro wyrzucało z pamięci pliki programów i wczytywało je od nowa, więc cały CT stał, a load hosta rósł do ok. 590. 23.11 skończyło się po 5 minutach, gdy zwolniło się 1,7 GB.

**Co jest teraz.**

* **Limit (`mem_limit`) ma każdy kontener w CT 101.** Wartość to kilkukrotność zużycia z 24.11 (`ct101_kontener_pamiec_bajty`), co najmniej 64 MiB; Tailscale 128 MiB, bazy 256–512 MiB, Postgres Immicha 2 GiB, `poczta-odsiew` 1 GiB (uruchamia `claude -p`). Limit nie jest rezerwacją: suma limitów jest większa niż pamięć CT i tak ma być. Limit ogranicza szkodę: gdy jeden kontener zacznie rosnąć, jądro zabija proces w nim, zanim zabraknie pamięci reszcie.
* **Rezerwacje (`mem_reservation`) mają usługi używane na co dzień**, łącznie ok. 3,1 GiB: `immich_server` 768 MiB, `immich_postgres` 640 MiB, `paperless-webserver` 512 MiB, `glos-piper` i `glos-speech-to-phrase` po 256 MiB, `zdrowie-influxdb` 256 MiB, `jellyfin` 192 MiB, `immich_redis` 128 MiB, bazy Paperlessa i Firefly po 64 MiB. W cgroup v2 to `memory.low`: gdy w CT brakuje pamięci, jądro najpierw zabiera ją kontenerom bez rezerwacji (zadania wsadowe), a te usługi zachowują swój zestaw roboczy.
* **Reguła rozmiaru CT:** zwykłe zużycie wszystkich kontenerów (ok. 6,4 GiB 24.11) + największy pojedynczy skok (Parakeet lub essentia, do 2 GiB) + 1 GiB zapasu musi się mieścić w pamięci CT. Przy 10 GiB nie ma zapasu, stąd prośba do właściciela o więcej pamięci dla CT 101 (krok 1 HOM-542). Stan z 25.12 (HOM-1962): CT ma 14 GiB, zwykłe zużycie to ok. 6,2 GiB, a drugi model mowy dodaje ok. 1,5 GiB, więc reguła jest spełniona.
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
| Sprzątanie co godzinę | o `:10` (poza oknem backupu; do [HOM-1584](https://linear.app/pawel-linkshell-homelab/issue/HOM-1584) raz w niedzielę 07:10, za rzadko: 13–14.12 dysk urósł o ok. 8 GB w dobę): usuwa obrazy, których żaden kontener nie używa **od 7 dni**, i pamięć budowania starszą niż 7 dni. Gdy `df /` pokaże **≥ 85 %** (ok. 81 % w panelu, czyli przed alarmem), ten przebieg nie czeka 7 dni: usuwa wszystkie nieużywane obrazy i całą pamięć budowania; obraz do wycofania zostaje jak niżej | `homelab-sprzatanie.timer` w CT 103 (`.ai/platform/services/smoke/kod`), przez `ssh docker-op` (nakładka `homelab-sprzatanie-docker-op.conf`, [HOM-1929](https://linear.app/pawel-linkshell-homelab/issue/HOM-1929); wycofanie `ssh pve-op deploy-rollback smoke` albo wartość `docker`) |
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
