# Zenbook — serwer modeli (Ollama)

Lokalny model AI dla agentów w [Cezarze](lenovo-pve.md#cezar-ct-104). Projekt [Lokalne AI i agenci](https://linear.app/pawel-linkshell-homelab/project/lokalne-ai-i-agenci-5ef8844ad16b), wdrożenie [HOM-51](https://linear.app/pawel-linkshell-homelab/issue/HOM-51).

| Pole | Wartość |
|---|---|
| Sprzęt | ASUS Zenbook Pro Duo, NVIDIA GeForce RTX 3070 Laptop GPU (8 GB VRAM); nazwa Windows `LAPTOP-2V7F9JBU` |
| Rola | Laptop roboczy właściciela **i** serwer modeli. Gdy śpi lub jest poza domem, lokalny model jest niedostępny — to akceptowane na etapie pilota |
| Sieć | Wi-Fi, MAC `64:BC:58:F8:8F:90`, rezerwacja `192.168.51.17`, nazwa `zenbook` |
| Usługa | Ollama dla Windows (natywnie), API `http://192.168.51.17:11434`, bez logowania |
| Dostęp | Zapora Windows wpuszcza port `11434` tylko z `192.168.51.16` (Cezar) i `192.168.51.12` (Homepage) |
| Konto Ollama | Nie zakładamy — modele chmurowe Ollamy liczą poza domem |

## Instalacja (Windows)

1. Ollama z https://ollama.com/download. Ekran „Create an account” → **No thanks, I'll use Ollama locally**.
2. PowerShell: `setx OLLAMA_HOST 0.0.0.0`, potem ikona przy zegarze → **Quit Ollama** i ponowne uruchomienie.
3. PowerShell jako administrator:
   ```powershell
   New-NetFirewallRule -DisplayName "Ollama - Cezar i Homepage" -Direction Inbound -Protocol TCP -LocalPort 11434 -RemoteAddress 192.168.51.16,192.168.51.12 -Action Allow
   ```
4. Sprawdzenie: `netstat -ano | findstr 11434` pokazuje `0.0.0.0:11434 … LISTENING`; z CT 104 `curl http://192.168.51.17:11434/api/version`.

!!! warning "Pułapka zapory Windows"
    Gdy przy pierwszym uruchomieniu Windows pyta o dostęp `ollama.exe` do sieci, kliknięcie **Anuluj** tworzy reguły **Block** dla `ollama.exe`. Reguła blokująca wygrywa z naszą regułą zezwalającą — połączenia z Cezara kończą się timeoutem. Sprawdzenie i usunięcie (PowerShell jako administrator):
    ```powershell
    Get-NetFirewallRule | Where-Object DisplayName -like "*llama*" | Format-Table DisplayName, Action, Enabled, Profile
    Get-NetFirewallRule | Where-Object { $_.DisplayName -like "*llama*" -and $_.Action -eq "Block" } | Remove-NetFirewallRule
    ```

## Modele

Modele pobiera agent zdalnie przez API (`POST /api/pull`); właściciel nie musi nic klikać. Warianty `-32k` (`POST /api/create`, `num_ctx 32768`) są potrzebne, bo agent łączy się przez API zgodne z OpenAI, które nie przekazuje długości kontekstu.

| Model | Rozmiar przy 32k | Na GPU | Szybkość | Narzędzia | Rola |
|---|---|---|---|---|---|
| `qwen3.5-4b-32k` (z `qwen3.5:4b`, Q4_K_M) | 3,8 GiB | 100% | ok. 76 tok/s | 3/3 | **Domyślny** dla OpenCode |
| `qwen3.5-9b-32k` (z `qwen3.5:9b`) | 6,8 GiB | 76% (reszta na CPU) | ok. 14,5 tok/s | 3/3 | Zapasowy, gdy 4B nie radzi sobie z zadaniem |

Pomiar 2026-11-07. Część VRAM zajmuje Windows, dlatego model 9B nie mieści się w całości.

Test agenta (OpenCode + `qwen3.5-4b-32k`, jednorazowy worktree): uruchomienie `check_ip_map.py` i odczyt adresu z dokumentacji — poprawnie, 107 s; dopisanie wiersza do tabeli w `docs/plans.md` — poprawnie, bez innych zmian, 63 s.

Podczas pracy karta grzeje się do ok. 78 °C i wentylatory przyspieszają. Model zostaje w VRAM 5 minut po ostatnim użyciu (domyślne `keep_alive`), potem Ollama sama go zwalnia. Natychmiastowe zwolnienie: `POST /api/generate` z `{"model": "<nazwa>", "keep_alive": 0}`.

## Pilot w Cezarze: model lokalny czy chmurowy (HOM-53)

Dwa zadania z Lineara w workflow `homelab-pr` (zmiana → sprawdzenia → draft PR), każde na dwóch runnerach. 2026-11-07.

| Zadanie | Claude Code + Sonnet 5.5 | OpenCode + `qwen3.5-4b-32k` |
|---|---|---|
| HOM-61: rozbudowa `check_homepage.py` | ✅ za 1. razem, ok. 4 min, $0.20 | ❌ 3 nieudane próby; zgadywał strukturę `services.yaml`, poprawki nie trafiały w przyczynę |
| HOM-62: nowy `check_links.py` | ✅ za 1. razem, $0.15, 71 linii, test negatywny, wpis w `CLAUDE.md` | ⚠️ 1. raz: „done” bez żadnej zmiany; 2. raz: działa, ale z błędami, bez wpisu w `CLAUDE.md`, PR tylko z pomocą człowieka |

Wnioski:

- **Model 4B nie nadaje się do pisania kodu w tym repo.** Pisze kod, który wygląda wiarygodnie, ale nie sprawdza go na prawdziwych plikach, gubi stan repo (źle odczytany `git log`) i nie wykonuje wszystkich punktów zadania. Proste zmiany jednej linii w dokumentacji (test z HOM-51) robi poprawnie.
- **Sprawdzenia w workflow są konieczne.** Zatrzymały błędną zmianę, a po dodaniu warunku „brak zmian = błąd” także pozorny sukces bez zmian.
- **Claude Code z Sonnetem** robił zadania za pierwszym razem za ok. $0.15–0.20 i trzymał się `CLAUDE.md`.
- Model 9B nie mieści się w całości w 8 GB VRAM (ok. 5× wolniejszy). Większy model lokalny wymaga karty z większą pamięcią — decyzja w HOM-57.

Zasada na teraz: zadania z kodem → runner `claude`; lokalny model najwyżej do prostych zmian w dokumentacji, zawsze przez `homelab-pr`.

## Backup i aktualizacje

- **Backup:** brak — modele można pobrać ponownie, a konfiguracja agenta (OpenCode) jest w CT 104 i trafia do `vzdump`.
- **Aktualizacje:** Ollama dla Windows sama pobiera nowe wersje i proponuje restart (ikona przy zegarze). Wersja widoczna w `GET /api/version`.
