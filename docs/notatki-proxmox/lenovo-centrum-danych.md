# Lenovo L480 — Centrum danych

> **Gdzie wkleić:** Lenovo PVE `pve` (`192.168.51.10`) → **Centrum danych** → **Notatki**.  
> **Rola:** główny host usług homelabu.

## Panele i usługi

| Urządzenie / usługa | Węzeł / ID | Adres / przejście |
|---|---|---|
| Lenovo PVE | `pve` | [https://pve.home:8006](https://pve.home:8006) |
| Lenovo — adres hosta | `pve` | `192.168.51.10` |
| Home Assistant | VM 100 | [http://192.168.51.11](http://192.168.51.11) |
| Docker / Immich / Vaultwarden | CT 101 | `192.168.51.12` |
| Immich | CT 101 | [http://192.168.51.12:2283](http://192.168.51.12:2283) |
| Immich Power Tools | CT 101 | [http://192.168.51.12:8001](http://192.168.51.12:8001) |
| Vaultwarden | CT 101 / Tailscale | [https://vault.tail5ef6d5.ts.net](https://vault.tail5ef6d5.ts.net) — tylko przez Tailscale |
| Homepage | CT 109 | [http://192.168.51.26:3000](http://192.168.51.26:3000) |
| AdGuard | CT 102 | [http://192.168.51.13](http://192.168.51.13) |
| Agent Claude Code | CT 103 | `192.168.51.15`; panel `merge-guard` (tylko odczyt) [http://192.168.51.15:8090](http://192.168.51.15:8090) |
| Orca (agenci) | CT 104 | `192.168.51.16` |
| ASUS PVE | `pbs` | [https://192.168.51.14:8006](https://192.168.51.14:8006) |
| PBS ASUS | usługa PBS | [https://192.168.51.14:8007](https://192.168.51.14:8007) |

## Topologia hostów i kopii

```text
 LENOVO L480 — PVE pve — 192.168.51.10
 ┌────────────────────────────────────────────────────┐
 │ VM 100: Home Assistant     CT 102: AdGuard         │
 │ CT 101: Docker                                     │
 │   ├── Immich                                       │
 │   └── Vaultwarden (Tailscale)                      │
 │ CT 103: Claude Code (agent)                        │
 │ CT 104: Orca (agenci CLI)                          │
 └───────────────────────────┬────────────────────────┘
                             │
                  Crucial X9 Pro USB
                  /mnt/crucial/immich
                             │ osobny backup plikowy pxar
                             ▼
 ASUS N550JK — PVE pbs / PBS 192.168.51.14:8007
                  datastore wd12 — WD USB 12 TB

 VM/CT ── vzdump codziennie 02:00 ──> PBS wd12
```

## Sprzęt, magazyny i harmonogram

| Element | Rola / ustawienie |
|---|---|
| Lenovo L480 | Główny PVE; i7-8550U, 32 GB RAM; USB Ethernet 2,5 GbE do portu 10G routera ASUS RT-AX89X; Tailscale subnet router `192.168.51.0/24` |
| Crucial X9 Pro USB | Aktywne dane Immicha pod `/mnt/crucial/immich`; nie jest celem backupu |
| ASUS N550JK | Host kopii; Ethernet 1 Gb/s; WoL MAC `10:c3:7b:1b:fa:6a` |
| WD USB 12 TB | PBS datastore `wd12` na ASUS-ie |
| WoL ASUS-a | Codziennie 01:00 (potwierdzone 2026-11-06) |
| `vzdump` | Codziennie 02:00; wszystkie VM/CT (`all=1`): VM 100, CT 101–104; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-26). Kopia definicji w repo: `.ai/modules/homepage/kod/audyt-budowa/vzdump.json`, zgodność z hostem: `python3 .ai/modules/homepage/kod/audyt-budowa/vzdump.py` (HOM-468) |
| Backup biblioteki Immicha | Po zakończeniu `vzdump` przez hook; `host/immich-library-auto`; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-26) |
| Backup dokumentów | Po backupie Immicha, przed mediami; eksport Paperlessa, potem `/mnt/crucial/dokumenty` → `host/documents-auto`; `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` (HOM-105) |
| Backup filmów i muzyki | Po backupie Immicha; `/mnt/crucial/media` → `host/media-library-auto`; `keep-daily=7`, `keep-weekly=4` (HOM-96) |

## Zasady operacyjne

- Dane bind mountu Cruciala **nie wchodzą** do `vzdump` CT 101. Bibliotekę kopiuje osobny skrypt na Lenovo.
- Stary magazyn i job `crucial-backup` oraz jego archiwa zostały usunięte 2026-11-05. Aktywny montaż `/mnt/crucial` nadal jest wymagany przez Immich.
- Po wykonaniu backupu Immicha i prune Lenovo wysyła ASUS-owi ograniczone polecenie poweroff. Potwierdź `TASK OK` dla `vzdump` osobno w Historii zadań Lenovo — skrypt nie weryfikuje wyniku zakończonego zadania.
- Nie przechowuj w notatkach haseł, sekretu tokenu PBS ani prywatnych kluczy SSH.

## Incydent z 2026-11-06

Lenovo PVE `pve` (`192.168.51.10`) nie odpowiadało na ping ani GUI; laptop został ręcznie wyłączony i ponownie uruchomiony. Logi pokazały, że od 13:29 storage `pbs-wd12` nie mógł połączyć się z PBS `192.168.51.14:8007`. ASUS/PBS był automatycznie wyłączony po backupie około 04:47, więc niedostępność `pbs-wd12` o 13:29 może być oczekiwana i sama nie tłumaczy niedostępności Lenovo. Błąd `termproxy` dotyczył sesji konsoli PTY. Przyczyna utraty pinga pozostaje nieustalona. Szczegóły: [incydent i dalsze kroki](../automation-inventory.md#incydent-lenovo-pbs-2026-11-06).

## Szybkie przejścia do maszyn

| Gość | Panel |
|---|---|
| VM 100 — Home Assistant | [Otwórz VM 100](https://pve.home:8006/#v1:0:=qemu%2F100) |
| CT 101 — Docker | [Otwórz CT 101](https://pve.home:8006/#v1:0:=lxc%2F101) |
| CT 102 — AdGuard | [Otwórz CT 102](https://pve.home:8006/#v1:0:=lxc%2F102) |
| CT 103 — Claude (agent) | [Otwórz CT 103](https://pve.home:8006/#v1:0:=lxc%2F103) |
| CT 104 — Orca (agenci) | [Otwórz CT 104](https://pve.home:8006/#v1:0:=lxc%2F104) |

Więcej: [dokumentacja Lenovo](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/lenovo/kod/README.md) · [spis automatyzacji](../automation-inventory.md).
