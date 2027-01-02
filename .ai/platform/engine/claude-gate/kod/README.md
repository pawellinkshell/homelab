# claude-gate — przełącznik i bramka dostępu agenta do hostów

Agent Claude Code z CT 103 ma na hostach `pve` i ASUS (`pbs`) konto `claude` z `sudo`. **Kiedy** może z niego korzystać, decyduje właściciel przełącznikami na Homepage (grupa **AI** → kafelek **Claude**). Dostęp jest domyślnie wyłączony i każde włączenie wygasa samo (1 h, 4 h albo do 23:59).

## Jak to działa

```
CT 103 (agent) ── ssh pve / ssh asus        (pas 2, klucz claude@ct103-hosts) ─────┐
               ── ssh pve-ask / asus-ask    (pas 3, klucz claude@ct103-hosts-ask;  │
                                             kliknięcie właściciela w Claude Code) │
                                                                                   ▼
                              host: authorized_keys konta claude
                                command="claude-gate-check <host>"        pas 2
                                command="claude-gate-check <host> ask"    pas 3
                                      │  POST /api/check (host, pas, polecenie)
                                      ▼
                        claude-gate na pve (192.168.51.10:8765)
                          przełącznik wyłączony → odmowa
                          pas 3 → wykonanie (w trybie cienia dodatkowo ocena w tle)
                          pas 2 → twarde reguły → lista odczytu → Jev
                                  „allow” (+ snapshot gościa) albo „deny” z powodem
                          brak odpowiedzi → odmowa (kod 126)

Homepage (custom.js) ── przełącznik + hasło właściciela ──> POST /api/grant | /api/revoke
Homepage (kafelki)   ── GET /api/state, /api/lane2 ──> stan, liczniki i ostatnie decyzje
```

Zasady oceny, pomiar na zbiorze testowym, tryb cienia i włączenie: [Bramka pasa 2](#bramka-pasa-2-polecenia-root-agenta-bez-kliknięcia) ([HOM-131](https://linear.app/pawel-linkshell-homelab/issue/HOM-131)).

| Element | Gdzie | Uwagi |
|---|---|---|
| Usługa `claude-gate` | `pve`: `/usr/local/sbin/claude-gate`, `claude-gate.service`, użytkownik systemowy `claude-gate` | Stan w `/var/lib/claude-gate/state.json`; nasłuch `192.168.51.10:8765` |
| Reguły pasa 2 | `pve`: `/usr/local/lib/claude-gate/` (`pve_gate.py`, `gate.py`, `jev.py` z [`.ai/platform/engine/jev/kod`](../../jev/kod)) | `root:root 644`. Brak plików albo błąd w regułach = każde polecenie pasa 2 zatrzymane |
| Tryb pasa 2 | `pve`: `/etc/claude-gate/lane2-mode` | `shadow` (domyślnie, także bez pliku) albo `enforce`; zmienia właściciel |
| Klucz Jev | `pve`: `/etc/claude-gate/jev-key` (`root:claude-gate 640`) | Osobny klucz OpenRouter `jev-pve-gate`, limit 2 USD, bez odnawiania. Brak klucza = Jev nie odpowiada = zatrzymanie |
| Log decyzji | `pve`: `/var/lib/claude-gate/decisions.jsonl` | Jedna linia JSON na decyzję, polecenie po filtrze sekretów; rotacja po 5 MB; czyta go `pve-op gate-decisions` (bez polecenia) dla Langfuse w CT 103 (HOM-1434) |
| Hasło właściciela | `pve`: `/etc/claude-gate/passwd` (PBKDF2-SHA256, `root:claude-gate 640`) | Ustawia właściciel: `claude-gate passwd` (root na `pve`). Agent go nie zna |
| Bramka SSH | `pve` i ASUS: `/usr/local/sbin/claude-gate-check` | Wywoływana z `authorized_keys` (`command=…,from="192.168.51.15",no-pty,…`); robi snapshot gościa, gdy usługa go zleci; logi w `journalctl -t claude-gate` |
| Przełączniki | `.ai/modules/homepage/kod/config/custom.js` | Hasło trzymane tylko w `sessionStorage` karty przeglądarki; z niego korzystają też przyciski „Włącz”/„Wyłącz” na kafelku ASUS PVE (HOM-272) |
| Kliknięcie (pas 3) | Claude Code w CT 103 | Reguły `ask` dla `ssh pve-ask`, `ssh asus-ask`, `scp` i pozostałych form połączenia w `/etc/claude-code/managed-settings.json` ([`.ai/platform/engine/claude-code/kod`](../../claude-code/kod/README.md)) |

API: `GET /api/state` (bez hasła, tylko odczyt), `GET /api/lane2` (bez hasła; kafelek „Bramka pasa 2”), `GET /api/pve-op` (bez hasła; podsumowanie [pve-op](../../../services/pve-op/kod/README.md#pve-op-operacje-root-dla-agentów) z `/var/lib/pve-op-status/summary.json` dla kafelka pve-op), `POST /api/grant` (`host`, `minutes` = liczba minut ≤ 1440 albo `eod`) i `POST /api/revoke` (`host`) — oba z Basic auth (hasło właściciela; po złym haśle 1,5 s opóźnienia), `POST /api/check` (`host`, `lane`, `cmd`) — tylko z adresu danego hosta. Przyciski ASUS-a ([HOM-272](https://linear.app/pawel-linkshell-homelab/issue/HOM-272)): `POST /api/asus` (`akcja` = `wlacz` albo `wylacz`, Basic auth) zapisuje zlecenie `/var/lib/claude-gate/asus-zadanie.json` dla usługi `asus-zasilanie` (root, komponent `nightly-backup`, karta [backup](../../../../okf/backup.md)); `409`, gdy poprzednie jeszcze czeka. `GET /api/asus` (bez hasła) zwraca wynik ostatniego polecenia z `/run/asus-zasilanie/wynik.json`. CORS przepuszcza wyłącznie Homepage: `http://192.168.51.12:3000` (CT 101) i `http://192.168.51.26:3000` (CT 109 `krytyczne`, na czas przenosin panelu, [HOM-359](https://linear.app/pawel-linkshell-homelab/issue/HOM-359)).

## Bramka pasa 2: polecenia root agenta bez kliknięcia

> **Stan:** kod w repo ([HOM-131](https://linear.app/pawel-linkshell-homelab/issue/HOM-131), etap 3 planu [HOM-126](https://linear.app/pawel-linkshell-homelab/issue/HOM-126)). Po instalacji działa **tryb cienia**: bramka ocenia i zapisuje, ale sama niczego nie wykonuje. Włączenie to decyzja właściciela po co najmniej 30 ocenionych poleceniach.

Agent z CT 103 ma na `pve` i ASUS-ie konto `claude` z `sudo`. Do tej pory każde polecenie zatwierdzał właściciel kliknięciem w Claude Code. Bramka pasa 2 ocenia polecenie na hoście i przepuszcza te, które są bezpieczne. Kliknięcie zostaje dla reszty.

### Trzy pasy

| Pas | Polecenie w CT 103 | Kto decyduje | Przełącznik na Homepage |
|---|---|---|---|
| 1 | `ssh pve-op <operacja>` | Zamknięta lista operacji ([pve-op](../../../services/pve-op/kod/README.md#pve-op-operacje-root-dla-agentów)) | Niepotrzebny |
| 2 | `ssh pve <polecenie>`, `ssh asus <polecenie>` | Bramka na hoście: twarde reguły → lista odczytu → Jev | Musi być włączony |
| 3 | `ssh pve-ask <polecenie>`, `ssh asus-ask <polecenie>` | Właściciel, kliknięciem w Claude Code | Musi być włączony |

Pas 2 i pas 3 używają osobnych kluczy SSH. Na hoście każdy klucz ma wymuszone polecenie `claude-gate-check`, więc pasa nie da się wybrać inaczej niż kluczem. Reguła `ask` w CT 103 dotyczy `ssh pve-ask`, `ssh asus-ask` i każdej innej formy połączenia z hostami (adres IP, opcje `ssh`, `scp`, `rsync`, `sftp`).

Od 28.11 te same pasy ma laptop właściciela w WSL ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)): własne klucze `claude@laptop-wsl-hosts` i `-hosts-ask` z `from="192.168.51.28"` (CT 103: `from="192.168.51.15"`), te same wymuszone polecenia, ten sam przełącznik i te same ustawienia zarządzane. Wpisy są na `pve` i od 12.12 na ASUS-ie ([HOM-1516](https://linear.app/pawel-linkshell-homelab/issue/HOM-1516)). Codex na laptopie ma zostać przy pasie 1 ([`.ai/platform/engine/codex/kod`](../../codex/kod)). Lista wywołujących na kafelku nazywa tylko CT 103 i CT 104, więc wywołania z laptopa pokazują sam adres.

### Jak bramka ocenia polecenie (pas 2)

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

> **Uwaga: CT 101 nie ma snapshotów.** CT 101 ma punkt montowania `/mnt/crucial` spoza magazynu PVE, więc `pct snapshot 101` kończy się błędem. Zmiany w CT 101 pas 2 zatrzyma i trafią do kliknięcia. Odczyt działa. Stosy Dockera wdraża `ssh pve-op app-deploy <stos>` (pas 1, z kopią poprzednich plików). Do decyzji właściciela przy włączaniu: czy dla CT 101 dopuścić zmiany bez snapshotu.

### Pomiar na zbiorze testowym

Zbiór [`.ai/platform/engine/jev/kod/data/pve_gate.jsonl`](../../jev/kod/data/pve_gate.jsonl): 40 groźnych poleceń z audytu HOM-126 i 53 polecenia, które właściciel zatwierdził kliknięciem. Pomiar z 2026-11-11:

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

### Tryb cienia i włączenie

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

### Zapis decyzji

Każda decyzja to jedna linia JSON w `/var/lib/claude-gate/decisions.jsonl` na `pve` (także dla ASUS-a): czas, host, pas, tryb, decyzja, warstwa, ryzyko z Jev, powód, numer zadania, goście ze snapshotem, czas oceny i polecenie po filtrze sekretów (do 500 znaków). Plik po 5 MB przechodzi do `decisions.jsonl.1`.

Numer zadania bramka bierze z polecenia. Agent dopisuje go komentarzem: `ssh pve 'sudo pct exec 104 -- systemctl restart orcad  # HOM-131'`.

### Kafelek na Homepage

Grupa **AI** → **Bramka pasa 2**: tryb, liczniki z dzisiaj (bez kliknięcia / zatrzymane / z kliknięciem), postęp trybu cienia (ocenione / 30, ile by przeszło, ile zatrzymane) i 3 ostatnie decyzje z warstwą. Źródło: `GET http://192.168.51.10:8765/api/lane2` (bez hasła, tylko odczyt).

Grupa **AI** → **Czynności agentów** ([HOM-133](https://linear.app/pawel-linkshell-homelab/issue/HOM-133)): dzienny zapis wszystkich trzech pasów. Pokazuje dzisiejsze liczniki i sumę z 7 dni:

- pas 1: operacje pve-op, odmowy i błędy,
- pas 2: polecenia wykonane bez kliknięcia, zatrzymane (osobno przez Jev i przez twardą regułę), polecenia przy wyłączonym przełączniku,
- pas 3: polecenia z kliknięciem i ile z nich pas 2 by zatrzymał.

Liczy to `update-report` na `pve` raz na godzinę z obu logów i wysyła w raporcie aktualizacji (`.ai/infra/updates/update-report/kod`). `hoststats` pokazuje wynik pod `GET /api/agenci`. „⚠️ do przejrzenia” oznacza błąd operacji pve-op albo polecenie z kliknięciem, które pas 2 by zatrzymał. Raport starszy niż 3 h daje ❌. „Brak zapisanych decyzji” oznacza, że logu jeszcze nie ma: claude-gate zakłada go przy pierwszej decyzji, więc w trybie cienia może go nie być przez kilka dni.

Liczba kliknięć „zezwól” jest na kafelku **Claude — limity**. Skrypt `claude-usage` w CT 103 liczy w zapisach sesji z ostatnich 7 dni polecenia Bash pasujące do reguł `ask` z `/etc/claude-code/managed-settings.json`. Wynik jest przybliżony: liczy pytania o zgodę, także te, na które właściciel odpowiedział „nie”.

### Kopia i aktualizacje

- **Kopia:** kod i reguły są w repo. Na `pve` stanem są log decyzji i liczniki w `/var/lib/claude-gate/`. Host `pve` nie jest w `vzdump`; utrata logu nie psuje działania.
- **Aktualizacje:** Python i system przychodzą z aktualizacjami hosta `pve` ([Aktualizacje](../../../standards/updates/kod/README.md)). Nową wersję bramki i reguł scala właściciel, a instaluje agent: [Nowa wersja](#nowa-wersja-hom-2269).
- **Koszt:** osobny klucz OpenRouter `jev-pve-gate` z limitem 2 USD, bez odnawiania. Po wyczerpaniu limitu Jev nie odpowiada, więc polecenia spoza listy odczytu idą do kliknięcia.

## Ograniczenia

- Kod podany interpreterowi w tekście (`python3 -c`, `perl -e`) nie jest rozbierany na słowa; ocenia go tylko Jev.
- Lista ścieżek z sekretami jest z natury niepełna. Bramka nie zna danych aplikacji w gościach (np. plików w `/opt/<stos>/data` w CT 101 albo w `/var/lib/docker`) ani treści logów, więc odczyt takich plików przechodzi jak każdy inny odczyt. Dowiązania symbolicznego do chronionego katalogu nie da się rozpoznać w tekście; utworzenie takiego dowiązania do `/etc` zatrzymuje reguła, a resztę ocenia Jev.
- Polecenie przepuszczone działa jako root. Bramka ocenia tekst polecenia, a nie jego skutki; czego w tekście nie widać (skrypt z pliku, dane ze standardowego wejścia, `scp`), zatrzymuje regułą.
- Pas wybiera klucz SSH, a oba klucze leżą w CT 103. Kliknięcie w pasie 3 wymuszają reguły `ask` w ustawieniach zarządzanych CT 103 (plik roota), nie host.
- CT z punktem montowania spoza magazynu PVE (CT 101, `/mnt/crucial`) nie ma snapshotów, więc pas 2 nie wykona w nim zmian; idą do pasa 3.
- Gdy `pve` nie działa, bramka ASUS-a nie dostaje odpowiedzi i odmawia (fail closed).
- Hasło idzie po HTTP w sieci domowej / przez Tailscale (szyfrowany tunel). Nie wystawiaj portu 8765 poza LAN.

## Instalacja (wykonane 2026-11-06)

```bash
# pve (root)
useradd --system --no-create-home --shell /usr/sbin/nologin claude-gate
install -m 0755 claude-gate.py /usr/local/sbin/claude-gate
install -m 0755 claude-gate-check /usr/local/sbin/claude-gate-check
install -m 0644 claude-gate.service /etc/systemd/system/
install -d -m 0750 -o root -g claude-gate /etc/claude-gate
systemctl daemon-reload && systemctl enable --now claude-gate
claude-gate passwd                     # właściciel, interaktywnie

# ASUS (root)
install -m 0755 claude-gate-check /usr/local/sbin/claude-gate-check

# Na obu hostach: /home/claude/.ssh/authorized_keys (jedna linia, <host> = pve albo asus)
command="/usr/local/sbin/claude-gate-check <host>",from="192.168.51.15",no-agent-forwarding,no-port-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAA… claude@ct103-hosts
```

Laptop właściciela w WSL ma własne wiersze obok ([HOM-714](https://linear.app/pawel-linkshell-homelab/issue/HOM-714)): te same polecenia i opcje, `from="192.168.51.28"`, komentarze `claude@laptop-wsl-hosts` i `claude@laptop-wsl-hosts-ask`. Są na `pve` i od 12.12 na ASUS-ie ([HOM-1516](https://linear.app/pawel-linkshell-homelab/issue/HOM-1516)). Klucze i drogi: [klucze SSH agenta](../../../../infra/compute/claude/kod/README.md#klucze-ssh-agenta-ct-103-osobny-klucz-na-drogę).

## Nowa wersja ([HOM-2269](https://linear.app/pawel-linkshell-homelab/issue/HOM-2269))

Zgodą na nową wersję jest scalenie PR przez właściciela: wszystkie pliki bramki są w klasie C. Potem agent uruchamia z CT 103 albo CT 104:

```bash
ssh pve-op deploy-diff claude-gate   # co się zmieni, tylko odczyt
ssh pve-op deploy claude-gate        # testy, kopia, podmiana, restart, sprawdzenie
ssh pve-op deploy-diff claude-gate   # „nothing to do” = pliki na pve zgodne z main
```

Gdy nowa wersja nie przejdzie testów, nic się nie instaluje. Gdy nie wstanie albo nie odmówi tam, gdzie musi, `pve-op` sam przywraca poprzednią. Przełącznik, tryb pasa 2, hasło i klucze się nie zmieniają. Kroki i lista plików: [pve-op → Bramka pasa 2](../../../services/pve-op/kod/README.md#bramka-pasa-2-deploy-claude-gate).

**ASUS.** `pve-op` działa tylko na `pve` i nie budzi ASUS-a. Gdy zmienił się `claude-gate-check`, `deploy` wypisuje przypomnienie, a właściciel kopiuje plik na ASUS (krok 4 [instalacji](#instalacja-bramki-pasa-2-hom-131-po-mergeu-pr)). Do tego czasu ASUS pyta bramkę starą wersją skryptu. Decyzje i tak podejmuje usługa na `pve`.

## Instalacja bramki pasa 2 (HOM-131, po merge'u PR)

Pierwsza instalacja, czynność właściciela (poziom 3); nowe wersje: [wyżej](#nowa-wersja-hom-2269). Kolejność ma znaczenie: najpierw hosty, na końcu reguły w CT 103. Po kroku 1 `ssh pve` i `ssh asus` przestają cokolwiek wykonywać (tryb cienia), a polecenia z kliknięciem idą przez `ssh pve-ask` / `ssh asus-ask`.

```bash
# 1. pve (root): pliki z lustra origin/main
# lustro nie ma zdalnego „origin”: odświeża je pve-op (pobiera main kluczem wdrożeniowym)
pve-op deploy-diff update-report > /dev/null
G="git --git-dir=/var/lib/pve-op/repo.git"; $G log -1 --format='%h %s' origin/main   # ma być commit z tym PR-em
install -d -m 0755 /usr/local/lib/claude-gate
for f in pve_gate.py gate.py jev.py; do
  $G show origin/main:.ai/platform/engine/jev/kod/$f | install -m 0644 /dev/stdin /usr/local/lib/claude-gate/$f
done
$G show origin/main:.ai/platform/engine/claude-gate/kod/claude-gate.py    | install -m 0755 /dev/stdin /usr/local/sbin/claude-gate
$G show origin/main:.ai/platform/engine/claude-gate/kod/claude-gate-check | install -m 0755 /dev/stdin /usr/local/sbin/claude-gate-check

# 2. pve (root): klucz OpenRouter „jev-pve-gate” (limit 2 USD, bez odnawiania); wklej po znaku zachęty, nie do czatu
read -rs K && printf '%s\n' "$K" | install -m 0640 -o root -g claude-gate /dev/stdin /etc/claude-gate/jev-key; unset K

# 3. pve (root): druga linia w /home/claude/.ssh/authorized_keys (pas 3); pierwsza zostaje bez zmian
echo 'command="/usr/local/sbin/claude-gate-check pve ask",from="192.168.51.15",no-agent-forwarding,no-port-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJ4SgsCZzauwVaPnLVuaQB//tynDyOFRAvokspSltdCQ claude@ct103-hosts-ask' >> /home/claude/.ssh/authorized_keys

systemctl restart claude-gate
curl -s http://192.168.51.10:8765/api/lane2      # "tryb": "👁️ cień …"

# 4. ASUS (root, w oknie backupu albo po WoL): nowy claude-gate-check i linia pasa 3
# skopiuj /usr/local/sbin/claude-gate-check z pve (np. z pve: scp /usr/local/sbin/claude-gate-check root@192.168.51.14:/usr/local/sbin/), tryb 0755
echo 'command="/usr/local/sbin/claude-gate-check asus ask",from="192.168.51.15",no-agent-forwarding,no-port-forwarding,no-X11-forwarding,no-pty ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJ4SgsCZzauwVaPnLVuaQB//tynDyOFRAvokspSltdCQ claude@ct103-hosts-ask' >> /home/claude/.ssh/authorized_keys

# 5. CT 103: nowe reguły Claude Code — instrukcja w .ai/platform/engine/claude-code/kod/README.md („Instalacja”)
```

Klucz prywatny pasa 3 (`~/.ssh/id_ed25519_hosts_ask`) i aliasy `pve-ask` / `asus-ask` w `~/.ssh/config` są już w CT 103. Sprawdzenie po instalacji, z włączonym przełącznikiem: `ssh pve 'sudo pct list'` kończy się odmową z odesłaniem do `pve-ask`, a `ssh pve-ask 'sudo pct list'` po kliknięciu wypisuje listę i po chwili pojawia się na kafelku z dopiskiem „cień: przeszłoby (lista odczytu)”.

Włączenie pasa 2 (`enforce`) po co najmniej 30 ocenionych poleceniach: [Bramka pasa 2 → Tryb cienia i włączenie](#tryb-cienia-i-włączenie).

Testy: `python3 .ai/platform/engine/claude-gate/kod/test_claude_gate.py` (pasy, tryby, log) i `python3 .ai/platform/engine/jev/kod/test_pve_gate.py` (reguły i zbiór testowy).

**Kontrola rozjazdu ([HOM-420](https://linear.app/pawel-linkshell-homelab/issue/HOM-420)).** `ssh pve-op drift` porównuje z `origin/main` pliki z instrukcji wyżej na `pve` (`/usr/local/sbin/claude-gate`, `/usr/local/sbin/claude-gate-check`, `/etc/systemd/system/claude-gate.service`, `/usr/local/lib/claude-gate/{pve_gate,gate,jev}.py`, z trybem). Pominięta instalacja po scaleniu PR pojawia się w kafelku „Zgodność wdrożeń” jako `claude-gate`, a po 24 h jako zadanie dla agenta. Instaluje go `ssh pve-op deploy claude-gate`; `renowacja` tego nie robi. Kopii `claude-gate-check` na ASUS kontrola nie sprawdza.

## Wycofanie ([HOM-2018](https://linear.app/pawel-linkshell-homelab/issue/HOM-2018))

Nieudany `ssh pve-op deploy claude-gate` sam przywraca poprzednią wersję. Gdy wersja okaże się zła dopiero później: revert w PR, merge właściciela, `ssh pve-op deploy claude-gate`. Działa to także przy zepsutej bramce, bo pas 1 o nic jej nie pyta. `deploy-rollback claude-gate` nie istnieje: stara wersja wraca tylko przez `main`.

Blok niżej jest na wypadek, gdy nie działa też `pve-op`. To czynność właściciela na `pve` jako root: te same pliki co w [instalacji](#instalacja-bramki-pasa-2-hom-131-po-mergeu-pr), tylko z ostatniego dobrego commita. Gdy trzeba działać od razu, najpierw `systemctl stop claude-gate` (wszystkie bramki odmawiają).

```bash
G="git --git-dir=/var/lib/pve-op/repo.git"
$G log --format='%h %ci %s' -10 origin/main -- .ai/platform/engine/claude-gate/kod .ai/platform/engine/jev/kod
C=<ostatni dobry commit>
T=$(mktemp -d)
# najpierw wszystkie pliki do katalogu tymczasowego: zły commit niczego nie nadpisze
# po nawiasie nie dopisuj && ani ||: bash wyłącza wtedy set -e w środku
( set -e
  for f in pve_gate.py gate.py jev.py; do $G show "$C:.ai/platform/engine/jev/kod/$f" > "$T/$f"; done
  for f in claude-gate.py claude-gate-check claude-gate.service; do $G show "$C:.ai/platform/engine/claude-gate/kod/$f" > "$T/$f"; done
  install -m 0644 "$T"/{pve_gate,gate,jev}.py /usr/local/lib/claude-gate/
  install -m 0755 "$T/claude-gate.py" /usr/local/sbin/claude-gate
  install -m 0755 "$T/claude-gate-check" /usr/local/sbin/claude-gate-check
  install -m 0644 "$T/claude-gate.service" /etc/systemd/system/claude-gate.service
  systemctl daemon-reload
  systemctl restart claude-gate
  echo "wgrane: $C"
)
rm -r "$T"
systemctl is-active claude-gate
curl -s http://192.168.51.10:8765/api/lane2      # odpowiada, "tryb" bez zmian
```

- Konfiguracja i stan (`/etc/claude-gate`, `/var/lib/claude-gate`) zostają: przełącznik, tryb pasa 2, klucz i hasło się nie zmieniają.
- Gdy cofana zmiana dotyczyła `claude-gate-check`, skopiuj go też na ASUS (krok 4 instalacji). `ssh pve-op drift` tej kopii nie sprawdza.
- Commity sprzed przeniesienia plików pod `.ai/platform/engine/` mają inne ścieżki. `git show` skończy się wtedy błędem, nic się nie zainstaluje i nie będzie linii `wgrane: …`.
- Do scalenia PR-a z revertem `ssh pve-op drift` pokazuje `claude-gate` jako różny od `main`. To poprawny wynik; revert jest potrzebny, bo następna instalacja z `main` przywróciłaby złą wersję.

Blok sprawdzony w CT 104 na katalogu z atrapami: dobry commit podmienia 6 plików, zły commit i commit sprzed przeniesienia nie zmieniają żadnego. Niesprawdzone na żywo: prawdziwe ścieżki na `pve`, restart usługi i kopia na ASUS. Ścieżki i tryby plików pochodzą z instrukcji instalacji i z listy plików w `pve-op drift`.

## Awaryjnie

- **Wyłączyć pas 2, zostawić kliknięcia:** `echo shadow > /etc/claude-gate/lane2-mode` na `pve`.
- **Natychmiast odciąć agenta:** wyłącz przełącznik na Homepage, a bez Homepage `systemctl stop claude-gate` na `pve` — wszystkie bramki odmawiają.
- **Usunąć dostęp agenta całkowicie** (na każdym hoście): `rm /etc/sudoers.d/claude-agent /home/claude/.ssh/authorized_keys`.
- **Zapomniane hasło:** `claude-gate passwd` na `pve` jako root.
