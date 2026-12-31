# Vaultwarden: sejf

Vaultwarden w CT 109 `krytyczne` to jedyny sejf domu (sidecar Tailscale, w CT 109 także `127.0.0.1:8222` dla tunelu agentów). Tu leżą: [`docker-compose.yml`](docker-compose.yml), skrypt [`sejf-dostep`](sejf-dostep) (test: `python3 .ai/platform/services/vaultwarden/kod/test_sejf_dostep.py`), [`tunel-ct104`](tunel-ct104) i skrypt nocnej kopii bazy [`vaultwarden-db-backup`](vaultwarden-db-backup) ([opis](#kopia)). [`manifest.json`](manifest.json) instaluje na `pve` tylko ten ostatni skrypt; stos wdraża właściciel ręcznie.

Rozdziały:

- [Sejf dla agentów: konto agenta i kolekcja „Agenci”](#sejf-agenci)
- [Sejf: kopia i dostęp awaryjny](#sejf-awaryjnie)

<a id="sejf-agenci"></a>

## Sejf dla agentów: konto agenta i kolekcja „Agenci”

> **Stan:** 14 listopada 2026 r. Zadania: [HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134) (konta agentów), [HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228) (skrypt `.ai/platform/services/vaultwarden/kod/sekret`, który przenosi sekret z sejfu na host i zapisuje wygenerowane hasła w sejfie).

Agent dostaje sekrety usług (tokeny API, klucze) z sejfu, a nie z poleceń `read -rs`. Ty dodajesz wpis w aplikacji Bitwarden do kolekcji `Agenci`; agent go odczytuje. Reszty sejfu agent nie widzi.

### Jak to działa

| Element | Ustawienie |
|---|---|
| Konta agentów | Osobne konto Vaultwardena na każdy kontener: `agent-ct103@sejf.home.arpa` (CT 103) i `agent-ct104@sejf.home.arpa` (CT 104). Adresy są umowne, poczta nie jest potrzebna |
| Organizacja i kolekcje | Organizacja `Homelab`, rola **Użytkownik**. Kolekcja `Agenci` z uprawnieniem **Zobacz elementy** (bez edycji, hasła widoczne): stąd agent pobiera to, co dodałeś. Kolekcja `Agenci — wygenerowane` z uprawnieniem **Edytuj elementy** (bez zarządzania): tu agent zapisuje hasła i klucze, które sam wygenerował ([HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228)) |
| Czego agent nie widzi | Twojego prywatnego sejfu i pozostałych kolekcji `Homelab` (Infrastruktura, Usługi — konta, Tokeny i klucze API) |
| Klucz agenta | W kontenerze agenta katalog `~/.config/homelab/sejf-agent/` (prawa `700`): `client_id`, `client_secret` (klucz API konta) i `haslo` (hasło główne konta agenta, potrzebne do odszyfrowania). Pliki `600` |
| Droga do sejfu | Sejf nadal nie ma portu w LAN. W CT 109 `krytyczne` (od HOM-370, wcześniej CT 101) słucha tylko na `127.0.0.1:8222`; agent dochodzi tam tunelem SSH: z CT 103 przez `ssh krytyczne`, z CT 104 osobnym kluczem, który pozwala wyłącznie na ten jeden tunel (`.ai/platform/services/vaultwarden/kod/tunel-ct104`) |
| Bramki | Twarde reguły bramki CT 104 i pasa 2 zatrzymują `bw`, katalog `sejf-agent`, dane `Bitwarden CLI`, zmienne `BW_SESSION`/`BW_CLIENTSECRET` i dane sejfu (`vw-data`). W CT 103 ustawienia zarządzane Claude Code zabraniają `bw` i odczytu klucza narzędziem Read (to dodatkowe utrudnienie, nie bramka: `cat` z powłoki nie jest tam blokowany, obowiązują zasady z `CLAUDE.md`). Agent używa sejfu tylko przez `.ai/platform/services/vaultwarden/kod/sekret` ([HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228)), który zapisuje wartość do pliku i nigdy jej nie wypisuje. Bramka CT 104 zatrzymuje też ten skrypt z celem `-`, `/dev/…`, `/proc/…` i kod wczytujący go jako moduł (`python3 -c`, `python3 -`) |
| Skrypt | `.ai/platform/services/vaultwarden/kod/sekret`: własny, mały klient Bitwardena w Pythonie (bez `bw`). Loguje się kluczem API, hasłem głównym odszyfrowuje tylko potrzebne wpisy i zapisuje wartość do pliku z prawami `600` (lokalnie albo przez SSH, np. w CT 101). Obsługuje tylko KDF **PBKDF2-SHA256** (domyślny przy rejestracji): nie zmieniaj kont agentów na Argon2id |
| Sprawdzenie | `.ai/platform/services/vaultwarden/kod/sejf-dostep --tunel krytyczne` (CT 103) albo `--tunel sejf-tunel` (CT 104; postać `--url` działa tylko w CT 103, bo bramka CT 104 zatrzymuje adres sejfu w poleceniu): loguje się kluczem API i liczy, co konto widzi. Nie wypisuje żadnej wartości |
| Kafelek i kopia | Bez zmian: Vaultwarden ma już kafelek, a konta agentów są w tej samej bazie, więc w nocnej kopii ([sejf: kopia i dostęp awaryjny](#sejf-awaryjnie)) |

Klucz API omija dwuetapowe logowanie, dlatego konto agenta ma tylko prawo podglądu jednej kolekcji. Hasło główne konta agenta nie otwiera Twojego sejfu: odszyfrowuje tylko to, co jest w `Agenci`.

### Założenie kont agentów (jednorazowo)

Robisz to w panelu sejfu ([https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net)), zalogowany jako właściciel organizacji `Homelab`. Powtórz kroki 2–8 dla każdego konta: `agent-ct103@sejf.home.arpa` i `agent-ct104@sejf.home.arpa`.

#### 1. Kolekcje (najpierw)

Otwórz **Admin Console** (przełącznik produktów w lewym górnym rogu) → organizacja `Homelab` → **Kolekcje** → **+ Dodaj** → **Kolekcja**. Utwórz dwie kolekcje: `Agenci` i `Infrastruktura`. Bez nich nie da się ustawić dostępu w kroku 3 ani zapisać wpisu w kroku 5.

#### 2. Hasło konta agenta (przed utworzeniem konta)

Hasło główne konta agenta zapisz w sejfie, zanim założysz konto: po rejestracji nie da się go odczytać ani odzyskać.

1. W swoim sejfie dodaj wpis typu **Logowanie** o nazwie z [rejestru](README.md#rejestr-sekretów-homelabu): `Vaultwarden — agent CT 103` (albo `... CT 104`).
2. Pole **Właściciel**: `Homelab`. Pole **Kolekcje**: zaznacz `Infrastruktura` (nie `Agenci`).
3. W polu **Nazwa użytkownika** wpisz adres konta, w polu **Hasło** kliknij ikonę generatora, wygeneruj długie hasło i **zapisz wpis**.
4. Jeśli zamknąłeś okno przed zapisem: **Narzędzia → Generator → Historia generatora** zawiera ostatnio wygenerowane hasła.

#### 3. Zaproszenie konta

1. **Admin Console** → `Homelab` → **Użytkownicy** → **Invite members**.
2. **Email**: adres konta agenta. Rola: **Użytkownik**.
3. Dostęp do kolekcji: dodaj `Agenci` z uprawnieniem **Zobacz elementy**. Innych kolekcji nie zaznaczaj.
4. Kliknij **Zapisz**.

#### 4. Rejestracja konta

1. Otwórz okno prywatne przeglądarki i wejdź na adres panelu sejfu.
2. Użyj linku z zaproszenia albo **Utwórz konto** z adresem agenta, i wklej hasło z wpisu z kroku 2.
3. Zaloguj się na to konto.

#### 5. Potwierdzenie członka

W oknie właściciela: **Admin Console** → **Użytkownicy** → zakładka **Wymaga potwierdzenia** → konto agenta → menu **⋮** → **Potwierdź użytkownika**. Dopiero po tym konto widzi kolekcję `Agenci`.

#### 6. Klucz API konta agenta

W oknie prywatnym, zalogowany jako agent: **Ustawienia → Bezpieczeństwo → Klucze → Wyświetl klucz API** (podaj hasło konta). Zanotuj `client_id` i `client_secret`; zamknij okno po zapisie plików.

#### 7. Zapis kluczy na hoście agenta

Wykonaj w konsoli kontenera: CT 103 jako użytkownik `claude`, CT 104 jako `dev`. Katalog:

```bash
mkdir -p ~/.config/homelab/sejf-agent && chmod 700 ~/.config/homelab/sejf-agent
```

client_id:

```bash
read -rs -p 'client_id: ' V; echo; printf '%s' "$V" > ~/.config/homelab/sejf-agent/client_id; chmod 600 ~/.config/homelab/sejf-agent/client_id; unset V
```

client_secret:

```bash
read -rs -p 'client_secret: ' V; echo; printf '%s' "$V" > ~/.config/homelab/sejf-agent/client_secret; chmod 600 ~/.config/homelab/sejf-agent/client_secret; unset V
```

hasło główne konta agenta:

```bash
read -rs -p 'hasło główne konta agenta: ' V; echo; printf '%s' "$V" > ~/.config/homelab/sejf-agent/haslo; chmod 600 ~/.config/homelab/sejf-agent/haslo; unset V
```

Każde polecenie pyta o jedną wartość; wpisany tekst nie pojawia się na ekranie ani w historii.

#### 8. Sprawdzenie

CT 103 (jako `claude`):

```bash
python3 ~/homelab/.ai/platform/services/vaultwarden/kod/sejf-dostep --tunel krytyczne
```

CT 104 (jako `dev`; wcześniej musi działać tunel z kroku 3 poniżej w „Pierwsze uruchomienie”):

```bash
python3 ~/homelab/.ai/platform/services/vaultwarden/kod/sejf-dostep --tunel sejf-tunel
```

Oczekiwany wynik: „OK: dostęp agenta zgodny z projektem”.

### Kolekcja „Agenci — wygenerowane” (jednorazowo)

Tu agent zapisuje hasła i klucze, które sam wygenerował (np. hasło nowej usługi), żebyś miał je w sejfie bez przepisywania.

1. **Admin Console** → `Homelab` → **Kolekcje** → **+ Dodaj** → **Kolekcja**. Nazwa: `Agenci — wygenerowane` (z długim myślnikiem, jak w nazwach wpisów). Zapisz.
2. **Admin Console** → `Homelab` → **Użytkownicy** → `agent-ct103@sejf.home.arpa` → zakładka **Kolekcje** → dodaj `Agenci — wygenerowane` z uprawnieniem **Edytuj elementy** (nie „Zarządzaj kolekcją”). Zapisz. To samo dla `agent-ct104@sejf.home.arpa`.
3. Sprawdzenie (agent, CT 103): `.ai/platform/services/vaultwarden/kod/sejf-dostep --tunel krytyczne` → „OK: dostęp agenta zgodny z projektem”; skrypt dopuszcza dokładnie jedną kolekcję z edycją.

### Jak agent używa sejfu (`.ai/platform/services/vaultwarden/kod/sekret`)

| Polecenie | Co robi |
|---|---|
| `.ai/platform/services/vaultwarden/kod/sekret lista` | Nazwy wpisów, które agent widzi, z nazwą kolekcji. Bez wartości |
| `.ai/platform/services/vaultwarden/kod/sekret pobierz '<wpis>' <plik>` | Zapisuje wartość z wpisu do pliku z prawami `600`. Domyślnie pole **Hasło** (gdy puste: notatka); `--pole notatka`, `--pole uzytkownik`, `--pole 'pole:<nazwa>'` dla pola własnego |
| `… --host docker` | Plik w CT 101 (wartość idzie przez SSH na wejście, nie w poleceniu) |
| `… --zmienna NAZWA` | Zamiast całego pliku ustawia jedną linię `NAZWA=wartość` w pliku `.env` (prawa pliku bez zmian) |
| `.ai/platform/services/vaultwarden/kod/sekret utworz '<wpis>' <plik>` | Generuje losowe hasło (`--rodzaj` `haslo`, `hex` albo `base64`; `--dlugosc 32`), zapisuje je jako nowy wpis w `Agenci — wygenerowane`, potem do pliku jak `pobierz` |

Istniejącego pliku ani zmiennej skrypt nie nadpisuje bez `--nadpisz`. W CT 104 dodaj `--tunel sejf-tunel`; bramka CT 104 i tak nie pozwala zapisywać do `~/.config/homelab` ani `.env`, więc sekrety na hosty przenosi sesja w CT 103.

### Jak dodać sekret dla agenta

1. W aplikacji Bitwarden (albo na [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net)) utwórz wpis w organizacji `Homelab`. Nazwa według rejestru: `<Usługa> — <konto lub rola>`, np. `Token Last.fm — Navidrome`.
2. W polu **Kolekcje** zaznacz `Agenci` (wpis może być jednocześnie w innej kolekcji, np. `Tokeny i klucze API`).
3. Wartość wpisz w polu **Hasło** albo w polu własnym typu **Ukryte**; nazwę pola podaje agent w prośbie.
4. Napisz agentowi nazwę wpisu (albo odhacz prośbę w Linear). Agent sam przeniesie wartość na host (`.ai/platform/services/vaultwarden/kod/sekret pobierz`) i uzupełni wiersz w [rejestrze sekretów](README.md#rejestr-sekretów-homelabu).

Do `Agenci` nie wkładaj niczego, co jest tylko dla Ciebie: wszystko z tej kolekcji może trafić na host agenta.

### Co zostaje poza sejfem agentów

Decyzja HOM-134: w `Agenci` są tylko sekrety, które agent ma położyć na hoście dla usługi. Nigdy nie trafia tam nic, co poszerza dostęp samego agenta albo odpowiada Twojemu logowaniu:

| Sekret | Gdzie zostaje | Dlaczego nie w `Agenci` |
|---|---|---|
| Hasło `claude-gate` (przełącznik dostępu agenta) | Twój sejf, kolekcja `Infrastruktura` | Agent z tym hasłem sam włączyłby sobie dostęp do hostów |
| Klucze SSH (agenta, `pve-op`, tunel CT 104) | Tylko na hoście, który ich używa | Klucz powstaje na miejscu i nie wychodzi z kontenera; nowy klucz zamiast kopii |
| Tokeny PVE i PBS (agenta, Homepage, bramki podglądu) | Plik na hoście; tokeny Homepage także w `Tokeny i klucze API` | Agent nie powinien móc wybrać sobie mocniejszego tokenu; nowy token tworzysz Ty |
| Klucz API i hasło konta agenta | Pliki `sejf-agent` na hoście agenta; kopia w Twoim sejfie, kolekcja `Infrastruktura` | Klucz do sejfu nie może leżeć w sejfie, który otwiera |
| Token administratora HA bramki (`HA_ADMIN_TOKEN`) | Tylko plik w CT 108, bez kopii w sejfie: po utracie nowy token w HA ([rejestr](README.md#rejestr-sekretów-homelabu), HOM-593) | Agent z tym tokenem ominąłby listę dozwolonych operacji `ha-admin` |
| Token GitHub agenta, logowanie Claude, klucze Tailscale | Host agenta / panel dostawcy | Dają agentowi nowe uprawnienia albo dostęp do sieci |
| Hasła Twoich kont (Proxmox, router, aplikacje) | Twój sejf | Logowanie człowieka |

### Jak odciąć agenta

Od najszybszego:

1. **Odbierz dostęp w organizacji** (działa od razu): sejf → organizacja `Homelab` → **Członkowie** → konto agenta → menu **⋮** → **Odbierz dostęp**. Przywrócenie: to samo menu → **Przywróć dostęp**.
2. **Wymień sekrety z `Agenci`**, których agent mógł użyć: odebranie dostępu nie cofa tego, co agent już odczytał.
3. **Unieważnij klucz API konta agenta**: zaloguj się jako agent (okno prywatne) → **Ustawienia → Bezpieczeństwo → Klucze → Zmień klucz API**. Stary klucz przestaje działać.
4. **Usuń pliki klucza** na hoście agenta: `rm -r ~/.config/homelab/sejf-agent` (CT 103: konto `claude`, CT 104: konto `dev`).
5. **CT 104: zamknij tunel**: w CT 109 usuń z `/home/claude/.ssh/authorized_keys` linię kończącą się na `dev@ct104-sejf`.
6. Na stałe: **Członkowie** → konto agenta → **Usuń**.

### Pierwsze uruchomienie

Kolejność (wykonuje agent, kroki właściciela są w prośbie „Dla właściciela” w HOM-134):

1. Po merge'u PR właściciela: w CT 101 `docker-compose.yml` sejfu dostaje port `127.0.0.1:8222` (ręczne wdrożenie z kopią `.bak-pr<n>`, jak każda zmiana sejfu, [aktualizacje](../../../standards/updates/kod/README.md)); ustawienia zarządzane CT 103 i bramki według ich instrukcji.
2. Właściciel: kolekcje, zaproszenie kont agentów, rejestracja, potwierdzenie członków, klucze API do plików ([Założenie kont agentów](#założenie-kont-agentów-jednorazowo)).
3. CT 104: `.ai/platform/services/vaultwarden/kod/tunel-ct104` na `pve` jako root (klucz tunelu, wpis z ograniczeniem w CT 109, test `/alive`).
4. Sprawdzenie: `.ai/platform/services/vaultwarden/kod/sejf-dostep --tunel krytyczne` w CT 103 kończy się „OK: dostęp agenta zgodny z projektem”.

Po każdej aktualizacji Vaultwardena powtórz sprawdzenie z punktu 4. Od wersji 1.38.0 serwer odrzuca logowanie bez nagłówka `Bitwarden-Client-Version` (błąd `version_header_missing`); skrypty agentów wysyłają go od [HOM-2084](https://linear.app/pawel-linkshell-homelab/issue/HOM-2084). Nie przełączaj kont agentów na szyfrowanie V2: `sekret` go nie odczyta.

<a id="sejf-awaryjnie"></a>

## Sejf: kopia i dostęp awaryjny

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-227](https://linear.app/pawel-linkshell-homelab/issue/HOM-227). Jak urządzić sejf i co w nim trzymać: [Sekrety i sejf Bitwarden](README.md#sekrety-i-sejf-bitwarden).

Vaultwarden w CT 109 `krytyczne` to jedyny sejf. Do 22.11.2026 sejf był w CT 101 ([HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370)): noce sprzed tej daty są w kopiach CT 101. Ta strona mówi, jak nie stracić do niego dostępu: kopia bazy co noc, odtwarzanie, zestaw awaryjny na papierze, dwuetapowe logowanie i zaszyfrowany eksport poza Lenovo.

### Co chroni przed czym

| Co się stało | Co ratuje |
|---|---|
| Baza Vaultwardena uszkodzona albo coś skasowane | Nocna kopia bazy w `vw-data/kopie/` (7 ostatnich nocy na dysku CT 109) i starsze noce w PBS ([Odtwarzanie](#odtwarzanie)) |
| Lenovo nie działa (kilka godzin, dni) | Aplikacje Bitwarden na telefonie i komputerze: zaszyfrowana kopia sejfu, tylko do odczytu ([Bez Lenovo](#bez-lenovo)) |
| Lenovo zniszczony | CT 109 z nocnego `vzdump` w PBS na ASUS-ie; poza domem zaszyfrowany eksport ([Eksport](#eksport)) |
| Zgubiony telefon z aplikacją 2FA | Kod odzyskiwania 2FA z [zestawu awaryjnego](#zestaw-awaryjny) |
| Zapomniane hasło główne | **Nic.** Sejf jest zaszyfrowany hasłem głównym; nie zna go ani serwer, ani agent. Stąd zestaw awaryjny. |

<a id="kopia"></a>

### Nocna kopia bazy

Baza Vaultwardena to plik SQLite `/opt/vaultwarden/vw-data/db.sqlite3` w CT 109. Nocny `vzdump` kopiuje dysk CT 109 w trakcie pracy Vaultwardena, więc sam plik bazy w kopii może być „w pół zapisu”. Dlatego tuż przed `vzdump` powstaje osobna, spójna kopia:

1. 02:00 startuje zadanie `vzdump` do `pbs-wd12`. Hook `immich-after-vzdump` w fazie `job-start` uruchamia na `pve` skrypt [`vaultwarden-db-backup`](vaultwarden-db-backup) (instaluje go `ssh pve-op deploy vaultwarden`; test: `python3 .ai/platform/services/vaultwarden/kod/test_vaultwarden_db_backup.py`).
2. Skrypt wywołuje w CT 109 wbudowane polecenie `vaultwarden backup` (SQLite `VACUUM INTO`, działa przy pracującym serwerze).
3. Plik `db_<data i godzina UTC>.sqlite3` trafia do `/opt/vaultwarden/vw-data/kopie/` (prawa `700`/`600`, root). Skrypt sprawdza go (`PRAGMA integrity_check`, co najmniej jeden użytkownik) i zostawia 7 najnowszych.
4. Ten sam `vzdump` zabiera kopię razem z CT 109 do PBS (retencja 14 dni, 8 tygodni, 12 miesięcy).

Błąd kopii nie zatrzymuje `vzdump` (hook zawsze kończy się sukcesem), ale trafia do dziennika z priorytetem `err`.

Sprawdzenie (agent):

- Dziennik nocnego zadania `vzdump` (PVE: **Datacenter → Zadania**, wpis „Backup Job” z 02:00; agent: API PVE `/nodes/pve/tasks/<UPID>/log`) ma na początku linię `Vaultwarden: kopia kopie/db_….sqlite3: integrity ok, użytkownicy 1, wpisy …, kopii …`. Błąd zaczyna się od `BŁĄD:`.
- `ssh krytyczne 'ls -ld /opt/vaultwarden/vw-data/kopie'`: data zmiany katalogu = ostatnia noc (zawartość widzi tylko root).

Załączniki (`vw-data/attachments`), klucz `rsa_key.pem` i ikony to zwykłe pliki; `vzdump` kopiuje je bez dodatkowych kroków.

### Panel `/admin`

Stan 2026-11-14: **wyłączony**. Kontener nie ma zmiennej `ADMIN_TOKEN`, a w `vw-data` nie ma `config.json`, więc `/admin` nie przyjmuje logowania. Tak ma zostać. Gdyby był kiedyś potrzebny (np. zaproszenie drugiej osoby), ustaw `ADMIN_TOKEN` jako hash Argon2 (`docker compose exec vaultwarden /vaultwarden hash`), nigdy jawnym tekstem, i usuń go po skończonej pracy.

<a id="odtwarzanie"></a>

### Odtwarzanie

#### Sama baza (Vaultwarden działa, dane złe)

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

#### Cały CT 109 (Lenovo padł)

Odtwórz CT 109 z najnowszego `vzdump` w PBS (`wd12` na ASUS-ie). Jeśli w kopii jest `vw-data/kopie/`, a Vaultwarden po starcie zgłasza błąd bazy, podmień bazę jak wyżej. Vaultwarden dołącza do sieci Dockera `sejf-zdrowie`, którą tworzy stos `homepage`. Wpis o niej jest w drugim pliku stosu, `docker-compose.override.yml`, tworzonym z powiązań ([`.ai/domains/_spiecie/vaultwarden/`](https://github.com/pawellinkshell/homelab/tree/main/.ai/domains/_spiecie/vaultwarden), [HOM-2176](https://linear.app/pawel-linkshell-homelab/issue/HOM-2176)); bez niego sejf działa, ale kafelek i Gatus go nie widzą. Kolejność: najpierw `docker compose up -d` w `/opt/homepage`, potem w `/opt/vaultwarden` ([HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370)).

#### Próba odtworzenia na kopii (2026-11-14, agent)

Bez dotykania działającego sejfu:

1. `vaultwarden backup` w działającym kontenerze → `db_20261113_230204.sqlite3`.
2. Kopia bazy, `rsa_key.pem` i `attachments` do katalogu tymczasowego w CT 109.
3. Osobny kontener `vaultwarden/server:1.37.5` z tym katalogiem jako `/data`, port tylko `127.0.0.1:18227`, bez Tailscale, `SIGNUPS_ALLOWED=false`.

Wynik: `integrity_check` = `ok`; 1 użytkownik, 478 wpisów, 1 załącznik (tyle samo co w działającym sejfie); serwer wystartował bez błędów, `/alive` = 200, API logowania (`/identity/accounts/prelogin`) odpowiada. Kontener i katalog usunięte po teście.

Logowanie hasłem głównym na kopii może sprawdzić tylko właściciel (agent go nie zna). Sposób: ten sam kontener testowy i tunel SSH z komputera do `127.0.0.1:18227` w CT 109; sejf w przeglądarce działa pod `http://localhost:18227`.

<a id="zestaw-awaryjny"></a>

### Zestaw awaryjny na papierze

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

<a id="2fa"></a>

### Dwuetapowe logowanie na koncie sejfu

1. Sejf w przeglądarce → **Ustawienia → Zabezpieczenia → Logowanie dwustopniowe**.
2. **Aplikacja uwierzytelniająca** → zeskanuj kod QR (np. Aplikacja Hasła na iPhonie, Aegis, Google Authenticator; **nie** ten sam sejf) → wpisz kod → Włącz.
3. Na tej samej stronie **Wyświetl kod odzyskiwania** → przepisz go na kartkę zestawu awaryjnego.
4. Opcjonalnie drugi sposób: klucz sprzętowy FIDO2/WebAuthn (np. YubiKey). E-mail jako 2FA nie zadziała (Vaultwarden nie ma skonfigurowanej poczty).

Aplikacje Bitwarden zapytają o kod przy następnym logowaniu; odblokowanie już zalogowanej aplikacji wymaga tylko hasła głównego.

<a id="eksport"></a>

### Zaszyfrowany eksport poza Lenovo

Raz w miesiącu i po większych zmianach w sejfie:

1. Sejf w przeglądarce → **Narzędzia → Eksportuj sejf**.
2. Format **`.json (Encrypted)`**, typ **Chroniony hasłem**; ustaw osobne hasło eksportu (wskazówka na kartce).
3. Wpisy organizacji „Homelab” eksportuj osobno: **Konsola administratora → Homelab → Eksport** (ten sam format).
4. Pliki zapisz poza Lenovo, np. na pendrive w szufladzie i w chmurze (plik jest zaszyfrowany).

Eksport nie zawiera załączników; ważne skany trzymaj też poza sejfem (Paperless). Import: nowy Vaultwarden albo Bitwarden → **Narzędzia → Importuj dane → Bitwarden (json)** i hasło eksportu.

<a id="bez-lenovo"></a>

### Co działa bez Lenovo

- **Aplikacje Bitwarden na telefonie i komputerze oraz rozszerzenie przeglądarki** trzymają zaszyfrowaną kopię sejfu. Jeśli były zalogowane (nie wylogowane), odblokujesz je hasłem głównym albo biometrią i **odczytasz** hasła, kody TOTP i notatki. Kopia jest z ostatniej synchronizacji.
- **Nie działa:** dodawanie i zmiana wpisów (zapis wymaga serwera), sejf w przeglądarce, logowanie na nowym urządzeniu, załączniki, których aplikacja wcześniej nie pobrała.
- **Nie wylogowuj się** z aplikacji na telefonie, gdy Lenovo nie działa: po wylogowaniu lokalna kopia znika. Ustaw w aplikacji **Akcja po przekroczeniu czasu → Zablokuj** (nie „Wyloguj”).
- Ta sama sytuacja dotyczy domu bez Tailscale: sejf jest dostępny tylko przez Tailscale, więc przy wyłączonym Tailscale (iPhone w domowym Wi-Fi, On Demand) aplikacja pokazuje kopię lokalną.

## Sekrety i sejf Bitwarden

> **Stan:** 13 listopada 2026 r. Zadanie: [HOM-226](https://linear.app/pawel-linkshell-homelab/issue/HOM-226); projekt w Linear: „Sekrety i Bitwarden”.

Sejf to **Vaultwarden** w CT 109 `krytyczne` ([https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net), tylko przez Tailscale). Obsługują go zwykłe aplikacje Bitwarden: rozszerzenie przeglądarki, aplikacja na telefon i komputer, strona WWW sejfu. Vaultwarden daje za darmo funkcje płatnego Bitwardena: organizacje i kolekcje, kody TOTP, raporty haseł, załączniki.

Ten dokument ma dwie części:

1. [Jak urządzić sejf](#jak-urządzić-sejf) — instrukcja dla Ciebie, klik po kliku. Kopia, odtwarzanie, zestaw awaryjny, 2FA i eksport: [Sejf: kopia i dostęp awaryjny](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-awaryjnie).
2. [Rejestr sekretów homelabu](#rejestr-sekretów-homelabu) — co, gdzie leży i czy ma być w sejfie. **Bez żadnych wartości.**

### Zasady

- Wartości sekretów nigdy nie trafiają do repo, czatu, Lineara ani logów. W repo wolno pisać nazwę tokena i ścieżkę pliku.
- Na hostach sekret leży w pliku z prawami `600` (albo `640` dla grupy usługi), w `.env` stosu albo w katalogu `sekrety/`.
- Każda usługa ma **własny** token, z najmniejszymi uprawnieniami (tylko odczyt, gdzie się da). Jeden wyciek = wymiana jednego tokena.
- Do sejfu trafia to, czego **nie da się odtworzyć** albo czego **używa człowiek**: hasła logowania, kody odzyskiwania, klucze od zewnętrznych firm. Wewnętrzne hasła baz danych generowane przy instalacji zostają tylko w `.env` — kopia jest w nocnym `vzdump`.
- Tokeny tworzysz Ty i dodajesz je w sejfie do kolekcji `Agenci` pod nazwą z kolumny „Wpis w sejfie”; agent sam przenosi wartość na host skryptem `.ai/platform/services/vaultwarden/kod/sekret` ([HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228), [sejf dla agentów](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-agenci)). Hasła, które agent generuje sam, zapisuje w kolekcji `Agenci — wygenerowane`. Polecenie `read -rs` zostaje tylko dla sekretów, których nie wolno wkładać do `Agenci` (klucze sejfu agenta, hasło `claude-gate`, pliki w `pve:/etc`).

### Jak urządzić sejf

#### 1. Ustawienie, które oszczędzi najwięcej nerwów

Wszystkie usługi w CT 101 mają ten sam adres `192.168.51.12`, różnią się tylko portem. Domyślnie Bitwarden porównuje „domenę bazową”, więc na stronie Paperlessa podpowiada też hasła do Immicha, Firefly i Jellyfina.

- **Rozszerzenie przeglądarki:** Ustawienia → Autouzupełnianie → *Domyślne wykrywanie dopasowania URI* → **Host**.
- **Aplikacja na telefon:** Ustawienia → Autouzupełnianie → *Domyślne wykrywanie dopasowania URI* → **Host**.

„Host” porównuje adres razem z portem: `192.168.51.12:8000` to inna strona niż `192.168.51.12:8100`.

#### 2. Organizacja „Homelab” i kolekcje

Sprawy homelabu trzymaj w organizacji, a prywatne — w swoim sejfie. Dzięki temu później dasz agentowi dostęp do jednej kolekcji, a reszta sejfu zostanie dla niego niewidoczna ([HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134)).

1. Otwórz sejf w przeglądarce → u góry **Nowa organizacja** → nazwa `Homelab`, Twój e-mail.
2. W organizacji: **Kolekcje → Nowa kolekcja**, utwórz:

| Kolekcja | Co w niej |
|---|---|
| `Infrastruktura` | `root@pam` obu Proxmoxów, PBS, router, konto Tailscale, kody odzyskiwania 2FA |
| `Usługi — konta` | Loginy do aplikacji: Immich, Paperless, Firefly, Jellyfin, Navidrome, Home Assistant, webmail, AdGuard, File Browser, Orca |
| `Tokeny i klucze API` | Tokeny tworzone przez Ciebie dla usług: Proxmox, Enable Banking, OpenRouter, Linear, Last.fm, aplikacja Microsoft dla poczty |
| `Agenci` | Tylko to, co agent ma przenieść na host dla usługi; konta agentów widzą wyłącznie tę kolekcję ([sejf dla agentów](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-agenci), [HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134)) |

#### 3. Foldery w prywatnym sejfie

Foldery widzisz tylko Ty. Propozycja (zmień według uznania):

`Bank i finanse` · `Karty` · `Dokumenty i tożsamość` · `Urzędy` · `Zdrowie` · `Zakupy` · `Praca` · `Media i rozrywka` · `Poczta i chmura` · `Do przejrzenia`

`Do przejrzenia` to skrzynka: wszystko, czego nie chcesz teraz układać, wrzucasz tam.

#### 4. Typ elementu — który wybrać

| Typ | Kiedy | Co wpisać |
|---|---|---|
| **Login** | Konto z hasłem na stronie lub w aplikacji | Nazwa użytkownika, hasło, **adres URI** (dzięki niemu działa autouzupełnianie), klucz TOTP, jeśli strona ma 2FA |
| **Karta** | Karta płatnicza | Numer, data, CVV, nazwa banku; w notatce numer infolinii do zastrzeżenia |
| **Tożsamość** | Dane osobowe do formularzy | Imię, adres, PESEL, numer dowodu lub paszportu |
| **Notatka bezpieczna** | Sekret bez loginu: kody odzyskiwania, PIN-y, numer konta, odpowiedzi na pytania pomocnicze | Treść w notatce; skan dokumentu jako załącznik |
| **Klucz SSH** | Klucz prywatny SSH (jeśli Twoja aplikacja pokazuje ten typ) | Klucz prywatny, publiczny, odcisk |

**Token API** zapisuj jako **Login**: nazwa użytkownika = identyfikator tokena (np. `homepage@pve!homepage`), hasło = wartość tokena, URI = adres usługi. Wtedy token ma pole z kopiowaniem jednym kliknięciem i ukrywaniem.

#### 5. Nazwy i pola własne

Nazwa: **`<Usługa> — <konto lub rola>`**, np. `Proxmox Lenovo — root@pam`, `Immich — admin`, `Token PVE — homepage (tylko odczyt)`. Nazwy elementów z homelabu zgadzają się z kolumną „Wpis w sejfie” w [rejestrze](#rejestr-sekretów-homelabu).

Pola własne (*Pola dodatkowe* na dole formularza) dla tokenów i kluczy:

| Pole | Typ pola | Przykład |
|---|---|---|
| `Gdzie leży` | Tekst | `CT 109: /opt/homepage/.env (HOMEPAGE_VAR_PVE_TOKEN_SECRET)` |
| `Uprawnienia` | Tekst | `PVEAuditor, tylko odczyt` |
| `Wygasa` | Tekst | `2027-11-13` albo `nie wygasa` |
| `Zadanie` | Tekst | `HOM-12` |

Wartości tajne dodatkowe (drugi klucz, sekret klienta OAuth) — pole typu **Ukryte**.

#### 6. Kody TOTP i passkeye

- Przy logowaniu z 2FA dodaj **klucz uwierzytelniający (TOTP)** do elementu Login — Bitwarden pokaże kod i skopiuje go po autouzupełnieniu.
- Wyjątek: kod 2FA **do samego sejfu** trzymaj w osobnej aplikacji (np. Authenticator na telefonie), a jego kod odzyskiwania na papierze ([HOM-227](https://linear.app/pawel-linkshell-homelab/issue/HOM-227)).
- Bitwarden przechowuje też **passkeye** — strona zaproponuje zapis w Bitwardenie zamiast w telefonie.

#### 7. Sprzątanie krok po kroku

1. Zrób punkt 1 (dopasowanie URI = Host).
2. Utwórz organizację, kolekcje i foldery (punkty 2–3).
3. W sejfie zaznacz elementy dotyczące homelabu → **Przenieś do organizacji** → `Homelab` → właściwa kolekcja.
4. Przejdź po [rejestrze](#rejestr-sekretów-homelabu): dla każdego wiersza z „Do sejfu: tak” sprawdź, czy element jest, popraw nazwę według punktu 5, dodaj pole `Gdzie leży`. Brakującej wartości nie szukaj na hoście sam — dopisz brak w Linear, agent poda bezpieczne polecenie.
5. Reszta (prywatne): rozłóż do folderów; czego nie wiesz — `Do przejrzenia`.
6. **Raporty** (sejf w przeglądarce → *Raporty*): *Ujawnione hasła*, *Powtórzone hasła*, *Słabe hasła*, *Nieaktywne 2FA*. Zacznij od kont z ujawnionymi i powtórzonymi hasłami: bank, poczta, Apple/Google.
7. Usuń duplikaty i martwe konta (*Kosz* trzyma je jeszcze 30 dni).

### Rejestr sekretów homelabu

„Kto tworzy”: **Ty** — właściciel; **wdrożenie** — powstaje przy instalacji usługi z repo; **agent** — sesja agenta przez `pve-op`. „Do sejfu”: **tak** — sekret używany przez człowieka albo nie do odtworzenia; **tak (`Agenci`)** — wpis w kolekcji `Agenci`, z którego agent przenosi wartość na host (`.ai/platform/services/vaultwarden/kod/sekret pobierz`); **nie** — wewnętrzny, wygenerowany przy instalacji, kopia w `vzdump` CT 101; **—** — nie wolno go nigdzie kopiować (zostaje tylko na hoście).

#### Konta ludzi (logowanie w przeglądarce)

| Konto | Gdzie się loguje | Kto tworzy · jak wymienić | Do sejfu | Wpis w sejfie |
|---|---|---|---|---|
| `root@pam` Lenovo (z TOTP) | [https://pve.home:8006](https://pve.home:8006) | Ty · Datacenter → Uprawnienia → Użytkownicy → Hasło | tak | `Proxmox Lenovo — root@pam` |
| `root@pam` ASUS | [https://192.168.51.14:8006](https://192.168.51.14:8006) | Ty · jak wyżej, na ASUS | tak | `Proxmox ASUS — root@pam` |
| PBS | [https://192.168.51.14:8007](https://192.168.51.14:8007) | Ty · panel PBS → Administracja → Użytkownicy | tak | `PBS — root@pam` |
| Router ASUS | [http://192.168.51.1](http://192.168.51.1) | Ty · panel routera → Administracja → System | tak | `Router ASUS — admin` |
| Tailscale (konto w chmurze) | [https://login.tailscale.com](https://login.tailscale.com) | Ty · konto Google/GitHub, przez które się logujesz | tak | `Tailscale — konto` |
| Vaultwarden — hasło główne | sejf | Ty · Ustawienia konta → Bezpieczeństwo → Hasło główne | **— (tylko w głowie i na papierze)** | — |
| Home Assistant | [http://ha.home](http://ha.home) | Ty · Profil → Bezpieczeństwo | tak | `Home Assistant — pawel.linkshell` |
| AdGuard Home | [http://adguard.home](http://adguard.home) | Ty · `AdGuardHome.yaml` (hash bcrypt) i restart | tak | `AdGuard — admin` |
| Immich (admin) | [http://immich.home:2283](http://immich.home:2283) | Ty · Konto → Zmień hasło | tak | `Immich — admin` |
| Paperless-ngx | [http://192.168.51.12:8000](http://192.168.51.12:8000); hasło startowe w CT 101 `/opt/paperless/admin-password` | wdrożenie (hasło startowe) · Profil → Zmień hasło | tak | `Paperless — admin` |
| Firefly III | [http://192.168.51.12:8100](http://192.168.51.12:8100); `/opt/firefly/admin-password` | wdrożenie · Opcje → Zmień hasło | tak | `Firefly — admin` |
| Jellyfin | [http://192.168.51.12:8096](http://192.168.51.12:8096); `/opt/jellyfin/admin-password` | wdrożenie · Panel → Użytkownicy → Hasło | tak | `Jellyfin — admin` |
| Navidrome | [http://192.168.51.12:4533](http://192.168.51.12:4533); `/opt/navidrome/admin-password` | wdrożenie · Ustawienia → Użytkownicy | tak | `Navidrome — admin` |
| File Browser | [http://192.168.51.12:8090](http://192.168.51.12:8090); `/opt/filebrowser/admin-password` | wdrożenie · Ustawienia → Profil | tak | `File Browser — admin` |
| Wymiana plików (FileBrowser „wymiana”, publiczny przez Funnel) | `https://wymiana.tail5ef6d5.ts.net`; `/opt/wymiana/admin-password` | wdrożenie · Ustawienia → Profil; panel jest publiczny, więc hasło min. 16 znaków, nigdzie indziej nieużywane | tak | `Wymiana plików — admin` |
| Webmail (archiwum poczty) | [http://192.168.51.12:8110](http://192.168.51.12:8110); skrót w `/opt/poczta/webmail/sekrety/webmail.passwd`, ustawia `/opt/poczta/webmail-haslo` | Ty · ponownie `/opt/poczta/webmail-haslo` | tak | `Webmail — poczta` |
| WUD (panel aktualizacji) | CT 101 `/opt/metryki/wud.env` (`WUD_AUTH_ADMIN_PASSWORD`) | wdrożenie · nowa wartość w pliku, restart WUD | tak | `WUD — admin` |
| Beszel (monitoring kontenerów, HOM-249) | [http://192.168.51.26:8160](http://192.168.51.26:8160), konto `admin@homelab.home`; hasło startowe w CT 109 `/opt/homepage/beszel.env` (`USER_PASSWORD`) | wdrożenie (hasło startowe, wygenerowane w CT 101, od HOM-367 plik w CT 109) · Beszel → ustawienia konta | tak | `Beszel — admin` |
| Glances | `/opt/homepage/.env` (`HOMEPAGE_VAR_GLANCES_PASSWORD`) | wdrożenie · nowa wartość w pliku, restart Glances i Homepage | nie | — |
| Orca (basic auth) | [http://orca.home](http://orca.home); skrót w CT 104 `/etc/caddy/orca-auth.env` | Ty · `caddy hash-password`, wpis w pliku, restart Caddy | tak | `Orca — panel` |
| claude-gate (przełącznik agenta) | Homepage → Agenci → Claude; skrót w `pve:/etc/claude-gate/passwd` | Ty · procedura w `.ai/platform/engine/claude-gate/kod/README.md` | tak | `claude-gate — hasło właściciela` |
| Odtwarzacz wizjera (go2rtc) | `/opt/ezviz-proxy/.env` (`GO2RTC_WEB_PASSWORD`, użytkownik `wizjer`) | wdrożenie · nowa wartość w pliku, `app-deploy ezviz-proxy` | tak | `Wizjer — odtwarzacz` |
| Konto EZVIZ (chmura) | aplikacja EZVIZ; proxy używa kluczy z `/opt/ezviz-proxy/.env` | Ty · aplikacja EZVIZ | tak | `EZVIZ — konto` |
| Skrzynki pocztowe (WP, 3× Gmail: hasła aplikacji) | `/opt/poczta/sekrety/wp.haslo`, `/opt/poczta/sekrety/gmail.haslo`, `/opt/poczta/sekrety/gmail2.haslo`, `/opt/poczta/sekrety/gmail3.haslo` | Ty · nowe hasło aplikacji u dostawcy, wpis w sejfie; agent: `sekret pobierz … --host docker` | tak (`Agenci`) | `Poczta — <skrzynka> (hasło aplikacji)` |
| Hasła PDF (lista do zdejmowania haseł) | baza Paperlessa, ustawia `/opt/paperless/pdf-haslo` | Ty · `/opt/paperless/pdf-haslo` | tak | `Paperless — hasła PDF` (notatka) |

#### Tokeny i klucze usług

| Sekret | Gdzie leży | Do czego / uprawnienia | Kto tworzy · jak wymienić | Do sejfu | Wpis w sejfie |
|---|---|---|---|---|---|
| Tokeny PVE Lenovo, PVE ASUS, PBS dla Homepage | CT 109 `/opt/homepage/.env` (`HOMEPAGE_VAR_*_TOKEN_*`) | kafelki; `PVEAuditor` / PBS `Audit` | Ty · nowy token z tą samą rolą, wpis w `.env`, restart Homepage | tak | `Token PVE — homepage (tylko odczyt)` (3 wpisy) |
| Token Paperless dla Homepage (nieużywany od HOM-2122, do unieważnienia) | CT 109 `/opt/homepage/.env` (`HOMEPAGE_VAR_PAPERLESS_TOKEN`) | nic | wdrożenie · nowy token w aplikacji, restart Homepage | nie | — |
| Token WUD dla hoststats | CT 109 `/opt/homepage/.env` (`HOSTSTATS_WUD_TOKEN`) | zakres `read` | wdrożenie · nowa wartość w obu plikach, restart WUD i Homepage | nie | — |
| Token PBS dla hoststats (HOM-242) | CT 109 `/opt/homepage/.env` (`HOSTSTATS_PBS_TOKEN_ID`, `HOSTSTATS_PBS_TOKEN_SECRET`) | kafelek „PBS · WD12” w dzień; `homepage@pbs!hoststats`, `Audit` na `/datastore/wd12` | Ty · nowy token w panelu PBS (ASUS włączony), wpis w sejfie (ID w polu **Nazwa użytkownika**, sekret w **Hasło**); agent: `sekret pobierz … --host docker --zmienna`, restart `hoststats` | tak (`Agenci`) | `Token PBS — hoststats` |
| Klucze Linear i GitHub dla hoststats | CT 109 `/opt/homepage/.env` (`HOSTSTATS_LINEAR_TOKEN`, `HOSTSTATS_GITHUB_TOKEN`) | kafelek „Do zrobienia dla mnie”; Linear: osobisty klucz API tylko `Read`; GitHub: fine-grained token, tylko repo `homelab`, `Pull requests: Read` | Ty · nowy klucz w ustawieniach Lineara albo GitHuba, wpis w sejfie; agent: `sekret pobierz … --host docker --zmienna`, restart `hoststats` | tak (`Agenci`) | `Token Linear — hoststats`, `Token GitHub — hoststats` |
| Token WUD z CT 109 dla hoststats (HOM-368) | CT 109 `/opt/homepage/.env` (`HOSTSTATS_WUD_KRYTYCZNE_TOKEN`); konto WUD w CT 109 `/opt/wud-krytyczne/wud.env` | zakres `read` | wdrożenie · nowa wartość w obu plikach, restart WUD i `hoststats` | nie | — |
| Sekret sesji WUD | CT 101 `/opt/metryki/wud.env` (`WUD_AUTH_SESSION_SECRET`) | wewnętrzny | wdrożenie · nowa losowa wartość, restart WUD | nie | — |
| Klucz SSH huba Beszel | CT 109 `/opt/homepage/beszel-data/id_ed25519` (prywatny); publiczny (`KEY`) w `beszel-agent.env` (600) każdego agenta: CT 101 `/opt/gniazdo-101/beszel-agent.env`, CT 108 `/usr/local/lib/bramka/beszel-agent.env`, CT 109 `/opt/gniazdo-109/beszel-agent.env`, CT 110 `/opt/gniazdo-110/beszel-agent.env` (HOM-562, HOM-2144; do wdrożenia stosów `gniazdo-*` leżą w `/opt/metryki/beszel-agent.env`, `/opt/homepage/beszel-agent.env` i `/opt/langfuse/beszel-agent.env`) | hub w CT 109 → agenci `192.168.51.12:45876` (HOM-367), `.25:45876`, `.27:45876`, CT 109 po sieci Dockera; plik przed wdrożeniem stosu | wdrożenie · nowy `ssh-keygen -t ed25519`, `KEY` we wszystkich czterech `beszel-agent.env`, restart `beszel` (CT 109) i każdego `beszel-agent` | nie | — |
| Immich Power Tools | CT 101 `/opt/immich/power-tools.env` | **żadnego klucza API Immicha**: `IMMICH_API_KEY` ma zostać nieustawiony, bo z kluczem aplikacja działa bez logowania na jego koncie ([HOM-2040](https://linear.app/pawel-linkshell-homelab/issue/HOM-2040)) | nic: logujesz się kontem Immicha; klucza nie twórz i nie wgrywaj | — | — |
| Jedno logowanie: klient OIDC i ciasteczko (HOM-232) | CT 109 `/opt/pocket-id/.env` (`SSO_CLIENT_ID`, `SSO_CLIENT_SECRET`, `SSO_COOKIE_SECRET`) | oauth2-proxy → Pocket ID, klient `Jedno logowanie (forward auth)`; ciasteczko sesji `lab.home` | Ty · nowy sekret klienta w Pocket ID (*OIDC Clients*), zapis przez `read -rs`; agent · nowe `SSO_COOKIE_SECRET` (wylogowuje wszystkich), `app-deploy pocket-id` | nie (nowy sekret w Pocket ID) | — |
| Klient OIDC FileBrowsera (HOM-231) | CT 101 `/opt/filebrowser/.env` (`FILEBROWSER_OIDC_CLIENT_ID`, `FILEBROWSER_OIDC_CLIENT_SECRET`) | FileBrowser → Pocket ID, klient `FileBrowser` | Ty · nowy sekret klienta w Pocket ID (*OIDC Clients*), zapis przez `read -rs`; restart `docker compose up -d` w `/opt/filebrowser` | nie (nowy sekret w Pocket ID) | — |
| Hasła baz danych i klucze aplikacji | CT 101 `/opt/immich/.env`, `/opt/paperless/.env`, `/opt/firefly/.env`, `/opt/spliit/.env`, `/opt/zdrowie/.env`; CT 109 `/opt/pocket-id/.env` | wewnętrzne (`DB_PASSWORD`, `PAPERLESS_SECRET_KEY`, `FIREFLY_APP_KEY`, `POCKET_ID_ENCRYPTION_KEY`, …) | wdrożenie · nie zmieniaj bez potrzeby (zmiana wymaga też zmiany w bazie) | nie | — |
| Klucze uwierzytelniania Tailscale sidecarów | CT 101 `/opt/jellyfin/.env`, `/opt/navidrome/.env`, `/opt/paperless/.env`, `/opt/firefly/.env`, `/opt/spliit/.env`, `/opt/poczta/.env`, `/opt/wymiana/.env`, `/opt/zdrowie/.env`, `/opt/tailnet/.env` (`TS_AUTHKEY`; w `tailnet` jeden tagowany klucz `tag:usluga` dla pięciu węzłów), stan w `ts-state/` | jednorazowe logowanie węzła | Ty (panel Tailscale) · tylko przy ponownym dołączaniu węzła | nie (po zalogowaniu niepotrzebne) | — |
| Withings: aplikacja deweloperska i klucz odświeżania (HOM-278) | CT 101 `/opt/zdrowie/sekrety/withings-client-id`, `/opt/zdrowie/sekrety/withings-client-secret`, `/opt/zdrowie/sekrety/withings-refresh` | odczyt pomiarów (`user.metrics`), własna aplikacja `homelab-zdrowie`; klucz odświeżania zmienia się przy każdym użyciu | Ty · nowa aplikacja na developer.withings.com, zapis przez `read -rs`, potem `withings-autoryzuj` | nie (nowa aplikacja w panelu) | — |
| Tokeny Garmin Connect (HOM-278) | CT 101 `/opt/zdrowie/sekrety/garmin-tokeny`, `/opt/zdrowie/garminconnect-tokens` | tylko odczyt danych z Garmina: zbieracz i garmin-grafana, każdy własne logowanie | Ty · `garmin-loguj` i `docker compose run --rm -it garmin-fetch-data` (hasło i MFA w terminalu) | nie (hasło do konta Garmin jest w sejfie) | — |
| Login My TANITA (HOM-278) | CT 101 `/opt/zdrowie/tanita-konfig/scaleconnect.yaml` | SmartScaleConnect czyta ważenia do CSV | Ty · zapis przez `read -rs` (README modułu zdrowie, `.ai/modules/zdrowie/kod/README.md`) | tak | `My TANITA — konto` |
| Hasło Grafany zdrowia (HOM-278) | CT 101 `/opt/zdrowie/.env` (`GF_SECURITY_ADMIN_PASSWORD`) | konto `admin` Grafany na :8150 | wdrożenie · zmiana w Grafanie | tak | `Zdrowie — Grafana` |
| Klucze EZVIZ (`EZVIZ_MEDIA_KEY`) | CT 101 `/opt/ezviz-proxy/.env` | podgląd wizjera | Ty · z aplikacji EZVIZ, wpis w `.env` | tak | `EZVIZ — klucz wideo` |
| Last.fm (Navidrome) | CT 101 `/opt/navidrome/.env` (`ND_LASTFM_APIKEY`, `ND_LASTFM_SECRET`) | okładki i scrobbling | Ty · nowy klucz na last.fm/api | tak | `Token Last.fm — Navidrome` |
| Enable Banking: klucz prywatny i ID aplikacji | CT 101 `/opt/firefly/eb-private.pem`, `/opt/firefly/.env` (`ENABLE_BANKING_APP_ID`) | synchronizacja banku; kopia klucza już w sejfie | Ty · nowa aplikacja w panelu Enable Banking (procedura w `.ai/modules/firefly/kod/README.md`) | tak | `Enable Banking — aplikacja Firefly` (klucz jako załącznik) |
| Tokeny Firefly (cron, importer, autoimport) | CT 101 `/opt/firefly/.env` (`FIREFLY_CRON_TOKEN`, `FIREFLY_IMPORTER_TOKEN`, `FIREFLY_AUTOIMPORT_SECRET`) | wewnętrzne | wdrożenie · nowy token w Firefly, wpis w `.env` | nie | — |
| Tokeny dopasowania dokumentów | CT 101 `/opt/firefly/sekrety/dokumenty-dopasowanie`, `/opt/firefly/sekrety/paperless-dopasowanie` | Firefly PAT; Paperless konto `dopasowanie` (podgląd + pole „Firefly”) | agent przez `pve-op` · ponowne utworzenie tokenu | nie | — |
| Grupa Spliit z partnerką i grupa testowa (paragony, [HOM-332](https://linear.app/pawel-linkshell-homelab/issue/HOM-332)) | CT 101 `/opt/firefly/sekrety/spliit` (600, uid 1000; linie `grupa=`, `test=`, opcjonalnie `ja=`, `partnerka=`) | identyfikator grupy Spliit działa jak hasło: kto go zna, widzi i zmienia wydatki grupy | agent · nowa grupa w Spliit (stara z linkiem przestaje być potrzebna), nowa wartość `grupa=` w pliku | nie | — |
| Tokeny kont Paperlessa: `ha`, `terminy`, MCP | CT 101 `/opt/paperless/sekrety/ha/token`, `/opt/paperless/sekrety/terminy/token`, `/opt/paperless/sekrety/mcp/tokens.toml`, `/opt/paperless/sekrety/mcp/ct103.token`, `/opt/paperless/sekrety/mcp/ct104.token` | tylko podgląd (+ pola terminów dla `terminy`) | agent przez `pve-op` · ponowne utworzenie tokenu | nie | — |
| Klucze OpenRouter (Jev), cztery osobne ([HOM-594](https://linear.app/pawel-linkshell-homelab/issue/HOM-594)) | CT 101 `/opt/poczta/sekrety/odsiew/openrouter-jev` (`jev-ct101-poczta`); `pve:/etc/claude-gate/jev-key` (`jev-pve-gate`); CT 103 `~/.config/homelab/openrouter-jev` (`jev-ct103-pomiary-2027`, też renowacja); CT 104 `~dev/.config/homelab/openrouter-jev` (`jev-ct104-agenci`, `jev-gate`) | tylko wywołania modelu; każdy klucz limit 2 USD, bez odnawiania (limit klucza CT 103 sprawdzony przez API 14.12.2026; nazwy w panelu potwierdzone 14.12.2026, [HOM-618](https://linear.app/pawel-linkshell-homelab/issue/HOM-618)); `jev-ct104-agenci` wygasa 2027-05-06 ([HOM-77](https://linear.app/pawel-linkshell-homelab/issue/HOM-77)), pozostałe trzy nie wygasają | Ty · nowy klucz w panelu OpenRouter, zapis przez `read -rs` | tak (konto) | `OpenRouter — konto` (klucze odtwarza się w panelu) |
| Token subskrypcji Claude: Paperless i odsiew, osobno (HOM-215, HOM-224, [HOM-591](https://linear.app/pawel-linkshell-homelab/issue/HOM-591)) | CT 101 `/opt/paperless/sekrety/terminy/claude`, `/opt/poczta/sekrety/odsiew/claude` (oba z kopią `claude.max`; `0600`, uid 1000) | token z `claude setup-token` konta Max, inny w każdej usłudze; tylko dla `claude -p` bez narzędzi | Ty · `claude setup-token` i nowe Hasło wpisu; resztę robi zadanie `tokeny-claude` do 30 min ([HOM-1964](https://linear.app/pawel-linkshell-homelab/issue/HOM-1964), [opis](#konto-claude-pro-i-max)) | tak (`Agenci`) | `Token Claude — Paperless`, `Token Claude — odsiew` |
| Token subskrypcji Claude dla pytań asystenta głosowego ([HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315)) | CT 101 `/opt/pytania/sekrety/claude` z kopią `claude.max` (`0600`, uid 1000) | token z `claude setup-token` (zaczyna się od `sk-ant-oat01-`), osobny dla tej usługi; tylko dla `claude -p` bez narzędzi, limit 30 pytań na dobę | Ty · `claude setup-token` i nowe Hasło wpisu; resztę robi zadanie `tokeny-claude` do 30 min ([opis](#konto-claude-pro-i-max)) | tak (`Agenci`) | `Token Claude — pytania` |
| Microsoft OAuth poczty (Outlook, Hotmail) | CT 101 `/opt/poczta/sekrety/outlook.oauth.json`, `/opt/poczta/sekrety/hotmail.oauth.json`; `POCZTA_MS_CLIENT_ID` w `/opt/poczta/.env` | odświeżany sam; ponowne logowanie przez kod urządzenia | Ty · ponowne logowanie kodem urządzenia | nie | — |
| Token Travelpayouts (city break, HOM-172) | CT 101 `/opt/poczta/sekrety/odsiew/travelpayouts` | tylko odczyt cen lotów z Aviasales Data API (bezpłatne konto partnera) | Ty · konto na travelpayouts.com, zapis przez `read -rs` (prośba w HOM-172) | tak (`Agenci`) | `Token Travelpayouts — city break` |
| Webhook HA (raport poczty) | CT 101 `/opt/poczta/sekrety/odsiew/ha.webhook` | losowy adres webhooka | wdrożenie · nowy webhook w automatyzacji HA | nie | — |
| Hasła konta `agent-e2e` do testów logowania ([HOM-642](https://linear.app/pawel-linkshell-homelab/issue/HOM-642)) | CT 103 `~/.config/homelab/e2e/<aplikacja>.haslo` (katalog `700`, pliki `600`, konto `claude`) | tylko logowanie kontem `agent-e2e@lab.home` i odczyt jego własnej strony (stos smoke `logowanie`); konto bez danych właściciela | Ty · nowe hasło w aplikacji, zapis przez `read -rs` | nie | — |
| Webhook HA (powiadomienia o PR, HOM-351) | CT 103 `/home/claude/.config/homelab/ha-pr.webhook` | losowy adres webhooka, tylko z LAN | Ty · nowy losowy ciąg w automatyzacji HA i w pliku | nie | — |
| Linear (odsiew, agenci, ocena) | CT 101 `/opt/poczta/sekrety/odsiew/linear`; CT 103 `~/.config/homelab/linear-token`; CT 104 `~/.config/homelab/linear-eval-comments` i `~/.config/homelab/linear-eval-issues` ([opis](../../../engine/agent-eval/kod/README.md#dwa-klucze-linear)) | osobny klucz na użycie, ale każdy to klucz osobisty właściciela (działania agentów wyglądają jak jego); zamiana na tokeny aplikacji „Agenci homelab” (`actor=app`, `read,write`): [decyzja T3](../../../standards/secrets/README.md#linear-decyzja-t3) | Ty · nowy klucz w ustawieniach Lineara, wpis w sejfie; agent: `sekret pobierz` (CT 101 przez `--host docker`, CT 103 lokalnie); CT 104 nadal `read -rs` | tak (`Agenci`, bez CT 104) | `Token Linear — odsiew`, `Token Linear — agent CT 103` |
| Aplikacja Linear „Agenci homelab” ([HOM-623](https://linear.app/pawel-linkshell-homelab/issue/HOM-623)) | CT 103 `~/.config/homelab/linear-aplikacja-id` i `~/.config/homelab/linear-aplikacja-sekret` (`0600`); do czasu utworzenia aplikacji plików nie ma | ID i sekret aplikacji OAuth (`read,write`); zadanie `linear-token` pobiera nimi co tydzień token do `~/.config/homelab/linear-token` ([decyzja T3](../../../standards/secrets/README.md#linear-decyzja-t3)) | Ty · nowy sekret w ustawieniach aplikacji w Linearze (od razu unieważnia wszystkie jej tokeny), wpis w sejfie; agent: `sekret pobierz`, potem `ct103-zadanie linear-token` | tak (`Agenci`) | `Aplikacja Linear — Agenci homelab` (login = ID, hasło = sekret) |
| Kopia poza domem: hasło restica i token Google Drive (rclone) | `pve:/etc/kopia-poza-domem/haslo`, `pve:/etc/kopia-poza-domem/rclone.conf` (root, `600`) | szyfrowanie kopii poza domem i zapis na Drive (zakres `drive`, pełny dostęp do Dysku tego konta, od [HOM-496](https://linear.app/pawel-linkshell-homelab/issue/HOM-496)); [HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251) | Ty · hasło: generator Vaultwardena, zapis przez `read -rs`, **nie zmieniaj** (stare kopie ma tylko to hasło; zmiana przez `restic key add`/`key remove`); token: `rclone authorize`, zapis przez `read -rs` | hasło **tak + wydruk w kopercie poza domem** (sejf jest w kopii, więc sam nie wystarczy); token nie | `Kopia poza domem — hasło restic` |
| Login rejestru Orca | CT 103 `~/.config/homelab/orca-rejestr` | skrypty w CT 103 → rejestr przebiegów Orca w CT 104 | Ty · nowe hasło: hash bcrypt w Caddy CT 104, hasło w CT 103 przez `read -rs` | nie | — |
| Klucz Immicha do raportu duplikatów (HOM-9) | CT 103 `~/.config/homelab/immich-duplikaty` | tylko odczyt: `duplicate.read`, `asset.read`, `album.read`, `server.statistics` | Ty · nowy klucz w Immichu z tymi uprawnieniami, wpis w sejfie; agent: `sekret pobierz` | tak (`Agenci`) | `Token Immich — duplikaty (CT 103)` |
| Klient OIDC Immicha (HOM-321) | baza Immicha w CT 101 (`/opt/immich/postgres`, ustawienia systemu: *Administration → Settings → Authentication Settings → OAuth*), bez pliku | Immich → Pocket ID, klient `Immich` | Ty · nowy sekret klienta w Pocket ID (*OIDC Clients*), wpis w panelu Immicha (pole *Client Secret*) | nie (nowy sekret w Pocket ID) | — |
| Token MCP Paperlessa dla agentów | CT 103 `~/.config/homelab/paperless-mcp` (odpowiednik w `tokens.toml`) | tylko odczyt | agent przez `pve-op` · nowy wpis w `tokens.toml` | nie | — |
| Token PVE agenta | CT 103 `~/.config/homelab/pve-token` | `claude-agent@pve!ro`, `PVEAuditor` | Ty · `pveum user token add` z tą samą rolą | nie | — |
| Hasło glances dla triage'u (HOM-689, opcjonalne) | CT 104 `~/.config/homelab/glances` (użytkownik `dev`, `0600`), dziś nie istnieje | odczyt `GET /api/4/fs` glances na Lenovo (basic auth `glances`); bez pliku źródło `glances` w triage'u ma status `niedostępne` | Ty · to samo hasło co `/root/.config/glances/glances.pwd`, zapis w CT 104 przez `read -rs` | nie | — |
| Bramka podglądu: dane logowania usług (HOM-233) | CT 108 `/etc/bramka/bramka.env` (root, `0600`; do HOM-309 CT 101 `/opt/bramka/.env`, usuwany po przeniesieniu; `IMMICH_KLUCZ`, `PAPERLESS_TOKEN`, `PVE_TOKEN`, `HA_TOKEN`) | Immich klucz `*.read`, Paperless konto `bramka` (tylko `view_*`), PVE `bramka@pve!podglad` z `PVEAuditor`, HA token użytkownika `bramka` bez administratora (wstrzymany do [HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)); agent nie ma dostępu do CT 108 ([HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309)) | Ty · nowy klucz z tymi samymi uprawnieniami (token Paperlessa tworzy też agent), wpis przez `read -rs` i `pct exec 108`, `pct exec 108 -- systemctl restart bramka.service` | nie (nowy klucz tylko do odczytu) | — |
| Token administratora HA dla drzwi zapisu bramki (HOM-354, HOM-593) | CT 108 `/etc/bramka/bramka.env` (root, `0600`; `HA_ADMIN_TOKEN`); czyta go tylko kontener `ha-admin`, nie Caddy | token długoterminowy konta **administratora** HA (HA nie ma węższej roli); bramka używa go wyłącznie do poleceń z listy `OPERACJE` w `ha_admin.py` na `:8206`, tylko z CT 103 i z tokenem `BRAMKA_TOKEN_CT103` (do `ha-admin` Caddy przekazuje wewnętrzny `BRAMKA_TOKEN`, HOM-592). Agent nigdy go nie widzi (brak dostępu do CT 108). Każda zmiana i odmowa: CT 108 `/var/log/bramka/ha-admin.log` (bez tokenów) | Ty · HA → Profil → Bezpieczeństwo → nowy token długoterminowy; w `pve`: `read -rs k`, `pct exec 108 -- sed -i '/^HA_ADMIN_TOKEN=/d' /etc/bramka/bramka.env`, `printf 'HA_ADMIN_TOKEN=%s\n' "$k" \| pct exec 108 -- sh -c 'umask 077; cat >> /etc/bramka/bramka.env'`, `unset k`, `pct exec 108 -- systemctl restart bramka.service`; sprawdź `.ai/platform/engine/bramka/kod/ha-admin obszary`, potem usuń stary token w HA. Pusta wartość = `503`, drzwi zamknięte | nie (nowy token w razie potrzeby) | — |
| Tokeny agentów do bramki podglądu (HOM-233, HOM-592) | CT 108 `/etc/bramka/bramka.env`: `BRAMKA_TOKEN_CT103` = CT 103 `~/.config/homelab/bramka-token`, `BRAMKA_TOKEN_CT104` = CT 104 `~dev/.config/homelab/bramka-token`; `BRAMKA_TOKEN` tylko wewnątrz CT 108 (przeglądarka agentów, `ha-admin`; przejściowo wpuszcza host bez własnego tokenu) | wpuszcza do bramki (tylko odczyt), każdy tylko z adresu swojego hosta; log `dostep.log` pole `agent` | Ty · `openssl rand -hex 32` na `pve`, wpis w CT 108 i w pliku hosta jednym poleceniem (`.ai/platform/engine/bramka/kod/README.md`, „Tokeny agentów”), restart `bramka.service` | nie | — |
| Hasła i klucze stosu Langfuse (HOM-519) | CT 110 `/opt/langfuse/langfuse.env` (600, uid 1000): bazy, MinIO, Redis, `SALT`, `ENCRYPTION_KEY`, `NEXTAUTH_SECRET`, hasło konta `wlasciciel@homelab.local` | dostęp do śladów agentów i ich baz | `utworz-ct.sh` losuje raz · nowa wartość = nowy CT (bazy mają stare hasła); hasło konta zmień w UI | tak: hasło konta (resztę odtwarza `vzdump`) | — |
| Klucz CT 103 do Langfuse (HOM-519) | CT 103 `~/.config/homelab/langfuse-ct103` (600; `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`) | zapis śladów do projektu „Agenci” | Ty · Langfuse → Settings → API Keys, nowy klucz, plik przez `read -rs`; stary usuń | nie | — |
| Klucz przebiegów Orca do Langfuse (HOM-976) | CT 103 `~/.config/homelab/langfuse-orca` (600; `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`) | zapis śladów przebiegów Orca (CT 104) do projektu „Agenci” | Ty · Langfuse → Settings → API Keys, nowy klucz, plik przez `read -rs`; stary usuń | nie | — |
| Klucz laptopa do Langfuse (HOM-976) | laptop, Windows `%USERPROFILE%\.config\homelab\langfuse-laptop` (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`) | zapis śladów sesji Claude Code z Windows do projektu „Agenci” | Ty · Langfuse → Settings → API Keys, nowy klucz, plik przez `Read-Host -AsSecureString`; stary usuń | nie | — |
| Klucz WSL do Langfuse (HOM-976) | laptop, WSL Debian `~/.config/homelab/langfuse-wsl` (600; `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`) | zapis śladów sesji Claude Code z WSL do projektu „Agenci” | Ty · Langfuse → Settings → API Keys, nowy klucz, plik przez `read -rs`; stary usuń | nie | — |
| Klucz usług CT 101 do Langfuse (HOM-520) | CT 103 `~/.config/homelab/langfuse-ct101` (600; `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`) | zapis śladów wywołań `claude -p` usług CT 101 do projektu „Agenci” | Ty · Langfuse → Settings → API Keys, nowy klucz, plik przez `read -rs`; stary usuń | nie | — |
| Klucz sesji CT 104 do Langfuse (HOM-1433) | CT 103 `~/.config/homelab/langfuse-ct104` (600; `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`) | zapis śladów sesji Claude Code z CT 104 do projektu „Agenci” | Ty · Langfuse → Settings → API Keys, nowy klucz, plik przez `read -rs`; stary usuń | nie | — |
| Klucz ssh CT 103 → CT 104 dla Langfuse (HOM-1433) | CT 103 `~/.ssh/id_ed25519_langfuse_ct104` (600); publiczny w CT 104 `/home/dev/.ssh/authorized_keys` z `command=` (tylko kopia root `/usr/local/lib/langfuse-czytnik/langfuse-czytnik`), `from="192.168.51.15"`, `restrict` | odczyt nowych linii transkrypcji CT 104 i decyzji bramki Jev | agent w CT 103 · `ssh-keygen -t ed25519 -N ''`, nowy wpis w `authorized_keys` robi właściciel, stary usuń | nie | — |
| Token HA dla Speech-to-Phrase (HOM-259) | CT 101 `/opt/glos/.env` (`HA_TOKEN`) | asystent głosowy pobiera nazwy obszarów i encji udostępnionych dla Assist; token długoterminowy „speech-to-phrase (CT 101)” z profilu administratora (Speech-to-Phrase czyta listę udostępnionych encji, a HA daje ją tylko administratorowi). Obraz przyjmuje token tylko w wierszu poleceń (`--hass-token`), więc widać go też w `docker inspect` i liście procesów CT 101; dostęp do nich ma ta sama grupa `docker`, która czyta `.env`. Sprawdzone w HOM-593: tokenu bez administratora nie da się użyć (HA wpuszcza do `homeassistant/expose_entity/list`, `conversation/sentences/list`, `automation/config` i `script/config` tylko administratora, a bez listy encji trening się przerywa). Decyzja o ryzyku ([HOM-619](https://linear.app/pawel-linkshell-homelab/issue/HOM-619), właściciel 21.12.2026): ryzyko przyjęte, token administratora zostaje w CT 101 | Ty · nowy token w HA (Profil → Bezpieczeństwo), wpis w sejfie; agent: `sekret pobierz … --host docker --zmienna HA_TOKEN`, `docker compose up -d speech-to-phrase` | tak (`Agenci`) | `Home Assistant — speech-to-phrase` |
| Lokalne reguły finansów | CT 103 `~/.config/homelab/finanse.json` | dane osobowe, nie sekret dostępu | agent · nie wymienia się | nie (kopia w `vzdump` CT 103) | — |
| Klucze smart home do inwentarza (HOM-267) | CT 103 `~/.config/homelab/smart-home/hue-key`, `~/.config/homelab/smart-home/hue.pin`, `~/.config/homelab/smart-home/hue-ip`, `~/.config/homelab/smart-home/dirigera-token`, `~/.config/homelab/smart-home/dirigera.pin`, `~/.config/homelab/smart-home/dirigera-ip`, `~/.config/homelab/smart-home/lg-pat`, `~/.config/homelab/smart-home/electrolux-api-key`, `~/.config/homelab/smart-home/electrolux-refresh-token`, `~/.config/homelab/smart-home/aqara-app-id`, `~/.config/homelab/smart-home/aqara-key-id`, `~/.config/homelab/smart-home/aqara-app-key`, `~/.config/homelab/smart-home/aqara-refresh-token`, `~/.config/homelab/smart-home/tuya-api-key`, `~/.config/homelab/smart-home/tuya-api-secret`, `~/.config/homelab/smart-home/roomba-<nazwa>-blid`, `~/.config/homelab/smart-home/roomba-<nazwa>-haslo`, `~/.config/homelab/smart-home/withings-client-id`, `~/.config/homelab/smart-home/withings-client-secret`, `~/.config/homelab/smart-home/withings-refresh`, `~/.config/homelab/smart-home/garmin-tokeny/` | odczyt list urządzeń, scen i automatyzacji ([inwentarz](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/homeassistant/kod/README.md#smart-home-inwentarz)); token LG tylko do odczytu; Withings tylko zakres `user.info` (bez pomiarów), osobna aplikacja `homelab-inwentarz` (adres zwrotny `localhost:8765`), nie `homelab-zdrowie` z CT 101; pliki `withings-*` i `garmin-tokeny/` jeszcze nie istnieją (sprawdzone 25.11.2026, HOM-596); Garmin: same tokeny, hasło nie jest zapisywane; `roomba-<nazwa>-ip` i `roomba-<nazwa>-opis` to adres i model, nie sekrety; `*.pin` i `*-ip` to skrót certyfikatu i adres huba, nie sekrety | Ty · parowanie przyciskiem na hubie (Hue, IKEA) albo nowy klucz w portalu dewelopera, wpis w sejfie; agent: `sekret pobierz` (klucze z parowania hubów zapisuje skrypt inwentarza); refresh tokeny Electroluxa, Aqary i Withingsa odnawia skrypt; hasło Roomby robot podaje po przytrzymaniu HOME (`roomba-paruj`) | tak (`Agenci`, klucze z portali) | `Smart home — <plik>`, np. `Smart home — lg-pat` |
| GitHub — token agenta (zapis) | CT 103 `~/.config/gh/hosts.yml` | fine-grained PAT, tylko repo `homelab`, bez Workflows; sesje, `pr-powiadomienia`, `pr-review`, renowacja, nadzorca, `automerge` (osobny token scalania odrzucony w HOM-626); po [HOM-588](../../../standards/secrets/README.md#podział-tokenu-github-w-ct-103): Contents i Pull requests zapis, Commit statuses zapis, Actions odczyt | Ty · nowy fine-grained PAT przed datą wygaśnięcia (dziś 4.02.2027), `gh auth login --with-token` z `read -rs` | tak (data wygaśnięcia) | `Token GitHub — agent CT 103` |
| GitHub — token odczytu CT 103 (HOM-626) | CT 103 `~/.config/homelab/github-odczyt.env` (`GH_TOKEN`) | fine-grained PAT, tylko repo `homelab`, `Pull requests: Read`; `task-cost`, `ct103-zadanie@macierz-stan` i `ct103-zadanie@linear`, które nie widzą `~/.config/gh` (`InaccessiblePaths=`) | Ty · nowy token w GitHubie, zapis w CT 103 przez `read -rs` (dostęp agenta, nie w `Agenci`) | tak (data wygaśnięcia) | `Token GitHub — odczyt CT 103` |
| GitHub — token etykiet CT 103 (HOM-1960) | CT 103 `~/.config/homelab/github-etykiety.env` (`GH_TOKEN`) | fine-grained PAT, tylko repo `homelab`, `Pull requests: Read and write`, bez `Contents`; tylko `ct103-zadanie@higiena`, które nie widzi `~/.config/gh` (`InaccessiblePaths=`) | Ty · nowy token w GitHubie, zapis w CT 103 przez `read -rs` (dostęp agenta, nie w `Agenci`) | tak (data wygaśnięcia) | `Token GitHub — etykiety CT 103` |
| GitHub — token CT 104 | CT 104 `~dev/.config/gh/hosts.yml` (`dev`) | fine-grained PAT `ct104-orca`, tylko repo `homelab`: Contents, Pull requests i Commit statuses (zapis; statusy od HOM-660 dla `pr-review` z CT 104), Actions i Metadata (odczyt), bez Workflows; odczytu „check runs” token fine-grained nie dostaje (GitHub zawsze zwraca 403), CI czyta się przez `gh run list` ([Lenovo PVE](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md)) | Ty · nowy fine-grained PAT przed datą wygaśnięcia, `gh auth login` jako `dev` w CT 104 | tak (data wygaśnięcia) | `Token GitHub — Orca CT 104` |
| Subskrypcja Claude (sesje agentów; od 3 grudnia 2026 r. znów konto Max 5x, [HOM-849](https://linear.app/pawel-linkshell-homelab/issue/HOM-849)) | CT 103 `~claude/.claude/.credentials.json`, CT 104 `~dev/.claude/.credentials.json` | logowanie Claude Code; bramka Jev blokuje agentom `.claude` i każdy `.credentials.json` | Ty · `claude auth login` na koncie Max (zmiana konta: to samo polecenie, logowanie drugim kontem); w terminalu Orca: `env -u CLAUDE_CONFIG_DIR -u ORCA_CLAUDE_INJECTED_CONFIG_DIR claude auth login` | — | — |
| Profile kont Claude w Orca (HOM-798) | laptop (WSL), CT 103 i CT 104 `~/.orca/claude-profiles/<id>/home/.credentials.json` | logowanie konta zarządzanego w Orca (Pro, dziś niewybrane); `system` = konto z `~/.claude` (dziś Max) | Ty · dodanie konta w Orca, wybór: `orca account select --agent claude --account <id>`; bramka Jev blokuje cały `~/.orca/claude-profiles` poza `<id>/home/projects/` (pamięć agenta) | — | — |
| Logowanie Codex (kroki Codex w przebiegach Orca, [HOM-660](https://linear.app/pawel-linkshell-homelab/issue/HOM-660)) | CT 104 `~dev/.codex/auth.json` (`dev`) | konto ChatGPT właściciela: wywołania modelu Codex; bramka Jev blokuje agentom `~/.codex`; sesjom z laptopa (`ssh ct104-orca`) hook `.claude/hooks/ct104-codex.py` ([HOM-1125](https://linear.app/pawel-linkshell-homelab/issue/HOM-1125)) | Ty · `codex login` jako `dev` w CT 104; odebranie: wylogowanie urządzenia w ustawieniach konta ChatGPT | — | — |
| Token demona Orca (HOM-655) | CT 104 `~dev/.orca/daemon/daemon-v62.token` (`dev`) | dostęp do lokalnego gniazda demona terminali Orca (tylko w CT 104); bramka Jev blokuje `~/.orca/daemon` | Orca · tworzy go sam przy starcie demona | nie | — |
| Klucz SSH Orca z laptopa (HOM-655) | laptop właściciela `~/.ssh/id_ed25519` (Host `ct104-orca` w `~/.ssh/config`); klucz publiczny w CT 104 `~dev/.ssh/authorized_keys` | logowanie jako `dev` do CT 104: serwer Orca i terminale agentów | Ty · nowy klucz na laptopie, zamiana klucza publicznego w CT 104 | nie | — |
| Klucz SSH Orca z laptopa do CT 103 (HOM-768) | laptop właściciela, Windows `~/.ssh/id_ed25519` (ten sam plik co dla CT 104; Host `ct103-orca` w `~/.ssh/config`); klucz publiczny `pawel@LAPTOP-2V7F9JBU` w CT 103 `~claude/.ssh/authorized_keys`, `from="192.168.51.28"` (decyzja właściciela 13.12, wpisuje właściciel, [HOM-1528](https://linear.app/pawel-linkshell-homelab/issue/HOM-1528)) | logowanie jako `claude` do CT 103: serwer Orca i terminale agentów | Ty · nowy klucz na laptopie, zamiana klucza publicznego w CT 103 i CT 104 | nie | — |
| Klucz wdrożeniowy `pve-op` | `pve:/etc/pve-op/deploy_key` | tylko odczyt repo z GitHuba | Ty · nowy klucz, klucz publiczny w Deploy keys repo | — | — |
| Klucze SSH agenta | CT 103 `~/.ssh/` | `ssh docker`, `pve-op` i pasy; osobny plik na drogę, opis i plan podziału w [klucze SSH agenta](../../../../infra/compute/claude/kod/README.md#klucze-ssh-agenta-ct-103-osobny-klucz-na-drogę); `id_ed25519_ct101_op` (`claude@ct103-ct101-op`, alias `docker-op`) daje w CT 101 tylko zamkniętą listę [`ct101-op`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/docker/kod) dla timerów (HOM-625) | agent · nowy klucz, klucz publiczny na hostach | — | — |
| Klucz sejfu agenta CT 103 (HOM-134) | CT 103 `~/.config/homelab/sejf-agent/client_id`, `~/.config/homelab/sejf-agent/client_secret`, `~/.config/homelab/sejf-agent/haslo` | konto `agent-ct103@sejf.home.arpa`: klucz API i hasło główne; tylko podgląd kolekcji `Agenci` ([sejf dla agentów](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-agenci)) | Ty · Zmień klucz API na koncie agenta, zapis przez `read -rs` | tak | `Vaultwarden — agent CT 103` (kolekcja `Infrastruktura`) |
| Klucz sejfu agenta CT 104 (HOM-134) | CT 104 `/home/dev/.config/homelab/sejf-agent/client_id`, `/home/dev/.config/homelab/sejf-agent/client_secret`, `/home/dev/.config/homelab/sejf-agent/haslo` | konto `agent-ct104@sejf.home.arpa`, jak wyżej | Ty · jak wyżej | tak | `Vaultwarden — agent CT 104` (kolekcja `Infrastruktura`) |
| Klucz tunelu do sejfu z CT 104 | CT 104 `/home/dev/.ssh/id_ed25519_sejf` | tylko przekierowanie na `127.0.0.1:8222` w CT 109 | `.ai/platform/services/vaultwarden/kod/tunel-ct104` · nowy klucz tym skryptem | — | — |
| Kopia Immicha do PBS | `pve:/etc/proxmox-backup/immich-backup.env` | repozytorium i hasło PBS | Ty · nowe hasło konta PBS, wpis w pliku | tak | `PBS — konto kopii Immicha` |
| Kopia iPhone'a do PBS (HOM-120) | `pbs:/etc/proxmox-backup/iphone-kopia.env` | token `iphone-kopia@pbs!asus`, `DatastorePowerUser` na `wd12` | Ty · `proxmox-backup-manager user generate-token`, wpis w pliku przez `read -rs` | tak | `PBS — token kopii iPhone'a` |
| Hasło kopii iPhone'a (HOM-120) | tylko sejf; iOS szyfruje nim kopię w CT 201 | odczyt całej kopii telefonu | Ty · zmiana tylko na telefonie (wymaga resetu ustawień) | tak (bez niego kopia jest bezużyteczna) | `iPhone — hasło kopii` |
| Webhook HA kopii iPhone'a (HOM-120) | CT 201 `/etc/iphone-kopia/ha.webhook` | zapis czasu ostatniej kopii w HA, tylko z LAN | Ty · nowy losowy ciąg w automatyzacji HA i w pliku | nie | — |

Wiersz dla każdego nowego sekretu dopisuje się w tym samym PR co zmianę, która go wprowadza.

#### Konto Claude: Pro i Max

Od 3 grudnia 2026 r. cały Claude działa na koncie właściciela w planie Max 5x ([HOM-849](https://linear.app/pawel-linkshell-homelab/issue/HOM-849)): laptop (Windows i WSL), sesje CT 103, Orca w CT 104 i usługi `claude -p` w CT 101. Od 1 do 3 grudnia całość poza Windows działała na drugim koncie w planie Pro ([HOM-798](https://linear.app/pawel-linkshell-homelab/issue/HOM-798)); to konto zostaje, żeby można było się przełączyć.

Konto ustawia się w trzech warstwach i każdą trzeba zmienić osobno:

| Warstwa | Gdzie | Na Max | Na Pro |
|---|---|---|---|
| Logowanie `~/.claude` | laptop WSL, CT 103 (`claude`), CT 104 (`dev`) | Ty · `claude auth login` kontem Max | Ty · `claude auth login` kontem Pro |
| Konto wybrane w Orca | na każdym hoście osobno | `orca account select --agent claude --account system` | to samo po zalogowaniu `~/.claude` na Pro albo `--account <id>` konta zarządzanego |
| Tokeny usług CT 101 (Paperless terminy, odsiew, `pytania`) | trzy wpisy `Token Claude — …` w sejfie; pliki z tabeli wyżej i ich kopie `.max` zapisuje zadanie `tokeny-claude` | Ty · `claude setup-token` kontem Max dla każdej usługi, wartość do Hasła jej wpisu | to samo kontem Pro |

Kolejność: najpierw `claude auth login` (w przeglądarce zalogowanej na właściwe konto claude.ai), potem wybór w Orca. Sam wybór `system` nic nie zmienia, dopóki `~/.claude` jest na starym koncie. W terminalu Orca logowanie wymaga `env -u CLAUDE_CONFIG_DIR -u ORCA_CLAUDE_INJECTED_CONFIG_DIR`, inaczej trafia do profilu Orca. Polecenie `orca account` nie przyjmuje `--environment`; przez SSH uruchom `~/.orca/cli/bin/orca` na danym hoście.

Sprawdzenie: `claude auth status` (pole `planTier`) na każdym hoście, `orca account list --agent claude` i [panel `merge-guard`](http://192.168.51.15:8090) (plan w CT 103). Długo działające sesje, w tym `claude-rc.service` w CT 103, zrestartuj po zmianie.

Tokeny usług CT 101 przenosi zadanie `tokeny-claude` w CT 103 (co 30 min, :14 i :44, [HOM-1964](https://linear.app/pawel-linkshell-homelab/issue/HOM-1964)), źródłem jest sejf:

- Gdy wartość w sejfie różni się od `claude` albo `claude.max`, zadanie najpierw próbuje jej jednym `claude -p` w kontenerze usługi. Dopiero po udanej próbie zapisuje oba pliki (`0600`, uid 1000), restartuje usługę i powtarza próbę z pliku. Zły token z sejfu nie zastępuje działającego.
- Raz na dobę sprawdza token każdej usługi. Wyczerpany limit subskrypcji nie liczy się jako martwy token.
- Nieudany krok powtarza najwyżej 3 razy na dobę dla tej samej wartości (także zapis z restartem). Zmiana wpisu w sejfie albo następny dzień zaczyna liczenie od nowa.
- Problem przychodzi na iPhone'a z nazwą usługi i wpisu; ten sam powtarza się raz na dobę. Wartości tokenu nie ma w dzienniku ani w powiadomieniu.

Listę usług skrypt czyta z ofert modułów powiązanych z potrzebą `claude-tokens` ([`.ai/domains/wiring.yaml`](../../../../domains/wiring.yaml)): `format` to nazwa wpisu w sejfie, `path` folder z tokenem, a nazwa oferty to kontener. Nowa usługa to oferta, powiązanie, `python3 .ai/platform/engine/okf/kod/module_contracts.py --write` i wiersz w `test_tokeny_claude.py`; tego testu nie da się ominąć, bo lista decyduje, dokąd trafia token.

Wynik: `journalctl -u ct103-zadanie@tokeny-claude -n 20` w CT 103.

Skrypt `/root/claude-konto.sh pro|max` na pve należy do właściciela, nie ma go w repo, agent go nie uruchamia. Zmienia tylko pliki w CT 101, więc zadanie w ciągu 30 min przywraca wartość z sejfu. Konto usług zmieniaj we wpisach w sejfie.

Łącznik Linear w claude.ai jest przypisany do konta: sesja widzi Linear tylko wtedy, gdy łącznik jest podłączony na jej koncie.

### Co dalej

| Zadanie | Co da |
|---|---|
| [HOM-227](https://linear.app/pawel-linkshell-homelab/issue/HOM-227) | Kopia sejfu i zestaw awaryjny: co, gdy padnie Lenovo albo zapomnisz hasła |
| [HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134) | Konta agentów z dostępem tylko do kolekcji `Agenci` ([sejf dla agentów](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-agenci)) |
| [HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228) | Agent sam pobiera i zapisuje sekrety — zamiast poleceń `read -rs` dodajesz wpis w sejfie |
| [Jedno logowanie](https://linear.app/pawel-linkshell-homelab/project/jedno-logowanie-i-podglad-dla-agentow-1739b0c2d223) | Mniej haseł do usług: logowanie passkeyem raz na urządzeniu |
