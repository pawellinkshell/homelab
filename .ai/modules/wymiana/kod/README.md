# Wymiana plików ze znajomymi

Osobna instancja [FileBrowser Quantum](https://github.com/gtsteffaniak/filebrowser) do wysyłania plików znajomym (i odbierania od nich) przez zwykły link w przeglądarce ([HOM-257](https://linear.app/pawel-linkshell-homelab/issue/HOM-257), badanie i uzasadnienie: [Udostępnianie plików znajomym](#udostepnianie-plikow)). Wystawiona do internetu przez **Tailscale Funnel**, bez otwierania portów na routerze. Zgoda właściciela (14.11.2026): Funnel tylko dla tej instancji, nigdy dla FileBrowsera z mediami (`.ai/modules/filebrowser/kod`).

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/wymiana` |
| Adres publiczny | `https://wymiana.tail5ef6d5.ts.net` (Funnel; działa po zalogowaniu węzła i zgodzie na Funnel w ACL tailnetu) |
| W CT 101 | `http://127.0.0.1:8140` (tylko lokalnie, do testów; brak portu w LAN) |
| Pliki | `/mnt/crucial/wymiana` → `/srv`, źródło `wymiana`; **nic więcej nie jest zamontowane** |
| Konfiguracja i baza | `/opt/wymiana/data/config.yaml` (z repo: [`data/config.yaml`](data/config.yaml)), `/opt/wymiana/data/database.sqlite` |
| Cache (podglądy) | `/mnt/crucial/cache/wymiana` |
| Kontenery | `pliki` (uid 1000, bez uprawnień), `sprzatanie` (bez sieci), `tailscale` (węzeł `wymiana`) |
| Hasło konta `admin` | `/opt/wymiana/admin-password` (600) i w bazie; nie w repo. Rejestracja wyłączona |
| Sekrety | `/opt/wymiana/.env` (600): `TS_AUTHKEY`; wzór w [`.env.example`](.env.example) |

## Jak wysłać plik znajomemu

1. Otwórz `https://wymiana.tail5ef6d5.ts.net` (z dowolnego miejsca, bez Tailscale), zaloguj się jako `admin`.
2. Wgraj plik (przycisk **Upload** albo przeciągnij). Na kilka plików najlepiej osobny folder.
3. Prawy klik na pliku lub folderze → **Share**. Ustaw:
   - **termin ważności** (np. 7 dni),
   - **hasło**,
   - opcjonalnie **limit pobrań**,
   - przy folderze, jeśli znajomy ma coś odesłać: zezwól na tworzenie plików (**allow create**).
4. Wyślij znajomemu link, a hasło **innym kanałem** (np. link mailem, hasło SMS-em).

Znajomy otwiera link w Safari lub dowolnej przeglądarce, wpisuje hasło i pobiera plik. Konto ani aplikacja nie są potrzebne. Po terminie link zwraca „nie znaleziono”.

Pliki w `/mnt/crucial/wymiana` starsze niż **30 dni** kasuje kontener `sprzatanie` (raz na dobę, liczy się czas zapisu na serwerze); pusty folder znika po 30 dniach bez zmian, więc folder czekający na pliki od znajomego zostaje przez cały czas ważności linku. Wrażliwe pliki pakuj do archiwum z hasłem: każdy, kto ma link i hasło, pobierze plik.

## Bezpieczeństwo

- Panel logowania jest publiczny w internecie; adres `*.ts.net` jest widoczny w publicznych logach certyfikatów. Ochrona: silne hasło admina (min. 16 znaków), brak rejestracji, sesja wygasa po 4 h, wbudowany limit zapytań.
- Instancja widzi tylko `/mnt/crucial/wymiana`; link udostępniania obejmuje tylko wskazany plik lub folder (próby `../` są odrzucane, test niżej).
- Kontener aplikacji działa jako uid 1000, bez uprawnień (`cap_drop: ALL`, `no-new-privileges`), bez portu w LAN.
- Funnel włącza tylko plik [`ts-config/serve.json`](ts-config/serve.json) (`AllowFunnel`) tej instancji. Zmiana tego pliku = zmiana tego, co jest publiczne: tylko przez PR scalany przez właściciela.

## Tailscale i Funnel (właściciel)

Raz, przy pierwszym uruchomieniu (prośba „Dla właściciela” w HOM-257):

1. Zgoda na Funnel tylko dla tego węzła: [Access controls](https://login.tailscale.com/admin/acls/file) → w polityce tailnetu tag i atrybut `funnel`:

   ```json
   "tagOwners": { "tag:wymiana": ["autogroup:admin"] },
   "nodeAttrs": [ { "target": ["tag:wymiana"], "attr": ["funnel"] } ]
   ```

   (dopisz do istniejących sekcji, jeśli już są).
2. [Klucz](https://login.tailscale.com/admin/settings/keys) → **Generate auth key**: jednorazowy, z tagiem `tag:wymiana`.
3. W CT 101:

   ```bash
   cd /opt/wymiana
   read -rs -p "Klucz Tailscale: " k && sed -i "s|^TS_AUTHKEY=.*|TS_AUTHKEY=$k|" .env && unset k
   docker compose up -d
   ```

4. Węzeł z tagiem nie wygasa (klucze węzłów z tagiem nie mają terminu).

Sprawdzenie (agent): `docker compose exec tailscale tailscale serve status` pokazuje `(Funnel on)` dla `https://wymiana.tail5ef6d5.ts.net`, a `curl -s https://wymiana.tail5ef6d5.ts.net/health` spoza tailnetu zwraca kod `200`.

## Wdrożenie od zera (agent)

1. `ssh pve-op mkdir-app 101 wymiana`.
2. `ssh docker`: `install -d -m 0775 /mnt/crucial/wymiana /mnt/crucial/cache/wymiana`; w `/opt/wymiana` katalogi `data ts-state ts-config`, pliki `docker-compose.yml`, `data/config.yaml`, `ts-config/serve.json` z `main`; `.env` (600) z pustym `TS_AUTHKEY`.
3. Konto `admin` przed pierwszym startem (żeby w logach kontenera nie zostało hasło startowe):

   ```bash
   cd /opt/wymiana
   umask 077; openssl rand -base64 24 | tr -d '/+=' > admin-password
   docker compose run --rm --no-deps -T pliki \
     -c /data/config.yaml user set admin --admin --no-input --password="$(cat admin-password)" >/dev/null 2>&1
   docker compose up -d pliki sprzatanie
   ```

   Pierwsze logowanie wymaga zmiany hasła: agent zmienia je przez API (`POST /api/auth/password/change-required?username=admin`, nagłówek `X-Password`, treść `{"password","passwordConfirm"}`) i zapisuje nowe w `admin-password`.
4. Sidecar `tailscale` startuje dopiero po kroku właściciela („Tailscale i Funnel”).

Hasło do odczytu (właściciel, root w CT 101): `cat /opt/wymiana/admin-password`; najlepiej przenieś je do sejfu.

## Kopia i aktualizacje

- Kopia: `/opt/wymiana` (konfiguracja, baza z linkami, hasło, `ts-state` = tożsamość węzła Tailscale) leży na dysku CT 101, więc jest w nocnym `vzdump`. Zawartość `/mnt/crucial/wymiana` jest tymczasowa (max 30 dni) i celowo **nie** ma kopii.
- Aktualizacje: Renovate (`deploy/*/docker-compose.yml`) proponuje nowe FileBrowser (tylko `-stable`), Alpine i Tailscale; WUD pokazuje stan na Homepage (wiersz „Wymiana plików” w kafelku „Aplikacje”). Stos jest w `[apps]` pve-op: `ssh pve-op app-deploy wymiana` instaluje `docker-compose.yml` i `ts-config/serve.json` (manifest `manifest.json`); `data/config.yaml` zostaje ręcznie (katalog danych aplikacji, pve-op go odrzuca).
- Ścieżkę bazy podaje `server.database.path` w `data/config.yaml`. Bez tego wpisu aplikacja startuje z nową, pustą bazą wewnątrz kontenera (bez konta i linków), dlatego config kopiuje się przed startem kontenera.

## Test (2026-11-14)

Stos z tego katalogu uruchomiony próbnie w CT 101 (katalog tymczasowy, osobny projekt compose, bez sidecara), przez API Quantum 2.0.2:

- link do pliku z hasłem: bez hasła i ze złym hasłem `401`, z hasłem `200` (treść pliku);
- link z terminem 1 min: po 75 s `404 share hash not found`;
- limit 2 pobrań: trzecie `403 share downloads limit reached`;
- folder z „allow create”: wgranie bez hasła `401`, z hasłem `200`, plik zapisany jako `claude` (uid 1000);
- `../poza.txt`, `/../../etc/hostname`, `database.sqlite` przez link: `400`/`404`; lista `../` pokazuje tylko folder udostępniony;
- API bez logowania: `401`; WebDAV: `404`; `shareURL` w odpowiedzi to `https://wymiana.tail5ef6d5.ts.net/public/share/…` (`http.externalUrl`);
- `sprzatanie` startuje i loguje przebieg; pliki testowe i instancja próbna usunięte.

Do sprawdzenia po zalogowaniu węzła: link w Safari na iPhonie poza domem (sieć komórkowa), wygaśnięcie, brak dostępu do mediów.

## Wdrożenie (2026-11-14)

`/opt/wymiana` założony przez `ssh pve-op mkdir-app 101 wymiana`, pliki z gałęzi PR #249 (identyczne z `main` po scaleniu), konto `admin` według „Wdrożenie od zera” (hasło startowe nie trafiło do logów, zmienione przez API, zapisane w `admin-password`). `filebrowser` zdrowy, nasłuch tylko `127.0.0.1:8140`, montowania wyłącznie `/mnt/crucial/wymiana`, `/mnt/crucial/cache/wymiana` i `./data`; `sprzatanie` działa. Sidecar `tailscale` czeka na krok właściciela („Tailscale i Funnel”).

<a id="udostepnianie-plikow"></a>

## Udostępnianie plików znajomym bez otwierania portów

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-16](https://linear.app/pawel-linkshell-homelab/issue/HOM-16). Badanie i rekomendacja; wdrożenie opisuje [`.ai/modules/wymiana/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/wymiana/kod) (instrukcja „Jak wysłać plik znajomemu”). **Decyzja właściciela (14 listopada 2026 r.): tak, Funnel tylko dla tej jednej instancji.** Wdrożenie: [HOM-257](https://linear.app/pawel-linkshell-homelab/issue/HOM-257). Opis funkcji zewnętrznych narzędzi pochodzi z ich dokumentacji i trzeba go potwierdzić w próbie (PoC) przed wdrożeniem.

### Wymagania

- Zero przekierowań portów na routerze (brak dostępu do routera, a otwarty port to ryzyko).
- Znajomy to osoba nietechniczna, często z iPhonem: najlepiej klika link i pobiera plik, bez konta i bez instalowania VPN.
- Wymiana działa w obie strony (znajomy też może przesłać plik), ale przede wszystkim: ja wysyłam, on pobiera.
- Pasuje do tego, co już jest: FileBrowser Quantum w CT 101 (tylko LAN, [`.ai/modules/filebrowser/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/filebrowser/kod)) i wzorzec Tailscale Serve ([adresacja sieci](../../../infra/nodes/network/kod/README.md)).

### Porównanie

| Opcja | Znajomy musi mieć | iPhone | Bezpieczeństwo | Ocena |
|---|---|---|---|---|
| **Tailscale node sharing** (udostępnienie węzła) | konto Tailscale i aplikację, włączoną w czasie pobierania | tak, ale wymaga aplikacji VPN | bardzo dobre (ACL, nic publicznego), ale przy kilku znajomych to ich konta i ich konfiguracja | dobre dla 1–2 stałych bliskich osób, za ciężkie na „wyślij plik” |
| **Taildrop** | aplikację Tailscale w tej samej sieci tailnet (lub udostępnione urządzenie) | tak | dobre, szyfrowane | tylko między moimi urządzeniami, nie rozwiązuje znajomych |
| **Tailscale Funnel + FileBrowser (linki udostępniania)** | tylko przeglądarkę | tak, link działa w Safari | średnie: usługa jest publiczna w internecie (bez otwarcia portu u mnie), ochrona = hasło + wygasanie linku + izolacja | **najlepszy kompromis** |
| FileBrowser przez Serve (tylko tailnet) | jak node sharing | tak, z aplikacją | bardzo dobre | to samo co node sharing, bez zysku dla znajomych |
| Syncthing | Syncthing na obu stronach | słaby (brak oficjalnej aplikacji iOS) | dobre | synchronizacja stałych folderów, nie jednorazowe pliki; odpada |
| PairDrop / LocalSend | to samo Wi-Fi albo ta sama chwila | tak (przeglądarka / aplikacja) | dobre, P2P | tylko gdy siedzimy obok siebie; nie na odległość (PairDrop przez serwer pośredniczy, ale wymaga obu stron online jednocześnie) |
| Send-style (np. własny Send/Gokapi/Pingvin Share) | tylko przeglądarkę | tak | dobre, wygasanie i limit pobrań z założenia | równie dobre jak FileBrowser z Funnel, ale to **nowa usługa** do utrzymania zamiast istniejącego FileBrowsera |

### Rekomendacja

**Osobna instancja FileBrowser Quantum „wymiana” z linkami udostępniania, wystawiona przez Tailscale Funnel.**

Dlaczego osobna, a nie obecny FileBrowser (`:8090`, gdzie leży `/mnt/crucial/media`):

- Funnel wystawia cały serwis do internetu. Obecna instancja ma dostęp do biblioteki mediów, więc nie wolno jej publikować.
- Nowa instancja widzi **tylko** katalog `/mnt/crucial/wymiana` (nic więcej nie jest zamontowane), działa jako `1000:1000`, nasłuchuje na `127.0.0.1`.
- Logowanie do panelu tylko dla mnie (silne hasło, brak rejestracji). Znajomi nie mają konta: dostają **link udostępniania** z hasłem, terminem ważności (np. 7 dni) i, jeśli wersja to wspiera, limitem pobrań. To do sprawdzenia w PoC.
- Funnel działa przez Tailscale (połączenie wychodzące), więc router nie zmienia się. Znajomy otwiera `https://wymiana.tail5ef6d5.ts.net/...` w Safari, bez aplikacji.

Zgodność ze wzorcem Tailscale: usługa na `127.0.0.1`, własny węzeł `wymiana` (sidecar Tailscale w Dockerze, obraz pod Renovate), kafelek Homepage, `/var/lib/tailscale` w backupie, wyłączone wygasanie klucza. **Odstępstwo od wzorca:** wzorzec mówi „never funnel”; tu Funnel jest celem i dotyczy wyłącznie tej jednej, odizolowanej instancji. Zgoda właściciela jest (14.11.2026, „tak, Funnel tylko dla tej instancji”). Zostaje włączenie Funnel w ACL tailnetu (`nodeAttrs` z `funnel`), czego agent nie zrobi sam.

#### Ryzyka i środki zaradcze

- **Publiczny panel logowania** jest widoczny w internecie: silne unikalne hasło w sejfie, brak wykonywania poleceń/terminala, limit prób logowania (do sprawdzenia w PoC); sam adres `*.ts.net` nie jest indeksowany, ale jest ujawniany w publicznych logach certyfikatów, więc zakładamy, że zostanie znaleziony.
- **Pliki leżą na serwerze niezaszyfrowane, a usługa jest publiczna**: ruch jest szyfrowany TLS (przez infrastrukturę Tailscale, relay widzi tylko szyfrogram), ale każdy, kto zdobędzie link i hasło, pobierze plik. Wrażliwe pliki lepiej zaszyfrować (archiwum z hasłem) albo dać znajomemu node sharing.
- **Limit przepustowości**: Funnel ma limity po stronie Tailscale i idzie przez łącze domowe; dobre do plików rzędu GB, nie do hurtowego kopiowania.
- Automatyczne czyszczenie: cron/timer kasujący pliki starsze niż 30 dni z `wymiana`, żeby nic nie leżało publicznie bez końca.
- Dla jednej stałej, zaufanej osoby (rodzina) alternatywą jest node sharing: lepsze bezpieczeństwo, ale wymaga jej konta i aplikacji.

#### iPhone

Link w Safari działa bez aplikacji. Własny iPhone: Tailscale na „On Demand” wyłącza się w domu (HOM-59), ale przy Funnel to bez znaczenia, bo link otwiera się przez publiczny adres. Wgrywanie przez znajomego (przycisk wysyłania w udostępnionym folderze) wymaga wsparcia w Quantum; do potwierdzenia w PoC, w razie braku znajomy odsyła pliki innym kanałem.

### Wdrożenie (HOM-257)

Stos [`.ai/modules/wymiana/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/wymiana/kod): FileBrowser Quantum (tylko `/mnt/crucial/wymiana`, port `8140` wyłącznie na `127.0.0.1`), kontener `sprzatanie` (kasuje pliki starsze niż 30 dni) i sidecar Tailscale `wymiana` z Funnel. Próba (PoC) potwierdziła w Quantum 2.0.2: hasło linku, termin ważności, limit pobrań, wgrywanie przez znajomego do udostępnionego folderu (opcja „allow create”) i odrzucanie ścieżek `../`. Szczegóły testu w README stosu. Do sprawdzenia po zalogowaniu węzła: link w Safari na iPhonie poza domem.

### Zakres wdrożenia (pierwotny plan)

1. `.ai/modules/wymiana/kod/` (compose: FileBrowser Quantum + sidecar Tailscale), katalog `/mnt/crucial/wymiana`, opis.
2. Kafelek Homepage, backup (konfiguracja i `/var/lib/tailscale`; sama zawartość `wymiana` jest tymczasowa i może być poza backupem), automatyczne aktualizacje (Renovate + WUD).
3. Timer czyszczący pliki starsze niż 30 dni.
4. Test: link z hasłem i terminem w Safari na iPhonie poza domem, wygasanie, brak dostępu do `/mnt/crucial/media`.
5. Aktualizacja mapy adresów w `.ai/infra/nodes/network/kod/README.md` (sekcja Tailscale, z adnotacją o Funnel).
