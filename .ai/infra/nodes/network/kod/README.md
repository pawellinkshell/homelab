# Adresy, aliasy i szybkie linki do usług

> **Stan:** 6 listopada 2026 r.  
> Adresy pochodzą z rozmowy i udostępnionych zrzutów. Linki otwierają panele lub usługi w przeglądarce; zalogowanie nadal wymaga sesji użytkownika. Nie dopisuję niepotwierdzonych adresów ani aliasów — brakujące pola mają `TODO: Uzupełnij`.

Przepływ nocnego backupu i kolejność działań: [diagram automatyzacji](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#kolejność-przebiegu-i-warunki-zakończenia).

## Szybkie linki do hostów Proxmox

| Host / zasób | Adres lub link |
|---|---|
| Lenovo PVE — panel | [Otwórz PVE Lenovo](https://pve.home:8006) |
| Lenovo PVE — węzeł `pve` | [Otwórz węzeł `pve`](https://pve.home:8006/#v1:0:=node%2Fpve) |
| Lenovo PVE — VM 100 Home Assistant | [Otwórz VM 100](https://pve.home:8006/#v1:0:=qemu%2F100) |
| Lenovo PVE — CT 101 Docker | [Otwórz CT 101](https://pve.home:8006/#v1:0:=lxc%2F101) |
| Lenovo PVE — CT 102 AdGuard | [Otwórz CT 102](https://pve.home:8006/#v1:0:=lxc%2F102) |
| Lenovo PVE — CT 103 Claude (agent) | [Otwórz CT 103](https://pve.home:8006/#v1:0:=lxc%2F103) |
| ASUS PVE — panel | [Otwórz PVE ASUS](https://192.168.51.14:8006) |
| ASUS PVE — węzeł `pbs` | [Otwórz węzeł `pbs`](https://192.168.51.14:8006/#v1:0:=node%2Fpbs) |
| ASUS PBS — panel | [Otwórz Proxmox Backup Server](https://192.168.51.14:8007) |

Odnośniki z fragmentem `#v1:0:=...` prowadzą bezpośrednio do zasobu PVE przez nawigację GUI, nie do REST API. Jeśli GUI po aktualizacji nie rozpozna fragmentu, użyj linku do panelu hosta z wiersza obok i wybierz zasób z drzewa. Nie tworzyłem niepotwierdzonego głębokiego linku do zawartości datastore PBS.

## Usługi homelabu

| Usługa | Host / identyfikator | Adres IP | Port | URL / alias klikalny | Stan |
|---|---|---|---:|---|---|
| Homepage (panel startowy) | Lenovo PVE, CT 109 `krytyczne`, `/opt/homepage` | `192.168.51.26` | `3000` | [Otwórz Homepage](https://lab.home:3000) | Z logowaniem (grupa `admin`): `https://lab.home:3000`. Port `3000` na `192.168.51.26` odpowiada tylko Caddy (`.24`) i bramce (`.25`), [HOM-621](https://linear.app/pawel-linkshell-homelab/issue/HOM-621) ([HOM-337](https://linear.app/pawel-linkshell-homelab/issue/HOM-337)). Konfiguracja w repo: `.ai/modules/homepage/kod/` |
| Panel „Dom” (Homepage rodziny) | Lenovo PVE, CT 109 `krytyczne`, `/opt/homepage` (stos Homepage, kontener `homepage-dom`) | `192.168.51.26` | `3001` | [Otwórz panel „Dom”](https://lab.home:3001) | Port opublikowany przez Docker tylko na `192.168.51.26`; HTTPS przez `lab.home` (CT 107); sam port odpowiada tylko Caddy, bramce i CT 101 ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)). Same skróty do aplikacji, bez danych; logowanie grupą `admin` lub `rodzina` po [HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317) ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)). Konfiguracja w repo: `.ai/modules/homepage/kod/dom/` |
| hoststats (raporty aktualizacji, podsumowanie dla panelu) | Lenovo PVE, CT 109 `krytyczne`, `/opt/homepage` | `192.168.51.26` | `8080` | — (API, nie strona) | Port opublikowany przez Docker tylko na `192.168.51.26`; HTTP. `POST /api/report/<host>` przyjmowany tylko z `192.168.51.10` i `.14`. Stan ASUS-a (PVE i PBS) względem okna backupu hoststats sam wysyła do Gatusa: `POST http://gatus:8080/api/v1/endpoints/<klucz>/external`, token `GATUS_ASUS_TOKEN` ([HOM-608](https://linear.app/pawel-linkshell-homelab/issue/HOM-608)); stary `GET /api/asus/dostepnosc/pve` i `/pbs` ([HOM-308](https://linear.app/pawel-linkshell-homelab/issue/HOM-308)) zostaje, ale nikt go już nie czyta. `GET /api/summary` czyta przeglądarka z otwartym Homepage (liczniki w menu). `GET /api/terminy/ha` czyta Home Assistant (`192.168.51.11`, czujniki terminów z dokumentów, [HOM-164](https://linear.app/pawel-linkshell-homelab/issue/HOM-164)). Konfiguracja w repo: `.ai/modules/homepage/kod/`; od [HOM-608](https://linear.app/pawel-linkshell-homelab/issue/HOM-608) wpycha wyniki ASUS-a do Gatusa (`POST http://gatus:8080/api/v1/endpoints/<klucz>/external`, token `GATUS_ASUS_TOKEN`); stare `GET /api/asus/dostepnosc/<pve|pbs>` zostaje, Gatus go nie używa |
| Home Assistant | Lenovo PVE, VM 100 `homeassistant` | `192.168.51.11`; Tailscale węzeł `ha` (stos `tailnet` w CT 101) | `80`; `443` (HTTPS w tailnecie) | [Otwórz Home Assistant](http://192.168.51.11) · alias [`ha.home`](http://ha.home) · [https://ha.tail5ef6d5.ts.net](https://ha.tail5ef6d5.ts.net) | Rezerwacja DHCP na routerze; HTTP na porcie 80 (8123 zamknięty). Adres w tailnecie działa po dodaniu zaufanego proxy `192.168.51.12` w HA (Ustawienia → System → Sieć → Serwer HTTP → Odwrotne proxy) ([HOM-296](https://linear.app/pawel-linkshell-homelab/issue/HOM-296)) |
| Immich | Lenovo PVE, CT 101 `docker` | `192.168.51.12` | `2283`; `443` (HTTPS w tailnecie) | [Otwórz Immich](http://192.168.51.12:2283) · alias [`immich.home`](http://immich.home:2283) · [https://immich.tail5ef6d5.ts.net](https://immich.tail5ef6d5.ts.net) | Port opublikowany przez Docker; HTTP. Aplikacja na iPhonie używa aliasu; poza domem węzeł `immich` (stos `tailnet`, [HOM-296](https://linear.app/pawel-linkshell-homelab/issue/HOM-296)) |
| Immich Power Tools | Lenovo PVE, CT 101 `docker` | `192.168.51.12` | `8001` | [Otwórz Immich Power Tools](http://192.168.51.12:8001) | Port opublikowany przez Docker; HTTP |
| FileBrowser Quantum | Lenovo PVE, CT 101 `docker` | `192.168.51.12` | `8090`; `443` (HTTPS w tailnecie) | [Otwórz File Browser](http://192.168.51.12:8090) · [https://pliki.tail5ef6d5.ts.net](https://pliki.tail5ef6d5.ts.net) | Port opublikowany przez Docker na `192.168.51.12`; HTTP w LAN, poza domem węzeł `pliki` (stos `tailnet`, [HOM-296](https://linear.app/pawel-linkshell-homelab/issue/HOM-296)); wgrywanie do `/mnt/crucial/media` ([HOM-97](https://linear.app/pawel-linkshell-homelab/issue/HOM-97), [HOM-100](https://linear.app/pawel-linkshell-homelab/issue/HOM-100)) |
| Vaultwarden | Lenovo PVE, CT 109 `krytyczne`, `/opt/vaultwarden` (od HOM-370) | Tailscale sidecar: `100.85.228.12` | `443` (HTTPS); w CT 109 także `127.0.0.1:8222` | [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net) | Dostępny wyłącznie przez Tailscale (MagicDNS); `127.0.0.1:8222` tylko tunelem SSH dla kont agentów ([HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134), [sejf dla agentów](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-agenci)); konta: właściciel i konta agentów |
| Navidrome | Lenovo PVE, CT 101 `docker`, `/opt/navidrome` | `192.168.51.12`; Tailscale sidecar `music` | `4533`; `443` (HTTPS w tailnecie) | [Otwórz Navidrome](http://192.168.51.12:4533) · [https://music.tail5ef6d5.ts.net](https://music.tail5ef6d5.ts.net) | Port opublikowany przez kontener Navidrome na `192.168.51.12` (działa też bez Tailscale); poza domem przez sidecar Tailscale; własne logowanie ([HOM-98](https://linear.app/pawel-linkshell-homelab/issue/HOM-98)) |
| Jellyfin | Lenovo PVE, CT 101 `docker`, `/opt/jellyfin` | `192.168.51.12`; Tailscale sidecar `movies` | `8096`; `443` (HTTPS w tailnecie) | [Otwórz Jellyfin](http://192.168.51.12:8096) · [https://movies.tail5ef6d5.ts.net](https://movies.tail5ef6d5.ts.net) | Port opublikowany przez kontener Jellyfin na `192.168.51.12` (działa też bez Tailscale); poza domem przez sidecar Tailscale; własne logowanie ([HOM-99](https://linear.app/pawel-linkshell-homelab/issue/HOM-99)) |
| Paperless-ngx (dokumenty) | Lenovo PVE, CT 101 `docker`, `/opt/paperless` | `192.168.51.12`; Tailscale sidecar `docs` | `8000`; `443` (HTTPS w tailnecie) | [Otwórz Paperless](http://192.168.51.12:8000) · [https://docs.tail5ef6d5.ts.net](https://docs.tail5ef6d5.ts.net) | Port opublikowany przez kontener Paperlessa na `192.168.51.12` (działa też bez Tailscale); poza domem przez sidecar Tailscale; własne logowanie; dokumenty w `/mnt/crucial/dokumenty` ([HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105)) |
| Paperless MCP (dokumenty dla agentów Claude) | Lenovo PVE, CT 101 `docker`, `/opt/paperless` (kontener `mcp`) | `192.168.51.12` | `8130` | `http://192.168.51.12:8130/mcp` (dla agentów) · [stan](http://192.168.51.12:8130/health) | Port opublikowany na `192.168.51.12`; HTTP, tylko LAN, bez Tailscale; każdy klient z własnym tokenem (bez tokenu `401`), tylko odczyt ([HOM-165](https://linear.app/pawel-linkshell-homelab/issue/HOM-165), [Dokumenty](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/paperless/kod/README.md#claude-i-dokumenty)) |
| Bramka podglądu dla agentów | Lenovo PVE, CT 108 `bramka` | `192.168.51.25` | `8200` (stan), `8201` Immich, `8202` Paperless, `8203` PVE Lenovo, `8204` Home Assistant, `8205` przeglądarka agentów (MCP), `8206` zmiany w Home Assistant (tylko CT 103), `8207` panel Homepage (podgląd dla przeglądarki agentów), `8208`–`8218` strony startowe 11 aplikacji bez danych logowania (testy e2e, [HOM-620](https://linear.app/pawel-linkshell-homelab/issue/HOM-620)) | [stan](http://192.168.51.25:8200/zdrowie) · dla agentów `http://192.168.51.25:820x` z tokenem | HTTP, tylko LAN; wpuszcza tylko CT 103 i CT 104 z tokenem agenta, przepuszcza tylko odczyt (wyjątek: `8206`, zmiany w HA z listy dozwolonych operacji, [HOM-354](https://linear.app/pawel-linkshell-homelab/issue/HOM-354)); dane logowania w osobnym CT bez dostępu agenta ([HOM-233](https://linear.app/pawel-linkshell-homelab/issue/HOM-233), [HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309), [Bramka podglądu](../../../../platform/engine/bramka/kod/README.md#bramka-podglądu-dla-agentów)) |
| Firefly III (finanse) | Lenovo PVE, CT 101 `docker`, `/opt/firefly` | `192.168.51.12`; Tailscale sidecar `finanse` | `8100` (Firefly III); `443` i `8443` (HTTPS w tailnecie; `8443` = Data Importer) | [Otwórz Firefly III](http://192.168.51.12:8100) · [Import](https://finanse.tail5ef6d5.ts.net:8443) | Port `8100` opublikowany na `192.168.51.12` przez nakładkę nginx `nakladka` (kolumna „Dokument”, [HOM-225](https://linear.app/pawel-linkshell-homelab/issue/HOM-225)); Data Importer tylko przez sidecar Tailscale, bez portu w LAN ([HOM-150](https://linear.app/pawel-linkshell-homelab/issue/HOM-150)); Firefly III ma własne logowanie; dane w `/opt/firefly` ([HOM-124](https://linear.app/pawel-linkshell-homelab/issue/HOM-124), [Finanse domowe](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/README.md#finanse-domowe)) |
| Zdrowie (Grafana) | Lenovo PVE, CT 101 `docker`, `/opt/zdrowie` | `192.168.51.12`; Tailscale sidecar `zdrowie` | `8150`; `443` (HTTPS w tailnecie) | [Otwórz Grafanę](http://192.168.51.12:8150) · `https://zdrowie.tail5ef6d5.ts.net` | Port opublikowany na `192.168.51.12`; poza domem tylko przez Tailscale (bez Funnel); logowanie `admin`; InfluxDB bez portu na zewnątrz ([Zdrowie](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/zdrowie/kod/README.md), [HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278)) |
| Beszel (monitoring kontenerów) | Lenovo PVE, CT 109 `krytyczne`, `/opt/homepage` (stos Homepage) | `192.168.51.26` | `8160`; `443` (HTTPS w tailnecie) | [Otwórz Beszel](http://192.168.51.26:8160) · [https://kontenery.tail5ef6d5.ts.net](https://kontenery.tail5ef6d5.ts.net) | Port opublikowany na `192.168.51.26`; poza domem węzeł `kontenery` (stos `tailnet`, [HOM-296](https://linear.app/pawel-linkshell-homelab/issue/HOM-296)); własne logowanie; agenty w CT 101 (`192.168.51.12:45876`), CT 108 (`192.168.51.25:45876`), CT 110 (`192.168.51.27:45876`) i w CT 109 przez sieć Dockera (bez portu); przyjmują tylko klucz huba, Docker tylko przez `docker-socket-proxy` ([HOM-249](https://linear.app/pawel-linkshell-homelab/issue/HOM-249), [Monitoring](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/homepage/kod/README.md#beszel-i-gatus-hom-249)) |
| Gatus (dostępność usług) | Lenovo PVE, CT 109 `krytyczne`, `/opt/homepage` (stos Homepage) | `192.168.51.26` | `8170`; `443` (HTTPS w tailnecie) | [Otwórz Gatus](http://192.168.51.26:8170) · [https://status.tail5ef6d5.ts.net](https://status.tail5ef6d5.ts.net) | Port opublikowany na `192.168.51.26`; poza domem węzeł `status` (stos `tailnet`, [HOM-296](https://linear.app/pawel-linkshell-homelab/issue/HOM-296)); bez logowania, tylko odczyt (konfiguracja z repo) ([HOM-249](https://linear.app/pawel-linkshell-homelab/issue/HOM-249), [Monitoring](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/homepage/kod/README.md#beszel-i-gatus-hom-249)) |
| Metryki stosów CT 101 (zbieracz) | Lenovo PVE, CT 101 `docker`, `/opt/metryki` | `192.168.51.12` | `8180` | — (API, nie strona): `http://192.168.51.12:8180/metrics` · [stan](http://192.168.51.12:8180/zdrowie) | Port opublikowany na `192.168.51.12`; HTTP, tylko LAN, bez logowania i bez sekretów (liczby i nazwy kontenerów, stosów i katalogów danych); czyta go magazyn metryk w CT 109 ([HOM-360](https://linear.app/pawel-linkshell-homelab/issue/HOM-360), [Monitoring](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/metryki/kod/README.md#metryki-stosow)) |
| Langfuse (ślady pracy agentów LLM) | Lenovo PVE, CT 110 `langfuse`, `/opt/langfuse` | `192.168.51.27` | `3000` | [Otwórz Langfuse](http://192.168.51.27:3000) | Tylko LAN; import sesji CT 103 co 10 min ([HOM-519](https://linear.app/pawel-linkshell-homelab/issue/HOM-519), [opis](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/langfuse/kod/README.md#langfuse-agenci)) |
| Wiedza agentów (karty OKF) | Lenovo PVE, CT 101 `docker`, `/opt/wiedza` | `192.168.51.12` | `8175` | [https://lab.home:8175](https://lab.home:8175) | Port opublikowany na `192.168.51.12`; HTTP tylko dla Caddy, bramki i CT 109 (zapora CT 101, [HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)), dla ludzi `https://lab.home:8175` z jednym logowaniem (grupa `admin`). Statyczna strona (nginx, tylko odczyt) z kart wiedzy agentów z repo; buduje ją CT 103 co 30 min ([HOM-453](https://linear.app/pawel-linkshell-homelab/issue/HOM-453), [opis](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/wiedza/kod/README.md)) |
| Pliki stanu CT 101 dla `hoststats` (`metryki-stan`) | Lenovo PVE, CT 101 `docker`, `/opt/metryki` | `192.168.51.12` | `8185` | — (API, nie strona): [stan](http://192.168.51.12:8185/zdrowie) | Port opublikowany na `192.168.51.12`; HTTP. `GET /stan.json` (stan poczty, banku, terminów, zrzutów i zdrowia, tylko pliki z listy) dostaje wyłącznie `192.168.51.26`; `hoststats` w CT 109 trzyma kopię co 60 s ([HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)) |
| WUD (What's Up Docker, nowe obrazy) | Lenovo PVE, CT 101 `docker`, `/opt/metryki` (stos metryki) | `192.168.51.12` | `8190` | — (API dla `hoststats`) | Port opublikowany na `192.168.51.12`; HTTP. Czyta Dockera CT 101 przez `docker-socket-proxy` (tylko odczyt); `hoststats` pyta go z tokenem tylko do odczytu ([HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)) |
| Agent Beszela | Lenovo PVE, CT 101 `docker`, `/opt/metryki` (stos metryki) | `192.168.51.12` | `45876` | — (SSH dla huba Beszela) | Port opublikowany na `192.168.51.12`; łączy się z nim tylko hub Beszela z CT 109 (klucz w `beszel-agent.env`) ([HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)) |
| Agent Beszela | Lenovo PVE, CT 108 `bramka`, `/usr/local/lib/bramka` (stos bramka) | `192.168.51.25` | `45876` | — (SSH dla huba Beszela) | Port opublikowany na `192.168.51.25`; tylko hub Beszela z CT 109 (klucz w `beszel-agent.env`), Docker przez `docker-socket-proxy` ([HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562)) |
| Agent Beszela | Lenovo PVE, CT 110 `langfuse`, `/opt/langfuse` (stos langfuse) | `192.168.51.27` | `45876` | — (SSH dla huba Beszela) | Port opublikowany na `192.168.51.27`; tylko hub Beszela z CT 109 (klucz w `beszel-agent.env`), Docker przez `docker-socket-proxy` ([HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562)) |
| Agent Beszela | Lenovo PVE, CT 109 `krytyczne`, `/opt/homepage` (stos Homepage) | — (bez portu w LAN) | `45876` tylko w sieci Dockera | — | Hub i agent w jednym stosie, hub łączy się z `beszel-agent:45876`; Docker przez `docker-socket-proxy` ([HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562)) |
| WUD CT 109 (stan obrazów) | CT 109 `krytyczne`, `/opt/wud-krytyczne` | `192.168.51.26` | `8190` | — | API za tokenem, nie strona; czyta je `hoststats` z CT 109 dla kafelka „Aplikacje” ([HOM-368](https://linear.app/pawel-linkshell-homelab/issue/HOM-368), [opis](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/wud-krytyczne/kod/README.md)) |
| Spliit (rozliczenia) | Lenovo PVE, CT 101 `docker`, `/opt/spliit` | `192.168.51.12`; Tailscale sidecar `rozliczenia` | `8120`; `443` (HTTPS w tailnecie) | [Otwórz Spliit](https://lab.home:8120) · [https://rozliczenia.tail5ef6d5.ts.net](https://rozliczenia.tail5ef6d5.ts.net) | Port `8120` publikuje kontener `nakladka` (nginx przed Spliit, podaje też zdjęcia paragonów, [HOM-336](https://linear.app/pawel-linkshell-homelab/issue/HOM-336)); poza domem i dla partnerki przez sidecar Tailscale (po zalogowaniu węzła); w domu z logowaniem pod `lab.home`, port `8120` tylko dla Caddy, bramki i CT 109 ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)); przez tailnet bez logowania; dane w `/opt/spliit` ([HOM-155](https://linear.app/pawel-linkshell-homelab/issue/HOM-155), [Finanse domowe](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/README.md#rozliczenia-z-partnerką-spliit)) |
| Logowanie (Pocket ID) | Lenovo PVE, CT 109 `krytyczne`, `/opt/pocket-id` (od HOM-370) | `192.168.51.26`; wejście przez Caddy `lab.home` (`192.168.51.24`) | `1411` | `https://lab.home:1411` | Używaj tylko adresu `https://lab.home:1411`: passkeye są przypisane do nazwy `lab.home` i nie działają przez `http://`; port `1411` na `192.168.51.26` jest dla Caddy i testu zdrowia (`/healthz`); bez Tailscale sidecara (poza domem przez trasę `pve`) ([HOM-231](https://linear.app/pawel-linkshell-homelab/issue/HOM-231), [opis](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/pocket-id/kod)) |
| Jedno logowanie (oauth2-proxy, forward auth) | Lenovo PVE, CT 109 `krytyczne`, `/opt/pocket-id` (profil `sso`) | `192.168.51.26`; wejście przez Caddy `lab.home` (`192.168.51.24`) | `4180` | `https://lab.home:4180` | Zasłania Spliit, wizjer, panel „Dom”, Wiedzę i panel admina pod `lab.home` ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)); `/ping` dla Gatusa i smoke; port `4180` na `192.168.51.26` tylko dla Caddy (`/oauth2/auth`); powrót z Pocket ID na `https://lab.home:4180/oauth2/callback` ([HOM-232](https://linear.app/pawel-linkshell-homelab/issue/HOM-232), [opis](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/pocket-id/kod/README.md#jedno-logowanie-forward-auth)) |
| Wymiana plików (FileBrowser „wymiana”) | Lenovo PVE, CT 101 `docker`, `/opt/wymiana` | Tailscale sidecar `wymiana` (**Funnel: publicznie w internecie**) | `443` (HTTPS przez Funnel); `8140` tylko na `127.0.0.1` w CT 101 | [https://wymiana.tail5ef6d5.ts.net](https://wymiana.tail5ef6d5.ts.net) | Jedyna usługa wystawiona przez Tailscale Funnel (zgoda właściciela 2026-11-14, tylko ta instancja); bez portu w LAN i bez przekierowania na routerze; widzi tylko `/mnt/crucial/wymiana`; linki z hasłem i terminem, pliki znikają po 30 dniach ([HOM-257](https://linear.app/pawel-linkshell-homelab/issue/HOM-257), [opis](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/wymiana/kod)) |
| Poczta — webmail (archiwum) | Lenovo PVE, CT 101 `docker`, `/opt/poczta` | `192.168.51.12`; Tailscale sidecar `poczta` | `8110`; `443` (HTTPS w tailnecie) | [Otwórz webmail](http://192.168.51.12:8110) · [https://poczta.tail5ef6d5.ts.net](https://poczta.tail5ef6d5.ts.net) | Port opublikowany przez nginx (Roundcube) na `192.168.51.12` (działa też bez Tailscale); poza domem przez sidecar Tailscale (po zalogowaniu węzła); własne logowanie; IMAP Dovecota tylko w wewnętrznej sieci Dockera, bez portu ([HOM-136](https://linear.app/pawel-linkshell-homelab/issue/HOM-136), [Poczta](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/poczta/kod/README.md#webmail-i-wyszukiwanie)) |
| go2rtc — wizjer EZVIZ (odtwarzacz) | Lenovo PVE, CT 101 `docker`, `/opt/ezviz-proxy` | `192.168.51.12` | `1984` | [odtwarzacz](https://lab.home:1984/stream.html?src=drzwi_web) | Port opublikowany przez Docker na `192.168.51.12`; port tylko dla Caddy, bramki i CT 109 ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)); odtwarzacz WWW z hasłem (użytkownik `wizjer`), tylko ścieżki odtwarzacza; RTSP tylko wewnątrz kontenera, bez dostępu dla Home Assistanta ([HOM-1422](https://linear.app/pawel-linkshell-homelab/issue/HOM-1422)); źródło: proxy pyezvizapi bez portu na zewnątrz ([HOM-114](https://linear.app/pawel-linkshell-homelab/issue/HOM-114)) |
| Asystent głosowy (Piper, Speech-to-Phrase) | Lenovo PVE, CT 101 `docker`, `/opt/glos` | `192.168.51.12` | `10200` Piper (tekst na mowę), `10300` Speech-to-Phrase (mowa na tekst) | — (bez WWW, protokół Wyoming dla Home Assistanta); opis: [.ai/modules/glos/kod](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/glos/kod/README.md) | Porty opublikowane na `192.168.51.12`; Wyoming bez hasła, tylko LAN, bez Tailscale; łączy się z nimi Home Assistant (VM 100) i test `smoke glos` z CT 103 ([HOM-259](https://linear.app/pawel-linkshell-homelab/issue/HOM-259)) |
| Pytania do Claude'a (API Ollamy, Whisper) | Lenovo PVE, CT 101 `docker`, `/opt/pytania` | `192.168.51.12` | `11434` Claude udający Ollamę (HTTP, JSON), `10301` Parakeet v3 w obrazie wyoming-whisper (mowa na tekst, Wyoming) | — (bez WWW, integracje Ollama i Wyoming w Home Assistancie; stan na kafelku „Stan modułów”); opis: [.ai/modules/pytania/kod](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/pytania/kod/README.md) | Porty opublikowane na `192.168.51.12`; bez hasła, tylko LAN, bez Tailscale; łączy się z nimi Home Assistant (VM 100) i test `smoke pytania` (Whisper z CT 103, lista modeli przez bramkę `/zdrowie/pytania`, bez pytań); limit 30 pytań do Claude'a na dobę ([HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315)) |
| Archiwum poczty (mbsync) | Lenovo PVE, CT 101 `docker`, `/opt/poczta` | — | — | — (bez WWW; stan na kafelku „Stan modułów”) | Tylko połączenia wychodzące: IMAPS (993) do WP, Gmaila i Microsoftu, HTTPS do OpenRouter (Jev, odsiew) i HTTP do webhooka Home Assistanta `192.168.51.11` (raport, [HOM-135](https://linear.app/pawel-linkshell-homelab/issue/HOM-135)); poczta w `/mnt/crucial/poczta`, opis: [Poczta](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/poczta/kod/README.md#opis-dla-wlasciciela-hom-123) ([HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123)) |
| AdGuard | Lenovo PVE, CT 102 `adguard` | `192.168.51.13` | `80` | [Otwórz AdGuard Home](http://192.168.51.13) · alias [`adguard.home`](http://adguard.home) | Rezerwacja DHCP na routerze; panel HTTP z logowaniem |
| claude-usage (zużycie Claude) | Lenovo PVE, CT 103 `claude` | `192.168.51.15` | `8770` | [usage.json](http://192.168.51.15:8770/usage.json), [smoke.json](http://192.168.51.15:8770/smoke.json), [tasks.json](http://192.168.51.15:8770/tasks.json), [zasoby.json](http://192.168.51.15:8770/zasoby.json) (API, nie strona) | `claude-usage-http.service`, HTTP tylko w LAN; pliki dla kafelków „Claude — limity” i „Testy działania” na Homepage, bez tokenów ([HOM-94](https://linear.app/pawel-linkshell-homelab/issue/HOM-94), [HOM-174](https://linear.app/pawel-linkshell-homelab/issue/HOM-174)); `tasks.json`: koszt zadań HOM dla raportu `agent-eval` ([HOM-175](https://linear.app/pawel-linkshell-homelab/issue/HOM-175)); `zasoby.json`: obciążenie CT 103 dla kafelka i Gatusa ([HOM-544](https://linear.app/pawel-linkshell-homelab/issue/HOM-544)) |
| claude-gate (przełącznik dostępu agenta) | Lenovo PVE, host `pve` | `192.168.51.10` | `8765` | API dla Homepage (Agenci → Claude); bez interfejsu WWW | Tylko LAN/Tailscale; zmiany wymagają hasła właściciela |
| Proxmox VE — Lenovo | Host Lenovo, węzeł `pve` | `192.168.51.10` | `8006` | [https://pve.home:8006](https://pve.home:8006) | Potwierdzony panel i alias `pve.home`; logowanie `root@pam` z 2FA TOTP |
| Proxmox VE — ASUS | Host ASUS, węzeł `pbs` | `192.168.51.14` | `8006` | [https://192.168.51.14:8006](https://192.168.51.14:8006) | Potwierdzony panel; bez aliasu DNS (sprawdzone 2026-11-06) |
| Proxmox Backup Server | ASUS, usługa PBS | `192.168.51.14` | `8007` | [https://192.168.51.14:8007](https://192.168.51.14:8007) | Potwierdzony panel; bez aliasu DNS (sprawdzone 2026-11-06) |
| Kopia iPhone'a (libimobiledevice, usbmuxd) | ASUS PVE, CT 201 `iphone-kopia` | `192.168.51.18` | — | Bez WWW; opis: [README modułu iphone-kopia](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/iphone-kopia/kod/README.md) | Tylko w oknach ASUS-a (wieczór i noc). Telefon podłączony kablem USB do ASUS-a, widoczny przez `usbmuxd` ([HOM-1980](https://linear.app/pawel-linkshell-homelab/issue/HOM-1980)); dane na WD12 w `/mnt/datastore/wd12/iphone-kopia` ([HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120)) |
| Dysk sieciowy (Samba) | Lenovo PVE, CT 106 `nas`, dysk HDD 750 GB `/mnt/szybki` | `192.168.51.23` · `nas.home` | `445` (SMB3, tylko LAN i Tailscale przez router podsieci) | `smb://nas.home` (macOS, iOS Pliki), `\\nas.home` (Windows); opis: [.ai/infra/compute/nas/kod](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/nas/kod) | Udziały `wspolne`, `prywatne-pawel`, `prywatne-wiktoria`; konto i hasło na osobę, bez gościa ([HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281)) |

## Porty bez logowania

Przegląd repo z 25.12.2026 ([HOM-1940](https://linear.app/pawel-linkshell-homelab/issue/HOM-1940)), bez sondowania portów. Porty spoza tej listy mają własne logowanie, token albo klucz, albo nie są wystawione do sieci.

**Zamykane** (po instalacji reguł z [CT 101](../../../compute/docker/kod/README.md) i [CT 109](../../../compute/krytyczne/kod/README.md); aplikacje zostają pod `https://lab.home:<port>` z logowaniem): `192.168.51.12:8120` (Spliit), `:1984` (wizjer), `:8175` (Wiedza agentów), `192.168.51.26:3001` (panel „Dom”). Panel admina `:3000` zamknięty wcześniej ([HOM-621](https://linear.app/pawel-linkshell-homelab/issue/HOM-621)).

**Zostają otwarte:**

| Adres | Co | Dlaczego zostaje |
|---|---|---|
| `192.168.51.26:8080`, `https://lab.home:8080` | hoststats | Czytają go Home Assistant, raporty aktualizacji i panel; `POST /api/report/<host>` przyjmowany tylko z `.10` i `.14` |
| `192.168.51.26:8170` | Gatus (dostępność usług) | Tylko stan usług; w repo nie ma konfiguracji logowania |
| `192.168.51.12:8180` | metryki stosów | Czytane przez automaty, same liczby o kontenerach |
| `192.168.51.12:8185` | pliki stanu dla `hoststats` | `/stan.json` odpowiada tylko `.26`, dla reszty zostaje `/zdrowie` |
| `192.168.51.12:10200`, `:10300`, `:10301`, `:11434` | głos i pytania | Protokoły integracji Home Assistanta, które nie mają logowania |
| `192.168.51.12:8001`, `https://lab.home:8001` | Immich Power Tools | Zostaje świadomie: `lab.home:8001` nie ma jednego logowania, więc zamknięcie portu nie dodałoby żadnego. Czy aplikacja ma własne konta, nie jest potwierdzone ([README Pocket ID](../../../../modules/pocket-id/kod/README.md): klucz administratora Immicha; karta modułu: konto Immicha); sprawdzenie i logowanie: [HOM-2040](https://linear.app/pawel-linkshell-homelab/issue/HOM-2040) |
| `192.168.51.15:8090` | panel `merge-guard` | Tylko odczyt, tylko sieć domowa ([HOM-813](https://linear.app/pawel-linkshell-homelab/issue/HOM-813)) |
| `192.168.51.15:8770` | `claude-usage` | Pliki dla kafelków i sond, bez tokenów |
| `192.168.51.10:8765`, `https://lab.home:8765` | claude-gate (odczyt stanu) | Zmiany wymagają hasła właściciela |
| `192.168.51.25:8200`, `:8205` (`/zdrowie`) | bramka podglądu | Sam stan bramki; dane wymagają tokenu agenta |
| `lab.home` `:80` i `:443` | certyfikat główny i spis adresów | Bez danych z aplikacji |
| ścieżki health (`8100`, `8130`, `8160`, `1411`, `4180`, Langfuse `3000`) | sondy Gatusa | Zwracają tylko stan |

## Infrastruktura i transfer

| Element | Host / interfejs | Adres / alias | URL |
|---|---|---|---|
| Router ASUS RT-AX89X | Brama sieci lokalnej, serwer DHCP, zapasowy DNS; stan na kafelku Homepage (strona Infrastruktura, grupa „Sieć”) | `192.168.51.1`; `router.asus.com` (rozwiązuje tylko DNS routera, nie AdGuard) | [http://192.168.51.1](http://192.168.51.1) · HTTPS [https://192.168.51.1:8443](https://192.168.51.1:8443) |
| Agent Claude Code | Lenovo PVE, CT 103 `claude` | `192.168.51.15` (statycznie w PVE + rezerwacja na routerze) | Dostęp do agenta przez Remote Control. Panel `merge-guard` tylko do odczytu, bez logowania, tylko w LAN: [http://192.168.51.15:8090](http://192.168.51.15:8090) ([HOM-813](https://linear.app/pawel-linkshell-homelab/issue/HOM-813), [opis](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/merge-guard/kod)). Port `8091`: usługa roota `merge-guard-rundy` z własną stroną „Dodaj rundy” (kod TOTP), panel tylko do niej linkuje ([HOM-1011](https://linear.app/pawel-linkshell-homelab/issue/HOM-1011), [opis](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/merge-guard-rundy/kod)). Opis: [Lenovo PVE](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md#agent-claude-code-ct-103) |
| Orca (zadania agentów) | Lenovo PVE, CT 104 `orca` | `192.168.51.16` | `80` (Caddy z hasłem → tylko `/orca/*`, rejestr przebiegów Orca `127.0.0.1:4322`, reszta 404) | [http://orca.home](http://orca.home) · Tailscale [https://orca.tail5ef6d5.ts.net](https://orca.tail5ef6d5.ts.net) | Rejestr nie ma własnego logowania — basic auth w Caddy ([HOM-60](https://linear.app/pawel-linkshell-homelab/issue/HOM-60)); obie drogi wymagają hasła; wyjątek: `/orca/zdrowie` (zdrowie serwera i rejestru Orca dla Homepage i Gatus, bez danych, [HOM-1106](https://linear.app/pawel-linkshell-homelab/issue/HOM-1106)). Opis: [Lenovo PVE](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md#orca-ct-104) |
| Runner GitHub Actions (CI) | Lenovo PVE, CT 105 `gh-runner` | `192.168.51.17` | — | [Runnery w GitHubie](https://github.com/pawellinkshell/homelab/settings/actions/runners) | Bez portów przychodzących: runner sam łączy się z GitHubem (HTTPS, wychodząco); nftables blokuje sieć domową i Tailscale ([HOM-212](https://linear.app/pawel-linkshell-homelab/issue/HOM-212)). Opis: [Lenovo PVE](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md#runner-github-actions-ct-105) |
| HTTPS w domu — reverse proxy z własnym CA | Lenovo PVE, CT 107 `lab` (Caddy) | `192.168.51.24` · `lab.home` | `80` (certyfikat główny, przekierowanie), `443` i porty usług (HTTPS) | [https://lab.home](https://lab.home) (spis adresów) · certyfikat [http://lab.home/homelab-ca.crt](http://lab.home/homelab-ca.crt) | Usługa pod `https://lab.home:<ten sam port co dotąd>`, np. Immich `https://lab.home:2283`; stare adresy działają dalej. Certyfikat główny „Homelab CA (lab.home)” trzeba raz zainstalować na urządzeniu; podpisuje tylko nazwy `*.home` i adresy `192.168.51.0/24` ([HOM-230](https://linear.app/pawel-linkshell-homelab/issue/HOM-230), [opis](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/compute/lab/kod)) |
| WoL — broadcast LAN | Lenovo nadaje do sieci lokalnej | `192.168.51.255`, UDP `9` | Nie jest usługą HTTP |
| ASUS WoL NIC | `nic0`, MAC `10:c3:7b:1b:fa:6a` | IP hosta: `192.168.51.14` | [Panel PVE ASUS](https://192.168.51.14:8006) |
| Dysk Crucial X9 Pro | Lenovo PVE | `/mnt/crucial`; dane Immicha: `/mnt/crucial/immich` | Lokalny zasób — bez URL |
| Datastore PBS `wd12` | ASUS PBS | `/mnt/datastore/wd12`; UUID `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5` | [Panel PBS](https://192.168.51.14:8007) → wybierz datastore `wd12` |

## Adresacja sieci `192.168.51.0/24`

Reguła potwierdzona przez właściciela 2026-11-06:

| Zakres | Przeznaczenie |
|---|---|
| `192.168.51.1` | Router ASUS RT-AX89X: brama i serwer DHCP |
| `192.168.51.2`–`.99` | Serwery i usługi homelabu. Każdy adres ma rezerwację DHCP na routerze |
| `192.168.51.100`–`.254` | Pula DHCP dla pozostałych urządzeń (telefony, laptopy, IoT) |
| `192.168.51.255` | Broadcast (m.in. WoL ASUS-a) |

DHCP rozdaje dwa serwery DNS: **AdGuard (`192.168.51.13`)** i **router (`192.168.51.1`)**. Domena wyszukiwania to `home`. Router jest zapasem: gdy Lenovo (a z nim AdGuard) padnie, urządzenia domowe dalej mają internet — patrz [DNS i aliasy](#dns-i-aliasy-home).

### Nowy adres statyczny

1. Weź pierwszy wolny adres z zakresu `.16`–`.99` według mapy poniżej.
2. Sprawdź, czy jest naprawdę wolny: nie ma go na liście rezerwacji routera i nikt w sieci go nie używa (np. `ip neigh` po próbie połączenia, odpowiedź ARP).
3. Dodaj rezerwację na routerze (LAN → DHCP → ręcznie przydzielone adresy) dla MAC-a karty sieciowej gościa.
4. Dopisz wiersz do mapy w tym dokumencie w tym samym PR co zmianę konfiguracji.

Tak samo dla gości PVE z `ip=dhcp` i z adresem ustawionym statycznie w PVE: rezerwacja jest obowiązkowa w obu przypadkach. Adresów z puli `.100`–`.254` nie używaj dla usług.

### Mapa adresów

| Adres | Host / gość | MAC | Nazwa na routerze | Uwagi |
|---|---|---|---|---|
| `.1` | Router ASUS RT-AX89X | — | — | Panel [http://192.168.51.1](http://192.168.51.1) |
| `.2`–`.9` | — | — | — | Wolne, nieprzydzielane; nowe adresy bierz z `.16`–`.99` |
| `.10` | Lenovo PVE `pve` | `E8:6A:64:29:21:C1` | `pve` | Host główny |
| `.11` | VM 100 Home Assistant | `02:89:5A:63:B6:B4` | `ha` | `ha.home` |
| `.12` | CT 101 `docker` | `BC:24:11:D0:93:04` | `immich` | `immich.home`; Immich, Power Tools i pozostałe aplikacje; `ip=dhcp` w PVE |
| `.13` | CT 102 AdGuard Home | `BC:24:11:1B:B0:CE` | `adguard` | Jedyny DNS z DHCP; `adguard.home` |
| `.14` | ASUS PVE `pbs` + PBS | `10:C3:7B:1B:FA:6A` | `pbs` | Włączany nocą do backupu (WoL) |
| `.15` | CT 103 `claude` | `BC:24:11:57:72:A8` | `claude` | Agent Claude Code; adres statyczny w PVE i rezerwacja |
| `.16` | CT 104 `orca` | `BC:24:11:96:C5:98` | `orca` | Orca + agenci CLI ([HOM-52](https://linear.app/pawel-linkshell-homelab/issue/HOM-52)); adres statyczny w PVE i rezerwacja; rejestr Orca `http://orca.home/orca/` z hasłem ([HOM-60](https://linear.app/pawel-linkshell-homelab/issue/HOM-60)) |
| `.17` | CT 105 `gh-runner` | `BC:24:11:75:0A:A7` | `gh-runner` | Runner GitHub Actions (CI pull requestów) ([HOM-212](https://linear.app/pawel-linkshell-homelab/issue/HOM-212)); adres statyczny w PVE i rezerwacja; bez usług przychodzących. Do 2026-11-07 adres Zenbooka z Ollamą ([HOM-68](https://linear.app/pawel-linkshell-homelab/issue/HOM-68)) |
| `.18` | CT 201 `iphone-kopia` (na ASUS-ie) | CT utworzony (odczyt 6 grudnia 2026 r.) | `iphone-kopia` | Kopia iPhone'a przez kabel USB ([HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120)); działa tylko w oknach ASUS-a (wieczór i noc); adres statyczny w PVE, rezerwacja do dodania |
| `.19` | Roomba s9+ (iRobot) | `50:14:79:6B:4C:D9` | `roomba-s9` | Robot sprzątający; `roomba-s9.home`; lokalne MQTT `8883` dla inwentarza i integracji iRobot w HA; rezerwacja na routerze ([HOM-275](https://linear.app/pawel-linkshell-homelab/issue/HOM-275)) |
| `.20` | Braava jet m6 (iRobot) | `50:14:79:75:6D:C9` | `braava-m6` | Robot mopujący; `braava-m6.home`; jak wyżej ([HOM-275](https://linear.app/pawel-linkshell-homelab/issue/HOM-275)) |
| `.21` | Pralka Samsung | na routerze | `pralka` | `pralka.home`; Wi-Fi IoT, z CT 103 niedostępna; dla integracji LocalThings w HA; rezerwacja na routerze ([HOM-264](https://linear.app/pawel-linkshell-homelab/issue/HOM-264)) |
| `.22` | Suszarka Samsung | na routerze | `suszarka` | `suszarka.home`; jak wyżej ([HOM-264](https://linear.app/pawel-linkshell-homelab/issue/HOM-264)) |
| `.23` | CT 106 `nas` | `BC:24:11:4E:A5:06` | `nas` | Dysk sieciowy (Samba, `smb://nas.home`) ([HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281)); adres statyczny i MAC ustawione w PVE przy tworzeniu CT; rezerwacja do dodania |
| `.24` | CT 107 `lab` | `BC:24:11:6C:07:24` | `lab` | Reverse proxy HTTPS z własnym CA (Caddy), `lab.home`; adres statyczny i MAC ustawione w PVE, rezerwacja na routerze ([HOM-230](https://linear.app/pawel-linkshell-homelab/issue/HOM-230)) |
| `.25` | CT 108 `bramka` | `BC:24:11:6C:08:25` | `bramka` | Bramka podglądu dla agentów (Caddy + przeglądarka agentów), porty `8200`–`8218`; adres statyczny i MAC ustawione w PVE przy tworzeniu CT, rezerwacja do dodania ([HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309)) |
| `.26` | CT 109 `krytyczne` | `BC:24:11:6C:09:26` | `krytyczne` | Usługi krytyczne niezależne od CT 101 (od HOM-367 Homepage z panelem „Dom”, `hoststats`, Gatus i Beszel; od HOM-370 Pocket ID z oauth2-proxy i Vaultwarden); adres statyczny i MAC ustawione w PVE przy tworzeniu CT, rezerwacja na routerze (`krytyczne.home`, 2026-11-18) ([HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)) |
| `.27` | CT 110 `langfuse` | `BC:24:11:6C:10:27` | `langfuse` | Langfuse: ślady pracy agentów LLM, tylko LAN ([HOM-519](https://linear.app/pawel-linkshell-homelab/issue/HOM-519)); rezerwacja w routerze od 24.11 ([HOM-552](https://linear.app/pawel-linkshell-homelab/issue/HOM-552)) |
| `.28` | laptop właściciela (Wi-Fi) | `64:BC:58:F8:8F:90` | `pawel` | Stanowisko agenta w WSL: klucze `*@laptop-wsl` z `from="192.168.51.28"` do `pve-op` i pasów 2–3 ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)); rezerwacja na routerze od 28.11 |
| `.29`–`.61` | — | — | — | **Wolne** — następny adres dla serwera: `.29` |
| `.62` | Hub Aqara M3 | `18:C2:3C:41:79:C9` | `Aqara-Hub-M3-8F5B` | Koordynator Zigbee, router Thread, most Matter; adres spoza puli DHCP (rezerwacja lub adres ustawiony w hubie, do potwierdzenia); wykryty 2026-11-14 ([HOM-261](https://linear.app/pawel-linkshell-homelab/issue/HOM-261), [Smart home](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/homeassistant/kod/README.md#smart-home-plan)) |
| `.63`–`.99` | — | — | — | Wolne |
| `.100`–`.254` | Pula DHCP | — | — | Urządzenia spoza homelabu; nie dokumentujemy ich |

Źródło: lista rezerwacji routera i konfiguracja gości w PVE (2026-11-06). Adresy Tailscale (`100.x`) są osobną siecią; patrz [Dostęp zdalny](#dostęp-zdalny-tailscale).

## DNS i aliasy `*.home`

**Wymaganie: internet na urządzeniach domowych (telefony, laptopy, hub Aqara M3) działa także wtedy, gdy Lenovo padnie** ([HOM-38](https://linear.app/pawel-linkshell-homelab/issue/HOM-38)). Dlatego DHCP rozdaje dwa serwery DNS, a oba odpowiadają **tak samo** na nazwy `*.home`:

| Serwer | Rola | Skąd zna `*.home` | Skąd zna resztę świata |
|---|---|---|---|
| AdGuard `192.168.51.13` (CT 102 na Lenovo) | Główny; filtrowanie reklam | DNS rewrites, a pozostałe `.home` pyta router (`[/home/]192.168.51.1` w „Główne serwery DNS”) | Quad9 (`https://dns10.quad9.net/dns-query`) |
| Router `192.168.51.1` | Zapas — działa bez Lenovo | Nazwy hosta z rezerwacji DHCP (domena `home`) | DNS operatora (WAN: automatycznie od ISP) |

Urządzenia z włączonym Tailscale (także w domu) wysyłają nazwy `home` przez split DNS Tailscale — skonfigurowane są oba serwery, `192.168.51.13` i `192.168.51.1` ([HOM-24](https://linear.app/pawel-linkshell-homelab/issue/HOM-24), [HOM-38](https://linear.app/pawel-linkshell-homelab/issue/HOM-38)). Gdy Lenovo leży całe, Tailscale do domu nie działa (subnet router to `pve`), ale wtedy usługi z tymi nazwami i tak są niedostępne.

| Nazwa | Adres | AdGuard | Router |
|---|---|---|---|
| `pve.home` | `192.168.51.10` | ✅ | ✅ |
| `ha.home` | `192.168.51.11` | ✅ | ✅ |
| `immich.home` | `192.168.51.12` | ✅ | ✅ |
| `adguard.home` | `192.168.51.13` | ✅ | ✅ |
| `pbs.home` | `192.168.51.14` | ✅ (przez router) | ✅ |
| `claude.home` | `192.168.51.15` | ✅ (przez router) | ✅ |
| `orca.home` | `192.168.51.16` | ✅ (przez router) | ✅ |
| `gh-runner.home` | `192.168.51.17` | ✅ (przez router, po dodaniu rezerwacji) | ✅ |
| `iphone-kopia.home` | `192.168.51.18` | ✅ (przez router, po dodaniu rezerwacji) | ✅ |
| `roomba-s9.home` | `192.168.51.19` | ✅ (przez router) | ✅ |
| `braava-m6.home` | `192.168.51.20` | ✅ (przez router) | ✅ |
| `pralka.home` | `192.168.51.21` | ✅ (przez router) | ✅ |
| `suszarka.home` | `192.168.51.22` | ✅ (przez router) | ✅ |
| `nas.home` | `192.168.51.23` | ✅ (przez router, po dodaniu rezerwacji) | ✅ |
| `lab.home` | `192.168.51.24` | ✅ (przez router, po dodaniu rezerwacji) | ✅ (po dodaniu rezerwacji) |

Zgodność sprawdzona zapytaniami do obu serwerów 2026-11-06. Nazwy `docker.home` i `homeassistant.home` już nie istnieją (rezerwacje `.11` i `.12` noszą na routerze nazwy `ha` i `immich`).

**Zasada dla nowych nazw:** nazwa `.home` musi działać w obu serwerach, inaczej będzie działać losowo (klient pyta raz jeden, raz drugi serwer). Nadawaj ją jako **nazwę hosta w rezerwacji routera** — AdGuard przejmie ją sam przez przekierowanie. Nie dodawaj aliasów tylko w AdGuardzie. Router daje jedną nazwę na adres IP; drugi alias dla tego samego IP (np. `vault.home` obok `immich.home`) nie zadziała zgodnie — użyj wtedy adresu z portem albo osobnego adresu.

**Test odporności (2026-11-06):** AdGuard (CT 102) zatrzymany dwukrotnie na ok. 2–3 min (`pct stop 102`):

| Urządzenie | Wynik bez AdGuarda |
|---|---|
| Router (pomiar co 5 s z CT 103) | 100% odpowiedzi na `immich.home` i domeny zewnętrzne |
| CT 103 (Linux, resolver systemowy) | Każda nazwa rozwiązana, z opóźnieniem ok. 2–5 s (czeka na timeout AdGuarda) |
| Laptop Windows | Strony działały; `immich.home` — dopiero po dodaniu routera do split DNS w Tailscale (Tailscale przejmuje domenę `home`) |
| iPhone (Wi-Fi, Tailscale wyłączony w domu) | Strony i `immich.home` działały |
| Hub Aqara M3 i pozostałe urządzenia | Online |

Po `pct start 102` czasy odpowiedzi wróciły do 3–4 ms.

Skutki i ograniczenia:

- **Gdy Lenovo padnie:** urządzenia domowe przechodzą na router — internet i nazwy `*.home` działają; nie działa filtrowanie reklam ani usługi z Lenovo (Immich, HA, Homepage, Vaultwarden, Tailscale do domu).
- Zapytania, które klient wyśle do routera także przy działającym AdGuardzie, omijają filtrowanie. Pełne filtrowanie przy awarii Lenovo dałaby dopiero druga instancja AdGuarda na osobnym urządzeniu.
- Goście ze statycznym adresem w PVE (CT 103) mają DNS ustawiony w PVE (`nameserver`), nie z DHCP. CT 103 używa AdGuarda (`192.168.51.13`) od 2026-11-06 ([HOM-30](https://linear.app/pawel-linkshell-homelab/issue/HOM-30)) — przy nowym gościu ze statycznym IP ustaw tak samo.
- Host `pve` używa DNS routera (`192.168.51.1`) — rozwiązuje wszystkie nazwy z tabeli.
- AdGuard ma domyślny limit zapytań na klienta (20/s); seria szybkich zapytań z jednego hosta może dostać timeout.

## Dostęp zdalny (Tailscale)

| Element | Ustawienie |
|---|---|
| Subnet router | Tailscale na hoście Lenovo `pve` (`192.168.51.10`), ogłasza trasę `192.168.51.0/24` |
| Flagi | `--ssh` (Tailscale SSH do hosta), `--accept-dns=false` (host nie przejmuje DNS z tailnetu) |
| Tailnet | `tail5ef6d5.ts.net`; MagicDNS włączony; `pve` w tailnecie: `100.106.121.109` |
| DNS dla `home` | Split DNS: domena `home` → `192.168.51.13` (AdGuard), potem `192.168.51.1` (router) — oba osiągalne przez trasę subnetu `pve` i odpowiadają tak samo. Brak globalnych serwerów nazw — pozostałe domeny urządzenie rozwiązuje swoim DNS |
| Vaultwarden | Własny węzeł w tailnecie (sidecar w CT 109) — [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net) |
| Paperless-ngx | Węzeł `docs` (sidecar w CT 101), Serve → `webserver:8000`, tylko tailnet — [https://docs.tail5ef6d5.ts.net](https://docs.tail5ef6d5.ts.net) ([HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105)) |
| Firefly III | Węzeł `finanse` (sidecar w CT 101), Serve `:443` → `nakladka:8080` (→ `app:8080`), `:8443` → `importer:8080`, tylko tailnet; węzeł czeka na zalogowanie ([HOM-124](https://linear.app/pawel-linkshell-homelab/issue/HOM-124)) |
| Spliit | Węzeł `rozliczenia` (sidecar w CT 101), Serve `:443` → `nakladka:8080` (nginx przed Spliit), tylko tailnet; węzeł czeka na zalogowanie; jedyny węzeł udostępniany partnerce (Share) — [https://rozliczenia.tail5ef6d5.ts.net](https://rozliczenia.tail5ef6d5.ts.net) ([HOM-155](https://linear.app/pawel-linkshell-homelab/issue/HOM-155)) |
| Poczta (webmail) | Węzeł `poczta` (sidecar w CT 101), Serve `:443` → `webmail-www:8080`, tylko tailnet; węzeł czeka na zalogowanie — [https://poczta.tail5ef6d5.ts.net](https://poczta.tail5ef6d5.ts.net) ([HOM-136](https://linear.app/pawel-linkshell-homelab/issue/HOM-136)) |
| Wymiana plików | Węzeł `wymiana` (sidecar w CT 101, tag `tag:wymiana`), Serve `:443` → `filebrowser:80` z **Funnel** (`AllowFunnel` w `ts-config/serve.json`): publicznie w internecie, nie tylko tailnet. Funnel dozwolony w ACL tailnetu (`nodeAttrs` `funnel`) wyłącznie dla tego tagu. Wyjątek od wzorca „nigdy Funnel” (zgoda właściciela 2026-11-14) — [https://wymiana.tail5ef6d5.ts.net](https://wymiana.tail5ef6d5.ts.net) ([HOM-257](https://linear.app/pawel-linkshell-homelab/issue/HOM-257), [Udostępnianie plików](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/wymiana/kod/README.md#udostepnianie-plikow)) |
| Immich, Home Assistant, FileBrowser, Gatus, Beszel | Stos [`tailnet`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/tailnet/kod) w CT 101 (`/opt/tailnet`): pięć węzłów `immich`, `ha`, `pliki`, `status`, `kontenery`, każdy z Serve `:443` → adres LAN aplikacji, tylko tailnet; tag `tag:usluga` (węzły nie wygasają). Aplikacje bez zmian, LAN nie zależy od tych węzłów. Pozostałe kafelki (Homepage, Proxmox, PBS, router, AdGuard, `lab.home`, wizjer, Immich Power Tools) zostają przy trasie podsieci — uzasadnienie w [HOM-296](https://linear.app/pawel-linkshell-homelab/issue/HOM-296) |
| Orca | Węzeł `orca` w CT 104 (userspace), Tailscale Serve → Caddy z hasłem, tylko tailnet — [https://orca.tail5ef6d5.ts.net](https://orca.tail5ef6d5.ts.net) ([HOM-58](https://linear.app/pawel-linkshell-homelab/issue/HOM-58), [HOM-60](https://linear.app/pawel-linkshell-homelab/issue/HOM-60)). Na co dzień wystarczy `http://orca.home` |
| iPhone | Tailscale VPN On Demand: sieć komórkowa — Always; Wi-Fi — **Except On** domowa sieć (w domu iPhone używa DNS z Wi-Fi, bez tunelu przez `pve`). `http://immich.home:2283` i `http://ha.home` działają poza domem (sprawdzone 2026-11-06 na sieci komórkowej) |
| Cel | Zarządzanie Proxmoxem i usługami spoza domu, np. z biura |

### Usługi tylko w tailnecie

Vaultwarden nie ma adresu w LAN — otwiera się wyłącznie z urządzenia z **włączonym** Tailscale, także w domu. Rejestr Orca działa też w LAN pod `http://orca.home` z hasłem ([HOM-60](https://linear.app/pawel-linkshell-homelab/issue/HOM-60)), więc ta sekcja go nie dotyczy.

| Urządzenie | W domu (Wi-Fi) | Poza domem |
|---|---|---|
| Laptop Windows | Tailscale zawsze włączony — działa | Działa |
| iPhone | On Demand wyłącza Tailscale w domowym Wi-Fi. **Włącz go ręcznie** w aplikacji Tailscale (albo przełącznikiem VPN w Ustawieniach), otwórz usługę, potem możesz wyłączyć. On Demand przywróci swoją regułę przy zmianie sieci | Działa (On Demand: Always) |

Reguły On Demand nie zmieniamy na „Always” w domu: ruch do `192.168.51.0/24` szedłby wtedy przez `pve` (wolniejsze przesyłanie zdjęć do Immicha, brak `*.home`, gdy Lenovo leży) — [HOM-59](https://linear.app/pawel-linkshell-homelab/issue/HOM-59).

### Wzorzec: nowa usługa przez Tailscale Serve

Stosowany dla Orca ([`.ai/platform/engine/orca/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/orca/kod)). Jeśli usługa ma działać także w LAN (jak Orca od HOM-60), a nie ma własnego logowania, Serve kieruje na bramkę z hasłem (Caddy), nie bezpośrednio na usługę:

1. Usługa słucha tylko na `127.0.0.1`. Tailscale w kontenerze w trybie `--tun=userspace-networking` (bez `/dev/net/tun`), `tailscale up --hostname=<nazwa>` — link logowania zatwierdza właściciel.
2. `tailscale serve --bg --https=443 http://127.0.0.1:<port>`; `tailscale serve status` musi pokazać **(tailnet only)**. **Nigdy `tailscale funnel`.** Jedyny wyjątek: osobna instancja „wymiana” ([HOM-257](https://linear.app/pawel-linkshell-homelab/issue/HOM-257), zgoda właściciela 2026-11-14); każdy kolejny Funnel wymaga nowej zgody właściciela.
3. Usługa bez własnego logowania: wyłącz funkcje dające powłokę w przeglądarce. Bez bramki z hasłem dostęp ma każde urządzenie w tailnecie.
4. Aktualizacje: repozytorium Tailscale (`origin=Tailscale`) w `unattended-upgrades` kontenera; potwierdź `unattended-upgrade --dry-run -d`.
5. Kafelek Homepage z adresem `https://<nazwa>.tail5ef6d5.ts.net`; wiersz w tabeli usług i w tej sekcji.
6. Backup: stan w `/var/lib/tailscale` musi być w `vzdump` (kontener) lub w wolumenie objętym kopią (Docker).
7. Właściciel: wyłącza wygasanie klucza węzła; przy udostępnianiu tailnetu innym — ACL.

Jeśli po restarcie Lenovo adresy `192.168.51.x` nie odpowiadają przez Tailscale, sprawdź `tailscale status` na `pve` i czy trasa subnetu jest nadal zatwierdzona w konsoli administracyjnej Tailscale.

## Skróty do dokumentacji powiązanej z obiektami

| Co chcę znaleźć | Dokumentacja |
|---|---|
| Adresy, aliasy i URL-e aplikacji | Ten dokument: [usługi homelabu](#usługi-homelabu) |
| VM/CT, dyski i dane Lenovo | [Lenovo PVE](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md) |
| Dysk WD12, PBS i WoL ASUS-a | [ASUS PVE/PBS](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md) |
| Timery, skrypty i zadania | [Spis automatyzacji](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu) |
| Główna mapa dokumentacji | [Główny README](../../../../../README.md) |

## Do uzupełnienia

- [ ] Potwierdź działanie bezpośrednich linków PVE po zalogowaniu; fragmenty URL zależą od nawigacji konkretnej wersji GUI.

## Switch multi-gig z uplinkiem SFP+ do skrzynki teletechnicznej

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-14](https://linear.app/pawel-linkshell-homelab/issue/HOM-14), projekt „Multi-gig, SFP+ i szybki dysk sieciowy”. To badanie i rekomendacja, nie zakup. Ceny są orientacyjne (z ofert polskich sklepów, m.in. [cdr.pl](https://en.cdr.pl/p10075,tp-link-sg3210x-m2-omada-switch-l2-8x-2-5ge-2x-sfp.html), [Bechtle](https://www.bechtle.com/pl-en/shop/tp-link-omada-sg3210x-m2-managed-switch--4852942--p), [MediaMarkt](https://mediamarkt.pl/pl/product/_switch-tp-link-omada-sg3210x-m2-czarny-137328681.html), [x-kom](https://www.x-kom.pl/p/1587689-switche-mikrotik-crs310-1g-5s-4sin.html)). Parametry modeli (porty, chłodzenie) pochodzą z kart producentów i wymagają potwierdzenia na stronie sklepu przed zakupem.

### Wymagania

- Uplink do routera RT-AX89X przez SFP+ (router ma 2 porty 10G: RJ45 i SFP+, oraz 8 × 1 GbE).
- Porty multi-gig (2,5 GbE wystarcza dla Cat6 w ścianach) na gniazda w pokojach.
- Skrzynka teletechniczna: cisza, najlepiej bez wentylatorów, mało miejsca, jedno gniazdo zasilania.
- VLAN przydałby się (goście, kamery), ale nie jest wymogiem.

### Porównanie

| | **TP-Link TL-SG3210X-M2** | **TP-Link TL-SG3210XHP-M2** | **Zyxel XMG1915-10E** | **MikroTik CRS310-1G-5S-4S+IN** |
|---|---|---|---|---|
| Porty | 8 × 2,5 GbE + 2 × SFP+ | 8 × 2,5 GbE PoE+ + 2 × SFP+ | 8 × 2,5 GbE + 2 × SFP+ | 1 × 1 GbE + 5 × SFP + 4 × SFP+ (brak RJ45 multi-gig) |
| Zarządzanie, VLAN | L2+ zarządzalny (Omada lub lokalny panel), VLAN 802.1Q | to samo | „smart” zarządzalny (Nebula lub lokalny panel), VLAN | RouterOS/SwOS, VLAN, najwięcej opcji |
| Chłodzenie, hałas | według karty producenta bez wentylatora (do potwierdzenia) | wentylatory (budżet PoE 240 W) | bez wentylatora | bez wentylatora |
| PoE | brak | tak, 8 portów (kamery, punkty dostępowe) | brak | brak |
| Cena (orient.) | ok. 880–1130 zł | ok. 1600–2200 zł (do sprawdzenia) | brak oferty z polskiego sklepu; jedyna znaleziona to 2283 zł na marketplace (do sprawdzenia) | ok. 740–930 zł, ale 2,5 GbE wymaga modułów SFP+ RJ45 |
| Uwagi | najlepszy stosunek ceny do wymagań | zbędny bez urządzeń PoE | cichy i prosty, droższy | 2,5 GbE na Cat6 tylko przez moduły RJ45 w portach SFP+ (ok. 150–300 zł za sztukę, grzeją się); po zajęciu jednego na uplink zostają 3 takie porty |

Odrzucone: tanie niezarządzalne switche 8 × 2,5 GbE bez portu SFP+ (np. seria TL-SG108-M2). Uplink do routera byłby ograniczony do 2,5 Gb/s, a SFP+ był celem zadania.

### Rekomendacja

**TP-Link TL-SG3210X-M2** (ok. 880–1130 zł): 8 portów 2,5 GbE na kable ze ścian, 2 × SFP+ (jeden na uplink, drugi zapas), VLAN, najniższa cena wśród modeli z RJ45 multi-gig. Wariant z PoE (XHP) tylko, gdy właściciel planuje kamery lub punkty dostępowe zasilane ze switcha. Zyxel XMG1915-10E to równorzędna alternatywa, jeśli ważniejsze są ciągła cisza i prostota niż cena.

### Okablowanie

- **Uplink router ↔ switch:** kabel DAC SFP+ (pasywny, 1–3 m, ok. 40–80 zł) lub moduły światłowodowe. Unikaj modułów SFP+ RJ45 (10GBASE-T): mocno się grzeją w ciasnej skrzynce. Przed zakupem sprawdź zgodność DAC lub modułu z portem SFP+ routera.
- **Kable w ścianach (Cat6):** 2,5 i 5 GbE działają na Cat6 do 100 m. 10GBASE-T na Cat6 do ok. 37–55 m (zależnie od zakłóceń), na Cat6A do 100 m. W domu zwykle wystarcza, ale 10 Gb/s trzeba zmierzyć. Sprawdź nadruk na kablu (Cat6) i jakość zarobienia gniazd (uszkodzona para obniża łącze do 1 Gb/s).
- Kable krosowe od gniazda do urządzenia: Cat6 lub lepsze, krótkie.

### Które hosty skorzystają

| Host | Dziś | Po zakupie |
|---|---|---|
| Lenovo (`pve`, 192.168.51.10) | przejściówka USB 2,5 GbE w porcie 10G routera | to samo 2,5 GbE w porcie switcha, **bez zysku prędkości**. 10 GbE wymaga adaptera Thunderbolt 3 → 10 GbE (ok. 500–900 zł) i portu SFP+ lub 10G; ma sens dopiero z szybkim dyskiem NVMe, zob. [szybki dysk sieciowy](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/compute/nas/kod/README.md#szybki-dysk-sieciowy-badanie-i-decyzja) |
| ASUS (`pbs`, 192.168.51.14) | wbudowane 1 GbE | bez zysku (karta 1 GbE); nocny backup ogranicza dysk, nie sieć |
| Komputery w pokojach | 1 GbE lub Wi-Fi | do ok. 280 MB/s po Cat6 w ścianach, jeśli mają kartę 2,5 GbE |
| Router RT-AX89X | porty 1 GbE (część zajęta, do sprawdzenia) | zwolnione porty 1 GbE; port 10G RJ45 wolny po przeniesieniu Lenovo |

Wniosek: obecne serwery nie zyskają prędkości. Switch ma sens głównie dla gniazd w ścianach (2,5 GbE) i jako baza pod przyszły 10 GbE na Lenovo. Bez takiej potrzeby zakup nie jest pilny.

### Zakres wdrożenia (po decyzji właściciela, nowe zadanie)

1. Właściciel kupuje switch i kabel DAC; agent przygotowuje rezerwację adresu (mapa w [sekcji „Mapa adresów”](#mapa-adresów)), kafelek Homepage, kopię konfiguracji switcha i aktualizacje firmware.
2. Przepięcie Lenovo i kabli ze ścian w oknie serwisowym (krótka przerwa łączności), test `iperf3`.
