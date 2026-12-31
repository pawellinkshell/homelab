# ledger: dziennik zdarzeń fabryki

Skrypty wspólnego dziennika zdarzeń agentów w CT 103. Opis dla właściciela jest w [.ai/platform/standards/handoff/README.md](../../../standards/handoff/README.md), a fakty dla agentów w [karcie ledger](../card.md).

| Skrypt | Co robi |
|---|---|
| `zdarzenie` | dopisuje zdarzenie i czyta dziennik (stan zadania, lista, historia, noc, metryki) |
| `zdarzenia-hostow` | co 15 minut importuje wdrożenia, kroki nocnej kopii i przebiegi Orca |
| `emisja.py` | biblioteka: jedno zdarzenie zapisane z innego skryptu |

Skryptów nie trzeba wdrażać: działają z kopii `main` w CT 103. Przykład odczytu:

```
~/homelab/.ai/platform/engine/ledger/kod/zdarzenie lista -n 20
```

Testy: `python3 -m unittest discover -s .ai/platform/engine/ledger/kod`.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu CT 103 bierze poprzednią wersję z worktree `main-ro`, który każdy timer `ct103-*` odświeża przed startem. Dziennik jest tylko dopisywany, więc wpisy zostają. Działanie po zmianie pokazuje test smoke `ledger`: ostatnie zdarzenie dopisane przez `zdarzenia-hostow` ma najwyżej 4 dni. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
