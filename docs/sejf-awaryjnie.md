# Sejf: kopia i dostęp awaryjny

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-227](https://linear.app/pawel-linkshell-homelab/issue/HOM-227). Jak urządzić sejf i co w nim trzymać: [Sekrety i sejf Bitwarden](sekrety.md).

Vaultwarden w CT 109 `krytyczne` to jedyny sejf. Do 22.11.2026 sejf był w CT 101 ([HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370)): noce sprzed tej daty są w kopiach CT 101. Ta strona mówi, jak nie stracić do niego dostępu: kopia bazy co noc, odtwarzanie, zestaw awaryjny na papierze, dwuetapowe logowanie i zaszyfrowany eksport poza Lenovo.

## Co chroni przed czym

| Co się stało | Co ratuje |
|---|---|
| Baza Vaultwardena uszkodzona albo coś skasowane | Nocna kopia bazy w `vw-data/kopie/` (7 ostatnich nocy na dysku CT 109) i starsze noce w PBS ([Odtwarzanie](#odtwarzanie)) |
| Lenovo nie działa (kilka godzin, dni) | Aplikacje Bitwarden na telefonie i komputerze: zaszyfrowana kopia sejfu, tylko do odczytu ([Bez Lenovo](#bez-lenovo)) |
| Lenovo zniszczony | CT 109 z nocnego `vzdump` w PBS na ASUS-ie; poza domem zaszyfrowany eksport ([Eksport](#eksport)) |
| Zgubiony telefon z aplikacją 2FA | Kod odzyskiwania 2FA z [zestawu awaryjnego](#zestaw-awaryjny) |
| Zapomniane hasło główne | **Nic.** Sejf jest zaszyfrowany hasłem głównym; nie zna go ani serwer, ani agent. Stąd zestaw awaryjny. |

## Nocna kopia bazy { #kopia }

Baza Vaultwardena to plik SQLite `/opt/vaultwarden/vw-data/db.sqlite3` w CT 109. Nocny `vzdump` kopiuje dysk CT 109 w trakcie pracy Vaultwardena, więc sam plik bazy w kopii może być „w pół zapisu”. Dlatego tuż przed `vzdump` powstaje osobna, spójna kopia:

1. 02:00 startuje zadanie `vzdump` do `pbs-wd12`. Hook `immich-after-vzdump` w fazie `job-start` uruchamia na `pve` skrypt `vaultwarden-db-backup` ([`.ai/platform/services/nightly-backup/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/nightly-backup/kod)).
2. Skrypt wywołuje w CT 109 wbudowane polecenie `vaultwarden backup` (SQLite `VACUUM INTO`, działa przy pracującym serwerze).
3. Plik `db_<data i godzina UTC>.sqlite3` trafia do `/opt/vaultwarden/vw-data/kopie/` (prawa `700`/`600`, root). Skrypt sprawdza go (`PRAGMA integrity_check`, co najmniej jeden użytkownik) i zostawia 7 najnowszych.
4. Ten sam `vzdump` zabiera kopię razem z CT 109 do PBS (retencja 14 dni, 8 tygodni, 12 miesięcy).

Błąd kopii nie zatrzymuje `vzdump` (hook zawsze kończy się sukcesem), ale trafia do dziennika z priorytetem `err`.

Sprawdzenie (agent):

- Dziennik nocnego zadania `vzdump` (PVE: **Datacenter → Zadania**, wpis „Backup Job” z 02:00; agent: API PVE `/nodes/pve/tasks/<UPID>/log`) ma na początku linię `Vaultwarden: kopia kopie/db_….sqlite3: integrity ok, użytkownicy 1, wpisy …, kopii …`. Błąd zaczyna się od `BŁĄD:`.
- `ssh krytyczne 'ls -ld /opt/vaultwarden/vw-data/kopie'`: data zmiany katalogu = ostatnia noc (zawartość widzi tylko root).

Załączniki (`vw-data/attachments`), klucz `rsa_key.pem` i ikony to zwykłe pliki; `vzdump` kopiuje je bez dodatkowych kroków.

## Panel `/admin`

Stan 2026-11-14: **wyłączony**. Kontener nie ma zmiennej `ADMIN_TOKEN`, a w `vw-data` nie ma `config.json`, więc `/admin` nie przyjmuje logowania. Tak ma zostać. Gdyby był kiedyś potrzebny (np. zaproszenie drugiej osoby), ustaw `ADMIN_TOKEN` jako hash Argon2 (`docker compose exec vaultwarden /vaultwarden hash`), nigdy jawnym tekstem, i usuń go po skończonej pracy.

## Odtwarzanie { #odtwarzanie }

### Sama baza (Vaultwarden działa, dane złe)

W CT 109 jako root (`pct enter 109` na `pve`):

```bash
cd /opt/vaultwarden
ls -l vw-data/kopie/                             # wybierz noc sprzed problemu
docker compose stop vaultwarden
mkdir -p vw-data/uszkodzona && mv vw-data/db.sqlite3* vw-data/uszkodzona/
cp vw-data/kopie/db_RRRRMMDD_GGMMSS.sqlite3 vw-data/db.sqlite3
docker compose start vaultwarden
docker compose ps                                # vaultwarden: healthy po ok. minucie
```

Potem zaloguj się do sejfu i sprawdź kilka wpisów. Starsza noc niż 7 dni: w PVE **Datacenter → pbs-wd12 → Backups → CT 109 → File Restore**, folder `/opt/vaultwarden/vw-data/kopie/`, pobierz plik i wgraj go do CT 109.

### Cały CT 109 (Lenovo padł)

Odtwórz CT 109 z najnowszego `vzdump` w PBS (`wd12` na ASUS-ie). Jeśli w kopii jest `vw-data/kopie/`, a Vaultwarden po starcie zgłasza błąd bazy, podmień bazę jak wyżej. Vaultwarden dołącza do sieci Dockera `sejf-zdrowie`, którą tworzy stos `homepage`: najpierw `docker compose up -d` w `/opt/homepage`, potem w `/opt/vaultwarden` ([HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370)).

### Próba odtworzenia na kopii (2026-11-14, agent)

Bez dotykania działającego sejfu:

1. `vaultwarden backup` w działającym kontenerze → `db_20261113_230204.sqlite3`.
2. Kopia bazy, `rsa_key.pem` i `attachments` do katalogu tymczasowego w CT 109.
3. Osobny kontener `vaultwarden/server:1.37.5` z tym katalogiem jako `/data`, port tylko `127.0.0.1:18227`, bez Tailscale, `SIGNUPS_ALLOWED=false`.

Wynik: `integrity_check` = `ok`; 1 użytkownik, 478 wpisów, 1 załącznik (tyle samo co w działającym sejfie); serwer wystartował bez błędów, `/alive` = 200, API logowania (`/identity/accounts/prelogin`) odpowiada. Kontener i katalog usunięte po teście.

Logowanie hasłem głównym na kopii może sprawdzić tylko właściciel (agent go nie zna). Sposób: ten sam kontener testowy i tunel SSH z komputera do `127.0.0.1:18227` w CT 109; sejf w przeglądarce działa pod `http://localhost:18227`.

## Zestaw awaryjny na papierze { #zestaw-awaryjny }

Jedna kartka, w kopercie, w miejscu, które znajdzie bliska osoba (np. z dokumentami). Wpisz ręcznie:

| Pole | Co wpisać |
|---|---|
| Adres sejfu | `https://vault.tail5ef6d5.ts.net` (działa tylko z Tailscale) |
| Konto Tailscale | Którym kontem (Google/GitHub) logujesz się do Tailscale |
| E-mail konta sejfu | Twój adres logowania do Vaultwardena |
| Hasło główne | **Wskazówka**, którą zrozumiesz tylko Ty (albo pełne hasło, jeśli koperta leży w sejfie fizycznym) |
| Kod odzyskiwania 2FA | Z kroku [Dwuetapowe logowanie](#2fa), przepisany dokładnie |
| Gdzie są kopie | PBS na ASUS-ie (`wd12`), nocny `vzdump` CT 109; zaszyfrowany eksport: gdzie go trzymasz |
| Hasło do eksportu | Wskazówka (inne niż hasło główne) |

Kartkę uaktualnij po zmianie hasła głównego, 2FA albo miejsca eksportu.

## Dwuetapowe logowanie na koncie sejfu { #2fa }

1. Sejf w przeglądarce → **Ustawienia → Zabezpieczenia → Logowanie dwustopniowe**.
2. **Aplikacja uwierzytelniająca** → zeskanuj kod QR (np. Aplikacja Hasła na iPhonie, Aegis, Google Authenticator; **nie** ten sam sejf) → wpisz kod → Włącz.
3. Na tej samej stronie **Wyświetl kod odzyskiwania** → przepisz go na kartkę zestawu awaryjnego.
4. Opcjonalnie drugi sposób: klucz sprzętowy FIDO2/WebAuthn (np. YubiKey). E-mail jako 2FA nie zadziała (Vaultwarden nie ma skonfigurowanej poczty).

Aplikacje Bitwarden zapytają o kod przy następnym logowaniu; odblokowanie już zalogowanej aplikacji wymaga tylko hasła głównego.

## Zaszyfrowany eksport poza Lenovo { #eksport }

Raz w miesiącu i po większych zmianach w sejfie:

1. Sejf w przeglądarce → **Narzędzia → Eksportuj sejf**.
2. Format **`.json (Encrypted)`**, typ **Chroniony hasłem**; ustaw osobne hasło eksportu (wskazówka na kartce).
3. Wpisy organizacji „Homelab” eksportuj osobno: **Konsola administratora → Homelab → Eksport** (ten sam format).
4. Pliki zapisz poza Lenovo, np. na pendrive w szufladzie i w chmurze (plik jest zaszyfrowany).

Eksport nie zawiera załączników; ważne skany trzymaj też poza sejfem (Paperless). Import: nowy Vaultwarden albo Bitwarden → **Narzędzia → Importuj dane → Bitwarden (json)** i hasło eksportu.

## Co działa bez Lenovo { #bez-lenovo }

- **Aplikacje Bitwarden na telefonie i komputerze oraz rozszerzenie przeglądarki** trzymają zaszyfrowaną kopię sejfu. Jeśli były zalogowane (nie wylogowane), odblokujesz je hasłem głównym albo biometrią i **odczytasz** hasła, kody TOTP i notatki. Kopia jest z ostatniej synchronizacji.
- **Nie działa:** dodawanie i zmiana wpisów (zapis wymaga serwera), sejf w przeglądarce, logowanie na nowym urządzeniu, załączniki, których aplikacja wcześniej nie pobrała.
- **Nie wylogowuj się** z aplikacji na telefonie, gdy Lenovo nie działa: po wylogowaniu lokalna kopia znika. Ustaw w aplikacji **Akcja po przekroczeniu czasu → Zablokuj** (nie „Wyloguj”).
- Ta sama sytuacja dotyczy domu bez Tailscale: sejf jest dostępny tylko przez Tailscale, więc przy wyłączonym Tailscale (iPhone w domowym Wi-Fi, On Demand) aplikacja pokazuje kopię lokalną.
