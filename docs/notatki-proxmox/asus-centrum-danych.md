# ASUS N550JK — Centrum danych

> **Gdzie wkleić:** ASUS PVE, węzeł `pbs` (`192.168.51.14`) → **Centrum danych** → **Notatki**.  
> **Rola:** host kopii zapasowych, wybudzany przez WoL i wyłączany po zakończeniu pracy.

## Panele administracyjne

| Panel | Adres |
|---|---|
| ASUS PVE — węzeł `pbs` | [https://192.168.51.14:8006](https://192.168.51.14:8006) |
| Proxmox Backup Server | [https://192.168.51.14:8007](https://192.168.51.14:8007) |
| Lenovo PVE — węzeł `pve` | [https://pve.home:8006](https://pve.home:8006) |

## Przepływ pracy

```text
Lenovo PVE pve — 192.168.51.10
       │
       ├── WoL UDP 9 ───────────────────────────────┐
       ├── vzdump VM/CT codziennie 02:00 ──────────┤
       └── backup Immicha po `job-end` `vzdump` ────┤
                                                   ▼
ASUS N550JK — PVE pbs — 192.168.51.14
       ├── PBS :8007
       └── datastore wd12: /mnt/datastore/wd12
                ▲
                └── WD USB 12 TB, ext4

Po backupie Immicha + prune + braku aktywnego vzdump:
Lenovo wysyła ograniczone SSH poweroff do ASUS-a.
```

## Dysk i datastore

| Element | Wartość |
|---|---|
| Nośnik | WD USB 12 TB, ext4 |
| Datastore PBS | `wd12` |
| Ścieżka | `/mnt/datastore/wd12` |
| UUID | `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5` |
| Zawartość | Backupy VM 100, CT 101–104 z Lenovo oraz osobny backup plikowy biblioteki Immicha |
| Stary cel `crucial-backup` | Job i wpisy magazynu usunięte 2026-11-05; Crucial nadal jest źródłem danych Immicha na Lenovo |

Przed odłączeniem WD12 sprawdź aktywne zadania, montowanie i UUID. Nie odłączaj dysku podczas backupu, weryfikacji, prune ani garbage collection.

## Sieć i WoL

| Pole | Wartość |
|---|---|
| Karta Ethernet | `nic0`, 1 Gb/s |
| MAC | `10:c3:7b:1b:fa:6a` |
| Mostek | `vmbr0` |
| Wi-Fi | `wlp4s0` wyłączone |
| Router | ASUS RT-AX89X |
| WoL | `nic0`, tryb `g`; Lenovo wysyła broadcast `192.168.51.255`, UDP 9 |

Jednostka `/etc/systemd/system/wol-nic0.service` ustawia przy starcie:

```text
/usr/sbin/ethtool -s nic0 wol g
```

WoL przetestowano również przy zamkniętej klapie. Wymaga zasilania czuwania; nie zadziała po odcięciu listwy.

## Uprawnienia i bezpieczeństwo

- Tożsamość `immich-backup@pbs` i token `immich-backup@pbs!lenovo-pve` mają rolę `DatastorePowerUser` na `/datastore/wd12` z propagacją.
- Sekret tokenu przechowuj tylko w pliku środowiskowym; nie wklejaj go do notatek.
- Klucz SSH z Lenovo wymusza wyłącznie `systemctl poweroff --no-block`. Nie używaj go do interaktywnego logowania.
- Nie potwierdzono limitu ładowania baterii ASUS-a; nie znaleziono `charge_control_end_threshold`.
- Bez podłączonego zasilacza ASUS nie wybudza się z WoL — planowane gniazdko Aqara nie może odcinać zasilacza przed oknem kopii.
- Lenovo oczekuje na brak aktywnego `vzdump`, ale nie sprawdza wyniku zakończonego zadania. Potwierdź `TASK OK` w historii Lenovo PVE.

Więcej: [ASUS PVE/PBS](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md) · [spis automatyzacji](../automation-inventory.md).
