# Dokumenty: jak dodawać i znajdować

Wszystkie dokumenty (PDF-y, skany, zdjęcia dokumentów, TXT, Word/Excel, e-maile) trzymasz w **Paperless-ngx** na serwerze ([HOM-105](https://linear.app/pawel-linkshell-homelab/issue/HOM-105), [HOM-106](https://linear.app/pawel-linkshell-homelab/issue/HOM-106)). Paperless rozpoznaje tekst (także po polsku), więc każdy dokument znajdziesz po słowie z treści. Szczegóły techniczne: [`deploy/paperless`](https://github.com/pawellinkshell/homelab/tree/main/deploy/paperless).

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

## PDF-y z hasłem

Wyciągi, PIT-y i inne PDF-y z hasłem Paperless odblokowuje sam ([HOM-110](https://linear.app/pawel-linkshell-homelab/issue/HOM-110)). Próbuje haseł z Twojej listy; gdy któreś pasuje, dokument dostaje drugą wersję bez hasła, którą da się przeszukiwać. Oryginał z hasłem zostaje jako pierwsza wersja.

**Dodanie hasła do listy** (raz na każde hasło, np. PESEL do PIT-ów), także z iPhone'a:

1. Kliknij kafelek **Hasła do PDF-ów** w Homepage (Start → Dokumenty i hasła). Otworzy się lista workflow w Paperlessie. Poza domem: `https://docs.tail5ef6d5.ts.net/workflows`.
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
2. Zeskanuj dokument: Swift Paperless (**+** → **Skanuj**) albo skaner. Paperless sam wpisze ASN.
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

### Pliki na dysku

Paperless zapisuje oryginały pod czytelnymi nazwami: `rok/korespondent/typ – tytuł`, np. `2026/PGE/Faktura – listopad 2026.pdf`. Bez korespondenta folder nazywa się `bez-korespondenta`, a bez typu nazwa to sam tytuł. Znak „/” w nazwie typu zmienia się w „-” (`Rachunek-paragon – …`). Po zmianie typu, korespondenta albo tytułu Paperless sam przenosi plik.

Pliki leżą w `/mnt/crucial/dokumenty/media/documents/originals/` (wersje z tekstem OCR w `archive/`), więc w razie awarii Paperlessa da się je przejrzeć bez niego.

### Import starych dokumentów

Wgraj obecne foldery z laptopa do **do-importu** tak, jak są ([Z laptopa](#z-laptopa)), a ZIP-y do **do-konwersji**. Nazwy podfolderów stają się tagami, więc folder o nazwie tagu (np. `auto`, `zdrowie`) od razu daje właściwy tag. Inne nazwy (np. `stare`) tworzą nowe tagi; usuniesz je albo zmienisz w **Tagach**.

Po imporcie sprawdź w Paperlessie **Zadania**: zakładka **Nieudane** pokazuje pliki, których nie dało się przetworzyć. Paperless odrzuca też duplikaty (ten sam plik drugi raz) z komunikatem „It is a duplicate”; to nie jest błąd.

## Terminy i przypomnienia

Paperless sam wyłapuje z treści dokumentów terminy, przy których trzeba coś zrobić: koniec polisy, termin płatności, najbliższą ratę z harmonogramu, wezwanie do zapłaty, koniec ważności oferty albo umowy ([HOM-163](https://linear.app/pawel-linkshell-homelab/issue/HOM-163)). Robią to stałe reguły, bez AI. Dokumenty, których reguły nie odczytały, przejdą w kolejnym zadaniu przez Claude'a.

Każdy dokument z terminem ma cztery pola (w dokumencie: zakładka **Szczegóły**, na dole):

| Pole | Co znaczy |
|---|---|
| **Termin** | data, do której trzeba coś zrobić |
| **Akcja** | opłacić · odnowić · wypowiedzieć · odpowiedzieć · sprawdzić |
| **Kwota** | kwota do zapłaty, jeśli jest podana wprost |
| **Załatwione** | zaznacz, gdy sprawa jest załatwiona: przypomnienia znikają |

Jak z tego korzystać:

1. **Zobacz, co czeka.** Kafelek **Terminy z dokumentów** na Homepage (Aplikacje → Dokumenty i hasła) pokazuje terminy na 30 dni i te po terminie. To samo jest na początku porannego raportu na iPhonie. W Paperless: widok **Terminy otwarte** (menu po lewej, **Widoki**).
2. **Załatw sprawę i zaznacz „Załatwione”** w dokumencie. Bez tego dokument po terminie zostaje jako alarm: ⚠️ na kafelku, „Terminy” na stronie Start i „dokumenty po terminie” w tytule raportu.
3. **Popraw, gdy reguła się pomyliła.** Zmień pole **Termin** albo **Akcja**. Reguły nigdy nie nadpisują pola, które ma już wartość. Termin niepotrzebny: zaznacz „Załatwione”.
4. **Dodaj termin ręcznie**, gdy reguły go nie znalazły: w dokumencie **Pola własne → Termin** i wpisz datę. Przypomnienia działają tak samo.

Dobrze wiedzieć:

- Nowy dokument dostaje termin do 10 minut po dodaniu.
- Termin starszy niż 14 dni w chwili pierwszego odczytu (stare polisy, spłacone raty) jest zapisywany od razu jako „Załatwione”: widać go w dokumencie, ale nie robi alarmu.
- Jeden dokument ma jeden termin. Z harmonogramu rat reguły biorą najbliższą ratę w dniu odczytu, kolejnych nie przestawiają.
- Reguły szukają daty tuż przy zwrocie, np. „okres ubezpieczenia od … do …”, „termin płatności”, „płatne do”, „oferta ważna do”, „obowiązuje do”, „w terminie do dnia”. Ogólne warunki umów („w terminie 30 dni od…”) nie tworzą terminu. Lista reguł: [`deploy/paperless`](https://github.com/pawellinkshell/homelab/tree/main/deploy/paperless#terminy-z-dokumentów-hom-163).

## Claude i dokumenty

Agent Claude może szukać i czytać Twoje dokumenty, np. „pokaż polisę OC samochodu” albo „kiedy kończy się gwarancja pralki” ([HOM-165](https://linear.app/pawel-linkshell-homelab/issue/HOM-165)). Służy do tego serwer MCP obok Paperlessa (`http://192.168.51.12:8130`).

- **Tylko odczyt.** Claude nie doda, nie zmieni ani nie usunie dokumentu, tagu ani notatki. Pilnują tego trzy blokady: konto `mcp` w Paperlessie ma tylko prawo podglądu, serwer udostępnia tylko narzędzia do czytania, a każdy agent ma własny klucz.
- **Gdzie działa:** Claude Code w CT 103 (sesje agenta) i Cezar w CT 104. Jev z niego nie korzysta: ocenia tylko pytania typu tak/nie i nie czyta plików.
- **Co widzi Claude:** tytuł, typ, tagi, daty, pola własne (np. termin) i rozpoznany tekst dokumentu. Treść wysłana do Claude'a przechodzi przez Anthropic, tak jak cała rozmowa z agentem.
- **Link do dokumentu** w odpowiedzi agenta prowadzi do adresu w domu (`192.168.51.12:8000`).
- Zapis przez MCP (np. tagowanie przez Claude'a) to osobna decyzja po okresie próbnym.

Raz, żeby włączyć to w Cezarze (CT 104): na `pve` jako root, jedna linia kopiuje klucz `ct104` z CT 101 do konta `dev` w CT 104 i dodaje serwer do Claude Code. Klucz nie pojawia się na ekranie.

```bash
pct exec 101 -- cat /opt/paperless/sekrety/mcp/ct104.token | pct exec 104 -- su - dev -c 'umask 077; mkdir -p ~/.config/homelab; cat > ~/.config/homelab/paperless-mcp; claude mcp add --scope user --transport http paperless http://192.168.51.12:8130/mcp --header "Authorization: Bearer $(cat ~/.config/homelab/paperless-mcp)"; claude mcp list | grep paperless'
```

Wynik: linia `paperless: http://192.168.51.12:8130/mcp (HTTP) - ✔ Connected`.

## Bezpieczeństwo kopii

- Oryginały leżą na dysku Crucial w `/mnt/crucial/dokumenty`. Paperless ich nie zmienia; obok trzyma kopię PDF/A z rozpoznanym tekstem. Oryginały plików z `do-konwersji` (ZIP-y, `.pptx`, Pages, …) są w `dokumenty/oryginaly`.
- Co noc dokumenty trafiają na backup (WD12, grupa `host/documents-auto`, 14 dni i po jednej kopii z każdego miesiąca przez rok). Razem z nimi jest pełny eksport Paperlessa, z którego da się go odtworzyć od zera.
- **Lokalne pliki z laptopa usuwaj dopiero po pierwszym udanym nocnym backupie dokumentów.** Agent potwierdza to w Linear.
