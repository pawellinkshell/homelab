# Paperless-ngx

Archiwum dokumentów z OCR ([HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105), projekt „Dokumenty”). Przyjmuje PDF-y, skany i zdjęcia dokumentów, pliki tekstowe, Office (docx, xlsx, odt) i e-maile (eml). Każdy dokument jest przeszukiwalny po treści, także po polsku. Oryginał zostaje bez zmian (poza zmniejszeniem dużych skanów przy imporcie, [niżej](#mniejsze-skany-hom-361)); obok powstaje archiwalny PDF/A z warstwą tekstu.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/paperless` |
| W domu | [http://192.168.51.12:8000](http://192.168.51.12:8000) |
| Poza domem | [https://docs.tail5ef6d5.ts.net](https://docs.tail5ef6d5.ts.net) (Tailscale, sidecar `docs`) |
| Dokumenty | `/mnt/crucial/dokumenty/media` (oryginały i archiwum), `consume` (import), `eksport` (nocny eksport), `do-konwersji` i `oryginaly` (konwerter) |
| Dane | `/opt/paperless/data` (indeks, ustawienia), `pgdata` (Postgres 18), `redisdata`, `ts-state`; wszystkie w `vzdump` CT 101 |
| Kontenery | `webserver` (Paperless), `db` (Postgres), `broker` (Redis), `tika` + `gotenberg` (Office i e-mail), `konwerter` (do-konwersji → PDF), `terminy`, `mcp` (serwer MCP dla agentów, `:8130`, [niżej](#serwer-mcp-hom-165)), `tailscale` |
| OCR | `pol+eng` (`PAPERLESS_OCR_LANGUAGE`), pakiet `tesseract-ocr-pol` doinstalowuje się przy starcie |
| Konto | `admin`, hasło startowe w `/opt/paperless/admin-password` (600) |
| Sekrety | `/opt/paperless/.env` (600): `PAPERLESS_SECRET_KEY`, `PAPERLESS_DBPASS`, `TS_AUTHKEY`; wzór w [`.env.example`](.env.example) |

## Pierwsze logowanie (Ty)

1. W CT 101: `cat /opt/paperless/admin-password`, zaloguj się jako `admin`, kliknij ikonę użytkownika → **Mój profil** i zmień hasło. Potem usuń plik: `rm /opt/paperless/admin-password`.
2. Jeśli chcesz pracować na własnym koncie (np. `pawel`), załóż je w **Ustawienia → Użytkownicy i grupy** jako superużytkownika; `admin` może wtedy zostać kontem awaryjnym.

Konto administratora agent założył zaraz po starcie (`createsuperuser`).

## Import z folderu (HOM-106)

`/mnt/crucial/dokumenty/consume` jest źródłem `do-importu` w [FileBrowserze](../../filebrowser/kod/README.md). Podfoldery stają się tagami (`PAPERLESS_CONSUMER_RECURSIVE`, `PAPERLESS_CONSUMER_SUBDIRS_AS_TAGS`). FileBrowser zapisuje wgrywany plik po kawałku prosto w miejscu docelowym, dlatego Paperless czeka, aż plik nie zmienia się przez 30 s (`PAPERLESS_CONSUMER_STABILITY_DELAY`; w 3.x domyślnie 5 s, stara nazwa `PAPERLESS_CONSUMER_INOTIFY_DELAY` nie działa).

Test 2026-11-09: PDF zapisany w dwóch kawałkach z 20 s przerwą do `consume/test-auto/`. Paperless pobrał go 30 s po ostatnim zapisie, dał tag `test-auto`, OCR znalazł „samochód”, a plik zniknął z `consume`. Przy domyślnych 5 s ten sam test kończył się błędem `InputFileError` (pobrana połowa pliku). Instrukcja dla właściciela: [Dokumenty: jak dodawać](../../../../docs/dokumenty.md).

## PDF-y z hasłem (HOM-110)

Workflow **„PDF: zdejmij hasło”** (wyzwalacz „Dodano dokument”, wszystkie źródła, plik `*.pdf`, akcja „Usuń hasło”) próbuje po kolei haseł z listy. Gdy któreś pasuje, Paperless dodaje do dokumentu nową wersję bez hasła i z tekstem; oryginał z hasłem zostaje jako pierwsza wersja. PDF bez hasła workflow pomija. Gdy żadne hasło nie pasuje, dokument zostaje bez tekstu, a w logu jest `could not unlock document`; takie hasło zdejmujesz ręcznie (dokument → **Akcje → Usuń hasło**).

Właściciel zmienia listę haseł w panelu: kafelek Homepage **Hasła do PDF-ów** (`/workflows`) → **PDF: zdejmij hasło** → **Akcje** → pole **Hasła** (po jednym w linii). To działa też z iPhone'a.

Dla agenta i na wypadek awarii jest skrypt [`pdf-haslo`](pdf-haslo) (w CT 101 jako `/opt/paperless/pdf-haslo`). Skrypt pyta o hasło przez `read -rs` i przekazuje je do `manage.py shell` przez stdin, więc hasło nie pojawia się na ekranie, w historii powłoki ani na liście procesów. Gdy workflow nie istnieje, skrypt go tworzy. `--usun` usuwa hasło z listy, a `--ile` pokazuje tylko liczbę haseł.

**Hasła są zapisane jawnie w bazie Paperlessa** (`pgdata`, w `vzdump` CT 101) i w nocnym eksporcie (`eksport/manifest.json`, backup `host/documents-auto` na WD12). Kopie mają taki sam dostęp jak same dokumenty, które te hasła chronią.

Test 2026-11-09: dwa PDF-y zaszyfrowane (pikepdf, AES-256) testowym hasłem, jeden przez API (`post_document`, jak aplikacja na iPhonie), drugi przez `consume`. W obu przypadkach log `Unlocked document … using workflow action 2`, wersja 2 ma tekst, a wyszukiwanie `kalafiorowa` zwraca oba dokumenty. Dokumenty, testowe hasło i testowy użytkownik usunięte.

## Konwerter (HOM-109)

Kontener `konwerter` ([`konwerter/konwerter.py`](konwerter/konwerter.py), sama biblioteka standardowa Pythona, obraz `python:3.13-alpine` jak `hoststats`) pilnuje `/mnt/crucial/dokumenty/do-konwersji` (źródło `do-konwersji` w [FileBrowserze](../../filebrowser/kod/README.md)). Co 20 s sprawdza pliki; bierze plik, który nie zmienia się od 60 s:

| Plik | Co robi |
|---|---|
| `.zip` | rozpakowuje w miejscu (foldery z archiwum zostają, więc stają się tagami; pomija `__MACOSX`, `.DS_Store`, ścieżki z `..`; nazwy CP852 z polskiego Windowsa), archiwum do `oryginaly/` |
| typy, które Paperless czyta pewnie (PDF, zdjęcia, TXT/CSV/MD, EML, stare Office, ODF, RTF) | przenosi bez zmian do `consume/` |
| `.html`/`.htm` | PDF przez Chromium w Gotenbergu (bez JavaScriptu i zasobów z sieci) |
| reszta, także `.docx`/`.xlsx`/`.pptx` | PDF przez LibreOffice w Gotenbergu (`/forms/libreoffice/convert`) |

PDF trafia do `consume/<te same podfoldery>`, oryginał do `oryginaly/<te same podfoldery>`. OOXML zawsze idzie przez PDF, bo libmagic w obrazie Paperlessa potrafi zwrócić `application/octet-stream` (HOM-106). Błąd konwersji: plik do `do-konwersji/_bledy/` z `<nazwa>.blad.txt`. Błąd 5xx Gotenberga konwerter ponawia 2 razy; gdy Gotenberg nie odpowiada (albo inny błąd przejściowy), plik czeka na następny przebieg, a po 10 takich przebiegach z rzędu trafia do `_bledy`. Każdy inny nieoczekiwany błąd pliku też kończy się w `_bledy`, a reszta plików idzie dalej. ZIP trafia do `oryginaly/` przed wyjęciem plików z folderu roboczego, więc archiwum nigdy nie rozpakuje się dwa razy. Konwerter usuwa też puste podfoldery (starsze niż 10 min) w `do-konwersji` i w `consume`, bo Paperless zostawia tam foldery tagów. Wyjątek: `consume/poczta` zostaje zawsze (`KONWERTER_ZOSTAW`, domyślnie `poczta`). Montuje go kontener `poczta-odsiew`, a po usunięciu folderu odsiew po cichu przestawał zapisywać paragony i PDF-y z poczty ([HOM-108](https://linear.app/pawel-linkshell-homelab/issue/HOM-108)). Gotenberg ma `--api-timeout=300s` (domyślnie 30 s) na duże prezentacje. Gotenberg zostaje na 8.x (reguła w `renovate.json`): Paperless-ngx 3.4 używa API Gotenberga 8, a w wersji 9 trasy `/forms/pdfengines/*` i pole `pdfa` zniknęły ([HOM-214](https://linear.app/pawel-linkshell-homelab/issue/HOM-214)).

Wdrożenie: `docker-compose.yml` i `konwerter/konwerter.py` do `/opt/paperless`, `mkdir -p /mnt/crucial/dokumenty/{do-konwersji,oryginaly}` (właściciel 1000), `docker compose up -d gotenberg konwerter`. Log: `docker compose logs konwerter`. Testy jednostkowe: `python3 .ai/modules/paperless/kod/konwerter/test_konwerter.py`.

Test 2026-11-09 w CT 101: ZIP z podfolderami i polską nazwą (`umowa źdźbło.docx`) → trzy dokumenty z tagami z folderów archiwum; `.pptx`, `.docx` i HTML → PDF z tekstem (wyszukiwanie działa); `.pptx` właściciela odrzucony w HOM-106 („Unsupported mime type”) → PDF w Paperlessie; EPUB → `_bledy` (LibreOffice nie czyta EPUB-ów, Gotenberg 500). Plik, który tylko udaje `.pages`, LibreOffice czyta jako tekst i też robi z niego PDF. Dokumenty testowe usunięte (także z kosza), plik właściciela został.

## Kody kreskowe i ASN (HOM-162)

Paperless czyta kody QR i kreskowe na wszystkich stronach (zxing-cpp, jedyny czytnik w 3.x, bez ustawienia `PAPERLESS_CONSUMER_BARCODE_SCANNER`; 150 DPI, `PAPERLESS_CONSUMER_BARCODE_DPI`, bo skany z iPhone'a przy 300 DPI zawieszały CT 101, HOM-358): `PAPERLESS_CONSUMER_ENABLE_BARCODES`, `_ENABLE_ASN_BARCODE`, `_ENABLE_TAG_BARCODE` w `docker-compose.yml`.

| Kod | Skutek |
|---|---|
| `ASN00042` (prefiks `ASN`) | numer 42 w polu ASN; ASN już zajęty = błąd importu (duplikat) |
| `PATCHT` | dzieli skan na dokumenty w tym miejscu, strona z kodem znika |
| `TAG:<nazwa>` | dodaje tag (tworzy go, jeśli nie istnieje) |

Generator [`asn/naklejki_asn.py`](asn/naklejki_asn.py) działa w kontenerze `webserver` (ma już `zxingcpp`, Pillow i Django; nic nie doinstalowuje). Zapisuje PDF do `/mnt/crucial/dokumenty/do-druku` (źródło `do-druku` w [FileBrowserze](../../filebrowser/kod/README.md)). Pierwszy numer to max(najwyższy ASN w Paperlessie, ostatni wydrukowany) + 1; ostatni wydrukowany jest w `data/asn-ostatni-wydrukowany.txt` (dysk CT 101, vzdump).

```bash
cd /opt/paperless
docker compose exec -u 1000 webserver python3 /usr/src/paperless/scripts/naklejki_asn.py            # 1 arkusz L4731 (189)
docker compose exec -u 1000 webserver python3 /usr/src/paperless/scripts/naklejki_asn.py --template L7651 --sheets 2
docker compose exec -u 1000 webserver python3 /usr/src/paperless/scripts/naklejki_asn.py --separator # rozdzielacz.pdf
docker compose exec -u 1000 webserver python3 /usr/src/paperless/scripts/naklejki_asn.py --dry-run   # tylko zakres numerów
```

Testy jednostkowe (numeracja, układ arkusza, plik stanu): `python3 .ai/modules/paperless/kod/asn/test_naklejki_asn.py`.

Test 2026-11-12 w kontenerze: arkusze L4731 i L7651 oraz rozdzielacz zamienione z powrotem na obraz (300 DPI) i odczytane przez zxing. Wszystkie 189 i 65 kodów czytelne, zarówno z całej strony, jak i z każdej naklejki osobno; w odstępach między naklejkami nie ma tuszu (numer nie wychodzi poza naklejkę). Margines wokół kodu 1,5 mm: przy 1 mm odczyt z całej strony gubił 35 kodów. Numer ma czcionkę dopasowaną do miejsca obok kodu, w dwóch liniach („ASN” nad „00042”), bo tak wychodzi większy niż w jednej linii.

## Mniejsze skany (HOM-361)

Każdy nowy dokument, zanim Paperless zrobi OCR, przechodzi przez skrypt `pre-consume/zmniejsz.py` (`PAPERLESS_PRE_CONSUME_SCRIPT`, kontener `webserver`). Działa dla każdej drogi importu: `consume`, przycisk **Prześlij**, Swift Paperless, API, poczta.

| Reguła | Co robi |
|---|---|
| Obraz > 9 Mpx (≈ A4 w 300 dpi) | zmniejsza do 9 Mpx, JPEG jakość 80; tylko jeśli plik wychodzi mniejszy |
| Strona skanu z iPhone'a (Pliki → Skanuj dokumenty: 1 piksel = 1 punkt, ok. 72 ppi, strona ~74 × 111 cm) | zmienia rozmiar strony tak, by obraz miał 300 ppi; piksele bez zmian. Paperless renderuje wtedy stronę do OCR w ~7 Mpx zamiast 116 Mpx ([HOM-358](https://linear.app/pawel-linkshell-homelab/issue/HOM-358)). Dotyczy każdej strony, którą w całości zajmuje obraz poniżej 150 ppi: np. skan A4 w 100 dpi dostanie stronę ok. 1/3 A4 (ten sam obraz i OCR, mniejszy wymiar przy druku) |
| Zdjęcie JPG > 9 Mpx | zmniejsza do 9 Mpx, zachowuje EXIF (obrót, data) |

- Paperless 3.4 zapisuje plik po skrypcie jako oryginał, więc zmniejszone są i oryginał, i archiwum. Suma kontrolna dokumentu dotyczy pliku po zmianie: ponowne wgranie tego samego skanu z iPhone'a nie pokaże ostrzeżenia o duplikacie.
- Nie rusza: PDF-ów zaszyfrowanych (141 oryginałów) i podpisanych cyfrowo, stron z adnotacjami, zwykłych skanów A4 (300 dpi), PDF-ów tekstowych, plików innych niż PDF/JPG. Przy błędzie zostawia plik bez zmian i import idzie dalej (log `zmniejsz:` w `docker compose logs webserver`).
- Kody kreskowe (ASN, `PATCHT`) Paperless czyta **przed** skryptem, dlatego zostaje `PAPERLESS_CONSUMER_BARCODE_DPI: 150`.
- Istniejących dokumentów nie przetwarzamy: zysk to ~25 MB z ~175 MB (badanie w HOM-361).
- Ręcznie, na kopii: `docker compose exec -T webserver /usr/src/paperless/scripts/zmniejsz.py WEJ.pdf WYJ.pdf` (wypisuje zmiany, oryginału nie dotyka). Testy: `python3 .ai/modules/paperless/kod/pre-consume/test_zmniejsz.py` (pełne w obrazie Paperlessa, polecenie w nagłówku pliku).

## Schemat porządku (HOM-107)

Typy dokumentów i tagi zatwierdzone przez właściciela 2026-11-09 zakłada skrypt [`schemat.py`](schemat.py) (Django ORM przez `manage.py shell`, bez tokenu API):

```bash
cd /opt/paperless && docker compose exec -T webserver python3 manage.py shell < schemat.py
```

Skrypt tworzy tylko brakujące pozycje (porównanie nazw bez wielkości liter). Istniejących, także zmienionych przez właściciela w panelu, nie rusza. Lista i reguły: w skrypcie; opis dla właściciela: [Dokumenty, „Porządek”](../../../../docs/dokumenty.md#porządek).

- **Dopasowanie:** wyrażenie regularne (bez wielkości liter, na tekście OCR) tam, gdzie typowy zwrot wskazuje rodzaj dokumentu (np. `faktura vat nr`, `numer rejestracyjny`). Paperless nie używa flagi `MULTILINE`, więc `^` w regule oznacza początek całego tekstu. „Automatyczne” (klasyfikator uczony na poprawkach właściciela) dla `Decyzja/pismo urzędowe`, `dom` i `finanse`. Tagi stanu bez dopasowania. Gdy pasuje kilka typów, Paperless bierze pierwszy alfabetycznie (dlatego `Aneks` wygrywa z `Umowa`).
- **Skrzynka:** `skrzynka` jest tagiem skrzynki (`is_inbox_tag`), więc każdy nowy dokument dostaje go sam.
- **Korespondenci:** właściciel nie podał żadnych na start; dopisuje ich w panelu.
- **Nazwy plików:** `PAPERLESS_FILENAME_FORMAT` w `docker-compose.yml` daje `rok/korespondent/typ – tytuł` w `media/documents/{originals,archive}`. Brak korespondenta: `bez-korespondenta` (pusta wartość w szablonie 3.x jest fałszywa, więc działa `or`). Paperless sam czyści nazwy (`pathvalidate`, „/” → „-”) i dokleja `_01` przy kolizji. Po zmianie formatu: `docker compose exec -T webserver document_renamer`.

Wdrożenie 2026-11-09: skrypt (14 typów, 14 nowych tagów, `skrzynka` jako tag skrzynki), `docker compose up -d webserver`, potem dla 7 istniejących dokumentów `document_retagger -T -t --use-first` (tylko dopisuje), tag `skrzynka` i `document_renamer`. Puste stare foldery Paperless usuwa sam; `document_sanity_checker`: brak problemów.

Test: plik `.txt` z „FAKTURA VAT nr …” i „energii elektrycznej” wrzucony do `consume` → typ Faktura, tagi `mieszkanie-media` i `skrzynka`, plik `2026/bez-korespondenta/Faktura – hom107-test-faktura.txt`. Dokument testowy usunięty. Uwaga: usunięcie dokumentu przez ORM (`manage.py shell`) zostawia plik i miniaturę na dysku; usuwaj przez API lub panel albo skasuj pliki ręcznie.

## Terminy z dokumentów (HOM-163)

Kontener `terminy` (`terminy/terminy.py`, sam Python, bez AI) czyta tekst dokumentów przez API Paperlessa i stałymi regułami uzupełnia pola własne **Termin** (data), **Akcja** (lista: opłacić, odnowić, wypowiedzieć, odpowiedzieć, sprawdzić), **Kwota** i **Załatwione**. Opis dla użytkownika: [`docs/dokumenty.md`](../../../../docs/dokumenty.md#terminy-i-przypomnienia).

| Element | Opis |
|---|---|
| Pola, konto, widok | `terminy-schemat.py` (Django shell, tworzy tylko to, czego brakuje): 4 pola własne, 3 tagi kroku Claude (`do-claude`, `uzupełnione-claude`, `do-decyzji`, bez automatycznego dopasowania), konto `terminy` bez hasła z uprawnieniami `view_document`, `change_document`, `view_customfield`, `view_documenttype`, `view_tag`, `view_correspondent`, `add_correspondent`, `view_note`, `add_note`; workflow **„Terminy: dostęp do dokumentów”** (wyzwalacz „Dodano dokument”) daje kontu dostęp do dokumentów dodanych przez inne konto; widok **„Terminy otwarte”** dla administratora |
| Token | `/opt/paperless/sekrety/terminy/token` (700/600), montowany tylko do kontenera `terminy`; tam też token subskrypcji Claude `claude` dla kroku Claude |
| Przebieg | co 10 min (`TERMINY_CO_ILE`): dokumenty bez terminu, jeszcze nieczytane. Pierwszy przebieg obejmuje całe archiwum. Dokument bez tekstu (OCR albo zdejmowanie hasła w toku) wraca w następnym przebiegu |
| Zapis | `PATCH /api/documents/<id>/` tylko z polami własnymi; pole z wartością nigdy nie jest zmieniane, dokument z ustawionym terminem jest pomijany |
| Błąd zapisu | dokument, którego Paperless nie pozwolił zmienić, nie zatrzymuje przebiegu: błąd jest na kafelku (⚠️), a dokument wraca w następnym przebiegu |
| Stan | `/opt/paperless/stan/terminy.json` (terminy na 30 dni, po terminie, gotowe wiersze raportu, błąd) i `terminy-przetworzone.json` (przeczytane dokumenty i wersja reguł). Czytają go tylko do odczytu: hoststats (`GET /api/terminy`, kafelek i linia „Terminy” na stronie Start) i `poczta-odsiew` (początek raportu dziennego na iPhone'a) |
| Alarm | termin minął, a „Załatwione” nie jest zaznaczone: ⚠️ na kafelku i w stanie ogólnym, „dokumenty po terminie: N” w tytule raportu |

Reguły, w kolejności (wygrywa pierwsza, która znajdzie datę):

| Reguła | Zwrot w treści | Termin | Akcja |
|---|---|---|---|
| oferta | „oferta ważna do …” | data ważności | odnowić (gdy dotyczy polisy), inaczej sprawdzić |
| polisa | „okres ubezpieczenia/ochrony od … do …”, „koniec okresu ubezpieczenia” | koniec okresu | odnowić |
| wezwanie | w nagłówku „wezwanie do zapłaty”, „ponaglenie”, „upomnienie”; dalej „do dnia …” albo „w terminie N dni” | data, albo N dni od dodania dokumentu | opłacić |
| płatność | „termin płatności/zapłaty/spłaty”, „data płatności”, „płatne do”, „zapłacić do” | najbliższa z dat | opłacić |
| harmonogram | tabela rat pod nagłówkiem „harmonogram” albo „dzień/termin/data spłaty”: wiersze z datą i kwotami | najbliższa rata | opłacić; kwota = suma kapitału i odsetek z wiersza |
| umowa | „zawarta na czas określony … do”, „obowiązuje do”, „ważna do”, „wygasa z dniem” | data | wypowiedzieć (gdy tekst mówi o wypowiedzeniu), inaczej sprawdzić |
| do dnia | „w terminie do …”, „najpóźniej do …”, „do dnia …” (nie okres „od … do …”; nie w wyciągach i PIT-ach) | najbliższa z dat | z kontekstu: opłacić, odpowiedzieć albo sprawdzić |

Kwota pochodzi ze zwrotu „do zapłaty” i podobnych; w długich umowach (ponad 8000 znaków) jest pomijana, bo to zwykle ogólne warunki. Termin starszy niż 14 dni w chwili odczytu dostaje od razu „Załatwione”. Zmiana reguł: podnieś `WERSJA_REGUL`, wtedy dokumenty bez terminu są czytane od nowa.

Kolejność przy wdrożeniu nowej wersji: najpierw `terminy-schemat.py`, potem przebieg. Bez tagu `do-claude` przebieg nie oznacza dokumentu jako przeczytanego, więc wraca do niego po utworzeniu tagu (HOM-215).

```bash
cd /opt/paperless
# raz: pola, konto, workflow, widok; potem token do pliku (wartość nie trafia na ekran)
docker compose exec -T webserver python3 manage.py shell < terminy-schemat.py
mkdir -p stan sekrety/terminy && chmod 755 stan && chmod 700 sekrety sekrety/terminy
docker compose exec -T webserver python3 manage.py drf_create_token terminy | grep -o '[0-9a-f]\{40\}' > sekrety/terminy/token
chmod 600 sekrety/terminy/token
chown -R 1000:1000 stan sekrety/terminy   # kontener działa jako 1000: zapis do stan, odczyt tokenu
# raport bez zapisu: co reguły by ustawiły, miara, lista dla kolejnego zadania
docker compose exec -T terminy python /app/terminy.py raport
docker compose exec -T terminy python /app/terminy.py raz      # jeden przebieg z zapisem
python3 .ai/modules/paperless/kod/terminy/test_terminy.py               # testy na zmyślonych tekstach (w repo)
```

Miara z archiwum 2026-11-12 (197 dokumentów, tryb raportu): termin z reguł dostało 57 dokumentów: 49 archiwalnych i 8 otwartych (4 w najbliższych 30 dniach). Według rodzaju: polisy 29 z 34, raty 34 z 70, płatności 30 z 41, wezwań w archiwum nie ma. 9 dokumentów nie ma tekstu. 45 dokumentów z tych rodzajów zostało bez terminu (głównie wyciągi i umowy kredytowe bez jednej daty); to lista dla zadania z Claude'em ([HOM-166](https://linear.app/pawel-linkshell-homelab/issue/HOM-166)).

### Krok Claude (HOM-166)

Reguły przy każdym przebiegu oznaczają tagiem **`do-claude`** dokument, w którym nie znalazły terminu, choć jego rodzaj zwykle go ma (polisa, rata, płatność, wezwanie), oraz dokument bez korespondenta albo bez typu. `terminy/uzupelnij.py` w tym samym kontenerze wysyła tekst takich dokumentów do Claude'a i dostaje propozycję: termin, akcja, kwota, tytuł, korespondent, typ, tagi, pewność i ewentualne pytanie. Koszt każdego wywołania trafia do `stan/claude-koszty.jsonl` przez `terminy/claude_koszty.py`, kopię `.ai/modules/pytania/kod/claude_koszty.py` (test pilnuje zgodności, HOM-630).

| Element | Opis |
|---|---|
| Włączenie | `TERMINY_CLAUDE` w `docker-compose.yml`: `"1"` włączony od 16.11.2026 po próbce 20 dokumentów ([HOM-215](https://linear.app/pawel-linkshell-homelab/issue/HOM-215)); `"0"` wyłącza (tagowanie i tak działa), zmiana przez PR |
| Wywołanie | Claude Code w obrazie `terminy` (`terminy/Dockerfile`): `claude -p --output-format json --model sonnet --tools "" --setting-sources "" --strict-mcp-config --no-session-persistence`, tekst dokumentu na wejściu standardowym, nigdy w argumentach. Bez narzędzi, ustawień i serwerów MCP |
| Subskrypcja | z subskrypcji Claude właściciela, bez klucza API płatnego za użycie (decyzja właściciela 2026-11-13, [HOM-215](https://linear.app/pawel-linkshell-homelab/issue/HOM-215)). Token z `claude setup-token` w `/opt/paperless/sekrety/terminy/claude` (600, uid 1000), przekazywany tylko do procesu `claude` jako `CLAUDE_CODE_OAUTH_TOKEN`. Bez pliku krok zgłasza błąd w stanie, reguły działają dalej |
| Limit | `TERMINY_CLAUDE_LIMIT` (domyślnie 30 wywołań na dobę, także nieudanych), bo z tej samej subskrypcji korzystają agenci; najwyżej 15 dokumentów na przebieg, do 12 000 znaków tekstu na dokument. `koszt` w stanie to szacunek Claude Code według cennika API, a nie wydatek |
| Kolejność i zaległości | najnowsze dokumenty najpierw ([HOM-414](https://linear.app/pawel-linkshell-homelab/issue/HOM-414)). Dokument dodany ponad 7 dni temu to zaległość: korzysta tylko z osobnej puli `TERMINY_CLAUDE_LIMIT_ZALEGLE` (40 na dobę, domyślnie 0), nowe tylko z `TERMINY_CLAUDE_LIMIT`, więc zaległości nie zabierają miejsca nowym. Liczby w `terminy.json`: `claude.kolejka`, `claude.kolejka_zalegle`, `claude.zalegle` (wywołania z puli dziś). Pomiar 23.11.2026: 594 dokumenty w kolejce, wszystkie z listopada |
| Data dokumentu | Claude podaje też datę wystawienia z treści; zapis tylko wtedy, gdy data dokumentu jest nadal dniem importu albo datą wziętą z nazwy pliku (`stan/daty.json`, niżej) i nie jest w przyszłości. Data ustawiona przez właściciela się nie zmienia |
| Zapis | tylko puste rzeczy: pola własne jak w regułach, typ, korespondent (brakujący jest tworzony, dopasowanie „automatyczne”, więc Paperless uczy się go sam); tytuł tylko wtedy, gdy nadal jest nazwą pliku; tagi tylko dodawane i tylko istniejące. Notatka w dokumencie: „Uzupełnione przez Claude (model, data, pewność): co zmieniono. Propozycja: …”. Tag `do-claude` → `uzupełnione-claude` |
| Pewność < 0,75 albo pytanie | nic nie trafia do pól; tag `do-decyzji`, notatka z propozycją i pytaniem, wiersz „❓ Dokumenty do decyzji” w raporcie dziennym (przez `terminy.json`). Po decyzji właściciel uzupełnia pola i zdejmuje tag |
| Bezpieczeństwo | tekst dokumentu idzie jako dane w `<document>`; odpowiedź jest przyjmowana tylko jako wartości z list (akcje, typy, tagi) i formatów (data, kwota, krótki napis). Jev nie dostaje treści dokumentów |
| Nieudane próby | zła odpowiedź albo odmowa zapisu: dokument zostaje z `do-claude`, nic nie jest zapisane (także notatka); po 3 nieudanych próbach krok go pomija (`proby` w stanie). Odmowa utworzenia korespondenta nie zatrzymuje reszty zapisu. Błąd Claude'a (brak tokenu, limit subskrypcji, przerwa, przekroczony czas) nie jest liczony jako próba dokumentu: kończy przebieg, następny za 10 minut |
| Stan | `/opt/paperless/stan/claude.json` (wywołania, szacunek kosztu i liczba dokumentów dziś, otwarte pytania, nieudane próby, błąd); skrót w `terminy.json` pod kluczem `claude` |
| Poza krokiem | dokument, który ma już termin, reguły pomijają, więc nie dostaje `do-claude`, nawet bez korespondenta ([HOM-215](https://linear.app/pawel-linkshell-homelab/issue/HOM-215), „Poza zakresem”) |

```bash
cd /opt/paperless
# obraz z Claude Code: po zmianie Dockerfile buduje go `ssh pve-op app-deploy paperless` (HOM-417);
# ręcznie tylko przy pierwszym uruchomieniu albo poza wdrożeniem:
docker compose build --pull terminy && docker compose up -d terminy
# token subskrypcji (właściciel): `claude setup-token` na komputerze z przeglądarką, potem tu
# (wartość nie trafia na ekran ani do historii)
read -rs K && printf '%s' "$K" > sekrety/terminy/claude && unset K
chmod 600 sekrety/terminy/claude && chown 1000:1000 sekrety/terminy/claude   # kontener działa jako 1000
# próbka bez zapisu: propozycje dla 20 dokumentów z tagiem do-claude
docker compose exec -T terminy python /app/terminy.py claude-probka 20
python3 .ai/modules/paperless/kod/terminy/test_uzupelnij.py                # testy w repo, Claude udawany
```

### Data dokumentu z nazwy pliku (HOM-414)

Gdy Paperless nie znajdzie daty w treści, bierze dzień importu. Pomiar 23.11.2026: 215 z 935 dokumentów miało datę dokumentu równą dacie dodania, 213 z nich ma datę w nazwie pliku (`poczta-<nadawca>-20191210-<skrót>.pdf` z historii poczty, `Scan 2026-11-15 …`, `2024-03-25 pkobp.pl …`). `terminy/daty.py` przy każdym przebiegu reguł, bez Claude'a:

- bierze tylko dokumenty z datą dokumentu = dzień dodania; inna data (z treści albo od właściciela) zostaje;
- pierwsza poprawna data `RRRRMMDD` albo `RRRR-MM-DD` (`_` `.`) w nazwie, nie wcześniej niż 1990 i wcześniej niż dzień dodania;
- zapisuje datę dokumentu i notatkę „Data dokumentu … z nazwy pliku …”; id i datę w `stan/daty.json` (krok Claude może ją potem zamienić na datę z treści);
- skrót w `terminy.json` pod kluczem `daty`: `ustawione` (ten przebieg), `razem`, `z_importu` (nadal z datą importu, bez daty w nazwie).

Lista i widok **„Dokumenty wg daty”** (z `schemat.py`, na pulpicie i w pasku bocznym administratora) sortują po dacie dokumentu, najnowsze na górze. Testy: `python3 .ai/modules/paperless/kod/terminy/test_daty.py`.

### Krok ocr-ai: pismo ręczne i zdjęcia notatek (HOM-167)

Tesseract nie czyta pisma ręcznego. Dokument z tagiem **`ocr-ai`** czyta Claude: `terminy/ocr_ai.py` w tym samym kontenerze pobiera dokument z Paperlessa, zamienia pierwsze strony na obrazy i wysyła je do tego samego Claude Code co krok Claude wyżej. Bez paperless-gpt i bez klucza API (decyzja właściciela w [HOM-160](https://linear.app/pawel-linkshell-homelab/issue/HOM-160), wariant A).

| Element | Opis |
|---|---|
| Włączenie | `TERMINY_OCR_AI` w `docker-compose.yml`: `"0"` wyłączony, `"1"` przez PR po porównaniu na 10 dokumentach; najpierw musi działać token z [HOM-215](https://linear.app/pawel-linkshell-homelab/issue/HOM-215) |
| Skąd tag `ocr-ai` | workflow **„OCR AI: zdjęcia i notatki”** (`terminy-schemat.py`) przy imporcie: pliki `IMG_*` i `*.heic` (folder importu, aplikacja, strona) oraz wszystko z folderu `consume/notatki`. Właściciel może też dodać tag ręcznie do dowolnego dokumentu |
| Strony | wersja archiwalna (PDF, Paperless robi ją także ze zdjęć), pierwsze `TERMINY_OCR_STRONY` stron (domyślnie 5) jako JPEG 1568 px przez `pdftoppm` (`poppler-utils` w obrazie). Obraz bez wersji PDF idzie bez zmian, do 3,7 MB |
| Wywołanie | `claude -p --input-format stream-json --output-format stream-json --verbose --model sonnet --tools "" --setting-sources "" --strict-mcp-config --no-session-persistence`, obrazy na wejściu standardowym. Token, środowisko i błędy jak w kroku Claude (`TERMINY_OCR_MODEL` zmienia model) |
| Limit | wspólny z krokiem Claude: `TERMINY_CLAUDE_LIMIT` wywołań na dobę (licznik `wywolania` w `stan/claude.json`), jedno wywołanie na dokument; najwyżej 5 dokumentów na przebieg. Krok ocr-ai idzie przed krokiem Claude |
| Zapis | rozpoznany tekst na górze treści dokumentu (wyszukiwanie), pod nim linia `--- Tekst z OCR Tesseract (przed ocr-ai, HOM-167) ---` i dawny tekst Tesseracta; ponowne przejście wymienia tylko część Claude'a. Notatka „Tekst rozpoznany przez Claude (model, data, strony)” z tym samym tekstem. Tag `ocr-ai` → `ocr-ai-gotowe` |
| Bezpieczeństwo | obrazy to dane: Claude ma przepisać tekst, nie wykonywać poleceń z obrazu; odpowiedź jest zapisywana tylko jako tekst (bez znaków sterujących, do 30 000 znaków), nic innego od niej nie zależy |
| Nieudane próby | brak stron (zły plik, `pdftoppm`), pusta odpowiedź albo odmowa zapisu: dokument zostaje z `ocr-ai`; po 3 próbach krok go pomija (`proby` w stanie). Błąd Claude'a kończy przebieg bez liczenia próby |
| Stan | `/opt/paperless/stan/ocr-ai.json` (dokumenty i szacunek kosztu dziś, próby, błąd); skrót w `terminy.json` pod kluczem `ocr_ai` (`czeka`: dokumenty z tagiem `ocr-ai`) |
| Poza krokiem | reguły terminów nie czytają dokumentu ponownie po OCR |

```bash
cd /opt/paperless
# raz: tagi ocr-ai, ocr-ai-gotowe i workflow (istniejące elementy zostają)
docker compose exec -T webserver python3 manage.py shell < terminy-schemat.py
# obraz z pdftoppm (po zmianie Dockerfile)
docker compose build --pull terminy && docker compose up -d terminy
# porównanie bez zapisu: Tesseract vs Claude dla 10 dokumentów z tagiem ocr-ai (zużywa 10 wywołań limitu)
docker compose exec -T terminy python /app/terminy.py ocr-porownanie 10
python3 .ai/modules/paperless/kod/terminy/test_ocr_ai.py                   # testy w repo, Claude udawany
```

Wbudowane AI Paperlessa 3.4 (ustawienia → AI) tylko podpowiada w oknie edycji, na żądanie: nie wypełnia pól własnych, nie zostawia notatki i nie podaje pewności, dlatego krok jest własnym skryptem.

### Krok paragony: zdjęcia paragonów (HOM-331)

`terminy/paragony_krok.py` w tym samym kontenerze czyta nowe skany paragonów przez Claude Code (jak krok ocr-ai: obrazy z `pdftoppm`, `--tools ""`), zapisuje pozycje i kategorie produktów w SQLite i przekazuje paragon do dopasowania w Firefly III. Reguły odczytu, schemat odpowiedzi i lista kategorii są w `terminy/paragon_odczyt.py`, wspólnym ze skryptem ręcznym `.ai/modules/firefly/kod/finanse/paragony.py`. Opis dla użytkownika: [README modułu firefly](../../firefly/kod/README.md#automat-paragonów-etap-2).

| Element | Opis |
|---|---|
| Włączenie | `TERMINY_PARAGONY: "1"` w `docker-compose.yml`; model `TERMINY_PARAGONY_MODEL` (domyślnie `sonnet`) |
| Które dokumenty | typ „Rachunek/paragon” oraz bez typu, dodane w ostatnich 60 dniach, z „paragon fiskalny”, „PTU”, „niefiskalny” albo „faktura” blisko „data sprzedaży” w tekście OCR; bez tagu `poczta`; najnowsze najpierw, najwyżej 4 na przebieg |
| Obrazy | strona w szerokości ~1000 px (do 300 dpi), długa strona w kawałkach 1150 px zachodzących o 80 px, najwyżej 10 obrazów i 3 strony |
| Limit | wspólny dzienny licznik wywołań kroku Claude (`TERMINY_CLAUDE_LIMIT`, `stan/claude.json`): jeden paragon = jedno wywołanie |
| Baza | `/opt/paperless/stan/paragony/paragony.sqlite`: tabele `paragony` (klucz: numer dokumentu), `pozycje`, `slownik` (kategoria dla nazwy produktu), `poprawki` (obsłużone notatki właściciela). Ponowny odczyt zastępuje pozycje dokumentu. Kwoty w groszach |
| Duplikaty (HOM-338) | suma kontrolna oryginału (`/metadata/`, `original_checksum`) jest zapisana w bazie; dokument z sumą już odczytanego paragonu trafia jako `czy_paragon = 0`, `duplikat_z` = numer pierwszego, bez odczytu przez Claude'a i bez zapisu w Paperlessie. Stare wiersze dostają sumę przy kolejnych przebiegach (20 na przebieg); strona „Paragony” pokazuje tylko `czy_paragon = 1`. Dokument usunięty w Paperlessie (404, także kosz) dostaje `czy_paragon = 0`, `usuniety = 1` (sprawdzane co przebieg, 60 najnowszych); jego kopie oznaczone jako duplikat są wtedy czytane jak zwykłe paragony |
| Zapis w Paperlessie | tag `paragon`, typ „Rachunek/paragon” tylko gdy pusty, notatka z podsumowaniem; nieudany zapis (np. 403) jest ponawiany w kolejnym przebiegu bez nowego odczytu |
| Firefly III | `stan/paragony/kolejka.json` (źródło `skan`, numer dokumentu, data, kwota, słowo sklepu, gotówka) czyta tylko do odczytu kontener `dokumenty` w `/opt/firefly`. Wynik czyta krok tylko do odczytu z `/opt/firefly/stan/dokumenty.json` i sam wpisuje pole „Firefly” (tylko puste) i tag `firefly`: konto `dopasowanie` nie może zmieniać dokumentów dodanych przez właściciela |
| Poprawki | notatka z linią `kategoria: <nr albo nazwa> = <kategoria>` w dokumencie z tagiem `paragon` zmienia słownik (źródło `wlasciciel`) i wszystkie pozycje o tej nazwie; odpowiedź notatką; każda notatka raz |
| Nieudane próby | zła odpowiedź: po 3 próbach dokument jest pomijany (`proby` w `stan/paragony/paragony.json`); błąd Claude'a i limit nie są próbą |
| Stan | `stan/paragony/paragony.json`; skrót w `terminy.json` pod kluczem `paragony` (hoststats `GET /api/paragony`, kafelek „Paragony”), linie 🧾 w raporcie dziennym |

Wiersz `result` z odpowiedzi Claude Code czyta w obu krokach (ocr-ai i paragony) jedna funkcja, `ocr_ai.wynik_strumienia`.

```bash
cd /opt/paperless
# katalog przed pierwszym startem kontenera dokumenty w /opt/firefly (inaczej Docker założy go jako root)
install -d -o 1000 -g 1000 -m 755 stan/paragony
# odczyt jednego dokumentu: bez zapisu (tymczasowa baza ze słownikiem), potem z zapisem
docker compose exec -T terminy python /app/terminy.py paragon 586 --bez-zapisu
docker compose exec -T terminy python /app/terminy.py paragon 586
python3 .ai/modules/paperless/kod/terminy/test_paragony_krok.py            # testy w repo, Claude udawany
```

## Serwer MCP (HOM-165)

Agenci Claude (CT 103 i Orca w CT 104) szukają i czytają dokumenty przez MCP. Tylko odczyt.

| | |
|---|---|
| Serwer | [`pvliesdonk/paperless-mcp`](https://github.com/pvliesdonk/paperless-mcp) `v3.0.0` (MIT, Python/FastMCP), kontener `mcp`, `http://192.168.51.12:8130/mcp` (Streamable HTTP), zdrowie `/health` bez logowania |
| Blokada 1: konto | [`konto-podgladu.py`](konto-podgladu.py) z `KONTO=mcp`: konto `mcp` bez hasła, tylko `view_*` (dokumenty, notatki, tagi, korespondenci, typy, pola własne, ścieżki, widoki). Każde uruchomienie przywraca te uprawnienia. Workflow **„MCP: podgląd dokumentów”** daje podgląd dokumentów dodanych przez inne konto |
| Blokada 2: narzędzia | `PAPERLESS_MCP_TOOLS_ALLOW`: 20 narzędzi `list_*`, `get_*`, `search_documents`. Narzędzia zapisu (wgrywanie, zmiana, usuwanie, notatki, linki udostępniania i pobierania, zadania) są ukryte, a ich wywołanie kończy się „Unknown tool” |
| Blokada 3: klienci | każdy klient ma własny token (`Authorization: Bearer`), bez tokenu `401` |
| Sekrety | `/opt/paperless/sekrety/mcp/` (700/600): `env` (token Paperlessa konta `mcp`), `tokens.toml` (token klienta → nazwa: `ct103`, `ct104`), `ct103.token`, `ct104.token` |
| Stan | brak (`memory://`); kontener tylko do odczytu |

Porównanie (2026-11-13):

| Projekt | Licencja | Utrzymanie | Tryb tylko do odczytu | Logowanie w HTTP |
|---|---|---|---|---|
| **pvliesdonk/paperless-mcp** (wybrany) | MIT | wydania co kilka tygodni, CI, testy, obraz ghcr z wersjami | lista dozwolonych narzędzi po stronie serwera | tokeny per klient, OIDC |
| baruchiro/paperless-mcp | ISC | najpopularniejszy (151 gwiazdek), aktywny | brak | brak |
| cubinet-code/paperless-ngx-mcp | ISC | aktywny, testy na żywym Paperlessie | brak (tylko lista dozwolonych po stronie klienta) | brak |

Wybrany projekt ma jednego autora. Ryzyko ogranicza konto `mcp`: nawet błąd serwera nie pozwoli niczego zmienić w Paperlessie.

```bash
cd /opt/paperless
# raz: konto i workflow; token Paperlessa i tokeny klientów do plików (wartości nie trafiają na ekran)
docker compose exec -T -e KONTO=mcp webserver python3 manage.py shell < konto-podgladu.py
umask 077; mkdir -p sekrety/mcp
t=$(docker compose exec -T webserver python3 manage.py drf_create_token mcp | grep -o '[0-9a-f]\{40\}')
printf 'PAPERLESS_MCP_API_TOKEN=%s\n' "$t" > sekrety/mcp/env; unset t
a=$(openssl rand -hex 32); b=$(openssl rand -hex 32)
printf '[tokens]\n"%s" = "ct103"\n"%s" = "ct104"\n' "$a" "$b" > sekrety/mcp/tokens.toml
printf '%s\n' "$a" > sekrety/mcp/ct103.token; printf '%s\n' "$b" > sekrety/mcp/ct104.token; unset a b
docker compose up -d mcp
curl -s http://192.168.51.12:8130/health                    # {"status":"ok"}
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://192.168.51.12:8130/mcp   # 401
```

Klient w CT 103 (konto `claude`): token w `~/.config/homelab/paperless-mcp` (600), potem `claude mcp add --scope user --transport http paperless http://192.168.51.12:8130/mcp --header "Authorization: Bearer $(cat ~/.config/homelab/paperless-mcp)"`. Klient w CT 104 (konto `dev`, Orca): to samo z tokenem `ct104`; polecenie dla właściciela w [Dokumenty, „Claude i dokumenty”](../../../../docs/dokumenty.md#claude-i-dokumenty). Jev nie korzysta z MCP: zwraca tylko prawdopodobieństwa odpowiedzi i nie wywołuje narzędzi.

Nowy token klienta: dopisz wiersz w `tokens.toml` i `docker compose restart mcp`. Odebranie dostępu: usuń wiersz i zrestartuj.

## Kafelek Homepage

Widget pokazuje liczbę dokumentów i dokumentów w skrzynce. Używa tokenu osobnego użytkownika `homepage`, który ma tylko uprawnienia `view_document` i `view_tag` (bez hasła, bez logowania przez stronę). Dokumenty dodane przez inne konto są prywatne, więc workflow **„Homepage: podgląd liczników”** (wyzwalacz „Dodano dokument”) daje `homepage` prawo podglądu każdego nowego dokumentu. Token jest tylko w `/opt/homepage/.env` (`HOMEPAGE_VAR_PAPERLESS_TOKEN`). Nowy token: w kontenerze `python3 manage.py drf_create_token homepage` albo w panelu admina Django.

## Home Assistant (HOM-164)

Integracja `paperless_ngx` w Home Assistancie (VM 100) i czujniki terminów. Opis i kroki dla właściciela: [`docs/dokumenty.md`](../../../../docs/dokumenty.md#home-assistant).

| Co | Gdzie |
|---|---|
| Konto | `ha` z [`konto-podgladu.py`](konto-podgladu.py) z `KONTO=ha` (Django shell; tworzy brakujące, uprawnienia zawsze resetuje do listy w skrypcie): `view_document`, `view_tag`, `view_correspondent`, `view_documenttype`, bez hasła i bez `staff` (czujniki stanu `/api/status` → 403, celowo). Workflow **„Home Assistant: podgląd liczników”** daje kontu podgląd każdego nowego dokumentu |
| Token | `/opt/paperless/sekrety/ha/token` (700/600); wartość tylko tam i w konfiguracji integracji w HA |
| Terminy | HA czyta `GET http://192.168.51.26:8080/api/terminy/ha` z hoststats (stos homepage, bez tokenu, tylko liczby i opisy): `n_po_terminie`, `n_30_dni`, `najblizszy_termin`, `najblizszy_opis`, `po_terminie_opis`, `aktualne` (false, gdy usługa `terminy` stoi albo zgłasza błąd). Przed pierwszym przebiegiem `terminy` liczby są `null` |

```bash
cd /opt/paperless
docker compose exec -T -e KONTO=ha webserver python3 manage.py shell < konto-podgladu.py
umask 077; mkdir -p sekrety/ha
docker compose exec -T webserver python3 manage.py drf_create_token ha | grep -o '[0-9a-f]\{40\}' > sekrety/ha/token
```

Stan 2026-11-13: konto i token utworzone; `/api/statistics/` 200 (197 dokumentów), `/api/remote_version/` 200, `/api/status/` 403.

## Dopasowanie do Firefly III (HOM-171)

Konto `dopasowanie` z [`konto-podgladu.py`](konto-podgladu.py) z `KONTO=dopasowanie`: `view_document`, `change_document`, `view_customfield`, `view_tag`, bez hasła i bez `staff`; workflow **„Dopasowanie: podgląd dokumentów”** daje mu podgląd każdego nowego dokumentu. Kontener `dokumenty` w stosie Firefly szuka nim dokumentu po nazwie pliku (`original_filename__iexact`) i bierze tylko jego numer. Od HOM-225 wpisuje też odnośnik zwrotny: puste pole własne **Firefly** (typ URL, adres transakcji) i tag `firefly`, przez `bulk_edit`, więc inne pola dokumentu zostają. Skrypt [`dopasowanie-schemat.py`](dopasowanie-schemat.py) zakłada pole, tag i widok **„Firefly: dokumenty z transakcją”** (dokumenty z polem „Firefly”, kolumna z odnośnikiem). Od HOM-237 zakłada też pole **Ta sama transakcja** (typ odnośnik do dokumentu): dokumenty z tym samym adresem w polu „Firefly” dostają tam odnośniki do siebie nawzajem; Paperless sam utrzymuje odnośnik zwrotny. Token leży w `/opt/firefly/sekrety/paperless-dopasowanie` (600), polecenia w [`.ai/modules/firefly/kod/README.md`](../../firefly/kod/README.md), sekcja „Dokumenty z poczty”. Pliki z poczty przychodzą do `consume/poczta/paragon` i `consume/poczta/rachunki` (tagi `poczta` i `paragon` albo `rachunki`) od odsiewu ([Finanse: paragony z poczty](../../firefly/kod/README.md#paragony-i-rachunki-z-poczty)).

## Tailscale

Wzorzec jak w [Navidrome](../../navidrome/kod/README.md#tailscale): sidecar ma własny kontener, `serve.json` kieruje `https://docs…` na `http://webserver:8000`, a Paperless publikuje port `8000` w LAN sam. Dostęp w domu działa także bez Tailscale.

### Logowanie węzła (Ty, raz)

1. Panel Tailscale → **Settings → Keys → Generate auth key**: bez „Reusable”, ważność 1 dzień.
2. W CT 101 (`pct enter 101` na `pve`):

   ```bash
   cd /opt/paperless
   read -rs -p "Klucz Tailscale: " k && sed -i "s|^TS_AUTHKEY=.*|TS_AUTHKEY=$k|" .env && unset k
   docker compose up -d
   ```

3. Po minucie węzeł `docs` jest w **Machines**: ⋯ → **Disable key expiry**.

iPhone w domu ma Tailscale wyłączony (On Demand), więc w domu używaj adresu LAN.

## Wdrożenie (CT 101)

Zmiany plików z repo wdraża `pve-op` według `manifest.json` (HOM-130):

```bash
ssh pve-op app-diff paperless      # co się zmieni
ssh pve-op app-deploy paperless    # kopiuje pliki z manifestu i restartuje wskazane kontenery
```

Po zmianie `terminy/Dockerfile` `app-deploy` sam buduje obraz `terminy` (`docker compose build --pull terminy` przed `up -d`; klucz `build` w manifeście, HOM-417), a `app-rollback` buduje go z poprzedniego pliku. Poza manifestem zostają `.env`, `sekrety/`, `stan/` i katalogi danych.

Pierwsze uruchomienie (`ssh docker`; pliki z manifestu najpierw wdrożyć `app-deploy`):

```bash
cd /opt/paperless                        # katalog założony przez root, własność claude
# .env według .env.example (umask 077)
mkdir -p data ts-state                   # pgdata i redisdata tworzą kontenery
chmod 755 data ts-state                  # przy umask 077 Postgres nie startuje (niżej)
mkdir -p /mnt/crucial/dokumenty/{media,consume,eksport}
docker compose up -d webserver           # bez sidecara, dopóki .env nie ma TS_AUTHKEY
docker compose exec -T -e DJANGO_SUPERUSER_PASSWORD="$(cat admin-password)" \
  webserver python3 manage.py createsuperuser --noinput --username admin --email admin@localhost
```

Uwaga: katalogi `data` i `ts-state` muszą mieć prawa `755`. Przy `umask 077` Postgres nie mógł utworzyć danych w `pgdata` (`mkdir: cannot create directory '/var/lib/postgresql': Permission denied`).

## Test (2026-11-09)

- Wygenerowany skan (obraz PDF, bez warstwy tekstu) z polskim tekstem wrzucony do `consume`: OCR rozpoznał „Zażółć gęślą jaźń”, wyszukiwanie `gęślą` zwraca dokument.
- E-mail `.eml` wysłany przez API (`/api/documents/post_document/`, tak jak aplikacje mobilne): przetworzony przez Gotenberg i Tika, wyszukiwanie `Saldo` go zwraca.
- `document_exporter` uruchomiony z `pve` przez `pct exec 101` (jak w nocnym backupie): kod 0, w `eksport` są oryginały, archiwalne PDF-y i `manifest.json`.
- Token `homepage` widzi nowy dokument, a próba usunięcia zwraca `403`.

Dokumenty testowe usunięte (także z kosza).

## Kopia i aktualizacje

- Kopia: `/mnt/crucial/dokumenty` (także `oryginaly` i `do-konwersji`) co noc w grupie `host/documents-auto` na PBS `wd12`, poprzedzona świeżym eksportem Paperlessa ([nightly-backup](../../../../deploy/nightly-backup/README.md#dokumenty-hom-105)). Baza i indeks w `vzdump` CT 101. Odtworzenie na czysto: eksport z PBS + `document_importer`.
- Pola własne z terminami są w bazie Paperlessa (vzdump CT 101 i nocny eksport); `/opt/paperless/stan` i token w `sekrety/` obejmuje vzdump, a stan da się odtworzyć jednym przebiegiem.
- Baza paragonów `/opt/paperless/stan/paragony/paragony.sqlite` (pozycje, słownik kategorii) jest w nocnym `vzdump` CT 101; odczyty da się powtórzyć z oryginałów w Paperlessie, poprawki właściciela tylko z kopii.
- Serwer MCP nie ma danych; jego sekrety w `sekrety/mcp` obejmuje vzdump CT 101.
- Aktualizacje: Renovate (`deploy/*/docker-compose.yml` i `Dockerfile`) i WUD w CT 101, także obraz konwertera i serwera MCP (`ghcr.io/pvliesdonk/paperless-mcp`, tylko wydania `vX.Y.Z`); obraz kontenera `terminy` budowany jest lokalnie i WUD go pomija (`wud.watch: "false"`), jego obraz bazowy i Claude Code aktualizuje tylko Renovate; oba skrypty nie mają zależności spoza Pythona. Postgres zmienia wersję główną tylko ręcznie (dump i przywrócenie); Renovate oznacza wersje główne do zatwierdzenia. Wdrożenie nowej wersji: [Aktualizacje, „Faza 4”](../../../../docs/aktualizacje.md).
