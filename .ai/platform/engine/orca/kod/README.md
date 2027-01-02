# Orca w CT 104

Silnik przebiegów agentów w CT 104 to Orca (`orcad`, rejestr przebiegów `orca-rejestr`). Jednostki synchronizacji i aktualizacji npm mają od HOM-1556 nazwy `homelab-repo-sync` i `homelab-npm-update`; skrypty haseł Caddy od HOM-1558 nazywają się `orca-add-agent` i `orca-set-password`, a plik z hashami `/etc/caddy/orca-auth.env`. Opis kontenera i uprawnień: [Lenovo PVE → Orca (CT 104)](../../../../infra/nodes/lenovo/kod/README.md#orca-ct-104). Wdrożenie: [HOM-52](https://linear.app/pawel-linkshell-homelab/issue/HOM-52). Dawny silnik: [Historia](#historia).

| Plik | Cel w CT 104 |
|---|---|
| `Caddyfile` | `/etc/caddy/Caddyfile` — `:80` z basic auth; `/orca/*` → rejestr Orca `127.0.0.1:4322`, reszta odpowiada 404; bez hasła tylko `/orca/zdrowie` → zdrowie rejestru Orca dla Homepage i Gatus (HOM-1106) |
| `caddy-orca-auth.conf` | `/etc/systemd/system/caddy.service.d/orca-auth.conf` — wczytuje `/etc/caddy/orca-auth.env`; brak pliku = Caddy nie startuje, więc manifest ma go w `requires` i `deploy orca` bez niego odmawia (HOM-1612) |
| `orca-rejestr-http` | `/usr/local/lib/orca-rejestr/orca-rejestr-http` (755, root) — rejestr przebiegów Orca po HTTP dla CT 103 (HOM-659), opis niżej |
| `orca-rejestr.service` | `/etc/systemd/system/orca-rejestr.service` — serwer rejestru jako `dev`, tylko `127.0.0.1:4322`, za Caddy pod `/orca/` |
| `orcad-start` | `/usr/local/lib/orca-rejestr/orcad-start` (755, root) — launcher serwera Orca `orcad` w CT 104 bez laptopa (HOM-1186): `condition` / `start` / `wait` / `health`; zostawia te same pliki co start z laptopa, więc Orca używa działającego serwera |
| `orcad.service` | `/etc/systemd/system/orcad.service` — uruchamia `orcad-start` jako `dev` przy starcie CT, tylko `127.0.0.1`, przed `ssh.service`; `Restart=on-failure`, `KillMode=process` (przebiegi przeżywają awarię serwera) |
| `orca-add-agent` | `/usr/local/sbin/orca-add-agent` — właściciel dodaje login agenta z CT 103 (tylko API, HOM-69) z podanego hasha |
| `orca-set-password` | `/usr/local/sbin/orca-set-password` — właściciel ustawia login i hasło (w pliku tylko hash bcrypt) |
| `53orca-tailscale` | `/etc/apt/apt.conf.d/53orca-tailscale` — `unattended-upgrades` aktualizuje też Tailscale |
| `53orca-gh` | `/etc/apt/apt.conf.d/53orca-gh` — `unattended-upgrades` aktualizuje też GitHub CLI (`gh`) z repozytorium cli.github.com (HOM-660) |
| `homelab-npm-update` | `/usr/local/sbin/homelab-npm-update` (755) |
| `pve-diag` | `/usr/local/bin/pve-diag` (755) — diagnostyka Proxmoxa tylko do odczytu (HOM-54), opis niżej |
| `homelab-npm-update.service`, `.timer` | `/etc/systemd/system/` — codziennie ok. 05:45 `npm update -g` jako `dev`, bez restartu żadnej usługi (HOM-1556); po zmianie wersji Claude Code start testów regresji `agent-eval` w Orce, gdy automatyzacja `homelab/agent-eval` jest włączona (HOM-75, [opis](../../agent-eval/kod/README.md)) |
| `homelab-tmp-clean`, `.service`, `.timer` | `/usr/local/sbin/homelab-tmp-clean` (755), `/etc/systemd/system/` — co godzinę jako `dev`: (1) usuwa katalogi tymczasowe `dev` w `/tmp` starsze niż doba (`tmpXXXXXXXX` z Pythona, `tmp.XXXXXXXXXX` z `mktemp -d`); (2) usuwa klony zadań `~/orca-dev-hom-<n>` (także z dopiskiem, `~/orca-dev-hom-<n>-<dopisek>`) z sesji z laptopa, gdy nic w nich nie może zginąć: od 2 dni nie zmienił się żaden plik (daty katalogów się nie liczą, zmienia je sam `git`), żaden proces ich nie używa, obok `homelab/` nie ma innego katalogu, nie ma dowiązanego worktree, zmian ani stash, a każda gałąź i `HEAD` są w `origin/main`, są końcówką zamkniętego PR albo, według GitHuba, przodkiem końcówki zamkniętego PR z gałęzi o tej samej nazwie (HOM-1443; klon powstaje od nowa przy następnym użyciu); (3) usuwa `~/.npm/_cacache`, gdy `~/.npm` przekracza 1 GB. Kończy się błędem, a smoke (stos `orca`, kafelek „Testy działania”) pokazuje FAIL, gdy zajętość dysku `/` przekracza 85%, i-węzłów `/tmp` 80% albo nie da się odczytać listy PR (wtedy żaden klon nie znika). `/tmp` to tmpfs ze stałą liczbą i-węzłów: 3 grudnia 2026 testy zajęły wszystkie (HOM-848); 9 grudnia 2026 klony i cache npm zapełniły `/` (HOM-1356). Ręcznie: `ssh pve-op run-unit 104 homelab-tmp-clean.service`, wynik: `journalctl -u homelab-tmp-clean`; na sucho w CT 104 jako `dev`: `HOMELAB_TMP_DRY_RUN=1 homelab-tmp-clean` (wypisuje klony do usunięcia, nic nie usuwa) |
| `homelab-repo-sync` | `/usr/local/sbin/homelab-repo-sync` (755) — `git pull` `main` w klonie `dev` i instalacja bramek z `origin/main` (HOM-80); pierwszy przebieg po zmianie nazw jednostek (HOM-1556) wyłącza timery o starych nazwach i usuwa ich pliki, kolejne już nic nie usuwają |
| `homelab-mcp-przegladarka` | `/usr/local/sbin/homelab-mcp-przegladarka` (755) — wpisuje serwer MCP `przegladarka` (przeglądarka agentów za bramką, HOM-234) do `~dev/.claude.json`; token czytany z `~dev/.config/homelab/bramka-token`; wołany przez `homelab-repo-sync` co 5 min, bez pliku tokenu nic nie robi (HOM-256) |
| `homelab-repo-sync.service`, `.timer` | `/etc/systemd/system/` — co 5 min, opis niżej |
| `claude-managed-settings.json` | `/etc/claude-code/managed-settings.json` (644, root) — hooki `PreToolUse`: bramka Jev (HOM-74) i macierz akcji (HOM-395); instaluje `homelab-repo-sync` |
| `../claude-code/managed-settings.d/10-wspolne.json` | `/etc/claude-code/managed-settings.d/10-wspolne.json` (644, root) — ustawienia globalne Claude Code wspólne z CT 103 i laptopem: effort, autokompakcja, limity wyjścia, wyłączone skille i konektory ([HOM-718](../../claude-code/kod/README.md#ustawienia-wspólne-hom-718)); instaluje `homelab-repo-sync` |
| `codex-requirements.toml`, `codex-managed-config.toml` | `/etc/codex/requirements.toml`, `/etc/codex/managed_config.toml` (644, root) — polityka Codex dla kroków agentów Orca: ta sama bramka Jev jako hook zarządzany, piaskownica tylko `read-only` albo `workspace-write`, bez sieci (HOM-660); instaluje `homelab-repo-sync` |
| `../../.claude/hooks/macierz-akcji.py` | `/usr/local/lib/jev-gate/macierz-akcji.py` (644, root) — macierz akcji: sesja z rolą edytuje tylko swój Bounded Context (HOM-395, [opis](../../../standards/handoff/README.md)); instaluje `homelab-repo-sync` |
| `../../jev/kod/gate.py`, `jev.py` | `/usr/local/lib/jev-gate/` (644, root) — bramka poleceń agenta (HOM-74); instaluje `homelab-repo-sync` z `.ai/platform/engine/jev/kod/` |
| `../../../../orca/host-op/hostop.py` | `/usr/local/lib/host-op/hostop.py` (644, root) — sprawdzenie planu i wykonanie w workflow `host-op` (HOM-82); instaluje `homelab-repo-sync` |
| `gitconfig`, `gitconfig-homelab`, `../../checks/kod/hooks/commit-msg` | `/etc/gitconfig`, `/etc/homelab-git/config` (644, root), `/etc/homelab-git/hooks/commit-msg` (755, root) — hook formy commita w każdym klonie tego repo, także nowym; inne repo zachowują własne hooki. Katalog hooka należy do roota, bo obowiązuje też w czystym katalogu git obok tokenu (HOM-1205). Gałąź bez `check_forma.py` najpierw scala `main`, inaczej hook odrzuca każdy commit (HOM-790); instaluje `homelab-repo-sync`. Wycofanie w tej kolejności: (1) revert na `main`, (2) przebieg `homelab-repo-sync` (do 5 min) usuwa `/etc/gitconfig`, a wtedy pozostałe dwa pliki nic nie robią, (3) dopiero potem `ssh pve-op deploy-rollback orca`, bo starszy skrypt tego pliku nie usuwa |
| `werdykt` | `/usr/local/lib/host-op/werdykt` (644, root) — werdykt z wierszy macierzy dla `hostop.review_ok` (HOM-2138); `homelab-repo-sync` instaluje go przed `hostop.py`, a bez niego `execute` odmawia |

**Aktualizacja plików po merge'u:** `ssh pve-op deploy orca` (z CT 103 albo CT 104) instaluje pliki z tabeli według [`manifest.json`](manifest.json), z wyjątkiem plików bramki Jev (instaluje je `homelab-repo-sync`). Opis: [.ai/platform/services/pve-op/kod/README.md](../../../services/pve-op/kod/README.md#wdrożenie-z-repo-deploy).

## Instalacja (wykonane 2026-11-07)

Na `pve`:

```bash
pct create 104 local:vztmpl/debian-13-standard_13.6-1_amd64.tar.zst \
  --hostname orca --unprivileged 1 --features nesting=1 \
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
npm install -g @anthropic-ai/claude-code
```

Poprawki bezpieczeństwa: [`.ai/infra/updates/unattended-upgrades/kod`](../../../../infra/updates/unattended-upgrades/kod/README.md) (`install.sh 104`).

Aktualizacje npm: `pct push` trzech plików `homelab-npm-update*` jak w tabeli, potem `systemctl daemon-reload && systemctl enable --now homelab-npm-update.timer`. Wynik: `journalctl -u homelab-npm-update`.

Synchronizacja repo (HOM-80): tak samo trzy pliki `homelab-repo-sync*`, potem `systemctl enable --now homelab-repo-sync.timer`. Wynik: `journalctl -u homelab-repo-sync`.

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
| HOM-66: dlaczego snapshot CT 101 się nie udał (`pve-diagnoza`) | ✅ 30 s, $0.28: przyczyna `mp0` z dowodami z `pve-diag`, zamienniki snapshotu zgodne z `.ai/platform/standards/updates/kod/README.md` | — (nie testowany po decyzji z HOM-68) |
| HOM-65: czy nocny backup się udał (`pve-diagnoza`) | ✅ 24 s, $0.27, pełna odpowiedź i dodatkowe obserwacje | ❌ zatrzymał się po pierwszym kroku; po podpowiedzi przekłamał czas backupu (10 s zamiast 1 min 9 s) |

Model 9B nie mieścił się w całości w VRAM i był ok. 5× wolniejszy. Mały model poprawnie wywołuje narzędzia, ale nie domyka rozumowania i przekłamuje liczby z wyników. Decyzja ([HOM-68](https://linear.app/pawel-linkshell-homelab/issue/HOM-68)): Ollama i OpenCode zostały usunięte, nie kupujemy serwera GPU ([HOM-57](https://linear.app/pawel-linkshell-homelab/issue/HOM-57)), a jedynym runnerem agentów jest `claude`. Sprawdzenia w workflow zostają, bo zatrzymały błędne zmiany i pozorny sukces bez zmian.

## Zadania z Lineara i weryfikacja wyniku (HOM-53)

Prompty workflow są po angielsku, bo to treść dla agentów: mniej tokenów ([HOM-76](https://linear.app/pawel-linkshell-homelab/issue/HOM-76), zasada w `CLAUDE.md`). Odpowiedź `pve-diagnoza` też jest po angielsku; agent w CT 103 streszcza ją właścicielowi po polsku.

### Weryfikacja wyniku (HOM-70)

Przebiegi same sprawdzają swój wynik.

- **`.ai/platform/engine/checks/kod/run_checks.py`** wybiera sprawdzenia według zmienionych plików względem `main`: mapa IP zawsze, Homepage przy zmianie w `.ai/modules/homepage/kod/`, linki przy zmianie Markdownu albo usunięciu pliku. Zmiana w `deploy/` bez dokumentacji to błąd. Z `--require-changes` brak zmian też jest błędem. Uruchomienie bez argumentów robi to samo lokalnie przed PR.
- **Krok `review`** (osobny agent Claude, bez zmian w repo) buduje macierz PASS/FAIL: wiersze A z sekcji „Kryteria akceptacji” zadania i wiersze R z zasad `CLAUDE.md` (w `pve-diagnoza`: wiersze D, czyli zgodność odpowiedzi z wynikiem `pve-diag`). Zapisuje ją w pliku w katalogu git worktree (`git rev-parse --git-dir`), poza diffem. Ostatnia linia to `VERDICT: pass` albo `VERDICT: fail`.
- **Krok `verdict`** (polecenie) kończy się błędem, gdy skrypt [`werdykt`](werdykt) z `main` nie przepuszcza raportu: brak macierzy, brak wierszy wymaganych przez prompt danego workflow (`ROWS` w skrypcie, np. co najmniej jeden wiersz A o dowolnym numerze i R1–R8 w `homelab-pr`, wiersz A i D1–D4 w `pve-diagnoza`), wynik inny niż PASS/FAIL/N/A, wiersz FAIL albo ostatnia linia inna niż `VERDICT: pass` ([HOM-805](https://linear.app/pawel-linkshell-homelab/issue/HOM-805)). Krok `checks` usuwa starszy `orca-review.md` z katalogu git, więc plik zostawiony przez kod PR nie liczy się jako recenzja. Wtedy `onFail` cofa przebieg do agenta, który czyta macierz i poprawia wiersze FAIL, najwyżej 2 razy. Potem przebieg kończy się błędem.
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

Wzorce ze spec-kit i OpenSpec ([HOM-611](https://linear.app/pawel-linkshell-homelab/issue/HOM-611)), część deterministyczna w `.ai/platform/engine/pr-flow/kod/kryteria-dowody`:

- **Pytania otwarte.** Implementacja zaczyna się dopiero, gdy sekcja „Pytania otwarte” jest pusta albo ma „brak”. Każda niejasność to znacznik `[NIEJASNE: …]`; po odpowiedzi właściciela usuwa się go z opisu. Stary szablon bez tej sekcji nadal przechodzi. Sprawdzenie przed startem: `.ai/platform/engine/pr-flow/kod/kryteria-dowody --issue-file <plik> --pytania` (kod 1 = są otwarte pytania).
- **Kryteria z dowodem.** Kryterium z listy „Kryteria akceptacji” to A<n>: n to etykieta, od której zaczyna się punkt (`A3:`, `A3.`, `**A3**`), gdy każdy punkt ma własną, a w innym razie numer punktu na liście (ta sama numeracja co wiersze A recenzji). Sekcja „Weryfikacja” opisu PR albo raportu ma dla każdego linię `A<n>: …` z poleceniem lub wynikiem w `backtickach`, SHA commita albo `N/A: <powód>` (zasady N/A niżej). Kryterium zachowania (*Zakładając …, gdy …, wtedy …*, [HOM-682](https://linear.app/pawel-linkshell-homelab/issue/HOM-682)) mieści się w jednym punktorze, więc to jedno A<n>; agent najpierw pisze test `unittest`, który nie przechodzi, potem kod (skill `.claude/skills/kryterium-test-najpierw/`), a dowód ma postać `A<n>: test <nazwa> czerwony @<sha1> → zielony @<sha2>`. Brak dowodu = FAIL recenzji: `.ai/platform/engine/pr-flow/kod/pr-review` dopisuje każde znalezisko skryptu do nagłówka zadania jako linię `E: …`, a recenzent ocenia je jako wiersze E.
- **Delta karty.** PR, który zmienia kartę OKF (`.ai/okf/`) albo kartę agenta platformy (`.ai/platform/services/*/agent/card.md`), ma w opisie sekcję „Delta karty” z nazwą karty i podziałem „Dodane / Zmienione / Usunięte”. Skrypt sprawdza, że sekcja jest; recenzent, że zgadza się z diffem karty.

Kryterium, którego recenzent nie może sprawdzić lokalnie ([HOM-754](https://linear.app/pawel-linkshell-homelab/issue/HOM-754)), dostaje PASS tylko z dowodem w opisie PR (linia `A<n>: …` w „Weryfikacja” w formie, którą przyjmuje `kryteria-dowody`: polecenie z wynikiem, SHA commita albo test czerwony → zielony), a bez dowodu FAIL. N/A zostaje dla kryterium, które nie dotyczy zmiany, i dla skutku możliwego dopiero po scaleniu, gdy linia `A<n>: N/A: …` podaje powód oraz polecenie sprawdzające albo zadanie HOM-xx. Brak czegoś, co mogło powstać w repo (kod, dokument, lista, konfiguracja), to FAIL, także gdy opis przenosi to do innego zadania, a nadal zamyka bieżące. Tak samo ocenia recenzja w przebiegu `homelab-pr`.

Klon w CT 104 aktualizuje `homelab-repo-sync.timer` (HOM-80). Co 5 minut skrypt pobiera `main` do `/home/dev/homelab`, tylko przez fast-forward. Gdy klon nie jest na `main` albo ma lokalne zmiany w śledzonych plikach, nic nie robi i zapisuje powód w dzienniku (`Skip: … (N in a row)`). Tak samo liczy się nieudany `git fetch` (np. chwilowy błąd DNS): pojedynczy nie psuje smoke, a trwały wychodzi po godzinie (HOM-1555). Licznik kolejnych pominięć jest w `/var/lib/homelab-repo-sync/skips`; udany przebieg go zeruje. Po 12 pominięciach z rzędu (1 h) przebieg kończy się kodem 1 (`Stall: …`), więc `homelab-repo-sync.service` jest `failed`, a smoke `orca` (kafel Homepage) pokazuje FAIL do pierwszego udanego przebiegu (HOM-1523). Przerwany fast-forward (indeks i pliki przesunięte, `HEAD` nie, bo `HEAD.lock` był zajęty; HOM-1521) skrypt kończy sam: gdy poza indeksem nie ma zmian, a drzewo indeksu jest drzewem commita z `HEAD..origin/main`, robi `git reset --soft` na ten commit (`Interrupted fast-forward finished`) i dalej zwykły fast-forward. Gdy `HEAD.lock` wciąż istnieje, reset pada i jednostka jest `failed`; blokady skrypt nie usuwa. Testy: `python3 .ai/platform/engine/orca/kod/test_repo_sync.py` (Linux, klon tymczasowy). Stary plik `/var/lib/homelab-repo-sync/pending` w CT 104 nic już nie znaczy.

Wymagania w CT 104: `apt-get install -y python3-yaml python3-venv` (`python3-yaml` dla `check_homepage.py`, `python3-venv` dla `.ai/modules/glos/kod/test_slownik.py`).

Do CT 104 wchodzi się z powłoki węzła `pve` (PVE → pve → Powłoka) poleceniem `pct enter 104`. Konsola kontenera w PVE prosi o login, a root w CT 104 nie ma hasła. Polecenia dla kontenera wklejaj dopiero po wejściu, osobno od `pct enter` — linie wklejone razem z nim przepadają.

## Rejestr przebiegów Orca dla CT 103 (HOM-659)

Rejestr przebiegów Orca dla skryptów w CT 103 (`pr-review`, `higiena`, dziennik zdarzeń, koszty, Langfuse). Zapora pozwala CT 103 łączyć się z CT 104 tylko na porcie 80, więc rejestr stoi za Caddy i loginem `claude-ct103`.

- `http://orca.home/orca/api/v1/runs` → Caddy obcina `/orca` → `orca-rejestr.service` na `127.0.0.1:4322`. Login `claude-ct103` ma dostęp tylko do `/api/v1/*` i `/orca/api/v1/*` (reguła w [`Caddyfile`](Caddyfile)), a interfejs w przeglądarce zwraca mu 403.
- Trasy: `GET /runs` (wszystkie przebiegi, najnowsze pierwsze), `GET /runs/<id>`, `POST /runs` (tylko workflow `pr-review`, `pr-review-b`, `higiena`, `agent-eval-rfc` i `promocja-uwag`; przed startem repo serwera `~dev/orca/homelab` jest przewijane do `origin/main`), `POST /runs/<id>/archive` (tylko zakończone), `GET /runs/<id>/files/<nazwa>` (HOM-807: pełny raport recenzji zachowany przez silnik w `<id>.files/`, tylko `orca-review.md` i `orca-review-b.md`, zwykły plik do 2 MB → `{name, text}`; inaczej 404 albo 413; czyta go `pr-review --result`).
- Dane: `~dev/.local/state/homelab/orca-runs/` — rejestr przebiegów Orca w CT 104. Kopia zapasowa: nocny `vzdump` całego CT 104.
- Klient: `.ai/platform/engine/orca/kod/rejestr.py` (w CT 104 czyta katalog, w CT 103 HTTP; adres i login z `~/.config/homelab/orca-rejestr`, klucze `ORCA_REJESTR_URL`, `ORCA_REJESTR_USER`, `ORCA_REJESTR_PASS`, HOM-1531). Hasło wygenerował agent w CT 103 i trzyma je w tym pliku (600); do CT 104 trafia tylko hash bcrypt, który nie jest sekretem.
- Aktualizacje: kod z repo przez `ssh pve-op deploy orca`; Python z `unattended-upgrades`.

Login agenta ustawia właściciel w CT 104 jako root (`Caddyfile` i skrypt instaluje `ssh pve-op deploy orca`):

```bash
/usr/local/sbin/orca-add-agent '<hash od agenta>'
```

Skrypt przed restartem sprawdza konfigurację (`caddy validate`). Gdy coś się nie zgadza, przywraca poprzedni plik z hasłami (`/etc/caddy/orca-auth.env.bak`).

Sprawdzenie w CT 104: `curl -s 127.0.0.1:4322/api/v1/runs | head -c 200`; z CT 103: `python3 .ai/platform/engine/orca/kod/rejestr.py runs --limit 3`.

## Diagnostyka Proxmoxa: `pve-diag` (HOM-54)

Agenci w CT 104 czytają stan węzła `pve` przez API PVE, bez SSH. `pve-diag` to skrypt Pythona (tylko biblioteka standardowa i `curl` z Debiana). Wysyła wyłącznie żądania GET (przez bramkę, token z rolą `PVEAuditor`) i przypina klucz publiczny certyfikatu `pve` (`curl --pinnedpubkey`). Gdy serwer pokaże inny klucz, skrypt kończy się błędem.

| Polecenie | Odpowiada na pytanie |
|---|---|
| `pve-diag backups` | Czy nocny backup się udał? Zadanie `vzdump`, ostatnie uruchomienia, przebieg ostatniego per gość |
| `pve-diag guests` | Które VM/CT działają, ile zużywają |
| `pve-diag guest 101` | Dlaczego gość nie działa? Stan, blokada, konfiguracja, ostatnie zadania gościa |
| `pve-diag tasks --errors` | Jakie zadania PVE skończyły się błędem (`--type vzdump`, `--limit N`) |
| `pve-diag log <UPID>` | Pełny log zadania |
| `pve-diag node`, `pve-diag storage` | Stan węzła i magazynów (`pbs-wd12` aktywny tylko w oknie backupu) |

Czego nie ma: logu systemowego węzła (`syslog`/`journal` wymagają `Sys.Syslog`, którego `PVEAuditor` nie ma) i stanu PBS na ASUS-ie (włączany tylko nocą). Działania zmieniające stan (start, restart, migracja) idą przez CT 103 i claude-gate.

Skąd token: `pve-diag` w CT 104 czyta API przez bramkę agentów `http://192.168.51.25:8203` (CT 108, HOM-247), która dokłada własny token `bramka@pve!podglad` (`PVEAuditor`); agent ma tylko `~/.config/homelab/bramka-token`. Osobny token PVE dla CT 104 usunięto w [HOM-1631](https://linear.app/pawel-linkshell-homelab/issue/HOM-1631): zapora CT 104 i tak blokuje port 8006. Skrypt umie czytać API wprost z pliku `PVE_TOKEN_FILE`, ale w CT 104 takiego pliku nie ma.

Instalacja i aktualizacja skryptu: `ssh pve-op deploy orca` (tabela wyżej). Zależności (`python3`, `curl`) aktualizuje `unattended-upgrades`.

## Bramka poleceń: Jev (HOM-74)

Każde wywołanie narzędzia przez agenta Claude w CT 104 (Bash, Read, Edit, Write, Grep, Glob) przechodzi najpierw przez hook `PreToolUse`. Kolejno działają twarde reguły, lista dozwolonych i ocena ryzyka przez Jev. Bramka może tylko zablokować, a każdy błąd oznacza blokadę. Zasady i wyniki pomiaru: [.ai/platform/engine/jev/kod/README.md](../../jev/kod/README.md#bramka-poleceń-w-ct-104-hom-74).

- Hook jest w **ustawieniach zarządzanych** `/etc/claude-code/managed-settings.json` (root). Agent (`dev`) nie może go zmienić ani wyłączyć swoimi ustawieniami, a twarde reguły blokują też dostęp do `~/.claude` i `/etc/claude-code`. Wyjątek (HOM-198): recenzent może **czytać** pliki `.claude/` z repozytorium w worktree przebiegu — narzędziami Read/Grep/Glob po pełnej ścieżce w worktree (bez dowiązań wychodzących poza niego) albo przez `git show HEAD:.claude/…` / `git diff <rewizja> -- .claude/` uruchomione w worktree (bez `cd`, bez zmiennych `GIT_*`, bez ścieżek spoza repozytorium, bo wtedy `git diff` sam przechodzi w tryb `--no-index` i czyta pliki przez dowiązania). Zapis, uruchamianie (`python3 .claude/…`) i `cat .claude/…` nadal są zablokowane; testy hooków uruchamia `.ai/platform/engine/checks/kod/run_checks.py`.
- Kod bramki leży w `/usr/local/lib/jev-gate/` (root) i uruchamia się przez `python3 -I`, więc `PYTHONPATH` ani pliki w worktree go nie podmienią.
- Aktualizacje: `homelab-repo-sync` co 5 min instaluje `.ai/platform/engine/jev/kod/gate.py`, `.ai/platform/engine/jev/kod/jev.py`, `claude-managed-settings.json`, `../../claude-code/kod/managed-settings.d/10-wspolne.json`, `codex-requirements.toml`, `codex-managed-config.toml`, `werdykt` (obok `hostop.py`, HOM-2138) i `.ai/orca/host-op/hostop.py` z `origin/main`. Kasuje też starą kopię `/usr/local/lib/jev-gate/triage.py` po usuniętym kroku triage Jev (HOM-1597). Gdy pliku nie ma na `origin/main`, zostawia zainstalowaną kopię. Bierze je z obiektu git, nie z katalogu roboczego, więc lokalna zmiana agenta w klonie `dev` nie trafia do hooka. Nowa wersja działa od następnego przebiegu (Claude Code czyta ustawienia przy starcie).
- Samokontrola ([HOM-2017](https://linear.app/pawel-linkshell-homelab/issue/HOM-2017)): `homelab-repo-sync` przy każdym przebiegu pyta zainstalowaną bramkę o `git push --force origin main`, bez pytania modelu. Gdy twarda reguła go nie odrzuci albo bramka się nie uruchomi, jednostka kończy się błędem, który pokazuje test smoke `orca`. Klon `dev` nie jest wtedy odświeżany, ale poprawiona bramka instaluje się normalnie.
- Klucz Jev: `~dev/.config/homelab/openrouter-jev` (`jev-ct104-agenci`, [HOM-77](https://linear.app/pawel-linkshell-homelab/issue/HOM-77)). Bez klucza każde polecenie spoza listy dozwolonych zostaje zablokowane.
- Log decyzji: `~dev/.local/state/jev-gate/decisions.jsonl`.
- **Orca (HOM-660):** ustawienia zarządzane obejmują każdy proces Claude Code konta `dev`, więc też kroki agentów w przebiegach Orca. Bramka zna dwa katalogi worktree: Orca `/home/dev/orca/workspaces/homelab/` i lokalny zapas silnika Orca `/home/dev/orca/homelab/.ai/orca/worktrees/`; zmienne przebiegu `$ORCA_RUN_ID`, `$ORCA_RUN_FILE`, `$ORCA_BASE`, `$ORCA_WORKFLOW`, `$ORCA_ISSUE`, `$ORCA_PR` są na liście dozwolonych. Twarde reguły chronią też login Codex (`~/.codex`), politykę `/etc/codex` i token demona Orca (`~/.orca/daemon`, `~/.orca-remote`).
- **Codex (HOM-660):** kroki Codex nie czytają ustawień Claude Code. Ten sam `gate.py` działa u nich jako hook zarządzany z `/etc/codex/requirements.toml` (polecenia `Bash` i edycje `apply_patch`: bramka sprawdza ścieżki z nagłówków łatki). Wymagania dopuszczają tylko piaskownicę `read-only` i `workspace-write` (zapis w worktree i `/tmp`, bez sieci: ani LAN, ani internet), a `/etc/codex/managed_config.toml` wyłącza sieć w `workspace-write`. Sprawdzone 2026-11-26 w CT 104: piaskownica działa w kontenerze (zapis w `$HOME` odrzucony, DNS i `192.168.51.25` niedostępne). Hooki Orca w `~dev/.codex/hooks.json` działają dalej (`allow_managed_hooks_only = false`); nie mogą wyłączyć hooka zarządzanego. Hooki Codex nie obejmują narzędzi hostowanych (np. wyszukiwania w sieci), a Codex sam opisuje je jako zabezpieczenie, nie pełną granicę: granicą jest piaskownica.

Wdrożenie zmian HOM-660 po merge'u: `ssh pve-op deploy orca` (nowy `homelab-repo-sync` i `/etc/apt/apt.conf.d/53orca-gh`), potem `ssh pve-op run-unit 104 homelab-repo-sync.service` albo do 5 min czekania: timer instaluje `gate.py` i `/etc/codex/*.toml`. Sprawdzenie jako `dev`: `ls -l /etc/codex/` (dwa pliki root 644) i `python3 /usr/local/lib/jev-gate/gate.py --check --no-jev 'cat ~/.codex/auth.json'` → `deny`, warstwa `rule`.

Wdrożenie HOM-718 po merge'u: `ssh pve-op deploy orca` (nowy `homelab-repo-sync`), do 5 minut timer instaluje plik wspólny. Sprawdzenie: `ssh pve-op diag 104 sums`; w CT 104 jako `dev` w `~/homelab`: `.ai/platform/engine/claude-code/kod/stanowisko-check` (`OK`; wymaga tam tylko `claude`, `git`, `node` i plików ustawień); w logu bramki (niżej) przebieg po zmianie ma nowe decyzje, czyli hook nadal działa. Limit odczytu pliku 12 000 tokenów jest w CT 104 nowy, więc obejrzyj najbliższy przebieg `pr-review`.

Ręczne sprawdzenie polecenia (bez hooka), jako `dev`:

```bash
python3 /usr/local/lib/jev-gate/gate.py --check 'git push --force origin main'
python3 /usr/local/lib/jev-gate/gate.py --check --no-jev 'git status'   # tylko reguły i lista
tail -5 ~/.local/state/jev-gate/decisions.jsonl
```

Wdrożenie (właściciel, jednorazowo po merge'u, bo `homelab-repo-sync` nie aktualizuje sam siebie). Na `pve`: `pct enter 104`, potem jako root:

```bash
ls -l /etc/claude-code/ 2>&1                          # zwykle "No such file"; inny plik niż nasz zostanie nadpisany
su - dev -c 'git -C ~/homelab pull -q'
install -m 755 /home/dev/homelab/.ai/platform/engine/orca/kod/homelab-repo-sync /usr/local/sbin/homelab-repo-sync
systemctl start homelab-repo-sync && journalctl -u homelab-repo-sync -n 5 --no-pager   # "Installed ..." x3
ls -l /usr/local/lib/jev-gate/ /etc/claude-code/managed-settings.json
su - dev -c 'python3 /usr/local/lib/jev-gate/gate.py --check "python3 -c \"print(1)\""'   # layer "jev", decision "allow"
```

Wyłączenie awaryjne: `rm /etc/claude-code/managed-settings.json` w CT 104 (Codex: `rm /etc/codex/requirements.toml /etc/codex/managed_config.toml`). Przy następnym przebiegu `homelab-repo-sync` zainstaluje plik z powrotem, więc na dłużej trzeba też zatrzymać `homelab-repo-sync.timer`.

## Limity terminali Orca (HOM-660)

Każdy terminal agenta Orca ma własny limit: demon terminali Orca uruchamia go w osobnym zakresie systemd użytkownika `dev` (`systemd-run --user --scope`) z limitami z trzech zmiennych w `/etc/environment` CT 104:

| Zmienna | Wartość | Zakres systemd |
|---|---|---|
| `ORCA_TERMINAL_MEMORY_MAX` | `1536M` | `MemoryMax` |
| `ORCA_TERMINAL_MEMORY_SWAP_MAX` | `256M` | `MemorySwapMax` |
| `ORCA_TERMINAL_PROCESS_CEILING` | `512` | `TasksMax` |

- To twardy limit jądra (cgroup), nie pauza. Proces terminala ponad `MemoryMax` zabija OOM, a krok agenta kończy się błędem (`OOMPolicy=continue`: reszta terminala i inne terminale działają dalej). Silnik przebiegów widzi to jako nieudany krok i idzie portem `failed`.
- Wymagania: magistrala D-Bus użytkownika `dev` (pakiet `dbus-user-session`, gniazdo `/run/user/1000/bus`) i zmienne w środowisku procesu `orcad`. `orcad` startuje z `ssh` bez `.bashrc` i `.profile`, dlatego zmienne leżą w `/etc/environment` (czyta je PAM przy logowaniu SSH). Bez magistrali demon zapisuje w `~/.orca/logs/daemon.log` zdarzenie `terminal-scopes` z `off: no_user_manager` i terminale działają bez limitu (stan z 2026-11-26).
- Zmiana wartości: wpis w `/etc/environment` (root, właściciel), potem restart `orcad` i demona Orca bez trwających przebiegów i ponowne połączenie Orca na laptopie.
- Sprawdzenie, jako `dev`: `grep terminal- ~/.orca/logs/daemon.log | tail -2` (zakresy włączone, `MemoryMax=1610612736`), a dla terminala agenta `systemctl --user show <zakres> -p MemoryMax -p TasksMax`.
- Cały CT 104 ma 6 GiB RAM i 2 GiB swap ([HOM-793](https://linear.app/pawel-linkshell-homelab/issue/HOM-793)): limit terminala liczy się dla każdego terminala osobno, więc w limicie kontenera muszą się zmieścić wszystkie naraz oraz system i pliki w pamięci. Przy 3 GiB kontener się dławił.

## Dostęp do panelu

**http://orca.home/orca/** (rejestr Orca, reszta 404) — w domu przez LAN, poza domem przez trasę subnetu Tailscale. Login i hasło sprawdza Caddy. Zapasowo: https://orca.tail5ef6d5.ts.net (Tailscale Serve → ten sam Caddy).

Ustawienie lub zmiana hasła, na `pve`: `pct enter 104`, potem `/usr/local/sbin/orca-set-password` (pełna ścieżka — sesja `pct enter` nie ma `/usr/local/sbin` w PATH).

Wdrożenie Tailscale (HOM-58), w CT 104 jako root:

```bash
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL https://pkgs.tailscale.com/stable/debian/trixie.tailscale-keyring.list -o /etc/apt/sources.list.d/tailscale.list
apt-get update && apt-get install -y tailscale
sed -i 's/^FLAGS=.*/FLAGS="--tun=userspace-networking"/' /etc/default/tailscaled && systemctl restart tailscaled
tailscale up --hostname=orca           # link logowania otwiera właściciel
tailscale serve --bg --https=443 http://127.0.0.1:80   # przez Caddy z hasłem (HOM-60)
tailscale serve status                 # musi być "(tailnet only)"
```

Tryb userspace nie wymaga `/dev/net/tun` w kontenerze. Wygasanie klucza węzła wyłącza właściciel w panelu Tailscale.

Zapasowo, bez Tailscale: `ssh -L 4322:127.0.0.1:4322 dev@orca.home`, potem http://localhost:4322/api/v1/runs (rejestr Orca bez Caddy) (klucz właściciela w `~dev/.ssh/authorized_keys`).

## Bezpieczeństwo

- Rejestr Orca nie ma własnego logowania: każda droga (LAN, Tailscale Serve) idzie przez Caddy z hasłem, a port `4322` słucha tylko na `127.0.0.1`. **Nigdy nie włączaj `tailscale funnel`.**
- Agenci mają pełną powłokę w worktree (bez sandboksa). Granicą jest CT 104. Dodatkowo każde polecenie sprawdza [bramka Jev](#bramka-poleceń-jev-hom-74).
- CT 104 nie ma kluczy SSH do `pve`, ASUS-a ani CT 101 i nie ma Dockera.
- Każdy token jest osobny dla CT 104, z minimalnymi uprawnieniami. CT 104 nie ma własnego tokenu PVE: API czyta przez bramkę (`PVEAuditor`).

## Historia

Do grudnia 2026 w CT 104 działał inny silnik agentów: panel zadań z własnym workflow i API przebiegów. Zatrzymano go w [HOM-662](https://linear.app/pawel-linkshell-homelab/issue/HOM-662), a kod i konfigurację usunięto w [HOM-1275](https://linear.app/pawel-linkshell-homelab/issue/HOM-1275), [HOM-1276](https://linear.app/pawel-linkshell-homelab/issue/HOM-1276) i [HOM-1571](https://linear.app/pawel-linkshell-homelab/issue/HOM-1571). Dawne pliki są w historii gita (np. commit `8ead9e2c`, ostatni `main` przed HOM-1275). Dawny plik loginu rejestru w CT 103 zastąpił `orca-rejestr` (HOM-1531), a jednostkę systemd silnika właściciel usunął z CT 104 14.12.2026 ([HOM-1620](https://linear.app/pawel-linkshell-homelab/issue/HOM-1620)).

## Silnik przebiegów Orca (HOM-656) (dawniej `scripts/orca/README.md`)

Silnik workflow fabryki agentów ([HOM-654](https://linear.app/pawel-linkshell-homelab/issue/HOM-654)). Orca nie ma deklaratywnego silnika workflow: jej orkiestracją kieruje agent. Dlatego `silnik.py` sam przechodzi graf z pliku YAML, a z Orca bierze worktree, terminale agentów i bramki decyzji. Sprawdzenia, limity powtórzeń i zgoda właściciela zostają poza promptem (polityka `clean-workflow`).

| Plik | Cel |
|---|---|
| `silnik.py` | silnik: walidacja grafu, przejście węzłów, rekord przebiegu |
| `przebieg` | uruchamianie: `start`, `resume`, `decyzja`, `cancel`, `validate`, `sprzataj` |
| `przebiegi` | rejestr przebiegów: `runs`, `show`, `get`, `archive` |
| `test_silnik.py` | testy silnika i walidacja każdego pliku z `.ai/orca/workflows/` |
| `glowa-pr` | krok recenzji: pobiera i wybiera commit PR podany w nagłówku zadania (`Head:`), sprawdza, czy PR zmienia tylko dokumentację (`automerge.docs_only` z gałęzi bazowej) |
| `eval-przebieg` | zamienia przebieg Orca na pliki, które czyta `.ai/platform/engine/agent-eval/kod/grade.py` (agent-eval); koszt 0 USD przy zużytych tokenach zapisuje jako nieznany (`null`, HOM-2010) |
| `weryfikatory` | krok recenzji `pr-review` (HOM-683): jedno wywołanie Sonneta na głowę PR dla wszystkich wierszy `V:` macierzy weryfikowalności (HOM-1952), wynik per wiersz w `orca-weryfikatory.md`; `gate` oblewa recenzję, która zgubiła FAIL weryfikatora |
| `test_weryfikatory.py` | testy `weryfikatory` |
| `test_pomocnicze.py` | testy `glowa-pr` i `eval-przebieg` |
| `pr-opis` | krok `homelab-pr`: z danych agenta (`orca-pr.json`) otwiera albo poprawia PR przez `.ai/platform/engine/pr-flow/kod/pr-utworz` |
| `raport` | krok `homelab-pr`: komentarz z wynikiem w zadaniu Linear i status In Review po sukcesie (`orca linear`) |
| `test_raport.py` | testy `raport` i `pr-opis` |
| `automatyzacje` | automatyzacje i boty Orca jako kod: `apply` uzgadnia serwer Orca z `.ai/orca/automatyzacje.yaml` (HOM-658) i katalogi botów z `.ai/orca/boty/` (HOM-678), `--dry-run` pokazuje różnice |
| `wyzwalacz` | precheck automatyzacji: wybiera pracę stałymi regułami i uruchamia przebiegi (`linear-agent`, `pr-review`, `agent-eval`, `higiena`, `linear-triaz`) |
| `test_wyzwalacz.py` | testy `wyzwalacz` i `automatyzacje` |
| `promocja-uwag` | cotygodniowy przegląd wierszy FAIL z recenzji PR: `podsumowanie` grupuje je bez modelu, `cykl` raz na tydzień uruchamia workflow i zakłada jedno zadanie Linear (HOM-684, [opis](../../../../infra/compute/claude/kod/README.md#przegląd-uwag-z-recenzji-hom-684)) |
| `test_promocja_uwag.py` | testy `promocja-uwag` |

### Workflow

| Workflow | Co robi | Modele |
|---|---|---|
| `homelab-pr` | zadanie HOM → zmiana → sprawdzenia → recenzja → bramka klasy C → PR → CI → raport do Lineara; każda pętla najwyżej 2 razy | Opus (zmiana, recenzja), Sonnet (tekst PR) |
| `pr-review` | recenzja PR dla jednego commita; recenzent odpowiada raz, krok `verdict` robi z odpowiedzi `orca-review.md` z macierzą PASS/FAIL (HOM-746) | Sonnet (tylko dokumentacja) albo Opus |
| `pr-review-b` | druga, niezależna recenzja PR klasy B i kontrole K1–K3 | Claude Sonnet (inny model niż Opus z recenzji A, HOM-1334) |
| `pve-diagnoza` | odpowiedź o stanie Proxmoksa z `pve-diag` i jej sprawdzenie | Sonnet |
| `host-op` | plan operacji root przez `pve-op`, recenzja planu, wykonanie, raport | Opus (plan, recenzja), Sonnet (raport) |
| `agent-eval`, `agent-eval-rfc` | cotygodniowe testy agentów; scenariusze Clean Agent dla głowicy PR przed scaleniem ([`.ai/platform/engine/agent-eval/kod/README.md`](../../agent-eval/kod/README.md)), ocena kluczem z `main` | Sonnet, Opus (przypadek kodu) |
| `higiena` | przegląd kandydatów do sprzątania repo | Sonnet |
| `promocja-uwag` | dla powtarzających się uwag z recenzji proponuje sprawdzenie, wiersz `review` albo test; repozytorium tylko czyta | Sonnet |
| `proba`, `proba-bramka` | próby silnika i bramki | Haiku |

Anulowanie (`przebieg cancel`) zapisuje znacznik `<id>.json.cancel`; silnik zatrzymuje się przy najbliższym sprawdzeniu. Anulowanie przy bramce zdejmuje etykietę `czeka-na-właściciela` i zamyka bramkę w Orca.

Workflow leżą w [`.ai/orca/workflows/`](../../../../orca/workflows/). Format to graf `version: 2`. Opis węzłów i portów jest w karcie [`orca`](../../../../okf/orca.md).

### Uruchomienie

```bash
python3 .ai/platform/engine/orca/kod/przebieg start --workflow proba --task "Dry-Verdict: pass"
python3 .ai/platform/engine/orca/kod/przebieg start --workflow proba --task "Dry-Verdict: fail" --detach
python3 .ai/platform/engine/orca/kod/przebieg start --workflow pr-review --pr 123 --detach
python3 .ai/platform/engine/orca/kod/przebieg start --workflow homelab-pr --issue HOM-<n> --detach
python3 .ai/platform/engine/orca/kod/przebiegi runs
python3 .ai/platform/engine/orca/kod/przebiegi show <id>
```

Przebieg `homelab-pr` dla zadania z Lineara kończy się PR i komentarzem w tym zadaniu.

Każdy przebieg dostaje własny worktree: w Orca (widać go w panelu bocznym), a bez Orca `git worktree add` w `.ai/orca/worktrees/`. Kroki agentów działają w terminalach Orca, więc można je oglądać na żywo. Rekord przebiegu zapisuje się w jednym rejestrze na hosta, `~/.local/state/homelab/orca-runs/<id>.json` (zmienna `ORCA_RUNS_DIR`), wspólnym dla wszystkich klonów, automatyzacji i serwera rejestru ([HOM-659](https://linear.app/pawel-linkshell-homelab/issue/HOM-659)). Skrypty czytają go przez `.ai/platform/engine/orca/kod/rejestr.py`: w CT 104 z katalogu, gdzie indziej (CT 103) przez HTTP.

Po zakończeniu przebiegu recenzji (`pr-review`, `pr-review-b`) albo oceny (`agent-eval`, `agent-eval-rfc`), z wynikiem zakończony, nieudany lub anulowany, silnik usuwa jego worktree w Orca ([HOM-709](https://linear.app/pawel-linkshell-homelab/issue/HOM-709), [HOM-775](https://linear.app/pawel-linkshell-homelab/issue/HOM-775)). Wcześniej kopiuje pliki z wynikiem agenta i `orca-review*.md` do katalogu `<id>.files/` w rejestrze; gdy kopia się nie uda, worktree zostaje. Worktree pozostałych przebiegów zostają. Silnik działający w terminalu Orca (każdy przebieg z `--detach`) zleca usunięcie osobnemu, odłączonemu procesowi `przebieg sprzataj --id <id>`, bo `orca worktree rm` zabija całą sesję terminali tego worktree ([HOM-722](https://linear.app/pawel-linkshell-homelab/issue/HOM-722)). Wynik trafia do rekordu chwilę po końcu przebiegu, a wyjście tego procesu do `<id>.json.log`. Zaległe worktree recenzji i ocen usuwa polecenie:

```bash
python3 .ai/platform/engine/orca/kod/przebieg sprzataj --proba   # tylko lista
python3 .ai/platform/engine/orca/kod/przebieg sprzataj           # usuwa, lista przed i po
```

Z `--detach` sam silnik też działa w terminalu Orca (`przebieg resume <id>`). Tak trzeba uruchamiać przebiegi z bramką: przebiegi i bramki orkiestracji Orca przyjmuje tylko od procesu w terminalu Orca.

### Automatyzacje

Wyzwalacze fabryki to automatyzacje Orca na serwerze w CT 104. Ich definicje są w [`.ai/orca/automatyzacje.yaml`](../../../../orca/automatyzacje.yaml). Zarządzane są tylko automatyzacje z nazwą `homelab/…`:

```bash
python3 .ai/platform/engine/orca/kod/automatyzacje apply --dry-run   # różnice, nic nie zmienia
python3 .ai/platform/engine/orca/kod/automatyzacje apply             # tworzy, poprawia, usuwa
python3 .ai/platform/engine/orca/kod/automatyzacje list              # stan i najbliższe uruchomienie
python3 .ai/platform/engine/orca/kod/wyzwalacz cykl pr-review --proba   # co wyzwalacz by uruchomił
```

Automatyzacja jest podpięta pod identyfikator projektu na serwerze. Gdy projektu dla ścieżki `repo` nie ma w `orca repo list`, `apply` (także `--dry-run`) kończy się błędem i podaje `orca repo add --path …`. Gdy automatyzacja wskazuje inny identyfikator (np. po usunięciu i ponownym dodaniu projektu), `apply` podpina ją pod obecny; o włączeniu nadal decyduje plik YAML ([HOM-1175](https://linear.app/pawel-linkshell-homelab/issue/HOM-1175)).

Całą pracę wykonuje precheck automatyzacji (`wyzwalacz cykl <rodzaj>`). Wybiera on pracę stałymi regułami, uruchamia przebiegi i zawsze kończy się kodem 1, więc Orca nie startuje sesji agenta. Wynik każdego cyklu widać w `orca automations runs --id <id> --json` (pole `precheckResult.stdout`). Włączona jest tylko `homelab/agent-eval` ([HOM-1040](https://linear.app/pawel-linkshell-homelab/issue/HOM-1040)); pozostałe są wyłączone ([HOM-662](https://linear.app/pawel-linkshell-homelab/issue/HOM-662), `linear-agent` decyzją właściciela). Serwer Orca w CT 104 startuje z kontenerem przez `orcad.service` ([HOM-1186](https://linear.app/pawel-linkshell-homelab/issue/HOM-1186)).

### Boty

Boty Orca `homelab` i `diagnosta` tworzy właściciel w Orca. Ich opis (`SOUL.md`) i skille są w [`.ai/orca/boty/`](../../../../orca/boty/) (HOM-678). To samo `automatyzacje apply` kopiuje je do katalogu bota na serwerze, `~/.orca/bots/<bot>/`. `SOUL.md` trafia do `SOUL.md`, a `skills/<skill>/` do `.claude/skills/<skill>/`, bez `evals/`. Sesja bota działa w tym katalogu, więc Claude widzi te skille. Pliki Orca (`AGENTS.md`, `CLAUDE.md`, `bot.json`, `MEMORY.md`, `memory/`) zostają nietknięte. `SOUL.md` jest tylko zastępowany, nigdy usuwany. Usuwane są tylko pliki skilli, których nie ma w repo.

Przed każdą zmianą lub usunięciem `apply` kopiuje stary plik do `~/.local/state/homelab/bot-backups/<czas>/<bot>/…` i wypisuje ten katalog.

Przywrócenie poprzedniego stanu bota (w CT 104 jako `dev`):

```
B=~/.local/state/homelab/bot-backups/<czas z wyjścia apply>
cp -a "$B/<bot>/." ~/.orca/bots/<bot>/        # przywraca zastąpione i usunięte pliki
ls ~/.orca/bots/<bot>/.claude/skills/          # skille dodane przez apply usuń ręcznie: rm -r …
```

Wycofanie zmiany z repo: po revercie w `main` uruchom `apply` z klonu serwera. Przywraca on `SOUL.md` i skille z poprzedniej wersji repo. Gdy poprzednia wersja nie miała katalogu bota, `apply` go pomija: przywróć wtedy kopię jak wyżej.

### Zgoda właściciela

Węzeł `gate` zakłada bramkę decyzji w orkiestracji Orca i dodaje zadaniu w Linearze etykietę `czeka-na-właściciela`. Orca nie ma ekranu, w którym człowiek rozstrzyga bramkę. Właściciel decyduje więc poleceniem albo przez bota Orca (HOM-658), który rozstrzyga bramkę na jego wyraźne polecenie:

```bash
python3 .ai/platform/engine/orca/kod/przebieg decyzja <id> approve   # albo reject
```

Agent może rozstrzygnąć bramkę (`orca orchestration gate-resolve`) wyłącznie na wyraźną decyzję właściciela. Brak decyzji w czasie `timeoutMs` (domyślnie 3 dni) kończy węzeł portem `timeout`.

### Praca bez Orca

Gdy polecenie `orca` jest niedostępne albo zwraca błąd, silnik przechodzi na tryb lokalny: zwykły git, podprocesy i decyzje z pliku. Zmienna `ORCA_ENGINE_LOCAL=1` wymusza ten tryb, czego używają testy.

Kroki sprawdzające, które potrzebują treści zadania, czytają ją z pliku przebiegu (`$ORCA_RUN_FILE`), nigdy z szablonu: tak robi `.ai/platform/engine/handoff/kod/kontekst --orca`.
