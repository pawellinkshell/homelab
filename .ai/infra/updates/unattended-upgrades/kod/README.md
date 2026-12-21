# unattended-upgrades — poprawki bezpieczeństwa w kontenerach LXC

Faza 3 projektu [Aktualizacje](../../../../platform/standards/updates/kod/README.md) ([HOM-43](https://linear.app/pawel-linkshell-homelab/issue/HOM-43)). Dotyczy CT 101 (`docker`), CT 102 (`adguard`), CT 103 (`claude`) CT 104 (`orca`, od [HOM-52](https://linear.app/pawel-linkshell-homelab/issue/HOM-52)) CT 105 (`gh-runner`, od [HOM-212](https://linear.app/pawel-linkshell-homelab/issue/HOM-212)) CT 106 (`nas`, od [HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281); instalacja przy tworzeniu CT przez `.ai/infra/compute/nas/kod/utworz-ct.sh`), CT 107 (`lab`, od [HOM-230](https://linear.app/pawel-linkshell-homelab/issue/HOM-230), `.ai/infra/compute/lab/kod/utworz-ct.sh`, plus `53lab-caddy` dla Caddy), CT 108 (`bramka`, od [HOM-309](https://linear.app/pawel-linkshell-homelab/issue/HOM-309), `.ai/platform/engine/bramka/kod/utworz-ct.sh`, plus `53bramka-docker`) oraz CT 109 (`krytyczne`, od [HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359); instalacja przy tworzeniu CT przez `.ai/infra/compute/krytyczne/kod/utworz-ct.sh`, plus `53krytyczne-docker` dla Dockera z download.docker.com).

## Zasady

- **Tylko repozytorium security Debiana** (`${distro_codename}-security`). Wydania punktowe (`trixie`, `trixie-updates`) i repozytoria zewnętrzne, np. Dockera, się nie aktualizują. Te zmiany widać w kafelkach „Systemy” i „Aplikacje” i robi je agent albo człowiek w oknie serwisowym.
- **Bez restartu.** `Automatic-Reboot "false"`. Gdy pakiet zażąda restartu (`/run/reboot-required`), kafelek pokaże „🔄 restart kontenera zalecany”.
- **Bez usuwania pakietów.** Wyłączone `Remove-Unused-Dependencies` i podobne opcje.
- **Poza oknem backupu** (01:55–05:00). Listy apt odświeżają się o 05:15 (+ do 10 min), a poprawki instalują się o 05:30 (+ do 15 min). `Persistent=false`, więc po starcie kontenera przebieg nie jest nadrabiany. Inaczej mógłby trafić w okno backupu.

## Pliki

| Plik w repo | W kontenerze |
|---|---|
| `20auto-upgrades` | `/etc/apt/apt.conf.d/20auto-upgrades`: włącza codzienne odświeżanie list i unattended-upgrades |
| `52homelab-unattended-upgrades` | `/etc/apt/apt.conf.d/52homelab-unattended-upgrades`: czyści listę źródeł z `50unattended-upgrades` (`#clear`) i zostawia tylko security |
| `apt-daily.timer.conf` | `/etc/systemd/system/apt-daily.timer.d/homelab.conf` |
| `apt-daily-upgrade.timer.conf` | `/etc/systemd/system/apt-daily-upgrade.timer.d/homelab.conf` |
| `install.sh` | Uruchamiany na `pve`: instaluje pakiet i wgrywa pliki przez `pct exec` / `pct push` |

Debianowego `50unattended-upgrades` nie zmieniamy. Nasz plik ma wyższy numer, więc nadpisuje jego ustawienia.

## Instalacja / aktualizacja

Zmiana plików konfiguracji w CT, gdy pakiet jest już zainstalowany: `ssh pve-op deploy unattended-upgrades` **w nocy** (23:00–06:00 poza oknem backupu, bo cele obejmują CT 101 i 102), według [`manifest.json`](manifest.json). Manifest obejmuje wszystkie CT 101–109 ([HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420)), więc kontrola rozjazdu (`ssh pve-op drift`) pokaże CT, w którym konfiguracja odstaje od `main`. Nowy CT albo pierwsza instalacja pakietu: `install.sh` jak niżej, a numer CT dopisz do `manifest.json` w tym samym PR.

Z CT 103, przy włączonym dostępie do `pve` w claude-gate:

```bash
cd .ai/infra/updates/unattended-upgrades/kod
tar -cf - install.sh 20auto-upgrades 52homelab-unattended-upgrades apt-daily*.timer.conf | ssh pve 'set -e
  rm -rf /tmp/uu && mkdir /tmp/uu && tar -C /tmp/uu -xf -
  sudo /tmp/uu/install.sh 101 102 103 104; rm -rf /tmp/uu'
```

Skrypt na koniec pokazuje następne uruchomienie timerów i aktywną listę źródeł (`apt-config dump`).

## Sprawdzenie

- Kafelek „Systemy” (strona Kopie i aktualizacje): wiersz CT dopisuje **auto-poprawki**, gdy przebieg ma ostrzeżenie; data ostatniego przebiegu i pakiety są pod `/api/updates/ct10x`. Dane zbiera [`update-report`](../../update-report/kod/README.md) na `pve` z `/var/log/unattended-upgrades/unattended-upgrades.log`.
- Ręcznie: `pct exec 101 -- tail -n 20 /var/log/unattended-upgrades/unattended-upgrades.log`
- Podgląd bez instalacji: `pct exec 101 -- unattended-upgrade --dry-run -v`. Uwaga: dry-run też zapisuje się w logu i do następnego przebiegu kafelek pokaże „w toku”.

| Pole „Auto-poprawki” | Znaczenie |
|---|---|
| ✅ `<czas>` · nic do zainstalowania / zainstalowano … | Ostatni przebieg zakończony |
| ⏳ jeszcze nie działało | Zainstalowane, przebieg o 05:30 jeszcze nie nastąpił |
| ⚠️ błąd | W logu przebiegu jest `ERROR` |
| ⚠️ dawno nie działało | Ostatni przebieg ma ponad 36 h (dla CT na ASUS-ie wiek liczony od czasu nocnego raportu, nie od „teraz”) |
| ⚪ nie zainstalowane | Brak pakietu `unattended-upgrades` w kontenerze |

## Wycofanie

W kontenerze: `rm /etc/apt/apt.conf.d/20auto-upgrades /etc/apt/apt.conf.d/52homelab-unattended-upgrades`. Bez `20auto-upgrades` przebieg nic nie robi. Pakiet można też usunąć: `apt-get purge unattended-upgrades`.

CT 102 i CT 103 można przywrócić z migawki. CT 101 nie obsługuje migawek (bind mount), ale poprawki security Debiana nie dotykają Dockera ani stosów compose.

## Wdrożenie fazy 3 (HOM-43)

[HOM-43](https://linear.app/pawel-linkshell-homelab/issue/HOM-43). CT 101, 102 i 103 same instalują poprawki z repozytorium security Debiana przez `unattended-upgrades`.

| Ustawienie | Wartość |
|---|---|
| Źródła | Tylko `trixie-security`. Wydania punktowe i repozytoria zewnętrzne (np. Docker) bez zmian |
| Godzina | Listy apt o 05:15, instalacja o 05:30 (z losowym opóźnieniem do 15 min), czyli po oknie backupu 01:55–05:00 |
| Restart | Nigdy automatycznie. Kafelek pokazuje „🔄 restart kontenera zalecany”, gdy pakiet tego wymaga |
| Usuwanie pakietów | Wyłączone |
| Widoczność | Wiersze CT w kafelku „Systemy”: dopisek „auto-poprawki”, gdy przebieg ma ostrzeżenie; szczegóły (czas przebiegu, pakiety) pod `/api/updates/ct10x` |

Pliki i instalacja: ta strona.

**Wdrożone 2026-11-07 ok. 14:17** przez agenta (`install.sh` na `pve`):

- Przed instalacją zrobiono migawki `pre-hom43` CT 102 i CT 103. CT 101 nie obsługuje migawek, ale pakiety Dockera (`docker-ce`, `containerd.io`) pochodzą z `download.docker.com`, więc poprawki security Debiana ich nie dotkną.
- Kopie poprzednich plików mają sufiks `.bak-hom43`: `/usr/local/sbin/update-report` na `pve`. Kopie `hoststats.py` i `services.yaml` z CT 101 już nie istnieją: katalog `/opt/homepage` usunięto tam 2026-12-18 ([HOM-1740](https://linear.app/pawel-linkshell-homelab/issue/HOM-1740)).
- Pierwszy przebieg odbędzie się 2026-11-08 ok. 05:30. Według odczytu z 7.11 zainstaluje 6 / 6 / 31 poprawek bezpieczeństwa w CT 101 / 102 / 103.
