# Wizjer EZVIZ DP2C — podgląd na żywo w Home Assistancie

[HOM-114](https://linear.app/pawel-linkshell-homelab/issue/HOM-114). Eksperyment: DP2C nie jest potwierdzony w pyEzvizApi (działają BC1 i HP2).

Wizjer „Białowieska” (CS-DP2C, SN `G75554220`, Wi-Fi 2.4 GHz, bateria, adres z puli DHCP) nie ma RTSP ani ONVIF (port `554` zamknięty). Obraz idzie tylko przez chmurę EZVIZ (protokół VTM), tak jak w aplikacji.

```
wizjer → chmura EZVIZ (VTM) → ezviz-proxy (pyezvizapi, MPEG-TS :8558, tylko sieć compose)
       → go2rtc (RTSP :8554 z hasłem, 192.168.51.12) → Home Assistant (kamera Generic + wbudowane go2rtc/WebRTC)
```

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/ezviz-proxy` (właściciel `claude`) |
| Strumień dla HA | `rtsp://ha:<hasło>@192.168.51.12:8554/drzwi` |
| Sekrety | `/opt/ezviz-proxy/.env` (600): kod weryfikacyjny wizjera, hasło RTSP; `data/ezviz_token.json` (600): token konta EZVIZ |
| Wzór | [artepe/ezviz-bc1-w2h-home-assistant](https://github.com/artepe/ezviz-bc1-w2h-home-assistant) |

## Ograniczenia

- **Tylko na żądanie.** Każde połączenie z proxy otwiera strumień w chmurze i budzi wizjer, a to zużywa baterię. go2rtc pobiera źródło tylko, gdy ktoś ogląda. Bez nagrywania 24/7 i bez Frigate.
- W HA: przy kamerze wyłącz „Preload stream”. Na pulpicie nie dawaj karty z automatycznym podglądem (`picture-entity`/`picture-glance` odświeżają miniaturę co 10 s i za każdym razem budzą wizjer). Używaj przycisku, który otwiera okno kamery.
- Proxy nie ma uwierzytelniania, więc nie publikuje portu. Z LAN dostępny jest tylko RTSP go2rtc z hasłem. Web UI i API go2rtc są wyłączone (pozwalają dodać źródło `exec:`, czyli uruchomić polecenie).
- Token konta EZVIZ w `data/` daje dostęp do wszystkich urządzeń na koncie.

## Wdrożenie

### 1. Katalog (raz)

`/opt` jest własnością roota. Agent przy włączonym dostępie do `pve` (`ssh pve 'sudo pct exec 101 -- sh -c "…"'`) albo właściciel w CT 101 (`pct enter 101`):

```bash
mkdir -p /opt/ezviz-proxy/data && chown -R claude:claude /opt/ezviz-proxy && chmod 700 /opt/ezviz-proxy/data
```

### 2. Agent (`ssh docker`)

Pliki z repo do `/opt/ezviz-proxy`: `Dockerfile`, `entrypoint.sh`, `requirements.txt`, `docker-compose.yml`, `go2rtc.yaml`, `.env.example` → `.env` (600) z `GO2RTC_RTSP_PASSWORD` z `openssl rand -hex 16`. Potem `docker compose build`.

### 3. Właściciel: logowanie i kod (raz)

Hasło do konta EZVIZ i kod weryfikacyjny wpisujesz sam, nie trafiają do czatu ani do repo:

```bash
cd /opt/ezviz-proxy
# token konta EZVIZ (region EU); przy pytaniu o kod MFA pyezvizapi poprosi o SMS/e-mail
read -r -p "Login EZVIZ (e-mail): " u; read -rs -p "Hasło EZVIZ: " p; echo
docker compose run --rm --entrypoint pyezvizapi ezviz-proxy -u "$u" -p "$p" --save-token devices status >/dev/null && echo OK
unset u p; chmod 600 data/ezviz_token.json
# kod weryfikacyjny z naklejki wizjera (6 wielkich liter) = klucz szyfrowania obrazu
read -rs -p "Kod weryfikacyjny wizjera: " k; echo
sed -i "s/^EZVIZ_MEDIA_KEY=.*/EZVIZ_MEDIA_KEY=$k/" .env && unset k
```

### 4. Agent: start i test

```bash
cd /opt/ezviz-proxy && docker compose up -d
# test bez HA (budzi wizjer na ~15 s)
docker compose run --rm -T --entrypoint ffprobe ezviz-proxy -v error -show_streams -rw_timeout 60000000 \
  "rtsp://ha:$(sed -n 's/^GO2RTC_RTSP_PASSWORD=//p' .env)@go2rtc:8554/drzwi"
```

Jeśli obraz jest zaszyfrowany (ffprobe nie widzi wideo albo `--decrypt-video` zgłasza błąd klucza), sprawdź kod w `.env`. Gdy nie pomaga: `EZVIZ_MEDIA_KEY=` puste, wtedy pyezvizapi pobiera klucz z chmury.

### 5. Właściciel: kamera w Home Assistancie

Ustawienia → Urządzenia i usługi → Dodaj integrację → **Generic Camera**:

- Still image URL: puste
- Stream source: `rtsp://ha:<hasło z .env>@192.168.51.12:8554/drzwi`
- RTSP transport: TCP

Potem w ustawieniach encji kamery wyłącz „Preload stream”.

## Plan B

Gdy proxy nie da obrazu z DP2C:

- [cloudcam](https://github.com/Bahrombekk/cloud-cam-viewer): podobne proxy z deszyfrowaniem kodem weryfikacyjnym.
- [bvis/ezviz-cloud-hass](https://github.com/bvis/ezviz-cloud-hass): tylko karta na pulpicie z odtwarzaczem w przeglądarce, bez encji `camera`. Wymaga konta deweloperskiego EZVIZ Open Platform (AppKey/AppSecret).

## Kopia i aktualizacje

- Kopia: `/opt/ezviz-proxy` (konfiguracja, `.env`, token) jest na dysku CT 101, więc w nocnym `vzdump`. Obraz da się zbudować od nowa z repo.
- Aktualizacje: Renovate otwiera PR dla obrazu bazowego Pythona (`Dockerfile`), pakietu `pyezvizapi` (`requirements.txt`) i go2rtc (`docker-compose.yml`). WUD pomija obraz budowany lokalnie (`wud.watch=false`), go2rtc śledzi. `ffmpeg` z Debiana odświeża się przy każdym przebudowaniu. Wdrożenie: [Aktualizacje, „Faza 4”](../../docs/aktualizacje.md), dla tego stosu `docker compose build --pull && docker compose up -d`. System CT 101: `unattended-upgrades`.
