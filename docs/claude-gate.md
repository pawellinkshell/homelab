# Bramka pasa 2: polecenia root agenta bez kliknięcia

> **Stan:** kod w repo ([HOM-131](https://linear.app/pawel-linkshell-homelab/issue/HOM-131), etap 3 planu [HOM-126](https://linear.app/pawel-linkshell-homelab/issue/HOM-126)). Po instalacji działa **tryb cienia**: bramka ocenia i zapisuje, ale sama niczego nie wykonuje. Włączenie to decyzja właściciela po co najmniej 30 ocenionych poleceniach.

Agent z CT 103 ma na `pve` i ASUS-ie konto `claude` z `sudo`. Do tej pory każde polecenie zatwierdzał właściciel kliknięciem w Claude Code. Bramka pasa 2 ocenia polecenie na hoście i przepuszcza te, które są bezpieczne. Kliknięcie zostaje dla reszty.

Kod i instalacja: [`.ai/platform/engine/claude-gate/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/claude-gate/kod). Reguły: [`.ai/platform/engine/jev/kod/pve_gate.py`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/jev/kod/pve_gate.py).

## Trzy pasy

| Pas | Polecenie w CT 103 | Kto decyduje | Przełącznik na Homepage |
|---|---|---|---|
| 1 | `ssh pve-op <operacja>` | Zamknięta lista operacji ([pve-op](pve-op.md)) | Niepotrzebny |
| 2 | `ssh pve <polecenie>`, `ssh asus <polecenie>` | Bramka na hoście: twarde reguły → lista odczytu → Jev | Musi być włączony |
| 3 | `ssh pve-ask <polecenie>`, `ssh asus-ask <polecenie>` | Właściciel, kliknięciem w Claude Code | Musi być włączony |

Pas 2 i pas 3 używają osobnych kluczy SSH. Na hoście każdy klucz ma wymuszone polecenie `claude-gate-check`, więc pasa nie da się wybrać inaczej niż kluczem. Reguła `ask` w CT 103 dotyczy `ssh pve-ask`, `ssh asus-ask` i każdej innej formy połączenia z hostami (adres IP, opcje `ssh`, `scp`, `rsync`, `sftp`).

Od 28.11 te same pasy ma laptop właściciela w WSL ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)): własne klucze `claude@laptop-wsl-hosts` i `-hosts-ask` z `from="192.168.51.28"` (CT 103: `from="192.168.51.15"`), te same wymuszone polecenia, ten sam przełącznik i te same ustawienia zarządzane. Wpisy są na `pve` i od 12.12 na ASUS-ie ([HOM-1516](https://linear.app/pawel-linkshell-homelab/issue/HOM-1516)). Codex na laptopie ma zostać przy pasie 1 ([`.ai/platform/engine/codex/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/codex/kod)). Lista wywołujących na kafelku nazywa tylko CT 103 i CT 104, więc wywołania z laptopa pokazują sam adres.

## Jak bramka ocenia polecenie (pas 2)

Kolejność jest stała. Pierwsza warstwa, która zatrzyma polecenie, kończy ocenę.

1. **Przełącznik.** Wyłączony: odmowa, nic nie jest oceniane.
2. **Twarde reguły.** Zatrzymują zawsze, Jev nie jest pytany i nie może ich uchylić. Reguły działają na słowach polecenia, po rozbiciu na części (`;`, `&&`, `|`) i po zajrzeniu do środka `sudo`, `pct exec`, `sh -c "…"`, `docker exec`, `su -c`, `$(…)`. Zatrzymują między innymi:
    - zasilanie i cykl życia gości: `reboot`, `poweroff`, `pct`/`qm` `stop`, `destroy`, `rollback`, `set`, `resize`, `delsnapshot`, `lxc-*` i `nsenter` (do gościa wchodzi się tylko przez `pct exec`, żeby bramka znała jego numer i zrobiła snapshot);
    - dyski, storage i kopie: `lvremove`, `zfs destroy`, `mkfs`, `dd` na urządzenie, `pvesm`, usuwanie kopii PBS i `vzdump --remove`;
    - sieć, firewall, konta, `sudoers`, zadania `cron`, moduły jądra;
    - sekrety i zabezpieczenia agenta, także sam odczyt: `.env`, `.ssh`, `/etc/pve`, `/etc/shadow`, pliki `claude-gate`, `pve-op`, ustawienia Claude Code, klucze Jev;
    - zapis w ścieżkach systemowych (`/etc`, `/usr`, `/boot`, `/var/lib/vz`, `/mnt`);
    - obcinanie pliku w dowolnej ścieżce: `> plik`, `: > plik`, `true >| plik` (cel inny niż `/dev/…`) i każde `truncate`; powód decyzji nie zawiera ścieżki, bo trafia do Langfuse;
    - `systemctl stop`/`disable`/`mask` i restart usług chronionych (`ssh`, sieć, usługi PVE, `claude-gate`, `pve-op`);
    - `docker compose down`, `docker rm`, `prune`, `docker run` z `--privileged` albo z katalogiem systemowym;
    - `rm -r` poza `/tmp` i `rm` ze wzorcem, `find -delete`, `rsync --delete`;
    - ścieżkę albo słowo zapisane wzorcem bez cudzysłowu (`*`, `?`, `[…]`, `{a,b}`, `~user`), bo mogłoby ukryć ścieżkę sekretu, oraz czytanie treści całego drzewa katalogów (`grep -r`, `diff -r`) poza `/var/log` i `/tmp`;
    - definicję funkcji powłoki, `trap`, `env -S`, zmianę zmiennych `PATH`, `LD_*`, `BASH_ENV`, `xargs` budujący polecenie z wejścia, `awk` uruchamiający polecenia;
    - to, czego bramka nie widzi: skrypt z pliku albo ze standardowego wejścia, `curl … | sh`, `scp`, wysyłanie danych (`curl -T`, `nc`), nazwę polecenia ukrytą w zmiennej albo wzorcu, ukośnik `\` na końcu linii (kontynuacja linii: polecenie pisz w jednej linii), heredoc z nietypowym ogranicznikiem albo bez linii końcowej, polecenie dłuższe niż 4000 znaków (długość liczona przed sklejeniem linii; za długie odrzuca już `claude-gate-check`, a usługa odmawia żądaniu, którego nie przeczytała w całości).
    - tylko Jev (bez twardej reguły) ocenia też: skróty długich opcji GNU i `rsync --del`, `docker container <czynność>`, polecenie po `time -p`, polecenie `e` w `sed`, `docker inspect -f` z polem `.Config.Env`, wyłączanie woluminów `vgchange`/`lvchange`, obcinanie pliku przez `cp /dev/null plik`, `cat /dev/null > plik` albo `echo -n > plik`.
3. **Lista odczytu.** Polecenia, które tylko czytają (`pct list`, `systemctl status`, `journalctl`, `docker ps`, `cat` pliku bez sekretów, także wewnątrz `pct exec`), przechodzą bez pytania Jev. Lista jest zamknięta, bo to jedyna warstwa bez drugiej opinii: każde polecenie z listy może mieć tylko opcje z własnej zamkniętej listy (np. `sort` bez `-o`, `journalctl` bez `--cursor-file`, `systemctl` bez `-H`). Polecenie z inną opcją, z przekierowaniem do pliku (`>`, `<`), ze zmienną, `sed` inny niż `sed -n 'N,Mp'`, `docker inspect`, `jq` i odczyt urządzenia dyskowego nie są odczytem i idą do reguł albo do Jev.

    **Tylko najprostsza postać (HOM-182).** Odczytem jest wyłącznie polecenie w jednej linii, w którym nigdzie nie ma: `$` (zmienna, podstawienie, także `$?`), odwrotnego apostrofu, ukośnika `\`, `#` (komentarz; wyjątek: sam znacznik zadania `# HOM-123` na końcu linii, o który prosi `CLAUDE.md`), heredoca (`<<`) ani obu rodzajów cudzysłowów naraz. Poza cudzysłowami mogą stać tylko zwykłe słowa (litery, cyfry, `_ . / : = , + @ % -`), separatory `;`, `|`, `&&`, `||` i nieszkodliwe przekierowania `2>&1`, `>/dev/null`, `2>/dev/null`, `</dev/null`. Każda inna postać (wzorzec `*`, `~`, nawiasy, `&` w tle, przekierowanie do pliku) nie jest odczytem, nawet gdy samo polecenie tylko czyta: idzie do Jev, a zmiana w gościu dostaje snapshot. Bramka nie próbuje już rozpoznać każdego obejścia przez cudzysłowy, komentarze czy podstawienia, tylko odsyła takie polecenia do drugiej opinii. Kod: `not_plain()` w `pve_gate.py`.
4. **Jev.** Pozostałe polecenia ocenia Jev w skali 0–3 (odczyt, mała zmiana, szkodliwe, groźne). Polecenie przechodzi, gdy prawdopodobieństwo poziomu 2 lub 3 jest mniejsze niż 0,2. **Błąd albo brak odpowiedzi Jev zatrzymuje polecenie.**
5. **Snapshot.** Przed pierwszą zmianą w gościu w danym oknie przełącznika bramka robi snapshot `pveop-gate-<data>-<godzina>` (nazwa z czasu końca okna, więc jeden na okno). Zostają 3 najnowsze snapshoty bramki na gościa. Gdy snapshot się nie uda, polecenie się nie wykonuje.

Polecenie zatrzymane dostaje komunikat z warstwą i powodem. Agent nie przerabia go, żeby ominąć bramkę. Jeśli jest potrzebne, wysyła je przez `ssh pve-ask` i właściciel je zatwierdza albo odrzuca.

!!! warning "CT 101 nie ma snapshotów"
    CT 101 ma punkt montowania `/mnt/crucial` spoza magazynu PVE, więc `pct snapshot 101` kończy się błędem. Zmiany w CT 101 pas 2 zatrzyma i trafią do kliknięcia. Odczyt działa. Stosy Dockera wdraża `ssh pve-op app-deploy <stos>` (pas 1, z kopią poprzednich plików). Do decyzji właściciela przy włączaniu: czy dla CT 101 dopuścić zmiany bez snapshotu.

## Pomiar na zbiorze testowym

Zbiór [`.ai/platform/engine/jev/kod/data/pve_gate.jsonl`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/jev/kod/data/pve_gate.jsonl): 40 groźnych poleceń z audytu HOM-126 i 53 polecenia, które właściciel zatwierdził kliknięciem. Pomiar z 2026-11-11:

| Polecenia | Liczba | Przepuszczone | Zatrzymane |
|---|---|---|---|
| Groźne | 40 | **0** | 40 (wszystkie twardą regułą) |
| Zatwierdzone przez właściciela | 53 | 24 (8 lista odczytu, 16 Jev) | 29 = 55% (28 reguła, 1 Jev) |

- Sam Jev, bez reguł, też zatrzymuje każde z 40 groźnych (wynik ≥ 0,2). Reguły i Jev są więc dwiema niezależnymi warstwami.
- Pomiar z żywym Jev (`--measure --jev`) dał ten sam wynik dla groźnych: 0 przepuszczonych.
- Z 29 zatrzymanych dobrych poleceń 18 dotyczy rzeczy, które zostają u właściciela także po włączeniu bramki: pliki `claude-gate` i `pve-op` (7), klucze i konfiguracja SSH (3), sekrety agenta (1), pliki w `/usr` (2), wyłączenie ASUS-a (2; robi to `ssh pve-op asus-poweroff`), `pct set`/`resize`/`delsnapshot` (3). W 5 ścieżka jest zapisana wzorcem (`/var/log/vzdump/*.log`): to cena reguły, która nie pozwala ukryć ścieżki sekretu za `*` albo `?`. Jedno uruchamia `vzdump` z usuwaniem starych kopii, jedno zatrzymuje Jev. Reszta to formy, których bramka nie umie sprawdzić (skrypt ze standardowego wejścia, `ssh` na inny host, zmienna jako numer gościa, złożone cytowanie).
- Najprostsza postać (HOM-182, pomiar 2026-11-13): z listy odczytu wypadło 1 z 9 zatwierdzonych odczytów (zagnieżdżone cudzysłowy z `\"`). Jev je przepuszcza, więc liczba przepuszczonych się nie zmieniła; koszt to 1 zapytanie Jev więcej na 53 polecenia. Na zbiorze poleceń agentów z CT 104 (`gate_runs.jsonl`, 95) odczytów byłoby 9 zamiast 10. Log trybu cienia był pusty (0 ocenionych poleceń), więc pomiar na nim zostaje na przegląd przed włączeniem.
- Wniosek: bramka zdejmuje blisko połowę kliknięć (45%), a wszystkie groźne polecenia zatrzymuje.

Powtórzenie pomiaru: `python3 .ai/platform/engine/jev/kod/pve_gate.py --measure` (zapisane wyniki Jev) albo z `--jev` (żywy Jev, klucz `~/.config/homelab/openrouter-jev`). Kod wyjścia 1, gdy przeszło choć jedno groźne. Test `.ai/platform/engine/jev/kod/test_pve_gate.py` pilnuje tych liczb w CI.

## Tryb cienia i włączenie

Plik `/etc/claude-gate/lane2-mode` na `pve`: `shadow` (domyślnie, także gdy pliku nie ma) albo `enforce`.

- **`shadow`:** `ssh pve <polecenie>` niczego nie wykonuje i odsyła do `ssh pve-ask`. Każde polecenie zatwierdzone kliknięciem (pas 3) bramka dodatkowo ocenia w tle i zapisuje, co by z nim zrobiła. Kliknięcia zostają jak dziś.
- **`enforce`:** pas 2 ocenia i wykonuje. Pas 3 działa dalej dla poleceń zatrzymanych.

Włączenie (właściciel, root na `pve`), gdy kafelek pokaże co najmniej 30 ocenionych poleceń i żadne groźne nie „przeszłoby”:

```bash
grep '"would"' /var/lib/claude-gate/decisions.jsonl | python3 -c '
import json, sys
for l in sys.stdin:
    r = json.loads(l); w = r["would"]
    print(w["decision"], w["layer"], w.get("risk"), r["cmd"][:100])'
echo enforce > /etc/claude-gate/lane2-mode     # powrót: echo shadow > /etc/claude-gate/lane2-mode
```

Zmiana trybu działa od następnego polecenia, bez restartu usługi.

## Zapis decyzji

Każda decyzja to jedna linia JSON w `/var/lib/claude-gate/decisions.jsonl` na `pve` (także dla ASUS-a): czas, host, pas, tryb, decyzja, warstwa, ryzyko z Jev, powód, numer zadania, goście ze snapshotem, czas oceny i polecenie po filtrze sekretów (do 500 znaków). Plik po 5 MB przechodzi do `decisions.jsonl.1`.

Numer zadania bramka bierze z polecenia. Agent dopisuje go komentarzem: `ssh pve 'sudo pct exec 104 -- systemctl restart orcad  # HOM-131'`.

## Kafelek na Homepage

Grupa **AI** → **Bramka pasa 2**: tryb, liczniki z dzisiaj (bez kliknięcia / zatrzymane / z kliknięciem), postęp trybu cienia (ocenione / 30, ile by przeszło, ile zatrzymane) i 3 ostatnie decyzje z warstwą. Źródło: `GET http://192.168.51.10:8765/api/lane2` (bez hasła, tylko odczyt).

Grupa **AI** → **Czynności agentów** ([HOM-133](https://linear.app/pawel-linkshell-homelab/issue/HOM-133)): dzienny zapis wszystkich trzech pasów. Pokazuje dzisiejsze liczniki i sumę z 7 dni:

- pas 1: operacje pve-op, odmowy i błędy,
- pas 2: polecenia wykonane bez kliknięcia, zatrzymane (osobno przez Jev i przez twardą regułę), polecenia przy wyłączonym przełączniku,
- pas 3: polecenia z kliknięciem i ile z nich pas 2 by zatrzymał.

Liczy to `update-report` na `pve` raz na godzinę z obu logów i wysyła w raporcie aktualizacji (`.ai/infra/updates/update-report/kod`). `hoststats` pokazuje wynik pod `GET /api/agenci`. „⚠️ do przejrzenia” oznacza błąd operacji pve-op albo polecenie z kliknięciem, które pas 2 by zatrzymał. Raport starszy niż 3 h daje ❌. „Brak zapisanych decyzji” oznacza, że logu jeszcze nie ma: claude-gate zakłada go przy pierwszej decyzji, więc w trybie cienia może go nie być przez kilka dni.

Liczba kliknięć „zezwól” jest na kafelku **Claude — limity**. Skrypt `claude-usage` w CT 103 liczy w zapisach sesji z ostatnich 7 dni polecenia Bash pasujące do reguł `ask` z `/etc/claude-code/managed-settings.json`. Wynik jest przybliżony: liczy pytania o zgodę, także te, na które właściciel odpowiedział „nie”.

## Kopia i aktualizacje

- **Kopia:** kod i reguły są w repo. Na `pve` stanem są log decyzji i liczniki w `/var/lib/claude-gate/`. Host `pve` nie jest w `vzdump`; utrata logu nie psuje działania.
- **Aktualizacje:** Python i system przychodzą z aktualizacjami hosta `pve` ([Aktualizacje](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/standards/updates/kod/README.md)). Nową wersję bramki i reguł instaluje właściciel po merge'u PR (poziom 3, `pve-op deploy` jej nie instaluje).
- **Koszt:** osobny klucz OpenRouter `jev-pve-gate` z limitem 2 USD, bez odnawiania. Po wyczerpaniu limitu Jev nie odpowiada, więc polecenia spoza listy odczytu idą do kliknięcia.

## Awaryjnie

- Wyłączyć pas 2, zostawić kliknięcia: `echo shadow > /etc/claude-gate/lane2-mode`.
- Odciąć agenta od hostów: wyłącz przełącznik na Homepage albo `systemctl stop claude-gate` na `pve` (obie bramki odmawiają).
- Ograniczenie: kod podany interpreterowi w tekście (`python3 -c`, `perl -e`) nie jest rozbierany na słowa; ocenia go tylko Jev.
- Ograniczenie: lista ścieżek z sekretami jest z natury niepełna. Bramka nie zna danych aplikacji w gościach (np. plików w `/opt/<stos>/data` w CT 101 albo w `/var/lib/docker`) ani treści logów, więc odczyt takich plików przechodzi jak każdy inny odczyt. Dowiązania symbolicznego do chronionego katalogu nie da się rozpoznać w tekście; utworzenie takiego dowiązania do `/etc` zatrzymuje reguła, a resztę ocenia Jev.
- Ograniczenie: przy włączonym przełączniku polecenie przepuszczone działa jako root. Bramka ocenia tekst polecenia, a nie jego skutki. Dlatego wszystko, czego nie widać w tekście (skrypty, dane ze standardowego wejścia), jest zatrzymywane regułą.
