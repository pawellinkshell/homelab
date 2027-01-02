# claude: zadania z timerów w CT 103

Jednostka z `deploy/claude-usage` (HOM-1781): `ct103-zadanie`, alarm, i timery `ct103-*`. Samo zadanie opisuje jednostka, do której należy.

## Harmonogramy CT 103 (HOM-418)

Zadania konta `claude` w CT 103 nie są już w crontabie. Każde ma swój timer w tym katalogu, wdrażany przez `ssh pve-op deploy claude`, więc `ssh pve-op drift` pokazuje różnicę między repo a hostem.

Zadanie to oferta `kind: job` w `module.yaml` jednostki: polecenie, harmonogram, `persistent` (nadrabianie przebiegu po przerwie) i `delay` (losowe opóźnienie w sekundach). Spięcie zbiera je w [`katalog.json`](../../../../domains/_spiecie/claude/katalog.json). Z katalogu `zadania.py --write` tworzy pliki `ct103-*.timer` i ich wpisy w `manifest.json`, a skrypt `ct103-zadanie` czyta z niego polecenie ([HOM-2169](https://linear.app/pawel-linkshell-homelab/issue/HOM-2169)).

| Timer | Kiedy | Polecenie (z worktree `main-ro` na `origin/main`) |
| --- | --- | --- |
| `ct103-node-update.timer` | codziennie 05:25 | `.ai/infra/compute/claude/kod/node-update` (HOM-374) |
| `ct103-przejecia.timer` | poniedziałek 06:40 | `.ai/modules/glos/kod/ct103-weekly`: słownik z przejęć (HOM-378). Opis: [`glos`](../../../../modules/glos/kod/README.md) |
| `ct103-strona-okf.timer` | co 30 min (:07, :37) | `.ai/modules/wiedza/kod/budowa/strona-okf` (HOM-453): strona kart OKF do CT 101, tylko gdy `main` się zmienił; drop-in `ct103-zadanie-strona-okf.conf` daje zapis tylko do `~/homelab`, `~/.cache` i `~/.local/state/homelab`. Opis: [`wiedza`](../../../../modules/wiedza/kod/README.md) |
| `ct103-zdarzenia-hostow.timer` | co 15 min | `.ai/platform/engine/ledger/kod/zdarzenia-hostow cykl` (HOM-386); kod 1 = złamana noc już zapisana, drop-in `ct103-zadanie-zdarzenia-hostow.conf` nie oznacza wtedy usługi jako `failed` (HOM-472) |
| `ct103-pojemnosc.timer` | co 5 min (:01, :06, …) | `.ai/platform/engine/tokens/kod/pojemnosc zasoby --zapisz` (HOM-544: `/var/lib/claude-usage/zasoby.json` dla kafelka „CT 103 — obciążenie” i alertu Gatusa, historia 8 dni w `~/.local/state/homelab/zasoby.jsonl` dla tygodniowych metryk), potem `.ai/platform/engine/tokens/kod/pojemnosc zapisz` (HOM-443) |
| `ct103-owner-inbox.timer` | co 10 min | `.ai/platform/engine/pr-flow/kod/owner-inbox ensure` (HOM-220) |
| `ct103-owner-digest.timer` | codziennie 08:00 i 18:00 | `.ai/platform/engine/pr-flow/kod/owner-inbox digest` (HOM-2088): jedno powiadomienie na iPhone'a z listą próśb o scalenie PR klasy C i linią o stanie Lineara (HOM-2192); nic nie czeka = brak powiadomienia, nieudana wysyłka = nieudane zadanie i alarm (niżej) |
| `ct103-ledger.timer` | poniedziałek 07:10 | `.ai/platform/engine/ledger/kod/zdarzenie metryki --tydzien --opublikuj` (HOM-406): metryki fabryki za ostatni pełny tydzień z trendem, raz na tydzień jako aktualizacja projektu P-HOM-16 w Linear |
| `ct103-macierz-stan.timer` | co 30 min (:07, :37) | `.ai/platform/engine/pr-flow/kod/macierz zapisz-stan`: historia stanu zadań do odtwarzania macierzy (HOM-384, `.ai/platform/standards/handoff/README.md`); drop-in `ct103-zadanie-macierz-stan.conf` daje token GitHub tylko do odczytu (`~/.config/homelab/github-odczyt.env`) i ukrywa `~/.config/gh` z tokenem zapisu (HOM-626, [podział tokenu](../../../../platform/standards/secrets/README.md#podział-tokenu-github-w-ct-103)) |
| `ct103-macierz-replay.timer` | codziennie 05:05 | `.ai/platform/engine/pr-flow/kod/macierz replay --od <14 dni temu> --zapisz` (HOM-873): powtórka decyzji macierzy z 14 dni wersją z `origin/main`. Pełny wynik idzie do dziennika (`journalctl -u ct103-zadanie@macierz-replay`). Podsumowanie trafia do `/var/lib/claude-usage/macierz-replay.json` dla kafelka „Powtórka macierzy”: starty i decyzje zgodne, różnice z pierwszymi zadaniami, czas. Recenzja zmiany `macierz` czyta je zamiast ręcznego uruchomienia |
| `ct103-slady.timer` | co 10 min | `.ai/platform/engine/langfuse/kod/cykl`: `.ai/platform/engine/langfuse/kod/langfuse-import`, `.ai/platform/engine/langfuse/kod/langfuse-zrodla wszystko`, potem `.ai/platform/engine/langfuse/kod/langfuse-oceny` (oceny zadań, [HOM-1537](https://linear.app/pawel-linkshell-homelab/issue/HOM-1537)); kod wyjścia to najgorszy z trzech. Opis: [.ai/modules/langfuse/kod/README.md](../../../../modules/langfuse/kod/README.md#langfuse-skąd-są-dane-pracy-agentów) |
| `ct103-higiena.timer` | codziennie 07:10 (przegląd co 7 dni albo po 10 scalonych PR) | `.ai/platform/engine/higiena/kod/cykl`: `.ai/platform/engine/higiena/kod/higiena cykl` (HOM-405), potem `.ai/platform/engine/pr-flow/kod/pr-etykiety --uzgodnij` (HOM-1347), `po_scaleniu.py cykl`, `.ai/platform/engine/orca/kod/promocja-uwag cykl` (HOM-684, opisy niżej) i `.ai/platform/engine/linear/kod/porzadek swiezosc` (HOM-2192: alarm, gdy porządek w Linear nie działał od 13 h); drop-in `ct103-zadanie-higiena.conf` daje token GitHub tylko do PR i etykiet (`~/.config/homelab/github-etykiety.env`) i ukrywa `~/.config/gh` z tokenem zapisu (HOM-1960, [podział tokenu](../../../../platform/standards/secrets/README.md#podział-tokenu-github-w-ct-103)) |
| `ct103-sprzatanie.timer` | codziennie 04:40 | `.ai/platform/engine/handoff/kod/sprzataj zdalne --wykonaj`, potem `sprzataj wszystko --wykonaj` (HOM-648, opis niżej) |
| `ct103-tokeny-claude.timer` | co 30 min (:14, :44) | `.ai/platform/services/vaultwarden/kod/tokeny-claude` (HOM-1964): nowy token Claude z sejfu do usług CT 101 i test tokenów raz na dobę. Kod 1 to nowy problem albo ten sam po dobie, więc alarm nie powtarza się co 30 min. Opis: [„Konto Claude”](../../../../platform/services/vaultwarden/kod/README.md#konto-claude-pro-i-max) |
| `ct103-linear.timer` | co 6 h: 00:15, 06:15, 12:15, 18:15 | `.ai/platform/engine/linear/kod/porzadek` (HOM-2192): archiwizuje zamknięte zadania Linear i zakłada zadania, którym Linear wcześniej odmówił. Drop-in `ct103-zadanie-linear.conf` daje token GitHub tylko do odczytu (`~/.config/homelab/github-odczyt.env`) i ukrywa `~/.config/gh`. Opis: [moduł linear](../../../../platform/engine/linear/kod/README.md) |
| `ct103-linear-token.timer` | pon 6:20 | `.ai/platform/engine/pr-flow/kod/linear-token` (HOM-623): nowy token aplikacji Linear „Agenci homelab” (ważny 30 dni). Bez plików aplikacji nic nie zmienia. Opis: [„Linear: decyzja (T3)”](../../../../platform/standards/secrets/README.md#linear-decyzja-t3) |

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
systemctl show ct103-zadanie@slady -p OnFailure
```

Nowe zadanie: dopisać ofertę `kind: job` w `module.yaml` jednostki, potem:

```bash
python3 .ai/platform/engine/okf/kod/module_contracts.py --write
python3 .ai/infra/compute/claude/kod/zadania.py --write
```

Zmiana polecenia działa po scaleniu, nowy albo zmieniony harmonogram po `ssh pve-op deploy claude`: wpis w manifeście ma też `restart`, bo bez niego włączony timer trzyma poprzedni termin (HOM-2330). `pve-op` restartuje tylko timery, których plik się zmienił. Wdrożenie nie usuwa z hosta timera skreślonego zadania: trzeba go wyłączyć i skasować jako root. Dawne polecenia `install-cron` usunięto (HOM-467). Harmonogram `vzdump` sprawdza `python3 .ai/platform/services/audit/kod/vzdump.py` (HOM-468).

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

Stan: `~/.local/state/homelab/higiena.json` (ostatni przegląd, trwający przebieg, a przed startem także tytuł zamówionego przebiegu). Gdy start nie dostał odpowiedzi, następny cykl najpierw szuka w Orce przebiegu o tym tytule i go przejmuje; gdy go nie ma, przez godzinę od zamówienia czeka, a potem skanuje od nowa (HOM-772). Przebieg nieudany albo bez poprawnej listy: kod 1, stan wyczyszczony, następny cykl skanuje od nowa.

## Audyt po scaleniu (HOM-799)

Codziennie po `higiena cykl` to samo zadanie `ct103-zadanie@higiena` (timer `ct103-higiena`, 07:10) uruchamia `.ai/platform/engine/pr-flow/kod/pr-etykiety --uzgodnij`, a potem `.ai/platform/engine/higiena/kod/po_scaleniu.py cykl`. `--uzgodnij` sprawdza przez `pve-op drift json` każdy scalony PR z etykietą `do-wdrożenia`, także po wdrożeniu ręcznym ([HOM-1347](https://linear.app/pawel-linkshell-homelab/issue/HOM-1347)). Audyt nie ma własnego timera, więc wycofanie zmiany niczego po sobie nie zostawia. Kod wyjścia zadania to najgorszy z czterech kroków.

Audyt działa bez modelu i tylko czyta GitHuba (`gh pr list`), rejestr Orki, dziennik zdarzeń (`REVIEW_PASS`/`REVIEW_FAIL`), otwarte zadania wdrożeń w Linearze i `pve-op drift json`. Szuka trzech rzeczy:

- scalony SHA bez PASS recenzji sprzed scalenia (liczą się tylko znaczniki od właściciela repo, rejestr Orki i dziennik zdarzeń; zwolnione są tylko PR-y aplikacji Renovate),
- PR scalony ponad 24 h temu, który nadal ma etykietę `do-wdrożenia`,
- etykieta `recenzja:*` sprzeczna z najnowszym werdyktem.

Każde nowe znalezisko daje jedno zadanie w Linearze (projekt „Dark factory”, klucz idempotencji). Wyjątkiem są PR-y czekające na wdrożenie: jedno zadanie obejmuje cały stos i wymienia jego PR-y, a następne PR-y dochodzą w komentarzu. Gdy PR jest już wymieniony w otwartym zadaniu „Wdrożyć…” albo „Wdrożenie…” z nazwą tego stosu, audyt nic nie zakłada. Nie zakłada też zadania dla stosu, który według `pve-op drift json` jest już wdrożony, gdy etykietę PR-a trzyma inny stos. Tak samo traktuje stos, który się różni, ale najstarsza niewdrożona zmiana jest nowsza niż scalenie PR-a (chyba że PR ma tam plik, którego `drift` nie porównuje). Gdy wszystkie stosy PR-a są zgodne, a etykieta została, zadanie mówi, że do sprawdzenia jest sama etykieta, i wymienia pliki, których `drift` nie potwierdza. Gdy Linear albo `pve-op` nie odpowiada, te PR-y zostają w kolejce na następny dzień, a zadanie kończy się błędem. Raz w tygodniu pojawia się komentarz-podsumowanie w zadaniu „Audyt po scaleniu: tygodniowe podsumowania” (skrypt znajduje je po kluczu `audyt-po-scaleniu:podsumowania`, a gdy go nie ma, tworzy; `archiwizuj-zakonczone` nigdy go nie archiwizuje). PR-y scalone przed 2026-12-01 trafiają tylko na listę zaległości w podsumowaniu. Naprawa znaleziska to osobne zadanie.

```bash
python3 .ai/platform/engine/higiena/kod/po_scaleniu.py skanuj          # znaleziska, nic nie zapisuje
python3 .ai/platform/engine/higiena/kod/po_scaleniu.py cykl --proba    # co by zapisał w Linearze
```

Stan: `~/.local/state/homelab/audyt-po-scaleniu.json` (znane klucze, tygodnie z podsumowaniem).

## Przegląd uwag z recenzji (HOM-684)

Ostatni krok `ct103-zadanie@higiena`: `.ai/platform/engine/orca/kod/promocja-uwag cykl`. Raz na tydzień ISO bierze komentarze recenzji (`orca-pr-review` i dawny znacznik sprzed Orca, warianty `-b`) właściciela repo z poprzedniego pełnego tygodnia (PR pobiera dniami przez `gh pr list --search updated:`; dzień z 500 trafieniami dzieli na połowy aż do jednej sekundy, pełna sekunda kończy przebieg błędem, HOM-1901) i grupuje wiersze FAIL bez modelu. Gdy żadna grupa nie występuje w co najmniej 3 PR, nic nie uruchamia. W przeciwnym razie workflow Orca `promocja-uwag` (Sonnet, `.ai/orca/workflows/promocja-uwag.yaml`) proponuje dla takich grup sprawdzenie, wiersz macierzy `review` albo test, a skrypt zakłada jedno zadanie w projekcie „Dark factory” z kluczem tygodnia. Repozytorium się nie zmienia; wdrożenie propozycji to osobne zadania. Nieudany przebieg: kod 1 (alarm), bez ponowienia w tym tygodniu.

```bash
.ai/platform/engine/orca/kod/promocja-uwag podsumowanie --od 2026-11-13 --do 2026-12-13   # samo grupowanie, nic nie zapisuje
.ai/platform/engine/orca/kod/promocja-uwag cykl --proba                                   # treść zadania dla Orca, nic nie uruchamia
```

Stan: `~/.local/state/homelab/promocja-uwag.json` (ostatni tydzień, trwający przebieg).

## Klucze SSH agenta CT 103: osobny klucz na drogę

> **Stan:** 25 listopada 2026 r. Zadanie: [HOM-590](https://linear.app/pawel-linkshell-homelab/issue/HOM-590) (wiersz T4 w [audycie tożsamości agentów](../../../../platform/standards/secrets/README.md)). Krok 1 ([HOM-624](https://linear.app/pawel-linkshell-homelab/issue/HOM-624)) wykonany 25.11: `ssh docker` i `ssh krytyczne` używają osobnych kluczy; stary klucz usunięty z CT 101 i CT 109 21.12 (krok 6, [HOM-635](https://linear.app/pawel-linkshell-homelab/issue/HOM-635)). Tylko nazwy plików, komentarze kluczy i końcówki odcisków, **bez kluczy prywatnych**.

### Wniosek

Audyt zakładał jeden klucz dla wszystkich dróg. Sprawdzenie `~/.ssh/` w CT 103 pokazało, że **`pve-op`, pas 2 i pas 3 mają już osobne klucze** z komentarzem roli. Wspólny był jeden klucz, `id_ed25519`, i to on był prawdziwą luką (stan przed krokiem 1, do 25.11 10:10):

- otwiera konto `claude` w **CT 101 i CT 109**; w obu kontach grupa `docker` daje praktycznie roota w kontenerze, czyli wszystkie pliki `.env` stosów;
- w CT 101 nie ma żadnych ograniczeń (bez `from=`, bez wymuszonego polecenia);
- używają go i sesje agenta (dowolna diagnoza), i timery (wdrożenia Renovate co 30 min, testy działania, sprzątanie, odczyty dzienników). Log `sshd` w CT 101 pokazuje ten sam odcisk dla każdej z tych ról.

### Stan kluczy (25.11, po kroku 1)

| Plik w CT 103 | Komentarz | Alias w `~/.ssh/config` | Konto docelowe | Ograniczenia na hoście |
|---|---|---|---|---|
| `id_ed25519_ct101` (`…T4`) | `claude@ct103-docker-ct101` | `docker` (CT 101) | `claude`, grupa `docker` | `from="192.168.51.15"`, bez przekazywania agenta, X11 i portów |
| `id_ed25519_ct109` (`…8Yos`) | `claude@ct103-docker-ct109` | `krytyczne` (CT 109) | `claude`, grupa `docker` | `from="192.168.51.15"`, bez przekazywania agenta i X11, przekierowanie tylko na `127.0.0.1:8222` |
| `id_ed25519` (`…950A`), wycofany | `claude@ct103-homelab-agent` | żaden od 25.11 | — | usunięty z obu `authorized_keys` 21.12; pliki `.wycofany` w CT 103 usunięte 21.12.2026 (HOM-635) |
| `id_ed25519_hosts` | `claude@ct103-hosts` | `pve`, `asus` (pas 2) | `claude`, polecenia przez claude-gate | po stronie właściciela ([claude-gate](../../../../platform/engine/claude-gate/kod/README.md#bramka-pasa-2-polecenia-root-agenta-bez-kliknięcia)) |
| `id_ed25519_hosts_ask` | `claude@ct103-hosts-ask` | `pve-ask`, `asus-ask` (pas 3) | `claude` | wymuszone `claude-gate-check <host> ask`; alias łączy się tylko z Claude Code (niżej) |
| `id_ed25519_pve_op` | `pve-op@ct103` | `pve-op` | `pve-agent` | `command="sudo -n /usr/local/sbin/pve-op --ssh"`, `from="192.168.51.15,192.168.51.16"`, `restrict` |

Pierwsze trzy wiersze to krok 1. Pozostałe zostają bez zmian; ich pliki po stronie hostów należą do właściciela (`/etc/claude-gate`, `pve-op`, klasa C).

**Pas 3 tylko z Claude Code ([HOM-2064](https://linear.app/pawel-linkshell-homelab/issue/HOM-2064)).** Zgodę właściciela w pasie 3 daje okno Claude Code w CT 103, a host sprawdza tylko przełącznik. Dlatego [`ssh-pas3.conf`](ssh-pas3.conf) na początku `~/.ssh/config` odmawia `ssh pve-ask` i `ssh asus-ask`, gdy w powłoce nie ma zmiennej `CLAUDECODE` (np. `ssh ct103-orca "ssh pve-ask …"` z laptopa albo timer). To ochrona przed pomyłką, nie izolacja: kto celowo ustawi zmienną albo poda adres i klucz, ominie ją. Od 29.12 blok jest w CT 103; po odtworzeniu konta trzeba go wstawić ponownie (z katalogu repo, jako `claude`):

```bash
cp -p ~/.ssh/config ~/.ssh/config.kopia
{ cat .ai/infra/compute/claude/kod/ssh-pas3.conf; echo; cat ~/.ssh/config.kopia; } > ~/.ssh/config
```

Sprawdzenie z laptopa: `ssh ct103-orca "ssh pve-ask true"` kończy się tekstem „Pas 3 zablokowany”, a `ssh ct103-orca "ssh pve-op help"` działa. Test: `test_ssh_pas3.py`.

Do sprawdzenia przez właściciela przy kroku 1: czy klucz `claude@ct103-homelab-agent` nie jest też wpisany na `pve` albo `asus` (agent nie ma jak tego zobaczyć bez pasa 2):

```
grep -H ct103-homelab-agent /home/claude/.ssh/authorized_keys /root/.ssh/authorized_keys /home/pve-agent/.ssh/authorized_keys 2>/dev/null
```

Pusty wynik na obu hostach = dobrze. Sprawdzone przez właściciela 21.12: pusto na obu.

### Laptop właściciela (WSL)

Od 28.11 laptop właściciela uruchamia Claude Code i Codexa w WSL ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)). Ma **własne klucze**, a klucze CT 103 nie są kopiowane. Hosty widzą adres Wi-Fi laptopa `192.168.51.28` (rezerwacja `pawel`), bo WSL wychodzi przez NAT Windows. Poza domem klucze nie działają: przez tailnet hosty widzą adres routera podsieci.

| Plik w WSL (`~pawel/.ssh/`) | Komentarz | Alias | Konto docelowe | Ograniczenia na hoście |
|---|---|---|---|---|
| `id_ed25519_pve_op` | `pve-op@laptop-wsl` | `pve-op` | `pve-agent` | jak CT 103, `from="192.168.51.28"`; adres także w `SSH_CALLERS` w `pve-op` |
| `id_ed25519_hosts` | `claude@laptop-wsl-hosts` | `pve`, `asus` (pas 2) | `claude` | `command="claude-gate-check <host>"`, `from="192.168.51.28"` |
| `id_ed25519_hosts_ask` | `claude@laptop-wsl-hosts-ask` | `pve-ask`, `asus-ask` (pas 3) | `claude` | `command="claude-gate-check <host> ask"`, `from="192.168.51.28"` |
| `id_ed25519_ct101`, `_ct101_op`, `_ct109` | `claude@laptop-wsl-…` | `docker`, `docker-op`, `krytyczne` | `claude` | jak CT 103, `from="192.168.51.28"` (wpisuje agent) |
| `id_ed25519_ct103` | `claude@laptop-wsl-ct103` | `ct103` | `claude` (CT 103) | `restrict`, `from="192.168.51.28"`, `command="…/.ai/platform/engine/claude-code/kod/laptop-brama"` (wpisuje właściciel) |

Wpisy na hostach `pve` i ASUS dodaje właściciel. Ustawienia zarządzane z [`.ai/platform/engine/claude-code/kod`](../../../../platform/engine/claude-code/kod) leżą w WSL w `/etc/claude-code/managed-settings.json`, tak jak w CT 103.

**Stan 28.11:** `pve-op`, pasy 2–3 na `pve`, `ssh docker` i `ssh krytyczne` działają (hosty widzą `192.168.51.28`; przekierowanie na `127.0.0.1:22` w CT 101 i CT 109 kończy się `administratively prohibited`). Klucz `docker-op` jest przyjęty, ale `ct101-op` nie jest jeszcze zainstalowany w CT 101 (jak opisano niżej). Na ASUS-ie wpisów nie ma (odłożone). Wiersze w CT 101 i CT 109, wpisane przez właściciela z `pve`, mają ograniczenia: `docker` `from="192.168.51.28",no-agent-forwarding,no-X11-forwarding,no-port-forwarding`; `docker-op` `command="/usr/local/sbin/ct101-op --ssh",from="192.168.51.28",restrict`; `krytyczne` `from="192.168.51.28",no-agent-forwarding,no-X11-forwarding,permitopen="127.0.0.1:8222"`.

**Stan 12.12** ([HOM-1501](https://linear.app/pawel-linkshell-homelab/issue/HOM-1501); właściciel zdecydował 11.12, że stanowisko w WSL zostaje):

| Host | Klucze `laptop-wsl` | Jak sprawdzone |
|---|---|---|
| `pve` | `pve-op`, pas 2, pas 3 | Z WSL: `ssh pve-op` odpowiada; `ssh pve` i `ssh pve-ask` przechodzą przez claude-gate i przy wyłączonym przełączniku są zatrzymywane tak samo jak z CT 103 (`ssh pve-op gate-decisions`: `lane` 2 i 3, `layer` `toggle`, `decision` `stop`). Treści `authorized_keys` agent nie czyta: pas 2 jest wyłączony, a `pve-op` nie czyta dziennika `ssh.service`. |
| CT 101 | `docker` (`…VtE`), `docker-op` (`…6Ak`) | Odczyt `authorized_keys`: ograniczenia jak wyżej; `docker-op` jest już zainstalowany, wymuszone polecenie `ct101-op --ssh` odpowiada. |
| CT 109 | `krytyczne` (`…+Yc`) | Odczyt `authorized_keys`: ograniczenia jak wyżej. |
| ASUS | pas 2, pas 3 | Wiersze dopisał właściciel ([HOM-1516](https://linear.app/pawel-linkshell-homelab/issue/HOM-1516)). Z WSL `ssh asus` i `ssh asus-ask` przechodzą przez claude-gate i przy wyłączonym przełączniku są zatrzymywane (`gate-decisions`: `host` `asus`, `lane` 2 i 3, `layer` `toggle`); `ssh -v` pokazuje przyjęte odciski `…Z9ok` i `…bmpU`. |

Odciski kluczy pasów z WSL: pas 2 `claude@laptop-wsl-hosts` `…Z9ok`, pas 3 `claude@laptop-wsl-hosts-ask` `…bmpU`. Dziennik decyzji claude-gate nie zapisuje, skąd przyszło polecenie. Odcisk klucza widać tylko w dzienniku `sshd` hosta: `Accepted publickey for claude from 192.168.51.28 … ED25519 SHA256:…`.

Codex działa na tym samym koncie, więc widzi te klucze. Reguły z [`.ai/platform/engine/codex/kod`](../../../../platform/engine/codex/kod) zostawiają mu do `pve` i ASUS-a tylko `ssh pve-op` (zabezpieczenie przed pomyłką, nie granica bezpieczeństwa). Do CT 103 Codex nie ma dostępu.

Klucz `ct103` uruchamia w CT 103 tylko recenzję, scalanie, przekazanie i wdrożenie ze smoke ([HOM-757](https://linear.app/pawel-linkshell-homelab/issue/HOM-757)); instalacja i granice: [`.ai/platform/engine/claude-code/kod`](../../../../platform/engine/claude-code/kod/README.md).

Zgodność stanowiska (narzędzia, wersje, MCP, aliasy SSH, ustawienia zarządzane, reguły Codexa, przypięty `gh`, połączenie laptopa z CT 103) sprawdza `.ai/platform/engine/claude-code/kod/stanowisko-check`; uruchom go w CT 103 albo w WSL, kod 0 = zgodne. Kluczy na hostach nie sprawdza.

### Laptop właściciela (Windows, aplikacja Orca)

Aplikacja Orca na Windowsie łączy się z CT 103 jako hostem `ct103-orca` (`192.168.51.15`, konto `claude`): serwer Orca i terminale agentów ([HOM-768](https://linear.app/pawel-linkshell-homelab/issue/HOM-768)). Używa windowsowego `~/.ssh/config` i klucza `~/.ssh/id_ed25519` (`pawel@LAPTOP-2V7F9JBU`), tego samego co dla `ct104-orca`. Klucz wymienia właściciel.

| Klucz | Alias | Konto docelowe | Ograniczenie na hoście |
|---|---|---|---|
| `pawel@LAPTOP-2V7F9JBU` | `ct103-orca` | `claude` (CT 103), pełna powłoka | `from="192.168.51.28"` (wpisuje właściciel, [HOM-1528](https://linear.app/pawel-linkshell-homelab/issue/HOM-1528)) |

Decyzja właściciela z 13.12: z `from=` klucz działa tylko z domowej sieci, nie przez tailnet (tam hosty widzą adres routera podsieci). Sesje startowane z Orki na `ct103-orca` widać w Orce; sesje, które CT 103 startuje sam (`.ai/platform/engine/handoff/kod/handoff` przez `claude --bg`, timery), widać tylko w aplikacji Claude (Remote Control) i tak zostaje.

### Kto używa `ssh docker` i `ssh krytyczne`

| Grupa | Wywołujący | Co robi w CT 101 / CT 109 |
|---|---|---|
| Odczyt stałego pliku | `zdarzenia-hostow`, `claude-usage`, `langfuse-zrodla`, `glos/przejecia.py` (od HOM-636 przez `ssh docker-op`) | `czytaj` jednego dziennika (`kopia-zdarzenia.jsonl`, `claude-koszty.jsonl`, dziennik przejęć) |
| Stan Dockera | `wdroz.py` (renowacja co 30 min, `:20` i `:50`), `smoke.py` (co 30 min, `:07` i `:37`) | `docker ps`, `inspect`, `logs`, `compose exec` testu działania, `doveadm` w poczcie |
| Zmiana według stałego przepisu | `sprzatanie.py` (co godzinę o `:10`), `strona-okf` | usuwanie nieużywanych obrazów; zapis strony do `/opt/wiedza/strona` |
| Zmiana z dowolnymi argumentami | `homepage/zrzuty.py`, `paperless/konto-podgladu.py`, `sekret --host docker` | `docker run` przeglądarki, `manage.py shell` Paperlessa, zapis pliku sekretu przez stdin |
| Tunel do sejfu | `sekret --tunel krytyczne` | przekierowanie na `127.0.0.1:8222` w CT 109 |
| Sesja agenta | dowolna sesja CT 103 | diagnoza, polecenia ręczne |

Wdrożenia stosów (`app-deploy`, `app-rollback`) idą przez `pve-op`, nie przez `ssh docker`.

### Czy `ssh docker` da się ograniczyć

Tak, ale nie w całości:

- **Odczyt stałego pliku, stan Dockera i sprzątanie** mieszczą się w zamkniętej liście operacji bez wolnych argumentów, tak jak `pve-op`. Wymuszone polecenie `ct101-op --ssh` czyta `SSH_ORIGINAL_COMMAND` i przyjmuje tylko np. `czytaj <nazwa z listy>`, `ps`, `inspect <kontener>`, `logs <kontener> [--since]`, `smoke <stos>` (polecenie testu z `smoke.json`), `sprzatanie`. To pokrywa wszystkie timery poza `ct103-strona-okf`, czyli ruch, który idzie co 30 minut bez człowieka.
- **`docker run`, `compose exec ... shell` i dowolna diagnoza** z definicji dają roota w kontenerze; wymuszone polecenie, które je przepuszcza, nic nie ogranicza. Te drogi zostają na osobnym, pełnym kluczu z `from=` i są widoczne w logu jako osobny odcisk.
- `ct101-op` musi należeć do roota w CT 101 (instalacja przez `pve-op deploy`, jak inne komponenty `deploy/`). Plik należący do `claude` agent mógłby sam poszerzyć.
- Tunel do sejfu wymaga `permitopen="127.0.0.1:8222"`; klucz CT 109 nie może mieć `restrict` bez tego wyjątku.

### Propozycja: klucze docelowe

| Nowy plik w CT 103 | Komentarz | Alias | Wpis w `authorized_keys` (konto `claude`) | Kto używa |
|---|---|---|---|---|
| `id_ed25519_ct101` | `claude@ct103-docker-ct101` | `docker` | CT 101: `from="192.168.51.15",no-agent-forwarding,no-X11-forwarding,no-port-forwarding` | sesje, `smoke.py` (także w renowacji), `zrzuty.py`, `paperless/konto-podgladu.py`, `sekret --host docker`, `strona-okf` |
| `id_ed25519_ct109` | `claude@ct103-docker-ct109` | `krytyczne` | CT 109: `from="192.168.51.15",no-agent-forwarding,no-X11-forwarding,permitopen="127.0.0.1:8222"` | sesje, `wdroz.py` dla stosów CT 109, `zrzuty.py` (Homepage w CT 109), tunel sejfu |
| `id_ed25519_ct101_op` | `claude@ct103-ct101-op` | `docker-op` | CT 101: `command="/usr/local/sbin/ct101-op --ssh",from="192.168.51.15",restrict` | timery: `wdroz.py` w renowacji, sprzątanie obrazów, odczyty dzienników (HOM-636) |
| bez zmian | | `pve`, `asus`, `pve-ask`, `asus-ask`, `pve-op` | bez zmian | jak dziś |

Efekt: przejęcie klucza timerów nie daje powłoki, a każda rola ma w logu `sshd` własny odcisk (`Accepted publickey for claude ... ED25519 SHA256:...`).

### Plan wymiany bez przerwy w nocnych wdrożeniach

Renowacja działa co 30 minut (`:20`, `:50`), testy działania i `strona-okf` o `:07` i `:37`, nocne kopie 01:00–04:47. Zmiana pliku `~/.ssh/config` działa od następnego wywołania `ssh`, więc wystarczy wykonać przełączenie między przebiegami, np. w oknie `:10`–`:18`, poza nocą i niedzielą 07:10.

Krok 1 ([HOM-624](https://linear.app/pawel-linkshell-homelab/issue/HOM-624)), osobne klucze CT 101 i CT 109 (agent, bez właściciela; konto `claude` w obu CT należy do agenta). Punkty 1–5 wykonane 25.11; sprawdzone też odmowy: przekierowanie portu kluczem CT 101 i przekierowanie na inny port kluczem CT 109 kończą się `administratively prohibited`:

1. `ssh-keygen -t ed25519 -N '' -C claude@ct103-docker-ct101 -f ~/.ssh/id_ed25519_ct101` i tak samo dla `ct109`.
2. Dopisać nowy klucz publiczny z ograniczeniami do `authorized_keys` w CT 101 i CT 109 **obok** starego; stary nadal działa.
3. Sprawdzić nowy klucz bez zmiany konfiguracji: `ssh -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519_ct101 claude@192.168.51.12 true` (tak samo CT 109 i tunel `sekret --tunel krytyczne`).
4. W oknie `:10`–`:18` podmienić `IdentityFile` w `Host docker` i `Host krytyczne` (zapis do pliku tymczasowego i `mv`, bez chwili z pustym plikiem); `ssh -G docker | grep identityfile`.
5. Sprawdzić najbliższy przebieg: `journalctl -u homelab-renowacja -u homelab-smoke --since -40min` bez błędów SSH.
6. Wykonane 21.12 ([HOM-635](https://linear.app/pawel-linkshell-homelab/issue/HOM-635)). Konto `claude` nie czyta logu `sshd`, więc zamiast niego: `~/.ssh/id_ed25519` w CT 103 przemianowany na `.wycofany`, potem `ssh docker`, `ssh krytyczne`, `sekret lista` i przebiegi renowacji i testów bez błędów SSH; brak kopii klucza w CT 104 i WSL laptopa. Wiersz `claude@ct103-homelab-agent` usunięty z `authorized_keys` w CT 101, potem w CT 109 (plik tymczasowy i `mv`); stary klucz jest teraz odrzucany. Pliki `.wycofany` usunięto 21.12.2026 (HOM-635).

Krok 2 ([HOM-625](https://linear.app/pawel-linkshell-homelab/issue/HOM-625)), `ct101-op` dla timerów (PR z komponentem `deploy/` i jego testami, wdrożenie przez `pve-op deploy`):

> **Stan:** komponent działa; klucz, operacje, instalację i przełączanie timerów opisuje [README komponentu `docker`](../../docker/kod/README.md) (HOM-1732).

1. Skrypt `ct101-op` z zamkniętą listą z sekcji wyżej, log każdego wywołania (`journalctl -t ct101-op` w CT 101). Wpis w `sudoers` okazał się zbędny (stan wyżej).
2. Nowy klucz `id_ed25519_ct101_op` z wymuszonym poleceniem w CT 101 (szczegóły w README komponentu, link wyżej).
3. Timery po kolei przechodzą na `docker-op` ([HOM-636](https://linear.app/pawel-linkshell-homelab/issue/HOM-636)): każdy przez własną zmienną hosta w nakładce `docker-op.conf` swojej jednostki. Odczyty dzienników przełączone: `zdarzenia-hostow` (nakładka instancji `ct103-zadanie@`), `langfuse-zrodla` (zmienna w `cykl` części `langfuse`), `przejecia.py` (zmienna w `ct103-weekly` modułu `glos`) i `claude-usage` (stan w [README komponentu `docker`](../../docker/kod/README.md)). Sprzątanie obrazów przełączone: `homelab-sprzatanie` (nakładka `homelab-sprzatanie-docker-op.conf`, [HOM-1929](https://linear.app/pawel-linkshell-homelab/issue/HOM-1929)). Renowacja przełączona: `wdroz.py` w `homelab-renowacja` (nakładka `homelab-renowacja-docker-op.conf`, [HOM-1927](https://linear.app/pawel-linkshell-homelab/issue/HOM-1927); `smoke.py` zostaje na `docker`). Każdy po przełączeniu: jeden przebieg próbny (`przejecia.py --proba`, `sprzatanie.py --sucho`, `zdarzenia-hostow --dry-run`; `wdroz.py` i `smoke.py` nie mają trybu próbnego, więc ręczne wywołanie dla jednego stosu i odczyt wyniku) i jeden prawdziwy, potem następny.
4. Gdy wszystkie timery są na `docker-op`, klucz `docker` przestaje być potrzebny bez człowieka; można rozważyć wyłączanie go poza sesją (osobne zadanie).

### Poza zakresem

Pliki `/etc/claude-gate`, `pve-op` i klucze pasów 2–3 (klasa C, właściciel), klucz tunelu CT 104 do sejfu ([sejf dla agentów](../../../../platform/services/vaultwarden/kod/README.md#sejf-agenci)) i zapora CT 103 ([HOM-247](https://linear.app/pawel-linkshell-homelab/issue/HOM-247)); po jej włączeniu port 22 CT 101 zostaje otwarty dla CT 103, więc zapora nie zastępuje podziału kluczy.

## Wdrożenie i testy

`ssh pve-op deploy claude` (komponent w `.ai/platform/services/pve-op/kod/policy.toml`, `manifest.json` obok). Kopia: brak danych do kopiowania, stan odtwarza się sam; CT 103 jest w nocnym `vzdump`. Aktualizacje: Python i system przez `unattended-upgrades`; skrypty z repo przez `pve-op deploy`.

```bash
python3 .ai/infra/compute/claude/kod/test_ct103_zadanie_alarm.py
```

## Node.js, pyright, claude-hud i okf w CT 103 (HOM-374, HOM-452)

Konto `claude` w CT 103 nie ma `sudo`, więc narzędzia stoją w `~/.local` i aktualizuje je skrypt [`.ai/infra/compute/claude/kod/node-update`](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/compute/claude/kod/node-update) (apt nie widzi tych plików). W CT 103 jest też `nodejs` 20 z Debiana (apt, `/usr/bin/node`; zainstalował go właściciel 06.12.2026, [HOM-1100](https://linear.app/pawel-linkshell-homelab/issue/HOM-1100)), który poprawki bezpieczeństwa dostaje przez [unattended-upgrades](../../../updates/unattended-upgrades/kod/README.md). Używa go powłoka `ssh` bez logowania; `merge-guard.service` ma `~/.local/bin` na początku `PATH`, więc etap `run_checks` bramki wykonuje testy panelu (`PanelBlocks`) tym Node 22. Gdy `node` nie ma wcale, testy panelu kończą się błędem zamiast pominięcia.

| Warstwa | Skąd | Aktualizacja |
|---|---|---|
| Node.js (LTS 22, wymóg claude-hud: ≥ 22.18) | `nodejs.org/dist`, suma SHA-256 z `SHASUMS256.txt` | codziennie 05:25, najnowsze 22.x LTS, stara wersja jest usuwana |
| `pyright` (wtyczka `pyright-lsp`) | npm, `~/.local/bin/pyright` | codziennie 05:25, `pyright@latest` |
| claude-hud (pasek stanu) | commit przypięty w skrypcie (`HUD_COMMIT`) | tylko przez PR, bez automatu |
| `okf` (okf-agent-memory: wyszukiwarka kart wiedzy agentów i serwer MCP) | wydanie GitHub przypięte w skrypcie (`OKF_VERSION`), suma SHA-256 z `checksums.txt` wydania | Renovate otwiera PR z nową wersją (klasa C, scala właściciel); po merge'u skrypt instaluje ją o 05:25 |
| `gh` (GitHub CLI; skrypty repo wołają `~/.local/bin/gh`, HOM-757) | wydanie GitHub przypięte w skrypcie (`GH_VERSION`), suma SHA-256 z listy wydania | Renovate otwiera PR z nową wersją (scala właściciel); w CT 103 instaluje ją skrypt o 05:25 |

- Harmonogram: timer `ct103-node-update` (05:25) z komponentu `claude` (HOM-418), wcześniej wpis w crontabie konta `claude`. Skrypt można uruchomić ręcznie (`.ai/infra/compute/claude/kod/node-update [all|node|pyright|hud|okf|gh]`). W WSL na laptopie robi to osobny timer (sekcja „Narzędzia agenta w WSL na laptopie”); różnicę wersji pokazuje `stanowisko-check`.
- `statusLine` w `.claude/settings.json` uruchamia `~/.local/bin/node ~/.local/share/claude-hud/hud.mjs`. claude-hud nie ma zależności ani zapytań sieciowych. Ustawienie jest w repo, więc dotyczy też sesji poza CT 103 (np. przebiegów Orca w CT 104); bez `~/.local/bin/node` pasek stanu jest po prostu pusty. Na laptopie z natywnym Windows claude-hud nie jest instalowany (decyzja właściciela 2026-12-13, [HOM-1035](https://linear.app/pawel-linkshell-homelab/issue/HOM-1035)).
- Zmiana wersji claude-hud: nowy commit w `HUD_COMMIT` po przejrzeniu zmian (klasa C).
- Sprawdzenie: `~/.local/bin/node -v`, `~/.local/bin/pyright --version`, `~/.local/bin/okf version`, `~/.local/bin/gh --version`, `journalctl -u ct103-zadanie@node-update -n 30`.

## Narzędzia agenta w WSL na laptopie (HOM-1527)

Timer użytkownika `homelab-node-update` w WSL (Debian, konto `pawel`, bez `sudo`) codziennie doprowadza `node`, `pyright`, `okf` i `gh` w `~/.local` do wersji z `main`. claude-hud nie jest tu instalowany.

Pakiety apt w WSL aktualizuje osobno `unattended-upgrades` z tą samą konfiguracją co w kontenerach (tylko security, bez restartu; włączone przez właściciela, [HOM-1534](https://linear.app/pawel-linkshell-homelab/issue/HOM-1534)).

- **Co robi:** `git pull --ff-only` kopii `~/.local/share/homelab/main-ro`, potem z niej `node-update pyright` (razem z `node`), `okf` i `gh`. Gdy `pull` się nie uda, działa starsza kopia.
- **Harmonogram:** raz na dobę (`OnCalendar=daily`, `Persistent=true`, losowe opóźnienie do 5 min). WSL działa tylko wtedy, gdy jest uruchomiony: pominięty termin rusza po najbliższym starcie. Po nieudanym przebiegu następna próba jest dopiero w kolejnym terminie.
- **Instalacja** (w WSL, w klonie repo): `.ai/infra/compute/claude/kod/node-update instaluj-wsl`. Pliki timera i usługi nie aktualizują się same: po ich zmianie w skrypcie uruchom instalację ponownie.
- **Sprawdzenie:** `systemctl --user list-timers homelab-node-update.timer`, `journalctl --user -u homelab-node-update -n 30`, `.ai/platform/engine/claude-code/kod/stanowisko-check` (brak wierszy `DIFF okf`, `DIFF gh`).
- **Wyłączenie:** `systemctl --user disable --now homelab-node-update.timer`.
