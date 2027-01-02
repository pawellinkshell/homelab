# Jellyfin

Filmy z `/mnt/crucial/media/filmy` w przeglądarce, na iPhonie i na telewizorze ([HOM-99](https://linear.app/pawel-linkshell-homelab/issue/HOM-99)). Filmy wgrywasz przez [File Browser](../../filebrowser/kod/README.md) do `filmy/`, najlepiej jako `Tytuł (rok)/Tytuł (rok).mkv`: wtedy Jellyfin sam dopasuje okładkę i opis.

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

Kontener dostaje urządzenie (`devices`) i grupę `992` (`group_add`). W panelu: Administracja → Odtwarzanie → Transkodowanie → „Intel QuickSync (QSV)”, urządzenie `/dev/dri/renderD128`, dekodowanie sprzętowe H.264, HEVC (też 10 bit), MPEG-2, VC-1, VP8, VP9 (też 10 bit). Ustawione przez API przy wdrożeniu; zapis w `config` (vzdump).

## Pierwsze logowanie (Ty)

1. W CT 101: `cat /opt/jellyfin/admin-password`, zaloguj się jako `admin` i zmień hasło (Ustawienia → Profil). Potem usuń plik: `rm /opt/jellyfin/admin-password`.
2. Aplikacje: Jellyfin na iPhone'a (App Store) i „Jellyfin for Android TV” na Chromecasta z Google TV (Google Play na Chromecaście). Serwer `http://192.168.51.12:8096` w domu albo `https://movies.tail5ef6d5.ts.net` poza domem.

Kreator pierwszego uruchomienia agent przechodzi przez API zaraz po starcie. Bez tego pierwsza osoba w LAN, która otworzy stronę, zostałaby administratorem.

## Tailscale

Tak jak w [Navidrome](../../navidrome/kod/README.md): sidecar ma osobny kontener, `serve.json` kieruje `https://movies…` na `http://jellyfin:8096`, a Jellyfin publikuje port `8096` w LAN sam. Węzeł `movies` loguje się do tailnetu kluczem uwierzytelniającym z `/opt/jellyfin/.env` ([HOM-102](https://linear.app/pawel-linkshell-homelab/issue/HOM-102)). Logowanie linkiem z logów nie działa: `tailscale up` czeka na nie tylko 60 s, potem kontener startuje od nowa z nowym linkiem.

### Logowanie węzła (Ty, raz)

1. Panel Tailscale → **Settings → Keys → Generate auth key**: bez „Reusable”, ważność 1 dzień. Skopiuj klucz `tskey-auth-…`.
2. Jeśli w **Machines** jest stary węzeł `movies`, usuń go (⋯ → Remove), inaczej nowy dostanie nazwę `movies-1`.
3. W CT 101 (`pct enter 101` na `pve`):

   ```bash
   cd /opt/jellyfin
   read -rs -p "Klucz Tailscale: " k && printf 'TS_AUTHKEY=%s\n' "$k" > .env && unset k
   chmod 600 .env && chown claude:claude .env
   docker compose up -d
   ```

4. Po minucie węzeł `movies` jest w **Machines**: ⋯ → **Disable key expiry**.

`TS_AUTH_ONCE=true`: klucz działa tylko, gdy węzeł jest wylogowany; potem stan trzyma `ts-state`. Klucz jednorazowy po użyciu jest bezużyteczny, więc `.env` może zostać.

iPhone w domu ma Tailscale wyłączony (On Demand), więc w domu używaj adresu LAN.

## Wdrożenie (CT 101, `ssh docker`)

Po scaleniu zmiany z repo wdraża pipeline (HOM-130); ręcznie:

```bash
ssh pve-op app-diff jellyfin            # co się zmieni
python3 .ai/platform/services/smoke/kod/wdroz.py jellyfin   # docker-compose.yml i ts-config/serve.json (manifest.json); przy nowym obrazie najpierw zrzut bazy, którego samo app-deploy nie robi
```

Pierwsza instalacja (jednorazowo, w CT 101):

```bash
cd /opt/jellyfin                        # katalog założony przez właściciela, własność claude
mkdir -p config ts-state /mnt/crucial/cache/jellyfin
# potem app-deploy z laptopa lub CT 103
```

Bez `dev0` w CT 101 kontener nie wystartuje (brak `/dev/dri/renderD128`). `dev0` ustawione 2026-11-08.

## Test (2026-11-08)

- Plik testowy 20 s (H.264 720p, 4 Mb/s) w `filmy/`: skan znalazł film, odtwarzanie oryginału przez API (jak przeglądarka) oddało cały plik (`200`, `video/x-matroska`).
- Po `dev0` i włączeniu QSV: plik 1080p 8 Mb/s z wymuszonym przekodowaniem do 1 Mb/s 1280 px. Log FFmpeg: `-init_hw_device vaapi=va:/dev/dri/renderD128,driver=iHD`, `qsv=qs@va`, koder `h264_qsv`. 20 s filmu przekodowane w 1,9 s. `vainfo` w kontenerze: sterownik Intel iHD.
- Pliki testowe usunięte.

## Kopia i aktualizacje

- Kopia: `config` i `ts-state` w `vzdump` CT 101; filmy w nocnym backupie mediów na PBS ([HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96)). Cache nie ma kopii.
- Aktualizacje: Renovate (`deploy/*/docker-compose.yml`) i WUD w CT 101. Obraz ma tagi `X.Y` i `X.Y.<data>-<czas>`; przypięty jest `X.Y`, a etykieta `wud.tag.include` ogranicza WUD do tego samego wzorca. Wdrożenie nowej wersji: [Aktualizacje, „Faza 4”](../../../platform/services/smoke/kod/README.md#faza-4-renovate-i-wdrażanie-obrazów).
