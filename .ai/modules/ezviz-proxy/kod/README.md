# Wizjer EZVIZ DP2C — podgląd na żywo w Home Assistancie

[HOM-114](https://linear.app/pawel-linkshell-homelab/issue/HOM-114). DP2C nie był potwierdzony w pyEzvizApi (działają BC1 i HP2). U nas działa od 2026-11-09, patrz [Test](#test-2026-11-09).

Wizjer „Białowieska” (CS-DP2C, SN `G75554220`, Wi-Fi 2.4 GHz, bateria, adres z puli DHCP) nie ma RTSP ani ONVIF (port `554` zamknięty). Obraz idzie tylko przez chmurę EZVIZ (protokół VTM), tak jak w aplikacji.

```
wizjer → chmura EZVIZ (VTM) → ezviz-proxy (pyezvizapi, MPEG-TS :8558, tylko sieć compose)
       → go2rtc (RTSP :8554 z hasłem, 192.168.51.12) → Home Assistant (kamera Generic + wbudowane go2rtc/WebRTC)
                                                     → odtwarzacz WWW :1984 z hasłem → kafelek Homepage
```

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/ezviz-proxy` (właściciel `claude`) |
| Strumień dla HA | `rtsp://ha:<hasło>@192.168.51.12:8554/drzwi` |
| Odtwarzacz | [http://192.168.51.12:1984/stream.html?src=drzwi_web](http://192.168.51.12:1984/stream.html?src=drzwi_web), użytkownik `wizjer`, hasło `GO2RTC_WEB_PASSWORD` z `.env`; kafelek „Wizjer EZVIZ” na Homepage |
| Obraz | HEVC 1920×1080, 15 kl./s + dźwięk (AAC przekodowany przez go2rtc); szyfrowanie obrazu w wizjerze wyłączone |
| Sekrety | `/opt/ezviz-proxy/.env` (600): hasło RTSP, kod weryfikacyjny wizjera (zapas, gdy włączysz szyfrowanie); `data/ezviz_token.json` (600): token konta EZVIZ |
| Wzór | [artepe/ezviz-bc1-w2h-home-assistant](https://github.com/artepe/ezviz-bc1-w2h-home-assistant) |

## Ograniczenia

- **Tylko na żądanie.** Każde połączenie z proxy otwiera strumień w chmurze i budzi wizjer, a to zużywa baterię. go2rtc pobiera źródło tylko, gdy ktoś ogląda. Bez nagrywania 24/7 i bez Frigate.
- W HA: przy kamerze wyłącz „Preload stream”. Na pulpicie nie dawaj karty z automatycznym podglądem (`picture-entity`/`picture-glance` odświeżają miniaturę co 10 s i za każdym razem budzą wizjer). Używaj przycisku, który otwiera okno kamery.
- Proxy nie ma uwierzytelniania, więc nie publikuje portu. Z LAN dostępne są tylko RTSP i odtwarzacz go2rtc, oba z hasłem.
- Odtwarzacz (port `1984`): `api.allow_paths` rejestruje tylko pliki strony, `/api/ws` i HLS. Panel go2rtc, `/api/streams`, `/api/config`, `/api/frame.jpeg` zwracają `404`. Źródło podane w `?src=` przechodzi przez `streams.Validate`, które w go2rtc 1.9.15 odrzuca `exec:`, `echo:` i `expr:`; dodatkowo `exec.allow_paths: [ffmpeg]`. Przy aktualizacji go2rtc sprawdź, czy tak zostało (w 1.10.0 sprawdzone 2026-12-09: te ścieżki nadal `404`).
- **Wizjer offline** (np. rozładowana bateria, [HOM-1335](https://linear.app/pawel-linkshell-homelab/issue/HOM-1335)): proxy odpowiada `502` z „could not find codec parameters”, a odtwarzacz pokazuje `DESCRIBE failed: 404`. Sprawdź stan: `docker exec ezviz-proxy-ezviz-proxy-1 pyezvizapi --token-file ezviz_token.json devices --no-refresh status` (kolumna `status`: `1` online, `2` offline). Gdy jest `2`, naładuj wizjer. Wycofanie wersji nic tu nie da.
- Kafelek Homepage nie ma miniatury: każde pobranie klatki budzi wizjer (ok. 15 s), a Homepage otwierasz często. Obraz pojawia się dopiero po kliknięciu.
- Token konta EZVIZ w `data/` daje dostęp do wszystkich urządzeń na koncie.

## Wdrożenie

### 1. Katalog (raz)

`/opt` jest własnością roota. Agent przy włączonym dostępie do `pve` (`ssh pve 'sudo pct exec 101 -- sh -c "…"'`) albo właściciel w CT 101 (`pct enter 101`):

```bash
mkdir -p /opt/ezviz-proxy/data && chown -R claude:claude /opt/ezviz-proxy && chmod 700 /opt/ezviz-proxy/data
```

### 2. Agent (`ssh docker`)

Pliki z repo do `/opt/ezviz-proxy`: `Dockerfile`, `entrypoint.sh`, `requirements.txt`, `docker-compose.yml`, `go2rtc.yaml`, `.env.example` → `.env` (600) z `GO2RTC_RTSP_PASSWORD` i `GO2RTC_WEB_PASSWORD`, każde z osobnego `openssl rand -hex 16` (bez któregoś go2rtc nie wstanie). Potem `docker compose build`.

### 3. Właściciel: logowanie i kod (raz)

Hasło do konta EZVIZ i kod weryfikacyjny wpisujesz sam, nie trafiają do czatu ani do repo:

```bash
cd /opt/ezviz-proxy
# token konta EZVIZ (region EU); przy pytaniu o kod MFA pyezvizapi poprosi o SMS/e-mail
read -r -p "Login EZVIZ (e-mail): " u; read -rs -p "Hasło EZVIZ: " p; echo
docker compose run --rm --entrypoint pyezvizapi ezviz-proxy --token-file ezviz_token.json -u "$u" -p "$p" --save-token devices status >/dev/null && echo OK
unset u p; chmod 600 data/ezviz_token.json
```

Kod weryfikacyjny z naklejki (6 liter) jest potrzebny tylko przy `EZVIZ_DECRYPT=1`. Najpierw samo `read`, przy pytaniu wpisz tylko kod, dopiero potem zapis (bez `sed`, kod może mieć znaki specjalne):

```bash
read -rs -p "Kod weryfikacyjny wizjera: " k; echo
{ grep -v '^EZVIZ_MEDIA_KEY=' .env; printf 'EZVIZ_MEDIA_KEY=%s\n' "$k"; } > .env.new && chmod 600 .env.new && chown claude:claude .env.new && mv .env.new .env && echo "długość: ${#k}" && unset k
```

Błąd logowania `code=1226` oznacza zły login albo hasło (komunikat API: „użytkownik nie istnieje lub hasło błędne”). Login, którego używa integracja EZVIZ, widać w HA w Ustawienia → Urządzenia i usługi → EZVIZ.

### 4. Agent: start i test

```bash
cd /opt/ezviz-proxy && docker compose up -d
# test bez HA (budzi wizjer na ~15 s)
docker compose run --rm -T --entrypoint ffprobe ezviz-proxy -v error -show_streams -rw_timeout 60000000 \
  "rtsp://ha:$(sed -n 's/^GO2RTC_RTSP_PASSWORD=//p' .env)@go2rtc:8554/drzwi"
```

Jeśli w aplikacji EZVIZ włączysz „Szyfrowanie obrazu”, ustaw `EZVIZ_DECRYPT=1` (używa kodu z `.env`). Przy wyłączonym szyfrowaniu `--decrypt-video` psuje HEVC (`PPS id out of range`, `VPS 4 does not exist`). Bez kodu pyezvizapi pobiera klucz z chmury, a to wymaga kodu MFA (`code=20002`).

### 5. Właściciel: kamera w Home Assistancie

Ustawienia → Urządzenia i usługi → Dodaj integrację → **Generic Camera**:

- Still image URL: puste
- Stream source: `rtsp://ha:<hasło z .env>@192.168.51.12:8554/drzwi`
- RTSP transport: TCP

Potem w ustawieniach encji kamery wyłącz „Preload stream”.

Obraz jest w HEVC (H.265). Jeśli przeglądarka lub aplikacja HA pokaże czarny ekran, zmień w `go2rtc.yaml` `#video=copy` na `#video=h264` (przekodowanie, więcej CPU) i `docker compose restart go2rtc`.

## Test (2026-11-09)

- Proxy bez deszyfrowania: 180 klatek w 12 s, bez błędów dekodowania, na klatce widać korytarz z datą i godziną.
- RTSP z `192.168.51.12:8554` (jak HA): HEVC 1920×1080, 150 klatek w 10 s, dźwięk AAC. Bez hasła lub ze złym hasłem: `401`.
- Po rozłączeniu klienta go2rtc i proxy nie mają procesu `ffmpeg`, więc nic nie trzyma połączenia z wizjerem.
- Odtwarzacz: bez hasła i ze złym hasłem `401`; `/api`, `/api/streams`, `/api/config`, `/api/frame.jpeg`, `/api/exit`, `/api/log` → `404`; `?src=exec:…` → `404`. HLS oddaje HEVC i AAC po ok. 16 s.
- Odtwarzacz w przeglądarce zacinał się na HEVC, choć źródło było równe (90 s, 1347 klatek, bez przerw, jedno połączenie z chmurą). Kafelek używa więc strumienia `drzwi_web`: H.264 1280×720, 15 kl./s, start ok. 16 s, ok. 12% jednego rdzenia tylko podczas oglądania. `drzwi_web` jest źródłem `exec:` z pliku konfiguracji (`#starttimeout=60`, wejście z `-timeout 60000000`), bo domyślne 5 s nie wystarcza na start wizjera. HA zostaje przy HEVC (`drzwi`).
- Paczki z chmury (2026-11-11): przez 60 s klatki przychodziły paczkami, 17–21 przerw po 2–4 s, także z `ffmpeg` proxy ustawionym na natychmiastowe wysyłanie (`-flush_packets 1`, `-max_interleave_delta 0`). Czyli przerwy robi chmura albo wizjer, nie proxy. Odtwarzacz w trybie MSE nie ma zapasu i staje przy każdej przerwie; tryb HLS nie działa, bo odtwarzacz zrywa websocket przed startem wizjera (~16 s).
- Bufor 5 s w `drzwi_web` (`tpad=start_duration=5` + `realtime`, dźwięk `adelay=5000` + `arealtime`, `-thread_queue_size 4096`): 75 s → 3 przerwy, najdłuższa 1,9 s, 15 kl./s. Obraz jest ~5 s za rzeczywistością, start ~25 s. Właściciel potwierdził płynny obraz w przeglądarce.
- Po ~1,5–2 min bufor i tak się wyczerpywał: chmura dostarcza obraz ~3% wolniej niż w czasie rzeczywistym (w 36 s przybyło 34,8 s obrazu). Dlatego `drzwi_web` gra z prędkością 0,95 (`setpts=PTS/0.95`, `atempo=0.95`): bufor powoli rośnie zamiast maleć, a spowolnienia nie widać.
- Sesja podglądu w chmurze kończy się sama po ~2–2,5 min (2026-11-11: 00:53:54 → 00:56:15, potem `502` i nowa sesja). To limit EZVIZ dla wizjera na baterii, nie do obejścia u nas: obraz znika na ~20 s i wraca sam.
- HA: kamera Generic `camera.hall_ezviz_wizjer` dodana; formularz HA czeka 30 s na pierwszy fragment, przy zimnym starcie wizjera bywa za mało (dodanie udało się za trzecim razem). Automatyczna strona obszaru odświeża miniaturę i budzi wizjer (3–6 połączeń na 2 min), więc encję trzeba ukryć (Encja widoczna: wył.).

## Plan B

Gdy proxy nie da obrazu z DP2C:

- [cloudcam](https://github.com/Bahrombekk/cloud-cam-viewer): podobne proxy z deszyfrowaniem kodem weryfikacyjnym.
- [bvis/ezviz-cloud-hass](https://github.com/bvis/ezviz-cloud-hass): tylko karta na pulpicie z odtwarzaczem w przeglądarce, bez encji `camera`. Wymaga konta deweloperskiego EZVIZ Open Platform (AppKey/AppSecret).

## Kopia i aktualizacje

- Kopia: `/opt/ezviz-proxy` (konfiguracja, `.env`, token) jest na dysku CT 101, więc w nocnym `vzdump`. Obraz da się zbudować od nowa z repo.
- Aktualizacje: Renovate otwiera PR dla obrazu bazowego Pythona (`Dockerfile`), pakietu `pyezvizapi` (`requirements.txt`) i go2rtc (`docker-compose.yml`). WUD pomija obraz budowany lokalnie (`wud.watch=false`), go2rtc śledzi. `ffmpeg` z Debiana odświeża się przy każdym przebudowaniu. Wdrożenie po scaleniu: `ssh pve-op app-deploy ezviz-proxy`; po zmianie `Dockerfile`, `entrypoint.sh` lub `requirements.txt` sam przebudowuje obraz ([`manifest.json`](manifest.json)). Renowacja tych PR-ów nie wdraża sama. System CT 101: `unattended-upgrades`.
- Wycofanie: `ssh pve-op app-rollback ezviz-proxy` cofa tylko ostatnie `app-deploy`, do 24 h, i odmawia, gdy któryś wdrożony plik od tego czasu się zmienił (wtedy ręcznie). Przywraca poprzednie wersje zmienionych plików (m.in. `Dockerfile`, `entrypoint.sh`, `requirements.txt`; plik dodany tym wdrożeniem usuwa) i po zmianie któregoś z tych trzech przebudowuje obraz. Później: PR, który cofa tylko treść plików i zostawia trzy wpisy `build` w [`manifest.json`](manifest.json), potem `app-deploy`; sam `git revert` zmiany, która dodała te wpisy, usunąłby je i obraz zostałby nieprzebudowany.
- Budowanie przy wycofaniu: pliki przywraca i usuwa przed budowaniem, więc buduje z zestawu sprzed wdrożenia; plik dodany tym wdrożeniem nie był w nim potrzebny (poza pierwszą instalacją, gdy nie ma do czego wracać). To nowy build (`--pull`, potrzebuje sieci: obraz bazowy, apt, PyPI), nie poprzedni obraz, więc może się nie udać. Wtedy kończy się „previous files restored, then failed: …”, a drugi raz `app-rollback` odmawia.
- Poprzedni obraz: przed `app-deploy`, który przebudowuje, zachowaj go: `ssh docker 'docker tag homelab/ezviz-proxy:local homelab/ezviz-proxy:pre-deploy'`. Gdy budowanie przy wycofaniu się nie uda (pliki są już przywrócone): `ssh docker 'docker tag homelab/ezviz-proxy:pre-deploy homelab/ezviz-proxy:local && cd /opt/ezviz-proxy && docker compose up -d --no-build ezviz-proxy'`, potem `python3 scripts/smoke/smoke.py ezviz-proxy`.
