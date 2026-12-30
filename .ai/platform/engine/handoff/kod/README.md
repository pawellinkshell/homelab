# handoff: przekazywanie pracy między sesjami

Skrypty, które w CT 103 startują kolejną sesję agenta i sprzątają po skończonym zadaniu. Opis dla właściciela jest w [.ai/platform/standards/handoff/README.md](../../../standards/handoff/README.md), a fakty dla agentów w [karcie handoff](../card.md).

| Skrypt | Co robi |
|---|---|
| `handoff` | startuje w tle nową sesję dla zadania i sprawdza limity |
| `handoff-par` | nadpisanie właściciela: kilka sesji naraz |
| `kontekst` | dokłada do polecenia sesji kontekst usługi albo domeny |
| `sesje-stan` | jedna linia o każdej sesji w tle, dla nadzorcy |
| `sprzataj` | usuwa worktree i gałęzie skończonych zadań |

Skryptów nie trzeba wdrażać: działają z kopii `main` w CT 103. Wyjątkiem jest dowiązanie `~/.local/bin/handoff-par`, które trzeba założyć raz i poprawić po każdym przeniesieniu pliku:

```
ln -sf ~/homelab/.claude/worktrees/main-ro/.ai/platform/engine/handoff/kod/handoff-par ~/.local/bin/handoff-par
```

Testy: `python3 -m unittest discover -s .ai/platform/engine/handoff/kod`.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu CT 103 bierze poprzednią wersję z worktree `main-ro`, który każdy timer `ct103-*` odświeża przed startem. Dowiązanie `~/.local/bin/handoff-par` trzeba poprawić tylko wtedy, gdy zmiana przeniosła plik. Działanie po zmianie pokazuje test smoke `claude`: dowiązania w `~/.local/bin` nie są zerwane i prowadzą do `main-ro`. Nie startuje on sesji; to sprawdzają testy uruchamiane przez `run_checks.py` przed PR. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
