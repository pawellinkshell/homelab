# claude: zadania z timerów w CT 103

Jednostka z `deploy/claude-usage` (HOM-1781): `ct103-zadanie`, alarm, timery `ct103-*` oraz `wiedza-budowa` (co 30 min buduje stronę kart OKF z origin/main do CT 101, stos `wiedza`; tu, bo `modules/wiedza/kod/manifest.json` to manifest stosu).

## Harmonogramy CT 103 (HOM-418)

Zadania konta `claude` w CT 103 nie są już w crontabie. Każde ma swój timer w tym katalogu, wdrażany przez `ssh pve-op deploy claude`, więc `ssh pve-op drift` pokazuje różnicę między repo a hostem.

| Timer | Kiedy | Polecenie (z worktree `main-ro` na `origin/main`) |
| --- | --- | --- |
| `ct103-node-update.timer` | codziennie 05:25 | `.ai/infra/compute/claude/kod/node-update` (HOM-374) |
| `ct103-glos-przejecia.timer` | poniedziałek 06:40 | `.ai/modules/glos/kod/przejecia.py --cron` (HOM-378) |
| `ct103-zdarzenia-hostow.timer` | co 15 min | `.ai/platform/engine/ledger/kod/zdarzenia-hostow cykl` (HOM-386); kod 1 = złamana noc już zapisana, drop-in `ct103-zadanie-zdarzenia-hostow.conf` nie oznacza wtedy usługi jako `failed` (HOM-472) |
| `ct103-pojemnosc.timer` | co 5 min (:01, :06, …) | `.ai/platform/engine/tokens/kod/pojemnosc zasoby --zapisz` (HOM-544: `/var/lib/claude-usage/zasoby.json` dla kafelka „CT 103 — obciążenie” i alertu Gatusa, historia 8 dni w `~/.local/state/homelab/zasoby.jsonl` dla tygodniowych metryk), potem `.ai/platform/engine/tokens/kod/pojemnosc zapisz` (HOM-443) |
| `ct103-owner-inbox.timer` | co 10 min | `.ai/platform/engine/pr-flow/kod/owner-inbox ensure` (HOM-220) |
| `ct103-metryki.timer` | poniedziałek 07:10 | `.ai/platform/engine/ledger/kod/zdarzenie metryki --tydzien --opublikuj` (HOM-406): metryki fabryki za ostatni pełny tydzień z trendem, raz na tydzień jako aktualizacja projektu P-HOM-16 w Linear |
| `ct103-macierz-stan.timer` | co 30 min (:07, :37) | `.ai/platform/engine/pr-flow/kod/macierz zapisz-stan`: historia stanu zadań do odtwarzania macierzy (HOM-384, `docs/agent-handoff.md`) |
| `ct103-macierz-replay.timer` | codziennie 05:05 | `.ai/platform/engine/pr-flow/kod/macierz replay --od <14 dni temu> --zapisz` (HOM-873): powtórka decyzji macierzy z 14 dni wersją z `origin/main`. Pełny wynik idzie do dziennika (`journalctl -u ct103-zadanie@macierz-replay`). Podsumowanie trafia do `/var/lib/claude-usage/macierz-replay.json` dla kafelka „Powtórka macierzy”: starty i decyzje zgodne, różnice z pierwszymi zadaniami, czas. Recenzja zmiany `macierz` czyta je zamiast ręcznego uruchomienia |
| `ct103-langfuse.timer` | co 10 min | `.ai/platform/engine/langfuse/kod/langfuse-import`, `.ai/platform/engine/langfuse/kod/langfuse-zrodla wszystko`, potem `.ai/platform/engine/langfuse/kod/langfuse-oceny` (oceny zadań, [HOM-1537](https://linear.app/pawel-linkshell-homelab/issue/HOM-1537)); kod wyjścia to najgorszy z trzech. Opis: [.ai/modules/langfuse/kod/README.md](../../../../modules/langfuse/kod/README.md#langfuse-skąd-są-dane-pracy-agentów) |
| `ct103-higiena.timer` | codziennie 07:10 (przegląd co 7 dni albo po 10 scalonych PR) | `.ai/platform/engine/higiena/kod/higiena cykl` (HOM-405), potem `.ai/platform/engine/pr-flow/kod/pr-etykiety --uzgodnij` (HOM-1347), `po_scaleniu.py cykl` i `.ai/platform/engine/orca/kod/promocja-uwag cykl` (HOM-684, opisy niżej) |
| `ct103-sprzatanie.timer` | codziennie 04:40 | `.ai/platform/engine/handoff/kod/sprzataj zdalne --wykonaj`, potem `sprzataj wszystko --wykonaj` (HOM-648, opis niżej) |

Każdy timer uruchamia `ct103-zadanie@<zadanie>.service` (oneshot, użytkownik `claude`). Skrypt `/usr/local/bin/ct103-zadanie` najpierw przestawia worktree `~/homelab/.claude/worktrees/main-ro` na `origin/main` (pod blokadą; gdy się nie uda, pracuje na poprzednim stanie i to zapisuje), potem uruchamia zadanie. `KillMode=process`, bo `owner-inbox ensure` startuje sesję w tle, która ma przeżyć usługę.

```bash
systemctl list-timers 'ct103-*'
journalctl -u ct103-zadanie@zdarzenia-hostow -n 30
ct103-zadanie lista
```

### Alarm przy nieudanym zadaniu (HOM-1532)

Nieudany przebieg `ct103-zadanie@<zadanie>` (kod różny od 0 albo przekroczony `TimeoutStartSec`) uruchamia `OnFailure=ct103-zadanie-alarm@<zadanie>.service`. Skrypt `/usr/local/bin/ct103-zadanie-alarm` wysyła jedno powiadomienie na iPhone'a tym samym webhookiem HA co powiadomienia o PR (plik `ha-pr.webhook` przez bramkę, funkcje z `pr-powiadomienia`): nazwa zadania, wynik i kod, ostatnie 10 wierszy dziennika tego przebiegu. Udany przebieg nic nie wysyła; kod 1 w `zdarzenia-hostow` to wynik, nie błąd (drop-in wyżej), więc bez alarmu. Bez ograniczania częstotliwości: zadanie co 10 min, które stale pada, daje powiadomienie co 10 min. Nieudana wysyłka (brak pliku webhooka, bramka odmówiła) oznacza `ct103-zadanie-alarm@<zadanie>` jako `failed`:

```bash
journalctl -u 'ct103-zadanie-alarm@*' -n 20
systemctl show ct103-zadanie@langfuse -p OnFailure
```

Nowe zadanie: dopisać je do `ct103-zadanie`, dodać `ct103-<zadanie>.timer` i wpis w `manifest.json`. Dawne polecenia `install-cron` usunięto (HOM-467). Harmonogram `vzdump` sprawdza `python3 .ai/modules/homepage/kod/audyt-budowa/vzdump.py` (HOM-468).

`handoff-par` (nadpisanie właściciela: do 4 sesji naraz, limit dzienny 100) jest w `.ai/platform/engine/handoff/kod/handoff-par` (HOM-467). `~/.local/bin/handoff-par` to dowiązanie do pliku w worktree `main-ro`, które zakłada się raz:

```bash
ln -sf ~/homelab/.claude/worktrees/main-ro/.ai/platform/engine/handoff/kod/handoff-par ~/.local/bin/handoff-par
```

## Sprzątanie worktree i gałęzi (HOM-648)

Reguła właściciela (25.11): po pełnym wdrożeniu worktree zadania i jego gałąź, lokalna i zdalna, znikają. Robi to `.ai/platform/engine/handoff/kod/sprzataj`:

- `zadanie HOM-xx`: `handoff` wywołuje to przed startem następnej sesji; usuwa worktree i gałęzie zadania, których ostatni PR jest scalony (gałąź PR zamkniętego bez scalenia zostaje, bo zadanie trwa);
- `zdalne`: gałęzie zdalne PR-ów zamkniętych bez scalenia (GitHub kasuje gałąź sam tylko przy scaleniu);
- `wszystko`: całe repo w CT 103, codziennie 04:40; zostają gałęzie otwartych PR-ów i zadań w toku (stan w Linear inny niż zakończone/anulowane), chyba że ich PR jest już scalony.

Usuwa tylko pracę czystą i wypchniętą: końcówka gałęzi = głowa PR (albo starsza), a gałąź bez PR tylko wtedy, gdy zawiera ją `origin/main`. Gałąź wypchnięta pod inną nazwą (np. `worktree-hom-12` jako `hom-12-opis`) jest rozpoznawana po SHA głowy PR. Zostają i są wypisane: worktree brudne, zablokowane, w użyciu (proces ma w nim katalog roboczy albo HEAD ruszył się w ostatnich 2 h), główna kopia, `main-ro`, worktree wywołującego, gałęzie z commitami po PR. Bez `--wykonaj` tylko plan. Zamknięty PR da się odtworzyć z `refs/pull/<n>/head` na GitHubie.

```bash
.ai/platform/engine/handoff/kod/sprzataj wszystko | tail -3     # plan: co zostaje i dlaczego, liczby przed → po
journalctl -u ct103-zadanie@sprzatanie -n 30
```

Worktree, w którym siedzi inny worktree, zostaje. Po nieudanym `git fetch` gałęzie zdalne zostają, a usuwanie zdalnej gałęzi idzie z `--force-with-lease` na sha z planu (gałąź, do której ktoś w międzyczasie wypchnął, zostaje).

Gałęzie `worktree-*` (domyślna nazwa EnterWorktree) są poza konwencją `hom-xx-<opis>`: `handoff` każe tworzyć worktree przez `git worktree add … -b hom-xx-<opis>`, a `pr-utworz` odmawia PR z takiej gałęzi.

## Przegląd higieny repo (HOM-405)

Raz w tygodniu (albo gdy od ostatniego przeglądu scalono 10 PR) `.ai/platform/engine/higiena/kod/higiena cykl` szuka w repo kandydatów do sprzątania, tylko do odczytu:

- zduplikowana logika w `scripts/` i `deploy/` (6+ takich samych linii kodu w dwóch plikach; identyczne kopie, np. `.ai/platform/services/smoke/kod/jev.py` ← `.ai/platform/engine/jev/kod/jev.py`, są pomijane),
- pliki w `scripts/` i `deploy/`, których nazwy nie wymienia żaden inny plik,
- karty OKF po `stale_after`,
- sprzeczne nazwy w słownikach folderów usług i domen (ten sam termin z różnym znaczeniem albo dwie nazwy jednego pojęcia).

Reguły są stałe (bez modelu); kandydatów sprawdza w kodzie przebieg Orca `higiena` (Sonnet, `.ai/orca/workflows/higiena.yaml`). Potwierdzeni trafiają do jednego zadania HOM w projekcie „Dark factory”; poprawki to osobne zadania. Brak znalezisk = brak zadania. Każdy przegląd zapisuje w dzienniku zdarzenie `factory.hygiene.reported` (to „HYGIENE_REPORT” z HOM-405, nazwa według konwencji HOM-442), z kluczem `skan`, więc powtórka nie zakłada drugiego zadania.

```bash
.ai/platform/engine/higiena/kod/higiena skanuj            # sami kandydaci, nic nie uruchamia
.ai/platform/engine/higiena/kod/higiena cykl --proba      # treść zadania dla Orca, nic nie uruchamia
journalctl -u ct103-zadanie@higiena -n 30
.ai/platform/engine/ledger/kod/zdarzenie lista -n 50 | grep hygiene
```

Stan: `~/.local/state/homelab/higiena.json` (ostatni przegląd, trwający przebieg). Przebieg nieudany albo bez poprawnej listy: kod 1, stan wyczyszczony, następny cykl skanuje od nowa.

## Audyt po scaleniu (HOM-799)

Codziennie po `higiena cykl` to samo zadanie `ct103-zadanie@higiena` (timer `ct103-higiena`, 07:10) uruchamia `.ai/platform/engine/pr-flow/kod/pr-etykiety --uzgodnij`, a potem `.ai/platform/engine/higiena/kod/po_scaleniu.py cykl`. `--uzgodnij` sprawdza przez `pve-op drift json` każdy scalony PR z etykietą `do-wdrożenia`, także po wdrożeniu ręcznym ([HOM-1347](https://linear.app/pawel-linkshell-homelab/issue/HOM-1347)). Audyt nie ma własnego timera, więc wycofanie zmiany niczego po sobie nie zostawia. Kod wyjścia zadania to najgorszy z czterech kroków.

Audyt działa bez modelu i tylko czyta GitHuba (`gh pr list`), rejestr Orki oraz dziennik zdarzeń (`REVIEW_PASS`/`REVIEW_FAIL`). Szuka trzech rzeczy:

- scalony SHA bez PASS recenzji sprzed scalenia (liczą się tylko znaczniki od właściciela repo, rejestr Orki i dziennik zdarzeń; zwolnione są tylko PR-y aplikacji Renovate),
- PR scalony ponad 24 h temu, który nadal ma etykietę `do-wdrożenia`,
- etykieta `recenzja:*` sprzeczna z najnowszym werdyktem.

Każde nowe znalezisko daje jedno zadanie w Linearze (projekt „Dark factory”, klucz idempotencji). Raz w tygodniu pojawia się komentarz-podsumowanie w zadaniu „Audyt po scaleniu: tygodniowe podsumowania” (skrypt znajduje je po kluczu `audyt-po-scaleniu:podsumowania`, a gdy go nie ma, tworzy; `archiwizuj-zakonczone` nigdy go nie archiwizuje). PR-y scalone przed 2026-12-01 trafiają tylko na listę zaległości w podsumowaniu. Naprawa znaleziska to osobne zadanie.

```bash
python3 .ai/platform/engine/higiena/kod/po_scaleniu.py skanuj          # znaleziska, nic nie zapisuje
python3 .ai/platform/engine/higiena/kod/po_scaleniu.py cykl --proba    # co by zapisał w Linearze
```

Stan: `~/.local/state/homelab/audyt-po-scaleniu.json` (znane klucze, tygodnie z podsumowaniem).

## Przegląd uwag z recenzji (HOM-684)

Ostatni krok `ct103-zadanie@higiena`: `.ai/platform/engine/orca/kod/promocja-uwag cykl`. Raz na tydzień ISO bierze komentarze recenzji (`orca-pr-review` i dawny znacznik sprzed Orca, warianty `-b`) właściciela repo z poprzedniego pełnego tygodnia i grupuje wiersze FAIL bez modelu. Gdy żadna grupa nie występuje w co najmniej 3 PR, nic nie uruchamia. W przeciwnym razie workflow Orca `promocja-uwag` (Sonnet, `.ai/orca/workflows/promocja-uwag.yaml`) proponuje dla takich grup sprawdzenie, wiersz macierzy `review` albo test, a skrypt zakłada jedno zadanie w projekcie „Dark factory” z kluczem tygodnia. Repozytorium się nie zmienia; wdrożenie propozycji to osobne zadania. Nieudany przebieg: kod 1 (alarm), bez ponowienia w tym tygodniu.

```bash
.ai/platform/engine/orca/kod/promocja-uwag podsumowanie --od 2026-11-13 --do 2026-12-13   # samo grupowanie, nic nie zapisuje
.ai/platform/engine/orca/kod/promocja-uwag cykl --proba                                   # treść zadania dla Orca, nic nie uruchamia
```

Stan: `~/.local/state/homelab/promocja-uwag.json` (ostatni tydzień, trwający przebieg).

## Wdrożenie i testy

`ssh pve-op deploy claude` (komponent w `.ai/platform/services/pve-op/kod/policy.toml`, `manifest.json` obok). Kopia: brak danych do kopiowania, stan odtwarza się sam; CT 103 jest w nocnym `vzdump`. Aktualizacje: Python i system przez `unattended-upgrades`; skrypty z repo przez `pve-op deploy`.

```bash
python3 .ai/infra/compute/claude/kod/test_ct103_zadanie_alarm.py
```
