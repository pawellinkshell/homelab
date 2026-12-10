# Finanse: kredyty i raty

Wszystkie kredyty i raty są w Firefly III jako **zobowiązania** ([lista](http://192.168.51.12:8100/accounts/liabilities)). Saldo zobowiązania to kwota pozostała do spłaty; Firefly III odejmuje ją od wartości netto. Stan na 11.11.2026 ([HOM-147](https://linear.app/pawel-linkshell-homelab/issue/HOM-147)).

Dokumenty są w [Paperlessie](http://192.168.51.12:8000). Ogólny opis finansów: [Finanse domowe](finanse.md).

## Co i kiedy płacisz

| Dzień miesiąca | Zobowiązanie | Rata | Zostało (11.11.2026) | Koniec |
|---|---|---|---|---|
| 1. | Ikano – raty IKEA (umowa 51753416) | 122,73 zł | 859,00 zł (7 rat) | 06.2027, ostatnia 122,62 zł |
| 1. | Ikano – raty IKEA (umowa 52490042) | 479,80 zł | 5757,54 zł (12 rat) | 01.11.2027, ostatnia 479,74 zł |
| 3. | Alior – raty iPhone (BLP0079181919) | 127,90 zł | 5883,28 zł (46 rat) | 23.09.2030, ostatnia 127,78 zł |
| 6. | PKO BP – ubezpieczenie spłaty kredytu | ok. 135 zł | — | razem z kredytem |
| 15. | PKO BP – kredyt hipoteczny | 3509,77 zł | 486 866,36 zł | — |

Razem: 4240,20 zł rat miesięcznie i ok. 135 zł ubezpieczenia. Dni przy ratach 0% to dni Twoich zleceń stałych, nie terminy z umów.

## Kredyt hipoteczny PKO BP

| | |
|---|---|
| Rachunek kredytu | 92 1020 4900 0000 8196 3151 4330 |
| Oprocentowanie | 7,45% od 01.11.2024: stała stopa bazowa na 5 lat, marża 1,05% |
| Rata | 3509,77 zł, 15. dnia miesiąca, z konta PKO BP |
| Ubezpieczenie spłaty | ok. 135 zł, 6. dnia miesiąca, z karty kredytowej PKO |
| Zadłużenie | 486 866,36 zł po racie z 15.10.2026 |
| Dokumenty | [zawiadomienia o ratach i wnioski](http://192.168.51.12:8000/documents?tags__name__iexact=poczta-pko-kredyt) (etykieta `poczta-pko-kredyt`); ostatnie: [15.07.2026](http://192.168.51.12:8000/documents/169/details) |

Bank pobiera ratę dwiema operacjami. Kapitał zmniejsza zobowiązanie „PKO BP – kredyt hipoteczny”. Odsetki są wydatkiem „PKO BP – odsetki kredytu hipotecznego”. Nowe raty rozdzielają się same (reguły w grupie subskrypcji).

Saldo początkowe w Firefly III to 503 359,17 zł na 15.10.2022, z zawiadomienia banku z 01.10.2022. Od tego dnia do 15.10.2026 bank pobrał kapitał 38 razy (w pozostałych miesiącach rata była samymi odsetkami), razem 16 492,81 zł. Wynik, 486 866,36 zł, zgadza się z zawiadomieniem z 15.07.2026: 488 235,37 zł na dzień pisma i 486 866,36 zł po racie z 15.10.2026.

Harmonogram z ostatniego zawiadomienia:

| Termin | Kapitał | Odsetki | Zadłużenie po racie |
|---|---|---|---|
| 15.11.2026 | 429,17 | 3080,60 | 486 437,19 |
| 15.12.2026 | 531,18 | 2978,59 | 485 906,01 |
| 15.01.2027 | 435,25 | 3074,52 | 485 470,76 |
| 15.02.2027 | 438,00 | 3071,77 | 485 032,76 |
| 15.03.2027 | 737,77 | 2772,00 | 484 294,99 |
| 15.04.2027 | 445,44 | 3064,33 | 483 849,55 |
| 15.05.2027 | 547,02 | 2962,75 | 483 302,53 |
| 15.06.2027 | 451,72 | 3058,05 | 482 850,81 |
| 15.07.2027 | 553,14 | 2956,63 | 482 297,67 |
| 15.08.2027 | 458,08 | 3051,69 | 481 839,59 |
| 15.09.2027 | 460,98 | 3048,79 | 481 378,61 |
| 15.10.2027 | 562,15 | 2947,62 | 480 816,46 |

Umowy kredytu nie ma w poczcie ani w Paperlessie (podpisana w oddziale, czerwiec 2022), więc kwoty początkowej i daty końca nie znamy z dokumentu. Najstarsze znane zadłużenie to 503 359,17 zł (lipiec 2022). W miesiącach rządowych wakacji kredytowych (2022–2024) bank nie pobierał raty albo pobierał same odsetki. Przy obecnej racie i stopie spłata potrwa jeszcze ok. 26–27 lat (szacunek, do ok. 2053).

Bank przysyła nowe zawiadomienie co pół roku (styczeń, lipiec) i przy zmianie stopy. Trafia z poczty do Paperlessa.

## Raty 0% w trakcie spłaty

| Zobowiązanie | Umowa | Kwota | Raty | Dokumenty |
|---|---|---|---|---|
| Ikano – raty IKEA | 51753416 | 2454,49 zł | 20: 19 × 122,73 zł i 122,62 zł; 05.11.2025–06.2027 | tylko e-maile banku; umowa w zipie, PDF na kod z SMS-a |
| Ikano – raty IKEA | 52490042 | 9595,94 zł | 20: 19 × 479,80 zł i 479,74 zł; 05.04.2026–01.11.2027 | tylko e-maile banku; umowa i harmonogram w zipie, PDF na kod z SMS-a |
| Alior – raty iPhone | BLP0079181919 z 23.04.2026 | 6394,88 zł | 50: 49 × 127,90 zł i 127,78 zł; 24.08.2026–23.09.2030 | [umowa](http://192.168.51.12:8000/documents/31/details), [harmonogram](http://192.168.51.12:8000/documents/136/details) |

## Spłacone

Zamknięte zobowiązania są w Firefly III nieaktywne, z saldem 0 i datą spłaty w notatce.

| Zobowiązanie | Umowa | Kwota | Spłacone | Dokumenty |
|---|---|---|---|---|
| Santander Consumer – okulary | 820006522615 z 27.01.2026 | 1321,00 zł, 10 × 132,10 zł | 04.11.2026 | [umowa](http://192.168.51.12:8000/documents/346/details) |
| Ikano – raty IKEA | 51714566 | 5319,71 zł, 9 × 531,98 zł i 531,89 zł | 01.07.2026 (zamknięcie 08.07.2026) | tylko e-maile banku |
| Alior – pożyczka | BLP0063234037 | 976,00 zł, 20 × 48,80 zł | 02.09.2026; ostatnią ratę Alior pobrał sam z konta Alior, z 0,14 zł odsetek karnych | [umowa](http://192.168.51.12:8000/documents/27/details), [harmonogram](http://192.168.51.12:8000/documents/134/details), [wyciąg](http://192.168.51.12:8000/documents/41/details) |
| Alior – raty | BLP0062938051 | 1912,78 zł, 20 rat | 04.05.2026; 0,02 zł nadpłaty | [umowa](http://192.168.51.12:8000/documents/28/details), [harmonogram](http://192.168.51.12:8000/documents/135/details) |
| BNP Paribas – kredyt ratalny | R01R24-23369396 z 20.08.2024 | 5480,34 zł, 19 × 274,02 zł i 273,96 zł | 09.04.2026 (potwierdzenie 15.04.2026) | potwierdzenie w archiwum poczty |
| Credit Agricole – raty | 2010022010007194 z 13.07.2024 | 518,90 zł, 10 × 51,89 zł | 04.07.2025 | [umowa](http://192.168.51.12:8000/documents/252/details), [harmonogram](http://192.168.51.12:8000/documents/255/details) |

Starsze raty (Credit Agricole 1075340010025979, Santander 820001540606, Millennium, Alior BLP0040514315; spłacone do 2022) zostały zwykłymi wydatkami.

## Subskrypcje, zlecenia stałe i przelewy własne

Stałe opłaty (raty, prąd, woda, internet, czynsz, ogrzewanie, podatki, ubezpieczenia) są w Firefly III jako [subskrypcje](http://192.168.51.12:8100/bills). Stan na 15.11.2026 ([HOM-147](https://linear.app/pawel-linkshell-homelab/issue/HOM-147)).

- **Od kiedy i do kiedy:** pierwsza linia notatki subskrypcji, np. „Od 2025-11-01 do 2027-06-01 (ostatnia rata).” albo „Od 2024-08-04, bezterminowo.”. Druga linia: dzień płatności i co bank robi w dzień wolny.
- **Data subskrypcji** w Firefly III to pierwsza płatność zlecenia. Wyjątek: czynsz i fundusz remontowy mają 5. zamiast 7. dnia, bo Alior płaci je w dzień wolny wcześniej, a Firefly III nie zna dni wolnych i pokazałby opłacony miesiąc jako nieopłacony.
- **Data końca** jest ustawiona tylko przy ratach. Firefly III używa jej do przypomnień, ale dalej pokazuje kolejne terminy. Po ostatniej racie ustaw subskrypcję jako nieaktywną.
- **Przelewy własne** (Erste → Alior 6000 zł 5. dnia, Alior → PKO 3850 zł 7. dnia na ratę hipoteki) są [transakcjami cyklicznymi](http://192.168.51.12:8100/recurring) z harmonogramem i obsługą weekendu. Są **nieaktywne celowo**: przelew przychodzi z wyciągu banku, a aktywna transakcja cykliczna dodałaby go drugi raz.
- Transakcje łączy z subskrypcją reguła z grupy subskrypcji (numer umowy, odbiorca albo tytuł). Raty wyrównujące Ikano z konta Alior mają numer umowy w tytule, więc też trafiają na właściwą subskrypcję.

## Jak to działa w Firefly III

- Zobowiązanie ma saldo początkowe równe kwocie kredytu. Każda rata to wypłata z konta na zobowiązanie, więc saldo maleje.
- Przy ratach 0% bank zapłacił sklepowi, więc zakupu nie ma na żadnym koncie. Wydatkiem są raty.
- Nowe raty trafiają na zobowiązanie same: reguła subskrypcji rozpoznaje numer umowy w opisie przelewu.
- Nowy kredyt: załóż zobowiązanie (kwota, data, numer umowy w notatce), dodaj subskrypcję (data = pierwsza rata, data końca, notatka „Od … do …”) i regułę z numerem umowy, dopisz wiersz na tej stronie.
- Po ostatniej racie: ustaw zobowiązanie i jego subskrypcję jako nieaktywne, dopisz datę spłaty w notatce i przenieś wiersz do „Spłacone”.

## Strona „Kredyty i pożyczki” na Homepage

Strona [„Kredyty i pożyczki”](http://192.168.51.26:3000/#kredyty-i-pożyczki) pokazuje kafelek każdego **aktywnego** zobowiązania z Firefly III ([HOM-540](https://linear.app/pawel-linkshell-homelab/issue/HOM-540)). Nic nie jest wpisane na sztywno: kontener `dokumenty` (w `/opt/firefly`) co 30 minut czyta Firefly III (tylko odczyt) i zapisuje `stan/kredyty.json`.

- **Do spłaty** = saldo zobowiązania w Firefly III.
- **Rata** = kwota z subskrypcji ostatniej spłaconej raty (dla hipoteki przedział kwot z subskrypcji).
- **Pozostało** = kwota do spłaty podzielona przez ratę, w górę (ostatnia rata bywa o kilka groszy mniejsza), i miesiąc ostatniej raty. Tylko przy subskrypcji z datą końca; hipoteka jej nie ma, więc liczby rat nie ma.
- **Umowa** = dokumenty z Paperlessa na transakcji salda początkowego zobowiązania (od HOM-565 rozpoznawanej po typie transakcji; wcześniej omyłkowo była to najnowsza rata). Kliknięcie kafelka otwiera tę transakcję w Firefly III; ramka „Dokumenty” pokazuje tam umowę. Bez umowy kafelek ma bursztynową obwódkę logo i „⚠️ brak umowy w Paperless”.
- **Umowa dołącza się sama** ([HOM-557](https://linear.app/pawel-linkshell-homelab/issue/HOM-557)), gdy nazwa zobowiązania ma numer umowy (np. „Ikano – raty IKEA (umowa 51753416)”): co 30 minut kontener szuka tego numeru w Paperlessie (tytuł i tekst dokumentu). Dokument o tytule z „umowa”, „harmonogram” albo „aneks”, który nie ma jeszcze pola `Firefly`, dostaje link transakcji salda początkowego. Ręcznie ustawionego pola nie zmienia.
- **Jak dołączyć umowę ręcznie:** w Paperlessie w dokumencie umowy ustaw pole `Firefly` na link transakcji salda początkowego (ten, który otwiera kafelek). W ciągu 30 minut Firefly III dostaje link do dokumentu, a kafelek pokazuje umowę.
- **Następna rata i spłacono** ([HOM-565](https://linear.app/pawel-linkshell-homelab/issue/HOM-565)): termin i kwota najbliższej raty (na czerwono, gdy któraś jest zaległa), ile spłacono z kwoty z umowy i ile rat zostało.
- **Ostatni wyciąg** = najnowszy dokument z Paperlessa z numerem umowy w tytule albo tekście, poza umowami, harmonogramami, aneksami i polisami. Dla hipoteki numerem jest koniec numeru rachunku kredytu. Jeśli wyciąg podaje kwotę do spłaty (zestawienie Ikano), kafelek pokazuje ją obok salda z Firefly III.
- **Harmonogram rat** (rozwijany): raty opłacone z linkiem do transakcji w Firefly III (hipoteka: kapitał i odsetki to dwie transakcje, kwota jest ich sumą), potem raty do końca kredytu. Status: ✅ opłacona, ❌ zaległa (termin minął ponad 3 dni temu, a płatności nie ma), ⏳ następna, · planowana. Dla hipoteki przyszłe raty z kapitałem i odsetkami pochodzą z ostatniej „Informacji o wysokości raty” PKO (12 kolejnych). Raty opłacone liczy subskrypcja w Firefly III, więc rata bez podpiętej subskrypcji nie jest widoczna jako opłacona.
- **Szczegóły umowy** (rozwijane): kwota i oprocentowanie z Firefly III, konto, z którego idą raty, oraz najważniejsze dane z umowy (RRSO, koszt, termin raty z umowy, rachunek do spłaty, wcześniejsza spłata, co po spłacie). Dane z umów są w słowniku `LOAN_CONTRACTS` w `.ai/modules/homepage/kod/hoststats/dziedziny/uslugi.py` (klucz = numer zobowiązania w Firefly III); nowe zobowiązanie dopisuje się tam ręcznie, bez tego kafelek pokazuje tylko dane z Firefly III.
- Spłacone zobowiązanie (nieaktywne albo z saldem 0) znika ze strony samo.
- Testy: `python3 .ai/modules/firefly/kod/test_kredyty.py`; statusy rat liczą się w nich od stałej daty, więc wynik nie zależy od dnia uruchomienia ([HOM-1022](https://linear.app/pawel-linkshell-homelab/issue/HOM-1022)).
- Kafelek „Zobowiązania w Firefly” sumuje wszystko: kwotę do spłaty, raty miesięcznie (górne kwoty subskrypcji) i liczbę umów do dołączenia.
