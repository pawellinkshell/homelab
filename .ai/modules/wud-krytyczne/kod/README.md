# What's Up Docker w CT 109

[HOM-368](https://linear.app/pawel-linkshell-homelab/issue/HOM-368), część [HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359). WUD ze stosu `metryki` w CT 101 widzi tylko Dockera CT 101. Ten stos to osobny WUD w CT 109 `krytyczne`: sprawdza obrazy kontenerów CT 109 (po przenosinach Homepage, Gatus, Pocket ID…) i nic nie aktualizuje (bez triggerów). Obrazy aktualizuje Renovate, WUD tylko pokazuje stan.

| | |
|---|---|
| Gdzie | CT 109, `/opt/wud-krytyczne` (stos `wud-krytyczne`, `ssh pve-op app-deploy wud-krytyczne`) |
| Kontener | `wud-krytyczne` (`mem_limit` 192 MB) |
| Dostęp do Dockera | potrzeba `odczyt-obrazow`: sieć z pośrednikiem `docker-socket-proxy` (tylko odczyt: `CONTAINERS`, `IMAGES`, `INFO`, bez `POST`, bez portu) dokłada [`.ai/domains/wiring.yaml`](../../../domains/wiring.yaml). Sieć musi istnieć przed wdrożeniem ([HOM-2144](https://linear.app/pawel-linkshell-homelab/issue/HOM-2144)) |
| API | `http://192.168.51.26:8190/api/containers`, wymaga tokenu WUD z zakresem `read` |
| Konto WUD | `/opt/wud-krytyczne/wud.env` (chmod 600, wzór [`wud.env.example`](wud.env.example)), wartości z `openssl rand` na hoście, nie w repo |
| Odbiorca | `hoststats` w CT 109: `WUD_KRYTYCZNE_URL` (w `docker-compose.yml` stosu `homepage`) i `HOSTSTATS_WUD_KRYTYCZNE_TOKEN` w `/opt/homepage/.env`. Wiersze stosów z CT 109 trafiają do kafelka „Aplikacje” |
| Kopia | `wud-store` odtwarza się sam; CT 109 jest w nocnym `vzdump` |
| Aktualizacje | obraz WUD: Renovate, jak w stosie `homepage` |

## Uwaga

Port 8190 jest otwarty w LAN, bo CT 109 jest nieuprzywilejowany i nie ma `iptables`. Dane chroni token WUD (zakres `read`: nazwy kontenerów, obrazy, wersje). Ograniczenie do `192.168.51.12` wymaga firewalla PVE dla CT 109 (do ustalenia z właścicielem).

## Pierwsze wdrożenie

1. `ssh pve-op mkdir-app 109 wud-krytyczne`.
2. W CT 109 (`ssh krytyczne`): `/opt/wud-krytyczne/wud.env` według `wud.env.example` (hasło i sekret sesji z `openssl rand`, chmod 600).
3. `ssh pve-op app-deploy wud-krytyczne`.
4. Token `read` przez `POST /api/profile/tokens` (jak dla WUD w CT 101), zapis w `/opt/homepage/.env` w CT 109 jako `HOSTSTATS_WUD_KRYTYCZNE_TOKEN`, potem `ssh pve-op app-deploy homepage` (restart `hoststats`).
5. Kontrola: kafelek „Aplikacje” ma wiersz stosu „WUD (CT 109)” ze stanem ✅.

