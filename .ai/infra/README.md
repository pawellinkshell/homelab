# Architektura homelabu

## Hosty i połączenia

```mermaid
flowchart TB
    ROUTER[ASUS RT-AX89X]
    CLIENT[Komputer użytkownika · Wi-Fi 6 / 5 GHz]
    LEN[Lenovo ThinkPad L480\nPVE pve · 192.168.51.10\nUSB 2,5 GbE UGREEN do portu 10G routera]
    ASUS[ASUS N550JK\nPVE pbs · 192.168.51.14\nEthernet 1 GbE]
    CR[(Crucial X9 Pro USB · 2 TB)]
    WD[(WD USB · 12 TB)]
    ROUTER --- CLIENT
    ROUTER --- LEN
    ROUTER --- ASUS
    LEN --- CR
    ASUS --- WD
```

## Sieć domowa i dostęp zdalny

| Element | Stan |
|---|---|
| Łącze ISP | 700/700 Mb/s |
| Router | ASUS RT-AX89X; port 10G (RJ45) i SFP+ |
| Wi-Fi | Wi-Fi 6; osobne sieci 2,4 GHz i 5 GHz (Smart Connect wyłączony). Telefony, laptopy, Chromecast na 5 GHz; IoT i starsze urządzenia na 2,4 GHz |
| Okablowanie | Cat6 ekranowany w ścianach, ekranowane gniazda; kable schodzą się w skrzynce teletechnicznej obok routera |
| Lenovo → router | Przejściówka USB 2,5 GbE (UGREEN) wpięta w port 10G routera — realny limit łącza to 2,5 Gb/s |
| ASUS → router | Wbudowany Ethernet 1 Gb/s (Realtek) |
| Dostęp spoza domu | Tailscale na hoście Lenovo `pve` jako subnet router dla `192.168.51.0/24` — szczegóły w [katalogu adresów](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/network/kod/README.md#dostęp-zdalny-tailscale) |

Plan rozbudowy sieci (SFP+, multi-gig, szybki udział sieciowy) opisuje projekt [Multi-gig, SFP+ i szybki dysk sieciowy](https://linear.app/pawel-linkshell-homelab/project/multi-gig-sfp-i-szybki-dysk-sieciowy-c91cbe8376ce) w Linear.

## Usługi na Lenovo

| Zasób | Rola | Dane / adres |
|---|---|---|
| VM 100 | Home Assistant | `192.168.51.11`; HTTP `:80` |
| CT 101 | Docker, Immich, Vaultwarden, Homepage | `192.168.51.12`; Immich `:2283`; Power Tools `:8001`; Homepage `:3000` |
| CT 102 | AdGuard Home | `192.168.51.13`; panel HTTP `:80` |
| CT 103 | Agent Claude Code (Remote Control) | `192.168.51.15`; w LAN tylko odczyt: pliki stanu `:8770`, panel `merge-guard` `:8090` |
| CT 104 | Orca + agenci CLI ([HOM-52](https://linear.app/pawel-linkshell-homelab/issue/HOM-52)) | `192.168.51.16`; rejestr przebiegów `127.0.0.1:4322` |
| Crucial X9 Pro | Dane Immicha | `/mnt/crucial/immich` · około 837 GiB w ostatnim pomiarze |

## Przepływ backupu

```mermaid
sequenceDiagram
    participant T as Lenovo systemd timers
    participant P as ASUS PVE/PBS 192.168.51.14
    participant D as WD12 datastore wd12
    participant I as Immich /mnt/crucial/immich
    T->>P: WoL o 01:00
    P-->>T: PBS odpowiada na porcie 8007
    T->>D: vzdump wszystkich VM/CT (all=1), codziennie 02:00
    T->>I: po job-end vzdump: backup pxar biblioteki
    I->>D: przyrostowy transfer do PBS
    T->>D: prune host/immich-library-auto, 14 dni / 8 tygodni / 12 miesięcy
    T->>P: sprawdzenie braku procesu vzdump
    T->>P: ograniczone SSH uruchamia poweroff
```

## Schemat tekstowy

```text
Internet / sieć domowa
└── Router ASUS RT-AX89X
    ├── Lenovo L480 · PVE pve · 192.168.51.10 · USB 2,5 GbE
    │   ├── VM 100 Home Assistant
    │   ├── CT 101 Docker: Immich + Vaultwarden
    │   ├── CT 102 AdGuard Home
    │   ├── CT 103 Claude Code (agent)
    │   ├── CT 104 Orca (agenci CLI)
    │   └── Crucial X9 Pro: /mnt/crucial/immich
    └── ASUS N550JK · PVE pbs · 192.168.51.14 · 1 GbE
        ├── PBS: https://192.168.51.14:8007
        └── WD USB 12 TB: datastore wd12
```

## Granice pewności

- Nazwa `pbs` jest nazwą węzła Proxmox VE ASUS-a. Usługa PBS (`proxmox-backup-server` 4.2.8-1) działa bezpośrednio na tym hoście, nie w VM/CT — ASUS PVE nie ma żadnych gości (potwierdzone 2026-11-06).
- Niektóre adresy usług nie zostały podane. Są oznaczone jako `TODO: Uzupełnij` w [katalogu adresów](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/network/kod/README.md).
- Timery, interfejsy, dostępność WoL i ustawienia baterii należy traktować jako ostatnio zaobserwowany stan, dopóki nie zostaną ponownie sprawdzone. Timer Immicha o 04:00 jest wyłączony; hook `vzdump` uruchamia backup po zakończeniu zadania na `pbs-wd12`. Incydent utraty łączności z Lenovo PVE 2026-11-06 zakończył się ręcznym wyłączeniem i ponownym uruchomieniem hosta; błąd `termproxy` wskazuje na problem PTY, ale nie wyjaśnia przyczyny niedostępności hosta. Zobacz [incydent i diagnostykę](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md#incydent-lenovo-link-2026-11-06).

