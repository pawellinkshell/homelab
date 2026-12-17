# Monitoring kontenerów i dostępności

> Zadanie: [HOM-249](https://linear.app/pawel-linkshell-homelab/issue/HOM-249). Ocena i wybór narzędzi: [monitoring-ocena.md](monitoring-ocena.md) (HOM-246).

## Co działa

| Narzędzie | Adres | Co pokazuje | Kafelek Homepage |
|---|---|---|---|
| Beszel | [http://192.168.51.26:8160](http://192.168.51.26:8160) | CPU, RAM i sieć **każdego kontenera Dockera** w CT 101, 108, 109 i 110, z historią | „Kontenery CT 101” (Infrastruktura → Monitoring) |
| Gatus | [http://192.168.51.26:8170](http://192.168.51.26:8170) | historia dostępności aplikacji, hostów, routera i DNS (sonda co 2 min) | „Dostępność usług” (Infrastruktura → Monitoring) |

Oba działają w stosie Homepage w CT 109 „krytyczne” (`.ai/modules/homepage/kod/docker-compose.yml`, od [HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)), więc widać je także wtedy, gdy CT 101 stoi. Wdraża je `pve-op app-deploy homepage`, a obrazy aktualizuje Renovate (automatyczne scalanie jak reszta stosu). Część, która musi widzieć Dockera CT 101 (agent Beszela dla CT 101, WUD, `docker-socket-proxy`), jest w stosie `metryki` w CT 101; agenci dla CT 108, 109 i 110 są w stosach `bramka`, `homepage` i `langfuse`.

### Beszel

- Hub (`beszel`, port 8160) w CT 109. Agenty ([HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562), wcześniej tylko CT 101): każdy CT z Dockerem ma własny `beszel-agent` i czyta Dockera **tylko przez `docker-socket-proxy`** (bez gniazda Dockera, bez zapisu, kontener agenta tylko do odczytu).

  | System w Beszelu | Gdzie działa agent | Adres, do którego łączy się hub |
  |---|---|---|
  | CT 101 | stos `metryki` (`/opt/metryki`) | `192.168.51.12:45876` |
  | CT 108 | stos `bramka` (`/usr/local/lib/bramka`) | `192.168.51.25:45876` |
  | CT 109 | stos `homepage` (`/opt/homepage`), obok huba | `beszel-agent:45876` przez sieć Dockera, port **nie** jest opublikowany w LAN |
  | CT 110 | stos `langfuse` (`/opt/langfuse`) | `192.168.51.27:45876` |

  CT 103, 104, 105 i 107 nie mają Dockera (Caddy w CT 107 i usługi CT 103/104 działają bez kontenerów), więc agentów tam nie ma. Powstanie nowy CT z Dockerem: agent w jego stosie, wpis w tej tabeli.
- Agent przyjmuje tylko klucz huba (ten sam we wszystkich agentach). Hub łączy się po SSH; klucz huba leży w CT 109 w `/opt/homepage/beszel-data/id_ed25519`, a jego część publiczna (pierwsze dwa pola `id_ed25519.pub`) w pliku `beszel-agent.env` (`KEY=`, 600, poza repo, w nocnym `vzdump` CT) w katalogu stosu każdego agenta. Wzór: `beszel-agent.env.example` w `.ai/modules/metryki/kod`, `deploy/bramka`, `.ai/modules/homepage/kod`, `.ai/modules/langfuse/kod`. Plik musi istnieć **przed** wdrożeniem stosu z agentem: bez `KEY` agent kończy się błędem i restartuje w pętli, a `pve-op app-deploy` (wymaga stanu `running` wszystkich usług) i `bramka.service` (`up --wait`) się nie udają.
- **Dodanie systemu w hubie** (jednorazowo na CT 108, 109, 110): Beszel → „Add System” → nazwa (np. „CT 109”), host z tabeli, port `45876`, klucz huba jest podany w oknie. Potem w panelu administratora PocketBase (`http://192.168.51.26:8160/_/`, konto huba) → kolekcja `systems` → wiersz systemu → pole `users` → dopisać konto `agent-e2e` (rola `readonly`), tak jak przy CT 101. Obrazy agenta aktualizuje Renovate (CT 101 i 109 także WUD; WUD nie widzi Dockera w CT 108 i 110).
- Konto: `admin@homelab.home`. Hasło jest tylko w `/opt/homepage/beszel.env` (600) w CT 109. Odczyt w CT 109: `grep -m1 '^USER_PASSWORD=' /opt/homepage/beszel.env | cut -d= -f2-`. Beszel ma **dwa osobne konta** o tym samym adresie: zwykłe konto Beszela (strona `/`, kolekcja `users`) i administratora PocketBase (`/_/`). Hasło administratora PocketBase ustawia się na pve (dwa kroki, bo wklejone `read` łapie pusty Enter i pyta ponownie): `P=; while [ -z "$P" ]; do read -rsp 'Hasło: ' P; echo; done`, potem `pct exec 109 -- docker exec beszel /beszel superuser upsert admin@homelab.home "$P"; unset P`. Hasło zwykłego konta: `/_/` → kolekcja `users` → wiersz konta → Password i Password confirm → Save. Plik `beszel.env` działa tylko przy pierwszym starcie.
- Agentów na hostach PVE nie ma (poza zakresem; hosty pokazuje `hoststats`).

### Gatus

- Konfiguracja wyłącznie z repo: `.ai/modules/homepage/kod/gatus/config.yaml` (sondy jak `siteMonitor` na kafelkach + hosty, router, DNS AdGuard). Każda usługa z kafelkiem ma sondę ([HOM-426](https://linear.app/pawel-linkshell-homelab/issue/HOM-426)); usługi bez HTTP w LAN (asystent głosowy na Wyoming, Vaultwarden tylko w tailnecie) Gatus i kafelek sprawdzają przez `http://192.168.51.12:8180/zdrowie/<stos>?uslugi=…` (metryki CT 101: każdy kontener stosu działa). Zmiana = PR, potem `app-deploy homepage` (restart `gatus`).
- Każda sonda HTTP ma warunek `[CONNECTED] == true`. Bez niego brak połączenia (status 0) spełniał `[STATUS] < 500` i sonda była zielona mimo błędu ([HOM-308](https://linear.app/pawel-linkshell-homelab/issue/HOM-308)).
- Grupy ([HOM-608](https://linear.app/pawel-linkshell-homelab/issue/HOM-608)): sondy są pogrupowane według hosta i gościa, w którym działa usługa: „Lenovo · host pve”, „Lenovo · VM 100 Home Assistant”, „Lenovo · CT 101 docker”, „Lenovo · CT 102 AdGuard”, „Lenovo · CT 103 agent Claude”, „Lenovo · CT 104 Orca”, „Lenovo · CT 107 lab (HTTPS)”, „Lenovo · CT 108 bramka”, „Lenovo · CT 105 runner CI”, „Lenovo · CT 106 NAS”, „Lenovo · CT 109 krytyczne”, „Lenovo · CT 110 Langfuse”, „ASUS”, „ASUS · CT 201 kopia iPhone'a” oraz „Sieć i internet” (router, DNS do internetu). Nowa sonda idzie do grupy gościa z jej adresu ([mapa adresów](service-addresses.md)). Zmiana grupy daje sondzie nowy klucz, więc jej historia zaczyna się od nowa.
- ASUS (PVE `:8006`, PBS `:8007`) działa tylko nocą, więc Gatus go nie odpytuje. Wyniki wpycha hoststats co 2 min: port odpowiada → zielony (o każdej porze); nie odpowiada w oknie 02:05–04:40 → czerwony; uśpiony poza oknem → brak wyniku (brak nowych pasków, Gatus pokazuje czas ostatniego wyniku z nocy). Brak wyników przez 25 h → czerwony (ASUS nie wstał albo hoststats nie wpycha). Wcześniej sonda dawała w dzień zielone „uśpiony” po 2 s czekania, co wyglądało jak działający host. Token `GATUS_ASUS_TOKEN` w `/opt/homepage/.env`; pusty = wpychanie wyłączone.
- Goście bez stron WWW ([HOM-609](https://linear.app/pawel-linkshell-homelab/issue/HOM-609)): CT 105 runner CI nie ma portów przychodzących, a jego zapora przepuszcza z sieci domowej tylko ping, więc Gatus sprawdza go pingiem (`icmp://192.168.51.17`, bez zmian w zaporze). CT 106 NAS nie odpowiada na ping: sonda łączy się z Sambą (`tcp://192.168.51.23:445`, bez logowania). CT 110 Langfuse: `http://192.168.51.27:3000/api/public/health` i port agenta Beszela `:45876`. CT 201 kopia iPhone'a działa na ASUS-ie tylko nocą i nie ma portów ani SSH, więc jak ASUS: hoststats pinguje `192.168.51.18` i wpycha wynik (odpowiada → zielony; brak odpowiedzi w oknie 02:05–04:40 → czerwony; poza oknem brak wyniku). Gatus i hoststats pingują bez roota, dlatego oba kontenery mają w `docker-compose.yml` `sysctls: net.ipv4.ping_group_range: "1000 1000"` (domyślne „65534 65534” w CT 109 blokuje ping, szerszego zakresu LXC nie przyjmuje).
- Home Assistant: sonda na `http://192.168.51.11` (port 80; 8123 jest zamknięty).
- Powiadomienia: awarie widać na kafelku i na stronie Gatusa. Alerty idą przez webhook Home Assistanta, tytuł to opis alertu: „CT 103 obciążenie” czerwone przez ok. 15 min (3 sprawdzenia co 5 min `zasoby.json` z CT 103: ciśnienie CPU, PSI, ≥ 50% albo swap ≥ 90%) → „CT 103 przeciążony” ([HOM-544](https://linear.app/pawel-linkshell-homelab/issue/HOM-544); opis i hamulec sesji: [`deploy/claude-usage`](https://github.com/pawellinkshell/homelab/tree/main/deploy/claude-usage)), „CT 103 pomiar” czerwone przez ok. 10 min (2 sprawdzenia co 5 min: `zasoby.json` starszy niż 15 min, czyli pomiar stanął) → „CT 103 bez pomiaru” ([HOM-547](https://linear.app/pawel-linkshell-homelab/issue/HOM-547)), „CT 110 dysk” czerwone przez ok. 30 min (2 sprawdzenia co 15 min pola `dysk_ct110` w `/api/summary` hoststats: dysk Langfuse zajęty ≥ 70 % albo brak odczytu z PVE) → „Dysk CT 110 (Langfuse) zajęty ≥ 70 %” ([HOM-1006](https://linear.app/pawel-linkshell-homelab/issue/HOM-1006): Langfuse bez licencji nie usuwa starych śladów), oraz „Router” czerwony przez ok. 10 min (5 sprawdzeń) → „Lenovo bez łącza do routera” przez webhook Home Assistanta (`GATUS_HA_WEBHOOK` w `/opt/homepage/.env`), także po powrocie łącza ([HOM-475](https://linear.app/pawel-linkshell-homelab/issue/HOM-475)). W trakcie awarii push na telefon nie wyjdzie (HA na tym samym hoście nie ma internetu); zostaje wpis w dzwonku HA. Konfiguracja webhooka: [`.ai/platform/services/straznik-lacza/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/straznik-lacza/kod#alert-dla-właściciela).

### Kopie

Dane obu narzędzi leżą na dysku CT 109 (`/opt/homepage/beszel-data`, `gatus-data`), a dane agentów na dyskach ich CT (`beszel-agent-data` w stosach CT 101, 108, 109, 110); wszystkie te CT obejmuje nocny `vzdump`. Strata = tylko historia wykresów; konfiguracja Gatusa jest w repo.

## Metryki każdego stosu i kontenera

Stos `metryki` w CT 101 ([HOM-360](https://linear.app/pawel-linkshell-homelab/issue/HOM-360)) mierzy każdy kontener i stos: opis i znaczenie liczb w [README modułu metryki](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/metryki/kod/README.md#metryki-stosow).

## Pamięć i dysk CT 101

Limity pamięci kontenerów i polityka miejsca na dysku CT 101 są w [README komponentu docker](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/compute/docker/kod/README.md#pamięć-ct-101-limity-kontenerów) (HOM-1751).
