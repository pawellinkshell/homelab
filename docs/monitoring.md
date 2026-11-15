# Monitoring kontenerów, dostępności i dysku CT 101

> Zadanie: [HOM-249](https://linear.app/pawel-linkshell-homelab/issue/HOM-249). Ocena i wybór narzędzi: [monitoring-ocena.md](monitoring-ocena.md) (HOM-246).

## Co działa

| Narzędzie | Adres | Co pokazuje | Kafelek Homepage |
|---|---|---|---|
| Beszel | [http://192.168.51.12:8160](http://192.168.51.12:8160) | CPU, RAM i sieć **każdego kontenera Dockera** w CT 101, z historią | „Kontenery CT 101” (Infrastruktura → Hosty) |
| Gatus | [http://192.168.51.12:8170](http://192.168.51.12:8170) | historia dostępności aplikacji, hostów, routera i DNS (sonda co 2 min) | „Dostępność usług” (Infrastruktura → Kontrola) |

Oba działają w stosie Homepage w CT 101 (`deploy/homepage/docker-compose.yml`), więc wdraża je `pve-op app-deploy homepage`, a obrazy aktualizuje Renovate (automatyczne scalanie jak reszta stosu) i pokazuje WUD.

### Beszel

- Hub (`beszel`, port 8160) i agent (`beszel-agent`) w sieci stosu. Agent czyta Dockera **tylko przez `docker-socket-proxy`** (bez gniazda Dockera, bez zapisu), kontener agenta jest tylko do odczytu.
- Hub łączy się z agentem po SSH w sieci stosu; klucz huba leży w `/opt/homepage/beszel-data/id_ed25519`, a jego część publiczna w `/opt/homepage/beszel-agent.env` (`KEY=`).
- Konto: `admin@homelab.home`. Hasło wygenerowano w CT 101 i jest tylko w `/opt/homepage/beszel.env` (600). Odczyt w CT 101: `grep -m1 '^USER_PASSWORD=' /opt/homepage/beszel.env | cut -d= -f2-`. Zmiana hasła: w Beszelu (ustawienia konta); plik `beszel.env` działa tylko przy pierwszym starcie.
- Agentów na hostach PVE nie ma (poza zakresem; hosty pokazuje `hoststats`).

### Gatus

- Konfiguracja wyłącznie z repo: `deploy/homepage/gatus/config.yaml` (sondy jak `siteMonitor` na kafelkach + hosty, router, DNS AdGuard). Zmiana = PR, potem `app-deploy homepage` (restart `gatus`).
- Każda sonda HTTP ma warunek `[CONNECTED] == true`. Bez niego brak połączenia (status 0) spełniał `[STATUS] < 500` i sonda była zielona mimo błędu ([HOM-308](https://linear.app/pawel-linkshell-homelab/issue/HOM-308)).
- ASUS (PVE `:8006`, PBS `:8007`): Gatus pyta hoststats (`GET /api/asus/dostepnosc/pve` i `/pbs`), bo przerwa techniczna Gatusa wycisza tylko powiadomienia, a wynik i tak trafia do historii. hoststats łączy się z portem ASUS-a: działa → zielony; nie odpowiada poza oknem backupu → zielony z opisem „uśpiony”; nie odpowiada w oknie 02:05–04:40 → czerwony.
- Home Assistant: sonda na `http://192.168.51.11` (port 80; 8123 jest zamknięty).
- Bez powiadomień: awarie widać na kafelku i na stronie Gatusa.

### Kopie

Dane obu narzędzi leżą na dysku CT 101 (`/opt/homepage/beszel-data`, `beszel-agent-data`, `gatus-data`), więc obejmuje je nocny `vzdump`. Strata = tylko historia wykresów; konfiguracja Gatusa jest w repo.

## Dysk CT 101: polityka miejsca

Stan 15.11.2026: dysk systemowy CT 101 ma 59 GB i był zajęty w 90 %. Prawie całość to obrazy Dockera (40,7 GB) i pamięć podręczna budowania (6 GB).

| Co | Jak | Gdzie |
|---|---|---|
| Jednorazowe sprzątanie 15.11 | usunięte nieużywane obrazy i cała pamięć budowania: **90 % → 76 %** (wolne 6 → 14 GB) | `sprzatanie.py --teraz` |
| Sprzątanie co tydzień | niedziela 07:10 (po sobotnim oknie Renovate, poza oknem backupu): usuwa obrazy, których żaden kontener nie używa **od 7 dni**, i pamięć budowania starszą niż 7 dni | `homelab-sprzatanie.timer` w CT 103 (`deploy/smoke`), przez `ssh docker` |
| Obraz do wycofania | dla każdego obrazu, którego używa kontener, zostaje **jedna poprzednia wersja** (najnowsza starsza od używanej), żeby `app-rollback` i `renowacja` miały do czego wrócić | ta sama reguła w `sprzatanie.py` |
| Logi kontenerów | Docker pisze logi do `journald` (`/etc/docker/daemon.json`); journald sam ogranicza dziennik (domyślnie 10 % dysku, maks. 4 GB). 15.11: 0,9 GB. Osobna rotacja `json-file` niepotrzebna | CT 101 |
| Alarm | zajętość **≥ 85 %**: linia „hosty” na kafelku „Stan homelabu” żółknie (≥ 95 % czerwona), a „Testy działania” pokazują błąd `homepage: dysk CT 101` | `hoststats` (`/api/summary` → `dysk_ct101`) + smoke |
| Zapas | powiększenie dysku z 59 do 100 GB (`local-lvm` ma 261 GB wolnego), bez restartu | właściciel, prośba w HOM-249 |

Ręczne sprawdzenie planu bez usuwania (z CT 103):

```bash
python3 /usr/local/lib/homelab-smoke/sprzatanie.py --sucho
```

Dlaczego nie samo `docker image prune -a --filter until=168h`: filtr `until` liczy wiek **obrazu** (datę zbudowania), a nie czas od ostatniego użycia, więc usunąłby poprzednią wersję potrzebną do wycofania. Skrypt zapamiętuje, od kiedy obraz jest nieużywany (`/var/lib/homelab-sprzatanie/stan.json`).

Skutek uboczny: obrazy bazowe używane tylko do budowania lokalnych obrazów (np. `python:3-alpine`) znikną po 7 dniach i przy następnym budowaniu pobiorą się ponownie. To kilkadziesiąt MB, więc zostaje tak.
