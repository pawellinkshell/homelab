# beets: porządek w muzyce

[beets](https://beets.io) porządkuje tagi, okładki i teksty muzyki w `/mnt/crucial/media/muzyka`, którą gra Navidrome ([HOM-104](https://linear.app/pawel-linkshell-homelab/issue/HOM-104)). Uzupełnia rok i gatunek, rozpoznaje utwory po odcisku dźwięku i układa single w składanki ([HOM-115](https://linear.app/pawel-linkshell-homelab/issue/HOM-115)). Dokłada okładki, teksty, wyrównanie głośności (ReplayGain), tempo (BPM) i tonację ([HOM-116](https://linear.app/pawel-linkshell-homelab/issue/HOM-116)). Z analizy dźwięku (kontener `essentia`) dodaje nastrój i szczegółowy styl Discogs, robi playlisty według tempa i nastroju oraz raport jakości plików ([HOM-117](https://linear.app/pawel-linkshell-homelab/issue/HOM-117)). Z [Discogs](https://www.discogs.com) bierze rok, styl, wytwórnię i okładkę, także dla klubowych remiksów, których nie znają inne serwisy ([HOM-118](https://linear.app/pawel-linkshell-homelab/issue/HOM-118)). Utwory bez wykonawcy rozpoznaje po tytule w katalogach i po dźwięku przez Shazam ([HOM-127](https://linear.app/pawel-linkshell-homelab/issue/HOM-127)). Działa sam, bez strony WWW: co godzinę sprawdza folder do importu.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/beets` |
| Obraz | `homelab/beets:local`, budowany z [`Dockerfile`](Dockerfile): `lscr.io/linuxserver/beets` + czcionka DejaVu (okładki składanek) + bsdtar (archiwa RAR/ZIP/7z) |
| Biblioteka muzyki | `/mnt/crucial/media/muzyka` → `/music` |
| Folder do importu | `/mnt/crucial/media/muzyka-do-importu` → `/inbox` (`albumy/`, `single/`, `nagrania/` na nagrania ze Spotify) |
| Dzwonki | `/mnt/crucial/media/dzwonki` → `/dzwonki` (utwory krótsze niż 45 s, paczki dzwonków z archiwów); poza Navidrome, w backupie mediów |
| Odłożone | `/mnt/crucial/cache/muzyka-odlozone` → `/odlozone`: gorsze kopie tych samych utworów i rozpakowane archiwa (`archiwa/`); nic nie jest kasowane |
| Konfiguracja i baza beets | `/opt/beets/config/config.yaml` (z repo: [`config/config.yaml`](config/config.yaml)), `/opt/beets/config/library.db`, log `/opt/beets/config/import.log` |
| Użytkownik w kontenerze | `1000:1000`, właściciel `/mnt/crucial/media` |
| Analiza dźwięku | kontener `essentia`, obraz `homelab/essentia:local` z [`essentia/Dockerfile`](essentia/Dockerfile) (Python 3.14 + [Essentia](https://essentia.upf.edu) z TensorFlow, modele Discogs-EffNet). Serwis HTTP tylko w sieci stosu (`http://essentia:8000`), muzyka tylko do odczytu, limit 2 CPU i 2 GB RAM |

## Jak dodać nową muzykę

1. W [FileBrowser Quantum](../../filebrowser/kod/README.md) wejdź do `muzyka-do-importu`.
2. Cały album wrzuć jako folder do `albumy/` (jeden folder = jeden album). Pojedyncze utwory i paczki wrzuć do `single/`.
3. Archiwa (`.rar`, `.zip`, `.7z`) beets rozpakowuje sam: album do `albumy/<nazwa archiwum>/`, paczkę z „dzwonki” w nazwie do `dzwonki/`. Archiwum trafia potem do `odlozone/archiwa/`. Nic nie jest nadpisywane: gdy folder albumu albo odłożone archiwum o tej nazwie już istnieje, nowe dostaje końcówkę `-1`, `-2` itd. ([HOM-1042](https://linear.app/pawel-linkshell-homelab/issue/HOM-1042)). Rozpakowuje do ukrytego `.rozpakowywanie*` obok; gdy nazwa celu zajmie się w trakcie, rozpakowane zostaje tam, archiwum zostaje w folderze importu, a log ma `ERR` (HOM-1052). Uszkodzone albo niepełne (np. pierwsza część wieloczęściowego RAR) idzie do `odlozone/archiwa-uszkodzone/` i nic z niego nie trafia do biblioteki.
4. W ciągu godziny beets przeniesie pliki do `muzyka/`, a Navidrome je pokaże. Pliki inne niż muzyka (obrazki, `.url`) zostają w folderze do importu: usuń je ręcznie.

Nie wgrywaj muzyki bezpośrednio do `muzyka/`: ominie porządkowanie.

## Nagrania ze Spotify (Resona)

Utwory nagrane z aplikacji Spotify programem [Resona](https://github.com/InstaZDLL/resona) na komputerze z Windows ([HOM-189](https://linear.app/pawel-linkshell-homelab/issue/HOM-189)) wrzucaj do `muzyka-do-importu` w dowolne miejsce, także luzem albo w folderach `Wykonawca/Album/`, jak zapisuje je Resona. Rozpoznaje je wtyczka [`recordings.py`](recordings.py) po tagu `ENCODER=Resona …`. Takie pliki mają dokładne tagi ze Spotify (album, numer utworu i płyty, rok, ISRC, wytwórnia, BPM, tonacja, gatunek, okładka 640 px), więc beets ich nie zgaduje:

1. Ten sam utwór nagrany kilka razy (np. „X.flac” i „X (2).flac”, ten sam ISRC, czasem z innym numerem utworu) zostaje raz: najdłuższa kopia, przy remisie ta z pełniejszymi tagami. Pozostałe idą do `odlozone/duplikaty-nagran/` ([HOM-204](https://linear.app/pawel-linkshell-homelab/issue/HOM-204)).
1. Nagranie trafia do `nagrania/<wykonawca albumu>/<album>/`. Plik `.lrc` obok (tekst z czasami) wchodzi do tagu tekstu, potem idzie do `odlozone/lrc/`. Wytwórnia z tagu `ORGANIZATION` trafia do pola wytwórni, okładka z pliku zostaje okładką albumu.
2. Import jako album z tagami pliku, bez dopasowania do MusicBrainz, z polem `data_source=Spotify`. Kroki dla singli (dzwonki, rok, składanki, AcoustID) go pomijają.
3. Kolejne utwory tego samego albumu, nagrane później, dołączają do albumu w bibliotece (jeden folder, jedna okładka). Ten sam utwór nagrany drugi raz: zostaje lepszy plik, drugi idzie do `odlozone/`.
4. Tytuły w stylu Spotify zmieniają się na styl biblioteki: „I Will Be Here - Wolfgang Gartner Remix” → „I Will Be Here (Wolfgang Gartner Remix)”, dopisek „- Remastered 2011” znika. Oryginalny tytuł zostaje w polu `spotify_title`.
5. Gorsza kopia tego samego utworu w bibliotece (np. singiel mp3 albo ten utwór z tego samego albumu) idzie do `odlozone/`, a playlisty z `muzyka/Playlists` wskazują nagranie.

Inna muzyka wrzucona poza `albumy/` i `single/` trafia do `single/`. Foldery zaczynające się od kropki (np. `.stversions` z Syncthing) są pomijane. Foldery opróżnione przez to przeniesienie znikają z `muzyka-do-importu` ([HOM-196](https://linear.app/pawel-linkshell-homelab/issue/HOM-196)); pusty folder założony ręcznie, np. `spotify/`, zostaje.

Ustawienia Resony: format „FLAC (głębia źródła)”, jakość Spotify „Bezstratna”, zapis tekstów `.lrc` włączony. 1 godzina muzyki to około 0,3–0,6 GB (FLAC 16 bit) albo do 1,5 GB (24 bit).

## Biblioteka ze Spotify: playlisty i lista brakujących (HOM-184)

Polubione utwory, zapisane albumy i playlisty ze Spotify trafiają do Navidrome jako playlisty z utworami, które już są w bibliotece. Czego brak, to lista zakupów ([HOM-184](https://linear.app/pawel-linkshell-homelab/issue/HOM-184)). Dźwięku ze Spotify nic tu nie pobiera.

1. Eksport: spotify.com → Konto → Prywatność → „Pobierz swoje dane” → „Dane konta”. Spotify przysyła ZIP mailem (zwykle w kilka dni).
2. ZIP (bez rozpakowywania) wgraj przez File Browser do `muzyka-do-importu/spotify/`. Pętla beets nie rozpakowuje go jako albumu. Nowszy eksport wgraj obok: liczy się najnowszy ZIP.
3. Co godzinę wtyczka [`spotifylib.py`](spotifylib.py) (`beet spotify`) porównuje utwory z biblioteką beets:
   - wykonawca + tytuł bez wielkości liter, akcentów i znaków; „feat. X” i „(with X)” pomijane; „Tytuł - X Remix” ze Spotify = „Tytuł (X Remix)” w bibliotece; „- Remastered 2011” znika;
   - tytuł bez wersji ze Spotify pasuje też do wersji w bibliotece („Arahja” → „Arahja (Live)”, w raporcie jako przybliżone), ale remiks ze Spotify nigdy nie pasuje do oryginału;
   - przy kilku plikach wygrywa nagranie ze Spotify, potem FLAC, potem wyższy bitrate.
4. Wynik:
   - `muzyka/Playlists/Spotify - <nazwa>.m3u8`: każda playlista i „Spotify - Polubione”. Navidrome importuje je sam. Nowe pliki w bibliotece dopisują się do playlist w kolejnym przebiegu; pliki zmieniają się tylko przy zmianie treści, więc playlisty się nie dublują. Playlisty usuniętej w Spotify nikt nie kasuje (w logu „nie ma jej w eksporcie”).
   - `muzyka/Spotify - brakujące.md`: ile utworów, albumów i playlist, ile jest, ile brak; brakujące utwory pogrupowane po albumach z linkami do wyszukiwania w Bandcamp, Qobuz i 7digital.
   - `/opt/beets/config/spotify.json`: same liczby (na przyszły kafelek Homepage).

Eksport „Dane konta” nie ma ISRC; gdy plik ma pole `spotify_track_id` albo ISRC zgodny z eksportem, dopasowanie idzie najpierw po nim.

## Co robi import

Pętla [`inbox-loop.sh`](inbox-loop.sh), co godzinę, poza ciszą nocną 01:30–05:00 (okno kopii nocnej, [HOM-542](https://linear.app/pawel-linkshell-homelab/issue/HOM-542); nowa muzyka czeka wtedy w folderze do importu):

1. [`preclean.py`](preclean.py) czyści tagi: dopiski serwisów z mp3 (`www.4clubbers.pl`, `[by_turok]`, `(Official Video)`), zakodowane spacje (`%20`), polskie krzaki (`bêdê` → `będę`), krzaki z UTF-8 (`MejaÅ¡i` → `Mejaši`), dopiski z wideo (`(Oficjalny teledysk)`, `[Full HD]`, `.avi`), zastępcze nazwy („Nieznany album”, „Unknown”). Brakującego wykonawcę i tytuł bierze z nazwy pliku `Wykonawca - Tytuł` (także `WYKONAWCA-TYTUŁ`, `#01.`, `( 0)`). Cyfrę-ocenę przyklejoną do nazwy (`2Akcent - Gwiazda`) usuwa tylko w folderze, gdzie ma ją co najmniej 5 plików i 20% wszystkich, więc `3OH!3` zostaje.
2. beets szuka utworu w [MusicBrainz](https://musicbrainz.org), również po odcisku dźwięku (AcoustID). Stosuje tylko pewne dopasowanie. Bez dopasowania plik trafia do biblioteki z oczyszczonymi tagami.
3. Wtyczki: `ftintitle` (gość „feat.” z wykonawcy do tytułu, żeby utwory łączyły się pod jednym wykonawcą), `zero` i `scrub` (stare komentarze i śmieciowe tagi), `fetchart` i `embedart` (okładki albumów), `lyrics` (teksty z [LRCLIB](https://lrclib.net), także zsynchronizowane).
4. Pliki trafiają do `muzyka/Wykonawca/Album/NN Tytuł` (single: `Wykonawca/Single/Tytuł`, single w składance: `Składanki/<składanka>/Wykonawca - Tytuł`).
5. Wtyczka [`libnorm`](libnorm.py) (`beet libnorm`) porządkuje całą bibliotekę, nie tylko nowe pliki:
   - `case`: jedna pisownia wykonawcy. `boney m`, `BOYS`, `Tiesto` dostają pisownię z MusicBrainz albo najczęstszą z wielką literą (`Boney M.`, `Boys`, `Tiësto`). Inaczej Navidrome pokazuje dwóch wykonawców.
   - `artists`: wspólne utwory bez dopasowania (`Avicii & Aloe Blacc`) dostają tag ARTISTS z każdym wykonawcą osobno. Navidrome pokazuje wtedy utwór na stronie każdego z nich. Dzieli tylko, gdy co najmniej jeden wykonawca ma też własne utwory, więc `Simon & Garfunkel` czy `Earth, Wind & Fire` zostają w całości.
   - `covers`: okładka singla z [Deezer](https://www.deezer.com) (wyszukiwarka, bez klucza API). Tylko gdy zgadza się wykonawca i tytuł bez dopisków `(...)` i `feat.`. Każdy utwór sprawdza raz (pole `cover_checked`).
   - `singles` i `report` uruchamia się ręcznie, patrz niżej.
6. Pliki RAR/ZIP z rozszerzeniem `.mp3` (`Dzwonki.rar.mp3`) `preclean.py` przemianowuje na `.rar` (gdy nazwa jest zajęta: `Dzwonki (2).rar`). beets czytał z nich pierwszy utwór archiwum, nie umiał przenieść pliku i przy każdym przebiegu dodawał kolejną kopię. Potem pętla rozpakowuje archiwa (punkt 3 wyżej).
7. Wtyczka [`enrich`](enrich.py) (`beet enrich`, HOM-115), też na całej bibliotece. Każdy krok sieciowy sprawdza utwór raz (pola `acoustid_checked`, `meta_checked`), więc co godzinę pyta tylko o nową muzykę:
   - `aside`: single krótsze niż 45 s idą do `dzwonki/`. Z kopii tego samego utworu (ten sam wykonawca i tytuł, długość ±5 s) zostaje najlepsza (bezstratny format, potem bitrate). Reszta idzie do `odlozone/`. Pliki są przenoszone, nie kasowane, i znikają z bazy beets.
   - `acoustid`: utwory bez dopasowania dostają odcisk dźwięku ([AcoustID](https://acoustid.org)). Nagranie jest brane, gdy wykonawca i tytuł zgadzają się z tagami (pewność ≥ 0,8). Utwór bez wykonawcy wymaga pewności ≥ 0,9. Inaczej mash-up rozpoznany po samplu dostałby obcego wykonawcę.
   - `meta`: rok i gatunek. Najpierw z MusicBrainz (nagranie i gatunki wykonawcy, kraj wykonawcy), potem z Deezer (utwór, potem albumy wykonawcy), potem z innych utworów tego wykonawcy. Gatunki są sprowadzone do krótkiej listy (`GENRES` w `enrich.py`: Disco Polo, House, Electronic, Dance, Hip-Hop, Pop, Rock…). Dawne foldery `Disco Polo`, `Polskie`, `dzem` też się liczą. Polskie utwory (polskie litery, polskie słowa, wykonawca z Polski) dostają `language=pol`.
   - `years`: rok pierwszego wydania singla: nagranie w MusicBrainz albo wyszukiwanie po wykonawcy i pełnym tytule (remiks musi się zgadzać). Deezer podaje datę albumu, często późniejszej kompilacji (ABBA 1999 zamiast 1980), więc wcześniejszy rok wygrywa.
   - `comps`: single bez albumu trafiają do jednej składanki, w tej kolejności: Disco Polo (także polska muzyka taneczna), Polski Rock, Polski Hip-Hop, Polska, Klasyki (przed 1980), lat 80, lat 90, Latino, Hip-Hop, Rock, Filmowa, House, Elektroniczna, Klubowa (remiks w tytule), Taneczna, R&B, Pop, Różności. Album Artist to „Various Artists”, każda składanka ma folder `Składanki/<nazwa>/` i okładkę `cover.jpg` (mozaika okładek z napisem). Utwór zachowuje numer w składance, nowe single dostają kolejne numery, więc nowy plik nie przepisuje całej składanki. Nową okładkę wygeneruje usunięcie `cover.jpg`.
   - `playlists`: inteligentne playlisty Navidrome (`.nsp` w `muzyka/Playlists`) dla dekad („Lata 90”, „Lata 2010”) i gatunków (co najmniej 10 utworów). Utwór może być w wielu, np. polski pop z lat 90.

   Pętla uruchamia `aside acoustid meta years`, potem `extras` i ReplayGain (punkt 8), na końcu `comps playlists`, bo gatunek decyduje o składance.
8. Wtyczka [`extras`](extras.py) (`beet extras`, HOM-116), na całej bibliotece. Każdy krok oznacza sprawdzony utwór (pola `itunes_checked`, `lyrics_checked`, `cover2_checked`, `bpm_checked`, `key_checked`):
   - `tidy` (bez sieci): BPM spoza 40–250 (zepsuty tag z pliku) jest czyszczony i liczony od nowa. Gatunki spoza krótkiej listy (`Other`, `www.MegaMuza.net`, `Electro House`) są sprowadzone do niej albo usunięte. Adresy stron (`www.music4you.hu`, `.pl` na końcu, `(UpByDOMINICO)`) znikają z wykonawcy, tytułu i albumu. Single poza składankami dostają Album Artist = wykonawca.
   - `itunes`: brakujący gatunek i rok z [iTunes Search API](https://performance-partners.apple.com/search-api) (bez klucza, około 20 zapytań na minutę). Wykonawca i tytuł bez dopisku remiksu muszą się zgadzać. Rok tylko przy zgodnym pełnym tytule, więc remiks nie dostaje roku oryginału. Gdy iTunes nie zna utworu: gatunek z innych utworów wykonawcy, na końcu ze składanki (Składanka House → House; pole `genre_guess`).
   - `lyrics`: tekst z LRCLIB wyszukany po tytule bez dopisku remiksu. Remiks dostaje tekst oryginału bez synchronizacji, bo czasy wersów by się rozjechały (synchronizacja tylko przy długości ±10 s). Utwór instrumentalny dostaje `lyrics_instrumental`.
   - `covers`: singiel bez okładki (Deezer w `libnorm covers` nic nie znalazł) dostaje okładkę z iTunes, a gdy jej brak, zdjęcie wykonawcy z Deezer (`cover_source`: `itunes` albo `artist`). Album bez okładki: okładka albumu z iTunes.
   - `bpm`: tempo z uderzeń wykrytych przez `aubiotrack` (pakiet `aubio`), sprowadzone do 60–190 BPM (aubio czasem słyszy pół albo podwójne tempo).
   - `key`: tonacja (`Am`, `F#`) z `keyfinder-cli`. Plik, którego nie umie zdekodować („Unable to decode packet”), idzie przez kopię WAV z ffmpeg.
9. Wtyczka `replaygain` (ffmpeg, HOM-116): tagi wyrównania głośności utworu i albumu. Navidrome i klienci Subsonic grają wtedy utwory podobnie głośno. Nowe utwory dostają je przy imporcie, pętla uzupełnia resztę (`overwrite: no`).
10. Wtyczka [`analysis`](analysis.py) (`beet analysis`, HOM-117), po `extras`, przed składankami:
    - `essentia`: każdy utwór raz (pole `essentia_checked`) idzie do kontenera `essentia` ([`essentia/analyze.py`](essentia/analyze.py)). Ten dekoduje środkowe 6 minut (ffmpeg, 16 kHz mono) i liczy modelami Discogs-EffNet: 400 stylów Discogs, nastrój (impreza, wesołe, spokojne, smutne, agresywne), taneczność oraz wokal czy instrumentalny. Mierzy też filtr kodera (`cutoff`, do raportu jakości): częstotliwość powyżej 10 kHz, na której poziom spada stromo, o co najmniej 25 dB w ok. 1 kHz. Muzyka z natury bez sopranów opada łagodnie i nie jest tu liczona (pierwsza wersja z „dnem widma” wskazywała 160 plików, w tym głośne utwory klubowe z odcięciem 0,4 kHz). Prawdopodobieństwa zostają w bazie beets (`mood_party`, `danceability`, `voice`, `styles_raw`…), więc progi w `analysis.py` można zmienić bez ponownej analizy.
    - Z nich powstają tagi w plikach: `MOOD` (ID3 `TMOO`) z polskimi słowami, np. „Impreza; Taneczne” (progi dobrane na całej kolekcji tak, żeby każde słowo miało ok. 10–20% utworów; „Instrumentalne” przy wokalu poniżej 0,2), oraz `STYLE` (ID3 `TXXX:STYLE`) z 1–3 stylami Discogs, np. „Electro House; House”. Navidrome czyta `MOOD` sam, a `STYLE` dokłada do gatunków ([`navidrome.toml`](../../navidrome/kod/navidrome.toml)). Gatunki beets (krótka lista) zostają bez zmian, więc składanki i playlisty gatunków działają jak wcześniej.
    - Utwór bez gatunku dostaje go ze stylów (np. „Disco Polo”, „Italo-Disco” → Dance; pole `genre_source = essentia`). Pętla układa potem składanki od nowa, więc taki singiel wychodzi z „Różności”.
    - `playlists`: inteligentne playlisty Navidrome (`.nsp` w `muzyka/Playlists`): „Tempo: rozgrzewka 115–124 BPM”, „Tempo: klubowe 125–135 BPM”, „Tempo: szybkie 140+ BPM”, „Nastrój: …” (każde słowo z co najmniej 10 utworami), „Z tekstem (do śpiewania)”, „Ostatnio dodane” (30 dni, najnowsze pierwsze), „Dawno niesłuchane” (nie grane od 90 dni albo nigdy, 100 losowych). Playlista z mniej niż 10 utworami nie powstaje.
    - `report` (tylko na żądanie, nic nie zmienia): lista w Markdown do wymiany lub rozpoznania: pliki stratne poniżej 128 kbps, MP3 od 192 kbps, w których dźwięk kończy się poniżej 17 kHz (zrobione z pliku 128 kbps), utwory bez wykonawcy.
    - Playlista „Z tekstem” ma regułę „tekst zawiera `line`”: Navidrome trzyma teksty jako JSON (`[{"lang": …, "line": […]}]`), więc pasuje każdy utwór z tekstem.
11. Wtyczka [`discogsfill`](discogsfill.py) (`beet discogsfill`, HOM-118), po ReplayGain, przed `analysis`. Każdy utwór z wykonawcą i tytułem sprawdza raz (pole `discogs_checked`):
    - Szuka wydań w [Discogs](https://www.discogs.com) po wykonawcy i tytule bez dopisku remiksu. Potem czyta listy utworów najwyżej 3 wydań, od najstarszego. Wydanie się liczy tylko wtedy, gdy ma utwór z tym samym tytułem (bez dopisku remiksu) i tym samym wykonawcą. Na składankach liczy się wykonawca utworu, nie „Various”. Gdy wydanie ma kilka wersji, wybiera dokładnie tę samą (z remiksem).
    - `STYLE`: style tego wydania (najwyżej 3, pole `discogs_style`). Wygrywają ze stylem zgadniętym z dźwięku (`analysis`). Gatunek z krótkiej listy tylko wtedy, gdy utwór nie ma gatunku albo ma tylko zgadnięty (`genre_source = discogs`).
    - Wytwórnia (`LABEL`, ID3 `TPUB`), gdy utwór jej nie ma. „Not On Label” (także z dopiskiem) się nie liczy. Bootlegi („Unofficial Release”) są pomijane, bo mają zmyślone wytwórnie i lata.
    - Tylko single: rok, gdy zgadza się pełny tytuł (z remiksem), a rok jest pusty albo późniejszy. Okładka wydania, gdy plik nie ma okładki albo ma tylko zdjęcie wykonawcy (`cover_source = discogs`). Nieudane pobranie okładki jest ponawiane w kolejnych przebiegach (razem 3 próby).
    - Token: plik `/opt/beets/config/discogs.yaml` (`discogs: {user_token: …}`, `chmod 600`), poza repo. Discogs pozwala na 60 zapytań na minutę, wtyczka robi najwyżej jedno na sekundę.
12. Wtyczka [`identify`](identify.py) (`beet identify`, HOM-127), po `enrich acoustid`, przed `enrich meta`. Każdy utwór bez wykonawcy (także z wykonawcą „Various Artists”, jak oba Hot Mixy) sprawdza raz (pole `identify_checked`):
    - Tekst: cały tytuł (np. „ZERO Bania u Cygana”) szuka w Deezer i iTunes. Wynik się liczy, gdy tytuł pliku składa się z wykonawcy i tytułu wyniku, albo jest samym tytułem. Wynik „wykonawca + tytuł” z jednego katalogu sprawdza jeszcze w MusicBrainz.
    - Dźwięk: [Shazam](https://www.shazam.com) na trzech 12-sekundowych fragmentach (25, 50 i 75% utworu). Robi to kontener `essentia` ([`essentia/shazam.py`](essentia/shazam.py), `GET /identify`) biblioteką `shazamio`, bez klucza. Pojedynczy fragment bywa błędny (w próbie dwa z trzech fragmentów „Bani u Cygana” dały obce utwory), więc sam nie decyduje.
    - Tagi zmienia tylko przy zgodzie dwóch źródeł: Shazam rozpoznał ten sam utwór w co najmniej 2 fragmentach i tytuł pliku do niego pasuje (albo nie ma słów, np. „19”); Shazam i katalog wskazują to samo; dwa katalogi wskazują to samo, a tytuł pliku to „wykonawca + tytuł”. Wtedy zapisuje wykonawcę i tytuł (`identify_source`), przenosi plik i zeruje `meta_checked`, więc kolejne kroki (gatunek, rok, tekst, okładka, Discogs) widzą utwór już z wykonawcą.
    - Reszta zostaje bez zmian i dostaje notatkę dla właściciela w polu `identify_note`: propozycje albo powód, dlaczego nic nie znalazł. Tabelę daje `beet identify --report`.
    - Miks DJ-ski (od 15 minut): fragment co minutę. Utwory rozpoznane w co najmniej 2 fragmentach tworzą listę z czasami w komentarzu pliku („Tracklista (Shazam): …”). Wykonawcą zostaje tytuł bez numeru („Firmowy Hot Mix vol 186” → „Firmowy Hot Mix”).
    - Shazam ostro ogranicza liczbę zapytań (błąd 429 po kilkunastu na minutę). Serwis czeka 6 s między fragmentami, po 429 czeka raz 90 s, a po drugim 429 oddaje resztę jako „nie sprawdzono”. Taki utwór nie dostaje `identify_checked` i wraca w następnym przebiegu. Po 429 przebieg kończy rozpoznawanie, reszta czeka godzinę. Limit wystarcza na kilka fragmentów na godzinę, a miks ma ich 50–60, więc miks zapisuje już rozpoznane fragmenty w polu `identify_partial` i w kolejnych przebiegach pyta tylko o brakujące. Jeden miks kończy się w ciągu kilkunastu godzin. `shazamio` to nieoficjalny klient: gdy Shazam zmieni API, krok tylko wypisze błąd, reszta importu działa dalej.

### Playlisty z dawnych folderów

Przed beets muzyka była ułożona ręcznie w folderach (`urodzinki`, `seszjon`, `dojebani`, `Disco Polo`). beets przenosi pliki do `Wykonawca/Single/`, więc [`folder-playlists.py`](folder-playlists.py) (jednorazowo) zrobił z każdego folderu playlistę `muzyka/Playlists/Folder - <nazwa>.m3u8`. Pliki łączy po skrócie dźwięku MP3 (beets zmienia tagi, nie dźwięk). Pomija paczki dzwonków, foldery albumów i automatyczne foldery Media Go. Wtyczka `playlist` (`auto: yes`) poprawia ścieżki w playlistach, gdy beets przenosi plik. Navidrome importuje playlisty sam.

### Ustawienia, które nie są oczywiste

- `zero.comments: ['^(?!Tracklista \(Shazam\):)']`: wtyczka `zero` kasuje każdy komentarz poza tracklistą miksu z `identify`. Wcześniej wzorzec `.*` kasował wszystkie.
- `match.distance_weights.data_source: 0.0`: beets 2.x dolicza karę „data source” także wynikom z wtyczki `musicbrainz`. Bez tego nawet pewne dopasowanie (89%) nie przechodziło progu.
- Teksty tylko z LRCLIB: Genius bez klucza API odpowiada błędem 429, a tekstowo.pl błędem 403. Oba tylko spowalniały import.
- Bez `lastgenre`: przy złych tagach last.fm dawał absurdalne gatunki (Belinda Carlisle jako „Comedy”).
- Import zaczyna się dopiero, gdy przez 2 minuty żaden plik w `muzyka-do-importu` się nie zmienił, więc nie bierze plików w trakcie wgrywania.
- Single są importowane folder po folderze, a kontener ma `ulimits.nofile: 65536`. Jeden proces dla ~1300 plików wyczerpał domyślny limit 1024 otwartych plików po ~500 utworach (`unable to open database file`, `audio could not be decoded`) i pominął resztę.
- `duplicate_action: keep`: duplikatów nie usuwa. Listę daje `docker exec beets beet libnorm report`.
- Drugie przejście dla utworów bez dopasowania ([`config/deezer-pass.yaml`](config/deezer-pass.yaml)): tylko Deezer, próg 0,20. Próba na 80 utworach: 5 nowych dopasowań, wszystkie poprawne (prawdziwe tytuły singli i albumy). MusicBrainz z tym samym progiem mylił remiksy (2 z 7 złe), a z progiem 0,10 Deezer nie dodał nic. Tylko utwory z wykonawcą: bez niego Deezer dobierał cover po samym tytule.

## Polecenia

```bash
docker logs --tail 50 beets                                    # postęp importu
docker exec beets beet ls -f '$artist - $title' 'mb_trackid::^$'  # utwory bez dopasowania
docker exec beets beet stats
docker exec beets beet libnorm report                          # duplikaty, bez wykonawcy, dzwonki (nic nie zmienia)
docker exec beets beet libnorm case artists                    # plan zmian; --apply zapisuje
docker exec beets beet -c /config/deezer-pass.yaml import -q -L -s 'data_source::^$' 'artist::.'   # drugie przejście (Deezer)
docker exec beets beet enrich comps                            # plan składanek; --apply zapisuje; kroki: aside acoustid meta years comps playlists
docker exec beets beet ls -f '$skladanka: $artist - $title' skladanka::.   # kto jest w której składance
docker exec beets beet extras tidy itunes                      # plan; --apply zapisuje; kroki: tidy itunes lyrics covers bpm key
docker exec beets beet ls -f '$bpm $initial_key $artist - $title' 'bpm:120..130'   # utwory 120–130 BPM z tonacją
docker exec beets beet replaygain                              # ReplayGain dla utworów bez niego
docker exec beets beet analysis essentia playlists             # plan; --apply analizuje i zapisuje tagi
docker exec beets beet analysis report                         # raport jakości (Markdown)
docker exec beets beet analysis --apply cutoff                 # zmierz filtr kodera od nowa (po zmianie find_cutoff())
docker exec beets beet ls -f '$mood | $style | $artist - $title' 'mood:Impreza'   # nastrój i style
docker logs --tail 5 essentia                                  # serwis analizy
docker exec beets beet discogsfill 'artist:Lolita Jolie'       # plan dla części biblioteki; --apply zapisuje; bez zapytania: cała
docker exec beets beet ls -f '$year $label | $style | $artist - $title' discogs_release:1..   # co przyszło z Discogs
docker exec beets beet identify                                # plan dla utworów bez wykonawcy; --apply zapisuje; --again: także już sprawdzone
docker exec beets beet identify --report                       # tabela: co rozpoznane, propozycje, powody (Markdown)
docker exec beets beet ls -f '$comments' 'title:Hot Mix'       # tracklista miksu
docker exec beets beet recordings                              # plan dla nagrań ze Spotify; --apply zapisuje; kroki: stage clean merge tidy
docker exec beets beet ls -f '$albumartist - $album | $track $title | $spotify_title' data_source:Spotify   # nagrania w bibliotece
docker exec beets beet spotify                                 # plan playlist ze Spotify i liczby; --apply zapisuje (HOM-184)
docker exec -i -e ANALYZE=/app/analyze.py essentia python3 - < essentia/test_find_cutoff.py   # test find_cutoff() (potrzebuje numpy)
```

Testy (bez beets i Essentia): `python3 .ai/modules/beets/kod/test_analysis.py` (i pozostałe `test_*.py`). Test filtra kodera [`essentia/test_find_cutoff.py`](essentia/test_find_cutoff.py) potrzebuje numpy, więc uruchamia się go w kontenerze `essentia` (polecenie wyżej). Bez numpy jest pomijany.


## Pierwszy import (2026-11-09)

- Kopia całej muzyki sprzed zmian: `/mnt/crucial/cache/muzyka-przed-hom104` (12 GB). Usuń ją po pierwszym nocnym backupie mediów na PBS (HOM-96) i sprawdzeniu biblioteki w Navidrome.
- Próba na 40 losowych singlach: MusicBrainz dopasował 14 (remiksy klubowe i disco polo są w nim słabo opisane), teksty 18, tagi oczyszczone we wszystkich.
- Wykonanie: zawartość `muzyka/` (bez `Playlists/`) przeniesiona do `muzyka-do-importu/`: 8 prawdziwych albumów do `albumy/`, reszta do `single/`.

## Porządek w całej bibliotece (2026-11-09)

- Pomiar przed: 1399 utworów, 906 bez dopasowania, 983 bez albumu, 1011 singli bez okładki, 35 wykonawców w kilku pisowniach, 199 nazw z kilkoma wykonawcami, brak gatunków, 185 utworów krótszych niż 45 s (dzwonki).
- Próba na kopii (80 utworów w `/opt/beets/config/trial`) przed zmianą biblioteki.
- Po: 1381 utworów (bez kopii z błędu RAR). Wykonawcy w kilku pisowniach: 0. Tag ARTISTS: 644 utwory. Drugie przejście Deezer: 78 nowych dopasowań, bez dopasowania zostało 810. Single z okładką: 581 z 1257 (było 264). Playlisty z folderów: 23.
- Kopie z błędu RAR (27 plików) leżą w `/mnt/crucial/cache/hom104-kopie-rar`. Nic nie zostało usunięte.

## Składanki i uzupełnianie (2026-11-10, HOM-115)

- Przed zmianami: kopia całej muzyki i bazy w `/mnt/crucial/cache/muzyka-przed-hom115`.
- 184 dzwonki → `/mnt/crucial/media/dzwonki`, 9 gorszych kopii → `odlozone/`. Archiwa: album Wolfgang Gartner zaimportowany (okładka z Deezer), 2 paczki dzwonków rozpakowane do `dzwonki/`, niepełny „Clubbers Hit Mix vol.10” w `odlozone/archiwa-uszkodzone/`. Pozostałe pliki z folderu importu (obrazki, `.url`, `.ini`): `odlozone/inbox-pozostale/`.
- AcoustID rozpoznał 101 utworów, które nie miały dopasowania. Dwa błędne rozpoznania utworów bez wykonawcy (mash-up rozpoznany po samplu) cofnięte; od tego czasu taki utwór musi mieć też zgodny tytuł.
- Rok ma 893 z 1199 utworów, gatunek 1033, `language=pol` 262. 15 utworów nadal bez wykonawcy (nazwa pliku go nie podaje, AcoustID nie zna nagrania).
- 785 singli w 17 składankach: Klubowa 213, Elektroniczna 148, House 141, Disco Polo 65, Różności 65, Rock 27, Polska 22, Polski Rock 22, Hip-Hop 20, Taneczna 16, Pop 10, Latino 8, Polski Hip-Hop 8, lat 90 8, Filmowa 5, lat 80 4, Klasyki 2. W Navidrome nie ma już „[Unknown Album]”.
- Plik WAV z rozszerzeniem `.mp3` (Navidrome nie widział jego tagów) dostał rozszerzenie `.wav`.

## Komplet metadanych (2026-11-10, HOM-116)

- Przed zmianami: kopia całej muzyki i bazy w `/mnt/crucial/cache/muzyka-przed-hom116`.
- Stan przed (1199 utworów): bez okładki 564, bez tekstu 698, bez gatunku 147 (+31 śmieciowych), bez roku 303, bez ReplayGain 1155, bez BPM 1097, bez tonacji 1190, single bez Album Artist 195.
- Wyniki: komentarz w [HOM-116](https://linear.app/pawel-linkshell-homelab/issue/HOM-116).

<a id="nastrój-i-style"></a>

## Nastrój i style (2026-11-11, HOM-117)

- Przed zmianami: kopia całej muzyki i bazy w `/mnt/crucial/cache/muzyka-przed-hom117`.
- Analiza 1199 utworów: ok. 10 s na utwór, razem ok. 2,5 h (2 CPU). Jeden plik za krótki.
- Progi nastroju dobrane na całej kolekcji: przy 0,6 „Impreza” i „Taneczne” miały po 82% utworów (to głównie muzyka klubowa). Teraz: Impreza 250, Taneczne 228, Wesołe 220, Agresywne 191, Smutne 134, Spokojne 130, Instrumentalne 47.
- Style: 1179 utworów, 127 stylów (House 621, Electro House 586, Hands Up 155, Electro 115, Disco Polo 100, Trance 84). W Navidrome 139 gatunków (krótka lista + style).
- Gatunek ze stylów dostało 60 z 64 utworów bez gatunku. „Składanka Różności” zmalała z 65 do 10 utworów.
- Playlisty: Rozgrzewka 58, Klubowe 500 (limit, pasuje 805), Szybkie 180, Z tekstem 500 (limit, pasuje 656), nastroje 47–250, Ostatnio dodane 100, Dawno niesłuchane 100.
- Raport jakości: komentarz w [HOM-117](https://linear.app/pawel-linkshell-homelab/issue/HOM-117) (8 plików < 128 kbps, 39 podbitych, 15 bez wykonawcy).

## Discogs (2026-11-11, HOM-118)

- Przed zmianami: kopia całej muzyki i bazy w `/mnt/crucial/cache/muzyka-przed-hom118`.
- Sprawdzone 1184 utwory (15 bez wykonawcy pominięte), wydanie ze zgodnym wykonawcą i tytułem: 730 (62%). Ok. 2 s na utwór, razem ok. 45 min.
- Wytwórnia: 514 nowych (bez wytwórni było 939, teraz 425). Rok singla: 16 nowych lub wcześniejszych (bez roku 265 → 249). Okładka wydania zamiast zdjęcia wykonawcy: 39 (213 → 174), razem 48 okładek z Discogs.
- Styl z Discogs ma 730 utworów (najczęściej House 194, Electro House 97, Electro 96, Disco Polo 70). Zgadnięty gatunek zastąpiony gatunkiem z Discogs: 16 (133 → 117).
- Próba bez zapisu (213 utworów) nie dała błędnych dopasowań. Po niej odpadły bootlegi („Unofficial Release”: zmyślona wytwórnia i rok) i wytwórnie „Not On Label (…)”.
- Log: `/opt/beets/config/discogs-hom118.log`.

## Wdrożenie (CT 101)

Raz, jako root (z `pve`): `pct exec 101 -- install -d -o claude -g claude /opt/beets`.

Potem agent (`ssh docker`):

```bash
cd /opt/beets
cp ~/homelab/.ai/modules/beets/kod/{Dockerfile,docker-compose.yml,inbox-loop.sh,preclean.py,libnorm.py,enrich.py,extras.py,analysis.py,discogsfill.py,identify.py,recordings.py,spotifylib.py} .   # albo z klonu repo
cp -r ~/homelab/.ai/modules/beets/kod/essentia .   # Dockerfile, requirements*.txt, analyze.py, shazam.py
mkdir -p config /mnt/crucial/media/muzyka-do-importu /mnt/crucial/media/dzwonki /mnt/crucial/cache/muzyka-odlozone
cp ~/homelab/.ai/modules/beets/kod/config/{config.yaml,deezer-pass.yaml} config/
docker compose build --pull && docker compose up -d
```

Zmiana `inbox-loop.sh`, `preclean.py`, `libnorm.py`, `enrich.py`, `extras.py`, `analysis.py`, `discogsfill.py`, `identify.py`, `recordings.py` lub `spotifylib.py` działa po `docker compose restart beets` (pojedyncze pliki są podmontowane, kontener widzi stary plik do restartu). Podmieniaj plik przez `mv`, nie edytuj go w miejscu, bo działająca powłoka czyta skrypt w trakcie.

Kontener `beets` ma kontrolę zdrowia (HOM-1850): wtyczka, która się nie ładuje, daje „unhealthy”, więc po wdrożeniu widzi ją smoke. Sam beets tylko ją pomija i działa dalej.

Zmiany z repo wdraża `ssh pve-op app-diff beets` i `ssh pve-op app-deploy beets` ([`manifest.json`](manifest.json), HOM-417): pve-op podmienia pliki, restartuje `beets`, a po zmianie `Dockerfile` albo plików w `essentia/` najpierw buduje obraz (`docker compose build --pull`). Ręcznie zostają `config/deezer-pass.yaml` (nazwa pasuje do listy sekretów pve-op), `config/discogs.yaml` (token) i `folder-playlists.py`.

## Kopia i aktualizacje

- Kopia: `/opt/beets` (konfiguracja, baza beets, log) w `vzdump` CT 101. Muzyka w nocnym backupie mediów na PBS (HOM-96).
- Kopia sprzed HOM-115 (składanki, dzwonki, AcoustID): `/mnt/crucial/cache/muzyka-przed-hom115` (cała muzyka i `library.db`).
- Kopia sprzed HOM-116 (okładki, teksty, ReplayGain, BPM, tonacja): `/mnt/crucial/cache/muzyka-przed-hom116`.
- Kopia sprzed HOM-117 (nastrój, style): `/mnt/crucial/cache/muzyka-przed-hom117` (cała muzyka, `library.db`, poprzedni `docker-compose.yml` Navidrome).
- Kopia sprzed HOM-118 (Discogs): `/mnt/crucial/cache/muzyka-przed-hom118` (cała muzyka i `library.db`).
- Kopia sprzed HOM-127 (rozpoznawanie): `/mnt/crucial/cache/muzyka-przed-hom127` (cała muzyka i `library.db`).
- Token Discogs: `/opt/beets/config/discogs.yaml` jest w `vzdump` CT 101 razem z `/opt/beets`.
- Kontener `essentia` nie ma danych: wyniki analizy są w `library.db` i w tagach plików. Modele są w obrazie.
- Aktualizacje: Renovate otwiera PR dla obrazu bazowego w [`Dockerfile`](Dockerfile) (tagi `X.Y.Z-lsNNN`). WUD pomija obraz budowany lokalnie (`wud.watch=false`). Czcionka, bsdtar, aubio i keyfinder-cli z Alpine odświeżają się przy każdym przebudowaniu. Wtyczki i Python są w obrazie, więc nie ma osobnych pakietów pip. Obraz `essentia`: Renovate aktualizuje obraz `python` w [`essentia/Dockerfile`](essentia/Dockerfile) i `essentia-tensorflow` w [`essentia/requirements.txt`](essentia/requirements.txt) (koło bywa tylko dla jednej wersji Pythona, więc oba zmieniają się razem) oraz `shazamio` w [`essentia/requirements-shazam.txt`](essentia/requirements-shazam.txt) (osobna warstwa obrazu, żeby zmiana nie pobierała od nowa Essentii i modeli); ffmpeg z Debiana odświeża każde przebudowanie, modele mają stałe sumy SHA-256. WUD pomija oba obrazy lokalne. Wdrożenie: [Aktualizacje, „Faza 4”](../../../platform/services/smoke/kod/README.md#faza-4-renovate-i-wdrażanie-obrazów), dla tego stosu `ssh pve-op app-deploy beets` (buduje zmienione obrazy, HOM-417).
