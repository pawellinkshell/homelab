# Finanse domowe

Firefly III zbiera w jednym miejscu wszystkie konta i wydatki ([projekt „Finanse domowe”](https://linear.app/pawel-linkshell-homelab/project/finanse-domowe-41163a232ca6)). Opis techniczny: [`.ai/modules/firefly/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/firefly/kod).

| Co | Adres |
|---|---|
| Firefly III | [http://192.168.51.12:8100](http://192.168.51.12:8100) |
| Import (Data Importer) | [https://finanse.tail5ef6d5.ts.net:8443](https://finanse.tail5ef6d5.ts.net:8443), tylko przez Tailscale |
| Rozliczenia z partnerką (Spliit) | [http://192.168.51.12:8120](http://192.168.51.12:8120) · [https://rozliczenia.tail5ef6d5.ts.net](https://rozliczenia.tail5ef6d5.ts.net) |

Logujesz się swoim adresem e-mail. Hasło startowe i jego zmiana: [`.ai/modules/firefly/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/README.md), sekcja „Pierwsze logowanie”.

## Skąd biorą się dane

| Źródło | Na bieżąco | Historia | Stan (2026-11-12) |
|---|---|---|---|
| ING | Enable Banking, codziennie | wyciąg CSV | podłączone; historia wczytana |
| Revolut (PLN, waluty, kieszeń) | Enable Banking, codziennie, od 11.11.2026 | wyciągi CSV, po jednym na walutę | podłączone; historia od 2018 wczytana |
| PayPal | Enable Banking, codziennie | raport aktywności CSV | podłączone; płatność w walucie przeliczana po kursie NBP (tag `kurs-szacowany`) |
| VeloBank (dawniej Citi), karta kredytowa | Enable Banking, codziennie | wyciąg PDF, wpisy ręczne | podłączone; bank oddaje tylko spłaty, bez zakupów kartą |
| Alior (PLN, EUR) | Enable Banking, codziennie, od 7.11.2026 | wyciąg CSV (do 6.11.2026) | podłączone 24.11.2026; historia od 2017 wczytana |
| PKO BP, konto | Enable Banking, codziennie, od 16.11.2026 | wyciąg CSV | podłączone 23.11.2026; historia od 2022 wczytana |
| PKO BP, karta kredytowa | wyciąg PDF z poczty, co miesiąc | wyciągi PDF z archiwum poczty | 52 wyciągi wczytane |
| Erste (dawniej Santander), konto główne | Enable Banking, codziennie, od 12.11.2026 | wyciąg CSV (do 11.11.2026) | podłączone 23.11.2026; historia od 2021 wczytana |
| Kredyt hipoteczny i raty 0% (Ikano, Alior, Santander Consumer, BNP Paribas) | zobowiązania w Firefly III; raty widać na kontach | — | opis: [Finanse: kredyty i raty](finanse-zobowiazania.md) |
| Curve | nie importujemy | — | konto zamknięte, bez eksportu; obciążenia widać na kartach PKO |

Historię wczytały skrypty ([HOM-151](https://linear.app/pawel-linkshell-homelab/issue/HOM-151)). Wyciąg CSV pobieraj raz w miesiącu, dopóki bank nie jest podłączony przez Enable Banking. Podłączone banki pobierają się same, opis niżej, w sekcji „Codzienne pobieranie z banków”.

## Codzienne pobieranie z banków

Banki podłączone przez Enable Banking pobierają się same, codziennie o 05:30 ([HOM-150](https://linear.app/pawel-linkshell-homelab/issue/HOM-150)). Nic nie klikasz.

- Każde pobranie obejmuje ostatnie 7 dni. Transakcje, które już są w Firefly III, importer pomija po identyfikatorze z banku, więc nic się nie dubluje, a dzień przerwy nie tworzy luki.
- Każdy bank ma swój pierwszy dzień pobierania. Wcześniejsza historia pochodzi z wyciągów: Revolut, PayPal i VeloBank od 11.11.2026, ING od 12.11.2026.
- Płatność PayPal w obcej walucie bank oddaje tylko w tej walucie. Po pobraniu wpis dostaje kwotę w PLN po średnim kursie NBP z dnia płatności, kwotę w walucie obcej i tag `kurs-szacowany`. Dokładną kwotę z przewalutowania PayPal wpisuje dopiero import raportu aktywności CSV.
- Transakcje oczekujące (jeszcze nie zaksięgowane w banku) nie są pobierane.
- Przelew między dwoma własnymi kontami przychodzi z obu banków: wydatek w jednym, wpływ w drugim (np. doładowanie Revoluta kartą PKO). Po każdym pobraniu takie pary stają się jednym przelewem ([HOM-545](https://linear.app/pawel-linkshell-homelab/issue/HOM-545)). Para to ta sama kwota, najwyżej 3 dni różnicy i nazwa drugiego banku albo cyfry jego konta w opisie (np. „Revolut” na karcie, „\*1692” w Revolucie). Wydatek staje się przelewem, a wpływ jest usuwany. Gdy bank pobierze go ponownie, znów znika i nie liczy się jako nowa transakcja. Kilka pasujących kandydatów bez jednoznacznej kolejności nie jest łączonych, tylko wypisanych w logu `bank-sync` jako „NIEPEWNE”.
- Bank pozwala pobrać dane bez Twojego udziału tylko kilka razy na dobę (zwykle 4). Dlatego pobieranie jest raz dziennie, a nie co godzinę.

### Gdzie widać stan

Na Homepage (Finanse → Import z banków) każdy bank ma osobny kafelek z logo ([HOM-537](https://linear.app/pawel-linkshell-homelab/issue/HOM-537)). Nowo podłączony bank pojawia się sam po pierwszym pobraniu. Kafelek „Enable Banking — panel” zbiera wszystkie banki ze zgodą: logo, konta w Firefly przypisane do rachunków (najwyżej 4 ostatnie cyfry numeru) i datę końca zgody, ⚠️ na 14 dni przed końcem ([HOM-538](https://linear.app/pawel-linkshell-homelab/issue/HOM-538)).

Kafelek „Firefly III” (Finanse → Budżet i rozliczenia) pokazuje środki na kontach zamiast wartości netto: sumę w PLN, zadłużenie kart kredytowych, a pod spodem każdy bank z logo i sumą oraz jego konta z saldem ([HOM-539](https://linear.app/pawel-linkshell-homelab/issue/HOM-539)). Konta w walutach obcych są przeliczone średnim kursem NBP. Konta zamknięte (nieaktywne w Firefly III) nie są pokazywane. Karta kredytowa liczy się jako zadłużenie, nie jako środki. Konto trafiło do złego banku lub do „Inne konta”: dopisz je w `HOSTSTATS_FIREFLY_BANKI` w `/opt/homepage/.env` (np. `Konto wspólne=alior`).

| Na kafelku | Co oznacza |
|---|---|
| Pod nazwą | ✅ pobieranie działa · ⚠️ zgoda do odnowienia · ❌ krótki powód (limit pobrań banku, wygasła zgoda, brak dziennego pobrania, treść błędu; pełna treść po najechaniu) |
| Pierścień wokół logo | zielony, żółty albo czerwony: ten sam stan co wyżej |
| Nowe | ile nowych transakcji przyszło przy ostatnim pobraniu (zielone, gdy są) |
| Pobrano | data i godzina ostatniego pobrania; przy błędzie też ostatnie udane |
| Zgoda banku | data końca zgody Enable Banking |

Logo banku jest w repo w słowniku `LOGO` w `.ai/modules/homepage/kod/hoststats/dziedziny/wspolne.py` (klucz jak plik banku w bank-sync, np. `pko`). Bank bez wpisu dostaje ogólną ikonę banku.

Zgoda banku jest ważna 89 dni. Na 14 dni przed końcem kafelek pokazuje ⚠️, po terminie ❌.

### Odnowienie zgody albo nowy bank (Ty)

1. Włącz Tailscale i otwórz [Import](https://finanse.tail5ef6d5.ts.net:8443). Bank odsyła przeglądarkę na adres HTTPS, dlatego nie da się tego zrobić spoza Tailscale.
2. Wybierz **Enable Banking**, bank, zaloguj się w banku i potwierdź dostęp.
3. Przypisz rachunki banku do kont w Firefly III i dokończ import.
4. Nic więcej. Najbliższe dzienne pobieranie (5:30) samo zapisuje zgodę: przy odnowieniu zostaje dotychczasowy pierwszy dzień, nowy bank zaczyna dzień po końcu historii z wyciągu. Kafelek pokazuje nową datę ważności zgody po tym przebiegu.

Import w importerze sięga 90 dni wstecz, więc płatności sprzed pierwszego dnia przychodzą drugi raz, obok historii z wyciągu. Dzienne pobieranie samo usuwa takie kopie, gdy na tym samym koncie jest wpis z wyciągu z tą samą kwotą najwyżej 3 dni dalej ([HOM-603](https://linear.app/pawel-linkshell-homelab/issue/HOM-603)). Płatność, której wyciąg nie miał, zostaje. Przypadki niejednoznaczne (np. dwie kawy po 12 zł, a kopia jedna) zostają bez zmian i trafiają do logu. Szczegóły: [`.ai/modules/firefly/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/README.md), sekcja „Dzienne pobieranie z banków”. Wcześniej trzeba było to robić ręcznie: w Erste 79 duplikatów, w Alior 19.

Każdego dnia po pobraniu saldo każdego konta w Firefly III jest porównywane z saldem, które podaje bank ([HOM-605](https://linear.app/pawel-linkshell-homelab/issue/HOM-605)). Kafelek banku na stronie Finanse ma wiersz „Saldo”: ✅ zgodne z bankiem albo ⚠️ z różnicą na koncie (np. „w Firefly o 12,50 zł mniej niż w banku”); różnica trafia też do „Do zrobienia dla mnie”. Zgodne saldo oznacza, że w Firefly nie brakuje transakcji i nie ma duplikatów, bez względu na przyczynę. Przy karcie kredytowej bank podaje zadłużenie jako kwotę dodatnią (a saldo dostępne to limit minus zadłużenie), a Firefly III trzyma je jako ujemne; porównanie uwzględnia ten znak i pomija saldo dostępne.

### Dostęp do importera

Data Importer nie ma własnego logowania i działa z Twoim tokenem Firefly III. Dlatego nie ma portu w sieci domowej: otwiera się tylko przez Tailscale (`https://finanse.tail5ef6d5.ts.net:8443`), czyli z urządzeń zalogowanych do Twojej sieci Tailscale. Firefly III dalej działa w domu pod `http://192.168.51.12:8100`.

## Import wyciągu CSV

1. W banku pobierz historię rachunku jako CSV.
2. Włącz Tailscale i otwórz [Import](https://finanse.tail5ef6d5.ts.net:8443), wybierz **Importuj plik**, wskaż plik.
3. Przy pierwszym pliku z danego banku przypisz kolumny (data, kwota, opis, kontrahent) i konto. Zapisz konfigurację: następny plik z tego banku importuje się bez pytań.
4. Importer pomija transakcje, które już są w Firefly III, więc okresy wyciągów mogą się nakładać.

Przelew między własnymi kontami oznacz jako **transfer**, inaczej policzy się jako wydatek i przychód.

## Import historii z wyciągów (skrypty)

Importer w przeglądarce nie radzi sobie z tysiącami transakcji naraz, dlatego pełną historię wczytują skrypty z [`.ai/modules/firefly/kod/finanse`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/firefly/kod/finanse). Każdy czyta wyciąg pobrany z banku, zapisuje transakcje przez API Firefly III i na końcu porównuje saldo konta z wyciągiem.

| Skrypt | Źródło | Co robi poza zwykłym importem |
|---|---|---|
| `ing_import.py` | ING, CSV | odtwarza z kolumny salda księgowania, których wyciąg nie pokazuje |
| `paypal_import.py` | PayPal, raport aktywności CSV | płatności w obcej walucie zapisuje kwotą w PLN pobraną przez PayPal |
| `revolut_import.py` | Revolut, wyciągi CSV (po jednym na walutę) | wymiany walut i przelewy do kieszeni zapisuje jako transfery, opłaty osobno |
| `bank_csv_import.py` | Alior, Erste, PKO (CSV), karta kredytowa PKO (wyciągi PDF zamienione na tekst) | łączy przelewy między własnymi kontami w transfery, bez duplikatów |

Zasady:

- Wyciągi wgrywasz przez FileBrowser do folderu `finanse-import`; po imporcie agent je usuwa.
- Skrypt bez `--apply` tylko liczy wiersze i saldo; nic nie zapisuje.
- Ponowne uruchomienie z tymi samymi albo nakładającymi się wyciągami niczego nie dubluje: skrypty pomijają wczytane wiersze.
- Wyjątek: historia Revolut wczytana 11.11.2026 ma stare identyfikatory. `revolut_import.py` odmawia wtedy dopisywania i wymaga `--purge`, który usuwa **wszystkie** transakcje kont Revolut (także pobrane przez Enable Banking i transfery z innych banków, np. doładowania kartą) i wczytuje je od nowa z plików. Po nim uruchom ponownie import banku, z którego były doładowania.
- Skrypt kończy się kodem 1, gdy choć jeden zapis się nie udał.
- Wyciągi Revolut podawaj zawsze razem, wszystkie waluty i kieszenie. Gdy wymiana albo przelew do kieszeni nie ma drugiej strony w podanych plikach, skrypt odmawia pracy.
- Gdy zapis transferu się nie uda, dopasowane księgowanie na drugim koncie zostaje; skrypt wypisuje wiersz `ERR`.
- ING i PayPal zapisują przelewy z własnych kont jako wpływ lub wydatek „Własny rachunek – …”. Transferem stają się, gdy drugą stronę wczyta `bank_csv_import.py` z opcją `match`.
- Wiersze z CSV nie mają identyfikatorów banku. Kolejne pobrania przez Enable Banking ustawiaj od dnia, na którym kończy się wyciąg, inaczej transakcje się zdublują.
- Konto w Firefly III musi istnieć przed importem (importer i skrypty dopasowują je po numerze IBAN).

Testy: `python3 .ai/modules/firefly/kod/finanse/test_finanse.py` (dane testowe są zmyślone).

## Kategorie i tagi

Każdy wydatek dostaje kategorię z reguł Firefly III (grupa reguł „Kategorie i tagi”). Reguły działają przy imporcie, więc nowe transakcje są skategoryzowane od razu. Wszystko dzieje się lokalnie, bez AI.

Źródłem reguł jest tabela w [`.ai/modules/firefly/kod/finanse/kategorie.py`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/finanse/kategorie.py): kategoria i lista wzorców odbiorcy albo opisu.

| Kategoria | Przykłady |
|---|---|
| Kredyty i raty | raty Ikano, Alior, odsetki kredytu |
| Mieszkanie i media | wspólnota, czynsz, prąd, internet, telefon |
| Podatki i urzędy | urząd skarbowy, gmina, Poczta Polska |
| Ubezpieczenia | polisy, porównywarki |
| Jedzenie: zakupy | Biedronka, Żabka, Lidl, piekarnie |
| Jedzenie: restauracje i dostawy | Glovo, restauracje, kawiarnie |
| Transport | Bolt, Uber, paliwo, bilety, parkingi |
| Dom i wyposażenie | IKEA, Castorama, Media Markt |
| Zdrowie i uroda | apteki, lekarze, Rossmann |
| Subskrypcje i usługi cyfrowe | Apple, Google, Spotify, Claude |
| Edukacja i rozwój | kursy, Empik |
| Rozrywka i wyjazdy | hotele, Booking.com, bilety |
| Zakupy internetowe | Allegro, Amazon, bramki płatności |
| Gotówka | bankomaty |
| Opłaty bankowe | prowizje, opłaty za kartę |
| Przelewy do bliskich, Darowizny, Finanse | tylko ręcznie, bez reguł |
| Rozliczenia z partnerką | przelewy od partnerki i do niej; nadaje reguła z pliku lokalnego (niżej) |

Tagi: `mieszkanie Wrocław` i `nieruchomość Kożuchów` nadają reguły (opłaty za dane mieszkanie); `wspólne z partnerką` nadajesz ręcznie (sekcja „Wspólne wydatki i rozliczenia z partnerką”).

Jak zmienić reguły:

1. Popraw tabelę w `kategorie.py` (PR).
2. `python3 .ai/modules/firefly/kod/finanse/kategorie.py` liczy, jaka część wydatków z ostatnich 12 miesięcy (wg kwoty) ma kategorię, wypisuje największych odbiorców bez kategorii i wzorce, które pasują do dwóch kategorii. Nic nie zapisuje.
3. `--apply` tworzy brakujące kategorie i tagi, zastępuje reguły w grupie i uruchamia je po kolei na całej historii (kilkanaście minut). Przy kilku pasujących regułach wygrywa ta wyżej w tabeli.

Uwaga: `--apply` nadpisuje kategorię nadaną ręcznie, gdy do transakcji pasuje wzorzec z tabeli. Ręczna kategoria zostaje tylko tam, gdzie nie pasuje żaden wzorzec.

Stan 12.11.2026: 94% wartości wydatków z ostatnich 12 miesięcy ma kategorię (cel: 90%). Bez kategorii zostają głównie przelewy do osób.

### Reguły z pliku lokalnego

Wzorce z nazwiskami osób i nazwą pracodawcy nie trafiają do repo. Są w pliku `~/.config/homelab/finanse.json` w CT 103 (prawa 600; inna ścieżka: zmienna `FINANSE_LOCAL`). `kategorie.py` robi z nich osobną grupę reguł „Reguły z pliku lokalnego”:

```json
{
  "partnerka": ["Imię Nazwisko", "nr:PL00 0000 ...", "d:tekst z tytułu"],
  "przychody": {"Wynagrodzenie": ["NAZWA PRACODAWCY"]}
}
```

| Klucz | Co robi reguła |
|---|---|
| `partnerka` | Przelew od tej osoby albo do niej dostaje kategorię „Rozliczenia z partnerką”. Wzorzec to fragment nazwy drugiej strony; `nr:` to fragment numeru rachunku, `d:` fragment opisu. |
| `przychody` | Wpłata od płatnika, którego nazwa zawiera wzorzec, dostaje podaną kategorię. Bank zapisuje tego samego płatnika pod kilkoma nazwami (z adresem i datą); kategoria łączy je w jedną pozycję przychodu. |

- W regułach nie ma kwot. Reguła poznaje przelew po nadawcy lub odbiorcy, niezależnie od sumy.
- Litery spoza ASCII są porównywane z rozróżnieniem wielkości: dla nazwiska z „ł” wpisz obie pisownie albo sam początek bez polskich liter.
- `python3 .ai/modules/firefly/kod/finanse/kategorie.py --apply --local-only` zastępuje tylko tę grupę i uruchamia ją na historii (około minuty na regułę). Zwykłe `--apply` robi to razem z resztą; reguły lokalne wygrywają z tabelą.
- Bez pliku skrypt zostawia tę grupę w Firefly III bez zmian.

Stan 12.11.2026: plik istnieje, obie reguły działają (39 rozliczeń z partnerką od 03.2024, 43 wpłaty wynagrodzenia).

## Wspólne wydatki i rozliczenia z partnerką

Firefly III nie liczy, kto komu ile jest winien. To robi aplikacja rozliczeń (Spliit, [HOM-155](https://linear.app/pawel-linkshell-homelab/issue/HOM-155)); tu nie ma żadnej stałej kwoty. Firefly III wie dwie rzeczy:

| Co | Jak jest oznaczone | Kto oznacza |
|---|---|---|
| Wydatek wspólny (zapłacony przez Ciebie, dotyczy was obojga) | tag `wspólne z partnerką` | Ty, ręcznie |
| Przelew od partnerki albo do niej | kategoria „Rozliczenia z partnerką” | reguła z pliku lokalnego; dla gotówki ręcznie |

Jak nadać tag:

- Jedna transakcja: otwórz ją w Firefly III → „Edytuj” → pole „Tagi” → `wspólne z partnerką`.
- Wiele naraz: na liście transakcji zaznacz wiersze → „Edytuj zaznaczone” (edycja zbiorcza) → dodaj tag.
- Jeśli jakiś odbiorca jest zawsze wspólny (np. czynsz), można dodać dla niego regułę: wiersz w tabeli `TAGS` w `kategorie.py` (PR).

Miesięczny raport (następna sekcja) pokazuje przelewy od partnerki i do niej osobno od przychodów i wydatków oraz sumę wydatków z tagiem według kategorii.

## Miesięczny widok przepływów

Skrypt [`.ai/modules/firefly/kod/finanse/przeplywy.py`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/finanse/przeplywy.py) pokazuje dla jednego miesiąca, skąd przyszły pieniądze i na co poszły. Czyta dane z Firefly III (tylko odczyt), niczego nie zapisuje i nie łączy się z internetem.

Uruchomienie (w CT 103, z katalogu repo; token to osobisty token dostępu z Firefly III → strona [/profile/oauth](http://192.168.51.12:8100/profile/oauth), menu użytkownika → „Remote access and tokens”):

```bash
read -rs FIREFLY_TOKEN && export FIREFLY_TOKEN
python3 .ai/modules/firefly/kod/finanse/przeplywy.py 2026-10 --html ~/przeplywy-2026-10.html
```

Bez podanego miesiąca skrypt bierze poprzedni. Raport tekstowy (Markdown) trafia na ekran. Opcja `--html` zapisuje dodatkowo jedną stronę HTML z wykresem Sankeya i tabelami; otwórz ją w przeglądarce. Raport zawiera prawdziwe kwoty i nazwy, więc zapisuj go poza repo; plik HTML powstaje z prawami 600 (czyta go tylko właściciel). Przy braku tokenu albo złym miesiącu skrypt wypisuje krótki komunikat.

Jak czytać wykres (od lewej):

| Kolumna | Co pokazuje |
|---|---|
| Skąd | przychody (największe osobno, reszta jako „Pozostałe przychody”), przelewy od partnerki, pieniądze wyjęte z oszczędności i z kont walutowych, „Z salda kont” |
| Wpłynęło na konto | konto, na które pieniądze przyszły |
| Zapłacono z konta | konto, z którego wyszły; wstęgi między kolumnami kont to przelewy własne |
| Na co | kategorie wydatków, raty i kredyty, odłożone oszczędności, „Zostaje na kontach” |

Zasady liczenia:

- Przelew między własnymi kontami nie jest przychodem ani wydatkiem. Przelewy w obie strony i w kółko są policzone netto.
- „Raty i kredyty” to spłaty [zobowiązań](finanse-zobowiazania.md) (kapitał) oraz kategoria „Kredyty i raty” (odsetki, opłaty). Nie wchodzą do zwykłych wydatków.
- „Odłożone na oszczędności” to przelewy na konta oszczędnościowe (rola „konto oszczędnościowe” w Firefly III), netto.
- „Zostaje na kontach” i „Z salda kont” wyrównują każde konto: konto, które dostało więcej, niż wydało, zostawia resztę; konto, które wydało więcej, bierze z salda. Dla karty kredytowej „Z salda kont” oznacza wzrost zadłużenia.
- „Od partnerki” i „Do partnerki” to transakcje z kategorią „Rozliczenia z partnerką”. Nie są przychodem ani wydatkiem i mają własny kolor na wykresie. Raport nie pokazuje nazwiska.
- „Wspólne wydatki według kategorii” to wydatki z tagiem `wspólne z partnerką`. Są też policzone w zwykłych wydatkach; tabela pokazuje tylko, ile z nich było wspólnych. Podział kosztów liczy Spliit.
- Obie strony raportu mają tę samą sumę. Zmiana salda kont = przychody + rozliczenia z partnerką netto − wydatki − raty − oszczędności netto − waluty netto.
- Przelew z oszczędności prosto na konto walutowe (i odwrotnie) jest pokazany jako „Wyjęte z oszczędności” → „Na konta walutowe”.
- Przelew z konta walutowego lub na nie, który nie ma kwoty w PLN, jest pomijany; raport podaje liczbę takich przelewów.
- Liczone są kwoty w PLN. Wydatki i przychody kont w innych walutach są wypisane osobno, bez przeliczania.
- Zwrot od sklepu jest przychodem, nie pomniejsza wydatków w kategorii.
- Salda otwarcia i uzgodnienia sald są pomijane.

## Paragony: pozycje i kategorie produktów

Projekt [HOM-149](https://linear.app/pawel-linkshell-homelab/issue/HOM-149). Etap 1 ([HOM-158](https://linear.app/pawel-linkshell-homelab/issue/HOM-158)): ręczny odczyt jednego paragonu skryptem. Etap 2 ([HOM-331](https://linear.app/pawel-linkshell-homelab/issue/HOM-331)): automat, który sam czyta nowe zdjęcia paragonów i zapisuje pozycje. Etap 4 ([HOM-332](https://linear.app/pawel-linkshell-homelab/issue/HOM-332)): podział pozycji z Wiką i wysyłka do Spliit, niżej. Kolejny etap: widok miesięczny (etap 3).

Jak dodać paragon: w aplikacji Paperlessa na iPhonie **+** → **Skanuj** ([Dokumenty: jak dodawać](dokumenty.md)). Oryginał zostaje w Paperlessie. Resztę robi automat.

Paragony i rachunki z poczty (Bolt, Uber, Enea) trafiają do Paperlessa same, a transakcja w Firefly III dostaje odnośnik do dokumentu: [Finanse: paragony z poczty](finanse-dokumenty.md). Automat paragonów ich nie czyta.

### Automat paragonów (etap 2)

Działa w usłudze `terminy` Paperlessa (CT 101, `/opt/paperless`), co 10 minut. Plik [`.ai/modules/paperless/kod/terminy/paragony_krok.py`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/paperless/kod/terminy/paragony_krok.py).

1. Bierze dokumenty dodane w ostatnich 60 dniach: typu „Rachunek/paragon” oraz bez typu, jeśli tekst OCR ma „paragon fiskalny”, „PTU” albo „niefiskalny” albo jest fakturą sprzedaży ze sklepu („faktura” blisko „data sprzedaży”, np. faktura do paragonu z Biedronki). Pomija dokumenty z poczty (tag `poczta`).
2. Robi z dokumentu obrazy w pełnej szerokości. Długi paragon idzie w kilku zachodzących na siebie kawałkach, żeby drobny druk był czytelny.
3. Daje obrazy do odczytu modelowi Claude (`sonnet`, subskrypcja usługi `terminy`, bez klucza API). Zdjęcie paragonu wychodzi więc do Anthropic (Twoja decyzja z 2026-11-11). Claude nie ma żadnych narzędzi, a odpowiedź jest sprawdzana z zamkniętym schematem, więc tekst na paragonie niczego nie zmieni. Jeden paragon to jedno wywołanie ze wspólnego limitu 30 dziennie; najwyżej 4 paragony na przebieg.
4. Zapisuje paragon i pozycje w bazie `/opt/paperless/stan/paragony/paragony.sqlite`, pod numerem dokumentu z Paperlessa. Ponowny odczyt tego samego dokumentu zastępuje jego pozycje, nie dubluje ich.
5. W Paperlessie: typ „Rachunek/paragon” (gdy dokument nie miał typu), tag `paragon` i notatka z podsumowaniem: sklep, data, suma, ponumerowane pozycje z kategoriami i „Do sprawdzenia”, gdy coś się nie zgadza.
6. Wpisuje paragon na listę dla dopasowania z Firefly III (`kolejka.json` w tym samym katalogu). Usługa `dokumenty` w Firefly III szuka wydatku tak samo jak dla paragonów z poczty: [Finanse: paragony z poczty](finanse-dokumenty.md). Gdy znajdzie jeden, transakcja dostaje odnośnik do paragonu, a dokument w Paperlessie pole „Firefly” i tag `firefly`. Gdy pasuje kilka, paragon trafia na listę ręcznej decyzji. Paragon zapłacony gotówką bez wydatku w Firefly III nie jest błędem.

Kiedy paragon jest „do sprawdzenia” (zapisany mimo to): suma pozycji różni się od sumy paragonu, brakuje daty, sumy, sklepu albo pozycji, kwota pozycji jest nieczytelna, data jest z przyszłości. Takie paragony z ostatnich dwóch dni są też w raporcie usługi `terminy` (linia 🧾). Kafelek „Paragony” na Homepage (grupa „Budżet i rozliczenia”) pokazuje liczby i błędy.

**Zła kategoria produktu.** Dodaj w dokumencie notatkę z linią:

```text
kategoria: 3 = alkohol
```

Numer pozycji jest w notatce automatu; zamiast numeru może być nazwa pozycji, a kategoria może być skrócona, jeśli jednoznacznie wskazuje jedną z listy. W jednej notatce może być kilka linii. Automat zapamiętuje kategorię dla tej nazwy produktu w słowniku: poprawia ją we wszystkich zapisanych paragonach i używa na kolejnych. Odpowiada notatką „Kategorie zapamiętane w słowniku paragonów”. Słownik uczy się też sam: nazwa widziana pierwszy raz dostaje kategorię z odczytu i potem zawsze tę samą, a Twoja poprawka zawsze wygrywa.

**Ponowny odczyt** jednego dokumentu (np. dokument nie był rozpoznany jako paragon), w CT 101:

```bash
docker compose -f /opt/paperless/docker-compose.yml exec terminy python /app/terminy.py paragon 586 --bez-zapisu
docker compose -f /opt/paperless/docker-compose.yml exec terminy python /app/terminy.py paragon 586
```

Pierwsze polecenie tylko pokazuje odczyt. Drugie zapisuje go w bazie, w Paperlessie i na liście dla Firefly III. Każde zużywa jedno wywołanie z dziennego limitu.

**Wyłączenie:** `TERMINY_PARAGONY: "0"` w `.ai/modules/paperless/kod/docker-compose.yml`. Model zmienia `TERMINY_PARAGONY_MODEL`.

**Baza dla kolejnych etapów.** SQLite, kopia w nocnym `vzdump` CT 101. Kwoty w groszach.

| Tabela | Zawartość |
|---|---|
| `paragony` | jeden wiersz na dokument (`dokument` = numer w Paperlessie): `sklep`, `data`, `godzina`, `suma_gr`, `waluta`, `platnosc`, `suma_pozycji_gr`, `do_sprawdzenia`, `powody`, `firefly_status`, `firefly_tx` (numer transakcji w Firefly III) |
| `pozycje` | pozycje paragonu (`dokument`, `nr`): `nazwa`, `klucz` (nazwa bez wielkości liter i polskich znaków), `ilosc`, `jednostka`, `cena_jedn_gr`, `wartosc_gr`, `rabat_gr`, `kwota_gr` (po rabacie), `kategoria`, `kategoria_zrodlo` (`odczyt`, `slownik`, `wlasciciel`) |
| `slownik` | `klucz` → `kategoria`, `zrodlo` (`odczyt` albo `wlasciciel`) |
| `poprawki` | notatki z poprawkami, już obsłużone |

Etap 3 (widok miesięczny) i etap 4 (podział z partnerką) czytają tę bazę tylko do odczytu.

Automat zapisuje też zdjęcie każdego paragonu (pierwsza strona skanu, JPEG o szerokości 1000 px) w `/opt/paperless/stan/paragony/zdjecia/<numer dokumentu>.jpg`, najwyżej 6 na przebieg. Z nich korzysta etap 4.

### Podział z Wiką w Spliit (etap 4)

Strona **Paragony**: w domu [http://192.168.51.12:8100/homelab/paragony/](http://192.168.51.12:8100/homelab/paragony/), poza domem [https://finanse.tail5ef6d5.ts.net/homelab/paragony/](https://finanse.tail5ef6d5.ts.net/homelab/paragony/); prowadzi tam kafelek „Paragony” na Homepage. Strona jest częścią Firefly III: wymaga zalogowania do Firefly, więc widzisz ją tylko Ty.

Jak podzielić paragon:

1. Zeskanuj paragon w Paperlessie jak zwykle. Po kilku minutach (automat działa co 10 minut) paragon jest na liście, ze zdjęciem.
2. Otwórz paragon z listy. Obok zdjęcia są pozycje, przy każdej trzy przyciski: **wspólne**, **tylko ja**, **tylko Wika**.
3. Ustaw wybór przy pozycjach, które nie są wspólne. Na dole strona od razu liczy, ile płaci Wika.
4. Kliknij **Do Spliit**. Wydatek pojawia się w grupie Spliit z Wiką: tytuł „sklep data”, kwota paragonu, podział według kwot, płacisz Ty, lista pozycji w notatce i zdjęcie paragonu.
5. Pomyłka? Zmień wybór i kliknij **Popraw w Spliit**. Strona poprawia ten sam wydatek, nie dodaje drugiego.

Zasady:

- Nowy produkt jest domyślnie wspólny. Produkt, który już był, dostaje Twój ostatni wybór dla tej samej nazwy. **Zapisz wybór** zapamiętuje wybory bez wysyłania.
- Wspólne pozycje dzielą się po połowie. Rabat na cały paragon (np. kupon) i różnica między sumą pozycji a sumą paragonu dzielą się proporcjonalnie do pozycji każdego z Was.
- Kwoty liczone są w groszach. Udział Wiki jest zaokrąglany w dół, więc grosz z zaokrąglenia zostaje u Ciebie (płacącego).
- Paragon z udziałem Wiki dostaje w Firefly III tag `wspólne z partnerką` na połączonej transakcji (od razu albo do 10 minut po połączeniu paragonu z transakcją). Z tego tagu korzysta raport „Wspólne wydatki według kategorii”.
- Wika widzi wydatek i zdjęcie paragonu w Spliit ([https://rozliczenia.tail5ef6d5.ts.net](https://rozliczenia.tail5ef6d5.ts.net), przez Tailscale). Strony Paragony nie widzi.
- Co godzinę strona sprawdza w osobnej grupie testowej, czy Spliit dalej przyjmuje wydatki tak samo (po aktualizacji Spliit). Wynik widać w Gatusie („Paragony → Spliit”) i na kafelku. Czerwony = wysyłka do Spliit może nie działać.

### Kafelek Spliit na panelu

Kafelek „Rozliczenia (Spliit)” (strona Finanse panelu Homepage) pokazuje każdą grupę Spliit z pliku `/opt/firefly/sekrety/spliit` (`grupa=`, kolejne grupy w `grupy=` po przecinku; grupy testowej `test=` nie): sumę wydatków, udział i zapłaconą kwotę Twoją i Wiki oraz saldo (kto komu ile oddaje, tak jak w Spliit). Spłaty między wami nie wchodzą do sumy. Dane odświeża co 5 minut kontener `paragony` ([HOM-541](https://linear.app/pawel-linkshell-homelab/issue/HOM-541)); identyfikatory grup zostają w CT 101, panel dostaje tylko nazwy i kwoty.

### Podsumowanie miesiąca (etap 3)

Na liście paragonów kliknij **Podsumowanie miesiąca →** (w domu [http://192.168.51.12:8100/homelab/paragony/miesiac](http://192.168.51.12:8100/homelab/paragony/miesiac)). Strona pokazuje bieżący miesiąc (albo ostatni z paragonami), a u góry są odnośniki do poprzednich miesięcy. Dla wybranego miesiąca widzisz:

- liczbę paragonów, ich sumę i część Wiki z paragonów wysłanych do Spliit,
- wydatki według kategorii produktów z udziałem w procentach (rabaty na cały paragon jako osobna, ujemna pozycja),
- sklepy: ile paragonów i za ile,
- 15 najczęściej kupowanych produktów (ile razy i za ile; ten sam produkt pod tą samą nazwą).

Paragon liczy się do miesiąca z daty na paragonie; gdy daty nie odczytano, do miesiąca odczytu.

Dla Wiki (iPhone z Tailscale, dostęp tylko do węzła `rozliczenia`):

1. Włącz Tailscale.
2. Otwórz grupę w Spliit: [https://rozliczenia.tail5ef6d5.ts.net](https://rozliczenia.tail5ef6d5.ts.net) (link do grupy z zakładek albo ostatnio otwieranych grup).
3. Wydatek z paragonu ma tytuł „sklep data”. Po otwarciu widać: ile przypada na Ciebie, zdjęcie paragonu (dotknij, żeby powiększyć) i w notatce listę pozycji: wspólne (po połowie), tylko Twoje i tylko płacącego.
4. Coś się nie zgadza? Daj znać płacącemu, która pozycja. Nie poprawiaj kwot w Spliit: następne wysłanie paragonu ze strony Paragony nadpisze wydatek.

Szczegóły techniczne: [.ai/modules/firefly/kod/README.md](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/README.md) („Paragony → Spliit”).

### Ręczny odczyt (etap 1)

Skrypt [`.ai/modules/firefly/kod/finanse/paragony.py`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/finanse/paragony.py) czyta jeden paragon i pokazuje, co zostało kupione. Niczego nie zapisuje. Reguły odczytu i lista kategorii są wspólne z automatem (`.ai/modules/paperless/kod/terminy/paragon_odczyt.py`).

Co robi skrypt:

1. Pobiera oryginał dokumentu z Paperlessa (albo bierze plik z dysku): PDF lub zdjęcie.
2. Daje go do odczytu modelowi Claude. Zdjęcie paragonu wychodzi więc poza dom, do Anthropic (Twoja decyzja z 2026-11-11). Czytnikiem jest program `claude` z CT 103, na subskrypcji, bez klucza API. Dostaje kopię pliku w pustym katalogu i tylko narzędzie do czytania plików, więc tekst na paragonie nie może niczego zmienić.
3. Zwraca sklep, datę, sumę i pozycje: nazwa, ilość, cena jednostkowa, wartość, rabat i kategoria produktu.
4. Sprawdza, czy pozycje po rabatach dają sumę z paragonu.
5. Szuka w Firefly III wydatku o tej samej kwocie, od dnia przed zakupem do 5 dni po nim (karta rozlicza się z opóźnieniem). Gdy pasuje kilka, wybiera ten z nazwą sklepu w opisie. Gdy nazwa nie rozstrzyga, zgłasza niejednoznaczność i podaje kandydatów.

Uruchomienie (w CT 103, z katalogu repo):

```bash
read -rs FIREFLY_TOKEN && export FIREFLY_TOKEN
python3 .ai/modules/firefly/kod/finanse/paragony.py --dokument 123 > ~/paragon-123.json
python3 .ai/modules/firefly/kod/finanse/paragony.py --plik ~/paragon.jpg --bez-firefly
```

`--dokument` to numer dokumentu z adresu w Paperlessie. Skrypt pobiera go przez [bramkę podglądu](bramka-podgladu.md) (`:8202`, token agenta `~/.config/homelab/bramka-token`, HOM-247). `PAPERLESS_TOKEN` (token użytkownika Paperlessa z prawem odczytu) przełącza na sam Paperless pod `PAPERLESS_URL`, np. poza CT 103; `FIREFLY_TOKEN` to osobisty token dostępu z Firefly III (skrypt wysyła tylko zapytania odczytu). Bez `FIREFLY_TOKEN` albo z `--bez-firefly` skrypt pomija szukanie transakcji. `--model` zmienia model (domyślnie `sonnet`). Wynik zawiera prawdziwe zakupy, więc zapisuj go poza repo.

Wynik to JSON:

| Pole | Znaczenie |
|---|---|
| `paragon` | sklep, data, godzina, suma, waluta, sposób płatności, `pozycje`, `uwagi` czytnika |
| `suma_pozycji` | suma wartości pozycji po rabatach |
| `do_sprawdzenia`, `powody` | `true`, gdy suma pozycji różni się od sumy paragonu, brakuje daty, sumy, sklepu albo pozycji, dokument nie jest paragonem albo nie ma jednej pasującej transakcji |
| `transakcja`, `dopasowanie`, `kandydaci` | wybrany wydatek z Firefly III (numer, data, konto, kategoria), uzasadnienie i wszystkie wydatki o tej kwocie |

Kategorie produktów (zamknięta lista): pieczywo · nabiał i jaja · mięso i wędliny · ryby · owoce i warzywa · produkty sypkie i przetwory · mrożonki · dania gotowe · słodycze i przekąski · napoje · kawa i herbata · alkohol · tytoń · chemia domowa · kosmetyki i higiena · leki i zdrowie · dziecko · zwierzęta · dom i wyposażenie · odzież i obuwie · elektronika · paliwo i auto · gastronomia · usługi · kaucja i opakowania · rabaty i kupony · inne. Rabat do konkretnego produktu jest w polu `rabat` tej pozycji; kupon na cały paragon to osobna pozycja z ujemną wartością.

Próba 2026-11-12: testowy obraz paragonu (wygenerowany, nie zdjęcie; 5 pozycji, towar na wagę, rabat; kwota i data wzięte z prawdziwego zakupu) odczytany bez błędu, suma pozycji równa sumie paragonu, wskazany właściwy wydatek w Firefly III. Dokument z Paperlessa, który nie był paragonem, został odrzucony. Skuteczność na prawdziwych zdjęciach sprawdzimy na Twoich paragonach.

## Rozliczenia z partnerką (Spliit)

Spliit zastępuje Settle Up: zapisujecie w nim wspólne wydatki, a aplikacja liczy, kto komu ile jest winien. Opis techniczny: [`.ai/modules/spliit/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/spliit/kod).

**Zasada:** podział kosztów ustala Spliit, a nie Firefly III. Udział partnerki w kosztach mieszkania nie jest nigdzie wpisany jako stała kwota. Wynika z wydatków zapisanych w grupie. Firefly III tylko rozpoznaje jej przelewy po nadawcy ([HOM-148](https://linear.app/pawel-linkshell-homelab/issue/HOM-148)).

### Pierwsze uruchomienie

1. Zaloguj węzeł Tailscale i udostępnij go partnerce: [`.ai/modules/spliit/kod/README.md`](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/spliit/kod/README.md), sekcja „Tailscale (Ty)”.
2. Otwórz Spliit i wybierz **Utwórz grupę**: nazwa, waluta PLN, dwoje uczestników.
3. Wyślij partnerce adres grupy w wersji `https://rozliczenia.tail5ef6d5.ts.net/groups/…`. Adres działa jak hasło: kto go zna i ma dostęp do serwera, widzi grupę.
4. Oboje: przy pierwszym otwarciu odpowiedzcie na pytanie „Kim jesteś?” i dodajcie stronę do ekranu początkowego telefonu.

### Mieszkanie i stałe koszty

Koszty mieszkania wpisz jako zwykły wydatek cykliczny: **Dodaj wydatek**, kwota miesięczna, pole „Opłacone przez”: Ty, podział według ustaleń (po równo, procentowo, udziałami albo kwotowo), pole „Powtarzalność wydatku”: **Co miesiąc**. Spliit dopisuje go co miesiąc, a saldo partnerki rośnie o jej część. Zmiana ustaleń to zmiana tego jednego wydatku.

### Wyrównanie

Zakładka **Salda** pokazuje, kto komu ile jest winien, i proponuje zwroty. Po przelewie kliknij przy zwrocie **Zaznacz jako opłacone**. Przelew od partnerki pojawi się też w Firefly III po imporcie z banku.

### Czego Spliit nie robi

- Nie ma kont ani haseł. Chroni go to, że działa tylko w sieci domowej i w tailnecie, oraz losowy adres grupy.
- Nie przechowuje zdjęć paragonów (załączniki są wyłączone).
- Nie łączy się z bankami ani z Firefly III.
