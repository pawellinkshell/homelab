# Bramka podglądu dla agentów (CT 108 `bramka`, `192.168.51.25`)

Caddy, przez który agenci AI z CT 103 i CT 104 czytają Immich, Paperless, API Proxmoxa i (wstrzymane do HOM-247) Home Assistanta **bez możliwości zapisu**; narzędzia agenta nie dostają haseł. Od [HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309) bramka działa w osobnym CT bez konta agenta i bez `ssh`, więc agent nie odczyta jej danych logowania. Opis, adresy i klucze: [docs/bramka-podgladu.md](../../../../../docs/bramka-podgladu.md). Zadanie: [HOM-233](https://linear.app/pawel-linkshell-homelab/issue/HOM-233).

| Plik | Do czego |
|---|---|
| `Caddyfile` | porty 8200–8204, filtr metod, wstawianie danych logowania, log; 8205 sterowanie przeglądarką agentów, 8299 jej proxy (HOM-234); 8206 zmiany w HA (tylko CT 103, HOM-354) i jeden webhook HA powiadomień o PR-ach (`HA_WEBHOOK_PR`, HOM-1240); 8207 panel Homepage tylko do odczytu (HOM-554); 8208–8218 strony startowe 11 aplikacji bez danych logowania (fragment `podglad`, HOM-620) |
| `ha_admin.py` | kontener `ha-admin`: zmiany konfiguracji Home Assistant tylko z listy dozwolonych operacji (aliasy, nazwa i obszar encji, udostępnianie dla Assist, odczyt rejestrów i stanów; od HOM-357 włącz/wyłącz światło i „światło pomieszczenia”; od HOM-265 nowy obszar, obszar i nazwa urządzenia, panel „Dom”; od HOM-602 jedna stała automatyka `hom602_asus_listwa` włączająca listwę ASUS-a z webhooka i o 01:45, agent podaje tylko identyfikator webhooka; od HOM-20 ta sama operacja zapisuje też `hom020_asus_listwa_wylacz`: wyłączenie listwy z drugiego webhooka, odrzucane przez HA w oknie 01:40–05:00), WebSocket HA z tokenem administratora; log zmian `/var/log/bramka/ha-admin.log` (HOM-354) |
| `ha-admin` | polecenie agentów (tylko CT 103, z kopii repo, nic się nie instaluje): wysyła jedną dozwoloną operację do `ha_admin.py` przez port 8206 |
| `docker-compose.yml` | kontener `caddy` (tylko odczyt systemu plików, bez uprawnień) i `przegladarka` (Playwright MCP w sieci wewnętrznej bez wyjścia); porty na `192.168.51.25` |
| `bramka.service` | usługa systemd: `docker compose up` z `/usr/local/lib/bramka` i `/etc/bramka/bramka.env`; restart wczytuje nowy `.env` |
| `53bramka-docker` | `unattended-upgrades` aktualizuje też Dockera z `download.docker.com` |
| `manifest.json` | pliki dla `ssh pve-op deploy bramka` (z `origin/main`; bez `.env`) |
| `utworz-ct.sh` | jednorazowo na `pve` (root): tworzy CT 108, uruchamia `ct/setup.sh`, kopiuje `.env` z CT 101, włącza `unattended-upgrades` |
| `ct/setup.sh` | w CT: Docker z oficjalnego repozytorium, rotacja logów, wyłączony `ssh`, pliki i usługa |
| `.env.example` | nazwy zmiennych; wartości tylko w `/etc/bramka/bramka.env` (root, `0600`) |
| (poza repo bramki) | konto Paperlessa `bramka` (tylko `view_*`) tworzy skrypt `.ai/modules/paperless/kod/konto-podgladu.py` z `KONTO=bramka`, w CT 101 ([docs/bramka-podgladu.md](../../../../../docs/bramka-podgladu.md)) |

## Instalacja (raz)

Z CT 103 (konto `claude`), ścieżką 3 (`ssh pve-ask`, zatwierdza właściciel); skrypt działa jako root na `pve`:

```bash
cd ~/homelab && git fetch -q origin && git archive origin/main .ai/platform/engine/bramka/kod .ai/infra/updates/unattended-upgrades/kod | ssh pve-ask 'set -e; rm -rf /tmp/hom309; mkdir /tmp/hom309; tar -C /tmp/hom309 -xf -; sudo bash /tmp/hom309/.ai/platform/engine/bramka/kod/utworz-ct.sh; rm -rf /tmp/hom309 # HOM-309'
```

Skrypt kończy się listą kluczy z `bramka.env` (tylko „set”/„empty”, bez wartości) i sprawdzeniem `http://192.168.51.25:8200/zdrowie`. Gdy nie ma ani `bramka.env`, ani `.env` dawnej bramki w CT 101, skrypt zatrzymuje się i podaje, jak wpisać klucze przez `read -rs`.

## Zmiany i aktualizacje

- Zmiana plików w repo (klasa C, łączy właściciel): `ssh pve-op deploy-diff bramka`, potem `ssh pve-op deploy bramka`.
- Agent Beszela ([HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562)): `beszel-agent` na `192.168.51.25:45876` (tylko klucz huba z CT 109) i `beszel-proxy` (Docker tylko do odczytu, sieć wewnętrzna). Klucz: `/usr/local/lib/bramka/beszel-agent.env` (`KEY=`, 600, wzór `beszel-agent.env.example`, tworzy właściciel). Plik musi być w CT 108 **przed** `deploy bramka`: bez `KEY` agent kończy się błędem i restartuje w pętli, więc `up --wait` w `bramka.service` się nie udaje (wdrożenie i każdy restart bramki).
- Obrazy: PR-y Renovate (przypięte digesty), łączy właściciel. WUD nie widzi Dockera w CT 108.
- System i Docker: `unattended-upgrades`.
- Kopia: nocny `vzdump` (`all=1`).

Test: `python3 .ai/platform/services/smoke/kod/smoke.py bramka` (każda usługa: odczyt działa, zapis dostaje `403`).
Zmiany w HA: `python3 .ai/platform/engine/bramka/kod/test_ha_admin.py` (lista dozwolonych operacji, na podróbce HA), na żywo testy `ha-admin` w `smoke.py bramka`.
Przeglądarka: `python3 .ai/platform/services/smoke/kod/e2e.py` (strony usług przez przeglądarkę, próby wyjścia poza bramkę odrzucone).
