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

## Koszt wg typu: czego nie da się uzupełnić (HOM-1569)

Odczyt 30.12 (API metrics `GET /api/public/v2/metrics`, widok `observations`, miara `costByType` przez `environment` × `costType`, okno 30.11–30.12): od wdrożenia #1292 (14.12) suma typów równa się `total` w `ct103`, `ct104`, `orca`, `laptop` i `wsl` (różnica poniżej 0,2%; 16–30.12: 0,00%). Starsze dane mają w `cost_details` tylko `total`, więc w oknie 30 dni różnica `total` minus suma typów wynosi: `laptop` 1688 USD (39%), `orca` 372 USD (37%), `ct101` 11 USD (71%), `ct104` 7 USD (0,6%).

- `laptop` i `orca` sprzed 14.12: ponowne wysłanie tych samych identyfikatorów daje drugi wiersz do czasu `OPTIMIZE FINAL` właściciela, a część źródeł laptopa została przepisana w HOM-1667. Nie wysyłamy ich ponownie; kwoty zostają jako sam `total`.
- `ct101` (źródło `uslugi`): log `claude-koszty.jsonl` zapisuje `total_cost_usd` i `tokens_by_model`, ale `call_spans` w `langfuse-zrodla` wysyła tylko `total`, więc typów nie ma także dla nowych danych (4 USD 16–30.12). Podział na typy świadomie nie jest dorabiany: kwota jest znikoma, a import jest po stronie właściciela.

## Wycofanie

`git revert` commita w nowym PR. Po scaleniu CT 103 bierze poprzednią wersję z worktree `main-ro`, który każdy timer `ct103-*` odświeża przed startem. Kopię `langfuse-czytnik` w CT 104 instaluje właściciel, więc jej cofnięcie to ponowna instalacja poprzedniej wersji; laptop i WSL biorą skrypt z kopii repo. Działanie po zmianie sprawdza się ręcznie w CT 103: `systemctl list-timers ct103-slady.timer` pokazuje następny termin, a `systemctl show -p Result ct103-zadanie@slady.service` wynik ostatniego importu (`success`). Test smoke `claude` nie sprawdza jeszcze tego timera, dopisze go HOM-2243. Powód braku wdrożenia przez `pve-op`: [`deploy-exception.yaml`](../deploy-exception.yaml).
