# Finanse: paragony i rachunki z poczty

Paragony i rachunki przychodzące mailem trafiają same do Paperlessa, a transakcja w Firefly III dostaje odnośnik do tego dokumentu ([HOM-171](https://linear.app/pawel-linkshell-homelab/issue/HOM-171)). Odnośnik jest w polu transakcji „External URL” (adres zewnętrzny); kliknięcie otwiera paragon w Paperlessie. Od [HOM-225](https://linear.app/pawel-linkshell-homelab/issue/HOM-225) dokument widać od razu: kolumna „Dokument” na listach transakcji, przycisk na stronie transakcji, filtr po tagu `paperless` i odnośnik zwrotny w Paperlessie (sekcja [Gdzie widać dokument](#gdzie-widać-dokument)). Od [HOM-237](https://linear.app/pawel-linkshell-homelab/issue/HOM-237) jedna transakcja może mieć kilka dokumentów: mail, PDF, skan paragonu (sekcja [Kilka dokumentów do jednej transakcji](#kilka-dokumentów-do-jednej-transakcji)).

## Odnośnik czy załącznik

| | Odnośnik (`external_url`) — **wybrany** | Załącznik w Firefly III |
|---|---|---|
| Gdzie leży plik | raz, w Paperlessie (OCR, wyszukiwanie, tagi, backup `documents-auto`) | drugi raz, w wolumenie `firefly_upload` |
| Uprawnienia | dopasowanie czyta Paperlessa i dopisuje tylko odnośnik zwrotny (pole „Firefly”, tag `firefly`) | dopasowanie musiałoby pobierać pliki i wysyłać je do Firefly |
| Zmiana zdania | odnośnik łatwo usunąć lub podmienić | trzeba usuwać pliki |
| Wada | link działa w domu (`192.168.51.12:8000`) albo przez Tailscale po zmianie hosta | — |

Odnośnik wystarcza, bo plik i tak żyje w Paperlessie. Załącznik w Firefly III przydałby się dopiero, gdyby Firefly miał działać bez Paperlessa.

## Jak to działa

1. **Odsiew poczty** (`poczta-odsiew`, co 10 min) rozpoznaje paragon lub rachunek **po adresie nadawcy i temacie**. Zapisuje go do `/mnt/crucial/dokumenty/consume/poczta/<etykieta>/`: PDF z załącznika albo, gdy go nie ma, cały mail jako `.eml`. Paperless nadaje tagi `poczta` i `paragon` albo `rachunki`. Odsiew zapisuje też kolejkę `/opt/poczta/stan/dokumenty/dokumenty.json`, w której jest tylko nazwa pliku, źródło, data, kwota, rodzaj i termin. Kolejka nie zawiera treści maila. Kontener poczty nie ma tokenu Paperlessa ani Firefly.
2. **Dopasowanie** (kontener `dokumenty` w stosie Firefly, co 30 min) czyta kolejkę, szuka dokumentu w Paperlessie po nazwie pliku (tylko odczyt, konto `dopasowanie`) i szuka wydatku w Firefly III. Gdy pasuje **dokładnie jedna** transakcja, wpisuje jej odnośnik. W pozostałych przypadkach dopisuje pozycję do listy do decyzji.

Przy pierwszym uruchomieniu odsiew przegląda archiwum od 1.01.2025.

## Gdzie widać dokument

| Gdzie | Co widać |
|---|---|
| Firefly, lista transakcji (konto, kategoria, wyszukiwanie) | kolumna **Dokument** zaraz po opisie; ikona otwiera dokument w Paperlessie w nowej karcie. Przy kilku dokumentach zamiast ikony jest ich liczba (np. „3 dokumenty”); otwiera najstarszy. Kliknięcie nagłówka „Dokument” pokazuje wszystkie transakcje z dokumentem |
| Firefly, strona transakcji | niebieska ramka nad szczegółami: przy jednym dokumencie przycisk **Dokument w Paperless**, przy kilku lista „data · rodzaj · tytuł” (rodzaj: e-mail, PDF, skan), od najstarszego. Bez dokumentu: szara podpowiedź, jak go dodać |
| Firefly, wyszukiwanie | `tag_is:paperless` — transakcje z dokumentem; `-tag_is:paperless` — bez dokumentu. Można łączyć, np. `tag_is:paperless category_is:Transport`. Działa też `has_any_external_url:true` |
| Paperless, dokument | pole **Firefly** z odnośnikiem do transakcji, tag `firefly` i pole **Ta sama transakcja** z pozostałymi dokumentami tej transakcji (klikalne) |
| Paperless, widok „Firefly: dokumenty z transakcją” | wszystkie dokumenty z transakcją, kolumna z odnośnikiem do Firefly |

Kolumnę i ramkę dodaje mała nakładka przed Firefly (kontener `nakladka`), bez zmian w samym Firefly. W domu odnośnik prowadzi do `http://192.168.51.12:8000`, przez Tailscale (`finanse.tail5ef6d5.ts.net`) do `https://docs.tail5ef6d5.ts.net`. Po aktualizacji Firefly, która zmieni wygląd stron, kolumna może zniknąć; transakcje i odnośniki zostają bez zmian, a filtr po tagu działa dalej.

## Kilka dokumentów do jednej transakcji

Do jednego zakupu bywa kilka dokumentów: mail z potwierdzeniem, faktura PDF, papierowy paragon. Łączy je Paperless, a Firefly tylko je pokazuje. Kluczem jest pole **Firefly** w dokumencie: wszystkie dokumenty z adresem tej samej transakcji należą do niej.

Jak dołączyć kolejny dokument (np. zeskanowany paragon):

1. W Firefly otwórz transakcję i skopiuj adres strony z paska przeglądarki (np. `http://192.168.51.12:8100/transactions/show/3210`; adres przez Tailscale `https://finanse.tail5ef6d5.ts.net/...` też działa).
2. W Paperlessie otwórz dokument, kliknij **Pola własne** (Custom fields) → **Firefly**, wklej adres i zapisz.
3. W ciągu 30 min:
   - transakcja w Firefly pokazuje wszystkie dokumenty (kolumna z liczbą, lista w ramce),
   - dokumenty w Paperlessie mają w polu **Ta sama transakcja** odnośniki do siebie nawzajem i tag `firefly`,
   - transakcja bez odnośnika dostaje odnośnik do najstarszego dokumentu i tag `paperless`.

Dokumenty jednej transakcji widać też w Paperlessie: widok „Firefly: dokumenty z transakcją” posortowany po polu „Firefly”, albo pole **Ta sama transakcja** w dowolnym z nich. Odnośniki w tym polu można też dopisywać ręcznie; Paperless sam dodaje odnośnik zwrotny.

Ograniczenia:

- Dokumenty dodane z Twojego konta (np. skan wrzucony ręcznie) są dla konta `dopasowanie` tylko do odczytu. Takiemu dokumentowi pole „Firefly” wpisujesz sam; odnośnik w „Ta sama transakcja” dostanie od pozostałych dokumentów, bo Paperless dopisuje go po obu stronach.
- Transakcja z podziałem (split) pokazuje dokumenty, ale nic się w niej nie zapisuje.
- Adres transakcji, której nie ma (usunięta, literówka), nic nie łączy; numery takich transakcji są w stanie (`sync.brak_transakcji`).
- Wpis z listy do decyzji, którego dokumentowi wpiszesz pole „Firefly”, znika z listy (status „połączono”).

Tag `paperless`, pole „Firefly” i tag `firefly` dopisuje ten sam kontener `dokumenty` co 30 min, także dla odnośników wpisanych ręcznie (lista do decyzji). Usunięcie odnośnika z transakcji **nie** usuwa ich samo: wtedy usuń tag `paperless` w transakcji oraz pole i tag w Paperlessie ręcznie.

## Źródła i reguły

| Źródło | Nadawca | Dopasowanie |
|---|---|---|
| Bolt | `receipts@bolt.eu`, `receipts-poland@bolt.eu` (przejazd, karnet) | ta sama kwota, transakcja od 2 dni przed do 5 dni po mailu; przy kilku: nazwa „bolt” w opisie, potem najbliższa data |
| Uber, Uber Eats, Uber One | `noreply@uber.com`, `uberone@uber.com` (przejazd, zamówienie, płatność) | jak Bolt |
| Enea, należność | `powiadomienia@ebok.enea.pl`, „Należność … wynosi X zł, z terminem płatności do dnia …” | ta sama kwota i „enea” w opisie, do 10 dni po terminie płatności; gdy żadnego wydatku z tą kwotą nie ma: ostatnia zaliczka „Opłata za prąd” z „enea” w opisie w ciągu 31 dni przed terminem (nie wcześniej niż 2 dni przed mailem) |
| Enea, rozliczenie | to samo, „Wynik rozliczenia … wynosi X zł” | pierwsza wpłata zaliczki „Opłata za prąd” po mailu (do 40 dni) |
| Przelewy24 | `no-reply@przelewy24.pl`, „Nowa transakcja płatnicza” i „Potwierdzenie” | jak Bolt; oba maile jednej płatności dają **jeden** dokument (numer `P24-…`) |
| Tpay | `noreply@tpay.com`, „Nowa transakcja płatnicza” i „Potwierdzenie transakcji” | jak Bolt; jeden dokument na numer `TR-…` |
| Curve | `support@imaginecurve.com`, „Curve Receipt: Purchase at …” (kwota w PLN) | jak Bolt, przy kilku: „crv” w opisie. „Updated Curve Receipt” (zmiana karty) to ten sam zakup, bez drugiego dokumentu |
| ZEC (ciepło) | `ebok@zec-service.com.pl`, „Wartość faktury brutto … Termin zapłaty …” | faktura jest płacona stałym zleceniem w stałej kwocie, z numerem odbiorcy w tytule: ostatnie takie zlecenie przed terminem, najwcześniej 10 dni przed mailem |
| Ikano (rata) | `obsluga.klienta@ikano.pl`, „Zestawienie operacji za …”, „Suma wpłat … wynosi X zł” | ta sama kwota i „ikano” w opisie, do 40 dni **przed** mailem (zestawienie przychodzi po spłacie) |

Raty Enei ([HOM-217](https://linear.app/pawel-linkshell-homelab/issue/HOM-217)): w styczniu Enea wysyła kilka faktur prognozowych naraz, każdą z innym terminem (np. 150,87 zł do 12.03 i 150,87 zł do 12.05; to nie duplikaty). Nie płaci się ich osobnym przelewem: płaci je stałe zlecenie „Opłata za prąd” około 4. dnia miesiąca, w kwocie zaliczki (np. 200 zł), a różnicę wyrównuje rozliczenie. Dlatego rata dostaje zaliczkę z miesiąca swojego terminu. Bierze się zawsze ostatnią zaliczkę przed terminem; gdy ma już inny dokument (np. dwie raty z tym samym terminem), rata idzie do decyzji, a starsza zaliczka nie jest brana w zastępstwie.

Przejazd Bolt za 0,00 zł (opłacony karnetem) nie jest dokumentem. Mail Enea bez kwoty trafia do Paperlessa, ale bez dopasowania; tak samo zestawienie Ikano bez wpłat i zakup Curve w innej walucie niż PLN.

Ten sam zakup bywa opisany dwa razy: przejazd Bolt opłacony kartą Curve albo Traficar przez Przelewy24 kartą Curve. Transakcja dostaje wtedy jeden dokument (ten, który pierwszy pasował), a drugi zostaje w Paperlessie bez odnośnika i **nie** trafia na listę do decyzji (stan `inny-dokument`). Zakup Curve bez transakcji (karta, której nie ma w Firefly, np. Citi) też nie jest do decyzji (stan `bez-transakcji`).

Zdjęcia paragonów (skany z aplikacji Paperlessa) nie przychodzą z poczty: czyta je automat paragonów ([Finanse: paragony](finanse.md#automat-paragonów-etap-2), [HOM-331](https://linear.app/pawel-linkshell-homelab/issue/HOM-331)) i wpisuje na osobną listę (źródło `skan`). Dopasowanie jak Bolt: ta sama kwota, od 2 dni przed zakupem do 5 dni po nim; przy kilku wydatkach nazwa sklepu z paragonu w opisie (bez polskich znaków), potem najbliższa data. Paragon zapłacony gotówką bez wydatku nie jest do decyzji (`bez-transakcji`). Gdy wydatek ma już inny dokument (np. fakturę z poczty), skan dołącza do niego jako „Ta sama transakcja” (`inny-dokument`).

Po dodaniu źródeł odsiew raz przegląda archiwum od 1.01.2025 jeszcze raz (`DOK_WERSJA`); dokumenty, które już są, pomija.

### PDF-y od dowolnych firm (folder `zalaczniki`)

Od [HOM-108](https://linear.app/pawel-linkshell-homelab/issue/HOM-108) odsiew zapisuje też PDF-y od pozostałych firm (faktury, rachunki, potwierdzenia, np. Orange, Empik, sklepy internetowe) do `consume/poczta/zalaczniki`; Paperless daje im tag `zalaczniki`. Te pliki nie mają wpisu w kolejce odsiewu. Od [HOM-413](https://linear.app/pawel-linkshell-homelab/issue/HOM-413) dopasowanie samo przegląda w Paperlessie dokumenty z tagiem `zalaczniki`:

- **Kwota i data pochodzą z dokumentu, nie z maila.** Kwota: pole „Kwota” w Paperlessie (wypełnia je automat terminów), a gdy jest puste, wszystkie kwoty z tekstu dokumentu (OCR). Data: data dokumentu w Paperlessie.
- **Połączenie** wymaga dwóch rzeczy naraz: wydatek ma jedną z kwot dokumentu i jest zaksięgowany od 5 dni przed datą dokumentu do 45 dni po niej, **oraz** słowo z nazwy odbiorcy wydatku (np. „orange”, „empik”) jest w tekście dokumentu. Słowa ogólne („sklep”, „polska”, „płatność”, „payu”) i nazwy miast się nie liczą. Przy kilku takich wydatkach wygrywa najbliższa data; gdy to nie rozstrzyga, pozycja idzie do decyzji.
- **Sama kwota nigdy nie łączy.** Gdy największa kwota dokumentu (zwykle „do zapłaty”/„razem”) pasuje do wydatku w ciągu 3 dni, ale nazwy brak (np. faktura sprzedawcy z Allegro, a w banku „PayU”), pozycja trafia na listę do decyzji z tym kandydatem (powód „zgadza się tylko kwota”).
- Szczegółowe zestawienie (np. biling Orange z wieloma kwotami) przegrywa z fakturą tego samego dnia: najpierw idą dokumenty z mniejszą liczbą kwot.

Poza listą do decyzji zostają:

| Stan | Kiedy |
|---|---|
| `bez-kwoty` | w dokumencie nie ma żadnej kwoty (uchwała, zaświadczenie, e-recepta, bilet bez ceny) |
| `przed-firefly` | dokument jest starszy niż najstarszy wydatek w Firefly |
| `bez-transakcji` | brak wydatku, a dokument nie wygląda na płatność (nie jest typu „Faktura” ani „Rachunek/paragon” i nie ma słów „faktura”, „rachunek”, „do zapłaty”, „zapłacono”, „potwierdzenie zapłaty”) albo jest starszy niż rok (archiwum poczty) |
| `data-niepewna` | Paperless nie odczytał daty i wpisał dzień importu, a mail jest starszy; dokument wraca do sprawdzenia, gdy data w Paperlessie się zmieni (ręcznie albo po [HOM-414](https://linear.app/pawel-linkshell-homelab/issue/HOM-414)) |
| `inny-dokument` | pasujący wydatek ma już inny dokument |

Faktura lub rachunek z ostatniego roku bez pasującego wydatku idzie na listę do decyzji („brak transakcji”). Nowe dokumenty są sprawdzane przy każdym przebiegu przez 60 dni od daty dokumentu, bo wydatek przychodzi z banku następnego dnia albo później.

### Bezpieczeństwo

- Mail to niezaufane dane: nadawcę można podrobić. Dlatego dopasowanie **tylko dopisuje odnośnik**, i to wyłącznie do transakcji, która nie ma innego, oraz tag `paperless` do transakcji z odnośnikiem. Nie zmienia kwot, kategorii ani opisów i nie uruchamia reguł ani webhooków. W Paperlessie wpisuje tylko puste pole „Firefly”, dodaje tag `firefly` i dopisuje odnośniki w polu „Ta sama transakcja” (nigdy ich nie usuwa).
- Podrobiony nadawca może wrzucić do Paperlessa dowolny PDF albo mail, tak jak każdy załącznik w poczcie. Paperless tylko go czyta i opisuje; niczego z niego nie uruchamia.
- Transakcja z podziałem (split) jest zawsze do decyzji, bo zapis przez API usunąłby pozostałe części.
- Dopasowanie z poczty daje transakcji najwyżej jeden dokument. Kolejne dokumenty dołączasz tylko Ty, polem „Firefly” w Paperlessie. Wpis bez pewnego dopasowania trafia na listę do decyzji i nic się nie zmienia.
- Tokeny: Firefly `/opt/firefly/sekrety/dokumenty-dopasowanie` (osobny Personal Access Token), Paperless `/opt/firefly/sekrety/paperless-dopasowanie` (konto `dopasowanie`: podgląd dokumentów i zmiana dokumentu, używana tylko do pól „Firefly” i „Ta sama transakcja” oraz tagu `firefly`). Oba pliki mają tryb 600.

## Lista do decyzji

Liczba pozycji jest w stopce dziennego raportu poczty („🧾 Dokumenty z poczty do decyzji w Firefly: N”), a cała lista z odnośnikami w pełnym raporcie poczty (link w powiadomieniu, logowanie do webmaila), w zwiniętej sekcji pod terminami. Kontener poczty czyta ją z pliku stanu dopasowania (`/opt/firefly/stan/dokumenty.json`, tylko odczyt); nie dostaje żadnego tokenu.

Ta sama lista w CT 101:

```bash
cd /opt/firefly && docker compose exec dokumenty python /app/dokumenty.py raport
```

Każdy wiersz to data, źródło, kwota i powód, a po nim odnośnik do dokumentu i do transakcji-kandydatów. Odnośnik wpisujesz ręcznie w transakcji (**Edytuj**, pole „External URL”) albo zostawiasz pozycję bez odnośnika. Powody:

| Powód | Co znaczy |
|---|---|
| brak transakcji | brak wydatku z tą kwotą w oknie dat, np. zapłacone kartą banku, który jeszcze nie jest podłączony |
| kilka transakcji | kilka wydatków pasuje równie dobrze |
| zgadza się tylko kwota | PDF od firmy (`zalacznik`): kwota „razem” pasuje do wydatku w ciągu 3 dni, ale w dokumencie nie ma nazwy odbiorcy; sprawdź kandydata |
| kandydat ma już inny odnośnik | jedyny pasujący wydatek ma już inny dokument |
| transakcja z podziałem | pasuje transakcja z kilkoma częściami |
| brak w Paperless | Paperless nie wczytał pliku w ciągu 2 dni, np. odrzucił go jako duplikat pliku dodanego wcześniej ręcznie (sprawdź **Pliki → Zadania** w Paperlessie) |

Pozycje starsze niż 60 dni nie są już sprawdzane. Po zmianie reguł (nowa wersja w `dokumenty.py`) każda pozycja do decyzji jest sprawdzana jeszcze raz, bez względu na wiek.

## Pomiar (2026-11-13, poczta i transakcje od 2025)

| Źródło | Dopasowane | Do decyzji |
|---|---|---|
| Bolt | 73 z 84 (87%) | 8 brak transakcji, 2 kilka, 1 kandydat zajęty |
| Uber | 13 z 15 | 2 brak transakcji |
| Enea, należność | 1 z 15 | 14 brak transakcji |
| Enea, rozliczenie | 1 z 5 | 4: kilka faktur na jedną zaliczkę |

Żadna transakcja nie dostała dwóch dokumentów. Enea dopasowywała się słabo, bo należności to raty płacone stałą zaliczką, a nie przelewem z tą kwotą.

Po regule rat (HOM-217, próba na tych samych danych): **100 dopasowanych, 19 do decyzji** (było 88 i 31). Enea, należność: 13 z 15; zostały 5,60 zł (ten sam termin co inna rata, zaliczka zajęta) i 15,41 zł (mail 19.10, termin 2.11, w tym oknie nie było zaliczki). Pozostałe źródła doszły w [HOM-216](https://linear.app/pawel-linkshell-homelab/issue/HOM-216), niżej.

### Nowe źródła (HOM-216, 2026-11-13, próba bez zapisu na tych samych danych)

| Źródło | Maile | Dokumenty | Dopasowane | Do decyzji | Bez decyzji |
|---|---|---|---|---|---|
| Curve | 334 | 280 | 181 | 9 kilka transakcji | 44 drugi dokument, 38 bez transakcji, 8 bez kwoty w PLN |
| Przelewy24 | 75 | 71 | 59 | 6 brak transakcji, 2 kilka | 4 drugi dokument |
| Tpay | 47 | 25 | 22 | 2 brak transakcji | 1 drugi dokument |
| ZEC | 23 | 23 | 23 (zlecenie stałe) | — | — |
| Ikano | 19 | 19 | 15 | — | 4 zestawienia bez wpłat |

Żadna transakcja nie dostała dwóch dokumentów. W opisie zadania kwota ZEC miała być tylko w PDF, ale w mailach od 2025 jest w treści (PDF-u ZEC nie wysyła). Spliit nie wysyła maili z paragonami (w archiwum nie ma ani jednego), więc nie ma tu czego łączyć.

### Pomiar PDF-ów od firm (HOM-413, 2026-11-23, próba bez zapisu)

81 dokumentów z tagiem `zalaczniki` (głównie archiwum poczty 2011–2019 z pierwszych porcji HOM-108):

| Wynik | Liczba |
|---|---|
| połączone | 7 (4 faktury Orange, 2 faktury morele.net, potwierdzenie zapłaty czynszu) |
| na liście do decyzji | 0 |
| bez kwoty | 25 |
| data niepewna (dzień importu) | 18 |
| bez transakcji (stare albo nie płatność) | 16 |
| sprzed Firefly | 13 |
| drugi dokument tego samego wydatku | 2 (szczegóły bilingu Orange, druga strona potwierdzenia) |

Firefly ma wydatki od 2017 roku, więc część archiwum da się połączyć. Nowe PDF-y z bieżącej poczty idą tą samą drogą co 30 min.

## Wdrożenie

Opis techniczny: [`.ai/modules/firefly/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/README.md), sekcja „Dokumenty z poczty”.
