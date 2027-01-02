# `gniazdo-109` — gniazdo Dockera CT 109

Stos platformy w CT 109 `krytyczne` (`192.168.51.26`), katalog `/opt/gniazdo-109` ([HOM-2144](https://linear.app/pawel-linkshell-homelab/issue/HOM-2144)). Tylko on montuje `/var/run/docker.sock` dla innych kontenerów tego CT. Każdy klient ma osobny pośrednik tylko do odczytu (`POST=0`) i osobną sieć, więc klienci nie widzą siebie nawzajem ani cudzych uprawnień.

| Usługa | Uprawnienia | Sieć | Klient |
|---|---|---|---|
| `beszel-proxy` | `CONTAINERS IMAGES INFO` | wewnętrzna `beszel` | `beszel-agent` w tym stosie |
| `beszel-agent` | brak dostępu do gniazda | `beszel` i `gniazdo-109-agent`, bez portu w LAN | oferta `agent-beszela`: hub Beszela w tym samym CT |
| `docker-socket-proxy` | `CONTAINERS IMAGES INFO` | `gniazdo-109-obrazy` | oferta `odczyt-obrazow`: WUD |

Pośrednika nigdy nie wystawiaj na port: `/containers/<id>/json` zawiera zmienne z sekretami.

Klienci nie znają nazwy tego stosu. Potrzebę i ofertę łączy [`.ai/domains/wiring.yaml`](../../../../domains/wiring.yaml), a generator dopisuje klientowi sieć w `_spiecie`. Ofertowane sieci zakłada ten stos, więc na pustym CT **`gniazdo-109` wdraża się pierwszy**, przed klientami.

Poza repo, w `/opt/gniazdo-109`: `beszel-agent.env` (600, publiczny klucz huba, wzór [`beszel-agent.env.example`](beszel-agent.env.example)) i `beszel-agent-data/` (odcisk agenta, po nim hub poznaje CT).

- **Kafelek:** brak własnego. Stos nie ma strony; jego kontenery widać w kafelku Beszela.
- **Kopia:** `/opt/gniazdo-109` jest na dysku CT 109, który obejmuje nocny `vzdump`.
- **Aktualizacje:** obrazy Renovate, wdraża je `renowacja`; system CT `unattended-upgrades`.
- **Wdrożenie:** `ssh pve-op app-deploy gniazdo-109`.

## Pierwsze wdrożenie

Kolejność między CT: 109 i 110 nie zależą od siebie, 101 na końcu. Wszystkie polecenia uruchamia agent; właściciel nie wpisuje nic na `pve` ([HOM-2246](https://linear.app/pawel-linkshell-homelab/issue/HOM-2246)). `ssh pve-ask` działa tylko z sesji w CT 103, przy włączonym przełączniku „Agenci → Claude” dla `pve`, a właściciel zatwierdza polecenie.

1. `ssh pve-op self-update-diff`, potem `ssh pve-op self-update` (nowy wpis `[apps]`), potem `ssh pve-op mkdir-app 109 gniazdo-109`. `ssh pve-op snapshot 109 przed-gniazdo`.
2. Przenieś klucz (kopiuje, nie przenosi: stare pliki są potrzebne do wycofania; wartość klucza nie pojawia się na ekranie):

   ```bash
   ssh pve-ask 'sudo pct exec 109 -- sh -c "set -e; cp -a /opt/homepage/beszel-agent.env /opt/gniazdo-109/beszel-agent.env; mkdir -p /opt/gniazdo-109/beszel-agent-data; cp -a /opt/homepage/beszel-agent-data/. /opt/gniazdo-109/beszel-agent-data/; chmod 600 /opt/gniazdo-109/beszel-agent.env; grep -c ^KEY=ssh- /opt/gniazdo-109/beszel-agent.env" # HOM-2318'
   ```

   Polecenie ma wypisać `1`. Inny wynik: nie wdrażaj, bo bez `KEY` agent restartuje się w pętli.
3. `ssh pve-op app-deploy gniazdo-109`. Stary agent działa dalej obok nowego.
4. Scal PR klientów CT 109 (`homepage`, `wud-krytyczne`) i wdróż oba stosy: `ssh pve-op app-deploy wud-krytyczne`, `ssh pve-op app-deploy homepage`. Ten sam PR usuwa wpis `gniazdo-109` z `wylaczone` w `.ai/platform/services/smoke/kod/smoke.json` (do tej chwili testy stosu dają ⏭️), więc po kroku 5 także `ssh pve-op deploy smoke`.
5. Od razu potem usuń stare kontenery: `ssh pve-op app-remove-orphan homepage beszel-agent`, `… homepage beszel-proxy`, `… wud-krytyczne docker-socket-proxy`. Do tej chwili nazwa `beszel-agent` wskazuje hubowi oba agenty.
6. Sprawdź: w Beszelu CT 109 jest zielony i pokazuje kontenery; WUD ma listę kontenerów (kafelek „Aktualizacje”).
7. Sprzątanie, najwcześniej dzień po udanym sprawdzeniu (po 24 h `app-rollback` i tak nie działa). Kasuje stary klucz i odcisk agenta, więc agent najpierw pisze w czacie, co usunie, i czeka na wyraźne „tak” właściciela. Włączony przełącznik nie jest taką zgodą.

   ```bash
   ssh pve-ask 'sudo pct exec 109 -- rm /opt/homepage/beszel-agent.env # HOM-2318'
   ssh pve-ask 'sudo pct exec 109 -- rm -r /opt/homepage/beszel-agent-data # HOM-2318'
   ```

## Wycofanie

`ssh pve-op app-rollback gniazdo-109` po **pierwszym** wdrożeniu nie wystarcza: usuwa plik compose, kończy się błędem, a kontenery działają dalej. Przed poniższymi krokami agent podaje w czacie powód i skutek i czeka na wyraźne „tak” właściciela.

1. `ssh pve-op app-rollback homepage` i `ssh pve-op app-rollback wud-krytyczne` przywracają stare pośredniki i agenta.
2. Dopiero potem `ssh pve-ask 'sudo pct exec 109 -- docker rm -f gniazdo-109-beszel-agent gniazdo-109-beszel-proxy gniazdo-109-obrazy-proxy # HOM-2318'`.
