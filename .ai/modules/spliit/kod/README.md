# Spliit

Rozliczenia wspólnych wydatków z partnerką ([HOM-155](https://linear.app/pawel-linkshell-homelab/issue/HOM-155), część [HOM-148](https://linear.app/pawel-linkshell-homelab/issue/HOM-148), projekt „Finanse domowe”). Zastępuje Settle Up: kto za co zapłacił, kto komu ile jest winien. Spliit jest źródłem prawdy o podziale kosztów (także mieszkania); Firefly III tylko rozpoznaje przelewy wyrównujące. Instrukcja dla właściciela: [Finanse domowe](../../firefly/kod/README.md#finanse-domowe).

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/spliit` |
| W domu | [https://lab.home:8120](https://lab.home:8120) (logowanie Pocket ID) |
| Poza domem i dla partnerki | `https://rozliczenia.tail5ef6d5.ts.net` (Tailscale, sidecar `rozliczenia`; działa po zalogowaniu sidecara) |
| Dane | `/opt/spliit/pgdata` (Postgres 18), `paragony` (zdjęcia paragonów), `ts-state`; wszystko w `vzdump` CT 101 |
| Kontenery | `app` (Spliit 1.30), `db` (Postgres), `nakladka` (nginx przed Spliit, HOM-332), `tailscale` |
| Waluta domyślna | PLN |
| Sekrety | `/opt/spliit/.env` (600): `SPLIIT_DBPASS`, `TS_AUTHKEY`; wzór w [`.env.example`](.env.example) |

## Dostęp bez logowania

Spliit nie ma kont ani haseł. Grupę otwiera każdy, kto zna jej adres (losowy identyfikator, 21 znaków) i ma dostęp do serwera. Strona startowa nie pokazuje listy grup: „ostatnie grupy” pamięta tylko przeglądarka, która je otwierała.

- Serwer jest dostępny wyłącznie w sieci domowej i w tailnecie. Nigdy Funnel ani przekierowanie portu na routerze.
- W sieci domowej wejście prowadzi przez `https://lab.home:8120` z jednym logowaniem; port `192.168.51.12:8120` odpowiada tylko Caddy, bramce i CT 109 ([zapora CT 101](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/compute/docker/kod/README.md), [HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)). Węzeł `rozliczenia` zostaje bez logowania świadomie: tylko tailnet, udostępniony wyłącznie partnerce.
- Adres grupy traktuj jak hasło: wysyłaj go tylko partnerce.
- Wyłączone: odczyt paragonów i podpowiedzi kategorii (wymagają OpenAI) oraz dodawanie zdjęć z formularza wydatku (wymaga magazynu S3). Zdjęcia paragonów dodaje automat paragonów (sekcja „Zdjęcia paragonów”).

## Zdjęcia paragonów (HOM-336, część HOM-332)

Przy wydatku z paragonu Spliit pokazuje w części „Documents” zdjęcie paragonu; partnerka widzi je przez węzeł `rozliczenia`, bez dostępu do Paperlessa.

- Zdjęcia leżą w `/opt/spliit/paragony/` (pliki `<losowa nazwa>.jpg`, 16–64 znaki `A-Z a-z 0-9 _ -`). Zapisuje je tylko strona Paragony (kontener `paragony` w stosie Firefly, [HOM-332](https://linear.app/pawel-linkshell-homelab/issue/HOM-332), [opis](../../firefly/kod/README.md)), i tylko dla paragonów wysłanych „Do Spliit”; jest tam też zdjęcie `test-paragony-0000000000000000.png` testu kontraktu. Nazwa jest losowa, bo Spliit nie ma logowania.
- Adres zdjęcia zapisany w Spliit: `https://rozliczenia.tail5ef6d5.ts.net/paragony/<nazwa>.jpg`.
- Kontener `nakladka` (nginx, [`nakladka/nginx.conf`](nakladka/nginx.conf)) stoi przed Spliit na porcie LAN 8120 i w tailnecie. Wszystko przekazuje bez zmian do `app`, poza zdjęciami: `/paragony/<nazwa>` oraz `/_next/image?url=<adres zdjęcia>`. Spliit wyświetla zdjęcia przez optymalizator Next.js, który w gotowym obrazie przyjmuje tylko adresy wpisane przy budowaniu i nigdy adresów prywatnych; dla naszych zdjęć odpowiada więc `nakladka`. Obraz Spliit zostaje bez zmian.
- Pamięć podręczna `next/image` (`/usr/app/.next/cache`) to `tmpfs` 64 MB dla użytkownika 1000, bo katalog `.next` w obrazie należy do roota; znika po restarcie kontenera ([HOM-2127](https://linear.app/pawel-linkshell-homelab/issue/HOM-2127)).
- Bez S3: zmienne `S3_*` w `docker-compose.yml` to zaślepki (Spliit wymaga ich przy włączonych dokumentach), a `nakladka` odrzuca `/api/s3-upload` (403). Dodanie zdjęcia ręcznie w formularzu wydatku kończy się błędem; to zamierzone.
- Sprawdzenie (w CT 101, plik testowy `test-nakladki-0000000000000000.png`):

  ```bash
  curl -s -o /dev/null -w '%{http_code} %{content_type}\n' 'http://192.168.51.12:8120/_next/image?url=https%3A%2F%2Frozliczenia.tail5ef6d5.ts.net%2Fparagony%2Ftest-nakladki-0000000000000000.png&w=640&q=75'
  ```

  Oczekiwane: `200 image/png`. Inny host w `url` → 400 z samego Spliit.

## Tailscale (Ty)

Klucz wpisujesz sam, bez wklejania go do czatu:

1. [Panel Tailscale](https://login.tailscale.com/admin/settings/keys) → **Generate auth key** (jednorazowy, bez „Reusable”).
2. W CT 101:

   ```bash
   cd /opt/spliit
   read -rs -p "Klucz Tailscale: " k && sed -i "s|^TS_AUTHKEY=.*|TS_AUTHKEY=$k|" .env && unset k
   docker compose up -d
   ```

3. Po minucie węzeł `rozliczenia` jest w **Machines**: ⋯ → **Disable key expiry**.
4. Dostęp partnerki: **Machines** → `rozliczenia` → ⋯ → **Share…** → wyślij jej link. Partnerka instaluje Tailscale na telefonie, loguje się własnym kontem i przyjmuje zaproszenie. Widzi tylko ten jeden węzeł, bez reszty sieci domowej i bez Firefly III.

Telefon z Tailscale wyłączonym w domu (iPhone z On Demand) otwiera w domu adres LAN. Adres grupy po `/groups/…` jest ten sam pod oboma adresami, ale lista „ostatnich grup” jest osobna dla każdego adresu.

## Kopia zapasowa

Całość (baza, `paragony`, stan Tailscale) leży na dysku CT 101, więc trafia do nocnego `vzdump` (`all=1`). Zdjęcia paragonów są kopiami z Paperlessa, więc w razie straty automat może je odtworzyć. Nic na `/mnt/crucial`, więc osobna kopia nie jest potrzebna. Dodatkowo każdą grupę można wyeksportować z aplikacji (lista wydatków → **Eksportuj**, JSON lub CSV).

## Aktualizacje

Renovate otwiera PR z nową wersją obrazów (Spliit z `ghcr.io`, Postgres, nginx, Tailscale), WUD pokazuje je na Homepage. Wdrożenie ręczne, po Twojej zgodzie: `ssh pve-op app-diff spliit`, potem `python3 .ai/platform/services/smoke/kod/wdroz.py spliit` ([`manifest.json`](manifest.json), HOM-417: `docker-compose.yml`, nakładka nginx, `ts-config/serve.json`; poza nim `.env`, `pgdata/`, `paragony/`, `ts-state/`); Spliit sam migruje bazę przy starcie (`prisma migrate deploy`), więc przed nowym obrazem `wdroz.py` robi [zrzut bazy](../../../platform/services/nightly-backup/kod/README.md#zrzut-przed-wdrozeniem), a po nieudanym wdrożeniu niczego nie cofa sam, tylko pyta Ciebie (HOM-1990). Samo `app-deploy` pomija zrzut, więc go tu nie używamy.

## Wdrożenie od zera

1. `/opt/spliit` z właścicielem 1000: `ssh pve-op mkdir-app 101 spliit` (albo z `pve`: `pct exec 101 -- install -d -o 1000 -g 1000 /opt/spliit`).
2. Skopiuj `docker-compose.yml`, `ts-config/serve.json` i `nakladka/`; `mkdir -p pgdata ts-state paragony` (755).
3. `.env` (600) według `.env.example`: `SPLIIT_DBPASS` z `openssl rand -hex 24` (hasło trafia do adresu URL bazy, więc tylko litery i cyfry).
4. `docker compose up -d db app nakladka` (bez sidecara, dopóki `.env` nie ma `TS_AUTHKEY`); potem sekcja „Tailscale (Ty)”.

## Test (2026-11-12)

Stos z tego katalogu uruchomiony próbnie w CT 101 (katalog tymczasowy, osobny projekt compose, bez sidecara), potem usunięty razem z bazą:

- `db` zdrowy, `app` wykonał migracje (`All migrations have been successfully applied`) i wystartował jako użytkownik 1000;
- `GET http://192.168.51.12:8120/api/health` → 200, `{"status":"healthy","services":{"database":{"status":"healthy"}}}`;
- strona główna i `/groups` → 200; utworzenie grupy testowej w PLN przez API aplikacji zwróciło identyfikator grupy;
- pamięć: `app` ok. 120 MB, `db` ok. 50 MB.

Do sprawdzenia po wdrożeniu w `/opt/spliit`: adres w tailnecie po zalogowaniu sidecara i pierwsza kopia w `vzdump`.

## Wdrożenie (2026-11-13)

`/opt/spliit` założony przez `ssh pve-op mkdir-app 101 spliit`, pliki z `main`, `.env` z nowym hasłem bazy, `docker compose up -d db app`. `GET /api/health` → 200, `python3 .ai/platform/services/smoke/kod/smoke.py spliit` ✅ (Spliit nie jest już w `"wylaczone"`). Sidecar `rozliczenia` czeka na klucz Tailscale (sekcja „Tailscale (Ty)”).
