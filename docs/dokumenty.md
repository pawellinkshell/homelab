# Dokumenty: jak dodawać i znajdować

Wszystkie dokumenty (PDF-y, skany, zdjęcia dokumentów, TXT, Word/Excel, e-maile) trzymasz w **Paperless-ngx** na serwerze ([HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105), [HOM-106](https://linear.app/pawel-linkshell-homelab/issue/HOM-106)). Paperless rozpoznaje tekst (także po polsku), więc każdy dokument znajdziesz po słowie z treści. Szczegóły techniczne: [`.ai/modules/paperless/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/paperless/kod).

## Adresy

| Gdzie jesteś | Adres |
|---|---|
| W domu (Wi-Fi) | [http://192.168.51.12:8000](http://192.168.51.12:8000) |
| Poza domem | [https://docs.tail5ef6d5.ts.net](https://docs.tail5ef6d5.ts.net), tylko z włączonym Tailscale |

iPhone w domu ma Tailscale wyłączony (On Demand), więc w domu używaj adresu `192.168.51.12`. Poza domem Tailscale włącza się sam.

## Z laptopa

- **Kilka plików:** otwórz Paperless i przeciągnij pliki na stronę (albo przycisk **Wgraj** w panelu). Po chwili dokument jest w **Dokumentach**.
- **Dużo plików naraz (stare foldery):** otwórz [FileBrowser](http://192.168.51.12:8090) (tylko w domu), wybierz źródło **do-importu** i wgraj pliki lub całe foldery. Paperless pobiera każdy plik 30 s po zakończeniu wgrywania, a potem usuwa go z `do-importu`.
  - **Podfoldery stają się tagami:** `do-importu/auto/polisa.pdf` dostaje tag `auto`. Możesz więc wrzucić swoje obecne foldery tak, jak są.
  - Pusty folder w `do-importu` znika po 10 minutach (sprząta go konwerter), więc twórz folder razem z wgrywaniem plików.
  - Plik, który zostaje w `do-importu` dłużej niż kilka minut, nie przeszedł importu: zobacz **Zadania** w Paperlessie (np. uszkodzony PDF).
  - Uważaj na źródło: FileBrowser ma też źródło **media** (filmy i muzyka). Plik wgrany do `media` nie trafi do Paperlessa. Nazwę źródła widać w panelu po lewej.
  - ZIP-y, prezentacje `.pptx` i pliki, których Paperless nie czyta, wgrywaj do **do-konwersji** (niżej).
  - Zdjęcie dokumentu przetwarza się dłużej niż PDF (OCR całego obrazu, nawet kilka minut). W tym czasie kolejne pliki czekają w kolejce.

## Z poczty

Dokumenty z maili trafiają do Paperlessa same, z tagiem `poczta`:

- paragony i rachunki znanych nadawców (Bolt, Uber, Enea i inne) z tagiem `paragon` albo `rachunki`, z odnośnikiem w Firefly: [Finanse: paragony z poczty](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/README.md#paragony-i-rachunki-z-poczty);
- PDF-y z poczty z tagiem `zalaczniki`: od firm, gdy wyglądają na dokument (faktury, polisy, wyciągi, zaświadczenia, decyzje, uchwały wspólnoty, e-recepty, bilety kolejowe), i wszystkie PDF-y od ludzi ([HOM-108](https://linear.app/pawel-linkshell-homelab/issue/HOM-108)). Regulaminy, OWU i reklamy zostają w poczcie. Szczegóły: [Poczta](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/poczta/kod/README.md#opis-dla-wlasciciela-hom-123), „Dokumenty PDF z poczty do Paperlessa”.

## Archiwa ZIP i nietypowe pliki: folder do-konwersji

Paperless czyta PDF-y, zdjęcia, pliki tekstowe, Word/Excel/PowerPoint, OpenDocument, RTF i e-maile. Resztę wgraj w FileBrowserze do źródła **do-konwersji** ([HOM-109](https://linear.app/pawel-linkshell-homelab/issue/HOM-109)). Konwerter zamienia plik na PDF i oddaje go do Paperlessa; podfoldery dalej stają się tagami.

- **ZIP:** konwerter go rozpakowuje, a każdy plik ze środka trafia do Paperlessa osobno. Foldery z archiwum stają się tagami: `do-konwersji/stare/paczka.zip` z plikiem `auto/polisa.pdf` daje dokument z tagami `stare` i `auto`. Archiwum z hasłem nie da się rozpakować: rozpakuj je u siebie.
- **Prezentacje i dokumenty Office (`.pptx`, `.docx`, `.xlsx`):** zamieniane na PDF, bo Paperless czasem źle rozpoznaje ich typ (test 2026-11-09: „Unsupported mime type”).
- **Pages, Numbers, Keynote (iPhone/iPad), HTML, SVG, Visio i inne:** konwerter próbuje zamienić je na PDF przez LibreOffice (HTML przez przeglądarkę Chromium).
- **EPUB (e-booki) nie przechodzą:** LibreOffice ich nie czyta (test 2026-11-09).
- **Oryginały zostają:** każdy zamieniony plik i każdy ZIP leży w `/mnt/crucial/dokumenty/oryginaly/` w tych samych podfolderach i jest w nocnym backupie.
- **Błędy:** plik, którego nie da się zamienić, trafia do `do-konwersji/_bledy/` razem z plikiem `<nazwa>.blad.txt` z przyczyną. Nic nie ginie; po sprawdzeniu usuń go albo zapisz u siebie jako PDF i wgraj do `do-importu`.
- Konwerter bierze plik minutę po zakończeniu wgrywania. Pliki PDF, zdjęcia i inne, które Paperless czyta sam, przekazuje bez zmian (np. ze środka ZIP-a).

## Z iPhone'a

1. Zainstaluj darmową aplikację **Swift Paperless** z App Store.
2. Serwer: w domu `http://192.168.51.12:8000`, poza domem `https://docs.tail5ef6d5.ts.net` (w aplikacji możesz zapisać oba jako dwa konta). Użytkownik i hasło jak w Paperlessie.
3. **Skan papieru:** przycisk **+** → **Skanuj** → aparat sam wykrywa kartkę; kilka stron = jeden dokument.
4. **PDF z maila albo z Plików:** **Udostępnij** → **Swift Paperless**.

Strona Paperlessa działa też w Safari na telefonie, bez aplikacji.

**Gdy Swift Paperless nie działa.** 16.11 aplikacja zgłosiła błąd wersji API (wysyła `version=3`, a serwer 3.4.2 przyjmuje 9–10). Zamiast niej: w iPhonie otwórz **Pliki** → **Skanuj dokumenty** → zapisz jako **PDF** → w Safari wejdź na Paperlessa (`http://192.168.51.12:8000` w domu, `https://docs.tail5ef6d5.ts.net` poza domem) i wgraj plik przyciskiem **Prześlij**.

**Skan z Plików jest w porządku.** iPhone zapisuje stronę skanu z „Skanuj dokumenty” jako bardzo duży obraz (strona ok. 74 × 111 cm). 18.11 taki jednostronicowy paragon zawiesił CT 101, bo Paperless szukał kodów kreskowych w 300 dpi ([HOM-358](https://linear.app/pawel-linkshell-homelab/issue/HOM-358)). Teraz szuka ich w 150 dpi (naklejki ASN nadal się czytają), a kontener Paperlessa ma limit pamięci, więc nic nie trzeba zmieniać w telefonie. Od 18.11 Paperless przy imporcie sam poprawia rozmiar strony takiego skanu do zwykłego (np. A4) i zmniejsza zdjęcia powyżej 9 Mpx, więc nowe skany są mniejsze, a OCR szybszy ([HOM-361](https://linear.app/pawel-linkshell-homelab/issue/HOM-361)). Starych dokumentów to nie zmienia.

## PDF-y z hasłem

Wyciągi, PIT-y i inne PDF-y z hasłem Paperless odblokowuje sam ([HOM-110](https://linear.app/pawel-linkshell-homelab/issue/HOM-110)). Próbuje haseł z Twojej listy; gdy któreś pasuje, dokument dostaje drugą wersję bez hasła, którą da się przeszukiwać. Oryginał z hasłem zostaje jako pierwsza wersja.

**Dodanie hasła do listy** (raz na każde hasło, np. PESEL do PIT-ów), także z iPhone'a:

1. Kliknij kafelek **Hasła do PDF-ów** w Homepage (Dokumenty → Dokumenty i terminy). Otworzy się lista workflow w Paperlessie. Poza domem: `https://docs.tail5ef6d5.ts.net/workflows`.
2. Wybierz **PDF: zdejmij hasło** → zakładka **Akcje** → pole **Hasła**.
3. Wpisz hasło w nowej linii (każde hasło w osobnej linii) i kliknij **Zapisz**.

Hasło jednorazowe (np. z SMS-a) wpisz tylko w samym dokumencie: otwórz go w Paperlessie → **Akcje → Usuń hasło**.

- Hasła trafiają do bazy Paperlessa i do nocnego backupu (WD12), tak jak dokumenty, które otwierają.
- Dokument z hasłem spoza listy zostaje bez tekstu. Gdy dodasz to hasło później, odblokuj taki dokument ręcznie: **Akcje → Usuń hasło**.

## Papierowe oryginały: naklejki ASN i rozdzielacz

Papier, który zostaje w domu, dostaje naklejkę z numerem i kodem QR, np. `ASN00042` ([HOM-162](https://linear.app/pawel-linkshell-homelab/issue/HOM-162)). Paperless odczytuje kod przy imporcie i wpisuje numer w pole **ASN** dokumentu. Szukając oryginału, sprawdzasz ASN w Paperlessie i bierzesz kartkę z segregatora.

**Naklejki.** Arkusz A4 z kolejnymi numerami czeka w FileBrowserze w źródle **do-druku**. Nowy arkusz przygotowuje agent albo Jev na Twoją prośbę. Numery nigdy się nie powtarzają, także gdy wydrukowane naklejki jeszcze nie są użyte.

- Domyślnie: arkusz 189 małych naklejek 25,4 × 10 mm (Avery L4731REV albo zgodne).
- Większe naklejki: 65 sztuk 38,1 × 21,2 mm (Avery L7651), łatwiejsze do zeskanowania telefonem.
- Drukuj w skali 100% („Rzeczywisty rozmiar”), bez dopasowania do strony, inaczej naklejki się rozjadą.

**Jak archiwizować papier:**

1. Naklej naklejkę na pierwszą stronę, w miejscu bez tekstu (najlepiej prawy górny róg).
2. Zeskanuj dokument: Swift Paperless (**+** → **Skanuj**) albo skaner. Paperless sam wpisze ASN. **Skan musi być PDF-em:** ze zdjęcia (JPG) Paperless nie odczyta kodu kreskowego, więc ASN się nie wpisze. Test 16.11: skan PDF z naklejką dał ASN=1 (dokument 589).
3. Odłóż kartkę do segregatora **po kolei według numeru ASN**. Nie trzeba segregować tematycznie: porządek trzyma Paperless.

**Segregatory:**

- Na grzbiecie zakres numerów, np. „ASN 00001–00200”. Pełny segregator zamykasz, a nowy zaczynasz od następnego numeru.
- Wszystkie segregatory trzymaj w jednym stałym miejscu, w kolejności numerów. Znalezienie oryginału: ASN z Paperlessa → segregator z tym zakresem → kartka.
- Dokumenty szczególnie cenne (akty notarialne, dyplomy, dowody własności) możesz trzymać osobno, np. w teczce ognioodpornej. Dostają naklejkę jak każdy dokument, a w Paperlessie tag `ważne`, więc wiadomo, że nie leżą w segregatorze.

**Kilka dokumentów naraz.** Wydrukuj raz `rozdzielacz.pdf` z **do-druku**. Włóż tę kartkę między dokumenty w stosie i zeskanuj całość jako jeden plik. Paperless podzieli skan w miejscach rozdzielacza i usunie jego strony. Kartkę używasz wiele razy.

**Tag z kodu.** Kod QR z tekstem `TAG:auto` (dowolna nazwa tagu po dwukropku) dodaje dokumentowi ten tag.

## Porządek

Schemat zatwierdziłeś 2026-11-09 ([HOM-107](https://linear.app/pawel-linkshell-homelab/issue/HOM-107)). **Typ** mówi, czym jest dokument (jeden), **korespondent**, od kogo jest (jeden), a **tagi**, czego dotyczy (kilka).

- **Typy:** Faktura · Rachunek/paragon · Umowa · Aneks · Wyciąg bankowy · Polisa · Zaświadczenie · Decyzja/pismo urzędowe · PIT/podatki · Dokumentacja medyczna · Recepta/skierowanie · Gwarancja/instrukcja · Świadectwo/dyplom · Inne
- **Tagi obszarów:** dom · mieszkanie-media (prąd, gaz, woda, internet) · auto · finanse · praca · zdrowie · ubezpieczenia · urzędy · zakupy-gwarancje · edukacja
- **Tagi stanu:** `skrzynka` · `do-zapłaty` · `do-zrobienia` · `ważne`. Każdy nowy dokument dostaje `skrzynka` sam. Po przejrzeniu dokumentu (typ, korespondent, tagi) usuń mu ten tag; lista „do przejrzenia” to filtr po tagu `skrzynka`. Pozostałe tagi stanu ustawiasz ręcznie.
- **Korespondenci:** na start nie ma żadnych. Dopisuj ich przy przeglądaniu dokumentów (pole **Korespondent → +**). Po kilkunastu dokumentach Paperless podpowiada ich sam.
- **Co Paperless ustawia sam:** typ i część tagów po typowych zwrotach w treści, np. „Faktura VAT nr” → Faktura, „energia elektryczna” → `mieszkanie-media`, „numer rejestracyjny” → `auto`, „pacjent” → `zdrowie`. Typu „Decyzja/pismo urzędowe” i tagów `dom` i `finanse` Paperless uczy się z Twoich poprawek. Złą podpowiedź popraw w dokumencie. Reguły zmienisz w **Typy dokumentów** i **Tagi** (pole **Dopasowanie**).
- Szukanie: pole na górze strony szuka w treści, tytułach i notatkach.
- **Z poczty:** paragony i rachunki od znanych nadawców (Bolt, Uber, Enea) przychodzą same z tagami `poczta` i `paragon` albo `rachunki` ([Finanse: paragony z poczty](https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/firefly/kod/README.md#paragony-i-rachunki-z-poczty)).

### Pliki na dysku

Paperless zapisuje oryginały pod czytelnymi nazwami: `rok/korespondent/typ – tytuł`, np. `2026/PGE/Faktura – listopad 2026.pdf`. Bez korespondenta folder nazywa się `bez-korespondenta`, a bez typu nazwa to sam tytuł. Znak „/” w nazwie typu zmienia się w „-” (`Rachunek-paragon – …`). Po zmianie typu, korespondenta albo tytułu Paperless sam przenosi plik.

Pliki leżą w `/mnt/crucial/dokumenty/media/documents/originals/` (wersje z tekstem OCR w `archive/`), więc w razie awarii Paperlessa da się je przejrzeć bez niego.

### Import starych dokumentów

Wgraj obecne foldery z laptopa do **do-importu** tak, jak są ([Z laptopa](#z-laptopa)), a ZIP-y do **do-konwersji**. Nazwy podfolderów stają się tagami, więc folder o nazwie tagu (np. `auto`, `zdrowie`) od razu daje właściwy tag. Inne nazwy (np. `stare`) tworzą nowe tagi; usuniesz je albo zmienisz w **Tagach**.

Po imporcie sprawdź w Paperlessie **Zadania**: zakładka **Nieudane** pokazuje pliki, których nie dało się przetworzyć. Paperless odrzuca też duplikaty (ten sam plik drugi raz) z komunikatem „It is a duplicate”; to nie jest błąd.

## Terminy i przypomnienia

Paperless sam wyłapuje z treści dokumentów terminy, przy których trzeba coś zrobić: koniec polisy, termin płatności, najbliższą ratę z harmonogramu, wezwanie do zapłaty, koniec ważności oferty albo umowy ([HOM-163](https://linear.app/pawel-linkshell-homelab/issue/HOM-163)). Najpierw działają stałe reguły, bez AI. Dokumenty, których reguły nie odczytały, oraz dokumenty bez korespondenta albo typu czyta potem Claude ([HOM-166](https://linear.app/pawel-linkshell-homelab/issue/HOM-166), niżej [Co robi Claude](#co-robi-claude)).

Każdy dokument z terminem ma cztery pola (w dokumencie: zakładka **Szczegóły**, na dole):

| Pole | Co znaczy |
|---|---|
| **Termin** | data, do której trzeba coś zrobić |
| **Akcja** | opłacić · odnowić · wypowiedzieć · odpowiedzieć · sprawdzić |
| **Kwota** | kwota do zapłaty, jeśli jest podana wprost |
| **Załatwione** | zaznacz, gdy sprawa jest załatwiona: przypomnienia znikają |

Jak z tego korzystać:

1. **Zobacz, co czeka.** Kafelek **Terminy z dokumentów** na Homepage (Dokumenty → Dokumenty i terminy) pokazuje terminy na 30 dni i te po terminie. To samo jest na początku porannego raportu na iPhonie. W Paperless: widok **Terminy otwarte** (menu po lewej, **Widoki**).
2. **Załatw sprawę i zaznacz „Załatwione”** w dokumencie. Bez tego dokument po terminie zostaje jako alarm: ⚠️ na kafelku, „Terminy” na stronie Start i „dokumenty po terminie” w tytule raportu.
3. **Popraw, gdy reguła się pomyliła.** Zmień pole **Termin** albo **Akcja**. Reguły nigdy nie nadpisują pola, które ma już wartość. Termin niepotrzebny: zaznacz „Załatwione”.
4. **Dodaj termin ręcznie**, gdy reguły go nie znalazły: w dokumencie **Pola własne → Termin** i wpisz datę. Przypomnienia działają tak samo.

Dobrze wiedzieć:

- Nowy dokument dostaje termin do 10 minut po dodaniu.
- Termin starszy niż 14 dni w chwili pierwszego odczytu (stare polisy, spłacone raty) jest zapisywany od razu jako „Załatwione”: widać go w dokumencie, ale nie robi alarmu.
- Jeden dokument ma jeden termin. Z harmonogramu rat reguły biorą najbliższą ratę w dniu odczytu, kolejnych nie przestawiają.
- Reguły szukają daty tuż przy zwrocie, np. „okres ubezpieczenia od … do …”, „termin płatności”, „płatne do”, „oferta ważna do”, „obowiązuje do”, „w terminie do dnia”. Ogólne warunki umów („w terminie 30 dni od…”) nie tworzą terminu. Lista reguł: [`.ai/modules/paperless/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/paperless/kod#terminy-z-dokumentów-hom-163).

### Co robi Claude

Gdy reguły nie znajdą terminu albo dokument bez terminu nie ma korespondenta lub typu, dokument dostaje tag **do-claude**. Claude czyta jego tekst i uzupełnia to, co jest puste: termin, akcję, kwotę, typ, korespondenta, tagi, a tytuł tylko wtedy, gdy nadal jest nazwą pliku. Niczego, co wpisałeś Ty albo reguły, nie zmienia. Działa od 16.11.2026.

- Każdy taki dokument ma notatkę (zakładka **Notatki**) „Uzupełnione przez Claude …” z tym, co zostało zmienione, i tag **uzupełnione-claude**.
- Gdy Claude nie jest pewny albo pyta o coś, co wiesz tylko Ty (np. „Czy kredyt jest już spłacony?”), nic nie zapisuje. Dokument dostaje tag **do-decyzji**, notatkę z propozycją i pytaniem, a pytanie trafia do porannego raportu na iPhonie („❓ Dokumenty do decyzji”). Po decyzji uzupełnij pola i **zdejmij tag do-decyzji**: pytanie zniknie z raportu.
- Claude działa z Twojej subskrypcji Claude, bez płacenia za każde użycie. Ma limit 30 dokumentów na dobę, żeby nie zjadać limitów agentów. Najnowsze dokumenty idą pierwsze; starsze niż tydzień (zaległości, 594 dokumenty 23.11.2026) mają osobną pulę 40 na dobę ([HOM-414](https://linear.app/pawel-linkshell-homelab/issue/HOM-414)).
- Claude podaje też datę dokumentu z treści, ale zapisuje ją tylko tam, gdzie data jest nadal dniem importu albo datą z nazwy pliku. Datę wpisaną przez Ciebie zostawia.
- Do Claude'a trafia tekst dokumentu (przez Claude Code, bez narzędzi). Kopie i oryginały zostają w domu.

### Data dokumentu

Lista dokumentów i widok **Dokumenty wg daty** (na pulpicie i w menu bocznym) sortują po dacie dokumentu, nie po dacie dodania ([HOM-414](https://linear.app/pawel-linkshell-homelab/issue/HOM-414)). Gdy Paperless nie znajdzie daty w treści, bierze dzień importu. Wtedy data dokumentu przychodzi z nazwy pliku (np. `poczta-…-20191210-…` z poczty, `2024-03-25 pkobp.pl …`, `Scan 2026-11-15 …`), z notatką „Data dokumentu … z nazwy pliku”. Datę zmienioną przez Ciebie nic już nie nadpisze.

### Pismo ręczne i zdjęcia notatek

Zwykły OCR (Tesseract) nie czyta pisma ręcznego. Takie dokumenty czyta Claude ([HOM-167](https://linear.app/pawel-linkshell-homelab/issue/HOM-167)). **Na razie wyłączone:** włączymy po naprawie tokenu subskrypcji ([HOM-215](https://linear.app/pawel-linkshell-homelab/issue/HOM-215)) i po porównaniu na 10 dokumentach.

- Działa dla dokumentów z tagiem **ocr-ai**. Paperless nadaje go sam zdjęciom z iPhone'a (pliki `IMG_…`, `.heic`) i wszystkiemu z folderu **notatki** w `do-importu`. Możesz też dodać tag ręcznie do dowolnego dokumentu.
- Rozpoznany tekst trafia na górę treści dokumentu (szukanie go znajdzie) i do notatki „Tekst rozpoznany przez Claude …”. Stary tekst z OCR zostaje niżej. Tag zmienia się na **ocr-ai-gotowe**.
- Claude czyta najwyżej 5 pierwszych stron dokumentu. Działa z Twojej subskrypcji i ma wspólny limit 30 wywołań na dobę z krokiem opisanym wyżej.
- Do Claude'a trafiają obrazy stron (przez Claude Code, bez narzędzi). Kopie i oryginały zostają w domu.

## Home Assistant

Home Assistant pokazuje liczniki Paperlessa i terminy z dokumentów, a gdy termin minie bez „Załatwione”, wysyła powiadomienie na iPhone'a ([HOM-164](https://linear.app/pawel-linkshell-homelab/issue/HOM-164)).

- **Liczniki** (integracja Paperless-ngx): wszystkie dokumenty, dokumenty w skrzynce (tag `skrzynka`), tagi, typy, korespondenci, miejsce na dysku i dostępna aktualizacja Paperlessa. Odświeżanie co 2 minuty.
- **Terminy** (z [Terminów i przypomnień](#terminy-i-przypomnienia)): `sensor.dokumenty_po_terminie` (liczba) i `sensor.najblizszy_termin_z_dokumentow` (data; w atrybutach opis, np. „20.11 opłacić 1 234,50 zł — Polisa OC”). Odświeżanie co 10 minut.
- **Powiadomienie**: przychodzi, gdy liczba dokumentów po terminie rośnie. Po zaznaczeniu „Załatwione” liczba spada i nic nie przychodzi. Poranny raport poczty dalej przypomina o wszystkich zaległych.
- Konto `ha` w Paperlessie ma tylko podgląd. Czujniki stanu Paperlessa (baza, indeks, Celery, Redis…) są celowo niedostępne: wymagają konta administratora.

### Włączenie (Ty, raz)

**1. Integracja Paperless-ngx.** Klucz konta `ha` leży tylko w CT 101. Wyświetl go na `pve` jako root i skopiuj (nie wklejaj go nigdzie poza Home Assistantem):

```bash
pct exec 101 -- cat /opt/paperless/sekrety/ha/token; echo
```

W Home Assistancie: Ustawienia → Urządzenia i usługi → Dodaj integrację → „Paperless-ngx”. Adres `http://192.168.51.12:8000` (koniecznie z `http://`), klucz API z polecenia wyżej, „Weryfikuj certyfikat SSL” wyłączone. Zatwierdź.

**2. Czujniki terminów.** Potrzebny jest dodatek do edycji plików: Ustawienia → Dodatki → Sklep z dodatkami → „File editor” → Zainstaluj → Uruchom → „Otwórz interfejs”. Otwórz `/homeassistant/configuration.yaml` i dopisz na końcu (jeśli plik ma już sekcję `rest:`, dopisz tylko jej elementy):

```yaml
# Terminy z dokumentów Paperlessa (HOM-164): homelab docs/dokumenty.md, „Home Assistant”
rest:
  - resource: http://192.168.51.26:8080/api/terminy/ha
    scan_interval: 600
    sensor:
      - name: Dokumenty po terminie
        unique_id: paperless_terminy_po_terminie
        icon: mdi:file-alert
        state_class: measurement
        availability: "{{ value_json.n_po_terminie is not none }}"
        value_template: "{{ value_json.n_po_terminie }}"
        json_attributes: [po_terminie_opis, aktualne]
      - name: Najbliższy termin z dokumentów
        unique_id: paperless_terminy_najblizszy
        device_class: date
        value_template: "{{ value_json.najblizszy_termin }}"
        json_attributes: [najblizszy_opis, n_30_dni, aktualne]
```

Zapisz. Narzędzia deweloperskie → YAML → „Sprawdź konfigurację” (ma być „Konfiguracja poprawna”) → „Uruchom ponownie” → „Uruchom ponownie Home Assistanta”.

**3. Powiadomienie.** Ustawienia → Automatyzacje i sceny → Utwórz automatyzację → Utwórz nową automatyzację → menu ⋮ → „Edytuj w YAML”. Wklej poniższy kod, podmień `notify.mobile_app_iphone` na tę samą nazwę co w automatyzacji „Poczta - raport dzienny” i zapisz.

```yaml
alias: Dokumenty - termin minął
triggers:
  - trigger: state
    entity_id: sensor.dokumenty_po_terminie
conditions:
  # tylko wzrost liczby; pomija start Home Assistanta (z „niedostępny” na liczbę)
  - condition: template
    value_template: >-
      {{ trigger.from_state.state | int(-1) >= 0
         and trigger.to_state.state | int(0) > trigger.from_state.state | int(0) }}
actions:
  - action: notify.mobile_app_iphone
    data:
      title: "⏰ Dokumenty po terminie: {{ trigger.to_state.state }}"
      message: >-
        {{ state_attr('sensor.dokumenty_po_terminie', 'po_terminie_opis') }}
        · Załatwione? Zaznacz w Paperlessie.
mode: single
```

**4. Sprawdź.** Narzędzia deweloperskie → Stany: `sensor.dokumenty_po_terminie` ma liczbę („niedostępny”, dopóki usługa terminów w Paperlessie nie zrobi pierwszego przebiegu), `sensor.najblizszy_termin_z_dokumentow` datę albo „nieznany”, gdy w 30 dniach nic nie ma. Integracja Paperless-ngx pokazuje urządzenie z licznikami. Wyślij agentowi tylko te dwie linie ze stanami.

## Claude i dokumenty

Agent Claude może szukać i czytać Twoje dokumenty, np. „pokaż polisę OC samochodu” albo „kiedy kończy się gwarancja pralki” ([HOM-165](https://linear.app/pawel-linkshell-homelab/issue/HOM-165)). Służy do tego serwer MCP obok Paperlessa (`http://192.168.51.12:8130`).

- **Tylko odczyt.** Claude nie doda, nie zmieni ani nie usunie dokumentu, tagu ani notatki. Pilnują tego trzy blokady: konto `mcp` w Paperlessie ma tylko prawo podglądu, serwer udostępnia tylko narzędzia do czytania, a każdy agent ma własny klucz.
- **Gdzie działa:** Claude Code w CT 103 (sesje agenta) i Orca w CT 104. Jev z niego nie korzysta: ocenia tylko pytania typu tak/nie i nie czyta plików.
- **Co widzi Claude:** tytuł, typ, tagi, daty, pola własne (np. termin) i rozpoznany tekst dokumentu. Treść wysłana do Claude'a przechodzi przez Anthropic, tak jak cała rozmowa z agentem.
- **Link do dokumentu** w odpowiedzi agenta prowadzi do adresu w domu (`192.168.51.12:8000`).
- Zapis przez MCP (np. tagowanie przez Claude'a) to osobna decyzja po okresie próbnym.

Raz, żeby włączyć to w Orca (CT 104): na `pve` jako root, jedna linia kopiuje klucz `ct104` z CT 101 do konta `dev` w CT 104 i dodaje serwer do Claude Code. Klucz nie pojawia się na ekranie.

```bash
pct exec 101 -- cat /opt/paperless/sekrety/mcp/ct104.token | pct exec 104 -- su - dev -c 'umask 077; mkdir -p ~/.config/homelab; cat > ~/.config/homelab/paperless-mcp; claude mcp add --scope user --transport http paperless http://192.168.51.12:8130/mcp --header "Authorization: Bearer $(cat ~/.config/homelab/paperless-mcp)"; claude mcp list | grep paperless'
```

Wynik: linia `paperless: http://192.168.51.12:8130/mcp (HTTP) - ✔ Connected`.

## Bezpieczeństwo kopii

- Oryginały leżą na dysku Crucial w `/mnt/crucial/dokumenty`. Paperless ich nie zmienia; obok trzyma kopię PDF/A z rozpoznanym tekstem. Oryginały plików z `do-konwersji` (ZIP-y, `.pptx`, Pages, …) są w `dokumenty/oryginaly`.
- Co noc dokumenty trafiają na backup (WD12, grupa `host/documents-auto`, 14 dni i po jednej kopii z każdego miesiąca przez rok). Razem z nimi jest pełny eksport Paperlessa, z którego da się go odtworzyć od zera.
- **Lokalne pliki z laptopa usuwaj dopiero po pierwszym udanym nocnym backupie dokumentów.** Agent potwierdza to w Linear.
