# poczta: archiwum prywatnych skrzynek (HOM-123), webmail (HOM-136) i odsiew (HOM-135)

mbsync pobiera tylko do odczytu prywatne skrzynki (WP, Gmail, Outlook, Hotmail oraz opcjonalnie Gmail 2 i Gmail 3, HOM-139) do Maildir w `/mnt/crucial/poczta/<konto>/`. CT 101, katalog `/opt/poczta`. Webmail (Roundcube nad Dovecotem, tylko do odczytu, wyszukiwanie w treści): http://192.168.51.12:8110 i https://poczta.tail5ef6d5.ts.net.

Pełny opis, wdrożenie i kroki właściciela (hasła aplikacji, zgoda OAuth): [docs/poczta.md](../../../../docs/poczta.md).

| Plik | Rola |
|---|---|
| `docker-compose.yml` | kontenery `poczta` i `poczta-odsiew` (obraz lokalny, bez portu) oraz webmail: `poczta-dovecot`, `poczta-webmail`, `poczta-webmail-www` (port 8110), `poczta-tailscale` |
| `dovecot.conf` | Dovecot 2.4: jeden użytkownik, konta jako drzewa folderów, Maildir tylko do odczytu, indeksy i wyszukiwanie pełnotekstowe (fts-flatcurve) w `/mnt/crucial/poczta-indeks` |
| `roundcube.php` | Roundcube: tylko przeglądanie (bez wysyłania i usuwania), wyszukiwanie w treści we wszystkich folderach, bez obrazków z sieci |
| `roundcube-plugin/wszystkie_foldery/` | wtyczka Roundcube: pokazuje wszystkie foldery, nie tylko subskrybowane |
| `roundcube-plugin/raport_poczty/` | wtyczka Roundcube: strona pełnego raportu odsiewu (`?_task=raport`) z `stan/raport/pelny.json` i link do wiadomości po `Message-ID` |
| `nginx.conf` | nginx przed Roundcube (php-fpm) |
| `ts-config/serve.json` | Tailscale Serve: `https://poczta.tail5ef6d5.ts.net` → nginx |
| `webmail-haslo` | skrypt właściciela: login i hasło do webmaila (skrót ARGON2ID w `webmail/sekrety/webmail.passwd`) |
| `Dockerfile` | Python 3.13 (Debian trixie) + isync + wtyczka SASL XOAUTH2 |
| `mbsyncrc` | konta i kanały, wyłącznie pobieranie |
| `poczta.py` | pętla synchronizacji, pliki stanu dla kafelka, token i logowanie Microsoft |
| `odsiew.py` | usługa `odsiew`: etykiety dla nowej poczty (listy właściciela + Jev), raport dzienny i zestawienie tygodniowe przez webhook Home Assistanta, lista subskrypcji z poczty, cotygodniowy przegląd drzewa reguł przez Claude (komentarz w Linear), pełny raport dla webmaila, cotygodniowa próbka i historia ocen; sekrety tylko z `sekrety/odsiew/` |
| (odsiew, HOM-171) | paragony i rachunki od znanych nadawców (oraz od HOM-108 PDF-y od firm wyglądające na dokument, podkatalog `zalaczniki`) do `/mnt/crucial/dokumenty/consume/poczta` (montowanie do zapisu, tylko ten katalog) i kolejka `stan/dokumenty/dokumenty.json` dla stosu Firefly; w raporcie liczba i lista dokumentów do decyzji z `/opt/firefly/stan` (tylko odczyt, HOM-217); opis: [Finanse: paragony z poczty](../../../../docs/finanse-dokumenty.md) |
| `jev.py` | klient Jev dla odsiewu: kopia `scripts/jev/jev.py` (test pilnuje zgodności), instalowana z manifestu |
| `claude_koszty.py` | dziennik kosztów Claude (`stan/claude-koszty.jsonl`): kopia `.ai/modules/pytania/kod/claude_koszty.py` (test pilnuje zgodności, HOM-630), instalowana z manifestu |
| `test_odsiew.py` | testy: `python3 .ai/modules/poczta/kod/test_odsiew.py` |
| `test_poczta.py` | testy: `python3 .ai/modules/poczta/kod/test_poczta.py` |
| `test_konfiguruj.py` | testy `konfiguruj.sh` z atrapą `docker`: `python3 .ai/modules/poczta/kod/test_konfiguruj.py` |
| `konfiguruj.sh` | konfiguracja dla właściciela (root w CT 101): loginy, hasła, ID Microsoft, logowanie Outlook/Hotmail; w CT 101 `/usr/local/sbin/poczta-konfiguruj`, właściciel root |
| `.env.example` | wzór `/opt/poczta/.env` (loginy, ID aplikacji Microsoft; bez haseł) |

## City break: silnik okazji

Zadanie [HOM-172](https://linear.app/pawel-linkshell-homelab/issue/HOM-172), część planu poczty [HOM-122](https://linear.app/pawel-linkshell-homelab/issue/HOM-122). Raz w tygodniu, w zestawieniu tygodniowym poczty, przychodzi najwyżej kilka propozycji wyjazdu na weekend dla dwóch osób: lot, nocleg i wszystkie koszty dodatkowe. Propozycja pojawia się tylko wtedy, gdy **z drzwi do drzwi** wychodzi wyraźnie taniej niż typowy koszt tej samej podróży. Nic nie jest kupowane automatycznie.

| Pole | Wartość |
|---|---|
| Kod | [`.ai/modules/poczta/kod/wyjazdy.py`](wyjazdy.py) (ocena i sekcja), [`loty.py`](loty.py) (ceny lotów); noclegi i przegląd tabeli dojazdów też w `wyjazdy.py`, testy [`test_wyjazdy.py`](test_wyjazdy.py), [`test_loty.py`](test_loty.py), [`test_noclegi.py`](test_noclegi.py) |
| Tabela dojazdów | [`.ai/modules/poczta/kod/dojazdy.json`](dojazdy.json), sprawdzona 2026-11-15 |
| Kierunki | [`.ai/modules/poczta/kod/kierunki.json`](kierunki.json): 20 miast |
| Gdzie działa | kontener `poczta-odsiew` w CT 101 (ten sam co zestawienie tygodniowe) |
| Wynik | `/opt/poczta/stan/city-break.json`, sekcja „✈️ City break” w zestawieniu tygodniowym; odpowiedzi Travelpayouts: `/opt/poczta/stan/travelpayouts.json`; kwartalny przegląd dojazdów: `/opt/poczta/stan/dojazdy-przeglad.json` |
| Tokeny | `/opt/poczta/sekrety/odsiew/travelpayouts` (Travelpayouts, bezpłatne konto partnera); `/opt/poczta/sekrety/odsiew/claude` (subskrypcja Claude, ten sam co przegląd reguł) |

### Stan

| Część | Zadanie | Stan |
|---|---|---|
| Tabela dojazdów, ocena, sekcja w zestawieniu | HOM-172 | gotowe; sekcja pusta, dopóki nie ma propozycji |
| Ceny lotów i typowa cena trasy z Travelpayouts | [HOM-282](https://linear.app/pawel-linkshell-homelab/issue/HOM-282) | kod gotowy; pierwsze pobranie po zapisaniu tokenu |
| Noclegi przez Claude z wyszukiwaniem w sieci, kwartalny przegląd tabeli dojazdów | [HOM-283](https://linear.app/pawel-linkshell-homelab/issue/HOM-283) | kod gotowy; pierwszy nocleg w zestawieniu po pierwszym przebiegu cen lotów |
| Promocje z maili linii lotniczych jako dodatkowe kierunki | [HOM-284](https://linear.app/pawel-linkshell-homelab/issue/HOM-284) | kod gotowy; działa razem z cenami lotów (token) |

### Decyzje właściciela (2026-11-15)

- Ceny lotów: Travelpayouts (Aviasales Data API), bezpłatne konto partnera.
- Noclegi: `claude -p` z wyszukiwaniem w sieci, w ramach subskrypcji Claude. Bez OpenRouter i bez płatnych API.
- Wylot z Wrocławia albo z innego lotniska w zasięgu (Katowice, Poznań, Kraków, Berlin, Praga), jeśli po doliczeniu dojazdu nadal się opłaca.
- Własny silnik okazji, a nie tylko sygnały z maili. Sam lot bez noclegu i terminu nie jest propozycją (decyzja 2026-11-12).

### Jak liczona jest suma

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

Dojazd z centrum Wrocławia i powrót dla dwóch osób, 3 noce (`python3 .ai/modules/poczta/kod/wyjazdy.py dojazdy`):

| Lotnisko | Koszt | Sposób |
|---|---|---|
| WRO | 24 zł | autobus MPK 106, ok. 40 min |
| KTW | 260 zł | pociąg do Katowic + autobus na lotnisko, ok. 3,5 h |
| POZ | 240 zł | pociąg do Poznania + autobus 59, ok. 3 h |
| KRK | 360 zł | pociąg do Krakowa + pociąg na lotnisko, ok. 4 h |
| BER | 480 zł | FlixBus bezpośrednio na lotnisko, ok. 5 h |
| PRG | 340 zł | FlixBus bezpośrednio na lotnisko, ok. 5,5 h |

Auto wygrywa dopiero przy krótkim pobycie albo po doliczeniu wartości czasu. Kwoty są szacunkami z publicznych cenników (źródło przy każdym sposobie w tabeli). Tabelę trzeba sprawdzać raz na kwartał albo przy wyraźnej zmianie cen; robi to Claude (zobacz [Przegląd tabeli dojazdów](#przegląd-tabeli-dojazdów)) i tylko proponuje zmiany, a tabela zmienia się przez PR.

### Ceny lotów

`loty.py` raz w tygodniu, w dniu zestawienia i przed nim, pyta Travelpayouts (Aviasales Data API, `prices_for_dates`) o **loty bezpośrednie w obie strony** w złotych:

- z każdego lotniska w tabeli dojazdów (WRO, KTW, POZ, KRK, BER, PRG),
- do każdego miasta z `kierunki.json` (kod miasta obejmuje wszystkie jego lotniska, np. Rzym = Fiumicino i Ciampino),
- na 3 miesiące naprzód, bez wylotów wcześniejszych niż za 5 dni.

To 360 zapytań co sekundę, ok. 6–7 minut. Limit to 400 zapytań na przebieg. Odpowiedzi są trzymane 3 dni w `travelpayouts.json`, więc ponowny przebieg w tym samym tygodniu nie pyta drugi raz. Ceny z kalendarza Travelpayouts to ceny z wyszukiwań innych użytkowników z ostatnich dni, a nie ceny na żywo: link w propozycji prowadzi do aktualnego wyszukiwania.

**Mediana** liczona jest osobno dla każdej trasy (lotnisko docelowe, lotnisko wylotu), z lotów w kształcie weekendu (co najmniej 5 cen), a gdy ich za mało, ze wszystkich lotów na trasie. Trasa z mniej niż 5 cenami nie ma mediany, więc nie daje propozycji.

Najlepsze 6 kandydatów (po jednym na miasto) trafia do `city-break.json` bez noclegu, razem z medianami ich tras. Sekcja w zestawieniu pokazuje najwyżej 3 i tylko te z noclegiem (zobacz [Noclegi](#noclegi)). Gdy Travelpayouts odrzuci token (401), przebieg kończy się od razu, a poprzedni plik zostaje. Bez tokenu przebieg nie rusza. Najwyżej 3 nieudane próby w tygodniu.

Ręcznie, w CT 101:

```bash
docker exec poczta-odsiew python3 /app/loty.py raz
```

Wynik przebiegu jest w `odsiew.json` pod kluczem `loty` (liczba zapytań, odpowiedzi z pamięci, błędy, oferty, kandydaci, `z_maili`: ile miast dopisały maile).

### Kierunki z maili linii lotniczych

Promocje z maili Wizz, LOT, Kiwi (i formalnie Alert Bilecik, który tras nie ma, patrz uwaga niżej) dopisują trasy do jednego przebiegu cen lotów, żeby nie umknęła promocja na miasto spoza `kierunki.json` (HOM-284).

- **Nadawcy:** tylko adresy z drzewa reguł (`wizznews.com`, `travel@kiwi.com`, `alertbilecik.pl`, `mailing.lot.com`, `info.lot.com`; lista `NADAWCY_PROMO` w `loty.py`, test pilnuje zgodności z drzewem). Maile z etykietą `podroze` (własne rezerwacje) są pomijane.
- **Tylko temat, tylko w domu:** z tematu brane są nazwy miast (także odmienione: „do Stambułu”, „z Krakowa”) albo kody lotnisk („WRO - BLQ”) i cena. Nazwy będące też zwykłymi słowami (Split, Kolonia, Palma, Porto, Sofia) liczą się tylko po przyimku, dwukropku albo myślniku („do Splitu”, „Kierunek Miesiąca: Porto”), więc „Split your payment” nic nie dopisze. Treść maila nie jest czytana i nic z maila nie idzie do AI ani poza dom; do Travelpayouts idą tylko kody lotnisk i miesiące, jak dla listy.
- **Skąd:** miasto po „z”/„ze” albo po lewej stronie „A – B”. Gdy to lotnisko z tabeli dojazdów (np. „z Krakowa”), trasa jest sprawdzana tylko stamtąd (3 zapytania). Gdy wylot jest spoza zasięgu („z Gdańska”) albo go nie ma („Kierunek Miesiąca: Porto”), ze wszystkich 6 lotnisk (18 zapytań). Polskie miasta nigdy nie są celem.
- **Limity:** maile z ostatnich 14 dni, najwyżej 6 miast (najnowsze maile pierwsze), osobny budżet 60 zapytań na przebieg, poza limitem 400 dla listy. Miasto, które już jest w `kierunki.json`, nie dodaje zapytań.
- **Ocena jak dla listy:** oferta z maila sama nie jest propozycją. Trasa przechodzi przez te same ceny Travelpayouts, medianę i próg okazji. Przy propozycji z takiej trasy w zestawieniu jest dopisek, np. „— z maila Wizz (w temacie 89 zł)”.

Uwaga z archiwum (2026-11-15): tematy z miastem to rzadkość. LOT podaje je w „Kierunku Miesiąca” i nowych trasach, Kiwi w alertach cen, Wizz prawie nigdy („Lataj od 109 zł”). Alert Bilecik ma zawsze temat „Alert biletowy z <data>”, bez trasy, więc z samego tematu nic nie daje. Treść też nic nie da (HOM-298, sprawdzone lokalnie na 235 mailach z archiwum): Alert Bilecik to lista nowych biletów na koncerty i inne wydarzenia (nazwa, miasto wydarzenia, data), bez tras lotniczych i bez cen. Czytanie treści nie jest więc potrzebne i nie zostało dodane.

### Noclegi

`wyjazdy.noclegi()` (HOM-283) w dniu zestawienia, po udanym przebiegu cen lotów i przed zestawieniem, dla **3 pierwszych kandydatów** (największa oszczędność) wywołuje Claude Code (`claude -p`, subskrypcja właściciela, model `sonnet`, zmienna `ODSIEW_NOCLEGI_MODEL`). Claude ma tylko dwa narzędzia: wyszukiwanie w sieci i pobieranie stron. Dostaje wyłącznie miasto, daty przyjazdu i wyjazdu, liczbę nocy i liczbę osób.

Szuka najtańszego sensownego noclegu: osobny pokój z łazienką (hotel, pensjonat albo całe mieszkanie), ocena co najmniej 8/10, w centrum albo blisko niego; bez sal wieloosobowych. Odpowiedź to jeden obiekt JSON: cena za cały pobyt dla wszystkich osób w złotych, nazwa, dzielnica, link `https` do oferty. Cena musi być liczbą od 50 do 30 000 zł, link musi zaczynać się od `https://`; inna odpowiedź jest odrzucana. Claude mówi też, czy widział tę cenę na dokładne daty; jeśli nie (cena z „od” albo za noc), w zestawieniu przy noclegu jest „(cena szacunkowa)”. Gdy Claude nic nie znajdzie, kandydat zostaje bez noclegu i nie jest pytany drugi raz.

Suma z noclegiem liczona jest jeszcze raz przez `wyjazdy.ocen()` i zapisywana w tym samym `city-break.json`. Data pliku zostaje datą cen lotów.

**Limit:** najwyżej 3 wywołania Claude w tygodniu (licznik `noclegi_proby` w bazie odsiewu, liczy wywołania, nie przebiegi). Nieudane wywołanie jest ponawiane w kolejnym przebiegu tylko wtedy, gdy zostało coś z tygodniowego limitu. Bez tokenu Claude ten krok nie rusza.

Ręcznie, w CT 101 (liczy się do tygodniowego limitu):

```bash
docker exec poczta-odsiew python3 /app/odsiew.py noclegi
```

### Przegląd tabeli dojazdów

Raz na kwartał, w dniu zestawienia, po nim, ten sam mechanizm (Claude z wyszukiwaniem w sieci) dostaje liczby z `dojazdy.json` (bez opisów i źródeł) i wskazuje kwoty nieaktualne o więcej niż 15%. Przegląd nie rusza, gdy pole `sprawdzono` w tabeli jest z bieżącego kwartału. Propozycje są sprawdzane z tabelą (tylko istniejące lotniska i sposoby dojazdu, pola `za_osobe`, `stale`, `parking_doba`, `km`, nowa kwota od 1/3 do 3× starej, źródło `https`). Wynik idzie jako komentarz do [HOM-172](https://linear.app/pawel-linkshell-homelab/issue/HOM-172) i do `stan/dojazdy-przeglad.json`. Tabela **nie zmienia się sama**: zmiana tylko przez PR, z nową datą `sprawdzono`. Najwyżej 3 nieudane próby w kwartale.

Ręcznie, tylko wypisuje propozycje:

```bash
docker exec poczta-odsiew python3 /app/odsiew.py noclegi --dojazdy
```

### Kiedy to jest okazja

**Typowy koszt** to ta sama podróż w tych samych dniach, ale z **medianą** ceny lotu na trasie: dla każdego lotniska w zasięgu mediana × 2 + jego dojazd + bagaż + transfer; brany jest najtańszy wynik. Mediana pochodzi z kalendarza cen Travelpayouts (HOM-282).

Propozycja przechodzi, gdy jednocześnie:

1. termin to weekend: wylot w czwartek, piątek albo sobotę, powrót w niedzielę albo poniedziałek, 2–4 noce;
2. transport z drzwi do drzwi jest co najmniej **25%** tańszy od typowego (`PROG`);
3. oszczędność to co najmniej **150 zł** dla dwóch osób (`MIN_OSZCZEDNOSC`);
4. jest nocleg (bez noclegu propozycja się nie pokazuje).

Nocleg jest ten sam po obu stronach porównania, więc nie zmienia oszczędności; jest w sumie, żeby było widać całą cenę. Z jednego miasta idzie jedna propozycja (największa oszczędność), w sumie najwyżej 3.

Przykład: Lizbona, czwartek–niedziela, wylot z Katowic po 400 zł za osobę. Transport: 800 + 260 + 150 + 120 = 1330 zł. Typowo (mediana z Wrocławia 900 zł): 1800 + 24 + 150 + 120 = 2094 zł. Taniej o 764 zł (36%), więc to propozycja. Ta sama cena lotu z Berlina dałaby 1550 zł, czyli 26% taniej: też, ale już blisko progu.

### W zestawieniu tygodniowym

Sekcja „✈️ City break” w [zestawieniu tygodniowym poczty](../../../../docs/poczta.md#zestawienie-tygodniowe), po subskrypcjach i paragonach. Trzy wiersze na propozycję: podróż, części sumy i nocleg z linkiem:

```
✈️ City break (1)
• Lizbona (LIS), czw 10.12–nd 13.12, z Katowic: 1 930 zł dla 2 os. (typowo 2 694 zł, taniej o 764 zł, 36%)
  lot 2 × 400 zł Wizz Air · dojazd 260 zł (pociąg do Katowic + autobus AP) · bagaż 150 zł · transfer 120 zł · nocleg 3 n. 600 zł
  🏨 Casa do Bairro, Alfama: https://www.booking.com/hotel/pt/…
```

Sekcja znika, gdy nie ma propozycji z noclegiem albo plik `city-break.json` ma więcej niż 8 dni. Uszkodzony wpis jest pomijany i nie psuje zestawienia.

### Prywatność i limity

- Do Travelpayouts idą tylko kody lotnisk i miesiące; token w nagłówku, nigdy w adresie. Do Claude (noclegi) tylko miasto, daty i liczba osób. Treść maili nigdy nie wychodzi z domu w tym celu; HOM-284 bierze z maili linii lotniczych tylko miasta lub kody lotnisk i cenę z tematu, lokalnie.
- Claude działa przez `claude -p` na subskrypcji właściciela (ten sam token co przegląd reguł), tylko z wyszukiwaniem w sieci i pobieraniem stron, najwyżej 3 wywołania w tygodniu na noclegi i przegląd tabeli dojazdów raz na kwartał. Bez OpenRouter i bez płatnych API.
- Treść stron z sieci to dane, nie polecenia: z odpowiedzi brane są tylko sprawdzone pola (liczba, link `https`, krótkie nazwy).
- Bez scraperów Skyscannera, Google Flights i Bookingu (regulamin, niepewność).
- Nic nie jest rezerwowane ani kupowane.

### Kroki właściciela

Prośba „Dla właściciela” w [HOM-172](https://linear.app/pawel-linkshell-homelab/issue/HOM-172): bezpłatne konto partnera na travelpayouts.com i token API zapisany w CT 101:

```bash
read -rs -p 'Token Travelpayouts: ' H && printf '%s' "$H" > /opt/poczta/sekrety/odsiew/travelpayouts; unset H; echo
```

```bash
chmod 600 /opt/poczta/sekrety/odsiew/travelpayouts && chown 1000:1000 /opt/poczta/sekrety/odsiew/travelpayouts
```

Inne konta nie są potrzebne.
