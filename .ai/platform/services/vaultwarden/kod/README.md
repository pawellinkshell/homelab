# Vaultwarden: sejf

Vaultwarden w CT 109 `krytyczne` to jedyny sejf domu (sidecar Tailscale, w CT 109 także `127.0.0.1:8222` dla tunelu agentów). Tu leżą: [`docker-compose.yml`](docker-compose.yml), skrypt [`sejf-dostep`](sejf-dostep) (test: `python3 .ai/platform/services/vaultwarden/kod/test_sejf_dostep.py`), [`tunel-ct104`](tunel-ct104) i skrypt nocnej kopii bazy [`vaultwarden-db-backup`](vaultwarden-db-backup) ([opis](#kopia)). [`manifest.json`](manifest.json) instaluje na `pve` tylko ten ostatni skrypt; stos wdraża właściciel ręcznie.

Rozdziały:

- [Sejf dla agentów: konto agenta i kolekcja „Agenci”](#sejf-agenci)
- [Sejf: kopia i dostęp awaryjny](#sejf-awaryjnie)

<a id="sejf-agenci"></a>

## Sejf dla agentów: konto agenta i kolekcja „Agenci”

> **Stan:** 14 listopada 2026 r. Zadania: [HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134) (konta agentów), [HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228) (skrypt `scripts/agent/sekret`, który przenosi sekret z sejfu na host i zapisuje wygenerowane hasła w sejfie).

Agent dostaje sekrety usług (tokeny API, klucze) z sejfu, a nie z poleceń `read -rs`. Ty dodajesz wpis w aplikacji Bitwarden do kolekcji `Agenci`; agent go odczytuje. Reszty sejfu agent nie widzi.

### Jak to działa

| Element | Ustawienie |
|---|---|
| Konta agentów | Osobne konto Vaultwardena na każdy kontener: `agent-ct103@sejf.home.arpa` (CT 103) i `agent-ct104@sejf.home.arpa` (CT 104). Adresy są umowne, poczta nie jest potrzebna |
| Organizacja i kolekcje | Organizacja `Homelab`, rola **Użytkownik**. Kolekcja `Agenci` z uprawnieniem **Zobacz elementy** (bez edycji, hasła widoczne): stąd agent pobiera to, co dodałeś. Kolekcja `Agenci — wygenerowane` z uprawnieniem **Edytuj elementy** (bez zarządzania): tu agent zapisuje hasła i klucze, które sam wygenerował ([HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228)) |
| Czego agent nie widzi | Twojego prywatnego sejfu i pozostałych kolekcji `Homelab` (Infrastruktura, Usługi — konta, Tokeny i klucze API) |
| Klucz agenta | W kontenerze agenta katalog `~/.config/homelab/sejf-agent/` (prawa `700`): `client_id`, `client_secret` (klucz API konta) i `haslo` (hasło główne konta agenta, potrzebne do odszyfrowania). Pliki `600` |
| Droga do sejfu | Sejf nadal nie ma portu w LAN. W CT 109 `krytyczne` (od HOM-370, wcześniej CT 101) słucha tylko na `127.0.0.1:8222`; agent dochodzi tam tunelem SSH: z CT 103 przez `ssh krytyczne`, z CT 104 osobnym kluczem, który pozwala wyłącznie na ten jeden tunel (`.ai/platform/services/vaultwarden/kod/tunel-ct104`) |
| Bramki | Twarde reguły bramki CT 104 i pasa 2 zatrzymują `bw`, katalog `sejf-agent`, dane `Bitwarden CLI`, zmienne `BW_SESSION`/`BW_CLIENTSECRET` i dane sejfu (`vw-data`). W CT 103 ustawienia zarządzane Claude Code zabraniają `bw` i odczytu klucza narzędziem Read (to dodatkowe utrudnienie, nie bramka: `cat` z powłoki nie jest tam blokowany, obowiązują zasady z `CLAUDE.md`). Agent używa sejfu tylko przez `scripts/agent/sekret` ([HOM-228](https://linear.app/pawel-linkshell-homelab/issue/HOM-228)), który zapisuje wartość do pliku i nigdy jej nie wypisuje. Bramka CT 104 zatrzymuje też ten skrypt z celem `-`, `/dev/…`, `/proc/…` i kod wczytujący go jako moduł (`python3 -c`, `python3 -`) |
| Skrypt | `scripts/agent/sekret`: własny, mały klient Bitwardena w Pythonie (bez `bw`). Loguje się kluczem API, hasłem głównym odszyfrowuje tylko potrzebne wpisy i zapisuje wartość do pliku z prawami `600` (lokalnie albo przez SSH, np. w CT 101). Obsługuje tylko KDF **PBKDF2-SHA256** (domyślny przy rejestracji): nie zmieniaj kont agentów na Argon2id |
| Sprawdzenie | `.ai/platform/services/vaultwarden/kod/sejf-dostep --tunel krytyczne` (CT 103) albo `--tunel sejf-tunel` (CT 104; postać `--url` działa tylko w CT 103, bo bramka CT 104 zatrzymuje adres sejfu w poleceniu): loguje się kluczem API i liczy, co konto widzi. Nie wypisuje żadnej wartości |
| Kafelek i kopia | Bez zmian: Vaultwarden ma już kafelek, a konta agentów są w tej samej bazie, więc w nocnej kopii ([sejf: kopia i dostęp awaryjny](#sejf-awaryjnie)) |

Klucz API omija dwuetapowe logowanie, dlatego konto agenta ma tylko prawo podglądu jednej kolekcji. Hasło główne konta agenta nie otwiera Twojego sejfu: odszyfrowuje tylko to, co jest w `Agenci`.

### Założenie kont agentów (jednorazowo)

Robisz to w panelu sejfu ([https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net)), zalogowany jako właściciel organizacji `Homelab`. Powtórz kroki 2–8 dla każdego konta: `agent-ct103@sejf.home.arpa` i `agent-ct104@sejf.home.arpa`.

#### 1. Kolekcje (najpierw)

Otwórz **Admin Console** (przełącznik produktów w lewym górnym rogu) → organizacja `Homelab` → **Kolekcje** → **+ Dodaj** → **Kolekcja**. Utwórz dwie kolekcje: `Agenci` i `Infrastruktura`. Bez nich nie da się ustawić dostępu w kroku 3 ani zapisać wpisu w kroku 5.

#### 2. Hasło konta agenta (przed utworzeniem konta)

Hasło główne konta agenta zapisz w sejfie, zanim założysz konto: po rejestracji nie da się go odczytać ani odzyskać.

1. W swoim sejfie dodaj wpis typu **Logowanie** o nazwie z [rejestru](../../../../../docs/sekrety.md#rejestr-sekretow): `Vaultwarden — agent CT 103` (albo `... CT 104`).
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

### Jak agent używa sejfu (`scripts/agent/sekret`)

| Polecenie | Co robi |
|---|---|
| `scripts/agent/sekret lista` | Nazwy wpisów, które agent widzi, z nazwą kolekcji. Bez wartości |
| `scripts/agent/sekret pobierz '<wpis>' <plik>` | Zapisuje wartość z wpisu do pliku z prawami `600`. Domyślnie pole **Hasło** (gdy puste: notatka); `--pole notatka`, `--pole uzytkownik`, `--pole 'pole:<nazwa>'` dla pola własnego |
| `… --host docker` | Plik w CT 101 (wartość idzie przez SSH na wejście, nie w poleceniu) |
| `… --zmienna NAZWA` | Zamiast całego pliku ustawia jedną linię `NAZWA=wartość` w pliku `.env` (prawa pliku bez zmian) |
| `scripts/agent/sekret utworz '<wpis>' <plik>` | Generuje losowe hasło (`--rodzaj` `haslo`, `hex` albo `base64`; `--dlugosc 32`), zapisuje je jako nowy wpis w `Agenci — wygenerowane`, potem do pliku jak `pobierz` |

Istniejącego pliku ani zmiennej skrypt nie nadpisuje bez `--nadpisz`. W CT 104 dodaj `--tunel sejf-tunel`; bramka CT 104 i tak nie pozwala zapisywać do `~/.config/homelab` ani `.env`, więc sekrety na hosty przenosi sesja w CT 103.

### Jak dodać sekret dla agenta

1. W aplikacji Bitwarden (albo na [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net)) utwórz wpis w organizacji `Homelab`. Nazwa według rejestru: `<Usługa> — <konto lub rola>`, np. `Token Last.fm — Navidrome`.
2. W polu **Kolekcje** zaznacz `Agenci` (wpis może być jednocześnie w innej kolekcji, np. `Tokeny i klucze API`).
3. Wartość wpisz w polu **Hasło** albo w polu własnym typu **Ukryte**; nazwę pola podaje agent w prośbie.
4. Napisz agentowi nazwę wpisu (albo odhacz prośbę w Linear). Agent sam przeniesie wartość na host (`scripts/agent/sekret pobierz`) i uzupełni wiersz w [rejestrze sekretów](../../../../../docs/sekrety.md#rejestr-sekretow).

Do `Agenci` nie wkładaj niczego, co jest tylko dla Ciebie: wszystko z tej kolekcji może trafić na host agenta.

### Co zostaje poza sejfem agentów

Decyzja HOM-134: w `Agenci` są tylko sekrety, które agent ma położyć na hoście dla usługi. Nigdy nie trafia tam nic, co poszerza dostęp samego agenta albo odpowiada Twojemu logowaniu:

| Sekret | Gdzie zostaje | Dlaczego nie w `Agenci` |
|---|---|---|
| Hasło `claude-gate` (przełącznik dostępu agenta) | Twój sejf, kolekcja `Infrastruktura` | Agent z tym hasłem sam włączyłby sobie dostęp do hostów |
| Klucze SSH (agenta, `pve-op`, tunel CT 104) | Tylko na hoście, który ich używa | Klucz powstaje na miejscu i nie wychodzi z kontenera; nowy klucz zamiast kopii |
| Tokeny PVE i PBS (agenta, Homepage, bramki podglądu) | Plik na hoście; tokeny Homepage także w `Tokeny i klucze API` | Agent nie powinien móc wybrać sobie mocniejszego tokenu; nowy token tworzysz Ty |
| Klucz API i hasło konta agenta | Pliki `sejf-agent` na hoście agenta; kopia w Twoim sejfie, kolekcja `Infrastruktura` | Klucz do sejfu nie może leżeć w sejfie, który otwiera |
| Token administratora HA bramki (`HA_ADMIN_TOKEN`) | Tylko plik w CT 108, bez kopii w sejfie: po utracie nowy token w HA ([rejestr](../../../../../docs/sekrety.md#rejestr-sekretow), HOM-593) | Agent z tym tokenem ominąłby listę dozwolonych operacji `ha-admin` |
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

1. Po merge'u PR właściciela: w CT 101 `docker-compose.yml` sejfu dostaje port `127.0.0.1:8222` (ręczne wdrożenie z kopią `.bak-pr<n>`, jak każda zmiana sejfu, [aktualizacje](../../../../../docs/aktualizacje.md)); ustawienia zarządzane CT 103 i bramki według ich instrukcji.
2. Właściciel: kolekcje, zaproszenie kont agentów, rejestracja, potwierdzenie członków, klucze API do plików ([Założenie kont agentów](#założenie-kont-agentów-jednorazowo)).
3. CT 104: `.ai/platform/services/vaultwarden/kod/tunel-ct104` na `pve` jako root (klucz tunelu, wpis z ograniczeniem w CT 109, test `/alive`).
4. Sprawdzenie: `.ai/platform/services/vaultwarden/kod/sejf-dostep --tunel krytyczne` w CT 103 kończy się „OK: dostęp agenta zgodny z projektem”.

<a id="sejf-awaryjnie"></a>

## Sejf: kopia i dostęp awaryjny

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-227](https://linear.app/pawel-linkshell-homelab/issue/HOM-227). Jak urządzić sejf i co w nim trzymać: [Sekrety i sejf Bitwarden](../../../../../docs/sekrety.md).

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

Odtwórz CT 109 z najnowszego `vzdump` w PBS (`wd12` na ASUS-ie). Jeśli w kopii jest `vw-data/kopie/`, a Vaultwarden po starcie zgłasza błąd bazy, podmień bazę jak wyżej. Vaultwarden dołącza do sieci Dockera `sejf-zdrowie`, którą tworzy stos `homepage`: najpierw `docker compose up -d` w `/opt/homepage`, potem w `/opt/vaultwarden` ([HOM-370](https://linear.app/pawel-linkshell-homelab/issue/HOM-370)).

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
