# Zdrowie

Dane z zegarka Garmin Fenix 7 Pro, wagi i ciśnieniomierza Withings oraz wagi Tanita RD-545 ([HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278)). Opis dla właściciela: [Zdrowie](../../../../docs/zdrowie.md).

Zasada (decyzja właściciela 14.11.2026): **bez synchronizacji między aplikacjami**. Każde źródło pobieramy wprost od producenta i nic nie wysyłamy do innej aplikacji. Każde źródło ma dwie warstwy:

1. **Surowe archiwum** `/mnt/crucial/zdrowie/surowe`: pliki dokładnie takie, jakie zwróciło API (JSON, FIT, CSV) i jednorazowe eksporty (ZIP). Tylko dopisywanie: plik raz zapisany nigdy nie jest nadpisywany ani usuwany (tryb `0444`). Kopia nocna (PBS, `host/zdrowie-auto`) i poza domem (restic).
2. **Wykresy**: InfluxDB + Grafana. Baza `Zdrowie` powstaje wyłącznie z archiwum i da się ją w każdej chwili odbudować (`odbuduj`); test `test_rebuild_equals_incremental_and_is_repeatable` pilnuje, że odbudowa daje tę samą bazę co codzienne ładowanie.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/zdrowie` (w `pve-op [apps]`: `ssh pve-op app-deploy zdrowie`; po aktualizacji obrazów przez Renovate `renowacja` wdraża stos sama, a przy zmianie obrazu Grafany prosi właściciela; pozostałe zmiany wdraża agent) |
| W domu | [http://192.168.51.12:8150](http://192.168.51.12:8150) (Grafana, konto `admin`) |
| Poza domem | `https://zdrowie.tail5ef6d5.ts.net` (Tailscale, sidecar `zdrowie`, tylko tailnet, bez Funnel) |
| Archiwum | `/mnt/crucial/zdrowie/surowe` (w kontenerze `/archiwum`) |
| Skrzynka importu | `/mnt/crucial/zdrowie/do-importu/<zrodlo>/` (`garmin`, `withings`, `tanita`, `apple`) |
| Stan dla kafelka | `/mnt/crucial/zdrowie/stan/stan.json`: czasy pobrań, błędy, liczba nowych plików; **nigdy wartości zdrowotne** |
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
6. Sprawdzenie: `docker compose ps`, `curl -s http://192.168.51.12:8150/api/health`, kafelek „Zdrowie” na Homepage (po `app-deploy homepage`).

## Kroki właściciela

Opis krok po kroku: [Zdrowie](../../../../docs/zdrowie.md#konfiguracja). W skrócie: aplikacja deweloperska Withings + zgoda, logowanie do Garmina (zbieracz i garmin-grafana osobno), login My TANITA, klucz Tailscale, eksporty całej historii do skrzynki importu.

## Aktualizacje

- Obrazy w `docker-compose.yml`: Renovate (PR do przejrzenia przez właściciela, ten stos nie ma automatycznego merge'a) i WUD na Homepage. `garmin-fetch-data` jest na `latest` z przypiętym skrótem, bo tylko ten obraz ma poprawkę logowania do Garmina z lipca 2026 (ostatnie wydanie z numerem, v0.5.0, nie loguje się); Renovate proponuje nowe skróty. Zamienić na numer wersji, gdy autor wyda poprawione wydanie.
- `Dockerfile` (obraz bazowy, tylko Python 3.13.x) i `requirements.txt` (`garminconnect` z zależnościami): Renovate, grupa „Zbieracz zdrowia”. Po merge'u: `ssh pve-op app-deploy zdrowie` kopiuje pliki i buduje obraz `zbieracz`. WUD pomija ten obraz lokalny (`wud.watch=false`).
- Wdrożenie zmian z repo: `ssh pve-op app-diff zdrowie`, potem `ssh pve-op app-deploy zdrowie` ([`manifest.json`](manifest.json), HOM-417); zmiana kodu `zbieracz/`, `Dockerfile` albo `requirements.txt` buduje obraz `zbieracz` przed `up -d`. Poza manifestem: `.env`, `sekrety/`, tokeny Garmina, konfiguracja Tanity i dane.
- System CT 101: `unattended-upgrades`.

## Prywatność

- Wartości zdrowotne nie trafiają do repo, Linear, logów ani pliku stanu. Logi zawierają tylko nazwy źródeł, liczby plików i błędy HTTP.
- Dostęp tylko z LAN i tailnetu. Grafana z hasłem; rejestracja wyłączona.
- Archiwum poza domem jest szyfrowane przez restic.
