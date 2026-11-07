# CLAUDE.md — zasady pracy w repo `homelab`

Repo zawiera dokumentację homelabu (MkDocs, katalog `docs/`) oraz konfigurację wdrażaną na hosty (`deploy/`). Plany i zadania są w Linear, w zespole **HOM**. Dokumentację piszemy po polsku.

Te zasady obowiązują agentów (np. Claude Code w CT 103) i są podstawą review PR-ów.

## Zmiany w repo

- Każda zmiana trafia do `main` wyłącznie przez PR. Opis PR zawiera `Closes HOM-xx`. Jeśli zadania jeszcze nie ma, najpierw je załóż.
  Wyjątek: PR-y Renovate (`renovate[bot]`, aktualizacje obrazów) nie mają zadania w Linear. Procedura wdrożenia: [`docs/aktualizacje.md`](docs/aktualizacje.md), sekcja „Faza 4”.
- Nie otwieraj PR z niedokończoną pracą. Gałąź robocza może istnieć, ale PR otwieraj dopiero dla skończonej zmiany albo jako szkic (Draft).
- Zmiana konfiguracji w `deploy/` wymaga aktualizacji dokumentacji w tym samym PR: katalog adresów, opis hosta i notatki Proxmoxa.
- **Każdy nowy gość PVE (VM/CT) i każda nowa aplikacja lub usługa ma w tym samym PR trzy rzeczy.** Bez nich wdrożenie nie jest skończone:
  1. **Kafelek na Homepage** (`deploy/homepage/config/services.yaml`): link, opis, status PVE (`proxmoxNode`/`proxmoxVMID`); dla CT także „System CT xxx” w sekcji Aktualizacje (wpis w `LXC_TILES` w `hoststats.py`).
  2. **Backup**: potwierdź, że dane są w nocnym `vzdump` albo w osobnym zadaniu. Bind mounty i dyski poza `vzdump` wymagają własnej kopii. Po pierwszej nocy sprawdź, że kopia powstała.
  3. **Automatyczne aktualizacje** każdej warstwy: system (`deploy/unattended-upgrades`), obrazy Docker (Renovate + WUD), a to, czego apt i Renovate nie widzą (npm, pip, binarki), własnym timerem albo wpisem do raportu aktualizacji.
- Zmiany w `.github/workflows/` przygotowuj jako diff do commita właściciela. Token agenta nie ma uprawnienia Workflows.
- Sprawdzenia PR (`.github/workflows/pr-checks.yml`) informują, ale nie blokują merge'a. Uruchom je lokalnie przed PR:
  - `python3 scripts/checks/check_ip_map.py`
  - `python3 scripts/checks/check_homepage.py` (wymaga PyYAML)
  - `python3 scripts/checks/check_links.py`

## Sekrety

- Nie zapisuj sekretów w repo: tokenów, haseł, kluczy prywatnych ani zawartości plików `.env`.
- W repo mogą być nazwy tokenów i ścieżki do plików z sekretami. Wartości nie.
- Konfiguracja Homepage odwołuje się do sekretów przez `{{HOMEPAGE_VAR_*}}`. Wartości są tylko w `/opt/homepage/.env` w CT 101. Każdą nową zmienną dopisz z pustą wartością do `deploy/homepage/.env.example`.
- Gdy właściciel tworzy token, podaj mu polecenia do uruchomienia u siebie, np. `read -rs` i zapis do pliku. Nie proś o wklejenie sekretu na czat.
- Tokeny mają minimalne uprawnienia, najlepiej tylko do odczytu (np. `PVEAuditor`, PBS `Audit`). Każda usługa dostaje własny token.

## Adresy IP

Sieć `192.168.51.0/24`. Regułę i mapę adresów opisuje [`docs/service-addresses.md`](docs/service-addresses.md) (sekcja „Adresacja sieci”).

- **Przed nadaniem statycznego IP sprawdź, czy adres jest wolny.** Sprawdź mapę adresów i listę rezerwacji routera. Sprawdź też, czy nikt w sieci nie odpowiada na tym adresie (ARP).
- **Adres bierz z zakresu `.16`–`.99`.** Pierwszy wolny według mapy. Nie używaj `.2`–`.9` ani puli DHCP `.100`–`.254`.
- **Poproś właściciela o rezerwację w routerze** dla MAC-a karty sieciowej. Agent nie ma dostępu do routera.
- Nowy adres dopisz do mapy w tym samym PR, w którym go używasz. Sprawdzenie „Mapa adresów IP” odrzuci adres spoza mapy.
- DHCP rozdaje jako DNS AdGuarda (`192.168.51.13`) i router (`192.168.51.1`) jako zapas — internet w domu musi działać bez Lenovo. Oba serwery muszą odpowiadać tak samo na `*.home`: nową nazwę nadawaj jako nazwę hosta w rezerwacji routera, nie jako alias tylko w AdGuardzie.

Dlaczego to ważne: w [HOM-30](https://linear.app/pawel-linkshell-homelab/issue/HOM-30) CT 103 dostał adres AdGuarda i rozłożył DNS w całej sieci.

## Dostęp i uprawnienia agenta

- Agent ma na `pve` i ASUS-ie konto `claude` z `sudo` (`ssh pve`, `ssh asus`), ale **dostęp jest domyślnie wyłączony**. Włącza go właściciel przełącznikiem na Homepage (AI → Claude, wygasa sam) — opis: [`deploy/claude-gate`](deploy/claude-gate/README.md). Gdy dostęp jest wyłączony, poproś właściciela o włączenie zamiast szukać obejścia.
- Każde polecenie na hoście wymaga też zatwierdzenia w Claude Code (reguły `ask`). Łącz kroki w jedno wywołanie `ssh`, żeby właściciel zatwierdzał krok, a nie każdą linię. Przed zmianą sprawdź stan, po zmianie zweryfikuj wynik.
- Router i panel Tailscale zmienia właściciel — agent nie ma do nich dostępu.
- Członkostwo w grupie `docker` w CT 101 nie służy do obchodzenia uprawnień, np. przez `docker run -v /:/host`. Pliki należące do roota zmienia właściciel.
- Połączenia z API PVE przypinają klucz publiczny certyfikatu. Nie używaj samego `curl -k`.

## Kontekst, o którym łatwo zapomnieć

- ASUS (`192.168.51.14`, PVE `pbs` + PBS) jest włączany tylko na nocny backup przez WoL, mniej więcej od 01:55 do 04:47. Poza tym oknem jego usługi nie odpowiadają i to jest normalne.
- Nocne zadanie `vzdump` ma `all=1`, więc nowi goście PVE trafiają do backupu automatycznie. Dane bind mountu Cruciala (`/mnt/crucial`) nie wchodzą do `vzdump`. Kopiuje je osobny skrypt.
- GitHub Pages nie jest używane. Linki do dokumentacji prowadzą do GitHuba.
- Urządzenia spoza homelabu (pula DHCP) nie są dokumentowane.
