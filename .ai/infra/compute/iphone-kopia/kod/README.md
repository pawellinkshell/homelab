# CT 201 `iphone-kopia` na ASUS-ie

Kontener, w którym wieczorem (po starcie ASUS-a w oknie 20:30–23:00) powstaje kopia iPhone'a. Jak działa sama kopia, instalacja, parowanie i powiadomienia: [README modułu iphone-kopia](../../../../modules/iphone-kopia/kod/README.md).

## Pliki

| Plik w repo | Gdzie | Rola |
|---|---|---|
| [`ct/setup.sh`](ct/setup.sh) | CT 201, root | Instalacja (idempotentna): usuwa stary netmuxd, instaluje `libimobiledevice-utils` i `usbmuxd` z Debiana, skrypty, `usbmuxd.service` |
| [`ct/usbmuxd.service`](ct/usbmuxd.service) | CT 201 | Zastępuje jednostkę Debiana (tę uruchamia udev, którego w CT nie ma): `usbmuxd` działa stale jako root, tylko kabel; rekordy parowania w `/srv/iphone/lockdown` (dowiązanie `/var/lib/lockdown`) |
| [`ct/iphone-kopia`](ct/iphone-kopia) | CT 201, `/usr/local/sbin` | Jedna próba kopii. Kod 0 = kopia, 3 = brak telefonu, 4 = szyfrowanie wyłączone (bez kopii), 1 = błąd albo druga kopia w tym samym czasie. Gdy telefonu nie widać, restartuje `usbmuxd` (w CT nie ma udev). Po sukcesie webhook do Home Assistanta |
| [`ct/iphone-kopia-paruj`](ct/iphone-kopia-paruj) | CT 201 | Jednorazowo: parowanie kablem (`idevicepair`), szyfrowanie |
| [`ct/iphone-kopia-sprawdz`](ct/iphone-kopia-sprawdz) | CT 201 | Test odtwarzalności: odszyfrowanie manifestu i jednego pliku |
| [`ct/requirements-narzedzia.txt`](ct/requirements-narzedzia.txt) | CT 201 | Wersja `iphone-backup-decrypt`; `iphone-kopia-sprawdz` instaluje go w tymczasowym venv i usuwa |

## Kontener

CT 201 na ASUS-ie (węzeł `pbs`), Debian 13, **uprzywilejowany**, bo parowanie i kopia idą przez USB telefonu. Numer 201, żeby grupa nie myliła się z kopiami gości Lenovo (100–105) w tym samym datastore. Adres `192.168.51.18` ([mapa adresów](../../../nodes/network/kod/README.md#adresacja-sieci-19216851024)).

Na ASUS-ie jako root (nazwy storage i mostu sprawdź w `pvesm status` i `ip -br link`):

```bash
mkdir -p /mnt/datastore/wd12/iphone-kopia && chmod 700 /mnt/datastore/wd12/iphone-kopia
pveam update && pveam available --section system | grep debian-13
pveam download local debian-13-standard_13.<wersja>_amd64.tar.zst
pct create 201 local:vztmpl/debian-13-standard_13.<wersja>_amd64.tar.zst --hostname iphone-kopia \
  --cores 2 --memory 1024 --swap 512 --rootfs local-lvm:8 \
  --net0 name=eth0,bridge=vmbr0,gw=192.168.51.1,ip=192.168.51.18/24,type=veth \
  --nameserver "192.168.51.13 192.168.51.1" --unprivileged 0 --features nesting=1 --onboot 1 --ostype debian \
  --mp0 /mnt/datastore/wd12/iphone-kopia,mp=/srv/iphone,backup=0
cat >> /etc/pve/lxc/201.conf <<'EOF'
lxc.cgroup2.devices.allow: c 189:* rwm
lxc.mount.entry: /dev/bus/usb dev/bus/usb none bind,optional,create=dir
EOF
pct start 201
pct exec 201 -- ip -br addr show eth0
```

Bez `nesting=1` systemd w kontenerze działa w trybie awaryjnym (`systemd-logind` `226/NAMESPACE`, [HOM-1147](https://linear.app/pawel-linkshell-homelab/issue/HOM-1147)). Odmowy AppArmor `lxc-201` w dzienniku hosta przy samym starcie CT są niegroźne: to próby zabezpieczeń systemd, które działa bez nich.

Rezerwacja na routerze: MAC z `pct config 201 | grep net0`, adres `.18`, nazwa `iphone-kopia`.
