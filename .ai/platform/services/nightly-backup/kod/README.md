# nightly-backup: nocny backup na Lenovo (`pve`)

Skrypty i jednostki systemd, które co noc budzą ASUS-a, po `vzdump` robią backup biblioteki Immicha do PBS i na końcu wyłączają ASUS-a ([HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92)). Do HOM-92 istniały tylko na hoście. Przebieg i stan: [spis automatyzacji](README.md#backupy-i-wyłączanie).

Sprawdzanie wyniku `vzdump` to osobny komponent: [`.ai/platform/services/vzdump-check/kod`](../../vzdump-check/kod/README.md) (własna nakładka `vzdump-check.conf` na tę samą usługę).

## Przebieg

```text
20:40  wake-asus-wieczor.timer --> listwa + WoL do 21:30, ASUS robi kopię iPhone'a i sam się wyłącza w trybie wieczornym (HOM-1967; wyłączanie: HOM-1966)
01:00  wake-pbs-for-backup.timer --> listwa + WoL, czekaj na PBS :8007 (do 02:00)
02:00  zadanie vzdump (jobs.cfg, all=1) --> pbs-wd12
       hook immich-after-vzdump: job-start dla pbs-wd12 (HOM-227, nigdy nie przerywa vzdump)
         --> vaultwarden-db-backup              pct exec 109: vaultwarden backup → vw-data/kopie/, integrity_check, 7 ostatnich
         --> zrzuty-baz (HOM-250)               sejf + pg_dump Firefly i Spliit → /mnt/crucial/zrzuty, stan → zrzuty-stan/stan.json
       hook immich-after-vzdump: job-end albo job-abort dla pbs-wd12
         --> systemctl start --no-block immich-library-backup.service
             ExecStartPre  wait-for-vzdump        czekaj na koniec zadania vzdump (maks. 10 min)
             ExecStart     immich-pbs-backup      pxar /mnt/crucial/immich + prune keep-daily=14, keep-weekly=8, keep-monthly=12 (HOM-26)
                                                  pct exec 101: eksport Paperlessa → /mnt/crucial/dokumenty/eksport (HOM-105)
                                                  pxar /mnt/crucial/dokumenty → host/documents-auto + prune jak wyżej
                                                  pxar /mnt/crucial/poczta → host/mail-auto + prune jak wyżej (HOM-123)
                                                  pxar /mnt/crucial/zdrowie/surowe → host/zdrowie-auto + prune jak wyżej (HOM-278)
                                                  pxar /mnt/szybki → host/nas-auto + prune jak wyżej (HOM-281; dysk CT 106 nas)
                                                  pxar /mnt/crucial/media → host/media-library-auto + prune keep-daily=7, keep-weekly=4 (HOM-96)
             ExecStopPost  -pbs-poweroff          ZAWSZE: czekaj na koniec vzdump (maks. 2 h), SSH poweroff ASUS-a
             ExecStopPost  vzdump-check           (komponent vzdump-check) wynik vzdump w dzienniku
05:00  kopia-poza-domem.timer (HOM-251) --> restic przez rclone → Google Drive, limit wysyłania
       /mnt/crucial/{immich,dokumenty,poczta,zrzuty} + zdrowie/surowe (gdy niepuste, HOM-278), stan → zrzuty-stan/poza-domem.json
       najpóźniej 01:30 koniec (TimeoutStartSec), przerwane wysyłanie wznawia się następnego dnia
sob. 10:30  kopia-poza-domem-narzedzia.timer --> instalacja (sha256) albo aktualizacja restic i rclone
```

## Co się dzieje z ASUS-em, gdy backup Immicha się nie uda

Do HOM-92 wyłączenie ASUS-a było na końcu `immich-pbs-backup`. Każdy błąd (brak `/mnt/crucial`, błąd PBS, przekroczony czas `wait-for-vzdump`) kończył usługę przed wyłączeniem i ASUS zostawał włączony do rana.

Teraz wyłącza go `pbs-poweroff` jako `ExecStopPost` usługi. systemd uruchamia go po każdym zakończeniu usługi: po sukcesie, po błędzie skryptu i po nieudanym `ExecStartPre`. Usługa nadal kończy się stanem `failed`, więc błąd backupu widać w dzienniku. Błąd samego `pbs-poweroff` trafia do dziennika z priorytetem `err`, ale nie zmienia wyniku usługi (prefiks `-`), żeby po nim zawsze uruchomił się `vzdump-check`. Ręczne `systemctl start immich-library-backup.service` też zawsze kończy się wyłączeniem ASUS-a. Pozostałe zmiany:

- `WantsMountsFor=` zamiast `RequiresMountsFor=`: przy braku montowania usługa startuje, skrypt zgłasza czytelny błąd, a ASUS się wyłącza. Z `Requires…` usługa w ogóle by nie wystartowała i `ExecStopPost` by nie zadziałał.
- Hook reaguje także na `job-abort` (przerwane zadanie `vzdump`), więc i wtedy jest próba backupu Immicha i wyłączenie ASUS-a.
- `wait-for-vzdump` rozpoznaje zadanie z harmonogramu. Działa ono jako proces `task UPID:pve:…:vzdump::root@pam:`, a nie `/usr/bin/vzdump`. Stary wzorzec szukał tylko `/usr/bin/vzdump`, więc w nocy nie czekał wcale (2026-11-08: start Immicha 02:03:02, koniec zadania `vzdump` 02:03:09).
- `TimeoutStopSec=2h15min`: domyślne 90 s przerwałoby czekanie `pbs-poweroff`.

ASUS zostaje włączony tylko w jednym przypadku: `vzdump` trwa ponad 2 h po końcu backupu Immicha. Wtedy `pbs-poweroff` zapisuje błąd, bo wyłączenie PBS w trakcie zadania zepsułoby backup. Taki stan pokaże też `vzdump-check` o 06:00 („zadanie wciąż trwa”).

Gdy WoL się nie uda, `vzdump` do `pbs-wd12` kończy się błędem, hook uruchamia usługę, backup Immicha i SSH zawodzą (ASUS jest wyłączony). Usługa ma stan `failed`, a `vzdump-check` zgłasza błąd.

## Pliki

| W repo | Na `pve` | Tryb |
|---|---|---|
| `moduly.json` | `/usr/local/lib/nightly-backup/moduly.json` (listy kopii modułów, generowane, opis niżej) | `0644` |
| `wake-pbs-for-backup` | `/usr/local/sbin/wake-pbs-for-backup` | `0700` |
| `wake-pbs-for-backup.service` | `/etc/systemd/system/wake-pbs-for-backup.service` | `0644` |
| `wake-pbs-for-backup.timer` | `/etc/systemd/system/wake-pbs-for-backup.timer` | `0644` |
| `wake-pbs-for-backup-time.conf` | `/etc/systemd/system/wake-pbs-for-backup.timer.d/time.conf` (godzina 01:00) | `0644` |
| `wake-asus-wieczor.service` | `/etc/systemd/system/wake-asus-wieczor.service` | `0644` |
| `wake-asus-wieczor.timer` | `/etc/systemd/system/wake-asus-wieczor.timer` | `0644` |
| `immich-after-vzdump` | `/usr/local/sbin/immich-after-vzdump` (hook) | `0700` |
| `zrzuty-baz` | `/usr/local/sbin/zrzuty-baz` (zrzuty baz do `/mnt/crucial/zrzuty` przed kopią poza domem, opis niżej) | `0700` |
| `wait-for-vzdump` | `/usr/local/sbin/wait-for-vzdump` | `0700` |
| `immich-pbs-backup` | `/usr/local/sbin/immich-pbs-backup` | `0700` |
| `pbs-poweroff` | `/usr/local/sbin/pbs-poweroff` | `0700` |
| `immich-library-backup.service` | `/etc/systemd/system/immich-library-backup.service` | `0644` |
| `immich-library-backup-vzdump-order.conf` | `/etc/systemd/system/immich-library-backup.service.d/vzdump-order.conf` | `0644` |
| `kopia-poza-domem` | `/usr/local/sbin/kopia-poza-domem` (kopia poza domem, opis niżej) | `0700` |
| `kopia-poza-domem.service`, `kopia-poza-domem.timer` | `/etc/systemd/system/` (codziennie 05:00) | `0644` |
| `kopia-poza-domem-narzedzia.service`, `kopia-poza-domem-narzedzia.timer` | `/etc/systemd/system/` (sobota 10:30 i 10 min po włączeniu) | `0644` |
| `asus-zasilanie` | `/usr/local/sbin/asus-zasilanie` (przyciski „Włącz”/„Wyłącz” ASUS-a na Homepage, [HOM-272](https://linear.app/pawel-linkshell-homelab/issue/HOM-272), opis w [ASUS: WoL i wyłączanie](../../../../infra/nodes/asus/kod/README.md#ręcznie-przyciski-na-homepage)) | `0700` |
| `listwa-asus-wylacz` | `/usr/local/sbin/listwa-asus-wylacz` (wyłącza listwę ASUS-a, gdy ASUS milczy; [HOM-20](https://linear.app/pawel-linkshell-homelab/issue/HOM-20), opis w [ASUS: wyłączanie listwy](../../../../infra/nodes/asus/kod/README.md#wyłączanie-listwy-po-wyłączeniu-asus-a-hom-20)) | `0700` |
| `listwa-asus-wylacz.service` | `/etc/systemd/system/` (bez timera; uruchamiają go `asus-zasilanie` i `pbs-poweroff` przy `LISTWA_WYLACZ_PO_NOCY=1`) | `0644` |
| `kopia-zdarzenie` | `/usr/local/sbin/kopia-zdarzenie` (zdarzenia kroków dla dziennika agentów, opis niżej) | `0755` |
| `asus-zasilanie.service` | `/etc/systemd/system/` (działa stale, co 2 s sprawdza zlecenie od `claude-gate`) | `0644` |

Tylko na hoście (nie w repo):

- `/etc/proxmox-backup/immich-backup.env` (`PBS_REPOSITORY`, dane logowania PBS) i `/root/.ssh/pbs-poweroff-auto` (klucz z wymuszonym poleceniem `asus-poweroff-po-iphone` na ASUS-ie). Sekrety; nigdy ich nie wyświetlaj.
- `/etc/vzdump.conf`: jedyna aktywna linia `script: /usr/local/sbin/immich-after-vzdump`.
- `/etc/kopia-poza-domem/haslo` (hasło restica) i `/etc/kopia-poza-domem/rclone.conf` (token Google Drive): tworzy właściciel ([konfiguracja](README.md#konfiguracja-przez-właściciela)), root `600`. Sekrety; nigdy ich nie wyświetlaj.
- `/usr/local/bin/restic`, `/usr/local/bin/rclone`: instaluje i aktualizuje `kopia-poza-domem narzedzia`; `/var/cache/restic`: pamięć podręczna restica.
- `/etc/pve/jobs.cfg`: zadanie `vzdump` o 02:00 (zmiany w GUI PVE albo `pvesh`; harmonogram poza repozytorium, retencja opisana w [README węzła asus](../../../../infra/nodes/asus/kod/README.md#retencja-kopii), [HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26)).

Dawny `immich-library-backup.timer` (04:00, wyłączony) nie jest w repo. `pve-op deploy` nie usuwa plików, więc przy wdrożeniu HOM-92 usuwa go agent z przełącznikiem `claude-gate` albo właściciel (poziom 3).

## Wdrożenie

Z CT 103, po merge'u do `main`, **poza oknem 01:00–05:00**:

```bash
ssh pve-op deploy-diff nightly-backup   # co się zmieni
ssh pve-op deploy nightly-backup        # instalacja plików z origin/main
ssh pve-op deploy-diff nightly-backup   # po instalacji: wszystkie pliki "same"
```

Usługi są jednorazowe, więc nic nie jest restartowane; timery `wake-pbs-for-backup`, `wake-asus-wieczor`, `kopia-poza-domem` i `kopia-poza-domem-narzedzia` zostają włączone. Ten ostatni 10 minut po włączeniu instaluje restic i rclone. Komponent musi być na liście `[deploy]` w `/etc/pve-op/policy.toml` na hoście (polityka `pve-op` jest instalowana osobno, poziom 3).

Sprawdzenie po pierwszej nocy:

```bash
ssh pve-op logs pve immich-library-backup.service --since 1d   # "Wynik backupu Immicha: success", "Wyłączam ASUS"
ssh pve-op logs pve vzdump-check.service --since 1d
```

## Zdarzenia kroków dla dziennika (HOM-386)

Każdy krok łańcucha dopisuje jedną linię JSON do `/mnt/crucial/zrzuty-stan/kopia-zdarzenia.jsonl` przez `kopia-zdarzenie KROK [WYNIK]`:

| Krok | Skąd | Zdarzenia |
|---|---|---|
| `wybudzenie` | `wake-pbs-for-backup.service` (`ExecStartPre`, `ExecStopPost`) | start, ok/blad |
| `vzdump` | hook `immich-after-vzdump` (`job-start`, `job-end`, `job-abort`) | start, ok, blad |
| `kopia` | `immich-library-backup.service` (przed `pbs-poweroff`) | start, ok/blad |
| `sprawdzenie` | `vzdump-check.service` o 06:00 ([`.ai/platform/services/vzdump-check/kod`](../../vzdump-check/kod/README.md)) | ok/blad |
| `poza-domem` | `kopia-poza-domem.service` | start, ok/przerwane/blad |

Bez podanego wyniku skrypt bierze go z systemd (`SERVICE_RESULT`: `success` → ok, `timeout` → przerwane, inne → blad). Pole `noc` to data początku nocy: czas minus 45 min (budzenie rusza o 01:00), a dla `poza-domem` minus 1 h 45 min, więc kopia poza domem kończąca się o 01:30 zostaje w swojej nocy. Skrypt nigdy nie psuje kroku: błąd to linia w dzienniku systemd i kod 0; bez zamontowanego Crucial nic nie zapisuje (brak kroku to sygnał). Plik czyta z CT 103 `.ai/platform/engine/ledger/kod/zdarzenia-hostow` (przez `ssh docker`), sprawdza komplet kroków i przy braku albo błędzie zakłada zadanie: [agent-handoff.md](../../../standards/handoff/README.md#wdrożenia-i-nocna-kopia-w-dzienniku-hom-386). Wdrożyć najpierw `nightly-backup`, potem `vzdump-check` (jego jednostka woła `kopia-zdarzenie`; brak pliku jest ignorowany).

## Listy kopii z `module.yaml` ([HOM-1031](https://linear.app/pawel-linkshell-homelab/issue/HOM-1031))

Wpisy kopii należące do modułów (grupy PBS, foldery kopii poza domem, zrzuty baz Firefly i Spliit) są w `module.yaml` modułu. `python3 .ai/platform/engine/okf/kod/module_contracts.py --write` generuje z nich `moduly.json`, który czytają `immich-pbs-backup`, `zrzuty-baz` i `kopia-poza-domem`; plik nie jest edytowany ręcznie. W skryptach zostają: sejf (`zrzuty-baz`), grupy `nas-auto` i `media-library-auto` (`immich-pbs-backup`) oraz źródło `zrzuty` (`kopia-poza-domem`). Brak albo błąd pliku danych kończy skrypt błędem, bez częściowej kopii (`zrzuty-baz` i `kopia-poza-domem` zapisują stan `blad`). Komunikaty kopii modułów w dzienniku `immich-library-backup.service` mają postać `Kopia <id> i retencja zakończone.` i `BŁĄD: kopia <id> (<folder>) nie powiodła się.`

## Testy

`python3 .ai/platform/services/nightly-backup/kod/test_nightly_backup.py`: wzorzec procesu `vzdump` (zadanie z harmonogramu, ręczne, bez fałszywych trafień na `vzdump-check` i `wait-for-vzdump`), limit czasu `wait-for-vzdump`, fazy hooka (`job-start` → kopia Vaultwardena, której błąd nie zatrzymuje `vzdump`), zrzuty baz (komplet plików, prawa 700/600, retencja, stara kopia sejfu, błąd `pg_dump`, plik bez nagłówka `PGDMP`, niezgodna suma po `pct pull`, CT 101 niedostępny), powiązanie `ExecStopPost`, składnia bash, brak sekretów, backup mediów po Immichu (pusty folder pominięty, błąd = kod 1), dokładna kolejność wywołań `backup`/`prune`, `required` i `before`, źródła i wykluczenia restic, brak pliku danych = błąd, kopia poza domem z udawanym resticiem (brak konfiguracji to nie błąd, hasło z prawami innymi niż 600 odrzucone, niezamontowany albo pusty Crucial = błąd, brak repozytorium, limit pasma i wykluczenia w poleceniu, niedzielny `prune` i `check`, nieczytelne pliki = ostrzeżenie, błąd nie kasuje daty ostatniej udanej kopii, instalacja narzędzi tylko przy zgodnej sumie, aktualizacja przez `self-update`, koniec przed 01:55).

`python3 .ai/platform/engine/ledger/kod/test_zdarzenia_hostow.py`: `kopia-zdarzenie` (granica nocy, wynik z systemd, prawa 644, nigdy kod błędu), podpięcie w jednostkach i hooku.

`python3 .ai/platform/services/nightly-backup/kod/test_asus_zasilanie.py`: przyciski ASUS-a (HOM-272) — zlecenie odebrane i usunięte, stare (> 2 min), nieznane i uszkodzone odrzucone, „Włącz” gdy ASUS już działa, udane i nieudane budzenie, „Wyłącz” gdy już wyłączony, przez `pve-op asus-poweroff`, odmowa pve-op po polsku (okno kopii, zadanie PBS), PBS nadal odpowiada po wyłączeniu.

## Zrzuty baz przed kopią poza domem (HOM-250)

Baza sejfu leży na dysku CT 109 (od HOM-370), Firefly i Spliit na dysku CT 101, więc w kopii są tylko jako część obrazu `vzdump`. Kopia poza domem ([Kopia poza domem](README.md#kopia-poza-domem-zakres-szyfrowanie-rekomendacja), restic w [HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251)) wysyła pliki z Cruciala, dlatego `zrzuty-baz` co noc odkłada je tam jako zwykłe pliki. Działa w hooku `job-start`, zaraz po `vaultwarden-db-backup` (komponent `vaultwarden`, [Sejf: kopia i dostęp awaryjny](../../vaultwarden/kod/README.md#sejf-awaryjnie)); błąd nie zatrzymuje `vzdump` (limit 15 min).

| Katalog na `pve` | Co | Sprawdzenie |
|---|---|---|
| `/mnt/crucial/zrzuty/vaultwarden/` | `db_<czas UTC>.sqlite3` (najnowsza kopia z `vw-data/kopie`, nie starsza niż 3 h) i `vaultwarden-pliki_<czas>.tar.gz` (`attachments/`, `sends/`) | `integrity_check`, co najmniej 1 użytkownik |
| `/mnt/crucial/zrzuty/firefly/` | `firefly_<czas>.dump` (`pg_dump -Fc`) i `firefly-pliki_<czas>.tar.gz` (załączniki z wolumenu `upload`) | `pg_restore --list` widzi dane tabel, nagłówek `PGDMP` |
| `/mnt/crucial/zrzuty/spliit/` | `spliit_<czas>.dump` (`pg_dump -Fc`) | jak Firefly |

- Każdy plik powstaje w swoim CT (sejf w CT 109, Firefly i Spliit w CT 101) w `/var/tmp/zrzuty-baz` (700), trafia na host przez `pct pull` i jest porównany sumą sha256; katalog tymczasowy jest potem usuwany.
- Katalog `/mnt/crucial/zrzuty` ma prawa `700`, pliki `600`, właściciel root hosta. CT 101 i CT 109 są nieuprzywilejowane, więc nikt w nich (także kontenery z bind mountem Cruciala) nie czyta tych plików.
- Zostaje 7 ostatnich plików każdego rodzaju (`ZRZUTY_KEEP`). Starsze noce są w `vzdump` CT 101 i CT 109 na PBS.
- Stan bez sekretów: `/mnt/crucial/zrzuty-stan/stan.json` (`755`/`644`): `ts`, `wynik` (`ok`/`blad`), `pozycje` (plik, rozmiar, opis albo błąd). Czyta go kafelek Homepage **Kopie zapasowe → Zrzuty baz** (`hoststats` `/api/zrzuty`) i `vzdump-check` o 06:00 (brak zrzutów z tej nocy = błąd, [`.ai/platform/services/vzdump-check/kod`](../../vzdump-check/kod/README.md)).
- Wynik w logu zadania `vzdump` (linie `Zrzut firefly: …`, `Zrzuty baz OK: …` albo `BŁĄD: zrzut …`) i w dzienniku z tagiem `zrzuty-baz`.

Ręcznie (poza oknem 01:55–05:00): `/usr/local/sbin/zrzuty-baz` na `pve`, kod 0 = wszystkie zrzuty OK.

Odtworzenie bazy z zrzutu: [Kopia poza domem → Odtworzenie baz](README.md#odtworzenie-baz-z-zrzutów).

## Kopia poza domem (HOM-251)

Plan, ustawienia na start, konfiguracja właściciela i odtworzenie: [Kopia poza domem](README.md#wysyłka-poza-dom). Tu tylko technika.

- `kopia-poza-domem.timer` o 05:00 uruchamia `kopia-poza-domem nocna`: sprawdza narzędzia, pliki z sekretami (root, `600`, niepuste; ich brak = stan `brak-konfiguracji`, kod 0), czy `/mnt/crucial` jest zamontowany i źródła niepuste (inaczej puste snapshoty wypchnęłyby prawdziwe z retencji), czeka do 60 min, aż skończy się `immich-library-backup.service`, potem `restic cat config` (kod 10 = brak repozytorium, stan `brak-repozytorium`, kod 0), `restic unlock` (tylko stare blokady), `restic backup --json` z `--limit-upload`, `-o rclone.connections=2` i rclone `--bwlimit <limit>k:off --tpslimit 8 --drive-chunk-size 32M --low-level-retries 20` (mniej i większe żądania do Drive: HTTP 500 15.11 i 16.11), `restic forget` (7/4/12, tag `nocna`), w niedzielę z `--prune` i `restic check --read-data-subset=0.5%`.
- Usługa ma `TimeoutStartSec=20h30min` (`RuntimeMaxSec` nie działa przy `Type=oneshot`, systemd go pomijał): o ok. 01:30 systemd wysyła SIGTERM tylko do skryptu (`KillMode=mixed`), skrypt przekazuje SIGINT resticowi (zapisuje indeks) i zapisuje stan `przerwane`. Skrypt kończy się kodem 0, ale systemd zapisuje jednostkę jako `failed (timeout)`; przy pierwszym wysyłaniu to normalne, liczy się stan w `poza-domem.json`.
- Nieudana próba `restic backup` zapisuje w dzienniku linie `przyczyna: …`: pierwsze różne błędy `ERROR` z rclone (bez anulowanych wysyłek i adresów sesji). Restic podaje tylko „HTTP 500”, a prawdziwy błąd Drive (np. `rateLimitExceeded`) jest na początku jego wyjścia. Pierwsza przyczyna trafia też do `opis` w stanie.
- Kody: 0 OK, nieskonfigurowana albo przerwana; 1 błąd; 3 snapshot jest, ale część plików była nieczytelna (`SuccessExitStatus=3`, stan `ostrzezenie`).
- Stan bez sekretów `/mnt/crucial/zrzuty-stan/poza-domem.json` (`644`, ten sam katalog co zrzuty, więc Homepage czyta go przez istniejące montowanie): `wynik` (`ok`, `ostrzezenie`, `blad`, `w-toku`, `przerwane`, `brak-konfiguracji`, `brak-repozytorium`), `opis`, `start`, `ts`, `ostatni_sukces`, `snapshot`, `dodane_bajty`, `przetworzone_bajty`, `postep` (co 10 min w trakcie), `przeglad`, `limit_kib`, `repozytorium`. Wersje narzędzi: `poza-domem-narzedzia.json`. Czytają je kafelek **Kopia poza domem** (`hoststats` `/api/poza-domem`) i `vzdump-check`.
- `kopia-poza-domem narzedzia`: gdy `restic`/`rclone` nie ma w `/usr/local/bin`, pobiera przypiętą wersję (`PINS` w skrypcie) i instaluje ją tylko przy zgodnej sumie SHA256; gdy są, uruchamia `restic self-update` i `rclone selfupdate` (oba sprawdzają podpis wydania).
- Ręcznie na `pve` (poza 01:55–05:00): `systemctl start --no-block kopia-poza-domem.service`, stan: `kopia-poza-domem stan`.

## Kopia i aktualizacje

Kopia: pliki są w repo; host `pve` nie jest w `vzdump`. Aktualizacje: `bash`, `proxmox-backup-client` i `python3` (także `sqlite3` w `zrzuty-baz`) przychodzą z aktualizacjami hosta `pve` ([Aktualizacje](../../../standards/updates/kod/README.md)); nowa wersja skryptów = PR i `pve-op deploy nightly-backup`. `pg_dump` i `pg_restore` pochodzą z obrazu `postgres` w stosach Firefly i Spliit, więc zawsze pasują do wersji bazy i aktualizują się z nim (Renovate). Nowych programów `zrzuty-baz` nie instaluje. `restic` i `rclone` (kopia poza domem) aktualizuje co sobotę `kopia-poza-domem-narzedzia.timer`, opis wyżej.

## Dokumenty (HOM-105)

Po Immichu, a przed filmami i muzyką, skrypt robi świeży eksport Paperless-ngx (`document_exporter ../export --delete --no-thumbnail`, przez `pct exec 101`, limit 30 min) do `/mnt/crucial/dokumenty/eksport`, a potem wysyła cały `/mnt/crucial/dokumenty` do grupy `host/documents-auto`. Eksport (oryginały, archiwalne PDF-y i `manifest.json`) da się odtworzyć poleceniem `document_importer` także w nowej instalacji, bez bazy z `vzdump`. Błąd eksportu nie wstrzymuje kopii folderu, ale kończy usługę kodem 1. Retencja dłuższa niż dla mediów (`keep-daily=14`, `keep-weekly=8`, `keep-monthly=12`), bo pomyłkę w dokumentach można zauważyć po tygodniach; PBS deduplikuje, więc koszt miejsca jest mały.

## Kopia poza domem: zakres, szyfrowanie, rekomendacja

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-17](https://linear.app/pawel-linkshell-homelab/issue/HOM-17) (projekt „Kopia poza domem”). To badanie i rekomendacja. Wdrożony jest krok 1, [zrzuty baz](#zrzuty-baz) ([HOM-250](https://linear.app/pawel-linkshell-homelab/issue/HOM-250)), i krok 2, [wysyłka poza dom](#wysyłka-poza-dom) ([HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251)): skrypt i timer są gotowe, wysyłka ruszy po [konfiguracji przez właściciela](#konfiguracja-przez-właściciela) (konto Google i hasło kopii). Ceny są orientacyjne i trzeba je sprawdzić przed zakupem.

### Problem

Wszystkie kopie ([nocny backup](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md), PBS `wd12`) leżą w tym samym mieszkaniu co oryginały: Lenovo PVE, Crucial i ASUS z WD12 stoją obok siebie. Pożar, zalanie, kradzież albo przepięcie zabiera dane i kopię naraz. Chroni przed tym tylko kopia w innym miejscu.

### Co ma trafić poza dom

Rozmiary zmierzone 14.11.2026 (tylko do odczytu, `ssh docker`, `du` w `/mnt/crucial`; `df`: 947 GB z 1,8 TB).

| Dane | Gdzie leżą | Rozmiar | Do odtworzenia? | Poza dom? |
|---|---|---|---|---|
| Biblioteka Immicha (zdjęcia, filmy) | `/mnt/crucial/immich` | **848 GB** | nie, to jedyny egzemplarz | **tak**, najważniejsze i największe |
| Paperless (dokumenty + eksport) | `/mnt/crucial/dokumenty` | ok. 1 GB | nie | **tak** |
| Archiwum poczty | `/mnt/crucial/poczta` | 9 GB | częściowo (Gmail/IMAP, ale nie wszystkie konta) | **tak** |
| Vaultwarden (sejf haseł) | `/opt` w CT 109 (w vzdump) | poniżej 1 GB | nie | **tak**, wymaga zrzutu (patrz niżej) |
| Firefly III, Spliit (bazy) | kontenery w CT 101 | poniżej 1 GB | nie | **tak**, wymaga zrzutu |
| Konfiguracja usług (`/opt/*`, CT 101) | CT 101 rootfs | kilka GB | tak z repozytorium, poza sekretami i bazami | sekrety i bazy tak |
| Repozytorium `homelab` | GitHub | małe | tak, ma kopię na GitHubie | już poza domem |
| Pełne kopie VM/CT (vzdump) | PBS `wd12` | kilkadziesiąt GB (LVM thin: 85 GB użyte) | tak, odbudowa z repozytorium + dane powyżej | nie, za dużo pracy za mało zysku |
| Media (muzyka, filmy) | `/mnt/crucial/media` | 15 GB | tak, z oryginalnych źródeł | nie |
| Cache, indeks Dovecota, `poczta-indeks` | `/mnt/crucial/cache`, `poczta-indeks` | 71 GB + 6 GB | tak | nie |

**Zakres rekomendowany:** Immich + Paperless + poczta + zrzuty baz i sejfu + sekrety (rejestr z [Sekretów](../../vaultwarden/kod/README.md#sekrety-i-sejf-bitwarden) bez wartości) = **ok. 860 GB, z czego 99% to Immich**. Zmienia się mało: Immich nocą dokłada kilkaset MB (np. 195 MiB 6.11), więc po pierwszym wysłaniu codzienny przyrost to setki MB.

Luka do zamknięcia przy wdrożeniu: dane Vaultwardena i baz leżą dziś tylko w obrazie CT 101 na PBS (vzdump), którego nie da się wysłać plik po pliku. Zamyka ją krok „zrzut do katalogu na Crucial" przed wysyłką (analogicznie do eksportu Paperlessa), wdrożony jako [Zrzuty baz](#zrzuty-baz).

### Opcje

| | A. restic → Google Drive 2 TB (rclone) | B. restic → tani magazyn obiektowy (Backblaze B2 lub Hetzner Storage Box) | C. Drugi PBS (synchronizacja) | D. Zaszyfrowany dysk u rodziny |
|---|---|---|---|---|
| Szyfrowanie | po stronie klienta (restic) | po stronie klienta (restic) | opcjonalne klucz PBS; dziś kopie nieszyfrowane | LUKS |
| Koszt stały | **0 zł** (konto Google 2 TB już jest) | ok. 20–25 zł/mies. za 1 TB (cena orientacyjna) | sprzęt (komputer + dysk 2–4 TB) + prąd u rodziny | dysk 2 TB, ok. 400 zł jednorazowo |
| Praca przy wdrożeniu | mała (jeden timer + skrypt) | mała (jak A) | duża: drugi serwer, VPN, jego aktualizacje i monitoring | mała, ale ręczna co jakiś czas |
| Aktualność kopii (RPO) | doba | doba | doba, ale tylko gdy ASUS jest włączony (01:00–04:47) | tygodnie do miesięcy |
| Odtworzenie 850 GB | pobranie z Drive; przy 100 Mb/s ok. 20 godz., przy 30 Mb/s ok. 3 dni | jak A, ale bez limitów Google | najszybsze, jeśli dysk jest pod ręką; przez internet jak A | zawieźć dysk: godziny |
| Ryzyko | konto Google zablokowane/zawieszone = utrata dostępu (kopia zaszyfrowana, ale niedostępna); limity API Drive; kopia „przy okazji" nie jest umową na backup | niskie; umowa płatna | wysokie utrzymanie, awaria nieobserwowana u rodziny | zapomniana rotacja = stara kopia |
| Test odtwarzania | `restic restore`/`check` z hosta | jak A | restore z PBS | wymaga fizycznego dysku |

Dlaczego nie C: PBS u rodziny wymaga drugiego serwera pod opieką, a ASUS jest włączony tylko 3 godziny na dobę, więc okno synchronizacji jest krótkie i konkuruje z nocnym backupem. Zysk (restore całych VM/CT) jest niewielki, bo gości odbudujemy z repozytorium.

### Rekomendacja

1. **Narzędzie: restic.** Szyfrowanie po stronie klienta (AES-256), deduplikacja, przyrost, `restic check` i `forget --prune` z retencją. Backend przez rclone, więc cel można zmienić bez zmiany reszty.
2. **Cel na start: Google Drive 2 TB** (koszt 0). Wymaga osobnego konta technicznego albo folderu na koncie głównym i uprawnienia OAuth tylko do tego folderu. Drive nie jest usługą kopii zapasowych, więc **wymóg na wejściu: pierwszy `restic restore` próbny**.
3. **Plan wyjścia:** gdy Drive zawiedzie (limity, blokada), przełączamy repozytorium na B2/Hetzner jedną komendą `rclone copy`; koszt ok. 20–25 zł/mies.
4. **Opcjonalnie dysk u rodziny (D)** raz na pół roku jako druga, niezależna kopia najcenniejszego (Immich + dokumenty + sejf). Tanio i bez zależności od jednej firmy, ale ręcznie.
5. **Gdzie działa:** na `pve`, jako osobny timer po obecnej kopii pxar. Restic czyta prosto z Crucial, więc nie potrzebuje ASUS-a ani jego okna 01:00–04:47. Wysyłka ma limit pasma (`--limit-upload`), żeby nie zapchać łącza w ciągu dnia.
6. **Klucz (hasło restica):** trzy egzemplarze, **żaden tylko w Vaultwardenie** (sejf jest w tym samym domu i też jest kopiowany, więc to błędne koło):
   - w Vaultwardenie (do codziennego użycia),
   - wydrukowany w zaklejonej kopercie u zaufanej osoby poza domem albo w sejfie,
   - w menedżerze haseł w chmurze innym niż Vaultwarden (opcjonalnie).
   Bez klucza kopia jest bezużyteczna, więc test odtworzenia z samego wydruku to część wdrożenia.
7. **Co wysyłamy z tajemnic:** rejestr z [Sekretów](../../vaultwarden/kod/README.md#sekrety-i-sejf-bitwarden) (nazwy, nie wartości) i same sekrety w sejfie (przez eksport Vaultwardena, zaszyfrowany plik JSON). Pliki `.env` zostają poza kopią repozytorium, ale ich zrzut do sejfu idzie z nim.

#### Pierwsze wysłanie

Przy łączu z 20 Mb/s wysyłka 850 GB trwa ok. 4–5 dni, przy 50 Mb/s ok. 1,5 dnia (szybkość łącza trzeba zmierzyć; nie ma jej w dokumentacji). Restic wznawia przerwane wysyłanie, więc da się ją robić nocami w oknach z limitem pasma.

### Koszt i czas, podsumowanie

| | Wartość |
|---|---|
| Koszt miesięczny | 0 zł (Drive 2 TB) lub ok. 20–25 zł (B2/Hetzner) |
| Praca wdrożeniowa | ok. 3 zadania: zrzuty baz, timer restica + monitoring, test odtworzenia |
| Czas pełnego odtworzenia | 1–3 dni (zależnie od łącza), Immich jest największy; dokumenty, sejf i poczta wracają w minuty |
| RPO | doba |

### Decyzje do podjęcia

Jedno pytanie do właściciela, w komentarzu przy HOM-17. Po odpowiedzi powstają zadania wdrożeniowe (w Backlogu):

1. Zakres: Immich + dokumenty + poczta + sejf + bazy (rekomendowane), czy bez poczty/Immicha.
2. Cel: Google Drive 2 TB (rekomendowane na start) czy od razu B2/Hetzner.
3. Klucz: gdzie fizycznie leży wydruk (osoba/sejf).
4. Czy dodatkowo dysk u rodziny.

### Zadania wdrożeniowe po decyzji

Wszystkie w projekcie „Kopia poza domem”, każde zawiera kafelek Homepage, kontrolę nocną i aktualizacje (zasady z `CLAUDE.md`).

- Zrzuty Vaultwardena, Firefly i Spliit do katalogu na Crucial przed wysyłką: **zrobione**, [HOM-250](https://linear.app/pawel-linkshell-homelab/issue/HOM-250), opis niżej.
- Timer `restic` na `pve` (skrypt w `deploy/`, `restic check`, retencja, limit pasma) i sprawdzenie po pierwszej nocy: **zrobione w repozytorium**, [HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251), opis [niżej](#wysyłka-poza-dom); wysyłka czeka na konfigurację właściciela.
- Wpis hasła restica w rejestrze sekretów: **zrobiony** ([HOM-252](https://linear.app/pawel-linkshell-homelab/issue/HOM-252)); nocne wysyłanie, kafelek i aktualizacje sprawdzone 21.12.2026. Test odtworzenia z samego wydruku klucza robi właściciel, osobne zadanie [HOM-1955](https://linear.app/pawel-linkshell-homelab/issue/HOM-1955).

### Zrzuty baz

Krok 1 wdrożenia ([HOM-250](https://linear.app/pawel-linkshell-homelab/issue/HOM-250)). Co noc ok. 02:00, na początku nocnego `vzdump`, skrypt `zrzuty-baz` na `pve` odkłada bazy z CT 101 jako zwykłe pliki w `/mnt/crucial/zrzuty`, skąd restic ([HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251)) wyśle je poza dom razem z resztą Cruciala. Szczegóły techniczne: [`.ai/platform/services/nightly-backup/kod`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md) (sekcja „Zrzuty baz przed kopią poza domem”).

| Usługa | Plik w `/mnt/crucial/zrzuty` | Sprawdzenie co noc |
|---|---|---|
| Vaultwarden (sejf) | `vaultwarden/db_<czas>.sqlite3` (nocna kopia bazy, [Sejf](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#sejf-kopia-i-dostęp-awaryjny)) + `vaultwarden-pliki_<czas>.tar.gz` (załączniki, Send) | spójność bazy SQLite, co najmniej 1 użytkownik |
| Firefly III | `firefly/firefly_<czas>.dump` + `firefly-pliki_<czas>.tar.gz` (załączniki) | zrzut ma dane tabel, plik po skopiowaniu jest identyczny |
| Spliit | `spliit/spliit_<czas>.dump` | jak Firefly |

- Zostaje 7 ostatnich nocy; starsze są w nocnej kopii CT 101 na PBS.
- Pliki czyta tylko root na Lenovo (prawa `700`/`600`). Sejf w zrzucie jest zaszyfrowany hasłem głównym jak w samym Vaultwardenie, ale bazy Firefly i Spliit nie, dlatego poza dom idą tylko przez restic (szyfrowanie po stronie klienta).
- **Gdzie widać wynik:** Homepage, strona **Kopie i aktualizacje**, kafelek **Zrzuty baz** (✅ albo ❌ z powodem przy każdej bazie). O 06:00 sprawdza je też `vzdump-check`: brak zrzutów z tej nocy albo błąd = usługa w stanie „failed” i linia `BŁĄD zrzuty baz` w dzienniku.
- **Aktualizacje:** nic nowego do aktualizowania. `pg_dump` pochodzi z obrazu `postgres` danego stosu (Renovate), reszta to `python3` i `pct` z aktualizacji hosta `pve`.

#### Odtworzenie baz z zrzutów

Plik z `/mnt/crucial/zrzuty` (albo pobrany z kopii poza domem) najpierw na CT 101, na `pve` jako root:

```bash
pct push 101 /mnt/crucial/zrzuty/firefly/firefly_RRRRMMDD_GGMMSS.dump /root/firefly.dump
pct push 101 /mnt/crucial/zrzuty/firefly/firefly-pliki_RRRRMMDD_GGMMSS.tar.gz /root/firefly-pliki.tar.gz
```

Firefly III, w CT 101 jako root (`pct enter 101`):

```bash
cd /opt/firefly
docker compose stop app importer cron bank-sync dokumenty
docker compose exec -T db pg_restore -U firefly -d firefly --clean --if-exists < /root/firefly.dump
docker compose up -d
docker compose exec -T app tar -C /var/www/html/storage/upload -xzf - < /root/firefly-pliki.tar.gz
rm /root/firefly.dump /root/firefly-pliki.tar.gz
```

Spliit tak samo: `pct push 101 /mnt/crucial/zrzuty/spliit/spliit_RRRRMMDD_GGMMSS.dump /root/spliit.dump`, potem w CT 101:

```bash
cd /opt/spliit
docker compose stop app
docker compose exec -T db pg_restore -U spliit -d spliit --clean --if-exists < /root/spliit.dump
docker compose up -d
rm /root/spliit.dump
```

Po odtworzeniu na nowym CT 101 (pusty stos) najpierw `docker compose up -d db`, potem `pg_restore` jak wyżej, potem reszta stosu.

Sejf (CT 109 od HOM-370): `pct push 109 /mnt/crucial/zrzuty/vaultwarden/db_RRRRMMDD_GGMMSS.sqlite3 /opt/vaultwarden/vw-data/kopie/db_RRRRMMDD_GGMMSS.sqlite3` i dalej jak w [Sejf → Sama baza](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/vaultwarden/kod/README.md#odtwarzanie). Załączniki: `tar -C /opt/vaultwarden/vw-data -xzf vaultwarden-pliki_….tar.gz` w CT 109 przy zatrzymanym Vaultwardenie.

<a id="zrzut-przed-wdrozeniem"></a>
#### Zrzut przed wdrożeniem i pełne odtworzenie (HOM-1990)

Firefly, Paperless i Spliit (PostgreSQL) oraz Jellyfin, Navidrome i webmail poczty (SQLite, [HOM-2156](https://linear.app/pawel-linkshell-homelab/issue/HOM-2156)) zmieniają bazę przy starcie nowej wersji. Dlatego `wdroz.py` przed nowym obrazem robi zrzut skryptem [`pre_deploy_dump.py`](../../smoke/kod/pre_deploy_dump.py), a bez udanego zrzutu nie wdraża.

- **Gdzie:** CT 101, konto `claude`, `~/pre-deploy-dumps/<stos>/<id>/`: `db-db.dump` (SQLite: `db-<usługa>.sqlite`), `files-<usługa>.tar` (załączniki Firefly, `media` Paperlessa) i `meta.json` (obrazy, sumy kontrolne, liczba wierszy każdej tabeli). Zostaje 7 najnowszych i zawsze zrzut ostatniego dobrego stanu. Katalog obejmuje nocny `vzdump` CT 101.
- **Który odtworzyć:** ten z pola `dump` w `last-good.json`, nie najnowszy. Po dwóch nieudanych wdrożeniach z rzędu nowszy zrzut ma już bazę zmienioną przez pierwsze z nich.
- **Jedna chwila:** na czas zrzutu (zwykle krótki, najwyżej 20 minut) stoi wszystko poza bazą, więc baza i pliki do siebie pasują. Przy SQLite stoi tylko usługa z tą bazą; kopiowany jest plik bazy razem z `-wal`, a kopia musi przejść `integrity_check`. Usługi wracają także po nieudanym zrzucie.
- **Co przepada:** wpisy dodane po zrzucie. Pliki dokumentów dodane po nim zostają na dysku bez wpisu w bazie; trzeba je policzyć i wgrać do Paperlessa ponownie.
- **Zgoda:** odtworzenie nadpisuje dane, więc za każdym razem potrzebna jest zgoda właściciela. `app-rollback` cofa tylko pliki stosu i nie wolno go użyć przed odtworzeniem bazy.

**Kolejność dla PostgreSQL** (przykład: Firefly; w CT 101). Nikt jej jeszcze nie sprawdził na żywo: dopóki `restore_tested` w `module.yaml` ma `null`, najpierw odtworzenie próbne.

```bash
D=~claude/pre-deploy-dumps/firefly/ID_ZRZUTU
cd /opt/firefly
# 1. stop, działa tylko baza
docker compose stop && docker compose start db
# 2. baza: najpierw obok, dopiero potem zamiana nazw; stara baza zostaje jako firefly_failed
docker compose exec -T db createdb -U firefly firefly_restore
docker compose exec -T db pg_restore -U firefly -d firefly_restore --exit-on-error < "$D/db-db.dump"
# STOP: porównaj liczbę wierszy każdej tabeli z meta.json (punkt 3); różnica = nie zamieniaj nazw
docker compose exec -T db psql -U firefly -d postgres -v ON_ERROR_STOP=1 \
  -c 'ALTER DATABASE firefly RENAME TO firefly_failed' -c 'ALTER DATABASE firefly_restore RENAME TO firefly'
# pliki z tej samej chwili (kontener stoi)
docker cp -a - firefly-app-1:/var/www/html/storage < "$D/files-app.tar"
```

3. Porównanie przed zamianą nazw: zapytanie `ROWS_SQL` z `pre_deploy_dump.py` na bazie `firefly_restore`, wynik obok `meta.json`.
4. Stare pliki i obraz: `ssh pve-op app-deploy firefly COMMIT` z commitem z `last-good.json`. `ssh pve-op app-rollback firefly` tylko wtedy, gdy od tego zrzutu było dokładnie jedno wdrożenie (i nie minęły 24 h): po dwóch nieudanych cofnąłby do pierwszego z nich, a nie do dobrej wersji. Gdy `commit` to `null` (pierwszy zrzut albo ktoś wdrożył z pominięciem zrzutu), znajdź w historii `docker-compose.yml` na `main` commit z obrazami z `meta.json` tego zrzutu; bez pewnego commita nie uruchamiaj stosu. Obie komendy uruchamiają stos. Obraz budowany na miejscu (`:local`) powstaje wtedy od nowa; ten sprzed wdrożenia ma tag `:lkg-<id zrzutu>`.
5. Test: `python3 .ai/platform/services/smoke/kod/smoke.py firefly`. Nie `wdroz.py`: na `main` jest jeszcze nowa wersja i wdrożyłby ją ponownie. Potem PR, który cofa tę wersję na `main`.
6. Bazę `firefly_failed` usuwa się dopiero po zgodzie właściciela.

Paperless: baza i użytkownik `paperless`, pliki do `paperless-webserver-1:/usr/src/paperless` (`files-webserver.tar`). Spliit: baza i użytkownik `spliit`, bez pliku `files-…`.

**Kolejność dla SQLite** (przykład: Jellyfin; w CT 101). Też nie była sprawdzona na żywo.

```bash
D=~claude/pre-deploy-dumps/jellyfin/ID_ZRZUTU; DB=/opt/jellyfin/config/data/jellyfin.db; OLD=.failed-$(date +%s)
# 1. stop tylko usługi z tą bazą
docker stop jellyfin-jellyfin-1
# STOP: suma inna niż databases.<usługa>.sha256 w meta.json = nie podmieniaj
sha256sum "$D/db-jellyfin.sqlite"
# 2. stara baza na bok razem z plikami bocznymi: stary -wal przy nowym pliku uszkodziłby bazę
for s in "" -wal -shm -journal; do if [ -e "$DB$s" ]; then mv "$DB$s" "$DB$s$OLD"; fi; done
# 3. kopia z właścicielem i prawami oryginału
cp "$D/db-jellyfin.sqlite" "$DB" && chown --reference="$DB$OLD" "$DB" && chmod --reference="$DB$OLD" "$DB"
```

Dalej punkty 4–6 jak dla PostgreSQL, z nazwą tego stosu (`app-deploy` starego commita uruchamia też usługę; plików `.failed-…` nikt nie usuwa bez zgody). Zadanie z prośbą zamyka się dopiero po cofnięciu wersji na `main`, bo zamknięcie kończy wstrzymanie automatu.

| Stos | Kontener | Plik bazy w CT 101 | Zrzut | Poza zrzutem (jest w nocnym `vzdump`) |
|---|---|---|---|---|
| `jellyfin` | `jellyfin-jellyfin-1` | `/opt/jellyfin/config/data/jellyfin.db` | `db-jellyfin.sqlite` | reszta `config/` (ustawienia XML, wtyczki) |
| `navidrome` | `navidrome-navidrome-1` | `/opt/navidrome/data/navidrome.db` | `db-navidrome.sqlite` | reszta `data/` (okładki) |
| `poczta` | `poczta-webmail` | `/opt/poczta/webmail/db/sqlite.db` | `db-webmail.sqlite` | pliki Roundcube (`webmail/www`) |

W `poczta` kroki 2 i 3 wymagają roota w CT 101 (tor 3), bo plik nie należy do `claude`.

**Odtworzenie próbne** (też za zgodą): do osobnej bazy (`createdb …_restore` i `pg_restore` jak wyżej, przy działającym stosie), porównanie tabel i wierszy z `meta.json`, na koniec `dropdb …_restore`. Produkcja zostaje nietknięta. W Paperlessie dochodzi zgodność z plikami: `files-webserver.tar` rozpakowany do osobnego katalogu i wbudowane `document_sanity_checker` w jednorazowym kontenerze z tą bazą i tym katalogiem. Każdy wpis ma mieć plik z tą samą sumą, a pliki bez wpisu trzeba policzyć. Do Linear trafiają tylko liczby i statusy; potem `restore_tested: {date, issue, version}` w `module.yaml`.

### Wysyłka poza dom

Krok 2 wdrożenia ([HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251)). Skrypt `kopia-poza-domem` na `pve` co dzień o 05:00 wysyła dane z Cruciala programem restic przez rclone na Google Drive. Szczegóły techniczne: [`.ai/platform/services/nightly-backup/kod`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md) (sekcja „Kopia poza domem”).

#### Ustawienia na start

Na pytania 1–5 z HOM-17 nie ma jeszcze odpowiedzi, więc wdrożenie przyjmuje rekomendacje z tej strony. Każdą da się zmienić jednym PR-em.

| Ustawienie | Wartość | Jak zmienić |
|---|---|---|
| Zakres | `/mnt/crucial/immich` (bez `thumbs` i `encoded-video`, Immich odtwarza je z oryginałów), `dokumenty`, `poczta`, `zrzuty` (sejf, Firefly, Spliit); ok. 715 GB; do tego `zdrowie/surowe`, gdy niepuste ([HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278)) | `backup.offsite` w `module.yaml` modułu (generowany `.ai/platform/services/nightly-backup/kod/moduly.json`); `zrzuty` w skrypcie |
| Cel | Google Drive, folder `homelab-restic`, własny klient OAuth z zakresem `drive` ([niżej](#własny-klucz-google-dla-rclone)) | `KOPIA_REPO` (plan wyjścia niżej) |
| Limit wysyłania | **1500 KiB/s, ok. 12 Mb/s**; pobieranie bez limitu | `KOPIA_LIMIT_KIB` w `kopia-poza-domem.service` albo nakładka (niżej) |
| Godziny | start 05:00, po nocnym backupie i oknie ASUS-a (01:00–04:47); najpóźniej o 01:30 przebieg się kończy, żeby nie konkurować z backupem o 02:00 | `kopia-poza-domem.timer`, `TimeoutStartSec` |
| Żądania do Drive | rclone najwyżej 8 żądań/s (`--tpslimit`), fragment wysyłki 32 MiB (paczka restica 16 MiB idzie jednym kawałkiem), 20 ponowień na poziomie żądania, restic 2 połączenia. Powód: Drive odrzuca za częste żądania, a rclone przekazuje to resticowi jako HTTP 500 (noce 15.11 i 16.11) | `KOPIA_TPS`, `KOPIA_DRIVE_CHUNK`, `KOPIA_POLACZENIA` |
| Retencja | 7 dziennych, 4 tygodniowe, 12 miesięcznych | `KOPIA_KEEP_*` |
| Przegląd | w niedzielę `forget --prune` i `restic check` z odczytem 0,5% danych (ok. 3,5 GB pobrania) | `KOPIA_DZIEN_PRZEGLADU`, `KOPIA_PRZEGLAD_DANYCH` |

**Pierwsze wysłanie** ok. 715 GB przy 12 Mb/s trwa ok. 6 dób (codziennie 05:00–01:30). Przerwany przebieg nie traci pracy: następny pomija to, co już jest na Drive. Google pozwala wysłać 750 GB na dobę, limit jest daleko poniżej. Po pierwszym wysłaniu codzienny przyrost to setki MB, czyli minuty.

Zmiana limitu bez PR (np. po teście prędkości łącza), na `pve` jako root:

```bash
systemctl edit kopia-poza-domem.service
# w edytorze:
# [Service]
# Environment=KOPIA_LIMIT_KIB=3000
```

Wartość w KiB/s: Mb/s × 125 × 0,8 (zostaw 20% łącza wolne). Zmiana działa od następnego przebiegu. Gdy ustawisz nakładkę, wpisz wartość też w tabelę wyżej (PR), żeby repozytorium mówiło prawdę.

#### Konfiguracja przez właściciela

Raz, po wdrożeniu skryptu. Agent nie widzi ani tokenu Google, ani hasła kopii. Dokładne kroki są w prośbie „Dla właściciela” w HOM-251; skrót:

1. Hasło kopii (restic): wygeneruj w Vaultwardenie (wpis `Kopia poza domem — hasło restic`, co najmniej 32 znaki), **wydrukuj** i schowaj w zaklejonej kopercie poza domem. Na `pve` zapisz do `/etc/kopia-poza-domem/haslo` przez `read -rs`.
2. Google Drive: załóż własny klient OAuth ([kroki 1–4 niżej](#własny-klucz-google-dla-rclone)) i na laptopie z przeglądarką zrób token z zakresem `drive` ([krok 6](#własny-klucz-google-dla-rclone), konto Google z 2 TB). Na `pve` w `/etc/kopia-poza-domem/rclone.conf` (prawa `600`) potrzebna jest sekcja `[gdrive]` z `type = drive` oraz polami `client_id`, `client_secret`, `scope` i `token`; sekrety wpisujesz przez `read -rs` ([krok 7](#własny-klucz-google-dla-rclone)).
3. `kopia-poza-domem init` na `pve` tworzy repozytorium.

Klucz OAuth rclone (projekt `homelab-rclone-514818`, konto Google „J”) otworzysz z Homepage: strona **Kopie i aktualizacje**, kafelek **Klucz rclone (Google Cloud)** ([HOM-324](https://linear.app/pawel-linkshell-homelab/issue/HOM-324)). To tylko odnośnik do konsoli, bez żadnych danych dostępowych.

Do tego czasu przebieg o 05:00 tylko zapisuje „czeka na konfigurację” (kafelek ⚠️, `vzdump-check` ostrzeżenie, nie błąd).

#### Błędy Drive: HTTP 500

Restic rozmawia z Drive przez `rclone serve restic`. Gdy rclone po swoich ponowieniach nie wyśle pliku, odpowiada resticowi zwykłym HTTP 500, a restic ponawia przez ok. 15 minut i kończy się `Fatal: unable to save snapshot: unexpected HTTP response (500)`. Tak skończyły się wszystkie próby 15.11 i 16.11, każda po 15–20 minutach i ok. 1,5 GB. Sam kod 500 nie mówi, co odrzucił Google.

- Od HOM-251 (poprawka po 16.11) skrypt wypisuje w dzienniku linie `przyczyna: …`: pierwsze różne błędy rclone (`ERROR`), bez anulowanych wysyłek (`context canceled`, to skutek, nie przyczyna) i bez adresów sesji wysyłania. Pierwsza przyczyna jest też w `opis` na kafelku.
- Odczyt dla agenta: `ssh pve-op logs pve kopia-poza-domem.service --since 1d`.
- `rateLimitExceeded`, `userRateLimitExceeded`, `403`: limit żądań. Sprawdź, że `rclone.conf` używa własnego klucza ([niżej](#własny-klucz-google-dla-rclone)); potem pomaga niższe `KOPIA_TPS`.
- `storageQuotaExceeded`: brak miejsca na Dysku.
- `invalid_grant`, `401`: token wygasł albo został cofnięty; właściciel robi nowy `rclone authorize` ([kroki 6–8](#własny-klucz-google-dla-rclone)).

#### Własny klucz Google dla rclone

**Stan: zrobione 2026-11-23** ([HOM-496](https://linear.app/pawel-linkshell-homelab/issue/HOM-496/nocna-kopia-2026-11-23-niezmiennik-zlamany)). Kopia działa na własnym kliencie OAuth `rclone-pve` (projekt Google `homelab-rclone-514818`) z zakresem `drive`. Powód zmiany: na wspólnym kluczu aplikacji (`client_id`) rclone Google odrzucał wysyłanie błędem `403 Quota exceeded` i żadna noc się nie udała. W dzienniku sprawdzonym 27.11 ostatni taki błąd jest z 23.11 rano.

Kroki niżej zostają na wypadek, gdy klucz trzeba założyć od nowa (cofnięty klient, nowy projekt). Można je wykonać w każdej chwili poza 01:55–05:00, także przed pierwszą udaną kopią.

**Zakres dostępu.** Token ma zakres `drive` (pełny dostęp do Dysku tego konta), a nie `drive.file`. `drive.file` widzi tylko pliki utworzone przez *ten sam* `client_id`, więc po zmianie klucza kopia zaczęłaby się od zera (ok. 6 dób). Cena: szerszy dostęp w razie wycieku `rclone.conf` (plik jest `root:root 600`).

##### Krok 1. Projekt w konsoli Google Cloud

1. Otwórz <https://console.cloud.google.com/projectcreate>. Projekt może należeć do dowolnego Twojego konta Google (u nas: konto „J”); konto z 2 TB, na które idzie kopia, wybierasz dopiero przy logowaniu w kroku 6.
2. Nazwa projektu: `homelab-rclone`, **Utwórz**. Poczekaj, aż projekt się utworzy i wybierz go na górnym pasku.

##### Krok 2. Włącz Google Drive API

1. Otwórz <https://console.cloud.google.com/apis/library/drive.googleapis.com> (z wybranym projektem `homelab-rclone`).
2. Kliknij **Włącz**.

##### Krok 3. Ekran zgody OAuth

1. Otwórz <https://console.cloud.google.com/auth/overview> → **Rozpocznij** (Google Auth Platform).
2. Nazwa aplikacji: `homelab-rclone`; adres e-mail pomocy: Twoje konto; **Dalej**.
3. Odbiorcy: **Zewnętrzni** (External); **Dalej**. Dane kontaktowe: Twój e-mail; zaakceptuj zasady; **Utwórz**.
4. **Dostęp do danych** (Data Access) → **Dodaj lub usuń zakresy** → zaznacz `https://www.googleapis.com/auth/drive` → **Aktualizuj** → **Zapisz**.
5. **Elementy marki** (Branding): Google wymaga do publikacji strony głównej i polityki prywatności. Wpisz:
   - **Strona główna aplikacji:** `https://pawellinkshell.github.io/`
   - **Link do polityki prywatności aplikacji:** `https://pawellinkshell.github.io/prywatnosc.html`
   - **Autoryzowane domeny** → **Dodaj domenę:** `pawellinkshell.github.io`
   - logo i warunki korzystania zostaw puste (logo wymusza weryfikację); **Zapisz**.

   Strona to publiczne repozytorium [`pawellinkshell.github.io`](https://github.com/pawellinkshell/pawellinkshell.github.io) z dwoma plikami (`index.html`, `prywatnosc.html`), bez żadnych informacji o homelabie. Bez tych pól przycisk **Opublikuj aplikację** jest wyszarzony.
6. **Odbiorcy** (Audience) → odśwież stronę → **Opublikuj aplikację** (Publish app) → **Potwierdź**. Status ma być **W wersji produkcyjnej** (In production). Żółty komunikat „Twoja aplikacja wymaga weryfikacji” zignoruj: nie wysyłaj aplikacji do weryfikacji, bez niej działa do 100 kont. Użytkowników testowych nie dodawaj.

Publikacja jest konieczna: w trybie **Testowanie** Google unieważnia token odświeżania po 7 dniach i kopia przestałaby się logować. Aplikacja bez weryfikacji Google działa dla Twojego konta; przy logowaniu zobaczysz ostrzeżenie „Google nie zweryfikowało tej aplikacji” (krok 6: **Zaawansowane** → **Przejdź do homelab-rclone (niebezpieczne)**). To Twoja własna aplikacja, nie ma tu ryzyka.

##### Krok 4. Klient OAuth typu Aplikacja komputerowa

1. Otwórz <https://console.cloud.google.com/auth/clients> → **Utwórz klienta**.
2. Typ aplikacji: **Aplikacja komputerowa** (Desktop app); nazwa `rclone-pve`; pola „Używaj tego klienta w przypadku agenta opartego na AI” nie zaznaczaj; **Utwórz**.
3. Skopiuj **Identyfikator klienta** i **Tajny klucz klienta** (możesz też pobrać JSON). Nie wklejaj ich do czatu ani do repozytorium; zapisz je w Vaultwardenie: **Dodaj → Dane logowania**, nazwa `Kopia poza domem — klucz Google rclone`, identyfikator w polu „Nazwa użytkownika”, tajny klucz w polu „Hasło”, w Twoim prywatnym sejfie (nie w kolekcji agentów).

##### Krok 5. Zatrzymaj bieżący przebieg i zrób kopię konfiguracji (na `pve`, jako root)

Zatrzymanie jest bezpieczne: restic wznowi pracę następnego dnia.

```bash
systemctl stop kopia-poza-domem.service
cp -p /etc/kopia-poza-domem/rclone.conf /etc/kopia-poza-domem/rclone.conf.stary
ls -l /etc/kopia-poza-domem/
```

##### Krok 6. Nowy token na laptopie z przeglądarką

Na laptopie jest rclone w wersji co najmniej 1.76 ([pobranie](https://rclone.org/downloads/)). Zmienne wpisujesz przez `read`, bez echa:

```bash
read -r -p "client_id: " GCID
read -rs -p "client_secret: " GCSECRET; echo
rclone authorize "drive" "$(printf '{"client_id":"%s","client_secret":"%s","scope":"drive"}' "$GCID" "$GCSECRET" | base64 -w0)"
unset GCID GCSECRET
```

(macOS: `base64 | tr -d '\n'` zamiast `base64 -w0`.) Otworzy się przeglądarka: zaloguj się kontem z 2 TB i zaakceptuj ostrzeżenie o niezweryfikowanej aplikacji. Na końcu rclone wypisze blok między `Paste the following into your remote machine --->` a `<---End paste`; to jedna linia JSON tokenu (`{"access_token":…}`). Skopiuj tylko ją.

##### Krok 7. Zapis do `rclone.conf` (na `pve`, jako root)

Trzy osobne `read`, po jednym na sekret; nic nie trafia do historii powłoki ani do `ps`. Token wklej w całości (jedna linia) po komunikacie.

```bash
read -r -p "client_id: " GCID
read -rs -p "client_secret: " GCSECRET; echo
read -rs -p "token (JSON z rclone authorize): " GCTOKEN; echo
export GCID GCSECRET GCTOKEN
python3 - <<'PY'
import configparser, os
p = "/etc/kopia-poza-domem/rclone.conf"
c = configparser.RawConfigParser()
c.read(p)
s = c["gdrive"]
s["client_id"] = os.environ["GCID"]
s["client_secret"] = os.environ["GCSECRET"]
s["token"] = os.environ["GCTOKEN"]
s["scope"] = "drive"
with open(p, "w") as f:
    c.write(f)
os.chmod(p, 0o600)
PY
unset GCID GCSECRET GCTOKEN
ls -l /etc/kopia-poza-domem/rclone.conf
```

Wynik: `-rw------- 1 root root`. Gdyby skrypt zgłosił `KeyError: 'gdrive'`, sekcja ma inną nazwę: sprawdź `grep '^\[' /etc/kopia-poza-domem/rclone.conf` (nie wyświetlaj całego pliku) i przekaż nazwę agentowi w Linear.

##### Krok 8. Sprawdzenie połączenia

```bash
export RCLONE_CONFIG=/etc/kopia-poza-domem/rclone.conf
/usr/local/bin/rclone lsd gdrive: 2>&1 | head -20
/usr/local/bin/rclone size gdrive:homelab-restic 2>&1 | tail -5
unset RCLONE_CONFIG
```

Oczekiwane: na liście jest katalog `homelab-restic`, `size` pokazuje dotychczasowy rozmiar repozytorium, a w wyniku **nie ma** linii `NOTICE` o wspólnym kluczu rclone. Jeśli `homelab-restic` nie ma albo jest błąd logowania, wróć do poprzedniej konfiguracji i napisz agentowi w Linear:

```bash
cp -p /etc/kopia-poza-domem/rclone.conf.stary /etc/kopia-poza-domem/rclone.conf
```

##### Krok 9. Następna noc

Przebieg o 05:00 ruszy sam. Następnego dnia sprawdź na `pve`:

```bash
cat /mnt/crucial/zrzuty-stan/poza-domem.json
journalctl -u kopia-poza-domem.service --since "-26h" --no-pager | tail -30
```

Oczekiwane: `wynik` to `ok` (albo `przerwane` podczas wysyłania, które wznawia się dalej), `ostatni_sukces` ze świeżą datą (przy pierwszym wysyłaniu jeszcze pusty), w dzienniku nie ma `NOTICE` ani błędów logowania (skrypt i tak ukrywa `NOTICE` z restic, więc kontrolą jest krok 8). Kafelek „Kopia poza domem” na Homepage zielony. Gdy wszystko się zgadza, możesz usunąć `rclone.conf.stary`:

```bash
rm /etc/kopia-poza-domem/rclone.conf.stary
```

#### Gdzie widać wynik

- Homepage, strona **Kopie i aktualizacje**, kafelek **Kopia poza domem**: ostatnia udana kopia, przy pierwszym wysłaniu procent, dodane dane, wynik niedzielnego przeglądu, wersje restic i rclone.
- `vzdump-check` (po nocnym backupie i o 06:00): błąd, gdy ostatni przebieg skończył się błędem albo od ponad 30 godzin nie ma udanej kopii (poza pierwszym wysłaniem).
- Dziennik: `journalctl -u kopia-poza-domem.service` na `pve`.
- Chwilowe błędy Google Drive (np. HTTP 500, 15.11 po 21 minutach): skrypt ponawia `restic backup` do 3 razy w ciągu nocy z 10 min przerwy (`KOPIA_PROB`, `KOPIA_PAUZA_S`); restic nie wysyła ponownie tego, co już poszło. Błąd w kafelku i w `vzdump-check` pojawia się dopiero po wyczerpaniu prób.

#### Aktualizacje restic i rclone

Skrypt instaluje przypięte wersje (restic 0.19.1, rclone 1.76.0) z wydań na GitHubie i sprawdza ich sumę SHA256 z repozytorium. Potem co sobotę o 10:30 `kopia-poza-domem-narzedzia.timer` uruchamia ich wbudowane aktualizacje (`restic self-update`, `rclone selfupdate`), które same sprawdzają podpis wydania. Wersje są na kafelku.

#### Odtworzenie

Na `pve` (albo na nowym komputerze z restic, rclone, plikiem `rclone.conf` z nowego `rclone authorize` i hasłem z wydruku), jako root:

```bash
export RESTIC_REPOSITORY=rclone:gdrive:homelab-restic
export RESTIC_PASSWORD_FILE=/etc/kopia-poza-domem/haslo
export RCLONE_CONFIG=/etc/kopia-poza-domem/rclone.conf
restic snapshots                                   # lista kopii
restic restore latest --target /mnt/odtworzenie --include /mnt/crucial/dokumenty
restic restore latest --target /mnt/odtworzenie   # wszystko, ok. 715 GB
```

Bazy z `zrzuty/` wracają dalej jak w [Odtworzenie baz z zrzutów](#odtworzenie-baz-z-zrzutów). Bez wydrukowanego hasła kopia jest bezużyteczna; próbne odtworzenie z samego wydruku to osobne zadanie ([HOM-1955](https://linear.app/pawel-linkshell-homelab/issue/HOM-1955)).

#### Plan wyjścia na B2/Hetzner

Gdy Drive zawiedzie (limity, blokada konta): nowy cel w `rclone.conf` (np. `b2`), kopia całego repozytorium jedną komendą, potem zmiana `KOPIA_REPO`:

```bash
RCLONE_CONFIG=/etc/kopia-poza-domem/rclone.conf rclone copy gdrive:homelab-restic b2:<kubelek>/homelab-restic --progress
systemctl edit kopia-poza-domem.service   # Environment=KOPIA_REPO=rclone:b2:<kubelek>/homelab-restic
```

Hasło restica się nie zmienia, snapshoty zostają.

## Spis automatyzacji homelabu

> **Stan na:** 6 listopada 2026 r.
> Opracowano z udostępnionych logów, poleceń i zrzutów ekranu. To nie jest aktualny odczyt hostów. Statusy poniżej oznaczają „ostatnio potwierdzony”, a nie gwarancję bieżącego działania.

### Indeks operacyjny

| Cel | Gdzie szukać |
|---|---|
| Wybudzić host kopii | Lenovo `pve` (`192.168.51.10`): `/usr/local/sbin/wake-pbs-for-backup` |
| Sprawdzić, kiedy ma się wybudzić ASUS | Lenovo: `wake-pbs-for-backup.timer` |
| Uruchomić backup Immicha | Lenovo: hook `vzdump` uruchamia `immich-library-backup.service`; ręcznie: `systemctl start immich-library-backup.service` (na końcu zawsze wyłącza ASUS-a) |
| Sprawdzić wynik nocnego `vzdump` | Lenovo: `vzdump-check.service` (06:00) i koniec dziennika `immich-library-backup.service`; `ssh pve-op logs pve vzdump-check.service --since 1d` |
| Zobaczyć pliki nocnego backupu (skrypty, usługi, hook) | Repo: [`.ai/platform/services/nightly-backup/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/nightly-backup/kod); zgodność z hostem: `ssh pve-op deploy-diff nightly-backup` |
| Sprawdzić połączenie do PBS | Lenovo: `/etc/proxmox-backup/immich-backup.env` — **nie wyświetlać**, zawiera dane wrażliwe |
| Ustawić WoL po starcie ASUS-a | ASUS `pbs` (`192.168.51.14`): `/etc/systemd/system/wol-nic0.service` |
| Zobaczyć cel wszystkich kopii | ASUS PBS: datastore `wd12`, `/mnt/datastore/wd12` |
| Wyłączyć auto-merge PR agenta | CT 103, konto `claude`: `touch ~/.config/homelab/automerge-disabled` ([opis](../../../engine/pr-flow/kod/README.md#recenzja-pr-i-auto-merge)) |
| Wyłączyć testy regresji agentów | Cotygodniowe i po aktualizacji Claude Code: `wlaczona: false` przy `homelab/agent-eval` w `.ai/orca/automatyzacje.yaml`, przez PR, potem `automatyzacje apply` ([opis](../../../engine/agent-eval/kod/README.md)) |
| Wyłączyć przekazywanie pracy do nowej sesji agenta | CT 103, konto `claude`: `touch ~/.config/homelab/handoff-disabled` ([opis](../../../standards/handoff/README.md)) |
| Otworzyć gotowe notatki | [Główny README](../../../../../README.md#gotowe-notatki-proxmox) |

### Schemat wykonania

```mermaid
sequenceDiagram
    participant T as Timer WoL — Lenovo pve
    participant L as Lenovo PVE 192.168.51.10
    participant A as ASUS PVE pbs 192.168.51.14
    participant D as PBS datastore wd12
    T->>L: 01:00 — WoL
    L->>A: WoL na MAC 10:c3:7b:1b:fa:6a
    L->>A: Sprawdza dostępność portu PBS 8007
    L->>D: 02:00 — vzdump wszystkich VM/CT (all=1)
    L->>L: Po job-end `vzdump` hook uruchamia usługę Immicha
    L->>D: pxar biblioteki Immich
    L->>L: Prune 14 dni / 8 tygodni / 12 miesięcy
    L->>L: pbs-poweroff (ExecStopPost): czeka na zakończenie vzdump
    L->>A: Ograniczone SSH: poweroff, także po błędzie backupu Immicha
```

#### Kolejność przebiegu i warunki zakończenia

```mermaid
flowchart TD
    A[Timer WoL — 01:00] --> B[Lenovo wysyła pakiet WoL do ASUS-a]
    B --> C{PBS odpowiada na 192.168.51.14:8007?}
    C -- nie --> D[Powtarzaj WoL i sprawdzanie, maks. 15 minut]
    D --> C
    C -- tak --> E[02:00: vzdump wszystkich VM/CT do PBS wd12]
    E --> F[Po job-end albo job-abort hook uruchamia usługę Immich]
    F --> F0{wait-for-vzdump: zadanie vzdump skończone w 10 min?}
    F0 -- nie --> X[Backup Immicha pominięty, usługa failed]
    F0 -- tak --> F1[Sprawdź montowanie i niepuste źródło]
    F1 --> G{Źródło poprawne?}
    G -- nie --> H[Usługa kończy się błędem]
    G -- tak --> I[proxmox-backup-client wysyła pxar do host/immich-library-auto]
    I --> J{Backup zakończony?}
    J -- nie --> H
    J -- tak --> K[Prune grupy Immich: 14 dni, 8 tygodni, 12 miesięcy]
    K --> L{Prune zakończony?}
    L -- nie --> H
    L -- tak --> M[pbs-poweroff]
    H --> M
    X --> M
    M --> M1[Czekaj na koniec zadań vzdump, limit 2 godziny]
    M1 --> N{vzdump skończony w limicie?}
    N -- nie --> O[Usługa zgłasza błąd, ASUS pozostaje włączony]
    N -- tak --> P[Ograniczone SSH z Lenovo zleca ASUS-owi poweroff]
```

```text
01:00  Lenovo wysyła WoL do ASUS-a
  |
  +--> co 30 s ponawia WoL i sprawdza port PBS 8007 (do 02:00)
  |
  v
02:00  vzdump VM 100 + CT 101-103 (all=1) --> PBS wd12
  +--> wynik sprawdź osobno w historii zadań PVE
  +--> backup CT 101 nie zawiera bind mountu Crucial
  |
  v
po job-end / job-abort  Hook uruchamia Immich
  |
  +--> czekaj na koniec zadania vzdump (maks. 10 min; po limicie backup Immicha pominięty)
  +--> sprawdź /mnt/crucial/immich --> pxar do wd12
  +--> prune host/immich-library-auto, keep-daily=14, keep-weekly=8, keep-monthly=12 (HOM-26)
  +--> pct exec 101: Paperless document_exporter -> /mnt/crucial/dokumenty/eksport (HOM-105)
  +--> pxar /mnt/crucial/dokumenty do host/documents-auto + prune keep-daily=14, keep-weekly=8, keep-monthly=12 (HOM-105)
  +--> pxar /mnt/crucial/poczta do host/mail-auto + prune keep-daily=14, keep-weekly=8, keep-monthly=12 (HOM-123, pusty folder = pominięty)
  +--> pxar /mnt/crucial/zdrowie/surowe do host/zdrowie-auto + prune keep-daily=14, keep-weekly=8, keep-monthly=12 (HOM-278, pusty folder = pominięty)
  +--> pxar /mnt/szybki do host/nas-auto + prune jak wyżej (HOM-281, brak dysku w fstab = pominięty, odłączony = błąd)
  +--> pxar /mnt/crucial/media do host/media-library-auto + prune keep-daily=7, keep-weekly=4 (HOM-96, pusty folder = pominięty)
  |
  v
zawsze (ExecStopPost)  pbs-poweroff: czekaj na koniec vzdump (maks. 2 h) --> SSH poweroff ASUS-a
  |
  +--> błąd backupu Immicha nie blokuje wyłączenia; usługa i tak kończy się jako failed
  +--> jeśli vzdump trwa dłużej niż 2 h: błąd, ASUS zostaje włączony (nie przerywamy backupu)
```

Timer WoL uruchamia się o `01:00` ([HOM-1470](https://linear.app/pawel-linkshell-homelab/issue/HOM-1470)), a WoL i webhook włączenia gniazdka są ponawiane do 02:00. Skrypty czekają na koniec zadania `vzdump`, ale **nie potwierdzają jego wyniku**. Wynik wszystkich zadań `vzdump` tej nocy i WoL sprawdza osobno `vzdump-check` (06:00). Diagram opisuje kolejność usług, a nie gwarancję sukcesu.

### Automatyzacje na Lenovo PVE `pve` — `192.168.51.10`

#### Wybudzanie ASUS-a

| Element | Rola | Ostatni znany stan |
|---|---|---|
| `/usr/local/sbin/wake-pbs-for-backup` | Wysyła WoL do ASUS-a, ponawia pakiety i czeka na PBS do 02:00 (ręczne „Włącz” w dzień: 15 minut) | Sukces 2026-11-05: PBS odpowiedział około 01:46 po uruchomieniu timera o 01:45 (wtedy obowiązującej godzinie; obecnie 01:00) |
| `wake-pbs-for-backup.service` | Uruchamia skrypt WoL jako usługę jednorazową | Zakończyła się z `SUCCESS` |
| `wake-pbs-for-backup.timer` | Harmonogram wybudzania hosta kopii | Włączony; codziennie `01:00` (potwierdzone 2026-11-06) |
| `wake-asus-wieczor.timer` / `.service` | Wieczorne wybudzenie ASUS-a o 20:40 do kopii iPhone'a: ten sam `wake-pbs-for-backup` (listwa przez HA i WoL), ponawianie do 21:30, bez zdarzeń `kopia-zdarzenie`; bez `Persistent`, więc opuszczony wieczór nie budzi ASUS-a później ([HOM-1967](https://linear.app/pawel-linkshell-homelab/issue/HOM-1967)) | Czeka na wdrożenie po instalacji trybu wieczornego na ASUS-ie ([HOM-1966](https://linear.app/pawel-linkshell-homelab/issue/HOM-1966)) |

Adresy używane przez skrypt WoL — każdy cel jest osobnym wierszem:

| Rola | Host / interfejs | Adres |
|---|---|---|
| Interfejs źródłowy | Lenovo `pve` | `192.168.51.10` |
| Pakiet WoL | Broadcast sieci lokalnej, UDP `9` | `192.168.51.255` |
| Sprawdzenie gotowości PBS, TCP `8007` | ASUS `pbs` | `192.168.51.14` |

#### Backupy i wyłączanie

| Element | Rola | Ostatni znany stan |
|---|---|---|
| Zadanie `vzdump` PVE | Codzienny backup VM/CT do storage `pbs-wd12`, datastore PBS `wd12` | 02:00, `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` ([HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26)); uruchomienie 2026-11-06 zakończyło się `OK` około 02:01 dla 100, 101 i 102 |
| Pliki w repo | Skrypty, usługi, timer i hook poniżej (oprócz `vzdump-check`) są w [`.ai/platform/services/nightly-backup/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/nightly-backup/kod) i instaluje je `pve-op deploy nightly-backup` (skrypt kopii sejfu `vaultwarden-db-backup` należy do komponentu `vaultwarden`, [HOM-1710](https://linear.app/pawel-linkshell-homelab/issue/HOM-1710)) ([HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92)) | Wdrożone z repo 2026-11-08 (`main` `ed3b4f3`); `ssh pve-op deploy-diff nightly-backup`: wszystkie pliki `same` |
| `/etc/vzdump.conf` → `script: /usr/local/sbin/immich-after-vzdump` | Hook `vzdump`: po `job-end` albo `job-abort` zadania do `pbs-wd12` uruchamia `immich-library-backup.service` (`--no-block`). `job-abort` od [HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92): po przerwanym zadaniu też jest backup Immicha i wyłączenie ASUS-a. Samego `vzdump.conf` nie ma w repo (jedna linia) | Działa: wpisy `immich-vzdump-hook` 2026-11-07 i 11-08 o ok. 02:03 |
| `immich-library-backup.timer` | Dawny harmonogram backupu biblioteki Immicha (04:00) | Usunięty z hosta 2026-11-08 przy wdrożeniu [HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92) (kopia w `/var/lib/pve-op/backup/`) |
| `immich-library-backup.service` | Usługa systemd uruchamiająca skrypt Immicha; `ExecStopPost=-/usr/local/sbin/pbs-poweroff` wyłącza ASUS-a w każdym przypadku; `WantsMountsFor` (nie `Requires…`), żeby brak `/mnt/crucial` też kończył się wyłączeniem; `TimeoutStopSec=2h15min` | Używa env file i skryptu poniżej |
| CT 104 `homelab-tmp-clean.timer` | Co godzinę sprząta CT 104: stare katalogi tymczasowe w `/tmp`, klony zadań `orca-dev-hom-*` bez niczego do stracenia, cache npm; błąd przy dysku `/` powyżej 85% lub i-węzłach `/tmp` powyżej 80% (smoke `orca`) | Od HOM-848 (3 grudnia 2026); klony, cache i dysk od HOM-1356 (grudzień 2026) |
| CT 104 `homelab-npm-update.timer` | Codzienna aktualizacja narzędzi npm (Claude Code, Codex); po nowej wersji Claude Code `agent-eval` w Orce | Włączony 2026-11-07; ok. 05:45; pierwszy przebieg „Bez zmian” |
| CT 104 `homelab-repo-sync.timer` | Co 5 min `git pull` `main` w klonie `dev` i instalacja bramek z `origin/main` (HOM-80); nazwy jednostek od HOM-1556 | Włączony 2026-11-07 |
| `/usr/local/sbin/immich-pbs-backup` | Waliduje źródło, wysyła pxar, wykonuje prune (`keep-daily=14`, `keep-weekly=8`, `keep-monthly=12`; filmy i muzyka `keep-daily=7`, `keep-weekly=4`, [HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26)). Od [HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96) po Immichu wysyła też `/mnt/crucial/media` (filmy i muzyka) do `host/media-library-auto`; błąd mediów kończy usługę kodem 1. Od [HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105) przed mediami robi eksport Paperlessa i wysyła `/mnt/crucial/dokumenty` do `host/documents-auto`; błąd dokumentów nie pomija mediów, ale kończy usługę kodem 1. Do [HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92) sam czekał na `vzdump` i wyłączał ASUS-a, przez co przy każdym błędzie ASUS zostawał włączony | Sukces 2026-11-06: 836,555 GiB przetworzone, 195,47 MiB do backupu, 836,364 GiB ponownie użyte; ASUS wyłączony o 04:47 |
| `vzdump-check.timer` / `/usr/local/sbin/vzdump-check` | Odczyt wyniku **wszystkich** zadań `vzdump` od ostatniej 01:55 z historii PVE (`pvesh`), więc późniejszy udany przebieg nie ukrywa nieudanej nocy ([HOM-103](https://linear.app/pawel-linkshell-homelab/issue/HOM-103)); do tego błąd `wake-pbs-for-backup.service` tej nocy (ASUS nie wstał). Błąd lub ostrzeżenia któregoś zadania, brak zadania od 01:55, trwające zadanie albo błąd WoL = wpis `err` w dzienniku i usługa `failed`. Działa o 06:00 oraz po backupie Immicha (nakładka `ExecStopPost`, tylko dziennik). Niczego nie zmienia, nie wpływa na wyłączenie ASUS-a ([HOM-21](https://linear.app/pawel-linkshell-homelab/issue/HOM-21), [opis](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/vzdump-check/kod)) | Zainstalowany 2026-11-08; ręczny przebieg: `vzdump OK: zadanie z 2026-11-08 02:00, trwało 3 min 5 s` |
| `/usr/local/sbin/pbs-poweroff` | `ExecStopPost` usługi Immicha: czeka na koniec zadań `vzdump` (`wait-for-vzdump 7200`, maks. 2 h), potem ograniczone SSH wyłącza ASUS-a. Działa po sukcesie, po błędzie backupu i gdy backup się nie uruchomił. Trwający `vzdump` nie jest przerywany: po 2 h błąd, ASUS zostaje włączony. Błędy idą do dziennika z priorytetem `err`; w usłudze z prefiksem `-`, żeby po nim zawsze działał `vzdump-check` ([HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92)) | Wdrożony 2026-11-08 |
| `immich-library-backup.service.d/vzdump-order.conf` → `/usr/local/sbin/wait-for-vzdump` | `ExecStartPre`: przed backupem Immicha czeka na koniec zadania `vzdump` (co 2 s, maks. 10 min; po limicie backup Immicha jest pomijany, a `pbs-poweroff` i tak wyłącza ASUS-a). Rozpoznaje zadanie z harmonogramu (proces `task UPID:…:vzdump:…`) i ręczne `vzdump`. Do [HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92) szukał tylko `/usr/bin/vzdump`, więc zadania z harmonogramu nie widział i nie czekał | Od 2026-11-06; poprawka wdrożona 2026-11-08 ([HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92)); test na hoście: sztuczny proces `task UPID:…:vzdump:…` → limit czasu, kod 1 |
| `/etc/proxmox-backup/immich-backup.env` | Repozytorium i uwierzytelnianie PBS | Plik wrażliwy — **nigdy nie wklejać jego zawartości do dokumentacji ani czatu** |
| `/root/.ssh/pbs-poweroff-auto` | Klucz klienta Lenovo do ograniczonego wyłączenia ASUS-a | Klucz prywatny — nie wyświetlać, nie kopiować ani nie commitować |

#### Dane Immicha i skuteczność

| Pole | Ostatni znany wynik |
|---|---|
| Źródło | `/mnt/crucial/immich` na Lenovo; wcześniej około 837 GiB |
| Grupa PBS automatyczna | `host/immich-library-auto`; filmy i muzyka: `host/media-library-auto` ([HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96)); dokumenty: `host/documents-auto` ([HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105)); poczta: `host/mail-auto` ([HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123)); archiwum zdrowia: `host/zdrowie-auto` ([HOM-278](https://linear.app/pawel-linkshell-homelab/issue/HOM-278)); dysk sieciowy: `host/nas-auto` ([HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281)) |
| Ostatni rozmiar przetworzony (2026-11-06) | 836,555 GiB |
| Dane wymagające backupu w ostatnim przebiegu | 195,47 MiB |
| Dane ponownie użyte | 836,364 GiB (100,0%) |
| Czas ostatniego skanowania | około 46 min 52 s; skan obejmuje całą bibliotekę |
| Pierwszy przebieg (2026-11-05) | 835,901 GiB; 822,038 GiB do backupu; około 2 godz. 3 min |
| Zakończenie | 2026-11-06: `prune` utrzymał snapshot; brak aktywnego `vzdump`; ograniczone SSH wyłączyło ASUS-a o 04:47 |

Pierwszy ręczny snapshot `host/immich-library` i automatyczna grupa `host/immich-library-auto` są osobnymi grupami. Pierwszy nie miał poprzedniego manifestu, więc prawie cały zbiór musiał zostać wysłany. Kolejne przebiegi są przyrostowe na poziomie chunków, ale skan nadal czyta źródłowe pliki; dlatego ostatni backup przesłał niewiele danych, lecz trwał około 47 minut.

### Automatyzacje na ASUS PVE/PBS `pbs` — `192.168.51.14`

| Element | Rola | Ostatni znany stan |
|---|---|---|
| `/etc/systemd/system/wol-nic0.service` | Po starcie ustawia `ethtool -s nic0 wol g` | Włączona; `Wake-on: g`; WoL sprawdzony z Lenovo |
| `/etc/pve/priv/authorized_keys` | Wymuszone polecenie `asus-poweroff-po-iphone` ogranicza klucz Lenovo, tylko dla źródła `192.168.51.10` | Dodany przez użytkownika; samo użycie tego klucza wyłącza host |
| `update-report.timer` / `/usr/local/sbin/update-report` | Raport oczekujących aktualizacji do Homepage (HOM-42), 3 min po starcie i co godzinę; niczego nie instaluje | Zainstalowany 2026-11-07; raport z 13:28 dotarł (28 pakietów) |
| `iphone-kopia-noc.timer` / `/usr/local/sbin/iphone-kopia-noc` | Wieczorem, 3 min po starcie ASUS-a w oknie 20:30–23:00 ([HOM-1966](https://linear.app/pawel-linkshell-homelab/issue/HOM-1966)): prośba o kod w HA, kopia iPhone'a w CT 201 (próby do 22:30), potem pxar do PBS (grupa `host/iphone-auto`, 7/4/6) i poprawki w CT 201, na końcu wyłączenie ASUS-a przed 00:15, gdy PBS nic nie robi ([HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120), [`.ai/modules/iphone-kopia/kod`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/iphone-kopia/kod/README.md)) | Na ASUS-ie wersja nocna (odczyt 6 grudnia 2026 r., [HOM-1099](https://linear.app/pawel-linkshell-homelab/issue/HOM-1099)): timer aktywny, następny bieg 02:05; wersja wieczorna czeka na instalację, usługa nie uruchomiona od bieżącego startu ASUS-a (ten startuje co noc; [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120) notuje bieg o 02:05 z dwiema nieudanymi próbami z braku parowania); telefon sparowany 15 listopada 2026 r. wg HOM-120, 6 grudnia nie sprawdzany; pierwsza pełna kopia nie zapisana (kroki 7–12 otwarte), 23 listopada właściciel zdecydował o kopii wieczornej z powiadomieniem |
| `/usr/local/sbin/asus-poweroff-po-iphone` | Wymuszone polecenie klucza wyłączania z Lenovo: czeka na `iphone-kopia-noc` i na ręczną kopię w CT 201 ([HOM-1980](https://linear.app/pawel-linkshell-homelab/issue/HOM-1980)) najwyżej 90 min, potem `systemctl poweroff --no-block` | Krok 6 wykonany: `command=` podmienione (wg [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120), 22 listopada 2026 r.) |
| CT 201 `iphone-kopia` | `usbmuxd` (tylko kabel, [HOM-1980](https://linear.app/pawel-linkshell-homelab/issue/HOM-1980)), `idevicebackup2`; dane na WD12 `/mnt/datastore/wd12/iphone-kopia` | Działa (odczyt 6 grudnia 2026 r., [HOM-1099](https://linear.app/pawel-linkshell-homelab/issue/HOM-1099)): `running`, `onboot`, 2 rdzenie, 1 GiB RAM, dysk 8 GiB |
| PBS datastore `wd12` | Przechowuje backupy vzdump i Immicha | `/mnt/datastore/wd12`, ext4; USB WD 12 TB; UUID zaobserwowany `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5` |

### Tożsamości PBS i uprawnienia

| Tożsamość | Znane uprawnienie | Zasada |
|---|---|---|
| `immich-backup@pbs` | `DatastorePowerUser` na `/datastore/wd12`, propagacja włączona | Używana przez backup biblioteki |
| `immich-backup@pbs!lenovo-pve` | Token API; ACL pokazany w GUI | Wartości sekretu nie zapisujemy w repozytorium |

### Ręczne sprawdzenie stanu

Uruchamiaj te polecenia na **Lenovo PVE `pve` (`192.168.51.10`)**, o ile opis nie mówi inaczej:

| Co sprawdzić | Polecenie |
|---|---|
| Timery WoL i wyniku `vzdump` | `systemctl list-timers wake-pbs-for-backup.timer wake-asus-wieczor.timer vzdump-check.timer` |
| Zgodność plików z repo (CT 103) | `ssh pve-op deploy-diff nightly-backup` (wynik `same`) |
| Stan usług | `systemctl status wake-pbs-for-backup.service immich-library-backup.service --no-pager -l` |
| Logi z nocy | `journalctl -u wake-pbs-for-backup.service -u immich-library-backup.service -u vzdump-check.service --since today --no-pager` |
| Dostępność PBS z Lenovo | `timeout 2 bash -c 'echo > /dev/tcp/192.168.51.14/8007'` |
| Sprawdzenie montowania źródła | `mountpoint -q /mnt/crucial && test -d /mnt/crucial/immich` |
| Historia `vzdump` | PVE GUI → **pve** → **Historia zadań**; otwórz zadanie „Wykonywanie kopii zapasowej” i sprawdź `TASK OK` |
| Snapshoty Immicha | PBS GUI `https://192.168.51.14:8007` → **Datastore** → `wd12` → **Content** |
| Montowanie datastore / zadania PBS | PBS GUI → **Datastore** → `wd12`; sprawdź podsumowanie oraz zakładki z zadaniami |

Nie używaj klucza `/root/.ssh/pbs-poweroff-auto` do testowego logowania — jego celowo wymuszone polecenie wyłącza ASUS-a.

### Punkty do potwierdzenia

- [x] Timer WoL działa o `01:00` ([HOM-22](https://linear.app/pawel-linkshell-homelab/issue/HOM-22)).
- [x] PBS działa bezpośrednio na hoście ASUS PVE (`proxmox-backup-server` 4.2.8-1), nie jako gość ([HOM-23](https://linear.app/pawel-linkshell-homelab/issue/HOM-23)).
- [ ] Czy kolejne backupy Immicha kończą się powodzeniem po naprawie ACL?
- [ ] Czy istnieje aktualny, sprawdzony test odtwarzania VM/CT oraz plików Immicha? ([projekt w Linear](https://linear.app/pawel-linkshell-homelab/project/test-odtwarzania-backupow-145e02e5870f))
- [x] Retencja: rok wstecz dla VM/CT, zdjęć, dokumentów i poczty, miesiąc dla filmów i muzyki ([HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26))
- [ ] Jak pogodzić planowane gniazdko Aqara na zasilaczu ASUS-a z WoL (bez zasilacza ASUS się nie wybudza)? Patrz [ASUS — bateria](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md#bateria).
- [ ] Wszystkie kopie (WD12) leżą w tym samym mieszkaniu co oryginały — czy potrzebna kopia poza domem? Patrz [rekomendacja](README.md#kopia-poza-domem-zakres-szyfrowanie-rekomendacja) i projekt [Kopia poza domem](https://linear.app/pawel-linkshell-homelab/project/kopia-poza-domem-f1aeaed2e0e0) w Linear.

### Historia usuniętego celu lokalnego

Użytkownik usunął zadanie `crucial-backup`, widoczne archiwa oraz wpis storage `crucial-backup` w Lenovo PVE. Aktualnym celem backupów jest PBS `wd12`. Dysk Crucial pozostaje zamontowany jako `/mnt/crucial`, bo przechowuje bibliotekę Immicha.

<a id="incydent-lenovo-pbs-2026-11-06"></a>

### Incydent: niedostępność Lenovo PVE 2026-11-06

Lenovo PVE `pve` (`192.168.51.10`) nie odpowiadało na ping ani GUI. Użytkownik ręcznie wyłączył i uruchomił laptop ponownie; log potwierdza początek nowego rozruchu o 13:38:43. Zrzut Historii zadań pokazał poprawne zatrzymanie VM 100 i CT 101/102 około 13:36 oraz ich ponowne uruchomienie po restarcie.

Nowo dostarczony fragment logu z 13:34–13:35 pokazuje, że problem obejmował również łączność Lenovo poza samym PBS: `tailscaled` nie mógł zestawić połączeń HTTPS do wielu adresów Tailscale (`No route to host` / `network is unreachable`), nie łączył się z DERP w Warszawie, a zapytanie DNS do bramy `192.168.51.1:53` kończyło się timeoutem. Równocześnie `pvestatd` zgłaszał `No route to host` do PBS `192.168.51.14:8007`. To potwierdza awarię lub poważne zakłócenie łączności sieciowej hosta Lenovo, a nie tylko brak PBS. Konfiguracja pokazana później wskazuje, że fizycznym portem `vmbr0` jest USB Ethernet `enx6c1ff7d340ad`; `nic0` nie istnieje jako urządzenie (jest tylko nieużywanym wpisem `iface nic0 inet manual`). W logu nie ma jednoznacznego komunikatu o utracie linku tego portu.

ASUS/PBS został po nocnym backupie wyłączony automatycznie około 04:47. Jeśli nadal był wyłączony o 13:29, brak dostępu do `pbs-wd12` jest dodatkowym oczekiwanym objawem, lecz nie tłumaczy błędów DNS i dostępu Lenovo do zewnętrznych adresów.

Czerwony wpis `termproxy` (`client connection: 127.0.0.1:44436`, `error reading from pty: Input/output error (os error 5)`) dotyczy sesji konsoli webowej i nie jest przyczyną awarii sieci. Użytkownik potwierdził ręczne wyłączenie Lenovo. Logi z 13:36–13:38 pokazują zamykanie usług, VM/CT i interfejsów w ramach tego wyłączenia; są skutkiem tej czynności, nie dowodem na wcześniejszą przyczynę utraty łączności.

O 02:00 jądro zgłosiło `EXT4-fs (dm-10): write access unavailable, skipping orphan cleanup`. Jest to osobny sygnał dotyczący dostępu do zapisu na ext4 urządzenia device-mapper. Bez ustalenia, do jakiego woluminu mapuje się `dm-10`, nie można wiązać go z incydentem popołudniowym. Przy kolejnej kontroli sprawdź `lsblk -f` i `dmsetup ls --tree`; nie uruchamiaj `fsck` na zamontowanym systemie plików. Komunikaty o Bluetooth, SGX, MDS i podobnych funkcjach CPU pojawiające się podczas startu nie wskazują w tych logach na źródło utraty sieci.

Jeśli poprzedni boot journal nadal jest zachowany, w powłoce **Lenovo PVE `pve` (`192.168.51.10`)** zbierz szerszy kontekst:

```bash
journalctl --list-boots
journalctl -b -1 --since "2026-11-06 13:20" --until "2026-11-06 13:40" --no-pager
journalctl -k -b -1 --since "2026-11-06 13:20" --until "2026-11-06 13:40" --no-pager
```

Szukaj OOM, watchdog/hung task, błędów I/O/USB, utraty linku sieciowego, temperatur/MCE i błędów jądra. W udostępnionym wycinku widać wyłącznie wyłączanie portów veth VM/CT na `vmbr0` w trakcie ręcznego zamykania hosta — nie jest to fizyczny uplink. Interfejs uplink Lenovo to `enx6c1ff7d340ad`; `nic0` nie istnieje. Podczas kontroli po restarcie uplink był aktywny z prędkością 2500 Mb/s, full duplex, `Link detected: yes`, sterownikiem `r8152` i firmware `rtl8156b-2 v3 10/20/23`. Liczniki pokazywały 0 błędów RX/TX, 1518 dropped RX i 2 dropped TX; są to liczniki bieżącego rozruchu i same nie wskazują na przyczynę wcześniejszej awarii. WoL adaptera raportował `Wake-on: g`. W zachowanym wycinku poprzedniego rozruchu nie znaleziono wpisów dotyczących tego adaptera, `r8152`, USB ani zmian stanu linku. Jeśli `-b -1` nie jest dostępny, poprzedni rozruch nie został zachowany i nie da się wiarygodnie ustalić pierwotnej przyczyny z obecnych logów.

### Zasady IaC

Wersjonuj wyłącznie zweryfikowane skrypty, pliki systemd i konfigurację bez sekretów. Zanim repozytorium stanie się źródłem prawdy, porównaj je ze stanem na hostach. Do wdrażania konfiguracji użyj zarządzania konfiguracją (np. Ansible) z trybem kontrolnym. Tokeny, hasła i klucze prywatne przechowuj poza Git lub w zaszyfrowanym magazynie.
