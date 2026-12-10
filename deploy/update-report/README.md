# update-report — raport oczekujących aktualizacji hostów PVE

Skrypt dla kafelków „Systemy” i „Aplikacje” na Homepage ([HOM-42](https://linear.app/pawel-linkshell-homelab/issue/HOM-42)). Działa na Lenovo (`pve`) i na ASUS-ie (`pbs`). **Niczego nie instaluje.** Odświeża tylko listy pakietów apt.

## Co zbiera

| Dane | Źródło | Host |
|---|---|---|
| Pakiety hosta czekające na aktualizację, w tym poprawki bezpieczeństwa | `apt list --upgradable`; listy apt są odświeżane (`apt-get update`), gdy mają ponad 12 h | oba |
| Wersje `pve-manager` i `proxmox-backup-server` | `dpkg-query` | oba |
| Czy działa najnowsze zainstalowane jądro | `uname -r` i porównanie z `/boot/vmlinuz-*` | oba |
| Pakiety w uruchomionych kontenerach LXC | `pct exec … apt list --upgradable`; listy apt odświeżane jak wyżej | `pve` |
| Ostatni przebieg `unattended-upgrades` w kontenerach i `/run/reboot-required` ([HOM-43](https://linear.app/pawel-linkshell-homelab/issue/HOM-43)) | `pct exec … tail /var/log/unattended-upgrades/unattended-upgrades.log` | `pve` |
| Wersja AdGuard Home | `pct exec 102 -- /opt/AdGuardHome/AdGuardHome --version` | `pve` |
| Wersja Home Assistant OS | `qm agent 100 get-osinfo` (qemu-guest-agent) | `pve` |
| Czynności agentów z 7 dni: pas 1 (operacje, odmowy, błędy), pas 2 (bez kliknięcia, zatrzymane, w tym przez Jev i twarde reguły), pas 3 (z kliknięciem) ([HOM-133](https://linear.app/pawel-linkshell-homelab/issue/HOM-133)) | końcówka `/var/log/pve-op.jsonl` i `/var/lib/claude-gate/decisions.jsonl`; w raporcie są tylko liczniki, bez treści poleceń | `pve` |

Pakietów hosta nie bierzemy z `/var/lib/pve-manager/pkgupdates`. PVE odświeża ten plik w `pve-daily-update` o 01:00, a ASUS jest wtedy wyłączony. 7.11.2026 plik na ASUS-ie był z 4.11 i pokazywał 0 pakietów zamiast 27.

Raport trafia jako JSON (POST) do `hoststats` w CT 109 (od HOM-367): `http://192.168.51.26:8080/api/report/<hostname>`. `hoststats` przyjmuje raport `pve` tylko z `192.168.51.10`, a raport `pbs` tylko z `192.168.51.14`. Opisy kafelków liczy `hoststats`, zob. [`.ai/modules/homepage/kod`](../../.ai/modules/homepage/kod/README.md#aktualizacje).

## Pliki

| Plik w repo | Na hoście |
|---|---|
| `update-report` | `/usr/local/sbin/update-report` (0755) |
| `update-report.service` | `/etc/systemd/system/update-report.service` (root, oneshot) |
| `update-report.timer` | `/etc/systemd/system/update-report.timer`: 3 min po starcie, potem co godzinę |

Na ASUS-ie timer działa tylko wtedy, gdy host jest włączony, czyli w nocnym oknie backupu. Kafelek ASUS-a pokazuje raport z ostatniego uruchomienia.

Raport obu hostów zawiera działające kontenery LXC (`lxc`). Na ASUS-ie to CT 201 `iphone-kopia` (kopia iPhone'a, [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120)); jego wiersz w kafelku „Systemy” pokazuje stan z ostatniej nocy.

## Instalacja / aktualizacja

Na `pve` po merge'u: `ssh pve-op deploy update-report` (bez przełącznika, według [`manifest.json`](manifest.json); [opis](../../docs/pve-op.md#wdrożenie-z-repo-deploy)). Ręcznie, np. na ASUS-ie:

Z CT 103, przy włączonym dostępie do hosta w claude-gate:

```bash
cd deploy/update-report
tar -cf - update-report update-report.service update-report.timer | ssh pve 'set -e
  rm -rf /tmp/ur && mkdir /tmp/ur && tar -C /tmp/ur -xf -
  sudo install -m 0755 /tmp/ur/update-report /usr/local/sbin/update-report
  sudo install -m 0644 /tmp/ur/update-report.service /tmp/ur/update-report.timer /etc/systemd/system/
  rm -rf /tmp/ur; sudo systemctl daemon-reload; sudo systemctl enable --now update-report.timer
  sudo systemctl start update-report.service
  sudo journalctl -u update-report --since -2min -o cat | tail -3'
```

Dla ASUS-a to samo z `ssh asus`. Poza oknem backupu ASUS-a trzeba obudzić przez WoL, a potem wyłączyć.

## Sprawdzenie

```bash
ssh pve 'systemctl list-timers update-report.timer; journalctl -u update-report -n 5 -o cat'
curl -s http://192.168.51.26:8080/api/updates/lenovo
```

Poprawny przebieg kończy się wpisem `raport wysłany: HTTP 200, pakiety hosta: N`.
