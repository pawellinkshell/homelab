# vzdump-check — wynik nocnego vzdump

Skrypt na Lenovo (`pve`) sprawdza wynik nocnych zadań `vzdump` w historii zadań PVE i nocnego WoL ASUS-a ([HOM-21](https://linear.app/pawel-linkshell-homelab/issue/HOM-21), [HOM-103](https://linear.app/pawel-linkshell-homelab/issue/HOM-103)). Wcześniej skrypt Immicha (`/usr/local/sbin/immich-pbs-backup`) czekał tylko, aż proces `vzdump` zniknie. Nieudany backup VM/CT przechodził bez śladu w dzienniku. **Niczego nie zmienia** i nie wpływa na wyłączanie ASUS-a.

## Co sprawdza

`pvesh get /nodes/pve/tasks --typefilter vzdump --source all --limit 50`, a z tego **wszystkie** zadania `vzdump` od ostatniej 01:55 (budzenie ASUS-a od 01:00, błąd budzenia liczony od 00:55), także trwające ([HOM-103](https://linear.app/pawel-linkshell-homelab/issue/HOM-103)). Późniejszy udany przebieg, np. ręczny, nie ukrywa nieudanego zadania z tej samej nocy. Tak było 2026-11-09: zadanie 02:00 padło (`pbs-wd12`: No route to host), ręczne o 03:05 się udało, a stara wersja pokazała „vzdump OK”.

| Wynik zadań od 01:55 | Wpis w dzienniku | Kod wyjścia |
|---|---|---|
| wszystkie `OK` | `vzdump OK: zadanie z <data>, trwało …` (linia na zadanie) | 0 |
| któreś `WARNINGS: n`, reszta `OK` | `OSTRZEŻENIE vzdump: n z m zadań … nie zakończyło się OK; później udany przebieg z …` albo `brak późniejszego udanego przebiegu` (priorytet `warning`), potem lista wszystkich zadań tej nocy z liniami `ERROR`/`WARN` z logu | 1 |
| któreś z innym statusem (np. `job errors`) albo wciąż trwa | jak wyżej, ale `BŁĄD vzdump: …` (priorytet `err`), do 10 linii `ERROR`/`WARN` na zadanie | 1 |
| brak zadań od 01:55 | `BŁĄD vzdump: ostatnie zadanie jest z … — nocny vzdump się nie odbył` | 1 |
| `pvesh` nie działa | `BŁĄD vzdump-check: nie da się odczytać historii zadań PVE` | 2 |

Do tego wynik `wake-pbs-for-backup.service` (`systemctl show -p Result -p ExecMainStartTimestamp`). Gdy usługa ruszyła w tej nocy (od 00:55, budzenie startuje o 01:00) i zakończyła się błędem (ASUS nie wstał), pierwsza linia to `BŁĄD WoL: wake-pbs-for-backup.service z <data> zakończony „exit-code” …`, a kod wyjścia to 1, także przy udanym `vzdump`. Udany WoL nie dodaje linii.

Na końcu sprawdza zrzuty baz z tej nocy ([HOM-250](https://linear.app/pawel-linkshell-homelab/issue/HOM-250), skrypt `zrzuty-baz` w [`.ai/platform/services/nightly-backup/kod`](../../../../../.ai/platform/services/nightly-backup/kod/README.md)) w pliku `/mnt/crucial/zrzuty-stan/stan.json`. Gdy pliku nie ma, gdy zrzuty są sprzed ostatniej 01:55 albo któraś pozycja (sejf, Firefly, Spliit) ma błąd, dopisuje linię `BŁĄD zrzuty baz: …` i kończy się kodem 1, także przy udanym `vzdump`. Udane zrzuty dają jedną linię `zrzuty baz OK: …`.

Potem stan kopii poza domem ([HOM-251](https://linear.app/pawel-linkshell-homelab/issue/HOM-251), `kopia-poza-domem` w [`.ai/platform/services/nightly-backup/kod`](../../../../../.ai/platform/services/nightly-backup/kod/README.md)) z `/mnt/crucial/zrzuty-stan/poza-domem.json`. Błąd (kod 1, linia `BŁĄD kopia poza domem: …`): ostatni przebieg zakończony błędem albo brak udanej kopii od ponad 30 godzin. Bez błędu: brak stanu albo kopia jeszcze nieskonfigurowana (linia `OSTRZEŻENIE`, czeka na właściciela), pierwsze wysyłanie w toku lub przerwane limitem czasu (do 27 h od startu przebiegu), przebieg w toku przy udanej kopii sprzed mniej niż 54 h, nieczytelne pojedyncze pliki (`OSTRZEŻENIE`).

Na końcu dysk sieciowy CT 106 `nas` ([HOM-281](https://linear.app/pawel-linkshell-homelab/issue/HOM-281), `/mnt/szybki`), tylko gdy ma wpis w `/etc/fstab`. Błąd (kod 1): dysk niezamontowany, SMART nieczytelny, zdrowie inne niż `PASSED`, realokowane, oczekujące lub nieodczytywalne sektory albo nieudany ostatni test SMART (`BŁĄD dysk sieciowy …`); zajętość powyżej 85 % (`OSTRZEŻENIE dysk sieciowy zajęty …`, też kod 1, żeby było widać). Dobry stan daje linię `dysk sieciowy OK: …`.

## Kiedy działa

1. **Po backupie Immicha** — nakładka na `immich-library-backup.service` (`ExecStopPost=-…`). Uruchamia się po zakończeniu skryptu Immicha, czyli po końcu `vzdump` i po zleceniu wyłączenia ASUS-a. Wynik trafia do dziennika usługi Immicha. Znak `-` sprawia, że błąd `vzdump` nie oznacza backupu Immicha jako nieudanego.
2. **Codziennie o 06:00** — `vzdump-check.timer` (`Persistent=true`). Działa także wtedy, gdy hook `vzdump` w ogóle nie uruchomił backupu Immicha. Przy błędzie `vzdump-check.service` kończy się stanem `failed`. Po każdym uruchomieniu jednostka zapisuje krok `sprawdzenie` dla dziennika agentów (`kopia-zdarzenie` z [`nightly-backup`](../../../../../.ai/platform/services/nightly-backup/kod/README.md#zdarzenia-kroków-dla-dziennika-hom-386), HOM-386).

Na Homepage kafelek **Kopie zapasowe → Ostatni vzdump** (API PVE, pole „Wynik”) pokazuje tylko ostatnie zadanie. Nieudane wcześniejsze zadanie z tej samej nocy widać tylko w dzienniku `vzdump-check` (zmiana kafelka poza zakresem HOM-103).

## Pliki

| Plik w repo | Na hoście |
|---|---|
| `vzdump-check` | `/usr/local/sbin/vzdump-check` (0755) |
| `vzdump-check.service` | `/etc/systemd/system/vzdump-check.service` (oneshot) |
| `vzdump-check.timer` | `/etc/systemd/system/vzdump-check.timer` (06:00) |
| `immich-library-backup-vzdump-check.conf` | `/etc/systemd/system/immich-library-backup.service.d/vzdump-check.conf` |

## Instalacja

Po merge'u: `ssh pve-op deploy vzdump-check` według [`manifest.json`](manifest.json). Wymaga polityki `pve-op` z `vzdump-check` na liście `[deploy]` (ten sam PR) — politykę instaluje właściciel ([opis](../../../../../docs/pve-op.md#kopia-i-aktualizacje)).

Do tego czasu ręcznie na `pve` jako root (właściciel), z klonu repo na `origin/main`:

```bash
cd .ai/platform/services/vzdump-check/kod
install -m 0755 vzdump-check /usr/local/sbin/vzdump-check
install -m 0644 vzdump-check.service vzdump-check.timer /etc/systemd/system/
install -d -m 0755 /etc/systemd/system/immich-library-backup.service.d
install -m 0644 immich-library-backup-vzdump-check.conf /etc/systemd/system/immich-library-backup.service.d/vzdump-check.conf
systemctl daemon-reload && systemctl enable --now vzdump-check.timer
systemctl start vzdump-check.service; journalctl -u vzdump-check -n 5 -o cat
```

## Sprawdzenie

```bash
ssh pve-op status pve vzdump-check.service
ssh pve-op logs pve vzdump-check.service --since 1d
ssh pve-op logs pve immich-library-backup.service --since 1d   # linia „vzdump OK …” na końcu
```

Testy: `python3 .ai/platform/services/vzdump-check/kod/test_vzdump_check.py`.

## Kopia i aktualizacje

Stanu nie ma (tylko dziennik), więc kopii nie potrzeba. Skrypt używa `pvesh` i Pythona z systemu hosta; aktualizują się z hostem `pve` w oknie serwisowym ([Aktualizacje](../../../standards/updates/kod/README.md)). Nowa wersja skryptu: PR i `ssh pve-op deploy vzdump-check`.
