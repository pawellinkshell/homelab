# Finanse: paragony i rachunki z poczty

Paragony i rachunki przychodzące mailem trafiają same do Paperlessa, a transakcja w Firefly III dostaje odnośnik do tego dokumentu ([HOM-171](https://linear.app/pawel-linkshell-homelab/issue/HOM-171)). Odnośnik jest w polu transakcji „External URL” (adres zewnętrzny); kliknięcie otwiera paragon w Paperlessie. Od [HOM-225](https://linear.app/pawel-linkshell-homelab/issue/HOM-225) dokument widać od razu: kolumna „Dokument” na listach transakcji, przycisk na stronie transakcji, filtr po tagu `paperless` i odnośnik zwrotny w Paperlessie (sekcja [Gdzie widać dokument](#gdzie-widać-dokument)).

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
| Firefly, lista transakcji (konto, kategoria, wyszukiwanie) | kolumna **Dokument** zaraz po opisie; ikona otwiera dokument w Paperlessie w nowej karcie. Kliknięcie nagłówka „Dokument” pokazuje wszystkie transakcje z dokumentem |
| Firefly, strona transakcji | niebieska ramka „Do tej transakcji jest dokument w Paperless.” z przyciskiem **Otwórz dokument**, nad szczegółami |
| Firefly, wyszukiwanie | `tag_is:paperless` — transakcje z dokumentem; `-tag_is:paperless` — bez dokumentu. Można łączyć, np. `tag_is:paperless category_is:Transport`. Działa też `has_any_external_url:true` |
| Paperless, dokument | pole **Firefly** z odnośnikiem do transakcji i tag `firefly` |
| Paperless, widok „Firefly: dokumenty z transakcją” | wszystkie dokumenty z transakcją, kolumna z odnośnikiem do Firefly |

Kolumnę i ramkę dodaje mała nakładka przed Firefly (kontener `nakladka`), bez zmian w samym Firefly. W domu odnośnik prowadzi do `http://192.168.51.12:8000`, przez Tailscale (`finanse.tail5ef6d5.ts.net`) do `https://docs.tail5ef6d5.ts.net`. Po aktualizacji Firefly, która zmieni wygląd stron, kolumna może zniknąć; transakcje i odnośniki zostają bez zmian, a filtr po tagu działa dalej.

Tag `paperless`, pole „Firefly” i tag `firefly` dopisuje ten sam kontener `dokumenty` co 30 min, także dla odnośników wpisanych ręcznie (lista do decyzji). Usunięcie odnośnika z transakcji **nie** usuwa ich samo: wtedy usuń tag `paperless` w transakcji oraz pole i tag w Paperlessie ręcznie.

## Źródła i reguły

| Źródło | Nadawca | Dopasowanie |
|---|---|---|
| Bolt | `receipts@bolt.eu`, `receipts-poland@bolt.eu` (przejazd, karnet) | ta sama kwota, transakcja od 2 dni przed do 5 dni po mailu; przy kilku: nazwa „bolt” w opisie, potem najbliższa data |
| Uber, Uber Eats, Uber One | `noreply@uber.com`, `uberone@uber.com` (przejazd, zamówienie, płatność) | jak Bolt |
| Enea, należność | `powiadomienia@ebok.enea.pl`, „Należność … wynosi X zł, z terminem płatności do dnia …” | ta sama kwota i „enea” w opisie, do 10 dni po terminie płatności |
| Enea, rozliczenie | to samo, „Wynik rozliczenia … wynosi X zł” | pierwsza wpłata zaliczki „Opłata za prąd” po mailu (do 40 dni) |

Przejazd Bolt za 0,00 zł (opłacony karnetem) nie jest dokumentem. Mail Enea bez kwoty trafia do Paperlessa, ale bez dopasowania.

### Bezpieczeństwo

- Mail to niezaufane dane: nadawcę można podrobić. Dlatego dopasowanie **tylko dopisuje odnośnik**, i to wyłącznie do transakcji, która nie ma innego, oraz tag `paperless` do transakcji z odnośnikiem. Nie zmienia kwot, kategorii ani opisów i nie uruchamia reguł ani webhooków. W Paperlessie wpisuje tylko puste pole „Firefly” i dodaje tag `firefly`.
- Podrobiony nadawca może wrzucić do Paperlessa dowolny PDF albo mail, tak jak każdy załącznik w poczcie. Paperless tylko go czyta i opisuje; niczego z niego nie uruchamia.
- Transakcja z podziałem (split) jest zawsze do decyzji, bo zapis przez API usunąłby pozostałe części.
- Jedna transakcja dostaje najwyżej jeden dokument. Wpis bez pewnego dopasowania trafia na listę do decyzji i nic się nie zmienia.
- Tokeny: Firefly `/opt/firefly/sekrety/dokumenty-dopasowanie` (osobny Personal Access Token), Paperless `/opt/firefly/sekrety/paperless-dopasowanie` (konto `dopasowanie`: podgląd dokumentów i zmiana dokumentu, używana tylko do pola „Firefly” i tagu `firefly`). Oba pliki mają tryb 600.

## Lista do decyzji

W CT 101:

```bash
cd /opt/firefly && docker compose exec dokumenty python /app/dokumenty.py raport
```

Każdy wiersz to data, źródło, kwota i powód, a po nim odnośnik do dokumentu i do transakcji-kandydatów. Odnośnik wpisujesz ręcznie w transakcji (**Edytuj**, pole „External URL”) albo zostawiasz pozycję bez odnośnika. Powody:

| Powód | Co znaczy |
|---|---|
| brak transakcji | brak wydatku z tą kwotą w oknie dat, np. zapłacone kartą banku, który jeszcze nie jest podłączony |
| kilka transakcji | kilka wydatków pasuje równie dobrze |
| kandydat ma już inny odnośnik | jedyny pasujący wydatek ma już inny dokument |
| transakcja z podziałem | pasuje transakcja z kilkoma częściami |
| brak w Paperless | Paperless nie wczytał pliku w ciągu 2 dni, np. odrzucił go jako duplikat pliku dodanego wcześniej ręcznie (sprawdź **Pliki → Zadania** w Paperlessie) |

Pozycje starsze niż 60 dni nie są już sprawdzane.

## Pomiar (2026-11-13, poczta i transakcje od 2025)

| Źródło | Dopasowane | Do decyzji |
|---|---|---|
| Bolt | 73 z 84 (87%) | 8 brak transakcji, 2 kilka, 1 kandydat zajęty |
| Uber | 13 z 15 | 2 brak transakcji |
| Enea, należność | 1 z 15 | 14 brak transakcji |
| Enea, rozliczenie | 1 z 5 | 4: kilka faktur na jedną zaliczkę |

Żadna transakcja nie dostała dwóch dokumentów. Enea dopasowuje się słabo, bo większości należności nie widać jako przelewu z tą kwotą. Pozostałe źródła (Przelewy24 i Tpay, które wysyłają po dwa maile na płatność; ZEC z kwotą tylko w PDF; Ikano, Curve, Spliit) mają osobne zadania w Linear.

## Wdrożenie

Opis techniczny: [`deploy/firefly/README.md`](https://github.com/pawellinkshell/homelab/blob/main/deploy/firefly/README.md), sekcja „Dokumenty z poczty”.
