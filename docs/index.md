---
title: Panel homelabu
---

# Homelab Pawła

**Panel nawigacyjny** do hostów Proxmox, usług i codziennych czynności. Wybierz kartę, żeby przejść bezpośrednio do panelu albo instrukcji.

!!! warning "Dostęp do paneli"
    Linki prowadzą do sieci domowej. Otworzą się, gdy urządzenie ma dostęp do LAN lub VPN. Ta dokumentacja zawiera prywatne adresy i konfigurację — nie włączaj publicznego hostingu tej strony.

## Infrastruktura

<div class="grid cards" markdown>

-   :material-laptop: **Lenovo ThinkPad L480**

    Główny host PVE · węzeł `pve` · `192.168.51.10`

    ---

    [Otwórz panel PVE](https://pve.home:8006){ .md-button .md-button--primary }

    [Węzeł PVE](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md#notatka-do-wklejenia-węzeł-pve) · [Centrum danych](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md#notatka-do-wklejenia-centrum-danych-lenovo) · [Instrukcja](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md)

-   :material-server: **ASUS N550JK**

    Host kopii · węzeł PVE `pbs` · `192.168.51.14`

    ---

    [Otwórz panel PVE](https://192.168.51.14:8006){ .md-button .md-button--primary }

    [Panel PBS](https://192.168.51.14:8007){ .md-button }

    [Węzeł i PBS](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md#notatka-do-wklejenia-węzeł-pbs) · [Centrum danych](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md#notatka-do-wklejenia-centrum-danych-asus) · [Instrukcja](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md)

</div>

## Usługi

<div class="grid cards" markdown>

-   :material-image-multiple: **Immich**

    Zdjęcia i filmy · CT 101 · dane na Crucial X9 Pro

    ---

    [Otwórz Immich](http://192.168.51.12:2283){ .md-button .md-button--primary }

    [Backup biblioteki](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#backupy-i-wyłączanie)

-   :material-home-assistant: **Home Assistant**

    Automatyka domu · VM 100 na Lenovo · na razie pusta

    ---

    [Adres i dostęp](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/network/kod/README.md#usługi-homelabu)

-   :material-file-document-multiple: **Dokumenty (Paperless-ngx)**

    PDF-y, skany i pliki · CT 101 · OCR po polsku

    ---

    [Otwórz Paperless](http://192.168.51.12:8000){ .md-button .md-button--primary }

    [Jak dodawać dokumenty](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/paperless/kod/README.md#dokumenty)

-   :material-key-chain: **Vaultwarden**

    Menedżer haseł · CT 101 · tylko przez Tailscale

    ---

    [Otwórz Vaultwarden](https://vault.tail5ef6d5.ts.net){ .md-button .md-button--primary }

    [Adres i dostęp](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/network/kod/README.md#usługi-homelabu)

    [Jak urządzić sejf i gdzie są sekrety](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sekrety-i-sejf-bitwarden)

-   :material-shield-check: **AdGuard Home**

    DNS i blokowanie reklam · CT 102 na Lenovo

    ---

    [Adres i dostęp](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/network/kod/README.md#usługi-homelabu)

-   :material-image-filter-center-focus: **Immich Power Tools**

    Narzędzie dodatkowe · CT 101

    ---

    [Otwórz Power Tools](http://192.168.51.12:8001){ .md-button }

</div>

## Kopie zapasowe

| Kiedy | Co się dzieje | Gdzie sprawdzić wynik |
|---|---|---|
| 01:00 | Lenovo wysyła WoL do ASUS-a i czeka na PBS | [Timer i log WoL](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#wybudzanie-asus-a) |
| 02:00 | PVE wykonuje `vzdump` wszystkich VM/CT (`all=1`: VM 100, CT 101–104) do PBS | Historia zadań na [Lenovo PVE](https://pve.home:8006) |
| Po zakończeniu `vzdump` | Hook na Lenovo uruchamia backup biblioteki Immicha jako `pxar`, potem wykonuje `prune` | [Automatyzacja Immicha](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#backupy-i-wyłączanie) |
| Po zakończeniu | Lenovo zleca ASUS-owi wyłączenie przez ograniczony klucz SSH | [Log usługi Immich](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#backupy-i-wyłączanie) |
| Po backupie Immicha i o 06:00 | `vzdump-check` zapisuje w dzienniku wynik ostatniego zadania `vzdump`; błąd = wpis `err` i usługa `failed` | Kafelek „Ostatni vzdump” na Homepage, [`vzdump-check`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#backupy-i-wyłączanie) |

**Cel kopii:** PBS `192.168.51.14:8007` → datastore `wd12` → dysk USB WD 12 TB. Szczegółowy [diagram kolejności i warunków zakończenia](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#kolejność-przebiegu-i-warunki-zakończenia).

Incydent niedostępności Lenovo PVE i ręczny restart 2026-11-06 opisano w [procedurze diagnostycznej](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md#incydent-lenovo-link-2026-11-06).

!!! info "Stan nie jest odczytywany na żywo"
    Panel zawiera linki i ostatnio udokumentowaną konfigurację. Nie monitoruje dostępności usług ani powodzenia najnowszej kopii. Weryfikuj kopie w historii zadań PVE i w zawartości datastore PBS.

## Szybkie czynności

<div class="grid cards" markdown>

-   **Sprawdzić adres usługi**

    [Katalog usług, portów i aliasów](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/network/kod/README.md)

-   **Sprawdzić harmonogram lub log**

    [Spis automatyzacji](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu)

-   **Odtworzyć architekturę**

    [Mapa hostów i przepływ danych](architecture.md) · [Domeny i zdarzenia](event-storming.md)

-   **Sprawdzić, co jest w planach**

    [Plany i otwarte wątki](plans.md)

-   **Wejść spoza domu**

    [Tailscale i subnet router](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/network/kod/README.md#dostęp-zdalny-tailscale)

-   **Wkleić notatki do Proxmoxa**

    [Komplet notatek dla Lenovo i ASUS-a](#dokumentacja-proxmox)

</div>

## Dokumentacja Proxmox { #dokumentacja-proxmox }

| Host | Centrum danych | Węzeł | Operacje |
|---|---|---|---|
| Lenovo L480 · `pve` | [Notatka](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md#notatka-do-wklejenia-centrum-danych-lenovo) | [Notatka](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md#notatka-do-wklejenia-węzeł-pve) | [PVE](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md) · [Automatyzacje](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu) |
| ASUS N550JK · `pbs` | [Notatka](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md#notatka-do-wklejenia-centrum-danych-asus) | [Notatka](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md#notatka-do-wklejenia-węzeł-pbs) | [PVE/PBS](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md) · [Automatyzacje](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu) |

*Dokumentacja opisuje konfigurację ostatnio potwierdzoną w rozmowie. Adresy lub aliasy oznaczone `TODO: Uzupełnij` wymagają sprawdzenia.*
