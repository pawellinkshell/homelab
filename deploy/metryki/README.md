# metryki

Zbieracz metryk **każdego kontenera i stosu** w CT 101 ([HOM-360](https://linear.app/pawel-linkshell-homelab/issue/HOM-360)): pamięć, CPU, ruch sieciowy, odczyt i zapis dysku, zajętość dysku. Proxmox pokazuje tylko sumę dla całego CT, a Beszel nie ma I/O dysku, zajętości ani sumy per stos. Pełny opis i znaczenie liczb: [docs/monitoring.md](../../docs/monitoring.md#metryki-każdego-stosu-i-kontenera).

Wyjście: `http://192.168.51.12:8180/metrics` (format Prometheusa, tylko liczby i nazwy, bez sekretów) i `http://192.168.51.12:8180/zdrowie`. Sam stos nie ma strony: wykresy i tabelę stosów pokaże pulpit Grafany w CT 109 „krytyczne” (osobny krok po [HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)).

## Kontenery

| Kontener | Co robi | Dostęp |
|---|---|---|
| `metryki-proxy` | `docker-socket-proxy` tylko do odczytu (lista kontenerów, statystyki, `/system/df`, `/info`) | gniazdo Dockera `ro`, bez portu, tylko sieć wewnętrzna stosu |
| `metryki` | `eksporter.py`: co 15 s statystyki każdego kontenera, co 30 min zajętość wolumenów, obrazów i warstw | port `192.168.51.12:8180`, bez plików hosta, tylko odczyt, bez uprawnień |
| `metryki-rozmiary` | `rozmiary.py`: co 6 h rozmiar `/opt/<stos>` i katalogów danych w `/mnt/crucial` (poza oknem backupu 01:00–05:30, ok. 30 s) | `/opt` i `/mnt/crucial` tylko do odczytu, **bez sieci** |

Podział jest celowy: kontener z dostępem do plików (w tym `.env` innych stosów) nie ma sieci, a kontener z portem nie widzi plików. Wszystkie trzy mają `mem_limit`.

## Wdrożenie

```bash
ssh pve-op mkdir-app 101 metryki   # tylko pierwszy raz
python3 scripts/smoke/wdroz.py metryki
```

Sprawdzenie: `curl -s http://192.168.51.12:8180/zdrowie` → `{"stats_wiek_s": …}` poniżej 60.

## Kopia i aktualizacje

- Kopia: stos nie ma danych. `rozmiary/rozmiary.json` to wynik pomiaru, powstaje sam po starcie. Historia metryk będzie w magazynie w CT 109.
- Aktualizacje: obrazy przez Renovate (scala sam, jak inne stosy `[apps]`) i WUD; skrypty to sama biblioteka standardowa Pythona, nowe wersje przez `wdroz.py metryki` po merge'u; system CT 101 przez `unattended-upgrades`.

## Testy

```bash
python3 deploy/metryki/test_metryki.py
```
