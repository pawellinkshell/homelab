# Homepage — panel startowy homelabu

Konfiguracja [Homepage](https://gethomepage.dev) działającego w CT 101 `docker` w katalogu `/opt/homepage`.
Panel: <http://192.168.51.12:3000>.

## Zasady

- Homepage **linkuje** do dokumentacji (zakładki), nie dubluje jej treści.
- Sekrety nie trafiają do repo. Konfiguracja odwołuje się do nich przez `{{HOMEPAGE_VAR_*}}`, a wartości są w `/opt/homepage/.env` (chmod 600, wzór w `.env.example`).
- Homepage ma własne poświadczenia tylko do odczytu, inne niż token agenta z CT 103:

| Źródło | Poświadczenie | Uprawnienia |
|---|---|---|
| Lenovo PVE | `homepage@pve!homepage` | `PVEAuditor` |
| ASUS PVE | `homepage@pve!homepage` (osobny realm na ASUS-ie) | `PVEAuditor` |
| PBS | `homepage@pbs!homepage` | `Audit` |
| Glances na obu hostach | użytkownik `glances` + hasło | tylko wtyczki `sensors` i `fs` — patrz [`deploy/glances`](../glances/README.md) |

- **Nie wczytuj `.env` przez `source`/`.`** — przy błędzie składni bash wypisuje linię razem z sekretem. Czytaj pojedyncze zmienne: `grep -m1 '^NAZWA=' .env | cut -d= -f2-`.
- Wklejając sekret przy `read -rsp`, wklej **tylko** wartość. Niepoprawna wartość (np. z cudzysłowem) trafia do YAML-a i psuje wszystkie kafelki naraz.

## Kafelki

| Grupa | Kafelek | Źródło danych | Co pokazuje |
|---|---|---|---|
| Proxmox | Lenovo PVE | API PVE `pve` + Glances `.10` | VM, CT, CPU, RAM; temp. CPU (`Package id 0`), zajętość `/` i Cruciala |
| Proxmox | ASUS PVE | API PVE `pbs` + Glances `.14` | jw.; temp. CPU, zajętość `/` i WD12 |
| Kopie zapasowe | PBS · WD12 | API PBS | zajętość `wd12`, nieudane zadania 24 h, CPU, RAM |
| Kopie zapasowe | Kopie na WD12 | API PBS `admin/datastore/wd12/groups` | czas ostatniej kopii każdej grupy |
| Kopie zapasowe | Ostatni vzdump | API PVE Lenovo `nodes/pve/tasks` | wynik, start i koniec ostatniego `vzdump` |

ASUS jest włączany tylko na nocny backup, więc poza oknem ok. 01:45–04:47 kafelki ASUS PVE, PBS i „Kopie na WD12” pokazują błąd połączenia — to oczekiwane. „Ostatni vzdump” czyta dane z Lenovo i działa zawsze.

Glances zwraca listy, a kafelki biorą pozycje `sensors.0`, `fs.0`, `fs.1`. Kolejność jest stała dzięki filtrom `show` w `/etc/glances/glances.conf` na hostach (patrz [`deploy/glances`](../glances/README.md)) — bez nich pierwszy czujnik zależy od kolejności ładowania sterowników.

## Wdrożenie zmian

```bash
scp docker-compose.yml .env.example docker:/opt/homepage/
scp config/*.yaml docker:/opt/homepage/config/
ssh docker 'cd /opt/homepage && docker compose config -q && docker compose up -d'
```

Pliki w `config/` Homepage przeładowuje bez restartu; zmiana `docker-compose.yml` lub `.env` wymaga `docker compose up -d`.

## Uwagi

- Port jest powiązany tylko z `192.168.51.12`; adres CT 101 trzyma rezerwacja DHCP na routerze.
- `docker.yaml`, `kubernetes.yaml`, `custom.css`, `custom.js` to puste pliki domyślne tworzone przez Homepage — nie są wersjonowane.
