# ASUS N550JK — węzeł PVE `pbs` / PBS

> **Gdzie wkleić:** ASUS PVE `pbs` (`192.168.51.14`) → węzeł **pbs** → **Notatki**.  
> **Rola:** host kopii zapasowych, wybudzany przez WoL i wyłączany po backupie.

## Szybkie przejścia

| Zasób | Link |
|---|---|
| ASUS PVE — węzeł `pbs` | [Otwórz panel PVE](https://192.168.51.14:8006/#v1:0:=node%2Fpbs) |
| PBS | [Otwórz panel PBS](https://192.168.51.14:8007) |
| Lenovo PVE — węzeł `pve` | [Otwórz panel PVE](https://pve.home:8006/#v1:0:=node%2Fpve) |

## Host i sieć

| Pole | Wartość |
|---|---|
| Model / BIOS | ASUS N550JK / `N550JK.210` |
| CPU / RAM / dysk | i7-4700HQ / 16 GB / SSD Plextor 256 GB |
| Węzeł PVE | `pbs` |
| PVE / jądro | `9.2.25` / `7.0.14-28-pve` — ostatnie zaobserwowane wersje |
| Panel PVE / PBS | `https://192.168.51.14:8006` / `https://192.168.51.14:8007` |
| Ethernet | `nic0`, 1 Gb/s; MAC `10:c3:7b:1b:fa:6a` |
| Mostek / Wi-Fi | `vmbr0` aktywny; `wlp4s0` wyłączony |
| Router | ASUS RT-AX89X |

## WoL, datastore i przepływ kopii

| Element | Wartość |
|---|---|
| Dysk | WD USB 12 TB, ext4 |
| Datastore PBS | `wd12` |
| Ścieżka | `/mnt/datastore/wd12` |
| UUID | `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5` |
| Usługa WoL po starcie | `/etc/systemd/system/wol-nic0.service` ustawia `ethtool -s nic0 wol g` |
| Raport aktualizacji | `/usr/local/sbin/update-report` + `update-report.timer` (3 min po starcie, potem co godzinę) wysyła pakiety hosta do Homepage; niczego nie instaluje (HOM-42) |

```text
Lenovo PVE pve (192.168.51.10)
       │ WoL UDP 9, broadcast 192.168.51.255
       ▼
ASUS N550JK — PVE pbs (192.168.51.14)
       ├── PBS :8007 ─────────── datastore wd12
       ├── vzdump VM/CT 02:00 ──┤ /mnt/datastore/wd12
       └── Immich pxar po `job-end` `vzdump` ───┘
       ▲
       └── ograniczone SSH poweroff po backupie Immicha
```

Na `wd12` trafiają backupy VM 100 i CT 101–104 z Lenovo oraz archiwum plików Immicha po zakończeniu `vzdump`, a po nim archiwa dokumentów (`host/documents-auto`, HOM-105) oraz filmów i muzyki (`host/media-library-auto`, HOM-96). Może istnieć osobna ręczna grupa `host/immich-library` obok automatycznej `host/immich-library-auto`. Gdy ASUS/PBS jest wyłączony między oknami kopii, Lenovo PVE może zgłaszać brak dostępu do storage `pbs-wd12`; oczekiwane komunikaty nie oznaczają same w sobie, że Lenovo jest offline.

**Przed odłączeniem WD12:** sprawdź montowanie, UUID i aktywne zadania. Nie odłączaj podczas backupu, verify, prune ani garbage collection.

## Uprawnienia i bezpieczeństwo

- Tożsamość `immich-backup@pbs` oraz token `immich-backup@pbs!lenovo-pve` mają rolę `DatastorePowerUser` na `/datastore/wd12` z propagacją.
- Sekret tokenu nie może znaleźć się w notatkach ani dokumentacji.
- Klucz SSH z Lenovo jest ograniczony do `/usr/bin/systemctl poweroff --no-block` dla połączeń z `192.168.51.10`. Nie używać go do zwykłego logowania — wyłącza ASUS-a.
- WoL przetestowano również przy zamkniętej klapie. Nie zadziała, gdy listwa odetnie zasilanie czuwania.
- Nie potwierdzono progu ładowania baterii ASUS-a; nie znaleziono `charge_control_end_threshold`.
- Bez podłączonego zasilacza ASUS nie wybudza się z WoL — nie odcinaj zasilacza gniazdkiem przed nocnym backupem.

**Kontrola backupu:** Lenovo czeka na brak aktywnego `vzdump`, lecz nie sprawdza statusu zakończonego zadania. Potwierdź `TASK OK` w historii Lenovo PVE.

Szczegóły: [ASUS PVE/PBS](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md) · [spis automatyzacji](../automation-inventory.md).
