# Jellyfin

Filmy z `/mnt/crucial/media/filmy` w przeglądarce, na iPhonie i na telewizorze ([HOM-99](https://linear.app/pawel-linkshell-homelab/issue/HOM-99)). Filmy wgrywasz przez [File Browser](../filebrowser/README.md) do `filmy/`, najlepiej jako `Tytuł (rok)/Tytuł (rok).mkv`: wtedy Jellyfin sam dopasuje okładkę i opis.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/jellyfin` |
| W domu | [http://192.168.51.12:8096](http://192.168.51.12:8096) |
| Poza domem | [https://movies.tail5ef6d5.ts.net](https://movies.tail5ef6d5.ts.net) (Tailscale, sidecar `movies`) |
| Filmy | `/mnt/crucial/media/filmy` → `/media/filmy`, tylko do odczytu |
| Dane | `/opt/jellyfin/config` (baza, użytkownicy, ustawienia), `ts-state` (Tailscale); oba w `vzdump` CT 101 |
| Cache | `/mnt/crucial/cache/jellyfin` (obrazki, przekodowania); poza `vzdump` i poza backupem mediów, odtwarzalny |
| Przekodowanie | sprzętowe Intel QSV/VA-API (UHD 620), `/dev/dri/renderD128` przekazany do CT 101 jako `dev0` |
| Konto | `admin`, hasło startowe w `/opt/jellyfin/admin-password` (600) |

## Przekodowanie sprzętowe

Telewizor albo iPhone nie zawsze odtworzy plik w oryginale (kodek, bitrate). Wtedy Jellyfin przekodowuje go na bieżąco, a robi to układ graficzny Intela zamiast procesora.

Zmiana na hoście (właściciel albo agent z przełącznikiem `claude-gate`), potem restart CT 101 poza oknem backupu 01:55–04:47:

```bash
pct set 101 -dev0 /dev/dri/renderD128,gid=992,mode=0660   # 992 = grupa render w CT 101
pct reboot 101
```

Kontener dostaje urządzenie (`devices`) i grupę `992` (`group_add`). W panelu: Administracja → Odtwarzanie → Transkodowanie → „Intel QuickSync (QSV)”, urządzenie `/dev/dri/renderD128`.

## Pierwsze logowanie (Ty)

1. W CT 101: `cat /opt/jellyfin/admin-password`, zaloguj się jako `admin` i zmień hasło (Ustawienia → Profil). Potem usuń plik: `rm /opt/jellyfin/admin-password`.
2. Aplikacje: Jellyfin na iPhone'a (App Store) i na telewizor. Serwer `http://192.168.51.12:8096` w domu albo `https://movies.tail5ef6d5.ts.net` poza domem.

Kreator pierwszego uruchomienia agent przechodzi przez API zaraz po starcie. Bez tego pierwsza osoba w LAN, która otworzy stronę, zostałaby administratorem.

## Tailscale

Tak jak w [Navidrome](../navidrome/README.md): sidecar ma osobny kontener, `serve.json` kieruje `https://movies…` na `http://jellyfin:8096`, a Jellyfin publikuje port `8096` w LAN sam. Węzeł `movies` trzeba raz zalogować do tailnetu (link z `docker compose logs tailscale`) i wyłączyć mu wygasanie klucza w panelu Tailscale.

iPhone w domu ma Tailscale wyłączony (On Demand), więc w domu używaj adresu LAN.

## Wdrożenie (CT 101, `ssh docker`)

```bash
cd /opt/jellyfin                        # katalog założony przez właściciela, własność claude
# docker-compose.yml i ts-config/serve.json z repo
mkdir -p config ts-state /mnt/crucial/cache/jellyfin
docker compose up -d
```

Bez `dev0` w CT 101 kontener nie wystartuje (brak `/dev/dri/renderD128`).

## Test (2026-11-08)

Do czasu `dev0` Jellyfin działa z tymczasowym `docker-compose.override.yml` (`devices: !reset []`, tylko w CT 101, nie w repo); po `pct set` plik trzeba usunąć i zrobić `docker compose up -d`.

Plik testowy 20 s (H.264 720p, 4 Mb/s) w `filmy/`: skan znalazł film, odtwarzanie oryginału przez API (jak przeglądarka) oddało cały plik (`200`, `video/x-matroska`), a wymuszone przekodowanie do 500 kb/s 640 px oddało strumień MPEG-TS (`200`, ok. 1,3 MB). Przekodowanie było programowe, bo CT 101 nie ma jeszcze `/dev/dri`. Plik testowy usunięty.

## Kopia i aktualizacje

- Kopia: `config` i `ts-state` w `vzdump` CT 101; filmy w nocnym backupie mediów na PBS ([HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96)). Cache nie ma kopii.
- Aktualizacje: Renovate (`deploy/*/docker-compose.yml`) i WUD w CT 101. Obraz ma tagi `X.Y` i `X.Y.<data>-<czas>`; przypięty jest `X.Y`, a etykieta `wud.tag.include` ogranicza WUD do tego samego wzorca. Wdrożenie nowej wersji: [Aktualizacje, „Faza 4”](../../docs/aktualizacje.md).
