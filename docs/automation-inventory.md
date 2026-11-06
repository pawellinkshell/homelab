# Spis automatyzacji homelabu

> **Stan na:** 5 listopada 2026 r.  
> Opracowano z udostępnionych logów, poleceń i zrzutów ekranu. To nie jest aktualny odczyt hostów. Statusy poniżej oznaczają „ostatnio potwierdzony”, a nie gwarancję bieżącego działania.

## Indeks operacyjny

| Cel | Gdzie szukać |
|---|---|
| Wybudzić host kopii | Lenovo `pve` (`192.168.51.10`): `/usr/local/sbin/wake-pbs-for-backup` |
| Sprawdzić, kiedy ma się wybudzić ASUS | Lenovo: `wake-pbs-for-backup.timer` |
| Uruchomić backup Immicha | Lenovo: `immich-library-backup.timer` → `immich-library-backup.service` |
| Sprawdzić połączenie do PBS | Lenovo: `/etc/proxmox-backup/immich-backup.env` — **nie wyświetlać**, zawiera dane wrażliwe |
| Ustawić WoL po starcie ASUS-a | ASUS `pbs` (`192.168.51.14`): `/etc/systemd/system/wol-nic0.service` |
| Zobaczyć cel wszystkich kopii | ASUS PBS: datastore `wd12`, `/mnt/datastore/wd12` |
| Otworzyć gotowe notatki | [Panel homelabu](index.md) |

## Schemat wykonania

```mermaid
sequenceDiagram
    participant T as Timer WoL — Lenovo pve
    participant L as Lenovo PVE 192.168.51.10
    participant A as ASUS PVE pbs 192.168.51.14
    participant D as PBS datastore wd12
    T->>L: 01:45 — ostatnia potwierdzona godzina
    L->>A: WoL na MAC 10:c3:7b:1b:fa:6a
    L->>A: Sprawdza dostępność portu PBS 8007
    L->>D: 02:00 — vzdump VM 100, CT 101, CT 102
    L->>D: 04:00 — pxar biblioteki Immich
    L->>L: Prune keep-last=7, czeka na zakończenie vzdump
    L->>A: Ograniczone SSH: poweroff po sukcesie
```

### Kolejność przebiegu i warunki zakończenia

```mermaid
flowchart TD
    A[01:45: timer WoL na Lenovo] --> B[Lenovo wysyła pakiet WoL do ASUS-a]
    B --> C{PBS odpowiada na 192.168.51.14:8007?}
    C -- nie --> D[Powtarzaj WoL i sprawdzanie, maks. 15 minut]
    D --> C
    C -- tak --> E[02:00: vzdump VM 100, CT 101 i CT 102 do PBS wd12]
    E --> F[04:00: usługa Immich sprawdza montowanie i niepuste źródło]
    F --> G{Źródło poprawne?}
    G -- nie --> H[Usługa kończy się błędem, automatyczne SSH poweroff nie następuje]
    G -- tak --> I[proxmox-backup-client wysyła pxar do host/immich-library-auto]
    I --> J{Backup zakończony?}
    J -- nie --> H
    J -- tak --> K[Prune grupy Immich: keep-last=7]
    K --> L{Prune zakończony?}
    L -- nie --> H
    L -- tak --> M[Czekaj na brak aktywnych procesów vzdump, limit 2 godziny]
    M --> N{Proces vzdump zniknął w limicie?}
    N -- nie --> O[Usługa zgłasza błąd, ASUS pozostaje włączony]
    N -- tak --> P[Ograniczone SSH z Lenovo zleca ASUS-owi poweroff]
```

```text
01:45  Lenovo wysyła WoL do ASUS-a
  |
  +--> co 30 s ponawia WoL i sprawdza port PBS 8007 (maks. 15 min)
  |
  v
02:00  vzdump VM 100 + CT 101 + CT 102 --> PBS wd12
  +--> wynik sprawdź osobno w historii zadań PVE
  +--> backup CT 101 nie zawiera bind mountu Crucial
  |
  v
04:00  Immich: sprawdź /mnt/crucial/immich --> backup pxar do wd12
  |
  +--> prune host/immich-library-auto, keep-last=7
  |
  +--> czekaj na koniec vzdump (maks. 2 h)
  |
  +--> po sukcesie backupu/prune i braku aktywnego vzdump: SSH poweroff ASUS-a
  |
  +--> jeśli krok zawiedzie lub minie limit: błąd; automatyczne wyłączenie nie następuje
```

Godzina `01:45` jest ostatnią potwierdzoną konfiguracją timera WoL; zmiana na `01:55` nie została potwierdzona. Skrypt Immicha sprawdza, czy proces `vzdump` nadal działa, ale **nie potwierdza wyniku wcześniejszego zadania `vzdump`**. Sukces tych kopii trzeba sprawdzać osobno w historii zadań PVE. Diagram opisuje kolejność usług, a nie gwarancję sukcesu.

## Automatyzacje na Lenovo PVE `pve` — `192.168.51.10`

### Wybudzanie ASUS-a

| Element | Rola | Ostatni znany stan |
|---|---|---|
| `/usr/local/sbin/wake-pbs-for-backup` | Wysyła WoL do ASUS-a, ponawia pakiety i czeka do 15 minut na dostępność PBS | Sukces 2026-11-05: PBS odpowiedział około 01:46 po uruchomieniu timera o 01:45 |
| `wake-pbs-for-backup.service` | Uruchamia skrypt WoL jako usługę jednorazową | Zakończyła się z `SUCCESS` |
| `wake-pbs-for-backup.timer` | Harmonogram wybudzania hosta kopii | Włączony; ostatnia potwierdzona godzina `01:45`; sprawdź, czy później zmieniono na `01:55` |

Adresy używane przez skrypt WoL — każdy cel jest osobnym wierszem:

| Rola | Host / interfejs | Adres |
|---|---|---|
| Interfejs źródłowy | Lenovo `pve` | `192.168.51.10` |
| Pakiet WoL | Broadcast sieci lokalnej, UDP `9` | `192.168.51.255` |
| Sprawdzenie gotowości PBS, TCP `8007` | ASUS `pbs` | `192.168.51.14` |

### Backupy i wyłączanie { #backup-immicha }

| Element | Rola | Ostatni znany stan |
|---|---|---|
| Zadanie `vzdump` PVE | Codzienny backup VM/CT do storage `pbs-wd12`, datastore PBS `wd12` | 02:00, `keep-last=7`; uruchomienie 2026-11-05 zakończyło się `TASK OK` dla 100, 101 i 102 |
| `immich-library-backup.timer` | Codzienny harmonogram backupu biblioteki Immicha | Włączony na 04:00 |
| `immich-library-backup.service` | Usługa systemd uruchamiająca skrypt Immicha | Używa env file i skryptu poniżej |
| `/usr/local/sbin/immich-pbs-backup` | Waliduje źródło, wysyła pxar, wykonuje prune `keep-last=7`, czeka na `vzdump` (do 2 h), a następnie zleca wyłączenie ASUS-a | Sukces dla ręcznego ponowienia 2026-11-05; ASUS wyłączony po zakończeniu |
| `/etc/proxmox-backup/immich-backup.env` | Repozytorium i uwierzytelnianie PBS | Plik wrażliwy — **nigdy nie wklejać jego zawartości do dokumentacji ani czatu** |
| `/root/.ssh/pbs-poweroff-auto` | Klucz klienta Lenovo do ograniczonego wyłączenia ASUS-a | Klucz prywatny — nie wyświetlać, nie kopiować ani nie commitować |

### Dane Immicha i skuteczność

| Pole | Ostatni znany wynik |
|---|---|
| Źródło | `/mnt/crucial/immich` na Lenovo; wcześniej około 837 GiB |
| Grupa PBS automatyczna | `host/immich-library-auto` |
| Rozmiar przetworzony | około 835,9 GiB |
| Przesłane dane | 822,038 GiB |
| Ponownie użyte dane | 13,862 GiB (1,7%) |
| Po kompresji | około 807,316 GiB |
| Średnia szybkość | około 113,699 MiB/s |
| Czas | około 2 godz. 3 min backupu; usługa zakończyła się około 2 godz. 12 min po oczekiwaniu/pozostałych czynnościach |
| Zakończenie | `prune` utrzymał snapshot; brak aktywnego `vzdump`; ograniczone SSH wyłączyło ASUS-a |

Pierwszy ręczny snapshot `host/immich-library` i automatyczna grupa `host/immich-library-auto` są osobnymi grupami. Pierwszy nie miał poprzedniego manifestu, więc prawie cały zbiór musiał zostać wysłany. Backupy kolejnych przebiegów są przyrostowe na poziomie chunków, ale skan nadal czyta źródłowe pliki.

## Automatyzacje na ASUS PVE/PBS `pbs` — `192.168.51.14`

| Element | Rola | Ostatni znany stan |
|---|---|---|
| `/etc/systemd/system/wol-nic0.service` | Po starcie ustawia `ethtool -s nic0 wol g` | Włączona; `Wake-on: g`; WoL sprawdzony z Lenovo |
| `/root/.ssh/authorized_keys` | Wymuszony skrypt/polecenie ogranicza klucz Lenovo do `systemctl poweroff --no-block`, tylko dla źródła `192.168.51.10` | Dodany przez użytkownika; samo użycie tego klucza wyłącza host |
| PBS datastore `wd12` | Przechowuje backupy vzdump i Immicha | `/mnt/datastore/wd12`, ext4; USB WD 12 TB; UUID zaobserwowany `04961f83-ef3e-4668-b3f3-b5a3a0ea7fa5` |

## Tożsamości PBS i uprawnienia

| Tożsamość | Znane uprawnienie | Zasada |
|---|---|---|
| `immich-backup@pbs` | `DatastorePowerUser` na `/datastore/wd12`, propagacja włączona | Używana przez backup biblioteki |
| `immich-backup@pbs!lenovo-pve` | Token API; ACL pokazany w GUI | Wartości sekretu nie zapisujemy w repozytorium |

## Ręczne sprawdzenie stanu

Uruchamiaj te polecenia na **Lenovo PVE `pve` (`192.168.51.10`)**, o ile opis nie mówi inaczej:

| Co sprawdzić | Polecenie |
|---|---|
| Timery WoL i Immicha | `systemctl list-timers wake-pbs-for-backup.timer immich-library-backup.timer` |
| Stan usług | `systemctl status wake-pbs-for-backup.service immich-library-backup.service --no-pager -l` |
| Logi z nocy | `journalctl -u wake-pbs-for-backup.service -u immich-library-backup.service --since today --no-pager` |
| Dostępność PBS z Lenovo | `timeout 2 bash -c 'echo > /dev/tcp/192.168.51.14/8007'` |
| Sprawdzenie montowania źródła | `mountpoint -q /mnt/crucial && test -d /mnt/crucial/immich` |
| Historia `vzdump` | PVE GUI → **pve** → **Historia zadań**; otwórz zadanie „Wykonywanie kopii zapasowej” i sprawdź `TASK OK` |
| Snapshoty Immicha | PBS GUI `https://192.168.51.14:8007` → **Datastore** → `wd12` → **Content** |
| Montowanie datastore / zadania PBS | PBS GUI → **Datastore** → `wd12`; sprawdź podsumowanie oraz zakładki z zadaniami |

Nie używaj klucza `/root/.ssh/pbs-poweroff-auto` do testowego logowania — jego celowo wymuszone polecenie wyłącza ASUS-a.

## Punkty do potwierdzenia

- [ ] Czy timer WoL jest nadal na `01:45`, czy zastosowano `01:55`? ([HOM-22](https://linear.app/pawel-linkshell-homelab/issue/HOM-22))
- [ ] Czy PBS działa bezpośrednio na hoście ASUS PVE, czy jako maszyna gościa? ([HOM-23](https://linear.app/pawel-linkshell-homelab/issue/HOM-23))
- [ ] Czy kolejne backupy Immicha kończą się powodzeniem po naprawie ACL?
- [ ] Czy istnieje aktualny, sprawdzony test odtwarzania VM/CT oraz plików Immicha? ([projekt w Linear](https://linear.app/pawel-linkshell-homelab/project/test-odtwarzania-backupow-145e02e5870f))
- [ ] Czy retencja `keep-last=7` odpowiada oczekiwanemu okresowi ochrony danych? ([HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26))
- [ ] Jak pogodzić planowane gniazdko Aqara na zasilaczu ASUS-a z WoL (bez zasilacza ASUS się nie wybudza)? Patrz [ASUS — bateria](asus-pve-pbs.md#bateria).
- [ ] Wszystkie kopie (WD12) leżą w tym samym mieszkaniu co oryginały — czy potrzebna kopia poza domem? Patrz projekt [Kopia poza domem](https://linear.app/pawel-linkshell-homelab/project/kopia-poza-domem-f1aeaed2e0e0) w Linear.

## Historia usuniętego celu lokalnego

Użytkownik usunął zadanie `crucial-backup`, widoczne archiwa oraz wpis storage `crucial-backup` w Lenovo PVE. Aktualnym celem backupów jest PBS `wd12`. Dysk Crucial pozostaje zamontowany jako `/mnt/crucial`, bo przechowuje bibliotekę Immicha.

## Zasady IaC

Wersjonuj wyłącznie zweryfikowane skrypty, pliki systemd i konfigurację bez sekretów. Zanim repozytorium stanie się źródłem prawdy, porównaj je ze stanem na hostach. Do wdrażania konfiguracji użyj zarządzania konfiguracją (np. Ansible) z trybem kontrolnym. Tokeny, hasła i klucze prywatne przechowuj poza Git lub w zaszyfrowanym magazynie.
