# nightly-backup: nocny backup na Lenovo (`pve`)

Skrypty i jednostki systemd, które co noc budzą ASUS-a, po `vzdump` robią backup biblioteki Immicha do PBS i na końcu wyłączają ASUS-a ([HOM-92](https://linear.app/pawel-linkshell-homelab/issue/HOM-92)). Do HOM-92 istniały tylko na hoście. Przebieg i stan: [spis automatyzacji](../../../../../docs/automation-inventory.md#backup-immicha).

Sprawdzanie wyniku `vzdump` to osobny komponent: [`.ai/platform/services/vzdump-check/kod`](../../vzdump-check/kod/README.md) (własna nakładka `vzdump-check.conf` na tę samą usługę).

## Przebieg

```text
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
| `immich-after-vzdump` | `/usr/local/sbin/immich-after-vzdump` (hook) | `0700` |
| `vaultwarden-db-backup` | `/usr/local/sbin/vaultwarden-db-backup` (spójna kopia bazy sejfu przed `vzdump`, [Sejf: kopia i dostęp awaryjny](../../vaultwarden/kod/README.md#sejf-awaryjnie)) | `0700` |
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

- `/etc/proxmox-backup/immich-backup.env` (`PBS_REPOSITORY`, dane logowania PBS) i `/root/.ssh/pbs-poweroff-auto` (klucz z wymuszonym poleceniem `poweroff` na ASUS-ie). Sekrety; nigdy ich nie wyświetlaj.
- `/etc/vzdump.conf`: jedyna aktywna linia `script: /usr/local/sbin/immich-after-vzdump`.
- `/etc/kopia-poza-domem/haslo` (hasło restica) i `/etc/kopia-poza-domem/rclone.conf` (token Google Drive): tworzy właściciel ([konfiguracja](../../../../../docs/kopia-poza-domem.md#konfiguracja-wlasciciel)), root `600`. Sekrety; nigdy ich nie wyświetlaj.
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

Usługi są jednorazowe, więc nic nie jest restartowane; timery `wake-pbs-for-backup`, `kopia-poza-domem` i `kopia-poza-domem-narzedzia` zostają włączone. Ten ostatni 10 minut po włączeniu instaluje restic i rclone. Komponent musi być na liście `[deploy]` w `/etc/pve-op/policy.toml` na hoście (polityka `pve-op` jest instalowana osobno, poziom 3).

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

Bez podanego wyniku skrypt bierze go z systemd (`SERVICE_RESULT`: `success` → ok, `timeout` → przerwane, inne → blad). Pole `noc` to data początku nocy: czas minus 45 min (budzenie rusza o 01:00), a dla `poza-domem` minus 1 h 45 min, więc kopia poza domem kończąca się o 01:30 zostaje w swojej nocy. Skrypt nigdy nie psuje kroku: błąd to linia w dzienniku systemd i kod 0; bez zamontowanego Crucial nic nie zapisuje (brak kroku to sygnał). Plik czyta z CT 103 `scripts/agent/zdarzenia-hostow` (przez `ssh docker`), sprawdza komplet kroków i przy braku albo błędzie zakłada zadanie: [agent-handoff.md](../../../../../docs/agent-handoff.md#wdrożenia-i-nocna-kopia-w-dzienniku-hom-386). Wdrożyć najpierw `nightly-backup`, potem `vzdump-check` (jego jednostka woła `kopia-zdarzenie`; brak pliku jest ignorowany).

## Listy kopii z `module.yaml` ([HOM-1031](https://linear.app/pawel-linkshell-homelab/issue/HOM-1031))

Wpisy kopii należące do modułów (grupy PBS, foldery kopii poza domem, zrzuty baz Firefly i Spliit) są w `module.yaml` modułu. `python3 scripts/okf/module_contracts.py --write` generuje z nich `moduly.json`, który czytają `immich-pbs-backup`, `zrzuty-baz` i `kopia-poza-domem`; plik nie jest edytowany ręcznie. W skryptach zostają: sejf (`zrzuty-baz`), grupy `nas-auto` i `media-library-auto` (`immich-pbs-backup`) oraz źródło `zrzuty` (`kopia-poza-domem`). Brak albo błąd pliku danych kończy skrypt błędem, bez częściowej kopii (`zrzuty-baz` i `kopia-poza-domem` zapisują stan `blad`). Komunikaty kopii modułów w dzienniku `immich-library-backup.service` mają postać `Kopia <id> i retencja zakończone.` i `BŁĄD: kopia <id> (<folder>) nie powiodła się.`

## Testy

`python3 .ai/platform/services/nightly-backup/kod/test_nightly_backup.py`: wzorzec procesu `vzdump` (zadanie z harmonogramu, ręczne, bez fałszywych trafień na `vzdump-check` i `wait-for-vzdump`), limit czasu `wait-for-vzdump`, fazy hooka (`job-start` → kopia Vaultwardena, której błąd nie zatrzymuje `vzdump`), kopia Vaultwardena (przeniesienie do `kopie/`, prawa, retencja, błąd przy pustej bazie i nieoczekiwanym wyniku CLI), zrzuty baz (komplet plików, prawa 700/600, retencja, stara kopia sejfu, błąd `pg_dump`, plik bez nagłówka `PGDMP`, niezgodna suma po `pct pull`, CT 101 niedostępny), powiązanie `ExecStopPost`, składnia bash, brak sekretów, backup mediów po Immichu (pusty folder pominięty, błąd = kod 1), dokładna kolejność wywołań `backup`/`prune`, `required` i `before`, źródła i wykluczenia restic, brak pliku danych = błąd, kopia poza domem z udawanym resticiem (brak konfiguracji to nie błąd, hasło z prawami innymi niż 600 odrzucone, niezamontowany albo pusty Crucial = błąd, brak repozytorium, limit pasma i wykluczenia w poleceniu, niedzielny `prune` i `check`, nieczytelne pliki = ostrzeżenie, błąd nie kasuje daty ostatniej udanej kopii, instalacja narzędzi tylko przy zgodnej sumie, aktualizacja przez `self-update`, koniec przed 01:55).

`python3 scripts/agent/test_zdarzenia_hostow.py`: `kopia-zdarzenie` (granica nocy, wynik z systemd, prawa 644, nigdy kod błędu), podpięcie w jednostkach i hooku.

`python3 .ai/platform/services/nightly-backup/kod/test_asus_zasilanie.py`: przyciski ASUS-a (HOM-272) — zlecenie odebrane i usunięte, stare (> 2 min), nieznane i uszkodzone odrzucone, „Włącz” gdy ASUS już działa, udane i nieudane budzenie, „Wyłącz” gdy już wyłączony, przez `pve-op asus-poweroff`, odmowa pve-op po polsku (okno kopii, zadanie PBS), PBS nadal odpowiada po wyłączeniu.

## Zrzuty baz przed kopią poza domem (HOM-250)

Baza sejfu leży na dysku CT 109 (od HOM-370), Firefly i Spliit na dysku CT 101, więc w kopii są tylko jako część obrazu `vzdump`. Kopia poza domem ([Kopia poza domem](../../../../../docs/kopia-poza-domem.md), restic w [HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251)) wysyła pliki z Cruciala, dlatego `zrzuty-baz` co noc odkłada je tam jako zwykłe pliki. Działa w hooku `job-start`, zaraz po `vaultwarden-db-backup`; błąd nie zatrzymuje `vzdump` (limit 15 min).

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

Odtworzenie bazy z zrzutu: [Kopia poza domem → Odtworzenie baz](../../../../../docs/kopia-poza-domem.md#odtworzenie-baz-z-zrzutow).

## Kopia poza domem (HOM-251)

Plan, ustawienia na start, konfiguracja właściciela i odtworzenie: [Kopia poza domem](../../../../../docs/kopia-poza-domem.md#wysylka). Tu tylko technika.

- `kopia-poza-domem.timer` o 05:00 uruchamia `kopia-poza-domem nocna`: sprawdza narzędzia, pliki z sekretami (root, `600`, niepuste; ich brak = stan `brak-konfiguracji`, kod 0), czy `/mnt/crucial` jest zamontowany i źródła niepuste (inaczej puste snapshoty wypchnęłyby prawdziwe z retencji), czeka do 60 min, aż skończy się `immich-library-backup.service`, potem `restic cat config` (kod 10 = brak repozytorium, stan `brak-repozytorium`, kod 0), `restic unlock` (tylko stare blokady), `restic backup --json` z `--limit-upload`, `-o rclone.connections=2` i rclone `--bwlimit <limit>k:off --tpslimit 8 --drive-chunk-size 32M --low-level-retries 20` (mniej i większe żądania do Drive: HTTP 500 15.11 i 16.11), `restic forget` (7/4/12, tag `nocna`), w niedzielę z `--prune` i `restic check --read-data-subset=0.5%`.
- Usługa ma `TimeoutStartSec=20h30min` (`RuntimeMaxSec` nie działa przy `Type=oneshot`, systemd go pomijał): o ok. 01:30 systemd wysyła SIGTERM tylko do skryptu (`KillMode=mixed`), skrypt przekazuje SIGINT resticowi (zapisuje indeks) i zapisuje stan `przerwane`. Skrypt kończy się kodem 0, ale systemd zapisuje jednostkę jako `failed (timeout)`; przy pierwszym wysyłaniu to normalne, liczy się stan w `poza-domem.json`.
- Nieudana próba `restic backup` zapisuje w dzienniku linie `przyczyna: …`: pierwsze różne błędy `ERROR` z rclone (bez anulowanych wysyłek i adresów sesji). Restic podaje tylko „HTTP 500”, a prawdziwy błąd Drive (np. `rateLimitExceeded`) jest na początku jego wyjścia. Pierwsza przyczyna trafia też do `opis` w stanie.
- Kody: 0 OK, nieskonfigurowana albo przerwana; 1 błąd; 3 snapshot jest, ale część plików była nieczytelna (`SuccessExitStatus=3`, stan `ostrzezenie`).
- Stan bez sekretów `/mnt/crucial/zrzuty-stan/poza-domem.json` (`644`, ten sam katalog co zrzuty, więc Homepage czyta go przez istniejące montowanie): `wynik` (`ok`, `ostrzezenie`, `blad`, `w-toku`, `przerwane`, `brak-konfiguracji`, `brak-repozytorium`), `opis`, `start`, `ts`, `ostatni_sukces`, `snapshot`, `dodane_bajty`, `przetworzone_bajty`, `postep` (co 10 min w trakcie), `przeglad`, `limit_kib`, `repozytorium`. Wersje narzędzi: `poza-domem-narzedzia.json`. Czytają je kafelek **Kopia poza domem** (`hoststats` `/api/poza-domem`) i `vzdump-check`.
- `kopia-poza-domem narzedzia`: gdy `restic`/`rclone` nie ma w `/usr/local/bin`, pobiera przypiętą wersję (`PINS` w skrypcie) i instaluje ją tylko przy zgodnej sumie SHA256; gdy są, uruchamia `restic self-update` i `rclone selfupdate` (oba sprawdzają podpis wydania).
- Ręcznie na `pve` (poza 01:55–05:00): `systemctl start --no-block kopia-poza-domem.service`, stan: `kopia-poza-domem stan`.

## Kopia i aktualizacje

Kopia: pliki są w repo; host `pve` nie jest w `vzdump`. Aktualizacje: `bash`, `proxmox-backup-client` i `python3` (także `sqlite3` w `zrzuty-baz`) przychodzą z aktualizacjami hosta `pve` ([Aktualizacje](../../../../../docs/aktualizacje.md)); nowa wersja skryptów = PR i `pve-op deploy nightly-backup`. `pg_dump` i `pg_restore` pochodzą z obrazu `postgres` w stosach Firefly i Spliit, więc zawsze pasują do wersji bazy i aktualizują się z nim (Renovate). Nowych programów `zrzuty-baz` nie instaluje. `restic` i `rclone` (kopia poza domem) aktualizuje co sobotę `kopia-poza-domem-narzedzia.timer`, opis wyżej.

## Dokumenty (HOM-105)

Po Immichu, a przed filmami i muzyką, skrypt robi świeży eksport Paperless-ngx (`document_exporter ../export --delete --no-thumbnail`, przez `pct exec 101`, limit 30 min) do `/mnt/crucial/dokumenty/eksport`, a potem wysyła cały `/mnt/crucial/dokumenty` do grupy `host/documents-auto`. Eksport (oryginały, archiwalne PDF-y i `manifest.json`) da się odtworzyć poleceniem `document_importer` także w nowej instalacji, bez bazy z `vzdump`. Błąd eksportu nie wstrzymuje kopii folderu, ale kończy usługę kodem 1. Retencja dłuższa niż dla mediów (`keep-daily=14`, `keep-weekly=8`, `keep-monthly=12`), bo pomyłkę w dokumentach można zauważyć po tygodniach; PBS deduplikuje, więc koszt miejsca jest mały.
