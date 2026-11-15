# City break: silnik okazji

Zadanie [HOM-172](https://linear.app/pawel-linkshell-homelab/issue/HOM-172), część planu poczty [HOM-122](https://linear.app/pawel-linkshell-homelab/issue/HOM-122). Raz w tygodniu, w zestawieniu tygodniowym poczty, przychodzi najwyżej kilka propozycji wyjazdu na weekend dla dwóch osób: lot, nocleg i wszystkie koszty dodatkowe. Propozycja pojawia się tylko wtedy, gdy **z drzwi do drzwi** wychodzi wyraźnie taniej niż typowy koszt tej samej podróży. Nic nie jest kupowane automatycznie.

| Pole | Wartość |
|---|---|
| Kod | [`deploy/poczta/wyjazdy.py`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/wyjazdy.py) (ocena i sekcja), [`loty.py`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/loty.py) (ceny lotów), testy [`test_wyjazdy.py`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/test_wyjazdy.py), [`test_loty.py`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/test_loty.py) |
| Tabela dojazdów | [`deploy/poczta/dojazdy.json`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/dojazdy.json), sprawdzona 2026-11-15 |
| Kierunki | [`deploy/poczta/kierunki.json`](https://github.com/pawellinkshell/homelab/blob/main/deploy/poczta/kierunki.json): 20 miast |
| Gdzie działa | kontener `poczta-odsiew` w CT 101 (ten sam co zestawienie tygodniowe) |
| Wynik | `/opt/poczta/stan/city-break.json`, sekcja „✈️ City break” w zestawieniu tygodniowym; odpowiedzi Travelpayouts: `/opt/poczta/stan/travelpayouts.json` |
| Token | `/opt/poczta/sekrety/odsiew/travelpayouts` (Travelpayouts, bezpłatne konto partnera) |

## Stan

| Część | Zadanie | Stan |
|---|---|---|
| Tabela dojazdów, ocena, sekcja w zestawieniu | HOM-172 | gotowe; sekcja pusta, dopóki nie ma propozycji |
| Ceny lotów i typowa cena trasy z Travelpayouts | [HOM-282](https://linear.app/pawel-linkshell-homelab/issue/HOM-282) | kod gotowy; pierwsze pobranie po zapisaniu tokenu |
| Noclegi przez Claude z wyszukiwaniem w sieci | [HOM-283](https://linear.app/pawel-linkshell-homelab/issue/HOM-283) | po HOM-282 |
| Promocje z maili linii lotniczych jako dodatkowe kierunki | [HOM-284](https://linear.app/pawel-linkshell-homelab/issue/HOM-284) | po HOM-282 |

## Decyzje właściciela (2026-11-15)

- Ceny lotów: Travelpayouts (Aviasales Data API), bezpłatne konto partnera.
- Noclegi: `claude -p` z wyszukiwaniem w sieci, w ramach subskrypcji Claude. Bez OpenRouter i bez płatnych API.
- Wylot z Wrocławia albo z innego lotniska w zasięgu (Katowice, Poznań, Kraków, Berlin, Praga), jeśli po doliczeniu dojazdu nadal się opłaca.
- Własny silnik okazji, a nie tylko sygnały z maili. Sam lot bez noclegu i terminu nie jest propozycją (decyzja 2026-11-12).

## Jak liczona jest suma

Wszystko dla dwóch osób (`osoby` w tabeli), w złotych:

```
suma = lot (cena w obie strony × 2)
     + dojazd na lotnisko i powrót (najtańszy sposób z tabeli)
     + bagaż
     + transfer lotnisko docelowe – centrum, w obie strony
     + nocleg (całość)
```

- **Dojazd:** dla każdego lotniska tabela ma kilka sposobów (komunikacja, taksówka, auto). Bilet liczy się za osobę, taksówka i opłaty drogowe za całe auto, auto po `zl_za_km` (0,75 zł/km: paliwo i zużycie), parking za każdą rozpoczętą dobę od dnia wylotu do dnia powrotu. Wygrywa najtańszy. Pole `koszt_godziny` (domyślnie 0 zł) pozwala doliczyć wartość czasu w drodze, jeśli długi dojazd ma przegrywać z autem.
- **Bagaż:** jedna walizka kabinowa 10 kg na dwie osoby, w obie strony, 150 zł. Mały plecak jest w cenie biletu.
- **Transfer na miejscu:** 30 zł za osobę w jedną stronę; dla dalekich lotnisk (Beauvais, Charleroi, Skavsta, Torp, Stansted, Luton, Bergamo, Ciampino) więcej, według tabeli `lotniska_docelowe`.

Dojazd z centrum Wrocławia i powrót dla dwóch osób, 3 noce (`python3 deploy/poczta/wyjazdy.py dojazdy`):

| Lotnisko | Koszt | Sposób |
|---|---|---|
| WRO | 24 zł | autobus MPK 106, ok. 40 min |
| KTW | 260 zł | pociąg do Katowic + autobus na lotnisko, ok. 3,5 h |
| POZ | 240 zł | pociąg do Poznania + autobus 59, ok. 3 h |
| KRK | 360 zł | pociąg do Krakowa + pociąg na lotnisko, ok. 4 h |
| BER | 480 zł | FlixBus bezpośrednio na lotnisko, ok. 5 h |
| PRG | 340 zł | FlixBus bezpośrednio na lotnisko, ok. 5,5 h |

Auto wygrywa dopiero przy krótkim pobycie albo po doliczeniu wartości czasu. Kwoty są szacunkami z publicznych cenników (źródło przy każdym sposobie w tabeli). Tabelę trzeba sprawdzać raz na kwartał albo przy wyraźnej zmianie cen; HOM-283 robi to przez Claude i proponuje zmiany w PR.

## Ceny lotów

`loty.py` raz w tygodniu, w dniu zestawienia i przed nim, pyta Travelpayouts (Aviasales Data API, `prices_for_dates`) o **loty bezpośrednie w obie strony** w złotych:

- z każdego lotniska w tabeli dojazdów (WRO, KTW, POZ, KRK, BER, PRG),
- do każdego miasta z `kierunki.json` (kod miasta obejmuje wszystkie jego lotniska, np. Rzym = Fiumicino i Ciampino),
- na 3 miesiące naprzód, bez wylotów wcześniejszych niż za 5 dni.

To 360 zapytań co sekundę, ok. 6–7 minut. Limit to 400 zapytań na przebieg. Odpowiedzi są trzymane 3 dni w `travelpayouts.json`, więc ponowny przebieg w tym samym tygodniu nie pyta drugi raz. Ceny z kalendarza Travelpayouts to ceny z wyszukiwań innych użytkowników z ostatnich dni, a nie ceny na żywo: link w propozycji prowadzi do aktualnego wyszukiwania.

**Mediana** liczona jest osobno dla każdej trasy (lotnisko docelowe, lotnisko wylotu), z lotów w kształcie weekendu (co najmniej 5 cen), a gdy ich za mało, ze wszystkich lotów na trasie. Trasa z mniej niż 5 cenami nie ma mediany, więc nie daje propozycji.

Najlepsze 6 kandydatów (po jednym na miasto) trafia do `city-break.json` bez noclegu. Sekcja w zestawieniu pokazuje najwyżej 3 i tylko te z noclegiem, więc do czasu HOM-283 jest pusta. Gdy Travelpayouts odrzuci token (401), przebieg kończy się od razu, a poprzedni plik zostaje. Bez tokenu przebieg nie rusza. Najwyżej 3 nieudane próby w tygodniu.

Ręcznie, w CT 101:

```bash
docker exec poczta-odsiew python3 /app/loty.py raz
```

Wynik przebiegu jest w `odsiew.json` pod kluczem `loty` (liczba zapytań, odpowiedzi z pamięci, błędy, oferty, kandydaci).

## Kiedy to jest okazja

**Typowy koszt** to ta sama podróż w tych samych dniach, ale z **medianą** ceny lotu na trasie: dla każdego lotniska w zasięgu mediana × 2 + jego dojazd + bagaż + transfer; brany jest najtańszy wynik. Mediana pochodzi z kalendarza cen Travelpayouts (HOM-282).

Propozycja przechodzi, gdy jednocześnie:

1. termin to weekend: wylot w czwartek, piątek albo sobotę, powrót w niedzielę albo poniedziałek, 2–4 noce;
2. transport z drzwi do drzwi jest co najmniej **25%** tańszy od typowego (`PROG`);
3. oszczędność to co najmniej **150 zł** dla dwóch osób (`MIN_OSZCZEDNOSC`);
4. jest nocleg (bez noclegu propozycja się nie pokazuje).

Nocleg jest ten sam po obu stronach porównania, więc nie zmienia oszczędności; jest w sumie, żeby było widać całą cenę. Z jednego miasta idzie jedna propozycja (największa oszczędność), w sumie najwyżej 3.

Przykład: Lizbona, czwartek–niedziela, wylot z Katowic po 400 zł za osobę. Transport: 800 + 260 + 150 + 120 = 1330 zł. Typowo (mediana z Wrocławia 900 zł): 1800 + 24 + 150 + 120 = 2094 zł. Taniej o 764 zł (36%), więc to propozycja. Ta sama cena lotu z Berlina dałaby 1550 zł, czyli 26% taniej: też, ale już blisko progu.

## W zestawieniu tygodniowym

Sekcja „✈️ City break” w [zestawieniu tygodniowym poczty](poczta.md#zestawienie-tygodniowe), po subskrypcjach i paragonach. Dwa wiersze na propozycję:

```
✈️ City break (1)
• Lizbona (LIS), czw 10.12–nd 13.12, z Katowic: 1 930 zł dla 2 os. (typowo 2 694 zł, taniej o 764 zł, 36%)
  lot 2 × 400 zł Wizz Air · dojazd 260 zł (pociąg do Katowic + autobus AP) · bagaż 150 zł · transfer 120 zł · nocleg 3 n. 600 zł
```

Sekcja znika, gdy nie ma propozycji z noclegiem albo plik `city-break.json` ma więcej niż 8 dni. Uszkodzony wpis jest pomijany i nie psuje zestawienia.

## Prywatność i limity

- Do Travelpayouts idą tylko kody lotnisk i miesiące; token w nagłówku, nigdy w adresie. Do Claude (noclegi) tylko miasto, daty i liczba osób. Treść maili nigdy nie wychodzi z domu w tym celu; HOM-284 bierze z maili linii lotniczych tylko kody lotnisk i cenę z tematu.
- Claude działa przez `claude -p` na subskrypcji właściciela (ten sam token co przegląd reguł), najwyżej 3 wywołania w tygodniu. Bez OpenRouter i bez płatnych API.
- Bez scraperów Skyscannera, Google Flights i Bookingu (regulamin, niepewność).
- Nic nie jest rezerwowane ani kupowane.

## Kroki właściciela

Prośba „Dla właściciela” w [HOM-172](https://linear.app/pawel-linkshell-homelab/issue/HOM-172): bezpłatne konto partnera na travelpayouts.com i token API zapisany w CT 101:

```bash
read -rs -p 'Token Travelpayouts: ' H && printf '%s' "$H" > /opt/poczta/sekrety/odsiew/travelpayouts; unset H; echo
```

```bash
chmod 600 /opt/poczta/sekrety/odsiew/travelpayouts && chown 1000:1000 /opt/poczta/sekrety/odsiew/travelpayouts
```

Inne konta nie są potrzebne.
