# Finanse domowe

Firefly III zbiera w jednym miejscu wszystkie konta i wydatki ([projekt „Finanse domowe”](https://linear.app/pawel-linkshell-homelab/project/finanse-domowe-41163a232ca6)). Opis techniczny: [`deploy/firefly`](https://github.com/pawellinkshell/homelab/tree/main/deploy/firefly).

| Co | Adres |
|---|---|
| Firefly III | [http://192.168.51.12:8100](http://192.168.51.12:8100) |
| Import (Data Importer) | [http://192.168.51.12:8101](http://192.168.51.12:8101) |

Logujesz się swoim adresem e-mail. Hasło startowe i jego zmiana: [`deploy/firefly/README.md`](https://github.com/pawellinkshell/homelab/blob/main/deploy/firefly/README.md), sekcja „Pierwsze logowanie”.

## Skąd biorą się dane

| Źródło | Sposób | Stan |
|---|---|---|
| ING, Alior, Erste | automatycznie przez Enable Banking | do podłączenia ([HOM-125](https://linear.app/pawel-linkshell-homelab/issue/HOM-125)) |
| VeloBank, Revolut | Enable Banking, jeśli bank jest na liście; inaczej wyciąg CSV | do potwierdzenia (HOM-125) |
| Raty 0% (Ikano, Santander Consumer, BNP Paribas) | zobowiązanie wpisane raz: kwota, rata, harmonogram | do wpisania |
| Curve | nie importujemy: obciążenia widać na podpiętych kartach | — |

## Import wyciągu CSV

1. W banku pobierz historię rachunku jako CSV.
2. Otwórz [Import](http://192.168.51.12:8101), wybierz **Importuj plik**, wskaż plik.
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
