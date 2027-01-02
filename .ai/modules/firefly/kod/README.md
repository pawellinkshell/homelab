# Firefly III

Księga finansów domowych ([HOM-124](https://linear.app/pawel-linkshell-homelab/issue/HOM-124), projekt „Finanse domowe”): konta, wydatki, kategorie, budżety, zobowiązania (raty). Dane wchodzą przez Data Importer: z wyciągów CSV, a docelowo z banków przez Enable Banking ([HOM-125](https://linear.app/pawel-linkshell-homelab/issue/HOM-125)). Instrukcja dla właściciela: [Finanse domowe](#finanse-domowe).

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

Personal Access Tokeny użytkownika, wystawione przez agenta w kontenerze `app` (widoczne na stronie [/profile/oauth](http://192.168.51.12:8100/profile/oauth), menu użytkownika → **Remote access and tokens**; tam też można je unieważnić):

| Token | Gdzie leży | Do czego |
|---|---|---|
| `data-importer` | `/opt/firefly/.env`, `FIREFLY_IMPORTER_TOKEN` | Data Importer zapisuje transakcje |
| `dokumenty-dopasowanie` | `/opt/firefly/sekrety/dokumenty-dopasowanie` (600, sam token) | kontener `dokumenty` wpisuje `external_url` w transakcjach |

Firefly III nie ma tokenów tylko do odczytu: każdy token ma pełne prawa użytkownika. Oba leżą wyłącznie w CT 101, w plikach 600. Homepage nie ma tokenu Firefly III ([HOM-1993](https://linear.app/pawel-linkshell-homelab/issue/HOM-1993)): dostaje tylko opublikowany plik bez kwot.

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

Kontener `bank-sync` ([`eb_sync.py`](eb_sync.py), sama biblioteka standardowa Pythona, [HOM-150](https://linear.app/pawel-linkshell-homelab/issue/HOM-150)) codziennie o 05:30 pobiera transakcje z banków podłączonych przez Enable Banking. Opis dla właściciela: [Codzienne pobieranie z banków](#codzienne-pobieranie-z-banków).

| Element | Gdzie |
|---|---|
| Definicja banku | `/opt/firefly/importer/eb/base/<bank>.json` (600; identyfikator sesji Enable Banking, przypisanie rachunków do kont, pierwszy dzień `od`, waluta, koniec zgody `zgoda_do`); nie ma jej w repo |
| Konfiguracja przebiegu | `/opt/firefly/importer/eb/run/<bank>/config.json` (640, grupa 33 = importer): kopia z zakresem dat (ostatnie 7 dni, nie wcześniej niż `od`), pisana przed każdym pobraniem |
| Uruchomienie importu | `POST http://importer:8080/autoimport` w sieci stosu, z sekretem `FIREFLY_AUTOIMPORT_SECRET` z `.env` |
| Wynik importu | zadania importera w wolumenie `firefly_importer_jobs` (kasowane po 14 dniach) |
| Stan pobrań | `/opt/firefly/stan/eb-sync.json`; czyta go tylko kontener `dokumenty` (`summary.py`). Pole `konta` = lista kont każdego banku ([HOM-538](https://linear.app/pawel-linkshell-homelab/issue/HOM-538)): nazwa konta w Firefly i najwyżej 4 ostatnie cyfry numeru; bez sesji, identyfikatorów rachunków Enable Banking i pełnych numerów |
| Stan dla Homepage | `/opt/pub/firefly/summary.json` ([HOM-1993](https://linear.app/pawel-linkshell-homelab/issue/HOM-1993)), zob. [Gdzie widać stan](#gdzie-widać-stan) |

Każdy bank to osobne wywołanie importera, więc błąd jednego nie zatrzymuje pozostałych. Błąd zapisu stanu ani błąd całego przebiegu nie zatrzymują kontenera (trafiają do logu), żeby restart nie powtarzał pobierania. Brak nowych transakcji i transakcje już znane (`[a115]`) to wynik poprawny. Po dobie bez przebiegu (np. po przerwie w pracy CT 101) kontener nadrabia zaraz po starcie: czeka minutę na importer, potem aż Firefly odpowie na `/health` (co 10 s, do 15 minut; [HOM-2086](https://linear.app/pawel-linkshell-homelab/issue/HOM-2086)). Gdy nie odpowie, nic nie pobiera: `eb-sync.json` dostaje jeden błąd `blad` „Firefly nie odpowiada” (wiersz „Banki” kafelka: ❌), a banki pobiera następny przebieg o 05:30. Blokada pliku ([HOM-549](https://linear.app/pawel-linkshell-homelab/issue/HOM-549)): bieg dzienny, `--once`, `--przelewy`, `--duplikaty`, `--popraw`, `--zgody` i `--salda` biorą wspólną, nieblokującą blokadę `fcntl.flock` na `stan/eb-sync.lock`; drugi bieg w tym samym czasie kończy się komunikatem „inny bieg eb_sync trwa” i kodem 3, nic nie pobiera ani nie zapisuje (bieg dzienny pomija wtedy przebieg do następnej pory). Blokadę zwalnia system, gdy proces się kończy.

```sh
cd /opt/firefly
docker compose logs bank-sync                                      # wynik ostatnich pobrań
docker compose exec bank-sync python /app/eb_sync.py --once        # pobierz teraz wszystkie banki
docker compose exec bank-sync python /app/eb_sync.py --once ing    # tylko jeden bank
```

Banki ograniczają liczbę pobrań bez udziału właściciela, zwykle do 4 na dobę na rachunek (PSD2). Jedno pobranie dziennie mieści się w limicie, ale kilka ręcznych `--once` tego samego dnia kończy się błędem `429 Too Many Requests` (test 2026-11-12, ING po czwartym pobraniu). `eb-sync.json` ma wtedy powód „bank ogranicza liczbę pobrań na dobę”, a kafelek „Stan modułów” liczy bank jako pobrany z błędem; następne dzienne pobranie nadrabia zaległość, bo obejmuje 7 dni.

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

**Saldo** ([HOM-605](https://linear.app/pawel-linkshell-homelab/issue/HOM-605)): na końcu przebiegu (po usunięciu kopii i łączeniu przelewów) `bank-sync` porównuje saldo każdego przypisanego konta w Firefly (`current_balance` na dziś) z saldem, które bank podaje w API Enable Banking (`GET /accounts/{uid}/balances`, jedno zapytanie na rachunek i dobę). Zgodne = równe któremukolwiek saldu banku w tej walucie (do grosza); różnica liczona względem salda księgowego (`ITBD`, potem `CLBD`, …). Kilka rachunków banku na jednym koncie Firefly sumuje się. Sprawdzane są tylko banki pobrane poprawnie w tym przebiegu; reszta zachowuje ostatni wynik. API wymaga JWT podpisanego RS256 kluczem aplikacji: obraz nie ma biblioteki kryptograficznej, więc `eb_sync.py` sam czyta klucz PEM (PKCS#8 albo PKCS#1) i podpisuje (PKCS#1 v1.5, SHA-256). `eb-sync.json` ma `salda` (`<bank>`: `zgodne`, `rozne` = konto, 4 ostatnie cyfry, różnica Firefly − bank, waluta; `blad` przy limicie banku) albo `salda.blad`, gdy sprawdzenie w ogóle nie ruszyło (np. brak dostępu do klucza). Różnica daje ⚠️ i nazwę banku w wierszu „Salda” kafelka „Stan modułów” oraz pozycję w „Do zrobienia dla mnie”; kwota różnicy jest tylko w `eb-sync.json`.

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
- kafelek: noga usunięta, a utworzona w tym przebiegu, nie liczy się do „nowych”; `eb-sync.json` ma `przelewy` (`polaczone`, `kieszenie`, `kopie`, `powtorzone`, `niepewne` = numery grup), bez kwot.
- od 8.12.2026 importer zapisuje id banku z prefiksem (skrót konta + `-`), więc ta sama pozycja może być dwa razy: ze starym i nowym id. Przed łączeniem par stara kopia jest usuwana (ten sam typ, konta i kwota; zostaje ta z linkiem do dokumentu), a inny kierunek trafia do „NIEPEWNE”. Wydatek albo wpływ z nowym id pozycji już połączonej w przelew (przelew ma stare id albo dziennik ma stare id usuniętej nogi) też jest usuwany, gdy zgadza się konto i kwota; usunięta pozycja z nowym id trafia do dziennika (importer pobiera ją znowu), a kafelek jej nie liczy ([HOM-1928](https://linear.app/pawel-linkshell-homelab/issue/HOM-1928));
- ruch do kieszeni Revoluta ma teraz obie nogi: wypłata z PLN staje się przelewem na konto oszczędności, a wpływ z tym samym id banku jest usuwany.

Importer 2.3.10 zapisuje wpływ z własnego konta jako przelew w odwrotnym kierunku (HOM-1941). Dla świeżych przelewów, w których pobrane konto jest źródłem, `bank-sync` pyta bank o znak wpisu (jedno dodatkowe wywołanie na konto), wpływy odwraca, usuwa kopię przelewu pobranego z obu banków i wydatek nadawcy z tego samego dnia i kwoty, gdy importer nie rozpoznał odbiorcy („(unknown destination)”); płatność z nazwanym odbiorcą zostaje. Nieudane wywołanie = wpis „NIEPEWNE” w logu i ponowienie przy kolejnym przebiegu (do 2 dni).

```sh
docker compose exec bank-sync python /app/eb_sync.py --przelewy --proba             # lista par od podłączenia banków, bez zmian
docker compose exec bank-sync python /app/eb_sync.py --przelewy 2026-11-11          # połącz od tego dnia (przed: pg_dump)
```

Jednorazowe poprawki po sprawdzeniu z bankiem: `--popraw [--proba] usun:GID odwroc:GID …` usuwa grupę albo odwraca kierunek przelewu z jedną pozycją. Najpierw zapisuje stary JSON każdej grupy w `stan/kopie-<czas>.json`.

Importer nie ma własnego logowania i ma wpisany token właściciela, dlatego jego port nie jest wystawiony w LAN. Dostęp: sidecar Tailscale (`:8443`) i sieć stosu (`bank-sync`).

Testy: `python3 .ai/modules/firefly/kod/test_eb_sync.py`.

## Dokumenty z poczty (HOM-171)

Kontener `dokumenty` ([`dokumenty.py`](dokumenty.py)) co 30 min czyta kolejkę odsiewu poczty (`/opt/poczta/stan/dokumenty/dokumenty.json`, tylko do odczytu), szuka pliku w Paperlessie po nazwie (`original_filename__iexact`) i wpisuje odnośnik `http://192.168.51.12:8000/documents/<id>/details` w polu `external_url` jedynej pasującej transakcji. Zapisuje tylko transakcje bez odnośnika i bez podziału, z `apply_rules: false` i `fire_webhooks: false`. Stan i lista do decyzji: `/opt/firefly/stan/dokumenty.json` (pole `do_decyzji` z odnośnikami). Do raportu dziennego kontener zapisuje z tej listy gotową sekcję `/opt/firefly/stan/raport/dokumenty.json` (oferta `dokumenty` w `module.yaml`), którą pokazuje poczta (HOM-217, HOM-2162). Raty Enei (HOM-217) bez przelewu z kwotą raty dostają ostatnią zaliczkę „Opłata za prąd” w ciągu 31 dni przed terminem; zmiana reguł podnosi `RULES_VERSION`, więc pozycje do decyzji są sprawdzane raz jeszcze. Próba bez zapisu: `docker compose run --rm --no-deps dokumenty python /app/dokumenty.py proba`. Opis dla właściciela, reguły i pomiar: [Paragony i rachunki z poczty](#paragony-i-rachunki-z-poczty).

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

Paragony ze skanów (HOM-331): drugą kolejkę `/opt/paperless/stan/paragony/kolejka.json` (źródło `skan`) zapisuje krok paragonów w kontenerze `terminy` Paperlessa; `dokumenty` montuje jej katalog tylko do odczytu jako `/kolejka-paragony`. Wpis ma już numer dokumentu, więc nie ma szukania po nazwie pliku. Kilka paragonów z jednego dokumentu (HOM-1246) to osobne wpisy z tym samym numerem dokumentu; każdy dostaje własną transakcję, po kwocie. Paragon w obcej walucie (rodzaj `paragon-waluta`, HOM-2094) łączy się tylko z transakcją o tej samej kwocie w tej walucie: księgowej albo obcej (`foreign_amount`), w tym samym oknie dat co paragon w PLN. Gdy bank zapisał samą kwotę w PLN, nic się nie łączy: strona paragonu pokazuje podpowiedź, a paragon trafia na listę ręcznej decyzji. Paragon gotówkowy bez wydatku → `bez-transakcji`; wydatek z innym dokumentem → `inny-dokument`, a krok paragonów dopisuje skan do tej grupy polem „Firefly” (konto `dopasowanie` nie może zmieniać skanów właściciela). Katalog musi istnieć przed `up` (`install -d -o 1000 -g 1000 /opt/paperless/stan/paragony`, robi to wdrożenie Paperlessa).

Odsiew i schemat Paperlessa instaluje `python3 .ai/platform/services/smoke/kod/wdroz.py poczta` i `python3 .ai/platform/services/smoke/kod/wdroz.py paperless`. Testy: `python3 .ai/modules/firefly/kod/test_dokumenty.py`.

## Paragony → Spliit (HOM-332)

Kontener `paragony` ([`paragony.py`](paragony.py), [`paragony.js`](paragony.js), silnik podziału [`split_engine.py`](split_engine.py)) to strona [/homelab/paragony/](http://192.168.51.12:8100/homelab/paragony/) w nakładce Firefly: w domu `http://192.168.51.12:8100/homelab/paragony/`, poza domem `https://finanse.tail5ef6d5.ts.net/homelab/paragony/`. Bez zalogowania do Firefly nakładka odsyła na stronę logowania (`auth_request` jak przy `dokumenty.json`), więc strona jest tylko Twoja. Kontener nie ma własnego portu.

- **Dane:** paragony i pozycje z bazy kroku paragonów Paperlessa (HOM-331, `/opt/paperless/stan/paragony/paragony.sqlite`, tylko odczyt); zdjęcia paragonów (`zdjecia/<klucz paragonu>.jpg`, strona, na której jest paragon, 1000 px; klucz = numer dokumentu, przy kolejnych paragonach z tego samego dokumentu + n·1 000 000) robi ten sam krok co 10 minut. Własny stan: `/opt/firefly/stan/paragony/podzial.sqlite` (wybory, podpowiedzi, wysłane wydatki) i `kontrakt.json` (wynik testu Spliit).
- **Podział:** każda pozycja: wspólne / tylko ja / tylko partnerka; pozycja kaucji (kategoria „kaucja i opakowania”) ma też „oddane” i to jest jej domyślny wybór (HOM-1247). Nowy produkt → wspólne; produkt już spotkany → ostatni wybór dla tej samej nazwy. Kwoty pozycji mają już swoje rabaty; rabaty na cały paragon (kategoria „rabaty i kupony”) i różnica między sumą pozycji a sumą paragonu dzielą się proporcjonalnie. Kwoty w groszach; udział drugiej osoby zaokrąglony w dół, reszta zostaje u płacącego. Liczy to [`split_engine.py`](split_engine.py) (HOM-1282): podział po pozycjach dla N osób, po kwocie (stała kwota dla innych, reszta u płacącego) i strażnik klucza, który przed wysyłką do Spliit odrzuca wydatek z udziałami osób spoza grupy, powtórzonymi, ujemnymi albo z sumą różną od kwoty („Niespójny wydatek, nie wysyłam do Spliit”).
- **Kaucja, korekta, płatność (HOM-1247):** kaucja „oddane” nie wchodzi do kwoty do rozliczenia (wraca do płacącego) i nie jest podpowiadana dla kolejnych paragonów; zatrzymane opakowanie dostaje zwykły wybór. Korekta (± grosze, opis) zmienia kwotę do rozliczenia i dzieli się proporcjonalnie. Kwota do rozliczenia = suma paragonu (albo kwota z banku, punkt niżej) − kaucja oddana + korekta; to ją wysyła „Do Spliit”. Paragon „gotówka” połączony z transakcją z konta nie pójdzie do Spliit, dopóki nie wybierzesz, co obowiązuje: „gotówka” pomija transakcję (bez kursu z Firefly i bez tagu), „płatność z konta” ją zostawia. Paragon w obcej walucie szuka płatności po całej sumie, a przelicza kwotę do rozliczenia po tym kursie. Stan w tabeli `opcje` w `podzial.sqlite`.
- **Kwota z banku (HOM-1283):** gdy paragon jest połączony z transakcją w Firefly, obowiązuje kwota z banku (w walucie paragonu), a nie suma z paragonu; w `wyslane` zostaje `amount_source = bank`. Różnica do 1,00 włącznie w walucie paragonu (`BANK_DIFF_MAX`) przechodzi sama i jest opisana w notatce wydatku. Większa różnica, a przy paragonie z korektą każda, dostaje stan „Do decyzji”: lista i paragon ją pokazują, a „Do Spliit” odmawia, dopóki nie wybierzesz „z banku” albo „z paragonu” (tabela `amount_choices`). Wybór obowiązuje, dopóki obie kwoty są te same. Kwota szacowana po kursie NBP (tag `kurs-szacowany`) nie jest kwotą z banku. Gotówka i płatność partnerki pomijają transakcję, więc też kwotę z banku. Strona czyta kwotę z Firefly przy otwarciu paragonu i przed każdą wysyłką (Firefly nie odpowiada = brak wysyłki), a w tle dla paragonów do 45 dni wstecz (tabela `bank_amounts`). Widok miesiąca nadal sumuje kwoty z paragonów.
- **Czekanie na bank (HOM-2098):** paragon, za który płacisz Ty (nie gotówką), a kwoty z banku jeszcze nie ma, czeka 10 dni od zakupu (paragon w złotych) albo 14 dni (inna waluta), z ostatnim dniem włącznie. Potem lista i paragon pokazują „do decyzji”, także gdy paragon jest już w Spliit, a „Do Spliit” odmawia paragonowi bez transakcji. Pole „Nie czekaj na bank” na stronie paragonu kończy czekanie (tabela `without_bank`): obowiązuje suma z paragonu albo kurs NBP. Możesz je zaznaczyć wcześniej i odznaczyć później. Gdy bank jednak poda kwotę, obowiązuje kwota z banku; jeśli paragon w innej walucie jest już w Spliit, w ciągu 45 dni od zakupu strona poprosi o „Popraw w Spliit”. Paragon w innej walucie sam łączy się z transakcją o tej samej kwocie w tej walucie (HOM-2094). Gdy bank zapisał tylko złote, zostaje podpowiedź na stronie paragonu, a po 14 dniach „do decyzji”.
- **Najbliższa transakcja (HOM-2098):** paragon bez połączenia pokazuje odnośnik do wydatku w Firefly o najbliższej kwocie (najwyżej 10% różnicy, w walucie paragonu albo w złotych po kursie NBP; od 5 dni przed zakupem do końca czekania na bank; bez transakcji innych paragonów). To tylko podpowiedź: strona niczego sama nie łączy. Gdy Firefly albo NBP nie odpowiada, podpowiedzi nie ma, a reszta strony działa.
- **Kto zapłacił (HOM-1248):** strona pokazuje rodzaj płatności i skąd go zna (z paragonu, z transakcji w Firefly albo Twój wybór) i **podpowiada** płatnika; sama go nie ustala. „Zapisz wybór” albo „Do Spliit” potwierdza zaznaczoną osobę (tabela `payers`), bez niej wysyłka odmawia. Połączona transakcja → Ty. Bez transakcji: gotówka → Ty; karta, której końcówkę (4 cyfry z paragonu) potwierdziłeś wcześniej jako kartę partnerki → partnerka; Twoja karta → Ty; nieznana karta, BLIK, przelew → wybierasz sam. Wybierasz też sam, gdy fakty się kłócą: gotówka albo karta partnerki, a w Firefly jest transakcja z konta. Końcówki kart strona zapamiętuje z Twoich wyborów (tabela `cards`, ostatni wybór wygrywa). Konta wspólne albo partnerki (ich numery z Firefly w `PARAGONY_SHARED_ACCOUNTS` w `/opt/firefly/.env`, domyślnie puste): transakcja z takiego konta też wymaga wyboru. Gdy płaci partnerka, wydatek w Spliit ma ją jako płacącą, grosz z zaokrąglenia zostaje u niej, a połączona transakcja nie daje kursu ani tagu.
- **Do Spliit:** zdjęcie trafia do `/opt/spliit/paragony/<losowa nazwa>.jpg` (nakładka Spliit podaje je pod `https://rozliczenia.tail5ef6d5.ts.net/paragony/…`), potem wydatek przez API tRPC Spliit (`groups.expenses.create`/`update`): kwota do rozliczenia, podział „według kwot” w groszach, płaci osoba z „Kto zapłacił?”, pozycje w notatce. Identyfikator wydatku powstaje przed pierwszym wysłaniem i zostaje w bazie, więc ponowne wysłanie poprawia ten sam wydatek (to samo zdjęcie, bez duplikatu).
- **Paragon do sprawdzenia (HOM-1232):** paragon z `do_sprawdzenia` nie pójdzie do Spliit bez potwierdzenia. Serwer odpowiada 409 z listą powodów, strona pokazuje je w oknie i wysyła dopiero po zgodzie. Zgoda dotyczy tylko pokazanych powodów: gdy ponowny odczyt da inne, strona pyta jeszcze raz. `paragony.py wyslij DOKUMENT` takiego paragonu nie wyśle.
- **Możliwy duplikat (HOM-2101):** dwa paragony o tej samej kwocie i walucie, z tą samą datą (albo z tego samego sklepu, gdy jeden nie ma daty), są oznaczone na liście i na swoich stronach. „Do Spliit” pyta wtedy tak samo jak przy paragonie do sprawdzenia, a w pytaniu jest stan drugiego paragonu w Spliit; gdy się zmieni, strona pyta ponownie. „To osobne zakupy” zapisuje decyzję dla tej pary (tabela `separate_purchases`) i kończy ostrzeżenie. Strona niczego sama nie usuwa. Identyczny plik automat pomija wcześniej, po sumie kontrolnej (HOM-338).
- **Kilka paragonów w jednym PDF (HOM-2101):** lista i strona paragonu pokazują „paragon 1 z 2 w tym PDF” (kolejność według stron), a strona paragonu także linki do pozostałych.
- **Saldo i co czeka (HOM-2103):** na górze listy widać, kto komu ile ma do oddania w każdej grupie Spliit, z godziną odczytu. Saldo pochodzi z `stan/paragony/spliit.json` (odczyt w tle co około 10 minut), więc świeża wysyłka albo wpłata pojawia się z opóźnieniem. Gdy odczyt jest starszy niż godzina albo się nie udał, zamiast kwoty jest ostrzeżenie. Pod saldem są liczby paragonów, które czekają na Ciebie: „do decyzji”, „kwota z banku czeka”, „do sprawdzenia” (tylko niewysłane) i „możliwy duplikat”, a osobno „niewysłane”, bo część z nich może taka zostać. Kliknięcie liczby zawęża listę (`?show=decide`, `correct`, `check`, `duplicate`, `unsent`). Liczby obejmują 200 najnowszych paragonów, tak jak lista.
- **Kiedy pojawi się nowy skan (HOM-2102):** lista pokazuje godzinę ostatniego czytania skanów i odliczanie do następnego (co około 10 minut; przebieg robi kontener `terminy` w stosie Paperless). Po zerze widać „właśnie trwa albo zaraz się zacznie”: odśwież wtedy stronę. Gdy od 40 minut żaden przebieg się nie skończył, zamiast odliczania jest ostrzeżenie; błąd ostatniego przebiegu też jest na liście. Powód sprawdzisz w CT 101: `docker compose -f /opt/paperless/docker-compose.yml logs --tail 50 terminy`. Przycisku „czytaj teraz” nie ma.
- **Zmiana w Spliit (HOM-1234):** po każdej wysyłce strona zapamiętuje pola kwotowe wydatku (kwota, płacący, części, sposób podziału, zwrot pieniędzy; kolumna `snapshot` w `wyslane`) i odczytuje je ze Spliit do sprawdzenia. Gdy przy następnej wysyłce Spliit ma co innego, serwer odpowiada 409, a strona pokazuje różnicę i dwa przyciski. „Przyjmij zmianę” zapisuje u nas kwoty ze Spliit i niczego tam nie zmienia (następne „Popraw w Spliit” znów zapyta). „Nadpisz w Spliit” wysyła podział z paragonu. Usunięty wydatek też jest zmianą: można przyjąć usunięcie albo dodać go ponownie. Decyzja dotyczy tylko pokazanego stanu. Tytuł, data, kategoria i notatka nie są porównywane: „Popraw w Spliit” je nadpisuje. Paragony wysłane przed tą zmianą są porównywane z zapisanymi wcześniej kwotami.
- **Inna waluta (HOM-532):** paragon np. w EUR idzie do grupy w PLN przeliczony. Kwota w złotych to kwota ściągnięta z konta, gdy płatność kartą jest już we Firefly; bez niej kurs średni NBP z dnia paragonu (w weekend z ostatniej tabeli). Spliit dostaje też kwotę oryginalną, walutę i kurs, a notatka mówi, skąd jest kurs. Płatność w złotych bez kwoty w walucie obcej jest brana tylko wtedy, gdy różni się od wyliczenia po kursie NBP najwyżej o 10% (inaczej kurs NBP i jeden wpis w logu: to mogła być zła transakcja). Gdy płatność za wydatek wysłany po kursie NBP pojawi się we Firefly (sprawdzenie w tle co 10 minut), wpis dostaje `kurs_zrodlo = nbp-ready`, a lista i strona paragonu pokazują, że kwota z banku czeka. Tło niczego nie wysyła: kwotę z banku wysyłasz przyciskiem „Popraw w Spliit” ([HOM-1232](https://linear.app/pawel-linkshell-homelab/issue/HOM-1232)). Sprawdzanie trwa do 45. dnia od daty paragonu włącznie; starszy wpis czeka na Twoją decyzję. Kurs NBP jest ostateczny od razu (`kurs_zrodlo = nbp-final`, `amount_source = nbp`), gdy bank nie poda kwoty w złotych: gotówka, płatność partnerki, konto w walucie paragonu albo Twoje „Nie czekaj na bank”. W innych przypadkach jest tymczasowy (`amount_source = nbp-estimate`), a notatka w Spliit mówi „do poprawki po wyciągu” ([HOM-1284](https://linear.app/pawel-linkshell-homelab/issue/HOM-1284)). Grupa w innej walucie niż PLN albo brak kursu NBP: odmowa z komunikatem.
- **Firefly:** paragon z udziałem partnerki dostaje tag `wspólne z partnerką` na połączonej transakcji (bez transakcji z podziałem), od razu albo do 10 minut po tym, jak krok paragonów połączy go z transakcją. Token: ten sam `dokumenty-dopasowanie`.
- **Miesiąc (HOM-352):** `/homelab/paragony/miesiac?m=RRRR-MM` (bez `m` albo z miesiącem bez paragonów: ostatni miesiąc z danymi): kategorie produktów (suma `kwota_gr` pozycji, udział w sumie pozycji), sklepy (liczba paragonów i suma), 15 najczęstszych produktów po `klucz` (bez „rabaty i kupony”) i suma `partnerka_gr` wysłanych wydatków. Miesiąc paragonu: `data`, a bez niej dzień odczytu.
- **Grupa Spliit:** plik `/opt/firefly/sekrety/spliit` (600, uid 1000), linie `grupa=<id grupy z partnerką>`, `test=<id grupy testowej>`; opcjonalnie `ja=` i `partnerka=` (nazwy uczestników, gdy nie da się ich zgadnąć: partnerka to osoba, której nazwa zaczyna się od pierwszych trzech liter `PARAGONY_PARTNERKA` z `/opt/firefly/.env`, ja — druga osoba). Identyfikator grupy działa jak hasło, więc nie ma go w repozytorium ani w Linear.
- **Test kontraktu:** co godzinę (i ręcznie `docker compose exec paragony python /app/paragony.py kontrakt`) w grupie testowej: utworzenie, odczyt, poprawka, odczyt i usunięcie wydatku ze zdjęciem testowym oraz pobranie zdjęcia przez `/_next/image`. Wynik pod `/homelab/paragony/zdrowie` (bez logowania, sama linia `ok …` albo „nie przeszedł” z godziną, bez szczegółów): 200 albo 503; opis błędu jest pod listą paragonów i w logu kontenera. Sprawdza go Gatus („Paragony → Spliit”), więc aktualizacja Spliit, która zmieni API, pokaże się na czerwono, zanim zepsuje wysyłkę.

Wdrożenie (agent, `ssh docker`; katalogi przed `up`):

```bash
install -d -m 755 /opt/firefly/stan/paragony /opt/spliit/paragony
cd /opt/firefly && (umask 077; touch sekrety/spliit) && docker compose up -d paragony nakladka
# grupa testowa (raz) i grupa z partnerką: identyfikatory tylko do pliku, bez wyświetlania
TEST=$(docker compose exec -T paragony python /app/paragony.py grupa-testowa)
(umask 077; printf 'grupa=%s\ntest=%s\n' "$GRUPA" "$TEST" > sekrety/spliit)
docker compose exec paragony python /app/paragony.py kontrakt
```

Testy: `python3 .ai/modules/firefly/kod/test_paragony.py`, `python3 .ai/modules/firefly/kod/test_reconciliation.py`, `python3 .ai/modules/firefly/kod/test_settlements.py` (rozliczenia i zestawienie) i `python3 .ai/modules/firefly/kod/test_split_engine.py` (test złoty: wynik równy staremu wzorowi).

## Kopia zapasowa

Całość leży na dysku CT 101, więc trafia do nocnego `vzdump` (`all=1`), także stan strony paragonów (`stan/paragony`) i zdjęcia dla Spliit (`/opt/spliit/paragony`). Dodatkowo `zrzuty-baz` zrzuca co noc bazę (`pg_dump -Fc`) i załączniki Firefly do `/mnt/crucial/zrzuty/firefly/` na `pve` ([nightly-backup](../../../../.ai/platform/services/nightly-backup/kod/README.md)); to część kopii poza domem.

## Aktualizacje

Renovate otwiera PR z nową wersją obrazów (`renovate.json`: tagi `version-X.Y.Z`; nginx `nakladka`: `X.Y.Z-alpine`), WUD pokazuje je na Homepage. Wdrożenie ręczne: `ssh pve-op app-diff firefly`, potem `python3 .ai/platform/services/smoke/kod/wdroz.py firefly` ([`manifest.json`](manifest.json), HOM-417: `docker-compose.yml`, skrypty i nakładka; restartuje tylko kontenery zmienionych plików); Firefly III sam migruje bazę przy starcie, więc przed nowym obrazem `wdroz.py` robi [zrzut bazy i załączników](../../../platform/services/nightly-backup/kod/README.md#zrzut-przed-wdrozeniem), a po nieudanym wdrożeniu niczego nie cofa sam, tylko pyta Ciebie (HOM-1990). Samo `app-deploy` pomija zrzut, więc go tu nie używamy. Poza manifestem: `.env`, `eb-private.pem`, `sekrety/`, `importer/`, `stan/` i dane.

## Wdrożenie od zera

1. `/opt/firefly` z właścicielem 1000 (z `pve`: `pct exec 101 -- install -d -o 1000 -g 1000 /opt/firefly`).
2. Skopiuj `docker-compose.yml`, `cron.py`, `eb_sync.py`, `dokumenty.py`, `kredyty.py`, `loans_page.py`, `summary.py`, `paragony.py`, `paragony.js`, `settlements.js`, `countdown.js`, `split_engine.py`, `statement.py`, `reconciliation.py`, `nakladka/`, `ts-config/serve.json`. Załóż katalogi jako użytkownik 1000, zanim ruszy `docker compose up`: `mkdir -p pgdata importer/eb/run ts-state stan/nakladka stan/paragony stan/loans/page /opt/pub/firefly` (755) i `mkdir -m 700 -p importer/eb/base`, a potem `chmod 700 stan/loans`: w nim leży `terms.json`, a `nakladka` dostaje tylko podkatalog `page` (755, `notes.txt` 644). Gdy brakuje pliku `eb_sync.py` albo katalogu `stan`, Docker tworzy je sam jako katalogi `root` i `bank-sync` nie działa (ten sam błąd co przy `eb-private.pem`).
3. `.env` (600) według `.env.example`, w tym `FIREFLY_AUTOIMPORT_SECRET`; `docker compose up -d`.
4. Zarejestruj pierwsze konto, ustaw PLN jako walutę główną, wystaw tokeny i wpisz je do obu plików `.env`.
5. Banki: właściciel podłącza każdy bank w importerze, `bank-sync` zapisuje definicję sam przy następnym przebiegu (sekcja „Dzienne pobieranie z banków”). Bez definicji `bank-sync` działa i nic nie pobiera.

Test 2026-11-11: `/health` Firefly III zwraca 200 (importer nie ma już portu w LAN, jego stan pokazuje `docker compose ps`), API `/api/v1/about` odpowiada z tokenem, waluta główna PLN.

<a id="finanse-domowe"></a>

## Finanse domowe: opis dla właściciela

Firefly III zbiera w jednym miejscu wszystkie konta i wydatki ([projekt „Finanse domowe”](https://linear.app/pawel-linkshell-homelab/project/finanse-domowe-41163a232ca6)).

| Co | Adres |
|---|---|
| Firefly III | [http://192.168.51.12:8100](http://192.168.51.12:8100) |
| Import (Data Importer) | [https://finanse.tail5ef6d5.ts.net:8443](https://finanse.tail5ef6d5.ts.net:8443), tylko przez Tailscale |
| Rozliczenia z partnerką (Spliit) | [https://lab.home:8120](https://lab.home:8120) · [https://rozliczenia.tail5ef6d5.ts.net](https://rozliczenia.tail5ef6d5.ts.net) |

Logujesz się swoim adresem e-mail. Hasło startowe i jego zmiana: sekcja [Pierwsze logowanie](#pierwsze-logowanie-ty).

### Skąd biorą się dane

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
| Kredyt hipoteczny i raty 0% (Ikano, Alior, Santander Consumer, BNP Paribas) | zobowiązania w Firefly III; raty widać na kontach | — | opis: [Finanse: kredyty i raty](#kredyty-i-raty) |
| Curve | nie importujemy | — | konto zamknięte, bez eksportu; obciążenia widać na kartach PKO |

Historię wczytały skrypty ([HOM-151](https://linear.app/pawel-linkshell-homelab/issue/HOM-151)). Wyciąg CSV pobieraj raz w miesiącu, dopóki bank nie jest podłączony przez Enable Banking. Podłączone banki pobierają się same, opis niżej, w sekcji „Codzienne pobieranie z banków”.

### Codzienne pobieranie z banków

Banki podłączone przez Enable Banking pobierają się same, codziennie o 05:30 ([HOM-150](https://linear.app/pawel-linkshell-homelab/issue/HOM-150)). Nic nie klikasz.

- Każde pobranie obejmuje ostatnie 7 dni. Transakcje, które już są w Firefly III, importer pomija po identyfikatorze z banku, więc nic się nie dubluje, a dzień przerwy nie tworzy luki.
- Każdy bank ma swój pierwszy dzień pobierania. Wcześniejsza historia pochodzi z wyciągów: Revolut, PayPal i VeloBank od 11.11.2026, ING od 12.11.2026.
- Płatność PayPal w obcej walucie bank oddaje tylko w tej walucie. Po pobraniu wpis dostaje kwotę w PLN po średnim kursie NBP z dnia płatności, kwotę w walucie obcej i tag `kurs-szacowany`. Dokładną kwotę z przewalutowania PayPal wpisuje dopiero import raportu aktywności CSV.
- Transakcje oczekujące (jeszcze nie zaksięgowane w banku) nie są pobierane.
- Przelew między dwoma własnymi kontami przychodzi z obu banków: wydatek w jednym, wpływ w drugim (np. doładowanie Revoluta kartą PKO). Po każdym pobraniu takie pary stają się jednym przelewem ([HOM-545](https://linear.app/pawel-linkshell-homelab/issue/HOM-545)). Para to ta sama kwota, najwyżej 3 dni różnicy i nazwa drugiego banku albo cyfry jego konta w opisie (np. „Revolut” na karcie, „\*1692” w Revolucie). Wydatek staje się przelewem, a wpływ jest usuwany. Gdy bank pobierze go ponownie, znów znika i nie liczy się jako nowa transakcja. Kilka pasujących kandydatów bez jednoznacznej kolejności nie jest łączonych, tylko wypisanych w logu `bank-sync` jako „NIEPEWNE”. Ruchy do kieszeni Revoluta („To PLN Subskrybcje”, HOM-628) mają wspólny identyfikator banku z wpisem na koncie oszczędności. Do 7.12.2026 importer zostawiał tylko wypłatę z PLN, od 8.12 zapisuje obie nogi. Ten sam krok zamienia taką wypłatę (od pierwszego dnia banku) na przelew na jedyne konto tego banku z „oszczędności” w nazwie i usuwa wpływ z tym samym id banku ([HOM-1928](https://linear.app/pawel-linkshell-homelab/issue/HOM-1928)).
- Bank pozwala pobrać dane bez Twojego udziału tylko kilka razy na dobę (zwykle 4). Dlatego pobieranie jest raz dziennie, a nie co godzinę.

#### Gdzie widać stan

Na Homepage stan pokazuje ogólny kafelek „Stan modułów”, część „Finanse” ([HOM-1993](https://linear.app/pawel-linkshell-homelab/issue/HOM-1993)). Panel otwiera się bez logowania do Firefly III, więc nie ma tam kwot, nazw kont ani nazw kredytów. Kontener `dokumenty` (wątek `summary.py`) co 5 minut zapisuje `/opt/pub/firefly/summary.json`, a stos `metryki` przekazuje go panelowi.

| Wiersz | Co oznacza |
|---|---|
| Banki | ile banków pobrało się poprawnie, a ile z błędem (z nazwą banku); „❌ dane z …”, gdy pobierania nie było od 26 godzin |
| Nowe transakcje | ile przyszło przy ostatnim pobraniu |
| Zgody banków | najbliższa data końca zgody; ⚠️ na 14 dni przed końcem, ❌ po terminie, z nazwą banku |
| Salda | czy saldo w Firefly III zgadza się z bankiem; przy różnicy ⚠️ i nazwa banku, bez kwoty |
| Kopie historii | tylko gdy jest coś do sprawdzenia: liczba niepewnych kopii |
| Kredyty, Następna rata, Umowy | liczba aktywnych i zaległych rat, data najbliższej raty, ile umów brakuje w Paperlessie |
| Spliit, Wydatki | rozliczone albo do rozliczenia, liczba wydatków |

Każdy wiersz musi pasować do wzoru z `ROWS` w `summary.py`. Jeśli nie pasuje (np. trafiłaby do niego kwota), plik ma sam błąd, a kafelek ❌. Test: `python3 .ai/modules/firefly/kod/test_summary.py`.

Kwoty są za logowaniem: salda kont w [Firefly III](http://192.168.51.12:8100), kredyty na [stronie „Kredyty i pożyczki”](http://192.168.51.12:8100/homelab/loans/), rozliczenia w [Spliit](https://lab.home:8120).

Zgoda banku jest ważna 89 dni.

#### Odnowienie zgody albo nowy bank (Ty)

1. Włącz Tailscale i otwórz [Import](https://finanse.tail5ef6d5.ts.net:8443). Bank odsyła przeglądarkę na adres HTTPS, dlatego nie da się tego zrobić spoza Tailscale.
2. Wybierz **Enable Banking**, bank, zaloguj się w banku i potwierdź dostęp.
3. Przypisz rachunki banku do kont w Firefly III i dokończ import.
4. Nic więcej. Najbliższe dzienne pobieranie (5:30) samo zapisuje zgodę: przy odnowieniu zostaje dotychczasowy pierwszy dzień, nowy bank zaczyna dzień po końcu historii z wyciągu. Wiersz „Zgody banków” na kafelku „Stan modułów” liczy nową datę po tym przebiegu.

Import w importerze sięga 90 dni wstecz, więc płatności sprzed pierwszego dnia przychodzą drugi raz, obok historii z wyciągu. Dzienne pobieranie samo usuwa takie kopie, gdy na tym samym koncie jest wpis z wyciągu z tą samą kwotą najwyżej 3 dni dalej ([HOM-603](https://linear.app/pawel-linkshell-homelab/issue/HOM-603)). Płatność, której wyciąg nie miał, zostaje. Przypadki niejednoznaczne (np. dwie kawy po 12 zł, a kopia jedna) zostają bez zmian i trafiają do logu. Szczegóły: sekcja [Dzienne pobieranie z banków](#dzienne-pobieranie-z-banków). Wcześniej trzeba było to robić ręcznie: w Erste 79 duplikatów, w Alior 19.

Każdego dnia po pobraniu saldo każdego konta w Firefly III jest porównywane z saldem, które podaje bank ([HOM-605](https://linear.app/pawel-linkshell-homelab/issue/HOM-605)). Wiersz „Salda” na kafelku „Stan modułów” mówi „zgodne z bankami” albo ⚠️ z nazwą banku; różnica trafia też do „Do zrobienia dla mnie”. Kwota różnicy jest w `stan/eb-sync.json` (pole `salda`). Zgodne saldo oznacza, że w Firefly nie brakuje transakcji i nie ma duplikatów, bez względu na przyczynę. Przy karcie kredytowej bank podaje zadłużenie jako kwotę dodatnią (a saldo dostępne to limit minus zadłużenie), a Firefly III trzyma je jako ujemne; porównanie uwzględnia ten znak i pomija saldo dostępne.

#### Dostęp do importera

Data Importer nie ma własnego logowania i działa z Twoim tokenem Firefly III. Dlatego nie ma portu w sieci domowej: otwiera się tylko przez Tailscale (`https://finanse.tail5ef6d5.ts.net:8443`), czyli z urządzeń zalogowanych do Twojej sieci Tailscale. Firefly III dalej działa w domu pod `http://192.168.51.12:8100`.

### Import wyciągu CSV

1. W banku pobierz historię rachunku jako CSV.
2. Włącz Tailscale i otwórz [Import](https://finanse.tail5ef6d5.ts.net:8443), wybierz **Importuj plik**, wskaż plik.
3. Przy pierwszym pliku z danego banku przypisz kolumny (data, kwota, opis, kontrahent) i konto. Zapisz konfigurację: następny plik z tego banku importuje się bez pytań.
4. Importer pomija transakcje, które już są w Firefly III, więc okresy wyciągów mogą się nakładać.

Przelew między własnymi kontami oznacz jako **transfer**, inaczej policzy się jako wydatek i przychód.

### Import historii z wyciągów (skrypty)

Importer w przeglądarce nie radzi sobie z tysiącami transakcji naraz, dlatego pełną historię wczytują skrypty z [`.ai/modules/firefly/kod/finanse`](finanse). Każdy czyta wyciąg pobrany z banku, zapisuje transakcje przez API Firefly III i na końcu porównuje saldo konta z wyciągiem.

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

### Kategorie i tagi

Każdy wydatek dostaje kategorię z reguł Firefly III (grupa reguł „Kategorie i tagi”). Reguły działają przy imporcie, więc nowe transakcje są skategoryzowane od razu. Wszystko dzieje się lokalnie, bez AI.

Źródłem reguł jest tabela w [`.ai/modules/firefly/kod/finanse/kategorie.py`](finanse/kategorie.py): kategoria i lista wzorców odbiorcy albo opisu.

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

#### Reguły z pliku lokalnego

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

### Wspólne wydatki i rozliczenia z partnerką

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

### Miesięczny widok przepływów

Skrypt [`.ai/modules/firefly/kod/finanse/przeplywy.py`](finanse/przeplywy.py) pokazuje dla jednego miesiąca, skąd przyszły pieniądze i na co poszły. Czyta dane z Firefly III (tylko odczyt), niczego nie zapisuje i nie łączy się z internetem.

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
- „Raty i kredyty” to spłaty [zobowiązań](#kredyty-i-raty) (kapitał) oraz kategoria „Kredyty i raty” (odsetki, opłaty). Nie wchodzą do zwykłych wydatków.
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

### Paragony: pozycje i kategorie produktów

Projekt [HOM-149](https://linear.app/pawel-linkshell-homelab/issue/HOM-149). Etap 1 ([HOM-158](https://linear.app/pawel-linkshell-homelab/issue/HOM-158)): ręczny odczyt jednego paragonu skryptem. Etap 2 ([HOM-331](https://linear.app/pawel-linkshell-homelab/issue/HOM-331)): automat, który sam czyta nowe zdjęcia paragonów i zapisuje pozycje. Etap 4 ([HOM-332](https://linear.app/pawel-linkshell-homelab/issue/HOM-332)): podział pozycji z partnerką i wysyłka do Spliit, niżej. Kolejny etap: widok miesięczny (etap 3).

Jak dodać paragon: w aplikacji Paperlessa na iPhonie **+** → **Skanuj** ([Dokumenty: jak dodawać](../../paperless/kod/README.md#dokumenty)). Oryginał zostaje w Paperlessie. Resztę robi automat.

Paragony i rachunki z poczty (Bolt, Uber, Enea) trafiają do Paperlessa same, a transakcja w Firefly III dostaje odnośnik do dokumentu: [Finanse: paragony z poczty](#paragony-i-rachunki-z-poczty). Automat paragonów ich nie czyta.

#### Automat paragonów (etap 2)

Działa w usłudze `terminy` Paperlessa (CT 101, `/opt/paperless`), co 10 minut. Plik [`.ai/modules/paperless/kod/terminy/paragony_krok.py`](../../paperless/kod/terminy/paragony_krok.py).

1. Bierze dokumenty dodane w ostatnich 60 dniach: typu „Rachunek/paragon” oraz bez typu, jeśli tekst OCR ma „paragon fiskalny”, „PTU” albo „niefiskalny” albo jest fakturą sprzedaży ze sklepu („faktura” blisko „data sprzedaży”, np. faktura do paragonu z Biedronki). Pomija dokumenty z poczty (tag `poczta`).
2. Robi z dokumentu obrazy w pełnej szerokości. Długi paragon idzie w kilku zachodzących na siebie kawałkach, żeby drobny druk był czytelny.
3. Daje obrazy do odczytu modelowi Claude (`sonnet`, subskrypcja usługi `terminy`, bez klucza API). Zdjęcie paragonu wychodzi więc do Anthropic (Twoja decyzja z 2026-11-11). Claude nie ma żadnych narzędzi, a odpowiedź jest sprawdzana z zamkniętym schematem, więc tekst na paragonie niczego nie zmieni. Jeden dokument to jedno wywołanie (także gdy jest na nim kilka paragonów) ze wspólnego limitu 30 dziennie; najwyżej 4 dokumenty na przebieg.
4. Zapisuje paragon i pozycje w bazie `/opt/paperless/stan/paragony/paragony.sqlite`, pod numerem dokumentu z Paperlessa (kolejny paragon z tego samego dokumentu: numer + n·1 000 000). Ponowny odczyt tego samego dokumentu zastępuje jego pozycje, nie dubluje ich.
5. W Paperlessie: typ „Rachunek/paragon” (gdy dokument nie miał typu), tag `paragon` i notatka z podsumowaniem: sklep, data, suma, ponumerowane pozycje z kategoriami i „Do sprawdzenia”, gdy coś się nie zgadza.
6. Wpisuje paragon na listę dla dopasowania z Firefly III (`kolejka.json` w tym samym katalogu). Usługa `dokumenty` w Firefly III szuka wydatku tak samo jak dla paragonów z poczty: [Finanse: paragony z poczty](#paragony-i-rachunki-z-poczty). Gdy znajdzie jeden, transakcja dostaje odnośnik do paragonu, a dokument w Paperlessie pole „Firefly” i tag `firefly`. Gdy pasuje kilka, paragon trafia na listę ręcznej decyzji. Paragon zapłacony gotówką bez wydatku w Firefly III nie jest błędem.

Kiedy paragon jest „do sprawdzenia” (zapisany mimo to): suma pozycji różni się od sumy paragonu, brakuje daty, sumy, sklepu albo pozycji, kwota pozycji jest nieczytelna, data jest z przyszłości. Takie paragony z ostatnich dwóch dni są też w raporcie usługi `terminy` (linia 🧾). Kafelek „Paragony” na Homepage (grupa „Budżet i rozliczenia”) otwiera stronę i sprawdza, czy działa; liczby paragonów i nieudane kroki pokazuje kafelek „Stan modułów”.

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
| `paragony` | jeden wiersz na dokument (`dokument` = numer w Paperlessie): `sklep`, `data`, `godzina`, `suma_gr`, `waluta`, `platnosc` (karta, gotówka, BLIK, przelew, inna, nieznana), `card_last4` (4 ostatnie cyfry karty, gdy są na paragonie), `suma_pozycji_gr`, `do_sprawdzenia`, `powody`, `firefly_status`, `firefly_tx` (numer transakcji w Firefly III) |
| `pozycje` | pozycje paragonu (`dokument`, `nr`): `nazwa`, `klucz` (nazwa bez wielkości liter i polskich znaków), `ilosc`, `jednostka`, `cena_jedn_gr`, `wartosc_gr`, `rabat_gr`, `kwota_gr` (po rabacie), `kategoria`, `kategoria_zrodlo` (`odczyt`, `slownik`, `wlasciciel`) |
| `slownik` | `klucz` → `kategoria`, `zrodlo` (`odczyt` albo `wlasciciel`) |
| `poprawki` | notatki z poprawkami, już obsłużone |

Etap 3 (widok miesięczny) i etap 4 (podział z partnerką) czytają tę bazę tylko do odczytu.

Automat zapisuje też zdjęcie każdego paragonu (strona, na której jest paragon, JPEG o szerokości 1000 px) w `/opt/paperless/stan/paragony/zdjecia/<klucz paragonu>.jpg`, najwyżej 6 na przebieg. Z nich korzysta etap 4.

#### Podział z partnerką w Spliit (etap 4)

Strona **Paragony**: w domu [http://192.168.51.12:8100/homelab/paragony/](http://192.168.51.12:8100/homelab/paragony/), poza domem [https://finanse.tail5ef6d5.ts.net/homelab/paragony/](https://finanse.tail5ef6d5.ts.net/homelab/paragony/); prowadzi tam kafelek „Paragony” na Homepage. Strona jest częścią Firefly III: wymaga zalogowania do Firefly, więc widzisz ją tylko Ty.

Jak podzielić paragon:

1. Zeskanuj paragon w Paperlessie jak zwykle. Po kilku minutach (automat działa co 10 minut) paragon jest na liście, ze zdjęciem.
2. Otwórz paragon z listy. Obok zdjęcia są pozycje, przy każdej trzy przyciski: **wspólne**, **tylko ja**, **tylko partnerka**.
3. Ustaw wybór przy pozycjach, które nie są wspólne. Na dole strona od razu liczy, ile płaci partnerka.
   - Kaucja za opakowania jest domyślnie **oddane (poza podziałem)**: nie dzieli się, bo wraca do Ciebie. Opakowanie zatrzymane? Wybierz przy nim, dla kogo jest.
   - **Korekta** pod pozycjami: kwota w złotych (np. `-2,50`) i opis. Zmienia kwotę do rozliczenia, strona od razu ją przelicza.
   - Paragon mówi „gotówka”, a jest połączony z transakcją z konta? Strona pokazuje to na pomarańczowo; wybierz **gotówka** albo **płatność z konta**. Bez wyboru **Do Spliit** odmówi.
   - „Kwota w Firefly i na paragonie się różni”? Do 1,00 różnicy strona sama bierze kwotę z banku i nic nie musisz robić. Przy większej (na liście: „do decyzji”) wybierz **z banku** albo **z paragonu**. Bez wyboru **Do Spliit** odmówi.
   - **Kto zapłacił?** Strona zaznacza podpowiedź i pisze, z czego wynika. Zgadza się? Nic nie klikaj, wysłanie ją potwierdza. Nic nie jest zaznaczone? Wybierz **ja** albo partnerkę.
4. Kliknij **Do Spliit**. Wydatek pojawia się w grupie Spliit z partnerką: tytuł „sklep data”, kwota do rozliczenia (z kaucją i korektą w notatce), podział według kwot, osoba, która zapłaciła, lista pozycji w notatce i zdjęcie paragonu.
   - Paragon ma ⚠ (do sprawdzenia)? Strona pokaże powód i zapyta, czy wysłać mimo to. Bez Twojej zgody nic nie trafi do Spliit.
   - „Możliwy duplikat”? Otwórz link do drugiego paragonu i porównaj zdjęcia. Ten sam zakup: usuń zbędny dokument w Paperless (a jego wydatek w Spliit, jeśli już tam jest). Dwa różne zakupy: kliknij **To osobne zakupy**. Jeśli oba paragony są w jednym PDF, nie usuwaj dokumentu, tylko wyślij jeden z nich.
5. Pomyłka? Zmień wybór i kliknij **Popraw w Spliit**. Strona poprawia ten sam wydatek, nie dodaje drugiego.
   - Ktoś zmienił ten wydatek w Spliit? Strona pokaże, co wysłano, co jest teraz i co strona chce wysłać. Wybierz **Przyjmij zmianę** albo **Nadpisz w Spliit**. Bez wyboru nic się nie zmienia.
6. Widzisz przy wysłanym paragonie „kwota z banku czeka”? Kliknij **Popraw w Spliit**, a wydatek dostanie kwotę ściągniętą z konta zamiast sumy z paragonu albo kwoty wyliczonej po kursie NBP.

Zasady:

- Nowy produkt jest domyślnie wspólny. Produkt, który już był, dostaje Twój ostatni wybór dla tej samej nazwy. **Zapisz wybór** zapamiętuje wybory bez wysyłania.
- Wspólne pozycje dzielą się po połowie. Rabat na cały paragon (np. kupon) i różnica między sumą pozycji a sumą paragonu dzielą się proporcjonalnie do pozycji każdego z Was.
- Kwoty liczone są w groszach. Udział osoby, która nie płaciła, jest zaokrąglany w dół, więc grosz z zaokrąglenia zostaje u płacącego.
- Paragon z udziałem partnerki dostaje w Firefly III tag `wspólne z partnerką` na połączonej transakcji (od razu albo do 10 minut po połączeniu paragonu z transakcją). Z tego tagu korzysta raport „Wspólne wydatki według kategorii”.
- Partnerka widzi wydatek i zdjęcie paragonu w Spliit ([https://rozliczenia.tail5ef6d5.ts.net](https://rozliczenia.tail5ef6d5.ts.net), przez Tailscale). Strony Paragony nie widzi.
- Co godzinę strona sprawdza w osobnej grupie testowej, czy Spliit dalej przyjmuje wydatki tak samo (po aktualizacji Spliit). Wynik widać w Gatusie („Paragony → Spliit”). Czerwony = wysyłka do Spliit może nie działać.

#### Nocne uzgodnienie

Raz dziennie po 06:00 (po pobraniu banków) kontener `paragony` uruchamia [`reconciliation.py`](reconciliation.py) ([HOM-1233](https://linear.app/pawel-linkshell-homelab/issue/HOM-1233)). Skrypt sprawdza każdy paragon wysłany do Spliit:

- czy wydatek w Spliit ma kwotę, płatnika i podział takie, jak wysłała strona (albo takie, jak przyjęte przyciskiem **Przyjmij zmianę**),
- czy paragon nie zmienił się po wysyłce (nowy odczyt, wybór zapisany bez wysłania); przy obcej walucie porównuje tylko sumę w tej walucie,
- czy połączona transakcja nadal jest w Firefly i czy jej kwota nie czeka na Twoją decyzję („Do decyzji”). Różnicy, którą już rozstrzygnąłeś, albo kwoty przyjętej ze Spliit nie zgłasza.

Sprawdza też wpłaty ze strony **Rozliczenia**: zgłasza niedokończone oraz zmienione lub usunięte w Spliit ([HOM-2099](https://linear.app/pawel-linkshell-homelab/issue/HOM-2099)).

Skrypt tylko czyta: niczego nie zmienia w Spliit ani w Firefly. Różnice z odnośnikami widzisz nad listą paragonów, a w stopce dziennego raportu poczty na telefonie jest jedna linia „🔁 Paragony: …” bez kwot. Różnicę usuwasz na stronie paragonu: **Popraw w Spliit**, a potem **Przyjmij zmianę** albo **Nadpisz w Spliit**.

„Brak świeżego uzgodnienia” znaczy, że od 36 godzin żadne uzgodnienie nie doszło do końca (np. Spliit nie odpowiadał). Powód jest w logu kontenera, a uzgodnienie możesz uruchomić sam w CT 101:

```bash
cd /opt/firefly && docker compose exec paragony python /app/reconciliation.py
```

Wynik zostaje w CT 101, w `stan/paragony/reconciliation.json`.

#### Spliit na panelu

Kontener `paragony` co 5 minut czyta każdą grupę Spliit z pliku `/opt/firefly/sekrety/spliit` (`grupa=`, kolejne grupy w `grupy=` po przecinku; grupy testowej `test=` nie) i zapisuje sumę wydatków, udziały i saldo do `stan/paragony/spliit.json` ([HOM-541](https://linear.app/pawel-linkshell-homelab/issue/HOM-541)). Ten plik zostaje w CT 101. Panel dostaje tylko „rozliczone” albo „do rozliczenia” i liczbę wydatków ([HOM-1993](https://linear.app/pawel-linkshell-homelab/issue/HOM-1993)), a kafelek „Rozliczenia (Spliit)” jest odnośnikiem do Spliit. Kwoty zobaczysz w Spliit.

#### Podsumowanie miesiąca (etap 3)

Na liście paragonów kliknij **Podsumowanie miesiąca →** (w domu [http://192.168.51.12:8100/homelab/paragony/miesiac](http://192.168.51.12:8100/homelab/paragony/miesiac)). Strona pokazuje bieżący miesiąc (albo ostatni z paragonami), a u góry są odnośniki do poprzednich miesięcy. Dla wybranego miesiąca widzisz:

- liczbę paragonów, ich sumę i część partnerki z paragonów wysłanych do Spliit,
- wydatki według kategorii produktów z udziałem w procentach (rabaty na cały paragon jako osobna, ujemna pozycja),
- sklepy: ile paragonów i za ile,
- 15 najczęściej kupowanych produktów (ile razy i za ile; ten sam produkt pod tą samą nazwą).

Paragon liczy się do miesiąca z daty na paragonie; gdy daty nie odczytano, do miesiąca odczytu.

Dla partnerki (iPhone z Tailscale, dostęp tylko do węzła `rozliczenia`):

1. Włącz Tailscale.
2. Otwórz grupę w Spliit: [https://rozliczenia.tail5ef6d5.ts.net](https://rozliczenia.tail5ef6d5.ts.net) (link do grupy z zakładek albo ostatnio otwieranych grup).
3. Wydatek z paragonu ma tytuł „sklep data”. Po otwarciu widać: ile przypada na Ciebie, zdjęcie paragonu (dotknij, żeby powiększyć) i w notatce listę pozycji: wspólne (po połowie), tylko Twoje i tylko płacącego.
4. Coś się nie zgadza? Daj znać płacącemu, która pozycja. Nie poprawiaj kwot w Spliit: następne wysłanie paragonu ze strony Paragony nadpisze wydatek.

Szczegóły techniczne: sekcja [Paragony → Spliit](#paragony--spliit-hom-332).

#### Ręczny odczyt (etap 1)

Skrypt [`.ai/modules/firefly/kod/finanse/paragony.py`](finanse/paragony.py) czyta jeden paragon i pokazuje, co zostało kupione. Niczego nie zapisuje. Reguły odczytu i lista kategorii są wspólne z automatem (`.ai/modules/paperless/kod/terminy/paragon_odczyt.py`).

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

`--dokument` to numer dokumentu z adresu w Paperlessie. Skrypt pobiera go przez [bramkę podglądu](../../../platform/engine/bramka/kod/README.md#bramka-podglądu-dla-agentów) (`:8202`, token agenta `~/.config/homelab/bramka-token`, HOM-247). `PAPERLESS_TOKEN` (token użytkownika Paperlessa z prawem odczytu) przełącza na sam Paperless pod `PAPERLESS_URL`, np. poza CT 103; `FIREFLY_TOKEN` to osobisty token dostępu z Firefly III (skrypt wysyła tylko zapytania odczytu). Bez `FIREFLY_TOKEN` albo z `--bez-firefly` skrypt pomija szukanie transakcji. `--model` zmienia model (domyślnie `sonnet`). Wynik zawiera prawdziwe zakupy, więc zapisuj go poza repo.

Wynik to JSON:

| Pole | Znaczenie |
|---|---|
| `paragon` | sklep, data, godzina, suma, waluta, sposób płatności, `pozycje`, `uwagi` czytnika |
| `suma_pozycji` | suma wartości pozycji po rabatach |
| `do_sprawdzenia`, `powody` | `true`, gdy suma pozycji różni się od sumy paragonu, brakuje daty, sumy, sklepu albo pozycji, dokument nie jest paragonem albo nie ma jednej pasującej transakcji |
| `transakcja`, `dopasowanie`, `kandydaci` | wybrany wydatek z Firefly III (numer, data, konto, kategoria), uzasadnienie i wszystkie wydatki o tej kwocie |

Kategorie produktów (zamknięta lista): pieczywo · nabiał i jaja · mięso i wędliny · ryby · owoce i warzywa · produkty sypkie i przetwory · mrożonki · dania gotowe · słodycze i przekąski · napoje · kawa i herbata · alkohol · tytoń · chemia domowa · kosmetyki i higiena · leki i zdrowie · dziecko · zwierzęta · dom i wyposażenie · odzież i obuwie · elektronika · paliwo i auto · gastronomia · usługi · kaucja i opakowania · rabaty i kupony · inne. Rabat do konkretnego produktu jest w polu `rabat` tej pozycji; kupon na cały paragon to osobna pozycja z ujemną wartością.

Próba 2026-11-12: testowy obraz paragonu (wygenerowany, nie zdjęcie; 5 pozycji, towar na wagę, rabat; kwota i data wzięte z prawdziwego zakupu) odczytany bez błędu, suma pozycji równa sumie paragonu, wskazany właściwy wydatek w Firefly III. Dokument z Paperlessa, który nie był paragonem, został odrzucony. Skuteczność na prawdziwych zdjęciach sprawdzimy na Twoich paragonach.

### Rozliczenia z partnerką (Spliit)

Spliit zastępuje Settle Up: zapisujecie w nim wspólne wydatki, a aplikacja liczy, kto komu ile jest winien. Opis techniczny: [`.ai/modules/spliit/kod`](../../spliit/kod/README.md).

**Zasada:** podział kosztów ustala Spliit, a nie Firefly III. Udział partnerki w kosztach mieszkania nie jest nigdzie wpisany jako stała kwota. Wynika z wydatków zapisanych w grupie. Firefly III tylko rozpoznaje jej przelewy po nadawcy ([HOM-148](https://linear.app/pawel-linkshell-homelab/issue/HOM-148)).

#### Pierwsze uruchomienie

1. Zaloguj węzeł Tailscale i udostępnij go partnerce: [`.ai/modules/spliit/kod/README.md`](../../spliit/kod/README.md), sekcja „Tailscale (Ty)”.
2. Otwórz Spliit i wybierz **Utwórz grupę**: nazwa, waluta PLN, dwoje uczestników.
3. Wyślij partnerce adres grupy w wersji `https://rozliczenia.tail5ef6d5.ts.net/groups/…`. Adres działa jak hasło: kto go zna i ma dostęp do serwera, widzi grupę.
4. Oboje: przy pierwszym otwarciu odpowiedzcie na pytanie „Kim jesteś?” i dodajcie stronę do ekranu początkowego telefonu.

#### Mieszkanie i stałe koszty

Koszty mieszkania wpisz jako zwykły wydatek cykliczny: **Dodaj wydatek**, kwota miesięczna, pole „Opłacone przez”: Ty, podział według ustaleń (po równo, procentowo, udziałami albo kwotowo), pole „Powtarzalność wydatku”: **Co miesiąc**. Spliit dopisuje go co miesiąc, a saldo partnerki rośnie o jej część. Zmiana ustaleń to zmiana tego jednego wydatku.

#### Wyrównanie

Zakładka **Salda** pokazuje, kto komu ile jest winien, i proponuje zwroty. Po przelewie kliknij przy zwrocie **Zaznacz jako opłacone**. Przelew od partnerki pojawi się też w Firefly III po imporcie z banku.

Wpłatę gotówką albo przelewem, także część długu, możesz zapisać na stronie **Paragony → Rozliczenia** ([HOM-2099](https://linear.app/pawel-linkshell-homelab/issue/HOM-2099)):

1. Wybierz, kto płaci i jak, wpisz kwotę (do 100 000 zł) i dzień, a potem kliknij **Zapisz i wyślij do Spliit**.
2. Strona pokaże saldo przed wpłatą i po niej. Bez Twojej zgody nic nie idzie do Spliit, a gdy saldo zmieni się w międzyczasie, zapyta ponownie.
3. Po zapisie strona odczytuje zwrot ze Spliit i dopiero wtedy pokazuje „potwierdzone w Spliit”. Gdy odpowiedź się zgubi, kliknij jeszcze raz: drugi zwrot nie powstanie.

Lista **Wpłaty** pokazuje też zwroty wpisane ręcznie w Spliit. Przy wpłacie niedokończonej, zmienionej albo usuniętej w Spliit jest przycisk **Przyjmij stan ze Spliit**: poprawia tylko zapis na tej stronie, w Spliit niczego nie zmienia. Przelewu strona nie łączy z transakcją w Firefly III.

#### Zestawienie dla partnerki

Na tej samej stronie **Pobierz zestawienie** tworzy jeden plik HTML ze wszystkimi wpisami grupy i saldem po każdym z nich. Plik otwiera się bez internetu i bez dostępu do homelabu; nie ma w nim notatek, zdjęć ani odnośników. Strona odmawia, gdy saldo policzone z wpisów różni się od salda w Spliit.

Każdy wiersz ma skrót, który obejmuje też poprzedni skrót, więc plik po otwarciu sam wskazuje pierwszy zmieniony wiersz. Skrótem nie są objęte nazwy kolumn. Kto przeliczy wszystkie skróty od nowa, oszuka sprawdzenie w pliku, dlatego przy wątpliwościach porównaj **skrót końcowy** z listą na stronie **Rozliczenia**.

#### Czego Spliit nie robi

- Nie ma kont ani haseł. Chroni go to, że działa tylko w sieci domowej i w tailnecie, oraz losowy adres grupy.
- Nie przechowuje zdjęć paragonów (załączniki są wyłączone).
- Nie łączy się z bankami ani z Firefly III.

<a id="kredyty-i-raty"></a>

## Kredyty i raty

Wszystkie kredyty i raty są w Firefly III jako **zobowiązania** ([lista](http://192.168.51.12:8100/accounts/liabilities)). Saldo zobowiązania to kwota pozostała do spłaty; Firefly III odejmuje ją od wartości netto. Ogólny opis finansów: [Finanse domowe](#finanse-domowe).

To repo nie zawiera kwot, dat, numerów umów ani warunków ([HOM-1993](https://linear.app/pawel-linkshell-homelab/issue/HOM-1993)). Są za logowaniem do Firefly III, na [stronie „Kredyty i pożyczki”](http://192.168.51.12:8100/homelab/loans/). Dawny opis z tej strony (spłacone kredyty, historia hipoteki, linki do dokumentów) jest bez zmian w [notatkach](http://192.168.51.12:8100/homelab/loans/page/notes.txt), też za logowaniem.

### Jak to działa w Firefly III

- Zobowiązanie ma saldo początkowe równe kwocie kredytu. Każda rata to wypłata z konta na zobowiązanie, więc saldo maleje.
- Przy ratach 0% bank zapłacił sklepowi, więc zakupu nie ma na żadnym koncie. Wydatkiem są raty.
- Ratę hipoteki bank pobiera dwiema operacjami. Kapitał zmniejsza zobowiązanie, odsetki są wydatkiem.
- Nowe raty trafiają na zobowiązanie same: reguła subskrypcji rozpoznaje numer umowy w opisie przelewu.
- Nowy kredyt: załóż zobowiązanie (kwota, data, numer umowy w notatce), dodaj subskrypcję (data = pierwsza rata, data końca, notatka „Od … do …”) i regułę z numerem umowy, dopisz warunki w pliku na hoście ([niżej](#warunki-umów)).
- Po ostatniej racie: ustaw zobowiązanie i jego subskrypcję jako nieaktywne i dopisz datę spłaty w notatce zobowiązania. Kredyt znika ze strony sam.

### Subskrypcje, zlecenia stałe i przelewy własne

Stałe opłaty (raty, prąd, woda, internet, czynsz, ogrzewanie, podatki, ubezpieczenia) są w Firefly III jako [subskrypcje](http://192.168.51.12:8100/bills).

- **Od kiedy i do kiedy:** pierwsza linia notatki subskrypcji, np. „Od … do … (ostatnia rata).” albo „Od …, bezterminowo.”. Druga linia: dzień płatności i co bank robi w dzień wolny.
- **Data subskrypcji** w Firefly III to pierwsza płatność zlecenia. Wyjątek: czynsz i fundusz remontowy mają 5. zamiast 7. dnia, bo Alior płaci je w dzień wolny wcześniej, a Firefly III nie zna dni wolnych i pokazałby opłacony miesiąc jako nieopłacony.
- **Data końca** jest ustawiona tylko przy ratach. Firefly III używa jej do przypomnień, ale dalej pokazuje kolejne terminy. Po ostatniej racie ustaw subskrypcję jako nieaktywną.
- **Przelewy własne** między bankami są [transakcjami cyklicznymi](http://192.168.51.12:8100/recurring) z harmonogramem i obsługą weekendu. Są **nieaktywne celowo**: przelew przychodzi z banku, a aktywna transakcja cykliczna dodałaby go drugi raz.
- Transakcje łączy z subskrypcją reguła z grupy subskrypcji (numer umowy, odbiorca albo tytuł).

### Strona „Kredyty i pożyczki”

[Strona](http://192.168.51.12:8100/homelab/loans/) pokazuje każde **aktywne** zobowiązanie z Firefly III ([HOM-540](https://linear.app/pawel-linkshell-homelab/issue/HOM-540), [HOM-1993](https://linear.app/pawel-linkshell-homelab/issue/HOM-1993)). Otwiera ją kafelek „Kredyty i pożyczki” na Homepage. Otwiera się tylko na koncie właściciela, czyli tym z `FIREFLY_OWNER_EMAIL` w `/opt/firefly/.env`. Bez zalogowania przekierowuje na logowanie, a każde inne konto (także testowe `agent-e2e`) dostaje 403. Pusta albo brakująca zmienna zamyka stronę dla wszystkich. Kto jest zalogowany, sprawdza kontener `paragony` (`/loans-auth`, `loans_page.owner_check`): pyta Firefly III o użytkownika sesji przez `/api/v1/about/user`, z ciasteczkiem sesji i bez tokenu. Kontener `dokumenty` co 30 minut czyta Firefly III (tylko odczyt) i Paperlessa (`kredyty.py` → `stan/kredyty.json`), dołącza warunki umów (`loans_page.py`) i zapisuje `stan/loans/page/data.json`. Pliki nie opuszczają CT 101.

- **Do spłaty** = saldo zobowiązania w Firefly III.
- **Rata** = kwota z subskrypcji ostatniej spłaconej raty (dla hipoteki przedział kwot z subskrypcji).
- **Pozostało** = kwota do spłaty podzielona przez ratę, w górę, i miesiąc ostatniej raty. Tylko przy subskrypcji z datą końca.
- **Następna rata i spłacono:** termin i kwota najbliższej raty (zaległa z ❌), ile spłacono z kwoty z umowy i ile rat zostało ([HOM-565](https://linear.app/pawel-linkshell-homelab/issue/HOM-565)).
- **Harmonogram rat** (rozwijany): raty opłacone z linkiem do transakcji, potem raty do końca kredytu. Status: ✅ opłacona, ❌ zaległa, ⏳ następna, · planowana. Przy hipotece rata to suma dwóch transakcji (kapitał i odsetki).
- **Szczegóły umowy** (rozwijane): dane z Firefly III i warunki spisane z umowy.
- **Ostatni wyciąg** = najnowszy dokument z Paperlessa z numerem umowy w tytule albo tekście, poza umowami, harmonogramami, aneksami i polisami.
- **Umowa dołącza się sama** ([HOM-557](https://linear.app/pawel-linkshell-homelab/issue/HOM-557)), gdy nazwa zobowiązania ma numer umowy (np. „Bank – raty (umowa 12345678)”): kontener szuka tego numeru w Paperlessie. Dokument o tytule z „umowa”, „harmonogram” albo „aneks” i pustym polu `Firefly` dostaje link do transakcji salda początkowego. Pola wpisanego ręcznie nic nie zmienia.
- **Jak dołączyć umowę ręcznie:** w Paperlessie w dokumencie umowy ustaw pole `Firefly` na link transakcji salda początkowego (otwiera go nazwa kredytu na stronie). W ciągu 30 minut strona pokaże umowę.
- Testy: `python3 .ai/modules/firefly/kod/test_kredyty.py` i `python3 .ai/modules/firefly/kod/test_loans_page.py`, na zmyślonych danych.

<a id="warunki-umów"></a>

#### Warunki umów (Ty)

Oprocentowanie, wcześniejsza spłata i inne warunki przepisane z umów są w jednym pliku na hoście: `/opt/firefly/stan/loans/terms.json` (właściciel 1000, prawa 600). Nie ma go w repo; kopię robi nocny vzdump CT 101. Klucz to numer zobowiązania w Firefly III (liczba z adresu jego strony), a `pozycje` to lista „etykieta, wartość, opcjonalny link”:

```json
{
  "123": {
    "nazwa": "Bank – raty",
    "zrodlo": [45],
    "pozycje": [["RRSO", "0%"], ["Wcześniejsza spłata", "bez opłat", "http://192.168.51.12:8000/documents/45/details"]]
  }
}
```

Zmiana, w CT 101 jako użytkownik 1000:

```bash
cp -p /opt/firefly/stan/loans/terms.json /opt/firefly/stan/loans/terms.json.bak
nano /opt/firefly/stan/loans/terms.json
python3 -m json.tool /opt/firefly/stan/loans/terms.json > /dev/null && echo OK
```

Strona pokaże zmianę w ciągu 30 minut. Kredyt bez wpisu albo uszkodzony plik daje ostrzeżenie na górze strony.

Agentom odczyt `stan/loans` i `stan/kredyty.json` blokują reguły bramki poleceń. To ochrona przed przypadkowym odczytem, a nie twarda izolacja: kto ma dostęp do Dockera w CT 101, ten może przeczytać te pliki.

<a id="paragony-i-rachunki-z-poczty"></a>

## Paragony i rachunki z poczty

Paragony i rachunki przychodzące mailem trafiają same do Paperlessa, a transakcja w Firefly III dostaje odnośnik do tego dokumentu ([HOM-171](https://linear.app/pawel-linkshell-homelab/issue/HOM-171)). Odnośnik jest w polu transakcji „External URL” (adres zewnętrzny); kliknięcie otwiera paragon w Paperlessie. Od [HOM-225](https://linear.app/pawel-linkshell-homelab/issue/HOM-225) dokument widać od razu: kolumna „Dokument” na listach transakcji, przycisk na stronie transakcji, filtr po tagu `paperless` i odnośnik zwrotny w Paperlessie (sekcja [Gdzie widać dokument](#gdzie-widać-dokument)). Od [HOM-237](https://linear.app/pawel-linkshell-homelab/issue/HOM-237) jedna transakcja może mieć kilka dokumentów: mail, PDF, skan paragonu (sekcja [Kilka dokumentów do jednej transakcji](#kilka-dokumentów-do-jednej-transakcji)).

### Odnośnik czy załącznik

| | Odnośnik (`external_url`) — **wybrany** | Załącznik w Firefly III |
|---|---|---|
| Gdzie leży plik | raz, w Paperlessie (OCR, wyszukiwanie, tagi, backup `documents-auto`) | drugi raz, w wolumenie `firefly_upload` |
| Uprawnienia | dopasowanie czyta Paperlessa i dopisuje tylko odnośnik zwrotny (pole „Firefly”, tag `firefly`) | dopasowanie musiałoby pobierać pliki i wysyłać je do Firefly |
| Zmiana zdania | odnośnik łatwo usunąć lub podmienić | trzeba usuwać pliki |
| Wada | link działa w domu (`192.168.51.12:8000`) albo przez Tailscale po zmianie hosta | — |

Odnośnik wystarcza, bo plik i tak żyje w Paperlessie. Załącznik w Firefly III przydałby się dopiero, gdyby Firefly miał działać bez Paperlessa.

### Jak to działa

1. **Odsiew poczty** (`poczta-odsiew`, co 10 min) rozpoznaje paragon lub rachunek **po adresie nadawcy i temacie**. Zapisuje go do `/mnt/crucial/dokumenty/consume/poczta/<etykieta>/`: PDF z załącznika albo, gdy go nie ma, cały mail jako `.eml`. Paperless nadaje tagi `poczta` i `paragon` albo `rachunki`. Odsiew zapisuje też kolejkę `/opt/poczta/stan/dokumenty/dokumenty.json`, w której jest tylko nazwa pliku, źródło, data, kwota, rodzaj i termin. Kolejka nie zawiera treści maila. Kontener poczty nie ma tokenu Paperlessa ani Firefly.
2. **Dopasowanie** (kontener `dokumenty` w stosie Firefly, co 30 min) czyta kolejkę, szuka dokumentu w Paperlessie po nazwie pliku (tylko odczyt, konto `dopasowanie`) i szuka wydatku w Firefly III. Gdy pasuje **dokładnie jedna** transakcja, wpisuje jej odnośnik. W pozostałych przypadkach dopisuje pozycję do listy do decyzji.

Przy pierwszym uruchomieniu odsiew przegląda archiwum od 1.01.2025.

### Gdzie widać dokument

| Gdzie | Co widać |
|---|---|
| Firefly, lista transakcji (konto, kategoria, wyszukiwanie) | kolumna **Dokument** zaraz po opisie; ikona otwiera dokument w Paperlessie w nowej karcie. Przy kilku dokumentach zamiast ikony jest ich liczba (np. „3 dokumenty”); otwiera najstarszy. Kliknięcie nagłówka „Dokument” pokazuje wszystkie transakcje z dokumentem |
| Firefly, strona transakcji | niebieska ramka nad szczegółami: przy jednym dokumencie przycisk **Dokument w Paperless**, przy kilku lista „data · rodzaj · tytuł” (rodzaj: e-mail, PDF, skan), od najstarszego. Bez dokumentu: szara podpowiedź, jak go dodać |
| Firefly, wyszukiwanie | `tag_is:paperless` — transakcje z dokumentem; `-tag_is:paperless` — bez dokumentu. Można łączyć, np. `tag_is:paperless category_is:Transport`. Działa też `has_any_external_url:true` |
| Paperless, dokument | pole **Firefly** z odnośnikiem do transakcji, tag `firefly` i pole **Ta sama transakcja** z pozostałymi dokumentami tej transakcji (klikalne) |
| Paperless, widok „Firefly: dokumenty z transakcją” | wszystkie dokumenty z transakcją, kolumna z odnośnikiem do Firefly |

Kolumnę i ramkę dodaje mała nakładka przed Firefly (kontener `nakladka`), bez zmian w samym Firefly. W domu odnośnik prowadzi do `http://192.168.51.12:8000`, przez Tailscale (`finanse.tail5ef6d5.ts.net`) do `https://docs.tail5ef6d5.ts.net`. Po aktualizacji Firefly, która zmieni wygląd stron, kolumna może zniknąć; transakcje i odnośniki zostają bez zmian, a filtr po tagu działa dalej.

### Kilka dokumentów do jednej transakcji

Do jednego zakupu bywa kilka dokumentów: mail z potwierdzeniem, faktura PDF, papierowy paragon. Łączy je Paperless, a Firefly tylko je pokazuje. Kluczem jest pole **Firefly** w dokumencie: wszystkie dokumenty z adresem tej samej transakcji należą do niej.

Jak dołączyć kolejny dokument (np. zeskanowany paragon):

1. W Firefly otwórz transakcję i skopiuj adres strony z paska przeglądarki (np. `http://192.168.51.12:8100/transactions/show/3210`; adres przez Tailscale `https://finanse.tail5ef6d5.ts.net/...` też działa).
2. W Paperlessie otwórz dokument, kliknij **Pola własne** (Custom fields) → **Firefly**, wklej adres i zapisz.
3. W ciągu 30 min:
   - transakcja w Firefly pokazuje wszystkie dokumenty (kolumna z liczbą, lista w ramce),
   - dokumenty w Paperlessie mają w polu **Ta sama transakcja** odnośniki do siebie nawzajem i tag `firefly`,
   - transakcja bez odnośnika dostaje odnośnik do najstarszego dokumentu i tag `paperless`.

Dokumenty jednej transakcji widać też w Paperlessie: widok „Firefly: dokumenty z transakcją” posortowany po polu „Firefly”, albo pole **Ta sama transakcja** w dowolnym z nich. Odnośniki w tym polu można też dopisywać ręcznie; Paperless sam dodaje odnośnik zwrotny.

Ograniczenia:

- Dokumenty dodane z Twojego konta (np. skan wrzucony ręcznie) są dla konta `dopasowanie` tylko do odczytu. Takiemu dokumentowi pole „Firefly” wpisujesz sam; odnośnik w „Ta sama transakcja” dostanie od pozostałych dokumentów, bo Paperless dopisuje go po obu stronach.
- Transakcja z podziałem (split) pokazuje dokumenty, ale nic się w niej nie zapisuje.
- Adres transakcji, której nie ma (usunięta, literówka), nic nie łączy; numery takich transakcji są w stanie (`sync.brak_transakcji`).
- Wpis z listy do decyzji, którego dokumentowi wpiszesz pole „Firefly”, znika z listy (status „połączono”).

Tag `paperless`, pole „Firefly” i tag `firefly` dopisuje ten sam kontener `dokumenty` co 30 min, także dla odnośników wpisanych ręcznie (lista do decyzji). Usunięcie odnośnika z transakcji **nie** usuwa ich samo: wtedy usuń tag `paperless` w transakcji oraz pole i tag w Paperlessie ręcznie.

### Źródła i reguły

| Źródło | Nadawca | Dopasowanie |
|---|---|---|
| Bolt | `receipts@bolt.eu`, `receipts-poland@bolt.eu` (przejazd, karnet) | ta sama kwota, transakcja od 2 dni przed do 5 dni po mailu; przy kilku: nazwa „bolt” w opisie, potem najbliższa data |
| Uber, Uber Eats, Uber One | `noreply@uber.com`, `uberone@uber.com` (przejazd, zamówienie, płatność) | jak Bolt |
| Enea, należność | `powiadomienia@ebok.enea.pl`, „Należność … wynosi X zł, z terminem płatności do dnia …” | ta sama kwota i „enea” w opisie, do 10 dni po terminie płatności; gdy żadnego wydatku z tą kwotą nie ma: ostatnia zaliczka „Opłata za prąd” z „enea” w opisie w ciągu 31 dni przed terminem (nie wcześniej niż 2 dni przed mailem) |
| Enea, rozliczenie | to samo, „Wynik rozliczenia … wynosi X zł” | pierwsza wpłata zaliczki „Opłata za prąd” po mailu (do 40 dni) |
| Przelewy24 | `no-reply@przelewy24.pl`, „Nowa transakcja płatnicza” i „Potwierdzenie” | jak Bolt; oba maile jednej płatności dają **jeden** dokument (numer `P24-…`) |
| Tpay | `noreply@tpay.com`, „Nowa transakcja płatnicza” i „Potwierdzenie transakcji” | jak Bolt; jeden dokument na numer `TR-…` |
| Curve | `support@imaginecurve.com`, „Curve Receipt: Purchase at …” (kwota w PLN) | jak Bolt, przy kilku: „crv” w opisie. „Updated Curve Receipt” (zmiana karty) to ten sam zakup, bez drugiego dokumentu |
| ZEC (ciepło) | `ebok@zec-service.com.pl`, „Wartość faktury brutto … Termin zapłaty …” | faktura jest płacona stałym zleceniem w stałej kwocie, z numerem odbiorcy w tytule: ostatnie takie zlecenie przed terminem, najwcześniej 10 dni przed mailem |
| Ikano (rata) | `obsluga.klienta@ikano.pl`, „Zestawienie operacji za …”, „Suma wpłat … wynosi X zł” | ta sama kwota i „ikano” w opisie, do 40 dni **przed** mailem (zestawienie przychodzi po spłacie) |

Raty Enei ([HOM-217](https://linear.app/pawel-linkshell-homelab/issue/HOM-217)): w styczniu Enea wysyła kilka faktur prognozowych naraz, każdą z innym terminem (dwie raty z tą samą kwotą to nie duplikaty). Nie płaci się ich osobnym przelewem: płaci je stałe zlecenie „Opłata za prąd” około 4. dnia miesiąca, w kwocie zaliczki, a różnicę wyrównuje rozliczenie. Dlatego rata dostaje zaliczkę z miesiąca swojego terminu. Bierze się zawsze ostatnią zaliczkę przed terminem; gdy ma już inny dokument (np. dwie raty z tym samym terminem), rata idzie do decyzji, a starsza zaliczka nie jest brana w zastępstwie.

Przejazd Bolt za 0,00 zł (opłacony karnetem) nie jest dokumentem. Mail Enea bez kwoty trafia do Paperlessa, ale bez dopasowania; tak samo zestawienie Ikano bez wpłat i zakup Curve w innej walucie niż PLN.

Ten sam zakup bywa opisany dwa razy: przejazd Bolt opłacony kartą Curve albo Traficar przez Przelewy24 kartą Curve. Transakcja dostaje wtedy jeden dokument (ten, który pierwszy pasował), a drugi zostaje w Paperlessie bez odnośnika i **nie** trafia na listę do decyzji (stan `inny-dokument`). Zakup Curve bez transakcji (karta, której nie ma w Firefly, np. Citi) też nie jest do decyzji (stan `bez-transakcji`).

Zdjęcia paragonów (skany z aplikacji Paperlessa) nie przychodzą z poczty: czyta je automat paragonów ([Finanse: paragony](#automat-paragonów-etap-2), [HOM-331](https://linear.app/pawel-linkshell-homelab/issue/HOM-331)) i wpisuje na osobną listę (źródło `skan`). Dopasowanie jak Bolt: ta sama kwota, od 2 dni przed zakupem do 5 dni po nim; przy kilku wydatkach nazwa sklepu z paragonu w opisie (bez polskich znaków), potem najbliższa data. Paragon zapłacony gotówką bez wydatku nie jest do decyzji (`bez-transakcji`). Gdy wydatek ma już inny dokument (np. fakturę z poczty), skan dołącza do niego jako „Ta sama transakcja” (`inny-dokument`).

Po dodaniu źródeł odsiew raz przegląda archiwum od 1.01.2025 jeszcze raz (`DOK_WERSJA`); dokumenty, które już są, pomija.

#### PDF-y od dowolnych firm (folder `zalaczniki`)

Od [HOM-108](https://linear.app/pawel-linkshell-homelab/issue/HOM-108) odsiew zapisuje też PDF-y od pozostałych firm (faktury, rachunki, potwierdzenia, np. Orange, Empik, sklepy internetowe) do `consume/poczta/zalaczniki`; Paperless daje im tag `zalaczniki`. Te pliki nie mają wpisu w kolejce odsiewu. Od [HOM-413](https://linear.app/pawel-linkshell-homelab/issue/HOM-413) dopasowanie samo przegląda w Paperlessie dokumenty z tagiem `zalaczniki`:

- **Kwota i data pochodzą z dokumentu, nie z maila.** Kwota: pole „Kwota” w Paperlessie (wypełnia je automat terminów), a gdy jest puste, wszystkie kwoty z tekstu dokumentu (OCR). Data: data dokumentu w Paperlessie.
- **Połączenie** wymaga dwóch rzeczy naraz: wydatek ma jedną z kwot dokumentu i jest zaksięgowany od 5 dni przed datą dokumentu do 45 dni po niej, **oraz** słowo z nazwy odbiorcy wydatku (np. „orange”, „empik”) jest w tekście dokumentu. Słowa ogólne („sklep”, „polska”, „płatność”, „payu”) i nazwy miast się nie liczą. Przy kilku takich wydatkach wygrywa najbliższa data; gdy to nie rozstrzyga, pozycja idzie do decyzji.
- **Sama kwota nigdy nie łączy.** Gdy największa kwota dokumentu (zwykle „do zapłaty”/„razem”) pasuje do wydatku w ciągu 3 dni, ale nazwy brak (np. faktura sprzedawcy z Allegro, a w banku „PayU”), pozycja trafia na listę do decyzji z tym kandydatem (powód „zgadza się tylko kwota”).
- Szczegółowe zestawienie (np. biling Orange z wieloma kwotami) przegrywa z fakturą tego samego dnia: najpierw idą dokumenty z mniejszą liczbą kwot.

Poza listą do decyzji zostają:

| Stan | Kiedy |
|---|---|
| `bez-kwoty` | w dokumencie nie ma żadnej kwoty (uchwała, zaświadczenie, e-recepta, bilet bez ceny) |
| `przed-firefly` | dokument jest starszy niż najstarszy wydatek w Firefly |
| `bez-transakcji` | brak wydatku, a dokument nie wygląda na płatność (nie jest typu „Faktura” ani „Rachunek/paragon” i nie ma słów „faktura”, „rachunek”, „do zapłaty”, „zapłacono”, „potwierdzenie zapłaty”) albo jest starszy niż rok (archiwum poczty) |
| `data-niepewna` | Paperless nie odczytał daty i wpisał dzień importu, a mail jest starszy; dokument wraca do sprawdzenia, gdy data w Paperlessie się zmieni (ręcznie albo po [HOM-414](https://linear.app/pawel-linkshell-homelab/issue/HOM-414)) |
| `inny-dokument` | pasujący wydatek ma już inny dokument |

Faktura lub rachunek z ostatniego roku bez pasującego wydatku idzie na listę do decyzji („brak transakcji”). Nowe dokumenty są sprawdzane przy każdym przebiegu przez 60 dni od daty dokumentu, bo wydatek przychodzi z banku następnego dnia albo później.

#### Bezpieczeństwo

- Mail to niezaufane dane: nadawcę można podrobić. Dlatego dopasowanie **tylko dopisuje odnośnik**, i to wyłącznie do transakcji, która nie ma innego, oraz tag `paperless` do transakcji z odnośnikiem. Nie zmienia kwot, kategorii ani opisów i nie uruchamia reguł ani webhooków. W Paperlessie wpisuje tylko puste pole „Firefly”, dodaje tag `firefly` i dopisuje odnośniki w polu „Ta sama transakcja” (nigdy ich nie usuwa).
- Podrobiony nadawca może wrzucić do Paperlessa dowolny PDF albo mail, tak jak każdy załącznik w poczcie. Paperless tylko go czyta i opisuje; niczego z niego nie uruchamia.
- Transakcja z podziałem (split) jest zawsze do decyzji, bo zapis przez API usunąłby pozostałe części.
- Dopasowanie z poczty daje transakcji najwyżej jeden dokument. Kolejne dokumenty dołączasz tylko Ty, polem „Firefly” w Paperlessie. Wpis bez pewnego dopasowania trafia na listę do decyzji i nic się nie zmienia.
- Tokeny: Firefly `/opt/firefly/sekrety/dokumenty-dopasowanie` (osobny Personal Access Token), Paperless `/opt/firefly/sekrety/paperless-dopasowanie` (konto `dopasowanie`: podgląd dokumentów i zmiana dokumentu, używana tylko do pól „Firefly” i „Ta sama transakcja” oraz tagu `firefly`). Oba pliki mają tryb 600.

### Lista do decyzji

Liczba pozycji jest w stopce dziennego raportu poczty („🧾 Dokumenty z poczty do decyzji w Firefly: N”), a cała lista z odnośnikami w pełnym raporcie poczty (link w powiadomieniu, logowanie do webmaila), w zwiniętej sekcji pod terminami. Kontener `dokumenty` zapisuje obie jako gotową sekcję raportu w `/opt/firefly/stan/raport/dokumenty.json` (oferta `dokumenty` w `module.yaml`); poczta tylko ją pokazuje i nie dostaje żadnego tokenu. Tak samo linia 🔁 uzgodnienia paragonów: `/opt/firefly/stan/paragony/raport/uzgodnienie.json` (oferta `uzgodnienie`).

Ta sama lista w CT 101:

```bash
cd /opt/firefly && docker compose exec dokumenty python /app/dokumenty.py raport
```

Każdy wiersz to data, źródło, kwota i powód, a po nim odnośnik do dokumentu i do transakcji-kandydatów. Odnośnik wpisujesz ręcznie w transakcji (**Edytuj**, pole „External URL”) albo zostawiasz pozycję bez odnośnika. Powody:

| Powód | Co znaczy |
|---|---|
| brak transakcji | brak wydatku z tą kwotą w oknie dat, np. zapłacone kartą banku, który jeszcze nie jest podłączony |
| kilka transakcji | kilka wydatków pasuje równie dobrze |
| zgadza się tylko kwota | PDF od firmy (`zalacznik`): kwota „razem” pasuje do wydatku w ciągu 3 dni, ale w dokumencie nie ma nazwy odbiorcy; sprawdź kandydata |
| kandydat ma już inny odnośnik | jedyny pasujący wydatek ma już inny dokument |
| transakcja z podziałem | pasuje transakcja z kilkoma częściami |
| brak w Paperless | Paperless nie wczytał pliku w ciągu 2 dni, np. odrzucił go jako duplikat pliku dodanego wcześniej ręcznie (sprawdź **Pliki → Zadania** w Paperlessie) |

Pozycje starsze niż 60 dni nie są już sprawdzane. Po zmianie reguł (nowa wersja w `dokumenty.py`) każda pozycja do decyzji jest sprawdzana jeszcze raz, bez względu na wiek.

### Pomiar (2026-11-13, poczta i transakcje od 2025)

| Źródło | Dopasowane | Do decyzji |
|---|---|---|
| Bolt | 73 z 84 (87%) | 8 brak transakcji, 2 kilka, 1 kandydat zajęty |
| Uber | 13 z 15 | 2 brak transakcji |
| Enea, należność | 1 z 15 | 14 brak transakcji |
| Enea, rozliczenie | 1 z 5 | 4: kilka faktur na jedną zaliczkę |

Żadna transakcja nie dostała dwóch dokumentów. Enea dopasowywała się słabo, bo należności to raty płacone stałą zaliczką, a nie przelewem z tą kwotą.

Po regule rat (HOM-217, próba na tych samych danych): **100 dopasowanych, 19 do decyzji** (było 88 i 31). Enea, należność: 13 z 15; zostały dwie raty: jedna z tym samym terminem co inna (zaliczka zajęta) i jedna, w której oknie nie było zaliczki. Pozostałe źródła doszły w [HOM-216](https://linear.app/pawel-linkshell-homelab/issue/HOM-216), niżej.

#### Nowe źródła (HOM-216, 2026-11-13, próba bez zapisu na tych samych danych)

| Źródło | Maile | Dokumenty | Dopasowane | Do decyzji | Bez decyzji |
|---|---|---|---|---|---|
| Curve | 334 | 280 | 181 | 9 kilka transakcji | 44 drugi dokument, 38 bez transakcji, 8 bez kwoty w PLN |
| Przelewy24 | 75 | 71 | 59 | 6 brak transakcji, 2 kilka | 4 drugi dokument |
| Tpay | 47 | 25 | 22 | 2 brak transakcji | 1 drugi dokument |
| ZEC | 23 | 23 | 23 (zlecenie stałe) | — | — |
| Ikano | 19 | 19 | 15 | — | 4 zestawienia bez wpłat |

Żadna transakcja nie dostała dwóch dokumentów. W opisie zadania kwota ZEC miała być tylko w PDF, ale w mailach od 2025 jest w treści (PDF-u ZEC nie wysyła). Spliit nie wysyła maili z paragonami (w archiwum nie ma ani jednego), więc nie ma tu czego łączyć.

#### Pomiar PDF-ów od firm (HOM-413, 2026-11-23, próba bez zapisu)

81 dokumentów z tagiem `zalaczniki` (głównie archiwum poczty 2011–2019 z pierwszych porcji HOM-108):

| Wynik | Liczba |
|---|---|
| połączone | 7 (4 faktury Orange, 2 faktury morele.net, potwierdzenie zapłaty czynszu) |
| na liście do decyzji | 0 |
| bez kwoty | 25 |
| data niepewna (dzień importu) | 18 |
| bez transakcji (stare albo nie płatność) | 16 |
| sprzed Firefly | 13 |
| drugi dokument tego samego wydatku | 2 (szczegóły bilingu Orange, druga strona potwierdzenia) |

Firefly ma wydatki od 2017 roku, więc część archiwum da się połączyć. Nowe PDF-y z bieżącej poczty idą tą samą drogą co 30 min.

### Wdrożenie

Opis techniczny: sekcja [Dokumenty z poczty](#dokumenty-z-poczty-hom-171).
