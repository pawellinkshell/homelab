# FileBrowser Quantum

Strona WWW do wgrywania filmów i muzyki z komputera albo iPhone'a prosto do `/mnt/crucial/media` ([HOM-97](https://linear.app/pawel-linkshell-homelab/issue/HOM-97)). Z tych folderów czytają Jellyfin (`filmy/`) i Navidrome (`muzyka/`).

Od 2026-11-09 działa tu [FileBrowser Quantum](https://github.com/gtsteffaniak/filebrowser) zamiast zarchiwizowanego `filebrowser/filebrowser` ([HOM-100](https://linear.app/pawel-linkshell-homelab/issue/HOM-100)). Adres i foldery się nie zmieniły.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/filebrowser` |
| Adres | [http://192.168.51.12:8090](http://192.168.51.12:8090) (tylko LAN); z HTTPS: `https://lab.home:8090` (logowanie Pocket ID przygotowane, niewdrożone: HOM-319) |
| Obraz | `gtstef/filebrowser`, kanał stable (`X.Y.Z-stable`) |
| Pliki | `/mnt/crucial/media` → `/srv` w kontenerze, źródło `media` (`filmy/`, `muzyka/`, `muzyka-do-importu/`) |
| Import dokumentów | `/mnt/crucial/dokumenty/consume` → `/do-importu`, źródło `do-importu`; Paperless-ngx pobiera pliki i je usuwa, podfoldery stają się tagami ([HOM-106](https://linear.app/pawel-linkshell-homelab/issue/HOM-106), [instrukcja](../../paperless/kod/README.md#dokumenty)) |
| Konwersja dokumentów | `/mnt/crucial/dokumenty/do-konwersji` → `/do-konwersji`, źródło `do-konwersji`; konwerter w stosie Paperlessa zamienia ZIP-y i formaty, których Paperless nie czyta, na PDF ([HOM-109](https://linear.app/pawel-linkshell-homelab/issue/HOM-109), [konwerter](../../paperless/kod/README.md#konwerter-hom-109)) |
| Do wydruku | `/mnt/crucial/dokumenty/do-druku` → `/do-druku`, źródło `do-druku`; arkusze naklejek ASN i rozdzielacz z [generatora w Paperlessie](../../paperless/kod/README.md#kody-kreskowe-i-asn-hom-162) ([HOM-162](https://linear.app/pawel-linkshell-homelab/issue/HOM-162)) |
| Skąd te trzy foldery i adres logowania | `needs` w [`module.yaml`](../module.yaml), powiązane w [`.ai/domains/wiring.yaml`](../../../domains/wiring.yaml); generator zapisuje je w [`docker-compose.override.yml`](../../../domains/_spiecie/filebrowser/docker-compose.override.yml), a `app-deploy` wgrywa ten plik obok `docker-compose.yml` (HOM-2144) |
| Użytkownik w kontenerze | `1000:1000`, właściciel `/mnt/crucial/media` |
| Konfiguracja i baza | `/opt/filebrowser/data/config.yaml` (z repo: [`data/config.yaml`](data/config.yaml)), `/opt/filebrowser/data/database.sqlite` (w vzdump CT 101) |
| Cache (podglądy, archiwa) | `/mnt/crucial/cache/filebrowser`, poza dyskiem CT 101 |
| Hasło konta `admin` | `/opt/filebrowser/admin-password` (600, `claude`) i w bazie; nie w repo |

## Wdrożenie (CT 101)

Agent (`ssh docker`):

```bash
cd /opt/filebrowser
mkdir -p data /mnt/crucial/cache/filebrowser
cp ~/homelab/.ai/modules/filebrowser/kod/docker-compose.yml .          # albo z klonu repo
cp ~/homelab/.ai/domains/_spiecie/filebrowser/docker-compose.override.yml .   # foldery dokumentów i adres logowania
cp ~/homelab/.ai/modules/filebrowser/kod/data/config.yaml data/
umask 077; openssl rand -base64 18 | tr -d '/+=' > admin-password
docker compose run --rm --no-deps -T --entrypoint ./filebrowser filebrowser \
  user set admin --admin --no-input --password="$(cat admin-password)"
docker compose up -d
```

Konto ustawione przez `user set` ma wymuszoną zmianę hasła przy pierwszym logowaniu. Agent zmienił je od razu przez API (`POST /api/auth/password/change-required`) i zapisał nowe w `admin-password`.

Hasło do odczytu (właściciel, root w CT 101): `cat /opt/filebrowser/admin-password`.

## Jak wgrywać

1. Otwórz [http://192.168.51.12:8090](http://192.168.51.12:8090), zaloguj się jako `admin`, wejdź do `filmy` albo `muzyka-do-importu` (muzykę porządkuje [beets](../../beets/kod/README.md) i sam przenosi do `muzyka/`).
2. Przycisk **Upload** (lub przeciągnij pliki albo cały folder). Muzykę najlepiej w układzie `Wykonawca/Album/utwór`.
3. Pliki z komputera usuwaj dopiero po pierwszym nocnym backupie mediów (grupa `host/media-library-auto` w PBS, [HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96)).

Quantum wysyła pliki w kawałkach i zapisuje je od razu w miejscu docelowym, więc duży film nie zajmuje miejsca na dysku CT 101. Przerwane wgrywanie można wznowić.

## Test (2026-11-09)

Plik 2,3 GB wysłany z CT 103 przez API Quantum w kawałkach po 50 MB (tak samo jak przycisk Upload): 12 s, suma SHA-256 zgodna, właściciel `claude:claude` (uid 1000). Cache i dysk CT 101 bez zmian w trakcie. Plik testowy usunięty przez API.

## Migracja ze starego File Browsera

Stary `filebrowser/filebrowser` v2.63 (zarchiwizowany 2026-09-01) zatrzymany. Jego konfiguracja i baza leżą w `/opt/filebrowser/old-v2.63/`. Można je usunąć po pierwszym udanym nocnym `vzdump` CT 101 po migracji. Konta nie były przenoszone: było tylko `admin`.

## Logowanie przez Pocket ID (HOM-231)

**Stan: przygotowane w repo, niewdrożone.** Wdrożenie należy do [HOM-319](https://linear.app/pawel-linkshell-homelab/issue/HOM-319). Do tego czasu w CT 101 nie ma `/opt/filebrowser/.env`, działający `data/config.yaml` nie ma bloku `oidc` i logować można się tylko hasłem.

Po wdrożeniu pod adresem **`https://lab.home:8090`** (Caddy w CT 107) będzie można logować się passkeyem przez [Pocket ID](../../pocket-id/kod/README.md) (przycisk OIDC na stronie logowania). Hasło konta `admin` zostaje: to konto awaryjne (sejf: `File Browser — admin`). Pod `http://192.168.51.12:8090` OIDC nie zadziała (adres powrotu jest tylko pod `lab.home`).

| Pole | Wartość |
|---|---|
| Klient w Pocket ID | nazwa `FileBrowser`, *Callback URL* `https://lab.home:8090/api/auth/oidc/callback`, PKCE wyłączone (FileBrowser go nie wysyła) |
| Sekret | `/opt/filebrowser/.env` (600, `claude`): `FILEBROWSER_OIDC_CLIENT_ID`, `FILEBROWSER_OIDC_CLIENT_SECRET`; wzór [`.env.example`](.env.example) |
| Konto | tworzy się przy pierwszym logowaniu, nazwa = nazwa użytkownika w Pocket ID (`pawel`); źródła z `defaultEnabled: true` |
| Administrator | członkowie grupy `filebrowser_admin` w Pocket ID |
| Certyfikat | `/opt/filebrowser/homelab-ca.crt` (z `http://lab.home/homelab-ca.crt`), w kontenerze przez `SSL_CERT_DIR`; bez niego FileBrowser nie pobierze konfiguracji z `https://lab.home:1411` |

Wdrożenie (agent, `ssh docker`), gdy `.env` jest wypełniony:

```bash
cd /opt/filebrowser
curl -s http://lab.home/homelab-ca.crt > homelab-ca.crt
cp ~/homelab/.ai/modules/filebrowser/kod/docker-compose.yml .
cp ~/homelab/.ai/domains/_spiecie/filebrowser/docker-compose.override.yml .
cp ~/homelab/.ai/modules/filebrowser/kod/data/config.yaml data/
docker compose up -d
docker logs filebrowser 2>&1 | grep -i 'auth methods\|oidc'
```

Bez `.env` FileBrowser też wstaje (OIDC z pustym klientem), ale logowanie przez Pocket ID zwróci błąd. Wyłączenie: `enabled: false` w bloku `oidc` w `config.yaml` i `docker compose up -d`.

## Kopia i aktualizacje

- Kopia: `/opt/filebrowser` (konfiguracja, baza, hasło) w `vzdump` CT 101; same pliki w nocnym backupie mediów na PBS (HOM-96). Cache nie wymaga kopii.
- Aktualizacje: Renovate (`deploy/*/docker-compose.yml`) proponuje tylko tagi z tym samym sufiksem `-stable`. WUD w CT 101 ma etykietę `wud.tag.include` z kanałem stable. Wdrożenie nowej wersji: [Aktualizacje, „Faza 4”](../../../platform/services/smoke/kod/README.md#faza-4-renovate-i-wdrażanie-obrazów).
- Wdrożenie zmian z repo: `ssh pve-op app-diff filebrowser`, potem `ssh pve-op app-deploy filebrowser` ([`manifest.json`](manifest.json), HOM-417) instaluje `docker-compose.yml` i wygenerowany `docker-compose.override.yml`. `data/config.yaml` kopiujesz ręcznie i zawsze po wdrożeniu (adres logowania bierze ze zmiennej z tego drugiego pliku): `cp` jak wyżej i `docker compose restart filebrowser`, bo pve-op nie pisze do katalogu danych aplikacji; tak samo jak w stosie `wymiana`. `homelab-ca.crt` musi leżeć w `/opt/filebrowser` przed `up` (inaczej Docker założy katalog).
