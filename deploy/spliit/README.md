# Spliit

Rozliczenia wspólnych wydatków z partnerką ([HOM-155](https://linear.app/pawel-linkshell-homelab/issue/HOM-155), część [HOM-148](https://linear.app/pawel-linkshell-homelab/issue/HOM-148), projekt „Finanse domowe”). Zastępuje Settle Up: kto za co zapłacił, kto komu ile jest winien. Spliit jest źródłem prawdy o podziale kosztów (także mieszkania); Firefly III tylko rozpoznaje przelewy wyrównujące. Instrukcja dla właściciela: [Finanse domowe](../../docs/finanse.md).

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/spliit` |
| W domu | [http://192.168.51.12:8120](http://192.168.51.12:8120) |
| Poza domem i dla partnerki | `https://rozliczenia.tail5ef6d5.ts.net` (Tailscale, sidecar `rozliczenia`; działa po zalogowaniu sidecara) |
| Dane | `/opt/spliit/pgdata` (Postgres 18), `ts-state`; wszystko w `vzdump` CT 101 |
| Kontenery | `app` (Spliit 1.30), `db` (Postgres), `tailscale` |
| Waluta domyślna | PLN |
| Sekrety | `/opt/spliit/.env` (600): `SPLIIT_DBPASS`, `TS_AUTHKEY`; wzór w [`.env.example`](.env.example) |

## Dostęp bez logowania

Spliit nie ma kont ani haseł. Grupę otwiera każdy, kto zna jej adres (losowy identyfikator, 21 znaków) i ma dostęp do serwera. Strona startowa nie pokazuje listy grup: „ostatnie grupy” pamięta tylko przeglądarka, która je otwierała.

- Serwer jest dostępny wyłącznie w sieci domowej i w tailnecie. Nigdy Funnel ani przekierowanie portu na routerze.
- Każde urządzenie w sieci domowej może założyć nową grupę, ale nie zobaczy istniejących bez ich adresu.
- Adres grupy traktuj jak hasło: wysyłaj go tylko partnerce.
- Wyłączone: załączniki do wydatków (wymagają magazynu S3) oraz odczyt paragonów i podpowiedzi kategorii (wymagają OpenAI). Paragony obsłuży osobne zadanie ([HOM-149](https://linear.app/pawel-linkshell-homelab/issue/HOM-149)).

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

Całość leży na dysku CT 101, więc trafia do nocnego `vzdump` (`all=1`). Nic na `/mnt/crucial`, więc osobna kopia nie jest potrzebna. Dodatkowo każdą grupę można wyeksportować z aplikacji (lista wydatków → **Eksportuj**, JSON lub CSV).

## Aktualizacje

Renovate otwiera PR z nową wersją obrazów (Spliit z `ghcr.io`, Postgres, Tailscale), WUD pokazuje je na Homepage. Wdrożenie: nowy `docker-compose.yml` do `/opt/spliit`, `docker compose up -d`; Spliit sam migruje bazę przy starcie (`prisma migrate deploy`).

## Wdrożenie od zera

1. `/opt/spliit` z właścicielem 1000: `ssh pve-op mkdir-app 101 spliit` (albo z `pve`: `pct exec 101 -- install -d -o 1000 -g 1000 /opt/spliit`).
2. Skopiuj `docker-compose.yml` i `ts-config/serve.json`; `mkdir -p pgdata ts-state` (755).
3. `.env` (600) według `.env.example`: `SPLIIT_DBPASS` z `openssl rand -hex 24` (hasło trafia do adresu URL bazy, więc tylko litery i cyfry).
4. `docker compose up -d db app` (bez sidecara, dopóki `.env` nie ma `TS_AUTHKEY`); potem sekcja „Tailscale (Ty)”.

## Test (2026-11-12)

Stos z tego katalogu uruchomiony próbnie w CT 101 (katalog tymczasowy, osobny projekt compose, bez sidecara), potem usunięty razem z bazą:

- `db` zdrowy, `app` wykonał migracje (`All migrations have been successfully applied`) i wystartował jako użytkownik 1000;
- `GET http://192.168.51.12:8120/api/health` → 200, `{"status":"healthy","services":{"database":{"status":"healthy"}}}`;
- strona główna i `/groups` → 200; utworzenie grupy testowej w PLN przez API aplikacji zwróciło identyfikator grupy;
- pamięć: `app` ok. 120 MB, `db` ok. 50 MB.

Do sprawdzenia po wdrożeniu w `/opt/spliit`: adres w tailnecie po zalogowaniu sidecara i pierwsza kopia w `vzdump`.

## Wdrożenie (2026-11-13)

`/opt/spliit` założony przez `ssh pve-op mkdir-app 101 spliit`, pliki z `main`, `.env` z nowym hasłem bazy, `docker compose up -d db app`. `GET /api/health` → 200, `python3 scripts/smoke/smoke.py spliit` ✅ (Spliit nie jest już w `"wylaczone"`). Sidecar `rozliczenia` czeka na klucz Tailscale (sekcja „Tailscale (Ty)”).
