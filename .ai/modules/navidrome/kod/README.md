# Navidrome

Serwer muzyki z `/mnt/crucial/media/muzyka` ([HOM-98](https://linear.app/pawel-linkshell-homelab/issue/HOM-98)). Gra w przeglądarce i w aplikacjach Subsonic na iPhonie (np. Amperfy, Substreamer). Muzykę wgrywasz przez [FileBrowser Quantum](../../filebrowser/kod/README.md) do `muzyka-do-importu/` (`albumy/` lub `single/`); [beets](../../beets/kod/README.md) porządkuje tagi i przenosi ją do `muzyka/` ([HOM-104](https://linear.app/pawel-linkshell-homelab/issue/HOM-104)).

| Pole | Wartość |
|---|---|
| Host | CT 101 `docker`, katalog `/opt/navidrome` |
| W domu | [http://192.168.51.12:4533](http://192.168.51.12:4533) |
| Poza domem | [https://music.tail5ef6d5.ts.net](https://music.tail5ef6d5.ts.net) (Tailscale, sidecar `music`) |
| Muzyka | `/mnt/crucial/media/muzyka` → `/music`, tylko do odczytu; montaż jest w generowanym `docker-compose.override.yml` (HOM-2144) |
| Dane | `/opt/navidrome/data` (baza, okładki), `ts-state` (Tailscale); oba w `vzdump` CT 101 |
| Konto | `admin`, hasło startowe w `/opt/navidrome/admin-password` (600) |

Nowe pliki Navidrome wykrywa sam (obserwowanie folderu), a dodatkowo skanuje co godzinę (`ND_SCANSCHEDULE=1h`). Po każdym skanie usuwa z bazy wpisy plików, których już nie ma (`ND_SCANNER_PURGEMISSING=always`), bo beets przenosi pliki z inboxu do biblioteki. Przeniesiony plik Navidrome rozpoznaje w tym samym skanie i zachowuje jego statystyki. Album to identyfikator MusicBrainz albo wykonawca albumu + nazwa, bez daty wydania (`ND_PID_ALBUM`, [HOM-115](https://linear.app/pawel-linkshell-homelab/issue/HOM-115)): inaczej składanki beets z utworów z różnych lat rozpadały się na kilka albumów (pliki Ogg i FLAC zapisują rok jako datę wydania).

Style Discogs z analizy dźwięku ([HOM-117](https://linear.app/pawel-linkshell-homelab/issue/HOM-117), beets + essentia) są w tagu `STYLE`. [`navidrome.toml`](navidrome.toml) (`ND_CONFIGFILE`) dokłada ten tag do gatunków, więc utwór ma np. gatunki „House” i „Electro House”. Nastrój (tag `MOOD`, np. „Impreza”, „Spokojne”) Navidrome czyta sam; korzystają z niego inteligentne playlisty „Nastrój: …”. Po zmianie `navidrome.toml` restart i pełny skan: `cd /opt/navidrome && docker compose up -d && docker compose exec navidrome /app/navidrome scan --full`.

## Pierwsze logowanie (Ty)

1. W CT 101: `cat /opt/navidrome/admin-password`, zaloguj się jako `admin` i zmień hasło (ikona użytkownika → Personal). Potem usuń plik: `rm /opt/navidrome/admin-password`.
2. Aplikacja na iPhonie: serwer `http://192.168.51.12:4533` w domu albo `https://music.tail5ef6d5.ts.net` poza domem, użytkownik i hasło jak wyżej.

Konto administratora agent założył przez API zaraz po starcie. Bez tego pierwsza osoba w LAN, która otworzy stronę, zostałaby administratorem.

## Tailscale

Sidecar Tailscale ma osobny kontener i sieć: `serve.json` kieruje `https://music…` na `http://navidrome:4533`, a Navidrome publikuje port `4533` w LAN sam. Dzięki temu dostęp w domu działa także wtedy, gdy węzeł Tailscale jest wylogowany albo się restartuje. W pierwszej wersji Navidrome dzielił sieć z sidecarem i przy niezalogowanym węźle tracił połączenie przy każdym restarcie (2026-11-08). Węzeł `music` loguje się do tailnetu kluczem uwierzytelniającym z `/opt/navidrome/.env` ([HOM-102](https://linear.app/pawel-linkshell-homelab/issue/HOM-102)). Logowanie linkiem z logów nie działa: `tailscale up` czeka na nie tylko 60 s, potem kontener startuje od nowa z nowym linkiem.

### Logowanie węzła (Ty, raz)

1. Panel Tailscale → **Settings → Keys → Generate auth key**: bez „Reusable”, ważność 1 dzień. Skopiuj klucz `tskey-auth-…`.
2. Jeśli w **Machines** jest stary węzeł `music`, usuń go (⋯ → Remove), inaczej nowy dostanie nazwę `music-1`.
3. W CT 101 (`pct enter 101` na `pve`):

   ```bash
   cd /opt/navidrome && read -rs -p "Klucz Tailscale: " k && echo && [ -n "$k" ] && { flock 9 && { [ ! -e .env ] || { awk '/^([ \t\v\f\r]|\302[\205\240]|\341\232\200|\342\200[\200-\212\250\251\257]|\342\201\237|\343\200\200)*#/{next} {n = $0; sub(/[=:].*/, "", n); bad = n ~ /(^|[^A-Za-z0-9_])TS_AUTHKEY([^A-Za-z0-9_]|$)/ && !/^TS_AUTHKEY=/; v = $0; sub(/^[^=:]*(=|:)([ \t\v\f\r]|\302[\205\240])*/, "", v); q = substr(v, 1, 1); s = substr(v, 2); if (q == "\"" || q == "\047") gsub(/\\./, "", s); else q = ""; if (bad || q != "" && !index(s, q)) {print ".env, wiersz " NR ": nie przepiszę go bezpiecznie, nic nie zmieniono (HOM-1060)" > "/dev/stderr"; exit 1}}' .env && b=$(mktemp .env.bak.XXXXXX) && chmod 600 "$b" && cp .env "$b"; }; } && t=$(mktemp .env.XXXXXX) && { chmod 600 "$t" && { [ ! -e .env ] || grep -v '^TS_AUTHKEY=' .env || [ $? -eq 1 ]; } > "$t" && printf 'TS_AUTHKEY=%s\n' "$k" >> "$t" && mv "$t" .env || { rm -f "$t"; false; }; } && chown claude:claude .env && docker compose up -d; } 9< .; unset k
   ```

4. Po minucie węzeł `music` jest w **Machines**: ⋯ → **Disable key expiry**.

Polecenie podmienia tylko wiersz `TS_AUTHKEY`, także gdy `.env` nie kończy się znakiem nowej linii; klucze Last.fm zostają, a pusty klucz nie zmienia pliku (HOM-1050, [HOM-1042](https://linear.app/pawel-linkshell-homelab/issue/HOM-1042)). Plik tymczasowy z `mktemp` dostaje `chmod 600`, więc `.env` ma prawa 0600 (także kopia i przy restrykcyjnym `umask`), nawet gdy leży stary `.env.new` (HOM-1052). Błąd odczytu lub zapisu nie podmienia `.env`, a po nieudanym `cd`, zapisie lub `chown` nic dalej się nie wykonuje (HOM-1060); tak samo w poleceniu Last.fm niżej, które podmienia tylko `ND_LASTFM_APIKEY` i `ND_LASTFM_SECRET`. Wszystkie polecenia zapisujące `.env` biorą wspólną blokadę na katalogu `/opt/navidrome` (`flock`), więc równoległy zapis czeka i nie gubi zmiany. Zanim cokolwiek zmieni, polecenie sprawdza `.env`: gdy któryś wiersz z jego kluczem nie ma dokładnie postaci `KLUCZ=…` (np. `KLUCZ = x`, `export KLUCZ=x`, wcięcie) albo wartość (po pominięciu tych białych znaków, które pomija docker compose: spacja, tab, `\v`, `\f`, `\r`, NEL i twarda spacja NBSP; inny znak, np. U+2003 albo `Ó` w `X=Ó'Brien`, zaczyna wartość bez cudzysłowu; reguły jak w [parserze compose](https://github.com/compose-spec/compose-go/blob/20aa12e89d69b699be14488eba53e2f192d0bfdd/dotenv/parser.go)) zaczyna się cudzysłowem lub apostrofem, który nie zamyka się w tym samym wierszu (`\` chroni następny znak, więc cudzysłów lub apostrof po `\` nie zamyka, a po `\\` już tak; wartość na wiele wierszy; cudzysłowy dalej w wartości lub w komentarzu nie przeszkadzają), wypisuje numer wiersza i niczego nie zmienia; popraw go ręcznie (wiersze komentarzy są pomijane: `#` na początku wiersza albo po dowolnych białych znakach Unicode, np. NBSP lub U+2003, ale nie po literze) (HOM-1060). Sprawdzenie tylko czyta `.env`, więc odrzucony plik zachowuje też daty zmian; brak `.env` nie jest błędem: plik powstaje dopiero przy udanej podmianie, bez kopii (HOM-1060). `TS_AUTH_ONCE=true`: klucz działa tylko, gdy węzeł jest wylogowany; potem stan trzyma `ts-state`. Klucz jednorazowy po użyciu jest bezużyteczny, więc `.env` może zostać.

iPhone w domu ma Tailscale wyłączony (On Demand), więc w domu używaj adresu LAN.

## Last.fm (HOM-119)

Navidrome bez klucza API Last.fm nie pozwala włączyć scrobblingu i nie pobiera biografii ani podobnych wykonawców („Klucz-API Last.fm jest nieskonfigurowany”). Navidrome 0.65 usunął Last.fm z domyślnych źródeł metadanych, więc compose ustawia je jawnie: `ND_AGENTS=deezer,lastfm,listenbrainz` ([HOM-1362](https://linear.app/pawel-linkshell-homelab/issue/HOM-1362)). Według informacji o wydaniu darmowy klucz API może w przyszłości służyć już tylko do scrobblingu.

1. Ty: konto API na https://www.last.fm/api/account/create (konto Last.fm z potwierdzonym e-mailem). Zapisz „API key” i „Shared secret”.
2. Ty, na `pve` jako root (nie wklejaj kluczy na czacie):

   ```bash
   pct enter 101
   cd /opt/navidrome && read -rs -p "API key: " K && echo && read -rs -p "Shared secret: " S && echo && [ -n "$K" ] && [ -n "$S" ] && { flock 9 && { [ ! -e .env ] || { awk '/^([ \t\v\f\r]|\302[\205\240]|\341\232\200|\342\200[\200-\212\250\251\257]|\342\201\237|\343\200\200)*#/{next} {n = $0; sub(/[=:].*/, "", n); bad = n ~ /(^|[^A-Za-z0-9_])ND_LASTFM_(APIKEY|SECRET)([^A-Za-z0-9_]|$)/ && !/^ND_LASTFM_(APIKEY|SECRET)=/; v = $0; sub(/^[^=:]*(=|:)([ \t\v\f\r]|\302[\205\240])*/, "", v); q = substr(v, 1, 1); s = substr(v, 2); if (q == "\"" || q == "\047") gsub(/\\./, "", s); else q = ""; if (bad || q != "" && !index(s, q)) {print ".env, wiersz " NR ": nie przepiszę go bezpiecznie, nic nie zmieniono (HOM-1060)" > "/dev/stderr"; exit 1}}' .env && b=$(mktemp .env.bak.XXXXXX) && chmod 600 "$b" && cp .env "$b"; }; } && t=$(mktemp .env.XXXXXX) && { chmod 600 "$t" && { [ ! -e .env ] || grep -v -e '^ND_LASTFM_APIKEY=' -e '^ND_LASTFM_SECRET=' .env || [ $? -eq 1 ]; } > "$t" && printf 'ND_LASTFM_APIKEY=%s\nND_LASTFM_SECRET=%s\n' "$K" "$S" >> "$t" && mv "$t" .env || { rm -f "$t"; false; }; } && chown claude:claude .env && docker compose up -d navidrome; } 9< .; unset K S; exit
   ```

   Przed podmianą kluczy (tak samo przy kluczu Tailscale wyżej) poprzedni `.env` trafia do nowej kopii `.env.bak.XXXXXX` z prawami 0600; wcześniejsze kopie zostają (niepotrzebne usuń ręcznie), a bez udanej kopii `.env` się nie zmienia, a `docker compose` rusza dopiero po udanej podmianie i `chown` (HOM-1060). Tak jak przy kluczu Tailscale, `.env` z wierszem, którego nie da się bezpiecznie przepisać, zostaje bez zmian.

3. Ty: w Navidrome ikona użytkownika → Personalizacja → włącz „Scrobbluj do Last.fm” → na stronie Last.fm „Yes, allow access”.

## Wdrożenie (CT 101, `ssh docker`)

```bash
# /opt/navidrome: katalog założony przez właściciela, własność claude
# docker-compose.yml, navidrome.toml i ts-config/serve.json z repo
# oraz .ai/domains/_spiecie/navidrome/docker-compose.override.yml: bez niego folder /music jest pusty
cd /opt/navidrome && mkdir -p data ts-state && docker compose up -d
```

## Test (2026-11-08)

Krótki plik WAV w `muzyka/`: skan znalazł 1 utwór, `search3` go zwrócił, a `stream` przez API Subsonic (jak aplikacja) oddał cały plik (`200`, `audio/x-wav`). Plik testowy usunięty.

## Kopia i aktualizacje

- Kopia: `data` i `ts-state` w `vzdump` CT 101; muzyka w nocnym backupie mediów na PBS ([HOM-96](https://linear.app/pawel-linkshell-homelab/issue/HOM-96)).
- Aktualizacje: Renovate (`deploy/*/docker-compose.yml`) i WUD w CT 101. Wdrożenie nowej wersji: [Aktualizacje, „Faza 4”](../../../platform/services/smoke/kod/README.md#faza-4-renovate-i-wdrażanie-obrazów).
