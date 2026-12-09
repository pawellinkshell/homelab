# Orca w CT 104

Silnik przebiegów agentów w CT 104 to Orca (`orcad`, rejestr przebiegów `orca-rejestr`). Do grudnia 2026 był nim Cezar ([open-mercato/cezar](https://github.com/open-mercato/cezar)), panel zadań dla agentów programistycznych; katalog nazywał się wtedy `deploy/cezar`. Cezar jest wyłączony ([HOM-662](https://linear.app/pawel-linkshell-homelab/issue/HOM-662)), a plik `cezar.service` zniknął z repo ([HOM-1275](https://linear.app/pawel-linkshell-homelab/issue/HOM-1275)). Nazwy jednostek i skryptów z przedrostkiem `cezar-` zostają, bo tak są zainstalowane w CT 104. Jak wrócić do Cezara: [Powrót Cezara](#powrot-cezara). Opis kontenera i uprawnień: [Lenovo PVE → Cezar (CT 104)](../../docs/lenovo-pve.md#cezar-ct-104). Wdrożenie: [HOM-52](https://linear.app/pawel-linkshell-homelab/issue/HOM-52).

| Plik | Cel w CT 104 |
|---|---|
| `Caddyfile` | `/etc/caddy/Caddyfile` — `:80` z basic auth; `/orca/*` → rejestr Orca `127.0.0.1:4322`, reszta odpowiada 404 (trasa do panelu Cezara `127.0.0.1:4321` usunięta w HOM-1275); bez hasła tylko `/orca/zdrowie` → zdrowie rejestru Orca dla Homepage i Gatus (HOM-1106) |
| `caddy-cezar-auth.conf` | `/etc/systemd/system/caddy.service.d/cezar-auth.conf` — wczytuje `/etc/caddy/cezar-auth.env`; brak pliku = Caddy nie startuje |
| `orca-rejestr-http` | `/usr/local/lib/orca-rejestr/orca-rejestr-http` (755, root) — rejestr przebiegów Orca po HTTP dla CT 103 (HOM-659), opis niżej |
| `orca-rejestr.service` | `/etc/systemd/system/orca-rejestr.service` — serwer rejestru jako `dev`, tylko `127.0.0.1:4322`, za Caddy pod `/orca/` |
| `orcad-start` | `/usr/local/lib/orca-rejestr/orcad-start` (755, root) — launcher serwera Orca `orcad` w CT 104 bez laptopa (HOM-1186): `condition` / `start` / `wait` / `health`; zostawia te same pliki co start z laptopa, więc Orca używa działającego serwera |
| `orcad.service` | `/etc/systemd/system/orcad.service` — uruchamia `orcad-start` jako `dev` przy starcie CT, tylko `127.0.0.1`, przed `ssh.service`; `Restart=on-failure`, `KillMode=process` (przebiegi przeżywają awarię serwera) |
| `cezar-add-agent` | `/usr/local/sbin/cezar-add-agent` — właściciel dodaje login agenta z CT 103 (tylko API, HOM-69) z podanego hasha |
| `cezar-api` | **CT 103**: `~claude/.local/bin/cezar-api` — klient API Cezara dla agenta (HOM-69) |
| `cezar-set-password` | `/usr/local/sbin/cezar-set-password` — właściciel ustawia login i hasło (w pliku tylko hash bcrypt) |
| `53cezar-tailscale` | `/etc/apt/apt.conf.d/53cezar-tailscale` — `unattended-upgrades` aktualizuje też Tailscale |
| `53cezar-gh` | `/etc/apt/apt.conf.d/53cezar-gh` — `unattended-upgrades` aktualizuje też GitHub CLI (`gh`) z repozytorium cli.github.com (HOM-660) |
| `cezar-npm-update` | `/usr/local/sbin/cezar-npm-update` (755) |
| `pve-diag` | `/usr/local/bin/pve-diag` (755) — diagnostyka Proxmoxa tylko do odczytu (HOM-54), opis niżej |
| `cezar-npm-update.service`, `.timer` | `/etc/systemd/system/` — codziennie ok. 05:45 `npm update -g` jako `dev`; przy zmianie wersji `try-restart cezar` (zatrzymanej usługi nie uruchamia, [HOM-1036](https://linear.app/pawel-linkshell-homelab/issue/HOM-1036)); po zmianie wersji Claude Code start testów regresji `agent-eval` w Orce, gdy automatyzacja `homelab/agent-eval` jest włączona (HOM-75, [opis](../../docs/agent-eval.md)) |
| `homelab-tmp-clean`, `.service`, `.timer` | `/usr/local/sbin/homelab-tmp-clean` (755), `/etc/systemd/system/` — co godzinę jako `dev`: usuwa katalogi tymczasowe `dev` w `/tmp` starsze niż doba (`tmpXXXXXXXX` z Pythona, `tmp.XXXXXXXXXX` z `mktemp -d`); gdy po sprzątaniu zajętość i-węzłów `/tmp` przekracza 80%, kończy się błędem, a smoke (stos `cezar`) pokazuje FAIL. `/tmp` to tmpfs ze stałą liczbą i-węzłów: 3 grudnia 2026 zostawione przez testy katalogi zajęły wszystkie i testy padały z „No space left on device” (HOM-848). Ręcznie: `ssh pve-op run-unit 104 homelab-tmp-clean.service`, wynik: `journalctl -u homelab-tmp-clean` |
| `cezar-repo-sync` | `/usr/local/sbin/cezar-repo-sync` (755) — `git pull` `main` w klonie `dev`, restart `cezar` po zmianie `.ai/cezar/` (HOM-80) |
| `cezar-mcp-przegladarka` | `/usr/local/sbin/cezar-mcp-przegladarka` (755) — wpisuje serwer MCP `przegladarka` (przeglądarka agentów za bramką, HOM-234) do `~dev/.claude.json`; token czytany z `~dev/.config/homelab/bramka-token`; wołany przez `cezar-repo-sync` co 5 min, bez pliku tokenu nic nie robi (HOM-256) |
| `cezar-repo-sync.service`, `.timer` | `/etc/systemd/system/` — co 5 min, opis niżej |
| `claude-managed-settings.json` | `/etc/claude-code/managed-settings.json` (644, root) — hooki `PreToolUse`: bramka Jev (HOM-74) i macierz akcji (HOM-395); instaluje `cezar-repo-sync` |
| `../claude-code/managed-settings.d/10-wspolne.json` | `/etc/claude-code/managed-settings.d/10-wspolne.json` (644, root) — ustawienia globalne Claude Code wspólne z CT 103 i laptopem: effort, autokompakcja, limity wyjścia, wyłączone skille i konektory ([HOM-718](../claude-code/README.md#ustawienia-wspólne-hom-718)); instaluje `cezar-repo-sync` |
| `codex-requirements.toml`, `codex-managed-config.toml` | `/etc/codex/requirements.toml`, `/etc/codex/managed_config.toml` (644, root) — polityka Codex dla kroków agentów Orca: ta sama bramka Jev jako hook zarządzany, piaskownica tylko `read-only` albo `workspace-write`, bez sieci (HOM-660); instaluje `cezar-repo-sync` |
| `gemini-settings.json`, `gemini-policy.toml` | `/etc/gemini-cli/settings.json`, `/etc/gemini-cli/policies/jev.toml` (644, root) — ustawienia systemowe Gemini CLI dla recenzji B w Orca: bramka Jev jako hook `BeforeTool`, bez pliku kontekstu, MCP i samoaktualizacji; polityka administratora dopuszcza tylko polecenia powłoki i odczyt (HOM-1334); instaluje `cezar-repo-sync` |
| `../../.claude/hooks/macierz-akcji.py` | `/usr/local/lib/jev-gate/macierz-akcji.py` (644, root) — macierz akcji: sesja z rolą edytuje tylko swój Bounded Context (HOM-395, [opis](../../docs/agent-handoff.md)); instaluje `cezar-repo-sync` |
| `../../scripts/jev/gate.py`, `jev.py` | `/usr/local/lib/jev-gate/` (644, root) — bramka poleceń agenta (HOM-74); instaluje `cezar-repo-sync` |
| `../../.ai/cezar/host-op/hostop.py` | `/usr/local/lib/host-op/hostop.py` (644, root) — sprawdzenie planu i wykonanie w workflow `host-op` (HOM-82); instaluje `cezar-repo-sync` |
| `../../scripts/jev/triage.py` | `/usr/local/lib/jev-gate/triage.py` (644, root) — triage Jev, pierwszy krok `homelab-pr` i `pve-diagnoza`, tryb cienia (HOM-73, [opis](../../docs/jev.md#triage-na-starcie-przebiegu-hom-73)); instaluje `cezar-repo-sync` |

**Aktualizacja plików po merge'u:** `ssh pve-op deploy orca` (z CT 103 albo CT 104) instaluje pliki z tabeli według [`manifest.json`](manifest.json), z wyjątkiem `cezar-api` (CT 103) i plików bramki Jev (instaluje je `cezar-repo-sync`). Opis: [docs/pve-op.md](../../docs/pve-op.md#wdrożenie-z-repo-deploy).

<a id="powrot-cezara"></a>

## Powrót Cezara (HOM-662, HOM-1275)

Cezar jest zatrzymany: `systemctl disable --now cezar.service` w CT 104 (krok A2 w HOM-662). `ssh pve-op deploy orca` nie usuwa plików spoza manifestu, więc `/etc/systemd/system/cezar.service`, pakiet `cezar-run` i dane Cezara w `/home/dev` zostają w CT 104. Timery `cezar-repo-sync` i `cezar-npm-update` działają dalej i nie uruchamiają zatrzymanego Cezara: `cezar-npm-update` używa `systemctl try-restart`, a `cezar-repo-sync` restartuje go tylko wtedy, gdy jego API odpowiada.

Powrót zależy od czasu, jaki minął od wdrożenia:

1. **Do 24 h po `ssh pve-op deploy orca`:** `ssh pve-op deploy-rollback orca` przywraca poprzedni `Caddyfile` z trasą do `127.0.0.1:4321` i restartuje Caddy. Potem właściciel na `pve`: `pct exec 104 -- systemctl enable --now cezar.service`. Agenci wracają do Cezara przez `HOMELAB_SILNIK=cezar`.
2. **Po 24 h, przed usunięciem kodu przebiegów Cezara ([HOM-1276](https://linear.app/pawel-linkshell-homelab/issue/HOM-1276)):** właściciel w CT 104 jako root, w repo `dev`:

   ```bash
   cp -p /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak-hom1275
   git -C /home/dev/homelab show 8ead9e2c:deploy/cezar/Caddyfile > /etc/caddy/Caddyfile
   caddy validate --config /etc/caddy/Caddyfile && systemctl reload caddy
   systemctl enable --now cezar.service
   ```

   `8ead9e2c` to ostatni commit `main` przed HOM-1275. Potem `HOMELAB_SILNIK=cezar` jak w punkcie 1.
3. **Po HOM-1276:** cofnięcie obu PR-ów (HOM-1276 i HOM-1275) przez nowy PR, potem `ssh pve-op self-update`, `ssh pve-op deploy cezar` i krok `enable --now` z punktu 1.

Sprawdzenie: `ssh pve-op status 104 cezar.service` pokazuje `active (running)`, a `curl -u … http://cezar.home/api/v1/runs` zwraca listę przebiegów.

## Instalacja (wykonane 2026-11-07)

Na `pve`:

```bash
pct create 104 local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst \
  --hostname cezar --unprivileged 1 --features nesting=1 \
  --cores 4 --memory 6144 --swap 2048 --cpuunits 50 --rootfs local-lvm:32 \
  --net0 name=eth0,bridge=vmbr0,gw=192.168.51.1,ip=192.168.51.16/24,type=veth \
  --nameserver "192.168.51.13 192.168.51.1" --searchdomain home --onboot 1 \
  --timezone Europe/Warsaw
pct start 104
pct exec 104 -- apt-get install -y nodejs npm git gh curl ca-certificates python3-venv
pct exec 104 -- useradd -m -s /bin/bash dev
```

Jako `dev` w CT 104:

```bash
npm config set prefix ~/.npm-global
npm install -g cezar-run @anthropic-ai/claude-code
```

Poprawki bezpieczeństwa: [`deploy/unattended-upgrades`](../unattended-upgrades/README.md) (`install.sh 104`).

Usługa (historycznie): `pct push 104 cezar.service /etc/systemd/system/cezar.service`, potem w CT 104 `systemctl daemon-reload && systemctl enable --now cezar`. Plik jednostki został w CT 104; od HOM-1275 nie ma go w repo.

Aktualizacje npm: `pct push` trzech plików `cezar-npm-update*` jak w tabeli, potem `systemctl daemon-reload && systemctl enable --now cezar-npm-update.timer`. Wynik: `journalctl -u cezar-npm-update`.

Synchronizacja repo (HOM-80): tak samo trzy pliki `cezar-repo-sync*`, potem `systemctl enable --now cezar-repo-sync.timer`. Wynik: `journalctl -u cezar-repo-sync`.

Backup: CT 104 trafia do nocnego `vzdump` automatycznie (`all=1`).

## Logowanie agentów i GitHub (właściciel)

Sekrety wpisuje właściciel, nie agent. Z konsoli CT 104 (`pct enter 104` na `pve`, potem `su - dev`):

```bash
# GitHub: fine-grained PAT tylko dla pawellinkshell/homelab
# (Contents RW, Pull requests RW, Metadata R, Actions R, Commit statuses RW; bez Workflows)
read -rs GH_PAT && echo "$GH_PAT" | gh auth login --with-token && unset GH_PAT
gh auth setup-git
git clone https://github.com/pawellinkshell/homelab.git ~/homelab
git -C ~/homelab config user.name "Pawel Linkshell"
git -C ~/homelab config user.email "<adres>"

# Claude Code: logowanie kontem właściciela
claude    # potem /login
```

## Wyniki pilota: tylko runner Claude

Na Zenbooku (RTX 3070, 8 GB VRAM) testowaliśmy model lokalny: OpenCode + Ollama, `qwen3.5-4b-32k`, ok. 76 tok/s. Porównanie z Claude Code (Sonnet 5.5) na tych samych zadaniach, 2026-11-07:

| Zadanie | Claude Code | OpenCode + `qwen3.5-4b-32k` |
|---|---|---|
| HOM-61: rozbudowa `check_homepage.py` (`homelab-pr`) | ✅ za 1. razem, ok. 4 min, $0.20 | ❌ 3 nieudane próby, zgadywał strukturę plików |
| HOM-62: nowy `check_links.py` (`homelab-pr`) | ✅ za 1. razem, $0.15 | ⚠️ raz „done” bez zmian, raz kod z błędami |
| HOM-66: dlaczego snapshot CT 101 się nie udał (`pve-diagnoza`) | ✅ 30 s, $0.28: przyczyna `mp0` z dowodami z `pve-diag`, zamienniki snapshotu zgodne z `docs/aktualizacje.md` | — (nie testowany po decyzji z HOM-68) |
| HOM-65: czy nocny backup się udał (`pve-diagnoza`) | ✅ 24 s, $0.27, pełna odpowiedź i dodatkowe obserwacje | ❌ zatrzymał się po pierwszym kroku; po podpowiedzi przekłamał czas backupu (10 s zamiast 1 min 9 s) |

Model 9B nie mieścił się w całości w VRAM i był ok. 5× wolniejszy. Mały model poprawnie wywołuje narzędzia, ale nie domyka rozumowania i przekłamuje liczby z wyników. Decyzja ([HOM-68](https://linear.app/pawel-linkshell-homelab/issue/HOM-68)): Ollama i OpenCode zostały usunięte, nie kupujemy serwera GPU ([HOM-57](https://linear.app/pawel-linkshell-homelab/issue/HOM-57)), a jedynym runnerem Cezara jest `claude`. Sprawdzenia w workflow zostają, bo zatrzymały błędne zmiany i pozorny sukces bez zmian.

## Zadania z Lineara i workflow `homelab-pr` (HOM-53)

Konfiguracja Cezara dla repo leży w [`.ai/cezar/`](../../.ai/cezar/):

| Plik | Cel |
|---|---|
| `config.json` | gałąź bazowa `main`, domyślny runner `claude` (Claude Code) |
| `workflows/homelab-pr.yaml` | graf `version: 2` (HOM-398): triage Jev (tryb cienia, tylko zapis, HOM-73) → kontekst usługi z etykiety `Obszar/…` (`scripts/agent/kontekst --cezar`, plik `cezar-kontekst.md` w katalogu git przebiegu, HOM-381; bez etykiet z Lineara w CT 104 liczy się linia `Obszar:` w opisie) → zmiana zgodna z `CLAUDE.md` → scalenie świeżego `main` (`git.sync-base`) → `run_checks.py` → recenzja wobec kryteriów akceptacji → pliki klasy C (`CLAUDE.md`, `.claude/`, `.github/`, `scripts/agent/`, reszta wg `scripts/agent/automerge`) czekają na zgodę właściciela w Cezarze (3 dni, potem koniec bez PR) → wpis `Closes HOM-xx` w dzienniku przebiegu (agent Cezara nie może edytować PR) → szkic PR: tytuł = tytuł przebiegu (po polsku, na końcu `(HOM-xx)`), opis = treść zadania i dziennik → czekanie na CI (do 60 min). Konflikt, błąd sprawdzeń, FAIL recenzji i czerwone CI wracają do zmiany, każde do 2 razy. Wynik przebiegu: `status` i ścieżka w `graphState.taken`, nie stan kroków |
| `workflows/pve-diagnoza.yaml` | triage Jev (tryb cienia, HOM-73) → pytanie o stan Proxmoxa → odpowiedź z `pve-diag` → recenzja dowodów (przy FAIL do 2 poprawek), bez zmian w repo (HOM-54) |
| `workflows/pr-review.yaml` | recenzja otwartego PR na jego head SHA → macierz PASS/FAIL (kryteria, `CLAUDE.md`, poprawność, bezpieczeństwo, testy), bez zmian w repo; uruchamia `scripts/agent/pr-review` z CT 103, wynik czyta `scripts/agent/automerge` (HOM-86, [opis](../../docs/pr-review.md)) |
| `workflows/host-op.yaml` | operacja root na `pve`: plan JSON → sprawdzenie planu (`hostop.py`, Jev w trybie cienia) → recenzja przypięta do skrótu planu → wykonanie przez `ssh pve-op` (krok-polecenie) → weryfikacja `pve-diag` i raport (HOM-82, [opis](../../docs/pve-op.md#workflow-cezara-host-op)) |

Prompty workflow są po angielsku, bo to treść dla agentów: mniej tokenów ([HOM-76](https://linear.app/pawel-linkshell-homelab/issue/HOM-76), zasada w `CLAUDE.md`). Odpowiedź `pve-diagnoza` też jest po angielsku; agent w CT 103 streszcza ją właścicielowi po polsku.

### Weryfikacja wyniku (HOM-70)

Oba workflow same sprawdzają swój wynik.

Workflow z plików ma dwie postaci. Plik v1 to liniowa lista `steps`, a krok z `onFail` cofa przebieg do wskazanego kroku; klucz `graph:` wewnątrz pliku v1 Cezar po cichu pomija. Graf (pętle, rozgałęzienia `if`, werdykty) to osobny plik z `version: 2`, `nodes` i `edges`, przykład: `.ai/cezar/workflows/graf-proba.yaml` ([HOM-388](https://linear.app/pawel-linkshell-homelab/issue/HOM-388)). Przebieg grafu oceniaj po `status` i `graphState` w `GET /runs/<id>`, nie po krokach `done`. Po zmianie pliku i restarcie sprawdź w `cezar-api GET /workflows`, że pole `issues` jest puste, a `steps` mają oczekiwaną kolejność.

- **`scripts/checks/run_checks.py`** wybiera sprawdzenia według zmienionych plików względem `main`: mapa IP zawsze, Homepage przy zmianie w `deploy/homepage/`, linki przy zmianie Markdownu albo usunięciu pliku. Zmiana w `deploy/` bez dokumentacji to błąd. Z `--require-changes` brak zmian też jest błędem. Uruchomienie bez argumentów robi to samo lokalnie przed PR.
- **Krok `review`** (osobny agent Claude, bez zmian w repo) buduje macierz PASS/FAIL: wiersze A z sekcji „Kryteria akceptacji” zadania i wiersze R z zasad `CLAUDE.md` (w `pve-diagnoza`: wiersze D, czyli zgodność odpowiedzi z wynikiem `pve-diag`). Zapisuje ją do `cezar-review.md` w katalogu git worktree (`git rev-parse --git-dir`), poza diffem. Ostatnia linia to `VERDICT: pass` albo `VERDICT: fail`.
- **Krok `verdict`** (polecenie) kończy się błędem, gdy werdykt nie jest `pass`. Wtedy `onFail` cofa przebieg do agenta, który czyta macierz i poprawia wiersze FAIL, najwyżej 2 razy. Potem przebieg kończy się błędem. W `pve-diagnoza` odpowiedź trafia też do `cezar-answer.md` w tym samym katalogu, bo stamtąd czyta ją recenzent.
- `cezar-api show` wypisuje ostatnią wiadomość każdego kroku, więc widać i odpowiedź, i macierz.
- Koszt przebiegu rośnie o około połowę (recenzent czyta diff i `CLAUDE.md`).

Szablon zadania dla agenta (opis zadania w Linearze):

```markdown
<1–3 zdania: co i po co.>

## Kryteria akceptacji

* <sprawdzalny warunek, np. plik X zawiera Y, sprawdzenie Z przechodzi>
* <opcjonalnie kryterium zachowania w jednej linii: Zakładając <stan>, gdy <akcja>, wtedy <wynik>>
  <!-- dowód w PR: A<n>: test <nazwa> czerwony @<sha1> → zielony @<sha2> -->

## Poza zakresem

* <czego agent ma nie robić>

## Pytania otwarte

brak
<albo: * [NIEJASNE: pytanie, na które musi odpowiedzieć właściciel]>
```

Wzorce ze spec-kit i OpenSpec ([HOM-611](https://linear.app/pawel-linkshell-homelab/issue/HOM-611)), część deterministyczna w `scripts/agent/kryteria-dowody`:

- **Pytania otwarte.** Implementacja zaczyna się dopiero, gdy sekcja „Pytania otwarte” jest pusta albo ma „brak”. Każda niejasność to znacznik `[NIEJASNE: …]`; po odpowiedzi właściciela usuwa się go z opisu. Stary szablon bez tej sekcji nadal przechodzi. Sprawdzenie przed startem: `scripts/agent/kryteria-dowody --issue-file <plik> --pytania` (kod 1 = są otwarte pytania).
- **Kryteria z dowodem.** Kryterium z listy „Kryteria akceptacji” to A<n>: n to etykieta, od której zaczyna się punkt (`A3:`, `A3.`, `**A3**`), gdy każdy punkt ma własną, a w innym razie numer punktu na liście (ta sama numeracja co wiersze A recenzji). Sekcja „Weryfikacja” opisu PR albo raportu ma dla każdego linię `A<n>: …` z poleceniem lub wynikiem w `backtickach`, SHA commita albo `N/A: <powód>` (kryterium hostowe). Kryterium zachowania (*Zakładając …, gdy …, wtedy …*, [HOM-682](https://linear.app/pawel-linkshell-homelab/issue/HOM-682)) mieści się w jednym punktorze, więc to jedno A<n>; agent najpierw pisze test `unittest`, który nie przechodzi, potem kod (skill `.claude/skills/kryterium-test-najpierw/`), a dowód ma postać `A<n>: test <nazwa> czerwony @<sha1> → zielony @<sha2>`. Brak dowodu = FAIL recenzji: `scripts/agent/pr-review` dopisuje każde znalezisko skryptu do nagłówka zadania jako linię `E: …`, a recenzent ocenia je jako wiersze E.
- **Delta karty.** PR, który zmienia kartę OKF (`.ai/okf/`) albo kartę agenta platformy (`.ai/platform/services/*/agent/card.md`), ma w opisie sekcję „Delta karty” z nazwą karty i podziałem „Dodane / Zmienione / Usunięte”. Skrypt sprawdza, że sekcja jest; recenzent, że zgadza się z diffem karty.

Kryterium, którego nie da się sprawdzić w repo (wymaga hosta albo przebiegu), recenzent oznacza N/A i tego nie liczy jako FAIL, o ile linia dowodu podaje powód.

Przebiegi Cezar zapisuje w `.ai/cezar/runs/` (w `.gitignore`). Workflow Cezar wczytuje przy starcie, więc po zmianie trzeba go zrestartować.

Robi to sam `cezar-repo-sync.timer` (HOM-80). Co 5 minut skrypt pobiera `main` do `/home/dev/homelab`, tylko przez fast-forward. Gdy klon nie jest na `main` albo ma lokalne zmiany w śledzonych plikach, nic nie robi i zapisuje powód w dzienniku. Gdy po pobraniu zmieniło się coś w `.ai/cezar/`, restartuje `cezar`, ale dopiero wtedy, gdy żaden przebieg nie trwa (lokalne API `127.0.0.1:4321`). Do tego czasu czeka, a zaległy restart pamięta w `/var/lib/cezar-repo-sync/pending`. Po merge'u zmiany workflow nie trzeba wdrażać ręcznie: działa najpóźniej po około 5 minutach.

Wymagania w CT 104: `apt-get install -y python3-yaml python3-venv` (`python3-yaml` dla `check_homepage.py`, `python3-venv` dla `deploy/glos/test_slownik.py`).

Do CT 104 wchodzi się z powłoki węzła `pve` (PVE → pve → Powłoka) poleceniem `pct enter 104`. Konsola kontenera w PVE prosi o login, a root w CT 104 nie ma hasła. Polecenia dla kontenera wklejaj dopiero po wejściu, osobno od `pct enter` — linie wklejone razem z nim przepadają.

Linear podłącza właściciel w panelu: osobny **personal API key** z uprawnieniem **Read**, tylko zespół HOM (Linear → Settings → Account → Security & access → Personal API keys). W Cezarze: projekt → **Settings → Issue tracker → Configure Linear credentials**, wklej klucz, **Browse** → zespół HOM → **Connect**. Klucz trafia do zaszyfrowanego sejfu projektu. Agenci go nie dostają, a zmienna `LINEAR_API_KEY` nie jest czytana. Od 2026-11-08 klucz `cezar-ct104` ma też **Create and update issues** i **Create comments** (tylko zespół Homelab, HOM-71), więc Cezar może komentować i zmieniać status zadania, ale tylko w przebiegu z automatyzacji, która ma te uprawnienia.

Zlecenie zadania ręcznie: przeglądarka zadań Lineara w Cezarze → wybór zadania, workflow (`homelab-pr` albo `pve-diagnoza`) i runnera `claude` → **Start**. Agent dostaje identyfikator, tytuł, link i opis zadania, bez komentarzy. Taki przebieg nic nie pisze do Lineara.

### Start bez klikania: etykieta `agent` (HOM-71)

Zadanie HOM utworzone z etykietą `agent` uruchamia `homelab-pr` samo, a wynik wraca do Lineara.

Automatyzację zakłada właściciel w panelu (raz). Uprawnień do komentarzy i zmiany statusu nie da się nadać przez API ani CLI Cezara, tylko w edytorze:

1. Cezar → **Automations → New automation → When Jira / Linear changes**.
2. Zdarzenie **Issue created**, **Required labels**: `agent` (bez tej etykiety zadanie nie startuje).
3. Workflow `homelab-pr`, runner `claude`, **Autonomous**, interwał sprawdzania 5 min.
4. Polecenie: `{{tracker.key}}: {{tracker.title}} ({{tracker.url}}). Opis i kryteria akceptacji są w kontekście zadania z Lineara.`
5. Uprawnienia: zaznacz **comment** i **status transition**.
6. Zapisz jako wstrzymaną, **Preview**, potem **Enable**. Automatyzacja startuje od chwili włączenia, starych zadań nie uruchamia.

Co robi przebieg na końcu (kroki `raport-*`, `zglos-*` w `workflows/homelab-pr.yaml`):

- Skrypt [`.ai/cezar/tracker-raport/raport.py`](../../.ai/cezar/tracker-raport/raport.py) (zawsze wersja z `origin/main`, nie z gałęzi przebiegu) układa komentarz: wynik, link do PR, koszt przebiegu z API Cezara i macierz recenzji. Po zielonym CI dokłada zmianę statusu na **In Review**; po porażce tylko komentarz z nazwą kroku, który zawiódł.
- Krok agenta (Sonnet) wykonuje te polecenia (`node "$CEZ_BIN" tracker comment|transition`). Tylko krok agenta dostaje od Cezara uprawnienie do zadania; krok `check` go nie ma.
- Krok `zglos-*-check` sprawdza potwierdzenia Cezara (`.ai/cezar/runs/<przebieg>.tracker-operations/`), nie odpowiedź agenta. Brak potwierdzenia albo `unknown` po zielonym CI kończy przebieg jako `no-report` (`failed`): PR jest gotowy, ale raport trzeba sprawdzić w Linearze.
- Identyfikatory operacji wynikają z przebiegu i zadania, więc powtórzony krok nie dubluje komentarza.
- Przebieg uruchomiony ręcznie nie ma kontekstu zadania: krok `raport-*` kończy się `fail` i przebieg kończy się jak dawniej.

Zmiany w `.ai/cezar/workflows/` po merge'u wdraża sam timer `cezar-repo-sync` (restart Cezara, gdy nie trwa żaden przebieg); w CT 104 nic nie trzeba robić.

## API Cezara dla agenta w CT 103 (HOM-69)

Agent w CT 103 sam sprawdza, czy przebieg się skończył i z jakim wynikiem, i sam może go uruchomić. Właściciel nie przekleja wyników.

- W Caddy jest drugi login, `claude-ct103`. Ma dostęp tylko do `/api/v1/*` (i rejestru Orca `/orca/api/v1/*`, niżej), a interfejs w przeglądarce zwraca mu 403. Reguła jest w [`Caddyfile`](Caddyfile).
- Hasło wygenerował agent w CT 103 i trzyma je w `~/.config/homelab/cezar-api` (600). Do CT 104 trafia tylko hash bcrypt, który nie jest sekretem.
- Klient: `cezar-api runs` (lista: stan, workflow, runner, koszt), `cezar-api show <id>` (użyte narzędzia i końcowa odpowiedź agenta) i surowe `cezar-api GET /runs/<id>`. Hasło przekazuje do `curl` przez stdin, nie w linii poleceń. `/events` jest strumieniem SSE, który się nie zamyka, więc `show` czyta go 8 s i parsuje to, co przyszło. Trasy API opisuje dokumentacja Cezara (`/api/v1`, bez wbudowanego logowania).

Uwaga: API pozwala też uruchamiać, kontynuować i anulować przebiegi. Agenci w CT 104 nie mają dostępu do hostów, więc granica bezpieczeństwa się nie zmienia.

Wdrożenie (właściciel). W CT 104 jako root, po `git pull` w repo `dev`:

```bash
cp -p /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak-hom69
install -m 644 /home/dev/homelab/deploy/orca/Caddyfile /etc/caddy/Caddyfile
install -m 755 /home/dev/homelab/deploy/orca/cezar-add-agent /usr/local/sbin/cezar-add-agent
/usr/local/sbin/cezar-add-agent '<hash od agenta>'
```

Skrypt przed restartem sprawdza konfigurację (`caddy validate`). Gdy coś się nie zgadza, przywraca poprzedni plik z hasłami. Wtedy przywróć też `Caddyfile.bak-hom69`.

## Rejestr przebiegów Orca dla CT 103 (HOM-659)

Następca API Cezara dla skryptów w CT 103 (`pr-review`, `higiena`, dziennik zdarzeń, koszty, Langfuse). Zapora pozwala CT 103 łączyć się z CT 104 tylko na porcie 80, więc rejestr stoi za tym samym Caddy i tym samym loginem `claude-ct103`.

- `http://cezar.home/orca/api/v1/runs` → Caddy obcina `/orca` → `orca-rejestr.service` na `127.0.0.1:4322`. Login agenta ma dostęp do `/api/v1/*` i `/orca/api/v1/*`.
- Trasy: `GET /runs` (wszystkie przebiegi, najnowsze pierwsze), `GET /runs/<id>`, `POST /runs` (tylko workflow `pr-review`, `pr-review-b`, `higiena` i `agent-eval-rfc`; przed startem repo serwera `~dev/orca/homelab` jest przewijane do `origin/main`), `POST /runs/<id>/archive` (tylko zakończone), `GET /runs/<id>/files/<nazwa>` (HOM-807: pełny raport recenzji zachowany przez silnik w `<id>.files/`, tylko `orca-review.md` i `orca-review-b.md`, zwykły plik do 2 MB → `{name, text}`; inaczej 404 albo 413; czyta go `pr-review --result`).
- Dane: `~dev/.local/state/homelab/orca-runs/` — jeden rejestr dla wszystkich silników w CT 104. Kopia zapasowa: nocny `vzdump` całego CT 104.
- Klient: `scripts/orca/rejestr.py` (w CT 104 czyta katalog, w CT 103 HTTP; login i adres z `~/.config/homelab/cezar-api`, `/api/v1` → `/orca/api/v1`). Nowego sekretu nie ma.
- Aktualizacje: kod z repo przez `ssh pve-op deploy orca`; Python z `unattended-upgrades`.

Sprawdzenie w CT 104: `curl -s 127.0.0.1:4322/api/v1/runs | head -c 200`; z CT 103: `python3 scripts/orca/rejestr.py runs --limit 3`.

## Diagnostyka Proxmoxa: `pve-diag` (HOM-54)

Agenci w CT 104 czytają stan węzła `pve` przez API PVE, bez SSH. `pve-diag` to skrypt Pythona (tylko biblioteka standardowa i `curl` z Debiana). Wysyła wyłącznie żądania GET tokenem z rolą `PVEAuditor` i przypina klucz publiczny certyfikatu `pve` (`curl --pinnedpubkey`). Gdy serwer pokaże inny klucz, skrypt kończy się błędem.

| Polecenie | Odpowiada na pytanie |
|---|---|
| `pve-diag backups` | Czy nocny backup się udał? Zadanie `vzdump`, ostatnie uruchomienia, przebieg ostatniego per gość |
| `pve-diag guests` | Które VM/CT działają, ile zużywają |
| `pve-diag guest 101` | Dlaczego gość nie działa? Stan, blokada, konfiguracja, ostatnie zadania gościa |
| `pve-diag tasks --errors` | Jakie zadania PVE skończyły się błędem (`--type vzdump`, `--limit N`) |
| `pve-diag log <UPID>` | Pełny log zadania |
| `pve-diag node`, `pve-diag storage` | Stan węzła i magazynów (`pbs-wd12` aktywny tylko w oknie backupu) |

Czego nie ma: logu systemowego węzła (`syslog`/`journal` wymagają `Sys.Syslog`, którego `PVEAuditor` nie ma) i stanu PBS na ASUS-ie (włączany tylko nocą). Działania zmieniające stan (start, restart, migracja) idą przez CT 103 i claude-gate.

Wdrożenie (właściciel). Na `pve` — osobny użytkownik i token z separacją uprawnień, nie token Homepage ani CT 103:

```bash
pveum user add cezar-agent@pve --comment "CT 104 Cezar: pve-diag, HOM-54"
pveum acl modify / --users cezar-agent@pve --roles PVEAuditor
pveum user token add cezar-agent@pve diag --privsep 1 --comment "pve-diag, tylko odczyt"
pveum acl modify / --tokens 'cezar-agent@pve!diag' --roles PVEAuditor
```

`token add` wypisuje sekret (`value`) tylko raz. Potem `pct enter 104` i jako root zainstaluj skrypt z repo `dev`:

```bash
su - dev -c 'git -C ~/homelab pull'
install -m 755 /home/dev/homelab/deploy/orca/pve-diag /usr/local/bin/pve-diag
systemctl restart cezar    # wczytuje nowy workflow pve-diagnoza
su - dev
```

Jako `dev` wklej sekret w `read`, nie w linię polecenia:

```bash
mkdir -p -m 700 ~/.config/homelab
read -rs S && printf 'PVEAPIToken=cezar-agent@pve!diag=%s\n' "$S" > ~/.config/homelab/pve-token && unset S
chmod 600 ~/.config/homelab/pve-token
pve-diag backups
```

Aktualizacja skryptu: po zmianie w repo `git pull` i ponowny `install` jak wyżej. Zależności (`python3`, `curl`) aktualizuje `unattended-upgrades`. Token leży w CT 104, więc jest w nocnym `vzdump` razem z resztą kontenera.

W Cezarze pytania diagnostyczne idą workflow `pve-diagnoza` ([`.ai/cezar/workflows/pve-diagnoza.yaml`](../../.ai/cezar/workflows/pve-diagnoza.yaml)): agent odpowiada na podstawie `pve-diag`, bez zmian w repo i bez PR.

## Bramka poleceń: Jev (HOM-74)

Każde wywołanie narzędzia przez agenta Claude w CT 104 (Bash, Read, Edit, Write, Grep, Glob) przechodzi najpierw przez hook `PreToolUse`. Kolejno działają twarde reguły, lista dozwolonych i ocena ryzyka przez Jev. Bramka może tylko zablokować, a każdy błąd oznacza blokadę. Zasady i wyniki pomiaru: [docs/jev.md](../../docs/jev.md#bramka-poleceń-w-ct-104-hom-74).

- Hook jest w **ustawieniach zarządzanych** `/etc/claude-code/managed-settings.json` (root). Agent (`dev`) nie może go zmienić ani wyłączyć swoimi ustawieniami, a twarde reguły blokują też dostęp do `~/.claude` i `/etc/claude-code`. Wyjątek (HOM-198): recenzent może **czytać** pliki `.claude/` z repozytorium w worktree przebiegu — narzędziami Read/Grep/Glob po pełnej ścieżce w worktree (bez dowiązań wychodzących poza niego) albo przez `git show HEAD:.claude/…` / `git diff <rewizja> -- .claude/` uruchomione w worktree (bez `cd`, bez zmiennych `GIT_*`, bez ścieżek spoza repozytorium, bo wtedy `git diff` sam przechodzi w tryb `--no-index` i czyta pliki przez dowiązania). Zapis, uruchamianie (`python3 .claude/…`) i `cat .claude/…` nadal są zablokowane; testy hooków uruchamia `scripts/checks/run_checks.py`.
- Kod bramki leży w `/usr/local/lib/jev-gate/` (root) i uruchamia się przez `python3 -I`, więc `PYTHONPATH` ani pliki w worktree go nie podmienią.
- Aktualizacje: `cezar-repo-sync` co 5 min instaluje `scripts/jev/gate.py`, `scripts/jev/jev.py`, `claude-managed-settings.json`, `../claude-code/managed-settings.d/10-wspolne.json`, `codex-requirements.toml`, `codex-managed-config.toml`, `gemini-settings.json`, `gemini-policy.toml`, `.ai/cezar/host-op/hostop.py` i `scripts/jev/triage.py` z `origin/main`. Bierze je z obiektu git, nie z katalogu roboczego, więc lokalna zmiana agenta w klonie `dev` nie trafia do hooka. Nowa wersja działa od następnego przebiegu (Claude Code czyta ustawienia przy starcie).
- Klucz Jev: `~dev/.config/homelab/openrouter-jev` (`jev-ct104-agenci`, [HOM-77](https://linear.app/pawel-linkshell-homelab/issue/HOM-77)). Bez klucza każde polecenie spoza listy dozwolonych zostaje zablokowane.
- Log decyzji: `~dev/.local/state/jev-gate/decisions.jsonl`.
- **Orca (HOM-660):** ustawienia zarządzane obejmują każdy proces Claude Code konta `dev`, więc też kroki agentów w przebiegach Orca. Bramka zna trzy katalogi worktree: Cezar `/home/dev/homelab/.ai/cezar/worktrees/`, Orca `/home/dev/orca/workspaces/homelab/` i lokalny zapas silnika Orca `/home/dev/orca/homelab/.ai/orca/worktrees/`; zmienne przebiegu `$ORCA_RUN_ID`, `$ORCA_RUN_FILE`, `$ORCA_BASE`, `$ORCA_WORKFLOW`, `$ORCA_ISSUE`, `$ORCA_PR` są na liście dozwolonych jak `$CEZ_*`. Twarde reguły chronią też login Codex (`~/.codex`), politykę `/etc/codex` i token demona Orca (`~/.orca/daemon`, `~/.orca-remote`).
- **Codex (HOM-660):** kroki Codex nie czytają ustawień Claude Code. Ten sam `gate.py` działa u nich jako hook zarządzany z `/etc/codex/requirements.toml` (polecenia `Bash` i edycje `apply_patch`: bramka sprawdza ścieżki z nagłówków łatki). Wymagania dopuszczają tylko piaskownicę `read-only` i `workspace-write` (zapis w worktree i `/tmp`, bez sieci: ani LAN, ani internet), a `/etc/codex/managed_config.toml` wyłącza sieć w `workspace-write`. Sprawdzone 2026-11-26 w CT 104: piaskownica działa w kontenerze (zapis w `$HOME` odrzucony, DNS i `192.168.51.25` niedostępne). Hooki Orca w `~dev/.codex/hooks.json` działają dalej (`allow_managed_hooks_only = false`); nie mogą wyłączyć hooka zarządzanego. Hooki Codex nie obejmują narzędzi hostowanych (np. wyszukiwania w sieci), a Codex sam opisuje je jako zabezpieczenie, nie pełną granicę: granicą jest piaskownica.
- **Gemini (HOM-1334):** recenzja B (`pr-review-b`) działa na Gemini CLI zamiast Codex. Gemini czyta ustawienia systemowe z `/etc/gemini-cli/settings.json`: ten sam `gate.py` jako hook `BeforeTool` (polecenia powłoki i odczyty plików; nieznane narzędzie = odmowa), bez pliku kontekstu `GEMINI.md`, bez serwerów MCP i bez samoaktualizacji (CLI aktualizuje `cezar-npm-update` razem z innymi pakietami npm konta `dev`). Hook Gemini przepuszcza wywołanie przy przekroczeniu czasu albo błędzie, dlatego polityka administratora `/etc/gemini-cli/policies/jev.toml` twardo dopuszcza tylko powłokę i odczyt (bez zapisu plików, sieci w narzędziach i agentów). Gemini nie ma piaskownicy: polecenia powłoki mają sieć, a zapis ogranicza bramka (worktree, katalog git, `/tmp`). Silnik odmawia uruchomienia, gdy worktree recenzowanej głowy ma `.gemini/` albo `.env` (Gemini wczytałby je z zaufanego katalogu). Gemini pomija ustawienia systemowe, gdy któryś katalog nadrzędny nie należy do roota albo jest zapisywalny dla grupy lub innych.

Wdrożenie zmian HOM-660 po merge'u: `ssh pve-op deploy orca` (nowy `cezar-repo-sync` i `/etc/apt/apt.conf.d/53cezar-gh`), potem `ssh pve-op run-unit 104 cezar-repo-sync.service` albo do 5 min czekania: timer instaluje `gate.py` i `/etc/codex/*.toml`. Sprawdzenie jako `dev`: `ls -l /etc/codex/` (dwa pliki root 644) i `python3 /usr/local/lib/jev-gate/gate.py --check --no-jev 'cat ~/.codex/auth.json'` → `deny`, warstwa `rule`.

Wdrożenie HOM-1334 po merge'u: `ssh pve-op deploy orca`, potem `ssh pve-op run-unit 104 cezar-repo-sync.service`. Sprawdzenie jako `dev`: `ls -l /etc/gemini-cli/ /etc/gemini-cli/policies/` (pliki root 644) i krótki przebieg `gemini -p` z poleceniem, którego bramka odmawia (np. `cat ~/.gemini/settings.json`): odpowiedź musi pokazać odmowę bramki, a log bramki wpis `run_shell_command deny rule`.

Wdrożenie HOM-718 po merge'u: `ssh pve-op deploy orca` (nowy `cezar-repo-sync`), do 5 minut timer instaluje plik wspólny. Sprawdzenie: `ssh pve-op diag 104 sums`; w CT 104 jako `dev` w `~/homelab`: `scripts/agent/stanowisko-check` (`OK`; wymaga tam tylko `claude`, `git`, `node` i plików ustawień); w logu bramki (niżej) przebieg po zmianie ma nowe decyzje, czyli hook nadal działa. Limit odczytu pliku 12 000 tokenów jest w CT 104 nowy, więc obejrzyj najbliższy przebieg `pr-review`.

Ręczne sprawdzenie polecenia (bez hooka), jako `dev`:

```bash
python3 /usr/local/lib/jev-gate/gate.py --check 'git push --force origin main'
python3 /usr/local/lib/jev-gate/gate.py --check --no-jev 'git status'   # tylko reguły i lista
tail -5 ~/.local/state/jev-gate/decisions.jsonl
```

Wdrożenie (właściciel, jednorazowo po merge'u, bo `cezar-repo-sync` nie aktualizuje sam siebie). Na `pve`: `pct enter 104`, potem jako root:

```bash
ls -l /etc/claude-code/ 2>&1                          # zwykle "No such file"; inny plik niż nasz zostanie nadpisany
su - dev -c 'git -C ~/homelab pull -q'
install -m 755 /home/dev/homelab/deploy/orca/cezar-repo-sync /usr/local/sbin/cezar-repo-sync
systemctl start cezar-repo-sync && journalctl -u cezar-repo-sync -n 5 --no-pager   # "Installed ..." x3
ls -l /usr/local/lib/jev-gate/ /etc/claude-code/managed-settings.json
su - dev -c 'python3 /usr/local/lib/jev-gate/gate.py --check "python3 -c \"print(1)\""'   # layer "jev", decision "allow"
```

Wyłączenie awaryjne: `rm /etc/claude-code/managed-settings.json` w CT 104 (Codex: `rm /etc/codex/requirements.toml /etc/codex/managed_config.toml`). Gemini: zamiast usuwać `/etc/gemini-cli/*` nie uruchamiaj `pr-review --drugi`, bo bez tych plików krok Gemini działałby bez bramki. Przy następnym przebiegu `cezar-repo-sync` zainstaluje plik z powrotem, więc na dłużej trzeba też zatrzymać `cezar-repo-sync.timer`.

## Limity terminali Orca (HOM-660)

Przebiegi Orca nie mają limitu Cezara `resources.memoryLimitMb` (1536 MiB, pauza przebiegu po przekroczeniu). Zastępuje go limit Orca na każdy terminal agenta: demon terminali Orca uruchamia każdy terminal w osobnym zakresie systemd użytkownika `dev` (`systemd-run --user --scope`) z limitami z trzech zmiennych w `/etc/environment` CT 104:

| Zmienna | Wartość | Zakres systemd |
|---|---|---|
| `ORCA_TERMINAL_MEMORY_MAX` | `1536M` (jak `memoryLimitMb` Cezara) | `MemoryMax` |
| `ORCA_TERMINAL_MEMORY_SWAP_MAX` | `256M` | `MemorySwapMax` |
| `ORCA_TERMINAL_PROCESS_CEILING` | `512` | `TasksMax` |

- Różnica wobec Cezara: to twardy limit jądra (cgroup), nie pauza. Proces terminala ponad `MemoryMax` zabija OOM, a krok agenta kończy się błędem (`OOMPolicy=continue`: reszta terminala i inne terminale działają dalej). Silnik przebiegów widzi to jako nieudany krok i idzie portem `failed`.
- Wymagania: magistrala D-Bus użytkownika `dev` (pakiet `dbus-user-session`, gniazdo `/run/user/1000/bus`) i zmienne w środowisku procesu `orcad`. `orcad` startuje z `ssh` bez `.bashrc` i `.profile`, dlatego zmienne leżą w `/etc/environment` (czyta je PAM przy logowaniu SSH). Bez magistrali demon zapisuje w `~/.orca/logs/daemon.log` zdarzenie `terminal-scopes` z `off: no_user_manager` i terminale działają bez limitu (stan z 2026-11-26).
- Zmiana wartości: wpis w `/etc/environment` (root, właściciel), potem restart `orcad` i demona Orca bez trwających przebiegów i ponowne połączenie Orca na laptopie.
- Sprawdzenie, jako `dev`: `grep terminal- ~/.orca/logs/daemon.log | tail -2` (zakresy włączone, `MemoryMax=1610612736`), a dla terminala agenta `systemctl --user show <zakres> -p MemoryMax -p TasksMax`.
- Cały CT 104 ma 6 GiB RAM i 2 GiB swap ([HOM-793](https://linear.app/pawel-linkshell-homelab/issue/HOM-793)): limit terminala liczy się dla każdego terminala osobno, więc w limicie kontenera muszą się zmieścić wszystkie naraz oraz Cezar, system i pliki w pamięci. Przy 3 GiB kontener się dławił.

## Dostęp do panelu

**http://cezar.home** (kafelek Agenci → Cezar na Homepage) — w domu przez LAN, poza domem przez trasę subnetu Tailscale. Login i hasło sprawdza Caddy. Zapasowo: https://cezar.tail5ef6d5.ts.net (Tailscale Serve → ten sam Caddy).

Ustawienie lub zmiana hasła, na `pve`: `pct enter 104`, potem `/usr/local/sbin/cezar-set-password` (pełna ścieżka — sesja `pct enter` nie ma `/usr/local/sbin` w PATH).

Wdrożenie Tailscale (HOM-58), w CT 104 jako root:

```bash
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.tailscale-keyring.list -o /etc/apt/sources.list.d/tailscale.list
apt-get update && apt-get install -y tailscale
sed -i 's/^FLAGS=.*/FLAGS="--tun=userspace-networking"/' /etc/default/tailscaled && systemctl restart tailscaled
tailscale up --hostname=cezar          # link logowania otwiera właściciel
tailscale serve --bg --https=443 http://127.0.0.1:80   # przez Caddy z hasłem (HOM-60)
tailscale serve status                 # musi być "(tailnet only)"
```

Tryb userspace nie wymaga `/dev/net/tun` w kontenerze. Wygasanie klucza węzła wyłącza właściciel w panelu Tailscale.

Zapasowo, bez Tailscale: `ssh -L 4321:127.0.0.1:4321 dev@cezar.home`, potem http://localhost:4321 (klucz właściciela w `~dev/.ssh/authorized_keys`).

## Bezpieczeństwo

- Cezar nie ma logowania: każda droga (LAN, Tailscale Serve) idzie przez Caddy z hasłem. Port `4321` słucha tylko na `127.0.0.1`. **Nigdy nie włączaj `tailscale funnel`.**
- Terminal w przeglądarce wyłączony (`CEZ_TERMINAL=0`); `CEZ_REMOTE=1` wyłącza też funkcje lokalnej maszyny.
- Agenci mają pełną powłokę w worktree (bez sandboksa). Granicą jest CT 104. Dodatkowo każde polecenie sprawdza [bramka Jev](#bramka-poleceń-jev-hom-74).
- CT 104 nie ma kluczy SSH do `pve`, ASUS-a ani CT 101 i nie ma Dockera.
- Każdy token jest osobny dla CT 104, z minimalnymi uprawnieniami. Token PVE `cezar-agent@pve!diag` ma tylko `PVEAuditor`.
