# Adresy, aliasy i szybkie linki do usług

> **Stan:** 6 listopada 2026 r.  
> Adresy pochodzą z rozmowy i udostępnionych zrzutów. Linki otwierają panele lub usługi w przeglądarce; zalogowanie nadal wymaga sesji użytkownika. Nie dopisuję niepotwierdzonych adresów ani aliasów — brakujące pola mają `TODO: Uzupełnij`.

Przepływ nocnego backupu i kolejność działań: [diagram automatyzacji](automation-inventory.md#kolejność-przebiegu-i-warunki-zakończenia).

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

## Usługi homelabu { #uslugi-homelabu }

| Usługa | Host / identyfikator | Adres IP | Port | URL / alias klikalny | Stan |
|---|---|---|---:|---|---|
| Homepage (panel startowy) | Lenovo PVE, CT 101 `docker`, `/opt/homepage` | `192.168.51.12` | `3000` | [Otwórz Homepage](http://192.168.51.12:3000) | Port opublikowany przez Docker tylko na `192.168.51.12`; HTTP. Konfiguracja w repo: `deploy/homepage/` |
| Home Assistant | Lenovo PVE, VM 100 `homeassistant` | `192.168.51.11` | `80` | [Otwórz Home Assistant](http://192.168.51.11) · alias [`ha.home`](http://ha.home) | Rezerwacja DHCP na routerze; HTTP na porcie 80 (8123 zamknięty) |
| Immich | Lenovo PVE, CT 101 `docker` | `192.168.51.12` | `2283` | [Otwórz Immich](http://192.168.51.12:2283) · alias [`immich.home`](http://immich.home:2283) | Port opublikowany przez Docker; HTTP. Aplikacja na iPhonie używa aliasu |
| Immich Power Tools | Lenovo PVE, CT 101 `docker` | `192.168.51.12` | `8001` | [Otwórz Immich Power Tools](http://192.168.51.12:8001) | Port opublikowany przez Docker; HTTP |
| Vaultwarden | Lenovo PVE, CT 101 `docker`, `/opt/vaultwarden` | Tailscale sidecar: `100.85.228.12` | `443` (HTTPS) | [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net) | Dostępny wyłącznie przez Tailscale (MagicDNS); jeden użytkownik |
| AdGuard | Lenovo PVE, CT 102 `adguard` | `192.168.51.13` | `80` | [Otwórz AdGuard Home](http://192.168.51.13) · alias [`adguard.home`](http://adguard.home) | Rezerwacja DHCP na routerze; panel HTTP z logowaniem |
| Proxmox VE — Lenovo | Host Lenovo, węzeł `pve` | `192.168.51.10` | `8006` | [https://pve.home:8006](https://pve.home:8006) | Potwierdzony panel i alias `pve.home`; logowanie `root@pam` z 2FA TOTP |
| Proxmox VE — ASUS | Host ASUS, węzeł `pbs` | `192.168.51.14` | `8006` | [https://192.168.51.14:8006](https://192.168.51.14:8006) | Potwierdzony panel; bez aliasu DNS (sprawdzone 2026-11-06) |
| Proxmox Backup Server | ASUS, usługa PBS | `192.168.51.14` | `8007` | [https://192.168.51.14:8007](https://192.168.51.14:8007) | Potwierdzony panel; bez aliasu DNS (sprawdzone 2026-11-06) |

## Infrastruktura i transfer

| Element | Host / interfejs | Adres / alias | URL |
|---|---|---|---|
| Router ASUS RT-AX89X | Brama sieci lokalnej, serwer DHCP | `192.168.51.1`; `router.asus.com` (rozwiązuje tylko DNS routera, nie AdGuard) | [http://192.168.51.1](http://192.168.51.1) · HTTPS [https://192.168.51.1:8443](https://192.168.51.1:8443) |
| Agent Claude Code | Lenovo PVE, CT 103 `claude` | `192.168.51.15` (statycznie w PVE + rezerwacja na routerze) | Brak panelu WWW; dostęp przez Remote Control. Opis: [Lenovo PVE](lenovo-pve.md#agent-claude-code-ct-103) |
| WoL — broadcast LAN | Lenovo nadaje do sieci lokalnej | `192.168.51.255`, UDP `9` | Nie jest usługą HTTP |
| ASUS WoL NIC | `nic0`, MAC `10:c3:7b:1b:fa:6a` | IP hosta: `192.168.51.14` | [Panel PVE ASUS](https://192.168.51.14:8006) |
| Dysk Crucial X9 Pro | Lenovo PVE | `/mnt/crucial`; dane Immicha: `/mnt/crucial/immich` | Lokalny zasób — bez URL |
| Datastore PBS `wd12` | ASUS PBS | `/mnt/datastore/wd12`; UUID `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5` | [Panel PBS](https://192.168.51.14:8007) → wybierz datastore `wd12` |

## DNS i aliasy `*.home` { #dns-i-aliasy-home }

Aliasy `*.home` to reguły **DNS rewrites w AdGuard Home** (CT 102, `192.168.51.13`). Router (`192.168.51.1`) zwraca dla nich NXDOMAIN, a nazwy hostów z listy DHCP routera (np. `docker`) nie są dostępne jako `*.home`. Sprawdzone zapytaniami do obu serwerów 2026-11-06.

| Alias | Adres |
|---|---|
| `pve.home` | `192.168.51.10` |
| `ha.home` | `192.168.51.11` |
| `immich.home` | `192.168.51.12` |
| `adguard.home` | `192.168.51.13` |

Skutki:

- Jeśli CT 102 nie działa, aliasy `*.home` przestają się rozwiązywać. Adresy IP z tego dokumentu działają nadal.
- Klient, który zapyta zapasowy serwer DNS spoza AdGuarda (np. `1.1.1.1`), nie rozwiąże aliasów i ominie filtrowanie. CT 101 dostaje z DHCP `192.168.51.13` i `1.1.1.1`.
- Host `pve` używa DNS routera (`192.168.51.1`), więc na samym hoście aliasy `*.home` nie działają.
- AdGuard ma domyślny limit zapytań na klienta (20/s); seria szybkich zapytań z jednego hosta może dostać timeout.

## Dostęp zdalny (Tailscale)

| Element | Ustawienie |
|---|---|
| Subnet router | Tailscale na hoście Lenovo `pve` (`192.168.51.10`), ogłasza trasę `192.168.51.0/24` |
| Flagi | `--ssh` (Tailscale SSH do hosta), `--accept-dns=false` (host nie przejmuje DNS z tailnetu) |
| Tailnet | `tail5ef6d5.ts.net` |
| Vaultwarden | Własny węzeł w tailnecie (sidecar w CT 101) — [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net) |
| iPhone | Tailscale z VPN On Demand (zawsze); Immich przez `http://immich.home:2283` także poza domem |
| Cel | Zarządzanie Proxmoxem i usługami spoza domu, np. z biura |

Jeśli po restarcie Lenovo adresy `192.168.51.x` nie odpowiadają przez Tailscale, sprawdź `tailscale status` na `pve` i czy trasa subnetu jest nadal zatwierdzona w konsoli administracyjnej Tailscale.

## Skróty do dokumentacji powiązanej z obiektami

| Co chcę znaleźć | Dokumentacja |
|---|---|
| Adresy, aliasy i URL-e aplikacji | Ten dokument: [usługi homelabu](#uslugi-homelabu) |
| VM/CT, dyski i dane Lenovo | [Lenovo PVE](lenovo-pve.md) |
| Dysk WD12, PBS i WoL ASUS-a | [ASUS PVE/PBS](asus-pve-pbs.md) |
| Timery, skrypty i zadania | [Spis automatyzacji](automation-inventory.md) |
| Główna mapa dokumentacji | [Panel homelabu](index.md) |

## Do uzupełnienia

- [ ] Jak tailnet rozwiązuje `*.home` spoza domu (split DNS / globalny nameserver `192.168.51.13` w konsoli Tailscale?). W LAN rozwiązuje je AdGuard — patrz [DNS i aliasy](#dns-i-aliasy-home) ([HOM-24](https://linear.app/pawel-linkshell-homelab/issue/HOM-24)).
- [ ] Potwierdź działanie bezpośrednich linków PVE po zalogowaniu; fragmenty URL zależą od nawigacji konkretnej wersji GUI.
