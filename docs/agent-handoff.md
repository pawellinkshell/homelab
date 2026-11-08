# Przekazanie pracy do nowej sesji agenta

Agent Claude Code w CT 103 sam czyści kontekst. Po skończonym etapie zapisuje checkpoint i uruchamia nową sesję, która kontynuuje pracę. Nie trzeba już wpisywać `/clear` ani „Kontynuuj” ([HOM-85](https://linear.app/pawel-linkshell-homelab/issue/HOM-85)).

## Jak to działa

1. Agent kończy etap: PR z zielonym CI albo wdrożenie sprawdzone na hoście.
2. Zapisuje checkpoint: komentarz w zadaniu Linear (co zrobione, co zostało, gałąź), pamięć agenta, wypchnięta gałąź.
3. Uruchamia [`scripts/agent/handoff`](https://github.com/pawellinkshell/homelab/blob/main/scripts/agent/handoff). Skrypt startuje w tle nową sesję `claude --bg --remote-control homelab-hom-xx-HHMM --permission-mode auto` z krótkim poleceniem.
4. Nowa sesja jest widoczna w aplikacji Claude i na claude.ai/code. Zaczyna z czystym kontekstem: CLAUDE.md, pamięć, Linear, git.
5. Stara sesja wysyła jedną wiadomość z linkiem do nowej i kończy pracę. Możesz ją zarchiwizować.

Opcja `--model sonnet` startuje sesję na Sonnecie, np. dla zadania tylko z dokumentacją. Bez niej sesja ma domyślny model CLI (Opus). Zasady wyboru: [Modele agentów](model-routing.md).

Zgody na polecenia (`ask`, np. `ssh pve`) nowa sesja pokazuje w aplikacji tak samo jak dotąd.

## Agent nie czeka na Ciebie (HOM-91)

Gdy etap czeka na Ciebie (merge PR, przełącznik dostępu, zmiana na routerze, sekret, decyzja, zmiana w `.github/workflows/`), agent zapisuje prośbę w zadaniu w Linearze i od razu bierze następne odblokowane zadanie: sam albo przez przekazanie do nowej sesji. Turę kończy dopiero, gdy nie ma nic do zrobienia. Wtedy raz wypisuje, co czeka na Ciebie.

Agent nie przekazuje pracy, gdy:

- chciałby tylko ponowić ten sam nieudany krok,
- CI na jego PR jest czerwone (najpierw naprawia),
- działa wyłącznik albo wyczerpał się limit dzienny (domyślnie 6 przekazań na dobę).

## Sprzątanie sesji

Sesja w tle zatrzymuje się na prośbie o zgodę, której nikt nie widzi. Tak utknęła sesja HOM-86 2026-11-08: `git worktree add` poza `.claude/worktrees/` wymaga zatwierdzenia. Dlatego:

- agent zakłada worktree tylko w `.claude/worktrees/`,
- po przekazaniu pracy i za każdym razem, gdy `claude agents --json` pokazuje sesję w tle, której praca jest skończona albo nieaktualna (`blocked`, `idle`, zakończona), agent sam ją zatrzymuje (`claude stop <id>`, rozmowa zostaje),
- `claude rm <id>` (usuwa też worktree) tylko dla sesji z własnym, czystym i wypchniętym worktree w `.claude/worktrees/`,
- nigdy nie zatrzymuje sesji, w której z nim rozmawiasz, ani sesji, która pracuje (`working`).

## Wyłącznik i log (CT 103, konto `claude`)

| Co | Polecenie |
|---|---|
| Wyłączyć przekazywanie | `touch ~/.config/homelab/handoff-disabled` |
| Włączyć z powrotem | `rm ~/.config/homelab/handoff-disabled` |
| Stan i licznik dzienny | `~/homelab/scripts/agent/handoff --check` |
| Log przekazań | `~/.local/state/claude-handoff/log.jsonl` |
| Lista sesji | `~/.local/bin/claude agents --json` |
| Zatrzymać sesję w tle | `~/.local/bin/claude stop <id>` |

Limit dzienny zmienia zmienna `HANDOFF_DAILY_LIMIT`.

## Testy

`python3 scripts/agent/test_handoff.py` (udawany `claude`, nie startuje sesji).
