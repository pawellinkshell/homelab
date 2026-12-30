# langfuse: skrypty śladów pracy agentów

Skrypty, które wysyłają pracę agentów do Langfuse i ją stamtąd czytają. Opis aplikacji, kluczy i śladów jest w [README modułu langfuse](../../../../modules/langfuse/kod/README.md), a fakty dla agentów w [karcie langfuse](../card.md).

| Skrypt | Gdzie działa | Co robi |
|---|---|---|
| `langfuse-import` | CT 103 co 10 minut, laptop, WSL | wysyła sesje Claude Code, z `--codex` sesje Codex (`langfuse_codex.py`) |
| `langfuse-zrodla` | CT 103 co 10 minut | wysyła przebiegi Orca, sesje z CT 104, decyzje bramek i wywołania usług z CT 101 |
| `langfuse-oceny` | CT 103 co 10 minut | liczy oceny zadań HOM |
| `langfuse-dashboard` | CT 103, ręcznie | tworzy dashboard z `langfuse-dashboard.json` i sprawdza widgety |
| `langfuse-cache-raport` | CT 103, ręcznie | raport o utraconym cache |
| `langfuse-czytnik` | CT 104, zainstalowana kopia | jedyne polecenie klucza, którym CT 103 czyta pliki z CT 104 |
| `langfuse-laptop` | laptop i WSL | zakłada harmonogram i uruchamia import z kopii repo |

Po przeniesieniu `langfuse-laptop` w inne miejsce trzeba raz powtórzyć `langfuse-laptop instaluj laptop` (w WSL: `instaluj wsl`), bo harmonogram ma wpisaną pełną ścieżkę.

Testy: `python3 -m unittest discover -s .ai/platform/engine/langfuse/kod`.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu CT 103 bierze poprzednią wersję z worktree `main-ro`, który każdy timer `ct103-*` odświeża przed startem. Kopię `langfuse-czytnik` w CT 104 instaluje właściciel, więc jej cofnięcie to ponowna instalacja poprzedniej wersji; laptop i WSL biorą skrypt z kopii repo. Działanie po zmianie pokazuje test smoke `claude`: timer `ct103-langfuse` jest aktywny. Nie dowodzi to, że ostatni import się udał. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
