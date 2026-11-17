# Pytania do Claude'a z asystenta głosowego (HOM-315)

Gdy Home Assistant nie zna polecenia, ogólne pytanie („ile trwa lot do Lizbony”, „co to jest kumkwat”) trafia do Claude'a z Twojej subskrypcji. Claude tylko odpowiada: nie steruje domem, nie widzi encji i nie ma tokenu HA. Polecenia domowe („włącz światła w salonie”) dalej obsługuje HA lokalnie.

Zadanie: [HOM-315](https://linear.app/pawel-linkshell-homelab/issue/HOM-315). Asystent głosowy (Piper, Speech-to-Phrase) to osobny stos [`glos`](../glos/README.md), ten stos go nie zmienia.

## Jak to działa

| Usługa | Adres | Co robi |
| --- | --- | --- |
| `claude` (kontener `pytania`) | `192.168.51.12:11434` | Udaje API Ollamy z jednym modelem `claude:latest`, więc HA używa wbudowanej integracji **Ollama** jako agenta rozmowy. Każde pytanie → `claude -p` bez narzędzi, model `haiku`, odpowiedź po polsku w 1–3 zdaniach, bez markdown (do czytania na głos) |
| `whisper` | `192.168.51.12:10301` | faster-whisper, model `medium-int8`, polski. Rozpoznaje dowolną mowę: Speech-to-Phrase z pilota rozumie tylko zdania z szablonów, więc swobodnego pytania nie zapisze |

- Do Claude'a idzie tylko ostatnie pytanie i do 6 wcześniejszych wypowiedzi z tej samej rozmowy. Własny opis HA (prompt systemowy) jest pomijany.
- **Limit:** domyślnie 30 pytań do Claude'a na dobę (`PYTANIA_LIMIT` w `.env`). 31. pytanie dostaje odpowiedź „Dzienny limit pytań wyczerpany. Spróbuj jutro.” bez wywołania Claude'a. Licznik jest w `stan/licznik.json`, zeruje się o północy (czas polski). Każde pytanie zostawia w logu wiersz `pytanie n/30`.
- Gdy Claude nie odpowie w 40 s albo zwróci błąd (limit subskrypcji, zły token), asystent mówi krótko, że nie może teraz odpowiedzieć.
- Bez tokenu kontener działa, a każde pytanie dostaje odpowiedź o błędzie.

## Pliki w CT 101 (`/opt/pytania`)

| Ścieżka | Skąd | Uwagi |
| --- | --- | --- |
| `docker-compose.yml`, `Dockerfile`, `serwer.py` | repozytorium, `ssh pve-op app-deploy pytania` | zmiana `serwer.py` restartuje kontener `pytania` |
| `sekrety/claude` | token z `claude setup-token` (`sk-ant-oat01-…`), sejf `Agenci`, wpis „Token Claude — pytania” | `0600`, uid 1000; agent przenosi go `scripts/agent/sekret pobierz` |
| `stan/licznik.json` | serwer | licznik dzienny |
| `stan/claude-koszty.jsonl` | serwer | linia na wywołanie: czas, model, tokeny, `total_cost_usd` (kafelek „Claude: limity”, HOM-348) |
| `whisper-data/` | Whisper | model pobiera się sam przy pierwszym starcie |
| `.env` (opcjonalnie) | ręcznie | `PYTANIA_LIMIT`, `PYTANIA_MODEL`, `WHISPER_MODEL` (domyślnie `medium-int8`), `WHISPER_WATKI` (4), `WHISPER_BEAM` (1; więcej = dokładniej, wolniej) |

Pierwsze uruchomienie (agent, przez `ssh docker`): `mkdir -p /opt/pytania/sekrety /opt/pytania/stan /opt/pytania/whisper-data`, `chmod 700 /opt/pytania/sekrety`, potem `ssh pve-op app-deploy pytania` i w CT 101 `cd /opt/pytania && docker compose build --pull && docker compose up -d`.

## Ustawienia w Home Assistancie

1. *Ustawienia → Urządzenia i usługi → Dodaj integrację → Wyoming Protocol*: host `192.168.51.12`, port `10301` (faster-whisper).
2. *Dodaj integrację → Ollama*: adres `http://192.168.51.12:11434`, model `claude:latest`. W opcjach agenta „Kontroluj Home Assistant” zostaw puste (bez API LLM, więc bez sterowania).
3. *Ustawienia → Asystenci głosowi → Dodaj asystenta* „Polski (Claude)”: język polski, agent rozmowy = Ollama `claude`, włączone „Preferuj obsługę poleceń lokalnie”, zamiana mowy na tekst = faster-whisper, zamiana tekstu na mowę = Piper (polski głos). Potok „Polski (lokalnie)” z pilota zostaje bez zmian.
4. W aplikacji HA na iPhonie wybierz w Assist asystenta „Polski (Claude)”.

## Sprawdzenie

- Agent: `python3 scripts/smoke/smoke.py pytania` (lista modeli przez bramkę `/zdrowie/pytania` i opis Whispera; nie zadaje pytania, więc nie zużywa limitu). Port `11434` jest dla agentów zamknięty zaporą.
- Pytanie „co to jest kumkwat” w Assist → odpowiedź po polsku czytana przez Piper; „włącz światła w salonie” → wykonuje HA, licznik się nie zmienia.
- Log: `docker logs pytania | grep pytanie` (numer pytania, długość, błąd albo limit; bez treści pytań).

## Kopia i aktualizacje

- **Kopia:** CT 101 jest w nocnym `vzdump` (`all=1`), razem z `/opt/pytania`. Token jest też w sejfie; model Whispera i licznik odtwarzają się same.
- **Obraz `homelab/pytania:local`:** obraz bazowy Pythona (tylko 3.13.x) i wersję Claude Code (`ARG CLAUDE_CODE_VERSION`) podbija Renovate. Po merge'u: `ssh pve-op app-deploy pytania`, potem w CT 101 `cd /opt/pytania && docker compose build --pull claude && docker compose up -d`. Claude Code w kontenerze sam się nie aktualizuje (`DISABLE_AUTOUPDATER`).
- **Whisper:** obraz w `docker-compose.yml` podbija Renovate (poprawki i wersje pomocnicze łączy sam, renowacja wdraża i sprawdza smoke), WUD pokazuje nowe wersje.
- **System CT 101:** `unattended-upgrades`.

## Bezpieczeństwo

- Claude działa bez narzędzi, bez ustawień i serwerów MCP, bez zapisu sesji (`--tools ""`, `--setting-sources ""`, `--strict-mcp-config`, `--no-session-persistence`). Proces `claude` dostaje tylko token subskrypcji; pytanie idzie przez stdin.
- Kontener: tylko do odczytu, bez uprawnień (`cap_drop: ALL`), uid 1000, bez tokenu HA.
- Porty tylko w LAN, bez hasła (HA nie umie podać hasła do Ollamy). Ktoś w sieci domowej może najwyżej zużyć dzienny limit 30 pytań.
