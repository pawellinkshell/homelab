# vzdump-check — wynik nocnego vzdump

Skrypt na Lenovo (`pve`) sprawdza wynik ostatniego zadania `vzdump` w historii zadań PVE ([HOM-21](https://linear.app/pawel-linkshell-homelab/issue/HOM-21)). Wcześniej skrypt Immicha (`/usr/local/sbin/immich-pbs-backup`) czekał tylko, aż proces `vzdump` zniknie. Nieudany backup VM/CT przechodził bez śladu w dzienniku. **Niczego nie zmienia** i nie wpływa na wyłączanie ASUS-a.

## Co sprawdza

`pvesh get /nodes/pve/tasks --typefilter vzdump --source all --limit 1`, czyli ostatnie zadanie `vzdump` (także trwające):

| Wynik | Wpis w dzienniku | Kod wyjścia |
|---|---|---|
| `OK`, start nie starszy niż 26 h | `vzdump OK: zadanie z <data>, trwało …` | 0 |
| `WARNINGS: n` | `OSTRZEŻENIE vzdump: …` (priorytet `warning`) i linie `ERROR`/`WARN` z logu zadania | 1 |
| inny status (np. `job errors`) | `BŁĄD vzdump: …` (priorytet `err`) i do 10 linii `ERROR`/`WARN` z logu zadania | 1 |
| zadanie wciąż trwa | `BŁĄD vzdump: zadanie z … wciąż trwa` | 1 |
| ostatnie zadanie starsze niż 26 h albo brak zadań | `BŁĄD vzdump: … nocny vzdump się nie odbył` | 1 |
| `pvesh` nie działa | `BŁĄD vzdump-check: nie da się odczytać historii zadań PVE` | 2 |

## Kiedy działa

1. **Po backupie Immicha** — nakładka na `immich-library-backup.service` (`ExecStopPost=-…`). Uruchamia się po zakończeniu skryptu Immicha, czyli po końcu `vzdump` i po zleceniu wyłączenia ASUS-a. Wynik trafia do dziennika usługi Immicha. Znak `-` sprawia, że błąd `vzdump` nie oznacza backupu Immicha jako nieudanego.
2. **Codziennie o 06:00** — `vzdump-check.timer` (`Persistent=true`). Działa także wtedy, gdy hook `vzdump` w ogóle nie uruchomił backupu Immicha. Przy błędzie `vzdump-check.service` kończy się stanem `failed`.

Na Homepage wynik pokazuje kafelek **Kopie zapasowe → Ostatni vzdump** (API PVE, pole „Wynik”).

## Pliki

| Plik w repo | Na hoście |
|---|---|
| `vzdump-check` | `/usr/local/sbin/vzdump-check` (0755) |
| `vzdump-check.service` | `/etc/systemd/system/vzdump-check.service` (oneshot) |
| `vzdump-check.timer` | `/etc/systemd/system/vzdump-check.timer` (06:00) |
| `immich-library-backup-vzdump-check.conf` | `/etc/systemd/system/immich-library-backup.service.d/vzdump-check.conf` |

## Instalacja

Po merge'u: `ssh pve-op deploy vzdump-check` według [`manifest.json`](manifest.json). Wymaga polityki `pve-op` z `vzdump-check` na liście `[deploy]` (ten sam PR) — politykę instaluje właściciel ([opis](../../docs/pve-op.md#kopia-i-aktualizacje)).

Do tego czasu ręcznie na `pve` jako root (właściciel), z klonu repo na `origin/main`:

```bash
cd deploy/vzdump-check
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

Testy: `python3 deploy/vzdump-check/test_vzdump_check.py`.

## Kopia i aktualizacje

Stanu nie ma (tylko dziennik), więc kopii nie potrzeba. Skrypt używa `pvesh` i Pythona z systemu hosta; aktualizują się z hostem `pve` w oknie serwisowym ([Aktualizacje](../../docs/aktualizacje.md)). Nowa wersja skryptu: PR i `ssh pve-op deploy vzdump-check`.
