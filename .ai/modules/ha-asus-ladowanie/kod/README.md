# ASUS: ograniczenie ładowania baterii gniazdkiem Aqara

Projekt dla [HOM-20](https://linear.app/pawel-linkshell-homelab/issue/HOM-20). Status: **archiwalna propozycja, pakietu nie wdrażamy** (decyzja z [HOM-20](https://linear.app/pawel-linkshell-homelab/issue/HOM-20), potwierdzona w [HOM-421](https://linear.app/pawel-linkshell-homelab/issue/HOM-421): listwę wyłącza Lenovo, patrz „Stan od 24.11.2026” niżej). Automatyka w HA (pakiet `packages/asus_ladowanie.yaml`): [`asus_ladowanie.yaml`](asus_ladowanie.yaml).

Poprawka składni ([HOM-402](https://linear.app/pawel-linkshell-homelab/issue/HOM-402)): aliasy z dwukropkiem w pakiecie są w cudzysłowie (bez tego parser YAML odrzucał cały plik). Pakiet nie jest jeszcze wdrożony w HA, więc przed wdrożeniem trzeba uruchomić `python3 .ai/platform/engine/checks/kod/check_syntax.py --all` z PyYAML.

## Problem i ograniczenia

- N550JK nie ma limitu ładowania (`charge_control_end_threshold`), bateria stoi na 100% ([ASUS — bateria](../../../infra/nodes/asus/kod/README.md#bateria)).
- Bez zasilacza ASUS **nie wybudza się z WoL**, więc zasilacz musi być pod prądem przed timerem `wake-pbs-for-backup` (01:00).
- Okno kopii: ok. 01:00–04:47. `pbs-poweroff` czeka na koniec `vzdump` do 2 h, potem wyłącza ASUS-a przez SSH.
- WD12 (datastore PBS) stoi na tej samej listwie: odcięcie jego zasilania w trakcie pracy PBS grozi uszkodzeniem danych.

## Kluczowa obserwacja

ASUS jest wyłączony ok. 21 godzin na dobę, więc **procent baterii jest wtedy nieczytelny**, a wyłączony laptop bez zasilacza prawie jej nie rozładowuje. Sterowanie „ładuj do X%, rozładuj do Y%” nie ma więc sensu. Wystarczy sterowanie czasem i stanem hosta:

- zasilacz włączony tylko na czas okna kopii (z zapasem), poza nim odłączony.

**Uczciwa ocena zysku:** bateria zostaje blisko 100% także po odłączeniu zasilacza, bo wyłączony laptop prawie się nie rozładowuje. Zysk to brak podłączenia do zasilacza przez ok. 19 h na dobę (mniej ciepła i pracy układu ładowania), a nie niższy poziom naładowania. Prawdziwe obniżenie poziomu wymagałoby wariantu B: zasilacz ON tylko na WoL (ok. 01:50), OFF po starcie hosta (kopia na baterii), ON przed spadkiem baterii (odczyt % z Glances) i blokada odcięcia przy niskim stanie. To więcej ruchomych części przy krytycznym backupie, więc nie jest częścią tej propozycji. Właściciel decyduje, czy sam wariant czasowy jest wart wdrożenia.

## Warunek sprzętowy (do sprawdzenia przez właściciela)

> **Stan od 24.11.2026 ([HOM-20](https://linear.app/pawel-linkshell-homelab/issue/HOM-20)):** właściciel zgodził się na wyłączanie całej listwy (z WD12) po wyłączeniu ASUS-a. Wdrożony wariant steruje Lenovo, nie ten pakiet HA: [ASUS — wyłączanie listwy](../../../infra/nodes/asus/kod/README.md#wyłączanie-listwy-po-wyłączeniu-asus-a-hom-20). Pakiet poniżej zostaje jako archiwalna propozycja.
>
> **Stan od 24.11.2026 ([HOM-602](https://linear.app/pawel-linkshell-homelab/issue/HOM-602)):** gniazdko `switch.aqara_power_plug_h2_eu_2` zasila całą listwę, razem z WD12. Warunek poniżej nie jest spełniony, więc automatycznego wyłączania nie wdrażamy bez nowej decyzji. Włączanie przed WoL działa już w `wake-pbs-for-backup` ([ASUS — listwa](../../../infra/nodes/asus/kod/README.md#listwa-i-gniazdko-aqara-hom-602)).

Gniazdko Aqara zasila **wyłącznie zasilacz ASUS-a**. WD12 i reszta urządzeń zostają w gniazdach listwy, które gniazdko nie przełącza. Jeśli gniazdko ma być wpięte do listwy, a WD12 do jej innych gniazd: OK. Jeśli WD12 miałby iść przez gniazdko Aqara: **nie realizować** tego projektu.

## Automatyka (zarys)

| Wyzwalacz | Akcja | Zabezpieczenie |
|---|---|---|
| 01:20 (35 min przed WoL), start HA, gniazdko spadło na OFF w oknie 01:20–05:30 | gniazdko ON | działa tylko w oknie 01:20–05:30 |
| ASUS bez pingu od 15 min lub kontrola 07:00 | gniazdko OFF | tylko poza 01:15–05:00, tylko gdy ping OFF od 15 min, wyłącznik ręczny `asus_zasilacz_wstrzymaj` (blokuje tylko OFF; ON działa zawsze) |
| 06:30, ASUS odpowiada | powiadomienie, gniazdko zostaje ON | host nigdy nie traci zasilania |
| 02:20, ASUS nie odpowiada | powiadomienie | wykrywa brak wybudzenia |

Ping OFF od 15 min jest sygnałem „host wyłączony”; wyłączenie po 05:00 oznacza, że nawet po awarii `pbs-poweroff` (host zostaje włączony do rana) gniazdko nigdy nie obetnie działającego PBS.

## Tryby awarii

| Awaria | Skutek | Obrona |
|---|---|---|
| HA (VM 100 na Lenovo) nie działa o 01:20, gniazdko było OFF | brak WoL, brak backupu | wyzwalacz `homeassistant start`; alarm 02:20 (jeśli HA żyje); `vzdump-check` o 06:00 zgłosi brak kopii. Dodatkowo: ustawić w gniazdku Aqara stan po zaniku prądu na ON |
| Gniazdko zostaje ON | bateria jak dziś (100%) | tylko utrata zysku, bezpieczne |
| Gniazdko OFF w trakcie PBS | zgaśnięcie hosta w trakcie zapisu | okno blokujące 01:15–05:00 i warunek pingu |
| ASUS nie wyłączył się po backupie | gniazdko zostaje ON | alarm 06:30 |
| Ping chwilowo OFF w oknie (restart ASUS) | brak skutku | warunek czasowy blokuje OFF do 05:00 |
| Zanik prądu / hub Aqara M3 offline | gniazdko niedostępne | ON po zaniku prądu; brak huba = bez zmiany stanu, alarm 02:20 |
| Zmiana godziny timera WoL | ON za późno | przy zmianie `wake-pbs-for-backup-time.conf` zaktualizować 01:20 (dopisać do README `.ai/platform/services/nightly-backup/kod`) |

## Plan testów

> **Zapis archiwalny:** wznowienie prac wymaga nowej decyzji właściciela.

Wszystkie testy poza oknem 01:15–05:00 i dopiero po zatwierdzeniu przez właściciela.

1. W HA: encje `switch.asus_zasilacz`, `binary_sensor.asus_ping` istnieją i poprawnie raportują (ASUS wyłączony → ping OFF).
2. Test na sucho: z `input_boolean.asus_zasilacz_wstrzymaj` = ON automatyka wyłączania nie rusza gniazdka (sprawdź ślad); automatyka włączania nadal może je włączyć w oknie (to zamierzone, bezpieczne dla WoL).
3. Ręcznie w ciągu dnia (za zgodą właściciela): gniazdko ON, WoL z `pve`, host wstaje i wyłączony ręcznie; ping OFF od 15 min → gniazdko OFF po ok. 15 min od wyłączenia (w dzień warunek czasu pozwala; kontrola 07:00 to tylko zabezpieczenie).
4. Pierwsza noc: wyłącznik wstrzymania OFF; rano `ssh pve-op logs pve immich-library-backup.service --since 1d` („Wyłączam ASUS”), `vzdump-check` zielony, gniazdko OFF od ok. 05:00 lub 07:00.
5. Druga noc: powtórzenie; po trzech nocach ocena czasu przy 100%.
6. Restart HA w dzień przy gniazdku OFF: gniazdko ma zostać OFF (warunek czasu blokuje włączenie poza oknem).

## Stan HA i do zrobienia

> **Zapis archiwalny:** poniższe kroki nie są bieżącą listą zadań; wznowienie wymaga nowej decyzji właściciela.

- Odczyt stanu gniazdka przez agenta nie był możliwy: bramka HA (`:8204`) jest wstrzymana do HOM-247 (brak tokenu).
- Zastosowanie automatyki w HA to jedna prośba do właściciela (komentarz w HOM-20). Po zastosowaniu: karta OKF `backup` dostanie wiersz o gniazdku.
