# poczta: archiwum prywatnych skrzynek (HOM-123), webmail (HOM-136) i odsiew (HOM-135)

mbsync pobiera tylko do odczytu prywatne skrzynki (WP, Gmail, Outlook, Hotmail oraz opcjonalnie Gmail 2 i Gmail 3, HOM-139) do Maildir w `/mnt/crucial/poczta/<konto>/`. CT 101, katalog `/opt/poczta`. Webmail (Roundcube nad Dovecotem, tylko do odczytu, wyszukiwanie w treści): http://192.168.51.12:8110 i https://poczta.tail5ef6d5.ts.net.

Pełny opis, wdrożenie i kroki właściciela (hasła aplikacji, zgoda OAuth): [Opis dla właściciela](#opis-dla-wlasciciela-hom-123).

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
| (odsiew, HOM-171) | paragony i rachunki od znanych nadawców (oraz od HOM-108 PDF-y od firm wyglądające na dokument, podkatalog `zalaczniki`) do `/mnt/crucial/dokumenty/consume/poczta` (montowanie do zapisu, tylko ten katalog) i kolejka `stan/dokumenty/dokumenty.json` dla stosu Firefly; w raporcie gotowe sekcje innych modułów ([opis](#sekcje-innych-modułów-w-raporcie)); dokumenty: [Finanse: paragony z poczty](../../firefly/kod/README.md#paragony-i-rachunki-z-poczty) |
| `jev.py` | klient Jev dla odsiewu: nie leży w tym katalogu, generator umów kopiuje go z `.ai/platform/engine/jev/kod/jev.py` ([`render.py`](render.py)) do `.ai/domains/_spiecie/poczta/`, skąd instaluje go `app-deploy` |
| `claude_koszty.py` | dziennik kosztów Claude (`stan/claude-koszty.jsonl`): bajtowa kopia wspólnego pliku (zgodność kopii pilnuje `COPIES` w `.ai/platform/engine/checks/kod/check_manifests.py`, HOM-630, HOM-2121), instalowana z manifestu |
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
- **Transfer na miejscu:** 30 zł za osobę w jedną stronę; dla dalekich lotnisk (Beauvais, Charleroi, Skavsta, Torp, Stansted, Luton, Bergamo) więcej, według tabeli `lotniska_docelowe`.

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

Sekcja „✈️ City break” w [zestawieniu tygodniowym poczty](#zestawienie-tygodniowe), po subskrypcjach i paragonach. Trzy wiersze na propozycję: podróż, części sumy i nocleg z linkiem:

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

### Kroki właściciela: city break

Prośba „Dla właściciela” w [HOM-172](https://linear.app/pawel-linkshell-homelab/issue/HOM-172): bezpłatne konto partnera na travelpayouts.com i token API zapisany w CT 101:

```bash
read -rs -p 'Token Travelpayouts: ' H && printf '%s' "$H" > /opt/poczta/sekrety/odsiew/travelpayouts; unset H; echo
```

```bash
chmod 600 /opt/poczta/sekrety/odsiew/travelpayouts && chown 1000:1000 /opt/poczta/sekrety/odsiew/travelpayouts
```

Inne konta nie są potrzebne.

<a id="opis-dla-wlasciciela-hom-123"></a>

## Opis dla właściciela (HOM-123)

Etap 1 planu [HOM-122](https://linear.app/pawel-linkshell-homelab/issue/HOM-122), zadanie [HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123). Poczta z prywatnych skrzynek (WP, Gmail, Outlook, Hotmail oraz opcjonalnie dwóch kolejnych kont Gmail, [HOM-139](https://linear.app/pawel-linkshell-homelab/issue/HOM-139)) sama trafia do lokalnego archiwum na dysku Crucial. Synchronizacja jest jednokierunkowa i tylko do odczytu: na kontach źródłowych nic się nie zmienia. Skrzynki służbowe są pominięte (decyzja właściciela).

Etap 3 ([HOM-135](https://linear.app/pawel-linkshell-homelab/issue/HOM-135)): [odsiew przez Jev i raport dzienny na iPhone'a](#odsiew-i-raport-dzienny), w trybie próbnym. Etap 2 ([HOM-136](https://linear.app/pawel-linkshell-homelab/issue/HOM-136)): [webmail z wyszukiwaniem w treści](#webmail-i-wyszukiwanie), całe archiwum w jednym miejscu. Przed nami: streszczenia pisane przez Claude'a.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/poczta` |
| Program | [mbsync (isync)](https://isync.sourceforge.io) 1.5, obraz lokalny `homelab/poczta:local` z [`.ai/modules/poczta/kod/Dockerfile`](Dockerfile) (Python 3.13 na Debianie trixie + isync + wtyczka SASL XOAUTH2) |
| Pętla i logowanie Microsoft | [`.ai/modules/poczta/kod/poczta.py`](poczta.py), konfiguracja kont [`.ai/modules/poczta/kod/mbsyncrc`](mbsyncrc) |
| Poczta | `/mnt/crucial/poczta/<konto>/`, format Maildir (jedna wiadomość = jeden plik) |
| Sekrety | `/opt/poczta/sekrety/` (prawa `700`, właściciel `1000:1000`): `wp.haslo`, `gmail.haslo`, `gmail2.haslo`, `gmail3.haslo`, `outlook.oauth.json`, `hotmail.oauth.json`. Odsiew ma osobny podkatalog `sekrety/odsiew/` (`openrouter-jev`, `ha.webhook`, `linear`, `claude`) i widzi tylko jego: haseł i tokenów skrzynek nie może odczytać |
| Loginy i ID aplikacji Microsoft | `/opt/poczta/.env` (`600`), wzór [`.ai/modules/poczta/kod/.env.example`](.env.example) |
| Stan | `/opt/poczta/stan/<konto>.json`; odsiew: `odsiew.json`, `odsiew.db`, `raport.txt`, `zestawienie.txt` (zestawienie tygodniowe), `city-break.json` (propozycje city breaków, [HOM-172](#city-break-silnik-okazji)), `travelpayouts.json` (ceny lotów z ostatnich 3 dni, [HOM-282](#ceny-lotów)), `raport/pelny.json` (pełny raport dla webmaila), `reguly.json`, `oceny.json` (historia ocen próbek), `probka*.csv` |
| Publikowane podsumowanie | `/opt/pub/poczta/summary.json` ([HOM-1995](https://linear.app/pawel-linkshell-homelab/issue/HOM-1995)): stan i świeżość kont, stan odsiewu i liczby etykiet z dzisiaj dla kafelka „Stan modułów”; **nigdy adresy, nadawcy, tematy ani treść błędów**. Katalog zakłada się raz: [DEPLOY.md](../deploy/DEPLOY.md) |
| WWW | webmail [http://192.168.51.12:8110](http://192.168.51.12:8110), poza domem [https://poczta.tail5ef6d5.ts.net](https://poczta.tail5ef6d5.ts.net); kafelki Homepage „Poczta (webmail)” i „Poczta (archiwum)” na stronie Dokumenty, grupa „Poczta i hasła” |
| Webmail | [Roundcube](https://roundcube.net) 1.7 (php-fpm + nginx) nad [Dovecotem](https://www.dovecot.org) 2.4 (IMAP tylko w sieci Dockera); indeksy i wyszukiwanie pełnotekstowe w `/mnt/crucial/poczta-indeks` |
| Backup | nocny, grupa PBS `host/mail-auto`, `keep-daily=14`, `keep-weekly=8`, `keep-monthly=12` |

### Jak działa

- Kontener `poczta` dla każdego konta osobno uruchamia `mbsync` co 5 minut (`POCZTA_CO_ILE`).
- Pierwsza synchronizacja pobiera całą historię i może trwać godziny (limit jednego przebiegu: 12 h). Gmail wysyła przez IMAP najwyżej ok. 2,5 GB dziennie, więc duża skrzynka może dociągać się kilka dni. Przerwany przebieg kontynuuje od miejsca, w którym skończył.
- Po błędzie przerwa rośnie: 5, 10, 20 min… do 6 h. Wiele nieudanych logowań z rzędu mogłoby zablokować konto u dostawcy.
- Wynik każdego przebiegu trafia do pliku stanu. Kafelek podaje nazwy kont z błędem, więc błąd nie ginie w logu.

#### Które foldery

| Konto | Foldery |
|---|---|
| WP, Outlook, Hotmail | wszystkie (z Koszem i Spamem) |
| Gmail, Gmail 2, Gmail 3 | tylko „Wszystkie” (`[Gmail]/All Mail` albo `[Gmail]/Wszystkie`, zależnie od języka Gmaila). Są tam wszystkie wiadomości poza Spamem i Koszem, każda raz. Etykiety Gmaila to w IMAP osobne foldery z tymi samymi wiadomościami, więc ich nie pobieramy. Przy innym języku Gmaila folder nie zostanie znaleziony i kafelek pokaże „OK” z 0 wiadomości: wtedy dopisz jego nazwę w `Patterns` |

#### Tylko odczyt

Każdy kanał w `mbsyncrc` ma `Sync PullNew PullFlags`, `Create Near`, `Remove None`, `Expunge None`. mbsync pobiera tylko nowe wiadomości i ich flagi z serwera do archiwum. Niczego nie wysyła na serwer: nie zmienia flag (np. „przeczytana”), nie tworzy ani nie usuwa folderów, nie kasuje wiadomości. Wiadomość usunięta u dostawcy zostaje w archiwum. Test [`test_poczta.py`](test_poczta.py) pilnuje tych ustawień.

Treść wiadomości to dane z zewnątrz. W etapie 3 krok AI dostanie je bez narzędzi.

Jedyny wyjątek to ręczne [sprzątanie skrzynek źródłowych](#sprzątanie-skrzynek-źródłowych) (HOM-173): osobny skrypt, który przenosi zatwierdzone reklamy do Kosza u dostawcy. Pobieranie się przez to nie zmienia.

### Webmail i wyszukiwanie

Całe archiwum wszystkich kont w przeglądarce: [http://192.168.51.12:8110](http://192.168.51.12:8110) w domu, [https://poczta.tail5ef6d5.ts.net](https://poczta.tail5ef6d5.ts.net) poza domem (z włączonym Tailscale). iPhone w domu ma Tailscale wyłączony (On Demand), więc w domu używaj adresu `192.168.51.12`.

- **Foldery:** każde konto to osobne drzewo: `WP/…`, `Gmail/[Gmail]/Wszystkie` (oraz `Gmail2/…`, `Gmail3/…`), `Outlook/…`, `Hotmail/…`. Folder `INBOX` na samej górze jest zawsze pusty: wymaga go IMAP, a poczta leży w folderach kont. Nowe foldery z kont pojawiają się same (wtyczka `wszystkie_foldery`).
- **Wyszukiwanie:** domyślnie w temacie, nadawcy, adresatach i treści, we wszystkich folderach wszystkich kont (Roundcube: „Zakres: wszystkie foldery”). Wielkość liter i polskie znaki nie mają znaczenia: „zolw” znajdzie „żółw”. Działa też fragment słowa: „pralk” znajdzie „pralka” i „pralki”. Indeks pełnotekstowy (Dovecot [fts-flatcurve](https://doc.dovecot.org/main/core/plugins/fts_flatcurve.html)) buduje się sam przy pierwszym otwarciu folderu i przy wyszukiwaniu; pierwsze wyszukiwanie w dużym folderze może trwać dłużej.
- **Tylko do odczytu:** Dovecot widzi Maildir zamontowany tylko do odczytu, więc nie zmienia ani jednego pliku archiwum ani plików stanu mbsync (`.mbsyncstate`, `.uidvalidity`). Roundcube nie wysyła poczty i nie ma w nim pisania, odpowiadania, przenoszenia ani usuwania. Oznaczenie „przeczytana” nie zapisuje się; flagi pochodzą z kont (mbsync `PullFlags`).
- **Bezpieczeństwo:** własne logowanie (jeden login, hasło ustawia właściciel skryptem, skrót ARGON2ID), limit 3 nieudanych logowań na minutę, sesja wygasa po 60 min bezczynności. Obrazki z internetu w treści się nie ładują (śledzące piksele). IMAP Dovecota nie ma portu na zewnątrz: działa tylko w wewnętrznej sieci Dockera `webmail`, do której kontenery mbsync i odsiewu nie należą.
- **Etykiety odsiewu (etap 3)** nie są widoczne w webmailu. Słowa kluczowe IMAP zapisują się w nazwach plików Maildir, a archiwum jest tylko do odczytu. Etykiety są w `stan/odsiew.db`, w raporcie dziennym i na stronie pełnego raportu w webmailu (niżej, „Pełny raport w webmailu”).

Test przed wdrożeniem (CT 101, sztuczny Maildir, 2026-11-11): prawdziwy `mbsync` z tymi samymi ustawieniami kanału pobierał nowe wiadomości i flagi do Maildir, który w tym czasie czytał Dovecot. Synchronizacja kończyła się bez błędów, bez duplikatów, a Dovecot od razu widział nową pocztę i nowe flagi. Po próbach `STORE`, `EXPUNGE`, `APPEND` i `CREATE` przez IMAP suma kontrolna drzewa Maildir była taka sama jak przed nimi.

### Odsiew i raport dzienny

Etap 3 ([HOM-135](https://linear.app/pawel-linkshell-homelab/issue/HOM-135)). Usługa `odsiew` (kontener `poczta-odsiew`, ten sam obraz) co 10 minut czyta nową pocztę z archiwum i nadaje każdej wiadomości etykietę. Maildir ma zamontowany tylko do odczytu. Etykiety są w lokalnej bazie `/opt/poczta/stan/odsiew.db`; na kontach źródłowych i w archiwum nic się nie zmienia.

| Etykieta | Znaczenie |
|---|---|
| `do-zrobienia` | trzeba coś zrobić: odpisać, zapłacić, podpisać, potwierdzić |
| `wazne` | dotyczy Ciebie osobiście (osoba, bank, urząd, lekarz, szkoła), bez pilnego działania |
| `informacja` | automatyczne potwierdzenie: zamówienie, płatność, przesyłka, wyciąg |
| `szum` | newsletter, reklama, powiadomienia serwisów |
| `ludzie`, `rachunki`, `urzedy`, `podroze` | grupy z [drzewa reguł](#drzewo-regul) ([HOM-168](https://linear.app/pawel-linkshell-homelab/issue/HOM-168)): poczta od ludzi (prywatne skrzynki typu Gmail, WP, bez nagłówków listy mailingowej), rachunki i płatności (media, banki, kredyty), urzędy i lekarze (także ubezpieczenia i zarządca budynku), podróże. Jev nadal sprawdza oszustwo, potrzebę działania i reklamę |
| `okazja` | pieniądze bez wysiłku ([HOM-169](https://linear.app/pawel-linkshell-homelab/issue/HOM-169)): wygasające punkty, zwrot, bon do odebrania bez zakupu. Jev wyciąga je z szumu i informacji; w raporcie pełna lista z 💰 |
| `praca` | oferta pracy z alertów LinkedIn (HOM-169), z drzewa reguł, bez Jev; stawka z treści, w poniedziałkowym raporcie lista najlepiej płatnych |
| `paragon` | paragon, potwierdzenie zamówienia lub transakcji od znanego nadawcy (Bolt, Uber, Allegro, Curve, Przelewy24); w raporcie tylko liczba |
| `podejrzane` | wygląda na phishing lub oszustwo |
| `niepewne` | Jev dał dwie różne kategorie; w raporcie jeden wiersz z nadawcami, żeby nic nie zginęło |
| `alert` | automatyczne powiadomienie o koncie lub bezpieczeństwie albo kod jednorazowy: alert logowania, kod weryfikacyjny, potwierdzenie adresu, zmiana hasła, podłączona aplikacja. W raporcie tylko liczby według nadawcy ([HOM-144](https://linear.app/pawel-linkshell-homelab/issue/HOM-144)) |
| `wlasna` | wiadomość z Twojego własnego adresu (np. wysłane w Gmailu); poza raportem |
| `bez-oceny` | Jev nie odpowiedział albo skończył się limit dzienny; ponowienie w następnych przebiegach (do 5 prób; błąd klucza i brak sieci nie zużywają prób ani limitu) |

#### Warstwy

1. **Twoje listy** w `/opt/poczta/stan/reguly.json` (plik opcjonalny, czytany przy każdym przebiegu):

    ```json
    {"wazne": ["jan.kowalski@example.com", "urzad.gov.pl"], "szum": ["newsletter.example.com"]}
    ```

    Wpis z `@` w środku to pełny adres, pozostałe to domena razem z poddomenami. `szum` kończy sprawę bez pytania Jev. `wazne` gwarantuje co najmniej etykietę `wazne`, ale Jev nadal sprawdza, czy trzeba coś zrobić i czy to nie oszustwo (nadawcę da się podrobić).
2. **Drzewo reguł** <a id="drzewo-regul"></a>w repo, [`.ai/modules/poczta/kod/drzewo-regul.txt`](drzewo-regul.txt) ([HOM-168](https://linear.app/pawel-linkshell-homelab/issue/HOM-168)): stałe reguły według nadawcy i tematu, sprawdzane po Twoich listach i przed Jev. `szum`, `paragon` i `praca` kończą sprawę bez pytania Jev; grupy (`ludzie`, `rachunki`, `urzedy`, `podroze`, a także `wazne`) działają jak lista `wazne`: Jev dalej sprawdza oszustwo (phishing podszywa się pod banki), działanie i reklamę. Opis składni jest na początku pliku. Zasady:

    - wygrywa najdokładniejszy nadawca: pełny adres, potem najdłuższa domena (`news.bank.pl` przed `bank.pl`); przy remisie pierwszy w pliku;
    - potem wyjątki (wyrażenie regularne, bez rozróżniania wielkości liter) po temacie (`temat`) albo po początku treści, pierwszych 1000 znakach (`tresc`): najpierw nadawcy, potem całej sekcji. Wyjątek nadawcy nie wyśle do `szum`, `paragon` ani `praca` wiadomości, którą wyjątek sekcji kieruje do Jev. Sekcje `szum`, `paragon` i `praca` mają wyjątki bezpieczeństwa: faktura, wezwanie do zapłaty, zaległość, nieudana płatność, polisa, regulamin, zmiana umowy lub oprocentowania, logowanie, hasło, kod weryfikacyjny idą do Jev, więc rachunek nie zginie w szumie;
    - sekcja `[jev]` wyłącza adres z szerszej domeny (np. komunikaty WP z domeny `wp.pl`, która jest w `ludzie`);
    - poczta z Twoich adresów nie przechodzi przez drzewo. Zły plik (literówka, zły regex) nie zatrzymuje odsiewu: drzewo jest wtedy puste, wszystko ocenia Jev, kafelek pokazuje „błąd oceny”, a błąd z numerem linii jest w `/opt/poczta/stan/odsiew.json`. Test w repo nie przepuści takiego pliku.

    LinkedIn ([HOM-169](https://linear.app/pawel-linkshell-homelab/issue/HOM-169)): powiadomienia, newslettery, grupy i reklamy Premium to `szum`; alerty o ofertach (`jobalerts-noreply`, `jobs-listings`, `jobs-noreply`) to `praca`; wiadomości od rekruterów (`inmail-hit-reply`, `messaging-digest-noreply`) to `wazne`; zaproszenie trafia do `wazne`, gdy w treści jest rekruter (recruiter, talent acquisition, headhunter, hiring), inaczej do szumu; „Chcę się połączyć” z wiadomością i alerty bezpieczeństwa (`security-noreply`) ocenia Jev. Pomiar zaproszeń z 2 lat: 96 ze 133 od rekruterów.

    Z cotygodniowego przeglądu ([HOM-203](https://linear.app/pawel-linkshell-homelab/issue/HOM-203)) przyjęte do drzewa: W48 ([HOM-484](https://linear.app/pawel-linkshell-homelab/issue/HOM-484)): `mailing.bnpparibas.pl` (marketing banku) i `milesandmore.lot.com` (program lojalnościowy LOT; bilety i odprawy do `podroze`, wygasające mile do Jev) w `szum`.

    Celowo poza drzewem: Orange, Revolut, konta Google, Citi Handlowy (ta sama skrzynka wysyła reklamy i ważne komunikaty).

    **Jak dodać regułę:** dopisz nadawcę pod właściwą sekcją (`domena.pl` albo `adres@domena.pl`), w razie potrzeby wcięty wyjątek `temat <regex> -> <etykieta|jev>` albo `tresc <regex> -> <etykieta|jev>`, uruchom `python3 .ai/modules/poczta/kod/test_odsiew.py` i zrób PR. Po wdrożeniu (`python3 .ai/platform/services/smoke/kod/wdroz.py poczta`) `odsiew.py ponow 24` stosuje nowe drzewo do poczty z ostatniej doby. Szybka zmiana bez PR: lista w `reguly.json` (warstwa 1).

    Pomiar na archiwum 2025–2026 (21 848 wiadomości, bez własnych): drzewo kończy bez Jev 61,6% poczty (szum 11 961, paragony 1507), grupy z Jev 3,9%; zapytań do Jev o 64,3% mniej (20 954 → 7486). Żadna wiadomość z tematem o fakturze do zapłaty, zaległości, nieudanej płatności, polisie, zmianie umowy ani logowaniu nie trafia do `szum` ani `paragon`.
3. **Jev** ([opis i pomiary](../../../platform/engine/jev/kod/README.md)) odpowiada na sześć pytań o każdą pozostałą wiadomość: kategoria, czy wymaga działania, czy to oszustwo, czy to automatyczny alert konta albo kod, czy to reklama, czy daje pieniądze bez wysiłku (okazja). Okazja od 0,85 zmienia `szum` i `informacja` na `okazja`, także reklamę; nie rusza `do-zrobienia`, `wazne`, alertów i oszustw. Reklama dostaje `szum` bez względu na nadawcę, także od firmy, w której masz konto, poza nadawcami z listy `wazne` i wiadomościami uznanymi za oszustwo ([HOM-145](https://linear.app/pawel-linkshell-homelab/issue/HOM-145)). Pyta dwa razy z odwróconą kolejnością opcji. Claude nie bierze w tym udziału.

Pomijane: foldery spamu, kosza, wysłanych i szkiców. Wiadomości z Twoich własnych adresów (Gmail trzyma wysłane we „Wszystkich”) nie trafiają do raportu, ale Jev sprawdza je pod kątem oszustwa, bo nadawcę da się podrobić. Wiadomość, której nie da się odczytać, dostaje `bez-oceny` i nie blokuje następnych. Oceniana jest tylko nowa poczta (od dnia przed pierwszym uruchomieniem), nie cała historia.

#### Co wychodzi z domu

Do Jev (OpenRouter, konto z ZDR i wyłączonym treningiem) trafia nadawca, temat i pierwsze 1500 znaków treści, po filtrze sekretów. Załączniki nie są wysyłane. Limit: 1000 wiadomości dziennie (`ODSIEW_LIMIT_DZIENNY`). To bezpiecznik odsiewu na wypadek błędu albo zalewu poczty, a nie ograniczenie Jev; wiadomość ponad limit dostaje `bez-oceny` i jest oceniana następnego dnia. Nieudane zapytania nie zużywają limitu; próba na 9 wiadomościach kosztowała 0,0005 USD.

Przegląd reguł (niżej) wysyła raz w tygodniu do Claude (z subskrypcji, nie przez OpenRouter) domeny i tematy z próbki, bez treści.

Treść maila jest dla Jev tylko danymi. Odpowiedź to liczby i jedna z trzech stałych kategorii, więc polecenie wpisane w mailu niczego nie uruchomi; może najwyżej zmienić etykietę tej jednej wiadomości.

#### Raport

Codziennie po 07:00 (`ODSIEW_RAPORT_GODZINA`) usługa składa raport z poczty ocenionej od poprzedniego raportu: pełna lista dla `do zrobienia`, `ważne`, `podejrzane` i grup z drzewa reguł: ✉️ od ludzi, 💳 rachunki i płatności, 🏛️ urzędy i lekarze, ✈️ podróże, 💰 okazje (nadawca i temat; powtórzenia w jednym wierszu z licznikiem „×3”), po jednym wierszu z nadawcami dla `niepewne` i alertów kont, liczby pozostałych (informacje, paragony i zamówienia, szum, bez oceny). Powiadomienie na iPhonie to zwykły tekst, więc układ robią ikony i puste linie: każda grupa zaczyna się nagłówkiem z ikoną (🔴 do zrobienia, 🟠 ważne, ⚠️ podejrzane, ❔ niepewne, 🔔 alerty kont), a nadawcę od tematu oddziela „—”. Za długi raport jest skracany o całe wiersze od końca list; wiersz z liczbami zostaje zawsze. Raport ma pokazywać to, na czym trzeba się skupić, a nie każdy automatyczny alert. Na początku raportu są terminy z dokumentów ([HOM-163](https://linear.app/pawel-linkshell-homelab/issue/HOM-163)): ⏰ dokumenty po terminie i 📅 terminy na 30 dni; gdy coś jest po terminie, tytuł kończy się „dokumenty po terminie: N”. To [sekcja innego modułu](#sekcje-innych-modułów-w-raporcie). Raport zapisuje się w `/opt/poczta/stan/raport.txt` i idzie webhookiem do Home Assistanta, który robi z niego powiadomienie na iPhone'a. W stopce raportu jest liczba dokumentów z poczty, których dopasowanie w Firefly nie połączyło samo (🧾, [HOM-217](https://linear.app/pawel-linkshell-homelab/issue/HOM-217)); lista z odnośnikami jest w pełnym raporcie. Druga linia stopki z innego modułu to nocne uzgodnienie paragonów (🔁, [HOM-1233](https://linear.app/pawel-linkshell-homelab/issue/HOM-1233)). Bez webhooka raport jest tylko w pliku, a bez klucza Jev nie powstaje wcale. Nieudana wysyłka jest ponawiana co 10 minut i widać ją na kafelku.

Oferty pracy raport dzienny tylko liczy („Oferty pracy: N” w wierszu z liczbami); listę ze stawkami ma zestawienie tygodniowe.

Sekcja 🔁 **Subskrypcje** w raporcie dziennym pokazuje nowości z poczty, która przyszła od poprzedniego raportu: nieudaną płatność („Netflix — płatność nieudana”), zapowiedź zmiany ceny usługi, której nie anulowano, i płatność na inną kwotę niż poprzednia („Spotify — 26,99 zł zamiast 23,99 zł”). Skąd te dane, opisuje „Subskrypcje” niżej.

Wiadomości, których Jev nie ocenił po 5 próbach (np. błąd OpenRouter), raport wymienia z nadawcą i tematem w grupie 🚫 „Bez oceny po 5 próbach”, żeby nic nie zniknęło po cichu. Nagłówek ❔ niepewnych podaje dla porównania średnią z 7 dni przed raportem, np. „❔ Niepewne (4; zwykle 2/dzień)”: wyraźny wzrost to znak, że coś zmieniło się w poczcie albo w ocenach.

##### Sekcje innych modułów w raporcie

Terminy z dokumentów (⏰, 📅) oraz linie 🧾 i 🔁 przygotowują moduły, których one dotyczą. Każdy zapisuje mały plik JSON z gotowymi tekstami, a odsiew tylko go sprawdza, przycina i wstawia do raportu: nie wie, czego sekcja dotyczy, i nie dostaje żadnych tokenów. Które pliki i w jakiej kolejności, mówi `katalog.json`. Ten plik i montowania (`docker-compose.override.yml`) powstają z części `bindings` w [`wiring.yaml`](../../../domains/papers-and-money/wiring.yaml) i leżą w `.ai/domains/_spiecie/poczta/`; `app-deploy` wgrywa je obok `docker-compose.yml`. Nie edytuj ich ręcznie.

- Plik podaje sam, jak długo jest ważny (`max_age`). Starszy znika z raportu albo zostawia po sobie linię, którą sam niesie (np. „brak świeżego uzgodnienia”).
- Nie ma pliku: nie ma sekcji. Plik jest nieczytelny: nie ma sekcji, a w logu jest „sekcja raportu … nieczytelna”.
- Nowa sekcja to oferta (`provides`, rodzaj `report`) w module, który ją daje, i jeden wpis w `bindings`. Kod poczty się nie zmienia.

##### Zestawienie tygodniowe

Raz w tygodniu, w dzień próbki (poniedziałek, `ODSIEW_PROBKA_DZIEN`), po raporcie dziennym przychodzi drugie powiadomienie: „Poczta: zestawienie tygodnia DD.MM–DD.MM” ([HOM-170](https://linear.app/pawel-linkshell-homelab/issue/HOM-170)). Zbiera w skrócie to, czego raport dzienny nie wymienia, z poczty, która przyszła w ostatnich 7 dniach. Liczy się data przyjścia, a nie oceny, więc `ponow` nie przenosi poczty do innego tygodnia. Sekcje (pusta sekcja znika):

- 💼 **Oferty pracy**: najlepiej płatne pierwsze, każda ze stawką z treści (np. „$160k-$200k — Senior …”; do 8 wierszy, potem liczba pozostałych). Stawka służy tylko do kolejności: podany okres (rok, miesiąc, dzień, godzina) jest przeliczany z grubsza na roczną kwotę, a bez okresu decyduje wielkość kwoty. Dolary i euro są liczone po stałym kursie.
- 💰 **Okazje** z całego tygodnia.
- 🔁 **Subskrypcje**: działające i te z nieudaną płatnością, z kwotą, cyklem i datą ostatniej płatności, w nagłówku przybliżony koszt miesięczny (opis niżej, „Subskrypcje”).
- 📰 **Czytane newslettery**: nadawcy poczty masowej (z nagłówkami listy mailingowej, etykieta szum, informacja albo okazja), z których czytasz co najmniej 20% wiadomości z 90 dni (co najmniej 3 wiadomości), jeśli w tym tygodniu coś przysłali. Przeczytanie to flaga „przeczytana” z Twojej skrzynki (mbsync ją pobiera). Pomiar z 2026-11-13: żaden nadawca masowy nie jest czytany w połowie, pięciu z 269 w 20–46%, więc lista jest krótka. Znacznik masowej poczty baza ma od HOM-170, więc sekcja zapełnia się z czasem.
- 🧾 **Paragony**: liczba paragonów i suma kwot, potem nadawcy od największej kwoty, np. „Bolt ×12 — 120,50 zł”. Kwotę odsiew czyta z treści paragonu przy ocenie: kwota w złotych z groszami, najpierw ta po słowie typu „suma”, „razem”, „do zapłaty”, inaczej największa. Pomiar na 120 dniach: kwotę ma 138 z 208 paragonów (Bolt i Glovo zawsze, powiadomienia Allegro zwykle nie); nadawca bez kwoty jest bez sumy.
- 🆕 **Nowi nadawcy bez reguły**: domeny, które pierwszy raz pojawiły się w bazie w tym tygodniu i całą ich pocztę ocenił Jev (żadna lista ani reguła drzewa ich nie zna), z liczbą wiadomości i etykietami. To kandydaci do drzewa reguł. Baza sięga tylko do pierwszego przebiegu odsiewu, więc w pierwszym tygodniu po wdrożeniu nowy jest prawie każdy.
- ✈️ **City break**: najwyżej 3 propozycje wyjazdu na weekend dla dwóch osób (lot, dojazd na lotnisko, bagaż, transfer, nocleg), tańsze z drzwi do drzwi niż typowy koszt trasy; opis: [City break: silnik okazji](#city-break-silnik-okazji) ([HOM-172](https://linear.app/pawel-linkshell-homelab/issue/HOM-172)). Ceny lotów pobiera już HOM-282, ale sekcja pokazuje tylko propozycje z noclegiem, więc do czasu HOM-283 jej nie ma.

Na dole: liczba wiadomości z tygodnia i cztery najczęstsze etykiety. Odsiew zapisuje zestawienie w `/opt/poczta/stan/zestawienie.txt` i wysyła tym samym webhookiem co raport; nieudana wysyłka jest ponawiana co 10 minut, raz na tydzień ISO (meta `zestawienie_tydzien`). Podgląd bez wysyłania: `docker exec poczta-odsiew python /app/odsiew.py zestawienie`, wysłanie od razu: `... zestawienie --wyslij`.

##### Subskrypcje

Lista subskrypcji z poczty ([HOM-202](https://linear.app/pawel-linkshell-homelab/issue/HOM-202)). Odsiew zna około 30 usług (Netflix, Spotify, Apple, Google Play i Google One, YouTube Premium, Uber One, Bolt, Allegro Smart!, Amazon Prime, Disney+, Max, NordVPN, ChatGPT, Orange, Korbank i inne; lista `SUBSKRYPCJE` w `odsiew.py`). Usługę rozpoznaje po nadawcy, a rodzaj wiadomości tylko po temacie, bo reklama i paragon tej samej firmy mają podobną treść i oba mają nagłówki listy mailingowej:

| Zdarzenie | Przykładowe tematy |
|---|---|
| płatność | „Twoja faktura z firmy Apple”, „Potwierdzenie płatności Uber One”, „Faktura VAT nr …” |
| nieudana płatność | „Twoja płatność się nie powiodła”, „Nie możemy przetworzyć płatności”, „Problem z rozliczeniem” |
| zmiana ceny | „Zmiana ceny YouTube Premium”, „Niedługo wzrośnie cena subskrypcji…” |
| anulowanie | „Twoja subskrypcja została anulowana”, „Jesteś teraz w Spotify Free” |

Reklamy tych samych nadawców („Renew now and save”, „Zacznij od 0 zł za abonament”) nie pasują do żadnego wzorca. Kwotę odsiew czyta z treści tak jak w paragonach, tylko w złotych; kwota poniżej 2 zł to opłata albo obciążenie testowe, nie cena. Cykl wynika z mediany odstępów między płatnościami (tydzień, miesiąc, kwartał, pół roku, rok). Status:

- **aktywna**: ostatnia płatność mieści się w półtora cyklu (bez cyklu: 45 dni);
- **płatność nieudana**: ostatnie zdarzenie to nieudana płatność; tak bywa też bez paragonów (Netflix ich nie wysyła);
- **anulowana**: ostatnie zdarzenie to anulowanie;
- **bez płatności od dawna** albo **bez płatności** (np. tylko zapowiedzi zmiany ceny).

Apple, Google Play i Bolt rozliczają kilka produktów naraz, więc nowa kwota nie jest u nich zmianą ceny (pomiar: Apple cztery różne kwoty w jednym miesiącu). Pomiar na archiwum z 3 lat (2026-11-13): 233 zdarzenia z 16 usług.

Przy pierwszym uruchomieniu odsiew raz czyta 3 lata archiwum (meta `subskrypcje_skan`), potem dopisuje zdarzenia z nowej poczty przy ocenie (bez poczty z własnych adresów). Ta sama wiadomość w dwóch skrzynkach liczy się raz (po `Message-ID`). Lista jest w zestawieniu tygodniowym, w pełnym raporcie (zwinięta sekcja 🔁 na górze strony) i w konsoli: `docker exec poczta-odsiew python /app/odsiew.py subskrypcje`; `... subskrypcje --skanuj [DNI]` czyta archiwum jeszcze raz (domyślnie 3 lata). Nowa usługa to wiersz w `SUBSKRYPCJE` i przykład w teście `Subscriptions`.

##### Przegląd reguł

Raz w tygodniu, w dzień próbki, przed zestawieniem tygodniowym Claude przegląda drzewo reguł ([HOM-201](https://linear.app/pawel-linkshell-homelab/issue/HOM-201)). Dostaje dwie listy z ostatnich 7 dni:

- **szum z reguł**: wiadomości, którym szum dała lista właściciela albo drzewo (najnowsze najpierw, do 60, najwyżej 3 z jednej domeny); szuka wśród nich takich, które człowiek chciałby jednak zobaczyć (rachunek, problem z płatnością, umowa, zmiana ceny lub warunków, bezpieczeństwo, termin, wiadomość od człowieka);
- **nowych nadawców masowych**: domeny z sekcji 🆕 zestawienia (pierwszy raz w bazie, całą pocztę ocenił Jev), z co najmniej 2 wiadomościami w tygodniu, w co najmniej połowie z nagłówkami listy mailingowej, spoza drzewa (subdomena znanej domeny też się nie liczy), bez skrzynek prywatnych (gmail.com, wp.pl, o2.pl, outlook.com i podobne) i bez nadawców, których poczta to w połowie alerty kont albo podejrzane (te zostają przy Jev, tak jak wyjątki bezpieczeństwa drzewa); do 25 domen. Claude proponuje dla nich etykietę drzewa (szum, paragon, praca, rachunki, urzedy, podroze, wazne).

Model: Claude Sonnet przez Claude Code z subskrypcji Claude właściciela (`claude -p`, bez narzędzi, ustawień i serwerów MCP; próbka na wejściu standardowym; `ODSIEW_PRZEGLAD_MODEL`, domyślnie `sonnet`). Bez klucza API płatnego za użycie: decyzja właściciela z 2026-11-13 ([HOM-224](https://linear.app/pawel-linkshell-homelab/issue/HOM-224)). Jedno zapytanie na tydzień, rzędu kilku tysięcy tokenów. Wysyłane są domena nadawcy i temat (do 150 znaków, po filtrze sekretów), bez adresów, nazw nadawców i treści. Odpowiedź to tylko numery z wysłanych list i etykiety ze stałego zbioru; resztę odsiew odrzuca, więc polecenie wpisane w temacie maila niczego nie zmieni. Drzewa reguł przegląd nie zmienia: wynik idzie jako komentarz do stałego zadania [HOM-203](https://linear.app/pawel-linkshell-homelab/issue/HOM-203) i zawiera tylko domeny, etykiety i liczby, np.:

```
Szum, który wygląda na ważny:
- `sklep.pl`: 2 z 3 w próbce
Nowi nadawcy do drzewa:
- `nowy-sklep.pl` → [paragon] (3 maile w tygodniu; Jev: paragon 2, informacja 1)
```

Przykłady wiadomości znajdziesz w webmailu po domenie; zmiana drzewa idzie zwykłym PR. Wynik jest też w `/opt/poczta/stan/przeglad-regul.json` i w wierszu 🌳 zestawienia tygodniowego. Błąd Claude'a (brak tokenu, limit subskrypcji, przerwa), zła odpowiedź albo błąd Linear to nieudana próba, ponawiana w kolejnych przebiegach, najwyżej 3 razy w tygodniu; brak klucza Linear nie jest błędem (wynik zostaje w pliku). Podgląd bez wysyłania: `docker exec poczta-odsiew python /app/odsiew.py przeglad`, z komentarzem w Linear: `... przeglad --wyslij`. Konfiguracja: krok 10 w „Kroki właściciela”.

##### Pełny raport w webmailu

Powiadomienie mieści tylko najważniejsze grupy. Pełny raport ([HOM-152](https://linear.app/pawel-linkshell-homelab/issue/HOM-152)) jest stroną webmaila: [http://192.168.51.12:8110/?_task=raport](http://192.168.51.12:8110/?_task=raport) w domu, [https://poczta.tail5ef6d5.ts.net/?_task=raport](https://poczta.tail5ef6d5.ts.net/?_task=raport) poza domem. Stuknięcie w powiadomienie otwiera adres domowy, a przycisk „Poza domem (Tailscale)” w rozwiniętym powiadomieniu adres Tailscale.

- Strona wymaga logowania do webmaila; po zalogowaniu Roundcube wraca do raportu.
- Pokazuje wszystkie etykiety z tego samego okresu co powiadomienie: grupy wymagające uwagi są rozwinięte, informacje, paragony, szum i inne zwinięte (do 300 wiadomości na grupę).
- Oferty pracy są posortowane według stawki, a stawka stoi pogrubiona przed nadawcą.
- Temat wiadomości to link: webmail szuka jej w archiwum po nagłówku `Message-ID` i otwiera. Wiadomość bez tego nagłówka nie ma linku.
- Na górze, pod terminami, zwinięta lista 🔁 subskrypcji (opis wyżej).
- Na dole „Jakość ocen Jev”: niepewne dziennie z 14 dni, średnia, nowa próbka do oceny i historia ocen próbek (niżej, „Tryb próbny”).

Odsiew zapisuje dane strony w `/opt/poczta/stan/raport/pelny.json` przy każdym raporcie dziennym. Webmail ma zamontowany tylko ten katalog, tylko do odczytu, a obsługuje go wtyczka `roundcube-plugin/raport_poczty`.

Przykład:

```text
Poczta: 1 do zrobienia, 5 ważnych, 1 podejrzana (tryb próbny)

🔴 Do zrobienia (1)
• Autopay — Zmiany w regulaminie: zaakceptuj nowe warunki

🟠 Ważne (5)
• Google Play — Informacje o Twojej prośbie o zwrot środków
• Google One — Twoja subskrypcja została anulowana ×2
• …

⚠️ Podejrzane (1)
• Nieznany nadawca — Dopłać 1,99 zł do paczki

🔔 Alerty kont (40)
Google ×19, Zespół kont Microsoft ×8, Apple ×3 i 10 innych

Informacje: 10 · szum: 85
```

Raport na żądanie: `docker exec poczta-odsiew python /app/odsiew.py raport` (z `--wyslij` także na telefon).

Po zmianie pytań, progów lub drzewa reguł: `docker exec poczta-odsiew python /app/odsiew.py ponow 24` oddaje do ponownej oceny wiadomości ocenione przez Jev lub drzewo w ostatnich 24 godzinach (najwyżej 336). Nowe etykiety pojawią się po następnym przebiegu i trafią do najbliższego raportu.

##### Paragony i rachunki do finansów

Paragony i rachunki od znanych nadawców (Bolt, Uber, Enea) odsiew zapisuje też do Paperlessa (`consume/poczta`), a stos Firefly dopisuje odnośnik do transakcji ([HOM-171](https://linear.app/pawel-linkshell-homelab/issue/HOM-171)). Opis: [Finanse: paragony z poczty](../../firefly/kod/README.md#paragony-i-rachunki-z-poczty). Liczby według źródła: `docker exec poczta-odsiew python /app/odsiew.py dokumenty` (z `--skanuj` dodatkowo przegląda archiwum od 2025 i dopisuje brakujące dokumenty).

##### Dokumenty PDF z poczty do Paperlessa

Od [HOM-108](https://linear.app/pawel-linkshell-homelab/issue/HOM-108) odsiew zapisuje też inne dokumenty z maili do Paperlessa, bez osobnego hasła do Gmaila: czyta lokalne archiwum. Do `consume/poczta/zalaczniki` trafia PDF z maila **firmy**, gdy jego nazwa wygląda na dokument (faktura, polisa, wyciąg, zestawienie opłat, harmonogram, zaświadczenie, decyzja, uchwała, PIT, wezwanie, umowa, bilet), a nie na regulamin, OWU, kartę produktu, cennik, klauzulę czy reklamę. Od kilku nadawców bierze każdy PDF: zarządca mieszkania (Inma, Integrum), pacjent.gov.pl, faktury Orange, bilety Koleo i Intercity. Od **ludzi** (skrzynki Gmail, WP, Outlook…) bierze każdy PDF poza regulaminem, cennikiem czy reklamą (decyzja właściciela z 20.11.2026). Paperless nadaje tagi `poczta` i `zalaczniki`, a typ i obszar (np. `ubezpieczenia`) według swoich reguł.

- PDF-y w załączniku `.zip` też trafiają do Paperlessa ([HOM-557](https://linear.app/pawel-linkshell-homelab/issue/HOM-557)): odsiew rozpakowuje zip bez hasła i ocenia każdy PDF po jego nazwie. Pomija zip na hasło. PDF-y na hasło przepuszcza: Paperless zdejmuje hasło sam, jeśli jest na liście workflow „PDF: zdejmij hasło” (sekcja „PDF-y z hasłem” w [README Paperlessa](../../paperless/kod/README.md)). Tak trafiają umowy Ikano. Jednorazowy przegląd archiwum tylko pod kątem zipów: `... zalaczniki 2010-01-01 --zip` (próba), z `--zapisz` zapisuje.
- Pomijane: Twoje własne maile, szum z drzewa reguł i list, paragony znanych źródeł (te idą do `consume/poczta/paragon|rachunki`, wyżej).
- Ten sam PDF (np. faktura w dwóch skrzynkach albo w przypomnieniu) trafia raz: odsiew pamięta sumę kontrolną. Pomija też PDF-y, które już są w Paperlessie, według listy sum kontrolnych w `/opt/poczta/stan/zalaczniki-w-archiwum.txt`. Listę tworzy się przed importem historii:

  ```bash
  cd /opt/paperless && docker compose exec -T webserver python3 manage.py shell -c "from documents.models import Document; print('\n'.join(Document.global_objects.values_list('checksum', flat=True)))" > /opt/poczta/stan/zalaczniki-w-archiwum.txt
  ```

- Nowa poczta od pierwszego przebiegu po wdrożeniu. Historię archiwum odsiew dokłada porcjami, raz dziennie, od najstarszych maili, żeby nie zalać kolejki opisów Claude w Paperlessie (limit 30 dziennie). Oryginał maila zostaje w archiwum poczty i w webmailu.
- Liczby według nadawcy: `docker exec poczta-odsiew python /app/odsiew.py zalaczniki`. Próba na archiwum (nic nie zapisuje): `... zalaczniki 2025-01-01`; historia porcjami: `... zalaczniki 2010-01-01 --dziennie 30` (stan widać w `... zalaczniki`, `--dziennie 0` przerywa); wszystko naraz: `... zalaczniki 2010-01-01 --zapisz`.
- Wyłączenie: `ODSIEW_ZALACZNIKI=0` w `/opt/poczta/.env`, potem `docker compose up -d odsiew`.

#### Tryb próbny

Progi (działanie i oszustwo od 0,7, alert konta i reklama od 0,85) są wstępne. Próg reklamy pochodzi z pomiaru na 32 wiadomościach: reklamy dostały 0,95–0,99, zwroty, anulowane subskrypcje, regulaminy i alerty 0,02–0,20. Próg alertu pochodzi z pomiaru na 49 wiadomościach z pierwszego raportu: alerty i kody dostały 0,94–0,99, faktury, zwroty i wiadomości od ludzi 0,06–0,45. Próg okazji (0,85) pochodzi z pomiaru na 90 wiadomościach z archiwum: wygasające punkty dostały 0,96, zwrot 0,90, fałszywe trafienia 0,53–0,72, a polecenia znajomych, pożyczki, kredyty i rabaty do 0,13. Jev był mierzony na zadaniach homelabu, nie na poczcie, dlatego raport ma dopisek „tryb próbny”. Po kilku dniach poczty:

1. `docker exec poczta-odsiew python /app/odsiew.py probka 100` zapisuje `/opt/poczta/stan/probka.csv` (losowe 100 wiadomości z 14 dni). Co poniedziałek odsiew robi to sam: raport dzienny zapisuje `probka-RRRR-MM-DD.csv` (50 wiadomości, `ODSIEW_PROBKA_N`; dzień tygodnia `ODSIEW_PROBKA_DZIEN`, 0 = poniedziałek) i kończy się wierszem „📝 Próbka do oceny: …”.
2. Otwórz plik w arkuszu. Kolumny `akcja`, `oszustwo`, `automat` i `reklama` to wyniki Jev od 0 do 1, pomocne przy ustawianiu progów. W kolumnie `poprawna` zostaw puste pole, gdy etykieta jest dobra, wpisz właściwą etykietę, gdy jest zła, albo `?`, gdy nie wiesz.
3. `docker exec poczta-odsiew python /app/odsiew.py ocena` (albo `ocena probka-2026-11-16.csv`) pokaże trafność i najczęstsze pomyłki. Na tej podstawie agent poprawi pytania i progi.

Każda ocena trafia do `/opt/poczta/stan/oceny.json` (ostatnie 52, jedna pozycja na plik i tryb), a `ocena` wypisuje historię pod wynikiem. Historia jest też na stronie pełnego raportu. Po zmianie pytań, progów lub drzewa i `ponow`: `ocena --teraz PLIK` porównuje Twoje odpowiedzi z tego samego pliku z obecnymi etykietami w bazie, więc widać trafność przed zmianą i po niej na tych samych wiadomościach. Wiadomości jeszcze nieocenione na nowo są pomijane.

### Wdrożenie

Kroki agenta (przez `ssh docker`, konto `claude`, uid 1000 w CT 101):

```bash
mkdir -p /mnt/crucial/poczta /opt/poczta/sekrety/odsiew /opt/poczta/stan && chmod 700 /opt/poczta/sekrety /opt/poczta/sekrety/odsiew
# z repo (.ai/modules/poczta/kod) do /opt/poczta: wszystkie pliki z manifest.json (także z podkatalogów) oraz .env.example
cd /opt/poczta && docker compose build --pull && docker compose up -d
```

Po zmianie `Dockerfile` (np. nowa wersja Claude Code, HOM-224) uruchom `python3 .ai/platform/services/smoke/kod/wdroz.py poczta`, nie samo `app-deploy`, które pomija zrzut bazy webmaila. Obraz buduje się sam (`"build": ["poczta"]` w manifeście, [HOM-1349](https://linear.app/pawel-linkshell-homelab/issue/HOM-1349)), a `up -d` odtwarza kontenery `poczta` i `odsiew`, które go używają.

Katalog `/opt/poczta` i skrypt konfiguracji zakłada root: `/opt` w CT 101 należy do roota. Skrypt uruchamia właściciel jako root, więc leży w katalogu roota (`/usr/local/sbin/poczta-konfiguruj`), a nie w `/opt/poczta`, gdzie agent (uid 1000) mógłby go podmienić. Agent robi to z hosta `pve` (przełącznik `claude-gate`):

```bash
pct exec 101 -- install -d -o 1000 -g 1000 -m 755 /opt/poczta
pct push 101 konfiguruj.sh /usr/local/sbin/poczta-konfiguruj --perms 0755 --user 0 --group 0
```

Bez przełącznika robi to właściciel tymi samymi poleceniami.

Odsiew (HOM-135): do `/opt/poczta` dochodzą `odsiew.py` oraz `jev.py`. Oba pliki instaluje `python3 .ai/platform/services/smoke/kod/wdroz.py poczta` i restartuje usługę `odsiew`: `odsiew.py` z [`manifest.json`](manifest.json), `jev.py` z plików spięcia `.ai/domains/_spiecie/poczta/`. Źródłem jest [`.ai/platform/engine/jev/kod/jev.py`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/engine/jev/kod/jev.py), a plik spięcia tworzy [`render.py`](render.py). Po zmianie źródła uruchom `python3 .ai/platform/engine/okf/kod/module_contracts.py --write`; `run_checks.py` nie przepuści starej kopii. `claude_koszty.py` (dziennik kosztów Claude, HOM-630) to bajtowa kopia wspólnego pliku, montowana w usługach `odsiew` i `sprzatanie`; zgodność kopii pilnuje `COPIES` w `.ai/platform/engine/checks/kod/check_manifests.py` (HOM-2121). Plik `jev.py` i katalog `sekrety/odsiew` muszą istnieć przed `docker compose up -d`, inaczej Docker utworzy je sam jako katalogi roota.

Katalog `/opt/pub/poczta` musi istnieć przed wdrożeniem, inaczej kontener `poczta` nie wystartuje ([DEPLOY.md](../deploy/DEPLOY.md)). Nocny backup: `pve-op deploy nightly-backup`.

Webmail (HOM-136): do `/opt/poczta` dochodzą `dovecot.conf`, `roundcube.php`, `nginx.conf`, `roundcube-plugin/` i `ts-config/` (są w [`manifest.json`](manifest.json), więc instaluje je `python3 .ai/platform/services/smoke/kod/wdroz.py poczta`; samo `app-deploy` pomija zrzut bazy webmaila) oraz `webmail-haslo` (prawa `755`, kopiowany ręcznie, bo pyta o hasło). Katalogi utwórz jako `claude` (uid 1000) przed pierwszym `up` i przed `app-deploy`, które samo robi `docker compose up -d`: inaczej Docker założy `/mnt/crucial/poczta-indeks` jako root i Dovecot nie zapisze indeksów.

```bash
mkdir -p /mnt/crucial/poczta-indeks /opt/poczta/webmail/sekrety && chmod 700 /opt/poczta/webmail/sekrety
cd /opt/poczta && docker compose pull dovecot webmail webmail-www webmail-tailscale && docker compose up -d
```

Pełny raport (HOM-152): webmail montuje `stan/raport` tylko do odczytu. Katalog utwórz jako `claude` przed `app-deploy` (`mkdir -p /opt/poczta/stan/raport`), inaczej Docker założy go jako root i odsiew nie zapisze `pelny.json`. Wtyczkę `roundcube-plugin/raport_poczty/` instaluje `app-deploy` i restartuje `webmail`.

Paragony do Paperlessa (HOM-171): odsiew montuje `/mnt/crucial/dokumenty/consume/poczta` do zapisu. Oba katalogi utwórz jako `claude` przed `app-deploy`: `mkdir -p /mnt/crucial/dokumenty/consume/poczta /opt/poczta/stan/dokumenty`. Bez katalogu w `consume` odsiew pomija dokumenty i nic nie oznacza jako zrobione. Po starcie odsiew raz przegląda archiwum od 1.01.2025.

Bez pliku z hasłem (krok właściciela 8) Dovecot odrzuca każde logowanie; strona logowania działa. Po pierwszej prawdziwej synchronizacji sprawdź w webmailu folder z polską nazwą (np. `WP/Wysłane`). Jeśli nazwa wygląda jak `Wys&AUI-ane`, mbsync zapisuje nazwy folderów w kodowaniu IMAP (modified UTF-7): wtedy ustaw `mailbox_list_utf8 = no` w `dovecot.conf` i zrób `docker restart poczta-dovecot`.

Bez sekretów konta pokazują na kafelku „czeka na konfigurację”. To normalne do czasu kroków właściciela.

### Kroki właściciela

#### Najprościej: skrypt `poczta-konfiguruj`

Najpierw przygotuj w przeglądarce: włączony IMAP w WP, hasło aplikacji Gmail i identyfikator aplikacji Microsoft (punkty 2–4 poniżej, tylko część „w przeglądarce”). Potem:

1. Otwórz panel Proxmoxa <https://pve.home:8006>, po lewej kliknij węzeł `pve`, potem „Shell”.
2. Wpisz `pct enter 101`, a potem `/usr/local/sbin/poczta-konfiguruj`.
3. Skrypt pyta po kolei: adresy kont (Gmail 2 i Gmail 3 są opcjonalne, Enter = nieużywane), hasło WP, hasła aplikacji Gmail (o Gmail 2 i 3 tylko wtedy, gdy mają adres), identyfikator aplikacji Microsoft. Hasła wpisujesz (albo wklejasz prawym przyciskiem) bez podglądu. Enter zostawia poprzednią wartość, więc skrypt można uruchamiać wiele razy, np. najpierw tylko dla WP i Gmaila.
4. Na pytanie „Zalogować konto outlook teraz?” odpowiedz `t`: pojawi się adres i kod do wpisania na telefonie (opis w punkcie 4). Potem to samo dla Hotmaila.
5. Na końcu skrypt pokaże stan każdego konta. Wyjście z CT 101: `exit`.

Skrypt należy do roota; po starcie przechodzi na konto `claude` (uid 1000), więc nie działa na plikach z uprawnieniami roota ([`.ai/modules/poczta/kod/konfiguruj.sh`](konfiguruj.sh)). Poniżej te same kroki ręcznie.

#### Ręcznie

Polecenia wpisujesz w konsoli CT 101 jako root (`pct enter 101` na `pve` albo konsola CT 101 w panelu PVE). Hasło wpisujesz po `read -rs`: nie widać go na ekranie ani w historii poleceń. Nie wklejaj haseł do czatu.

#### 1. Loginy

```bash
cp /opt/poczta/.env.example /opt/poczta/.env && chmod 600 /opt/poczta/.env && chown 1000:1000 /opt/poczta/.env
nano /opt/poczta/.env
```

Wpisz adresy e-mail kont (`POCZTA_WP_LOGIN` itd.; `POCZTA_GMAIL2_LOGIN` i `POCZTA_GMAIL3_LOGIN` puste = nieużywane). `POCZTA_MS_CLIENT_ID` uzupełnisz w kroku 4. Kontener czyta `.env` tylko przy tworzeniu, więc po każdej zmianie tego pliku:

```bash
cd /opt/poczta && docker compose up -d --force-recreate
```

#### 2. WP

1. W przeglądarce: zaloguj się do poczty WP, wejdź w Opcje → zakładka „IMAP/POP” i włącz dostęp przez IMAP.
2. W CT 101:

```bash
read -rs -p 'Hasło WP: ' H && printf '%s' "$H" > /opt/poczta/sekrety/wp.haslo; unset H; echo
chmod 600 /opt/poczta/sekrety/wp.haslo && chown 1000:1000 /opt/poczta/sekrety/wp.haslo
```

#### 3. Gmail (hasło aplikacji)

1. Konto Google musi mieć włączoną weryfikację dwuetapową.
2. Otwórz <https://myaccount.google.com/apppasswords>, utwórz hasło aplikacji o nazwie `homelab-poczta`. Google pokaże 16 znaków.
3. W CT 101 wpisz je bez spacji:

```bash
read -rs -p 'Hasło aplikacji Gmail: ' H && printf '%s' "${H// /}" > /opt/poczta/sekrety/gmail.haslo; unset H; echo
chmod 600 /opt/poczta/sekrety/gmail.haslo && chown 1000:1000 /opt/poczta/sekrety/gmail.haslo
```

Hasło aplikacji działa tylko do poczty i można je w każdej chwili odwołać na tej samej stronie.

**Dodatkowe konta Gmail** ([HOM-139](https://linear.app/pawel-linkshell-homelab/issue/HOM-139)): archiwum obsługuje jeszcze dwa konta, `gmail2` i `gmail3`, ustawione tak samo jak Gmail. Na każdym koncie utwórz osobne hasło aplikacji (punkty 1–2), potem uruchom `/usr/local/sbin/poczta-konfiguruj` i podaj adres oraz hasło. Konto bez adresu ma na kafelku „nieużywane” i nie zmienia stanu na żółty. Poczta trafia do `/mnt/crucial/poczta/gmail2` i `gmail3`.

#### 4. Outlook i Hotmail (OAuth2)

Microsoft nie wpuszcza już do IMAP kont osobistych na hasło. Potrzebna jest własna rejestracja aplikacji (raz, wspólna dla obu kont) i jednorazowa zgoda na każdym koncie.

**Rejestracja aplikacji** (bez sekretu klienta: to aplikacja publiczna):

1. Otwórz <https://portal.azure.com> i zaloguj się kontem Microsoft (portal wymaga weryfikacji dwuetapowej, np. Microsoft Authenticator). Pierwsze wejście tworzy własny katalog „Default Directory”: widać go pod adresem w prawym górnym rogu. Subskrypcja ani karta nie są potrzebne, więc nie uruchamiaj wersji próbnej Azure.
    - Nie zaczynaj od <https://entra.microsoft.com>: dla konta osobistego bez katalogu pokazuje w pętli okno „Wymagana interakcja” (`AADSTS16000`), a lista rejestracji ostrzega „poza katalogiem” i blokuje nową rejestrację (sprawdzone 2026-11-11).
    - Rejestracje aplikacji: <https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade>.
2. Aplikacje → Rejestracje aplikacji → Nowa rejestracja:
    - Nazwa: `homelab-poczta`.
    - Obsługiwane typy kont: „Dowolne dzierżawy usługi Tożsamość Entra i osobiste konta Microsoft” (wcześniej: „Konta w dowolnym katalogu organizacyjnym i osobiste konta Microsoft”).
    - Identyfikator URI przekierowania: zostaw pusty.
3. W nowej aplikacji: Zarządzaj → Authentication (Preview) → zakładka Settings → „Allow public client flows” → Enabled → Save. Gdy przełącznika nie ma: Manifest → `"allowPublicClient": true` → Zapisz.
4. Skopiuj „Identyfikator aplikacji (klienta)” do `POCZTA_MS_CLIENT_ID` w `/opt/poczta/.env`. To nie jest sekret. Potem w CT 101: `cd /opt/poczta && docker compose up -d --force-recreate`.

Gdy portal nie pozwala utworzyć rejestracji, napisz o tym w [HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123): agent przygotuje inne wyjście.

**Zgoda na każdym koncie** (logowanie kodem z urządzenia):

```bash
cd /opt/poczta && docker compose run --rm poczta login outlook
```

Polecenie pokaże adres (`https://microsoft.com/devicelogin`) i kod. Otwórz adres na telefonie albo komputerze, wpisz kod, zaloguj się na konto **Outlook** i zgódź się na dostęp do poczty. Na ekranie zgody sprawdź adres u góry: gdy przeglądarka jest zalogowana na inne konto Microsoft, zgoda trafi do niego. W adresach Hotmail i Outlook kropka ma znaczenie (inaczej niż w Gmailu), więc `POCZTA_HOTMAIL_LOGIN` musi być dokładnie taki jak login konta. Polecenie samo zapisze token do `/opt/poczta/sekrety/outlook.oauth.json` i się zakończy. Potem to samo dla Hotmaila (`login hotmail`); zaloguj się w oknie prywatnym, żeby nie trafić na konto Outlook.

Token odświeża się sam przy każdej synchronizacji. Gdy kafelek pokaże błąd konta, a `poczta-konfiguruj` lub `docker logs poczta` pokaże `invalid_grant` (np. po zmianie hasła konta albo odwołaniu zgody), powtórz `login` dla tego konta.

#### 5. Sprawdzenie

Hasła z kroków 2 i 3 kontener podchwyci sam przy następnym przebiegu. Po kilku błędach z rzędu (np. złe hasło) przerwa rośnie do 6 h; po poprawieniu hasła lub tokenu zrestartuj kontener, żeby spróbował od razu: `docker restart poczta`.

W ciągu 5 minut kafelek „Stan modułów” (część „Poczta”) pokaże przy każdym koncie „pierwsza synchronizacja” albo „OK” z liczbą wiadomości. Szczegóły: `docker compose -f /opt/poczta/docker-compose.yml run --rm poczta status` albo `docker logs poczta`.

#### 6. Klucz Jev dla odsiewu

1. W panelu OpenRouter utwórz osobny klucz `jev-ct101-poczta` z limitem 2 USD, bez odnawiania (tak jak klucze z [opisu Jev](../../../platform/engine/jev/kod/README.md)).
2. W CT 101:

```bash
read -rs -p 'Klucz OpenRouter (Jev): ' H && printf '%s' "$H" > /opt/poczta/sekrety/odsiew/openrouter-jev; unset H; echo
chmod 600 /opt/poczta/sekrety/odsiew/openrouter-jev && chown 1000:1000 /opt/poczta/sekrety/odsiew/openrouter-jev
```

W ciągu 10 minut wiersz „Odsiew” na kafelku „Stan modułów” zmieni się z „czeka na klucz Jev” na „OK”.

#### 7. Powiadomienie na iPhone'a (Home Assistant)

1. Ustal nazwę akcji powiadomień swojego telefonu. W Home Assistancie otwórz Narzędzia deweloperskie → zakładka „Akcje”, kliknij pole „Akcja” i wpisz `notify.mobile_app`. Lista podpowie pełną nazwę, np. `notify.mobile_app_iphone_jan`. Skopiuj ją.
2. Ustawienia → Automatyzacje i sceny → Utwórz automatyzację → Utwórz nową automatyzację → menu ⋮ w prawym górnym rogu → „Edytuj w YAML”. Wklej poniższy kod. Podmień `notify.mobile_app_iphone` na nazwę z punktu 1, a w `webhook_id` wpisz własny długi losowy ciąg, np. wynik `openssl rand -hex 24`. Zapisz.

    ```yaml
    alias: Poczta - raport dzienny
    triggers:
      - trigger: webhook
        webhook_id: TU_WPISZ_LOSOWY_CIAG
        allowed_methods: [POST]
        local_only: true
    actions:
      - action: notify.mobile_app_iphone
        data:
          title: "{{ trigger.json.title }}"
          message: "{{ trigger.json.message }}"
      - action: persistent_notification.create
        data:
          notification_id: poczta_raport
          title: "{{ trigger.json.title }}"
          message: "{{ trigger.json.message | replace('\n', '  \n') }}"
    mode: queued
    ```

    Druga akcja zapisuje ten sam raport w panelu „Powiadomienia” Home Assistanta (dzwonek w menu bocznym). Tam zostaje pełna treść po zamknięciu powiadomienia na telefonie; nowy raport zastępuje poprzedni.

3. W CT 101 zapisz adres webhooka (ten sam losowy ciąg na końcu):

```bash
read -rs -p 'Losowy ciąg webhooka: ' H && printf 'http://192.168.51.11/api/webhook/%s' "$H" > /opt/poczta/sekrety/odsiew/ha.webhook; unset H; echo
chmod 600 /opt/poczta/sekrety/odsiew/ha.webhook && chown 1000:1000 /opt/poczta/sekrety/odsiew/ha.webhook
```

4. Próba: `docker exec poczta-odsiew python /app/odsiew.py raport --wyslij`. Powiadomienie powinno przyjść od razu.

Raport zawiera też pola `url` (pełny raport w domu) i `url_tailscale` (poza domem). Dodaj je do pierwszej akcji, żeby stuknięcie otwierało pełny raport ([HOM-152](https://linear.app/pawel-linkshell-homelab/issue/HOM-152)); jeśli automatyzacja już istnieje, dopisz tylko te linie:

```yaml
  - action: notify.mobile_app_iphone
    data:
      title: "{{ trigger.json.title }}"
      message: "{{ trigger.json.message }}"
      data:
        url: "{{ trigger.json.url }}"
        actions:
          - action: URI
            title: "Poza domem (Tailscale)"
            uri: "{{ trigger.json.url_tailscale }}"
```

Webhook przyjmuje tylko żądania z sieci lokalnej i potrafi tylko wysłać i zapisać powiadomienie; usługa nie dostaje tokenu do Home Assistanta.

#### 8. Hasło do webmaila

```bash
/opt/poczta/webmail-haslo
```

Skrypt pyta dwa razy o hasło (co najmniej 12 znaków, najlepiej z menedżera haseł) i zapisuje tylko jego skrót. Login: `poczta` (inny: `/opt/poczta/webmail-haslo <login>`). To samo polecenie zmienia hasło; restart nie jest potrzebny. Potem zaloguj się na [http://192.168.51.12:8110](http://192.168.51.12:8110).

#### 9. Webmail poza domem (Tailscale)

```bash
docker logs poczta-tailscale 2>&1 | grep -o 'https://login.tailscale.com/[^ ]*' | tail -1
```

Otwórz adres i zatwierdź węzeł `poczta`. W panelu Tailscale wyłącz dla niego wygasanie klucza (Machines → `poczta` → Disable key expiry). Potem działa [https://poczta.tail5ef6d5.ts.net](https://poczta.tail5ef6d5.ts.net).

#### 10. Przegląd reguł: Claude i Linear

Przegląd reguł działa bez tego kroku, ale bez Claude kończy się nieudaną próbą, a bez klucza Linear zostaje tylko w pliku.

1. **Token subskrypcji Claude.** Na komputerze z przeglądarką uruchom `claude setup-token` i zaloguj się kontem z subskrypcją. Token wpisz w sejfie jako Hasło wpisu „Token Claude — odsiew” (kolekcja `Agenci`). Plik w CT 101 zapisuje zadanie `tokeny-claude` w CT 103 do 30 min (HOM-1964).
2. **Klucz Linear.** W Linear: Settings → Security & access → Personal API keys → nowy klucz `odsiew-przeglad`, uprawnienia tylko Read i Create comments, dostęp tylko do zespołu HOM. W CT 101:

```bash
read -rs -p 'Klucz Linear (przegląd reguł): ' H && printf '%s' "$H" > /opt/poczta/sekrety/odsiew/linear; unset H; echo
chmod 600 /opt/poczta/sekrety/odsiew/linear && chown 1000:1000 /opt/poczta/sekrety/odsiew/linear
```

Sprawdzenie: `docker exec poczta-odsiew python /app/odsiew.py przeglad --wyslij` dodaje komentarz w [HOM-203](https://linear.app/pawel-linkshell-homelab/issue/HOM-203) i kończy się kodem 0.

### Sprzątanie skrzynek źródłowych

Zadanie [HOM-173](https://linear.app/pawel-linkshell-homelab/issue/HOM-173). Reklamy i martwe źródła trafiają do Kosza w skrzynkach u dostawców (Gmail, WP i pozostałe). W archiwum zostają. Właściciel zatwierdził listę 15.11.2026, a resztę domen (91 w A, 52 w B, bez kategorii wrażliwych) 16.11.2026 w [HOM-287](https://linear.app/pawel-linkshell-homelab/issue/HOM-287).

| Pole | Wartość |
|---|---|
| Skrypt | [`.ai/modules/poczta/kod/sprzatanie.py`](sprzatanie.py), usługa `sprzatanie` w `docker-compose.yml` (profil `reczne`: `up -d` jej nie uruchamia) |
| Co robi w skrzynce | tylko przenosi wiadomość do Kosza przez IMAP (`MOVE`; bez niego `COPY` + `UID EXPUNGE` tylko tych wiadomości). Nigdy nie usuwa trwale, nie opróżnia Kosza, nie zmienia flag. Folder zamyka `UNSELECT` zamiast `CLOSE`, bo `CLOSE` usunąłby też wiadomości oznaczone do usunięcia przez inny program. Gdy `UID EXPUNGE` się nie uda, zdejmuje znacznik „usunięta” |
| Archiwum | tylko do odczytu; mbsync nie przenosi skasowań ze źródła (bez `PullGone`, `Expunge None`, `Remove None`), więc wiadomość zostaje w `/mnt/crucial/poczta` i w kopii nocnej `host/mail-auto` |
| Plan i dziennik | `/opt/poczta/stan/sprzatanie/plan.json` i `dziennik.jsonl` (tylko w CT 101: Message-ID i domeny nadawców, bez treści) |
| Moduły w kontenerze | `sprzatanie` importuje `odsiew.py`, więc montuje te same moduły co `odsiew` (`wyjazdy.py`, `loty.py`, `dojazdy.json`, `kierunki.json`); bez nich `przenies` kończy się `ModuleNotFoundError` (HOM-173) |

#### Co trafia do Kosza

Tylko domeny nadawców wymienione z nazwy w zatwierdzonej liście (`ZATWIERDZONE_A` i `ZATWIERDZONE_B` w skrypcie). Nowa domena wymaga nowej zgody właściciela w Linear i zmiany listy w PR.

- **Lista A, szum:** 106 domen (15 z HOM-173 i 91 z HOM-287). Drzewo reguł nadal daje wiadomości etykietę `szum`.
- **Lista B, martwe źródła:** 77 domen (25 z HOM-173, w tym dwie binance, i 52 z HOM-287). Spoza drzewa, więc `pilot.wp.pl` (dziś w drzewie) jest pomijane. Wiadomość masowa (nagłówki listy) i nigdy nieprzeczytana.

Zawsze zostają w skrzynce:

- wiadomości z tematem o koncie: hasło, logowanie, rejestracja, aktywacja, potwierdzenie, kod, bezpieczeństwo, dostęp;
- wszystko z grup drzewa (ludzie, rachunki, urzędy, podróże, paragony, praca) i od własnych adresów;
- zawartość Kosza, Spamu, Wysłanych i Szkiców;
- wiadomości bez Message-ID i nowsze niż zgoda właściciela (15.11.2026).

#### Jak skrypt znajduje wiadomość

1. Nazwa pliku w Maildir ma numer UID mbsynca, a `.mbsyncstate` folderu zamienia go na UID serwera.
2. `UIDVALIDITY` folderu na serwerze musi być ten sam, który zapisał mbsync.
3. Message-ID pobrany z serwera (`BODY.PEEK`, bez oznaczania jako przeczytane) musi być taki jak w archiwum.

Co się nie zgadza, zostaje w skrzynce i trafia do licznika.

#### Uruchomienie (CT 101, `ssh docker`)

Raz przed pierwszym uruchomieniem: `mkdir -p /opt/poczta/stan/sprzatanie`.

```bash
cd /opt/poczta
docker compose run --rm sprzatanie plan                                   # liczby wg listy, konta i domeny
docker compose run --rm sprzatanie przenies gmail --domena wish.com --limit 20         # na sucho
docker compose run --rm sprzatanie przenies gmail --domena wish.com --limit 20 --tak   # naprawdę
docker compose run --rm sprzatanie sprawdz gmail                          # archiwum, Kosz, folder źródłowy
```

Połączenia IMAP mają limit czasu 120 s (HOM-173): wcześniej `sprawdz` na dużym koncie (Gmail, ok. 5 400 wiadomości) potrafił zawisnąć bez komunikatu: wykonywał zapytanie `SELECT` osobno dla każdej wiadomości (godziny). Teraz każdy folder jest wybierany raz, a nagłówki pobierane są hurtem (jedno `FETCH` na paczkę wiadomości zamiast jednego wyszukiwania na wiadomość, ok. 1 s na Gmailu). Przy dużych kontach uruchamiaj `sprawdz` z `timeout 900`, np. `timeout 900 docker compose run --rm sprzatanie sprawdz gmail`.

`przenies` bez `--tak` łączy się, dopasowuje i niczego nie przenosi. Już przeniesionych wiadomości (dziennik) nie wybiera ponownie. `sprawdz` kończy się kodem 1, gdy wiadomości brakuje w archiwum albo w Koszu albo nadal jest w folderze źródłowym.

Kolejność: pierwsza partia 20 wiadomości z `wish.com` na jednym koncie Gmail, potem `sprawdz` po kolejnym przebiegu mbsync (5 min) i po nocnej kopii, dopiero potem reszta, konto po koncie.

#### Co widać potem

- Gmail: wiadomość znika z „Wszystkich”, jest w Koszu. Gmail sam opróżnia Kosz po 30 dniach. Kosza Gmaila archiwum nie pobiera.
- WP, Outlook, Hotmail: archiwum pobiera wszystkie foldery, więc przeniesiona wiadomość pojawi się w archiwum drugi raz, w folderze Kosza. Odsiew pomija Kosz.
- Przywrócenie: w skrzynce u dostawcy przenieś wiadomość z Kosza z powrotem. Po opróżnieniu Kosza wiadomość jest już tylko w archiwum (webmail).

### Kafelek

Stan poczty jest na wspólnym kafelku „Stan modułów” ([HOM-1995](https://linear.app/pawel-linkshell-homelab/issue/HOM-1995)). Kontener `poczta` co minutę zapisuje `/opt/pub/poczta/summary.json`, a `metryki-stan` go ocenia:

| Znak | Znaczenie |
|---|---|
| ✅ | wszystkie używane konta zsynchronizowane w ostatniej godzinie |
| ⚠️ | najstarsza udana synchronizacja ma ponad godzinę albo brak pliku stanu któregoś konta |
| ❌ | błąd synchronizacji (kafelek podaje nazwy kont), brak pliku albo dane starsze niż 3 godziny, np. gdy kontener nie działa |

Przy błędzie kafelek pokazuje tylko linię błędu; stan pozostałych kont jest wtedy w samym pliku. Komunikat mbsync lub Microsoftu nie trafia na kafelek, bo może zawierać adres: pokazuje go `docker compose -f /opt/poczta/docker-compose.yml run --rm poczta status` albo `docker logs poczta`.

Wiersz „Odsiew”: „OK” z czasem ostatniego przebiegu, „czeka na klucz Jev”, „nie wdrożony”, ⚠️ limit dzienny Jev, ❌ błąd oceny albo „nie działa” (brak znaku życia od 30 min; w trakcie długiego przebiegu usługa odświeża stan co minutę). Stan odsiewu nie zmienia znaku całego modułu. Wiersze „Dziś” to liczby etykiet z dzisiaj, „Raport” to stan wysyłki raportu dziennego.

### Jak dodać konto

Tylko prywatne skrzynki; służbowych nie dodajemy (HOM-122). W jednym PR:

1. Blok `IMAPAccount`, `IMAPStore`, `MaildirStore`, `Channel` w [`mbsyncrc`](mbsyncrc), z tymi samymi ustawieniami `Sync`/`Create`/`Remove`/`Expunge` co pozostałe.
2. Konto w `ACCOUNTS` w [`poczta.py`](poczta.py) (`haslo` albo `oauth`; dla innego dostawcy OAuth2 niż Microsoft trzeba rozszerzyć `token`/`login`).
3. Login w `.env.example`, nazwa w `TITLES` w [`poczta.py`](poczta.py) (wiersz na kafelku; podsumowanie mieści 12 wierszy, zajętych jest 10).
4. Blok `namespace` w [`dovecot.conf`](dovecot.conf) (skopiuj blok innego konta, zmień nazwę, `prefix` i ścieżki), żeby konto było widać w webmailu.
5. Ten rozdział; potem hasło lub `login` według kroków właściciela.

### Backup i aktualizacje

- Backup: `/mnt/crucial/poczta` jest w nocnym skrypcie [`immich-pbs-backup`](https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/services/nightly-backup/kod/immich-pbs-backup), po dokumentach, przed mediami: grupa `host/mail-auto` na PBS (`wd12`). Pusty folder jest pomijany. Sekrety, `.env`, pliki stanu i baza etykiet odsiewu (`stan/odsiew.db`) w `/opt/poczta` są w nocnym `vzdump` CT 101. Tam też webmail: skrót hasła (`webmail/sekrety`), baza Roundcube z ustawieniami (`webmail/db`), pliki Roundcube (`webmail/www`) i stan węzła Tailscale (`webmail/ts-state`).
- Indeksy Dovecota (`/mnt/crucial/poczta-indeks`) celowo nie są w backupie: to pochodna archiwum, a po utracie Dovecot buduje je od nowa przy otwieraniu folderów i wyszukiwaniu. Numery UID się wtedy zmienią, co najwyżej trzeba przeładować stronę webmaila.
- Aktualizacje: Renovate otwiera PR dla obrazu bazowego w `Dockerfile` (tylko Python 3.13.x). WUD pomija obraz lokalny (`wud.watch=false`). isync i moduły SASL z Debiana odświeżają się przy każdym przebudowaniu. Pakietów pip nie ma; jedyny pakiet npm to Claude Code (`@anthropic-ai/claude-code`, HOM-224), przypięty w `ARG CLAUDE_CODE_VERSION` w `Dockerfile`, a jego wersję podnosi Renovate (reguła regex w `renovate.json`). Odsiew używa tego samego obrazu, a jego skrypty tylko biblioteki standardowej Pythona. Webmail: obrazy `dovecot/dovecot`, `roundcube/roundcubemail` (`-fpm-alpine`), `nginx` (`-alpine`) i `tailscale/tailscale` są przypięte do wersji i skrótu; aktualizuje je Renovate, WUD też je obserwuje. Nowa wersja Roundcube sama aktualizuje pliki w `webmail/www` i bazę przy starcie kontenera. Wtyczka `wszystkie_foldery` jest w repo. Wdrożenie: [Aktualizacje, „Faza 4”](../../../platform/services/smoke/kod/README.md#faza-4-renovate-i-wdrażanie-obrazów), dla tego stosu `docker compose pull && docker compose build --pull && docker compose up -d` (`pull` dla obrazów webmaila, `build` dla obrazu lokalnego). System CT 101: `unattended-upgrades`.
