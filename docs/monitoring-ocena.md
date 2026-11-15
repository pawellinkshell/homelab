# Ocena: monitoring kontenerów i historia dostępności

> **Stan:** 14 listopada 2026 r., pomiar po wdrożeniu 15 listopada. Zadanie: [HOM-246](https://linear.app/pawel-linkshell-homelab/issue/HOM-246) (część przebudowy panelu HOM-238). To ocena, nie wdrożenie.

## Problem

Wykresy z `hoststats` pokazują hosty (Lenovo, ASUS) i kontenery LXC. Nie pokazują, **który kontener Dockera** w CT 101 zjada procesor lub RAM, ani **jak często usługa nie odpowiadała**.

## Stan CT 101 (pomiar 14.11.2026, `ssh docker`)

| Zasób | Wartość | Uwaga |
|---|---|---|
| Dysk `/` | 46 z 59 GB, **82 %** (wolne 11 GB) | żółty próg Homepage; obrazy Docker 36 GB (9 GB do odzysku) |
| RAM | 10 GB, w użyciu 5,8 GB, dostępne 4,4 GB | swap 512 MB zapełniony w całości |
| CPU | 4 rdzenie, obciążenie 1–2,4 | `immich_postgres` chwilami 60 % jednego rdzenia |
| Kontenery | 45 działających | największe: Immich 2,6 GB, Paperless 1,3 GB |

Wniosek: miejsca na dysku i w RAM jest mało. Dodatek ma kosztować kilkadziesiąt MB RAM i kilkaset MB dysku, nie więcej. Żadnego dodatku nie wdrażamy bez wcześniejszego odzyskania miejsca (`docker image prune`, osobne zadanie).

## Porównanie

Koszty w tabeli to **szacunki z dokumentacji projektów i typowych wdrożeń**, sprzed wdrożenia. Pomiar u nas po wdrożeniu Beszel i Gatus: sekcja „Pomiar po wdrożeniu” niżej.

| | Beszel | Uptime Kuma | Gatus | Rozszerzenie `hoststats` |
|---|---|---|---|---|
| Co daje | historia CPU/RAM/dysk/sieć **hostów i każdego kontenera Dockera**, alerty | historia dostępności (HTTP, TCP, ping, DNS), strona statusu, alerty | historia dostępności (HTTP, TCP, ICMP, DNS) + opóźnienia, alerty | to, co sami dopiszemy (np. `docker stats` co minutę) |
| Odpowiada na „który kontener zjada zasoby” | **tak** | nie | nie | tak, po pracy własnej |
| Odpowiada na „jak często usługa nie odpowiadała” | nie | **tak** | **tak** | tak, po pracy własnej |
| Składniki | hub (jeden kontener) + agent na każdym monitorowanym hoście | jeden kontener | jeden kontener | już działa |
| RAM (szac.) | hub ok. 30–60 MB, agent ok. 10–20 MB na host | ok. 100–200 MB (Node.js) | ok. 15–40 MB (Go) | +10 MB |
| CPU (szac.) | pomijalny | niski, skoki przy dużej liczbie sond | pomijalny | pomijalny |
| Dysk (szac.) | do ok. 100–300 MB (SQLite/PocketBase, retencja ograniczona) | 100–500 MB (SQLite, rośnie z liczbą sond) | od kilku MB do ok. 100 MB (SQLite lub pamięć) | historię trzeba zbudować od zera |
| Kafelek Homepage | tak, wbudowany widżet `beszel` | tak, widżet `uptimekuma` | tak, widżet `gatus` | już jest (`customapi`) |
| Konfiguracja | w interfejsie WWW (stan w bazie) | w interfejsie WWW (stan w bazie) | **jeden plik YAML w repo** | w repo |
| Kopie | katalog danych huba w nocnym `vzdump` CT 101; strata = tylko historia | j.w. | plik YAML w git; historię można pominąć | w repo |
| Aktualizacje | obraz: Renovate + WUD; agent na hoście PVE to binarka, więc timer lub raport aktualizacji | obraz: Renovate + WUD | obraz: Renovate + WUD | razem z Homepage |
| Dostęp do gniazda Dockera | agent w CT 101 czyta `docker.sock` (przez istniejący `docker-socket-proxy`, tylko odczyt) | nie | nie | już przez proxy |
| Główne ryzyko | agenty na PVE (Lenovo, ASUS) to nowa powierzchnia ataku; ASUS śpi poza oknem 01:55–04:47 | najcięższy; konfiguracja poza repo | prostszy interfejs, wykresy skromniejsze | więcej własnego kodu do utrzymania |

## Pomiar po wdrożeniu (15.11.2026, HOM-249)

Beszel i Gatus wdrożone w CT 101 15.11.2026 ok. 01:52 ([HOM-249](https://linear.app/pawel-linkshell-homelab/issue/HOM-249)). Pomiar `docker stats --no-stream` kilka minut po starcie, przez `ssh docker`:

| Kontener | RAM | CPU | Obraz na dysku | Dane |
|---|---|---|---|---|
| `beszel` (hub) | 36 MB | ok. 0 % | 48 MB | `beszel-data` 1,1 MB |
| `beszel-agent` | 18 MB | ok. 0 % | 16 MB | `beszel-agent-data` < 1 MB |
| `gatus` | 9 MB | ok. 0 % | 78 MB | `gatus-data` 1,9 MB |
| `docker-socket-proxy` (był już wcześniej) | 8 MB | ok. 0 % | 66 MB | — |
| **Razem nowe** | **63 MB** | pomijalne | **142 MB** | ok. 3 MB na start |

Mieści się w szacunkach z tabeli wyżej. Stan CT 101 po wdrożeniu: RAM w użyciu 6,5 z 10 GB, dostępne 3,7 GB; dysk `/` 43 z 59 GB, **76 %** (po sprzątaniu 15.11, przed wdrożeniem było 90 %); obciążenie 1,2.

## Rekomendacja

1. **Beszel: tak**, ale tylko z agentem w CT 101 na start (kontenery Dockera). To jedyna opcja, która odpowiada na pytanie o zasobożerny kontener, a koszt mieści się w kilkudziesięciu MB. Agentów na hostach PVE na razie nie dodajemy (`hoststats` je pokrywa).
2. **Gatus: tak, jako druga kolejność.** Konfiguracja w jednym pliku YAML w repo pasuje do naszych zasad (przegląd w PR, Renovate), jest lżejszy od Uptime Kuma i ma widżet Homepage. Sondy: te same adresy co kafelki `siteMonitor`. ASUS poza oknem backupu wyłączyć z sond, żeby nie tworzył fałszywych awarii.
3. **Uptime Kuma: nie.** Ten sam efekt co Gatus przy kilkukrotnie większym RAM i konfiguracji poza repo.
4. **Rozszerzenie `hoststats`: nie.** Budowa historii i wykresów od zera to własny kod do utrzymania, a gotowe narzędzia są lekkie.

**Warunek wstępny:** przed wdrożeniem odzyskać miejsce na dysku CT 101 (nieużywane obrazy ok. 9 GB) i sprawdzić, czy RAM wytrzyma (swap pełny). Jeśli nie, najpierw to.

Wdrożenie jest poza zakresem tego zadania; zadanie wdrożeniowe: HOM-249 (w nim także odzyskanie miejsca na dysku), decyzja właściciela w HOM-246.
