# Glances na hostach PVE

Glances udostępnia Homepage temperaturę CPU, baterię, zajętość systemów plików oraz prędkość i ruch karty sieciowej hosta. Na Lenovo dodatkowo obciążenie procesora i pamięć dla wykresów na żywo (grupa „Na żywo — Lenovo”, [HOM-243](https://linear.app/pawel-linkshell-homelab/issue/HOM-243)). Proxmox nie podaje temperatur w swoim API.

| Host | Adres API | Usługa |
|---|---|---|
| Lenovo `pve` | `http://192.168.51.10:61208/api/4/` | `glances-api@192.168.51.10` |
| ASUS `pbs` | `http://192.168.51.14:61208/api/4/` | `glances-api@192.168.51.14` |

Zakres jest celowo wąski:

- tylko REST API (`--disable-webui`),
- tylko wtyczki `sensors`, `fs`, `network` (prędkość karty i ruch) oraz `cpu`, `mem`, `load` i `quicklook` (obciążenie procesora, pamięć, nazwa procesora), więc API nie pokazuje listy procesów ani ich argumentów,
- logowanie Basic auth: użytkownik `glances` i hasło z pliku `/root/.config/glances/glances.pwd`,
- bez sprawdzania aktualizacji w PyPI.

## Instalacja (root na hoście)

Przykład dla Lenovo. Na ASUS-ie podstaw adres `192.168.51.14`.

```bash
apt update && apt install -y --no-install-recommends glances python3-uvicorn
systemctl disable --now glances.service   # domyślna usługa pakietu (tryb XML-RPC), niepotrzebna
glances -w --disable-webui --password     # ustaw hasło, zapisz (Yes), poczekaj na start, Ctrl+C
cp glances-api@.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now glances-api@192.168.51.10
curl -s -u glances http://192.168.51.10:61208/api/4/sensors | head -c 300
```

Po instalacji ustaw filtry w `/etc/glances/glances.conf`, żeby API zwracało tylko temperaturę pakietu CPU, baterię i wybrane dyski (Homepage bierze kolejne pozycje list: `sensors.0` temperatura, `sensors.1` bateria — Glances dokleja baterię po temperaturach):

```bash
# Lenovo (na ASUS-ie: /mnt/datastore/wd12 i glances-api@192.168.51.14)
sed -i 's|^#show=CPU\.\*|show=Package id 0,Battery,BAT .*|; s|^#show=/,/srv|show=/,/mnt/crucial,/dev/mapper/pve-root,/dev/sd.*|' /etc/glances/glances.conf
systemctl restart glances-api@192.168.51.10
```

W sekcji `[network]` pokaż tylko fizyczną kartę hosta i wyłącz ukrywanie kart bez adresu IP — w Proxmoxie adres ma mostek `vmbr0`, a nie karta (wynegocjowaną prędkość zna tylko karta):

```bash
# Lenovo (na ASUS-ie: show=nic0 i glances-api@192.168.51.14)
sed -i 's/^hide_no_ip=True/hide_no_ip=False/; /^\[network\]/,/^\[/ s/^hide=docker\.\*,lo$/show=enx6c1ff7d340ad/' /etc/glances/glances.conf
systemctl restart glances-api@192.168.51.10
```

Filtr `show` w sekcji `[fs]` musi pasować i do punktu montowania, i do nazwy urządzenia (stąd `/dev/mapper/pve-root` i `/dev/sd.*`), inaczej Glances ukryje dysk.

Hasło Homepage czyta z `HOMEPAGE_VAR_GLANCES_PASSWORD` w `/opt/homepage/.env`. Używaj tylko liter i cyfr: `$` w pliku `.env` interpretuje Docker Compose.

## Zmiana pliku usługi na `pve`

Po merge'u zmiany w `glances-api@.service`: `ssh pve-op deploy glances` (instalacja według [`manifest.json`](manifest.json), `daemon-reload` i restart `glances-api@192.168.51.10`). Filtry w `/etc/glances/glances.conf` i hasło zostają ręczne. ASUS: ręcznie jak wyżej.

## Włączenie wtyczki `network` na działającym hoście

Gdy jednostka była zainstalowana przed dodaniem wtyczki `network` (HOM-39):

```bash
sed -i 's/--enable-plugin sensors,fs /--enable-plugin sensors,fs,network /' /etc/systemd/system/glances-api@.service
systemctl daemon-reload && systemctl restart glances-api@192.168.51.10   # na ASUS-ie: @192.168.51.14
```
