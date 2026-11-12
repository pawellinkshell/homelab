# Firefly III

Księga finansów domowych ([HOM-124](https://linear.app/pawel-linkshell-homelab/issue/HOM-124), projekt „Finanse domowe”): konta, wydatki, kategorie, budżety, zobowiązania (raty). Dane wchodzą przez Data Importer: z wyciągów CSV, a docelowo z banków przez Enable Banking ([HOM-125](https://linear.app/pawel-linkshell-homelab/issue/HOM-125)). Instrukcja dla właściciela: [Finanse domowe](../../docs/finanse.md).

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/firefly` |
| W domu | [http://192.168.51.12:8100](http://192.168.51.12:8100) (Firefly III), [http://192.168.51.12:8101](http://192.168.51.12:8101) (Data Importer) |
| Poza domem | `https://finanse.tail5ef6d5.ts.net` (Firefly III), `https://finanse.tail5ef6d5.ts.net:8443` (Data Importer); Tailscale, sidecar `finanse`; działa po zalogowaniu sidecara |
| Dane | `/opt/firefly/pgdata` (Postgres 18), `importer` (zapisane konfiguracje importu), `ts-state`; załączniki w wolumenie `firefly_upload`; wszystko w `vzdump` CT 101 |
| Kontenery | `app` (Firefly III), `importer` (Data Importer), `db` (Postgres), `cron` (dzienne zadania), `tailscale` |
| Waluta główna | PLN |
| Konto | adres e-mail właściciela, hasło startowe w `/opt/firefly/admin-password` (600) |
| Sekrety | `/opt/firefly/.env` (600); wzór w [`.env.example`](.env.example) |

## Pierwsze logowanie (Ty)

1. W CT 101: `cat /opt/firefly/admin-password`. Zaloguj się swoim adresem e-mail na [http://192.168.51.12:8100](http://192.168.51.12:8100).
2. **Opcje → Profil → Zmień hasło**, potem usuń plik: `rm /opt/firefly/admin-password`.

Konto założył agent przez formularz rejestracji (pierwsze konto jest administratorem). Rejestracja kolejnych kont jest po tym wyłączona.

## Tokeny

Dwa Personal Access Tokeny użytkownika, wystawione przez agenta w kontenerze `app` (widoczne w **Opcje → Profil → OAuth**, tam też można je unieważnić):

| Token | Gdzie leży | Do czego |
|---|---|---|
| `data-importer` | `/opt/firefly/.env`, `FIREFLY_IMPORTER_TOKEN` | Data Importer zapisuje transakcje |
| `homepage` | `/opt/homepage/.env`, `HOMEPAGE_VAR_FIREFLY_TOKEN` | widżet Homepage (majątek netto, budżet) |

Firefly III nie ma tokenów tylko do odczytu: każdy token ma pełne prawa użytkownika. Oba leżą wyłącznie w CT 101, w plikach 600.

## Enable Banking (HOM-125)

Banki łączy [Enable Banking](https://enablebanking.com) (PSD2, tylko odczyt rachunków). Aplikacja „Firefly III homelab” (środowisko Production, tryb ograniczony: dostęp wyłącznie do własnych, podłączonych kont) jest zarejestrowana na koncie właściciela.

| Element | Gdzie |
|---|---|
| Application ID | `/opt/firefly/.env`, `ENABLE_BANKING_APP_ID` (nie jest tajny) |
| Klucz prywatny RSA | `/opt/firefly/eb-private.pem` (właściciel 33 = `www-data` importera, 400), w kontenerze `/run/secrets/eb-private.pem`; kopia w Vaultwardenie właściciela |
| Adres zwrotny | `https://finanse.tail5ef6d5.ts.net:8443/eb-callback` |

Plik klucza musi istnieć przed `docker compose up`. Gdy go brakuje, Docker tworzy w tym miejscu katalog i importer nie wczyta klucza.

Zgodę w banku udzielasz, otwierając importer przez adres Tailscale (`https://finanse.tail5ef6d5.ts.net:8443`), bo bank odsyła przeglądarkę na adres zwrotny HTTPS. Sam import działa potem także z LAN.

Test 2026-11-11: `GET https://api.enablebanking.com/application` z tokenem JWT podpisanym kluczem zwraca 200 i dane aplikacji.

## Dzienne zadania

Kontener `cron` ([`cron.py`](cron.py), sama biblioteka standardowa Pythona) wywołuje o 03:00 `/api/v1/cron/<token>`: transakcje cykliczne, automatyczne budżety, kursy walut. Gdy Firefly III nie odpowiada, ponawia 3 razy co 10 min. Log: `docker compose logs cron`. Testy: `python3 deploy/firefly/test_cron.py`.

## Kopia zapasowa

Całość leży na dysku CT 101, więc trafia do nocnego `vzdump` (`all=1`). Nic na `/mnt/crucial`, więc osobna kopia nie jest potrzebna.

## Aktualizacje

Renovate otwiera PR z nową wersją obrazów (`renovate.json`: tagi `version-X.Y.Z`), WUD pokazuje je na Homepage. Wdrożenie: nowy `docker-compose.yml` do `/opt/firefly`, `docker compose up -d`; Firefly III sam migruje bazę przy starcie.

## Wdrożenie od zera

1. `/opt/firefly` z właścicielem 1000 (z `pve`: `pct exec 101 -- install -d -o 1000 -g 1000 /opt/firefly`).
2. Skopiuj `docker-compose.yml`, `cron.py`, `ts-config/serve.json`; `mkdir -p pgdata importer ts-state` (755).
3. `.env` (600) według `.env.example`; `docker compose up -d`.
4. Zarejestruj pierwsze konto, ustaw PLN jako walutę główną, wystaw tokeny i wpisz je do obu plików `.env`.

Test 2026-11-11: `/health` zwraca 200 na obu portach, API `/api/v1/about` odpowiada z tokenem, widżet Homepage pokazuje salda, waluta główna PLN.
