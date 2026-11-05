# Architektura homelabu

## Hosty i połączenia

```mermaid
flowchart TB
    ROUTER[ASUS RT-AX89X]
    CLIENT[Komputer użytkownika · Wi-Fi 6 / 5 GHz]
    LEN[Lenovo ThinkPad L480\nPVE pve · 192.168.51.10\nEthernet 10 GbE do routera]
    ASUS[ASUS N550JK\nPVE pbs · 192.168.51.14\nEthernet 1 GbE]
    CR[(Crucial X9 Pro USB · 2 TB)]
    WD[(WD USB · 12 TB)]
    ROUTER --- CLIENT
    ROUTER --- LEN
    ROUTER --- ASUS
    LEN --- CR
    ASUS --- WD
```

## Usługi na Lenovo

| Zasób | Rola | Dane / adres |
|---|---|---|
| VM 100 | Home Assistant | adres aplikacji: [TODO](service-addresses.md#home-assistant) |
| CT 101 | Docker, Immich, Vaultwarden | `192.168.51.12`; Immich `:2283`; Power Tools `:8001` |
| CT 102 | AdGuard Home | adres aplikacji: [TODO](service-addresses.md#adguard-home) |
| Crucial X9 Pro | Dane Immicha | `/mnt/crucial/immich` · około 837 GiB w ostatnim pomiarze |

## Przepływ backupu

```mermaid
sequenceDiagram
    participant T as Lenovo systemd timers
    participant P as ASUS PVE/PBS 192.168.51.14
    participant D as WD12 datastore wd12
    participant I as Immich /mnt/crucial/immich
    T->>P: WoL około 01:45 (ostatnio potwierdzone)
    P-->>T: PBS odpowiada na porcie 8007
    T->>D: vzdump VM 100 i CT 101/102, codziennie 02:00
    T->>I: backup pxar biblioteki, codziennie 04:00
    I->>D: przyrostowy transfer do PBS
    T->>D: prune host/immich-library-auto, keep-last 7
    T->>P: sprawdzenie braku procesu vzdump
    T->>P: ograniczone SSH uruchamia poweroff
```

## Schemat tekstowy

```text
Internet / sieć domowa
└── Router ASUS RT-AX89X
    ├── Lenovo L480 · PVE pve · 192.168.51.10 · 10 GbE
    │   ├── VM 100 Home Assistant
    │   ├── CT 101 Docker: Immich + Vaultwarden
    │   ├── CT 102 AdGuard Home
    │   └── Crucial X9 Pro: /mnt/crucial/immich
    └── ASUS N550JK · PVE pbs · 192.168.51.14 · 1 GbE
        ├── PBS: https://192.168.51.14:8007
        └── WD USB 12 TB: datastore wd12
```

## Granice pewności

- Nazwa `pbs` jest nazwą węzła Proxmox VE ASUS-a. Z dotychczasowych poleceń i zrzutów nie wynika jednoznacznie, czy usługa PBS działa na hoście PVE, czy w maszynie wirtualnej/kontenerze.
- Niektóre adresy usług nie zostały podane. Są oznaczone jako `TODO: Uzupełnij` w [katalogu adresów](service-addresses.md).
- Timery, interfejsy, dostępność WoL i ustawienia baterii należy traktować jako ostatnio zaobserwowany stan, dopóki nie zostaną ponownie sprawdzone.

