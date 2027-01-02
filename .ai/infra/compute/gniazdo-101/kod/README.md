# `gniazdo-101` — gniazdo Dockera CT 101

Stos platformy w CT 101 `docker` (`192.168.51.12`), katalog `/opt/gniazdo-101` ([HOM-2144](https://linear.app/pawel-linkshell-homelab/issue/HOM-2144)). Tylko on montuje `/var/run/docker.sock` dla innych kontenerów tego CT. Każdy klient ma osobny pośrednik tylko do odczytu (`POST=0`) i osobną sieć, więc klienci nie widzą siebie nawzajem ani cudzych uprawnień.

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
- **Aktualizacje:** obrazy Renovate, wdraża je `renowacja`; system CT `unattended-upgrades`.
- **Wdrożenie:** `ssh pve-op app-deploy gniazdo-101`.

## Pierwsze wdrożenie

Kolejność między CT: 109 i 110 nie zależą od siebie, 101 na końcu. Wszystkie polecenia uruchamia agent; właściciel nie wpisuje nic na `pve` ([HOM-2246](https://linear.app/pawel-linkshell-homelab/issue/HOM-2246)). `ssh pve-ask` działa tylko z sesji w CT 103, przy włączonym przełączniku „Agenci → Claude” dla `pve`, a właściciel zatwierdza polecenie.

1. `ssh pve-op self-update-diff`, potem `ssh pve-op self-update` (nowy wpis `[apps]`), potem `ssh pve-op mkdir-app 101 gniazdo-101`. CT 101 nie obsługuje migawek (montuje `/mnt/crucial`), więc drogą powrotu są stare pliki w `/opt/metryki` i sekcja „Wycofanie”.
2. Przygotuj PR klientów CT 101 (`metryki`): zatwierdzony i z zielonym CI, żeby scalić go zaraz po kroku 4. Wdrożenie `metryki` pomiędzy krokami przywraca starego agenta i kończy się konfliktem o port 45876.
3. Przenieś klucz (kopiuje, nie przenosi: stare pliki są potrzebne do wycofania; wartość klucza nie pojawia się na ekranie). Koniec polecenia usuwa starego agenta: trzyma port 45876, więc nowy by nie wstał. Od tej chwili do kroku 4 wykres CT 101 w Beszelu ma przerwę.

   ```bash
   ssh pve-ask 'sudo pct exec 101 -- sh -c "set -e; cp -a /opt/metryki/beszel-agent.env /opt/gniazdo-101/beszel-agent.env; mkdir -p /opt/gniazdo-101/beszel-agent-data; cp -a /opt/metryki/beszel-agent-data/. /opt/gniazdo-101/beszel-agent-data/; chmod 600 /opt/gniazdo-101/beszel-agent.env; grep -c ^KEY=ssh- /opt/gniazdo-101/beszel-agent.env; env -C /opt/metryki docker compose rm -sf beszel-agent" # HOM-2318'
   ```

   Polecenie ma wypisać `1`. Inny wynik: nie wdrażaj, bo bez `KEY` agent restartuje się w pętli.
4. `ssh pve-op app-deploy gniazdo-101`.
5. Scal PR z kroku 2 i wdróż: `ssh pve-op app-deploy metryki`. Potem usuń stare kontenery: `ssh pve-op app-remove-orphan metryki metryki-proxy` i `ssh pve-op app-remove-orphan metryki docker-socket-proxy`. Ten sam PR usuwa wpis `gniazdo-101` z `wylaczone` w `.ai/platform/services/smoke/kod/smoke.json` (do tej chwili testy stosu dają ⏭️), więc po scaleniu także `ssh pve-op deploy smoke`.
6. Sprawdź: w Beszelu CT 101 jest zielony; WUD (`:8190`) ma listę kontenerów; `http://192.168.51.12:8180/zdrowie` odpowiada 200.
7. Sprzątanie, najwcześniej dzień po udanym sprawdzeniu (po 24 h `app-rollback` i tak nie działa). Kasuje stary klucz i odcisk agenta, więc agent najpierw pisze w czacie, co usunie, i czeka na wyraźne „tak” właściciela. Włączony przełącznik nie jest taką zgodą.

   ```bash
   ssh pve-ask 'sudo pct exec 101 -- rm /opt/metryki/beszel-agent.env # HOM-2318'
   ssh pve-ask 'sudo pct exec 101 -- rm -r /opt/metryki/beszel-agent-data # HOM-2318'
   ```

## Wycofanie

`ssh pve-op app-rollback gniazdo-101` po **pierwszym** wdrożeniu nie wystarcza: usuwa plik compose, kończy się błędem, a kontenery działają dalej. Przed poniższymi krokami agent podaje w czacie powód i skutek i czeka na wyraźne „tak” właściciela.

1. `ssh pve-ask 'sudo pct exec 101 -- docker rm -f gniazdo-101-beszel-agent # HOM-2318'`. Nowy agent trzyma port 45876, więc najpierw on.
2. `ssh pve-op app-rollback metryki` przywraca stare pośredniki i agenta. Jeśli PR klienta nie był jeszcze wdrożony, wystarczy `ssh pve-ask 'sudo pct exec 101 -- env -C /opt/metryki docker compose up -d beszel-agent # HOM-2318'`.
3. `ssh pve-ask 'sudo pct exec 101 -- docker rm -f gniazdo-101-beszel-proxy gniazdo-101-system-proxy gniazdo-101-obrazy-proxy # HOM-2318'`.
