# Kopia poza domem: zakres, szyfrowanie, rekomendacja

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-17](https://linear.app/pawel-linkshell-homelab/issue/HOM-17) (projekt „Kopia poza domem”). To badanie i rekomendacja. Wdrożony jest krok 1, [zrzuty baz](#zrzuty-baz) ([HOM-250](https://linear.app/pawel-linkshell-homelab/issue/HOM-250)), i krok 2, [wysyłka poza dom](#wysylka) ([HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251)): skrypt i timer są gotowe, wysyłka ruszy po [konfiguracji przez właściciela](#konfiguracja-wlasciciel) (konto Google i hasło kopii). Ceny są orientacyjne i trzeba je sprawdzić przed zakupem.

## Problem

Wszystkie kopie ([nocny backup](asus-pve-pbs.md), PBS `wd12`) leżą w tym samym mieszkaniu co oryginały: Lenovo PVE, Crucial i ASUS z WD12 stoją obok siebie. Pożar, zalanie, kradzież albo przepięcie zabiera dane i kopię naraz. Chroni przed tym tylko kopia w innym miejscu.

## Co ma trafić poza dom

Rozmiary zmierzone 14.11.2026 (tylko do odczytu, `ssh docker`, `du` w `/mnt/crucial`; `df`: 947 GB z 1,8 TB).

| Dane | Gdzie leżą | Rozmiar | Do odtworzenia? | Poza dom? |
|---|---|---|---|---|
| Biblioteka Immicha (zdjęcia, filmy) | `/mnt/crucial/immich` | **848 GB** | nie, to jedyny egzemplarz | **tak**, najważniejsze i największe |
| Paperless (dokumenty + eksport) | `/mnt/crucial/dokumenty` | ok. 1 GB | nie | **tak** |
| Archiwum poczty | `/mnt/crucial/poczta` | 9 GB | częściowo (Gmail/IMAP, ale nie wszystkie konta) | **tak** |
| Vaultwarden (sejf haseł) | `/opt` w CT 109 (w vzdump) | poniżej 1 GB | nie | **tak**, wymaga zrzutu (patrz niżej) |
| Firefly III, Spliit (bazy) | kontenery w CT 101 | poniżej 1 GB | nie | **tak**, wymaga zrzutu |
| Konfiguracja usług (`/opt/*`, CT 101) | CT 101 rootfs | kilka GB | tak z repozytorium, poza sekretami i bazami | sekrety i bazy tak |
| Repozytorium `homelab` | GitHub | małe | tak, ma kopię na GitHubie | już poza domem |
| Pełne kopie VM/CT (vzdump) | PBS `wd12` | kilkadziesiąt GB (LVM thin: 85 GB użyte) | tak, odbudowa z repozytorium + dane powyżej | nie, za dużo pracy za mało zysku |
| Media (muzyka, filmy) | `/mnt/crucial/media` | 15 GB | tak, z oryginalnych źródeł | nie |
| Cache, indeks Dovecota, `poczta-indeks` | `/mnt/crucial/cache`, `poczta-indeks` | 71 GB + 6 GB | tak | nie |

**Zakres rekomendowany:** Immich + Paperless + poczta + zrzuty baz i sejfu + sekrety (rejestr z [Sekretów](sekrety.md) bez wartości) = **ok. 860 GB, z czego 99% to Immich**. Zmienia się mało: Immich nocą dokłada kilkaset MB (np. 195 MiB 6.11), więc po pierwszym wysłaniu codzienny przyrost to setki MB.

Luka do zamknięcia przy wdrożeniu: dane Vaultwardena i baz leżą dziś tylko w obrazie CT 101 na PBS (vzdump), którego nie da się wysłać plik po pliku. Zamyka ją krok „zrzut do katalogu na Crucial" przed wysyłką (analogicznie do eksportu Paperlessa), wdrożony jako [Zrzuty baz](#zrzuty-baz).

## Opcje

| | A. restic → Google Drive 2 TB (rclone) | B. restic → tani magazyn obiektowy (Backblaze B2 lub Hetzner Storage Box) | C. Drugi PBS (synchronizacja) | D. Zaszyfrowany dysk u rodziny |
|---|---|---|---|---|
| Szyfrowanie | po stronie klienta (restic) | po stronie klienta (restic) | opcjonalne klucz PBS; dziś kopie nieszyfrowane | LUKS |
| Koszt stały | **0 zł** (konto Google 2 TB już jest) | ok. 20–25 zł/mies. za 1 TB (cena orientacyjna) | sprzęt (komputer + dysk 2–4 TB) + prąd u rodziny | dysk 2 TB, ok. 400 zł jednorazowo |
| Praca przy wdrożeniu | mała (jeden timer + skrypt) | mała (jak A) | duża: drugi serwer, VPN, jego aktualizacje i monitoring | mała, ale ręczna co jakiś czas |
| Aktualność kopii (RPO) | doba | doba | doba, ale tylko gdy ASUS jest włączony (01:55–04:47) | tygodnie do miesięcy |
| Odtworzenie 850 GB | pobranie z Drive; przy 100 Mb/s ok. 20 godz., przy 30 Mb/s ok. 3 dni | jak A, ale bez limitów Google | najszybsze, jeśli dysk jest pod ręką; przez internet jak A | zawieźć dysk: godziny |
| Ryzyko | konto Google zablokowane/zawieszone = utrata dostępu (kopia zaszyfrowana, ale niedostępna); limity API Drive; kopia „przy okazji" nie jest umową na backup | niskie; umowa płatna | wysokie utrzymanie, awaria nieobserwowana u rodziny | zapomniana rotacja = stara kopia |
| Test odtwarzania | `restic restore`/`check` z hosta | jak A | restore z PBS | wymaga fizycznego dysku |

Dlaczego nie C: PBS u rodziny wymaga drugiego serwera pod opieką, a ASUS jest włączony tylko 3 godziny na dobę, więc okno synchronizacji jest krótkie i konkuruje z nocnym backupem. Zysk (restore całych VM/CT) jest niewielki, bo gości odbudujemy z repozytorium.

## Rekomendacja

1. **Narzędzie: restic.** Szyfrowanie po stronie klienta (AES-256), deduplikacja, przyrost, `restic check` i `forget --prune` z retencją. Backend przez rclone, więc cel można zmienić bez zmiany reszty.
2. **Cel na start: Google Drive 2 TB** (koszt 0). Wymaga osobnego konta technicznego albo folderu na koncie głównym i uprawnienia OAuth tylko do tego folderu. Drive nie jest usługą kopii zapasowych, więc **wymóg na wejściu: pierwszy `restic restore` próbny**.
3. **Plan wyjścia:** gdy Drive zawiedzie (limity, blokada), przełączamy repozytorium na B2/Hetzner jedną komendą `rclone copy`; koszt ok. 20–25 zł/mies.
4. **Opcjonalnie dysk u rodziny (D)** raz na pół roku jako druga, niezależna kopia najcenniejszego (Immich + dokumenty + sejf). Tanio i bez zależności od jednej firmy, ale ręcznie.
5. **Gdzie działa:** na `pve`, jako osobny timer po obecnej kopii pxar. Restic czyta prosto z Crucial, więc nie potrzebuje ASUS-a ani jego okna 01:55–04:47. Wysyłka ma limit pasma (`--limit-upload`), żeby nie zapchać łącza w ciągu dnia.
6. **Klucz (hasło restica):** trzy egzemplarze, **żaden tylko w Vaultwardenie** (sejf jest w tym samym domu i też jest kopiowany, więc to błędne koło):
   - w Vaultwardenie (do codziennego użycia),
   - wydrukowany w zaklejonej kopercie u zaufanej osoby poza domem albo w sejfie,
   - w menedżerze haseł w chmurze innym niż Vaultwarden (opcjonalnie).
   Bez klucza kopia jest bezużyteczna, więc test odtworzenia z samego wydruku to część wdrożenia.
7. **Co wysyłamy z tajemnic:** rejestr z [Sekretów](sekrety.md) (nazwy, nie wartości) i same sekrety w sejfie (przez eksport Vaultwardena, zaszyfrowany plik JSON). Pliki `.env` zostają poza kopią repozytorium, ale ich zrzut do sejfu idzie z nim.

### Pierwsze wysłanie

Przy łączu z 20 Mb/s wysyłka 850 GB trwa ok. 4–5 dni, przy 50 Mb/s ok. 1,5 dnia (szybkość łącza trzeba zmierzyć; nie ma jej w dokumentacji). Restic wznawia przerwane wysyłanie, więc da się ją robić nocami w oknach z limitem pasma.

## Koszt i czas, podsumowanie

| | Wartość |
|---|---|
| Koszt miesięczny | 0 zł (Drive 2 TB) lub ok. 20–25 zł (B2/Hetzner) |
| Praca wdrożeniowa | ok. 3 zadania: zrzuty baz, timer restica + monitoring, test odtworzenia |
| Czas pełnego odtworzenia | 1–3 dni (zależnie od łącza), Immich jest największy; dokumenty, sejf i poczta wracają w minuty |
| RPO | doba |

## Decyzje do podjęcia

Jedno pytanie do właściciela, w komentarzu przy HOM-17. Po odpowiedzi powstają zadania wdrożeniowe (w Backlogu):

1. Zakres: Immich + dokumenty + poczta + sejf + bazy (rekomendowane), czy bez poczty/Immicha.
2. Cel: Google Drive 2 TB (rekomendowane na start) czy od razu B2/Hetzner.
3. Klucz: gdzie fizycznie leży wydruk (osoba/sejf).
4. Czy dodatkowo dysk u rodziny.

## Zadania wdrożeniowe po decyzji

Wszystkie w projekcie „Kopia poza domem”, każde zawiera kafelek Homepage, kontrolę nocną i aktualizacje (zasady z `CLAUDE.md`).

- Zrzuty Vaultwardena, Firefly i Spliit do katalogu na Crucial przed wysyłką: **zrobione**, [HOM-250](https://linear.app/pawel-linkshell-homelab/issue/HOM-250), opis niżej.
- Timer `restic` na `pve` (skrypt w `deploy/`, `restic check`, retencja, limit pasma) i sprawdzenie po pierwszej nocy: **zrobione w repozytorium**, [HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251), opis [niżej](#wysylka); wysyłka czeka na konfigurację właściciela.
- Test odtworzenia z samego wydruku klucza, wpis w rejestrze sekretów.

## Zrzuty baz { #zrzuty-baz }

Krok 1 wdrożenia ([HOM-250](https://linear.app/pawel-linkshell-homelab/issue/HOM-250)). Co noc ok. 02:00, na początku nocnego `vzdump`, skrypt `zrzuty-baz` na `pve` odkłada bazy z CT 101 jako zwykłe pliki w `/mnt/crucial/zrzuty`, skąd restic ([HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251)) wyśle je poza dom razem z resztą Cruciala. Szczegóły techniczne: [`deploy/nightly-backup`](https://github.com/pawellinkshell/homelab/blob/main/deploy/nightly-backup/README.md) (sekcja „Zrzuty baz przed kopią poza domem”).

| Usługa | Plik w `/mnt/crucial/zrzuty` | Sprawdzenie co noc |
|---|---|---|
| Vaultwarden (sejf) | `vaultwarden/db_<czas>.sqlite3` (nocna kopia bazy, [Sejf](sejf-awaryjnie.md#kopia)) + `vaultwarden-pliki_<czas>.tar.gz` (załączniki, Send) | spójność bazy SQLite, co najmniej 1 użytkownik |
| Firefly III | `firefly/firefly_<czas>.dump` + `firefly-pliki_<czas>.tar.gz` (załączniki) | zrzut ma dane tabel, plik po skopiowaniu jest identyczny |
| Spliit | `spliit/spliit_<czas>.dump` | jak Firefly |

- Zostaje 7 ostatnich nocy; starsze są w nocnej kopii CT 101 na PBS.
- Pliki czyta tylko root na Lenovo (prawa `700`/`600`). Sejf w zrzucie jest zaszyfrowany hasłem głównym jak w samym Vaultwardenie, ale bazy Firefly i Spliit nie, dlatego poza dom idą tylko przez restic (szyfrowanie po stronie klienta).
- **Gdzie widać wynik:** Homepage, strona **Kopie i aktualizacje**, kafelek **Zrzuty baz** (✅ albo ❌ z powodem przy każdej bazie). O 06:00 sprawdza je też `vzdump-check`: brak zrzutów z tej nocy albo błąd = usługa w stanie „failed” i linia `BŁĄD zrzuty baz` w dzienniku.
- **Aktualizacje:** nic nowego do aktualizowania. `pg_dump` pochodzi z obrazu `postgres` danego stosu (Renovate), reszta to `python3` i `pct` z aktualizacji hosta `pve`.

### Odtworzenie baz z zrzutów { #odtworzenie-baz-z-zrzutow }

Plik z `/mnt/crucial/zrzuty` (albo pobrany z kopii poza domem) najpierw na CT 101, na `pve` jako root:

```bash
pct push 101 /mnt/crucial/zrzuty/firefly/firefly_RRRRMMDD_GGMMSS.dump /root/firefly.dump
pct push 101 /mnt/crucial/zrzuty/firefly/firefly-pliki_RRRRMMDD_GGMMSS.tar.gz /root/firefly-pliki.tar.gz
```

Firefly III, w CT 101 jako root (`pct enter 101`):

```bash
cd /opt/firefly
docker compose stop app importer cron bank-sync dokumenty
docker compose exec -T db pg_restore -U firefly -d firefly --clean --if-exists < /root/firefly.dump
docker compose up -d
docker compose exec -T app tar -C /var/www/html/storage/upload -xzf - < /root/firefly-pliki.tar.gz
rm /root/firefly.dump /root/firefly-pliki.tar.gz
```

Spliit tak samo: `pct push 101 /mnt/crucial/zrzuty/spliit/spliit_RRRRMMDD_GGMMSS.dump /root/spliit.dump`, potem w CT 101:

```bash
cd /opt/spliit
docker compose stop app
docker compose exec -T db pg_restore -U spliit -d spliit --clean --if-exists < /root/spliit.dump
docker compose up -d
rm /root/spliit.dump
```

Po odtworzeniu na nowym CT 101 (pusty stos) najpierw `docker compose up -d db`, potem `pg_restore` jak wyżej, potem reszta stosu.

Sejf (CT 109 od HOM-370): `pct push 109 /mnt/crucial/zrzuty/vaultwarden/db_RRRRMMDD_GGMMSS.sqlite3 /opt/vaultwarden/vw-data/kopie/db_RRRRMMDD_GGMMSS.sqlite3` i dalej jak w [Sejf → Sama baza](sejf-awaryjnie.md#odtwarzanie). Załączniki: `tar -C /opt/vaultwarden/vw-data -xzf vaultwarden-pliki_….tar.gz` w CT 101 przy zatrzymanym Vaultwardenie.

## Wysyłka poza dom { #wysylka }

Krok 2 wdrożenia ([HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251)). Skrypt `kopia-poza-domem` na `pve` co dzień o 05:00 wysyła dane z Cruciala programem restic przez rclone na Google Drive. Szczegóły techniczne: [`deploy/nightly-backup`](https://github.com/pawellinkshell/homelab/blob/main/deploy/nightly-backup/README.md) (sekcja „Kopia poza domem”).

### Ustawienia na start

Na pytania 1–5 z HOM-17 nie ma jeszcze odpowiedzi, więc wdrożenie przyjmuje rekomendacje z tej strony. Każdą da się zmienić jednym PR-em.

| Ustawienie | Wartość | Jak zmienić |
|---|---|---|
| Zakres | `/mnt/crucial/immich` (bez `thumbs` i `encoded-video`, Immich odtwarza je z oryginałów), `dokumenty`, `poczta`, `zrzuty` (sejf, Firefly, Spliit); ok. 715 GB; do tego `zdrowie/surowe`, gdy niepuste ([HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278)) | listy `SOURCES` i `OPTIONAL_SOURCES` w skrypcie |
| Cel | Google Drive, folder `homelab-restic`, dostęp rclone tylko do plików, które sam utworzył (`drive.file`) | `KOPIA_REPO` (plan wyjścia niżej) |
| Limit wysyłania | **1500 KiB/s, ok. 12 Mb/s**; pobieranie bez limitu | `KOPIA_LIMIT_KIB` w `kopia-poza-domem.service` albo nakładka (niżej) |
| Godziny | start 05:00, po nocnym backupie i oknie ASUS-a (01:55–04:47); najpóźniej o 01:30 przebieg się kończy, żeby nie konkurować z backupem o 02:00 | `kopia-poza-domem.timer`, `TimeoutStartSec` |
| Żądania do Drive | rclone najwyżej 8 żądań/s (`--tpslimit`), fragment wysyłki 32 MiB (paczka restica 16 MiB idzie jednym kawałkiem), 20 ponowień na poziomie żądania, restic 2 połączenia. Powód: Drive odrzuca za częste żądania, a rclone przekazuje to resticowi jako HTTP 500 (noce 15.11 i 16.11) | `KOPIA_TPS`, `KOPIA_DRIVE_CHUNK`, `KOPIA_POLACZENIA` |
| Retencja | 7 dziennych, 4 tygodniowe, 12 miesięcznych | `KOPIA_KEEP_*` |
| Przegląd | w niedzielę `forget --prune` i `restic check` z odczytem 0,5% danych (ok. 3,5 GB pobrania) | `KOPIA_DZIEN_PRZEGLADU`, `KOPIA_PRZEGLAD_DANYCH` |

**Pierwsze wysłanie** ok. 715 GB przy 12 Mb/s trwa ok. 6 dób (codziennie 05:00–01:30). Przerwany przebieg nie traci pracy: następny pomija to, co już jest na Drive. Google pozwala wysłać 750 GB na dobę, limit jest daleko poniżej. Po pierwszym wysłaniu codzienny przyrost to setki MB, czyli minuty.

Zmiana limitu bez PR (np. po teście prędkości łącza), na `pve` jako root:

```bash
systemctl edit kopia-poza-domem.service
# w edytorze:
# [Service]
# Environment=KOPIA_LIMIT_KIB=3000
```

Wartość w KiB/s: Mb/s × 125 × 0,8 (zostaw 20% łącza wolne). Zmiana działa od następnego przebiegu. Gdy ustawisz nakładkę, wpisz wartość też w tabelę wyżej (PR), żeby repozytorium mówiło prawdę.

### Konfiguracja przez właściciela { #konfiguracja-wlasciciel }

Raz, po wdrożeniu skryptu. Agent nie widzi ani tokenu Google, ani hasła kopii. Dokładne kroki są w prośbie „Dla właściciela” w HOM-251; skrót:

1. Hasło kopii (restic): wygeneruj w Vaultwardenie (wpis `Kopia poza domem — hasło restic`, co najmniej 32 znaki), **wydrukuj** i schowaj w zaklejonej kopercie poza domem. Na `pve` zapisz do `/etc/kopia-poza-domem/haslo` przez `read -rs`.
2. Google Drive: na laptopie z przeglądarką `rclone authorize "drive" "eyJzY29wZSI6ImRyaXZlLmZpbGUifQ"` (zakres `drive.file`), logowanie na koncie Google z 2 TB. Wynik (JSON tokenu) zapisz na `pve` do `/etc/kopia-poza-domem/rclone.conf` przez `read -rs`.
3. `kopia-poza-domem init` na `pve` tworzy repozytorium.

Klucz OAuth rclone (projekt `homelab-rclone-514818`, konto Google „J”) otworzysz z Homepage: strona **Kopie i aktualizacje**, kafelek **Klucz rclone (Google Cloud)** ([HOM-324](https://linear.app/pawel-linkshell-homelab/issue/HOM-324)). To tylko odnośnik do konsoli, bez żadnych danych dostępowych.

Do tego czasu przebieg o 05:00 tylko zapisuje „czeka na konfigurację” (kafelek ⚠️, `vzdump-check` ostrzeżenie, nie błąd).

### Błędy Drive: HTTP 500 { #bledy-drive }

Restic rozmawia z Drive przez `rclone serve restic`. Gdy rclone po swoich ponowieniach nie wyśle pliku, odpowiada resticowi zwykłym HTTP 500, a restic ponawia przez ok. 15 minut i kończy się `Fatal: unable to save snapshot: unexpected HTTP response (500)`. Tak skończyły się wszystkie próby 15.11 i 16.11, każda po 15–20 minutach i ok. 1,5 GB. Sam kod 500 nie mówi, co odrzucił Google.

- Od HOM-251 (poprawka po 16.11) skrypt wypisuje w dzienniku linie `przyczyna: …`: pierwsze różne błędy rclone (`ERROR`), bez anulowanych wysyłek (`context canceled`, to skutek, nie przyczyna) i bez adresów sesji wysyłania. Pierwsza przyczyna jest też w `opis` na kafelku.
- Odczyt dla agenta: `ssh pve-op logs pve kopia-poza-domem.service --since 1d`.
- `rateLimitExceeded`, `userRateLimitExceeded`, `403`: limit żądań. Najczęściej to wspólny klucz rclone ([niżej](#client-id)); pomaga własny `client_id` i niższe `KOPIA_TPS`.
- `storageQuotaExceeded`: brak miejsca na Dysku.
- `invalid_grant`, `401`: token wygasł albo został cofnięty; właściciel robi nowy `rclone authorize` (krok 2 konfiguracji).

### Wspólny klucz rclone do Google Drive { #client-id }

Przy każdym wywołaniu rclone wypisuje ostrzeżenie (`NOTICE`), że działa na wspólnym kluczu aplikacji (`client_id`) rclone dla Google Drive. Google wycofuje ten wspólny klucz w 2026 roku, więc w pewnym momencie kopia przestanie się logować i trzeba założyć własny `client_id` w konsoli Google Cloud. Do tego czasu kopia działa bez zmian; skrypt ukrywa to ostrzeżenie w dzienniku i na kafelku, żeby nie zasłaniało prawdziwych błędów.

**Kiedy:** dopiero po pierwszej udanej nocy kopii poza domem ([HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251/kopia-poza-domem-timer-restic-na-pve-z-limitem-pasma-i-kontrola-po)), czyli gdy kafelek „Kopia poza domem” pokazuje ostatni sukces. Zmiana w trakcie pierwszego wysyłania ryzykuje przerwanie ok. 6 dób pracy.

**Wyjątek: wspólny klucz blokuje pierwsze wysyłanie.** Gdy w dzienniku (`przyczyna: …`, [niżej](#bledy-drive)) albo na kafelku jest `rateLimitExceeded`, `userRateLimitExceeded` lub `403`, a snapshotu jeszcze nie ma (`ostatni_sukces` puste), zmień klucz od razu: nie ma czego tracić, a bez tego pierwsza noc nigdy się nie uda.

**Ważne: zakres dostępu.** Obecny token ma zakres `drive.file`, który widzi tylko pliki utworzone przez *ten sam* `client_id`. Nowy klucz nie zobaczy więc już wysłanych danych w `homelab-restic` i kopia zaczęłaby się od zera (ok. 6 dób). Żeby tego uniknąć, nowy token dostaje zakres `drive` (pełny dostęp do Dysku tego konta). Cena: szerszy dostęp w razie wycieku `rclone.conf` (plik jest `root:root 600`). Zostanie przy `drive.file` oznaczałoby wysłanie całości od nowa, dlatego ta instrukcja go nie opisuje.

#### Krok 1. Projekt w konsoli Google Cloud

1. Otwórz <https://console.cloud.google.com/projectcreate>. Projekt może należeć do dowolnego Twojego konta Google (u nas: konto „J”); konto z 2 TB, na które idzie kopia, wybierasz dopiero przy logowaniu w kroku 6.
2. Nazwa projektu: `homelab-rclone`, **Utwórz**. Poczekaj, aż projekt się utworzy i wybierz go na górnym pasku.

#### Krok 2. Włącz Google Drive API

1. Otwórz <https://console.cloud.google.com/apis/library/drive.googleapis.com> (z wybranym projektem `homelab-rclone`).
2. Kliknij **Włącz**.

#### Krok 3. Ekran zgody OAuth

1. Otwórz <https://console.cloud.google.com/auth/overview> → **Rozpocznij** (Google Auth Platform).
2. Nazwa aplikacji: `homelab-rclone`; adres e-mail pomocy: Twoje konto; **Dalej**.
3. Odbiorcy: **Zewnętrzni** (External); **Dalej**. Dane kontaktowe: Twój e-mail; zaakceptuj zasady; **Utwórz**.
4. **Dostęp do danych** (Data Access) → **Dodaj lub usuń zakresy** → zaznacz `https://www.googleapis.com/auth/drive` → **Aktualizuj** → **Zapisz**.
5. **Elementy marki** (Branding): Google wymaga do publikacji strony głównej i polityki prywatności. Wpisz:
   - **Strona główna aplikacji:** `https://pawellinkshell.github.io/`
   - **Link do polityki prywatności aplikacji:** `https://pawellinkshell.github.io/prywatnosc.html`
   - **Autoryzowane domeny** → **Dodaj domenę:** `pawellinkshell.github.io`
   - logo i warunki korzystania zostaw puste (logo wymusza weryfikację); **Zapisz**.

   Strona to publiczne repozytorium [`pawellinkshell.github.io`](https://github.com/pawellinkshell/pawellinkshell.github.io) z dwoma plikami (`index.html`, `prywatnosc.html`), bez żadnych informacji o homelabie. Bez tych pól przycisk **Opublikuj aplikację** jest wyszarzony.
6. **Odbiorcy** (Audience) → odśwież stronę → **Opublikuj aplikację** (Publish app) → **Potwierdź**. Status ma być **W wersji produkcyjnej** (In production). Żółty komunikat „Twoja aplikacja wymaga weryfikacji” zignoruj: nie wysyłaj aplikacji do weryfikacji, bez niej działa do 100 kont. Użytkowników testowych nie dodawaj.

Publikacja jest konieczna: w trybie **Testowanie** Google unieważnia token odświeżania po 7 dniach i kopia przestałaby się logować. Aplikacja bez weryfikacji Google działa dla Twojego konta; przy logowaniu zobaczysz ostrzeżenie „Google nie zweryfikowało tej aplikacji” (krok 6: **Zaawansowane** → **Przejdź do homelab-rclone (niebezpieczne)**). To Twoja własna aplikacja, nie ma tu ryzyka.

#### Krok 4. Klient OAuth typu Aplikacja komputerowa

1. Otwórz <https://console.cloud.google.com/auth/clients> → **Utwórz klienta**.
2. Typ aplikacji: **Aplikacja komputerowa** (Desktop app); nazwa `rclone-pve`; pola „Używaj tego klienta w przypadku agenta opartego na AI” nie zaznaczaj; **Utwórz**.
3. Skopiuj **Identyfikator klienta** i **Tajny klucz klienta** (możesz też pobrać JSON). Nie wklejaj ich do czatu ani do repozytorium; zapisz je w Vaultwardenie: **Dodaj → Dane logowania**, nazwa `Kopia poza domem — klucz Google rclone`, identyfikator w polu „Nazwa użytkownika”, tajny klucz w polu „Hasło”, w Twoim prywatnym sejfie (nie w kolekcji agentów).

#### Krok 5. Zatrzymaj bieżący przebieg i zrób kopię konfiguracji (na `pve`, jako root)

Zatrzymanie jest bezpieczne: restic wznowi pracę następnego dnia. Komenda sprawdza też, czy kopia jest po udanej nocy.

```bash
systemctl stop kopia-poza-domem.service
cat /mnt/crucial/zrzuty-stan/poza-domem.json
cp -p /etc/kopia-poza-domem/rclone.conf /etc/kopia-poza-domem/rclone.conf.stary
ls -l /etc/kopia-poza-domem/
```

W wyniku `poza-domem.json` sprawdź, że `ostatni_sukces` jest świeży. Jeśli nie, przerwij i wróć po udanej nocy.

#### Krok 6. Nowy token na laptopie z przeglądarką

Na laptopie jest rclone w wersji co najmniej 1.76 ([pobranie](https://rclone.org/downloads/)). Zmienne wpisujesz przez `read`, bez echa:

```bash
read -r -p "client_id: " GCID
read -rs -p "client_secret: " GCSECRET; echo
rclone authorize "drive" "$(printf '{"client_id":"%s","client_secret":"%s","scope":"drive"}' "$GCID" "$GCSECRET" | base64 -w0)"
unset GCID GCSECRET
```

(macOS: `base64 | tr -d '\n'` zamiast `base64 -w0`.) Otworzy się przeglądarka: zaloguj się kontem z 2 TB i zaakceptuj ostrzeżenie o niezweryfikowanej aplikacji. Na końcu rclone wypisze blok między `Paste the following into your remote machine --->` a `<---End paste`; to jedna linia JSON tokenu (`{"access_token":…}`). Skopiuj tylko ją.

#### Krok 7. Zapis do `rclone.conf` (na `pve`, jako root)

Trzy osobne `read`, po jednym na sekret; nic nie trafia do historii powłoki ani do `ps`. Token wklej w całości (jedna linia) po komunikacie.

```bash
read -r -p "client_id: " GCID
read -rs -p "client_secret: " GCSECRET; echo
read -rs -p "token (JSON z rclone authorize): " GCTOKEN; echo
export GCID GCSECRET GCTOKEN
python3 - <<'PY'
import configparser, os
p = "/etc/kopia-poza-domem/rclone.conf"
c = configparser.RawConfigParser()
c.read(p)
s = c["gdrive"]
s["client_id"] = os.environ["GCID"]
s["client_secret"] = os.environ["GCSECRET"]
s["token"] = os.environ["GCTOKEN"]
s["scope"] = "drive"
with open(p, "w") as f:
    c.write(f)
os.chmod(p, 0o600)
PY
unset GCID GCSECRET GCTOKEN
ls -l /etc/kopia-poza-domem/rclone.conf
```

Wynik: `-rw------- 1 root root`. Gdyby skrypt zgłosił `KeyError: 'gdrive'`, sekcja ma inną nazwę: sprawdź `grep '^\[' /etc/kopia-poza-domem/rclone.conf` (nie wyświetlaj całego pliku) i przekaż nazwę w HOM-269.

#### Krok 8. Sprawdzenie połączenia

```bash
export RCLONE_CONFIG=/etc/kopia-poza-domem/rclone.conf
/usr/local/bin/rclone lsd gdrive: 2>&1 | head -20
/usr/local/bin/rclone size gdrive:homelab-restic 2>&1 | tail -5
unset RCLONE_CONFIG
```

Oczekiwane: na liście jest katalog `homelab-restic`, `size` pokazuje dotychczasowy rozmiar repozytorium, a w wyniku **nie ma** linii `NOTICE` o wspólnym kluczu. Jeśli `homelab-restic` nie ma albo jest błąd logowania, wróć do poprzedniej konfiguracji i napisz w HOM-269:

```bash
cp -p /etc/kopia-poza-domem/rclone.conf.stary /etc/kopia-poza-domem/rclone.conf
```

#### Krok 9. Następna noc

Przebieg o 05:00 ruszy sam. Następnego dnia sprawdź na `pve`:

```bash
cat /mnt/crucial/zrzuty-stan/poza-domem.json
journalctl -u kopia-poza-domem.service --since "-26h" --no-pager | tail -30
```

Oczekiwane: `wynik` to `ok` (albo `przerwane` podczas wysyłania, które wznawia się dalej), `ostatni_sukces` ze świeżą datą, w dzienniku nie ma `NOTICE` ani błędów logowania (skrypt i tak ukrywa `NOTICE` z restic, więc kontrolą jest krok 8). Kafelek „Kopia poza domem” na Homepage zielony. Gdy wszystko się zgadza, możesz usunąć `rclone.conf.stary`:

```bash
rm /etc/kopia-poza-domem/rclone.conf.stary
```

Po zakończeniu agent przepisze ten fragment na stan „zrobione” i usunie z niego ostrzeżenie o wycofaniu klucza.

### Gdzie widać wynik

- Homepage, strona **Kopie i aktualizacje**, kafelek **Kopia poza domem**: ostatnia udana kopia, przy pierwszym wysłaniu procent, dodane dane, wynik niedzielnego przeglądu, wersje restic i rclone.
- `vzdump-check` (po nocnym backupie i o 06:00): błąd, gdy ostatni przebieg skończył się błędem albo od ponad 30 godzin nie ma udanej kopii (poza pierwszym wysłaniem).
- Dziennik: `journalctl -u kopia-poza-domem.service` na `pve`.
- Chwilowe błędy Google Drive (np. HTTP 500, 15.11 po 21 minutach): skrypt ponawia `restic backup` do 3 razy w ciągu nocy z 10 min przerwy (`KOPIA_PROB`, `KOPIA_PAUZA_S`); restic nie wysyła ponownie tego, co już poszło. Błąd w kafelku i w `vzdump-check` pojawia się dopiero po wyczerpaniu prób.

### Aktualizacje restic i rclone

Skrypt instaluje przypięte wersje (restic 0.19.1, rclone 1.76.0) z wydań na GitHubie i sprawdza ich sumę SHA256 z repozytorium. Potem co sobotę o 10:30 `kopia-poza-domem-narzedzia.timer` uruchamia ich wbudowane aktualizacje (`restic self-update`, `rclone selfupdate`), które same sprawdzają podpis wydania. Wersje są na kafelku.

### Odtworzenie { #odtworzenie }

Na `pve` (albo na nowym komputerze z restic, rclone, plikiem `rclone.conf` z nowego `rclone authorize` i hasłem z wydruku), jako root:

```bash
export RESTIC_REPOSITORY=rclone:gdrive:homelab-restic
export RESTIC_PASSWORD_FILE=/etc/kopia-poza-domem/haslo
export RCLONE_CONFIG=/etc/kopia-poza-domem/rclone.conf
restic snapshots                                   # lista kopii
restic restore latest --target /mnt/odtworzenie --include /mnt/crucial/dokumenty
restic restore latest --target /mnt/odtworzenie   # wszystko, ok. 715 GB
```

Bazy z `zrzuty/` wracają dalej jak w [Odtworzenie baz z zrzutów](#odtworzenie-baz-z-zrzutow). Bez wydrukowanego hasła kopia jest bezużyteczna; próbne odtworzenie z samego wydruku to osobne zadanie ([HOM-252](https://linear.app/pawel-linkshell-homelab/issue/HOM-252)).

### Plan wyjścia na B2/Hetzner

Gdy Drive zawiedzie (limity, blokada konta): nowy cel w `rclone.conf` (np. `b2`), kopia całego repozytorium jedną komendą, potem zmiana `KOPIA_REPO`:

```bash
RCLONE_CONFIG=/etc/kopia-poza-domem/rclone.conf rclone copy gdrive:homelab-restic b2:<kubelek>/homelab-restic --progress
systemctl edit kopia-poza-domem.service   # Environment=KOPIA_REPO=rclone:b2:<kubelek>/homelab-restic
```

Hasło restica się nie zmienia, snapshoty zostają.
