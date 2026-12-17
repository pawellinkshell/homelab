# Kopia iPhone'a na ASUS-ie (CT 201 `iphone-kopia`)

Pełna, zaszyfrowana kopia iPhone'a co noc przez Wi-Fi, zamiast Kopii iCloud ([HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120)). Zdjęcia i filmy są już w Immichu. Kopia zawiera resztę: ustawienia, wiadomości, dane aplikacji, hasła i Zdrowie (te dwa tylko w kopii zaszyfrowanej).

Bez płatnej chmury i bez kopii pośredniej na laptopie. Narzędzia są nieoficjalne (libimobiledevice, netmuxd). Po dużej aktualizacji iOS kopia przez Wi-Fi może przestać działać do czasu poprawki. Dlatego Home Assistant powiadamia, gdy kopii brak dłużej niż 3 dni. Awaryjnie zostaje kabel.

## Jak działa

| Godzina | Co się dzieje |
|---|---|
| 01:00 | Lenovo budzi ASUS-a (WoL); CT 201 startuje sam (`onboot`) |
| 02:05 | `iphone-kopia-noc.timer` na ASUS-ie: w CT 201 `iphone-kopia` szuka telefonu (kabel, potem Wi-Fi) i robi kopię `idevicebackup2` |
| co 20 min do 04:15 | Gdy telefonu nie ma w sieci, kolejna próba |
| po kopii | Kopia katalogu do PBS na tym samym ASUS-ie: grupa `host/iphone-auto`, retencja 7 dziennych, 4 tygodniowe, 6 miesięcznych |
| zawsze | Poprawki bezpieczeństwa w CT 201 (`unattended-upgrade`); jego zwykłe timery 05:15/05:30 nie działają, bo ASUS jest wtedy wyłączony |
| ~04:47 | Lenovo wyłącza ASUS-a; jeśli kopia iPhone'a jeszcze trwa, wyłączenie czeka na nią (najwyżej 90 min) |

Telefon musi być w nocy w domowym Wi-Fi, najlepiej na ładowarce. iOS ogłasza się w sieci (mDNS) zwykle wtedy, gdy się ładuje.

Dane leżą na WD12 w `/mnt/datastore/wd12/iphone-kopia` (w CT: `/srv/iphone`). To katalog obok danych PBS, nie w datastore. PBS czyta tylko swoje katalogi (`.chunks`, `vm`, `ct`, `host`, `ns`), tak jak pomija `lost+found` na ext4.

| Katalog | Zawartość |
|---|---|
| `kopia/<UDID>/` | Kopia `idevicebackup2`, jeden aktualny stan (każdy plik zaszyfrowany przez iOS) |
| `lockdown/` | Rekord parowania (`<UDID>.plist`) i tożsamość hosta; bez niego trzeba parować od nowa |
| `stan.json` | Ostatnia próba i ostatnia udana kopia |

`idevicebackup2` trzyma tylko jeden stan, więc historię daje PBS. Zmienione pliki iOS szyfruje osobno, a reszta zostaje bez zmian, więc PBS deduplikuje kolejne noce. Tryb `--change-detection-mode metadata` czyta tylko pliki ze zmienionymi metadanymi.

To jest wersjonowanie na tym samym dysku, nie druga lokalizacja. Kopię poza domem opisuje [HOM-17](https://linear.app/pawel-linkshell-homelab/issue/HOM-17).

## Pliki

Część CT (`ct/`) leży w `deploy/iphone-kopia/ct/`.

| Plik w repo | Gdzie | Rola |
|---|---|---|
| [`ct/setup.sh`](../../../../deploy/iphone-kopia/ct/setup.sh) | CT 201, root | Instalacja (idempotentna): `libimobiledevice-utils`, netmuxd z GitHuba (wersja przypięta, SHA-256 z informacji o wydaniu), skrypty, `netmuxd.service` |
| [`ct/netmuxd.service`](../../../../deploy/iphone-kopia/ct/netmuxd.service) | CT 201 | netmuxd zamiast `usbmuxd`: USB i Wi-Fi (mDNS) na tym samym gnieździe `/var/run/usbmuxd`; rekordy parowania w `/srv/iphone/lockdown` |
| [`ct/iphone-kopia`](../../../../deploy/iphone-kopia/ct/iphone-kopia) | CT 201, `/usr/local/sbin` | Jedna próba kopii. Kod 0 = kopia, 3 = brak telefonu, 4 = szyfrowanie wyłączone (bez kopii), 1 = błąd. Po sukcesie webhook do Home Assistanta |
| [`ct/iphone-kopia-paruj`](../../../../deploy/iphone-kopia/ct/iphone-kopia-paruj) | CT 201 | Jednorazowo: parowanie kablem, Wi-Fi, szyfrowanie |
| [`ct/iphone-kopia-sprawdz`](../../../../deploy/iphone-kopia/ct/iphone-kopia-sprawdz) | CT 201 | Test odtwarzalności: odszyfrowanie manifestu i jednego pliku |
| [`ct/requirements-narzedzia.txt`](../../../../deploy/iphone-kopia/ct/requirements-narzedzia.txt) | CT 201 | Wersje `pymobiledevice3` i `iphone-backup-decrypt`; oba skrypty instalują je w tymczasowym venv i usuwają |
| [`asus/iphone-kopia-noc`](asus/iphone-kopia-noc) + `.service` + `.timer` | ASUS `pbs` | Noc: próby, kopia do PBS, poprawki w CT |
| [`asus/asus-poweroff-po-iphone`](asus/asus-poweroff-po-iphone) | ASUS `pbs` | Wymuszone polecenie klucza wyłączania z Lenovo: czeka na kopię iPhone'a |
| [`asus/install.sh`](asus/install.sh) | ASUS `pbs`, root | Instaluje część na hoście i włącza timer |
| [`ha/iphone-kopia.yaml`](ha/iphone-kopia.yaml) | Home Assistant | Dwie automatyzacje: zapis ostatniej kopii, alarm po 3 dniach |
| [`test_iphone_kopia.py`](test_iphone_kopia.py) | repo | Testy skryptów na atrapach: `python3 .ai/modules/iphone-kopia/kod/test_iphone_kopia.py` |

## Kontener

CT 201 na ASUS-ie (węzeł `pbs`), Debian 13, **uprzywilejowany**, bo parowanie i awaryjna kopia idą przez USB telefonu. Numer 201, żeby grupa nie myliła się z kopiami gości Lenovo (100–105) w tym samym datastore. Adres `192.168.51.18` ([mapa adresów](../../../../docs/service-addresses.md#adresacja)).

Na ASUS-ie jako root (nazwy storage i mostu sprawdź w `pvesm status` i `ip -br link`):

```bash
mkdir -p /mnt/datastore/wd12/iphone-kopia && chmod 700 /mnt/datastore/wd12/iphone-kopia
pveam update && pveam available --section system | grep debian-13
pveam download local debian-13-standard_13.<wersja>_amd64.tar.zst
pct create 201 local:vztmpl/debian-13-standard_13.<wersja>_amd64.tar.zst --hostname iphone-kopia \
  --cores 2 --memory 1024 --swap 512 --rootfs local-lvm:8 \
  --net0 name=eth0,bridge=vmbr0,gw=192.168.51.1,ip=192.168.51.18/24,type=veth \
  --nameserver "192.168.51.13 192.168.51.1" --unprivileged 0 --onboot 1 --ostype debian \
  --mp0 /mnt/datastore/wd12/iphone-kopia,mp=/srv/iphone,backup=0
cat >> /etc/pve/lxc/201.conf <<'EOF'
lxc.cgroup2.devices.allow: c 189:* rwm
lxc.mount.entry: /dev/bus/usb dev/bus/usb none bind,optional,create=dir
EOF
pct start 201
pct exec 201 -- ip -br addr show eth0
```

Rezerwacja na routerze: MAC z `pct config 201 | grep net0`, adres `.18`, nazwa `iphone-kopia`.

## Instalacja

Pliki z tego katalogu i katalog `ct/` z `deploy/iphone-kopia/ct/` trafiają na ASUS-a (np. do `/root/iphone-kopia`, z `ct/` jako podkatalogiem), potem jako root na ASUS-ie:

```bash
cd /root/iphone-kopia
pct exec 201 -- mkdir -p /root/iphone-kopia
for f in ct/*; do pct push 201 "$f" "/root/iphone-kopia/$(basename "$f")"; done
pct exec 201 -- bash /root/iphone-kopia/setup.sh
bash asus/install.sh
```

Automatyczne poprawki w CT: [`.ai/infra/updates/unattended-upgrades/kod/install.sh 201`](../../../../.ai/infra/updates/unattended-upgrades/kod/README.md), uruchomione na ASUS-ie. Raport aktualizacji ASUS-a ([`.ai/infra/updates/update-report/kod`](../../../../.ai/infra/updates/update-report/kod/README.md)) w nowej wersji pokazuje CT 201 w kafelku „Systemy”; skopiuj go na ASUS-a tak jak wcześniej.

## Parowanie

Raz, przy włączonym ASUS-ie (włącz go ręcznie albo zrób to w oknie nocnym):

1. iPhone kablem USB-C do ASUS-a, telefon odblokowany.
2. Na ASUS-ie: `pct exec 201 -- /usr/local/sbin/iphone-kopia-paruj` (pełna ścieżka: `pct exec` nie szuka w `/usr/local/sbin`).
3. Na telefonie: „Zaufaj” i kod.
4. Skrypt włącza połączenia przez Wi-Fi i pyta o **hasło kopii**. Najpierw zapisz je w sejfie (Vaultwarden, kolekcja `Infrastruktura`, wpis „iPhone — hasło kopii”). Bez hasła kopia jest bezużyteczna, a iOS nie pozwala go odzyskać; zmiana wymaga resetu ustawień telefonu.
5. Odłącz kabel. Skrypt sprawdza, czy telefon widać przez Wi-Fi (`idevice_id -n`).

Rekord parowania jest na WD12 (`/srv/iphone/lockdown`), więc przeżyje odtworzenie CT. Gdy iOS go unieważni (np. „Resetuj lokalizację i prywatność”), powtórz parowanie.

## Pierwsza pełna kopia

Pierwsza kopia ma ok. 100–200 GB i nie zmieści się w nocnym oknie. Zrób ją kablem przy włączonym ASUS-ie w dzień:

```bash
pct exec 201 -- env IK_BACKUP_TIMEOUT=8h /usr/local/sbin/iphone-kopia
systemctl start iphone-kopia-noc.service     # druga, mała kopia + pierwszy zapis do PBS
journalctl -u iphone-kopia-noc.service -n 30 --no-pager
```

Potem wyłącz ASUS-a (`ssh pve-op asus-poweroff` albo przycisk). Kolejne noce robią tylko przyrosty.

## Historia w PBS

Token tylko dla tej kopii, na ASUS-ie jako root:

```bash
proxmox-backup-manager user create iphone-kopia@pbs
proxmox-backup-manager user generate-token iphone-kopia@pbs asus      # pokazuje sekret raz
proxmox-backup-manager acl update /datastore/wd12 DatastorePowerUser --auth-id 'iphone-kopia@pbs!asus'
FP=$(proxmox-backup-manager cert info | awk '/Fingerprint/ {print $NF}')
read -rs -p 'Sekret tokenu: ' S; echo
umask 077
printf 'PBS_REPOSITORY=iphone-kopia@pbs!asus@localhost:wd12\nPBS_PASSWORD=%s\nPBS_FINGERPRINT=%s\n' "$S" "$FP" \
  > /etc/proxmox-backup/iphone-kopia.env
unset S
```

`DatastorePowerUser` pozwala dodawać kopie i przycinać tylko własne grupy (jak token Immicha z Lenovo).

## Wyłączanie ASUS-a

Lenovo (nocny `pbs-poweroff` i `ssh pve-op asus-poweroff`) wyłącza ASUS-a kluczem z wymuszonym poleceniem `systemctl poweroff --no-block` ([ASUS PVE](../../../../docs/asus-pve-pbs.md#wol-i-wyłączanie)). Kopia iPhone'a może wtedy jeszcze trwać. W `/root/.ssh/authorized_keys` na ASUS-ie, w linii tego klucza (ograniczonej do `192.168.51.10`), zamień tylko wartość `command="…"` na:

```text
command="/usr/local/sbin/asus-poweroff-po-iphone"
```

Pozostałe opcje i sam klucz zostaw bez zmian. Zrób to dopiero po `asus/install.sh`, bo wcześniej skryptu nie ma i wyłączanie przestałoby działać. Gdy `iphone-kopia-noc.service` nie działa, skrypt wyłącza ASUS-a od razu, tak jak dotąd. Gdy działa, czeka na jej koniec, najwyżej 90 minut.

## Powiadomienie w HA

1. Ustawienia → Urządzenia i usługi → Pomocnicy → Utwórz pomocnika → „Data i/lub czas” → nazwa `iphone_kopia_ostatnia`, „Data i czas”.
2. Dwie automatyzacje z [`ha/iphone-kopia.yaml`](ha/iphone-kopia.yaml): każdą wklej osobno (Utwórz automatyzację → ⋮ → „Edytuj w YAML”). W pierwszej wpisz własny losowy `webhook_id` (`openssl rand -hex 24`). W drugiej podmień `notify.mobile_app_iphone` na akcję z automatyzacji „Poczta - raport dzienny”.
3. W CT 201 zapisz adres webhooka:

```bash
pct exec 201 -- bash -c 'read -rs -p "Losowy ciąg webhooka: " H && printf "http://192.168.51.11/api/webhook/%s\n" "$H" > /etc/iphone-kopia/ha.webhook; unset H; chmod 600 /etc/iphone-kopia/ha.webhook; echo'
```

Po następnej udanej kopii pomocnik pokazuje jej czas. Alarm przychodzi o 09:00, gdy ostatnia kopia jest starsza niż 3 dni.

## Test odtwarzalności

Na ASUS-ie: `pct exec 201 -- /usr/local/sbin/iphone-kopia-sprawdz`. Skrypt pyta o hasło kopii, odszyfrowuje manifest do katalogu tymczasowego, pokazuje liczbę plików według domen i odszyfrowuje historię połączeń. Na końcu ma być `TEST ODCZYTU: OK`. Wszystko, co zapisał, usuwa.

Pełne odtworzenie na telefon: `idevicebackup2 restore --system --settings /srv/iphone/kopia` (kablem) albo skopiuj `kopia/<UDID>` z PBS na Maca i odtwórz w Finderze.

## Aktualizacje

| Warstwa | Jak |
|---|---|
| Debian w CT 201 (w tym libimobiledevice) | `unattended-upgrades` (tylko security), uruchamiane co noc przez `iphone-kopia-noc` |
| netmuxd | Renovate otwiera PR z nową wersją w `ct/setup.sh`; po merge'u uruchom `setup.sh` w CT ponownie |
| `pymobiledevice3`, `iphone-backup-decrypt` | Renovate (`ct/requirements-narzedzia.txt`); używane tylko jednorazowo w tymczasowym venv |
| Host ASUS | Jak dotąd: raport aktualizacji, ręczne okno w sobotę |

## Sprawdzenie

- `journalctl -u iphone-kopia-noc.service --since today` na ASUS-ie: „Kopia gotowa” i „Kopia iPhone'a w PBS”.
- `pct exec 201 -- cat /srv/iphone/stan.json`: `wynik`, `ostatnia_udana`.
- Panel PBS → datastore `wd12` → grupa `host/iphone-auto`; kafelek PBS na Homepage pokazuje czas ostatniej kopii grupy, gdy ASUS działa.
- Kafelek „Kopia iPhone'a” (strona Kopie i aktualizacje) i wiersz „CT 201” w kafelku „Systemy”.
