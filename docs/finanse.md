# Finanse domowe

Firefly III zbiera w jednym miejscu wszystkie konta i wydatki ([projekt „Finanse domowe”](https://linear.app/pawel-linkshell-homelab/project/finanse-domowe-41163a232ca6)). Opis techniczny: [`deploy/firefly`](https://github.com/pawellinkshell/homelab/tree/main/deploy/firefly).

| Co | Adres |
|---|---|
| Firefly III | [http://192.168.51.12:8100](http://192.168.51.12:8100) |
| Import (Data Importer) | [https://finanse.tail5ef6d5.ts.net:8443](https://finanse.tail5ef6d5.ts.net:8443), tylko przez Tailscale |

Logujesz się swoim adresem e-mail. Hasło startowe i jego zmiana: [`deploy/firefly/README.md`](https://github.com/pawellinkshell/homelab/blob/main/deploy/firefly/README.md), sekcja „Pierwsze logowanie”.

## Skąd biorą się dane

| Źródło | Na bieżąco | Historia | Stan (2026-11-12) |
|---|---|---|---|
| ING | Enable Banking, codziennie | wyciąg CSV | podłączone; historia wczytana |
| Revolut (PLN, waluty, kieszeń) | Enable Banking, codziennie, od 11.11.2026 | wyciągi CSV, po jednym na walutę | podłączone; historia od 2018 wczytana |
| PayPal | Enable Banking, codziennie | raport aktywności CSV | podłączone; płatność w walucie przeliczana po kursie NBP (tag `kurs-szacowany`) |
| VeloBank (dawniej Citi), karta kredytowa | Enable Banking, codziennie | wyciąg PDF, wpisy ręczne | podłączone; bank oddaje tylko spłaty, bez zakupów kartą |
| Alior (PLN, EUR) | wyciąg CSV | wyciąg CSV | historia od 2017 wczytana; Enable Banking do podłączenia |
| PKO BP, konto | wyciąg CSV | wyciąg CSV | historia od 2022 wczytana; Enable Banking do podłączenia |
| PKO BP, karta kredytowa | wyciąg PDF z poczty, co miesiąc | wyciągi PDF z archiwum poczty | 52 wyciągi wczytane |
| Erste (dawniej Santander), konto główne | wyciąg CSV | wyciąg CSV | historia od 2021 wczytana; Enable Banking na końcu, decyzją właściciela |
| Kredyt hipoteczny i raty 0% (Ikano, Alior, Santander Consumer, BNP Paribas) | zobowiązania w Firefly III; raty widać na kontach | — | opis: [Finanse: kredyty i raty](finanse-zobowiazania.md) |
| Curve | nie importujemy | — | konto zamknięte, bez eksportu; obciążenia widać na kartach PKO |

Historię wczytały skrypty ([HOM-151](https://linear.app/pawel-linkshell-homelab/issue/HOM-151)). Wyciąg CSV pobieraj raz w miesiącu, dopóki bank nie jest podłączony przez Enable Banking. Podłączone banki pobierają się same, opis niżej, w sekcji „Codzienne pobieranie z banków”.

## Codzienne pobieranie z banków

Banki podłączone przez Enable Banking pobierają się same, codziennie o 05:30 ([HOM-150](https://linear.app/pawel-linkshell-homelab/issue/HOM-150)). Nic nie klikasz.

- Każde pobranie obejmuje ostatnie 7 dni. Transakcje, które już są w Firefly III, importer pomija po identyfikatorze z banku, więc nic się nie dubluje, a dzień przerwy nie tworzy luki.
- Każdy bank ma swój pierwszy dzień pobierania. Wcześniejsza historia pochodzi z wyciągów: Revolut, PayPal i VeloBank od 11.11.2026, ING od 12.11.2026.
- Płatność PayPal w obcej walucie bank oddaje tylko w tej walucie. Po pobraniu wpis dostaje kwotę w PLN po średnim kursie NBP z dnia płatności, kwotę w walucie obcej i tag `kurs-szacowany`. Dokładną kwotę z przewalutowania PayPal wpisuje dopiero import raportu aktywności CSV.
- Transakcje oczekujące (jeszcze nie zaksięgowane w banku) nie są pobierane.
- Bank pozwala pobrać dane bez Twojego udziału tylko kilka razy na dobę (zwykle 4). Dlatego pobieranie jest raz dziennie, a nie co godzinę.

### Gdzie widać stan

Kafelek **Import do Firefly III** na Homepage (grupa z Firefly III):

| Pole | Co oznacza |
|---|---|
| Pobieranie | ✅ pobrane, z godziną · ❌ bank z błędem albo usługa nie działa od ponad doby |
| Banki | każdy bank: liczba nowych transakcji albo treść błędu |
| Zgody banków | data, kiedy wygasa najbliższa zgoda |

Zgoda banku jest ważna 89 dni. Na 14 dni przed końcem kafelek pokazuje ⚠️, po terminie ❌.

### Odnowienie zgody albo nowy bank (Ty)

1. Włącz Tailscale i otwórz [Import](https://finanse.tail5ef6d5.ts.net:8443). Bank odsyła przeglądarkę na adres HTTPS, dlatego nie da się tego zrobić spoza Tailscale.
2. Wybierz **Enable Banking**, bank, zaloguj się w banku i potwierdź dostęp.
3. Przypisz rachunki banku do kont w Firefly III i dokończ import.
4. Daj znać agentowi. Agent zapisuje nową zgodę dla dziennego pobierania poleceniem `--adopt` ([`deploy/firefly/README.md`](https://github.com/pawellinkshell/homelab/blob/main/deploy/firefly/README.md), sekcja „Dzienne pobieranie z banków”).

Czekają na podłączenie: Alior i PKO BP. Erste na końcu, gdy uznasz, że ufasz układowi.

### Dostęp do importera

Data Importer nie ma własnego logowania i działa z Twoim tokenem Firefly III. Dlatego nie ma portu w sieci domowej: otwiera się tylko przez Tailscale (`https://finanse.tail5ef6d5.ts.net:8443`), czyli z urządzeń zalogowanych do Twojej sieci Tailscale. Firefly III dalej działa w domu pod `http://192.168.51.12:8100`.

## Import wyciągu CSV

1. W banku pobierz historię rachunku jako CSV.
2. Włącz Tailscale i otwórz [Import](https://finanse.tail5ef6d5.ts.net:8443), wybierz **Importuj plik**, wskaż plik.
3. Przy pierwszym pliku z danego banku przypisz kolumny (data, kwota, opis, kontrahent) i konto. Zapisz konfigurację: następny plik z tego banku importuje się bez pytań.
4. Importer pomija transakcje, które już są w Firefly III, więc okresy wyciągów mogą się nakładać.

Przelew między własnymi kontami oznacz jako **transfer**, inaczej policzy się jako wydatek i przychód.

## Import historii z wyciągów (skrypty)

Importer w przeglądarce nie radzi sobie z tysiącami transakcji naraz, dlatego pełną historię wczytują skrypty z [`scripts/finanse`](https://github.com/pawellinkshell/homelab/tree/main/scripts/finanse). Każdy czyta wyciąg pobrany z banku, zapisuje transakcje przez API Firefly III i na końcu porównuje saldo konta z wyciągiem.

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

Testy: `python3 scripts/finanse/test_finanse.py` (dane testowe są zmyślone).

## Kategorie i tagi

Każdy wydatek dostaje kategorię z reguł Firefly III (grupa reguł „Kategorie i tagi”). Reguły działają przy imporcie, więc nowe transakcje są skategoryzowane od razu. Wszystko dzieje się lokalnie, bez AI.

Źródłem reguł jest tabela w [`scripts/finanse/kategorie.py`](https://github.com/pawellinkshell/homelab/blob/main/scripts/finanse/kategorie.py): kategoria i lista wzorców odbiorcy albo opisu.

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

Tagi: `mieszkanie Wrocław` i `nieruchomość Kożuchów` nadają reguły (opłaty za dane mieszkanie); `wspólne z partnerką` nadajesz ręcznie.

Jak zmienić reguły:

1. Popraw tabelę w `kategorie.py` (PR).
2. `python3 scripts/finanse/kategorie.py` liczy, jaka część wydatków z ostatnich 12 miesięcy (wg kwoty) ma kategorię, wypisuje największych odbiorców bez kategorii i wzorce, które pasują do dwóch kategorii. Nic nie zapisuje.
3. `--apply` tworzy brakujące kategorie i tagi, zastępuje reguły w grupie i uruchamia je po kolei na całej historii (kilkanaście minut). Przy kilku pasujących regułach wygrywa ta wyżej w tabeli.

Uwaga: `--apply` nadpisuje kategorię nadaną ręcznie, gdy do transakcji pasuje wzorzec z tabeli. Ręczna kategoria zostaje tylko tam, gdzie nie pasuje żaden wzorzec.

Stan 12.11.2026: 94% wartości wydatków z ostatnich 12 miesięcy ma kategorię (cel: 90%). Bez kategorii zostają głównie przelewy do osób.
