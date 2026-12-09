# Zdrowie: Garmin, Withings i Tanita

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278). Stos jest gotowy w repo; pobieranie ruszy po [konfiguracji](#konfiguracja) (konta Withings, Garmin i My TANITA). Szczegóły techniczne: [`.ai/modules/zdrowie/kod`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/zdrowie/kod/README.md).

Dane z zegarka **Garmin Fenix 7 Pro**, wagi i ciśnieniomierza **Withings** oraz wagi **Tanita RD-545** w jednym miejscu, na własnym serwerze, z wykresami w Grafanie.

## Jak to działa

Nie ma synchronizacji między aplikacjami: nic nie jest wysyłane z Withings do Garmina ani z Tanity do Garmina. Każde źródło pobieramy wprost od producenta, codziennie o 06:30.

Każde źródło ma dwie warstwy:

1. **Surowe archiwum**: pliki dokładnie takie, jakie oddał producent (JSON z API, treningi jako pliki FIT, CSV z Tanity, eksporty ZIP). Każdy plik ma datę w nazwie. Raz zapisany plik nigdy nie jest zmieniany ani usuwany; jeśli producent poprawi dane z danego dnia, obok powstaje nowa wersja. Archiwum leży na dysku Crucial i jest w nocnej kopii (PBS) oraz w kopii poza domem (szyfrowanej).
2. **Wykresy**: Grafana na danych zbudowanych z archiwum. Bazę wykresów można w każdej chwili skasować i odbudować z archiwum; nic się nie traci.

Dodatkowo działa **garmin-grafana**: gotowe, rozbudowane pulpity Garmina (sen, tętno, Body Battery, treningi). Ma własne logowanie do Garmina i własną bazę, którą w razie potrzeby pobiera się z Garmina od nowa.

| Co | Gdzie |
|---|---|
| Wykresy w domu | [http://192.168.51.12:8150](http://192.168.51.12:8150) (Grafana, konto `admin`) |
| Wykresy poza domem | `https://zdrowie.tail5ef6d5.ts.net` (tylko z Tailscale) |
| Stan pobierania | Homepage → Zdrowie → „Dane zdrowotne” → kafelek **Pobieranie danych zdrowotnych**: kiedy ostatnio udało się pobrać każde źródło |
| Archiwum | `/mnt/crucial/zdrowie/surowe` na Lenovo |
| Eksporty do wczytania | `/mnt/crucial/zdrowie/do-importu/garmin`, `…/withings`, `…/tanita`, `…/apple` |

## Co jest pobierane

| Źródło | Co | Historia |
|---|---|---|
| Garmin | podsumowanie dnia, sen, HRV, stres, tętno, oddech, SpO2, kroki, minuty intensywne, nawodnienie, gotowość treningowa, status treningowy, Body Battery, skład ciała, ciśnienie; każdy trening jako oryginalny plik FIT | z API dzień po dniu wstecz (agent uruchamia raz) + Twój eksport z konta Garmin |
| Withings | wszystkie pomiary z oficjalnego API: waga, skład ciała, ciśnienie, tętno i inne; z eksportu „Pobierz moje dane” na wykresy trafiają też wyniki EKG (QRS, PR, QT, QTc, migotanie, zastawki), HRV i dzienne kroki z opaski | całość przy pierwszym pobraniu + Twój eksport „Pobierz moje dane” (pierwszy wczytany 16.11.2026, [HOM-328](https://linear.app/pawel-linkshell-homelab/issue/HOM-328)) |
| Tanita | wszystkie ważenia z My TANITA (SmartScaleConnect, tylko do pliku CSV) | całość przy każdym pobraniu + eksport CSV z My TANITA (trafia też na wykresy, razem z pomiarami segmentowymi) |
| Apple Zdrowie (opcjonalnie) | eksport z iPhone'a do archiwum; na wykresy trafiają ciśnienie, tętno i waga (np. historia z Withings zapisana w Apple Zdrowie) | jednorazowo |

## Konfiguracja { #konfiguracja }

Robisz to raz. Agent przygotuje stos i poprosi w Linear o te kroki z pełnymi poleceniami. Żadnych haseł ani kluczy nie wklejasz do czatu: wpisujesz je w terminalu, a polecenie `read -rs` ich nie wyświetla.

Polecenia w CT 101 uruchamiasz z konsoli Lenovo: `pct enter 101`, potem `cd /opt/zdrowie`.

### Withings

1. Własna aplikacja deweloperska Withings tylko dla tego stosu: [https://developer.withings.com/dashboard/](https://developer.withings.com/dashboard/) → **Create an application** → **Public API integration**. Nazwa np. `homelab-zdrowie`, adres zwrotny (callback) dokładnie `http://localhost:8766/withings-zdrowie`.
2. Identyfikator i sekret aplikacji zapisujesz w CT 101 przez `read -rs` (dwa osobne polecenia) do `/opt/zdrowie/sekrety/withings-client-id` i `/opt/zdrowie/sekrety/withings-client-secret`.
3. `docker compose run --rm -it zbieracz withings-autoryzuj`: polecenie pokaże adres; otwierasz go w przeglądarce, logujesz się do Withings i zgadzasz. Przeglądarka przejdzie na `http://localhost:8766/…` i pokaże błąd: to normalne. Kopiujesz cały adres z paska i wklejasz w terminalu.

Jeśli logowanie do Withings chwilowo nie działa (np. nie przychodzi SMS z kodem), historię wczytasz z eksportu aplikacji Withings (patrz [Eksport Withings](#eksport-withings)) albo z eksportu Apple Zdrowie (aplikacja Withings zapisuje tam pomiary, gdy ma włączoną integrację). Bieżące pomiary i tak przyjdą z API Withings, kiedy zgoda zadziała.

Dlaczego osobna aplikacja, a nie ta z inwentarza smart home ([HOM-267](https://linear.app/pawel-linkshell-homelab/issue/HOM-267)): Withings przy każdym odświeżeniu wydaje nowy klucz i unieważnia poprzedni. Dwa programy na jednej aplikacji i jednym koncie mogłyby sobie nawzajem unieważniać dostęp. Inwentarz ma też inny zakres (tylko lista urządzeń, `user.info`), a ten stos czyta pomiary (`user.metrics`).

### Garmin

1. `docker compose run --rm -it zbieracz garmin-loguj`: e-mail, hasło i kod MFA wpisujesz w terminalu; zostają tylko tokeny w `/opt/zdrowie/sekrety/garmin-tokeny`.
2. `docker compose run --rm -it garmin-fetch-data`: to samo dla garmin-grafana (tokeny w `/opt/zdrowie/garminconnect-tokens`). Gdy zacznie pobierać dane, `Ctrl+C`, potem `docker compose up -d garmin-fetch-data`.

Żadne z nich nie ma uprawnień do wysyłania danych do Garmina: tylko czytają.

### Tanita

Login i hasło My TANITA ([https://mytanita.eu](https://mytanita.eu)) trafiają do pliku `/opt/zdrowie/tanita-konfig/scaleconnect.yaml` (600). Hasło wpisujesz przez `read -rs`. Hasło nie może zawierać spacji (taki jest format pliku SmartScaleConnect). Potem `docker compose up -d smartscaleconnect`.

### Tailscale

Jak dla Spliita: jednorazowy klucz z [https://login.tailscale.com/admin/settings/keys](https://login.tailscale.com/admin/settings/keys), zapis do `/opt/zdrowie/.env` przez `read -rs`, `docker compose up -d tailscale`, potem w panelu Tailscale przy węźle `zdrowie`: **Disable key expiry**.

### Hasło Grafany

Agent generuje je przy wdrożeniu i zapisuje w `/opt/zdrowie/.env`. Odczytujesz je raz w CT 101 i zapisujesz w sejfie jako `Zdrowie — Grafana`.

## Pełna historia: eksporty { #eksporty }

API nie zawsze oddaje wszystko z lat wstecz, dlatego raz pobierasz pełne eksporty i kopiujesz je do skrzynki importu. Zbieracz przenosi je do archiwum bez zmian (plik zostaje też w skrzynce, możesz go potem usunąć). Pliki zmienione w ostatnich 10 minutach czekają na kolejny przebieg, żeby nie wczytać niedokończonej kopii.

| Źródło | Skąd | Dokąd |
|---|---|---|
| Garmin | [https://www.garmin.com/account/datamanagement/exportdata/](https://www.garmin.com/account/datamanagement/exportdata/) → **Request Data Export**; link do ZIP przychodzi mailem (może potrwać do kilku dni) | `/mnt/crucial/zdrowie/do-importu/garmin/` |
| Withings | aplikacja Withings → profil → ustawienia → **Pobierz moje dane** (Download my data); ZIP przychodzi mailem | `/mnt/crucial/zdrowie/do-importu/withings/` |
| Tanita | [https://mytanita.eu](https://mytanita.eu): eksport pomiarów do CSV, jeśli strona go ma | `/mnt/crucial/zdrowie/do-importu/tanita/` |
| Apple Zdrowie (opcjonalnie) | iPhone → Zdrowie → zdjęcie profilu → **Eksportuj wszystkie dane zdrowia** → AirDrop na Maca | `/mnt/crucial/zdrowie/do-importu/apple/` |

### Eksport Withings { #eksport-withings }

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

## Kopie i aktualizacje

- Archiwum: nocna kopia PBS (grupa `host/zdrowie-auto`, rok wstecz) i kopia poza domem (restic, szyfrowana). Bazy wykresów i konfiguracja: nocny `vzdump` CT 101.
- Obrazy: Renovate i WUD; ten stos aktualizujesz Ty (merge PR), agent wdraża.

## Prywatność

- Wartości zdrowotne nie trafiają do repo, Linear, logów ani kafelka. Kafelek pokazuje tylko, kiedy udało się pobrać dane.
- Dostęp tylko w sieci domowej i przez Tailscale; bez Funnel, bez przekierowania portów.
- Klucze i hasła tylko w CT 101 (`/opt/zdrowie/.env`, `/opt/zdrowie/sekrety/`), opisane w [Sekretach](sekrety.md).
