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
| ING, Alior, Erste, Revolut, BNP Paribas | automatycznie przez Enable Banking | banki są na liście; konta do podłączenia ([HOM-125](https://linear.app/pawel-linkshell-homelab/issue/HOM-125)) |
| VeloBank | Enable Banking; gdy połączenie zawodzi, wyciąg CSV | na liście, ale ze stanem „major issues” (2026-11-11) |
| Raty 0% (Ikano, Santander Consumer) | zobowiązanie wpisane raz: kwota, rata, harmonogram | banków nie ma w Enable Banking |
| Curve | nie importujemy: obciążenia widać na podpiętych kartach | — |

## Import wyciągu CSV

1. W banku pobierz historię rachunku jako CSV.
2. Otwórz [Import](http://192.168.51.12:8101), wybierz **Importuj plik**, wskaż plik.
3. Przy pierwszym pliku z danego banku przypisz kolumny (data, kwota, opis, kontrahent) i konto. Zapisz konfigurację: następny plik z tego banku importuje się bez pytań.
4. Importer pomija transakcje, które już są w Firefly III, więc okresy wyciągów mogą się nakładać.

Przelew między własnymi kontami oznacz jako **transfer**, inaczej policzy się jako wydatek i przychód.
