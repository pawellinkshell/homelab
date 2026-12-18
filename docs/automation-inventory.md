# Spis automatyzacji homelabu

> **Stan na:** 6 listopada 2026 r.
> Opracowano z udostępnionych logów, poleceń i zrzutów ekranu. To nie jest aktualny odczyt hostów. Statusy poniżej oznaczają „ostatnio potwierdzony”, a nie gwarancję bieżącego działania.

## Indeks operacyjny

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
| Wyłączyć auto-merge PR agenta | CT 103, konto `claude`: `touch ~/.config/homelab/automerge-disabled` ([opis](pr-review.md)) |
| Wyłączyć testy regresji agentów | Cotygodniowe i po aktualizacji Claude Code: `wlaczona: false` przy `homelab/agent-eval` w `.ai/orca/automatyzacje.yaml`, przez PR, potem `automatyzacje apply` ([opis](agent-eval.md)) |
| Wyłączyć przekazywanie pracy do nowej sesji agenta | CT 103, konto `claude`: `touch ~/.config/homelab/handoff-disabled` ([opis](agent-handoff.md)) |
| Otworzyć gotowe notatki | [Panel homelabu](index.md) |

## Schemat wykonania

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

### Kolejność przebiegu i warunki zakończenia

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

## Automatyzacje na Lenovo PVE `pve` — `192.168.51.10`

### Wybudzanie ASUS-a

| Element | Rola | Ostatni znany stan |
|---|---|---|
| `/usr/local/sbin/wake-pbs-for-backup` | Wysyła WoL do ASUS-a, ponawia pakiety i czeka na PBS do 02:00 (ręczne „Włącz” w dzień: 15 minut) | Sukces 2026-11-05: PBS odpowiedział około 01:46 po uruchomieniu timera o 01:45 (wtedy obowiązującej godzinie; obecnie 01:00) |
| `wake-pbs-for-backup.service` | Uruchamia skrypt WoL jako usługę jednorazową | Zakończyła się z `SUCCESS` |
| `wake-pbs-for-backup.timer` | Harmonogram wybudzania hosta kopii | Włączony; codziennie `01:00` (potwierdzone 2026-11-06) |

Adresy używane przez skrypt WoL — każdy cel jest osobnym wierszem:

| Rola | Host / interfejs | Adres |
|---|---|---|
| Interfejs źródłowy | Lenovo `pve` | `192.168.51.10` |
| Pakiet WoL | Broadcast sieci lokalnej, UDP `9` | `192.168.51.255` |
| Sprawdzenie gotowości PBS, TCP `8007` | ASUS `pbs` | `192.168.51.14` |

### Backupy i wyłączanie { #backup-immicha }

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

### Dane Immicha i skuteczność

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

## Automatyzacje na ASUS PVE/PBS `pbs` — `192.168.51.14`

| Element | Rola | Ostatni znany stan |
|---|---|---|
| `/etc/systemd/system/wol-nic0.service` | Po starcie ustawia `ethtool -s nic0 wol g` | Włączona; `Wake-on: g`; WoL sprawdzony z Lenovo |
| `/root/.ssh/authorized_keys` | Wymuszony skrypt/polecenie ogranicza klucz Lenovo do `systemctl poweroff --no-block`, tylko dla źródła `192.168.51.10` | Dodany przez użytkownika; samo użycie tego klucza wyłącza host |
| `update-report.timer` / `/usr/local/sbin/update-report` | Raport oczekujących aktualizacji do Homepage (HOM-42), 3 min po starcie i co godzinę; niczego nie instaluje | Zainstalowany 2026-11-07; raport z 13:28 dotarł (28 pakietów) |
| `iphone-kopia-noc.timer` / `/usr/local/sbin/iphone-kopia-noc` | 02:05: kopia iPhone'a w CT 201 przez Wi-Fi (próby do 04:15), potem pxar do PBS (grupa `host/iphone-auto`, 7/4/6) i poprawki w CT 201 ([HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120), [`.ai/modules/iphone-kopia/kod`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/iphone-kopia/kod/README.md)) | Wdrożony na ASUS-ie (odczyt 6 grudnia 2026 r., [HOM-1099](https://linear.app/pawel-linkshell-homelab/issue/HOM-1099)): timer aktywny, następny bieg 02:05, usługa nie uruchomiona od bieżącego startu ASUS-a (ten startuje co noc; [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120) notuje bieg o 02:05 z dwiema nieudanymi próbami z braku parowania); telefon sparowany 15 listopada 2026 r. wg HOM-120, 6 grudnia nie sprawdzany; pierwsza pełna kopia nie zapisana (kroki 7–12 otwarte), 23 listopada właściciel zdecydował o kopii wieczornej z powiadomieniem |
| `/usr/local/sbin/asus-poweroff-po-iphone` | Wymuszone polecenie klucza wyłączania z Lenovo: czeka na `iphone-kopia-noc` najwyżej 90 min, potem `systemctl poweroff --no-block` | Krok 6 wykonany: `command=` podmienione (wg [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120), 22 listopada 2026 r.) |
| CT 201 `iphone-kopia` | netmuxd (USB i Wi-Fi), `idevicebackup2`; dane na WD12 `/mnt/datastore/wd12/iphone-kopia` | Działa (odczyt 6 grudnia 2026 r., [HOM-1099](https://linear.app/pawel-linkshell-homelab/issue/HOM-1099)): `running`, `onboot`, 2 rdzenie, 1 GiB RAM, dysk 8 GiB |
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
| Timery WoL i wyniku `vzdump` | `systemctl list-timers wake-pbs-for-backup.timer vzdump-check.timer` |
| Zgodność plików z repo (CT 103) | `ssh pve-op deploy-diff nightly-backup` (wynik `same`) |
| Stan usług | `systemctl status wake-pbs-for-backup.service immich-library-backup.service --no-pager -l` |
| Logi z nocy | `journalctl -u wake-pbs-for-backup.service -u immich-library-backup.service -u vzdump-check.service --since today --no-pager` |
| Dostępność PBS z Lenovo | `timeout 2 bash -c 'echo > /dev/tcp/192.168.51.14/8007'` |
| Sprawdzenie montowania źródła | `mountpoint -q /mnt/crucial && test -d /mnt/crucial/immich` |
| Historia `vzdump` | PVE GUI → **pve** → **Historia zadań**; otwórz zadanie „Wykonywanie kopii zapasowej” i sprawdź `TASK OK` |
| Snapshoty Immicha | PBS GUI `https://192.168.51.14:8007` → **Datastore** → `wd12` → **Content** |
| Montowanie datastore / zadania PBS | PBS GUI → **Datastore** → `wd12`; sprawdź podsumowanie oraz zakładki z zadaniami |

Nie używaj klucza `/root/.ssh/pbs-poweroff-auto` do testowego logowania — jego celowo wymuszone polecenie wyłącza ASUS-a.

## Punkty do potwierdzenia

- [x] Timer WoL działa o `01:00` ([HOM-22](https://linear.app/pawel-linkshell-homelab/issue/HOM-22)).
- [x] PBS działa bezpośrednio na hoście ASUS PVE (`proxmox-backup-server` 4.2.8-1), nie jako gość ([HOM-23](https://linear.app/pawel-linkshell-homelab/issue/HOM-23)).
- [ ] Czy kolejne backupy Immicha kończą się powodzeniem po naprawie ACL?
- [ ] Czy istnieje aktualny, sprawdzony test odtwarzania VM/CT oraz plików Immicha? ([projekt w Linear](https://linear.app/pawel-linkshell-homelab/project/test-odtwarzania-backupow-145e02e5870f))
- [x] Retencja: rok wstecz dla VM/CT, zdjęć, dokumentów i poczty, miesiąc dla filmów i muzyki ([HOM-26](https://linear.app/pawel-linkshell-homelab/issue/HOM-26))
- [ ] Jak pogodzić planowane gniazdko Aqara na zasilaczu ASUS-a z WoL (bez zasilacza ASUS się nie wybudza)? Patrz [ASUS — bateria](https://github.com/pawellinkshell/homelab/blob/main/.ai/infra/nodes/asus/kod/README.md#bateria).
- [ ] Wszystkie kopie (WD12) leżą w tym samym mieszkaniu co oryginały — czy potrzebna kopia poza domem? Patrz [rekomendacja](kopia-poza-domem.md) i projekt [Kopia poza domem](https://linear.app/pawel-linkshell-homelab/project/kopia-poza-domem-f1aeaed2e0e0) w Linear.

## Historia usuniętego celu lokalnego

Użytkownik usunął zadanie `crucial-backup`, widoczne archiwa oraz wpis storage `crucial-backup` w Lenovo PVE. Aktualnym celem backupów jest PBS `wd12`. Dysk Crucial pozostaje zamontowany jako `/mnt/crucial`, bo przechowuje bibliotekę Immicha.

<a id="incydent-lenovo-pbs-2026-11-06"></a>

## Incydent: niedostępność Lenovo PVE 2026-11-06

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

## Zasady IaC

Wersjonuj wyłącznie zweryfikowane skrypty, pliki systemd i konfigurację bez sekretów. Zanim repozytorium stanie się źródłem prawdy, porównaj je ze stanem na hostach. Do wdrażania konfiguracji użyj zarządzania konfiguracją (np. Ansible) z trybem kontrolnym. Tokeny, hasła i klucze prywatne przechowuj poza Git lub w zaszyfrowanym magazynie.
