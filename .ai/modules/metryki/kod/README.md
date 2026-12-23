# metryki

Zbieracz metryk **każdego kontenera i stosu** w CT 101 ([HOM-360](https://linear.app/pawel-linkshell-homelab/issue/HOM-360)): pamięć, CPU, ruch sieciowy, odczyt i zapis dysku, zajętość dysku. Proxmox pokazuje tylko sumę dla całego CT, a Beszel nie ma I/O dysku, zajętości ani sumy per stos. Pełny opis i znaczenie liczb: [rozdział „Metryki każdego stosu i kontenera”](#metryki-stosow).

Wyjście: `http://192.168.51.12:8180/metrics` (format Prometheusa, tylko liczby i nazwy, bez sekretów) i `http://192.168.51.12:8180/zdrowie`. `GET /zdrowie/<projekt compose>` ([HOM-424](https://linear.app/pawel-linkshell-homelab/issue/HOM-424)) zwraca 200, gdy wszystkie kontenery stosu działają i żaden nie jest `unhealthy`, 503, gdy któryś stoi albo lista jest starsza niż minuta, i 404 dla nieznanego stosu. Parametr `?uslugi=a,b` wymaga też, żeby każda z tych usług compose miała kontener (kontener, którego nie ma, nie jest „zatrzymany”, więc bez tego sonda by go nie zauważyła). Tak Homepage sprawdza stosy CT 101 słuchające tylko na `127.0.0.1` (kafelek „Wymiana plików”). Sam stos nie ma strony: wykresy i tabelę stosów pokaże pulpit Grafany w CT 109 „krytyczne” (osobny krok po [HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)).

## Kontenery

| Kontener | Co robi | Dostęp |
|---|---|---|
| `metryki-proxy` | `docker-socket-proxy` tylko do odczytu (lista kontenerów, statystyki, `/system/df`, `/info`) | gniazdo Dockera `ro`, bez portu, tylko sieć wewnętrzna stosu |
| `metryki` | `eksporter.py`: co 15 s statystyki każdego kontenera, co 30 min zajętość wolumenów, obrazów i warstw | port `192.168.51.12:8180`, bez plików hosta, tylko odczyt, bez uprawnień |
| `metryki-rozmiary` | `rozmiary.py`: co 6 h rozmiar `/opt/<stos>` i katalogów danych w `/mnt/crucial` (poza oknem backupu 01:00–05:30, ok. 30 s) | `/opt` i `/mnt/crucial` tylko do odczytu, **bez sieci** |
| `metryki-stan` | `stan.py` ([HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)): pliki stanu aplikacji CT 101 (poczta, bank, terminy, zrzuty baz, kopia poza domem, zdrowie) dla hoststats w CT 109 jako jeden `GET /stan.json`; stała lista małych plików JSON, nic więcej. Pole `modules` ([HOM-1992](https://linear.app/pawel-linkshell-homelab/issue/HOM-1992)): stan plików, które moduły same publikują w `/opt/pub/<moduł>/` (`ok`, `stale`, `missing`, `error`), dla kafelka „Stan modułów”; listę oczekiwanych plików w `stan.py` zapisuje `published.py --write` z pól `publish` i `tile` w `module.yaml` | katalogi `stan` i `/opt/pub` tylko do odczytu, port `192.168.51.12:8185`; `/stan.json` tylko dla `192.168.51.26`, `/zdrowie` dla każdego |
| `wud` | What's Up Docker: nowsze wersje obrazów kontenerów CT 101 (przeniesiony ze stosu `homepage`, HOM-367); kafelek „Aplikacje” czyta go z CT 109 | port `192.168.51.12:8190` za kontem administratora (`wud.env`, 600) |
| `docker-socket-proxy` | `docker-socket-proxy` tylko do odczytu dla `wud` i `beszel-agent` (kontenery, obrazy, `/info`) | gniazdo Dockera `ro`, bez portu, sieć wewnętrzna `obrazy` |
| `beszel-agent` | agent Beszela: CPU, RAM i sieć kontenerów CT 101 dla huba w CT 109 (agenty CT 108, 109, 110: ich stosy, [HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562)) | port `192.168.51.12:45876`, przyjmuje tylko klucz huba (`beszel-agent.env`, 600) |

Podział jest celowy: kontener z dostępem do plików (w tym `.env` innych stosów) nie ma sieci, a kontener z portem nie widzi plików (`metryki-stan` widzi tylko katalogi `stan` i `/opt/pub` i wysyła stałą listę plików). Wszystkie kontenery mają `mem_limit`.

## Wdrożenie

```bash
ssh pve-op mkdir-app 101 metryki   # tylko pierwszy raz
python3 .ai/platform/services/smoke/kod/wdroz.py metryki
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

<a id="metryki-stosow"></a>

## Metryki każdego stosu i kontenera

> Zadanie: [HOM-360](https://linear.app/pawel-linkshell-homelab/issue/HOM-360).

Proxmox pokazuje tylko sumę dla całego CT 101, a w nim działa ok. 70 kontenerów w 19 stosach. Beszel pokazuje CPU, RAM i sieć kontenerów, ale bez I/O dysku, bez zajętości dysku i bez sumy per stos. Dlatego w CT 101 działa stos `metryki`, który co 15 s mierzy każdy kontener, a wynik wystawia pod `http://192.168.51.12:8180/metrics`. Stos to grupa kontenerów z jednego pliku compose (etykieta `com.docker.compose.project`), np. `paperless` = 9 kontenerów.

| Co | Skąd | Co ile |
|---|---|---|
| Pamięć teraz (jak `docker stats`: bez pamięci podręcznej plików) i RSS, limit `mem_limit` | API Dockera | 15 s |
| CPU (sekundy pracy; obciążenie = przyrost na sekundę) | API Dockera | 15 s |
| Sieć: odebrane i wysłane bajty | API Dockera | 15 s |
| Dysk: odczyt i zapis (bajty; przepustowość = przyrost na sekundę) | API Dockera | 15 s |
| Zajętość: wolumeny Dockera, obrazy, warstwy zapisu kontenerów | `/system/df` | 30 min |
| Zajętość: `/opt/<stos>` i katalogi danych w `/mnt/crucial` | pomiar jak `du` | 6 h (bez 01:00–05:30) |

**Szczyt pamięci** policzy magazyn (największa próbka w wybranym okresie), nie zbieracz.

**Zajętość per stos** ma rodzaje: `opt` (katalog `/opt/<stos>`), `dane` (katalogi danych spoza `/opt`, których używa tylko ten stos, np. `/mnt/crucial/immich` dla Immicha: 911 GB), `dane_wspolne` (katalogi kilku stosów, np. `/mnt/crucial/media/muzyka` dla beets i Navidrome, liczone w każdym z nich), `wolumeny`, `obrazy` (obraz używany przez dwa stosy liczy się w obu) i `warstwy`. Katalog nadrzędny nad danymi innych stosów (Immich montuje cały `/mnt/crucial`, FileBrowser `/mnt/crucial/media`) nie wlicza się do żadnego stosu, żeby nie liczyć tego samego dwa razy; widać go w tabeli katalogów.

Kontenery, które używają sieci innego kontenera (aplikacja za sidecarem Tailscale), nie mają własnego ruchu: cały ruch widać na sidecarze tego samego stosu.

**Magazyn i pulpit.** Historia (≥ 1 rok) i pulpit Grafany (tabela stosów: RAM teraz i szczyt, CPU, sieć, I/O, dysk; rozwinięcie na kontenery; wykresy 24 h, 7 i 30 dni) będą w CT 109 „krytyczne” ([HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)), czyli poza CT 101: gdy CT 101 przestanie odpowiadać, pulpit pokaże ostatnie dane i informację, że zbieracz nie odpowiada. Do tego czasu liczby są dostępne tylko pod adresem `/metrics`, bez historii.

**Bezpieczeństwo.** Zbieracz czyta Dockera tylko przez własny `docker-socket-proxy` do odczytu, bez portu na zewnątrz (szczegóły kontenera z hasłami w zmiennych środowiskowych nie wychodzą poza stos). Rozmiary katalogów liczy osobny kontener bez sieci. Pod `/metrics` są tylko liczby i nazwy kontenerów, stosów i katalogów.
