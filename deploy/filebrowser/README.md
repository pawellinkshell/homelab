# File Browser

Strona WWW do wgrywania filmów i muzyki z komputera albo iPhone'a prosto do `/mnt/crucial/media` ([HOM-97](https://linear.app/pawel-linkshell-homelab/issue/HOM-97)). Z tych folderów czytają Jellyfin (`filmy/`) i Navidrome (`muzyka/`).

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/filebrowser` |
| Adres | [http://192.168.51.12:8090](http://192.168.51.12:8090) (tylko LAN) |
| Pliki | `/mnt/crucial/media` → `/srv` w kontenerze (`filmy/`, `muzyka/`) |
| Użytkownik w kontenerze | `1000:1000`, właściciel `/mnt/crucial/media` |
| Konfiguracja i baza | `/opt/filebrowser/config`, `/opt/filebrowser/database` (w vzdump CT 101) |

## Wdrożenie (CT 101)

Raz, jako root w CT 101 (właściciel): `mkdir -p /opt/filebrowser && chown claude:claude /opt/filebrowser`.

Potem agent (`ssh docker`):

```bash
cd /opt/filebrowser
cp ~/homelab/deploy/filebrowser/docker-compose.yml .   # albo z klonu repo
mkdir -p config database
docker compose up -d
docker logs filebrowser 2>&1 | grep -i password       # jednorazowe hasło konta admin
```

Pierwsze logowanie: konto `admin` z hasłem z logu. Od razu zmień hasło w ustawieniach (Settings → Profile). Hasło zostaje tylko w bazie.

## Jak wgrywać

1. Otwórz [http://192.168.51.12:8090](http://192.168.51.12:8090), wejdź do `filmy` albo `muzyka`.
2. Przycisk **Upload** (strzałka w górę) → pliki albo cały folder. Muzykę najlepiej w układzie `Wykonawca/Album/utwór`.
3. Pliki z komputera usuwaj dopiero po pierwszym nocnym backupie mediów (grupa `host/media-library-auto` w PBS, [HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96)).

Bez reverse proxy nie ma limitu rozmiaru pliku. Duże filmy wgrywaj przez kabel albo dobre Wi-Fi.

## Test (2026-11-08)

Plik 2,2 GB wysłany z CT 103 przez API File Browsera (to samo, co robi przycisk Upload): 9 s, suma SHA-256 zgodna, właściciel `1000:1000`. Plik testowy usunięty.

## Uwaga: projekt zarchiwizowany

Log kontenera mówi, że projekt `filebrowser/filebrowser` jest zarchiwizowany od 2026-09-01: nie będzie nowych wydań ani poprawek bezpieczeństwa. Dlatego File Browser działa tylko w LAN (bez Tailscale), z własnym kontem i hasłem. Zamiennik do oceny: [HOM-100](https://linear.app/pawel-linkshell-homelab/issue/HOM-100).

## Kopia i aktualizacje

- Kopia: konfiguracja i baza w `vzdump` CT 101; same pliki w nocnym backupie mediów na PBS (HOM-96).
- Aktualizacje: Renovate (`deploy/*/docker-compose.yml`) i WUD w CT 101. Wdrożenie nowej wersji: [Aktualizacje, „Faza 4”](../../docs/aktualizacje.md).
