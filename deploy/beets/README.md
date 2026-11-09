# beets: porządek w muzyce

[beets](https://beets.io) porządkuje tagi, okładki i teksty muzyki w `/mnt/crucial/media/muzyka`, którą gra Navidrome ([HOM-104](https://linear.app/pawel-linkshell-homelab/issue/HOM-104)). Działa sam, bez strony WWW: co godzinę sprawdza folder do importu.

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/beets` |
| Obraz | `lscr.io/linuxserver/beets` (wersja w [`docker-compose.yml`](docker-compose.yml)) |
| Biblioteka muzyki | `/mnt/crucial/media/muzyka` → `/music` |
| Folder do importu | `/mnt/crucial/media/muzyka-do-importu` → `/inbox` (`albumy/`, `single/`) |
| Konfiguracja i baza beets | `/opt/beets/config/config.yaml` (z repo: [`config/config.yaml`](config/config.yaml)), `/opt/beets/config/library.db`, log `/opt/beets/config/import.log` |
| Użytkownik w kontenerze | `1000:1000`, właściciel `/mnt/crucial/media` |

## Jak dodać nową muzykę

1. W [FileBrowser Quantum](../filebrowser/README.md) wejdź do `muzyka-do-importu`.
2. Cały album wrzuć jako folder do `albumy/` (jeden folder = jeden album). Pojedyncze utwory i paczki wrzuć do `single/`.
3. W ciągu godziny beets przeniesie pliki do `muzyka/`, a Navidrome je pokaże. Pliki inne niż muzyka (obrazki, `.url`, `.rar`) zostają w folderze do importu: usuń je ręcznie.

Nie wgrywaj muzyki bezpośrednio do `muzyka/`: ominie porządkowanie.

## Co robi import

Pętla [`inbox-loop.sh`](inbox-loop.sh), co godzinę:

1. [`preclean.py`](preclean.py) czyści tagi: dopiski serwisów z mp3 (`www.4clubbers.pl`, `[by_turok]`, `(Official Video)`), zakodowane spacje (`%20`), polskie krzaki (`bêdê` → `będę`), krzaki z UTF-8 (`MejaÅ¡i` → `Mejaši`), dopiski z wideo (`(Oficjalny teledysk)`, `[Full HD]`, `.avi`), zastępcze nazwy („Nieznany album”, „Unknown”). Brakującego wykonawcę i tytuł bierze z nazwy pliku `Wykonawca - Tytuł` (także `WYKONAWCA-TYTUŁ`, `#01.`, `( 0)`). Cyfrę-ocenę przyklejoną do nazwy (`2Akcent - Gwiazda`) usuwa tylko w folderze, gdzie ma ją co najmniej 5 plików i 20% wszystkich, więc `3OH!3` zostaje.
2. beets szuka utworu w [MusicBrainz](https://musicbrainz.org), również po odcisku dźwięku (AcoustID). Stosuje tylko pewne dopasowanie. Bez dopasowania plik trafia do biblioteki z oczyszczonymi tagami.
3. Wtyczki: `ftintitle` (gość „feat.” z wykonawcy do tytułu, żeby utwory łączyły się pod jednym wykonawcą), `zero` i `scrub` (stare komentarze i śmieciowe tagi), `fetchart` i `embedart` (okładki albumów), `lyrics` (teksty z [LRCLIB](https://lrclib.net), także zsynchronizowane).
4. Pliki trafiają do `muzyka/Wykonawca/Album/NN Tytuł` (single: `Wykonawca/Single/Tytuł`).

### Ustawienia, które nie są oczywiste

- `match.distance_weights.data_source: 0.0`: beets 2.x dolicza karę „data source” także wynikom z wtyczki `musicbrainz`. Bez tego nawet pewne dopasowanie (89%) nie przechodziło progu.
- Teksty tylko z LRCLIB: Genius bez klucza API odpowiada błędem 429, a tekstowo.pl błędem 403. Oba tylko spowalniały import.
- Bez `lastgenre`: przy złych tagach last.fm dawał absurdalne gatunki (Belinda Carlisle jako „Comedy”).
- Single są importowane folder po folderze, a kontener ma `ulimits.nofile: 65536`. Jeden proces dla ~1300 plików wyczerpał domyślny limit 1024 otwartych plików po ~500 utworach (`unable to open database file`, `audio could not be decoded`) i pominął resztę.
- `duplicate_action: keep`: duplikatów nie usuwa. Listę daje `docker exec beets beet duplicates`.

## Polecenia

```bash
docker logs --tail 50 beets                                    # postęp importu
docker exec beets beet ls -f '$artist - $title' 'mb_trackid::^$'  # utwory bez dopasowania
docker exec beets beet stats
docker exec beets beet duplicates
```

## Pierwszy import (2026-11-09)

- Kopia całej muzyki sprzed zmian: `/mnt/crucial/cache/muzyka-przed-hom104` (12 GB). Usuń ją po pierwszym nocnym backupie mediów na PBS (HOM-96) i sprawdzeniu biblioteki w Navidrome.
- Próba na 40 losowych singlach: MusicBrainz dopasował 14 (remiksy klubowe i disco polo są w nim słabo opisane), teksty 18, tagi oczyszczone we wszystkich.
- Wykonanie: zawartość `muzyka/` (bez `Playlists/`) przeniesiona do `muzyka-do-importu/`: 8 prawdziwych albumów do `albumy/`, reszta do `single/`.

## Wdrożenie (CT 101)

Raz, jako root (z `pve`): `pct exec 101 -- install -d -o claude -g claude /opt/beets`.

Potem agent (`ssh docker`):

```bash
cd /opt/beets
cp ~/homelab/deploy/beets/{docker-compose.yml,inbox-loop.sh,preclean.py} .   # albo z klonu repo
mkdir -p config /mnt/crucial/media/muzyka-do-importu
cp ~/homelab/deploy/beets/config/config.yaml config/
docker compose up -d
```

Zmiana `inbox-loop.sh` działa po `docker compose restart beets`. Podmieniaj plik przez `mv`, nie edytuj go w miejscu, bo działająca powłoka czyta skrypt w trakcie.

## Kopia i aktualizacje

- Kopia: `/opt/beets` (konfiguracja, baza beets, log) w `vzdump` CT 101. Muzyka w nocnym backupie mediów na PBS (HOM-96).
- Aktualizacje: Renovate (`deploy/*/docker-compose.yml`) i WUD w CT 101 (etykieta `wud.tag.include` dla tagów `X.Y.Z-lsNNN`). Wtyczki i Python są w obrazie, więc nie ma osobnych pakietów pip. Wdrożenie nowej wersji: [Aktualizacje, „Faza 4”](../../docs/aktualizacje.md).
