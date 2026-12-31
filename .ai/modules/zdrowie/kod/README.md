# Zdrowie

Dane z zegarka Garmin Fenix 7 Pro, wagi i ciśnieniomierza Withings oraz wagi Tanita RD-545 ([HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278)). Opis dla właściciela: [rozdział niżej](#opis-dla-wlasciciela-hom-278).

Zasada (decyzja właściciela 14.11.2026): **bez synchronizacji między aplikacjami**. Każde źródło pobieramy wprost od producenta i nic nie wysyłamy do innej aplikacji. Każde źródło ma dwie warstwy:

1. **Surowe archiwum** `/mnt/crucial/zdrowie/surowe`: pliki dokładnie takie, jakie zwróciło API (JSON, FIT, CSV) i jednorazowe eksporty (ZIP). Tylko dopisywanie: plik raz zapisany nigdy nie jest nadpisywany ani usuwany (tryb `0444`). Kopia nocna (PBS, `host/zdrowie-auto`) i poza domem (restic).
2. **Wykresy**: InfluxDB + Grafana. Baza `Zdrowie` powstaje wyłącznie z archiwum i da się ją w każdej chwili odbudować (`odbuduj`); test `test_rebuild_equals_incremental_and_is_repeatable` pilnuje, że odbudowa daje tę samą bazę co codzienne ładowanie.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/zdrowie` (w `pve-op [apps]`: `ssh pve-op app-deploy zdrowie`; po aktualizacji obrazów przez Renovate wdrożenie ręczne) |
| W domu | [http://192.168.51.12:8150](http://192.168.51.12:8150) (Grafana, konto `admin`) |
| Poza domem | `https://zdrowie.tail5ef6d5.ts.net` (Tailscale, sidecar `zdrowie`, tylko tailnet, bez Funnel) |
| Archiwum | `/mnt/crucial/zdrowie/surowe` (w kontenerze `/archiwum`) |
| Skrzynka importu | `/mnt/crucial/zdrowie/do-importu/<zrodlo>/` (`garmin`, `withings`, `tanita`, `apple`) |
| Stan modułu | `/mnt/crucial/zdrowie/stan/stan.json`: czasy pobrań, błędy, liczba nowych plików; **nigdy wartości zdrowotne**. Panel startowy czyta tylko opublikowany `/opt/pub/zdrowie/summary.json` (kafelek „Stan modułów”, [HOM-2122](https://linear.app/pawel-linkshell-homelab/issue/HOM-2122)) |
| Publikowane podsumowanie | `/opt/pub/zdrowie/summary.json` ([HOM-1992](https://linear.app/pawel-linkshell-homelab/issue/HOM-1992)): stan źródeł i data danych dla kafelka „Stan modułów”; **nigdy wartości zdrowotne**. Katalog zakłada się raz: [DEPLOY.md](../deploy/DEPLOY.md) |
| Sekrety | `/opt/zdrowie/.env` (600, wzór [`.env.example`](.env.example)); `/opt/zdrowie/sekrety/` (700): `withings-client-id`, `withings-client-secret`, `withings-refresh`, `garmin-tokeny/`; `/opt/zdrowie/garminconnect-tokens/` (garmin-grafana); `/opt/zdrowie/tanita-konfig/scaleconnect.yaml` (login My TANITA) |
| Inne dane | `/opt/zdrowie/influxdb`, `grafana-dane`, `tanita/tanita.csv`, `ts-state`: dysk CT 101, nocny `vzdump` |

## Kontenery

| Kontener | Co robi |
|---|---|
| `zbieracz` | Obraz lokalny (`Dockerfile`, Python 3.13 + `garminconnect`). Codziennie o 06:30 (poza oknem kopii 01:55–05:00; po starcie od razu, jeśli ostatnia próba była ponad 26 h temu): skrzynka importu → archiwum, Garmin, Withings, Tanita → archiwum, potem archiwum → baza `Zdrowie`. |
| `smartscaleconnect` | SmartScaleConnect 0.4.2: My TANITA → `/opt/zdrowie/tanita/tanita.csv` co 24 h. Nic nie wysyła do innych aplikacji. Zbieracz kopiuje CSV do archiwum, gdy się zmieni. |
| `garmin-fetch-data` | garmin-grafana: gotowe pulpity Garmina (baza `GarminStats`). Osobne logowanie do Garmina. Te dane da się zawsze pobrać z Garmina ponownie; źródłem prawdy jest archiwum. |
| `influxdb` | InfluxDB 1.x z logowaniem (Renovate nie proponuje 2.x: garmin-grafana i wykresy używają API 1.x). Użytkownicy: `zdrowie_admin` (zbieracz; tworzy i odbudowuje bazę `Zdrowie`), `garmin` (garmin-grafana, `GarminStats`), `grafana` (tylko odczyt obu baz). |
| `grafana` | Grafana (wersja w `docker-compose.yml`). Źródła danych i pulpit „Zdrowie (archiwum)” z plików (`grafana/`). |
| `tailscale` | Sidecar `zdrowie`, HTTPS w tailnecie do Grafany. |

## Co pobiera zbieracz

| Źródło | Jak | Do archiwum |
|---|---|---|
| Garmin | `garminconnect` (wersja w `requirements.txt`), własne tokeny w `sekrety/garmin-tokeny` | Dni D-3..D-1 (zegarek dosyła dane z opóźnieniem): `podsumowanie`, `sen`, `hrv`, `stres`, `tetno`, `oddech`, `spo2`, `kroki`, `intensywnosc`, `nawodnienie`, `gotowosc`, `status_treningu`, `body_battery`, `sklad_ciala`, `cisnienie`, `aktywnosci`; każdy trening jako oryginalny ZIP z plikiem FIT w `garmin/fit/RRRR/MM/<id>.zip` (pobierany raz). |
| Withings | Oficjalne API, OAuth2 (własna aplikacja deweloperska, zakres `user.metrics`), `getmeas` dla wszystkich typów pomiarów | Strony odpowiedzi `getmeas` bez zmian. Pierwsze pobranie: cała historia (`lastupdate=0`), potem zmiany z ostatniej doby. Refresh token zmienia się przy każdym użyciu i jest zapisywany od razu (600). Eksport z aplikacji („Pobierz moje dane”, `withings/eksport/*.zip`, HOM-328) też trafia na wykresy: `bp.csv`, `weight.csv`, `height.csv`, `other.csv` (wyniki EKG i HRV), `aggregates_*.csv` (dzienne kroki, dystans, piętra, kalorie). Czasy w CSV są lokalne (Europe/Warsaw). Pomiar `withings` ze znacznikiem `zrodlo=eksport`; gdy API ma ten sam typ i czas, wygrywa API; przy dwóch eksportach wygrywa późniejszy (wg znacznika importu; plik bez znacznika, skopiowany ręcznie, liczy się jako najstarszy). Bez wykresów zostają w zipie: `raw_tracker_*` (próbki z opaski), `signal.csv` (przebiegi EKG), `activities.csv`. |
| Tanita | SmartScaleConnect → CSV | Kopia CSV, gdy się zmieni. Eksport z My TANITA (`tanita/eksport/*.csv`, inne nazwy kolumn, braki jako `-`) też trafia na wykresy, łącznie z pomiarami segmentowymi; przy tym samym czasie ważenia wygrywa CSV z SmartScaleConnect. |
| Apple Zdrowie | tylko eksport (`apple/eksport/*.zip` z `export.xml` lub `eksport.xml` z polskiego iPhone'a, albo sam plik XML) | Na wykresy (pomiar `apple`, znacznik `zrodlo` = aplikacja źródłowa): ciśnienie skurczowe i rozkurczowe, tętno, waga. Zastępuje historię Withings, gdy API Withings nie jest jeszcze autoryzowane. Rekordy zapisane przez aplikację Withings są pomijane, gdy dane Withings (eksport albo API) mają ten sam typ i czas: bez podwójnych linii. |

Nazwy plików: `<zrodlo>/RRRR/MM/RRRR-MM-DD-<nazwa>.<ext>`. Gdy ten sam dzień przyjdzie później z inną treścią, obok powstaje `…-<nazwa>.v<znacznik UTC>.<ext>`; wykresy biorą najnowszą wersję. Eksporty: `<zrodlo>/eksport/<znacznik>-<nazwa pliku>`.

## Polecenia

W CT 101, w `/opt/zdrowie`:

```bash
docker compose run --rm zbieracz stan                 # stan bez wartości zdrowotnych
docker compose run --rm zbieracz pobierz [garmin|withings|tanita]
docker compose run --rm zbieracz importuj             # skrzynka importu → archiwum
docker compose run --rm zbieracz historia-garmin 2020-01-01   # pełna historia dni z API (wznawialne)
docker compose run --rm zbieracz odbuduj              # baza Zdrowie od zera z archiwum
docker compose run --rm -it zbieracz garmin-loguj     # logowanie (właściciel)
docker compose run --rm -it zbieracz withings-autoryzuj   # zgoda Withings (właściciel)
```

Testy (bez sieci, dane syntetyczne): `python3 .ai/modules/zdrowie/kod/zbieracz/test_zbieracz.py`.

## Wdrożenie (agent)

1. Katalogi: `ssh pve-op mkdir-app 101 zdrowie`; w CT 101 jako `claude` (`/mnt/crucial` ma tam tryb 777, właściciel na hoście wychodzi 101000): `mkdir -p /mnt/crucial/zdrowie/{surowe,stan,do-importu/{garmin,withings,tanita,apple}}`. Pas 3 niepotrzebny (wdrożenie 2026-11-14).
2. Pliki z `main` do `/opt/zdrowie` (`docker-compose.yml`, `Dockerfile`, `requirements.txt`, `zbieracz/`, `grafana/`, `ts-config/`); w CT 101 `install -d -m 700 sekrety tanita-konfig garminconnect-tokens` i `mkdir -p influxdb grafana-dane tanita ts-state` (właściciel 1000).
3. Pulpity garmin-grafana z przypiętego commitu (nie trzymamy ich w repo, 340 KB):

   ```bash
   cd /opt/zdrowie/grafana/dashboards
   C=8375155517b1e6cfc483f91739a801570f91f976
   curl -fsSLo garmin.json https://raw.githubusercontent.com/arpanghosh8453/garmin-grafana/$C/Grafana_Dashboard/Garmin-Grafana-Dashboard.json
   echo "27593c37f607d772ea701c73527dff6e15079448f17796f3099108a02afeb517  garmin.json" | sha256sum -c
   sed -i 's/${DS_GARMIN_STATS}/garmin_influxdb/g' garmin.json
   ```

4. `.env` (600) według `.env.example`: trzy hasła InfluxDB i hasło Grafany z `openssl rand -hex 24` (agent może je wygenerować, nie pokazując; hasło Grafany właściciel odczytuje z pliku i zapisuje w sejfie).
5. `docker compose build zbieracz && docker compose up -d influxdb grafana zbieracz` (sidecar, `garmin-fetch-data` i `smartscaleconnect` po krokach właściciela).
6. Sprawdzenie: `docker compose ps`, `curl -s http://192.168.51.12:8150/api/health`, wiersze „Zdrowie” w kafelku „Stan modułów” na Homepage.

## Kroki właściciela

Opis krok po kroku: [Konfiguracja](#konfiguracja). W skrócie: aplikacja deweloperska Withings + zgoda, logowanie do Garmina (zbieracz i garmin-grafana osobno), login My TANITA, klucz Tailscale, eksporty całej historii do skrzynki importu.

## Aktualizacje

- Obrazy w `docker-compose.yml`: Renovate (PR do przejrzenia przez właściciela, ten stos nie ma automatycznego merge'a) i WUD na Homepage. `garmin-fetch-data` jest na `latest` z przypiętym skrótem, bo tylko ten obraz ma poprawkę logowania do Garmina z lipca 2026 (ostatnie wydanie z numerem, v0.5.0, nie loguje się); Renovate proponuje nowe skróty. Zamienić na numer wersji, gdy autor wyda poprawione wydanie.
- `Dockerfile` (obraz bazowy, tylko Python 3.13.x) i `requirements.txt` (`garminconnect` z zależnościami): Renovate, grupa „Zbieracz zdrowia”. Po merge'u: `ssh pve-op app-deploy zdrowie` kopiuje pliki i buduje obraz `zbieracz`. WUD pomija ten obraz lokalny (`wud.watch=false`).
- Wdrożenie zmian z repo: `ssh pve-op app-diff zdrowie`, potem `ssh pve-op app-deploy zdrowie` ([`manifest.json`](manifest.json), HOM-417); zmiana kodu `zbieracz/`, `Dockerfile` albo `requirements.txt` buduje obraz `zbieracz` przed `up -d`. Poza manifestem: `.env`, `sekrety/`, tokeny Garmina, konfiguracja Tanity i dane.
- System CT 101: `unattended-upgrades`.

## Prywatność

- Wartości zdrowotne nie trafiają do repo, Linear, logów, pliku stanu ani kafelka. Logi zawierają tylko nazwy źródeł, liczby plików i błędy HTTP; kafelek pokazuje tylko, kiedy udało się pobrać dane.
- Dostęp tylko z LAN i tailnetu, bez Funnel i bez przekierowania portów. Grafana z hasłem; rejestracja wyłączona.
- Archiwum poza domem jest szyfrowane przez restic.
- Klucze i hasła tylko w CT 101 (`/opt/zdrowie/.env`, `/opt/zdrowie/sekrety/`), opisane w [Sekretach](../../../platform/services/vaultwarden/kod/README.md#sekrety-i-sejf-bitwarden).

<a id="opis-dla-wlasciciela-hom-278"></a>

## Opis dla właściciela (HOM-278)

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278). Stos jest gotowy w repo; pobieranie ruszy po [konfiguracji](#konfiguracja) (konta Withings, Garmin i My TANITA).

Dane z zegarka **Garmin Fenix 7 Pro**, wagi i ciśnieniomierza **Withings** oraz wagi **Tanita RD-545** w jednym miejscu, na własnym serwerze, z wykresami w Grafanie.

### Jak to działa

Nie ma synchronizacji między aplikacjami: nic nie jest wysyłane z Withings do Garmina ani z Tanity do Garmina. Każde źródło pobieramy wprost od producenta, codziennie o 06:30.

Każde źródło ma dwie warstwy:

1. **Surowe archiwum**: pliki dokładnie takie, jakie oddał producent (JSON z API, treningi jako pliki FIT, CSV z Tanity, eksporty ZIP). Każdy plik ma datę w nazwie. Raz zapisany plik nigdy nie jest zmieniany ani usuwany; jeśli producent poprawi dane z danego dnia, obok powstaje nowa wersja. Archiwum leży na dysku Crucial i jest w nocnej kopii (PBS) oraz w kopii poza domem (szyfrowanej).
2. **Wykresy**: Grafana na danych zbudowanych z archiwum. Bazę wykresów można w każdej chwili skasować i odbudować z archiwum; nic się nie traci.

Dodatkowo działa **garmin-grafana**: gotowe, rozbudowane pulpity Garmina (sen, tętno, Body Battery, treningi). Ma własne logowanie do Garmina i własną bazę, którą w razie potrzeby pobiera się z Garmina od nowa.

| Co | Gdzie |
|---|---|
| Wykresy w domu | [http://192.168.51.12:8150](http://192.168.51.12:8150) (Grafana, konto `admin`) |
| Wykresy poza domem | `https://zdrowie.tail5ef6d5.ts.net` (tylko z Tailscale) |
| Stan pobierania | Homepage → kafelek **Stan modułów**, wiersze „Zdrowie”: kiedy ostatnio udało się pobrać każde źródło (kafelek „Pobieranie danych zdrowotnych” to tylko link) |
| Archiwum | `/mnt/crucial/zdrowie/surowe` na Lenovo |
| Eksporty do wczytania | `/mnt/crucial/zdrowie/do-importu/garmin`, `…/withings`, `…/tanita`, `…/apple` |

### Co jest pobierane

| Źródło | Co | Historia |
|---|---|---|
| Garmin | podsumowanie dnia, sen, HRV, stres, tętno, oddech, SpO2, kroki, minuty intensywne, nawodnienie, gotowość treningowa, status treningowy, Body Battery, skład ciała, ciśnienie; każdy trening jako oryginalny plik FIT | z API dzień po dniu wstecz (agent uruchamia raz) + Twój eksport z konta Garmin |
| Withings | wszystkie pomiary z oficjalnego API: waga, skład ciała, ciśnienie, tętno i inne; z eksportu „Pobierz moje dane” na wykresy trafiają też wyniki EKG (QRS, PR, QT, QTc, migotanie, zastawki), HRV i dzienne kroki z opaski | całość przy pierwszym pobraniu + Twój eksport „Pobierz moje dane” (pierwszy wczytany 16.11.2026, [HOM-328](https://linear.app/pawel-linkshell-homelab/issue/HOM-328)) |
| Tanita | wszystkie ważenia z My TANITA (SmartScaleConnect, tylko do pliku CSV) | całość przy każdym pobraniu + eksport CSV z My TANITA (trafia też na wykresy, razem z pomiarami segmentowymi) |
| Apple Zdrowie (opcjonalnie) | eksport z iPhone'a do archiwum; na wykresy trafiają ciśnienie, tętno i waga (np. historia z Withings zapisana w Apple Zdrowie) | jednorazowo |

<a id="konfiguracja"></a>

### Konfiguracja

Robisz to raz. Agent przygotuje stos i poprosi w Linear o te kroki z pełnymi poleceniami. Żadnych haseł ani kluczy nie wklejasz do czatu: wpisujesz je w terminalu, a polecenie `read -rs` ich nie wyświetla.

Polecenia w CT 101 uruchamiasz z konsoli Lenovo: `pct enter 101`, potem `cd /opt/zdrowie`.

#### Withings

1. Własna aplikacja deweloperska Withings tylko dla tego stosu: [https://developer.withings.com/dashboard/](https://developer.withings.com/dashboard/) → **Create an application** → **Public API integration**. Nazwa np. `homelab-zdrowie`, adres zwrotny (callback) dokładnie `http://localhost:8766/withings-zdrowie`.
2. Identyfikator i sekret aplikacji zapisujesz w CT 101 przez `read -rs` (dwa osobne polecenia) do `/opt/zdrowie/sekrety/withings-client-id` i `/opt/zdrowie/sekrety/withings-client-secret`.
3. `docker compose run --rm -it zbieracz withings-autoryzuj`: polecenie pokaże adres; otwierasz go w przeglądarce, logujesz się do Withings i zgadzasz. Przeglądarka przejdzie na `http://localhost:8766/…` i pokaże błąd: to normalne. Kopiujesz cały adres z paska i wklejasz w terminalu.

Jeśli logowanie do Withings chwilowo nie działa (np. nie przychodzi SMS z kodem), historię wczytasz z eksportu aplikacji Withings (patrz [Eksport Withings](#eksport-withings)) albo z eksportu Apple Zdrowie (aplikacja Withings zapisuje tam pomiary, gdy ma włączoną integrację). Bieżące pomiary i tak przyjdą z API Withings, kiedy zgoda zadziała.

Dlaczego osobna aplikacja, a nie ta z inwentarza smart home ([HOM-267](https://linear.app/pawel-linkshell-homelab/issue/HOM-267)): Withings przy każdym odświeżeniu wydaje nowy klucz i unieważnia poprzedni. Dwa programy na jednej aplikacji i jednym koncie mogłyby sobie nawzajem unieważniać dostęp. Inwentarz ma też inny zakres (tylko lista urządzeń, `user.info`), a ten stos czyta pomiary (`user.metrics`).

#### Garmin

1. `docker compose run --rm -it zbieracz garmin-loguj`: e-mail, hasło i kod MFA wpisujesz w terminalu; zostają tylko tokeny w `/opt/zdrowie/sekrety/garmin-tokeny`.
2. `docker compose run --rm -it garmin-fetch-data`: to samo dla garmin-grafana (tokeny w `/opt/zdrowie/garminconnect-tokens`). Gdy zacznie pobierać dane, `Ctrl+C`, potem `docker compose up -d garmin-fetch-data`.

Żadne z nich nie ma uprawnień do wysyłania danych do Garmina: tylko czytają.

#### Tanita

Login i hasło My TANITA ([https://mytanita.eu](https://mytanita.eu)) trafiają do pliku `/opt/zdrowie/tanita-konfig/scaleconnect.yaml` (600). Hasło wpisujesz przez `read -rs`. Hasło nie może zawierać spacji (taki jest format pliku SmartScaleConnect). Potem `docker compose up -d smartscaleconnect`.

#### Tailscale

Jak dla Spliita: jednorazowy klucz z [https://login.tailscale.com/admin/settings/keys](https://login.tailscale.com/admin/settings/keys), zapis do `/opt/zdrowie/.env` przez `read -rs`, `docker compose up -d tailscale`, potem w panelu Tailscale przy węźle `zdrowie`: **Disable key expiry**.

#### Hasło Grafany

Agent generuje je przy wdrożeniu i zapisuje w `/opt/zdrowie/.env`. Odczytujesz je raz w CT 101 i zapisujesz w sejfie jako `Zdrowie — Grafana`.

<a id="eksporty"></a>

### Pełna historia: eksporty

API nie zawsze oddaje wszystko z lat wstecz, dlatego raz pobierasz pełne eksporty i kopiujesz je do skrzynki importu. Zbieracz przenosi je do archiwum bez zmian (plik zostaje też w skrzynce, możesz go potem usunąć). Pliki zmienione w ostatnich 10 minutach czekają na kolejny przebieg, żeby nie wczytać niedokończonej kopii.

| Źródło | Skąd | Dokąd |
|---|---|---|
| Garmin | [https://www.garmin.com/account/datamanagement/exportdata/](https://www.garmin.com/account/datamanagement/exportdata/) → **Request Data Export**; link do ZIP przychodzi mailem (może potrwać do kilku dni) | `/mnt/crucial/zdrowie/do-importu/garmin/` |
| Withings | aplikacja Withings → profil → ustawienia → **Pobierz moje dane** (Download my data); ZIP przychodzi mailem | `/mnt/crucial/zdrowie/do-importu/withings/` |
| Tanita | [https://mytanita.eu](https://mytanita.eu): eksport pomiarów do CSV, jeśli strona go ma | `/mnt/crucial/zdrowie/do-importu/tanita/` |
| Apple Zdrowie (opcjonalnie) | iPhone → Zdrowie → zdjęcie profilu → **Eksportuj wszystkie dane zdrowia** → AirDrop na Maca | `/mnt/crucial/zdrowie/do-importu/apple/` |

<a id="eksport-withings"></a>

#### Eksport Withings

1. Aplikacja Withings (Health Mate) → **Profil** → ikona ustawień → **Pobierz moje dane** (Download my data). Withings wysyła mailem link do pliku `data_XXX_<liczba>.zip`.
2. Plik wgrywasz jednym z dwóch sposobów:
    - **FileBrowser** (najprościej, także z iPhone'a): [http://192.168.51.12:8090](http://192.168.51.12:8090) → źródło `media` → **Upload** do głównego folderu, potem w Linear zadanie dla agenta „wczytaj eksport Withings”. Agent przenosi plik do archiwum, sprawdza sumę kontrolną i usuwa go z `media`.
    - **scp z Maca** wprost do skrzynki importu (zbieracz wczyta go sam o 06:30):

      ```bash
      scp ~/Downloads/data_XXX_123.zip root@192.168.51.10:/mnt/crucial/zdrowie/do-importu/withings/
      ```

3. Na wykresach pojawia się cała historia z eksportu: ciśnienie i tętno, waga, wyniki EKG. Gdy API Withings działa, przy tym samym pomiarze wygrywa API; kolejny eksport zastępuje wartości z poprzedniego (pomiar usunięty w aplikacji zostaje na wykresach ze starszego eksportu). Kopie pomiarów Withings z Apple Zdrowie nie są dublowane.

Kopiowanie z Maca (przykład dla Garmina; nazwę pliku zmieniasz na swoją):

```bash
scp ~/Downloads/garmin-eksport.zip root@192.168.51.10:/mnt/crucial/zdrowie/do-importu/garmin/
```

### Kopie i aktualizacje

- Archiwum: nocna kopia PBS (grupa `host/zdrowie-auto`, rok wstecz) i kopia poza domem (restic, szyfrowana). Bazy wykresów i konfiguracja: nocny `vzdump` CT 101.
- Obrazy: Renovate i WUD; ten stos aktualizujesz Ty (merge PR), agent wdraża.

Zasady prywatności: [Prywatność](#prywatność) wyżej.
