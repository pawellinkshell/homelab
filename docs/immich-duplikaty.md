# Duplikaty w Immichu: ocena i bezpieczne sprzątanie

> **Stan:** 14 listopada 2026 r. Zadanie: [HOM-9](https://linear.app/pawel-linkshell-homelab/issue/HOM-9). To ocena tylko do odczytu: nic nie zostało usunięte ani oznaczone. Liczby z wykrywania duplikatów Immicha zmierzono 14.11.2026 kluczem tylko do odczytu (sekcja „Wynik pomiaru”), decyzja właściciela jest na końcu. Ostateczne sprzątanie czeka na importy [HOM-6](https://linear.app/pawel-linkshell-homelab/issue/HOM-6), [HOM-7](https://linear.app/pawel-linkshell-homelab/issue/HOM-7) i [HOM-113](https://linear.app/pawel-linkshell-homelab/issue/HOM-113).

## Co już wiadomo

Pomiar z dysku (`/mnt/crucial/immich` w CT 101, tylko odczyt, 14.11.2026):

| Co | Wartość |
|---|---|
| Wersja Immicha | v3.3.6 |
| Oryginały (`library/admin`) | 697 GB, 163 987 plików (z plikami `.xmp`) |
| Filmy przekodowane / miniatury | 109 GB / 33 GB |
| Dysk Crucial | 947 GB z 1,8 TB zajęte (55%) |
| Lata z największą liczbą plików | 2023: 31 839 (128 GB), 2024: 34 294 (62 GB), 2025: 40 068 (79 GB), 2026: 16 751 (47 GB) |
| Pliki z dopiskiem `+1`, `+2` w nazwie (kolizja nazwy w tym samym dniu) | 2 631 plików zdjęć i filmów (4,1 GB), głównie z 2023 r. |

**Kolizje nazw to nie duplikaty.** Immich odrzuca identyczny plik (ta sama suma kontrolna) już przy wysyłce, więc dokładnych kopii w bibliotece nie ma. Plik `IMG_0324+1.png` oznacza tylko, że tego dnia był już inny `IMG_0324.png`. Porównanie rozmiarów: 2 521 z 2 631 par ma inny rozmiar (różne zdjęcia, np. licznik `IMG_xxxx` z dwóch telefonów), 83 różni się o mniej niż 5%, 20 ma ten sam rozmiar. Tylko te ~100 par to prawdopodobne duplikaty (ten sam obraz, inne metadane, np. kopia z Google Takeout).

**Prawdziwe duplikaty w Immichu to „prawie te same” zdjęcia:** to samo ujęcie jako HEIC z iPhone'a i JPG z Takeoutu, kopia pomniejszona, zrzut ekranu, wersja edytowana. Wykrywa je zadanie „Wykrywanie duplikatów” (podobieństwo obrazu z wyszukiwania inteligentnego). Wynik widać w Immichu: **Narzędzia → Przejrzyj duplikaty**, a przez API: `GET /api/duplicates`.

## Wynik pomiaru (14.11.2026)

Skrypt [`scripts/immich/duplikaty.py`](https://github.com/pawellinkshell/homelab/blob/main/scripts/immich/duplikaty.py) wywołuje tylko `GET /api/duplicates` i `GET /api/server/statistics` i podał:

- liczbę grup duplikatów i zdjęć w grupach,
- ile zdjęć poszłoby do kosza według reguły „zostaw najlepszy” i ile miejsca to zwolni,
- skąd pochodzą kopie do kosza: urządzenie wysyłające (`deviceId`: aplikacja na iPhonie, `immich-go` z Takeoutu, Immich CLI ze starych folderów), format i rok,
- ile grup ma ulubione zdjęcie po stronie „do kosza” (te grupy trzeba przejrzeć ręcznie).

| Miara | Wynik |
|---|---|
| Biblioteka | 100 175 zdjęć i 13 040 filmów, 794,3 GB |
| Grupy duplikatów | 1 677 (1 503 po 2 zdjęcia, 104 po 3, 36 po 4, reszta 5–17; 8 grup ma 10 i więcej) |
| Zdjęcia w grupach | 3 760 |
| Do kosza / miejsce do odzyskania | 2 083 plików / ok. 5,8 GB (0,7% biblioteki) |
| Grupy z ulubionym po stronie „do kosza” | 0 |
| Źródła (iPhone / Takeout / stare foldery) | nie do ustalenia: odpowiedź `GET /api/duplicates` nie zawiera `deviceId`, więc podział wg urządzenia jest pusty |

Do kosza poszłyby według typu: JPG 615, PNG 590, HEIC 540, MP4 211, JPEG 52, AVI 39, DNG 24, WebP 10, MOV 1, GIF 1. Według roku zdjęcia: 2025 – 557, 2024 – 445, 2026 – 428, 2023 – 394, a łącznie 259 ze starszych lat (2007–2022, najwięcej 2011: 63).

Najczęstsze pary w grupie: HEIC+HEIC 430, PNG+PNG 324 (zrzuty ekranu), JPG+JPG 214, MP4+MP4 159, DNG+JPG 112 (RAW i jego podgląd: zostaje DNG), HEIC+JPG 86, JPEG+JPG 52, AVI+AVI 39.

**Wnioski:** zysk jest mały (5,8 GB), więc to porządki, nie odzyskiwanie miejsca. Grupy PNG+PNG, HEIC+HEIC i MP4+MP4 to często serie lub podobne ujęcia, nie kopie: przeglądać je uważniej. Grupy DNG+JPG i HEIC+JPG są najbezpieczniejsze (ta sama scena, inny format).

## Reguła „zostaw najlepszy”

W każdej grupie zostaje jedno zdjęcie, wybrane po kolei według:

1. **Twoje oznaczenia:** ulubione i ocena. Zdjęcie oznaczone przez Ciebie nigdy nie idzie do kosza automatycznie.
2. **Rozdzielczość:** większa wygrywa.
3. **Format bliższy oryginałowi:** DNG/RAW, potem HEIC i MOV, potem JPG, na końcu PNG (zrzuty).
4. **Metadane:** jest GPS, data wykonania, model aparatu.
5. **Większy plik:** mniej kompresji.
6. Przy remisie: starszy upload.

Przy rozwiązywaniu grupy Immich przenosi na zachowane zdjęcie albumy, ulubione, ocenę, opis i lokalizację z kopii. **Nie łącz automatycznie** serii zdjęć (burst) ani ujęć robionych celowo kilka razy: to podobne zdjęcia, nie kopie. Takie grupy oznacz „Zachowaj wszystkie”.

## Bezpieczna procedura

1. **Najpierw importy:** HOM-6 (`s20plus`, `Jan_Devices`), HOM-7 (dysk `I:`) i HOM-113 (Takeout drugiego konta). Każdy import doda nowe duplikaty, więc sprzątanie przed nimi trzeba by powtarzać.
2. **Ponowne wykrywanie:** Administracja → Zadania → „Wykrywanie duplikatów” → „Wszystkie”. Poczekać, aż kolejka będzie pusta.
3. **Pomiar:** agent uruchamia `python3 scripts/immich/duplikaty.py --json …` i dopisuje liczby do tabeli wyżej.
4. **Kopia przed sprzątaniem:** sprawdzić, że ostatnia nocna kopia biblioteki do PBS (`host/immich-library-auto`, [opis](asus-pve-pbs.md)) skończyła się dobrze i jest z ostatniej nocy. Ta kopia trzyma 14 dziennych, 8 tygodniowych i 12 miesięcznych kopii (około roku), więc usunięte oryginały da się odtworzyć długo po opróżnieniu kosza.
5. **Kosz z 30 dniami:** Administracja → Ustawienia → Kosz: włączony, 30 dni. Duplikaty idą do kosza, nie są kasowane od razu.
6. **Próba na małej partii:** w „Przejrzyj duplikaty” rozwiązać ręcznie 20–30 grup, sprawdzić albumy i ulubione na zachowanych zdjęciach.
7. **Reszta:** grupami, z podglądem. Grupy z ulubionym po stronie kosza i serie: ręcznie.
8. **Sprawdzenie po 30 dniach:** przed automatycznym opróżnieniem kosza przejrzeć go jeszcze raz. Po opróżnieniu miejsce na Crucial zwalnia się od razu; w PBS dopiero po wygaśnięciu starych kopii i garbage collection.

## Decyzja właściciela

Decyzja z 14.11.2026 („ja”): **grupy rozwiązuje właściciel w Immichu** (Narzędzia → Przejrzyj duplikaty). Agent ma klucz tylko do odczytu (`~/.config/homelab/immich-duplikaty` w CT 103), tylko mierzy i nigdy nie usuwa. Klucz z prawem usuwania nie powstaje.

## Przy okazji

- 26 plików ma datę w roku 2036 (folder `library/admin/2036`): zła data w metadanych. Do poprawienia w Immichu przy przeglądzie, poza tym zadaniem.
