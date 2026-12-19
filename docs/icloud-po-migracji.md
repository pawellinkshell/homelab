# Co dalej z iCloud po migracji do Immicha

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-10](https://linear.app/pawel-linkshell-homelab/issue/HOM-10). To analiza i rekomendacja, nie wdrożenie. Z repo i Linear sprawdzono tylko to, co tam jest zapisane. Ustawień iPhone'a i konta Apple agent nie widzi: punkty „do sprawdzenia na telefonie” wykonuje właściciel. Ceny planów iCloud trzeba sprawdzić w ustawieniach konta.

## Stan

- Immich ma 13 080 z 13 080 zdjęć i filmów. Biblioteka (848 GB, łącznie z innymi źródłami niż iPhone) leży na Crucial i trafia do nocnego backupu PBS (`host/immich-library-auto`).
- iPhone „iPhoneJan” (256 GB, zajęte ok. 205 GB) ma dziś włączone Zdjęcia iCloud i Kopię iCloud. Plan iCloud jest wykupiony i według zadania zapełniony (stan konta do sprawdzenia na telefonie).
- Kopia całego telefonu na ASUS-ie zamiast Kopii iCloud: [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120) (PR #242; CT 201 działa na ASUS-ie, odczyt 6 grudnia 2026 r., [HOM-1099](https://linear.app/pawel-linkshell-homelab/issue/HOM-1099); pierwsza pełna kopia jeszcze niezapisana w HOM-120).
- Kopia poza domem: [rekomendacja HOM-17](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#kopia-poza-domem-zakres-szyfrowanie-rekomendacja), jeszcze niewdrożona.

## Od czego dziś zależy iCloud

| Funkcja iCloud | Czy Immich ją zastępuje | Uwagi |
|---|---|---|
| **Zdjęcia iCloud** (biblioteka, synchronizacja między urządzeniami) | tak, dla archiwum | Immich ma kopię, ale nie ma synchronizacji z aplikacją Zdjęcia ani edycji „przy okazji”. Nowe zdjęcia muszą trafiać do Immicha aplikacją Immich (kopia w tle). |
| **Optymalizuj miejsce** | nie dotyczy | Jeśli jest włączone, na telefonie część oryginałów to miniatury. Wyłączenie Zdjęć iCloud bez pobrania oryginałów zostawia na telefonie tylko to, co jest lokalnie. |
| **Kopia iCloud** (aplikacje, ustawienia, wiadomości, układ ekranu) | nie, dopiero [HOM-120](https://linear.app/pawel-linkshell-homelab/issue/HOM-120) | Dziś jedyna kopia stanu telefonu poza zdjęciami. |
| **iCloud Drive** i dane aplikacji | nie | Do sprawdzenia na telefonie, ile zajmuje i czy coś na nim żyje (np. vault Obsidiana, [HOM-27](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/wiedza/kod/README.md#forgejo-czy-github-dla-domowej-wiedzy)). |
| **Udostępnione albumy** | nie | Zdjęcia w nich nie liczą się do limitu, ale znikną dla znajomych po wyłączeniu iCloud. Do przeniesienia ręcznie ([udostępnianie plików](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/wymiana/kod/README.md#udostepnianie-plikow)). |
| **Pęk kluczy, Znajdź, Apple ID, poczta @icloud** | nie | Nie zależą od planu płatnego (darmowe 5 GB), nie wymagają zmian. |

**Najważniejsze ryzyko:** biblioteka Immicha i jej kopia PBS stoją w tym samym mieszkaniu. Dopóki [kopia poza domem](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/README.md#kopia-poza-domem-zakres-szyfrowanie-rekomendacja) nie działa, **iCloud jest jedyną kopią zdjęć poza domem**. Rezygnacja z iCloud przed HOM-17 zostawia 13 080 zdjęć bez ochrony przed pożarem, zalaniem i kradzieżą.

## Opcje

| Opcja | Koszt | Ryzyko | Ocena |
|---|---|---|---|
| A. Zostawić wszystko | obecny plan | brak | tymczasowo bezpiecznie, ale to opłata za duplikat |
| B. Obniżyć plan do mniejszego (np. 50 GB lub 200 GB) | niższy | iCloud pełny: kopia przestaje się robić, Zdjęcia iCloud nie przyjmują nowych | niezalecane: pełny iCloud psuje kopię telefonu |
| C. Wyłączyć Zdjęcia iCloud, zostawić Kopię iCloud | średni lub niski | trzeba najpierw pobrać oryginały na telefon (256 GB nie pomieści ok. 200 GB zdjęć + reszty z zapasem) | wykonalne dopiero po sprawdzeniu miejsca |
| **D. Etapami: najpierw kopia ASUS i kopia poza domem, potem wyłączenie iCloud i plan darmowy** | po zakończeniu: 0 | najmniejsze | **rekomendowane** |

Uwaga do C i D: kasowanie zdjęć przy włączonych Zdjęciach iCloud kasuje je na wszystkich urządzeniach i w iCloud. Wyłączenie Zdjęć iCloud wymusza wybór „Pobierz” albo „Usuń z iPhone'a” (krok 3 poniżej); „Usuń” wolno wybrać dopiero, gdy Immich i kopia poza domem mają komplet. Wcześniej nie kasować zdjęć „żeby zwolnić miejsce”.

## Rekomendacja i kolejność

1. **Teraz:** nic nie zmieniać w iCloud poza jednym sprawdzeniem: „Ustawienia → [Twoje imię] → iCloud → Kopia iCloud” pokazuje datę ostatniej udanej kopii. Jeśli jest stara (plan pełny), kopia telefonu nie powstaje: do czasu HOM-120 można zrobić ręczną kopię kablem na komputerze albo tymczasowo kupić większy plan. Włączyć w aplikacji Immich kopię w tle nowych zdjęć (jeśli jeszcze nie jest), żeby nowe zdjęcia też trafiały do Immicha.
2. **Po wdrożeniu HOM-120** (zaszyfrowana kopia telefonu na 12 TB, 3 noce z rzędu, test odczytu, alarm w HA): wyłączyć **Kopię iCloud**. Wcześniej zostaje, bo to jedyna kopia stanu telefonu.
3. **Po wdrożeniu kopii poza domem (HOM-17)** i sprawdzeniu pierwszego pełnego wysłania biblioteki Immicha: wyłączyć **Zdjęcia iCloud**. Po wyłączeniu Optymalizuj miejsce przestaje działać, a iOS zapyta, co zrobić ze zdjęciami: „Pobierz zdjęcia i wideo” albo „Usuń z iPhone'a”. Oryginały (ok. 200 GB) nie zmieszczą się na 256 GB, więc wybierz „Usuń z iPhone'a”: na telefonie zostaną tylko zdjęcia zapisane lokalnie w pełnej rozdzielczości, komplet jest w Immichu i w kopii poza domem, a Apple trzyma bibliotekę jeszcze przez okres karencji. Wybierz to dopiero po sprawdzeniu poniższym. Sprawdzić, że w Immichu liczba zdjęć dalej się zgadza.
4. Sprawdzić iCloud Drive i udostępnione albumy, przenieść potrzebne.
5. **Obniżyć plan do darmowego 5 GB** (dane ponad limit Apple usuwa po okresie karencji, więc dopiero gdy wszystko jest skopiowane) i potwierdzić, że nic nie przestaje działać (poczta, Pęk kluczy).

Kroków 2 i 3 nie trzeba robić razem. Plan można obniżyć dopiero po kroku 3: do tego czasu opłata za miejsce jest ceną ochrony zdjęć poza domem.

## Decyzja dla właściciela

Czy akceptujesz kolejność z opcji D: iCloud zostaje do czasu działającej kopii telefonu na ASUS-ie (HOM-120) i kopii poza domem (HOM-17), a dopiero potem wyłączasz Kopię i Zdjęcia iCloud i schodzisz do planu darmowego? Zadanie HOM-10 zamykamy z tą decyzją, a same kliknięcia czekają na spełnienie warunków.
