# `gniazdo-110` — gniazdo Dockera CT 110

Stos platformy w CT 110 `langfuse` (`192.168.51.27`), katalog `/opt/gniazdo-110` ([HOM-2144](https://linear.app/pawel-linkshell-homelab/issue/HOM-2144)). Tylko on montuje `/var/run/docker.sock` dla innych kontenerów tego CT. Każdy klient ma osobny pośrednik tylko do odczytu (`POST=0`) i osobną sieć, więc klienci nie widzą siebie nawzajem ani cudzych uprawnień.

| Usługa | Uprawnienia | Sieć | Klient |
|---|---|---|---|
| `beszel-proxy` | `CONTAINERS IMAGES INFO` | wewnętrzna `beszel` | `beszel-agent` w tym stosie |
| `beszel-agent` | brak dostępu do gniazda | `beszel` i `lan` (port `192.168.51.27:45876`) | hub Beszela w CT 109 |

Pośrednika nigdy nie wystawiaj na port: `/containers/<id>/json` zawiera zmienne z sekretami.

Poza repo, w `/opt/gniazdo-110`: `beszel-agent.env` (600, publiczny klucz huba, wzór [`beszel-agent.env.example`](beszel-agent.env.example)) i `beszel-agent-data/` (odcisk agenta, po nim hub poznaje CT).

- **Kafelek:** brak własnego. Stos nie ma strony; jego kontenery widać w kafelku Beszela.
- **Kopia:** `/opt/gniazdo-110` jest na dysku CT 110, który obejmuje nocny `vzdump`.
- **Aktualizacje:** obrazy Renovate; system CT `unattended-upgrades`.
- **Wdrożenie:** `ssh pve-op app-deploy gniazdo-110`.

## Pierwsze wdrożenie

Kolejność między CT: 109 i 110 nie zależą od siebie, 101 na końcu. Polecenia `ssh pve-op` uruchamia agent.

1. `ssh pve-op self-update-diff`, potem `ssh pve-op self-update` (nowy wpis `[apps]`), potem `ssh pve-op mkdir-app 110 gniazdo-110`.
2. `ssh pve-op snapshot 110 przed-gniazdo`, `ssh pve-op app-deploy langfuse`, potem `ssh pve-op app-remove-orphan langfuse beszel-agent` i `ssh pve-op app-remove-orphan langfuse beszel-proxy`. Usuń, a nie zatrzymuj: zatrzymany kontener spoza compose zalicza następne wdrożenie stosu jako nieudane.
3. **Właściciel**, powłoka roota na `pve` (kopiuje, nie przenosi: stare pliki są potrzebne do wycofania; wartość klucza nie pojawia się na ekranie). Stary agent jest już usunięty (krok 2), wolumen zostaje.

   ```bash
   pct exec 110 -- cp -a /opt/langfuse/beszel-agent.env /opt/gniazdo-110/beszel-agent.env
   pct exec 110 -- mkdir -p /opt/gniazdo-110/beszel-agent-data
   pct exec 110 -- cp -a /var/lib/docker/volumes/langfuse_beszel-agent-data/_data/. /opt/gniazdo-110/beszel-agent-data/
   pct exec 110 -- chmod 600 /opt/gniazdo-110/beszel-agent.env
   pct exec 110 -- grep -c '^KEY=ssh-' /opt/gniazdo-110/beszel-agent.env
   ```

   `grep` ma wypisać `1`. Inny wynik: nie wdrażaj, bo bez `KEY` agent restartuje się w pętli.
4. `ssh pve-op app-deploy gniazdo-110`.
5. Sprawdź: w Beszelu (`http://192.168.51.26:8160`) CT 110 jest zielony i pokazuje kontenery; Gatus ma zieloną sondę portu 45876.
6. **Właściciel**, na `pve`, najwcześniej dzień po udanym sprawdzeniu (po 24 h `app-rollback` i tak nie działa):

   ```bash
   pct exec 110 -- rm /opt/langfuse/beszel-agent.env
   pct exec 110 -- docker volume rm langfuse_beszel-agent-data
   ```

## Wycofanie

`ssh pve-op app-rollback gniazdo-110` po **pierwszym** wdrożeniu nie wystarcza: usuwa plik compose, kończy się błędem, a kontenery działają dalej. Dlatego:

1. Właściciel na `pve`: `pct exec 110 -- docker rm -f gniazdo-110-beszel-agent gniazdo-110-beszel-proxy`. Nowy agent trzyma port 45876, więc najpierw on.
2. `ssh pve-op app-rollback langfuse` przywraca starego agenta i pośrednika.
