# Firefly III

Księga finansów domowych ([HOM-124](https://linear.app/pawel-linkshell-homelab/issue/HOM-124), projekt „Finanse domowe”): konta, wydatki, kategorie, budżety, zobowiązania (raty). Dane wchodzą przez Data Importer: z wyciągów CSV, a docelowo z banków przez Enable Banking ([HOM-125](https://linear.app/pawel-linkshell-homelab/issue/HOM-125)). Instrukcja dla właściciela: [Finanse domowe](../../../../docs/finanse.md).

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/firefly` |
| W domu | [http://192.168.51.12:8100](http://192.168.51.12:8100) (Firefly III przez nakładkę `nakladka`, HOM-225). Data Importer nie ma portu w LAN ([HOM-150](https://linear.app/pawel-linkshell-homelab/issue/HOM-150)) |
| Poza domem | `https://finanse.tail5ef6d5.ts.net` (Firefly III), `https://finanse.tail5ef6d5.ts.net:8443` (Data Importer); Tailscale, sidecar `finanse`; działa po zalogowaniu sidecara |
| Dane | `/opt/firefly/pgdata` (Postgres 18), `importer` (zapisane konfiguracje importu, `eb/` = banki), `stan` (wynik pobierania z banków), `ts-state`; załączniki w wolumenie `firefly_upload`, zadania importera w `firefly_importer_jobs`; wszystko w `vzdump` CT 101 |
| Kontenery | `app` (Firefly III), `importer` (Data Importer), `db` (Postgres), `cron` (dzienne zadania), `bank-sync` (dzienne pobieranie z banków), `dokumenty` (odnośniki do paragonów w Paperlessie, HOM-171), `nakladka` (nginx przed Firefly: kolumna „Dokument” i przycisk, HOM-225), `tailscale` |
| Waluta główna | PLN |
| Konto | adres e-mail właściciela, hasło startowe w `/opt/firefly/admin-password` (600) |
| Sekrety | `/opt/firefly/.env` (600); wzór w [`.env.example`](.env.example) |

## Pierwsze logowanie (Ty)

1. W CT 101: `cat /opt/firefly/admin-password`. Zaloguj się swoim adresem e-mail na [http://192.168.51.12:8100](http://192.168.51.12:8100).
2. **Opcje → Profil → Zmień hasło**, potem usuń plik: `rm /opt/firefly/admin-password`.

Konto założył agent przez formularz rejestracji (pierwsze konto jest administratorem). Rejestracja kolejnych kont jest po tym wyłączona.

## Tokeny

Dwa Personal Access Tokeny użytkownika, wystawione przez agenta w kontenerze `app` (widoczne na stronie [/profile/oauth](http://192.168.51.12:8100/profile/oauth), menu użytkownika → **Remote access and tokens**; tam też można je unieważnić):

| Token | Gdzie leży | Do czego |
|---|---|---|
| `data-importer` | `/opt/firefly/.env`, `FIREFLY_IMPORTER_TOKEN` | Data Importer zapisuje transakcje |
| `homepage` | `/opt/homepage/.env`, `HOMEPAGE_VAR_FIREFLY_TOKEN` | widżet Homepage (majątek netto, budżet) |
| `dokumenty-dopasowanie` | `/opt/firefly/sekrety/dokumenty-dopasowanie` (600, sam token) | kontener `dokumenty` wpisuje `external_url` w transakcjach |

Firefly III nie ma tokenów tylko do odczytu: każdy token ma pełne prawa użytkownika. Oba leżą wyłącznie w CT 101, w plikach 600.

## Enable Banking (HOM-125)

Banki łączy [Enable Banking](https://enablebanking.com) (PSD2, tylko odczyt rachunków). Aplikacja „Firefly III homelab” (środowisko Production, tryb ograniczony: dostęp wyłącznie do własnych, podłączonych kont) jest zarejestrowana na koncie właściciela.

| Element | Gdzie |
|---|---|
| Application ID | `/opt/firefly/.env`, `ENABLE_BANKING_APP_ID` (nie jest tajny) |
| Klucz prywatny RSA | `/opt/firefly/eb-private.pem` (właściciel 33 = `www-data` importera, 440: czyta go też `bank-sync` w grupie 33, [HOM-605](https://linear.app/pawel-linkshell-homelab/issue/HOM-605)), w kontenerach `/run/secrets/eb-private.pem`; kopia w Vaultwardenie właściciela |
| Adres zwrotny | `https://finanse.tail5ef6d5.ts.net:8443/eb-callback` |

Plik klucza musi istnieć przed `docker compose up`. Gdy go brakuje, Docker tworzy w tym miejscu katalog i importer nie wczyta klucza.

Zgodę w banku udzielasz, otwierając importer przez adres Tailscale (`https://finanse.tail5ef6d5.ts.net:8443`), bo bank odsyła przeglądarkę na adres zwrotny HTTPS. Importer jest dostępny tylko tą drogą.

Test 2026-11-11: `GET https://api.enablebanking.com/application` z tokenem JWT podpisanym kluczem zwraca 200 i dane aplikacji.

## Dzienne zadania

Kontener `cron` ([`cron.py`](cron.py), sama biblioteka standardowa Pythona) wywołuje o 03:00 `/api/v1/cron/<token>`: transakcje cykliczne, automatyczne budżety, kursy walut. Gdy Firefly III nie odpowiada, ponawia 3 razy co 10 min. Log: `docker compose logs cron`. Testy: `python3 .ai/modules/firefly/kod/test_cron.py`.

## Dzienne pobieranie z banków

Kontener `bank-sync` ([`eb_sync.py`](eb_sync.py), sama biblioteka standardowa Pythona, [HOM-150](https://linear.app/pawel-linkshell-homelab/issue/HOM-150)) codziennie o 05:30 pobiera transakcje z banków podłączonych przez Enable Banking. Opis dla właściciela: [Finanse domowe](../../../../docs/finanse.md), sekcja „Codzienne pobieranie z banków”.

| Element | Gdzie |
|---|---|
| Definicja banku | `/opt/firefly/importer/eb/base/<bank>.json` (600; identyfikator sesji Enable Banking, przypisanie rachunków do kont, pierwszy dzień `od`, waluta, koniec zgody `zgoda_do`); nie ma jej w repo |
| Konfiguracja przebiegu | `/opt/firefly/importer/eb/run/<bank>/config.json` (640, grupa 33 = importer): kopia z zakresem dat (ostatnie 7 dni, nie wcześniej niż `od`), pisana przed każdym pobraniem |
| Uruchomienie importu | `POST http://importer:8080/autoimport` w sieci stosu, z sekretem `FIREFLY_AUTOIMPORT_SECRET` z `.env` |
| Wynik importu | zadania importera w wolumenie `firefly_importer_jobs` (kasowane po 14 dniach) |
| Stan dla Homepage | `/opt/firefly/stan/eb-sync.json`; hoststats czyta go tylko do odczytu i wystawia `GET /api/finanse` i `GET /api/finanse/banki`. Pole `konta` = lista kont każdego banku dla kafelka „Enable Banking — panel” ([HOM-538](https://linear.app/pawel-linkshell-homelab/issue/HOM-538)): nazwa konta w Firefly i najwyżej 4 ostatnie cyfry numeru; bez sesji, identyfikatorów rachunków Enable Banking i pełnych numerów (pliki banków z `base` nie trafiają do hoststats) |

Każdy bank to osobne wywołanie importera, więc błąd jednego nie zatrzymuje pozostałych. Błąd zapisu stanu ani błąd całego przebiegu nie zatrzymują kontenera (trafiają do logu), żeby restart nie powtarzał pobierania. Brak nowych transakcji i transakcje już znane (`[a115]`) to wynik poprawny. Po dobie bez przebiegu (np. po przerwie w pracy CT 101) kontener nadrabia zaraz po starcie. Blokada pliku ([HOM-549](https://linear.app/pawel-linkshell-homelab/issue/HOM-549)): bieg dzienny, `--once`, `--przelewy`, `--duplikaty`, `--zgody` i `--salda` biorą wspólną, nieblokującą blokadę `fcntl.flock` na `stan/eb-sync.lock`; drugi bieg w tym samym czasie kończy się komunikatem „inny bieg eb_sync trwa” i kodem 3, nic nie pobiera ani nie zapisuje (bieg dzienny pomija wtedy przebieg do następnej pory). Blokadę zwalnia system, gdy proces się kończy.

```sh
cd /opt/firefly
docker compose logs bank-sync                                      # wynik ostatnich pobrań
docker compose exec bank-sync python /app/eb_sync.py --once        # pobierz teraz wszystkie banki
docker compose exec bank-sync python /app/eb_sync.py --once ing    # tylko jeden bank
```

Banki ograniczają liczbę pobrań bez udziału właściciela, zwykle do 4 na dobę na rachunek (PSD2). Jedno pobranie dziennie mieści się w limicie, ale kilka ręcznych `--once` tego samego dnia kończy się błędem `429 Too Many Requests` (test 2026-11-12, ING po czwartym pobraniu). Kafelek pokazuje wtedy „bank ogranicza liczbę pobrań na dobę”; następne dzienne pobranie nadrabia zaległość, bo obejmuje 7 dni.

Nowy bank albo odnowiona zgoda: właściciel robi import w importerze (wybór banku, zgoda, przypisanie rachunków). Resztę robi `bank-sync` sam przy każdym przebiegu ([HOM-603](https://linear.app/pawel-linkshell-homelab/issue/HOM-603)):

- **zgody**: zadanie importera z sesją Enable Banking, której nie ma w żadnej definicji, i z przypisanymi kontami zapisuje się jako definicja banku (`importer/eb/base/<bank>.json`, prawa 600). Jeśli mapuje konto, które ma już jakaś definicja, to odnowienie: zostają `od`, nazwa i waluta, zmieniają się sesje, konta i `zgoda_do` (data zadania + 89 dni), a `zgoda_od` zapamiętuje chwilę zgody, więc starsze zadania nie cofną odnowienia. Inaczej to nowy bank: nazwa pliku z pierwszego słowa nazwy banku (`mBank S.A.` → `mbank`), `od` = dzień po ostatnim wpisie na tych kontach, który nie przyszedł z tej zgody (czyli po końcu historii z wyciągu), a bez takich wpisów 90 dni przed zgodą. Zadanie mapujące konta kilku banków nie zapisuje nic (log „zgoda <bank>: zgoda obejmuje konta kilku banków”, każdy wynik zgód też trafia do logu). Nowy bank pobiera się już w tym samym przebiegu; `eb-sync.json` ma wtedy `zgody` (bank, „nowy”/„odnowiony”);
- **duplikaty**: import ręczny sięga 90 dni wstecz, więc płatności sprzed `od` przychodzą drugi raz, obok historii z wyciągu (wyciąg nie ma id banku, importer ich nie rozpozna). Kopia = wpis z banku (pole `internal_reference` = uid rachunku w Enable Banking z definicji), data przed `od`, jedna pozycja, bez linku do dokumentu. Usuwana, gdy na tym samym koncie, po tej samej stronie (wydatek albo wpływ, także strona przelewu), z tą samą kwotą i walutą jest wpis z wyciągu najwyżej 3 dni dalej, a w grupie takich wpisów kopie i wpisy z wyciągu łączą się po kolei według dat jeden do jednego. Kopia bez wpisu z wyciągu zostaje (płatność, której wyciąg nie miał); inna liczba kopii i wpisów to „NIEPEWNE” w logu i nic się nie zmienia. Przebieg sprawdza 120 dni przed `od` każdego banku, bez pliku stanu. `eb-sync.json` ma `duplikaty` (`usuniete`, `niepewne` = numery grup), bez kwot; usunięte kopie z tego przebiegu nie liczą się do „nowych”.

```sh
docker compose exec bank-sync python /app/eb_sync.py --zgody --proba        # lista zgód do zapisania, bez zmian
docker compose exec bank-sync python /app/eb_sync.py --duplikaty --proba    # lista kopii do usunięcia, bez zmian
docker compose exec bank-sync python /app/eb_sync.py --duplikaty            # usuń teraz (przed: pg_dump)
# ręcznie, gdy zapis automatyczny nie pasuje: <bank> = nazwa pliku; "<nazwa>" = fragment nazwy z importera
docker compose exec bank-sync python /app/eb_sync.py --adopt alior "Alior" 2026-11-20 PLN
```

**Saldo** ([HOM-605](https://linear.app/pawel-linkshell-homelab/issue/HOM-605)): na końcu przebiegu (po usunięciu kopii i łączeniu przelewów) `bank-sync` porównuje saldo każdego przypisanego konta w Firefly (`current_balance` na dziś) z saldem, które bank podaje w API Enable Banking (`GET /accounts/{uid}/balances`, jedno zapytanie na rachunek i dobę). Zgodne = równe któremukolwiek saldu banku w tej walucie (do grosza); różnica liczona względem salda księgowego (`ITBD`, potem `CLBD`, …). Kilka rachunków banku na jednym koncie Firefly sumuje się. Sprawdzane są tylko banki pobrane poprawnie w tym przebiegu; reszta zachowuje ostatni wynik. API wymaga JWT podpisanego RS256 kluczem aplikacji: obraz nie ma biblioteki kryptograficznej, więc `eb_sync.py` sam czyta klucz PEM (PKCS#8 albo PKCS#1) i podpisuje (PKCS#1 v1.5, SHA-256). `eb-sync.json` ma `salda` (`<bank>`: `zgodne`, `rozne` = konto, 4 ostatnie cyfry, różnica Firefly − bank, waluta; `blad` przy limicie banku) albo `salda.blad`, gdy sprawdzenie w ogóle nie ruszyło (np. brak dostępu do klucza). Kafelek banku ma wiersz „Saldo”, różnica daje ⚠️ i pozycję w „Do zrobienia dla mnie”.

```sh
docker compose exec bank-sync python /app/eb_sync.py --salda [bank ...]    # porównaj teraz, tylko wypisuje
```

Walutę w definicji (`waluta`) wpisz tylko wtedy, gdy bank ma jeden rachunek i może oddać płatność w innej walucie (PayPal): `bank-sync` przelicza ją wtedy po kursie NBP i oznacza tagiem `kurs-szacowany`. Zapis automatyczny jej nie ustawia.

### Przelewy między własnymi kontami (HOM-545)

Przelew między dwoma kontami z Enable Banking przychodzi dwa razy: wydatek z banku A i wpływ z banku B. Po każdym przebiegu `bank-sync` łączy takie pary (API Firefly, token `FIREFLY_TOKEN`):

- para = wydatek na koncie A i wpływ na koncie B (oba w definicjach banków), ta sama kwota i waluta, daty najwyżej 3 dni od siebie, obie nie wcześniej niż `od` swojego banku, jedna pozycja w transakcji; do tego wskazówka w opisie albo nazwie kontrahenta: pierwsze słowo nazwy drugiego banku (tylko między różnymi bankami) albo cyfry konta (grupa 4+ cyfr z nazwy konta w Firefly, np. `*1692`, końcówka IBAN);
- powtarzające się doładowania tej samej kwoty łączy po kolei według dat, gdy liczba wydatków i wpływów się zgadza; inaczej wpis „NIEPEWNE” w logu i nic się nie zmienia;
- wydatek zostaje i staje się przelewem A → B (`apply_rules` wyłączone, opis i kategoria bez zmian), wpływ jest usuwany; wpływ z linkiem do dokumentu albo bez id banku nie jest usuwany (niepewne);
- przelew zapisany już przez importer jednego banku (rozpoznał konto drugiego) i wpływ z drugiego banku: wpływ jest usuwany; wydatek obok takiego przelewu tylko ze wskazówką w opisie;
- importer szuka duplikatów tylko wśród istniejących transakcji, więc usunięta noga wraca przy kolejnym pobraniu tych samych dni. Jej id banku trafia do `/opt/firefly/stan/eb-przelewy.json` (id → konto, data, grupa, która została; 37 dni) i każdy przebieg kasuje ją znowu;
- kafelek: noga usunięta, a utworzona w tym przebiegu, nie liczy się do „nowych”; `eb-sync.json` ma `przelewy` (`polaczone`, `powtorzone`, `niepewne` = numery grup), bez kwot.

```sh
docker compose exec bank-sync python /app/eb_sync.py --przelewy --proba             # lista par od podłączenia banków, bez zmian
docker compose exec bank-sync python /app/eb_sync.py --przelewy 2026-11-11          # połącz od tego dnia (przed: pg_dump)
```

Importer nie ma własnego logowania i ma wpisany token właściciela, dlatego jego port nie jest wystawiony w LAN. Dostęp: sidecar Tailscale (`:8443`) i sieć stosu (`bank-sync`).

Testy: `python3 .ai/modules/firefly/kod/test_eb_sync.py`.

## Dokumenty z poczty (HOM-171)

Kontener `dokumenty` ([`dokumenty.py`](dokumenty.py)) co 30 min czyta kolejkę odsiewu poczty (`/opt/poczta/stan/dokumenty/dokumenty.json`, tylko do odczytu), szuka pliku w Paperlessie po nazwie (`original_filename__iexact`) i wpisuje odnośnik `http://192.168.51.12:8000/documents/<id>/details` w polu `external_url` jedynej pasującej transakcji. Zapisuje tylko transakcje bez odnośnika i bez podziału, z `apply_rules: false` i `fire_webhooks: false`. Stan i lista do decyzji: `/opt/firefly/stan/dokumenty.json` (pole `do_decyzji` z odnośnikami czyta tylko do odczytu odsiew poczty do raportu dziennego, HOM-217). Raty Enei (HOM-217) bez przelewu z kwotą raty dostają ostatnią zaliczkę „Opłata za prąd” w ciągu 31 dni przed terminem; zmiana reguł podnosi `RULES_VERSION`, więc pozycje do decyzji są sprawdzane raz jeszcze. Próba bez zapisu: `docker compose run --rm --no-deps dokumenty python /app/dokumenty.py proba`. Opis dla właściciela, reguły i pomiar: [Finanse: paragony z poczty](../../../../docs/finanse-dokumenty.md).

PDF-y od dowolnych firm (HOM-413): każdy przebieg listuje też dokumenty Paperlessa z tagiem `zalaczniki` (HOM-108; bez kolejki odsiewu), pobiera tylko te do sprawdzenia (nowe albo do 60 dni od daty dokumentu) z treścią i polem „Kwota”, i łączy wydatek o jednej z kwot dokumentu (pole „Kwota”, inaczej kwoty z OCR), od 5 dni przed do 45 dni po dacie dokumentu, z wyrazem nazwy odbiorcy (`destination_name`, ≥4 litery, bez słów ogólnych i miast) w tekście dokumentu. Klucz w stanie: `zal-<id dokumentu>`; stany poza listą: `bez-kwoty`, `przed-firefly`, `bez-transakcji` (także dokument starszy niż rok), `inny-dokument`, `data-niepewna` (data = dzień importu, mail starszy; wraca po zmianie daty). Konto `dopasowanie` musi widzieć te dokumenty (uprawnienie z przepływu przy imporcie); typów dokumentów nie widzi (403), więc o „płatności” decydują słowa w treści.

| Polecenie (`docker compose exec dokumenty python /app/dokumenty.py …`) | Co robi |
|---|---|
| `proba` | jeden przebieg bez zapisu: wypisuje plan |
| `raz` | jeden przebieg z zapisem |
| `raport` | lista do decyzji |
| `sync` | tylko odnośniki zwrotne i mapa dla nakładki (bez szukania nowych dopasowań) |

Każdy przebieg (`raz` i co 30 min) po dopasowaniu robi `sync` (HOM-225): bierze wszystkie transakcje z odnośnikiem do Paperlessa (`has_any_external_url:true`, także wpisane ręcznie), dodaje im tag `paperless` (bez transakcji z podziałem), w Paperlessie wpisuje puste pole „Firefly” (adres transakcji; przy kilku transakcjach — najstarsza) i dodaje tag `firefly` przez `bulk_edit` (`modify_custom_fields`, `add_tag`), a na końcu zapisuje mapę `/opt/firefly/stan/nakladka/dokumenty.json` (numer transakcji → lista dokumentów: numer, data, tytuł, rodzaj). Od HOM-237 kluczem grupy jest pole „Firefly” w Paperlessie (`custom_field_query` `exists`): dokument z adresem transakcji (LAN albo Tailscale) dołącza do niej, transakcja bez `external_url` dostaje odnośnik do najstarszego dokumentu (nie split), dokumenty jednej transakcji dostają się nawzajem w polu typu odnośnik do dokumentu „Ta sama transakcja” (Paperless dopisuje stronę zwrotną; wartości tylko dodawane), a wpis z listy do decyzji z takim dokumentem zmienia się na `polaczono`. Dokumentów, których konto `dopasowanie` nie może zmieniać (właściciel admin), nie zapisuje (`sync.bez_prawa_zmiany`); adres nieistniejącej transakcji → `sync.brak_transakcji`, inny adres w polu → `sync.pole_bez_transakcji`. Błąd w `sync` nie zatrzymuje dopasowania; trafia do stanu jako `blad_sync`.

### Nakładka (HOM-225)

Kontener `nakladka` (nginx, [`nakladka/nginx.conf`](nakladka/nginx.conf)) słucha na `192.168.51.12:8100` i przekazuje wszystko do `app:8080`; Tailscale Serve `:443` też idzie przez nią. Do każdej strony HTML dopisuje `<script src="/homelab/dokumenty.js">` z noncem wziętym z nagłówka CSP Firefly, więc polityka CSP zostaje bez zmian. Skrypt ([`nakladka/dokumenty.js`](nakladka/dokumenty.js)) pobiera mapę z `/homelab/dokumenty.json` (tylko po zalogowaniu: `auth_request` do `/profile`, bez sesji 500) i dodaje kolumnę „Dokument” (przy kilku dokumentach: ich liczba) oraz ramkę na stronie transakcji (przycisk albo lista dokumentów; bez dokumentu podpowiedź, jak go dodać). Nie zmienia danych; gdy Firefly zmieni wygląd, nic nie dodaje. Obraz Firefly zostaje bez zmian.

Tokeny (sam token w pliku, 600, właściciel `claude`):

- Firefly: `/opt/firefly/sekrety/dokumenty-dopasowanie`, Personal Access Token ze strony [/profile/oauth](http://192.168.51.12:8100/profile/oauth) (**Personal Access Tokens → Create new token**); wartość trafia do pliku przez `read -rs`, bez wyświetlania. Plik istnieje od 2026-11-13. Konto `claude` w CT 101 to uid 1000, czyli użytkownik kontenera.
- Paperless: `/opt/firefly/sekrety/paperless-dopasowanie`, konto `dopasowanie` z prawem podglądu i zmiany dokumentów (zmiana tylko dla pola „Firefly” i tagu `firefly`) ([`.ai/modules/paperless/kod/konto-podgladu.py`](../../paperless/kod/konto-podgladu.py) z `KONTO=dopasowanie`, pole i tag: [`dopasowanie-schemat.py`](../../paperless/kod/dopasowanie-schemat.py)).

Wdrożenie (agent, `ssh docker`; katalogi przed pierwszym `up`, inaczej Docker założy je jako root):

```bash
mkdir -p /mnt/crucial/dokumenty/consume/poczta /opt/poczta/stan/dokumenty && install -d -m 700 /opt/firefly/sekrety
# Paperless: konto i token (wartość nie pojawia się na ekranie)
cd /opt/paperless && docker compose exec -T -e KONTO=dopasowanie webserver python3 manage.py shell < konto-podgladu.py
docker compose exec -T webserver python3 manage.py shell < dopasowanie-schemat.py
(umask 077; docker compose exec -T webserver python3 manage.py drf_create_token dopasowanie | grep -o '[0-9a-f]\{40\}' > /opt/firefly/sekrety/paperless-dopasowanie)
# Firefly: dokumenty.py i docker-compose.yml z repo do /opt/firefly
cd /opt/firefly && docker compose up -d dokumenty && docker compose exec dokumenty python /app/dokumenty.py proba
```

Paragony ze skanów (HOM-331): drugą kolejkę `/opt/paperless/stan/paragony/kolejka.json` (źródło `skan`) zapisuje krok paragonów w kontenerze `terminy` Paperlessa; `dokumenty` montuje jej katalog tylko do odczytu jako `/kolejka-paragony`. Wpis ma już numer dokumentu, więc nie ma szukania po nazwie pliku. Paragon gotówkowy bez wydatku → `bez-transakcji`; wydatek z innym dokumentem → `inny-dokument`, a krok paragonów dopisuje skan do tej grupy polem „Firefly” (konto `dopasowanie` nie może zmieniać skanów właściciela). Katalog musi istnieć przed `up` (`install -d -o 1000 -g 1000 /opt/paperless/stan/paragony`, robi to wdrożenie Paperlessa).

Odsiew i schemat Paperlessa instaluje `ssh pve-op app-deploy poczta` i `ssh pve-op app-deploy paperless`. Testy: `python3 .ai/modules/firefly/kod/test_dokumenty.py`.

## Paragony → Spliit (HOM-332)

Kontener `paragony` ([`paragony.py`](paragony.py), [`paragony.js`](paragony.js)) to strona [/homelab/paragony/](http://192.168.51.12:8100/homelab/paragony/) w nakładce Firefly: w domu `http://192.168.51.12:8100/homelab/paragony/`, poza domem `https://finanse.tail5ef6d5.ts.net/homelab/paragony/`. Bez zalogowania do Firefly nakładka odsyła na stronę logowania (`auth_request` jak przy `dokumenty.json`), więc strona jest tylko Twoja. Kontener nie ma własnego portu.

- **Dane:** paragony i pozycje z bazy kroku paragonów Paperlessa (HOM-331, `/opt/paperless/stan/paragony/paragony.sqlite`, tylko odczyt); zdjęcia paragonów (`zdjecia/<numer dokumentu>.jpg`, pierwsza strona skanu, 1000 px) robi ten sam krok co 10 minut. Własny stan: `/opt/firefly/stan/paragony/podzial.sqlite` (wybory, podpowiedzi, wysłane wydatki) i `kontrakt.json` (wynik testu Spliit).
- **Podział:** każda pozycja: wspólne / tylko ja / tylko Wika. Nowy produkt → wspólne; produkt już spotkany → ostatni wybór dla tej samej nazwy. Kwoty pozycji mają już swoje rabaty; rabaty na cały paragon (kategoria „rabaty i kupony”) i różnica między sumą pozycji a sumą paragonu dzielą się proporcjonalnie. Kwoty w groszach; udział Wiki zaokrąglony w dół, reszta zostaje u płacącego.
- **Do Spliit:** zdjęcie trafia do `/opt/spliit/paragony/<losowa nazwa>.jpg` (nakładka Spliit podaje je pod `https://rozliczenia.tail5ef6d5.ts.net/paragony/…`), potem wydatek przez API tRPC Spliit (`groups.expenses.create`/`update`): kwota paragonu, podział „według kwot” w groszach, płaci właściciel, pozycje w notatce. Identyfikator wydatku powstaje przed pierwszym wysłaniem i zostaje w bazie, więc ponowne wysłanie poprawia ten sam wydatek (to samo zdjęcie, bez duplikatu).
- **Inna waluta (HOM-532):** paragon np. w EUR idzie do grupy w PLN przeliczony. Kwota w złotych to kwota ściągnięta z konta, gdy płatność kartą jest już we Firefly; bez niej kurs średni NBP z dnia paragonu (w weekend z ostatniej tabeli). Spliit dostaje też kwotę oryginalną, walutę i kurs, a notatka mówi, skąd jest kurs. Płatność w złotych bez kwoty w walucie obcej jest brana tylko wtedy, gdy różni się od wyliczenia po kursie NBP najwyżej o 10% (inaczej kurs NBP i jeden wpis w logu: to mogła być zła transakcja). Wydatek wysłany po kursie NBP jest raz poprawiany w tle (co 10 minut sprawdzenie), gdy płatność pojawi się we Firefly; sprawdzanie trwa do 45. dnia od daty paragonu włącznie, potem wpis dostaje `kurs_zrodlo = nbp-final` i zostaje po kursie NBP. Grupa w innej walucie niż PLN albo brak kursu NBP: odmowa z komunikatem.
- **Firefly:** paragon z udziałem Wiki dostaje tag `wspólne z partnerką` na połączonej transakcji (bez transakcji z podziałem), od razu albo do 10 minut po tym, jak krok paragonów połączy go z transakcją. Token: ten sam `dokumenty-dopasowanie`.
- **Miesiąc (HOM-352):** `/homelab/paragony/miesiac?m=RRRR-MM` (bez `m` albo z miesiącem bez paragonów: ostatni miesiąc z danymi): kategorie produktów (suma `kwota_gr` pozycji, udział w sumie pozycji), sklepy (liczba paragonów i suma), 15 najczęstszych produktów po `klucz` (bez „rabaty i kupony”) i suma `partnerka_gr` wysłanych wydatków. Miesiąc paragonu: `data`, a bez niej dzień odczytu.
- **Grupa Spliit:** plik `/opt/firefly/sekrety/spliit` (600, uid 1000), linie `grupa=<id grupy z Wiką>`, `test=<id grupy testowej>`; opcjonalnie `ja=` i `partnerka=` (nazwy uczestników, gdy nie da się ich zgadnąć: partnerka to osoba o imieniu zaczynającym się od „Wik”, ja — druga osoba). Identyfikator grupy działa jak hasło, więc nie ma go w repozytorium ani w Linear.
- **Test kontraktu:** co godzinę (i ręcznie `docker compose exec paragony python /app/paragony.py kontrakt`) w grupie testowej: utworzenie, odczyt, poprawka, odczyt i usunięcie wydatku ze zdjęciem testowym oraz pobranie zdjęcia przez `/_next/image`. Wynik pod `/homelab/paragony/zdrowie` (bez logowania, sama linia `ok …` albo „nie przeszedł” z godziną, bez szczegółów): 200 albo 503; opis błędu jest pod listą paragonów i w logu kontenera. Sprawdza go Gatus („Paragony → Spliit”), więc aktualizacja Spliit, która zmieni API, pokaże się na czerwono, zanim zepsuje wysyłkę.

Wdrożenie (agent, `ssh docker`; katalogi przed `up`):

```bash
install -d -m 755 /opt/firefly/stan/paragony /opt/spliit/paragony
cd /opt/firefly && (umask 077; touch sekrety/spliit) && docker compose up -d paragony nakladka
# grupa testowa (raz) i grupa z Wiką: identyfikatory tylko do pliku, bez wyświetlania
TEST=$(docker compose exec -T paragony python /app/paragony.py grupa-testowa)
(umask 077; printf 'grupa=%s\ntest=%s\n' "$GRUPA" "$TEST" > sekrety/spliit)
docker compose exec paragony python /app/paragony.py kontrakt
```

Testy: `python3 .ai/modules/firefly/kod/test_paragony.py`.

## Kopia zapasowa

Całość leży na dysku CT 101, więc trafia do nocnego `vzdump` (`all=1`), także stan strony paragonów (`stan/paragony`) i zdjęcia dla Spliit (`/opt/spliit/paragony`). Dodatkowo `zrzuty-baz` zrzuca co noc bazę (`pg_dump -Fc`) i załączniki Firefly do `/mnt/crucial/zrzuty/firefly/` na `pve` ([nightly-backup](../../../../.ai/platform/services/nightly-backup/kod/README.md)); to część kopii poza domem.

## Aktualizacje

Renovate otwiera PR z nową wersją obrazów (`renovate.json`: tagi `version-X.Y.Z`; nginx `nakladka`: `X.Y.Z-alpine`), WUD pokazuje je na Homepage. Wdrożenie: `ssh pve-op app-diff firefly`, potem `ssh pve-op app-deploy firefly` ([`manifest.json`](manifest.json), HOM-417: `docker-compose.yml`, skrypty i nakładka; restartuje tylko kontenery zmienionych plików); Firefly III sam migruje bazę przy starcie. Poza manifestem: `.env`, `eb-private.pem`, `sekrety/`, `importer/`, `stan/` i dane.

## Wdrożenie od zera

1. `/opt/firefly` z właścicielem 1000 (z `pve`: `pct exec 101 -- install -d -o 1000 -g 1000 /opt/firefly`).
2. Skopiuj `docker-compose.yml`, `cron.py`, `eb_sync.py`, `dokumenty.py`, `paragony.py`, `paragony.js`, `nakladka/`, `ts-config/serve.json`. Załóż katalogi jako użytkownik 1000, zanim ruszy `docker compose up`: `mkdir -p pgdata importer/eb/run ts-state stan/nakladka stan/paragony` (755) i `mkdir -m 700 -p importer/eb/base`. Gdy brakuje pliku `eb_sync.py` albo katalogu `stan`, Docker tworzy je sam jako katalogi `root` i `bank-sync` nie działa (ten sam błąd co przy `eb-private.pem`).
3. `.env` (600) według `.env.example`, w tym `FIREFLY_AUTOIMPORT_SECRET`; `docker compose up -d`.
4. Zarejestruj pierwsze konto, ustaw PLN jako walutę główną, wystaw tokeny i wpisz je do obu plików `.env`.
5. Banki: właściciel podłącza każdy bank w importerze, `bank-sync` zapisuje definicję sam przy następnym przebiegu (sekcja „Dzienne pobieranie z banków”). Bez definicji `bank-sync` działa i nic nie pobiera.

Test 2026-11-11: `/health` Firefly III zwraca 200 (importer nie ma już portu w LAN, jego stan pokazuje `docker compose ps`), API `/api/v1/about` odpowiada z tokenem, widżet Homepage pokazuje salda, waluta główna PLN.
