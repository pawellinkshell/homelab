# Silnik przebiegów Orca (HOM-656)

Następca Cezara w fabryce agentów ([HOM-654](https://linear.app/pawel-linkshell-homelab/issue/HOM-654)). Orca nie ma deklaratywnego silnika workflow: jej orkiestracją kieruje agent. Dlatego `silnik.py` sam przechodzi graf z pliku YAML, a z Orca bierze worktree, terminale agentów i bramki decyzji. Sprawdzenia, limity powtórzeń i zgoda właściciela zostają poza promptem (polityka `clean-workflow`).

| Plik | Cel |
|---|---|
| `silnik.py` | silnik: walidacja grafu, przejście węzłów, rekord przebiegu |
| `przebieg` | uruchamianie: `start`, `resume`, `decyzja`, `cancel`, `validate` |
| `przebiegi` | rejestr przebiegów (zastępuje `cezar-api`): `runs`, `show`, `get`, `archive` |
| `test_silnik.py` | testy silnika i walidacja każdego pliku z `.ai/orca/workflows/` |

Workflow leżą w [`.ai/orca/workflows/`](../../.ai/orca/workflows/). Format to graf `version: 2`, taki sam jak w Cezarze. Opis węzłów i portów jest w karcie [`orca`](../../.ai/okf/orca.md).

## Uruchomienie

```bash
python3 scripts/orca/przebieg start --workflow proba --task "Dry-Verdict: pass"
python3 scripts/orca/przebieg start --workflow proba --task "Dry-Verdict: fail" --detach
# workflow homelab-pr, pr-review i pozostałe dochodzą w etapie 3 (HOM-657)
python3 scripts/orca/przebiegi runs
python3 scripts/orca/przebiegi show <id>
```

Każdy przebieg dostaje własny worktree: w Orca (widać go w panelu bocznym), a bez Orca `git worktree add` w `.ai/orca/worktrees/`. Kroki agentów działają w terminalach Orca, więc można je oglądać na żywo. Rekord przebiegu zapisuje się w `.ai/orca/runs/<id>.json` (poza gitem).

Z `--detach` sam silnik też działa w terminalu Orca (`przebieg resume <id>`). Tak trzeba uruchamiać przebiegi z bramką: przebiegi i bramki orkiestracji Orca przyjmuje tylko od procesu w terminalu Orca.

## Zgoda właściciela

Węzeł `gate` zakłada bramkę decyzji w orkiestracji Orca i dodaje zadaniu w Linearze etykietę `czeka-na-właściciela`. Orca nie ma ekranu, w którym człowiek rozstrzyga bramkę. Właściciel decyduje więc poleceniem albo przez bota Orca (HOM-658), który rozstrzyga bramkę na jego wyraźne polecenie:

```bash
python3 scripts/orca/przebieg decyzja <id> approve   # albo reject
```

Agent może rozstrzygnąć bramkę (`orca orchestration gate-resolve`) wyłącznie na wyraźną decyzję właściciela. Brak decyzji w czasie `timeoutMs` (domyślnie 3 dni) kończy węzeł portem `timeout`.

## Praca bez Orca

Gdy polecenie `orca` jest niedostępne albo zwraca błąd, silnik przechodzi na tryb lokalny: zwykły git, podprocesy i decyzje z pliku. Zmienna `ORCA_ENGINE_LOCAL=1` wymusza ten tryb, czego używają testy.
