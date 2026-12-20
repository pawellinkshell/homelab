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
