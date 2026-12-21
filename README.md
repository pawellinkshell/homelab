# Homelab — dokumentacja i indeks

> **Stan dokumentacji:** 6 listopada 2026 r. (uzupełniono o wiedzę z wcześniejszych rozmów z Claude: sprzęt, ścieżki compose, Tailscale, plany).  
> Informacje zebrano z rozmowy, zrzutów ekranu i wyników poleceń. To nie jest bieżący odczyt hostów. Przed zmianą konfiguracji sprawdź jej aktualny stan w odpowiednim panelu lub konsoli.

> **Panel homelabu:** [Otwórz Homepage](https://lab.home:3000) — kafelki do Lenovo PVE, ASUS PVE/PBS, aplikacji i procedur. Logowanie grupą `admin`; działa w sieci domowej i przez Tailscale.

## Szybki indeks

| Potrzebuję… | Otwórz |
|---|---|
| Zobaczyć architekturę, hosty i przepływ kopii | [Mapa homelabu](#mapa-homelabu) · [Architektura](.ai/infra/README.md) |
| Zobaczyć domeny, zdarzenia i mapę kontekstów | [Event storming](.ai/domains/README.md) |
| Skonfigurować lub serwisować Lenovo | [Lenovo L480 — PVE `pve`](.ai/infra/nodes/lenovo/kod/README.md) |
| Skonfigurować lub serwisować ASUS-a | [ASUS N550JK — PVE `pbs` i PBS](.ai/infra/nodes/asus/kod/README.md) |
| Sprawdzić timery, skrypty i automatyzacje | [Spis automatyzacji](.ai/platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu) |
| Znaleźć adresy, aliasy i szybkie linki usług | [Katalog adresów i aliasów](.ai/infra/nodes/network/kod/README.md) |
| Wejść do labu spoza domu (Tailscale) | [Dostęp zdalny](.ai/infra/nodes/network/kod/README.md#dostęp-zdalny-tailscale) |
| Sprawdzić plany, pomysły i zadania | [Linear — zespół Homelab](https://linear.app/pawel-linkshell-homelab/team/HOM/all) · [etykiety](#plany-i-etykiety-w-linear) |
| Wkleić notatkę do Centrum danych Lenovo | [Lenovo — Centrum danych](.ai/infra/nodes/lenovo/kod/README.md#notatka-do-wklejenia-centrum-danych-lenovo) |
| Wkleić notatkę na węźle Lenovo `pve` | [Lenovo — węzeł `pve`](.ai/infra/nodes/lenovo/kod/README.md#notatka-do-wklejenia-węzeł-pve) |
| Wkleić notatkę do Centrum danych ASUS PVE | [ASUS — Centrum danych](.ai/infra/nodes/asus/kod/README.md#notatka-do-wklejenia-centrum-danych-asus) |
| Wkleić notatkę na węźle ASUS `pbs` | [ASUS — węzeł `pbs` / PBS](.ai/infra/nodes/asus/kod/README.md#notatka-do-wklejenia-węzeł-pbs) |

## Hosty w skrócie

| Urządzenie | Węzeł PVE | Interfejs | Adres |
|---|---|---|---|
| Lenovo ThinkPad L480 | `pve` | Adres hosta | `192.168.51.10` |
| Lenovo ThinkPad L480 | `pve` | Panel PVE | [`https://pve.home:8006`](https://pve.home:8006) |
| ASUS N550JK | `pbs` | Panel PVE | `https://192.168.51.14:8006` |
| ASUS N550JK | `pbs` | Panel PBS | `https://192.168.51.14:8007` |

| Urządzenie | Rola |
|---|---|
| Lenovo ThinkPad L480 | Główny host aplikacji i usług domowych |
| ASUS N550JK | Host kopii z PBS i dyskiem WD 12 TB |

**Ważne nazewnictwo:** `pbs` jest nazwą węzła PVE ASUS-a. PBS oznacza osobną usługę Proxmox Backup Server. PBS działa bezpośrednio na hoście PVE ASUS-a (pakiet `proxmox-backup-server` 4.2.8-1, bez osobnej VM/CT; potwierdzone 2026-11-06).

## Mapa homelabu

```mermaid
flowchart LR
    subgraph L[Lenovo L480 — PVE pve — 192.168.51.10]
        VM[VM 100 — Home Assistant]
        CT[CT 101 — Docker\nImmich / Vaultwarden]
        AD[CT 102 — AdGuard]
        CR[(Crucial X9 Pro USB\n/mnt/crucial)]
        IM[Immich\n/mnt/crucial/immich]
        CR --> IM
        CT --- IM
    end
    subgraph A[ASUS N550JK — PVE pbs — 192.168.51.14]
        PBS[Proxmox Backup Server\nport 8007]
        WD[(WD USB 12 TB\ndatastore wd12)]
        PBS --- WD
    end
    VM -->|vzdump codziennie 02:00| PBS
    CT -->|vzdump codziennie 02:00\nbez danych bind mount| PBS
    AD -->|vzdump codziennie 02:00| PBS
    IM -->|pxar po zakończeniu vzdump| PBS
    L -. WoL przed oknem kopii .-> A
    L -. ograniczone SSH: wyłączenie po kopii Immicha i braku vzdump .-> A
```

Diagram odzwierciedla znane ustawienia z rozmowy; harmonogramy i topologię trzeba potwierdzić na żywo przed zmianami.

### Kolejność nocnych kopii

```text
Lenovo pve --WoL--> ASUS pbs/PBS gotowy
    |
    +-- 02:00 vzdump VM 100, CT 101-103 --> datastore wd12
    |
    +-- po job-end vzdump: Immich pxar --> prune 14 dni / 8 tygodni / 12 miesięcy
                                |
                                +--> zawsze: czekaj na brak aktywnego vzdump
                                      |
                                      +--> ograniczone SSH: wyłącz ASUS-a
```

Warunki błędów, limity oczekiwania i dokładne logi do sprawdzenia opisuje [przebieg automatyzacji](.ai/platform/services/nightly-backup/kod/README.md#kolejność-przebiegu-i-warunki-zakończenia). Globalny hook `/usr/local/sbin/immich-after-vzdump` uruchamia usługę Immicha po fazie `job-end` (albo `job-abort`) dla `STOREID=pbs-wd12`; po niej `pbs-poweroff` wyłącza ASUS-a, także po błędzie backupu. Pliki: [`.ai/platform/services/nightly-backup/kod`](.ai/platform/services/nightly-backup/kod/README.md). Wynik `vzdump` sprawdza osobno `vzdump-check` (06:00). Incydent utraty łączności z Lenovo PVE i ręczny restart 2026-11-06 opisano w [procedurze diagnostycznej](.ai/infra/nodes/lenovo/kod/README.md#incydent-lenovo-link-2026-11-06).

## Który dokument do czego

### Dokumentacja operacyjna

- [Lenovo PVE](.ai/infra/nodes/lenovo/kod/README.md) — maszyny, sieć, Crucial, usługi, backupy oraz czynności kontrolne.
- [ASUS PVE/PBS](.ai/infra/nodes/asus/kod/README.md) — WD12, datastore, WoL, automatyczne wyłączanie, bateria i kwestie niepotwierdzone.
- [Automatyzacje](.ai/platform/services/nightly-backup/kod/README.md#spis-automatyzacji-homelabu) — indeks zadań, plików systemd, skryptów, harmonogramów i zależności.
- [Architektura](.ai/infra/README.md) — hosty, sieć domowa, usługi na Lenovo i przepływ backupu.
- [Domeny i zdarzenia](.ai/domains/README.md) — wynik event stormingu: domeny, agregaty, konteksty i decyzje właściciela.

### Gotowe notatki Proxmox

Każda notatka poniżej to osobna sekcja „Notatka do wklejenia: …” w README węzła. Otwórz ją, skopiuj treść od nagłówka sekcji do następnego nagłówka `##` i wklej do właściwego pola **Notatki** w GUI Proxmox.

| Docelowe miejsce | Sekcja README |
|---|---|
| Lenovo PVE → Centrum danych → Notatki | [Notatka do wklejenia: Centrum danych Lenovo](.ai/infra/nodes/lenovo/kod/README.md#notatka-do-wklejenia-centrum-danych-lenovo) |
| Lenovo PVE → węzeł `pve` → Notatki | [Notatka do wklejenia: węzeł pve](.ai/infra/nodes/lenovo/kod/README.md#notatka-do-wklejenia-węzeł-pve) |
| ASUS PVE → Centrum danych → Notatki | [Notatka do wklejenia: Centrum danych ASUS](.ai/infra/nodes/asus/kod/README.md#notatka-do-wklejenia-centrum-danych-asus) |
| ASUS PVE → węzeł `pbs` → Notatki | [Notatka do wklejenia: węzeł pbs](.ai/infra/nodes/asus/kod/README.md#notatka-do-wklejenia-węzeł-pbs) |

Notatki w GUI są krótszymi kartami orientacyjnymi. Pełne szczegóły, historię i listy kontrolne prowadź w dokumentach operacyjnych w tym katalogu.

## Plany i etykiety w Linear

Plany, pomysły i zadania prowadzimy w [Linear — zespół Homelab (`HOM`)](https://linear.app/pawel-linkshell-homelab/team/HOM/all). Dokumentacja opisuje tylko to, co już działa: po wdrożeniu opis trafia do dokumentu właściwego hosta lub usługi, a PR zamyka zgłoszenie (`Closes HOM-xx`).

| Etykieta | Znaczenie |
|---|---|
| `Pomysł` | Luźna myśl, jeszcze nie zadanie |
| `Do sprawdzenia` | Fakt w dokumentacji niepotwierdzony na żywo — sprawdzić na hoście i poprawić opis |
| Grupa `Obszar` | `lenovo-pve`, `asus-pbs`, `sieć`, `backup`, `immich`, `smart-home`, `dokumentacja`, `bezpieczeństwo` (sekrety, logowanie, dostęp agentów) |

Pomysły trafiają do statusu **Backlog**, zadania gotowe do zrobienia do **Todo**.

## Zasady bezpieczeństwa i utrzymania

1. **Nie usuwaj `/mnt/crucial`.** Dysk Crucial jest nadal źródłem danych Immicha; usunięto jedynie jego dawną rolę lokalnego celu vzdump.
2. **Nie odłączaj WD12 podczas operacji PBS.** Przed wyłączeniem ASUS-a sprawdź aktywne zadania, montowanie i stan datastore.
3. **Chroń sekrety.** Nie zapisuj haseł, wartości tokenów PBS ani prywatnych kluczy SSH w notatkach, repozytorium ani logach.
4. **Sprawdzaj stan przed działaniem.** Adresy, wersje, timery, nazwy urządzeń USB i ACL mogły się zmienić.
5. **Testuj odtwarzanie.** Status `OK` kopii nie zastępuje kontrolowanego testu przywrócenia.

## Podejście do IaC

Repozytorium może być źródłem prawdy dla zatwierdzonych skryptów, jednostek systemd, konfiguracji bez sekretów oraz instrukcji. Ustawienia PVE/PBS zmieniane w GUI należy najpierw zinwentaryzować i porównać ze stanem na żywo. Dopiero potem warto wdrażać je Ansible; sekrety powinny trafić do zaszyfrowanego magazynu.
