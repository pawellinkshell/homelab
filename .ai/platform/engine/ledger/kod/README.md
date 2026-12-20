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
