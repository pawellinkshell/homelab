# metryki

Zbieracz metryk **każdego kontenera i stosu** w CT 101 ([HOM-360](https://linear.app/pawel-linkshell-homelab/issue/HOM-360)): pamięć, CPU, ruch sieciowy, odczyt i zapis dysku, zajętość dysku. Proxmox pokazuje tylko sumę dla całego CT, a Beszel nie ma I/O dysku, zajętości ani sumy per stos. Pełny opis i znaczenie liczb: [docs/monitoring.md](../../../../docs/monitoring.md#metryki-każdego-stosu-i-kontenera).

Wyjście: `http://192.168.51.12:8180/metrics` (format Prometheusa, tylko liczby i nazwy, bez sekretów) i `http://192.168.51.12:8180/zdrowie`. `GET /zdrowie/<projekt compose>` ([HOM-424](https://linear.app/pawel-linkshell-homelab/issue/HOM-424)) zwraca 200, gdy wszystkie kontenery stosu działają i żaden nie jest `unhealthy`, 503, gdy któryś stoi albo lista jest starsza niż minuta, i 404 dla nieznanego stosu. Parametr `?uslugi=a,b` wymaga też, żeby każda z tych usług compose miała kontener (kontener, którego nie ma, nie jest „zatrzymany”, więc bez tego sonda by go nie zauważyła). Tak Homepage sprawdza stosy CT 101 słuchające tylko na `127.0.0.1` (kafelek „Wymiana plików”). Sam stos nie ma strony: wykresy i tabelę stosów pokaże pulpit Grafany w CT 109 „krytyczne” (osobny krok po [HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)).

## Kontenery

| Kontener | Co robi | Dostęp |
|---|---|---|
| `metryki-proxy` | `docker-socket-proxy` tylko do odczytu (lista kontenerów, statystyki, `/system/df`, `/info`) | gniazdo Dockera `ro`, bez portu, tylko sieć wewnętrzna stosu |
| `metryki` | `eksporter.py`: co 15 s statystyki każdego kontenera, co 30 min zajętość wolumenów, obrazów i warstw | port `192.168.51.12:8180`, bez plików hosta, tylko odczyt, bez uprawnień |
| `metryki-rozmiary` | `rozmiary.py`: co 6 h rozmiar `/opt/<stos>` i katalogów danych w `/mnt/crucial` (poza oknem backupu 01:00–05:30, ok. 30 s) | `/opt` i `/mnt/crucial` tylko do odczytu, **bez sieci** |
| `metryki-stan` | `stan.py` ([HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)): pliki stanu aplikacji CT 101 (poczta, bank, terminy, zrzuty baz, kopia poza domem, zdrowie) dla hoststats w CT 109 jako jeden `GET /stan.json`; stała lista małych plików JSON, nic więcej | katalogi `stan` tylko do odczytu, port `192.168.51.12:8185`; `/stan.json` tylko dla `192.168.51.26`, `/zdrowie` dla każdego |
| `wud` | What's Up Docker: nowsze wersje obrazów kontenerów CT 101 (przeniesiony ze stosu `homepage`, HOM-367); kafelek „Aplikacje” czyta go z CT 109 | port `192.168.51.12:8190` za kontem administratora (`wud.env`, 600) |
| `docker-socket-proxy` | `docker-socket-proxy` tylko do odczytu dla `wud` i `beszel-agent` (kontenery, obrazy, `/info`) | gniazdo Dockera `ro`, bez portu, sieć wewnętrzna `obrazy` |
| `beszel-agent` | agent Beszela: CPU, RAM i sieć kontenerów CT 101 dla huba w CT 109 (agenty CT 108, 109, 110: ich stosy, [HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562)) | port `192.168.51.12:45876`, przyjmuje tylko klucz huba (`beszel-agent.env`, 600) |

Podział jest celowy: kontener z dostępem do plików (w tym `.env` innych stosów) nie ma sieci, a kontener z portem nie widzi plików (`metryki-stan` widzi tylko katalogi `stan` i wysyła stałą listę plików). Wszystkie kontenery mają `mem_limit`.

## Wdrożenie

```bash
ssh pve-op mkdir-app 101 metryki   # tylko pierwszy raz
python3 scripts/smoke/wdroz.py metryki
```

Sprawdzenie: `curl -s http://192.168.51.12:8180/zdrowie` → `{"stats_wiek_s": …}` poniżej 60; `curl -s 'http://192.168.51.12:8180/zdrowie/wymiana?uslugi=filebrowser,tailscale'` → 200 `"ok": true` (503 z `brakujace_uslugi`, dopóki sidecar Tailscale nie działa).

## Kopia i aktualizacje

- Kopia: `wud-store` i `beszel-agent-data` w nocnym `vzdump` CT 101. `rozmiary/rozmiary.json` to wynik pomiaru, powstaje sam po starcie. Historia metryk będzie w magazynie w CT 109.
- Aktualizacje: obrazy przez Renovate (scala sam, jak inne stosy `[apps]`) i WUD; skrypty to sama biblioteka standardowa Pythona, nowe wersje przez `wdroz.py metryki` po merge'u; system CT 101 przez `unattended-upgrades`.

## Testy

```bash
python3 .ai/modules/metryki/kod/test_metryki.py
python3 .ai/modules/metryki/kod/test_stan.py
```
