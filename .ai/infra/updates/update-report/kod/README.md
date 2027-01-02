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
| System i wersja każdej uruchomionej VM, klucz `vm.<VMID>` ([HOM-2239](https://linear.app/pawel-linkshell-homelab/issue/HOM-2239)); że VM 100 to Home Assistant OS, wie dopiero `hoststats` | `qm list`, `qm agent <VMID> get-osinfo` (qemu-guest-agent) | `pve` |
| Czynności agentów z 7 dni: pas 1 (operacje, odmowy, błędy), pas 2 (bez kliknięcia, zatrzymane, w tym przez Jev i twarde reguły), pas 3 (z kliknięciem) ([HOM-133](https://linear.app/pawel-linkshell-homelab/issue/HOM-133)) | końcówka `/var/log/pve-op.jsonl` i `/var/lib/claude-gate/decisions.jsonl`; w raporcie są tylko liczniki, bez treści poleceń | `pve` |

Pakietów hosta nie bierzemy z `/var/lib/pve-manager/pkgupdates`. PVE odświeża ten plik w `pve-daily-update` o 01:00, a ASUS jest wtedy wyłączony. 7.11.2026 plik na ASUS-ie był z 4.11 i pokazywał 0 pakietów zamiast 27.

Raport trafia jako JSON (POST) do `hoststats` w CT 109 (od HOM-367): `http://192.168.51.26:8080/api/report/<hostname>`. `hoststats` przyjmuje raport `pve` tylko z `192.168.51.10`, a raport `pbs` tylko z `192.168.51.14`. Opisy kafelków liczy `hoststats`, zob. [`.ai/modules/homepage/kod`](../../../../modules/homepage/kod/README.md#aktualizacje).

## Pliki

| Plik w repo | Na hoście |
|---|---|
| `update-report` | `/usr/local/sbin/update-report` (0755) |
| `update-report.service` | `/etc/systemd/system/update-report.service` (root, oneshot) |
| `update-report.timer` | `/etc/systemd/system/update-report.timer`: 3 min po starcie, potem co godzinę |

Na ASUS-ie timer działa tylko wtedy, gdy host jest włączony, czyli w nocnym oknie backupu. Kafelek ASUS-a pokazuje raport z ostatniego uruchomienia.

Raport obu hostów zawiera działające kontenery LXC (`lxc`). Na ASUS-ie to CT 201 `iphone-kopia` (kopia iPhone'a, [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120)); jego wiersz w kafelku „Systemy” pokazuje stan z ostatniej nocy.

## Instalacja / aktualizacja

Na `pve` po merge'u: `ssh pve-op deploy update-report` (bez przełącznika, według [`manifest.json`](manifest.json); [opis](../../../../platform/services/pve-op/kod/README.md#wdrożenie-z-repo-deploy)). Ręcznie, np. na ASUS-ie:

Z CT 103, przy włączonym dostępie do hosta w claude-gate:

```bash
cd .ai/infra/updates/update-report/kod
tar -cf - update-report update-report.service update-report.timer | ssh pve 'set -e
  rm -rf /tmp/ur && mkdir /tmp/ur && tar -C /tmp/ur -xf -
  sudo install -m 0755 /tmp/ur/update-report /usr/local/sbin/update-report
  sudo install -m 0644 /tmp/ur/update-report.service /tmp/ur/update-report.timer /etc/systemd/system/
  rm -rf /tmp/ur; sudo systemctl daemon-reload; sudo systemctl enable --now update-report.timer
  sudo systemctl start update-report.service
  sudo journalctl -u update-report --since -2min -o cat | tail -3'
```

Dla ASUS-a to samo z `ssh asus`. Poza oknem backupu ASUS-a trzeba obudzić przez WoL, a potem wyłączyć.

### Kopia na ASUS-ie

`manifest.json` obejmuje tylko `pve`, więc kopia na ASUS-ie zostaje ręczna ([HOM-1184](https://linear.app/pawel-linkshell-homelab/issue/HOM-1184)). Odśwież ją poleceniem wyżej (`ssh asus`, w nocnym oknie 01:00–04:47 albo po WoL):

- w pierwszym oknie po merge'u PR-a, który zmienia `update-report`, `update-report.service` albo `update-report.timer`;
- gdy wiersz „ASUS PVE/PBS” kafelka „Systemy” pokazuje „⚠️ raport nie dotarł mimo włączonego ASUS-a”: ASUS pracuje ponad 2 h bez raportu (licząc od raportu albo od wybudzenia), czyli kopia nie wysyła (np. stary adres sprzed HOM-367).

Po odświeżeniu ostrzeżenie znika przy następnym raporcie (koniec polecenia pokazuje `raport wysłany: HTTP 200`).

## Sprawdzenie

```bash
ssh pve 'systemctl list-timers update-report.timer; journalctl -u update-report -n 5 -o cat'
curl -s http://192.168.51.26:8080/api/updates/lenovo
```

Poprawny przebieg kończy się wpisem `raport wysłany: HTTP 200, pakiety hosta: N`.

## Inwentaryzacja hostów (faza 1, 2026-11-06)

| Element | Wersja | Uwagi |
|---|---|---|
| Lenovo `pve` | Proxmox VE 9.2.21, jądro 7.0.14-25-pve, Debian 13 | Lista oczekujących pakietów wymaga `Sys.Modify` — token Homepage go nie ma (celowo); w fazie 2 zbiera ją `update-report` na hoście |
| ASUS `pbs` | Proxmox VE 9.2.25, PBS 4.2.8-1, jądro 7.0.14-28-pve | Włączany tylko nocą |
| CT 101 `docker` | Debian 13 | Docker; stosy compose niżej |
| CT 102 `adguard` | AdGuard Home 0.107.79 (odczyt 2026-11-07) | Własny aktualizator w panelu |
| CT 103 `claude` | Debian 13; Claude Code aktualizuje się sam | Agent homelabu |
| VM 100 Home Assistant OS | HA OS 18.3 (odczyt 2026-11-07 przez qemu-guest-agent) | Własny aktualizator |

## Okno serwisowe hostów PVE i PBS

Faza 5 projektu [Aktualizacje](../../../../platform/standards/updates/kod/README.md).
[HOM-45](https://linear.app/pawel-linkshell-homelab/issue/HOM-45). Hosty `pve` (Lenovo) i `pbs` (ASUS) aktualizujemy ręcznie, w **sobotę od 10:00**, po PR-ach Renovate z tego samego ranka. Liczbę oczekujących pakietów i stan jądra pokazują kafelki „Lenovo PVE” i „ASUS PVE/PBS” w sekcji Aktualizacje (ten raport). Każde okno ma zgłoszenie „Okno serwisowe RRRR-MM-DD” w projekcie Linear „Utrzymanie”. Pierwsze to [HOM-49](https://linear.app/pawel-linkshell-homelab/issue/HOM-49) (2026-11-14).

**Skutki restartu Lenovo** (ok. 5–10 min): nie działają Home Assistant, Immich, Vaultwarden, Homepage i AdGuard. DNS przejmuje router (zapasowy serwer z DHCP). Wyłącza się też agent w CT 103. Restart ASUS-a nie ma skutków dla domu.

### Warunki startu (właściciel)

- Właściciel jest przy Lenovo. Laptop może wymagać ręcznego włączenia.
- Nocny backup się udał: `vzdump` i biblioteka Immicha, ASUS wyłączony automatycznie.
- Dostęp agenta do `pve` i `asus` włączony na 4 h (claude-gate). Stan dostępu jest zapisany na dysku, więc przetrwa restart `pve`.

### Procedura (agent)

Najpierw ASUS, potem Lenovo. Agent działa na Lenovo, więc ASUS-a prowadzi od początku do końca, a restart Lenovo jest ostatnim krokiem.

1. **ASUS: włączenie.** WoL z CT 103 (MAC `10:c3:7b:1b:fa:6a`), czekamy na SSH.
2. **Zabezpieczenie** (oba hosty): `tar czf /root/etc-pre-<zadanie>.tgz /etc`. Na Lenovo dodatkowo migawki `pre-<zadanie>` dla CT 102, CT 103 i VM 100. CT 101 nie ma migawek, chroni go nocny backup PBS.
3. **Symulacja:** `apt-get update && apt-get -s dist-upgrade`. Przerwać, jeśli usuwa pakiet `proxmox-*` lub `pve-*`.
4. **Aktualizacja:** `apt-get dist-upgrade -y`. Zapisać wersje `pveversion` i `proxmox-backup-manager versions` przed i po.
5. **Restart tylko przy nowym jądrze:** porównać `uname -r` z najnowszym `/boot/vmlinuz-*`.
    - ASUS: `reboot`, potem kontrola PBS (`:8007`, `proxmox-backup-manager datastore list`, datastore `wd12`) i `systemctl poweroff`.
    - Lenovo: najpierw komentarz-checkpoint w zgłoszeniu okna, potem `systemd-run --on-active=60 systemctl reboot`. Po restarcie właściciel pisze w Claude Code „kontynuuj”. Usługa `claude-rc` startuje sama.
6. **Kontrola:** `systemctl --failed` na hoście, wszyscy goście działają (`onboot=1`), `claude-gate` i `update-report` działają, kafelki Homepage są zielone. Sprawdzić Immich (`/api/server/ping`), Vaultwarden (`/alive`), AdGuard (`:80`) i Home Assistant (`:8123`).
7. **Dziennik:** komentarz w zgłoszeniu okna z hostem, wersjami przed → po, informacją o restarcie, wynikiem kontroli i ewentualnym powrotem.

### Powrót

| Problem | Działanie |
|---|---|
| Gość nie działa po aktualizacji | `pct rollback <id> pre-<zadanie>` / `qm rollback` |
| Host nie startuje z nowym jądrem | Właściciel przy konsoli wybiera poprzednie jądro w GRUB. Potem `proxmox-boot-tool kernel pin <wersja>` do czasu poprawki |
| Pakiet psuje usługę | `apt install <pakiet>=<wersja>` z `/var/cache/apt/archives`, wpis w zgłoszeniu |

**Sprzątanie po 7 dniach:** migawki `pre-<zadanie>`, `/root/etc-pre-<zadanie>.tgz` i stare jądra (`apt autoremove`; zostają dwa ostatnie).
