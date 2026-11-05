---
title: Panel homelabu
---

# Homelab Pawła

Prywatna dokumentacja infrastruktury, usług i kopii zapasowych. Wybierz host lub temat, żeby przejść bezpośrednio do instrukcji.

!!! warning "Dostęp do paneli"
    Linki prowadzą do usług w sieci domowej. Otworzą się tylko wtedy, gdy urządzenie ma dostęp do tej sieci lub VPN. Nie publikuj tej strony publicznie bez wcześniejszego usunięcia prywatnych adresów, nazw usług i szczegółów konfiguracji.

<div class="grid cards" markdown>

-   :material-laptop: **Lenovo L480 · PVE `pve`**

    Główny host usług homelabu · `192.168.51.10`

    ---

    [:octicons-arrow-right-24: Panel PVE](https://pve.home:8006) · [Węzeł](notatki-proxmox/lenovo-wezel-pve.md) · [Dokumentacja](lenovo-pve.md)

-   :material-server: **ASUS N550JK · PVE `pbs`**

    Host kopii zapasowych i PBS · `192.168.51.14`

    ---

    [:octicons-arrow-right-24: Panel PVE](https://192.168.51.14:8006) · [Panel PBS](https://192.168.51.14:8007) · [Dokumentacja](asus-pve-pbs.md)

-   :material-image-multiple: **Immich**

    Biblioteka w `/mnt/crucial/immich` · CT 101

    ---

    [Panel Immich](http://192.168.51.12:2283) · [Backup i automatyzacje](automation-inventory.md#backup-immicha)

-   :material-home-assistant: **Home Assistant**

    VM 100 na Lenovo PVE

    ---

    [Adres usługi](service-addresses.md#uslugi-homelabu)

-   :material-key-chain: **Vaultwarden**

    CT 101 · dostęp przez Tailscale sidecar

    ---

    [Adres i sposób dostępu](service-addresses.md#uslugi-homelabu)

-   :material-shield-check: **AdGuard Home**

    CT 102 na Lenovo PVE

    ---

    [Adres usługi](service-addresses.md#uslugi-homelabu)

</div>

## Kopie zapasowe

```mermaid
flowchart LR
    subgraph LEN[Lenovo L480 · PVE pve · 192.168.51.10]
        VM[VM 100 · Home Assistant]
        DOCKER[CT 101 · Docker, Immich, Vaultwarden]
        DNS[CT 102 · AdGuard]
        CR[(Crucial X9 Pro · /mnt/crucial)]
        IM[Immich · /mnt/crucial/immich]
        CR --> IM
        DOCKER --- IM
    end
    subgraph ASUS[ASUS N550JK · PVE pbs · 192.168.51.14]
        PBS[Proxmox Backup Server · 8007]
        WD[(WD USB 12 TB · datastore wd12)]
        PBS --- WD
    end
    LEN -. WoL przed oknem kopii .-> ASUS
    VM -->|vzdump, plan 02:00| PBS
    DOCKER -->|vzdump, plan 02:00| PBS
    DNS -->|vzdump, plan 02:00| PBS
    IM -->|pxar, plan 04:00| PBS
    PBS -. ograniczone SSH wyłącza ASUS po zakończeniu .-> ASUS
```

**Kolejność nocna:** Lenovo wysyła WoL do ASUS-a; zadanie vzdump z Lenovo zapisuje VM/CT do `wd12`; później skrypt przesyła bibliotekę Immicha, wykonuje `prune`, czeka na zakończenie `vzdump`, a następnie zleca ASUS-owi wyłączenie.

## Szybki indeks

| Potrzebuję… | Otwórz |
|---|---|
| Sprawdzić adresy i aliasy | [Katalog usług](service-addresses.md) |
| Sprawdzić timery, skrypty i kolejność kopii | [Spis automatyzacji](automation-inventory.md) |
| Przejrzeć architekturę i przepływy | [Architektura homelabu](architecture.md) |
| Skopiować notatki do Lenovo PVE | [Notatki Lenovo](notatki-proxmox/lenovo-wezel-pve.md) |
| Skopiować notatki do ASUS PVE/PBS | [Notatki ASUS](notatki-proxmox/asus-wezel-pbs.md) |

## Stan i dokładność

Dokumentacja odzwierciedla ostatnio udostępnione logi, polecenia i zrzuty ekranu; nie odczytuje hostów na żywo. Szczegóły oznaczone `TODO: Uzupełnij` wymagają potwierdzenia. Przed zmianą ustawień sprawdź bieżący stan właściwego hosta.

