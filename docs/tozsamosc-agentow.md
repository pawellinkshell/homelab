# Tożsamość agentów: kto ma który token

> **Stan:** 24 listopada 2026 r. Audyt: [HOM-576](https://linear.app/pawel-linkshell-homelab/issue/HOM-576). Tabela opiera się na [rejestrze sekretów](sekrety.md#rejestr-sekretow), kartach usług i plikach `deploy/`. Tylko nazwy tokenów i ścieżki, **bez wartości**; nic nie czytano z plików sekretów.

Zasada z rejestru: każda usługa ma własny token z najmniejszymi uprawnieniami. Audyt sprawdza, czy to samo dotyczy agentów, czyli sesji, nadzorcy, renowacji, Cezara i agentów domenowych.

## Wniosek

Osobną tożsamość mają usługi (Homepage, hoststats, Paperless MCP, Langfuse, bramka podglądu). Agenci jej nie mają: **wszystkie role w CT 103 działają jako jedno konto `claude`, a wszystkie przebiegi Cezara w CT 104 jako jedno konto `dev`**. Różnią się zasadami i profilami (`agent.yaml`, `CLAUDE.md`), nie tokenami. Znaleziono 10 miejsc ze wspólnym tokenem albo zbyt szerokim uprawnieniem; każde ma zadanie naprawcze (kolumna „Zadanie”).

## Tabela agentów

| Agent | Konto i token (nazwa, ścieżka) | Uprawnienia | Gdzie jest log użycia |
|---|---|---|---|
| Sesje CT 103 (interaktywne i w tle, `handoff`, `automerge`) | Konto OS `claude`. GitHub: `~/.config/gh/hosts.yml`; Linear: `~/.config/homelab/linear-token`; subskrypcja Claude: `~/.claude/.credentials.json`; SSH: `~/.ssh/`; bramka: `~/.config/homelab/bramka-token`; PVE: `~/.config/homelab/pve-token`; Cezar: `~/.config/homelab/cezar-api`; sejf: `~/.config/homelab/sejf-agent/`; Langfuse: `~/.config/homelab/langfuse-ct103`; klucze smart home: `~/.config/homelab/smart-home/` | GitHub: fine-grained PAT, repo `homelab`, bez Workflows. Linear: klucz osobisty właściciela. PVE: `PVEAuditor`. Bramka: tylko odczyt. Sejf: tylko kolekcja `Agenci`. SSH: `ssh docker` (grupa `docker` w CT 101), `pve-op`, pasy 2–3 | Transkrypty `~/.claude/projects/**/*.jsonl`; dziennik zdarzeń `~/.local/state/homelab/zdarzenia.jsonl`; Langfuse (projekt „Agenci”); na `pve` `/var/log/pve-op.jsonl` i `/var/lib/claude-gate/decisions.jsonl`; CT 108 `/var/log/bramka/dostep.log`; po stronie GitHub i Linear |
| Nadzorca (`nadzorca.service`, HOM-341) | To samo konto `claude` (jednostka `User=claude`): GitHub, Linear, `bramka-token`, SSH; startuje sesje przez `handoff-par` | Jak sesje; sam czyta stan zadań i PR | `journalctl -u nadzorca`; zdarzenia `SESSION_STOPPED`, `OWNER_ASKED`, `TASK_SKIPPED` w dzienniku zdarzeń |
| Renowacja (`homelab-renowacja.service`, HOM-213) | Konto `claude`: `ssh pve-op`, `ssh docker`, `gh`, `~/.config/homelab/linear-token`, `~/.config/homelab/bramka-token`, `~/.config/homelab/openrouter-jev`; reszta `~/.config/homelab/` niewidoczna dla jednostki (HOM-587, [T1](#t1-role-w-ct-103-hom-587)) | Wdraża i wycofuje stosy `[apps]`, scala niemajorowe PR-y Renovate | `/var/lib/homelab-renowacja`; `/var/log/pve-op.jsonl`; zdarzenia `DEPLOYED`, `ROLLED_BACK` |
| `pr-powiadomienia`, `pr-review` (CT 103) | Konto `claude`: GitHub PAT, Linear, `~/.config/homelab/ha-pr.webhook` | Odczyt PR, komentarz, etykiety; `automerge` scala | Zdarzenia `REVIEW_PASS`, `REVIEW_FAIL`, `PR_MERGED`, `MERGE_REFUSED` |
| Cezar CT 104 (przebiegi: `homelab-pr`, `pr-review`, `host-op`, `agent-eval`) | Konto `dev`. GitHub PAT `ct104-cezar` (`~dev/.config/gh/hosts.yml`); Linear `~/.config/homelab/linear-eval`; subskrypcja Claude `~/.claude/.credentials.json`; bramka `~dev/.config/homelab/bramka-token`; sejf `/home/dev/.config/homelab/sejf-agent/`; Paperless MCP `/opt/paperless/sekrety/mcp/ct104.token`; Langfuse `~/.config/homelab/langfuse-cezar` (plik w CT 103); token `pve-diag` | GitHub: Actions Read i Commit statuses Read dodane w HOM-490; Linear: klucz oceny; PVE: `PVEAuditor`; brak SSH do `pve`, ASUS i CT 101; `host-op` woła `ssh pve-op` | `cezar-api GET /runs`; `~dev/.local/state/jev-gate/decisions.jsonl`; zdarzenia `execution.cezar_run.*` importowane do dziennika; Langfuse |
| Jev (ocena poleceń i triage) | Klucze OpenRouter: CT 101 `/opt/poczta/sekrety/odsiew/openrouter-jev`, `pve:/etc/claude-gate/jev-key`, CT 103 `~/.config/homelab/openrouter-jev`; CT 104 `~dev/.config/homelab/openrouter-jev` (cztery osobne klucze, nazwy w [rejestrze](sekrety.md)) | Tylko wywołania modelu; limit kwoty na klucz (HOM-77) | Panel OpenRouter (zużycie klucza); `decisions.jsonl` na `pve` i w CT 104 |
| Agenci domenowi (`.ai/cezar/services/*/agent.yaml`) | Brak własnej tożsamości: działają jako konto wykonawcy (`dev` w Cezarze, `claude` w sesji) | Profil w `agent.yaml` ogranicza narzędzia i ścieżki zapisu, ale nie tokeny | Przebieg Cezara albo sesja; zdarzenia w dzienniku |
| Usługi `claude -p` w CT 101 (Paperless, odsiew, `pytania`) | Tokeny `claude setup-token`: `/opt/paperless/sekrety/terminy/claude`, `/opt/poczta/sekrety/odsiew/claude`, `/opt/pytania/sekrety/claude` | `claude -p` bez narzędzi; `pytania` z limitem 30 pytań na dobę | `claude-koszty.jsonl` w `/opt/paperless/stan`, `/opt/poczta/stan`, `/opt/pytania/stan`; Langfuse (klucz `langfuse-ct101`) |
| Bramka podglądu (CT 108) | Własne dane usług w `/etc/bramka/bramka.env` (Immich `*.read`, konto Paperlessa `bramka`, `bramka@pve!podglad`, token HA użytkownika `bramka` bez administratora, wstrzymany; `HA_ADMIN_TOKEN` administratora HA tylko dla kontenera `ha-admin`); agenci wchodzą tokenem `BRAMKA_TOKEN` | Odczyt; jedyne drzwi zapisu to `ha-admin` (lista operacji HOM-354) | `/var/log/bramka/dostep.log`, `/var/log/bramka/ha-admin.log` |
| Hoststats i Homepage (nie agent, wzór) | Osobne klucze: `HOSTSTATS_GITHUB_TOKEN`, `HOSTSTATS_LINEAR_TOKEN`, `HOSTSTATS_PBS_TOKEN_*`, `HOMEPAGE_VAR_*` w CT 109 `/opt/homepage/.env` | Tylko odczyt (`PVEAuditor`, PBS `Audit`, `Pull requests: Read`) | Dzienniki usługi i API źródeł |

## Znaleziska i zadania naprawcze

| Nr | Znalezisko | Zadanie |
|---|---|---|
| T1 | CT 103: sesje, nadzorca, renowacja, `pr-powiadomienia` i `automerge` to jedno konto `claude`; każda rola czyta cały `~/.config/homelab/`, w tym klucze smart home i sejfu | [HOM-587](https://linear.app/pawel-linkshell-homelab/issue/HOM-587) |
| T2 | Jeden token GitHub dla wszystkich ról CT 103: odczyt, zapis i scalanie mają te same prawa | [HOM-588](https://linear.app/pawel-linkshell-homelab/issue/HOM-588) |
| T3 | Klucz Linear to klucz osobisty właściciela, wspólny dla ról; działania agentów wyglądają jak działania właściciela. Decyzja: aplikacja Linear dla agentów, opis w sekcji [„Linear: decyzja (T3)”](#linear-decyzja-t3); wdrożenie w [HOM-623](https://linear.app/pawel-linkshell-homelab/issue/HOM-623) | [HOM-589](https://linear.app/pawel-linkshell-homelab/issue/HOM-589) |
| T4 | Jeden klucz SSH CT 103 dla `ssh docker` (grupa `docker` = wszystkie `.env` stosów), `pve-op` i pasów 2–3 | [HOM-590](https://linear.app/pawel-linkshell-homelab/issue/HOM-590) |
| T5 | Ten sam token `claude setup-token` w Paperlessie i odsiewie | [HOM-591](https://linear.app/pawel-linkshell-homelab/issue/HOM-591) |
| T6 | Sesje CT 103 i CT 104 używają tego samego konta subskrypcji | [HOM-591](https://linear.app/pawel-linkshell-homelab/issue/HOM-591) (część 2, decyzja właściciela) |
| T7 | Ten sam `BRAMKA_TOKEN` w CT 103 i CT 104; bramka nie rozróżnia agentów | [HOM-592](https://linear.app/pawel-linkshell-homelab/issue/HOM-592) |
| T8 | Tokeny HA z prawami administratora: Speech-to-Phrase (widoczny w `docker inspect`) i `HA_ADMIN_TOKEN` bramki. Poprawione: `HA_ADMIN_TOKEN` ma wiersz w rejestrze; Speech-to-Phrase bez administratora nie działa (HA wymaga go do listy udostępnionych encji), decyzja o ryzyku w [HOM-619](https://linear.app/pawel-linkshell-homelab/issue/HOM-619) | [HOM-593](https://linear.app/pawel-linkshell-homelab/issue/HOM-593) |
| T9 | Klucze OpenRouter Jev: rejestr wymieniał trzy miejsca, `docs/jev.md` dwa klucze; plik CT 104 nieopisany. Poprawione: oba opisy wymieniają cztery klucze z plikiem CT 104 | [HOM-594](https://linear.app/pawel-linkshell-homelab/issue/HOM-594) |
| T10 | Agenci domenowi i wszystkie przebiegi Cezara dzielą konto `dev` i jego tokeny; profil nie ogranicza tokenów | [HOM-595](https://linear.app/pawel-linkshell-homelab/issue/HOM-595) |

### T1: role w CT 103 (HOM-587)

**Decyzja.** Bez nowych kont OS na razie. Role uruchamiane przez systemd dostają własny widok sekretów: jednostka zastępuje `~/.config/homelab/` pustym katalogiem i wpina tylko pliki z listy dozwolonych (`TemporaryFileSystem=` + `BindReadOnlyPaths=`). Nowy sekret jest dla takiej roli niewidoczny, dopóki ktoś go nie dopisze. Sesje interaktywne i w tle zostają z pełnym `~/.config/homelab/`, bo robią zadania z każdej dziedziny.

| Rola | Widzi | Ukryte | Stan |
|---|---|---|---|
| Renowacja, smoke, drift, sprzątanie (`deploy/smoke/homelab-*.service`) | `bramka-token`, `linear-token`, `openrouter-jev`, `gh`, `~/.ssh/` | Reszta `~/.config/homelab/` (m.in. `smart-home/`, `sejf-agent/`, `e2e/`, `pve-token`, `cezar-api`, `finanse.json`) | Etap 1 (HOM-587) |
| Nadzorca, `pr-powiadomienia` | Wszystko | Nic | Etap 2: oba startują sesje (`handoff-par`), a sesja dziedziczy przestrzeń nazw jednostki. Najpierw start sesji poza jednostką (np. `systemd-run --user`), potem ukrycie kluczy smart home i sejfu |
| `ct103-zadanie@` | Wszystko | Nic | Etap 3: ukrycie per zadanie w drop-inach `ct103-zadanie@<zadanie>.service.d/` |
| Sesje (`claude`, `handoff`, `automerge`) | Wszystko | Nic | Bez zmian; zakres sesji ograniczają tokeny z T2–T4 |

**Kolejność wdrożenia.** (1) Scalenie PR z jednostkami smoke (klasa C, właściciel). (2) `ssh pve-op deploy smoke`. (3) Sprawdzenie: następny przebieg `homelab-smoke` i `homelab-renowacja` kończy się sukcesem; `systemctl show -p TemporaryFileSystem -p BindReadOnlyPaths homelab-renowacja`. (4) Etapy 2 i 3 jako osobne zadania. Zapora CT 103 bez zmian ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)).

**Ślad w logu.** Lista dozwolonych plików nie mówi, która rola użyła tokena. Rozróżnienie po stronie GitHub i Linear dają osobne tokeny ról (T2, T3); do tego czasu rolę pokazuje dziennik jednostki (`journalctl -u <jednostka>`).

### Linear: decyzja (T3)

Sprawdzone 25 listopada 2026 r. (zapytanie `viewer` kluczem z CT 103, bez czytania wartości): klucz `~/.config/homelab/linear-token` zwraca konto właściciela (`app: false`). W Linearze każdy klucz API jest kluczem osobistym, więc dotyczy to też kluczy `odsiew` (CT 101) i `linear-eval` (CT 104): są osobne, ale też działają jako właściciel.

**Decyzja: jedna aplikacja OAuth Lineara „Agenci homelab” z autoryzacją `actor=app`, nie osobne konto i nie kolejne klucze osobiste.**

- Rozróżnialny autor: komentarze i zgłoszenia mają autora „Agenci homelab”, nie właściciela. Aplikacja nie zajmuje miejsca użytkownika w planie.
- Rola w podpisie: przy zapisie `scripts/agent/linear` będzie podawać `createAsUser` (np. „Sesja CT 103”, „Nadzorca”, „Renowacja”, „pr-powiadomienia”). Osobny klucz na rolę w CT 103 nic by nie dał, bo wszystkie role działają jako jedno konto OS `claude` i czytają ten sam katalog (T1, [HOM-587](https://linear.app/pawel-linkshell-homelab/issue/HOM-587)); gdy role dostaną osobne konta OS, dostaną też osobne tokeny tej samej aplikacji.
- Zakres: `read,write` (bez `admin`), tylko zespół HOM.
- CT 101 (`odsiew`) i CT 104 (`linear-eval`) przechodzą na tę samą aplikację w drugim kroku, każdy z własnym tokenem; do tego czasu zostają przy swoich kluczach.
- Osobne konto użytkownika odrzucone: zajmuje miejsce w planie, wymaga drugiego adresu e-mail i hasła, a jego klucz nadal byłby jednym kluczem dla wszystkich ról.

**Konektor claude.ai Linear w sesjach:** działa przez OAuth konta właściciela, więc zapis przez niego też wygląda jak działanie właściciela. Klucz pokrywa wszystko, czego sesje potrzebują (`scripts/agent/linear`, także `gql`); konektor jest potrzebny tylko do odczytu obrazów i załączników (`extract_images`, `get_attachment`). Ocena: zostaje tylko do odczytu, a jego narzędzia zapisu (`save_*`, `delete_*`, `create_*`) trafiają na listę zabronionych w ustawieniach sesji CT 103 po wdrożeniu aplikacji (zmiana `.claude/**`, scala właściciel).

### Luki w rejestrze

W [rejestrze sekretów](sekrety.md#rejestr-sekretow) brakuje wierszy dla: GitHub PAT CT 104 (`~dev/.config/gh/hosts.yml`), tokenu `pve-diag` w CT 104 i klucza OpenRouter `jev-gate` w CT 104 (`HA_ADMIN_TOKEN` bramki dopisany w HOM-593). Niepotwierdzone jest też, czy `~/.config/homelab/smart-home/withings-*` to ta sama aplikacja Withings co `homelab-zdrowie`. Zadanie: [HOM-596](https://linear.app/pawel-linkshell-homelab/issue/HOM-596).

### Sprawdzone, bez zadania

- Osobny klucz na źródło: Langfuse (`langfuse-ct103`, `langfuse-cezar`, `langfuse-ct101`), Paperless MCP (`ct103.token`, `ct104.token`), hoststats, Homepage; to wzór dla zadań T1–T10.
- `TS_AUTHKEY` sidecarów Tailscale: jednorazowe logowanie węzła, bez zastosowania po dołączeniu; `tag:usluga` dzieli pięć węzłów usług, nie agentów.
- Klucze zdrowia (Withings, Garmin) i poczty: tylko dla usług w CT 101, agent czyta je przez `sekret pobierz` i nie trzyma.
- Subskrypcja Claude w CT 103 i CT 104: wiersz T6 czeka na decyzję właściciela, bo konto subskrypcji jest jedno.

Poza zakresem audytu: tworzenie tokenów (robi właściciel po zadaniach naprawczych) i zapora CT 103/104 ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)).
