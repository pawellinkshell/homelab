# Homepage — panel startowy homelabu

Konfiguracja [Homepage](https://gethomepage.dev) działającego w CT 109 `krytyczne` (`192.168.51.26`, `ssh krytyczne`) w katalogu `/opt/homepage`, od [HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367). Panel działa także wtedy, gdy CT 101 z aplikacjami stoi.
Panel: <https://lab.home:3000> (logowanie grupą `admin`; `192.168.51.26:3000` odpowiada tylko Caddy i bramce, [HOM-621](https://linear.app/pawel-linkshell-homelab/issue/HOM-621)). Panel rodziny „Dom”: <https://lab.home:3001> (sekcja [Panel „Dom”](#panel-dom)).

## Zasady

- Homepage **linkuje** do dokumentacji (zakładki), nie dubluje jej treści.
- Sekrety nie trafiają do repo. Konfiguracja odwołuje się do nich przez `{{HOMEPAGE_VAR_*}}`, a wartości są w `/opt/homepage/.env` (chmod 600, wzór w `.env.example`).
- Homepage ma własne poświadczenia tylko do odczytu, inne niż token agenta z CT 103:

| Źródło | Poświadczenie | Uprawnienia |
|---|---|---|
| Lenovo PVE | `homepage@pve!homepage` | `PVEAuditor` |
| ASUS PVE | `homepage@pve!homepage` (osobny realm na ASUS-ie) | `PVEAuditor` |
| PBS | `homepage@pbs!homepage` | `Audit` |
| PBS dla `hoststats` (pamięć danych kopii, [HOM-242](https://linear.app/pawel-linkshell-homelab/issue/HOM-242)) | `homepage@pbs!hoststats` (`HOSTSTATS_PBS_TOKEN_ID`, `HOSTSTATS_PBS_TOKEN_SECRET`) | `Audit` na `/datastore/wd12` |
| Glances na obu hostach | użytkownik `glances` + hasło | tylko wtyczki `sensors` i `fs` — patrz [`.ai/platform/services/glances/kod`](../../../platform/services/glances/kod/README.md) |

- **Nie wczytuj `.env` przez `source`/`.`** — przy błędzie składni bash wypisuje linię razem z sekretem. Czytaj pojedyncze zmienne: `grep -m1 '^NAZWA=' .env | cut -d= -f2-`.
- Wklejając sekret przy `read -rsp`, wklej **tylko** wartość. Niepoprawna wartość (np. z cudzysłowem) trafia do YAML-a i psuje wszystkie kafelki naraz.

## Układ panelu

Panel działa jak aplikacja ([HOM-137](https://linear.app/pawel-linkshell-homelab/issue/HOM-137)): menu po lewej (na telefonie dolny pasek) przełącza strony, a każda strona służy jednej potrzebie. Podział stron: [HOM-240](https://linear.app/pawel-linkshell-homelab/issue/HOM-240), osobne strony dla smart home, finansów, dokumentów i zdrowia: [HOM-292](https://linear.app/pawel-linkshell-homelab/issue/HOM-292).

| Strona (zakładka) | Adres | Grupy | Do czego |
|---|---|---|---|
| Start | `/#start` | Stan, Na co dzień (skróty) | stan homelabu w jednym kafelku, pod nim skróty do aplikacji |
| Media i pliki | `/#media-i-pliki` | Zdjęcia, filmy i muzyka; Pliki; Porządek w muzyce | Immich, Jellyfin, Navidrome, FileBrowser, dysk sieciowy, wymiana plików, beets i Essentia |
| Smart home | `/#smart-home` | Dom | Home Assistant, wizjer EZVIZ, plan smart home |
| Finanse | `/#finanse` | Budżet i rozliczenia, Import z banków | Firefly III (z wartością netto), Spliit, import z banków i panel Enable Banking |
| Dokumenty | `/#dokumenty` | Dokumenty i terminy, Poczta i hasła | Paperless, terminy z dokumentów, hasła do PDF-ów, poczta (webmail i archiwum), Vaultwarden |
| Zdrowie | `/#zdrowie` | Dane zdrowotne | Grafana z danymi zdrowotnymi i stan pobierania z Garmina, Withings i Tanity |
| Infrastruktura | `/#infrastruktura` | Hosty, Sieć, Kontrola, Monitoring, Na żywo — Lenovo, Wykresy — 24 h i 7 dni | stan hostów (Lenovo, ASUS, CT 101, CT 103, CT 109) i sieci, testy działania, monitoring (Gatus, Beszel, metryki stosów), wykresy na żywo i historia 24 h / 7 dni |
| Kopie i aktualizacje | `/#kopie-i-aktualizacje` | Kopie zapasowe, Aktualizacje | PBS, nocny `vzdump`, dwa kafelki zbiorcze aktualizacji i Renovate |
| Agenci | `/#agenci` | Claude Code, Dostęp do hostów, Orca i CI | agenci, przełączniki dostępu, limity |
| Audyt | `/#audyt` | Audyt homelaba | małe strony z diagramami: kontekst, kontenery, wdrożenia i klasa C, przypadki użycia, harmonogram, luki ([HOM-422](https://linear.app/pawel-linkshell-homelab/issue/HOM-422)) |
| Linki | `/#linki` | Usługi zewnętrzne, Poza domem (Tailscale), Dokumentacja | GitHub, Linear, Tailscale, adresy spoza domu, dokumentacja |

Zasady układu:

- **Jeden pełny kafelek na host i aplikację.** Aktualizacje i historia są wierszami w kafelkach zbiorczych albo w kafelku hosta. `check_homepage.py` odrzuca powtórzoną nazwę kafelka.
- **Opis kafelka bez poleceń i adresów.** Polecenia są w dokumentacji.
- **Dwa adresy pod każdą aplikacją** ([HOM-292](https://linear.app/pawel-linkshell-homelab/issue/HOM-292)): pod opisem kafelka jest linia z adresem w domu (IP:port) i adresem przez Tailscale. Oba to linki. Kafelek ma pola `lan` (`192.168.51.x:port`, opcjonalnie z `https://` albo `smb://`; `brak`, gdy aplikacja działa tylko przez Tailscale) i `tailscale` (`<nazwa>.tail5ef6d5.ts.net`; `trasa`, gdy spoza domu działa ten sam adres IP przez trasę podsieci `pve`, wtedy linia pokazuje „ten sam adres”). Linię dokłada `custom.js`. Każdy kafelek aplikacji na stronach Media i pliki, Smart home, Finanse, Dokumenty i Zdrowie, który prowadzi do sieci domowej albo tailnetu, musi mieć oba pola; sprawdza to test `hoststats/test_adresy_kafelkow.py` (format i zgodność z `href`), uruchamiany przy zmianach w `hoststats/`; przy każdym PR tę samą regułę sprawdza `.ai/platform/engine/checks/kod/check_homepage.py` ([HOM-297](https://linear.app/pawel-linkshell-homelab/issue/HOM-297)). Te same adresy są też w grupie „Poza domem (Tailscale)” na stronie Linki.
- **Kafelek bez własnej strony** (beets, Essentia) prowadzi do dokumentacji, nie do innej aplikacji.
- Stare adresy przekierowuje `custom.js`: `/#aplikacje` → Media i pliki, `/#automatyzacje` → Dokumenty, `/#kopie` i `/#aktualizacje` → Kopie i aktualizacje, `/#ai` → Agenci.

- **Szukanie:** zacznij pisać w dowolnym miejscu panelu (na telefonie: „Więcej” → „Szukaj w panelu”). Wyszukiwarka znajduje kafelki ze wszystkich stron, także po opisie.
- **Zwijanie:** kliknięcie nagłówka grupy zwija ją i rozwija.
- **Kolor strony:** Smart home, Finanse, Dokumenty i Zdrowie mają własny kolor ikony w menu i nazw grup (bursztyn, zieleń, błękit, róż), żeby od razu było widać, na której stronie jesteś.
- **Liczniki w menu:** liczba przy pozycji Start, Finanse, Dokumenty, Zdrowie, Infrastruktura lub Kopie i aktualizacje mówi, ile spraw tam czeka. Szary: czekające aktualizacje. Żółty: do sprawdzenia. Czerwony: awaria.
- Pasek u góry (procesor, pamięć i dysk CT 109, w którym działa panel, od HOM-367; pamięć i dysk CT 101 są w linii „hosty” kafelka „Stan homelabu”, oraz wyszukiwarka internetowa) jest na każdej stronie; na telefonie zostaje sama wyszukiwarka.
- **Na telefonie i tablecie** (węższym niż 1024 px, [HOM-241](https://linear.app/pawel-linkshell-homelab/issue/HOM-241), [HOM-292](https://linear.app/pawel-linkshell-homelab/issue/HOM-292)): dolny pasek ma Start, Media, Dom, Finanse i „Więcej” (Dokumenty, Zdrowie, Infrastruktura, Kopie i aktualizacje, Agenci, Audyt, Linki, szukanie; licznik „Więcej” sumuje liczniki tych stron). Na tablecie „Więcej” otwiera panel z prawej strony. Na telefonie (węższym niż 640 px) dodatkowo: Media i pliki oraz skróty „Na co dzień” to siatka ikon po 4 w rzędzie z nazwą i kropką stanu, bez opisów i adresów; kafelek z listą od 5 wierszy pokazuje 3, resztę po „Pokaż wszystkie” (poza „Stan homelabu”).
- **Ikona na ekranie początkowym iPhone'a:** Safari → Udostępnij → „Do ekranu początkowego”. Panel otwiera się wtedy bez paska Safari, pod nazwą „Homelab”.

Jak to jest zrobione:

- Strony to zakładki Homepage: każda grupa ma `tab` w `config/settings.yaml` → `layout`. Kolejność wpisów w `layout` to kolejność pozycji menu i grup na stronie.
- Menu boczne i dolny pasek robi `config/custom.css` z paska zakładek Homepage; przycisk „Więcej”, zwijanie list i znaczniki dla iPhone'a dokłada `config/custom.js`. Homepage nie jest modyfikowany: gdy po aktualizacji obrazu styl przestanie pasować, zakładki wracają na górę strony i panel działa dalej.
- **Nowy kafelek** dodaj do istniejącej grupy. **Nowa grupa** musi dostać `tab` w `layout`, inaczej pokaże się na każdej stronie; pilnuje tego `.ai/platform/engine/checks/kod/check_homepage.py`. Nowa strona potrzebuje też ikony w `custom.css` (`#<Nazwa>-tab`, a dla nazwy ze spacjami `[id="<Nazwa>-tab"]`), krótką etykietę na dolny pasek, gdy nazwa jest długa, i miejsce na pasku albo w „Więcej” (lista `MORE` w `custom.js` i lista ukrywanych pozycji w `custom.css`). **Nowa aplikacja** dostaje pola `lan` i `tailscale`.

### Logo banków i firm (HOM-536) { #logo }

- Logo podaje `hoststats` pod `http://192.168.51.26:8080/logo/<id>.svg` (słownik `LOGO` w `hoststats/dziedziny/wspolne.py`, bez serwerów zewnętrznych, doba w pamięci przeglądarki). `<id>` = klucz banku w bank-sync (`ing`, `paypal`, `revolut`, `velobank`, `erste`, `pko`, `alior`) albo pierwsze słowo nazwy zobowiązania w Firefly (`ikano`, `santander`, `bnp`; HOM-540); nieznany `<id>` dostaje ogólną ikonę banku (`bank`).
- Wzór: SVG 64×64, kwadrat z zaokrągleniem `rx="14"` w kolorze marki, biały znak albo napis w środku, `<title>` z nazwą. Nowe logo = jeden wpis w `LOGO`: nazwa, kolor tła, treść SVG (`_word` napis, `_glyph` znak 24×24 np. z Simple Icons, `_bar` pasek pod napisem).
- Kafelek z `services.yaml`: `icon: http://192.168.51.26:8080/logo/<id>.svg`. Kafelek wstawiany przez `custom.js`: `window.hlLogo(id, nazwa)` zwraca gotowy `<img class="hl-logo">` (34 px, zaokrąglenie 8 px, `custom.css`).
- Pliki logo nie leżą w `public` Homepage: manifest stosu ma już limit 40 plików `pve-op`.

## Kafelki

### Co oznaczają dyski

| Etykieta na kafelku | Host | Co to jest |
|---|---|---|
| Dysk systemowy (SSD hosta) | Lenovo, ASUS | Wewnętrzny SSD z systemem PVE (wolumin `pve-root`). Dyski VM/CT na `local-lvm` nie są tu liczone |
| Dysk Crucial X9 Pro (USB) — dane | Lenovo | Zewnętrzny SSD 2 TB pod `/mnt/crucial`; biblioteka Immicha (`/mnt/crucial/immich`). To **dane**, nie kopia zapasowa |
| Dysk WD 12 TB (USB) — kopie PBS | ASUS | Zewnętrzny HDD pod `/mnt/datastore/wd12`; datastore PBS `wd12` z kopiami VM/CT i biblioteki Immicha |


| Grupa | Kafelek | Źródło danych | Co pokazuje |
|---|---|---|---|
| Hosty | Lenovo PVE | `hoststats` (API PVE `pve` + Glances `.10`) | stan, CPU, RAM, goście; temperatura i bateria teraz (historia jest na wykresach, zob. niżej); szacowany czas pracy na baterii; dysk systemowy i Crucial; łącze |
| Hosty | ASUS PVE | `hoststats` (API PVE `pbs` + Glances `.14`) | jw.; dysk systemowy i WD12 |
| Na żywo — Lenovo | Lenovo · procesor, pamięć RAM, ruch sieciowy, temperatura | widżet `glances` Homepage (`http://192.168.51.10:61208`, użytkownik `glances`, hasło `HOMEPAGE_VAR_GLANCES_PASSWORD`) | wykresy z ostatnich ok. 2 min, odczyt co 3 s, dopóki strona jest otwarta; Homepage nie zapisuje tych danych |
| Wykresy — 24 h i 7 dni | Temperatura procesora, Bateria, Internet, Zajętość dysków | `hoststats` (`/wykres/<nazwa>`), widżet `iframe` | historia z bazy `hoststats`, zob. [Wykresy historii](#wykresy-historii) |
| Sieć | Router ASUS RT-AX89X | `hoststats` (`/api/router`): HTTP do panelu, zapytania DNS do routera, TCP do `1.1.1.1:443` i `9.9.9.9:443` | panel, zapasowy DNS, internet i opóźnienie teraz; dostępność internetu 24 h i 7 dni |
| Import z banków | kafelek każdego banku (ING, PayPal, Revolut, VeloBank, Erste…) | `hoststats` (`/api/finanse/banki`, CORS dla panelu): plik stanu `eb-sync.json` z `/opt/firefly/stan`; kafelki wstawia `custom.js` przed kafelkiem „Enable Banking — panel” | logo z `hoststats` `/logo/<bank>.svg`, stan ✅/⚠️/❌ z krótkim powodem, liczba nowych transakcji z ostatniego pobrania, data i godzina pobrania, data końca zgody (⚠️ 14 dni przed końcem, ❌ po terminie); nowy bank pojawia się sam ([HOM-150](https://linear.app/pawel-linkshell-homelab/issue/HOM-150), [HOM-537](https://linear.app/pawel-linkshell-homelab/issue/HOM-537)). `/api/finanse` (zbiorczo) zostaje dla licznika menu i „Do zrobienia dla mnie”. Kafelek „Enable Banking — panel” dostaje z tych samych danych listę wszystkich banków: logo, data końca zgody, pod bankiem konta w Firefly (nazwa, najwyżej 4 ostatnie cyfry; pole `konta` w `eb-sync.json`, [HOM-538](https://linear.app/pawel-linkshell-homelab/issue/HOM-538)) |
| Budżet i rozliczenia | Firefly III | `hoststats` (`/api/finanse/salda`, CORS dla panelu, pamięć 5 min): konta aktywów z API Firefly (`/api/v1/accounts?type=asset`) tokenem tylko do odczytu `HOMEPAGE_VAR_FIREFLY_TOKEN` (ten sam `.env`); kursy walut: średni kurs NBP (tabela A, pamięć 12 h), bez NBP przeliczenie Firefly | zamiast wartości netto: „Na kontach” (suma środków w PLN) i „Karty kredytowe” (zadłużenie); pod spodem `custom.js` wypisuje banki (logo, suma) i ich konta z saldem, konto w walucie jako „100,00 EUR ≈ 425,00 zł”; konta nieaktywne pominięte; karta kredytowa (rola „karta kredytowa” w Firefly) jako zadłużenie, nie środki. Bank konta: `HOSTSTATS_FIREFLY_BANKI` w `.env` (`nazwa konta=klucz;…`, opcjonalnie), potem lista kont banku z bank-sync, nazwa banku w nazwie konta, kod banku w IBAN; reszta w „Inne konta”. Kredyty i pożyczki nie ([HOM-539](https://linear.app/pawel-linkshell-homelab/issue/HOM-539)) |
| Dokumenty i terminy | Terminy z dokumentów | `hoststats` (`/api/terminy/wiersze`): plik stanu z `/opt/paperless/stan` (montowanie tylko do odczytu) | wiersz „Stan”, pod nim do 6 terminów z 30 dni i po terminie: data, tytuł dokumentu i kwota (bez kwoty: akcja); z tytułu znikają części nazwy pliku (rozszerzenie, przedrostek `poczta-`, daty, skróty typu `a347ec1bd8`, długie numery), a gdy nic nie zostaje, wiersz pokazuje „dokument <nr>”; kliknięcie otwiera dokument ([HOM-242](https://linear.app/pawel-linkshell-homelab/issue/HOM-242)); ⚠️ gdy termin minął, a dokument nie ma „Załatwione”; ❌ gdy odczyt terminów nie działa ([HOM-163](https://linear.app/pawel-linkshell-homelab/issue/HOM-163)); te same dane jako liczby dla Home Assistanta: `/api/terminy/ha` ([HOM-164](https://linear.app/pawel-linkshell-homelab/issue/HOM-164)) |
| Poczta i hasła | Poczta (archiwum) | `hoststats` (`/api/poczta`): pliki stanu z `/opt/poczta/stan` (montowanie tylko do odczytu) | stan każdego konta (WP, Gmail, Gmail 2, Gmail 3, Outlook, Hotmail; nieużywane konto: „— nieużywane”): liczba wiadomości, ostatnia udana synchronizacja, błąd; kontener nie działa ([HOM-123](https://linear.app/pawel-linkshell-homelab/issue/HOM-123)); wiersz „Odsiew”: stan odsiewu, liczby etykiet z dzisiaj, raport ([HOM-135](https://linear.app/pawel-linkshell-homelab/issue/HOM-135)) |
| Stan | Stan homelabu | `hoststats` (`/api/summary`) | jedna linia na obszar: hosty, sieć, kopia nocna, aktualizacje, poczta, terminy z dokumentów; 🟢 działa, 🟡 do sprawdzenia, 🔴 awaria. Czekające aktualizacje (🟠) nie zmieniają stanu ogólnego ([HOM-138](https://linear.app/pawel-linkshell-homelab/issue/HOM-138)) |
| Stan | Do zrobienia dla mnie | `hoststats` (`/api/dla-mnie`): Linear i GitHub co 5 min osobnymi kluczami tylko do odczytu (`HOSTSTATS_LINEAR_TOKEN`, `HOSTSTATS_GITHUB_TOKEN`), terminy, zgody banków i raport aktualizacji z danych innych kafelków | co czeka na właściciela: zadania HOM z etykietą `czeka-na-właściciela`, otwarte PR-y (bez szkiców), terminy po terminie i w 7 dni, zgody banków wygasające w 14 dni, aktualizacje Home Assistant OS i AdGuard do kliknięcia; liczba i 3 pierwsze pozycje z każdego źródła, każda z linkiem. Bez klucza źródło pokazuje „⚪ brak klucza”, reszta działa ([HOM-244](https://linear.app/pawel-linkshell-homelab/issue/HOM-244)) |
| Kopie zapasowe | PBS · WD12 | `hoststats` (`/api/pbs`): co 5 min, gdy ASUS działa, czyta `admin/datastore/wd12/status` i `snapshots` własnym tokenem tylko do odczytu i zapamiętuje wynik w SQLite | stan odczytu, zajętość `wd12`, weryfikacja ostatnich kopii, ostatnia kopia i liczba kopii każdej grupy; w dzień dane z ostatniej nocy ([HOM-242](https://linear.app/pawel-linkshell-homelab/issue/HOM-242)). Bez tokenu: „⚪ brak klucza” |
| Kopie zapasowe | Kopia iPhone'a | `hoststats` (`/api/pbs/grupa/iphone-auto`), te same zapamiętane dane PBS | jedna linia: ostatnia kopia grupy `iphone-auto`, weryfikacja, liczba kopii |
| Aktualizacje | Systemy, Aplikacje | `hoststats` (`/api/updates/systemy`, `/api/updates/aplikacje`) | jeden wiersz na host, CT albo aplikację — zob. [Aktualizacje](#aktualizacje) |
| Kopie zapasowe | Ostatni vzdump | hoststats `/api/vzdump` (odczyt API PVE Lenovo `nodes/pve/tasks` co 10 min, HOM-444) | stan z tymi samymi progami co „Stan homelabu” (🔴 nieudana, 🟡 ostrzeżenia lub brak kopii > 36 h), wynik, start i koniec |
| Claude Code | Claude | `claude-gate` na `pve` (`/api/state`) + przełączniki z `custom.js` | dostęp agenta do `pve` i ASUS-a (włączony do / wyłączony), 3 ostatnie polecenia agenta (✅ wpuszczone, ⛔ odrzucone); przełączniki z hasłem właściciela — [`.ai/platform/engine/claude-gate/kod`](../../../../.ai/platform/engine/claude-gate/kod/README.md) |
| Dostęp do hostów | Bramka pasa 2 | `claude-gate` na `pve` (`/api/lane2`) | tryb (cień / ocenia i wykonuje), liczniki dnia (bez kliknięcia, zatrzymane, z kliknięciem), postęp trybu cienia i 3 ostatnie decyzje z warstwą — [Bramka pasa 2](../../../platform/engine/claude-gate/kod/README.md#bramka-pasa-2-polecenia-root-agenta-bez-kliknięcia) ([HOM-131](https://linear.app/pawel-linkshell-homelab/issue/HOM-131)) |
| Usługi zewnętrzne | GitHub, Linear, Tailscale, OpenRouter | — (same linki) | repo i PR-y na GitHubie; aktywne zadania HOM w Linearze; konsola Tailscale i pobranie klienta; klucze OpenRouter (Jev, [HOM-72](https://linear.app/pawel-linkshell-homelab/issue/HOM-72)) |
| Poza domem (Tailscale) | Filmy, Muzyka, Finanse, Import, Rozliczenia, Dokumenty, Poczta, Hasła, Zdjęcia, Dom, Pliki, Dostępność usług, Kontenery, Zdrowie, Wymiana plików | — (zakładki w `bookmarks.yaml`) | adresy `*.tail5ef6d5.ts.net` do użycia spoza domu; `check_homepage.py` pilnuje, żeby każdy adres `tailscale:` z kafelków miał tu zakładkę ([HOM-445](https://linear.app/pawel-linkshell-homelab/issue/HOM-445)) |

„Zasilanie: NA BATERII” oznacza zanik prądu albo odłączony zasilacz. Glances (psutil) raportuje „zasilacz” także wtedy, gdy limit ładowania trzyma baterię poniżej 100%.

ASUS jest włączany tylko na nocny backup, więc poza oknem ok. 01:00–04:47 kafelek ASUS PVE ma jedną linię: „uśpiony · następny backup ok. 01:00 · ostatnie dane z …” (`/api/asus/wiersze`; nocą pełne wiersze), a kafelek „PBS · WD12” pokazuje dane zapamiętane ostatniej nocy. „Ostatni vzdump” czyta dane z Lenovo i działa zawsze; nieudaną albo brakującą nocną kopię pokazuje też „Stan homelabu”.

Glances zwraca listy, a kafelki biorą pozycje `sensors.0`, `fs.0`, `fs.1`. Kolejność jest stała dzięki filtrom `show` w `/etc/glances/glances.conf` na hostach (patrz [`.ai/platform/services/glances/kod`](../../../platform/services/glances/kod/README.md)) — bez nich pierwszy czujnik zależy od kolejności ładowania sterowników.

## Zbieracz `hoststats`

Kafelki hostów czytają dane z kontenera `hoststats` (ten sam stos compose, plik [`hoststats/hoststats.py`](hoststats/hoststats.py) z serwerem HTTP i moduły dziedzinowe w [`hoststats/dziedziny/`](hoststats/dziedziny/) — `hosty`, `kopie` (ASUS, PBS, vzdump, zrzuty, poza domem), `aktualizacje`, `uslugi` (poczta, finanse, zdrowie, „Dom”, dokumenty), `podsumowanie` (też „Do zrobienia dla mnie”) i `wspolne`; najwyżej kilka plików, bo `pve-op` wdraża do 40 plików na stos, [HOM-448](https://linear.app/pawel-linkshell-homelab/issue/HOM-448); sama biblioteka standardowa Pythona). Co minutę pyta Glances i API PVE obu hostów, zapisuje temperaturę i baterię w SQLite (`/opt/homepage/hoststats-data/`, historia 8 dni) i oddaje gotowe opisy pod `http://hoststats:8080/api/lenovo|asus`. Port `8080` jest opublikowany na `192.168.51.26` (CT 109), żeby hosty mogły wysłać raport aktualizacji (zob. niżej), a przeglądarka mogła odczytać liczniki menu (zob. „Podsumowanie”).

| Oznaczenie | Znaczenie |
|---|---|
| 🟢 / 🟡 / 🔴 temperatura | < 70 °C w normie · 70–84 °C podwyższona · ≥ 85 °C wysoka |
| 🔴 NA BATERII | Glances zgłasza rozładowanie i bateria nie jest pełna albo jej poziom spadł o ≥ 1 pkt w 15 min |
| 🟢 pełna, poziom nie spada | Bateria 100 % zgłasza „Discharging” (zdarza się w ASUS-ie), ale poziom stoi — zasilacz podłączony |
| Czas pracy na baterii | Szacunek liniowy do 5 % z tempa rozładowania zmierzonego przez `hoststats` (sesja na baterii ≥ 10 min i spadek ≥ 2 pkt). Na baterii: 🟢 ≥ 1,5 h · 🟡 0,5–1,5 h · 🔴 < 0,5 h pozostało. Na zasilaczu: wynik ostatniego pomiaru z datą. Zależy od obciążenia w czasie pomiaru i zużycia baterii |
| Łącze sieciowe hosta | Wynegocjowana prędkość karty (Glances `network`) i bieżący ruch. 🟡 gdy prędkość < oczekiwanej: Lenovo `enx6c1ff7d340ad` 2,5 Gb/s (USB 2,5 GbE — port 10G routera), ASUS `nic0` 1 Gb/s |
| Router — dostępność internetu | Odsetek minutowych pomiarów, w których odpowiedział `1.1.1.1:443` lub `9.9.9.9:443`; „bez internetu: ok. N min” = liczba nieudanych pomiarów. Router nie ma API tylko do odczytu, więc nie pokazujemy klientów, ruchu WAN ani Wi-Fi |
| 🟢 / 🟡 / 🔴 dysk | < 80 % · 80–89 % · ≥ 90 % zajętości |
| 🌙 uśpiony | ASUS poza oknem nocnego backupu — normalny stan |

Wykresy i min/maks liczone są z odczytów co minutę, więc krótkie skoki poniżej minuty mogą umknąć. Progi i hosty są na górze `hoststats/dziedziny/hosty.py`; kafelki kontenerów (`LXC_TILES`) w `hoststats.py`.

### Stan modułów (`/api/moduly`)

Jeden kafelek „Stan modułów” (grupa „Monitoring”) pokazuje stan, który moduły same publikują w CT 101 ([HOM-1992](https://linear.app/pawel-linkshell-homelab/issue/HOM-1992)). Pliki czyta i ocenia `metryki-stan`, a `hoststats` tylko rysuje wynik i nie zna nazw modułów, więc nowy moduł nie wymaga tu zmiany.

- ✅ dane w terminie, ⚠️ dane po terminie albo bez daty (wiersze z `⏳` są wyszarzone), ❌ brak pliku, błąd modułu albo dane starsze niż trzykrotny termin (wtedy bez wartości).
- Gdy ostatni odczyt z CT 101 ma ponad 10 minut, żaden moduł nie ma ✅.

### Wykresy historii

[HOM-243](https://linear.app/pawel-linkshell-homelab/issue/HOM-243). `hoststats` rysuje wykresy sam, jako SVG w małej stronie HTML ([`hoststats/wykresy.py`](hoststats/wykresy.py)): bez JavaScriptu, bez bibliotek i bez niczego z internetu. Panel osadza stronę widżetem `iframe` z `https://lab.home:8080/wykres/<nazwa>`, więc przeglądarka musi widzieć ten adres (w domu tak; przez Tailscale tylko z włączonym Tailscale).

| Strona | Wykresy | Kolory |
|---|---|---|
| `temperatura` | Lenovo, ASUS: najwyższa temperatura w każdym odcinku | jak kafelek hosta: 🟢 < 70 °C · 🟡 70–84 °C · 🔴 ≥ 85 °C |
| `bateria` | Lenovo, ASUS: najniższy poziom w każdym odcinku | 🟢 zasilacz · 🟡 praca na baterii · 🔴 < 20 % |
| `internet` | opóźnienie (średnia) i pasek dostępności | 🟡 opóźnienie > 80 ms; pasek jak „Dostępność internetu”: 🟢 100 % · 🟡 ≥ 99 % · 🔴 mniej |
| `dyski` | dysk systemowy Lenovo i ASUS-a, Crucial X9 Pro, WD 12 TB | 🟢 < 80 % · 🟡 80–89 % · 🔴 ≥ 90 % |
| `goscie` | jeden wiersz na każdy działający kontener (CT) i maszynę wirtualną (VM) na Lenovo i ASUS-ie | jak `dyski` |

- Przełącznik „24 h · 7 dni” na górze wykresu to zwykły odnośnik (`?zakres=24h` albo `?zakres=7d`). Odcinek ma 5 min w widoku 24 h i 30 min w widoku 7 dni. Przerwa w linii oznacza brak odczytów (ASUS śpi w dzień).
- Po prawej: wartość teraz (odczyt nie starszy niż 10 min, inaczej „uśpiony” albo „brak odczytu”) i zakres min–maks z wybranego okresu; przy dyskach zmiana w okresie.
- Zajętość dysków `hoststats` zapisuje co 10 min w tabeli `disks` (historia 8 dni, jak temperatura i bateria). Dla dysków ASUS-a „teraz” to ostatni nocny odczyt.
- Kafelek „Zajętość dysków” ma drugi przełącznik „Hosty · CT i VM” ([HOM-293](https://linear.app/pawel-linkshell-homelab/issue/HOM-293)): widok `goscie` w tej samej ramce. Zajętość CT pochodzi z listy gości w API PVE, zajętość VM z agenta QEMU (systemy plików na dyskach VM, bez obrazów tylko do odczytu). Wystarcza token tylko do odczytu `homepage@pve!homepage` (PVEAuditor). VM bez agenta nie ma wiersza. Gość, który był w okresie, a teraz nie działa, ma szary napis „wyłączony”; goście ASUS-a w dzień pokazują ostatni nocny odczyt.
- Strona odświeża się sama co 5 min. Nagłówek `Content-Security-Policy` zabrania wczytywania czegokolwiek z zewnątrz i pozwala osadzić stronę tylko w panelu (`frame-ancestors`, adres z `HOSTSTATS_PANEL_ORIGIN`).
- Wysokość ramek ustawia `config/custom.css` (sekcja „Wykresy historii”), osobno dla stron z 1, 2 i 3 wykresami.

Testy: `python3 .ai/modules/homepage/kod/hoststats/test_wykresy.py`.

Kafelek **Agenci → Czynności agentów** (`/api/agenci`, [HOM-133](https://linear.app/pawel-linkshell-homelab/issue/HOM-133)) pokazuje blok `agents` z raportu aktualizacji `pve`: liczniki pasów 1–3 z dzisiaj i z 7 dni. Znaczenie liczników opisuje [Bramka pasa 2](../../../platform/engine/claude-gate/kod/README.md#kafelek-na-homepage).

### Podsumowanie (`/api/summary`)

`hoststats` składa stan z gotowych opisów kafelków i z ostatniego zadania `vzdump` (API PVE Lenovo, odczyt co 10 min):

| Linia | Skąd | Kiedy 🟡 / 🔴 |
|---|---|---|
| Hosty | kafelki hostów: stan, goście, temperatura, bateria, dyski, łącze | każde pole z 🟡/⚠️ albo 🔴; uśpiony ASUS jest w porządku |
| Hosty: dysk CT 101 | PVE API, lista gości (`disk`/`maxdisk` CT 101), pole `dysk_ct101` (HOM-249, od HOM-367 z PVE, bo `hoststats` działa w CT 109) | 🟡 ≥ 85 %, 🔴 ≥ 95 %; opis: [Monitoring](../../../infra/compute/docker/kod/README.md#dysk-ct-101-polityka-miejsca) |
| Dysk CT 110 (tylko pole) | PVE API, lista gości (`disk`/`maxdisk` CT 110), pole `dysk_ct110` ([HOM-1006](https://linear.app/pawel-linkshell-homelab/issue/HOM-1006)); nie zmienia linii „Hosty”, czyta je sonda Gatus „CT 110 dysk” | alarm Gatus ≥ 70 % |
| Hosty: pamięć CT 101 | PVE API `nodes/<węzeł>/lxc` (`mem`/`maxmem` CT 101, ten sam odczyt co kafelek Lenovo), pole `pamiec_ct101` (HOM-358) | 🟡 ≥ 85 %, 🔴 ≥ 95 %; opis: [Monitoring](../../../infra/compute/docker/kod/README.md#pamięć-ct-101-limity-kontenerów) |
| Sieć | kafelek routera: internet, DNS routera, panel | jw. |
| Kopia nocna | ostatnie zadanie `vzdump` | 🔴 zadanie nieudane; 🟡 kopia z ostrzeżeniami (`WARNINGS`), ostatnia udana kopia starsza niż 36 h albo brak odczytu z PVE od 30 min |
| Aktualizacje | wiersze kafelków „Systemy” i „Aplikacje” | 🟡 stary raport albo brak danych; 🟠 czekające aktualizacje to stan zwykły |
| Poczta | kafelek „Poczta (archiwum)” | ⚠️ → 🟡, ❌ → 🔴 |

Pole `menu` zawiera liczniki dla pozycji menu: Start (pozycje kafelka „Do zrobienia dla mnie”; 🟡 gdy coś jest po terminie albo zgoda banku wygasła), Finanse (stan importu z banków z 🟡/🔴), Dokumenty (poczta i terminy z 🟡/🔴), Zdrowie (pobieranie danych zdrowotnych z 🟡/🔴), Infrastruktura (hosty i sieć), Kopie i aktualizacje (kopia nocna i wiersze aktualizacji z 🟠/🟡). Klucz to nazwa zakładki. Czyta je `custom.js` w przeglądarce prosto z `http://192.168.51.26:8080/api/summary`, dlatego ten jeden adres odpowiada z nagłówkiem CORS dla panelu (`HOSTSTATS_PANEL_ORIGIN`, domyślnie `http://192.168.51.26:3000`). Gdy `hoststats` nie odpowiada, liczniki znikają.

Testy: `python3 .ai/modules/homepage/kod/hoststats/test_hoststats_summary.py` (uruchamia je też `run_checks.py`).

## Aktualizacje

Grupa „Aktualizacje” ([HOM-42](https://linear.app/pawel-linkshell-homelab/issue/HOM-42), od [HOM-240](https://linear.app/pawel-linkshell-homelab/issue/HOM-240) dwa kafelki zbiorcze) jest na stronie Kopie i aktualizacje:

- **Systemy** (`GET /api/updates/systemy`): wiersz na host Proxmox (stan pakietów, restart, wersja PVE) i na każdy CT z `LXC_TILES` (pakiety; auto-poprawki tylko, gdy coś jest nie tak).
- **Aplikacje** (`GET /api/updates/aplikacje`): wiersz na stos Docker w CT 101 i CT 109 (kontenery WUD pogrupowane po `com.docker.compose.project`, nazwy w `STACK_NAMES`: stosy z `module.yaml` (klucz `hoststats`) z bloku generowanego w `hoststats/dziedziny/wspolne.py` przez `python3 .ai/platform/engine/okf/kod/module_contracts.py --write`, pozostałe ręcznie w `aktualizacje.py`; tak samo kafelki kontenerów usług i nazwy na kafelku „Zrzuty baz”, [HOM-1039](https://linear.app/pawel-linkshell-homelab/issue/HOM-1039)), AdGuard Home i Home Assistant OS. „✅ aktualne” albo „🟠 kontener → wersja”.

Oba kafelki kończą się wierszem „Sprawdzono”. Kliknięcie wiersza otwiera stronę szczegółów `http://192.168.51.26:8080/szczegoly/<pozycja>` (`lenovo`, `asus`, `ct101`…, `stos-<projekt>`, `adguard`, `homeassistant`): pełna lista czekających pakietów albo obrazów stosu ([HOM-242](https://linear.app/pawel-linkshell-homelab/issue/HOM-242)). Szczegóły jednej usługi (wersja obecna i dostępna, lista pakietów) są dalej pod `GET /api/updates/<usługa>` (np. `ct101`, `lenovo`, `immich`). Te adresy zostają bez zmian, bo czytają je inne narzędzia. Dane pochodzą z trzech źródeł:

| Źródło | Kafelki | Jak |
|---|---|---|
| Raporty [`update-report`](../../../infra/updates/update-report/kod/README.md) z hostów | Systemy (hosty i CT), w Aplikacjach: AdGuard Home, Home Assistant OS | Host wysyła `POST /api/report/<host>` co godzinę. `hoststats` przyjmuje raport `pve` tylko z `192.168.51.10`, a `pbs` tylko z `192.168.51.14` (inaczej 403). Zapis w `hoststats-data/reports/`. Wiersz CT dopisuje „auto-poprawki”, gdy [`unattended-upgrades`](../../../infra/updates/unattended-upgrades/kod/README.md) ma ostrzeżenie (wyłączone, błąd) |
| What's Up Docker (WUD) | Aplikacje: wszystkie stosy Docker w CT 101 i CT 109 | Kontener `wud` w stosie [`metryki`](../../metryki/kod/README.md) w CT 101 co 6 h sprawdza w rejestrach nowsze wersje obrazów działających kontenerów. Kontenery CT 109 widzi osobny WUD ze stosu [`wud-krytyczne`](../../wud-krytyczne/kod/README.md) (`http://192.168.51.26:8190`, token `HOSTSTATS_WUD_KRYTYCZNE_TOKEN`, [HOM-368](https://linear.app/pawel-linkshell-homelab/issue/HOM-368)); `hoststats` łączy oba odczyty, a wiersz „What's Up Docker (CT 109)” ostrzega, gdy drugi WUD nie odpowiada. `hoststats` co 10 min czyta `http://192.168.51.12:8190/api/containers` |
| GitHub (wydania) | Aplikacje: AdGuard Home, Home Assistant OS | `releases/latest` repozytoriów `AdGuardTeam/AdGuardHome` i `home-assistant/operating-system`, co 6 h, bez tokenu |

| Oznaczenie | Znaczenie |
|---|---|
| ✅ | Brak aktualizacji |
| 🟠 | Jest nowsza wersja albo pakiety do aktualizacji (z liczbą poprawek bezpieczeństwa) |
| 🔄 restart | Zainstalowano nowsze jądro, host działa na starym |
| 🔄 restart kontenera zalecany | W kontenerze LXC jest `/run/reboot-required` po poprawce z `unattended-upgrades` |
| ⚠️ stary raport | Raport z `pve` ma ponad 3 h. Dla ASUS-a nie ostrzegamy, bo jest włączany tylko nocą |
| „ustala Immich” | Obraz Postgresa Immicha: wersję wyznacza Immich, więc nie liczymy go jako aktualizacji (WUD proponuje nowszego Postgresa) |

WUD i Renovate muszą mieć ten sam zakres wersji, inaczej kafelek jest stale 🟠. Obraz `python` (`hoststats`) ma etykietę `wud.tag.include` z ograniczeniem do wydań 3.13.x, tak jak reguła w `renovate.json` ([HOM-50](https://linear.app/pawel-linkshell-homelab/issue/HOM-50)).

Kafelek „Renovate” ([HOM-48](https://linear.app/pawel-linkshell-homelab/issue/HOM-48)) to link do panelu Mend (`developer.mend.io/github/pawellinkshell/homelab`) z logami zadań Renovate. Nie pokazuje liczby otwartych PR-ów: repo jest prywatne, a odczyt z API GitHuba wymagałby tokenu. Sam Renovate opisuje [`.ai/platform/services/smoke/kod/README.md`](../../../platform/services/smoke/kod/README.md#faza-4-renovate-i-wdrażanie-obrazów) (Faza 4).

**WUD niczego nie aktualizuje.** Nie ma skonfigurowanych triggerów. Do Dockera ma dostęp tylko do odczytu przez `docker-socket-proxy` (`CONTAINERS`, `IMAGES`, `INFO`, bez `POST`) i nie dostaje gniazda Dockera. Interfejs WUD nie jest publikowany.

WUD 9 nie uruchomi się bez konta administratora:

- dane konta są w CT 101 w `/opt/metryki/wud.env` (chmod 600, wzór w [`wud.env.example`](../../metryki/kod/wud.env.example)) i tylko kontener `wud` czyta ten plik;
- przy pierwszym wdrożeniu agent wygenerował wartości na hoście (`openssl rand`) i ich nie wypisał;
- `hoststats` czyta API tokenem WUD z zakresem `read` (`HOSTSTATS_WUD_TOKEN` w `.env`), utworzonym przez `POST /api/profile/tokens`.

Kopie plików sprzed wdrożenia w CT 101 mają sufiks `.bak-hom42`.

## Widoczność aktualizacji (faza 2, HOM-42)

[HOM-42](https://linear.app/pawel-linkshell-homelab/issue/HOM-42), wdrożone 2026-11-07. Tylko widoczność: nic się samo nie aktualizuje.

| Kafelek | Skąd dane |
|---|---|
| Lenovo PVE, ASUS PVE/PBS | [`update-report`](https://github.com/pawellinkshell/homelab/tree/main/.ai/infra/updates/update-report/kod) na hoście co godzinę: pakiety apt (z poprawkami bezpieczeństwa), wersje PVE/PBS, potrzeba restartu po nowym jądrze |
| Systemy CT 101, 102, 103 | `update-report` na `pve`: `apt list --upgradable` w każdym uruchomionym kontenerze |
| Aplikacje (jeden wiersz na stos w CT 101) | What's Up Docker w stosie Homepage: porównuje tagi działających obrazów z rejestrem |
| AdGuard Home, Home Assistant OS | Wersja z `update-report` (`pct exec 102`, `qm agent 100`) i najnowsze wydanie z GitHuba |

**Pomarańczowy wiersz w kafelku „Aplikacje”** ([HOM-248](https://linear.app/pawel-linkshell-homelab/issue/HOM-248)) ma trzy możliwe przyczyny:

1. Działający kontener ma starszy obraz niż `main`, czyli PR Renovate jest scalony, ale nie wdrożony. Sprawdzenie: `ssh pve-op diag 101 docker` i porównanie z `deploy/<stos>/docker-compose.yml`. Rozwiązanie: wdrożenie (procedura w [README smoke](../../../platform/services/smoke/kod/README.md#procedura-wdrożenia-agent)).
2. Jest nowsze wydanie, a PR Renovate czeka (sobota 06:00–09:59) albo wymaga zgody w Dependency Dashboard (wersja główna).
3. Fałszywy alarm, gdy WUD proponuje inny wariant tagu niż ten w repo (np. `8.10.3-alpine3.23` zamiast `8.10.3-alpine`) albo wersję, którą `renovate.json` celowo blokuje (np. Gotenberg 9). Rozwiązanie: etykieta `wud.tag.include` w compose z tym samym wzorcem co w Renovate (`$$` to dosłowny `$`).

Raporty i opisy obsługuje `hoststats` w CT 101. Szczegóły techniczne: [`.ai/modules/homepage/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/modules/homepage/kod#aktualizacje).

**Pierwszy odczyt (2026-11-07 13:28):**

| Kafelek | Stan |
|---|---|
| Lenovo PVE | 64 pakiety, w tym 6 poprawek bezpieczeństwa; PVE 9.2.21 → 9.2.26 |
| ASUS PVE/PBS | 28 pakietów, w tym 1 poprawka bezpieczeństwa; PVE 9.2.25 → 9.2.26, PBS 4.2.8-1 → 4.2.9-1 |
| CT 101 / 102 / 103 | 11 / 7 / 54 pakiety; w tym 6 / 6 / 31 poprawek bezpieczeństwa |
| Immich | v3.3.5 → v3.3.6 |
| Vaultwarden | 1.37.4 → 1.37.5; Tailscale v1.104.2 → v1.104.4 |
| Homepage | `python` dla hoststats 3.13 → 3.15 |
| AdGuard Home | 0.107.79 → 0.107.80 |
| Home Assistant OS | 18.3 → 18.5 |

Instalacją tych aktualizacji zajmą się następne fazy: 3 (LXC), 4 (obrazy Docker) i 5 (hosty).

## Panel „Dom”

Drugi Homepage z tego samego obrazu dla rodziny ([HOM-245](https://linear.app/pawel-linkshell-homelab/issue/HOM-245)): kontener `homepage-dom` w tym stosie, konfiguracja w [`dom/`](dom/), port `3001` (`http://192.168.51.26:3001`), adres dla ludzi `https://lab.home:3001` (Caddy w CT 107). Na iPhonie: Safari → Udostępnij → „Do ekranu początkowego”, nazwa „Dom”.

- **Co jest:** skróty do wszystkich aplikacji dla rodziny (decyzja właściciela 15.11.2026) dużymi ikonami i jedna linia „🟢 Wszystko działa / 🔴 Nie działa: …”. Linia pochodzi z `hoststats` (`GET /api/dom`): ostatni wynik sond Gatusa tylko dla aplikacji z tego panelu; nazwy sond są w `DOM_APPS` w `hoststats.py` (test pilnuje, że są w `gatus/config.yaml`).
- **Czego nie ma:** hostów, agentów, kopii, aktualizacji, liczników, przełączników Claude'a, widżetów z danymi aplikacji (saldo, liczby dokumentów) i narzędzi administratora (Immich Power Tools, Beszel, Gatus, Proxmox). Poza panelem zostają też aplikacje z danymi tylko właściciela: webmail (jego skrzynki), Grafana zdrowia, wymiana plików.
- **Kto widzi:** po włączeniu jednego logowania ([HOM-317](https://linear.app/pawel-linkshell-homelab/issue/HOM-317)) blok `lab.home:3001` dostaje `import sso admin,rodzina`; grupy w [`.ai/modules/pocket-id/kod/README.md`](../../pocket-id/kod/README.md#grupy-i-panele). Do tego czasu panel otwiera każdy w domowej sieci, ale pokazuje tylko skróty, a każda aplikacja ma własne konto.
- **Nowa aplikacja dla rodziny:** kafelek w `dom/services.yaml` (bez widżetu z danymi), a gdy ma sondę Gatusa, wpis w `DOM_APPS`. Link tylko `https://lab.home:<port>` (bez `http://` i IP); wyjątek: Vaultwarden przez Tailscale. Pilnuje tego `python3 hoststats/test_dom_linki.py` ([HOM-446](https://linear.app/pawel-linkshell-homelab/issue/HOM-446)).
- Bez `.env` i sekretów. Kopia: konfiguracja w repo, kontener nie ma danych (vzdump CT 109 i tak obejmuje `/opt/homepage/dom`). Aktualizacje: ten sam przypięty obraz co panel admina (Renovate zmienia oba wpisy w `docker-compose.yml`, WUD widzi kontener `homepage-dom`).

## Audyt (HOM-415, HOM-422) { #audyt }

Zakładka „Audyt” ma kafelki z małymi stronami. Każda strona opisuje jeden temat: dwa, trzy zdania wstępu, diagram i legendę (automatyczne, hybrydowe, ręczne) z paskiem udziału.

| Kafelek | Strona | Co pokazuje |
|---|---|---|
| Kontekst | `audyt/kontekst.html` | C4 poziom 1: rodzina, właściciel, homelab i usługi spoza domu |
| Kontenery i adresy | `audyt/kontenery.html` | C4 poziom 2: maszyny, CT i VM z adresami, Tailscale, kto z kim się łączy, tabela adresów |
| Wdrożenia i klasa C | `audyt/fabryka.html` | plan [HOM-579](https://linear.app/pawel-linkshell-homelab/issue/HOM-579) (etapy 1–6), tablica: każdy folder `deploy/` z lampkami wdrożenie, smoke, wycofanie, start po scaleniu, kto scala dziś i po planie; tabela „Kto scala które pliki” (reguły `automerge`). Dawny diagram „Ciemna fabryka” jest teraz w `przypadki.html#fabryka` (manifest ma limit 40 plików). Na telefonie (< 640 px) wiersze obu tabel są kartami |
| Przypadki użycia | `audyt/przypadki.html` (każdy przypadek pod `#id`, np. `przypadki.html#nocna-kopia`; droga zmiany pod `#fabryka`) | po jednym diagramie sekwencji: nowa usługa, Renovate, nocna kopia, dokument z maila, polecenie na hoście, prośba do właściciela |
| Harmonogram | `audyt/harmonogram.html` | doba (wykres Gantta według hostów) i tydzień, zadania co kilka minut |
| Luki i rozbieżności | `audyt/luki.html` | rodzaje luk, obszary z ich liczbą, lista z filtrem |
| Pełna mapa | `audyt/index.html` | dawna jedna strona ([HOM-415](https://linear.app/pawel-linkshell-homelab/issue/HOM-415)): wszystko naraz |

- **Gdzie działa:** statyczne pliki w `.ai/modules/homepage/kod/audyt/` w kontenerze `homepage` (katalog montowany tylko do odczytu w `/app/public/audyt`). Bez nowego kontenera i portu; działa w LAN i przez trasę Tailscale jak reszta panelu.
- **Diagramy:** Mermaid rysuje je w przeglądarce z kopii w repo, bez CDN. Kopia leży w częściach `audyt/lib/mermaid-1.js` … `mermaid-7.js`, bo pve-op wdraża pliki do 1 MiB; strona skleja je w jeden skrypt. Licencja MIT jest na początku `mermaid-1.js`. Za szeroki diagram otwiera się w pełnym rozmiarze z przewijaniem; przycisk „Dopasuj do okna” pokazuje całość.
- **Odświeżenie danych:** `python3 .ai/modules/homepage/kod/audyt-budowa/buduj.py` składa wszystkie strony z [`.ai/modules/homepage/kod/audyt-budowa/audyt.json`](audyt-budowa/audyt.json) (obszary, przepływy, kontekst C4, kontenery, ciemna fabryka, przypadki użycia, rozbieżności), timerów w `deploy/**`, `[apps]` z `.ai/platform/services/pve-op/kod/policy.toml`, manifestów, kafelków, tabeli adresów z [`.ai/infra/nodes/network/kod/README.md`](../../../infra/nodes/network/kod/README.md#szybkie-linki-do-hostów-proxmox) i indeksu kart OKF. Wspólny szablon stron to `.ai/modules/homepage/kod/audyt-budowa/strona.html`, strony buduje `.ai/modules/homepage/kod/audyt-budowa/strony.py`. Strona z innego zadania to plik `.ai/modules/homepage/kod/audyt-budowa/strony/<nazwa>.json` (tytuł, kolejność, opis, diagramy, tabele). Mapa kafelków na stronie „Panel Homepage” bierze nazwy, grupy, strony i kolejność kafelków z `config/services.yaml` i zakładek w `settings.yaml` (`.ai/modules/homepage/kod/audyt-budowa/kafelki.py`, [HOM-447](https://linear.app/pawel-linkshell-homelab/issue/HOM-447)); resztę kolumn opisuje `opisy_kafelkow` w `.ai/modules/homepage/kod/audyt-budowa/strony/homepage.json` pod kluczem `<grupa> / <kafelek>`. Nowy albo przemianowany kafelek bez wpisu zatrzymuje budowę. Tak samo nowy plik `*.timer` w `deploy/` bez wpisu w `timer_meta` w `audyt.json` (nazwa, obszar, host; [HOM-471](https://linear.app/pawel-linkshell-homelab/issue/HOM-471)). Pole `deploy` w `coverage_meta` liczy się tylko dla folderów, których pve-op nie wdraża (spoza `[apps]` i `[deploy]`). `--sprawdz` kończy się błędem, gdy strona w repo jest nieaktualna, w katalogu leży stary plik albo kopia Mermaida nie zgadza się z przypiętą wersją. Dane `const DATA` w `index.html` są zapisane po jednym polu w linii, żeby dwa PR-y zmieniające różne części danych scalały się bez konfliktu ([HOM-1723](https://linear.app/pawel-linkshell-homelab/issue/HOM-1723)); przy konflikcie w stronach audytu nie poprawiaj ich ręcznie, tylko po scaleniu `main` uruchom ponownie `buduj.py`. Po zmianie: PR, potem `ssh pve-op app-deploy homepage` (manifest restartuje Homepage, bo Next.js czyta listę plików publicznych przy starcie; nowy plik strony trzeba dopisać do `manifest.json`, który przyjmuje najwyżej 40 plików).
- **Aktualizacja Mermaida:** wersja jest przypięta w [`.ai/modules/homepage/kod/audyt-budowa/mermaid.json`](audyt-budowa/mermaid.json). Nowe wydanie zgłasza Renovate: wpis `customManagers` w [`renovate.json`](../../../../renovate.json) otwiera PR ze zmienionym polem `"wersja"` (bez automatycznego merge). Na gałęzi tego PR `python3 .ai/modules/homepage/kod/audyt-budowa/mermaid.py` pobiera paczkę z rejestru npm, sprawdza jej sumę `integrity` i zapisuje nowe części `lib/mermaid-N.js`; `mermaid.py --sprawdz` porównuje sklejone części z sumą sha256 z `mermaid.json`. Do tego czasu `buduj.py --sprawdz` i CI są czerwone, więc nieaktualna kopia nie przejdzie po cichu. Gitleaks bierze fragment zminifikowanego kodu za klucz; po podbiciu wersji dopisz nowy odcisk do `.gitleaksignore` (jak dla 12.3.0 i 12.4.1; odcisk podaje gitleaks w wersji z CI uruchomiony na commitach PR-a). Część ma najwyżej 1 000 000 B (`MAX_PART` w `mermaid.py`, pod limitem 1 MiB na plik w pve-op), a manifest stosu ma najwyżej 40 plików (`test_every_page_file_is_deployed`): gdy nowa wersja potrzebuje więcej części, trzeba zwolnić miejsce w manifeście (HOM-822). Recenzja PR-a z nowym Mermaidem nie czyta części w całości (kilka MB kodu zminifikowanego): wystarcza zgodność z sumą sha256 w `mermaid.json` (`mermaid.py --sprawdz`) i suma `integrity` z npm sprawdzana przy pobraniu (decyzja właściciela 2026-12-02, HOM-822).
- **Kopia i aktualizacje:** pliki pochodzą z repo; vzdump CT 109 obejmuje `/opt/homepage/audyt`. Obraz Homepage aktualizują Renovate i WUD, Mermaida jak wyżej.

## Beszel i Gatus (HOM-249)

> Ocena i wybór narzędzi: [ocena narzędzi](README.md#ocena-monitoring-kontenerów-i-historia-dostępności) (HOM-246). Metryki każdego stosu i kontenera CT 101: [README modułu metryki](../../metryki/kod/README.md#metryki-każdego-stosu-i-kontenera). Limity pamięci i dysk CT 101: [README komponentu docker](../../../infra/compute/docker/kod/README.md#pamięć-ct-101-limity-kontenerów).

| Narzędzie | Adres | Co pokazuje | Kafelek Homepage |
|---|---|---|---|
| Beszel | [http://192.168.51.26:8160](http://192.168.51.26:8160) | CPU, RAM i sieć **każdego kontenera Dockera** w CT 101, 108, 109 i 110, z historią | „Kontenery CT 101” (Infrastruktura → Monitoring) |
| Gatus | [http://192.168.51.26:8170](http://192.168.51.26:8170) | historia dostępności aplikacji, hostów, routera i DNS (sonda co 2 min) | „Dostępność usług” (Infrastruktura → Monitoring) |

Oba działają w stosie Homepage w CT 109 „krytyczne” (`.ai/modules/homepage/kod/docker-compose.yml`, od [HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367)), więc widać je także wtedy, gdy CT 101 stoi. Wdraża je `pve-op app-deploy homepage`, a obrazy aktualizuje Renovate (automatyczne scalanie jak reszta stosu). Część, która musi widzieć Dockera CT 101 (agent Beszela dla CT 101, WUD, `docker-socket-proxy`), jest w stosie `metryki` w CT 101; agenci dla CT 108, 109 i 110 są w stosach `bramka`, `homepage` i `langfuse`.

### Beszel

- Hub (`beszel`, port 8160) w CT 109. Agenty ([HOM-562](https://linear.app/pawel-linkshell-homelab/issue/HOM-562), wcześniej tylko CT 101): każdy CT z Dockerem ma własny `beszel-agent` i czyta Dockera **tylko przez `docker-socket-proxy`** (bez gniazda Dockera, bez zapisu, kontener agenta tylko do odczytu).

  | System w Beszelu | Gdzie działa agent | Adres, do którego łączy się hub |
  |---|---|---|
  | CT 101 | stos `metryki` (`/opt/metryki`) | `192.168.51.12:45876` |
  | CT 108 | stos `bramka` (`/usr/local/lib/bramka`) | `192.168.51.25:45876` |
  | CT 109 | stos `homepage` (`/opt/homepage`), obok huba | `beszel-agent:45876` przez sieć Dockera, port **nie** jest opublikowany w LAN |
  | CT 110 | stos `langfuse` (`/opt/langfuse`) | `192.168.51.27:45876` |

  CT 103, 104, 105 i 107 nie mają Dockera (Caddy w CT 107 i usługi CT 103/104 działają bez kontenerów), więc agentów tam nie ma. Powstanie nowy CT z Dockerem: agent w jego stosie, wpis w tej tabeli.
- Agent przyjmuje tylko klucz huba (ten sam we wszystkich agentach). Hub łączy się po SSH; klucz huba leży w CT 109 w `/opt/homepage/beszel-data/id_ed25519`, a jego część publiczna (pierwsze dwa pola `id_ed25519.pub`) w pliku `beszel-agent.env` (`KEY=`, 600, poza repo, w nocnym `vzdump` CT) w katalogu stosu każdego agenta. Wzór: `beszel-agent.env.example` w `.ai/modules/metryki/kod`, `.ai/platform/engine/bramka/kod`, `.ai/modules/homepage/kod`, `.ai/modules/langfuse/kod`. Plik musi istnieć **przed** wdrożeniem stosu z agentem: bez `KEY` agent kończy się błędem i restartuje w pętli, a `pve-op app-deploy` (wymaga stanu `running` wszystkich usług) i `bramka.service` (`up --wait`) się nie udają.
- **Dodanie systemu w hubie** (jednorazowo na CT 108, 109, 110): Beszel → „Add System” → nazwa (np. „CT 109”), host z tabeli, port `45876`, klucz huba jest podany w oknie. Potem w panelu administratora PocketBase (`http://192.168.51.26:8160/_/`, konto huba) → kolekcja `systems` → wiersz systemu → pole `users` → dopisać konto `agent-e2e` (rola `readonly`), tak jak przy CT 101. Obrazy agenta aktualizuje Renovate (CT 101 i 109 także WUD; WUD nie widzi Dockera w CT 108 i 110).
- Konto: `admin@homelab.home`. Hasło jest tylko w `/opt/homepage/beszel.env` (600) w CT 109. Odczyt w CT 109: `grep -m1 '^USER_PASSWORD=' /opt/homepage/beszel.env | cut -d= -f2-`. Beszel ma **dwa osobne konta** o tym samym adresie: zwykłe konto Beszela (strona `/`, kolekcja `users`) i administratora PocketBase (`/_/`). Hasło administratora PocketBase ustawia się na pve (dwa kroki, bo wklejone `read` łapie pusty Enter i pyta ponownie): `P=; while [ -z "$P" ]; do read -rsp 'Hasło: ' P; echo; done`, potem `pct exec 109 -- docker exec beszel /beszel superuser upsert admin@homelab.home "$P"; unset P`. Hasło zwykłego konta: `/_/` → kolekcja `users` → wiersz konta → Password i Password confirm → Save. Plik `beszel.env` działa tylko przy pierwszym starcie.
- Agentów na hostach PVE nie ma (poza zakresem; hosty pokazuje `hoststats`).

### Gatus

- Konfiguracja wyłącznie z repo: `.ai/modules/homepage/kod/gatus/config.yaml` (sondy jak `siteMonitor` na kafelkach + hosty, router, DNS AdGuard). Każda usługa z kafelkiem ma sondę ([HOM-426](https://linear.app/pawel-linkshell-homelab/issue/HOM-426)); usługi bez HTTP w LAN (asystent głosowy na Wyoming, Vaultwarden tylko w tailnecie) Gatus i kafelek sprawdzają przez `http://192.168.51.12:8180/zdrowie/<stos>?uslugi=…` (metryki CT 101: każdy kontener stosu działa). Zmiana = PR, potem `app-deploy homepage` (restart `gatus`).
- Każda sonda HTTP ma warunek `[CONNECTED] == true`. Bez niego brak połączenia (status 0) spełniał `[STATUS] < 500` i sonda była zielona mimo błędu ([HOM-308](https://linear.app/pawel-linkshell-homelab/issue/HOM-308)).
- Grupy ([HOM-608](https://linear.app/pawel-linkshell-homelab/issue/HOM-608)): sondy są pogrupowane według hosta i gościa, w którym działa usługa: „Lenovo · host pve”, „Lenovo · VM 100 Home Assistant”, „Lenovo · CT 101 docker”, „Lenovo · CT 102 AdGuard”, „Lenovo · CT 103 agent Claude”, „Lenovo · CT 104 Orca”, „Lenovo · CT 107 lab (HTTPS)”, „Lenovo · CT 108 bramka”, „Lenovo · CT 105 runner CI”, „Lenovo · CT 106 NAS”, „Lenovo · CT 109 krytyczne”, „Lenovo · CT 110 Langfuse”, „ASUS”, „ASUS · CT 201 kopia iPhone'a” oraz „Sieć i internet” (router, DNS do internetu). Nowa sonda idzie do grupy gościa z jej adresu ([mapa adresów](../../../infra/nodes/network/kod/README.md)). Zmiana grupy daje sondzie nowy klucz, więc jej historia zaczyna się od nowa.
- ASUS (PVE `:8006`, PBS `:8007`) działa tylko nocą, więc Gatus go nie odpytuje. Wyniki wpycha hoststats co 2 min: port odpowiada → zielony (o każdej porze); nie odpowiada w oknie 02:05–04:40 → czerwony; uśpiony poza oknem → brak wyniku (brak nowych pasków, Gatus pokazuje czas ostatniego wyniku z nocy). Brak wyników przez 25 h → czerwony (ASUS nie wstał albo hoststats nie wpycha). Wcześniej sonda dawała w dzień zielone „uśpiony” po 2 s czekania, co wyglądało jak działający host. Token `GATUS_ASUS_TOKEN` w `/opt/homepage/.env`; pusty = wpychanie wyłączone.
- Goście bez stron WWW ([HOM-609](https://linear.app/pawel-linkshell-homelab/issue/HOM-609)): CT 105 runner CI nie ma portów przychodzących, a jego zapora przepuszcza z sieci domowej tylko ping, więc Gatus sprawdza go pingiem (`icmp://192.168.51.17`, bez zmian w zaporze). CT 106 NAS nie odpowiada na ping: sonda łączy się z Sambą (`tcp://192.168.51.23:445`, bez logowania). CT 110 Langfuse: `http://192.168.51.27:3000/api/public/health` i port agenta Beszela `:45876`. CT 201 kopia iPhone'a działa na ASUS-ie tylko nocą i nie ma portów ani SSH, więc jak ASUS: hoststats pinguje `192.168.51.18` i wpycha wynik (odpowiada → zielony; brak odpowiedzi w oknie 02:05–04:40 → czerwony; poza oknem brak wyniku). Gatus i hoststats pingują bez roota, dlatego oba kontenery mają w `docker-compose.yml` `sysctls: net.ipv4.ping_group_range: "1000 1000"` (domyślne „65534 65534” w CT 109 blokuje ping, szerszego zakresu LXC nie przyjmuje).
- Home Assistant: sonda na `http://192.168.51.11` (port 80; 8123 jest zamknięty).
- Powiadomienia: awarie widać na kafelku i na stronie Gatusa. Alerty idą przez webhook Home Assistanta, tytuł to opis alertu: „CT 103 obciążenie” czerwone przez ok. 15 min (3 sprawdzenia co 5 min `zasoby.json` z CT 103: ciśnienie CPU, PSI, ≥ 50% albo swap ≥ 90%) → „CT 103 przeciążony” ([HOM-544](https://linear.app/pawel-linkshell-homelab/issue/HOM-544); opis i hamulec sesji: [`tokens`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/engine/tokens/kod)), „CT 103 pomiar” czerwone przez ok. 10 min (2 sprawdzenia co 5 min: `zasoby.json` starszy niż 15 min, czyli pomiar stanął) → „CT 103 bez pomiaru” ([HOM-547](https://linear.app/pawel-linkshell-homelab/issue/HOM-547)), „CT 110 dysk” czerwone przez ok. 30 min (2 sprawdzenia co 15 min pola `dysk_ct110` w `/api/summary` hoststats: dysk Langfuse zajęty ≥ 70 % albo brak odczytu z PVE) → „Dysk CT 110 (Langfuse) zajęty ≥ 70 %” ([HOM-1006](https://linear.app/pawel-linkshell-homelab/issue/HOM-1006): Langfuse bez licencji nie usuwa starych śladów), oraz „Router” czerwony przez ok. 10 min (5 sprawdzeń) → „Lenovo bez łącza do routera” przez webhook Home Assistanta (`GATUS_HA_WEBHOOK` w `/opt/homepage/.env`), także po powrocie łącza ([HOM-475](https://linear.app/pawel-linkshell-homelab/issue/HOM-475)). W trakcie awarii push na telefon nie wyjdzie (HA na tym samym hoście nie ma internetu); zostaje wpis w dzwonku HA. Konfiguracja webhooka: [`.ai/platform/services/straznik-lacza/kod`](https://github.com/pawellinkshell/homelab/tree/main/.ai/platform/services/straznik-lacza/kod#alert-dla-właściciela).

### Kopie

Dane obu narzędzi leżą na dysku CT 109 (`/opt/homepage/beszel-data`, `gatus-data`), a dane agentów na dyskach ich CT (`beszel-agent-data` w stosach CT 101, 108, 109, 110); wszystkie te CT obejmuje nocny `vzdump`. Strata = tylko historia wykresów; konfiguracja Gatusa jest w repo.

Pliki poza repo: `beszel.env` (pierwsze konto, wzór [`beszel.env.example`](beszel.env.example)), dane `beszel-data/` i `gatus-data/` (uid 1000); w CT 101 w `/opt/metryki`: `beszel-agent.env` (klucz publiczny huba, wzór [`beszel-agent.env.example`](../../metryki/kod/beszel-agent.env.example)) i `beszel-agent-data/`.

## Zrzuty panelu

Każdy PR, który zmienia wygląd panelu, ma zrzuty wszystkich stron w szerokości laptopa (1440 px) i iPhone'a (390 px), na całą wysokość strony ([HOM-239](https://linear.app/pawel-linkshell-homelab/issue/HOM-239)). Robi je skrypt [`zrzuty/zrzuty.py`](zrzuty/zrzuty.py), uruchamiany w CT 103 (agent) albo z dowolnej kopii repo z dostępem `ssh docker` (CT 101) i `ssh krytyczne` (CT 109):

```bash
# działający panel (192.168.51.26:3000, CT 109): od HOM-621 tylko --panel dom
python3 .ai/modules/homepage/kod/zrzuty/zrzuty.py
# wersja z bieżącej gałęzi, przed scaleniem, i wysyłka do zadania w Linear
python3 .ai/modules/homepage/kod/zrzuty/zrzuty.py --zrodlo galaz --linear HOM-240
# tylko wybrane strony i szerokości
python3 .ai/modules/homepage/kod/zrzuty/zrzuty.py --strony start,ai --szerokosci 390
```

- Pliki trafiają do `zrzuty-homepage/<data-czas>/` (`<strona>-<szerokość>.jpg`), zmienia to `--wyjscie`.
- W CT 103 nie ma przeglądarki. Skrypt uruchamia w CT 101 tymczasowy kontener Gotenberg (ten sam obraz co w Paperless, nic nie jest pobierane, z `--memory`), który po LAN odwołuje się do panelu w CT 109. Obrazy wracają przez `ssh`. Na koniec, także po błędzie, skrypt usuwa kontenery, sieć i pliki tymczasowe. Nic nie zależy od sieci `homepage_default` w CT 101.
- `--zrodlo galaz` kopiuje `.ai/modules/homepage/kod/config` z bieżącej gałęzi do katalogu tymczasowego w CT 109 (`ssh krytyczne`) i uruchamia tam tymczasowy Homepage oraz `hoststats` z kodu gałęzi, na własnej sieci Dockera i z `--memory` (384 m i 128 m; CT 109 ma 2 GiB). Obraz, `.env` i dane `hoststats` (kopia `/opt/homepage/hoststats-data`) pochodzą z żywego panelu w CT 109 ([HOM-367](https://linear.app/pawel-linkshell-homelab/issue/HOM-367), [HOM-369](https://linear.app/pawel-linkshell-homelab/issue/HOM-369)). Podgląd jest chwilowo opublikowany na `192.168.51.26`, porty 39000–39900 (Homepage) i o jeden wyższy (`hoststats`), żeby Gotenberg w CT 101 go widział. Przełączniki kafelka Claude w podglądzie nie działają (claude-gate przyjmuje tylko adres `:3000`), liczniki w menu też nie. To nie błąd.
- `--linear HOM-xx` wysyła zrzuty jako jeden komentarz do zadania w Linear; opis PR linkuje ten komentarz. Zrzuty celowo nie trafiają do repo: widać na nich saldo, nazwy dokumentów i liczby wiadomości, a komentarz w Linear da się usunąć, historii git nie.
- Pełna wysokość: Gotenberg nie robi zrzutu całej strony, a Homepage przewija treść w `#inner_wrapper`. Skrypt najpierw mierzy wysokość strony w ramce o danej szerokości, potem robi zrzut o tej wysokości. Jedna strona w dwóch szerokościach to ok. 30 s.

## Wdrożenie zmian

Po merge'u do `main` agent wdraża stos sam, bez kliknięć ([pve-op `app-deploy`](../../../platform/services/pve-op/kod/README.md#stosy-dockera-w-ct-101-app-deploy), HOM-130; pliki według [`manifest.json`](manifest.json), bez `.env` i `beszel.env`; `app-deploy` wybiera CT według pola `"ct": "109"`):

```bash
ssh pve-op app-diff homepage
ssh pve-op app-deploy homepage
```

Ręcznie (np. przed instalacją nowego `pve-op` albo dla `.env.example`):

```bash
ssh krytyczne 'mkdir -p /opt/homepage/hoststats/dziedziny'
scp docker-compose.yml .env.example krytyczne:/opt/homepage/
scp config/*.yaml config/custom.css config/custom.js krytyczne:/opt/homepage/config/
scp hoststats/hoststats.py hoststats/wykresy.py krytyczne:/opt/homepage/hoststats/
scp hoststats/dziedziny/*.py krytyczne:/opt/homepage/hoststats/dziedziny/
ssh krytyczne 'cd /opt/homepage && docker compose config -q && docker compose up -d'
```

Pliki w `config/` (także `custom.css`) Homepage przeładowuje bez restartu, poza układem stron w `settings.yaml` (zob. „Uwagi”); zmiana `docker-compose.yml` lub `.env` wymaga `docker compose up -d`, a zmiana `hoststats.py` albo pliku w `hoststats/dziedziny/` — `docker compose restart hoststats`. Nowy moduł to też wpis w `manifest.json`.

## Uwagi

- Porty są powiązane tylko z `192.168.51.26`; adres CT 109 jest statyczny w PVE, z rezerwacją na routerze.
- `docker.yaml` i `kubernetes.yaml` to puste pliki domyślne tworzone przez Homepage — nie są wersjonowane. `custom.css` (menu boczne i dolny pasek, HOM-137) i `custom.js` (przełączniki kafelka Claude, HOM-40; liczniki menu, HOM-138; telefon, HOM-241) są wersjonowane.
- Po zmianie `custom.css` lub `custom.js` odśwież stronę w przeglądarce (Ctrl+F5).
- Po zmianie `layout` w `settings.yaml` Homepage potrafi przez chwilę podawać stary układ (grupa pod złą stroną). Dlatego `app-deploy` restartuje Homepage po zmianie `settings.yaml` (wpis `restart` w `manifest.json`). Po ręcznym `scp`: `ssh krytyczne 'cd /opt/homepage && docker compose restart homepage'`.


## Ocena: monitoring kontenerów i historia dostępności

> **Stan:** 14 listopada 2026 r., pomiar po wdrożeniu 15 listopada. Zadanie: [HOM-246](https://linear.app/pawel-linkshell-homelab/issue/HOM-246) (część przebudowy panelu HOM-238). To ocena, nie wdrożenie.

### Problem

Wykresy z `hoststats` pokazują hosty (Lenovo, ASUS) i kontenery LXC. Nie pokazują, **który kontener Dockera** w CT 101 zjada procesor lub RAM, ani **jak często usługa nie odpowiadała**.

### Stan CT 101 (pomiar 14.11.2026, `ssh docker`)

| Zasób | Wartość | Uwaga |
|---|---|---|
| Dysk `/` | 46 z 59 GB, **82 %** (wolne 11 GB) | żółty próg Homepage; obrazy Docker 36 GB (9 GB do odzysku) |
| RAM | 10 GB, w użyciu 5,8 GB, dostępne 4,4 GB | swap 512 MB zapełniony w całości |
| CPU | 4 rdzenie, obciążenie 1–2,4 | `immich_postgres` chwilami 60 % jednego rdzenia |
| Kontenery | 45 działających | największe: Immich 2,6 GB, Paperless 1,3 GB |

Wniosek: miejsca na dysku i w RAM jest mało. Dodatek ma kosztować kilkadziesiąt MB RAM i kilkaset MB dysku, nie więcej. Żadnego dodatku nie wdrażamy bez wcześniejszego odzyskania miejsca (`docker image prune`, osobne zadanie).

### Porównanie

Koszty w tabeli to **szacunki z dokumentacji projektów i typowych wdrożeń**, sprzed wdrożenia. Pomiar u nas po wdrożeniu Beszel i Gatus: sekcja „Pomiar po wdrożeniu” niżej.

| | Beszel | Uptime Kuma | Gatus | Rozszerzenie `hoststats` |
|---|---|---|---|---|
| Co daje | historia CPU/RAM/dysk/sieć **hostów i każdego kontenera Dockera**, alerty | historia dostępności (HTTP, TCP, ping, DNS), strona statusu, alerty | historia dostępności (HTTP, TCP, ICMP, DNS) + opóźnienia, alerty | to, co sami dopiszemy (np. `docker stats` co minutę) |
| Odpowiada na „który kontener zjada zasoby” | **tak** | nie | nie | tak, po pracy własnej |
| Odpowiada na „jak często usługa nie odpowiadała” | nie | **tak** | **tak** | tak, po pracy własnej |
| Składniki | hub (jeden kontener) + agent na każdym monitorowanym hoście | jeden kontener | jeden kontener | już działa |
| RAM (szac.) | hub ok. 30–60 MB, agent ok. 10–20 MB na host | ok. 100–200 MB (Node.js) | ok. 15–40 MB (Go) | +10 MB |
| CPU (szac.) | pomijalny | niski, skoki przy dużej liczbie sond | pomijalny | pomijalny |
| Dysk (szac.) | do ok. 100–300 MB (SQLite/PocketBase, retencja ograniczona) | 100–500 MB (SQLite, rośnie z liczbą sond) | od kilku MB do ok. 100 MB (SQLite lub pamięć) | historię trzeba zbudować od zera |
| Kafelek Homepage | tak, wbudowany widżet `beszel` | tak, widżet `uptimekuma` | tak, widżet `gatus` | już jest (`customapi`) |
| Konfiguracja | w interfejsie WWW (stan w bazie) | w interfejsie WWW (stan w bazie) | **jeden plik YAML w repo** | w repo |
| Kopie | katalog danych huba w nocnym `vzdump` CT 101; strata = tylko historia | j.w. | plik YAML w git; historię można pominąć | w repo |
| Aktualizacje | obraz: Renovate + WUD; agent na hoście PVE to binarka, więc timer lub raport aktualizacji | obraz: Renovate + WUD | obraz: Renovate + WUD | razem z Homepage |
| Dostęp do gniazda Dockera | agent w CT 101 czyta `docker.sock` (przez istniejący `docker-socket-proxy`, tylko odczyt) | nie | nie | już przez proxy |
| Główne ryzyko | agenty na PVE (Lenovo, ASUS) to nowa powierzchnia ataku; ASUS śpi poza oknem 01:00–04:47 | najcięższy; konfiguracja poza repo | prostszy interfejs, wykresy skromniejsze | więcej własnego kodu do utrzymania |

### Pomiar po wdrożeniu (15.11.2026, HOM-249)

Beszel i Gatus wdrożone w CT 101 15.11.2026 ok. 01:52 ([HOM-249](https://linear.app/pawel-linkshell-homelab/issue/HOM-249)). Pomiar `docker stats --no-stream` kilka minut po starcie, przez `ssh docker`:

| Kontener | RAM | CPU | Obraz na dysku | Dane |
|---|---|---|---|---|
| `beszel` (hub) | 36 MB | ok. 0 % | 48 MB | `beszel-data` 1,1 MB |
| `beszel-agent` | 18 MB | ok. 0 % | 16 MB | `beszel-agent-data` < 1 MB |
| `gatus` | 9 MB | ok. 0 % | 78 MB | `gatus-data` 1,9 MB |
| `docker-socket-proxy` (był już wcześniej) | 8 MB | ok. 0 % | 66 MB | — |
| **Razem nowe** | **63 MB** | pomijalne | **142 MB** | ok. 3 MB na start |

Mieści się w szacunkach z tabeli wyżej. Stan CT 101 po wdrożeniu: RAM w użyciu 6,5 z 10 GB, dostępne 3,7 GB; dysk `/` 43 z 59 GB, **76 %** (po sprzątaniu 15.11, przed wdrożeniem było 90 %); obciążenie 1,2.

### Rekomendacja

1. **Beszel: tak**, ale tylko z agentem w CT 101 na start (kontenery Dockera). To jedyna opcja, która odpowiada na pytanie o zasobożerny kontener, a koszt mieści się w kilkudziesięciu MB. Agentów na hostach PVE na razie nie dodajemy (`hoststats` je pokrywa).
2. **Gatus: tak, jako druga kolejność.** Konfiguracja w jednym pliku YAML w repo pasuje do naszych zasad (przegląd w PR, Renovate), jest lżejszy od Uptime Kuma i ma widżet Homepage. Sondy: te same adresy co kafelki `siteMonitor`. ASUS poza oknem backupu wyłączyć z sond, żeby nie tworzył fałszywych awarii.
3. **Uptime Kuma: nie.** Ten sam efekt co Gatus przy kilkukrotnie większym RAM i konfiguracji poza repo.
4. **Rozszerzenie `hoststats`: nie.** Budowa historii i wykresów od zera to własny kod do utrzymania, a gotowe narzędzia są lekkie.

**Warunek wstępny:** przed wdrożeniem odzyskać miejsce na dysku CT 101 (nieużywane obrazy ok. 9 GB) i sprawdzić, czy RAM wytrzyma (swap pełny). Jeśli nie, najpierw to.

Wdrożenie jest poza zakresem tego zadania; zadanie wdrożeniowe: HOM-249 (w nim także odzyskanie miejsca na dysku), decyzja właściciela w HOM-246.
