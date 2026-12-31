# `gniazdo-101` — gniazdo Dockera CT 101

Stos platformy w CT 101 `docker` (`192.168.51.12`), katalog `/opt/gniazdo-101` ([HOM-2144](https://linear.app/pawel-linkshell-homelab/issue/HOM-2144)). Docelowo tylko on montuje `/var/run/docker.sock` dla innych kontenerów tego CT; do przejścia klientów (HOM-2160) robi to też `metryki`. Każdy klient ma osobny pośrednik tylko do odczytu (`POST=0`) i osobną sieć, więc klienci nie widzą siebie nawzajem ani cudzych uprawnień.

| Usługa | Uprawnienia | Sieć | Klient |
|---|---|---|---|
| `beszel-proxy` | `CONTAINERS IMAGES INFO` | wewnętrzna `beszel` | `beszel-agent` w tym stosie |
| `beszel-agent` | brak dostępu do gniazda | `beszel` i `lan` (port `192.168.51.12:45876`) | hub Beszela w CT 109 |
| `system-proxy` | `CONTAINERS SYSTEM INFO` | `gniazdo-101-system` | oferta `odczyt-systemu`: eksporter statystyk kontenerów |
| `docker-socket-proxy` | `CONTAINERS IMAGES INFO` | `gniazdo-101-obrazy` | oferta `odczyt-obrazow`: WUD |

Pośrednika nigdy nie wystawiaj na port: `/containers/<id>/json` zawiera zmienne z sekretami.

Klienci nie znają nazwy tego stosu. Potrzebę i ofertę łączy [`.ai/domains/wiring.yaml`](../../../../domains/wiring.yaml), a generator dopisuje klientowi sieć w `_spiecie`. Ofertowane sieci zakłada ten stos, więc na pustym CT **`gniazdo-101` wdraża się pierwszy**, przed klientami.

Poza repo, w `/opt/gniazdo-101`: `beszel-agent.env` (600, publiczny klucz huba, wzór [`beszel-agent.env.example`](beszel-agent.env.example)) i `beszel-agent-data/` (odcisk agenta, po nim hub poznaje CT).

- **Kafelek:** brak własnego. Stos nie ma strony; jego kontenery widać w kafelku Beszela.
- **Kopia:** `/opt/gniazdo-101` jest na dysku CT 101, który obejmuje nocny `vzdump`.
- **Aktualizacje:** obrazy Renovate; system CT `unattended-upgrades`.
- **Wdrożenie:** `ssh pve-op app-deploy gniazdo-101`.

## Pierwsze wdrożenie

Kolejność między CT: 109 i 110 nie zależą od siebie, 101 na końcu. Polecenia `ssh pve-op` uruchamia agent.

1. `ssh pve-op self-update-diff`, potem `ssh pve-op self-update` (nowy wpis `[apps]`), potem `ssh pve-op mkdir-app 101 gniazdo-101`. CT 101 nie obsługuje migawek (montuje `/mnt/crucial`), więc drogą powrotu są stare pliki w `/opt/metryki` i sekcja „Wycofanie”.
2. Przygotuj PR klientów CT 101 (`metryki`): zatwierdzony i z zielonym CI, żeby scalić go zaraz po kroku 4. Wdrożenie `metryki` pomiędzy krokami przywraca starego agenta i kończy się konfliktem o port 45876.
3. **Właściciel**, powłoka roota na `pve` (kopiuje, nie przenosi: stare pliki są potrzebne do wycofania; wartość klucza nie pojawia się na ekranie). Ostatnia linia usuwa starego agenta: trzyma port 45876, więc nowy by nie wstał. Od tej chwili do kroku 4 wykres CT 101 w Beszelu ma przerwę.

   ```bash
   pct exec 101 -- cp -a /opt/metryki/beszel-agent.env /opt/gniazdo-101/beszel-agent.env
   pct exec 101 -- mkdir -p /opt/gniazdo-101/beszel-agent-data
   pct exec 101 -- cp -a /opt/metryki/beszel-agent-data/. /opt/gniazdo-101/beszel-agent-data/
   pct exec 101 -- chmod 600 /opt/gniazdo-101/beszel-agent.env
   pct exec 101 -- grep -c '^KEY=ssh-' /opt/gniazdo-101/beszel-agent.env
   pct exec 101 -- env -C /opt/metryki docker compose rm -sf beszel-agent
   ```

   `grep` ma wypisać `1`. Inny wynik: nie wdrażaj, bo bez `KEY` agent restartuje się w pętli.
4. `ssh pve-op app-deploy gniazdo-101`.
5. Scal PR z kroku 2 i wdróż: `ssh pve-op app-deploy metryki`. Potem usuń stare kontenery: `ssh pve-op app-remove-orphan metryki metryki-proxy` i `ssh pve-op app-remove-orphan metryki docker-socket-proxy`. Ten sam PR usuwa wpis `gniazdo-101` z `wylaczone` w `.ai/platform/services/smoke/kod/smoke.json` (do tej chwili testy stosu dają ⏭️), więc po scaleniu także `ssh pve-op deploy smoke`.
6. Sprawdź: w Beszelu CT 101 jest zielony; WUD (`:8190`) ma listę kontenerów; `http://192.168.51.12:8180/zdrowie` odpowiada 200.
7. **Właściciel**, na `pve`, najwcześniej dzień po udanym sprawdzeniu (po 24 h `app-rollback` i tak nie działa):

   ```bash
   pct exec 101 -- rm /opt/metryki/beszel-agent.env
   pct exec 101 -- rm -r /opt/metryki/beszel-agent-data
   ```

## Wycofanie

`ssh pve-op app-rollback gniazdo-101` po **pierwszym** wdrożeniu nie wystarcza: usuwa plik compose, kończy się błędem, a kontenery działają dalej. Dlatego:

1. Właściciel na `pve`: `pct exec 101 -- docker rm -f gniazdo-101-beszel-agent`. Nowy agent trzyma port 45876, więc najpierw on.
2. `ssh pve-op app-rollback metryki` przywraca stare pośredniki i agenta. Jeśli PR klienta nie był jeszcze wdrożony, wystarczy na `pve`: `pct exec 101 -- env -C /opt/metryki docker compose up -d beszel-agent`.
3. Właściciel na `pve`: `pct exec 101 -- docker rm -f gniazdo-101-beszel-proxy gniazdo-101-system-proxy gniazdo-101-obrazy-proxy`.
