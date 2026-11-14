# Kopia poza domem: zakres, szyfrowanie, rekomendacja

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-17](https://linear.app/pawel-linkshell-homelab/issue/HOM-17) (projekt „Kopia poza domem”). To badanie i rekomendacja. Wdrożony jest krok 1, [zrzuty baz](#zrzuty-baz) ([HOM-250](https://linear.app/pawel-linkshell-homelab/issue/HOM-250)); wysyłka poza dom jeszcze nie działa. Ceny są orientacyjne i trzeba je sprawdzić przed zakupem.

## Problem

Wszystkie kopie ([nocny backup](asus-pve-pbs.md), PBS `wd12`) leżą w tym samym mieszkaniu co oryginały: Lenovo PVE, Crucial i ASUS z WD12 stoją obok siebie. Pożar, zalanie, kradzież albo przepięcie zabiera dane i kopię naraz. Chroni przed tym tylko kopia w innym miejscu.

## Co ma trafić poza dom

Rozmiary zmierzone 14.11.2026 (tylko do odczytu, `ssh docker`, `du` w `/mnt/crucial`; `df`: 947 GB z 1,8 TB).

| Dane | Gdzie leżą | Rozmiar | Do odtworzenia? | Poza dom? |
|---|---|---|---|---|
| Biblioteka Immicha (zdjęcia, filmy) | `/mnt/crucial/immich` | **848 GB** | nie, to jedyny egzemplarz | **tak**, najważniejsze i największe |
| Paperless (dokumenty + eksport) | `/mnt/crucial/dokumenty` | ok. 1 GB | nie | **tak** |
| Archiwum poczty | `/mnt/crucial/poczta` | 9 GB | częściowo (Gmail/IMAP, ale nie wszystkie konta) | **tak** |
| Vaultwarden (sejf haseł) | `/opt` w CT 101 (w vzdump) | poniżej 1 GB | nie | **tak**, wymaga zrzutu (patrz niżej) |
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
- Timer `restic` na `pve` (skrypt w `deploy/`, `restic check`, retencja, limit pasma) i sprawdzenie po pierwszej nocy.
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

Sejf: `pct push 101 /mnt/crucial/zrzuty/vaultwarden/db_RRRRMMDD_GGMMSS.sqlite3 /opt/vaultwarden/vw-data/kopie/db_RRRRMMDD_GGMMSS.sqlite3` i dalej jak w [Sejf → Sama baza](sejf-awaryjnie.md#odtwarzanie). Załączniki: `tar -C /opt/vaultwarden/vw-data -xzf vaultwarden-pliki_….tar.gz` w CT 101 przy zatrzymanym Vaultwardenie.
