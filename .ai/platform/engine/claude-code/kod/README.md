# claude-code — ustawienia zarządzane Claude Code

Plik [`managed-settings.json`](managed-settings.json) to ustawienia zarządzane Claude Code dla stałego agenta w CT 103 ([HOM-129](https://linear.app/pawel-linkshell-homelab/issue/HOM-129), etap 1 planu [HOM-126](https://linear.app/pawel-linkshell-homelab/issue/HOM-126)).

| | |
|---|---|
| Cel | CT 103: `/etc/claude-code/managed-settings.json` (`root:root 644`) |
| Kto zmienia | Właściciel, po merge'u PR. Konto `claude` nie ma `sudo` w CT 103, więc agent nie zmieni własnych reguł |
| Pierwszeństwo | Ustawienia zarządzane wygrywają z `~/.claude/settings.json` i z ustawieniami repo. Reguła `ask` stąd wygrywa z `allow` z innych plików |

Ten sam plik ma laptop właściciela w WSL (`/etc/claude-code/managed-settings.json`, instaluje właściciel z `sudo`; [HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)). Zgodność obu stanowisk sprawdza [`.ai/platform/engine/claude-code/kod/stanowisko-check`](stanowisko-check) (opis niżej). Ustawienia wspólne dla CT 103, CT 104 i laptopa są w osobnym pliku ([niżej](#ustawienia-wspólne-hom-718)). Codex ma osobne reguły: [`.ai/platform/engine/codex/kod`](../../codex/kod/README.md). Recenzję, scalanie, przekazanie i wdrożenie ze smoke laptop [wykonuje w CT 103](#laptop-polecenia-wykonywane-w-ct-103-hom-757).

## Co zawiera

- **`allow`:** `ssh pve-op <op>` ([pve-op](../../../services/pve-op/kod/README.md#pve-op-operacje-root-dla-agentów), zamknięta lista operacji) oraz `ssh pve <polecenie>` i `ssh asus <polecenie>` (pas 2: polecenie ocenia na hoście [bramka pasa 2](../../claude-gate/kod/README.md#bramka-pasa-2-polecenia-root-agenta-bez-kliknięcia)).
- **`deny`:** `ssh` do `pve-op` z opcjami (`-o …`), żeby nie dało się podmienić połączenia; `bw`/`rbw` i odczyt narzędziem Read klucza sejfu agenta (`~/.config/homelab/sejf-agent`) oraz danych `Bitwarden CLI` ([HOM-134](https://linear.app/pawel-linkshell-homelab/issue/HOM-134), [sejf dla agentów](../../../services/vaultwarden/kod/README.md#sejf-agenci)): sejfu agent używa tylko przez skrypt, który niczego nie wypisuje. Także narzędzia zapisu konektora claude.ai Linear (`save_*`, `delete_*`, `create_*`, [HOM-1914](https://linear.app/pawel-linkshell-homelab/issue/HOM-1914)): odczyt (`get_*`, `list_*`, `extract_images`) zostaje, a zapis idzie przez [`linear`](../../pr-flow/kod/linear). Hook `sekrety-wychodzace.py` nadal pilnuje `save_comment` i `save_issue`, bo ustawienia repo działają też tam, gdzie tego pliku nie ma (CT 104, natywny Windows).
- **`ask`:** każde `ssh` z `-ask` w dowolnej wielkości liter (`ssh pve-ask`, `ssh asus-ask`, pas 3; `ssh` nie rozróżnia wielkości liter w nazwie hosta, stąd 8 wariantów wzorca) oraz każda inna droga do hostów, która omija ocenę albo wybiera klucz: `ssh` z opcjami przed albo po nazwie hosta, `ssh` po adresie IP, z nazwą użytkownika (`claude@pve`, `root@asus`) albo pełną nazwą (`pve.home`, `pbs`), `scp`, `rsync` i `sftp` do tych hostów, a także każde polecenie z nazwą pliku klucza `id_ed25519_hosts*`. Reguła `ask` wygrywa z `allow`, więc bez kliknięcia przechodzi tylko dokładna forma `ssh pve <polecenie>` / `ssh asus <polecenie>` ([HOM-131](https://linear.app/pawel-linkshell-homelab/issue/HOM-131)).
- **`autoMode.environment`:** opis zaufanego środowiska dla klasyfikatora trybu auto (hosty homelabu, repo, Linear). `"$defaults"` zostawia wbudowane reguły klasyfikatora bez zmian.

- **Bez trybu bypass** (`disableBypassPermissionsMode: disable`, [HOM-716](https://linear.app/pawel-linkshell-homelab/issue/HOM-716)): w trybie `bypassPermissions` (`--dangerously-skip-permissions`) Claude Code pomija reguły `ask`. 28.11 z laptopa w WSL `ssh pve-ask` przeszło bez kliknięcia. Sesje CT 103 używają `--permission-mode auto`, więc ich to nie zmienia. Ten sam plik leży na laptopie w WSL w `/etc/claude-code/` ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)); sesje laptopa uruchamiaj w trybie `auto` albo domyślnym.

`scp` i `ssh` do CT 101 (`docker`) nie wymagają kliknięcia. Konto `claude` jest tam w grupie `docker`, więc nadal obowiązują zasady z `CLAUDE.md` (grupa `docker` nie służy do obchodzenia uprawnień). Te polecenia ocenia klasyfikator trybu auto.

W `~/.claude/settings.json` agenta zostają tylko `defaultMode` i powiadomienia, bez reguł `allow`/`ask`/`deny`.

## Instalacja (wykonana 2026-11-11)

Po każdej zmianie pliku w repo instalację trzeba powtórzyć (np. po [HOM-131](https://linear.app/pawel-linkshell-homelab/issue/HOM-131): dopiero po instalacji bramki na hostach, patrz [`.ai/platform/engine/claude-gate/kod`](../../claude-gate/kod/README.md)). Na `pve` jako root, z lustra `origin/main` ([pve-op](../../../services/pve-op/kod/README.md#wdrożenie-z-repo-deploy)):

```bash
pve-op deploy-diff update-report > /dev/null   # odświeża lustro (nie ma w nim zdalnego „origin”)
git --git-dir=/var/lib/pve-op/repo.git show origin/main:.ai/platform/engine/claude-code/kod/managed-settings.json > /tmp/managed-settings.json
python3 -m json.tool /tmp/managed-settings.json > /dev/null
pct exec 103 -- install -d -m 0755 /etc/claude-code
pct push 103 /tmp/managed-settings.json /etc/claude-code/managed-settings.json --perms 0644 --user 0 --group 0
rm /tmp/managed-settings.json
```

Sprawdzenie w CT 103 (konto `claude`): `claude auto-mode config` pokazuje wpisy z `environment`, a `sha256sum /etc/claude-code/managed-settings.json` zgadza się z plikiem w repo. Nowe reguły obowiązują w sesjach uruchomionych po zmianie.

`pve-op deploy` nie instaluje tego pliku: to zabezpieczenie agenta, więc zmiana jest czynnością właściciela (poziom 3).

### Laptop (WSL)

Instaluje właściciel (`sudo`) po każdej zmianie pliku bazowego albo wspólnego na `main` ([HOM-1502](https://linear.app/pawel-linkshell-homelab/issue/HOM-1502)). W WSL, w klonie repo:

```bash
cd ~/projekty/homelab && git checkout main && git pull --ff-only
python3 -m json.tool .ai/platform/engine/claude-code/kod/managed-settings.json > /dev/null && python3 -m json.tool .ai/platform/engine/claude-code/kod/managed-settings.d/10-wspolne.json > /dev/null
sudo install -D -m 644 -o root -g root .ai/platform/engine/claude-code/kod/managed-settings.json /etc/claude-code/managed-settings.json
sudo install -D -m 644 -o root -g root .ai/platform/engine/claude-code/kod/managed-settings.d/10-wspolne.json /etc/claude-code/managed-settings.d/10-wspolne.json
```

Sprawdzenie: `python3 .ai/platform/engine/claude-code/kod/stanowisko-check` nie pokazuje wierszy `DIFF /etc/claude-code/…`. W nowej sesji `claude -p` polecenia `ssh -o BatchMode=yes pve-op help` i `bw --version` są odrzucone przez reguły `deny`. Bramka Jev działa tylko w CT 104 ([„Ustawienia wspólne”](#ustawienia-wspólne-hom-718): „Celowo różne zostają”).

### Laptop (natywny Windows, HOM-1035)

Sesje Orca na laptopie uruchamiają Claude Code natywnie w Windows, nie w WSL ([HOM-1035](https://linear.app/pawel-linkshell-homelab/issue/HOM-1035)). Taki Claude Code czyta ustawienia zarządzane tylko z `C:\Program Files\ClaudeCode\` (stara ścieżka `C:\ProgramData\ClaudeCode\` jest ignorowana; [dokumentacja](https://code.claude.com/docs/en/managed-settings)). Pliki z `/etc/claude-code/` w WSL go nie dotyczą, a Claude Code w WSL nie czyta ścieżki Windows (chyba że ustawiono `wslInheritsWindowsSettings`, tu nieużywane). Instalacja w WSL (wyżej) zostaje dla sesji w WSL.

| | WSL | natywny Windows |
|---|---|---|
| Plik wspólny | `/etc/claude-code/managed-settings.d/10-wspolne.json` | `C:\Program Files\ClaudeCode\managed-settings.d\10-wspolne.json` |
| Plik bazowy (`managed-settings.json`) | jest | brak; jego `disableBypassPermissionsMode` wyłączyłby tryb bypass, w którym działają sesje Orca na laptopie |
| Kto instaluje | właściciel, `sudo` | właściciel, PowerShell jako administrator |
| Rola w `stanowisko-check` | `wsl` | `windows` |

Instaluje właściciel po każdej zmianie pliku wspólnego na `main`. W PowerShell uruchomionym jako administrator, w klonie repo na laptopie (gałąź może być dowolna):

```powershell
cd C:\Users\pawel\workspace\homelab; git fetch origin
cmd /c "git show origin/main:.ai/platform/engine/claude-code/kod/managed-settings.d/10-wspolne.json > %TEMP%\10-wspolne.json"
python3 -m json.tool $env:TEMP\10-wspolne.json > $null
New-Item -ItemType Directory -Force "C:\Program Files\ClaudeCode\managed-settings.d" > $null
Copy-Item $env:TEMP\10-wspolne.json "C:\Program Files\ClaudeCode\managed-settings.d\10-wspolne.json" -Force; Remove-Item $env:TEMP\10-wspolne.json
```

Plik bierze się z `origin/main` bajt w bajt, przez `cmd` (przekierowanie w PowerShell 5.1 zapisuje UTF-16), a nie z kopii roboczej, w której `core.autocrlf` zmienia końce linii; inaczej suma sha256 nie zgodzi się z `main`.

Sprawdzenie:

1. `python3 .ai/platform/engine/claude-code/kod/stanowisko-check` pokazuje `stanowisko windows: OK`; brak albo stara wersja pliku to wiersz `DIFF C:\Program Files\ClaudeCode\managed-settings.d\10-wspolne.json`.
2. W nowej sesji `/status`: wiersz `Setting sources` zawiera `Enterprise managed settings (drop-ins)`.

Projektowy `statusLine` (`~/.local/bin/node` z claude-hud, [aktualizacje](../../../../infra/compute/claude/kod/README.md#nodejs-pyright-claude-hud-i-okf-w-ct-103-hom-374-hom-452)) na laptopie z natywnym Windows nie działa i nic się tam nie instaluje (decyzja właściciela 2026-12-13, HOM-1035): pasek stanu jest pusty.

## Ustawienia wspólne (HOM-718)

Plik [`managed-settings.d/10-wspolne.json`](managed-settings.d/10-wspolne.json) to te same ustawienia globalne Claude Code na trzech instancjach, we wszystkich projektach. Claude Code dokłada go do pliku bazowego `managed-settings.json`. Jak plik bazowy, wygrywa z ustawieniami użytkownika i projektu.

| Ustawienie | Wartość |
|---|---|
| Skille synchronizowane z claude.ai | wyłączone |
| Skille wbudowane `dataviz`, `keybindings-help`, `plugin-authoring`, `init`, `claude-approvals`, `schedule` | wyłączone |
| Konektory Gmail, Google Drive, Claude Docs | wyłączone (Linear zostaje) |
| Effort | `medium`. `/effort` i `--effort` nie działają; wyższy effort wymaga zmiany pliku |
| Autokompakcja | 200 000 tokenów |
| Limit wyjścia poleceń / odczytu pliku | 15 000 znaków / 12 000 tokenów |
| Stopka Claude w commitach i PR | pusta |
| Wspólne instrukcje dla agenta (`claudeMd`, [HOM-735](https://linear.app/pawel-linkshell-homelab/issue/HOM-735)) | odpowiedź w rozmowie kończy linia `Exit yes` albo `Exit no` (czy sesję można zamknąć), poza przebiegami bez człowieka i narzuconym formatem; zadanie Done jest skończone, a każda pozostała praca dostaje nowe zadanie ([HOM-1067](https://linear.app/pawel-linkshell-homelab/issue/HOM-1067)); pamięć agenta nie trzyma skończonej pracy (ta jest w Linearze); raport „gotowe” dopiero, gdy treść każdego commita z `git log origin/main..HEAD` jest na `main` albo w otwartym PR-ze ([HOM-969](https://linear.app/pawel-linkshell-homelab/issue/HOM-969)); przeszukiwanie plików robi subagent `Explore`, nigdy `fork`; bez odpytywania hosta, CI ani innej sesji w pętli z głównej sesji ([HOM-1072](https://linear.app/pawel-linkshell-homelab/issue/HOM-1072)); nową regułę od właściciela dopisuje się tutaj, więc obowiązuje wszystkie trzy instancje |

**Sprawdzone 2026-11-28** na laptopie (Claude Code 2.1.332, nowe sesje `claude -p`, Sonnet 5.5, bez ustawień użytkownika), przed i po instalacji pliku:

| Co | Bez pliku | Z plikiem |
|---|---|---|
| Konektory | Linear, Gmail, Drive, Claude Docs | Linear (serwer `okf` z projektu bez zmian) |
| `dataviz`, `plugin-authoring`, `claude-approvals`, `schedule` | na liście skilli | brak |
| Zmienne w poleceniu Bash | nieustawione | `medium`, `15000`, `12000` |
| Okno w `/context` | 1M | 200k |
| Stopka commitów i PR w instrukcjach | jest | brak |
| Tokeny wejściowe pierwszego zapytania | 43 030 | 38 870 |

Skilli `init` i `keybindings-help` nie było na liście także bez pliku, a skille synchronizowane z claude.ai nie pojawiły się w żadnym z dwóch przebiegów, więc tych trzech wyłączeń ten pomiar nie pokazuje. Zarządzany klucz `model` nie nadpisuje `--model` (działa tylko jako domyślny, gdy brak `--model`); plik go nie ustawia. Na CT 103 i CT 104 nie było takiego pomiaru tokenów przed i po.

**Wdrożenie 2026-11-28** (Claude Code 2.1.332):

| Instancja | Wynik po instalacji |
|---|---|
| CT 104 (`dev`) | `medium`, `15000`, `12000`; okno 200k; wyłączonych skilli brak; Gmail, Drive i Docs zablokowane; Linear i `przegladarka` połączone; hook bramki Jev dopisał decyzję. Pomiaru „przed” nie ma |
| CT 103 (`claude`) | `stanowisko-check` `OK`; wyłączonych skilli brak; Linear, `przegladarka` i `okf` połączone; `/context` 24,2k przed i po (skille 1,9k → 1,7k) |
| Laptop | `stanowisko-check` `OK` po instalacji wtyczek |

Celowo różne zostają: reguły uprawnień (plik bazowy CT 103 i laptopa), bramka Jev (plik bazowy CT 104, [`.ai/platform/engine/orca/kod`](../../orca/kod/README.md#bramka-poleceń-jev-hom-74)) i klucze SSH. Domyślnego modelu plik nie ustawia.

### Instalacja

| Instancja | Kto i jak instaluje `/etc/claude-code/managed-settings.d/10-wspolne.json` (`root:root 644`) |
|---|---|
| CT 104 | `homelab-repo-sync` z `origin/main`, do 5 minut po merge'u. Nowy `homelab-repo-sync` instaluje raz `ssh pve-op deploy orca` |
| CT 103 | właściciel, jako root na `pve` (polecenia niżej) |
| Laptop (WSL) | właściciel, w klonie repo na `main`: `sudo install -D -m 644 .ai/platform/engine/claude-code/kod/managed-settings.d/10-wspolne.json /etc/claude-code/managed-settings.d/10-wspolne.json` |
| Laptop (natywny Windows) | właściciel, PowerShell jako administrator, do `C:\Program Files\ClaudeCode\managed-settings.d\10-wspolne.json` ([polecenia](#laptop-natywny-windows-hom-1035)) |

CT 103, na `pve`:

```bash
pve-op deploy-diff update-report > /dev/null   # odświeża lustro
git --git-dir=/var/lib/pve-op/repo.git show origin/main:.ai/platform/engine/claude-code/kod/managed-settings.d/10-wspolne.json > /tmp/10-wspolne.json
python3 -m json.tool /tmp/10-wspolne.json > /dev/null
pct exec 103 -- install -d -m 0755 /etc/claude-code/managed-settings.d
pct push 103 /tmp/10-wspolne.json /etc/claude-code/managed-settings.d/10-wspolne.json --perms 0644 --user 0 --group 0
rm /tmp/10-wspolne.json
```

Po instalacji usuń z `~/.claude/settings.json` (CT 103: konto `claude`; laptop) tylko to, co powtarza plik wspólny. Własne wpisy w `skillOverrides`, `env` i `deniedMcpServers` zostają; kopia trafia do `settings.json.bak-hom718`. Nową pozycję w pliku wspólnym dopisz też tutaj (pilnuje tego `.ai/platform/engine/claude-code/kod/test_przycinanie_ustawien.py`).

```bash
cp -n ~/.claude/settings.json ~/.claude/settings.json.bak-hom718
(umask 077; jq '
del(.syncClaudeAiSkills, .autoCompactWindow, .attribution, .claudeMd,
    .skillOverrides["dataviz","keybindings-help","plugin-authoring","init","claude-approvals","schedule"],
    .env["CLAUDE_CODE_EFFORT_LEVEL","BASH_MAX_OUTPUT_LENGTH","CLAUDE_CODE_FILE_READ_MAX_OUTPUT_TOKENS"])
| if .deniedMcpServers then .deniedMcpServers -= [{"serverName":"claude.ai Gmail"},{"serverName":"claude.ai Google Drive"},{"serverName":"claude.ai Claude Docs"}] else . end
| if .deniedMcpServers == [] then del(.deniedMcpServers) else . end
| if .skillOverrides == {} then del(.skillOverrides) else . end
| if .env == {} then del(.env) else . end
' ~/.claude/settings.json > ~/.claude/settings.json.tmp) \
  && cat ~/.claude/settings.json.tmp > ~/.claude/settings.json && rm ~/.claude/settings.json.tmp
```

Nowe ustawienia obowiązują w sesjach uruchomionych po zmianie.

### Cofnięcie

Zmień zawartość pliku na `main` albo ustaw `{}` (CT 104 zainstaluje go sama; CT 103 i laptop: ponowna instalacja). Samo usunięcie pliku z `main` zostawia kopię w CT 104, więc usuwa ją właściciel. CT 103 i laptop: `rm /etc/claude-code/managed-settings.d/10-wspolne.json`; natywny Windows: `Remove-Item "C:\Program Files\ClaudeCode\managed-settings.d\10-wspolne.json"` (PowerShell jako administrator). Potem `stanowisko-check` i nowa sesja.

## Kontrola rozjazdu: `stanowisko-check`

`.ai/platform/engine/claude-code/kod/stanowisko-check` działa na wszystkich instancjach (rola wykrywana sama: `ct103`, `ct104`, `wsl`, `windows`). Sieci używa tylko na laptopie, do sprawdzenia połączenia z CT 103. Porównuje z lokalnym `origin/main`:

- wszędzie: sha256 pliku bazowego danej roli i pliku wspólnego (obcy `*.json` w `managed-settings.d/` to też różnica), narzędzia `claude`, `git` i `node`; szuka ich też w `~/.local/bin` i `~/.npm-global/bin`, i wypisuje znalezione wersje;
- CT 103 i laptop: dodatkowo pozostałe narzędzia (w tym `okf` i `pyright`), przypięte wersje `okf` i `node`, serwer MCP `okf`, wtyczki z `enabledPlugins` w [`.claude/settings.json`](../../../../../.claude/settings.json), aliasy i klucze SSH, `~/.local/bin/gh` w wersji przypiętej w [`node-update`](../../../../infra/compute/claude/kod/node-update); laptop także reguły Codexa oraz alias `ct103` i odpowiedź bramki w CT 103 (`zdalnie.py ping`).

Rola `windows` (laptop z natywnym Windows, [HOM-1035](https://linear.app/pawel-linkshell-homelab/issue/HOM-1035)) sprawdza tylko narzędzia `claude`, `git` i `python3` (wymagany przez hooki repo) oraz plik wspólny w `C:\Program Files\ClaudeCode\managed-settings.d\` (obcy `*.json` tam to też różnica); pliku bazowego, SSH, wtyczek ani Codexa nie sprawdza.

CT 104 nie wymaga `okf`, `pyright` ani wtyczek ([HOM-723](https://linear.app/pawel-linkshell-homelab/issue/HOM-723)): nie ma ich tam co aktualizować, a Orca działa bez nich.

Kod wyjścia: 0 zgodne, 1 różnice (po jednej linii `DIFF`), 2 błąd użycia. Gdy `origin/main` jest nieaktualny, najpierw `git fetch`. Brakującą wtyczkę instaluje w katalogu repo `claude plugin install <nazwa>@claude-plugins-official --scope project` (instalacja przepisuje formatowanie `.claude/settings.json` bez zmiany treści; cofnij je: `git restore .claude/settings.json`, o ile nie masz tam własnych zmian).

Przy starcie sesji w repo hook `SessionStart` uruchamia `stanowisko-check --quiet`: przy rozjeździe jedna linia ostrzeżenia, bez rozjazdu nic. Ten tryb zawsze kończy się kodem 0, więc błąd sprawdzenia nie blokuje sesji.

## Laptop: polecenia wykonywane w CT 103 (HOM-757)

Laptop (WSL) nie ma stanu, z którego korzystają niektóre skrypty: rejestru Orca, tokenów i wyłączników. Te skrypty wykonują się dlatego w CT 103, a na laptopie widać ten sam wynik i ten sam kod wyjścia ([HOM-757](https://linear.app/pawel-linkshell-homelab/issue/HOM-757)). Uruchamiasz je tak jak w CT 103.

| Polecenie na laptopie | Uwagi |
|---|---|
| `.ai/platform/engine/pr-flow/kod/pr-review` | plik z `--issue-file` jest wysyłany jako treść |
| `.ai/platform/engine/pr-flow/kod/automerge` | `--codeowners` działa lokalnie |
| `.ai/platform/engine/handoff/kod/handoff` | nowa sesja startuje **w CT 103**; wymaga czystego `git status` i wypchniętego `HEAD` (nie dotyczy `--check` i `--tree`) |
| `.ai/platform/services/smoke/kod/wdroz.py` | wdrożenie, smoke i wycofanie z CT 103 |

Dozwolone polecenia i flagi wymienia [`zdalne.json`](zdalne.json). `-h` i `--help` działają lokalnie.

**Jak to działa.** `.ai/platform/engine/claude-code/kod/zdalnie.py` rozpoznaje WSL i natywnego Pythona Windows ([HOM-1777](https://linear.app/pawel-linkshell-homelab/issue/HOM-1777); zmienna `ZDALNIE_OSRELEASE` rozstrzyga sama, gdy jest ustawiona) i wysyła zapytanie przez `ssh ct103`. Na natywnym Windows alias `ct103` istnieje tylko, gdy właściciel doda go w `~/.ssh/config`; bez niego `automerge`, `handoff` i `wdroz.py` kończą się kodem 69 z komunikatem „brak połączenia z CT 103”, bez uruchomienia czegokolwiek lokalnie (`pr-review` na Windows i tak nie startuje: brak modułu `fcntl`). Klucz laptopa ma w CT 103 wymuszone polecenie [`laptop-brama`](laptop-brama): sprawdza listę, uruchamia skrypt z checkoutu `/home/claude/homelab` bez powłoki i odsyła wynik. Skrypt kończy pracę także po zerwaniu połączenia. Gdy ten checkout jest nieaktualny, działa stara wersja skryptu.

| Kod | Znaczenie |
|---|---|
| 2 | odmowa (np. flaga spoza listy, niewypchnięta praca); nic nie ruszyło |
| 69 | CT 103 nieosiągalny albo skrypt działa tylko w CT 103; nic nie ruszyło |
| 75 | połączenie zerwane w trakcie; wynik nieznany, sprawdź stan przed ponowieniem |

Inne kody pochodzą od uruchomionego skryptu. Nic nie przełącza się po cichu na uruchomienie lokalne.

**Pozostałe skrypty.** `zdalne.json` (pole `skrypty`) mówi o każdym skrypcie ze stanem na maszynie, gdzie działa. Skrypty `tylko-ct103` (m.in. `sekret`, `sejf-dostep`, `smoke.py`, `higiena`, `przejecia.py` modułu glos) na laptopie kończą się komunikatem i kodem 69: uruchom je w sesji CT 103 (Remote Control). Test pilnuje, żeby nowy skrypt w `scripts/`, `.claude/hooks/`, `.ai/modules/**/kod/` i `.ai/platform/**/kod/` nie został bez wpisu.

**Granice.** Działa tylko z sieci domowej (`from="192.168.51.28"`); poza domem użyj Remote Control. Codex nie ma dostępu do CT 103 ([`.ai/platform/engine/codex/kod`](../../codex/kod/README.md)). Bramka ogranicza, co może uruchomić klucz laptopa; nie chroni przed samym kontem `claude` w CT 103.

### Instalacja (właściciel, po merge'u)

1. W WSL: klucz tylko do CT 103.

    ```bash
    cd ~/projekty/homelab && git pull --ff-only
    ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_ct103 -C claude@laptop-wsl-ct103 -N ""
    cat >> ~/.ssh/config <<'EOF'

    Host ct103
      HostName 192.168.51.15
      User claude
      IdentityFile ~/.ssh/id_ed25519_ct103
      IdentitiesOnly yes
    EOF
    echo '192.168.51.15 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDDQyWO/PNiYeA09Duy/EX8xe9zT/MHIj5jkOKavd1KY' >> ~/.ssh/known_hosts
    cat ~/.ssh/id_ed25519_ct103.pub
    ```

2. W powłoce `pve` jako root: najpierw samo `read`. Wklej linię klucza publicznego z kroku 1 i naciśnij Enter.

    ```bash
    read -r KLUCZ
    ```

    Potem:

    ```bash
    pct exec 103 -- su claude -c 'install -d -m 700 ~/.ssh && touch ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys'
    printf 'restrict,from="192.168.51.28",command="/home/claude/homelab/.ai/platform/engine/claude-code/kod/laptop-brama" %s\n' "$KLUCZ" \
      | pct exec 103 -- su claude -c 'cat >> ~/.ssh/authorized_keys'
    ```

3. W WSL: `gh` i reguły Codexa ([„Instalacja”](../../codex/kod/README.md#instalacja-właściciel-w-wsl-po-mergeu)), potem sprawdzenie.

    ```bash
    cd ~/projekty/homelab
    .ai/infra/compute/claude/kod/node-update gh
    python3 .ai/platform/engine/claude-code/kod/zdalnie.py ping    # odpowiedź: pong
    .ai/platform/engine/claude-code/kod/stanowisko-check
    ```

**Wycofanie:** usuń tę linię z `/home/claude/.ssh/authorized_keys` w CT 103 (albo cofnij PR).

## Kopia i aktualizacje

Plik jest w repo i w nocnym `vzdump` CT 103. Claude Code aktualizuje się jak dotąd ([Aktualizacje](../../../standards/updates/kod/README.md)); po zmianie wersji sprawdź `claude auto-mode config`.

## Awaryjnie

Usunięcie pliku w CT 103 (`pct exec 103 -- rm /etc/claude-code/managed-settings.json`) wyłącza reguły `ask`. Dostęp do hostów i tak blokuje wtedy [claude-gate](../../claude-gate/kod/README.md) (przełącznik), więc najpierw wyłącz przełącznik.
