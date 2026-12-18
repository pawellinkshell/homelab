# Lenovo ThinkPad L480 — węzeł `pve`

> **Gdzie wkleić:** Lenovo PVE `pve` (`192.168.51.10`) → węzeł **pve** → **Notatki**.  
> **Rola:** główny host usług homelabu.

## Szybkie przejścia

| Zasób | Link |
|---|---|
| Węzeł Lenovo PVE `pve` | [Otwórz panel PVE](https://pve.home:8006/#v1:0:=node%2Fpve) |
| VM 100 — Home Assistant | [Otwórz VM 100](https://pve.home:8006/#v1:0:=qemu%2F100) |
| CT 101 — Docker / Immich | [Otwórz CT 101](https://pve.home:8006/#v1:0:=lxc%2F101) |
| CT 102 — AdGuard | [Otwórz CT 102](https://pve.home:8006/#v1:0:=lxc%2F102) |
| CT 103 — Claude (agent) | [Otwórz CT 103](https://pve.home:8006/#v1:0:=lxc%2F103) |
| CT 104 — Orca (agenci) | [Otwórz CT 104](https://pve.home:8006/#v1:0:=lxc%2F104) |
| CT 107 — lab (HTTPS, własne CA) | [Otwórz CT 107](https://pve.home:8006/#v1:0:=lxc%2F107) |
| PBS na ASUS-ie | [Panel PBS](https://192.168.51.14:8007) |
| Immich | [http://192.168.51.12:2283](http://192.168.51.12:2283) |
| Immich Power Tools | [http://192.168.51.12:8001](http://192.168.51.12:8001) |

## Host i maszyny

| Element | Wartość |
|---|---|
| Sprzęt | Lenovo ThinkPad L480 |
| Węzeł / adres hosta | `pve` / `192.168.51.10` |
| Panel PVE | `https://pve.home:8006` |
| PVE | `9.2.21` — ostatnia zaobserwowana wersja |
| CPU / RAM / SSD | i7-8550U / 32 GB / 512 GB |
| Sieć | USB Ethernet 2,5 GbE (UGREEN) do portu 10G routera ASUS RT-AX89X |
| Tailscale | Subnet router `192.168.51.0/24`, `--ssh`, `--accept-dns=false` |
| Bateria | Limit ładowania 60% |
| VM 100 | Home Assistant; objęta `vzdump` |
| CT 101 | Docker; Immich i aplikacje (Vaultwarden i Pocket ID od HOM-370 w CT 109) |
| CT 102 | AdGuard; objęty `vzdump` |
| CT 103 | Agent Claude Code, `192.168.51.15`; objęty `vzdump` (`all=1`) |
| CT 104 | Orca + agenci CLI, `192.168.51.16`; objęty `vzdump` (`all=1`) |
| CT 107 | `lab`: Caddy z własnym CA, `192.168.51.24`, `https://lab.home`; objęty `vzdump` (`all=1`) |

`vmbr0` używa fizycznego interfejsu USB Ethernet `enx6c1ff7d340ad` (MAC `6c:1f:f7:d3:40:ad`); `nic0` nie istnieje jako urządzenie i nie jest portem bridge. Ostatnia kontrola po restarcie: link 2,5 Gb/s full duplex, driver `r8152`, link wykryty, RX/TX errors `0`; log poprzedniego rozruchu nie zawierał pasujących wpisów o zaniku linku lub resecie tego adaptera.

CT 101 ma adres `192.168.51.12`. Stosy compose: `/opt/immich`, `/opt/immich-power-tools`, `/opt/paperless` (dokumenty, HOM-105), `/opt/firefly` (finanse, HOM-124), `/opt/spliit` (rozliczenia, HOM-155), `/opt/zdrowie` (Garmin, Withings, Tanita, HOM-278), `/opt/wymiana` (pliki dla znajomych przez Tailscale Funnel, HOM-257), `/opt/glos` (asystent głosowy: Piper i Speech-to-Phrase, HOM-259), `/opt/ezviz-proxy` (podgląd wizjera dla Home Assistanta, HOM-114), `/opt/tailnet` (adresy `*.ts.net` dla Immicha, HA, FileBrowsera, Gatusa i Beszela, HOM-296) i inne z [opisu Lenovo PVE](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md). Vaultwarden działa tylko przez Tailscale: [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net) (sidecar `100.85.228.12`).

## Crucial i Immich

| Ustawienie | Wartość |
|---|---|
| Dysk | Crucial X9 Pro USB |
| Montowanie na hoście | `/mnt/crucial` |
| Bind mount CT 101 | `mp0: /mnt/crucial,mp=/mnt/crucial` |
| `UPLOAD_LOCATION` Immicha | `/mnt/crucial/immich` |
| Ostatni znany rozmiar | około 837 GiB |

```text
Lenovo L480 — PVE pve
├── VM 100: Home Assistant
├── CT 101: Docker
│   ├── Immich
│   └── Vaultwarden (Tailscale)
├── CT 102: AdGuard
├── CT 103: Claude Code (agent)
└── CT 104: Orca (agenci CLI)
        │
        ├── vzdump VM/CT ───────────────────────┐
        │                                        v
        └── /mnt/crucial/immich ── pxar ──> ASUS PBS: wd12
```

**Ważne:** bind mount Cruciala nie jest częścią `vzdump` CT 101. Bibliotekę Immicha kopiuje osobny skrypt. Nie usuwać ani nie odmontowywać `/mnt/crucial` — to aktywne źródło danych Immicha.

## Harmonogram i automatyzacja

| Zadanie | Godzina | Cel | Retencja |
|---|---:|---|---|
| WoL ASUS-a | Codziennie 01:00 (potwierdzone 2026-11-06) | MAC `10:c3:7b:1b:fa:6a`, broadcast `192.168.51.255:9` | — |
| `vzdump` VM/CT | Codziennie 02:00 | PBS `wd12` (`192.168.51.14:8007`) | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-26) |
| Backup biblioteki Immicha | Po `job-end` (albo `job-abort`) `vzdump` | `host/immich-library-auto` na PBS `wd12` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-26) |
| Backup dokumentów (`/mnt/crucial/dokumenty`) | Po backupie Immicha, przed mediami; najpierw eksport Paperlessa | `host/documents-auto` na PBS `wd12` | `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-105) |
| Backup filmów i muzyki (`/mnt/crucial/media`) | Po backupie Immicha, w tym samym skrypcie; pusty folder pominięty | `host/media-library-auto` na PBS `wd12` | `keep-daily=7`, `keep-weekly=4` (HOM-96) |

| Plik | Funkcja |
|---|---|
| `/usr/local/sbin/wake-pbs-for-backup` | Wysyła WoL i czeka na PBS `192.168.51.14:8007` |
| `/etc/systemd/system/wake-pbs-for-backup.timer` | Timer WoL ASUS-a |
| `/usr/local/sbin/immich-after-vzdump` | Hook `vzdump` (`script:` w `/etc/vzdump.conf`): uruchamia backup Immicha |
| `/usr/local/sbin/immich-pbs-backup` | Backup pxar i prune |
| `/usr/local/sbin/pbs-poweroff` | `ExecStopPost` usługi Immicha: czeka na koniec `vzdump` (maks. 2 h) i wyłącza ASUS-a, także po błędzie backupu |
| `/etc/systemd/system/immich-library-backup.timer` | Dawny timer 04:00; usunięty 2026-11-08 ([HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92)) |
| `/etc/proxmox-backup/immich-backup.env` | Konfiguracja repozytorium; zawiera sekret — nie kopiować do dokumentacji |
| `/usr/local/sbin/wait-for-vzdump` (nakładka `immich-library-backup.service.d/vzdump-order.conf`) | Przed backupem Immicha czeka na koniec zadania `vzdump`, maks. 10 min |
| Pliki powyżej (bez env, klucza i `vzdump-check`) | W repo: [`.ai/platform/services/nightly-backup/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/nightly-backup/kod); `ssh pve-op deploy-diff nightly-backup` |
| `/usr/local/sbin/vzdump-check`, `/etc/systemd/system/vzdump-check.timer` | Wynik ostatniego zadania `vzdump` w dzienniku, o 06:00 i po backupie Immicha (nakładka `immich-library-backup.service.d/vzdump-check.conf`); niczego nie zmienia (HOM-21) |
| `/usr/local/sbin/straznik-lacza`, `/etc/systemd/system/straznik-lacza.timer` | Co minutę ping routera przez `vmbr0`; po ok. 3 min bez odpowiedzi diagnostyka karty USB w dzienniku i naprawa krokami (`ip link`, sterownik `r8152`, ponowne wykrycie USB), z przerwami i limitem 6 akcji na dobę; nigdy restart hosta ([HOM-475](https://linear.app/pawel-linkshell-homelab/issue/HOM-475), [`.ai/platform/services/straznik-lacza/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/straznik-lacza/kod)) |
| `/usr/local/sbin/update-report`, `/etc/systemd/system/update-report.timer` | Raport oczekujących aktualizacji (host, LXC, AdGuard, HA OS) do Homepage, co godzinę; niczego nie instaluje (HOM-42) |
| CT 101–104: `unattended-upgrades` | Poprawki bezpieczeństwa Debiana codziennie ok. 05:30, tylko repozytorium security, bez restartu (HOM-43) |

### Kolejność

```text
Lenovo PVE pve                         ASUS PVE pbs / PBS wd12
      │                                           │
01:00 ├──────────── WoL UDP 9 ──────────────────>│ start
02:00 ├──────────── vzdump VM/CT ───────────────>│
po job-end ├──────── Immich pxar + prune ────────>│
      └──── SSH poweroff (zawsze, po końcu vzdump) >│ wyłączenie
```

**Kontrola:** sprawdź `TASK OK` dla `vzdump` w Historii zadań Lenovo PVE. Skrypty czekają na koniec zadania `vzdump`, ale nie weryfikują jego statusu przed wyłączeniem ASUS-a; wynik sprawdza `vzdump-check` o 06:00.

Incydent niedostępności Lenovo z 2026-11-06 zakończył się ręcznym restartem. Fragment logu z 13:34–13:35 potwierdza szerszą utratę łączności: oprócz PBS `192.168.51.14:8007` zawiodły połączenia Tailscale do wielu adresów oraz DNS do bramy `192.168.51.1`. Uplink `vmbr0` to USB Ethernet `enx6c1ff7d340ad`; `nic0` nie jest urządzeniem. Przyczyna sprzętowa lub konfiguracyjna pozostaje nieustalona, a w przekazanym fragmencie brak potwierdzenia zaniku linku uplinku. Błąd `termproxy` był skutkiem przerwanej sesji konsoli. [Opis i logi diagnostyczne](../automation-inventory.md#incydent-lenovo-pbs-2026-11-06).

Szczegóły: [dokumentacja Lenovo](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md) · [spis automatyzacji](../automation-inventory.md).
