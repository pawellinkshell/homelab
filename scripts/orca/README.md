# Silnik przebiegów Orca (HOM-656)

Następca Cezara w fabryce agentów ([HOM-654](https://linear.app/pawel-linkshell-homelab/issue/HOM-654)). Orca nie ma deklaratywnego silnika workflow: jej orkiestracją kieruje agent. Dlatego `silnik.py` sam przechodzi graf z pliku YAML, a z Orca bierze worktree, terminale agentów i bramki decyzji. Sprawdzenia, limity powtórzeń i zgoda właściciela zostają poza promptem (polityka `clean-workflow`).

| Plik | Cel |
|---|---|
| `silnik.py` | silnik: walidacja grafu, przejście węzłów, rekord przebiegu |
| `przebieg` | uruchamianie: `start`, `resume`, `decyzja`, `cancel`, `validate`, `sprzataj` |
| `przebiegi` | rejestr przebiegów (zastępuje `cezar-api`): `runs`, `show`, `get`, `archive` |
| `test_silnik.py` | testy silnika i walidacja każdego pliku z `.ai/orca/workflows/` |
| `glowa-pr` | krok recenzji: pobiera i wybiera commit PR podany w nagłówku zadania (`Head:`), sprawdza, czy PR zmienia tylko `docs/` |
| `eval-przebieg` | zamienia przebieg Orca na pliki, które czyta `.ai/modules/agent-eval/kod/grade.py` (agent-eval) |
| `weryfikatory` | krok recenzji `pr-review` (HOM-683): jedno wywołanie Sonneta na każdy wiersz `V:` macierzy weryfikowalności (najwyżej 8), wynik w `orca-weryfikatory.md`; `gate` oblewa recenzję, która zgubiła FAIL weryfikatora |
| `test_weryfikatory.py` | testy `weryfikatory` |
| `test_pomocnicze.py` | testy `glowa-pr` i `eval-przebieg` |
| `pr-opis` | krok `homelab-pr`: z danych agenta (`orca-pr.json`) otwiera albo poprawia PR przez `scripts/agent/pr-utworz` |
| `raport` | krok `homelab-pr`: komentarz z wynikiem w zadaniu Linear i status In Review po sukcesie (`orca linear`) |
| `test_raport.py` | testy `raport` i `pr-opis` |
| `automatyzacje` | automatyzacje i boty Orca jako kod: `apply` uzgadnia serwer Orca z `.ai/orca/automatyzacje.yaml` (HOM-658) i katalogi botów z `.ai/orca/boty/` (HOM-678), `--dry-run` pokazuje różnice |
| `wyzwalacz` | precheck automatyzacji: wybiera pracę stałymi regułami i uruchamia przebiegi (`linear-agent`, `pr-review`, `agent-eval`, `higiena`, `linear-triaz`) |
| `test_wyzwalacz.py` | testy `wyzwalacz` i `automatyzacje` |
| `promocja-uwag` | cotygodniowy przegląd wierszy FAIL z recenzji PR: `podsumowanie` grupuje je bez modelu, `cykl` raz na tydzień uruchamia workflow i zakłada jedno zadanie Linear (HOM-684, [opis](../../deploy/claude-usage/README.md#przegląd-uwag-z-recenzji-hom-684)) |
| `test_promocja_uwag.py` | testy `promocja-uwag` |

## Workflow

| Workflow | Co robi | Modele |
|---|---|---|
| `homelab-pr` | zadanie HOM → zmiana → sprawdzenia → recenzja → bramka klasy C → PR → CI → raport do Lineara; każda pętla najwyżej 2 razy | Opus (zmiana, recenzja), Sonnet (tekst PR) |
| `pr-review` | recenzja PR dla jednego commita; recenzent odpowiada raz, krok `verdict` robi z odpowiedzi `orca-review.md` z macierzą PASS/FAIL (HOM-746) | Sonnet (tylko `docs/`) albo Opus |
| `pr-review-b` | druga, niezależna recenzja PR klasy B i kontrole K1–K3 | Claude Sonnet (inny model niż Opus z recenzji A, HOM-1334) |
| `pve-diagnoza` | odpowiedź o stanie Proxmoksa z `pve-diag` i jej sprawdzenie | Sonnet |
| `host-op` | plan operacji root przez `pve-op`, recenzja planu, wykonanie, raport | Opus (plan, recenzja), Sonnet (raport) |
| `agent-eval`, `agent-eval-rfc` | cotygodniowe testy agentów; scenariusze Clean Agent dla głowicy PR przed scaleniem ([`docs/agent-eval.md`](../../docs/agent-eval.md)), ocena kluczem z `main` | Sonnet, Opus (przypadek kodu) |
| `higiena` | przegląd kandydatów do sprzątania repo | Sonnet |
| `promocja-uwag` | dla powtarzających się uwag z recenzji proponuje sprawdzenie, wiersz `review` albo test; repozytorium tylko czyta | Sonnet |
| `proba`, `proba-bramka` | próby silnika i bramki | Haiku |

Anulowanie (`przebieg cancel`) zapisuje znacznik `<id>.json.cancel`; silnik zatrzymuje się przy najbliższym sprawdzeniu. Anulowanie przy bramce zdejmuje etykietę `czeka-na-właściciela` i zamyka bramkę w Orca.

Workflow leżą w [`.ai/orca/workflows/`](../../.ai/orca/workflows/). Format to graf `version: 2`, taki sam jak w Cezarze. Opis węzłów i portów jest w karcie [`orca`](../../.ai/okf/orca.md).

## Uruchomienie

```bash
python3 scripts/orca/przebieg start --workflow proba --task "Dry-Verdict: pass"
python3 scripts/orca/przebieg start --workflow proba --task "Dry-Verdict: fail" --detach
python3 scripts/orca/przebieg start --workflow pr-review --pr 123 --detach
python3 scripts/orca/przebieg start --workflow homelab-pr --issue HOM-<n> --detach
python3 scripts/orca/przebiegi runs
python3 scripts/orca/przebiegi show <id>
```

Przebieg `homelab-pr` dla zadania z Lineara kończy się PR i komentarzem w tym zadaniu.

Każdy przebieg dostaje własny worktree: w Orca (widać go w panelu bocznym), a bez Orca `git worktree add` w `.ai/orca/worktrees/`. Kroki agentów działają w terminalach Orca, więc można je oglądać na żywo. Rekord przebiegu zapisuje się w jednym rejestrze na hosta, `~/.local/state/homelab/orca-runs/<id>.json` (zmienna `ORCA_RUNS_DIR`), wspólnym dla wszystkich klonów, automatyzacji i serwera rejestru ([HOM-659](https://linear.app/pawel-linkshell-homelab/issue/HOM-659)). Skrypty czytają go przez `scripts/orca/rejestr.py`: w CT 104 z katalogu, gdzie indziej (CT 103) przez HTTP.

Po zakończeniu przebiegu recenzji (`pr-review`, `pr-review-b`) albo oceny (`agent-eval`, `agent-eval-rfc`), z wynikiem zakończony, nieudany lub anulowany, silnik usuwa jego worktree w Orca ([HOM-709](https://linear.app/pawel-linkshell-homelab/issue/HOM-709), [HOM-775](https://linear.app/pawel-linkshell-homelab/issue/HOM-775)). Wcześniej kopiuje pliki z wynikiem agenta i `orca-review*.md` do katalogu `<id>.files/` w rejestrze; gdy kopia się nie uda, worktree zostaje. Worktree pozostałych przebiegów zostają. Silnik działający w terminalu Orca (każdy przebieg z `--detach`) zleca usunięcie osobnemu, odłączonemu procesowi `przebieg sprzataj --id <id>`, bo `orca worktree rm` zabija całą sesję terminali tego worktree ([HOM-722](https://linear.app/pawel-linkshell-homelab/issue/HOM-722)). Wynik trafia do rekordu chwilę po końcu przebiegu, a wyjście tego procesu do `<id>.json.log`. Zaległe worktree recenzji i ocen usuwa polecenie:

```bash
python3 scripts/orca/przebieg sprzataj --proba   # tylko lista
python3 scripts/orca/przebieg sprzataj           # usuwa, lista przed i po
```

Z `--detach` sam silnik też działa w terminalu Orca (`przebieg resume <id>`). Tak trzeba uruchamiać przebiegi z bramką: przebiegi i bramki orkiestracji Orca przyjmuje tylko od procesu w terminalu Orca.

## Automatyzacje

Wyzwalacze fabryki to automatyzacje Orca na serwerze w CT 104. Ich definicje są w [`.ai/orca/automatyzacje.yaml`](../../.ai/orca/automatyzacje.yaml). Zarządzane są tylko automatyzacje z nazwą `homelab/…`:

```bash
python3 scripts/orca/automatyzacje apply --dry-run   # różnice, nic nie zmienia
python3 scripts/orca/automatyzacje apply             # tworzy, poprawia, usuwa
python3 scripts/orca/automatyzacje list              # stan i najbliższe uruchomienie
python3 scripts/orca/wyzwalacz cykl pr-review --proba   # co wyzwalacz by uruchomił
```

Automatyzacja jest podpięta pod identyfikator projektu na serwerze. Gdy projektu dla ścieżki `repo` nie ma w `orca repo list`, `apply` (także `--dry-run`) kończy się błędem i podaje `orca repo add --path …`. Gdy automatyzacja wskazuje inny identyfikator (np. po usunięciu i ponownym dodaniu projektu), `apply` podpina ją pod obecny; o włączeniu nadal decyduje plik YAML ([HOM-1175](https://linear.app/pawel-linkshell-homelab/issue/HOM-1175)).

Całą pracę wykonuje precheck automatyzacji (`wyzwalacz cykl <rodzaj>`). Wybiera on pracę stałymi regułami, uruchamia przebiegi i zawsze kończy się kodem 1, więc Orca nie startuje sesji agenta. Wynik każdego cyklu widać w `orca automations runs --id <id> --json` (pole `precheckResult.stdout`). Włączona jest tylko `homelab/agent-eval` ([HOM-1040](https://linear.app/pawel-linkshell-homelab/issue/HOM-1040)); pozostałe są wyłączone ([HOM-662](https://linear.app/pawel-linkshell-homelab/issue/HOM-662), `linear-agent` decyzją właściciela). Serwer Orca w CT 104 startuje z kontenerem przez `orcad.service` ([HOM-1186](https://linear.app/pawel-linkshell-homelab/issue/HOM-1186)).

## Boty

Boty Orca `homelab` i `diagnosta` tworzy właściciel w Orca. Ich opis (`SOUL.md`) i skille są w [`.ai/orca/boty/`](../../.ai/orca/boty/) (HOM-678). To samo `automatyzacje apply` kopiuje je do katalogu bota na serwerze, `~/.orca/bots/<bot>/`. `SOUL.md` trafia do `SOUL.md`, a `skills/<skill>/` do `.claude/skills/<skill>/`, bez `evals/`. Sesja bota działa w tym katalogu, więc Claude widzi te skille. Pliki Orca (`AGENTS.md`, `CLAUDE.md`, `bot.json`, `MEMORY.md`, `memory/`) zostają nietknięte. `SOUL.md` jest tylko zastępowany, nigdy usuwany. Usuwane są tylko pliki skilli, których nie ma w repo.

Przed każdą zmianą lub usunięciem `apply` kopiuje stary plik do `~/.local/state/homelab/bot-backups/<czas>/<bot>/…` i wypisuje ten katalog.

Przywrócenie poprzedniego stanu bota (w CT 104 jako `dev`):

```
B=~/.local/state/homelab/bot-backups/<czas z wyjścia apply>
cp -a "$B/<bot>/." ~/.orca/bots/<bot>/        # przywraca zastąpione i usunięte pliki
ls ~/.orca/bots/<bot>/.claude/skills/          # skille dodane przez apply usuń ręcznie: rm -r …
```

Wycofanie zmiany z repo: po revercie w `main` uruchom `apply` z klonu serwera. Przywraca on `SOUL.md` i skille z poprzedniej wersji repo. Gdy poprzednia wersja nie miała katalogu bota, `apply` go pomija: przywróć wtedy kopię jak wyżej.

## Zgoda właściciela

Węzeł `gate` zakłada bramkę decyzji w orkiestracji Orca i dodaje zadaniu w Linearze etykietę `czeka-na-właściciela`. Orca nie ma ekranu, w którym człowiek rozstrzyga bramkę. Właściciel decyduje więc poleceniem albo przez bota Orca (HOM-658), który rozstrzyga bramkę na jego wyraźne polecenie:

```bash
python3 scripts/orca/przebieg decyzja <id> approve   # albo reject
```

Agent może rozstrzygnąć bramkę (`orca orchestration gate-resolve`) wyłącznie na wyraźną decyzję właściciela. Brak decyzji w czasie `timeoutMs` (domyślnie 3 dni) kończy węzeł portem `timeout`.

## Praca bez Orca

Gdy polecenie `orca` jest niedostępne albo zwraca błąd, silnik przechodzi na tryb lokalny: zwykły git, podprocesy i decyzje z pliku. Zmienna `ORCA_ENGINE_LOCAL=1` wymusza ten tryb, czego używają testy.

Kroki sprawdzające, które potrzebują treści zadania, czytają ją z pliku przebiegu (`$ORCA_RUN_FILE`), nigdy z szablonu: tak robią triage Jev (`scripts/jev/triage.py`) i `scripts/agent/kontekst --orca`.
