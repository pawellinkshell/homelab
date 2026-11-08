# Przekazanie pracy do nowej sesji agenta

Agent Claude Code w CT 103 sam czyści kontekst. Po skończonym etapie zapisuje checkpoint i uruchamia nową sesję, która kontynuuje pracę. Nie trzeba już wpisywać `/clear` ani „Kontynuuj” ([HOM-85](https://linear.app/pawel-linkshell-homelab/issue/HOM-85)).

## Jak to działa

1. Agent kończy etap: PR z zielonym CI albo wdrożenie sprawdzone na hoście.
2. Zapisuje checkpoint: komentarz w zadaniu Linear (co zrobione, co zostało, gałąź), pamięć agenta, wypchnięta gałąź.
3. Uruchamia [`scripts/agent/handoff`](https://github.com/pawellinkshell/homelab/blob/main/scripts/agent/handoff). Skrypt startuje w tle nową sesję `claude --bg --remote-control homelab-hom-xx-HHMM --permission-mode auto` z krótkim poleceniem.
4. Nowa sesja jest widoczna w aplikacji Claude i na claude.ai/code. Zaczyna z czystym kontekstem: CLAUDE.md, pamięć, Linear, git.
5. Stara sesja wysyła jedną wiadomość z linkiem do nowej i kończy pracę. Możesz ją zarchiwizować.

Zgody na polecenia (`ask`, np. `ssh pve`) nowa sesja pokazuje w aplikacji tak samo jak dotąd.

## Kiedy agent nie przekazuje pracy

- Czeka na Ciebie: merge PR, przełącznik dostępu, zmiana na routerze, sekret, decyzja.
- CI jest czerwone albo nie ma już nic do zrobienia.
- Działa wyłącznik albo wyczerpał się limit dzienny (domyślnie 6 przekazań na dobę).

Wtedy agent pisze do Ciebie jak dotąd.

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
