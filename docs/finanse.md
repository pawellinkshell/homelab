# Finanse domowe

Firefly III zbiera w jednym miejscu wszystkie konta i wydatki ([projekt „Finanse domowe”](https://linear.app/pawel-linkshell-homelab/project/finanse-domowe-41163a232ca6)). Opis techniczny: [`deploy/firefly`](https://github.com/pawellinkshell/homelab/tree/main/deploy/firefly).

| Co | Adres |
|---|---|
| Firefly III | [http://192.168.51.12:8100](http://192.168.51.12:8100) |
| Import (Data Importer) | [http://192.168.51.12:8101](http://192.168.51.12:8101) |

Logujesz się swoim adresem e-mail. Hasło startowe i jego zmiana: [`deploy/firefly/README.md`](https://github.com/pawellinkshell/homelab/blob/main/deploy/firefly/README.md), sekcja „Pierwsze logowanie”.

## Skąd biorą się dane

| Źródło | Na bieżąco | Historia | Stan (2026-11-11) |
|---|---|---|---|
| ING | Enable Banking | wyciąg CSV | podłączone; historia wczytana |
| Revolut (PLN, waluty, kieszeń) | Enable Banking, od 11.11.2026 | wyciągi CSV, po jednym na walutę | podłączone; historia od 2018 wczytana |
| PayPal | Enable Banking | raport aktywności CSV | podłączone; po pobraniu płatności w walucie poprawia skrypt |
| VeloBank (dawniej Citi), karta kredytowa | Enable Banking | wyciąg PDF, wpisy ręczne | podłączone; bank oddaje tylko spłaty, bez zakupów kartą |
| Alior (PLN, EUR) | wyciąg CSV | wyciąg CSV | historia od 2017 wczytana; Enable Banking do podłączenia |
| PKO BP, konto | wyciąg CSV | wyciąg CSV | historia od 2022 wczytana; Enable Banking do podłączenia |
| PKO BP, karta kredytowa | wyciąg PDF z poczty, co miesiąc | wyciągi PDF z archiwum poczty | 52 wyciągi wczytane |
| Erste (dawniej Santander), konto główne | wyciąg CSV | wyciąg CSV | historia od 2021 wczytana; Enable Banking na końcu, decyzją właściciela |
| Kredyt hipoteczny i raty 0% (Ikano, Alior, Santander Consumer, BNP Paribas) | zobowiązania w Firefly III; raty widać na kontach | — | opis: [Finanse: kredyty i raty](finanse-zobowiazania.md) |
| Curve | nie importujemy | — | konto zamknięte, bez eksportu; obciążenia widać na kartach PKO |

Historię wczytały skrypty ([HOM-151](https://linear.app/pawel-linkshell-homelab/issue/HOM-151)). Wyciąg CSV pobieraj raz w miesiącu, dopóki bank nie jest podłączony przez Enable Banking. Zgodę w Enable Banking odnawiasz, gdy bank o to poprosi (zwykle co 90–180 dni).

## Import wyciągu CSV

1. W banku pobierz historię rachunku jako CSV.
2. Otwórz [Import](http://192.168.51.12:8101), wybierz **Importuj plik**, wskaż plik.
3. Przy pierwszym pliku z danego banku przypisz kolumny (data, kwota, opis, kontrahent) i konto. Zapisz konfigurację: następny plik z tego banku importuje się bez pytań.
4. Importer pomija transakcje, które już są w Firefly III, więc okresy wyciągów mogą się nakładać.

Przelew między własnymi kontami oznacz jako **transfer**, inaczej policzy się jako wydatek i przychód.
