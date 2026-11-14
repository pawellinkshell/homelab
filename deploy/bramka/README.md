# Bramka podglądu dla agentów (CT 101, `/opt/bramka`)

Caddy, przez który agenci AI z CT 103 i CT 104 czytają Immich, Paperless, API Proxmoxa i (wstrzymane do HOM-247) Home Assistanta **bez możliwości zapisu**; narzędzia agenta nie dostają haseł. Opis, adresy i kroki wdrożenia: [docs/bramka-podgladu.md](../../docs/bramka-podgladu.md). Zadanie: [HOM-233](https://linear.app/pawel-linkshell-homelab/issue/HOM-233).

| Plik | Do czego |
|---|---|
| `Caddyfile` | porty 8200–8204, filtr metod, wstawianie danych logowania, log; 8205 sterowanie przeglądarką agentów, 8299 jej proxy (HOM-234) |
| `docker-compose.yml` | kontener `caddy` (tylko odczyt systemu plików, bez uprawnień) i `przegladarka` (Playwright MCP w sieci wewnętrznej bez wyjścia) |
| `.env.example` | nazwy zmiennych; wartości tylko w `/opt/bramka/.env` (600) |
| `paperless-konto.py` | konto Paperlessa `bramka` z samymi uprawnieniami `view_*` |
| `manifest.json` | pliki dla `ssh pve-op app-deploy bramka` (bez `.env` i `logi/`) |

Test: `python3 scripts/smoke/smoke.py bramka` (każda usługa: odczyt działa, zapis dostaje `403`).
Przeglądarka: `python3 scripts/smoke/e2e.py` (strony usług przez przeglądarkę, próby wyjścia poza bramkę odrzucone).
