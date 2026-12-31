# Tożsamość agentów: kto ma który token

> **Stan:** 24 listopada 2026 r. Audyt: [HOM-576](https://linear.app/pawel-linkshell-homelab/issue/HOM-576). Tabela opiera się na [rejestrze sekretów](../../services/vaultwarden/kod/README.md#rejestr-sekretów-homelabu), kartach usług i plikach `deploy/`. Tylko nazwy tokenów i ścieżki, **bez wartości**; nic nie czytano z plików sekretów.

Zasada z rejestru: każda usługa ma własny token z najmniejszymi uprawnieniami. Audyt sprawdza, czy to samo dotyczy agentów, czyli sesji, nadzorcy, renowacji, Orca i agentów domenowych.

## Wniosek

Osobną tożsamość mają usługi (Homepage, hoststats, Paperless MCP, Langfuse, bramka podglądu). Agenci jej nie mają: **wszystkie role w CT 103 działają jako jedno konto `claude`, a wszystkie przebiegi Orca w CT 104 jako jedno konto `dev`**. Różnią się zasadami i profilami (`agent.yaml`, `CLAUDE.md`), nie tokenami. Znaleziono 10 miejsc ze wspólnym tokenem albo zbyt szerokim uprawnieniem; każde ma zadanie naprawcze (kolumna „Zadanie”).

## Tabela agentów

| Agent | Konto i token (nazwa, ścieżka) | Uprawnienia | Gdzie jest log użycia |
|---|---|---|---|
| Sesje CT 103 (interaktywne i w tle, `handoff`, `automerge`) | Konto OS `claude`. GitHub: `~/.config/gh/hosts.yml`; Linear: `~/.config/homelab/linear-token`; subskrypcja Claude: `~/.claude/.credentials.json`; SSH: `~/.ssh/`; bramka: `~/.config/homelab/bramka-token`; PVE: `~/.config/homelab/pve-token`; rejestr Orca: `~/.config/homelab/orca-rejestr`; sejf: `~/.config/homelab/sejf-agent/`; Langfuse: `~/.config/homelab/langfuse-ct103`; klucze smart home: `~/.config/homelab/smart-home/` | GitHub: fine-grained PAT, repo `homelab`, bez Workflows. Linear: klucz osobisty właściciela. PVE: `PVEAuditor`. Bramka: tylko odczyt. Sejf: tylko kolekcja `Agenci`. SSH: `ssh docker` (grupa `docker` w CT 101), `pve-op`, pasy 2–3 | Transkrypty `~/.claude/projects/**/*.jsonl`; dziennik zdarzeń `~/.local/state/homelab/zdarzenia.jsonl`; Langfuse (projekt „Agenci”); na `pve` `/var/log/pve-op.jsonl` i `/var/lib/claude-gate/decisions.jsonl`; CT 108 `/var/log/bramka/dostep.log`; po stronie GitHub i Linear |
| Nadzorca (`nadzorca.service`, HOM-341) | To samo konto `claude` (jednostka `User=claude`): GitHub, Linear, `bramka-token`, SSH; startuje sesje przez `handoff-par` | Jak sesje; sam czyta stan zadań i PR | `journalctl -u nadzorca`; zdarzenia `SESSION_STOPPED`, `OWNER_ASKED`, `TASK_SKIPPED` w dzienniku zdarzeń |
| Renowacja (`homelab-renowacja.service`, HOM-213) | Konto `claude`: `ssh pve-op`, `ssh docker`, `gh`, `~/.config/homelab/linear-token`, `~/.config/homelab/bramka-token`, `~/.config/homelab/openrouter-jev`; reszta `~/.config/homelab/` niewidoczna dla jednostki (HOM-587, [T1](#t1-role-w-ct-103-hom-587)) | Wdraża i wycofuje stosy `[apps]` po scaleniu niemajorowych PR-ów przez Renovate; komentuje PR, ustawia status commita, zamienia PR w szkic, otwiera PR wycofania (gałąź + `contents`). Sama nie scala | `/var/lib/homelab-renowacja`; `/var/log/pve-op.jsonl`; zdarzenia `DEPLOYED`, `ROLLED_BACK` |
| Higiena (`ct103-zadanie@higiena`, HOM-405) | Konto `claude`: GitHub `~/.config/homelab/github-etykiety.env` (`~/.config/gh` niewidoczne dla jednostki, HOM-1960), Linear, `ssh pve-op`, rejestr Orca | Odczyt PR, etykiety PR; tworzy zgłoszenia w Linear; nie wypycha kodu i nie scala | `journalctl -u ct103-zadanie@higiena`; zdarzenie `factory.hygiene.reported` |
| `pr-powiadomienia`, `pr-review` (CT 103) | Konto `claude`: GitHub PAT, Linear, `~/.config/homelab/ha-pr.webhook` | Odczyt PR, komentarz, etykiety; `automerge` scala | Zdarzenia `REVIEW_PASS`, `REVIEW_FAIL`, `PR_MERGED`, `MERGE_REFUSED` |
| Orca CT 104 (przebiegi: `homelab-pr`, `pr-review`, `host-op`, `agent-eval`) | Konto `dev`. GitHub PAT `ct104-orca` (`~dev/.config/gh/hosts.yml`); Linear `~/.config/homelab/linear-eval-comments` i `linear-eval-issues`; subskrypcja Claude `~/.claude/.credentials.json`; bramka `~dev/.config/homelab/bramka-token`; sejf `/home/dev/.config/homelab/sejf-agent/`; Paperless MCP `/opt/paperless/sekrety/mcp/ct104.token`; `pve-diag` przez bramkę (bez własnego tokenu PVE od HOM-1631) | GitHub: Actions Read dodane w HOM-490, Commit statuses zapis od HOM-660 (`pr-review` z CT 104); „check runs” są niedostępne dla tokenu fine-grained (403), CI przez `gh run list`; Linear: klucz oceny; PVE: `PVEAuditor`; brak SSH do `pve`, ASUS i CT 101; `host-op` woła `ssh pve-op` | `python3 .ai/platform/engine/orca/kod/rejestr.py runs`; `~dev/.local/state/jev-gate/decisions.jsonl`; zdarzenia `execution.orca_run.*` importowane do dziennika; Langfuse |
| Orca CT 104: kroki i terminale (`.ai/platform/engine/orca/kod/przebieg`, agenci Claude i Codex) | Konto `dev`, te same tokeny co w wierszu wyżej, plus: logowanie Codex `~dev/.codex/auth.json` (konto ChatGPT właściciela), token demona Orca `~dev/.orca/daemon/daemon-v62.token`; dostęp z laptopa: klucz SSH Host `ct104-orca` | Jak wyżej. Kroki Claude: bramka Jev i macierz akcji z ustawień zarządzanych; kroki Codex: ta sama bramka jako hook zarządzany `/etc/codex/requirements.toml`, piaskownica `workspace-write` bez sieci ([HOM-660](https://linear.app/pawel-linkshell-homelab/issue/HOM-660)) | Rejestr przebiegów `~dev/.local/state/homelab/orca-runs/<id>.json`; `~dev/.local/state/jev-gate/decisions.jsonl` (też kroki Codex, pole `tool`); `~dev/.orca/logs/daemon.log` |
| Jev (ocena poleceń i triage) | Klucze OpenRouter: CT 101 `/opt/poczta/sekrety/odsiew/openrouter-jev`, `pve:/etc/claude-gate/jev-key`, CT 103 `~/.config/homelab/openrouter-jev`; CT 104 `~dev/.config/homelab/openrouter-jev` (cztery osobne klucze, nazwy w [rejestrze](../../services/vaultwarden/kod/README.md#sekrety-i-sejf-bitwarden)) | Tylko wywołania modelu; limit kwoty na klucz (HOM-77) | Panel OpenRouter (zużycie klucza); `decisions.jsonl` na `pve` i w CT 104 |
| Agenci domenowi (`.ai/modules/*/agent/agent.yaml`, `.ai/platform/services/*/agent/agent.yaml`) | Brak własnej tożsamości: działają jako konto wykonawcy (`dev` w Orce, `claude` w sesji) | Profil w `agent.yaml` ogranicza narzędzia i ścieżki zapisu, ale nie tokeny | Przebieg Orca albo sesja; zdarzenia w dzienniku |
| Usługi `claude -p` w CT 101 (Paperless, odsiew, `pytania`) | Tokeny `claude setup-token` konta Max (od 3 grudnia 2026 r.; każda usługa ma własny token, kopie w plikach `*.max`; źródłem jest sejf, pliki zapisuje zadanie `tokeny-claude` w CT 103, HOM-1964): `/opt/paperless/sekrety/terminy/claude`, `/opt/poczta/sekrety/odsiew/claude`, `/opt/pytania/sekrety/claude` | `claude -p` bez narzędzi; `pytania` z limitem 30 pytań na dobę | `claude-koszty.jsonl` w `/opt/paperless/stan`, `/opt/poczta/stan`, `/opt/pytania/stan`; Langfuse (klucz `langfuse-ct101`) |
| Bramka podglądu (CT 108) | Własne dane usług w `/etc/bramka/bramka.env` (Immich `*.read`, konto Paperlessa `bramka`, `bramka@pve!podglad`, token HA użytkownika `bramka` bez administratora, wstrzymany; `HA_ADMIN_TOKEN` administratora HA tylko dla kontenera `ha-admin`); agenci wchodzą tokenem swojego hosta (`BRAMKA_TOKEN_CT103`, `BRAMKA_TOKEN_CT104`, ważny tylko z jego adresu; HOM-592), log zapisuje go w polu `agent` | Odczyt; jedyne drzwi zapisu to `ha-admin` (lista operacji HOM-354) | `/var/log/bramka/dostep.log`, `/var/log/bramka/ha-admin.log` |
| Hoststats i Homepage (nie agent, wzór) | Osobne klucze: `HOSTSTATS_GITHUB_TOKEN`, `HOSTSTATS_LINEAR_TOKEN`, `HOSTSTATS_PBS_TOKEN_*`, `HOMEPAGE_VAR_*` w CT 109 `/opt/homepage/.env` | Tylko odczyt (`PVEAuditor`, PBS `Audit`, `Pull requests: Read`) | Dzienniki usługi i API źródeł |

## Znaleziska i zadania naprawcze

| Nr | Znalezisko | Zadanie |
|---|---|---|
| T1 | CT 103: sesje, nadzorca, renowacja, `pr-powiadomienia` i `automerge` to jedno konto `claude`; każda rola czyta cały `~/.config/homelab/`, w tym klucze smart home i sejfu | [HOM-587](https://linear.app/pawel-linkshell-homelab/issue/HOM-587) |
| T2 | Jeden token GitHub dla wszystkich ról CT 103: odczyt, zapis i scalanie mają te same prawa. Propozycja podziału: [Podział tokenu GitHub w CT 103](#podział-tokenu-github-w-ct-103) | [HOM-588](https://linear.app/pawel-linkshell-homelab/issue/HOM-588) |
| T3 | Klucz Linear to klucz osobisty właściciela, wspólny dla ról; działania agentów wyglądają jak działania właściciela. Decyzja: aplikacja Linear dla agentów, opis w sekcji [„Linear: decyzja (T3)”](#linear-decyzja-t3); wdrożenie w [HOM-623](https://linear.app/pawel-linkshell-homelab/issue/HOM-623) | [HOM-589](https://linear.app/pawel-linkshell-homelab/issue/HOM-589) |
| T4 | Jeden klucz SSH CT 103 dla `ssh docker` (grupa `docker` = wszystkie `.env` stosów), `pve-op` i pasów 2–3. Sprawdzone: `pve-op` i pasy 2–3 mają osobne klucze; wspólny był klucz `ssh docker` (CT 101, bez ograniczeń) i `ssh krytyczne` (CT 109). Od 25.11 każdy CT ma osobny klucz z `from=` (HOM-624); stary klucz usuwany w [HOM-635](https://linear.app/pawel-linkshell-homelab/issue/HOM-635). Propozycja i plan wymiany: [klucze SSH agenta](../../../infra/compute/claude/kod/README.md#klucze-ssh-agenta-ct-103-osobny-klucz-na-drogę) | [HOM-590](https://linear.app/pawel-linkshell-homelab/issue/HOM-590), dalej [HOM-624](https://linear.app/pawel-linkshell-homelab/issue/HOM-624), [HOM-625](https://linear.app/pawel-linkshell-homelab/issue/HOM-625) |
| T5 | Ten sam token `claude setup-token` w Paperlessie i odsiewie (od 7.12 także w `pytania`). Poprawione 21.12.2026: każda usługa ma własny token (konto Max) we własnym wpisie sejfu; kopie `*.max` takie same jak aktywne pliki | [HOM-591](https://linear.app/pawel-linkshell-homelab/issue/HOM-591) |
| T6 | Sesje CT 103 i CT 104 używają tego samego konta subskrypcji | [HOM-591](https://linear.app/pawel-linkshell-homelab/issue/HOM-591) (część 2, decyzja właściciela) |
| T7 | Ten sam `BRAMKA_TOKEN` w CT 103 i CT 104; bramka nie rozróżnia agentów. Poprawione w repo: token na host, ważny tylko z jego adresu, nazwa w logu (pole `agent`); na rolę nie, bo role CT 103 dzielą konto (T1). Działa po ustawieniu tokenów przez właściciela | [HOM-592](https://linear.app/pawel-linkshell-homelab/issue/HOM-592) |
| T8 | Tokeny HA z prawami administratora: Speech-to-Phrase (widoczny w `docker inspect`) i `HA_ADMIN_TOKEN` bramki. Poprawione: `HA_ADMIN_TOKEN` ma wiersz w rejestrze; Speech-to-Phrase bez administratora nie działa (HA wymaga go do listy udostępnionych encji), ryzyko przyjęte przez właściciela 21.12.2026 ([HOM-619](https://linear.app/pawel-linkshell-homelab/issue/HOM-619)) | [HOM-593](https://linear.app/pawel-linkshell-homelab/issue/HOM-593) |
| T9 | Klucze OpenRouter Jev: rejestr wymieniał trzy miejsca, `.ai/platform/engine/jev/kod/README.md` dwa klucze; plik CT 104 nieopisany. Poprawione: oba opisy wymieniają cztery klucze z plikiem CT 104 | [HOM-594](https://linear.app/pawel-linkshell-homelab/issue/HOM-594) |
| T10 | Agenci domenowi i wszystkie przebiegi Orca dzielą konto `dev` i jego tokeny; profil nie ogranicza tokenów. Propozycja i log profilu: sekcja [Propozycja: tokeny zadań Orca](#propozycja-tokeny-zadań-orca-t10) | [HOM-595](https://linear.app/pawel-linkshell-homelab/issue/HOM-595) |

### T1: role w CT 103 (HOM-587)

**Decyzja.** Bez nowych kont OS na razie. Role uruchamiane przez systemd dostają własny widok sekretów: jednostka zastępuje `~/.config/homelab/` pustym katalogiem i wpina tylko pliki z listy dozwolonych (`TemporaryFileSystem=` + `BindReadOnlyPaths=`). Nowy sekret jest dla takiej roli niewidoczny, dopóki ktoś go nie dopisze. Sesje interaktywne i w tle zostają z pełnym `~/.config/homelab/`, bo robią zadania z każdej dziedziny.

| Rola | Widzi | Ukryte | Stan |
|---|---|---|---|
| Renowacja, smoke, drift, sprzątanie (`.ai/platform/services/smoke/kod/homelab-*.service`) | `bramka-token`, `linear-token`, `openrouter-jev`, `gh`, `~/.ssh/` | Reszta `~/.config/homelab/` (m.in. `smart-home/`, `sejf-agent/`, `e2e/`, `pve-token`, `finanse.json`) | Etap 1 (HOM-587) |
| Nadzorca, `pr-powiadomienia` | Wszystko | Nic | Etap 2: oba startują sesje (`handoff-par`), a sesja dziedziczy przestrzeń nazw jednostki. Najpierw start sesji poza jednostką (np. `systemd-run --user`), potem ukrycie kluczy smart home i sejfu |
| `ct103-zadanie@` | Wszystko | Nic | Etap 3: ukrycie per zadanie w drop-inach `ct103-zadanie@<zadanie>.service.d/` |
| Sesje (`claude`, `handoff`, `automerge`) | Wszystko | Nic | Bez zmian; zakres sesji ograniczają tokeny z T2–T4 |

**Kolejność wdrożenia.** (1) Scalenie PR z jednostkami smoke (klasa C, właściciel). (2) `ssh pve-op deploy smoke`. (3) Sprawdzenie: następny przebieg `homelab-smoke` i `homelab-renowacja` kończy się sukcesem; `systemctl show -p TemporaryFileSystem -p BindReadOnlyPaths homelab-renowacja`. (4) Etapy 2 i 3 jako osobne zadania. Zapora CT 103 bez zmian ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)).

**Ślad w logu.** Lista dozwolonych plików nie mówi, która rola użyła tokena. Rozróżnienie po stronie GitHub i Linear dają osobne tokeny ról (T2, T3); do tego czasu rolę pokazuje dziennik jednostki (`journalctl -u <jednostka>`).

### Linear: decyzja (T3)

Sprawdzone 25 listopada 2026 r. (zapytanie `viewer` kluczem z CT 103, bez czytania wartości): klucz `~/.config/homelab/linear-token` zwraca konto właściciela (`app: false`). W Linearze każdy klucz API jest kluczem osobistym, więc dotyczy to też kluczy `odsiew` (CT 101) i `linear-eval` (CT 104, dziś `linear-eval-comments` i `linear-eval-issues`): są osobne, ale też działają jako właściciel.

**Decyzja: jedna aplikacja OAuth Lineara „Agenci homelab” z autoryzacją `actor=app`, nie osobne konto i nie kolejne klucze osobiste.**

- Rozróżnialny autor: komentarze i zgłoszenia mają autora „Agenci homelab”, nie właściciela. Aplikacja nie zajmuje miejsca użytkownika w planie.
- Rola w podpisie: przy zapisie `.ai/platform/engine/pr-flow/kod/linear` z tokenem aplikacji podaje `createAsUser`: „Sesja” (domyślnie), „Nadzorca”, „Renowacja”, „pr-powiadomienia” albo „Higiena”. Osobny klucz na rolę w CT 103 nic by nie dał, bo wszystkie role działają jako jedno konto OS `claude` i czytają ten sam katalog (T1, [HOM-587](https://linear.app/pawel-linkshell-homelab/issue/HOM-587)); gdy role dostaną osobne konta OS, dostaną też osobne tokeny tej samej aplikacji.
- Zakres: `read,write` (bez `admin`), tylko zespół HOM.
- Token (HOM-623): aplikacja loguje się swoim ID i sekretem (`client_credentials`). Token działa 30 dni i nie ma odświeżania, więc zadanie `linear-token` w CT 103 pobiera nowy co poniedziałek o 6:20, sprawdza, że to token aplikacji, i podmienia `~/.config/homelab/linear-token`. Błąd zostawia stary token i daje powiadomienie na iPhone'a. Dopóki w CT 103 nie ma plików `linear-aplikacja-id` i `linear-aplikacja-sekret`, zadanie nic nie robi i działa klucz osobisty.
- Aplikacji nie da się przypisać zadania, dlatego `--assignee me` z jej tokenem oznacza właściciela (jedynego aktywnego administratora, który nie jest aplikacją).
- Powrót do klucza osobistego: usuń w CT 103 oba pliki `linear-aplikacja-*`, potem `sekret pobierz 'Token Linear — agent CT 103' ~/.config/homelab/linear-token`. Działa, dopóki klucz `claude-ct103` istnieje w Linearze.
- CT 101 (`odsiew`) i CT 104 (`linear-eval-comments`, `linear-eval-issues`) przechodzą na tę samą aplikację w drugim kroku, każdy z własnym tokenem; do tego czasu zostają przy swoich kluczach.
- Osobne konto użytkownika odrzucone: zajmuje miejsce w planie, wymaga drugiego adresu e-mail i hasła, a jego klucz nadal byłby jednym kluczem dla wszystkich ról.

**Konektor claude.ai Linear w sesjach:** działa przez OAuth konta właściciela, więc zapis przez niego też wygląda jak działanie właściciela. Klucz pokrywa wszystko, czego sesje potrzebują (`.ai/platform/engine/pr-flow/kod/linear`, także `gql`); konektor jest potrzebny tylko do odczytu obrazów i załączników (`extract_images`, `get_attachment`). Ocena: zostaje tylko do odczytu, a jego narzędzia zapisu (`save_*`, `delete_*`, `create_*`) są od HOM-1914 na liście zabronionych.

### Luki w rejestrze

Uzupełnione w [HOM-596](https://linear.app/pawel-linkshell-homelab/issue/HOM-596): [rejestr sekretów](../../services/vaultwarden/kod/README.md#rejestr-sekretów-homelabu) ma wiersze dla GitHub PAT CT 104 i tokenu `pve-diag` w CT 104 (token usunięty w HOM-1631); klucz OpenRouter w CT 104 (`~dev/.config/homelab/openrouter-jev`, w audycie „plik `jev-gate`”, nazwa `jev-ct104-agenci`) opisał HOM-594, a `HA_ADMIN_TOKEN` bramki HOM-593. Klucze `~/.config/homelab/smart-home/withings-*` w CT 103 to osobna aplikacja Withings (`homelab-inwentarz`), nie `homelab-zdrowie`; dziś tych plików nie ma.

### Sprawdzone, bez zadania

- Osobny klucz na źródło: Langfuse (`langfuse-ct103`, `langfuse-orca`, `langfuse-ct101`), Paperless MCP (`ct103.token`, `ct104.token`), hoststats, Homepage; to wzór dla zadań T1–T10.
- `TS_AUTHKEY` sidecarów Tailscale: jednorazowe logowanie węzła, bez zastosowania po dołączeniu; `tag:usluga` dzieli pięć węzłów usług, nie agentów.
- Klucze zdrowia (Withings, Garmin) i poczty: tylko dla usług w CT 101, agent czyta je przez `sekret pobierz` i nie trzyma.
- Subskrypcja Claude w CT 103 i CT 104: wiersz T6 czeka na decyzję właściciela, bo konto subskrypcji jest jedno.
- Konto Claude od 3 grudnia 2026 r. ([HOM-849](https://linear.app/pawel-linkshell-homelab/issue/HOM-849)): wszyscy (laptop, CT 103, CT 104, usługi CT 101) używają konta właściciela w planie Max 5x; drugie konto w planie Pro zostaje do przełączenia. To dalej jedno konto dla wszystkich, więc T6 bez zmian. Gdzie leży które logowanie i jak się przełączyć: [rejestr sekretów, „Konto Claude”](../../services/vaultwarden/kod/README.md#konto-claude-pro-i-max). Logowanie konta w Orca leży w `~/.orca/claude-profiles/<id>/home/.credentials.json`, poza `~/.claude`; bramka Jev blokuje agentom ten katalog (poza pamięcią w `<id>/home/projects/`) i każdy plik `.credentials.json`.

## Propozycja: tokeny zadań Orca (T10)

Zadanie [HOM-595](https://linear.app/pawel-linkshell-homelab/issue/HOM-595). Mapa profili jest w pliku [`.ai/orca/tozsamosci.yaml`](../../../orca/tozsamosci.yaml); to jedyne miejsce tej listy. Dziś każdy przebieg to konto `dev` ze wszystkimi tokenami, więc kolumna „Tokeny” to stan docelowy.

| Profil | Zadania Orca | Tokeny (docelowo) | Czego nie dostaje |
|---|---|---|---|
| `recenzent` | `pr-review` | nowy GitHub PAT tylko do odczytu (`gh-odczyt-ct104`: Contents, Pull requests, Actions, Commit statuses: Read), klucz Jev, subskrypcja | zapisu GitHub, Linear, bramki, sejfu, `pve-diag`, Paperless |
| `ocena` | `agent-eval`, `agent-eval-rfc`, `higiena`, `graf-proba` | `gh-odczyt-ct104`, `pve-diag`, `linear-eval-comments`, `linear-eval-issues`, klucz Jev, subskrypcja | zapisu GitHub, bramki, sejfu, Paperless |
| `diagnoza` | `pve-diagnoza`, `host-op` | `pve-diag`, klucz Jev, subskrypcja (`host-op` wykonuje operację przez `ssh pve-op`, sprawdzaną na `pve`) | GitHub, Linear, bramki, sejfu, Paperless |
| `zmiana` | `homelab-pr`, `quick-task` | `gh-ct104-orca` (zapis gałęzi i PR), klucz Jev, subskrypcja | Linear, bramki, sejfu, `pve-diag`, Paperless, chyba że doda je agent domeny |
| `agent/<usługa>`, `domena/<domena>` | `homelab-pr` z `Obszar:` albo ścieżkami jednej usługi w treści zadania | `zmiana` + tylko własne dodatki z `dodatki` (np. `agent/paperless`: Paperless MCP i bramka; `domena/home`: bramka; agenci `pve`, `pbs`, `nightly-backup`, `pve-op`: `pve-diag`) | kluczy innych domen |
| `inny` | zadanie spoza listy (próby, `(planned)`) | nic ponad subskrypcję | wszystkiego innego |

Sejf (`sejf-agent-ct104`) nie trafia do żadnego profilu: żadne zadanie Orca go nie używa. Do usunięcia z CT 104 po potwierdzeniu w kroku 2.

### Kroki wdrożenia

1. **Log tożsamości (zrobione w HOM-595).** Każde zdarzenie `execution.orca_run.*` i `execution.orca_pr.linked` w dzienniku ma pola `konto` (dziś zawsze `dev`), `profil` i `tokeny_rozdzielone` (dziś `false`). Sprawdzenie: `zdarzenie historia` albo `zdarzenia-hostow orca --dry-run`. Starsze przebiegi, zaimportowane przed zmianą, tych pól nie mają.
2. **Pliki tokenów per profil.** Tokeny w CT 104 przenieść do `~dev/.config/homelab/profile/<profil>/`; właściciel tworzy `gh-odczyt-ct104`. Bez zmian w Orce nic to jeszcze nie ogranicza, ale porządkuje pliki.
3. **Osobne konta OS.** Konta `orca-recenzent`, `orca-diagnoza`, `orca-zmiana` w CT 104; każde czyta tylko swój katalog. Orca uruchamia wszystkie kroki jako konto usługi `orcad.service` (`dev`), więc potrzebny jest opakowujący skrypt kroku (`sudo -u <konto>` z listą w `sudoers`) albo osobny serwer na profil. Po wdrożeniu profilu `tokeny_rozdzielone: true` w `tozsamosci.yaml` i zdarzenia pokażą to od razu.
4. **Osobny `BRAMKA_TOKEN` per profil** razem z [HOM-592](https://linear.app/pawel-linkshell-homelab/issue/HOM-592), żeby log bramki rozróżniał agentów.

Poza zakresem audytu: tworzenie tokenów (robi właściciel po zadaniach naprawczych) i zapora CT 103/104 ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)).

## Podział tokenu GitHub w CT 103

Zadanie [HOM-588](https://linear.app/pawel-linkshell-homelab/issue/HOM-588), wiersz T2. Stan 25 listopada 2026 r.

**Dziś:** jeden fine-grained PAT w `~/.config/gh/hosts.yml`, tylko repo `homelab`, wygasa 4 lutego 2027 r. Sprawdzone zapytaniami tylko do odczytu (bez czytania wartości): działa odczyt kodu, PR, Actions i statusów commitów; GitHub odmawia (403) dla Issues, Deployments, sekretów Actions, webhooków i ochrony gałęzi. Brak uprawnienia Workflows jest celowy (`CLAUDE.md`). Uprawnień zapisu nie sprawdzano próbnym zapisem; wynikają z tego, co robią role.

**Kto czego używa** (wywołania `gh` w kodzie):

| Rola | Co robi w GitHubie | Token |
|---|---|---|
| `task-cost` (timer) | `gh pr list --state merged` | odczyt |
| `macierz zapisz-stan` (timer `ct103-zadanie@macierz-stan`) | `gh pr list --json files` | odczyt |
| `porzadek` modułu `linear` (timer `ct103-zadanie@linear`) | `gh pr list`, lista gałęzi (GraphQL) | odczyt |
| macierz w ticku nadzorcy | `gh pr list --json files` | zapis (decyzja niżej, HOM-1960) |
| Sesje CT 103 (`handoff`, `handoff-par`, w tym sesje startowane przez nadzorcę) | `git push`, `gh pr create/edit/ready/comment`, `gh run list/watch` | zapis |
| `pr-powiadomienia` | komentarze, `gh pr ready`, scalenie `origin/main` w gałąź PR i push | zapis |
| `pr-review` | komentarz z werdyktem | zapis |
| Renowacja | komentarz, status commita, PR w szkic, gałąź i PR wycofania | zapis |
| `higiena` (timer `ct103-zadanie@higiena`) | `gh pr list`, etykiety PR (`pr-etykiety --uzgodnij`) | etykiety |
| `automerge` | `gh pr merge --squash --match-head-commit` | zapis |

**Decyzja ([HOM-626](https://linear.app/pawel-linkshell-homelab/issue/HOM-626), 21.12.2026; trzeci token: [HOM-1960](https://linear.app/pawel-linkshell-homelab/issue/HOM-1960)):** trzy fine-grained PAT, każdy tylko na repo `homelab`, bez Workflows, Issues i Administration. Osobny token `automerge` (`github-automerge.env`) odrzucony: GitHub nie ma prawa „tylko scal”, więc taki token ma te same prawa co token zapisu; granicę daje reguła gałęzi `main` z wymaganym statusem `merge-guard` ([merge-settings](../../decisions/merge-settings.md)).

| Token (wpis w sejfie) | Uprawnienia repo | Plik w CT 103 | Kto |
|---|---|---|---|
| `Token GitHub — odczyt CT 103` | Metadata: Read, Pull requests: Read | `~/.config/homelab/github-odczyt.env` (`GH_TOKEN=`) | `task-cost`, `ct103-zadanie@macierz-stan`, `ct103-zadanie@linear` |
| `Token GitHub — etykiety CT 103` | Metadata: Read, Pull requests: Read and write | `~/.config/homelab/github-etykiety.env` (`GH_TOKEN=`) | `ct103-zadanie@higiena` |
| `Token GitHub — agent CT 103` (obecny, zawężony) | Metadata: Read, Contents: Read and write, Pull requests: Read and write, Commit statuses: Read and write, Actions: Read | `~/.config/gh/hosts.yml` | sesje, `pr-powiadomienia`, `pr-review`, renowacja, nadzorca, `automerge` |

**Decyzja dla pozostałych ról ([HOM-1960](https://linear.app/pawel-linkshell-homelab/issue/HOM-1960), 25.12.2026):**

| Rola | Decyzja | Dlaczego |
|---|---|---|
| `ct103-zadanie@higiena` | Węższy token `github-etykiety.env`, `~/.config/gh` ukryte | Zadanie czyta PR i zmienia ich etykiety; GitHub przyjmuje do tego `Pull requests: write`. Bez `Contents` nie wypchnie kodu ani nie scali PR. Zadanie nie startuje sesji w CT 103 (model pracuje w Orca, CT 104), więc nikt nie dziedziczy jego środowiska. Zostaje ryzyko: ten token może pisać komentarze w PR, bo GitHub nie ma prawa „tylko etykiety” |
| macierz w ticku nadzorcy | Zostaje na tokenie zapisu | Nadzorca startuje sesje, które muszą wypychać gałęzie i otwierać PR, a one dziedziczą jego środowisko i widok plików. Nawet po przeniesieniu startu sesji poza jednostkę nadzorca nadal może uruchomić sesję z pełnym zapisem, więc ukrycie tokenu w ticku niczego nie chroni. Sama macierz wykonuje jedno stałe zapytanie `gh pr list`; ta sama macierz z timera (`macierz-stan`) ma już token odczytu |
| token w `hosts.yml` | Zostaje tokenem zapisu o zakresie z tabeli wyżej | Używają go tylko role, które piszą kod, komentarze lub statusy (tabela „Kto czego używa”). Sesje, `pr-review` i `automerge` działają na jednym koncie `claude` i czytają ten sam plik, więc osobne tokeny rozdzieliłyby je dopiero z osobnymi kontami OS (T1). Granicą dla `main` jest wymagany status `merge-guard` |

Ograniczenia, które trzeba znać:

- Sam token odczytu nic nie chroni, dopóki jednostka widzi `~/.config/gh/hosts.yml` (ten sam użytkownik `claude`). Jednostki z węższym tokenem mają więc `InaccessiblePaths=/home/claude/.config/gh`, a `GH_CONFIG_DIR` wskazuje nieistniejący katalog: `gh` z nieczytelnym `config.yml` kończy się błędem, zanim użyje `GH_TOKEN`.
- `gh` bierze `GH_TOKEN` przed `hosts.yml`, więc proces z `GH_TOKEN` z pliku odczytu nie zapisze nic nawet przez pomyłkę.

**Tworzenie i przeniesienie:**

1. Właściciel tworzy token w GitHubie: <https://github.com/settings/personal-access-tokens/new>, „Only select repositories” → `homelab`, uprawnienia z tabeli, data wygaśnięcia jak dziś.
2. Wszystkie trzy tokeny to dostęp samego agenta, więc żaden nie trafia do kolekcji `Agenci` ([sejf `Agenci`](../../services/vaultwarden/kod/README.md#sejf-agenci), HOM-134; karta `secrets`): skrypt `sekret` ich nie przenosi. Właściciel zapisuje je w CT 103 sam, bez pokazywania wartości (token agenta wymieniać, gdy żadna sesja nie pracuje, bo `gh auth login` nadpisuje `hosts.yml`):

```bash
read -rs T && (umask 077 && printf 'GH_TOKEN=%s\n' "$T" > /home/claude/.config/homelab/github-odczyt.env) && unset T
read -rs T && (umask 077 && printf 'GH_TOKEN=%s\n' "$T" > /home/claude/.config/homelab/github-etykiety.env) && unset T
read -rs T && printf '%s\n' "$T" | gh auth login --with-token && unset T && gh auth status
```

3. Agent wdraża jednostki z węższym tokenem (drop-iny `ct103-zadanie-macierz-stan.conf`, `ct103-zadanie-linear.conf` i `ct103-zadanie-higiena.conf` komponentu `claude`, `task-cost.service` komponentu `tokens`) dopiero, gdy pliki `github-odczyt.env` i `github-etykiety.env` istnieją: bez swojego pliku `EnvironmentFile=` zatrzymuje jednostkę. Potem sprawdza każdą rolę jednym wywołaniem; potem właściciel usuwa stary token w GitHubie.
